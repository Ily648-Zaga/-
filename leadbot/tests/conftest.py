"""Поддельный Telegram и поддельная нейросеть для тестов без сети."""

from __future__ import annotations

import asyncio
import itertools
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from leadbot.config import Settings  # noqa: E402
from leadbot.db import Database  # noqa: E402
from leadbot.engine import ClientEngine  # noqa: E402
from leadbot.llm import LLMError  # noqa: E402
from leadbot.supervisor import Supervisor  # noqa: E402

ADMIN_TOKEN = "100000:ADMIN_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
CLIENT_TOKEN = "200000:CLIENT_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
CLIENT_TOKEN_2 = "300000:CLIENT_cccccccccccccccccccccccccccccccc"
ADMIN_CHAT = 1
OWNER_CHAT = 500
CUSTOMER_CHAT = 900

KNOWLEDGE = """Стоматология «Улыбка», Москва, ул. Ленина, 10.
Работаем ежедневно с 9:00 до 21:00.
Профессиональная чистка зубов — 4500 ₽.
Лечение кариеса — от 5000 ₽.
Консультация стоматолога — бесплатно.
Отбеливание зубов — 15000 ₽."""


class FakeTelegram:
    def __init__(self) -> None:
        self.bots: dict[str, dict[str, Any]] = {}
        self.queues: dict[str, asyncio.Queue] = {}
        self.calls: list[dict[str, Any]] = []
        self.blocked_chats: set[int] = set()
        self.files: dict[str, bytes] = {}
        self.webhooks: list[dict[str, Any]] = []
        self._msg_ids = itertools.count(1000)
        self.add_bot(ADMIN_TOKEN, "test_admin_bot")
        self.add_bot(CLIENT_TOKEN, "ulybka_bot")
        self.add_bot(CLIENT_TOKEN_2, "second_bot")

    def add_bot(self, token: str, username: str) -> None:
        self.bots[token] = {"id": int(token.split(":")[0]), "is_bot": True, "username": username, "first_name": username}

    def revoke(self, token: str) -> None:
        self.bots.pop(token, None)

    def queue(self, token: str) -> asyncio.Queue:
        return self.queues.setdefault(token, asyncio.Queue())

    def push(self, token: str, update: dict[str, Any]) -> None:
        self.queue(token).put_nowait(update)

    # ------------------------------------------------------------ выборки

    def calls_of(self, token: str, method: str | None = None) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["token"] == token and (method is None or c["method"] == method)]

    def texts_to(self, token: str, chat_id: int) -> list[str]:
        return [
            c["params"]["text"]
            for c in self.calls_of(token, "sendMessage")
            if int(c["params"]["chat_id"]) == chat_id
        ]

    def last_to(self, token: str, chat_id: int) -> dict[str, Any]:
        sent = [c["params"] for c in self.calls_of(token, "sendMessage") if int(c["params"]["chat_id"]) == chat_id]
        assert sent, f"боту {token[:6]} ничего не отправлено в чат {chat_id}"
        return sent[-1]

    def clear(self) -> None:
        self.calls.clear()

    # ------------------------------------------------------------ обработчик HTTP

    async def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host != "api.telegram.org":
            body = json.loads(request.content or b"{}")
            self.webhooks.append({"url": str(request.url), "body": body})
            return httpx.Response(200, json={"ok": True})
        path = request.url.path
        if path.startswith("/file/bot"):
            _, _, rest = path.partition("/file/bot")
            token, _, file_path = rest.partition("/")
            return httpx.Response(200, content=self.files.get(file_path, b""))
        _, _, rest = path.partition("/bot")
        token, _, method = rest.partition("/")
        params = self._params(request)
        self.calls.append({"token": token, "method": method, "params": params})
        if token not in self.bots:
            return httpx.Response(401, json={"ok": False, "error_code": 401, "description": "Unauthorized"})
        result = await self._method(token, method, params)
        if isinstance(result, httpx.Response):
            return result
        return httpx.Response(200, json={"ok": True, "result": result})

    @staticmethod
    def _params(request: httpx.Request) -> dict[str, Any]:
        ctype = request.headers.get("content-type", "")
        if ctype.startswith("application/json"):
            return json.loads(request.content or b"{}")
        if ctype.startswith("multipart/form-data"):
            body = request.content
            out: dict[str, Any] = {"_multipart": body}
            for name in (b"chat_id", b"caption"):
                marker = b'name="' + name + b'"\r\n\r\n'
                if marker in body:
                    value = body.split(marker, 1)[1].split(b"\r\n--", 1)[0]
                    out[name.decode()] = value.decode()
            return out
        return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}

    async def _method(self, token: str, method: str, params: dict[str, Any]) -> Any:
        if method == "getMe":
            return self.bots[token]
        if method in {"deleteWebhook", "setMyCommands", "answerCallbackQuery", "editMessageReplyMarkup", "sendChatAction"}:
            return True
        if method in {"sendMessage", "sendDocument"}:
            chat_id = int(params["chat_id"])
            if chat_id in self.blocked_chats:
                return httpx.Response(
                    403, json={"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
                )
            return {"message_id": next(self._msg_ids), "chat": {"id": chat_id, "type": "private"}, "text": params.get("text")}
        if method == "getUpdates":
            q = self.queue(token)
            items = []
            try:
                items.append(await asyncio.wait_for(q.get(), timeout=0.2))
                while not q.empty():
                    items.append(q.get_nowait())
            except asyncio.TimeoutError:
                pass
            return items
        if method == "getFile":
            file_id = params["file_id"]
            return {"file_id": file_id, "file_path": f"documents/{file_id}.txt", "file_size": len(self.files.get(f"documents/{file_id}.txt", b""))}
        return httpx.Response(400, json={"ok": False, "error_code": 400, "description": f"unknown method {method}"})


class FakeLLM:
    name = "fake"

    def __init__(self, replies: list[str] | None = None, error: bool = False):
        self.replies = list(replies or [])
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 500) -> str:
        self.calls.append({"system": system, "messages": [dict(m) for m in messages]})
        if self.error:
            raise LLMError("сервис недоступен")
        if self.replies:
            return self.replies.pop(0)
        return "Ответ нейросети."


_update_ids = itertools.count(1)
_message_ids = itertools.count(1)


def message(chat_id: int, text: str | None = None, **extra: Any) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "message_id": next(_message_ids),
        "chat": {"id": chat_id, "type": extra.pop("chat_type", "private")},
        "from": {"id": chat_id, "first_name": extra.pop("first_name", "Иван"), "username": extra.pop("username", "ivan")},
        "date": 0,
    }
    if text is not None:
        msg["text"] = text
    msg.update(extra)
    return {"update_id": next(_update_ids), "message": msg}


def callback(chat_id: int, data: str, message_id: int = 1) -> dict[str, Any]:
    return {
        "update_id": next(_update_ids),
        "callback_query": {
            "id": f"cb{next(_update_ids)}",
            "from": {"id": chat_id, "first_name": "Owner"},
            "data": data,
            "message": {"message_id": message_id, "chat": {"id": chat_id, "type": "private"}},
        },
    }


def make_settings(**overrides: Any) -> Settings:
    env = {
        "ADMIN_BOT_TOKEN": ADMIN_TOKEN,
        "ADMIN_PASSWORD": "secret-pass",
        "ADMIN_IDS": str(ADMIN_CHAT),
        "DB_PATH": ":memory:",
        "LLM_PROVIDER": "none",
        "AI_PER_USER_PER_DAY": "5",
    }
    env.update({k: str(v) for k, v in overrides.items()})
    return Settings.from_mapping(env)


class Harness:
    def __init__(self, settings: Settings | None = None, llm: Any = None):
        self.tg = FakeTelegram()
        self.settings = settings or make_settings()
        self.db = Database(":memory:")
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.tg.handler))
        self.llm = llm if llm is not None else FakeLLM()
        self.sup = Supervisor(self.settings, db=self.db, http=self.http, llm=self.llm, poll_timeout=1)
        self.db.add_admin(ADMIN_CHAT)

    def add_client(self, token: str = CLIENT_TOKEN, **fields: Any) -> int:
        client_id = self.db.create_client(
            name=fields.pop("name", "Стоматология «Улыбка»"),
            bot_token=token,
            bot_username="ulybka_bot",
            knowledge=fields.pop("knowledge", KNOWLEDGE),
            contacts=fields.pop("contacts", "ул. Ленина, 10, тел. +7 495 000-00-00"),
            owner_code=fields.pop("owner_code", "123456"),
            paid_until=fields.pop("paid_until", None),
            monthly_fee=fields.pop("monthly_fee", 2500),
        )
        if fields:
            self.db.update_client(client_id, **fields)
        return client_id

    def engine(self, client_id: int, token: str = CLIENT_TOKEN) -> ClientEngine:
        from leadbot.telegram import Bot

        bot = Bot(token, self.http)
        return ClientEngine(client_id, bot, self.db, self.llm, self.settings, self.sup.delivery)

    async def close(self) -> None:
        await self.sup.delivery.wait_background(timeout=5)
        await self.http.aclose()


def run(coro):
    return asyncio.run(coro)
