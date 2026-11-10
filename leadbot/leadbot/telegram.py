"""Минимальный асинхронный клиент Telegram Bot API (без внешних фреймворков)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

log = logging.getLogger(__name__)


class TelegramError(Exception):
    def __init__(self, method: str, code: int, description: str, retry_after: int | None = None):
        super().__init__(f"{method}: {code} {description}")
        self.method = method
        self.code = code
        self.description = description
        self.retry_after = retry_after

    @property
    def unauthorized(self) -> bool:
        return self.code == 401

    @property
    def blocked(self) -> bool:
        """Пользователь заблокировал бота или чата нет."""
        return self.code == 403 or (self.code == 400 and "chat not found" in self.description.lower())


def _clean(params: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, value in params.items():
        if value is None:
            continue
        out[key] = value
    return out


class Bot:
    def __init__(self, token: str, http: httpx.AsyncClient, api_base: str = "https://api.telegram.org"):
        self.token = token
        self.http = http
        self.api_base = api_base.rstrip("/")
        self.username: str | None = None
        self.id: int | None = None

    @property
    def _url(self) -> str:
        return f"{self.api_base}/bot{self.token}"

    async def call(self, method: str, _timeout: float = 30, _files: dict | None = None, **params: Any) -> Any:
        params = _clean(params)
        for attempt in range(4):
            try:
                if _files:
                    data = {k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in params.items()}
                    resp = await self.http.post(f"{self._url}/{method}", data=data, files=_files, timeout=_timeout)
                else:
                    resp = await self.http.post(f"{self._url}/{method}", json=params, timeout=_timeout)
            except httpx.TimeoutException:
                if method == "getUpdates":
                    return []
                if attempt == 3:
                    raise
                await asyncio.sleep(1 + attempt)
                continue
            try:
                payload = resp.json()
            except ValueError:
                if resp.status_code >= 500 and attempt < 3:
                    await asyncio.sleep(1 + attempt)
                    continue
                raise TelegramError(method, resp.status_code, resp.text[:200])
            if payload.get("ok"):
                return payload.get("result")
            code = int(payload.get("error_code") or resp.status_code)
            desc = str(payload.get("description") or "")
            retry_after = (payload.get("parameters") or {}).get("retry_after")
            if code == 429 and retry_after and attempt < 3:
                log.warning("Telegram просит подождать %s c (%s)", retry_after, method)
                await asyncio.sleep(min(int(retry_after), 60))
                continue
            if code >= 500 and attempt < 3:
                await asyncio.sleep(1 + attempt)
                continue
            raise TelegramError(method, code, desc, retry_after)
        raise TelegramError(method, 0, "превышено число попыток")

    # ---------------------------------------------------------------- методы

    async def get_me(self) -> dict[str, Any]:
        me = await self.call("getMe")
        self.username = me.get("username")
        self.id = me.get("id")
        return me

    async def delete_webhook(self) -> None:
        await self.call("deleteWebhook", drop_pending_updates=False)

    async def get_updates(self, offset: int | None, timeout: int = 50) -> list[dict[str, Any]]:
        return await self.call(
            "getUpdates",
            _timeout=timeout + 15,
            offset=offset,
            timeout=timeout,
            allowed_updates=["message", "callback_query"],
        )

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict | None = None,
        parse_mode: str | None = None,
        reply_to_message_id: int | None = None,
    ) -> dict[str, Any]:
        return await self.call(
            "sendMessage",
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
            link_preview_options={"is_disabled": True},
            reply_parameters={"message_id": reply_to_message_id, "allow_sending_without_reply": True}
            if reply_to_message_id
            else None,
        )

    async def send_document(self, chat_id: int, filename: str, content: bytes, caption: str | None = None) -> Any:
        return await self.call(
            "sendDocument",
            _timeout=60,
            _files={"document": (filename, content, "text/csv")},
            chat_id=str(chat_id),
            caption=caption,
        )

    async def answer_callback(self, callback_id: str, text: str | None = None) -> None:
        await self.call("answerCallbackQuery", callback_query_id=callback_id, text=text)

    async def edit_reply_markup(self, chat_id: int, message_id: int, reply_markup: dict | None) -> None:
        await self.call("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id, reply_markup=reply_markup)

    async def set_commands(self, commands: list[tuple[str, str]], chat_id: int | None = None) -> None:
        scope = {"type": "chat", "chat_id": chat_id} if chat_id else {"type": "default"}
        await self.call(
            "setMyCommands",
            commands=[{"command": c, "description": d} for c, d in commands],
            scope=scope,
        )

    async def get_file_bytes(self, file_id: str, max_bytes: int = 2_000_000) -> bytes:
        info = await self.call("getFile", file_id=file_id)
        if int(info.get("file_size") or 0) > max_bytes:
            raise TelegramError("getFile", 400, "файл слишком большой")
        path = info["file_path"]
        resp = await self.http.get(f"{self.api_base}/file/bot{self.token}/{path}", timeout=60)
        resp.raise_for_status()
        return resp.content


# -------------------------------------------------------------------- клавиатуры


def reply_keyboard(rows: list[list[str | dict]], one_time: bool = False) -> dict:
    keyboard = [[b if isinstance(b, dict) else {"text": b} for b in row] for row in rows]
    return {"keyboard": keyboard, "resize_keyboard": True, "one_time_keyboard": one_time}


def remove_keyboard() -> dict:
    return {"remove_keyboard": True}


def inline_keyboard(rows: list[list[tuple[str, str]]]) -> dict:
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


# -------------------------------------------------------------------- polling

UpdateHandler = Callable[[dict[str, Any]], Awaitable[None]]


class Poller:
    """Long polling для одного бота: обновления одного чата обрабатываются по порядку,
    разные чаты — параллельно (чтобы долгий ответ ИИ одному клиенту не тормозил остальных)."""

    def __init__(
        self,
        bot: Bot,
        handler: UpdateHandler,
        name: str,
        on_fatal: Callable[[TelegramError], Awaitable[None]] | None = None,
        poll_timeout: int = 50,
        max_parallel: int = 20,
    ):
        self.bot = bot
        self.handler = handler
        self.name = name
        self.on_fatal = on_fatal
        self.poll_timeout = poll_timeout
        self._stop = asyncio.Event()
        self._sem = asyncio.Semaphore(max_parallel)
        self._chat_locks: dict[int, asyncio.Lock] = {}
        self._tasks: set[asyncio.Task] = set()

    def stop(self) -> None:
        self._stop.set()

    @staticmethod
    def _chat_of(update: dict[str, Any]) -> int:
        if "message" in update:
            return int(update["message"]["chat"]["id"])
        if "callback_query" in update:
            msg = update["callback_query"].get("message") or {}
            chat = msg.get("chat") or update["callback_query"].get("from") or {}
            return int(chat.get("id", 0))
        return 0

    async def _process(self, update: dict[str, Any]) -> None:
        chat_id = self._chat_of(update)
        lock = self._chat_locks.setdefault(chat_id, asyncio.Lock())
        async with self._sem, lock:
            try:
                await self.handler(update)
            except Exception:  # noqa: BLE001 — один сбой не должен ронять бота
                log.exception("[%s] ошибка при обработке обновления %s", self.name, update.get("update_id"))
        if not lock.locked() and len(self._chat_locks) > 1000:
            self._chat_locks.pop(chat_id, None)

    async def run(self) -> None:
        log.info("[%s] бот запущен", self.name)
        try:
            await self._loop()
        finally:
            if self._tasks:
                await asyncio.wait(self._tasks, timeout=30)
            log.info("[%s] бот остановлен", self.name)

    async def _loop(self) -> None:
        offset: int | None = None
        backoff = 1.0
        while not self._stop.is_set():
            try:
                updates = await self.bot.get_updates(offset, timeout=self.poll_timeout)
                backoff = 1.0
            except TelegramError as err:
                if err.unauthorized:
                    log.error("[%s] токен недействителен (401). Бот остановлен.", self.name)
                    if self.on_fatal:
                        await self.on_fatal(err)
                    break
                if err.code == 409:
                    log.warning("[%s] конфликт 409: этот бот уже запущен где-то ещё", self.name)
                    await self._sleep(10)
                    continue
                log.warning("[%s] ошибка Telegram: %s", self.name, err)
                await self._sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            except (httpx.HTTPError, OSError) as err:
                log.warning("[%s] сеть недоступна: %s", self.name, err)
                await self._sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            for update in updates or []:
                offset = int(update["update_id"]) + 1
                task = asyncio.create_task(self._process(update))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def _sleep(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass
