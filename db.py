import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from config import DB_PATH


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db():
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                last_seen TEXT,
                revoked INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def add_device(name, token_hash):
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO devices (name, token_hash, created_at) VALUES (?, ?, ?)",
            (name, token_hash, _now()),
        )
        return cur.lastrowid


def find_active_device(token_hash):
    with closing(_connect()) as conn:
        return conn.execute(
            "SELECT id, name FROM devices WHERE token_hash = ? AND revoked = 0",
            (token_hash,),
        ).fetchone()


def touch_device(device_id):
    with closing(_connect()) as conn, conn:
        conn.execute(
            "UPDATE devices SET last_seen = ? WHERE id = ?", (_now(), device_id)
        )


def list_devices():
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, name, created_at, last_seen, revoked FROM devices ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]


def revoke_device(device_id):
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "UPDATE devices SET revoked = 1 WHERE id = ?", (device_id,)
        )
        return cur.rowcount > 0