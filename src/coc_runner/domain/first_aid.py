from __future__ import annotations

from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    ParticipantAttendanceStatus, ParticipantKind, SessionParticipant, SessionState, SessionStatus,
)


FIRST_AID_RECEIPT = "investigator_first_aid_receipt"


def validate_emergency_first_aid(
    session: SessionState, *, healer: SessionParticipant, target: SessionParticipant, skill_name: str,
) -> None:
    """Validate immediate rescue without deciding later treatment or death."""
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("first_aid_session_not_active")
    attendance = session.participant_attendance.get(healer.actor_id)
    if healer.kind != ParticipantKind.HUMAN or (
        attendance is not None and attendance.status == ParticipantAttendanceStatus.ABSENT
    ):
        raise ValueError("first_aid_healer_unavailable")
    healer_state = session.character_states.get(healer.actor_id)
    if healer_state is not None and (
        healer_state.current_hit_points == 0 or healer_state.is_unconscious
        or healer_state.is_dying or healer_state.death_confirmed
    ):
        raise ValueError("first_aid_healer_unavailable")
    if healer.actor_id == target.actor_id:
        raise ValueError("first_aid_self_rescue_invalid")
    if investigator_scene(session, healer.actor_id).scene_id != investigator_scene(session, target.actor_id).scene_id:
        raise ValueError("first_aid_same_scene_required")
    target_state = session.character_states.get(target.actor_id)
    if target_state is not None:
        if target_state.is_stable:
            raise ValueError("first_aid_target_already_stable")
        if target_state.is_dying and skill_name != "急救":
            raise ValueError("first_aid_dying_requires_first_aid")
