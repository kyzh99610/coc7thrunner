from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.field_visit import (
    FINDINGS, MAX_STEPS, PLAYER_CHOICES, Choice, VisitStep, field_history, known_field_sites,
)
from coc_runner.domain.handout_recovery import at_source
from coc_runner.domain.models import AuditActionType, ParticipantKind
from coc_runner.domain.npc_chronology import dialogue_time

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_field_visit(
    service: SessionService, session_id: str, *, operator: str, keeper: bool, version: int,
    choice: Choice, text: str, request_id: str = "", clue_id: str = "", scene_id: str = "",
) -> None:
    if not service.has_role_isolation(session_id) or keeper == (choice in PLAYER_CHOICES):
        raise PermissionError("请用对应角色处理现场复核。")
    session = service._notebook_share_context(session_id, version)
    if keeper:
        service._authorize_operator(session, operator_id=operator, language=session.language_preference)
    elif not any(p.actor_id == operator and p.kind == ParticipantKind.HUMAN for p in session.participants):
        raise PermissionError("请以本人身份发起现场复核。")

    pending = {v.request.step_id: v.request for v in field_history(session) if not v.response}
    if choice == "ask":
        if request_id or any(r.owner == operator for r in pending.values()):
            raise ConflictError("请先等候上一次复核的答复，或撤回后再试。")
        if len(session.field_visits) + len(pending) + 2 > MAX_STEPS:
            raise ValueError("本案复核已满，已有申请仍能处理。请改用私下行动。")
        owner = operator
    else:
        request = pending.get(request_id)
        if not request or (not keeper and request.owner != operator) or clue_id or scene_id:
            raise ValueError("没有可处理的现场复核，请刷新后重试。")
        owner, clue_id, scene_id = request.owner, request.clue_id, request.scene_id

    if choice == "ask" or choice in FINDINGS:
        site = known_field_sites(session, owner).get(clue_id)
        if not site or site.scene_id != scene_id:
            raise ValueError("请核对已知线索和现场复核地点。")
        if not at_source(session, owner, scene_id):
            raise ConflictError("本人须在自由调查时到达复核地点。离场后可撤回或由守秘人给出方向。")

    step = VisitStep(owner=owner, clue_id=clue_id, scene_id=scene_id, request_id=request_id,
                     choice=choice, text=text, clock=dialogue_time(session))
    session.field_visits.append(step)
    now = datetime.now(timezone.utc)
    service._append_audit_log(session, action=AuditActionType.FIELD_VISIT, actor_id=operator,
                              subject_id=step.step_id, current_time=now, details=step.evidence())
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="field_visit", language=session.language_preference)
