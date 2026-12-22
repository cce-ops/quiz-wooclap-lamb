"""Gestión de sesiones de administrador."""

import hmac
import os
import secrets
from datetime import datetime, timedelta

from .db import get_conn

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
ADMIN_SESSION_HOURS = int(os.getenv("ADMIN_SESSION_HOURS", "12"))


def create_admin_session() -> str:
    import secrets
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


# --- Sesiones de herramienta (LTI / SSO) -------------------------------------

def create_session(user_id, resource_link_id, consumer_guid, is_instructor, hours=None):
    token = secrets.token_urlsafe(32)
    ttl = hours if hours is not None else SESSION_HOURS
    now = datetime.utcnow()
    expires = (now + timedelta(hours=ttl)).isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO sessions (token, user_id, resource_link_id, consumer_guid,
                                     is_instructor, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (token, user_id, resource_link_id, consumer_guid, int(is_instructor),
             now.isoformat(timespec="seconds"), expires),
        )
        conn.commit()
    return token


def get_session(token):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    if row is None:
        return None
    if datetime.fromisoformat(row["expires_at"]) < datetime.utcnow():
        return None
    return row


def resolve_session(request):
    from fastapi import HTTPException
    token = (
        request.cookies.get("tool_session")
        or request.headers.get("X-Session-Token")
        or request.query_params.get("session")
    )
    if not token:
        raise HTTPException(status_code=401, detail="No hay sesión: lanza la herramienta desde el LMS.")
    session = get_session(token)
    if session is None:
        raise HTTPException(status_code=401, detail="Sesión no encontrada o caducada: vuelve a lanzar la herramienta.")
    return session


def require_instructor(request):
    from fastapi import HTTPException
    session = resolve_session(request)
    if not session["is_instructor"]:
        raise HTTPException(status_code=403, detail="Se requiere el rol de profesorado.")
    return session


def require_student(request):
    from fastapi import HTTPException
    session = resolve_session(request)
    if session["is_instructor"]:
        raise HTTPException(status_code=403, detail="El profesorado no puede usar la vista de estudiante.")
    return session
