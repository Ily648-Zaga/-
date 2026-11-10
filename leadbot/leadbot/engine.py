"""Логика бота одного клиента (компании): ответы покупателям, сбор заявок, команды владельца."""

from __future__ import annotations

import csv
import html
import io
import json
import logging
import re
import secrets
from datetime import timedelta
from typing import Any

from . import texts
from .config import Settings
from .db import Database
from .llm import LLM, LLMError
from .notify import LeadDelivery, lead_keyboard, local_time
from .telegram import Bot, TelegramError, reply_keyboard
from .utils import (
    WEEKDAYS_RU,
    clean_ai_text,
    days_ago_iso,
    extract_phone,
    format_date_ru,
    format_phone,
    iso,
    kb_search,
    local_now,
    local_today,
    normalize_phone,
    parse_iso,
    remove_phones,
    split_text,
    utcnow,
)

log = logging.getLogger(__name__)

LEAD_MERGE_MINUTES = 30
OWNER_MAX_ATTEMPTS = 5
OWNER_LOCK_MINUTES = 60
OWNER_COMMANDS = [
    ("leads", "Последние заявки"),
    ("export", "Все заявки файлом"),
    ("stats", "Статистика"),
    ("help", "Помощь"),
]
_MARKER = re.compile(r"\[ЗАЯВКА\]\s*(\{.*\})?", re.DOTALL)


def parse_lead_marker(raw: str) -> tuple[str, dict[str, Any] | None]:
    """Отделяет служебную строку [ЗАЯВКА] {...} от ответа нейросети."""
    match = _MARKER.search(raw or "")
    if not match:
        return raw or "", None
    visible = (raw[: match.start()] + raw[match.end():]).strip()
    payload: dict[str, Any] | None = None
    blob = match.group(1)
    if blob:
        try:
            payload = json.loads(blob)
        except json.JSONDecodeError:
            phone = extract_phone(blob)
            payload = {"phone": phone} if phone else None
    if payload is not None and not isinstance(payload, dict):
        payload = None
    return visible, payload


def _str(value: Any, limit: int = 500) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in {"пусто", "нет", "-", "null", "none", "неизвестно"}:
        return None
    return s[:limit]


_NOT_NAMES = {
    "да", "нет", "ок", "окей", "ok", "хорошо", "спасибо", "привет", "здравствуйте", "добрый день",
    "понятно", "ясно", "ага", "угу", "жду", "ладно", "отлично", "супер",
}


def looks_like_name(text: str) -> bool:
    text = text.strip()
    if not text or len(text) > 40 or "?" in text or text.startswith("/"):
        return False
    if text.lower().strip(" !.,") in _NOT_NAMES:
        return False
    words = text.split()
    return 1 <= len(words) <= 3 and not any(ch.isdigit() for ch in text)


class ClientEngine:
    def __init__(
        self,
        client_id: int,
        bot: Bot,
        db: Database,
        llm: LLM,
        settings: Settings,
        delivery: LeadDelivery,
    ):
        self.client_id = client_id
        self.bot = bot
        self.db = db
        self.llm = llm
        self.settings = settings
        self.delivery = delivery

    # ================================================================ вход

    async def handle(self, update: dict[str, Any]) -> None:
        client = self.db.get_client(self.client_id)
        if not client or client["status"] != "active":
            return
        if "callback_query" in update:
            await self.on_callback(client, update["callback_query"])
            return
        msg = update.get("message")
        if not msg or (msg.get("chat") or {}).get("type") != "private":
            return
        await self.on_message(client, msg)

    async def on_message(self, client: dict[str, Any], msg: dict[str, Any]) -> None:
        chat_id = int(msg["chat"]["id"])
        user = msg.get("from") or {}
        text = (msg.get("text") or msg.get("caption") or "").strip()
        contact = msg.get("contact")
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

        if command == "/owner":
            await self.owner_login(client, chat_id, user, text)
            return

        if self.db.is_owner(self.client_id, chat_id):
            if msg.get("reply_to_message") and text and await self.owner_reply(client, chat_id, msg):
                return
            if command in {"/leads", "/export", "/stats", "/help", "/owner_off"}:
                await self.owner_command(client, chat_id, command)
                return

        state, data = self.db.get_session(self.client_id, chat_id)

        if command == "/start":
            self.db.save_session(self.client_id, chat_id, "idle", self._keep_profile(data))
            await self.send_greeting(client, chat_id)
            return
        if command == "/cancel" or text == texts.BTN_CANCEL:
            self.db.save_session(self.client_id, chat_id, "idle", self._keep_profile(data))
            reply = texts.CONSENT_DECLINED if state == "await_consent" else texts.FORM_CANCELLED
            await self.send(chat_id, reply, self.main_menu(client))
            return
        if command == "/lead" or text == texts.BTN_LEAD:
            await self.start_form(client, chat_id, user, data)
            return
        if text == texts.BTN_CONTACTS:
            await self.send(chat_id, client.get("contacts") or texts.NO_CONTACTS, self.main_menu(client))
            return
        if state == "await_consent":
            if text == texts.BTN_AGREE:
                await self.accept_consent(client, chat_id, user, data)
                return
            data.pop("pending", None)
            state = "idle"
            self.db.save_session(self.client_id, chat_id, state, data)
        if command and not state.startswith("form_"):
            # любая другая команда (/help, /menu, опечатки) — просто показываем приветствие и меню
            await self.send_greeting(client, chat_id)
            return

        if state.startswith("form_"):
            await self.form_step(client, chat_id, user, state, data, text, contact)
            return

        if contact and contact.get("phone_number"):
            phone = normalize_phone(contact["phone_number"]) or contact["phone_number"]
            if contact.get("first_name") and not data.get("name"):
                data["name"] = contact["first_name"]
            await self.capture_phone(client, chat_id, user, data, phone, "")
            return

        if not text:
            await self.send(chat_id, texts.ONLY_TEXT, self.main_menu(client))
            return

        if state == "await_name" and looks_like_name(text):
            await self.save_name(client, chat_id, user, data, text)
            return
        if state != "idle":
            state = "idle"
            self.db.save_session(self.client_id, chat_id, state, data)

        phone = extract_phone(text)
        if phone:
            await self.capture_phone(client, chat_id, user, data, phone, text)
            return

        await self.answer_question(client, chat_id, user, data, text)

    # ================================================================ вспомогательное

    @staticmethod
    def _keep_profile(data: dict[str, Any]) -> dict[str, Any]:
        keep = {"name", "phone", "consent_at", "owner_attempts", "owner_locked_until"}
        return {k: v for k, v in data.items() if k in keep}

    def main_menu(self, client: dict[str, Any]) -> dict:
        rows: list[list[str | dict]] = [[texts.BTN_LEAD]]
        if client.get("contacts"):
            rows.append([texts.BTN_CONTACTS])
        return reply_keyboard(rows)

    async def send(self, chat_id: int, text: str, keyboard: dict | None = None, parse_mode: str | None = None) -> bool:
        parts = split_text(text)
        try:
            for i, part in enumerate(parts):
                await self.bot.send_message(
                    chat_id, part, reply_markup=keyboard if i == len(parts) - 1 else None, parse_mode=parse_mode
                )
            return True
        except TelegramError as err:
            if err.blocked:
                log.info("Пользователь %s заблокировал бота клиента %s", chat_id, self.client_id)
                return False
            raise

    async def typing(self, chat_id: int) -> None:
        try:
            await self.bot.call("sendChatAction", chat_id=chat_id, action="typing")
        except TelegramError:
            pass

    async def send_greeting(self, client: dict[str, Any], chat_id: int) -> None:
        greeting = client.get("greeting") or texts.DEFAULT_GREETING.format(name=client["name"])
        await self.send(chat_id, greeting, self.main_menu(client))
        if self.db.is_owner(self.client_id, chat_id):
            await self.send(chat_id, "Вы владелец этого бота. Команды: /leads /export /stats /help")

    def _today(self) -> str:
        return local_today(self.settings.timezone).isoformat()

    # ================================================================ заявки

    async def save_lead(
        self, client: dict[str, Any], chat_id: int, user: dict[str, Any], fields: dict[str, Any], source: str
    ) -> tuple[int, bool]:
        """Создаёт заявку или дополняет свежую заявку этого же клиента (чтобы не было дублей)."""
        fields = {k: v for k, v in fields.items() if v}
        recent = self.db.recent_lead_for_chat(self.client_id, chat_id, LEAD_MERGE_MINUTES)
        if recent and (not fields.get("phone") or not recent.get("phone") or recent["phone"] == fields["phone"]):
            changes = {k: v for k, v in fields.items() if v != recent.get(k)}
            if changes:
                self.db.update_lead(recent["id"], **changes)
                await self.delivery.deliver(self.bot, client, recent["id"], updated=True)
            return recent["id"], False
        lead_id = self.db.create_lead(
            client_id=self.client_id,
            chat_id=chat_id,
            source=source,
            tg_username=user.get("username"),
            tg_name=" ".join(p for p in (user.get("first_name"), user.get("last_name")) if p) or None,
            **fields,
        )
        await self.delivery.deliver(self.bot, client, lead_id)
        return lead_id, True

    def _context_summary(self, chat_id: int, current: str) -> str | None:
        prior = [m["text"] for m in self.db.recent_messages(self.client_id, chat_id, 6) if m["role"] == "user"]
        parts = prior[-3:]
        rest = remove_phones(current)
        if rest:
            parts.append(rest)
        summary = " / ".join(p.strip() for p in parts if p.strip())
        return summary[:500] or None

    # ================================================================ согласие на обработку данных

    @staticmethod
    def needs_consent(client: dict[str, Any], data: dict[str, Any]) -> bool:
        return bool(client.get("explicit_consent")) and not data.get("consent_at")

    async def ask_consent(self, client: dict[str, Any], chat_id: int, data: dict[str, Any], pending: dict[str, Any]) -> None:
        data["pending"] = pending
        self.db.save_session(self.client_id, chat_id, "await_consent", data)
        link = f": {client['privacy_url']}" if client.get("privacy_url") else ""
        kb = reply_keyboard([[texts.BTN_AGREE], [texts.BTN_CANCEL]])
        await self.send(chat_id, texts.CONSENT_ASK.format(link=link), kb)

    async def accept_consent(self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any]) -> None:
        data["consent_at"] = iso(utcnow())
        pending = data.pop("pending", None) or {}
        self.db.save_session(self.client_id, chat_id, "idle", data)
        if pending.get("kind") == "phone" and pending.get("phone"):
            await self.capture_phone(client, chat_id, user, data, pending["phone"], pending.get("text") or "")
        else:
            await self.start_form(client, chat_id, user, data)

    async def capture_phone(
        self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any], phone: str, text: str
    ) -> None:
        if self.needs_consent(client, data):
            await self.ask_consent(client, chat_id, data, {"kind": "phone", "phone": phone, "text": text[:1000]})
            return
        fields = {"phone": phone, "name": data.get("name"), "request": self._context_summary(chat_id, text)}
        if text:
            self.db.add_message(self.client_id, chat_id, "user", remove_phones(text) or "[номер телефона]")
        lead_id, _ = await self.save_lead(client, chat_id, user, fields, "phone")
        data["phone"] = phone
        if data.get("name"):
            self.db.save_session(self.client_id, chat_id, "idle", data)
            await self.send(chat_id, texts.PHONE_CAPTURED.format(phone=format_phone(phone)), self.main_menu(client))
        else:
            data["await_name_lead"] = lead_id
            self.db.save_session(self.client_id, chat_id, "await_name", data)
            await self.send(
                chat_id, texts.PHONE_CAPTURED_ASK_NAME.format(phone=format_phone(phone)), self.main_menu(client)
            )

    async def save_name(
        self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any], name: str
    ) -> None:
        lead_id = data.pop("await_name_lead", None)
        data["name"] = name.strip()
        self.db.save_session(self.client_id, chat_id, "idle", data)
        lead = self.db.get_lead(int(lead_id)) if lead_id else None
        if lead and lead["client_id"] == self.client_id and not lead.get("name"):
            self.db.update_lead(lead["id"], name=data["name"])
            await self.delivery.deliver(self.bot, client, lead["id"], updated=True)
        await self.send(chat_id, f"Спасибо, {data['name']}! Менеджер свяжется с вами.", self.main_menu(client))

    # ================================================================ форма заявки

    def _consent(self, client: dict[str, Any]) -> str:
        if client.get("privacy_url"):
            return texts.CONSENT_WITH_LINK.format(url=client["privacy_url"])
        return texts.CONSENT

    async def start_form(self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any]) -> None:
        data = self._keep_profile(data)
        if self.needs_consent(client, data):
            await self.ask_consent(client, chat_id, data, {"kind": "form"})
            return
        data["form"] = {"name": data.get("name"), "phone": data.get("phone")}
        intro = None if client.get("explicit_consent") else self._consent(client)
        await self.ask_next(client, chat_id, user, data, intro=intro)

    def _next_state(self, form: dict[str, Any]) -> str:
        if not form.get("name"):
            return "form_name"
        if not form.get("phone"):
            return "form_phone"
        if "request" not in form:
            return "form_request"
        if "time" not in form:
            return "form_time"
        return "done"

    async def ask_next(
        self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any], intro: str | None = None
    ) -> None:
        state = self._next_state(data["form"])
        if state == "done":
            await self.finish_form(client, chat_id, user, data)
            return
        self.db.save_session(self.client_id, chat_id, state, data)
        prefix = f"{intro}\n\n" if intro else ""
        if state == "form_name":
            rows: list[list[str | dict]] = []
            if user.get("first_name"):
                rows.append([user["first_name"][:40]])
            rows.append([texts.BTN_CANCEL])
            await self.send(chat_id, prefix + texts.FORM_ASK_NAME, reply_keyboard(rows))
        elif state == "form_phone":
            kb = reply_keyboard([[{"text": texts.BTN_SEND_PHONE, "request_contact": True}], [texts.BTN_CANCEL]])
            await self.send(chat_id, prefix + texts.FORM_ASK_PHONE, kb)
        elif state == "form_request":
            await self.send(chat_id, prefix + texts.FORM_ASK_REQUEST, reply_keyboard([[texts.BTN_SKIP], [texts.BTN_CANCEL]]))
        elif state == "form_time":
            kb = reply_keyboard([[texts.BTN_ASAP, texts.BTN_SKIP], [texts.BTN_CANCEL]])
            await self.send(chat_id, prefix + texts.FORM_ASK_TIME, kb)

    async def form_step(
        self,
        client: dict[str, Any],
        chat_id: int,
        user: dict[str, Any],
        state: str,
        data: dict[str, Any],
        text: str,
        contact: dict[str, Any] | None,
    ) -> None:
        form = data.setdefault("form", {})
        if text.startswith("/"):
            # команда посреди формы — повторяем текущий вопрос (выйти можно кнопкой «Отменить»)
            await self.ask_next(client, chat_id, user, data)
            return
        if state == "form_name":
            if not text:
                await self.ask_next(client, chat_id, user, data)
                return
            if len(text) > 60:
                await self.send(chat_id, texts.FORM_NAME_TOO_LONG)
                return
            form["name"] = text
            data["name"] = text
        elif state == "form_phone":
            phone = None
            if contact and contact.get("phone_number"):
                phone = normalize_phone(contact["phone_number"]) or contact["phone_number"]
            elif text:
                phone = normalize_phone(text) or extract_phone(text)
            if not phone:
                await self.send(chat_id, texts.FORM_BAD_PHONE)
                return
            form["phone"] = phone
            data["phone"] = phone
        elif state == "form_request":
            if not text and not contact:
                await self.ask_next(client, chat_id, user, data)
                return
            form["request"] = None if text == texts.BTN_SKIP else text[:1000]
        elif state == "form_time":
            if not text:
                await self.ask_next(client, chat_id, user, data)
                return
            if text == texts.BTN_SKIP:
                form["time"] = None
            elif text == texts.BTN_ASAP:
                form["time"] = "как можно скорее"
            else:
                form["time"] = text[:200]
        await self.ask_next(client, chat_id, user, data)

    async def finish_form(self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any]) -> None:
        form = data.pop("form", {})
        fields = {
            "name": form.get("name"),
            "phone": form.get("phone"),
            "request": form.get("request"),
            "preferred_time": form.get("time"),
        }
        await self.save_lead(client, chat_id, user, fields, "form")
        self.db.save_session(self.client_id, chat_id, "idle", data)
        await self.send(
            chat_id,
            texts.FORM_DONE.format(name=form.get("name") or "", phone=format_phone(form.get("phone") or "")),
            self.main_menu(client),
        )

    # ================================================================ вопросы и нейросеть

    def ai_available(self, client: dict[str, Any], chat_id: int) -> bool:
        if not client.get("ai_enabled") or getattr(self.llm, "name", "none") == "none":
            return False
        today = self._today()
        if self.db.user_ai_calls(self.client_id, chat_id, today) >= self.settings.ai_per_user_per_day:
            return False
        limit = client.get("ai_monthly_limit") or self.settings.ai_per_client_per_month
        return self.db.client_ai_calls(self.client_id, today[:7]) < limit

    def build_system_prompt(self, client: dict[str, Any]) -> str:
        now = local_now(self.settings.timezone)
        knowledge = (client.get("knowledge") or "").strip()[: self.settings.knowledge_max_chars]
        return texts.SYSTEM_PROMPT.format(
            name=client["name"],
            today=format_date_ru(now.date()),
            weekday=WEEKDAYS_RU[now.weekday()],
            knowledge=knowledge or "(информация не заполнена — на все вопросы предлагай оставить заявку)",
        )

    def build_history(self, chat_id: int) -> list[dict[str, str]]:
        rows = self.db.recent_messages(self.client_id, chat_id, self.settings.history_turns * 2)
        history: list[dict[str, str]] = []
        for row in rows:
            role = "user" if row["role"] == "user" else "assistant"
            if history and history[-1]["role"] == role:
                history[-1]["text"] += "\n" + row["text"]
            else:
                history.append({"role": role, "text": row["text"]})
        while history and history[0]["role"] != "user":
            history.pop(0)
        return history

    async def generate(self, client: dict[str, Any], chat_id: int, question: str) -> tuple[str, dict[str, Any] | None]:
        """Ответ на вопрос: через нейросеть или, если её нет, поиском по информации о компании."""
        if self.ai_available(client, chat_id):
            await self.typing(chat_id)
            try:
                raw = await self.llm.complete(
                    self.build_system_prompt(client), self.build_history(chat_id), self.settings.llm_max_tokens
                )
                self.db.add_ai_call(self.client_id, chat_id, self._today())
                visible, marker = parse_lead_marker(raw)
                visible = clean_ai_text(visible)
                if visible:
                    return visible, marker
                if marker:
                    return texts.AI_LEAD_ONLY, marker
            except LLMError as err:
                log.warning("Клиент %s: ошибка нейросети: %s", self.client_id, err)
        else:
            await self._maybe_alert_limit(client)
        lines = kb_search(client.get("knowledge") or "", question)
        if lines:
            return texts.KB_FOUND.format(lines="\n".join(lines)), None
        return texts.AI_UNAVAILABLE, None

    async def _maybe_alert_limit(self, client: dict[str, Any]) -> None:
        if not client.get("ai_enabled") or getattr(self.llm, "name", "none") == "none":
            return
        month = self._today()[:7]
        limit = client.get("ai_monthly_limit") or self.settings.ai_per_client_per_month
        if self.db.client_ai_calls(self.client_id, month) < limit:
            return
        key = f"limit_alert:{self.client_id}:{month}"
        if self.db.kv_get(key):
            return
        self.db.kv_set(key, "1")
        await self.delivery.admin_alert(
            f"ℹ️ У клиента «{html.escape(client['name'])}» закончился месячный лимит ответов ИИ ({limit}). "
            f"Бот отвечает по базе знаний без нейросети. Поднять лимит: /limit {client['id']} ЧИСЛО"
        )

    async def answer_question(
        self, client: dict[str, Any], chat_id: int, user: dict[str, Any], data: dict[str, Any], text: str
    ) -> None:
        self.db.add_message(self.client_id, chat_id, "user", text[:2000])
        answer, marker = await self.generate(client, chat_id, text)
        self.db.add_message(self.client_id, chat_id, "assistant", answer[:2000])
        if marker:
            phone = normalize_phone(str(marker.get("phone") or ""))
            # принимаем только номер, который клиент сам написал (защита от выдуманных нейросетью номеров)
            if phone and phone == data.get("phone"):
                name = _str(marker.get("name"), 60) or data.get("name")
                fields = {
                    "phone": phone,
                    "name": name,
                    "request": _str(marker.get("request")),
                    "preferred_time": _str(marker.get("time"), 200),
                }
                await self.save_lead(client, chat_id, user, fields, "ai")
                data["phone"] = phone
                if name:
                    data["name"] = name
                self.db.save_session(self.client_id, chat_id, "idle", data)
        await self.send(chat_id, answer, self.main_menu(client))

    # ================================================================ владелец

    async def owner_login(self, client: dict[str, Any], chat_id: int, user: dict[str, Any], text: str) -> None:
        state, data = self.db.get_session(self.client_id, chat_id)
        locked_until = data.get("owner_locked_until")
        if locked_until and parse_iso(locked_until) > utcnow():
            await self.send(chat_id, texts.OWNER_CODE_LOCKED)
            return
        parts = text.split(maxsplit=1)
        code = parts[1].strip() if len(parts) > 1 else ""
        if code and secrets.compare_digest(code, client["owner_code"]):
            name = " ".join(p for p in (user.get("first_name"), user.get("last_name")) if p) or None
            self.db.add_owner(self.client_id, chat_id, name)
            data.pop("owner_attempts", None)
            data.pop("owner_locked_until", None)
            self.db.save_session(self.client_id, chat_id, state, data)
            try:
                await self.bot.set_commands(OWNER_COMMANDS, chat_id=chat_id)
            except TelegramError:
                pass
            await self.send(chat_id, texts.OWNER_CODE_OK.format(name=client["name"]))
            await self.delivery.admin_alert(
                f"✅ К клиенту «{html.escape(client['name'])}» подключился владелец: {html.escape(name or str(chat_id))}"
            )
            return
        attempts = int(data.get("owner_attempts", 0)) + 1
        data["owner_attempts"] = attempts
        if attempts >= OWNER_MAX_ATTEMPTS:
            data["owner_attempts"] = 0
            data["owner_locked_until"] = iso(utcnow() + timedelta(minutes=OWNER_LOCK_MINUTES))
        self.db.save_session(self.client_id, chat_id, state, data)
        await self.send(chat_id, texts.OWNER_CODE_BAD)

    async def owner_reply(self, client: dict[str, Any], chat_id: int, msg: dict[str, Any]) -> bool:
        reply_id = int(msg["reply_to_message"]["message_id"])
        lead_id = self.db.find_notification(self.client_id, chat_id, reply_id)
        if not lead_id:
            return False
        lead = self.db.get_lead(lead_id)
        if not lead:
            return False
        text = (msg.get("text") or "").strip()
        ok = await self.send(int(lead["chat_id"]), texts.MANAGER_MESSAGE.format(text=text))
        if ok:
            self.db.add_message(self.client_id, int(lead["chat_id"]), "assistant", f"[менеджер] {text[:2000]}")
            if lead["status"] == "new":
                self.db.update_lead(lead_id, status="in_work")
        await self.send(chat_id, texts.OWNER_REPLY_SENT if ok else texts.OWNER_REPLY_FAILED)
        return True

    async def owner_command(self, client: dict[str, Any], chat_id: int, command: str) -> None:
        if command == "/help":
            await self.send(chat_id, texts.OWNER_HELP.format(name=client["name"]))
        elif command == "/owner_off":
            self.db.remove_owner(self.client_id, chat_id)
            await self.send(chat_id, texts.OWNER_OFF)
        elif command == "/leads":
            await self.send(chat_id, self.render_leads(10), parse_mode="HTML")
        elif command == "/export":
            leads = self.db.list_leads(self.client_id)
            if not leads:
                await self.send(chat_id, texts.OWNER_NO_LEADS)
                return
            data = self.leads_csv(leads)
            filename = f"zayavki_{local_today(self.settings.timezone).isoformat()}.csv"
            await self.bot.send_document(chat_id, filename, data, caption=f"Все заявки: {len(leads)}")
        elif command == "/stats":
            await self.send(chat_id, self.render_stats(client), parse_mode="HTML")

    def render_leads(self, limit: int) -> str:
        leads = self.db.list_leads(self.client_id, limit)
        if not leads:
            return texts.OWNER_NO_LEADS
        e = html.escape
        lines = [f"<b>Последние заявки ({len(leads)}):</b>", ""]
        for lead in leads:
            head = f"<b>#{lead['id']}</b> · {local_time(lead['created_at'], self.settings.timezone)} · " + texts.LEAD_STATUSES.get(
                lead["status"], lead["status"]
            )
            who = " · ".join(
                x for x in (e(lead.get("name") or ""), e(format_phone(lead.get("phone") or ""))) if x
            )
            req = e((lead.get("request") or "")[:100])
            lines.append(head)
            if who:
                lines.append(who)
            if req:
                lines.append(req)
            lines.append("")
        return "\n".join(lines).strip()

    def leads_csv(self, leads: list[dict[str, Any]]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["№", "Дата", "Статус", "Имя", "Телефон", "Запрос", "Когда удобно", "Telegram", "Источник"])
        for lead in leads:
            writer.writerow(
                [
                    lead["id"],
                    local_time(lead["created_at"], self.settings.timezone),
                    texts.LEAD_STATUSES.get(lead["status"], lead["status"]),
                    lead.get("name") or "",
                    format_phone(lead.get("phone") or ""),
                    lead.get("request") or "",
                    lead.get("preferred_time") or "",
                    f"@{lead['tg_username']}" if lead.get("tg_username") else "",
                    texts.LEAD_SOURCES.get(lead["source"], lead["source"]),
                ]
            )
        # BOM, чтобы Excel правильно открыл русский текст
        return ("﻿" + buf.getvalue()).encode("utf-8")

    def render_stats(self, client: dict[str, Any]) -> str:
        today_start = local_now(self.settings.timezone).replace(hour=0, minute=0, second=0, microsecond=0)
        month = self._today()[:7]
        return "\n".join(
            [
                f"<b>Статистика «{html.escape(client['name'])}»</b>",
                "",
                f"Заявок сегодня: {self.db.count_leads(self.client_id, iso(today_start))}",
                f"Заявок за 7 дней: {self.db.count_leads(self.client_id, days_ago_iso(7))}",
                f"Заявок за 30 дней: {self.db.count_leads(self.client_id, days_ago_iso(30))}",
                f"Клиентов писали за 30 дней: {self.db.count_dialogs(self.client_id, days_ago_iso(30))}",
                f"Ответов ИИ в этом месяце: {self.db.client_ai_calls(self.client_id, month)}",
            ]
        )

    # ================================================================ кнопки

    async def on_callback(self, client: dict[str, Any], cq: dict[str, Any]) -> None:
        data = cq.get("data") or ""
        from_id = int((cq.get("from") or {}).get("id", 0))
        parts = data.split(":")
        if len(parts) != 3 or parts[0] != "lead" or parts[2] not in texts.LEAD_STATUSES:
            await self.bot.answer_callback(cq["id"])
            return
        if not self.db.is_owner(self.client_id, from_id):
            await self.bot.answer_callback(cq["id"], "Нет доступа")
            return
        try:
            lead_id = int(parts[1])
        except ValueError:
            await self.bot.answer_callback(cq["id"])
            return
        lead = self.db.get_lead(lead_id)
        if not lead or lead["client_id"] != self.client_id:
            await self.bot.answer_callback(cq["id"], "Заявка не найдена")
            return
        status = parts[2]
        self.db.update_lead(lead_id, status=status)
        message = cq.get("message") or {}
        if message.get("message_id"):
            try:
                await self.bot.edit_reply_markup(
                    int(message["chat"]["id"]), int(message["message_id"]), lead_keyboard(lead_id, status)
                )
            except TelegramError:
                pass
        await self.bot.answer_callback(cq["id"], f"Заявка #{lead_id}: {texts.LEAD_STATUSES[status]}")
