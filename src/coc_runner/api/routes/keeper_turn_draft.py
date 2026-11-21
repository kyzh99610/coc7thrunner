from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_local_llm_service, get_session_service
from coc_runner.application.keeper_turn_draft import (
    KeeperOfflineTurnDraftRequest, KeeperTurnDraftRequest, LocalTurnDraftUnavailable,
)
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError


router = APIRouter(prefix="/app", tags=["web-app"])


def _state_version(form: dict[str, str]) -> int:
    value = form.get("expected_state_version") or ""
    if not value.isascii() or not value.isdecimal() or len(value) > 16:
        raise ValueError("请刷新并核对桌面版本。")
    return int(value)


@router.post("/sessions/{session_id}/keeper/offline-turn-draft", response_class=HTMLResponse)
async def prepare_offline_turn_draft(
    session_id: str, request: Request,
    sessions: SessionService = Depends(get_session_service),
    llm: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    from coc_runner.api.routes.web_app import _read_form_payload, _render_app_keeper_from_service

    form = await _read_form_payload(request)
    try:
        payload = KeeperOfflineTurnDraftRequest(
            operator_id=form.get("operator_id") or "",
            source_player_action_id=form.get("source_player_action_id") or "",
            expected_state_version=_state_version(form),
            prepare_confirmed=form.get("prepare_confirmed") == "true",
        )
        await run_in_threadpool(request.app.state.keeper_turn_draft_service.prepare_offline, session_id, payload)
        return RedirectResponse(f"/app/sessions/{session_id}/keeper#keeper-draft-review", status_code=303)
    except (ValueError, ConflictError, LookupError, PermissionError) as exc:
        status = 403 if isinstance(exc, PermissionError) else 409 if isinstance(exc, ConflictError) else 400
        return _render_app_keeper_from_service(
            service=sessions, session_id=session_id, local_llm_service=llm,
            detail={"message": str(exc)}, status_code=status,
        )


@router.post("/sessions/{session_id}/keeper/local-turn-draft", response_class=HTMLResponse)
async def prepare_local_turn_draft(
    session_id: str, request: Request,
    sessions: SessionService = Depends(get_session_service),
    llm: LocalLLMService = Depends(get_local_llm_service),
) -> Response:
    from coc_runner.api.routes.web_app import _read_form_payload, _render_app_keeper_from_service
    form = await _read_form_payload(request)
    try:
        payload = KeeperTurnDraftRequest(
            operator_id=form.get("operator_id") or "",
            source_player_action_id=form.get("source_player_action_id") or "",
            expected_state_version=_state_version(form),
            authorize_local_generation=form.get("authorize_local_generation") == "true",
        )
        await run_in_threadpool(
            request.app.state.keeper_turn_draft_service.prepare, session_id, payload, llm,
            still_current=lambda: get_local_llm_service(request) is llm,
            commit_guard=request.app.state.local_ai_configuration.commit_guard(),
        )
        return RedirectResponse(f"/app/sessions/{session_id}/keeper#keeper-draft-review", status_code=303)
    except (ValueError, ValidationError, ConflictError, LookupError, PermissionError) as exc:
        status = 503 if isinstance(exc, LocalTurnDraftUnavailable) else 403 if isinstance(exc, PermissionError) else 409 if isinstance(exc, ConflictError) else 400
        return _render_app_keeper_from_service(
            service=sessions, session_id=session_id, local_llm_service=llm,
            detail={"message": str(exc)}, status_code=status,
        )
