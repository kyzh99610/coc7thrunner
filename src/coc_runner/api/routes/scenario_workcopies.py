"""Scenario drafts, kept for the browser that wrote them."""
from __future__ import annotations

import secrets
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from coc_runner.api.campaign_setup import list_imported_character_options
from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.routes.scenario_authoring import CANNOT_READ, _cannot_open, status_of, store_workcopy, workcopies
from coc_runner.api.routes.scenario_follow_up import _source
from coc_runner.api.scenario_form import Problem, problems, read_authoring_form
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, where_drafts_are, writer_token
from coc_runner.api.web_reading_room import render_reading_choice
from coc_runner.api.web_scenario_editor import LIBRARY, NO_STORE, render_editor, render_library
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState


router = APIRouter()
FOLLOW_UP_PREFIX = "/app/sessions/{session_id}/keeper/follow-up/scenario/workcopies"


@router.get(LIBRARY)
def library(request: Request, session_id: str | None = None, service: SessionService = Depends(get_session_service)) -> Response:
    try:
        source = _source(service, session_id) if session_id else None
    except (LookupError, ConflictError) as exc:
        return _cannot_open(str(exc), 404)
    token = writer_token(request) or secrets.token_hex(32)
    if source is None:
        return ensure_writer_cookie(request, library_page(request, token=token), token)
    return ensure_writer_cookie(request, render_library(workcopies(request).list(token), source=source, shelf=where_drafts_are(request)), token)


def library_page(request: Request, *, token: str = "", error: str = "", status: int = 200) -> HTMLResponse:
    room = request.app.state.reading_room
    return render_library(workcopies(request).list(token or writer_token(request) or secrets.token_hex(32)), source=None, shelf=where_drafts_are(request),
                          error=error, status=status, reading=render_reading_choice(room.job, ready=room.model().enabled))


@router.get(LIBRARY + "/{draft_id}")
def open_workcopy(
    draft_id: str, request: Request, session_id: str | None = None,
    service: SessionService = Depends(get_session_service), knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    try:
        item = workcopies(request).get(writer_token(request), draft_id)
        source = _source(service, session_id) if session_id else None
    except (LookupError, PermissionError, ConflictError) as exc:
        return _cannot_open(str(exc), 404)
    values = dict(item.content.fields, start_request_id=uuid4().hex, workcopy_id=item.draft_id, workcopy_revision=str(item.revision))
    if source:
        values["expected_state_version"] = str(source.state_version)
    return render_editor(values, list_imported_character_options(knowledge) if source else [], follow_up_source=source)


@router.get(LIBRARY + "/{draft_id}/export")
def export_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = workcopies(request).get(writer_token(request), draft_id)
    except (LookupError, PermissionError) as exc:
        return _cannot_open(str(exc), 404)
    name = quote(f"{item.title}.cocdraft", safe="")
    return JSONResponse(item.content.model_dump(mode="json"), headers={
        **NO_STORE, "Content-Disposition": f"attachment; filename=\"scenario.cocdraft\"; filename*=UTF-8''{name}"})


@router.post(LIBRARY + "/{draft_id}/delete")
def delete_workcopy(draft_id: str, request: Request, session_id: str | None = None) -> Response:
    try:
        workcopies(request).delete(writer_token(request), draft_id)
    except (LookupError, PermissionError) as exc:
        return _cannot_open(str(exc), 404)
    back = LIBRARY + (f'?session_id={quote(session_id, safe="")}' if session_id else "")
    return RedirectResponse(back, status_code=303, headers=NO_STORE)


async def _save(
    request: Request, knowledge: KnowledgeService, *, source: SessionState | None = None, copy: bool = False,
) -> Response:
    quietly = request.headers.get("x-coc-autosave") == "1"
    values: dict[str, str] = {}
    token = writer_token(request) or secrets.token_hex(32)
    try:
        values = await read_authoring_form(request, follow_up_source=source)
        item = store_workcopy(request, token, values, copy=copy)
    except CANNOT_READ as exc:
        found = problems(exc)
        if isinstance(exc, ConflictError):
            found = [Problem("这份草稿在另一个窗口里改过了。点“另存一份”可以留住这里写的。")]
        if quietly:
            return JSONResponse({"message": found[0].text}, status_code=status_of(exc), headers=NO_STORE)
        return render_editor(values, list_imported_character_options(knowledge) if source else [], follow_up_source=source,
                             problems=found, status=status_of(exc))
    if quietly:
        return ensure_writer_cookie(request, JSONResponse({"id": item.draft_id, "revision": item.revision}), token)
    return ensure_writer_cookie(request, render_editor(values, list_imported_character_options(knowledge) if source else [], follow_up_source=source,
                         notice="另存好了，现在改的是新的一份。" if copy else "草稿保存好了。"), token)


@router.post(LIBRARY + "/save")
async def save_workcopy(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return await _save(request, knowledge)


@router.post(LIBRARY + "/copy")
async def copy_workcopy(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return await _save(request, knowledge, copy=True)


@router.post(FOLLOW_UP_PREFIX + "/{operation}")
async def save_follow_up_workcopy(
    session_id: str, operation: str, request: Request,
    service: SessionService = Depends(get_session_service), knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    if operation not in {"save", "copy"}:
        return _cannot_open("没有这个操作。", 404)
    try:
        source = _source(service, session_id)
    except (LookupError, ConflictError) as exc:
        return _cannot_open(str(exc), 409)
    return await _save(request, knowledge, source=source, copy=operation == "copy")
