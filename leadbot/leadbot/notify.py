"""Доставка заявок: владельцу в Telegram, во внешнюю систему по вебхуку, администратору при сбое."""

from __future__ import annotations

import asyncio
import html
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from . import texts
from .db import Database
from .telegram import Bot, TelegramError, inline_keyboard
from .utils import format_phone, parse_iso

log = logging.getLogger(__name__)

AdminAlert = Callable[[str], Awaitable[None]]


def lead_keyboard(lead_id: int, status: str) -> dict:
    def label(code: str, title: str) -> str:
        return f"• {title} •" if code == status else title

    return inline_keyboard(
        [
            [
                (label("in_work", "⏳ В работе"), f"lead:{lead_id}:in_work"),
                (label("done", "✅ Завершена"), f"lead:{lead_id}:done"),
                (label("rejected", "❌ Отказ"), f"lead:{lead_id}:rejected"),
            ]
        ]
    )


def local_time(value: str, tz: str) -> str:
    return parse_iso(value).astimezone(ZoneInfo(tz)).strftime("%d.%m.%Y %H:%M")


def format_lead(client: dict[str, Any], lead: dict[str, Any], tz: str, updated: bool = False) -> str:
    e = html.escape
    title = "✏️ <b>Уточнение к заявке #{id}</b>" if updated else "🔔 <b>Новая заявка #{id}</b>"
    lines = [title.format(id=lead["id"]), f"Компания: {e(client['name'])}", ""]
    if lead.get("name"):
        lines.append(f"👤 Имя: {e(lead['name'])}")
    if lead.get("phone"):
        lines.append(f"📞 Телефон: {e(format_phone(lead['phone']))}")
    if lead.get("request"):
        lines.append(f"📝 Запрос: {e(lead['request'])}")
    if lead.get("preferred_time"):
        lines.append(f"🕒 Когда удобно: {e(lead['preferred_time'])}")
    profile = f'<a href="tg://user?id={int(lead["chat_id"])}">профиль</a>'
    if lead.get("tg_username"):
        lines.append(f"💬 Telegram: @{e(lead['tg_username'])} ({profile})")
    else:
        tg_name = e(lead.get("tg_name") or "клиент")
        lines.append(f"💬 Telegram: {tg_name} ({profile})")
    lines.append("")
    lines.append(f"Источник: {texts.LEAD_SOURCES.get(lead['source'], lead['source'])}")
    lines.append(f"Время: {local_time(lead['created_at'], tz)}")
    lines.append("")
    lines.append("<i>Ответьте на это сообщение (reply), чтобы написать клиенту через бота.</i>")
    return "\n".join(lines)


def lead_payload(client: dict[str, Any], lead: dict[str, Any], event: str) -> dict[str, Any]:
    keys = ["id", "name", "phone", "request", "preferred_time", "source", "status", "tg_username", "created_at"]
    return {
        "event": event,
        "client": {"id": client["id"], "name": client["name"]},
        "lead": {k: lead.get(k) for k in keys},
    }


class LeadDelivery:
    def __init__(self, db: Database, http: httpx.AsyncClient, admin_alert: AdminAlert, tz: str):
        self.db = db
        self.http = http
        self.admin_alert = admin_alert
        self.tz = tz
        self._background: set[asyncio.Task] = set()

    async def deliver(self, bot: Bot, client: dict[str, Any], lead_id: int, updated: bool = False) -> bool:
        lead = self.db.get_lead(lead_id)
        if not lead:
            return False
        text = format_lead(client, lead, self.tz, updated=updated)
        delivered = False
        for owner in self.db.list_owners(client["id"]):
            try:
                msg = await bot.send_message(
                    owner["chat_id"], text, reply_markup=lead_keyboard(lead_id, lead["status"]), parse_mode="HTML"
                )
                self.db.add_notification(client["id"], owner["chat_id"], int(msg["message_id"]), lead_id)
                delivered = True
            except TelegramError as err:
                log.warning("Заявка #%s не дошла владельцу %s: %s", lead_id, owner["chat_id"], err)
                if err.blocked:
                    await self.admin_alert(
                        f"⚠️ Владелец (chat {owner['chat_id']}) клиента «{html.escape(client['name'])}» "
                        f"заблокировал бота — заявки ему не доходят."
                    )
        if not updated:
            self.db.update_lead(lead_id, delivered=1 if delivered else 0)
        if not delivered:
            await self.admin_alert(
                f"⚠️ Заявка для «{html.escape(client['name'])}» не доставлена: у клиента не подключён владелец.\n"
                f"Код владельца: <code>{html.escape(client['owner_code'])}</code> "
                f"(владелец отправляет боту /owner КОД).\n\n{text}"
            )
        if client.get("webhook_url"):
            payload = lead_payload(client, lead, "lead.updated" if updated else "lead.created")
            task = asyncio.create_task(self.send_webhook(client["webhook_url"], payload))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
        return delivered

    async def send_webhook(self, url: str, payload: dict[str, Any]) -> bool:
        for attempt in range(3):
            try:
                resp = await self.http.post(url, json=payload, timeout=15, follow_redirects=True)
                if resp.status_code < 400:
                    return True
                log.warning("Вебхук %s ответил %s", url, resp.status_code)
            except httpx.HTTPError as err:
                log.warning("Вебхук %s недоступен: %s", url, err)
            await asyncio.sleep(2 ** (attempt + 1))
        return False

    async def wait_background(self, timeout: float = 30) -> None:
        if self._background:
            await asyncio.wait(self._background, timeout=timeout)
