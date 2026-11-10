from __future__ import annotations

from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError

from coc_runner.api.dependencies import get_local_llm_service, get_session_service
from coc_runner.api.routes.web_app import _demo_loop_redirect, _exception_status_code, _render_app_keeper_from_service
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNpcScheduleRequest, KeeperNpcScheduleCancelRequest, KeeperNpcScheduleResponse
from coc_runner.error_details import extract_error_detail


router = APIRouter()
PREFIX = "/sessions/{session_id}/keeper/npc-schedule"


def _http_error(exc: Exception) -> HTTPException:
    code = 404 if isinstance(exc, LookupError) else 403 if isinstance(exc, PermissionError) else 409 if isinstance(exc, ConflictError) else 400
    return HTTPException(status_code=code, detail=extract_error_detail(exc))


@router.post(PREFIX, response_model=KeeperNpcScheduleResponse, status_code=201)
def register_schedule(session_id: str, request: KeeperNpcScheduleRequest, response: Response,
                      service: SessionService = Depends(get_session_service)) -> KeeperNpcScheduleResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.register_keeper_npc_schedule(session_id, request)
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        raise _http_error(exc) from exc


@router.post(PREFIX + "/{schedule_id}/cancel", response_model=KeeperNpcScheduleResponse, status_code=201)
def cancel_schedule(session_id: str, schedule_id: str, request: KeeperNpcScheduleCancelRequest, response: Response,
                    service: SessionService = Depends(get_session_service)) -> KeeperNpcScheduleResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return service.cancel_keeper_npc_schedule(session_id, schedule_id, request)
    except (ValueError, LookupError, PermissionError, ConflictError) as exc:
        raise _http_error(exc) from exc


async def _read_form(request: Request, *, cancel: bool = False) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用 NPC 日程表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16 * 1024:
            raise ValueError("日程表单过大，操作未执行。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=16)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("日程表单编码或字段数量无效。") from exc
    allowed = ({"reason", "cancellation_confirmed"} if cancel else
               {"npc_id", "expected_origin_scene_id", "target_scene_id", "game_day", "hour", "minute", "title", "keeper_note", "registration_confirmed"})
    allowed |= {"operator_id", "expected_state_version"}
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in allowed for key, _ in pairs):
        raise ValueError("日程表单含重复或不支持的字段，操作未执行。")
    return dict(pairs)


@router.post("/app" + PREFIX)
async def web_register_schedule(session_id: str, request: Request, service: SessionService = Depends(get_session_service),
                                local_llm_service: LocalLLMService = Depends(get_local_llm_service)) -> Response:
    values: dict[str, str] = {}
    try:
        values = await _read_form(request)
        service.register_keeper_npc_schedule(session_id, KeeperNpcScheduleRequest(
            operator_id=values.get("operator_id", ""), expected_state_version=int(values.get("expected_state_version", "0")),
            npc_id=values.get("npc_id", ""), expected_origin_scene_id=values.get("expected_origin_scene_id") or None,
            target_scene_id=values.get("target_scene_id", ""), game_day=int(values.get("game_day", "0")),
            hour=int(values.get("hour", "-1")), minute=int(values.get("minute", "-1")), title=values.get("title", ""),
            keeper_note=values.get("keeper_note", ""), registration_confirmed=values.get("registration_confirmed") == "true",
        ))
        return _demo_loop_redirect(f"/app/sessions/{session_id}/keeper", result="npc-schedule-registered", fragment="keeper-npc-schedule")
    except (ValueError, ValidationError, LookupError, PermissionError, ConflictError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=extract_error_detail(exc), status_code=_exception_status_code(exc), npc_schedule_values=values)


@router.post("/app" + PREFIX + "/{schedule_id}/cancel")
async def web_cancel_schedule(session_id: str, schedule_id: str, request: Request, service: SessionService = Depends(get_session_service),
                              local_llm_service: LocalLLMService = Depends(get_local_llm_service)) -> Response:
    values: dict[str, str] = {}
    try:
        values = await _read_form(request, cancel=True)
        service.cancel_keeper_npc_schedule(session_id, schedule_id, KeeperNpcScheduleCancelRequest(
            operator_id=values.get("operator_id", ""), expected_state_version=int(values.get("expected_state_version", "0")),
            reason=values.get("reason", ""), cancellation_confirmed=values.get("cancellation_confirmed") == "true",
        ))
        return _demo_loop_redirect(f"/app/sessions/{session_id}/keeper", result="npc-schedule-cancelled", fragment="keeper-npc-schedule")
    except (ValueError, ValidationError, LookupError, PermissionError, ConflictError) as exc:
        return _render_app_keeper_from_service(service=service, session_id=session_id, local_llm_service=local_llm_service,
            detail=extract_error_detail(exc), status_code=_exception_status_code(exc),
            npc_schedule_values={**values, "cancel_schedule_id": schedule_id})
