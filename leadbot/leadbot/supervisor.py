"""Диспетчер: держит запущенными админ-бота и ботов всех клиентов, выполняет фоновые задачи."""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import re
import signal
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from . import texts
from .admin import ADMIN_COMMANDS, AdminBot
from .config import Settings
from .db import Database
from .engine import ClientEngine
from .llm import LLM, build_llm
from .notify import LeadDelivery
from .telegram import Bot, Poller, TelegramError
from .utils import format_date_ru, local_today

log = logging.getLogger(__name__)

CLIENT_COMMANDS = [("start", "Начать"), ("lead", "Оставить заявку")]
WATCHDOG_SECONDS = 300
JOBS_INTERVAL_SECONDS = 3600


@dataclass
class Running:
    poller: Poller
    task: asyncio.Task
    engine: ClientEngine


class Supervisor:
    def __init__(
        self,
        settings: Settings,
        db: Database | None = None,
        http: httpx.AsyncClient | None = None,
        llm: LLM | None = None,
        poll_timeout: int = 50,
    ):
        self.settings = settings
        self.db = db or Database(settings.db_path)
        self._own_http = http is None
        self.http = http or httpx.AsyncClient(timeout=httpx.Timeout(30, connect=15))
        self.llm = llm or build_llm(settings, self.http)
        self.poll_timeout = poll_timeout
        self.admin_bot = Bot(settings.admin_bot_token, self.http, settings.telegram_api_base)
        self.delivery = LeadDelivery(self.db, self.http, self.alert_admins, settings.timezone)
        self.admin = AdminBot(self.admin_bot, self.db, settings, self)
        self.clients: dict[int, Running] = {}
        self._admin_poller: Poller | None = None
        self._tasks: list[asyncio.Task] = []
        self._stop = asyncio.Event()

    # ================================================================ запуск

    async def start(self) -> None:
        me = await self.admin_bot.get_me()
        log.info("Админ-бот: @%s", me.get("username"))
        await self.admin_bot.delete_webhook()
        for admin_id in self.settings.admin_ids:
            self.db.add_admin(admin_id)
        with contextlib.suppress(TelegramError):
            await self.admin_bot.set_commands(ADMIN_COMMANDS)
        self._admin_poller = Poller(self.admin_bot, self.admin.handle, "admin", poll_timeout=self.poll_timeout)
        self._tasks.append(asyncio.create_task(self._admin_poller.run()))
        for client in self.db.list_clients("active"):
            error = await self.start_client(client["id"])
            if error:
                log.error("Клиент %s не запущен: %s", client["id"], error)
        self._tasks.append(asyncio.create_task(self._jobs_loop()))
        log.info("Сервис запущен: клиентов работает %s", len(self.clients))

    async def run_forever(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self._stop.set)
        await self.start()
        await self.alert_admins(f"▶️ Сервис запущен. Работает ботов клиентов: {len(self.clients)}")
        await self._stop.wait()
        await self.shutdown()

    def request_stop(self) -> None:
        self._stop.set()

    async def shutdown(self) -> None:
        log.info("Останавливаю сервис…")
        for client_id in list(self.clients):
            await self.stop_client(client_id)
        if self._admin_poller:
            self._admin_poller.stop()
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()
        await self.delivery.wait_background(timeout=10)
        if self._own_http:
            await self.http.aclose()
        self.db.close()
        log.info("Сервис остановлен")

    # ================================================================ боты клиентов

    def is_running(self, client_id: int) -> bool:
        running = self.clients.get(client_id)
        return bool(running and not running.task.done())

    async def validate_token(self, token: str) -> dict[str, Any]:
        bot = Bot(token, self.http, self.settings.telegram_api_base)
        return await bot.get_me()

    async def start_client(self, client_id: int) -> str | None:
        """Запускает бота клиента. Возвращает текст ошибки или None."""
        if self.is_running(client_id):
            return None
        client = self.db.get_client(client_id)
        if not client:
            return "клиент не найден"
        if client["status"] != "active":
            return "клиент остановлен"
        bot = Bot(client["bot_token"], self.http, self.settings.telegram_api_base)
        try:
            me = await bot.get_me()
            await bot.delete_webhook()
            with contextlib.suppress(TelegramError):
                await bot.set_commands(CLIENT_COMMANDS)
        except TelegramError as err:
            if err.unauthorized:
                self.db.update_client(client_id, status="paused", status_reason="токен недействителен")
                await self.alert_admins(
                    f"🔴 Бот клиента «{html.escape(client['name'])}» не запущен: токен недействителен. "
                    f"Замените: /token {client_id}"
                )
            return err.description or str(err)
        except httpx.HTTPError as err:
            return f"нет связи с Telegram: {err}"
        if me.get("username") and me.get("username") != client.get("bot_username"):
            self.db.update_client(client_id, bot_username=me["username"])
        engine = ClientEngine(client_id, bot, self.db, self.llm, self.settings, self.delivery)

        async def on_fatal(err: TelegramError) -> None:
            self.db.update_client(client_id, status="paused", status_reason="токен недействителен")
            await self.alert_admins(
                f"🔴 Бот клиента «{html.escape(client['name'])}» остановлен: Telegram отклонил токен "
                f"(бот удалён или токен перевыпущен). Замените: /token {client_id}"
            )

        poller = Poller(bot, engine.handle, f"client{client_id}", on_fatal=on_fatal, poll_timeout=self.poll_timeout)
        task = asyncio.create_task(poller.run())
        self.clients[client_id] = Running(poller, task, engine)
        return None

    async def stop_client(self, client_id: int) -> None:
        running = self.clients.pop(client_id, None)
        if not running:
            return
        running.poller.stop()
        running.task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await running.task

    async def preview_answer(self, client_id: int, question: str) -> str:
        """Ответ бота на вопрос без сохранения диалога (для команды /test)."""
        client = self.db.get_client(client_id)
        if not client:
            return "клиент не найден"
        running = self.clients.get(client_id)
        engine = running.engine if running else ClientEngine(
            client_id, Bot(client["bot_token"], self.http, self.settings.telegram_api_base), self.db, self.llm,
            self.settings, self.delivery,
        )
        if client.get("ai_enabled") and getattr(self.llm, "name", "none") != "none":
            from .engine import parse_lead_marker
            from .llm import LLMError
            from .utils import clean_ai_text

            try:
                raw = await self.llm.complete(
                    engine.build_system_prompt(client), [{"role": "user", "text": question}], self.settings.llm_max_tokens
                )
            except LLMError as err:
                return f"Ошибка нейросети: {err}"
            visible, marker = parse_lead_marker(raw)
            suffix = f"\n\n[служебно: распознана заявка {marker}]" if marker else ""
            return clean_ai_text(visible) + suffix
        from .utils import kb_search

        lines = kb_search(client.get("knowledge") or "", question)
        mode = "(нейросеть выключена — поиск по информации о компании)\n"
        return mode + (texts.KB_FOUND.format(lines="\n".join(lines)) if lines else texts.AI_UNAVAILABLE)

    # ================================================================ уведомления администратору

    async def alert_admins(self, text: str) -> None:
        for chat_id in self.db.list_admins():
            try:
                await self.admin_bot.send_message(chat_id, text[:4000], parse_mode="HTML")
            except TelegramError as err:
                if err.code == 400:
                    # не разобралась HTML-разметка — отправляем простым текстом, чтобы не потерять уведомление
                    plain = html.unescape(re.sub(r"<[^>]+>", "", text))[:4000]
                    with contextlib.suppress(TelegramError, httpx.HTTPError):
                        await self.admin_bot.send_message(chat_id, plain)
                        continue
                log.warning("Не удалось уведомить администратора %s: %s", chat_id, err)
            except httpx.HTTPError as err:
                log.warning("Нет связи с Telegram для уведомления администратора: %s", err)

    # ================================================================ фоновые задачи

    async def _jobs_loop(self) -> None:
        await asyncio.sleep(30)
        loop = asyncio.get_running_loop()
        last_jobs = 0.0
        while True:
            try:
                await self.restart_dead_bots()
                if loop.time() - last_jobs >= JOBS_INTERVAL_SECONDS:
                    last_jobs = loop.time()
                    await self.run_jobs()
            except Exception:  # noqa: BLE001
                log.exception("Ошибка фоновой задачи")
            await asyncio.sleep(WATCHDOG_SECONDS)

    async def restart_dead_bots(self) -> None:
        """Перезапускает ботов, которые должны работать, но упали (например, пропадала сеть)."""
        for client in self.db.list_clients("active"):
            if not self.is_running(client["id"]):
                error = await self.start_client(client["id"])
                if error:
                    log.warning("Клиент %s всё ещё не запускается: %s", client["id"], error)

    async def run_jobs(self) -> None:
        removed = self.db.cleanup(self.settings.messages_retention_days, self.settings.leads_retention_days)
        if removed["messages"] or removed["leads"]:
            log.info("Очистка старых данных: %s", removed)
        await self.billing_check()

    async def billing_check(self) -> None:
        today = local_today(self.settings.timezone)
        for client in self.db.list_clients("active"):
            if not client.get("paid_until"):
                continue
            due = date.fromisoformat(client["paid_until"])
            days_left = (due - today).days
            name = html.escape(client["name"])
            base_key = f"billing:{client['id']}:{client['paid_until']}"
            if 0 < days_left <= self.settings.remind_before_days and not self.db.kv_get(base_key + ":before"):
                self.db.kv_set(base_key + ":before", "1")
                fee = f" ({client['monthly_fee']} ₽)" if client.get("monthly_fee") else ""
                await self.alert_admins(
                    f"💳 «{name}»: оплата заканчивается {format_date_ru(due)}{fee}. "
                    f"После оплаты: <code>/paid {client['id']} 1</code>"
                )
                await self.remind_owners(client, due)
            if days_left <= 0 and not self.db.kv_get(base_key + ":due"):
                self.db.kv_set(base_key + ":due", "1")
                await self.alert_admins(
                    f"⏰ «{name}»: срок оплаты {format_date_ru(due)} наступил. "
                    f"Если оплатили: <code>/paid {client['id']} 1</code>"
                )
                await self.remind_owners(client, due)
            overdue = -days_left
            limit = self.settings.auto_pause_overdue_days
            if limit > 0 and overdue >= limit:
                await self.remind_owners(client, due, texts.BILLING_PAUSED_OWNER)
                self.db.update_client(client["id"], status="paused", status_reason="не оплачено")
                await self.stop_client(client["id"])
                await self.alert_admins(
                    f"⏸ «{name}»: бот остановлен — оплата просрочена на {overdue} дн. "
                    f"После оплаты: <code>/paid {client['id']} 1</code> (бот запустится сам)"
                )

    async def remind_owners(self, client: dict[str, Any], due: date, template: str = texts.BILLING_REMINDER_OWNER) -> None:
        running = self.clients.get(client["id"])
        if not running:
            return
        payment = f"\n\n{self.settings.payment_info}" if self.settings.payment_info else ""
        text = template.format(name=client["name"], date=format_date_ru(due), payment=payment)
        for owner in self.db.list_owners(client["id"]):
            with contextlib.suppress(TelegramError, httpx.HTTPError):
                await running.engine.bot.send_message(owner["chat_id"], text)
