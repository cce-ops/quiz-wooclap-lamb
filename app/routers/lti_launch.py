"""Lanzamiento LTI 1.1 para Quiz Wooclap (solo profesorado)."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import config, db, sessions
from ..lti import validation

logger = logging.getLogger("lti")
router = APIRouter()


@router.post("/lti/launch")
async def lti_launch(request: Request):
    form = dict((await request.form()))
    launch_url = f"{config.PUBLIC_BASE_URL}/lti/launch"

    ok, reason = validation.validate_launch(form, launch_url)
    if not ok:
        logger.warning("Lanzamiento LTI rechazado: %s", reason)
        return HTMLResponse(
            "<h1>Lanzamiento rechazado</h1><p>Este lanzamiento no pudo verificarse. "
            "Comprueba la consumer key y el secreto compartido en la configuración de tu LMS.</p>",
            status_code=401,
        )

    roles = form.get("roles", "")
    instructor = validation.is_instructor(roles)
    if not instructor:
        return HTMLResponse(
            "<h1>Solo para profesorado</h1><p>Esta herramienta es de uso exclusivo del profesorado.</p>",
            status_code=403,
        )

    consumer_guid = form.get("tool_consumer_instance_guid", "")
    resource_link_id = form.get("resource_link_id", "")
    user_id = db.upsert_user(
        lti_user_id=form.get("user_id", ""),
        consumer_guid=consumer_guid,
        username=form.get("ext_user_username") or form.get("lis_person_sourcedid", ""),
        full_name=form.get("lis_person_name_full", ""),
        email=form.get("lis_person_contact_email_primary", ""),
    )
    token = sessions.create_session(user_id, resource_link_id, consumer_guid, True)

    response = RedirectResponse(url=f"/tools/quiz?session={token}", status_code=303)
    response.set_cookie(
        "tool_session", token, httponly=True, samesite="none", secure=True,
        max_age=config.SESSION_HOURS * 3600,
    )
    return response
