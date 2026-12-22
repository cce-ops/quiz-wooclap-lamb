"""Quiz Wooclap — Generador de cuestionarios con IA (LAMB, LTI 1.1).

Genera cuestionarios tipo test a partir de documentos usando IA.
Herramienta SOLO para profesorado (configurada desde /admin).
No hay BYOK: la IA se llama con credenciales del servidor configuradas en /admin.
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import db, settings_store
from . import sso
from .routers import admin, api, lti_launch, tools

app = FastAPI(title="Quiz Wooclap — Generador de Cuestionarios (LAMB)", docs_url=None, redoc_url=None)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    settings_store.seed_from_env()


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


app.include_router(admin.router)
app.include_router(api.router)
app.include_router(lti_launch.router)
app.include_router(sso.router)
app.include_router(tools.router)

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")
