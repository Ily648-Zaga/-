"""Настройки сервиса. Читаются из файла .env и переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_env_file(path: str | os.PathLike) -> dict[str, str]:
    """Простой разбор .env: строки KEY=VALUE, комментарии с #, кавычки по краям."""
    values: dict[str, str] = {}
    p = Path(path)
    if not p.is_file():
        return values
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def _int(env: dict[str, str], key: str, default: int) -> int:
    raw = env.get(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{key} должно быть целым числом, сейчас: {raw!r}") from exc


def _ids(raw: str) -> frozenset[int]:
    out: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                out.add(int(part))
            except ValueError as exc:
                raise ValueError(f"ADMIN_IDS: {part!r} не похоже на Telegram ID") from exc
    return frozenset(out)


@dataclass(frozen=True)
class Settings:
    admin_bot_token: str
    admin_password: str = ""
    admin_ids: frozenset[int] = field(default_factory=frozenset)
    db_path: str = "data/leadbot.sqlite3"
    timezone: str = "Europe/Moscow"
    telegram_api_base: str = "https://api.telegram.org"

    llm_provider: str = "none"  # yandex | openai | none
    yandex_api_key: str = ""
    yandex_folder_id: str = ""
    yandex_model: str = "yandexgpt-lite/latest"
    openai_base_url: str = ""
    openai_api_key: str = ""
    openai_model: str = ""
    llm_timeout: int = 30
    llm_max_tokens: int = 500

    ai_per_user_per_day: int = 30
    ai_per_client_per_month: int = 3000
    history_turns: int = 8
    knowledge_max_chars: int = 12000

    messages_retention_days: int = 90
    leads_retention_days: int = 365

    trial_days: int = 7
    remind_before_days: int = 3
    auto_pause_overdue_days: int = 0  # 0 = не останавливать ботов автоматически
    payment_info: str = ""

    log_level: str = "INFO"

    @property
    def ai_configured(self) -> bool:
        if self.llm_provider == "yandex":
            return bool(self.yandex_api_key and self.yandex_folder_id)
        if self.llm_provider == "openai":
            return bool(self.openai_base_url and self.openai_api_key and self.openai_model)
        return False

    @classmethod
    def load(cls, env_file: str | os.PathLike | None = ".env") -> "Settings":
        env: dict[str, str] = {}
        if env_file:
            env.update(load_env_file(env_file))
        env.update({k: v for k, v in os.environ.items() if k.isupper()})
        return cls.from_mapping(env)

    @classmethod
    def from_mapping(cls, env: dict[str, str]) -> "Settings":
        token = env.get("ADMIN_BOT_TOKEN", "").strip()
        if not token:
            raise ValueError(
                "Не задан ADMIN_BOT_TOKEN. Создайте бота у @BotFather и впишите токен в файл .env"
            )
        provider = env.get("LLM_PROVIDER", "none").strip().lower() or "none"
        if provider not in {"yandex", "openai", "none"}:
            raise ValueError("LLM_PROVIDER может быть: yandex, openai или none")
        return cls(
            admin_bot_token=token,
            admin_password=env.get("ADMIN_PASSWORD", "").strip(),
            admin_ids=_ids(env.get("ADMIN_IDS", "")),
            db_path=env.get("DB_PATH", "data/leadbot.sqlite3").strip() or "data/leadbot.sqlite3",
            timezone=env.get("TIMEZONE", "Europe/Moscow").strip() or "Europe/Moscow",
            telegram_api_base=(env.get("TELEGRAM_API_BASE", "").strip() or "https://api.telegram.org").rstrip("/"),
            llm_provider=provider,
            yandex_api_key=env.get("YANDEX_API_KEY", "").strip(),
            yandex_folder_id=env.get("YANDEX_FOLDER_ID", "").strip(),
            yandex_model=env.get("YANDEX_MODEL", "").strip() or "yandexgpt-lite/latest",
            openai_base_url=env.get("OPENAI_BASE_URL", "").strip().rstrip("/"),
            openai_api_key=env.get("OPENAI_API_KEY", "").strip(),
            openai_model=env.get("OPENAI_MODEL", "").strip(),
            llm_timeout=_int(env, "LLM_TIMEOUT", 30),
            llm_max_tokens=_int(env, "LLM_MAX_TOKENS", 500),
            ai_per_user_per_day=_int(env, "AI_PER_USER_PER_DAY", 30),
            ai_per_client_per_month=_int(env, "AI_PER_CLIENT_PER_MONTH", 3000),
            history_turns=_int(env, "HISTORY_TURNS", 8),
            knowledge_max_chars=_int(env, "KNOWLEDGE_MAX_CHARS", 12000),
            messages_retention_days=_int(env, "MESSAGES_RETENTION_DAYS", 90),
            leads_retention_days=_int(env, "LEADS_RETENTION_DAYS", 365),
            trial_days=_int(env, "TRIAL_DAYS", 7),
            remind_before_days=_int(env, "REMIND_BEFORE_DAYS", 3),
            auto_pause_overdue_days=_int(env, "AUTO_PAUSE_OVERDUE_DAYS", 0),
            payment_info=env.get("PAYMENT_INFO", "").strip(),
            log_level=env.get("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )
