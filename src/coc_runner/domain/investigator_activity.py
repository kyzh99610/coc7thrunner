from __future__ import annotations

from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


class InvestigatorCheckUnavailable(ConflictError):
    """An active investigation check cannot precede the actor's saved condition."""


def active_check_block_reason(session: SessionState, actor_id: str) -> str | None:
    state = session.character_states.get(actor_id)
    if state is None:
        return '你的当前伤势记录缺失，请先由 Keeper 检查存档；未进行主动检定。'
    if state.death_confirmed:
        return '你的角色已确认死亡，不能执行主动检定；请由 Keeper 核对后续安排。'
    if state.is_dying or state.rescue_window_open:
        return '你当前仍需抢救，不能执行主动检定；请等待同伴救助与 Keeper 处理伤势。'
    if state.is_unconscious or state.current_hit_points <= 0:
        return '你当前处于昏迷或无法行动，不能执行主动检定；请等待 Keeper 处理伤势。'
    if any(
        prompt.category == 'combat_follow_up'
        and prompt.combat_actor_id == actor_id
        and prompt.wound_consciousness_pending is True
        and prompt.status in {'pending', 'acknowledged'}
        for prompt in session.progress_state.queued_kp_prompts
    ):
        return '你的重伤意识尚待 Keeper 裁定，暂不能执行主动检定；请先处理本次伤势待办。'
    attendance = session.participant_attendance.get(actor_id)
    if attendance is not None and attendance.status == 'absent':
        return '你当前暂时缺席，不能执行主动检定；请先让 Keeper 核对在场状态。'
    return None


def require_active_investigator_check(session: SessionState, actor_id: str) -> None:
    if reason := active_check_block_reason(session, actor_id):
        raise InvestigatorCheckUnavailable(reason)
