"""An approved knock is a private choice for the listener, not a delivered report."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from coc_runner.application.npc_investigation import _clue_effects, _context, _get_task, _publish_report
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AuditActionType, KeeperInviteRequest, KeeperNpcInvestigationDecisionRequest, KeeperNpcRelocationRequest,
    KeeperSeekRequest, SessionStatus,
)
from coc_runner.domain.npc_chronology import dialogue_time
from coc_runner.domain.npc_conversation import conversation_text
from coc_runner.domain.npc_letter import AddressedReport, enclosure_digest
from coc_runner.domain.npc_seek import VisitPlan, known_recipients, visit_cue, visit_still_live

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def arrange_visit(
    service: SessionService, sid: str, task_id: str, request: KeeperNpcInvestigationDecisionRequest,
    *, step: Literal["seek", "invite", "dismiss"],
) -> None:
    if not service.has_role_isolation(sid):
        raise PermissionError("请先启用独立角色身份。")
    session, language, expected = _context(service, sid, request)
    task = _get_task(session, task_id, status="rolled")
    now = datetime.now(timezone.utc)
    clock = dialogue_time(session)
    audit = AuditActionType.KEEPER_LIVE_CONTROL
    subject = task_id
    details = {"control_type": "npc_visit_" + step}
    plan = task.seek
    if step == "seek" and isinstance(request, KeeperSeekRequest):
        if (task.letter or plan or not clock or session.status != SessionStatus.ACTIVE
                or request.recipient not in known_recipients(session, task)):
            raise ConflictError("请核对查访、收件人和现有安排。")
        task.seek = VisitPlan(recipient=request.recipient, interval=request.interval, alone=request.alone,
                              start=request.start, end=request.end)
    elif step == "dismiss" and plan:
        if plan.invitation:
            audit, subject = AuditActionType.NPC_VISIT, plan.invitation.letter_id
            details = {"step": "withdraw"}
        task.seek = None
    elif step == "invite" and isinstance(request, KeeperInviteRequest) and plan and clock and not plan.invitation:
        cue = visit_cue(session, task)
        if (not cue.ready or cue.scene_id != request.scene_id or request.recipient != plan.recipient
                or cue.travel != request.arrival_confirmed):
            raise ConflictError("碰面条件已改变，或尚未核对行程。请刷新并检查地点、时间与听众。")
        _, clue = _clue_effects(service, session, task, [plan.recipient], share=request.enclose_clue)
        name = next(n.name for n in session.scenario.npcs if n.npc_id == task.npc_id)
        message = request.message
        if request.record_statement:
            if len(session.npc_conversations) >= 512 or max(len(task.npc_id), len(cue.scene_id)) > 120:
                raise ValueError("无法再登记这条证言，请取消勾选，仅当面回报。")
            name, message = conversation_text(name), conversation_text(message)
        offer = AddressedReport(scene_id=cue.scene_id, recipient=plan.recipient, sender=name,
                                message=message, clock=clock, enclosure=enclosure_digest(clue) if clue else None,
                                record_statement=request.record_statement)
        if cue.travel:
            service._stage_npc_relocation(session, task.npc_id, KeeperNpcRelocationRequest(
                operator_id=session.keeper_id, expected_state_version=expected, target_scene_id=cue.scene_id,
                reason="同伴查访后主动来找调查员，已核对行程。", relocation_confirmed=True,
            ), language, now)
        task.seek = plan.model_copy(update={"invitation": offer, "outcome": "waiting"})
        if not visit_still_live(session, task):
            raise ConflictError("暂不能向这位调查员邀谈，未移动人物。")
        audit, subject = AuditActionType.NPC_VISIT, offer.letter_id
        details = {"step": "seal", "recipient": plan.recipient, **offer.approval(task)}
    else:
        raise ConflictError("找人安排已变更，请刷新。")
    service._append_audit_log(session, action=audit, actor_id=session.keeper_id, subject_id=subject,
                              current_time=now, details=details)
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=expected, reason="npc_visit_" + step, language=language)


def answer_visit(
    service: SessionService, sid: str, *, actor: str, invitation_id: str, version: int, decision: str,
) -> None:
    if not service.has_role_isolation(sid):
        raise PermissionError("请先以受邀人身份加入。")
    session = service._notebook_share_context(sid, version)
    task = next((t for t in session.npc_investigations if t.seek and t.seek.invitation
                 and t.seek.invitation.letter_id == invitation_id and t.seek.recipient == actor), None)
    if not task or not task.seek or not task.seek.invitation or not visit_still_live(session, task):
        raise ConflictError("当前没有这场邀谈。")
    offer = task.seek.invitation
    now = datetime.now(timezone.utc)
    if decision == "decline":
        task.seek = task.seek.model_copy(update={"invitation": None, "outcome": "declined"})
        service._append_audit_log(session, action=AuditActionType.NPC_VISIT, actor_id=actor, subject_id=invitation_id,
                                  current_time=now, details={"step": "declined"})
        session.state_version += 1
        session.updated_at = now
        service._save_session(session, expected_version=version, reason="npc_visit_declined", language=session.language_preference)
    elif decision == "listen":
        effects, clue = _clue_effects(service, session, task, [actor], share=bool(offer.enclosure))
        _publish_report(service, session, task, session.language_preference, version, npc_name=offer.sender,
                        delivery="visit", narration=offer.message, recipients=[actor], effects=effects, clue=clue, now=now,
                        testimony_scene=offer.scene_id if offer.record_statement else None)
    else:
        raise ValueError("请亲自选择是否交谈。")
