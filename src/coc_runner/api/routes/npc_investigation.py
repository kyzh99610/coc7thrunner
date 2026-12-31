from __future__ import annotations

from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.local_web_trust import session_role_from_request
from coc_runner.api.routes.web_app import _redirect_with_result, _exception_status_code, _render_app_keeper_from_service
from coc_runner.application.npc_investigation import (
    cancel_npc_investigation, change_letter, dispatch_npc_searches, report_npc_investigation, roll_npc_investigation, start_npc_investigation,
    resume_npc_investigation, review_companion_care, send_npc_midway_message, suspend_npc_investigation,
    review_midway_reply, set_search_priority, start_prepared_npc_investigation, withhold_npc_investigation,
)
from coc_runner.application.npc_seek import arrange_visit
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KeeperCompanionCareRequest, KeeperCompanionRuleRequest, KeeperMidwayReplyRequest, KeeperNpcDispatchRequest,
    KeeperInviteRequest, KeeperLeaveLetterRequest, KeeperNpcInvestigationDecisionRequest, KeeperNpcInvestigationReasonRequest,
    KeeperSeekRequest,
    KeeperNpcInvestigationReportRequest, KeeperNpcInvestigationStartRequest, KeeperNpcMidwayRequest,
)
from coc_runner.api.web_problems import explain
from coc_runner.domain.scenario_authoring_limits import ROW_LIMITS


router = APIRouter()
PREFIX = "/app/sessions/{session_id}/keeper/npc-investigation"
BASE_FIELDS = {"operator_id", "expected_state_version", "confirmed"}
STEP_FIELDS = {"start": {"npc_id", "assignment", "skill", "skill_value", "difficulty", "dice_modifier", "duration_minutes",
                         "reply_delay_minutes", "clue_id", "midway_message"},
               "midway": {"message", "contact_confirmed"},
               "seal": {"scene_id", "recipient", "message", "enclose_clue"}, "recall": set(),
               "seek": {"recipient", "interval", "alone", "start", "end"}, "dismiss": set(),
               "invite": {"scene_id", "recipient", "message", "enclose_clue", "arrival_confirmed", "record_statement"},
               "reply": {"revision", "decision", "feedback"},
               "suspend": {"reason"}, "resume": set(),
               "prioritize": set(), "unprioritize": set(), "dispatch": set(),
               "prepared": set(), "roll": set(), "cancel": {"reason"}, "withhold": {"reason"},
               "rest-rule": {"rule"}, "care": {"choice", "reason", "npc_id", "evidence_id"},
               "report": {"delivery", "narration", "share_linked_clue", "arrival_confirmed", "record_statement"}}


async def _read_form(request: Request, step: str) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        limit = ROW_LIMITS["npc"] + len(BASE_FIELDS) if step == "dispatch" else 16
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=limit)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    fields = BASE_FIELDS | STEP_FIELDS[step]
    values = dict(pairs)
    if len(values) != len(pairs) or any(key not in fields and not (
        (step in {"report", "midway"} and key.startswith("recipient__"))
        or (step == "dispatch" and key.startswith("assign__") and values[key] == "true")
    ) for key in values):
        raise ValueError("这次没有保存。请刷新页面再试。")
    return values


def _minute(text: str) -> int:
    if (len(text) != 5 or text[2] != ":" or not text.isascii() or not (text[:2] + text[3:]).isdigit()
            or int(text[:2]) > 23 or int(text[3:]) > 59):
        raise ValueError("请用 24 小时制填写找人时段。")
    return int(text[:2]) * 60 + int(text[3:])


def _execute(service: SessionService, session_id: str, task_id: str, step: str, fields: dict[str, str]) -> None:
    common = dict(operator_id=fields.get("operator_id", ""), expected_state_version=int(fields.get("expected_state_version", "0")),
                  confirmed=fields.get("confirmed") == "true")
    recipients = [key.removeprefix("recipient__") for key, value in fields.items()
                  if key.startswith("recipient__") and value == "true"]
    if step == "seek":
        if fields.get("alone") not in {"yes", "no"}:
            raise ValueError("请选要不要等对方落单。")
        arrange_visit(service, session_id, task_id, KeeperSeekRequest(
            **common, recipient=fields.get("recipient", ""), interval=int(fields.get("interval", "")),
            start=_minute(fields.get("start", "")), end=_minute(fields.get("end", "")), alone=fields["alone"] == "yes",
        ), step="seek")
    elif step == "invite":
        arrange_visit(service, session_id, task_id, KeeperInviteRequest(
            **common, scene_id=fields.get("scene_id", ""), recipient=fields.get("recipient", ""),
            message=fields.get("message", ""), enclose_clue=fields.get("enclose_clue") == "true",
            arrival_confirmed=fields.get("arrival_confirmed") == "true",
            record_statement=fields.get("record_statement") == "true",
        ), step="invite")
    elif step == "dismiss":
        arrange_visit(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common), step="dismiss")
    elif step == "seal":
        change_letter(service, session_id, task_id, KeeperLeaveLetterRequest(
            **common, scene_id=fields.get("scene_id", ""), recipient=fields.get("recipient", ""),
            message=fields.get("message", ""), enclose_clue=fields.get("enclose_clue") == "true",
        ))
    elif step == "recall":
        change_letter(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common))
    elif step == "reply":
        review_midway_reply(service, session_id, task_id, KeeperMidwayReplyRequest.model_validate({**fields, **common}))
    elif step in {"care", "rest-rule"}:
        model = KeeperCompanionCareRequest if step == "care" else KeeperCompanionRuleRequest
        review_companion_care(service, session_id, model.model_validate(
            {**fields, **common, **({"reason": fields.get("reason", "").strip() or "主持人决定"} if step == "care" else {})}))
    elif step == "start":
        start_npc_investigation(service, session_id, KeeperNpcInvestigationStartRequest.model_validate({
            **fields, **common, "skill_value": int(fields.get("skill_value", "0")),
            "dice_modifier": int(fields.get("dice_modifier", "0")), "duration_minutes": int(fields.get("duration_minutes", "0")),
            "reply_delay_minutes": int(fields.get("reply_delay_minutes") or 0),
            "midway_message": fields.get("midway_message", "").strip() or None,
            "clue_id": fields.get("clue_id") or None,
        }))
    elif step == "dispatch":
        plans = tuple(key.removeprefix("assign__") for key in fields if key.startswith("assign__"))
        if not plans:
            raise ValueError("先勾选谁出发。")
        dispatch_npc_searches(service, session_id, KeeperNpcDispatchRequest(**common, plan_ids=plans))
    elif step in {"prioritize", "unprioritize"}:
        set_search_priority(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common),
                            selected=step == "prioritize")
    elif step == "prepared":
        start_prepared_npc_investigation(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common))
    elif step == "roll":
        roll_npc_investigation(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common))
    elif step == "midway":
        send_npc_midway_message(service, session_id, task_id, KeeperNpcMidwayRequest(
            **common, recipient_actor_ids=recipients, message=fields.get("message", ""),
            contact_confirmed=fields.get("contact_confirmed") == "true",
        ))
    elif step == "resume":
        resume_npc_investigation(service, session_id, task_id, KeeperNpcInvestigationDecisionRequest(**common))
    elif step in {"cancel", "withhold", "suspend"}:
        decide = {"cancel": cancel_npc_investigation, "withhold": withhold_npc_investigation,
                  "suspend": suspend_npc_investigation}[step]
        reason = fields.get("reason", "").strip() or {"cancel": "不查了", "withhold": "先不告诉玩家", "suspend": "先停下"}[step]
        decide(service, session_id, task_id, KeeperNpcInvestigationReasonRequest(**common, reason=reason))
    else:
        delivery = fields.get("delivery", "")
        meeting = delivery.startswith("rendezvous:")
        report_npc_investigation(service, session_id, task_id, KeeperNpcInvestigationReportRequest.model_validate({
            **common, "delivery": "rendezvous" if meeting else delivery, "narration": fields.get("narration", ""),
            "meeting_scene_id": delivery.removeprefix("rendezvous:") if meeting else None,
            "arrival_confirmed": meeting,
            "record_statement": fields.get("record_statement") == "true",
            "share_linked_clue": fields.get("share_linked_clue") == "true",
            "recipient_actor_ids": recipients,
        }))


async def _submit(request: Request, service: SessionService, session_id: str, task_id: str, step: str) -> Response:
    fields: dict[str, str] = {}
    try:
        fields = await _read_form(request, step)
        await run_in_threadpool(_execute, service, session_id, task_id, step, fields)
        response = _redirect_with_result(f'/app/sessions/{quote(session_id, safe="")}/keeper', result=f"npc-investigation-{step}",
                                       fragment="keeper-companion-care" if step in {"care", "rest-rule"} else "keeper-npc-investigation")
    except (ValueError, PermissionError, LookupError, ConflictError) as exc:
        response = await run_in_threadpool(_render_app_keeper_from_service, service=service, session_id=session_id,
            detail=explain(exc), status_code=_exception_status_code(exc),
            npc_investigation_values={**fields, "task_id": task_id, "step": step})
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin"})
    return response


@router.post(PREFIX + "/start")
async def start_form(session_id: str, request: Request, service: SessionService = Depends(get_session_service)) -> Response:
    return await _submit(request, service, session_id, "", "start")


@router.post(PREFIX + "/dispatch")
async def dispatch_form(session_id: str, request: Request, service: SessionService = Depends(get_session_service)) -> Response:
    return await _submit(request, service, session_id, "", "dispatch")


@router.post(PREFIX + "/rest-rule")
async def rest_rule_form(session_id: str, request: Request, service: SessionService = Depends(get_session_service)) -> Response:
    return await _submit(request, service, session_id, "", "rest-rule")


@router.post(PREFIX + "/care")
async def care_form(session_id: str, request: Request, service: SessionService = Depends(get_session_service)) -> Response:
    return await _submit(request, service, session_id, "", "care")


@router.post(PREFIX + "/{task_id}/{step}")
async def decision_form(session_id: str, task_id: str, step: str, request: Request,
                        service: SessionService = Depends(get_session_service)) -> Response:
    if step in {"reply", "seal", "recall", "seek", "invite", "dismiss"}:
        access = request.app.state.session_role_access
        if not access.is_protected(session_id) or session_role_from_request(request, access, session_id) != "keeper":
            return Response(status_code=403, headers={"Cache-Control": "no-store"})
    if step not in {"prepared", "roll", "midway", "reply", "report", "cancel", "withhold", "suspend", "resume",
                    "prioritize", "unprioritize", "seal", "recall", "seek", "invite", "dismiss"}:
        return Response(status_code=404)
    return await _submit(request, service, session_id, task_id, step)
