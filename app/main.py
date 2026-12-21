"""Quiz Wooclap — Generador de cuestionarios con IA (LAMB, LTI 1.1)."""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import db, settings_store
from .routers import admin, tools

app = FastAPI(title="Quiz Wooclap (LAMB)", docs_url=None, redoc_url=None)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    settings_store.seed_from_env()


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


app.include_router(admin.router)
app.include_router(tools.router)

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")
