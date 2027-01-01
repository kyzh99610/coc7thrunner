"""Talk across the table, and a change of mind before the dice are thrown."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.web_forms import read_form_payload
from coc_runner.api.web_navigation import session_path
from coc_runner.api.web_problems import explain
from coc_runner.application.auto_table import AutoTableService
from coc_runner.application.session_service import SessionService
from coc_runner.application.table_talk import say_aside
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.table_talk import TableTalkRequest

router = APIRouter(prefix="/app", tags=["web-app"])
player_router = APIRouter(prefix="/app", tags=["web-app"])
_TROUBLE = (ValidationError, ValueError, ConflictError, LookupError, PermissionError)


def _player_page(sessions: SessionService, session_id: str, viewer_id: str, exc: Exception) -> Response:
    from coc_runner.api.routes.web_app import _exception_status_code, _render_app_investigator_from_service

    return _render_app_investigator_from_service(service=sessions, session_id=session_id, viewer_id=viewer_id,
                                                 detail=explain(exc), status_code=_exception_status_code(exc))


@player_router.post("/sessions/{session_id}/investigator/{viewer_id}/talk", response_class=HTMLResponse)
async def player_says(session_id: str, viewer_id: str, request: Request, sessions: SessionService = Depends(get_session_service)) -> Response:
    try:
        form = await read_form_payload(request, reject_duplicates=True)
        await run_in_threadpool(say_aside, sessions, session_id, TableTalkRequest(
            actor_id=viewer_id, text=form.get("text") or "", private=form.get("private") == "true"))
    except _TROUBLE as exc:
        return _player_page(sessions, session_id, viewer_id, exc)
    return RedirectResponse(session_path(session_id, "investigator", viewer_id) + "#investigator-recent-visible-events", status_code=303)


@player_router.post("/sessions/{session_id}/investigator/{viewer_id}/rethink", response_class=HTMLResponse)
async def rethink(session_id: str, viewer_id: str, sessions: SessionService = Depends(get_session_service)) -> Response:
    try:
        await run_in_threadpool(AutoTableService(sessions).rethink, session_id, viewer_id)
    except _TROUBLE as exc:
        return _player_page(sessions, session_id, viewer_id, exc)
    return RedirectResponse(session_path(session_id, "investigator", viewer_id) + "#investigator-action-tools", status_code=303)


@router.post("/sessions/{session_id}/keeper/talk", response_class=HTMLResponse)
async def keeper_says(session_id: str, request: Request, sessions: SessionService = Depends(get_session_service)) -> Response:
    from coc_runner.api.routes.web_app import _exception_status_code, _render_app_keeper_from_service

    try:
        form = await read_form_payload(request, reject_duplicates=True)
        await run_in_threadpool(lambda: say_aside(
            sessions, session_id, TableTalkRequest(actor_id=form.get("operator_id") or "", text=form.get("text") or ""), keeper=True))
    except _TROUBLE as exc:
        return _render_app_keeper_from_service(service=sessions, session_id=session_id, detail=explain(exc), status_code=_exception_status_code(exc))
    return RedirectResponse(session_path(session_id, "keeper") + "#keeper-recent-table-events", status_code=303)
