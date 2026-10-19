from __future__ import annotations

from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.web_session_record import render_record_html, render_record_text
from coc_runner.application.session_service import SessionService
from coc_runner.domain.session_record import SessionRecord


router = APIRouter()
RecordFormat = Literal["html", "txt", "json"]


def _download(record: SessionRecord, format: RecordFormat) -> Response:
    if format == "html":
        body, media_type = render_record_html(record), "text/html"
    elif format == "txt":
        body, media_type = "\ufeff" + render_record_text(record), "text/plain"
    else:
        body, media_type = record.model_dump_json(indent=2), "application/json"
    key = sha256(record.session_id.encode("utf-8")).hexdigest()[:12]
    return Response(body, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="session-{key}-{record.audience}.{format}"',
        "Cache-Control": "no-store", "Vary": "Cookie", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    })


def _record(service: SessionService, session_id: str, actor_id: str | None = None) -> SessionRecord:
    try:
        return service.export_readable_session_record(session_id, actor_id=actor_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="找不到此会话或调查员，未生成记录。") from exc


@router.get("/app/sessions/{session_id}/recap/export")
def public_record(
    session_id: str, format: RecordFormat = "html", service: SessionService = Depends(get_session_service),
) -> Response:
    return _download(_record(service, session_id), format)


@router.get("/app/sessions/{session_id}/investigator/{viewer_id}/recap/export")
def investigator_record(
    session_id: str, viewer_id: str, format: RecordFormat = "html", scope: Literal["mine", "public"] = "mine",
    service: SessionService = Depends(get_session_service),
) -> Response:
    # Validate the role even when requesting a public copy through this character's route.
    record = _record(service, session_id, viewer_id)
    if scope == "public":
        record = _record(service, session_id)
    return _download(record, format)
