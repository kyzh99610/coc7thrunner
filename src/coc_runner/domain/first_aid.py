from __future__ import annotations

from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.investigator_activity import active_check_block_reason
from coc_runner.domain.combat import CombatActorKind, CombatStatus, FightingManeuverEffect
from coc_runner.domain.models import (
    ParticipantAttendanceStatus, ParticipantKind, SessionParticipant, SessionState, SessionStatus,
)


FIRST_AID_RECEIPT = "investigator_first_aid_receipt"
FIRST_AID_RULE_REFERENCE = "COC7th核心规则书v1.2.1 PDF p54、p85、p103–104（急救、战斗行动与濒死）；房规 8.3"


def first_aid_combat_action(session: SessionState, healer_id: str) -> bool:
    """Validate an on-site combat action, leaving a remote split party independent."""
    state = session.character_states.get(healer_id)
    if state is None:
        raise ValueError("伤势记录不见了，请检查存档。")
    combat = session.combat_context
    if combat is None or combat.status != CombatStatus.ACTIVE:
        return False
    on_site = investigator_scene(session, healer_id).scene_id == session.current_scene.scene_id
    entry = next((item for item in combat.turn_order if item.actor_id == healer_id), None)
    if entry is None and not on_site:
        return False
    if not on_site:
        raise ValueError("你不在战斗的地方。")
    if entry is None or entry.actor_kind != CombatActorKind.INVESTIGATOR:
        raise ValueError("主持人还没让你加入这场战斗。")
    if (combat.current_actor_id != healer_id
            or not 0 <= combat.current_turn_index < len(combat.turn_order)
            or combat.turn_order[combat.current_turn_index].actor_id != healer_id):
        raise ValueError("战斗里要等轮到你，才能急救。")
    if combat.current_turn_action_recorded:
        raise ValueError("这一轮已经行动过了，等下一轮再急救。")
    if combat.forfeited_action_counts.get(healer_id, 0):
        raise ValueError("因为刚才卧倒，这一轮不能急救。")
    if any(effect.effect == FightingManeuverEffect.RESTRAIN for effect in state.fighting_maneuver_effects):
        raise ValueError("你被抓住了，现在没法急救。")
    if any((combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
            combat.pending_investigator_npc_melee_attack,
            combat.pending_investigator_npc_fighting_maneuver)):
        raise ValueError("还有攻击没处理完，先处理它。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有伤害没扣，先掷伤害。")
    return True


def validate_emergency_first_aid(
    session: SessionState, *, healer: SessionParticipant, target: SessionParticipant, skill_name: str,
) -> bool:
    """Validate rescue and report whether it consumes the healer's combat action."""
    if session.status != SessionStatus.ACTIVE:
        raise ValueError("first_aid_session_not_active")
    attendance = session.participant_attendance.get(healer.actor_id)
    if healer.kind != ParticipantKind.HUMAN or (
        attendance is not None and attendance.status == ParticipantAttendanceStatus.ABSENT
    ):
        raise ValueError("first_aid_healer_unavailable")
    healer_state = session.character_states.get(healer.actor_id)
    target_state = session.character_states.get(target.actor_id)
    if healer_state is None or target_state is None:
        raise ValueError("伤势记录不见了，请检查存档。")
    if healer_state is not None and (
        healer_state.current_hit_points == 0 or healer_state.is_unconscious
        or healer_state.is_dying or healer_state.death_confirmed
    ):
        raise ValueError("first_aid_healer_unavailable")
    if reason := active_check_block_reason(session, healer.actor_id):
        raise ValueError(reason)
    if healer.actor_id == target.actor_id:
        raise ValueError("first_aid_self_rescue_invalid")
    if investigator_scene(session, healer.actor_id).scene_id != investigator_scene(session, target.actor_id).scene_id:
        raise ValueError("first_aid_same_scene_required")
    if target_state is not None:
        if target_state.is_stable:
            raise ValueError("first_aid_target_already_stable")
        if target_state.dying_roll and not target_state.dying_roll.held_on:
            raise ValueError("他刚才没撑住，等主持人决定。")
        if target_state.is_dying and skill_name != "急救":
            raise ValueError("first_aid_dying_requires_first_aid")
    if any(session.character_states[actor_id].pending_damage_context is not None
           for actor_id in (healer.actor_id, target.actor_id)):
        raise ValueError("你们俩还有伤害没扣，先掷伤害。")
    return first_aid_combat_action(session, healer.actor_id)
