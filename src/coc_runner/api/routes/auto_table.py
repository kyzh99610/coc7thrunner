"""The switch for letting the local AI run a table or fill a seat."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_local_llm_service, get_session_service
from coc_runner.api.web_auto_table import AI_KEEPER, ANCHOR, chosen_tempers
from coc_runner.api.web_forms import read_form_payload
from coc_runner.api.web_live_table import wait_for_change
from coc_runner.api.web_navigation import session_path
from coc_runner.application.auto_table import AutoTableService
from coc_runner.application.auto_table_runner import MOST_ROUNDS, all_ai
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState

router = APIRouter(prefix="/app", tags=["web-app"])
player_router = APIRouter(prefix="/app", tags=["web-app"])
_TROUBLE = (ValueError, ConflictError, LookupError, PermissionError)


def _open(sessions: SessionService, session_id: str) -> SessionState:
    if (session := sessions.repository.get(session_id)) is None:
        raise LookupError("没有这个团。")
    return session


def _refused(session_id: str, sessions: SessionService, llm: LocalLLMService, exc: Exception) -> Response:
    from coc_runner.api.routes.web_app import _exception_status_code, _render_app_keeper_from_service

    return _render_app_keeper_from_service(service=sessions, session_id=session_id, local_llm_service=llm,
                                           detail={"message": str(exc)}, status_code=_exception_status_code(exc))


@router.post("/sessions/{session_id}/keeper/auto-table", response_class=HTMLResponse)
async def choose_seats(
    session_id: str, request: Request, sessions: SessionService = Depends(get_session_service),
    llm: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    form = await read_form_payload(request)
    version, runner = form.get("expected_state_version") or "", sessions.auto_tables
    try:
        if not version.isascii() or not version.isdecimal() or len(version) > 16:
            raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
        session = await run_in_threadpool(_open, sessions, session_id)
        chosen = chosen_tempers(form)
        tempers = {person.actor_id: chosen[number] for number, person in enumerate(session.participants, start=1) if number in chosen}
        await run_in_threadpool(
            runner.table.seat, session_id, operator_id=form.get("operator_id") or "", keeper=form.get(AI_KEEPER) == "yes",
            seats=list(tempers), tempers=tempers, expected_version=int(version))
        await run_in_threadpool(runner.forget, session_id)
    except _TROUBLE as exc:
        return _refused(session_id, sessions, llm, exc)
    return RedirectResponse(session_path(session_id, "keeper") + f"#{ANCHOR}", status_code=303)


@router.post("/sessions/{session_id}/keeper/auto-table/run", response_class=HTMLResponse)
async def run_table(
    session_id: str, request: Request, sessions: SessionService = Depends(get_session_service),
    llm: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    what, runner = (await read_form_payload(request)).get("run") or "", sessions.auto_tables
    try:
        session = await run_in_threadpool(_open, sessions, session_id)
        if session.auto_table is None:
            raise ConflictError("还没有让 AI 上桌。")
        if what == "stop":
            await run_in_threadpool(runner.stop, session_id)
        elif not llm.enabled:
            raise ConflictError("本地 AI 没有打开，请先到「本地 AI」里选一个模型。")
        elif all_ai(session):
            runner.start(session_id, rounds={"1": 1, "5": 5}.get(what, MOST_ROUNDS))
        else:
            runner.start(session_id)
    except _TROUBLE as exc:
        return _refused(session_id, sessions, llm, exc)
    return RedirectResponse(session_path(session_id, "keeper") + f"#{ANCHOR}", status_code=303)


@router.post("/sessions/{session_id}/investigator/{viewer_id}/auto-table/go", response_class=HTMLResponse)
async def go_on(session_id: str, viewer_id: str, sessions: SessionService = Depends(get_session_service)) -> Response:
    """A player on this computer wakes the AI Keeper up again. It only ever goes on with what was already allowed."""
    session = await run_in_threadpool(_open, sessions, session_id)
    if session.auto_table and session.auto_table.keeper and not all_ai(session):
        sessions.auto_tables.start(session_id)
    return RedirectResponse(session_path(session_id, "investigator", viewer_id), status_code=303)


@router.get("/sessions/{session_id}/keeper/auto-table/changes", include_in_schema=False)
@router.get("/sessions/{session_id}/investigator/{viewer_id}/auto-table/changes", include_in_schema=False)
async def changes(
    session_id: str, request: Request, since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20),
    sessions: SessionService = Depends(get_session_service),
) -> JSONResponse:
    return await wait_for_change(request, lambda: sessions.auto_tables.page_version(session_id), since, wait)


@player_router.post("/sessions/{session_id}/investigator/{viewer_id}/leave-it", response_class=HTMLResponse)
async def leave_it(session_id: str, viewer_id: str, sessions: SessionService = Depends(get_session_service)) -> Response:
    """Also reached from the players' own doorway, where there is no model and no runner."""
    from coc_runner.api.routes.web_app import _exception_status_code, _render_app_investigator_from_service

    try:
        await run_in_threadpool(AutoTableService(sessions).settle, session_id, viewer_id)
    except _TROUBLE as exc:
        return _render_app_investigator_from_service(service=sessions, session_id=session_id, viewer_id=viewer_id,
                                                     detail={"message": str(exc)}, status_code=_exception_status_code(exc))
    return RedirectResponse(session_path(session_id, "investigator", viewer_id), status_code=303)
