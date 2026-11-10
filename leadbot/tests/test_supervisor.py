import asyncio
from datetime import timedelta

from leadbot import texts
from leadbot.utils import days_ago_iso, local_today

from conftest import (
    ADMIN_CHAT,
    ADMIN_TOKEN,
    CLIENT_TOKEN,
    CUSTOMER_CHAT,
    OWNER_CHAT,
    FakeLLM,
    Harness,
    make_settings,
    message,
    run,
)


async def wait_for(predicate, timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("условие не выполнилось вовремя")


def test_end_to_end_via_polling():
    """Полный путь: админ подключает клиента → владелец входит → покупатель оставляет заявку."""

    async def scenario():
        h = Harness(llm=FakeLLM(["Чистка стоит 4500 ₽. Хотите записаться?"]))
        await h.sup.start()
        tg = h.tg

        def last_admin() -> str:
            texts_ = tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT)
            return texts_[-1] if texts_ else ""

        for text in ["/new", "Стоматология «Улыбка»", CLIENT_TOKEN, "Чистка — 4500 ₽", "/done", "/skip", "2500"]:
            tg.push(ADMIN_TOKEN, message(ADMIN_CHAT, text))
        await wait_for(lambda: "подключён" in last_admin())
        client = h.db.list_clients()[0]
        assert h.sup.is_running(client["id"])

        tg.push(CLIENT_TOKEN, message(OWNER_CHAT, f"/owner {client['owner_code']}"))
        await wait_for(lambda: h.db.is_owner(client["id"], OWNER_CHAT))

        tg.push(CLIENT_TOKEN, message(CUSTOMER_CHAT, "Сколько стоит чистка?"))
        await wait_for(lambda: "4500" in "".join(tg.texts_to(CLIENT_TOKEN, CUSTOMER_CHAT)))

        for text in [texts.BTN_LEAD, "Анна", "+7 900 123-45-67", "Чистка", texts.BTN_ASAP]:
            tg.push(CLIENT_TOKEN, message(CUSTOMER_CHAT, text))
        await wait_for(lambda: any("Новая заявка" in t for t in tg.texts_to(CLIENT_TOKEN, OWNER_CHAT)))
        lead = h.db.list_leads(client["id"])[0]
        assert lead["name"] == "Анна" and lead["phone"] == "+79001234567"

        await h.sup.shutdown()
        assert not h.sup.clients

    run(scenario())


def test_invalid_token_pauses_client_and_alerts():
    async def scenario():
        h = Harness()
        cid = h.add_client()
        h.tg.revoke(CLIENT_TOKEN)
        error = await h.sup.start_client(cid)
        assert error
        client = h.db.get_client(cid)
        assert client["status"] == "paused" and client["status_reason"] == "токен недействителен"
        assert any("токен недействителен" in t for t in h.tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT))
        await h.close()

    run(scenario())


def test_token_revoked_while_running():
    async def scenario():
        h = Harness()
        cid = h.add_client()
        assert await h.sup.start_client(cid) is None
        h.tg.revoke(CLIENT_TOKEN)
        await wait_for(lambda: h.db.get_client(cid)["status"] == "paused")
        await wait_for(lambda: not h.sup.is_running(cid))
        await h.sup.shutdown()

    run(scenario())


def test_billing_reminders_once_and_auto_pause():
    async def scenario():
        h = Harness(settings=make_settings(AUTO_PAUSE_OVERDUE_DAYS=3, PAYMENT_INFO="СБП по номеру +7 900 000-00-00"))
        today = local_today("Europe/Moscow")
        soon = h.add_client(paid_until=(today + timedelta(days=2)).isoformat())
        h.db.add_owner(soon, OWNER_CHAT, "Владелец")
        assert await h.sup.start_client(soon) is None

        await h.sup.billing_check()
        await h.sup.billing_check()
        admin_msgs = [t for t in h.tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT) if "оплата заканчивается" in t]
        assert len(admin_msgs) == 1
        owner_msgs = [t for t in h.tg.texts_to(CLIENT_TOKEN, OWNER_CHAT) if "Напоминание" in t]
        assert len(owner_msgs) == 1 and "СБП" in owner_msgs[0]

        h.db.update_client(soon, paid_until=(today - timedelta(days=3)).isoformat())
        await h.sup.billing_check()
        client = h.db.get_client(soon)
        assert client["status"] == "paused" and client["status_reason"] == "не оплачено"
        assert not h.sup.is_running(soon)
        assert any("приостановлен" in t for t in h.tg.texts_to(CLIENT_TOKEN, OWNER_CHAT))

        # после оплаты бот запускается сам
        await h.sup.admin.handle(message(ADMIN_CHAT, f"/paid {soon} 1"))
        assert h.db.get_client(soon)["status"] == "active" and h.sup.is_running(soon)
        await h.sup.shutdown()

    run(scenario())


def test_cleanup_removes_old_dialogs():
    async def scenario():
        h = Harness()
        cid = h.add_client()
        h.db.add_message(cid, CUSTOMER_CHAT, "user", "старое")
        h.db.add_message(cid, CUSTOMER_CHAT, "user", "новое")
        h.db.conn.execute("UPDATE messages SET created_at = ? WHERE text = 'старое'", (days_ago_iso(100),))
        lead_id = h.db.create_lead(client_id=cid, chat_id=CUSTOMER_CHAT, source="form", phone="+79001234567")
        h.db.conn.execute("UPDATE leads SET created_at = ? WHERE id = ?", (days_ago_iso(400), lead_id))
        await h.sup.run_jobs()
        remaining = [m["text"] for m in h.db.recent_messages(cid, CUSTOMER_CHAT, 10)]
        assert remaining == ["новое"]
        assert h.db.get_lead(lead_id) is None
        await h.close()

    run(scenario())


def test_delete_client_cascades():
    h = Harness()
    cid = h.add_client()
    h.db.add_owner(cid, OWNER_CHAT, "x")
    h.db.add_message(cid, CUSTOMER_CHAT, "user", "привет")
    h.db.create_lead(client_id=cid, chat_id=CUSTOMER_CHAT, source="form")
    h.db.delete_client(cid)
    for table in ("owners", "messages", "leads", "sessions"):
        assert h.db._scalar(f"SELECT COUNT(*) FROM {table}") == 0
    run(h.close())


def test_restart_dead_bots():
    async def scenario():
        h = Harness()
        cid = h.add_client()
        await h.sup.restart_dead_bots()
        assert h.sup.is_running(cid)
        await h.sup.shutdown()

    run(scenario())


def test_migration_adds_new_columns(tmp_path):
    import sqlite3

    from leadbot.db import Database

    path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute(
        """CREATE TABLE clients (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, bot_token TEXT NOT NULL UNIQUE,
           bot_username TEXT, knowledge TEXT NOT NULL DEFAULT '', contacts TEXT, greeting TEXT, owner_code TEXT NOT NULL,
           webhook_url TEXT, privacy_url TEXT, ai_enabled INTEGER NOT NULL DEFAULT 1, ai_monthly_limit INTEGER,
           status TEXT NOT NULL DEFAULT 'active', status_reason TEXT, paid_until TEXT, monthly_fee INTEGER, notes TEXT,
           created_at TEXT NOT NULL)"""
    )
    conn.execute("INSERT INTO clients (name, bot_token, owner_code, created_at) VALUES ('Старый', 't', '1', 'x')")
    conn.commit()
    conn.close()
    db = Database(str(path))
    assert db.get_client(1)["explicit_consent"] == 0
    db.close()
