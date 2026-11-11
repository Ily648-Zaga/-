from datetime import date

import pytest

from leadbot.config import Settings, load_env_file
from leadbot.engine import looks_like_name, parse_lead_marker
from leadbot.utils import (
    add_months,
    clean_ai_text,
    extract_phone,
    format_phone,
    kb_search,
    normalize_phone,
    parse_date_ru,
    remove_phones,
    split_text,
)

from conftest import KNOWLEDGE


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("8 (900) 123-45-67", "+79001234567"),
        ("+7 900 123 45 67", "+79001234567"),
        ("89001234567", "+79001234567"),
        ("9001234567", "+79001234567"),
        ("+380 50 123 4567", "+380501234567"),
        ("15000-20000", None),
        ("10.11.2026", None),
        ("12345", None),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_extract_phone_from_sentence():
    assert extract_phone("Запишите меня, мой номер 8-900-123-45-67, спасибо") == "+79001234567"
    assert extract_phone("Сколько стоит чистка за 4500 рублей 10.11?") is None
    assert remove_phones("номер +7 900 123-45-67 перезвоните") == "номер  перезвоните"


def test_format_phone():
    assert format_phone("+79001234567") == "+7 (900) 123-45-67"
    assert format_phone("+380501234567") == "+380501234567"


def test_kb_search_finds_price_line():
    lines = kb_search(KNOWLEDGE, "Сколько стоит чистка зубов?")
    assert lines and "чистка" in lines[0].lower()
    assert kb_search(KNOWLEDGE, "привет") == []


def test_split_text_respects_limit():
    text = "\n".join("строка " * 50 for _ in range(100))
    parts = split_text(text, limit=1000)
    assert all(len(p) <= 1000 for p in parts)
    assert "".join(parts).replace("\n", "") == text.replace("\n", "")


def test_add_months_end_of_month():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 10), 2) == date(2027, 1, 10)


def test_parse_date_ru():
    assert parse_date_ru("31.12.2026") == date(2026, 12, 31)
    assert parse_date_ru("2026-12-31") == date(2026, 12, 31)
    assert parse_date_ru("завтра") is None


def test_parse_lead_marker():
    raw = 'Записал вас на завтра!\n[ЗАЯВКА] {"name": "Анна", "phone": "+79001234567", "request": "чистка", "time": "завтра"}'
    visible, marker = parse_lead_marker(raw)
    assert visible == "Записал вас на завтра!"
    assert marker == {"name": "Анна", "phone": "+79001234567", "request": "чистка", "time": "завтра"}

    visible, marker = parse_lead_marker("Ок [ЗАЯВКА] {name: Анна, phone: 89001234567")
    assert "[ЗАЯВКА]" not in visible

    assert parse_lead_marker("Просто ответ") == ("Просто ответ", None)


def test_clean_ai_text_removes_markdown():
    assert clean_ai_text("**Цена:** 4500 ₽\n# Заголовок\n* пункт") == "Цена: 4500 ₽\nЗаголовок\n— пункт"


def test_looks_like_name():
    assert looks_like_name("Анна")
    assert looks_like_name("Анна Петрова")
    assert not looks_like_name("А сколько стоит чистка?")
    assert not looks_like_name("Иван 1990")


def test_settings_validation(tmp_path):
    with pytest.raises(ValueError):
        Settings.from_mapping({})
    with pytest.raises(ValueError):
        Settings.from_mapping({"ADMIN_BOT_TOKEN": "x", "LLM_PROVIDER": "gpt"})
    s = Settings.from_mapping({"ADMIN_BOT_TOKEN": "1:x", "ADMIN_IDS": "1, 2"})
    assert s.admin_ids == frozenset({1, 2})
    assert s.llm_provider == "none" and not s.ai_configured

    env = tmp_path / ".env"
    env.write_text('# комментарий\nADMIN_BOT_TOKEN="123:abc"\nexport LLM_PROVIDER=yandex\nEMPTY=\n', encoding="utf-8")
    values = load_env_file(env)
    assert values == {"ADMIN_BOT_TOKEN": "123:abc", "LLM_PROVIDER": "yandex", "EMPTY": ""}


def test_short_replies_are_not_names():
    assert not looks_like_name("Да")
    assert not looks_like_name("спасибо!")


def test_kb_search_understands_common_questions():
    kb = "Адрес: Москва, ул. Ленина, 10 (метро Сокол).\nЧасы работы: Пн-вс 10:00—21:00.\nЧистка — 4500 ₽"
    assert kb_search(kb, "Где вы находитесь?")[0].startswith("Адрес")
    assert kb_search(kb, "Во сколько открываетесь?")[0].startswith("Часы")
