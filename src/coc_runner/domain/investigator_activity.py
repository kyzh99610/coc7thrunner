from __future__ import annotations

from typing import TYPE_CHECKING

from coc_runner.domain.errors import ConflictError

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


class InvestigatorActionUnavailable(ConflictError):
    """The actor's saved condition prevents an active action."""


class InvestigatorCheckUnavailable(InvestigatorActionUnavailable):
    """An active investigation check cannot precede the actor's saved condition."""


class InvestigatorDefenseUnavailable(InvestigatorActionUnavailable):
    """A saved injury prevents a new combat response, not incoming damage."""


def _activity_block_reason(
    session: SessionState, actor_id: str, label: str, *, check_attendance: bool = True,
) -> str | None:
    state = session.character_states.get(actor_id)
    if state is None:
        return f'你的伤势记录不见了，现在不能{label}。请让主持人检查一下存档。'
    if state.death_confirmed:
        return f'你的角色已经死亡，不能{label}。'
    if state.is_dying or state.rescue_window_open:
        return f'你正在等人抢救，不能{label}。'
    if state.is_unconscious or state.current_hit_points <= 0:
        return f'你昏迷了，或者动不了，不能{label}。'
    if any(
        prompt.category == 'combat_follow_up'
        and prompt.combat_actor_id == actor_id
        and prompt.wound_consciousness_pending is True
        and prompt.status in {'pending', 'acknowledged'}
        for prompt in session.progress_state.queued_kp_prompts
    ):
        return f'先处理完重伤后的体质检定，才能{label}。'
    attendance = session.participant_attendance.get(actor_id)
    if check_attendance and attendance is not None and attendance.status == 'absent':
        return f'你现在暂时缺席，不能{label}。回来了就告诉主持人。'
    return None


def active_action_block_reason(session: SessionState, actor_id: str) -> str | None:
    return _activity_block_reason(session, actor_id, '主动行动')


def active_check_block_reason(session: SessionState, actor_id: str) -> str | None:
    return _activity_block_reason(session, actor_id, '主动检定')


def active_defense_block_reason(session: SessionState, actor_id: str) -> str | None:
    # Attendance/proxy authorization belongs to the response workflow. Injury
    # checks apply even when an absent player's response is explicitly delegated.
    return _activity_block_reason(session, actor_id, '防御回应', check_attendance=False)


def require_active_investigator_defense(session: SessionState, actor_id: str) -> None:
    if reason := active_defense_block_reason(session, actor_id):
        raise InvestigatorDefenseUnavailable(reason)


def require_active_investigator_action(session: SessionState, actor_id: str) -> None:
    if reason := active_action_block_reason(session, actor_id):
        raise InvestigatorActionUnavailable(reason)


def require_active_investigator_check(session: SessionState, actor_id: str) -> None:
    if reason := active_check_block_reason(session, actor_id):
        raise InvestigatorCheckUnavailable(reason)
