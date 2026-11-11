"""Админ-бот: панель управления сервисом в Telegram (подключение клиентов, оплата, лимиты)."""

from __future__ import annotations

import html
import logging
import re
import secrets
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .config import Settings
from .db import Database
from .telegram import Bot, TelegramError
from .utils import (
    add_months,
    days_ago_iso,
    format_date_ru,
    iso,
    local_today,
    mask_token,
    new_code,
    parse_date_ru,
    parse_iso,
    utcnow,
)

if TYPE_CHECKING:
    from .supervisor import Supervisor

log = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")
LOGIN_MAX_ATTEMPTS = 5

APP_ROOT = Path(__file__).resolve().parents[1]
DEMO_DIRS = [APP_ROOT / "examples", APP_ROOT / "sales" / "demo"]

ADMIN_COMMANDS = [
    ("new", "Подключить нового клиента"),
    ("demo", "Демо-бот для показа клиентам"),
    ("clients", "Список клиентов"),
    ("stats", "Общая статистика и доход"),
    ("help", "Все команды"),
    ("cancel", "Отменить текущее действие"),
]

HELP = """<b>ИИ-администратор заявок — панель управления</b>

<b>Клиенты</b>
/new — подключить нового клиента (пошагово)
/demo — демо-бот для продаж: готовая информация, заявки приходят вам
/clients — список клиентов
/client N — карточка клиента N
/stats — общая статистика и доход в месяц

<b>Настройка клиента N</b>
/kb N — заменить информацию о компании (прайс, услуги, FAQ)
/contacts N — адрес и контакты (кнопка «Адрес и контакты»)
/greeting N — приветствие
/test N вопрос — проверить, как бот ответит
/ai N on|off — включить/выключить нейросеть
/consent N on|off — спрашивать явное согласие на обработку данных (кнопка «Согласен»)
/limit N число|default — лимит ответов ИИ в месяц
/webhook N адрес|off — отправлять заявки в Google-таблицу/CRM
/privacy N адрес|off — ссылка на политику обработки данных
/token N — заменить токен бота
/code N [new] — код владельца (new — выдать новый)
/owners N [reset] — кто получает заявки

<b>Оплата</b>
/fee N сумма — абонентская плата, ₽ в месяц
/paid N месяцев — продлить оплату (или /paid N ДД.ММ.ГГГГ)
/pause N, /resume N — остановить или запустить бота
/delete N ДА — удалить клиента и все его данные

/cancel — отменить текущее действие"""


def _e(value: Any) -> str:
    return html.escape(str(value)) if value is not None else ""


def _decode_text_file(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def list_demos() -> list[Path]:
    files: list[Path] = []
    for folder in DEMO_DIRS:
        if folder.is_dir():
            files += sorted(folder.glob("*.txt"))
    return files


def demo_title(path: Path) -> str:
    """Название компании из первой содержательной строки демо-файла."""
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.upper().startswith("ДЕМО"):
            continue
        return line.split(" — ")[0].strip().rstrip(".")[:80]
    return path.stem


def demo_contacts(knowledge: str) -> str | None:
    keys = ("адрес", "телефон", "часы работы", "сайт")
    lines = [l.strip() for l in knowledge.splitlines() if l.strip().lower().startswith(keys)]
    return "\n".join(lines[:5]) or None


class AdminBot:
    def __init__(self, bot: Bot, db: Database, settings: Settings, supervisor: "Supervisor"):
        self.bot = bot
        self.db = db
        self.settings = settings
        self.sup = supervisor

    # ================================================================ вход

    def is_admin(self, chat_id: int) -> bool:
        return chat_id in self.settings.admin_ids or self.db.is_admin(chat_id)

    async def reply(self, chat_id: int, text: str) -> None:
        from .utils import split_text

        for part in split_text(text):
            await self.bot.send_message(chat_id, part, parse_mode="HTML")

    async def handle(self, update: dict[str, Any]) -> None:
        msg = update.get("message")
        if not msg or (msg.get("chat") or {}).get("type") != "private":
            if "callback_query" in update:
                await self.bot.answer_callback(update["callback_query"]["id"])
            return
        chat_id = int(msg["chat"]["id"])
        text = (msg.get("text") or msg.get("caption") or "").strip()
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        args = text.split()[1:] if command else []

        if command == "/login":
            await self.login(chat_id, args)
            return
        if not self.is_admin(chat_id):
            await self.bot.send_message(
                chat_id, "Это служебный бот. Если вы администратор, отправьте /login ПАРОЛЬ (пароль в файле .env)."
            )
            return

        state, data = self.db.get_admin_session(chat_id)
        if command == "/cancel":
            self.db.save_admin_session(chat_id, "idle", {})
            await self.reply(chat_id, "Отменено.")
            return
        if state != "idle" and (not command or command in {"/done", "/skip"}):
            await self.wizard(chat_id, state, data, msg, text, command)
            return

        handlers = {
            "/start": self.cmd_help,
            "/help": self.cmd_help,
            "/new": self.cmd_new,
            "/demo": self.cmd_demo,
            "/clients": self.cmd_clients,
            "/client": self.cmd_client,
            "/stats": self.cmd_stats,
            "/kb": self.cmd_kb,
            "/contacts": self.cmd_contacts,
            "/greeting": self.cmd_greeting,
            "/test": self.cmd_test,
            "/ai": self.cmd_ai,
            "/consent": self.cmd_consent,
            "/limit": self.cmd_limit,
            "/webhook": self.cmd_webhook,
            "/privacy": self.cmd_privacy,
            "/token": self.cmd_token,
            "/code": self.cmd_code,
            "/owners": self.cmd_owners,
            "/fee": self.cmd_fee,
            "/paid": self.cmd_paid,
            "/pause": self.cmd_pause,
            "/resume": self.cmd_resume,
            "/delete": self.cmd_delete,
        }
        handler = handlers.get(command)
        if handler:
            if state != "idle":
                self.db.save_admin_session(chat_id, "idle", {})
            await handler(chat_id, args, text)
        else:
            await self.reply(chat_id, "Не понял команду. /help — список команд.")

    async def login(self, chat_id: int, args: list[str]) -> None:
        key = f"login_attempts:{chat_id}"
        attempts = int(self.db.kv_get(key) or 0)
        lock_key = f"login_locked:{chat_id}"
        locked = self.db.kv_get(lock_key)
        if locked and parse_iso(locked) > utcnow():
            await self.bot.send_message(chat_id, "Слишком много попыток. Попробуйте через час.")
            return
        password = self.settings.admin_password
        if password and args and secrets.compare_digest(args[0], password):
            self.db.add_admin(chat_id)
            self.db.kv_set(key, "0")
            try:
                await self.bot.set_commands(ADMIN_COMMANDS, chat_id=chat_id)
            except TelegramError:
                pass
            await self.reply(chat_id, "✅ Вы вошли как администратор.\n\n" + HELP)
            return
        attempts += 1
        self.db.kv_set(key, str(attempts))
        if attempts >= LOGIN_MAX_ATTEMPTS:
            self.db.kv_set(key, "0")
            self.db.kv_set(lock_key, iso(utcnow() + timedelta(hours=1)))
        await self.bot.send_message(chat_id, "Неверный пароль.")

    # ================================================================ общий разбор аргументов

    async def _client_arg(self, chat_id: int, args: list[str]) -> dict[str, Any] | None:
        if not args or not args[0].isdigit():
            await self.reply(chat_id, "Укажите номер клиента, например: <code>/client 1</code>. Список: /clients")
            return None
        client = self.db.get_client(int(args[0]))
        if not client:
            await self.reply(chat_id, f"Клиента №{_e(args[0])} нет. Список: /clients")
            return None
        return client

    def _paid_label(self, client: dict[str, Any]) -> str:
        if not client.get("paid_until"):
            return "не указано"
        due = date.fromisoformat(client["paid_until"])
        days = (due - local_today(self.settings.timezone)).days
        if days < 0:
            return f"{format_date_ru(due)} (просрочено на {-days} дн.)"
        return f"{format_date_ru(due)} (осталось {days} дн.)"

    # ================================================================ команды

    async def cmd_help(self, chat_id: int, args: list[str], text: str) -> None:
        await self.reply(chat_id, HELP)

    async def cmd_new(self, chat_id: int, args: list[str], text: str) -> None:
        self.db.save_admin_session(chat_id, "new_name", {})
        await self.reply(
            chat_id,
            "<b>Новый клиент. Шаг 1 из 5.</b>\nНапишите название компании (как его увидят покупатели), "
            "например: <i>Стоматология «Улыбка»</i>.\n\n/cancel — отменить",
        )

    async def cmd_demo(self, chat_id: int, args: list[str], text: str) -> None:
        demos = list_demos()
        if not demos:
            await self.reply(chat_id, "Демо-файлы не найдены в папках examples и sales/demo.")
            return
        if not args or not args[0].isdigit() or not 1 <= int(args[0]) <= len(demos):
            lines = ["<b>Демо-боты для показа клиентам</b>", "Выберите информацию, с которой создать бота:", ""]
            for i, path in enumerate(demos, 1):
                where = "пример" if path.parent.name == "examples" else "компания из списка"
                lines.append(f"{i}. {_e(demo_title(path))} <i>({where})</i>")
            lines += ["", "Отправьте, например, <code>/demo 1</code>. Понадобится токен нового бота от @BotFather."]
            await self.reply(chat_id, "\n".join(lines))
            return
        path = demos[int(args[0]) - 1]
        self.db.save_admin_session(chat_id, "demo_token", {"demo_file": str(path)})
        await self.reply(
            chat_id,
            f"Демо «{_e(demo_title(path))}». Пришлите токен бота, которого вы создали для показа "
            "(@BotFather → /newbot). /cancel — отменить.",
        )

    async def _create_demo(self, chat_id: int, data: dict[str, Any], token: str, username: str | None) -> None:
        path = Path(data["demo_file"])
        knowledge = path.read_text(encoding="utf-8")
        title = demo_title(path)
        name = title if "демо" in title.lower() else f"{title} (демо)"
        client_id = self.db.create_client(
            name=name,
            bot_token=token,
            bot_username=username,
            knowledge=knowledge,
            contacts=demo_contacts(knowledge),
            owner_code=new_code(),
            paid_until=(local_today(self.settings.timezone) + timedelta(days=3650)).isoformat(),
        )
        self.db.update_client(client_id, notes="демо")
        self.db.add_owner(client_id, chat_id, "администратор")
        self.db.save_admin_session(chat_id, "idle", {})
        error = await self.sup.start_client(client_id)
        lines = [
            f"🎉 <b>Демо-бот №{client_id} «{_e(name)}» готов.</b>",
            "",
            f"1. Откройте @{_e(username)} и нажмите «Запустить» — иначе бот не сможет присылать вам заявки.",
            "2. Напишите ему как клиент: «Сколько стоит…?», потом нажмите «Оставить заявку».",
            "3. Заявка придёт вам в этот демо-бот. Ссылку на него можно давать компаниям: "
            f"https://t.me/{_e(username)}",
            "",
            f"Проверить ответы: <code>/test {client_id} ваш вопрос</code>",
        ]
        if error:
            lines.append(f"⚠️ Бот не запустился: {_e(error)}")
        await self.reply(chat_id, "\n".join(lines))

    async def cmd_clients(self, chat_id: int, args: list[str], text: str) -> None:
        clients = self.db.list_clients()
        if not clients:
            await self.reply(chat_id, "Клиентов пока нет. Подключите первого: /new")
            return
        since = days_ago_iso(30)
        lines = [f"<b>Клиенты ({len(clients)}):</b>", ""]
        for c in clients:
            icon = "🟢" if c["status"] == "active" and self.sup.is_running(c["id"]) else ("⏸" if c["status"] == "paused" else "🔴")
            fee = f"{c['monthly_fee']} ₽/мес" if c.get("monthly_fee") else "плата не указана"
            owners = len(self.db.list_owners(c["id"]))
            lines.append(
                f"{icon} <b>{c['id']}. {_e(c['name'])}</b> @{_e(c.get('bot_username') or '?')}\n"
                f"   оплата до: {self._paid_label(c)} · {fee}\n"
                f"   заявок за 30 дн.: {self.db.count_leads(c['id'], since)} · владельцев: {owners}"
            )
        await self.reply(chat_id, "\n".join(lines))

    async def cmd_client(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        month = local_today(self.settings.timezone).isoformat()[:7]
        limit = c.get("ai_monthly_limit") or self.settings.ai_per_client_per_month
        owners = self.db.list_owners(c["id"])
        status = {"active": "работает", "paused": "остановлен"}.get(c["status"], c["status"])
        if c["status"] == "active" and not self.sup.is_running(c["id"]):
            status = "должен работать, но не запущен (проверьте токен: /token)"
        if c.get("status_reason"):
            status += f" ({_e(c['status_reason'])})"
        kb_len = len(c.get("knowledge") or "")
        lines = [
            f"<b>{c['id']}. {_e(c['name'])}</b>",
            f"Бот: @{_e(c.get('bot_username') or '?')} (токен {_e(mask_token(c['bot_token']))})",
            f"Статус: {status}",
            f"Оплата до: {self._paid_label(c)}",
            f"Абонплата: {c['monthly_fee']} ₽/мес" if c.get("monthly_fee") else "Абонплата: не указана (/fee)",
            "",
            f"Информация о компании: {kb_len} символов" + (" ⚠️ пусто, заполните: /kb " + str(c["id"]) if not kb_len else ""),
            f"Контакты: {'есть' if c.get('contacts') else 'нет'} · приветствие: {'своё' if c.get('greeting') else 'стандартное'}",
            f"ИИ: {'включён' if c['ai_enabled'] else 'выключен'} · ответов в этом месяце: "
            f"{self.db.client_ai_calls(c['id'], month)} из {limit}",
            f"Вебхук: {_e(c.get('webhook_url') or 'нет')}",
            f"Политика ПДн: {_e(c.get('privacy_url') or 'нет')} · явное согласие: {'да' if c.get('explicit_consent') else 'нет'}",
            "",
            f"Заявок за 30 дней: {self.db.count_leads(c['id'], days_ago_iso(30))}",
            f"Владельцев подключено: {len(owners)}" + (" ⚠️ заявки некому получать!" if not owners else ""),
            f"Код владельца: <code>{_e(c['owner_code'])}</code>",
        ]
        if kb_len > self.settings.knowledge_max_chars:
            lines.append(
                f"⚠️ Информация длиннее {self.settings.knowledge_max_chars} символов — нейросеть увидит только начало."
            )
        await self.reply(chat_id, "\n".join(lines))

    async def cmd_stats(self, chat_id: int, args: list[str], text: str) -> None:
        clients = self.db.list_clients()
        active = [c for c in clients if c["status"] == "active"]
        mrr = sum(int(c.get("monthly_fee") or 0) for c in active)
        today = local_today(self.settings.timezone)
        overdue = [c for c in active if c.get("paid_until") and date.fromisoformat(c["paid_until"]) < today]
        month = today.isoformat()[:7]
        lines = [
            "<b>Общая статистика</b>",
            "",
            f"Клиентов: {len(clients)} (работают: {len(active)})",
            f"💰 Доход в месяц (абонплата активных): <b>{mrr} ₽</b>",
            f"Просрочили оплату: {len(overdue)}" + (": " + ", ".join(_e(c["name"]) for c in overdue) if overdue else ""),
            f"Заявок за 30 дней: {self.db.count_leads(None, days_ago_iso(30))}",
            f"Ответов ИИ в этом месяце: {self.db.client_ai_calls(None, month)}",
            f"Нейросеть: {self.settings.llm_provider if self.settings.ai_configured else 'не подключена'}",
        ]
        await self.reply(chat_id, "\n".join(lines))

    async def cmd_kb(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.save_admin_session(chat_id, "edit_kb", {"client_id": c["id"], "kb": []})
        await self.reply(
            chat_id,
            f"Пришлите новую информацию о «{_e(c['name'])}»: услуги, цены, адрес, часы работы, частые вопросы.\n"
            "Можно несколькими сообщениями или файлом .txt. Когда закончите — /done.\n"
            "Старая информация будет заменена. /cancel — отменить.",
        )

    async def cmd_contacts(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.save_admin_session(chat_id, "edit_contacts", {"client_id": c["id"]})
        await self.reply(
            chat_id,
            "Пришлите текст для кнопки «Адрес и контакты» (адрес, телефон, часы работы, как добраться).\n"
            "Отправьте <code>-</code>, чтобы убрать кнопку.",
        )

    async def cmd_greeting(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.save_admin_session(chat_id, "edit_greeting", {"client_id": c["id"]})
        await self.reply(chat_id, "Пришлите текст приветствия. Отправьте <code>-</code>, чтобы вернуть стандартное.")

    async def cmd_test(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        question = text.split(maxsplit=2)[2] if len(text.split(maxsplit=2)) > 2 else ""
        if not question:
            await self.reply(chat_id, "Напишите вопрос после номера: <code>/test 1 Сколько стоит чистка?</code>")
            return
        answer = await self.sup.preview_answer(c["id"], question)
        await self.reply(chat_id, f"<b>Вопрос:</b> {_e(question)}\n\n<b>Ответ бота:</b>\n{_e(answer)}")

    async def cmd_ai(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2 or args[1].lower() not in {"on", "off"}:
            await self.reply(chat_id, "Используйте: <code>/ai N on</code> или <code>/ai N off</code>")
            return
        self.db.update_client(c["id"], ai_enabled=1 if args[1].lower() == "on" else 0)
        await self.reply(chat_id, f"ИИ для «{_e(c['name'])}»: {'включён' if args[1].lower() == 'on' else 'выключен'}.")

    async def cmd_consent(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2 or args[1].lower() not in {"on", "off"}:
            await self.reply(chat_id, "Используйте: <code>/consent N on</code> или <code>/consent N off</code>")
            return
        on = args[1].lower() == "on"
        self.db.update_client(c["id"], explicit_consent=1 if on else 0)
        hint = "" if c.get("privacy_url") or not on else f"\nДобавьте ссылку на текст согласия: /privacy {c['id']} https://…"
        await self.reply(
            chat_id,
            f"Явное согласие для «{_e(c['name'])}»: {'включено' if on else 'выключено (только уведомление в форме)'}." + hint,
        )

    async def cmd_limit(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2 or not (args[1].isdigit() or args[1].lower() == "default"):
            await self.reply(chat_id, "Используйте: <code>/limit N 5000</code> или <code>/limit N default</code>")
            return
        value = None if args[1].lower() == "default" else int(args[1])
        self.db.update_client(c["id"], ai_monthly_limit=value)
        shown = value if value is not None else f"по умолчанию ({self.settings.ai_per_client_per_month})"
        await self.reply(chat_id, f"Лимит ответов ИИ в месяц для «{_e(c['name'])}»: {shown}.")

    async def cmd_webhook(self, chat_id: int, args: list[str], text: str) -> None:
        await self._url_setting(chat_id, args, "webhook_url", "Вебхук")

    async def cmd_privacy(self, chat_id: int, args: list[str], text: str) -> None:
        await self._url_setting(chat_id, args, "privacy_url", "Ссылка на политику")

    async def _url_setting(self, chat_id: int, args: list[str], field: str, title: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2:
            await self.reply(chat_id, f"Используйте: <code>/{field.split('_')[0]} N https://...</code> или <code>off</code>")
            return
        value = args[1]
        if value.lower() == "off":
            self.db.update_client(c["id"], **{field: None})
            await self.reply(chat_id, f"{title} для «{_e(c['name'])}» отключён(а).")
            return
        if not value.startswith("https://"):
            await self.reply(chat_id, "Адрес должен начинаться с https://")
            return
        self.db.update_client(c["id"], **{field: value})
        await self.reply(chat_id, f"{title} для «{_e(c['name'])}» сохранён(а).")

    async def cmd_token(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.save_admin_session(chat_id, "edit_token", {"client_id": c["id"]})
        await self.reply(chat_id, "Пришлите новый токен бота (его выдаёт @BotFather).")

    async def cmd_code(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        code = c["owner_code"]
        if len(args) > 1 and args[1].lower() == "new":
            code = new_code()
            self.db.update_client(c["id"], owner_code=code)
        await self.reply(chat_id, self._owner_instructions(c, code))

    async def cmd_owners(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) > 1 and args[1].lower() == "reset":
            self.db.remove_all_owners(c["id"])
            await self.reply(chat_id, "Все владельцы отключены. Чтобы подключить заново, выдайте новый код: "
                             f"<code>/code {c['id']} new</code>")
            return
        owners = self.db.list_owners(c["id"])
        if not owners:
            await self.reply(chat_id, "Владельцы не подключены. " + self._owner_instructions(c, c["owner_code"]))
            return
        lines = [f"<b>Получают заявки «{_e(c['name'])}»:</b>"]
        lines += [f"• {_e(o.get('name') or 'без имени')} (chat {o['chat_id']})" for o in owners]
        lines.append(f"\nОтключить всех: <code>/owners {c['id']} reset</code>")
        await self.reply(chat_id, "\n".join(lines))

    async def cmd_fee(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2 or not args[1].isdigit():
            await self.reply(chat_id, "Используйте: <code>/fee N 2500</code>")
            return
        self.db.update_client(c["id"], monthly_fee=int(args[1]))
        await self.reply(chat_id, f"Абонплата «{_e(c['name'])}»: {int(args[1])} ₽ в месяц.")

    async def cmd_paid(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2:
            await self.reply(chat_id, "Используйте: <code>/paid N 1</code> (на 1 месяц) или <code>/paid N 31.12.2026</code>")
            return
        today = local_today(self.settings.timezone)
        if args[1].isdigit() and len(args[1]) <= 2:
            current = date.fromisoformat(c["paid_until"]) if c.get("paid_until") else today
            base = max(current, today)
            new_until = add_months(base, int(args[1]))
        else:
            parsed = parse_date_ru(args[1])
            if not parsed:
                await self.reply(chat_id, "Не понял дату. Формат: ДД.ММ.ГГГГ")
                return
            new_until = parsed
        fields: dict[str, Any] = {"paid_until": new_until.isoformat()}
        resumed = False
        if c["status"] == "paused" and c.get("status_reason") == "не оплачено":
            fields.update(status="active", status_reason=None)
            resumed = True
        self.db.update_client(c["id"], **fields)
        if resumed:
            await self.sup.start_client(c["id"])
        await self.reply(
            chat_id,
            f"✅ «{_e(c['name'])}» оплачено до {format_date_ru(new_until)}."
            + ("\nБот снова запущен." if resumed else ""),
        )

    async def cmd_pause(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.update_client(c["id"], status="paused", status_reason="вручную")
        await self.sup.stop_client(c["id"])
        await self.reply(chat_id, f"⏸ Бот «{_e(c['name'])}» остановлен. Запустить: /resume {c['id']}")

    async def cmd_resume(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        self.db.update_client(c["id"], status="active", status_reason=None)
        error = await self.sup.start_client(c["id"])
        if error:
            await self.reply(chat_id, f"Не удалось запустить: {_e(error)}")
        else:
            await self.reply(chat_id, f"▶️ Бот «{_e(c['name'])}» запущен.")

    async def cmd_delete(self, chat_id: int, args: list[str], text: str) -> None:
        c = await self._client_arg(chat_id, args)
        if not c:
            return
        if len(args) < 2 or args[1].upper() != "ДА":
            await self.reply(
                chat_id,
                f"Это удалит клиента «{_e(c['name'])}», все его заявки и диалоги без возможности восстановления.\n"
                f"Подтвердите: <code>/delete {c['id']} ДА</code>",
            )
            return
        await self.sup.stop_client(c["id"])
        self.db.delete_client(c["id"])
        await self.reply(chat_id, f"🗑 Клиент «{_e(c['name'])}» удалён.")

    # ================================================================ пошаговые действия

    def _owner_instructions(self, client: dict[str, Any], code: str) -> str:
        username = client.get("bot_username") or "бот"
        return (
            "<b>Перешлите владельцу компании:</b>\n\n"
            f"Чтобы получать заявки, откройте бота @{_e(username)} и отправьте ему сообщение:\n"
            f"<code>/owner {_e(code)}</code>"
        )

    async def _collect_text(self, msg: dict[str, Any]) -> str | None:
        """Текст сообщения или содержимое приложенного .txt файла."""
        doc = msg.get("document")
        if doc:
            name = (doc.get("file_name") or "").lower()
            if not name.endswith(".txt"):
                return None
            raw = await self.bot.get_file_bytes(doc["file_id"])
            return _decode_text_file(raw)
        return (msg.get("text") or "").strip() or None

    async def wizard(
        self, chat_id: int, state: str, data: dict[str, Any], msg: dict[str, Any], text: str, command: str
    ) -> None:
        if state == "new_name":
            if not text or command:
                await self.reply(chat_id, "Напишите название компании.")
                return
            data["name"] = text[:100]
            self.db.save_admin_session(chat_id, "new_token", data)
            await self.reply(
                chat_id,
                "<b>Шаг 2 из 5.</b> Пришлите токен бота для этой компании.\n\n"
                "Как получить: откройте @BotFather → /newbot → придумайте имя (например, «Улыбка — запись») и "
                "адрес, оканчивающийся на bot → BotFather пришлёт токен вида <code>123456789:AA…</code>.",
            )
        elif state in {"new_token", "edit_token", "demo_token"}:
            token = text.strip()
            if not TOKEN_RE.match(token):
                await self.reply(chat_id, "Это не похоже на токен. Он выглядит так: <code>123456789:AAH…</code>")
                return
            existing = self.db.get_client_by_token(token)
            if existing:
                await self.reply(chat_id, f"Этот бот уже подключён к клиенту №{existing['id']}.")
                return
            try:
                me = await self.sup.validate_token(token)
            except TelegramError as err:
                await self.reply(chat_id, f"Токен не подошёл: {_e(err.description)}. Проверьте и пришлите ещё раз.")
                return
            if state == "demo_token":
                await self._create_demo(chat_id, data, token, me.get("username"))
                return
            if state == "edit_token":
                client_id = int(data["client_id"])
                await self.sup.stop_client(client_id)
                self.db.update_client(client_id, bot_token=token, bot_username=me.get("username"))
                self.db.save_admin_session(chat_id, "idle", {})
                error = await self.sup.start_client(client_id)
                await self.reply(chat_id, "✅ Токен заменён, бот перезапущен." if not error else f"Ошибка запуска: {_e(error)}")
                return
            data["token"] = token
            data["username"] = me.get("username")
            data["kb"] = []
            self.db.save_admin_session(chat_id, "new_kb", data)
            await self.reply(
                chat_id,
                f"Бот @{_e(me.get('username'))} найден ✅\n\n"
                "<b>Шаг 3 из 5.</b> Пришлите информацию о компании: услуги и цены, адрес, часы работы, "
                "ответы на частые вопросы. Чем подробнее — тем лучше отвечает бот.\n"
                "Можно несколькими сообщениями или файлом .txt. Когда закончите — /done. "
                "Пропустить — /skip (заполните позже через /kb).",
            )
        elif state in {"new_kb", "edit_kb"}:
            if command in {"/done", "/skip"}:
                knowledge = "\n\n".join(data.get("kb") or []).strip()
                if command == "/skip":
                    knowledge = "" if state == "new_kb" else None
                if state == "edit_kb":
                    if knowledge is None:
                        await self.reply(chat_id, "Нечего сохранять. Пришлите текст или /cancel.")
                        return
                    client_id = int(data["client_id"])
                    self.db.update_client(client_id, knowledge=knowledge)
                    self.db.save_admin_session(chat_id, "idle", {})
                    await self.reply(
                        chat_id,
                        f"✅ Информация сохранена ({len(knowledge)} символов). Проверьте ответы: "
                        f"<code>/test {client_id} Сколько стоит …?</code>",
                    )
                    return
                data["knowledge"] = knowledge
                data.pop("kb", None)
                self.db.save_admin_session(chat_id, "new_contacts", data)
                await self.reply(
                    chat_id,
                    "<b>Шаг 4 из 5.</b> Пришлите адрес и контакты для кнопки «Адрес и контакты» "
                    "(адрес, телефон, часы работы). Пропустить — /skip.",
                )
                return
            try:
                chunk = await self._collect_text(msg)
            except TelegramError as err:
                await self.reply(chat_id, f"Не удалось скачать файл: {_e(err.description)}")
                return
            if not chunk:
                await self.reply(chat_id, "Пришлите текст или файл .txt. Когда закончите — /done.")
                return
            data.setdefault("kb", []).append(chunk)
            self.db.save_admin_session(chat_id, state, data)
            total = sum(len(x) for x in data["kb"])
            await self.reply(chat_id, f"Принято, всего {total} символов. Ещё текст — или /done.")
        elif state == "new_contacts":
            data["contacts"] = None if command == "/skip" else (text[:2000] or None)
            self.db.save_admin_session(chat_id, "new_fee", data)
            await self.reply(
                chat_id,
                "<b>Шаг 5 из 5.</b> Сколько клиент платит в месяц, ₽? Например: <code>2500</code>. "
                "Пропустить — /skip.",
            )
        elif state == "new_fee":
            fee = None
            if command != "/skip":
                digits = re.sub(r"\D", "", text)
                if not digits:
                    await self.reply(chat_id, "Напишите число, например 2500, или /skip.")
                    return
                fee = int(digits)
            await self._create_client(chat_id, data, fee)
        elif state in {"edit_contacts", "edit_greeting"}:
            if not text or command:
                await self.reply(chat_id, "Пришлите текст или /cancel.")
                return
            field = "contacts" if state == "edit_contacts" else "greeting"
            value = None if text.strip() == "-" else text[:3000]
            self.db.update_client(int(data["client_id"]), **{field: value})
            self.db.save_admin_session(chat_id, "idle", {})
            await self.reply(chat_id, "✅ Сохранено.")
        else:
            self.db.save_admin_session(chat_id, "idle", {})
            await self.reply(chat_id, "Действие сброшено. /help")

    async def _create_client(self, chat_id: int, data: dict[str, Any], fee: int | None) -> None:
        if self.db.get_client_by_token(data["token"]):
            self.db.save_admin_session(chat_id, "idle", {})
            await self.reply(chat_id, "Этот бот уже подключён. /clients")
            return
        code = new_code()
        paid_until = local_today(self.settings.timezone) + timedelta(days=self.settings.trial_days)
        client_id = self.db.create_client(
            name=data["name"],
            bot_token=data["token"],
            bot_username=data.get("username"),
            knowledge=data.get("knowledge") or "",
            contacts=data.get("contacts"),
            owner_code=code,
            paid_until=paid_until.isoformat(),
            monthly_fee=fee,
        )
        self.db.save_admin_session(chat_id, "idle", {})
        error = await self.sup.start_client(client_id)
        client = self.db.get_client(client_id) or {}
        lines = [
            f"🎉 <b>Клиент №{client_id} «{_e(data['name'])}» подключён.</b>",
            f"Бот: @{_e(client.get('bot_username') or data.get('username'))}",
            f"Пробный период до {format_date_ru(paid_until)}. Продлить после оплаты: <code>/paid {client_id} 1</code>",
        ]
        if error:
            lines.append(f"⚠️ Бот не запустился: {_e(error)}")
        if not data.get("knowledge"):
            lines.append(f"⚠️ Информация о компании пустая — заполните: /kb {client_id}")
        lines += ["", self._owner_instructions(client, code), "", f"Проверить ответы: <code>/test {client_id} ваш вопрос</code>"]
        await self.reply(chat_id, "\n".join(lines))
