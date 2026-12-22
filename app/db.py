"""Base de datos SQLite para Quiz Wooclap."""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.getenv("TOOL_DB_PATH", "data/tool.db")


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True) if os.path.dirname(DB_PATH) else None
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admin_sessions (
                token TEXT PRIMARY KEY,
                expires_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tool_visibility (
                tool_id TEXT NOT NULL,
                tab_id TEXT NOT NULL DEFAULT '',
                consumer_guid TEXT NOT NULL DEFAULT '',
                resource_link_id TEXT NOT NULL DEFAULT '',
                visible_for_students INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tool_id, tab_id, consumer_guid, resource_link_id)
            )
        """)
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lti_user_id TEXT NOT NULL,
            consumer_guid TEXT NOT NULL DEFAULT '',
            username TEXT,
            full_name TEXT,
            email TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (lti_user_id, consumer_guid)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            resource_link_id TEXT NOT NULL,
            consumer_guid TEXT NOT NULL DEFAULT '',
            is_instructor INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS lti_nonces (
            nonce TEXT PRIMARY KEY,
            seen_at INTEGER NOT NULL
        )""")
        conn.commit()
    init_tool_visibility_defaults("", "")


def upsert_user(lti_user_id, consumer_guid, username, full_name, email):
    now = datetime.utcnow().isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO users (lti_user_id, consumer_guid, username, full_name, email, created_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (lti_user_id, consumer_guid) DO UPDATE SET
                 username = excluded.username,
                 full_name = excluded.full_name,
                 email = excluded.email""",
            (lti_user_id, consumer_guid, username, full_name, email, now),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM users WHERE lti_user_id = ? AND consumer_guid = ?",
            (lti_user_id, consumer_guid),
        ).fetchone()
        return row["id"]


def get_user(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def check_and_store_nonce(nonce, ttl_seconds=900):
    import time
    now = int(time.time())
    with get_conn() as conn:
        conn.execute("DELETE FROM lti_nonces WHERE seen_at < ?", (now - ttl_seconds,))
        try:
            conn.execute("INSERT INTO lti_nonces (nonce, seen_at) VALUES (?, ?)", (nonce, now))
            conn.commit()
            return True
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Definición de herramientas del Bloque 5 (Quiz Wooclap)
# ---------------------------------------------------------------------------

BLOQUE5_QW_TOOLS: dict[str, dict] = {
    "quiz": {"label": "Quiz Wooclap", "tabs": []},
}


def bloque5_qw_tool_list() -> list[dict]:
    out = []
    for tool_id, info in BLOQUE5_QW_TOOLS.items():
        out.append({
            "tool_id": tool_id,
            "label": info["label"],
            "tabs": info["tabs"],
        })
    return out


def init_tool_visibility_defaults(consumer_guid: str = "", resource_link_id: str = "") -> None:
    with get_conn() as conn:
        for tool_id, info in BLOQUE5_QW_TOOLS.items():
            row = conn.execute(
                """SELECT 1 FROM tool_visibility
                   WHERE tool_id = ? AND tab_id = ''
                     AND consumer_guid = ? AND resource_link_id = ?""",
                (tool_id, consumer_guid, resource_link_id),
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO tool_visibility
                       (tool_id, tab_id, consumer_guid, resource_link_id,
                        visible_for_students, updated_at)
                       VALUES (?, '', ?, ?, 1, ?)""",
                    (tool_id, consumer_guid, resource_link_id, datetime.utcnow().isoformat()),
                )


def get_tool_visibility(
    tool_id: str,
    tab_id: str = "",
    consumer_guid: str = "",
    resource_link_id: str = "",
) -> bool | None:
    with get_conn() as conn:
        row = conn.execute(
            """SELECT visible_for_students FROM tool_visibility
               WHERE tool_id = ? AND tab_id = ?
                 AND consumer_guid = ? AND resource_link_id = ?""",
            (tool_id, tab_id, consumer_guid, resource_link_id),
        ).fetchone()
    if row is None:
        return None
    return bool(row["visible_for_students"])


def is_tool_visible_for_students(
    tool_id: str,
    tab_id: str = "",
    consumer_guid: str = "",
    resource_link_id: str = "",
) -> bool:
    v = get_tool_visibility(tool_id, tab_id, consumer_guid, resource_link_id)
    if v is not None:
        return v
    if consumer_guid or resource_link_id:
        v = get_tool_visibility(tool_id, tab_id, "", "")
        if v is not None:
            return v
    return True


def set_tool_visibility(
    tool_id: str,
    tab_id: str,
    consumer_guid: str,
    visible_for_students: bool,
    resource_link_id: str = "",
) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO tool_visibility
               (tool_id, tab_id, consumer_guid, resource_link_id,
                visible_for_students, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (tool_id, tab_id, consumer_guid, resource_link_id)
               DO UPDATE SET
                 visible_for_students = excluded.visible_for_students,
                 updated_at = excluded.updated_at""",
            (tool_id, tab_id, consumer_guid, resource_link_id,
             int(visible_for_students), datetime.utcnow().isoformat()),
        )


def list_tool_visibility(
    consumer_guid: str = "",
    resource_link_id: str = "",
) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT tool_id, tab_id, visible_for_students, updated_at
               FROM tool_visibility
               WHERE consumer_guid = ? AND resource_link_id = ?
               ORDER BY tool_id, tab_id""",
            (consumer_guid, resource_link_id),
        ).fetchall()
    return [dict(r) for r in rows]
