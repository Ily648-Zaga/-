"""Запуск: python -m leadbot [run|check]

run   — запустить сервис (по умолчанию)
check — проверить настройки: токен админ-бота, нейросеть, базу данных
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

import httpx

from .config import Settings
from .db import Database
from .llm import LLMError, build_llm
from .telegram import Bot, TelegramError


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


async def check(settings: Settings) -> int:
    ok = True
    print("Проверка настроек…\n")
    try:
        db = Database(settings.db_path)
        print(f"✅ База данных: {settings.db_path} (клиентов: {len(db.list_clients())})")
        db.close()
    except Exception as err:  # noqa: BLE001
        ok = False
        print(f"❌ База данных: {err}")

    async with httpx.AsyncClient(timeout=30) as http:
        try:
            me = await Bot(settings.admin_bot_token, http, settings.telegram_api_base).get_me()
            print(f"✅ Админ-бот: @{me.get('username')}")
        except TelegramError as err:
            ok = False
            print(f"❌ Админ-бот: Telegram отклонил токен ({err.description}). Проверьте ADMIN_BOT_TOKEN.")
        except httpx.HTTPError as err:
            ok = False
            print(f"❌ Нет связи с Telegram: {err}")

        if not settings.admin_password and not settings.admin_ids:
            ok = False
            print("❌ Не задан ни ADMIN_PASSWORD, ни ADMIN_IDS — вы не сможете войти в админ-бота.")
        else:
            print("✅ Доступ администратора настроен")

        if settings.llm_provider == "none":
            print("ℹ️  Нейросеть выключена (LLM_PROVIDER=none): бот отвечает поиском по информации о компании.")
        elif not settings.ai_configured:
            ok = False
            print(f"❌ LLM_PROVIDER={settings.llm_provider}, но не заполнены ключи нейросети в .env")
        else:
            llm = build_llm(settings, http)
            try:
                answer = await llm.complete(
                    "Ты проверяешь подключение. Отвечай одним словом.",
                    [{"role": "user", "text": "Ответь словом: работает"}],
                    max_tokens=20,
                )
                print(f"✅ Нейросеть ({settings.llm_provider}) отвечает: {answer.strip()[:60]}")
            except LLMError as err:
                ok = False
                print(f"❌ Нейросеть: {err}")

    print("\nВсё готово к запуску." if ok else "\nИсправьте ошибки выше и запустите проверку снова.")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    command = argv[0] if argv else "run"
    env_file = os.environ.get("LEADBOT_ENV", ".env")
    try:
        settings = Settings.load(env_file)
    except ValueError as err:
        print(f"Ошибка настроек: {err}")
        return 2
    setup_logging(settings.log_level)
    if command == "check":
        return asyncio.run(check(settings))
    if command == "run":
        from .supervisor import Supervisor

        try:
            asyncio.run(Supervisor(settings).run_forever())
        except TelegramError as err:
            print(f"Не удалось запустить админ-бота: {err.description}. Проверьте ADMIN_BOT_TOKEN.")
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
