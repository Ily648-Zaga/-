"""Вспомогательные функции: время, телефоны, поиск по базе знаний, нарезка текста."""

from __future__ import annotations

import calendar
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------- время


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def now_iso() -> str:
    return iso(utcnow())


def local_now(tz: str) -> datetime:
    return datetime.now(ZoneInfo(tz))


def local_today(tz: str) -> date:
    return local_now(tz).date()


def parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def days_ago_iso(days: int) -> str:
    return iso(utcnow() - timedelta(days=days))


WEEKDAYS_RU = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def format_date_ru(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def parse_date_ru(text: str) -> date | None:
    """Принимает ДД.ММ.ГГГГ или ГГГГ-ММ-ДД."""
    text = text.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    # если такого дня нет (31 января + 1 месяц), берём последний день месяца
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last_day))


# ---------------------------------------------------------------- телефоны

_PHONE_CANDIDATE = re.compile(r"\+?\d[\d\s\-().]{8,20}\d")


def normalize_phone(raw: str) -> str | None:
    """Приводит номер к виду +79001234567. Возвращает None, если это не похоже на телефон."""
    raw = raw.strip()
    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits[0] in "78":
        return "+7" + digits[1:]
    if len(digits) == 10 and digits[0] == "9":
        return "+7" + digits
    if has_plus and 10 <= len(digits) <= 15:
        return "+" + digits
    return None


def extract_phone(text: str) -> str | None:
    """Ищет номер телефона в произвольном тексте клиента."""
    for match in _PHONE_CANDIDATE.finditer(text or ""):
        phone = normalize_phone(match.group(0))
        if phone:
            return phone
    return None


def remove_phones(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        return "" if normalize_phone(m.group(0)) else m.group(0)

    return _PHONE_CANDIDATE.sub(repl, text or "").strip()


def format_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 11 and digits.startswith("7"):
        return f"+7 ({digits[1:4]}) {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"
    return phone


# ---------------------------------------------------------------- поиск без ИИ

_WORD = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
_STOP = {
    "это", "как", "что", "где", "когда", "есть", "можно", "нужно", "надо", "если", "или", "для",
    "вас", "вам", "меня", "мне", "мой", "моя", "ваш", "ваша", "сколько", "стоит", "какой", "какая",
    "какие", "будет", "тоже", "очень", "здравствуйте", "добрый", "день", "привет", "пожалуйста",
    "спасибо", "подскажите", "скажите", "хочу", "хотел", "хотела", "у", "вы", "ли",
}


def _stems(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall(text.lower().replace("ё", "е")):
        if len(w) < 3 or w in _STOP:
            continue
        out.add(w[:5])
    return out


# частые формулировки вопросов -> слова, которыми это обычно написано в информации о компании
_SYNONYMS = {
    ("где", "наход", "адрес", "добра", "доеха", "проех", "метро", "распол"): {"адрес", "метро"},
    ("во сколько", "часы", "график", "работае", "открыт", "закрыв", "выходн", "до скольк"): {"часы", "работ", "график"},
    ("телефон", "позвон", "номер", "связат"): {"телеф"},
}


def kb_search(knowledge: str, question: str, limit: int = 3) -> list[str]:
    """Находит строки базы знаний, больше всего похожие на вопрос (грубое совпадение основ слов)."""
    q = _stems(question)
    low = (question or "").lower()
    for triggers, extra in _SYNONYMS.items():
        if any(t in low for t in triggers):
            q |= extra
    if not q:
        return []
    scored: list[tuple[int, int, str]] = []
    for idx, line in enumerate(l.strip() for l in (knowledge or "").splitlines()):
        if not line or len(line) < 3 or line.upper().startswith("ДЕМО"):
            continue
        score = len(q & _stems(line))
        if score:
            scored.append((score, -idx, line))
    scored.sort(reverse=True)
    return [line for _, _, line in scored[:limit]]


# ---------------------------------------------------------------- текст


def split_text(text: str, limit: int = 4000) -> list[str]:
    """Режет длинный текст на части для Telegram (лимит 4096 символов)."""
    text = text or ""
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def clean_ai_text(text: str) -> str:
    """Убирает markdown-разметку, которую Telegram в простом тексте покажет как символы."""
    text = (text or "").replace("**", "").replace("__", "")
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[*•]\s+", "— ", text, flags=re.MULTILINE)
    return text.strip()


def new_code(length: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def mask_token(token: str) -> str:
    if ":" in token:
        head, _, tail = token.partition(":")
        return f"{head}:…{tail[-4:]}"
    return "…" + token[-4:]
