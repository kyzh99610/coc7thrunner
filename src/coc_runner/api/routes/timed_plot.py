from __future__ import annotations

from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.routes.web_app import _redirect_with_result, _exception_status_code, _render_app_keeper_from_service
from coc_runner.application.session_service import SessionService
from coc_runner.application.timed_plot import advance_to_next_timed_plot, resolve_timed_plot
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperClockPlanRequest, KeeperNextTimedPlotRequest, KeeperTimedPlotRequest, KeeperTimedPlotResponse
from coc_runner.api.web_problems import explain


router = APIRouter()
PREFIX = "/sessions/{session_id}/keeper/timed-plot/{plan_id}"
PRIVATE_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "same-origin"}


@router.post(PREFIX, response_model=KeeperTimedPlotResponse, status_code=201)
def resolve_plot_api(session_id: str, plan_id: str, request: KeeperTimedPlotRequest, response: Response,
                     service: SessionService = Depends(get_session_service)) -> KeeperTimedPlotResponse:
    response.headers.update(PRIVATE_HEADERS)
    try:
        return resolve_timed_plot(service, session_id, plan_id, request)
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        raise HTTPException(status_code=_exception_status_code(exc), detail=explain(exc), headers=PRIVATE_HEADERS) from exc


async def _read_form(request: Request, *, allowed: frozenset[str]) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, strict_parsing=True, errors="strict",
                          max_num_fields=len(allowed))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    values = dict(pairs)
    if len(values) != len(pairs) or not values.keys() <= allowed:
        raise ValueError("这次没有保存。请刷新页面再试。")
    return values


@router.post("/app" + PREFIX)
async def resolve_plot_form(session_id: str, plan_id: str, request: Request,
                            service: SessionService = Depends(get_session_service)) -> Response:
    values: dict[str, str] = {}
    try:
        values = await _read_form(request, allowed=frozenset({
            "operator_id", "expected_state_version", "decision", "text", "confirmed", "recipient_actor_id",
            "expected_track_value", "expected_shared_value", "recall_revision",
        }))
        payload = KeeperTimedPlotRequest.model_validate({
            **values, "text": values.get("text") or ("这次用不上" if values.get("decision") == "skip" else ""),
            "expected_state_version": int(values.get("expected_state_version", "0")),
            "expected_track_value": int(values["expected_track_value"]) if "expected_track_value" in values else None,
            "expected_shared_value": int(values["expected_shared_value"]) if "expected_shared_value" in values else None,
            "confirmed": values.get("confirmed") == "true",
        })
        resolve_timed_plot(service, session_id, plan_id, payload)
        response = _redirect_with_result(f'/app/sessions/{quote(session_id, safe="")}/keeper',
                                       result="timed-plot-narrated" if payload.decision == "narrate" else "timed-plot-skipped",
                                       fragment="keeper-timed-plot")
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        response = _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
            timed_plot_values={**values, "plan_id": plan_id})
    response.headers.update(PRIVATE_HEADERS)
    return response


@router.post("/app/sessions/{session_id}/keeper/world-time/advance-to-next-event")
async def advance_to_next_event_form(session_id: str, request: Request,
                                     service: SessionService = Depends(get_session_service)) -> Response:
    try:
        values = await _read_form(request, allowed=frozenset({"operator_id", "expected_state_version", "advance_confirmed",
                                                             "keep_pending_actions_confirmed"}))
        if "keep_pending_actions_confirmed" in values and values["keep_pending_actions_confirmed"] != "true":
            raise ValueError("请勾选确认：还没处理的行动先留着。")
        result = advance_to_next_timed_plot(service, session_id, KeeperNextTimedPlotRequest.model_validate({
            **values, "expected_state_version": int(values.get("expected_state_version", "0")),
            "advance_confirmed": values.get("advance_confirmed") == "true",
            "keep_pending_actions_confirmed": values.get("keep_pending_actions_confirmed") == "true",
        }))
        response = _redirect_with_result(f'/app/sessions/{quote(session_id, safe="")}/keeper',
            result="keeper-time-advanced", fragment="keeper-timed-plot", receipt_event_id=result.authoritative_event.event_id)
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        response = _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))
    response.headers.update(PRIVATE_HEADERS)
    return response


@router.post("/app/sessions/{session_id}/keeper/world-time/plan")
async def clock_plan_form(session_id: str, request: Request,
                          service: SessionService = Depends(get_session_service)) -> Response:
    try:
        values = await _read_form(request, allowed=frozenset({
            "operator_id", "expected_state_version", "decision", "confirmed", "label", "hours", "minutes",
        }))
        decision = values.get("decision")
        supplied_duration = "hours" in values or "minutes" in values
        planned = None
        if decision == "start":
            hours, minutes = int(values.get("hours", "")), int(values.get("minutes", ""))
            if not (0 <= hours <= 168 and 0 <= minutes <= 59):
                raise ValueError("小时填 0 到 168，分钟填 0 到 59。")
            planned = hours * 60 + minutes
        elif supplied_duration:
            raise ValueError("继续或放弃时不能另填时长。")
        payload = KeeperClockPlanRequest.model_validate({
            "operator_id": values.get("operator_id"), "expected_state_version": int(values.get("expected_state_version", "0")),
            "decision": decision, "confirmed": values.get("confirmed") == "true", "label": values.get("label") or ("时间往前走" if decision == "start" else None),
            "planned_minutes": planned,
        })
        result = service.apply_keeper_clock_plan(session_id, payload)
        response = _redirect_with_result(
            f'/app/sessions/{quote(session_id, safe="")}/keeper',
            result="keeper-time-advanced" if result else "keeper-clock-plan-discarded",
            fragment="keeper-world-time",
            receipt_event_id=result.authoritative_event.event_id if result else None,
        )
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        response = _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc))
    response.headers.update(PRIVATE_HEADERS)
    return response
