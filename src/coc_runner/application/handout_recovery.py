from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.handout_recovery import (
    MAX_CHANGES, PLAYER_CHOICES, RESTORED, CopyChange, at_source, loss_options, missing_copies,
)
from coc_runner.domain.models import AuditActionType, ParticipantKind
from coc_runner.domain.scenario_handouts import known_handout_ids

if TYPE_CHECKING:
    from coc_runner.application.session_service import SessionService


def record_copy_change(
    service: SessionService, session_id: str, step: CopyChange, *, operator: str, keeper: bool, version: int,
) -> None:
    if not service.has_role_isolation(session_id) or keeper == (step.choice in PLAYER_CHOICES):
        raise PermissionError("请用对应的角色处理原件。")
    session = service._notebook_share_context(session_id, version)
    if keeper:
        service._authorize_operator(session, operator_id=operator, language=session.language_preference)
    elif step.owner != operator:
        raise PermissionError("只能重查自己的原件。")
    if not any(p.actor_id == step.owner and p.kind == ParticipantKind.HUMAN for p in session.participants):
        raise ValueError("请核对这份资料的持有人。")
    active = missing_copies(session)
    key = (step.owner, step.clue_id)
    if step.choice == "lose":
        if step.site not in loss_options(session, step.owner).get(step.clue_id, {}):
            raise ValueError("只能标记本人持有、且有已知可达出处的资料。")
    else:
        current = active.get(key)
        if not current or step.clue_id not in known_handout_ids(session, step.owner):
            raise ValueError("请核对原件状态。")
        current.apply(step)
        if step.choice in {"search", "recover"} and not at_source(session, step.owner, step.site):
            raise ConflictError("须由当事人在指定出处重查。请在自由调查时到场，或请守秘人核对其他补发途径。")

    # Leave room to settle or withdraw every outstanding request, even in a very long case.
    reserved = sum(1 + int(bool(case.request)) for case in active.values())
    if step.choice in RESTORED or step.choice in {"retry", "withdraw"}:
        reserved -= 1
    else:
        reserved += 1
    if len(session.handout_changes) + 1 + reserved > MAX_CHANGES:
        raise ValueError("本案资料重查记录已满，已有遗失仍可由守秘人另行补发。")

    now = datetime.now(timezone.utc)
    session.handout_changes.append(step)
    service._append_audit_log(
        session, action=AuditActionType.HANDOUT_RECOVERY, actor_id=operator, subject_id=step.step_id,
        current_time=now, details=step.evidence(),
    )
    session.state_version += 1
    session.updated_at = now
    service._save_session(session, expected_version=version, reason="handout_recovery",
                          language=session.language_preference)
