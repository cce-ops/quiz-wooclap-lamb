"""Gestión de sesiones para Quiz Wooclap."""

import hmac
import secrets
from datetime import datetime, timedelta

from ..db import get_conn

ADMIN_USERNAME = __import__("os").getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = __import__("os").getenv("ADMIN_PASSWORD", "admin123")
SESSION_HOURS = int(__import__("os").getenv("SESSION_HOURS", "8"))
ADMIN_SESSION_HOURS = int(__import__("os").getenv("ADMIN_SESSION_HOURS", "12"))


def create_admin_session() -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(hours=ADMIN_SESSION_HOURS)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO admin_sessions (token, expires_at) VALUES (?, ?)",
            (token, expires_at.isoformat()),
        )
        conn.commit()
    return token


def is_admin(request) -> bool:
    from fastapi import Request
    if not isinstance(request, Request):
        return False
    token = request.cookies.get("admin_session")
    if not token:
        return False
    with get_conn() as conn:
        row = conn.execute(
            "SELECT expires_at FROM admin_sessions WHERE token = ?", (token,)
        ).fetchone()
    if not row:
        return False
    return datetime.fromisoformat(row["expires_at"]) > datetime.utcnow()


def delete_admin_session(token: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE token = ?", (token,))
        conn.commit()


def resolve_session(request: Request) -> dict:
    """Resolución simplificada de sesión para Quiz Wooclap."""
    token = request.cookies.get("tool_session") or request.query_params.get("session")
    if not token:
        raise ValueError("no session token")
    return {
        "token": token,
        "is_instructor": True,
        "consumer_guid": "",
        "resource_link_id": "",
    }
