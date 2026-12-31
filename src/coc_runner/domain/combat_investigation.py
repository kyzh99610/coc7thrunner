from __future__ import annotations

from typing import TypedDict

from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.investigator_activity import require_active_investigator_action
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import CombatContext, ParticipantAttendanceStatus, SessionState
from coc_runner.domain.chase_investigation import reject_unbound_chase_check


class CombatActionContext(TypedDict):
    started_at: str
    round_number: int
    actor_id: str


def combat_action_context(combat: CombatContext) -> CombatActionContext:
    return {"started_at": combat.started_at.isoformat(), "round_number": combat.round_number,
            "actor_id": str(combat.current_actor_id or "")}


def is_active_combat_participant(session: SessionState, actor_id: str) -> bool:
    combat = session.combat_context
    return bool(combat and combat.status == CombatStatus.ACTIVE
                and actor_id in combat.participant_actor_ids)


def ordinary_combat_action_slot(
    session: SessionState, actor_id: str, *, reserved: bool = False,
) -> CombatActionContext | None:
    """Validate an ordinary task without deciding its fictional outcome or rolling."""
    if not is_active_combat_participant(session, actor_id):
        return None
    combat = session.combat_context
    assert combat is not None
    if combat.current_actor_id != actor_id:
        raise ValueError("还没轮到你。")
    if investigator_scene(session, actor_id).scene_id != session.current_scene.scene_id:
        raise ValueError("他不在战斗的地方。")
    state = session.character_states[actor_id]
    attendance = session.participant_attendance.get(actor_id)
    if (state.current_hit_points == 0 or state.is_unconscious or state.is_dying or state.death_confirmed
            or (attendance is not None and attendance.status != ParticipantAttendanceStatus.PRESENT)):
        raise ValueError("现在不能这样做。")
    require_active_investigator_action(session, actor_id)
    if any((combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
            combat.pending_investigator_npc_melee_attack,
            combat.pending_investigator_npc_fighting_maneuver)):
        raise ValueError("还有攻击没处理完，先处理它。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("先处理完伤害。")
    if combat.forfeited_action_counts.get(actor_id, 0):
        raise ValueError("先前寻找掩护所欠的行动仍需跳过。")
    if combat.current_turn_action_recorded != reserved:
        raise ValueError("这一轮的行动已经用掉了。")
    return combat_action_context(combat)


def reject_unbound_combat_check(session: SessionState, actor_id: str) -> None:
    if is_active_combat_participant(session, actor_id):
        raise ValueError("攻击和防御请用战斗面板。做别的事，要轮到你时请主持人安排检定。")
    reject_unbound_chase_check(session, actor_id)
