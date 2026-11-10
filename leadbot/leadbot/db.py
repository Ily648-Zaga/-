"""Хранилище на SQLite: клиенты, владельцы, диалоги, заявки, расход ИИ."""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

from .utils import days_ago_iso, iso, now_iso, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    bot_token        TEXT    NOT NULL UNIQUE,
    bot_username     TEXT,
    knowledge        TEXT    NOT NULL DEFAULT '',
    contacts         TEXT,
    greeting         TEXT,
    owner_code       TEXT    NOT NULL,
    webhook_url      TEXT,
    privacy_url      TEXT,
    ai_enabled       INTEGER NOT NULL DEFAULT 1,
    explicit_consent INTEGER NOT NULL DEFAULT 0,
    ai_monthly_limit INTEGER,
    status           TEXT    NOT NULL DEFAULT 'active',
    status_reason    TEXT,
    paid_until       TEXT,
    monthly_fee      INTEGER,
    notes            TEXT,
    created_at       TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS owners (
    client_id  INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    chat_id    INTEGER NOT NULL,
    name       TEXT,
    created_at TEXT    NOT NULL,
    PRIMARY KEY (client_id, chat_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    client_id  INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    chat_id    INTEGER NOT NULL,
    state      TEXT    NOT NULL DEFAULT 'idle',
    data       TEXT    NOT NULL DEFAULT '{}',
    updated_at TEXT    NOT NULL,
    PRIMARY KEY (client_id, chat_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id  INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    chat_id    INTEGER NOT NULL,
    role       TEXT    NOT NULL,
    text       TEXT    NOT NULL,
    created_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages (client_id, chat_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages (created_at);

CREATE TABLE IF NOT EXISTS leads (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id      INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    chat_id        INTEGER NOT NULL,
    tg_username    TEXT,
    tg_name        TEXT,
    name           TEXT,
    phone          TEXT,
    request        TEXT,
    preferred_time TEXT,
    source         TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'new',
    delivered      INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_leads_client ON leads (client_id, created_at);
CREATE INDEX IF NOT EXISTS idx_leads_chat ON leads (client_id, chat_id, created_at);

CREATE TABLE IF NOT EXISTS lead_notifications (
    client_id     INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    owner_chat_id INTEGER NOT NULL,
    message_id    INTEGER NOT NULL,
    lead_id       INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    PRIMARY KEY (client_id, owner_chat_id, message_id)
);

CREATE TABLE IF NOT EXISTS usage (
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    chat_id   INTEGER NOT NULL,
    day       TEXT    NOT NULL,
    ai_calls  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (client_id, chat_id, day)
);

CREATE TABLE IF NOT EXISTS admins (
    chat_id    INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_sessions (
    chat_id    INTEGER PRIMARY KEY,
    state      TEXT NOT NULL DEFAULT 'idle',
    data       TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

CLIENT_FIELDS = {
    "name", "bot_token", "bot_username", "knowledge", "contacts", "greeting", "owner_code",
    "webhook_url", "privacy_url", "ai_enabled", "explicit_consent", "ai_monthly_limit", "status", "status_reason",
    "paid_until", "monthly_fee", "notes",
}
LEAD_FIELDS = {"name", "phone", "request", "preferred_time", "status", "delivered", "tg_username", "tg_name"}


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA busy_timeout = 5000")
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Добавляет новые столбцы в базу, созданную старой версией программы."""
        added = {
            "clients": {"explicit_consent": "INTEGER NOT NULL DEFAULT 0"},
        }
        for table, columns in added.items():
            existing = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
            for column, ddl in columns.items():
                if column not in existing:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------ helpers

    def _one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def _all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def _scalar(self, sql: str, params: tuple = ()) -> Any:
        row = self.conn.execute(sql, params).fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------ clients

    def create_client(
        self,
        *,
        name: str,
        bot_token: str,
        owner_code: str,
        bot_username: str | None = None,
        knowledge: str = "",
        contacts: str | None = None,
        paid_until: str | None = None,
        monthly_fee: int | None = None,
    ) -> int:
        cur = self.conn.execute(
            """INSERT INTO clients (name, bot_token, bot_username, knowledge, contacts, owner_code,
                                    paid_until, monthly_fee, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, bot_token, bot_username, knowledge, contacts, owner_code, paid_until, monthly_fee, now_iso()),
        )
        return int(cur.lastrowid)

    def get_client(self, client_id: int) -> dict[str, Any] | None:
        return self._one("SELECT * FROM clients WHERE id = ?", (client_id,))

    def get_client_by_token(self, token: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM clients WHERE bot_token = ?", (token,))

    def list_clients(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return self._all("SELECT * FROM clients WHERE status = ? ORDER BY id", (status,))
        return self._all("SELECT * FROM clients ORDER BY id")

    def update_client(self, client_id: int, **fields: Any) -> None:
        unknown = set(fields) - CLIENT_FIELDS
        if unknown:
            raise ValueError(f"неизвестные поля клиента: {unknown}")
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(f"UPDATE clients SET {cols} WHERE id = ?", (*fields.values(), client_id))

    def delete_client(self, client_id: int) -> None:
        self.conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))

    # ------------------------------------------------------------ owners

    def add_owner(self, client_id: int, chat_id: int, name: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO owners (client_id, chat_id, name, created_at) VALUES (?, ?, ?, ?)",
            (client_id, chat_id, name, now_iso()),
        )

    def remove_owner(self, client_id: int, chat_id: int) -> None:
        self.conn.execute("DELETE FROM owners WHERE client_id = ? AND chat_id = ?", (client_id, chat_id))

    def remove_all_owners(self, client_id: int) -> None:
        self.conn.execute("DELETE FROM owners WHERE client_id = ?", (client_id,))

    def list_owners(self, client_id: int) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM owners WHERE client_id = ? ORDER BY created_at", (client_id,))

    def is_owner(self, client_id: int, chat_id: int) -> bool:
        return bool(self._scalar("SELECT 1 FROM owners WHERE client_id = ? AND chat_id = ?", (client_id, chat_id)))

    # ------------------------------------------------------------ sessions

    def get_session(self, client_id: int, chat_id: int) -> tuple[str, dict[str, Any]]:
        row = self._one("SELECT state, data FROM sessions WHERE client_id = ? AND chat_id = ?", (client_id, chat_id))
        if not row:
            return "idle", {}
        try:
            data = json.loads(row["data"]) or {}
        except json.JSONDecodeError:
            data = {}
        return row["state"], data

    def save_session(self, client_id: int, chat_id: int, state: str, data: dict[str, Any]) -> None:
        self.conn.execute(
            """INSERT INTO sessions (client_id, chat_id, state, data, updated_at) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (client_id, chat_id) DO UPDATE SET state = excluded.state, data = excluded.data,
                                                            updated_at = excluded.updated_at""",
            (client_id, chat_id, state, json.dumps(data, ensure_ascii=False), now_iso()),
        )

    # ------------------------------------------------------------ messages

    def add_message(self, client_id: int, chat_id: int, role: str, text: str) -> None:
        self.conn.execute(
            "INSERT INTO messages (client_id, chat_id, role, text, created_at) VALUES (?, ?, ?, ?, ?)",
            (client_id, chat_id, role, text, now_iso()),
        )

    def recent_messages(self, client_id: int, chat_id: int, limit: int) -> list[dict[str, Any]]:
        rows = self._all(
            "SELECT role, text, created_at FROM messages WHERE client_id = ? AND chat_id = ? ORDER BY id DESC LIMIT ?",
            (client_id, chat_id, limit),
        )
        rows.reverse()
        return rows

    def count_dialogs(self, client_id: int, since_iso: str) -> int:
        return int(
            self._scalar(
                "SELECT COUNT(DISTINCT chat_id) FROM messages WHERE client_id = ? AND created_at >= ? AND role = 'user'",
                (client_id, since_iso),
            )
            or 0
        )

    # ------------------------------------------------------------ leads

    def create_lead(
        self,
        *,
        client_id: int,
        chat_id: int,
        source: str,
        name: str | None = None,
        phone: str | None = None,
        request: str | None = None,
        preferred_time: str | None = None,
        tg_username: str | None = None,
        tg_name: str | None = None,
    ) -> int:
        ts = now_iso()
        cur = self.conn.execute(
            """INSERT INTO leads (client_id, chat_id, tg_username, tg_name, name, phone, request, preferred_time,
                                  source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (client_id, chat_id, tg_username, tg_name, name, phone, request, preferred_time, source, ts, ts),
        )
        return int(cur.lastrowid)

    def get_lead(self, lead_id: int) -> dict[str, Any] | None:
        return self._one("SELECT * FROM leads WHERE id = ?", (lead_id,))

    def update_lead(self, lead_id: int, **fields: Any) -> None:
        unknown = set(fields) - LEAD_FIELDS
        if unknown:
            raise ValueError(f"неизвестные поля заявки: {unknown}")
        if not fields:
            return
        fields["updated_at"] = now_iso()
        cols = ", ".join(f"{k} = ?" for k in fields)
        self.conn.execute(f"UPDATE leads SET {cols} WHERE id = ?", (*fields.values(), lead_id))

    def recent_lead_for_chat(self, client_id: int, chat_id: int, within_minutes: int) -> dict[str, Any] | None:
        since = iso(utcnow() - timedelta(minutes=within_minutes))
        return self._one(
            """SELECT * FROM leads WHERE client_id = ? AND chat_id = ? AND created_at >= ?
               ORDER BY id DESC LIMIT 1""",
            (client_id, chat_id, since),
        )

    def list_leads(self, client_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        if limit:
            rows = self._all("SELECT * FROM leads WHERE client_id = ? ORDER BY id DESC LIMIT ?", (client_id, limit))
        else:
            rows = self._all("SELECT * FROM leads WHERE client_id = ? ORDER BY id DESC", (client_id,))
        return rows

    def count_leads(self, client_id: int | None, since_iso: str) -> int:
        if client_id is None:
            return int(self._scalar("SELECT COUNT(*) FROM leads WHERE created_at >= ?", (since_iso,)) or 0)
        return int(
            self._scalar("SELECT COUNT(*) FROM leads WHERE client_id = ? AND created_at >= ?", (client_id, since_iso))
            or 0
        )

    def add_notification(self, client_id: int, owner_chat_id: int, message_id: int, lead_id: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO lead_notifications (client_id, owner_chat_id, message_id, lead_id) VALUES (?, ?, ?, ?)",
            (client_id, owner_chat_id, message_id, lead_id),
        )

    def find_notification(self, client_id: int, owner_chat_id: int, message_id: int) -> int | None:
        value = self._scalar(
            "SELECT lead_id FROM lead_notifications WHERE client_id = ? AND owner_chat_id = ? AND message_id = ?",
            (client_id, owner_chat_id, message_id),
        )
        return int(value) if value is not None else None

    # ------------------------------------------------------------ usage

    def add_ai_call(self, client_id: int, chat_id: int, day: str) -> None:
        self.conn.execute(
            """INSERT INTO usage (client_id, chat_id, day, ai_calls) VALUES (?, ?, ?, 1)
               ON CONFLICT (client_id, chat_id, day) DO UPDATE SET ai_calls = ai_calls + 1""",
            (client_id, chat_id, day),
        )

    def user_ai_calls(self, client_id: int, chat_id: int, day: str) -> int:
        return int(
            self._scalar(
                "SELECT ai_calls FROM usage WHERE client_id = ? AND chat_id = ? AND day = ?", (client_id, chat_id, day)
            )
            or 0
        )

    def client_ai_calls(self, client_id: int | None, month: str) -> int:
        """month в формате ГГГГ-ММ."""
        if client_id is None:
            return int(self._scalar("SELECT SUM(ai_calls) FROM usage WHERE day LIKE ?", (f"{month}-%",)) or 0)
        return int(
            self._scalar("SELECT SUM(ai_calls) FROM usage WHERE client_id = ? AND day LIKE ?", (client_id, f"{month}-%"))
            or 0
        )

    # ------------------------------------------------------------ admins

    def add_admin(self, chat_id: int) -> None:
        self.conn.execute("INSERT OR IGNORE INTO admins (chat_id, created_at) VALUES (?, ?)", (chat_id, now_iso()))

    def list_admins(self) -> list[int]:
        return [int(r["chat_id"]) for r in self._all("SELECT chat_id FROM admins ORDER BY created_at")]

    def is_admin(self, chat_id: int) -> bool:
        return bool(self._scalar("SELECT 1 FROM admins WHERE chat_id = ?", (chat_id,)))

    def get_admin_session(self, chat_id: int) -> tuple[str, dict[str, Any]]:
        row = self._one("SELECT state, data FROM admin_sessions WHERE chat_id = ?", (chat_id,))
        if not row:
            return "idle", {}
        try:
            return row["state"], json.loads(row["data"]) or {}
        except json.JSONDecodeError:
            return row["state"], {}

    def save_admin_session(self, chat_id: int, state: str, data: dict[str, Any]) -> None:
        self.conn.execute(
            """INSERT INTO admin_sessions (chat_id, state, data, updated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT (chat_id) DO UPDATE SET state = excluded.state, data = excluded.data,
                                                 updated_at = excluded.updated_at""",
            (chat_id, state, json.dumps(data, ensure_ascii=False), now_iso()),
        )

    # ------------------------------------------------------------ kv

    def kv_get(self, key: str) -> str | None:
        return self._scalar("SELECT value FROM kv WHERE key = ?", (key,))

    def kv_set(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # ------------------------------------------------------------ cleanup

    def cleanup(self, messages_days: int, leads_days: int) -> dict[str, int]:
        """Удаляет старые диалоги и заявки (минимизация персональных данных)."""
        removed = {"messages": 0, "leads": 0, "usage": 0}
        if messages_days > 0:
            cur = self.conn.execute("DELETE FROM messages WHERE created_at < ?", (days_ago_iso(messages_days),))
            removed["messages"] = cur.rowcount
            self.conn.execute("DELETE FROM sessions WHERE updated_at < ?", (days_ago_iso(messages_days),))
        if leads_days > 0:
            cur = self.conn.execute("DELETE FROM leads WHERE created_at < ?", (days_ago_iso(leads_days),))
            removed["leads"] = cur.rowcount
        cur = self.conn.execute("DELETE FROM usage WHERE day < ?", (days_ago_iso(400)[:10],))
        removed["usage"] = cur.rowcount
        return removed
