"""Páginas de herramienta para Quiz Wooclap."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .. import db

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _ctx(demo: bool = False) -> dict:
    return {"session_token": "demo" if demo else "", "is_instructor": True}


@router.get("/demo/quiz", response_class=HTMLResponse)
def demo_page(request: Request):
    if not db.is_tool_visible_for_students("quiz", "", "", ""):
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>Oculto para el alumnado</h1><p>Esta herramienta está oculta por el profesorado.</p>", status_code=403)
    return templates.TemplateResponse(request, "quiz.html", _ctx(True))


@router.get("/tools/quiz", response_class=HTMLResponse)
def tools_page(request: Request):
    token = request.query_params.get("session", "")
    if not token:
        if db.is_tool_visible_for_students("quiz", "", "", ""):
            return templates.TemplateResponse(request, "quiz.html", _ctx(True))
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>Oculto para el alumnado</h1><p>Esta herramienta está oculta por el profesorado.</p>", status_code=403)
    return templates.TemplateResponse(request, "quiz.html", _ctx(False))
