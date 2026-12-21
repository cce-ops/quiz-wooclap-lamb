"""Consola de administración para Quiz Wooclap."""

import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import config, settings_store, db

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _check_credentials(username: str, password: str) -> bool:
    return (
        hmac.compare_digest(username, config.ADMIN_USERNAME)
        and hmac.compare_digest(password, config.ADMIN_PASSWORD)
    )


def create_admin_session() -> str:
    import secrets as _secrets
    token = _secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(hours=config.ADMIN_SESSION_HOURS)
    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO admin_sessions (token, expires_at) VALUES (?, ?)",
            (token, expires_at.isoformat()),
        )
        conn.commit()
    return token


def is_admin(request: Request) -> bool:
    token = request.cookies.get("admin_session")
    if not token:
        return False
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT expires_at FROM admin_sessions WHERE token = ?", (token,)
        ).fetchone()
    if not row:
        return False
    return datetime.fromisoformat(row["expires_at"]) > datetime.utcnow()


def delete_admin_session(token: str) -> None:
    with db.get_conn() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE token = ?", (token,))
        conn.commit()


def _admin_ctx(extra: dict | None = None) -> dict:
    ctx = {
        "settings": settings_store.public_view(),
        "configured": settings_store.is_configured(),
        "lti_launch_url": config.LTI_LAUNCH_URL,
        "saved": request.query_params.get("saved") == "1",
        "tools": db.bloque5_qw_tool_list(),
        "visibility": db.list_tool_visibility("", ""),
    }
    if extra:
        ctx.update(extra)
    return ctx


@router.get("/admin/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "admin_login.html", {"error": None})


@router.post("/admin/login")
async def login(request: Request):
    form = await request.form()
    if not _check_credentials(form.get("username", ""), form.get("password", "")):
        return templates.TemplateResponse(
            request, "admin_login.html", {"error": "Credenciales inválidas."},
            status_code=401,
        )
    token = create_admin_session()
    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie("admin_session", token, httponly=True, samesite="lax",
                        max_age=config.ADMIN_SESSION_HOURS * 3600)
    return response


@router.post("/admin/logout")
def logout(request: Request):
    token = request.cookies.get("admin_session")
    if token:
        delete_admin_session(token)
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie("admin_session")
    return response


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    if not is_admin(request):
        return RedirectResponse(url="/admin/login", status_code=303)
    return templates.TemplateResponse(request, "admin.html", _admin_ctx(request))


@router.post("/admin/settings")
async def save_settings(request: Request):
    if not is_admin(request):
        return JSONResponse({"error": "no autorizado"}, status_code=401)
    form = await request.form()

    for key in ("lamb_api_base", "lti_consumer_key", "ia_base_url", "ia_model"):
        value = (form.get(key) or "").strip()
        if value:
            settings_store.set_value(key, value)

    for key in ("lamb_api_key", "lti_secret", "ia_api_key"):
        value = (form.get(key) or "").strip()
        if value:
            settings_store.set_value(key, value)

    return RedirectResponse(url="/admin?saved=1", status_code=303)


# ---------------------------------------------------------------------------
# Gestión de visibilidad de herramientas para el alumnado
# ---------------------------------------------------------------------------

@router.get("/admin/visibility")
def admin_visibility(request: Request):
    if not is_admin(request):
        return JSONResponse({"error": "no autorizado"}, status_code=401)
    return JSONResponse(db.list_tool_visibility("", ""))


@router.post("/admin/visibility")
async def admin_set_visibility(request: Request):
    if not is_admin(request):
        return JSONResponse({"error": "no autorizado"}, status_code=401)
    form = await request.form()
    tool_id = (form.get("tool_id") or "").strip()
    tab_id = (form.get("tab_id") or "").strip()
    visible = (form.get("visible") or "1") == "1"
    if not tool_id:
        return JSONResponse({"error": "tool_id requerido"}, status_code=400)
    db.set_tool_visibility(tool_id, tab_id, "", visible, "")
    return RedirectResponse(url="/admin?saved=1", status_code=303)
