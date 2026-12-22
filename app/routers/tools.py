"""Quiz Wooclap — Generador de cuestionarios con IA — rutas demo y LTI.

Herramienta SOLO para profesorado. Permite:
  1. Subir documentos (PDF, Word, texto) y extraer su contenido en servidor.
  2. Generar un cuestionario tipo test con IA usando credenciales del servidor (/admin).
  3. Editar las preguntas generadas.
  4. Exportar a Excel (.xlsx) compatible con Wooclap.

Rutas /demo/* permiten probar sin LMS (sin auth, IA del servidor).
Rutas /tools/* son de producción y exigen sesión LTI de profesorado.
No hay BYOK: la IA se llama con credenciales configuradas en /admin.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates

from .. import sessions, settings_store
from ..tools import extract as extract_mod

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

_SESSIONS: dict[str, dict] = {}


def _state(key: str) -> dict:
    if key not in _SESSIONS:
        _SESSIONS[key] = {
            "texto_extraido": "",
            "nombre_archivo": "",
            "cuestionario": None,
        }
    return _SESSIONS[key]


def _datos_payload() -> dict:
    return {
        "ia_configurada": settings_store.is_ia_configured(),
    }


def _require_ia() -> JSONResponse | None:
    if not settings_store.is_ia_configured():
        return JSONResponse(
            {"error": "Servicio de IA no configurado. Contacte con el administrador (/admin)."},
            status_code=503,
        )
    return None


# ---------------------------------------------------------------------------
# Páginas
# ---------------------------------------------------------------------------

@router.get("/demo/quiz", response_class=HTMLResponse)
def demo_page(request: Request):
    return templates.TemplateResponse(request, "quiz.html", {
        "session_token": "demo",
        "ia_configurada": settings_store.is_ia_configured(),
    })


@router.get("/tools/quiz", response_class=HTMLResponse)
def tools_page(request: Request):
    try:
        session = sessions.resolve_session(request)
    except HTTPException:
        from fastapi.responses import HTMLResponse
        return HTMLResponse(
            "<h1>Sesión no válida</h1><p>Esta herramienta debe abrirse desde el portal del bloque. "
            "Para probarla sin LMS usa <a href='/demo/quiz'>/demo/quiz</a>.</p>",
            status_code=401,
        )
    is_instructor = bool(session["is_instructor"])
    if not is_instructor:
        from fastapi.responses import HTMLResponse
        return HTMLResponse(
            "<h1>Solo para profesorado</h1><p>Esta herramienta es de uso exclusivo del profesorado.</p>",
            status_code=403,
        )
    return templates.TemplateResponse(request, "quiz.html", {
        "session_token": session["token"],
        "ia_configurada": settings_store.is_ia_configured(),
    })


# ---------------------------------------------------------------------------
# APIs — demo y producción
# ---------------------------------------------------------------------------

@router.get("/demo/datos")
def demo_datos():
    return JSONResponse(_datos_payload())


@router.get("/tools/datos")
def lti_datos(request: Request):
    sessions.require_instructor(request)
    return JSONResponse(_datos_payload())


@router.post("/demo/subir")
async def demo_subir(request: Request, file: UploadFile = File(...)):
    return await _subir_archivo("demo", request, file)


@router.post("/tools/subir")
async def lti_subir(request: Request, file: UploadFile = File(...)):
    sessions.require_instructor(request)
    return await _subir_archivo(sessions.resolve_session(request)["token"], request, file)


async def _subir_archivo(key: str, request: Request, file: UploadFile):
    data = await file.read()
    try:
        texto = extract_mod.extraer_texto(file.filename or "documento", data)
    except Exception as e:
        return JSONResponse({"ok": False, "error": f"No se pudo extraer texto: {e}"}, status_code=400)
    st = _state(key)
    st["texto_extraido"] = texto
    st["nombre_archivo"] = file.filename or "documento"
    st["cuestionario"] = None
    return JSONResponse({
        "ok": True,
        "nombre_archivo": st["nombre_archivo"],
        "chars": len(texto),
        "texto": texto,
        "texto_previo": texto[:500] + ("..." if len(texto) > 500 else ""),
    })


@router.post("/demo/generar")
async def demo_generar(request: Request):
    return await _generar("demo", request)


@router.post("/tools/generar")
async def lti_generar(request: Request):
    sessions.require_instructor(request)
    return await _generar(sessions.resolve_session(request)["token"], request)


async def _generar(key: str, request: Request):
    err = _require_ia()
    if err is not None:
        return err
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Cuerpo de petición inválido."}, status_code=400)
    st = _state(key)
    texto = body.get("texto") or st.get("texto_extraido", "")
    if not texto:
        return JSONResponse({"error": "No hay texto extraído. Sube un documento primero."}, status_code=400)
    num_preguntas = int(body.get("num_preguntas", 5))
    instrucciones = body.get("instrucciones", "") or ""
    try:
        from .. import ia_client
        prompt_ia = (
            "Eres un profesor de ingeniería que diseña exámenes. Devuelves SIEMPRE un objeto JSON válido "
            "(sin markdown, sin comentarios, sin texto fuera del JSON).\n\n"
            "ESQUEMA JSON:\n"
            "{\n"
            '  "titulo": "string",\n'
            '  "asignatura": "string",\n'
            '  "preguntas": [\n'
            "    {\n"
            '      "id": "q1",\n'
            '      "enunciado": "string",\n'
            '      "opciones": [\n'
            '        {"id": "a", "texto": "string"},\n'
            '        {"id": "b", "texto": "string"},\n'
            '        {"id": "c", "texto": "string"},\n'
            '        {"id": "d", "texto": "string"}\n'
            "      ],\n"
            '      "opcion_correcta": "a",\n'
            '      "justificacion": "string"\n'
            "    }\n"
            "  ]\n"
            "}\n\n"
            "INSTRUCCIONES:\n"
            "- Genera exactamente " + str(num_preguntas) + " preguntas tipo test de 4 opciones cada una.\n"
            "- Cada pregunta tiene un enunciado, 4 opciones (a, b, c, d), una opción correcta y una justificación breve.\n"
            "- Usa el siguiente material como fuente: " + texto[:8000] + "\n"
            "- " + instrucciones + "\n"
            "- Responde SOLO el JSON, sin texto adicional.\n"
        )
        data = await ia_client.generar_texto(
            "",
            partes_extra=[{"text": prompt_ia}],
            modelos=None,
            temperature=0.3,
            max_tokens=2000,
            timeout=120.0,
        )
        texto_ia = ""
        try:
            texto_ia = data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            texto_ia = str(data)
        # Extraer JSON del texto de la IA
        import json as _json
        import re as _re
        s = texto_ia.strip()
        s = _re.sub(r"^```json\s*", "", s, flags=_re.I).replace("```", "").strip()
        inicio = s.find("{")
        fin = s.rfind("}")
        if inicio != -1 and fin > inicio:
            s = s[inicio:fin + 1]
        cuestionario = _json.loads(s)
        st["cuestionario"] = cuestionario
        return JSONResponse({"ok": True, "cuestionario": cuestionario})
    except Exception as e:
        return JSONResponse({"error": f"Error al generar con IA: {e}"}, status_code=502)


@router.post("/demo/exportar")
async def demo_exportar(request: Request):
    return await _exportar("demo", request)


@router.post("/tools/exportar")
async def lti_exportar(request: Request):
    sessions.require_instructor(request)
    return await _exportar(sessions.resolve_session(request)["token"], request)


async def _exportar(key: str, request: Request):
    st = _state(key)
    cuestionario = st.get("cuestionario")
    try:
        body = await request.json()
        if isinstance(body, dict) and isinstance(body.get("cuestionario"), dict):
            cuestionario = body["cuestionario"]
    except Exception:
        pass
    if not cuestionario:
        return JSONResponse({"error": "No hay cuestionario generado. Genera primero con IA."}, status_code=400)
    try:
        import openpyxl
        import io
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Cuestionario"
        ws.append(["Pregunta", "Opción A", "Opción B", "Opción C", "Opción D", "Respuesta Correcta", "Justificación"])
        for p in cuestionario.get("preguntas", []):
            opciones = p.get("opciones", [])
            op_textos = {o.get("id", ""): o.get("texto", "") for o in opciones}
            ws.append([
                p.get("enunciado", ""),
                op_textos.get("a", ""),
                op_textos.get("b", ""),
                op_textos.get("c", ""),
                op_textos.get("d", ""),
                p.get("opcion_correcta", ""),
                p.get("justificacion", ""),
            ])
        buf = io.BytesIO()
        wb.save(buf)
        nombre = (st.get("nombre_archivo") or "cuestionario").rsplit(".", 1)[0] + "-cuestionario.xlsx"
        return Response(
            buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )
    except Exception as e:
        return JSONResponse({"error": f"Error al exportar: {e}"}, status_code=500)
