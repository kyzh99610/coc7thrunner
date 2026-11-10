from __future__ import annotations

from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.routes.web_app import _demo_loop_redirect, _exception_status_code, _render_app_keeper_from_service
from coc_runner.application.session_service import SessionService
from coc_runner.application.timed_plot import resolve_timed_plot
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperTimedPlotRequest, KeeperTimedPlotResponse
from coc_runner.error_details import extract_error_detail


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
        raise HTTPException(status_code=_exception_status_code(exc), detail=extract_error_detail(exc), headers=PRIVATE_HEADERS) from exc


async def _read_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用固定事件表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16 * 1024:
            raise ValueError("固定事件表单过大，操作未执行。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=5)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("固定事件表单编码或字段数量无效。") from exc
    values = dict(pairs)
    if len(values) != len(pairs) or not values.keys() <= {"operator_id", "expected_state_version", "decision", "text", "confirmed"}:
        raise ValueError("固定事件表单含重复或不支持的字段。")
    return values


@router.post("/app" + PREFIX)
async def resolve_plot_form(session_id: str, plan_id: str, request: Request,
                            service: SessionService = Depends(get_session_service)) -> Response:
    values: dict[str, str] = {}
    try:
        values = await _read_form(request)
        payload = KeeperTimedPlotRequest.model_validate({
            **values, "expected_state_version": int(values.get("expected_state_version", "0")),
            "confirmed": values.get("confirmed") == "true",
        })
        resolve_timed_plot(service, session_id, plan_id, payload)
        response = _demo_loop_redirect(f'/app/sessions/{quote(session_id, safe="")}/keeper',
                                       result="timed-plot-narrated" if payload.decision == "narrate" else "timed-plot-skipped",
                                       fragment="keeper-timed-plot")
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        response = _render_app_keeper_from_service(service=service, session_id=session_id,
            detail=extract_error_detail(exc), status_code=_exception_status_code(exc),
            timed_plot_values={**values, "plan_id": plan_id})
    response.headers.update(PRIVATE_HEADERS)
    return response
