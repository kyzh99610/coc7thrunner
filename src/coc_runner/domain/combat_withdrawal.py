from __future__ import annotations

from datetime import datetime

from coc_runner.domain.combat import CombatActorKind, CombatEndReason, CombatStatus, FightingManeuverEffect
from coc_runner.domain.investigator_location import investigator_scene, investigators_at_scene
from coc_runner.domain.models import CombatContext, SessionState


COC7_WITHDRAWAL_RULE_REFERENCE = "COC7th核心规则书v1.2.1 PDF p85、p91（行动轮与脱离近身战斗）"


def plan_combat_withdrawal(
    session: SessionState, *, actor_id: str, operator_id: str, current_time: datetime,
) -> tuple[CombatContext, list[str]]:
    """Consume a Keeper-adjudicated retreat, without rolling or deciding its success."""
    combat = session.combat_context
    if combat is None or combat.status != CombatStatus.ACTIVE:
        raise ValueError("当前没有进行中的战斗。")
    entry = next((item for item in combat.turn_order if item.actor_id == actor_id), None)
    if entry is None or entry.actor_kind != CombatActorKind.INVESTIGATOR:
        raise ValueError("只能撤离仍在战斗顺序中的调查员。")
    if combat.current_actor_id != actor_id:
        raise ValueError("请等到该调查员的行动位再裁定撤离。")
    if (not 0 <= combat.current_turn_index < len(combat.turn_order)
            or combat.turn_order[combat.current_turn_index].actor_id != actor_id):
        raise ValueError("战斗行动位记录不一致，请先检查存档。")
    if investigator_scene(session, actor_id).scene_id != session.current_scene.scene_id:
        raise ValueError("撤离者不在当前战斗地点。")
    if combat.current_turn_action_recorded:
        raise ValueError("本行动位已经使用，不能再执行撤离。")
    if any((
        combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
        combat.pending_investigator_npc_melee_attack,
        combat.pending_investigator_npc_fighting_maneuver,
    )):
        raise ValueError("请先处理待回应的攻击或战技，再裁定撤离。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("请先结算待处理伤害，再裁定撤离。")
    state = session.character_states[actor_id]
    if state.is_unconscious or state.death_confirmed or state.is_dying:
        raise ValueError("失去行动能力的调查员不能自行撤离；请由 Keeper 另行处理救援。")
    if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for effect in state.fighting_maneuver_effects):
        raise ValueError("请先处理束缚或倒地状态，再裁定撤离。")
    if combat.forfeited_action_counts.get(actor_id, 0):
        raise ValueError("该调查员的行动仍需跳过，不能用于撤离。")

    remaining = [item for item in combat.turn_order if item.actor_id != actor_id]
    remaining_ids = {item.actor_id for item in remaining}
    data = combat.model_dump()
    data.update(
        turn_order=[item.model_dump() for item in remaining],
        participant_actor_ids=[item.actor_id for item in remaining],
        observer_actor_ids=[actor for actor in (
            combat.observer_actor_ids if combat.observer_actor_ids is not None
            else investigators_at_scene(session)
        ) if actor != actor_id],
        participant_npc_distance_feet={
            actor: distances for actor, distances in combat.participant_npc_distance_feet.items()
            if actor != actor_id
        },
        sweep_transition_facts=[fact.model_dump() for fact in combat.sweep_transition_facts
                                if actor_id not in (fact.shooter_actor_id,
                                                    fact.first_target_actor_id,
                                                    fact.second_target_actor_id)],
        forfeited_action_counts={actor: count for actor, count in combat.forfeited_action_counts.items()
                                 if actor != actor_id},
        current_turn_action_recorded=False,
        manual_tie_break_required=len({item.dexterity for item in remaining}) != len(remaining),
    )
    if not any(item.actor_kind == CombatActorKind.INVESTIGATOR for item in remaining):
        data.update(status=CombatStatus.RESOLVED, end_reason=CombatEndReason.INVESTIGATORS_WITHDREW,
                    resolved_at=current_time, resolved_by_operator_id=operator_id,
                    current_actor_id=None, next_actor_id=None, current_turn_index=0)
        return CombatContext.model_validate(data), []

    # Walk the old order so removing its current slot cannot skip the next actor or round wrap.
    forfeits = data["forfeited_action_counts"]
    skipped: list[str] = []
    count = len(combat.turn_order)
    for offset in range(1, count * 21 + 1):
        absolute = combat.current_turn_index + offset
        candidate = combat.turn_order[absolute % count]
        if candidate.actor_id not in remaining_ids:
            continue
        if candidate.actor_kind == CombatActorKind.NPC:
            runtime = session.canonical_state.npc_runtime.get(candidate.actor_id) if session.canonical_state else None
            if runtime is None or runtime.combat_status.value == "defeated":
                continue
        else:
            candidate_state = session.character_states[candidate.actor_id]
            if candidate_state.is_unconscious or candidate_state.death_confirmed:
                continue
            if forfeits.get(candidate.actor_id, 0):
                skipped.append(candidate.actor_id)
                forfeits[candidate.actor_id] -= 1
                if not forfeits[candidate.actor_id]:
                    del forfeits[candidate.actor_id]
                continue
        index = next(i for i, item in enumerate(remaining) if item.actor_id == candidate.actor_id)
        data.update(current_turn_index=index, current_actor_id=candidate.actor_id,
                    next_actor_id=remaining[(index + 1) % len(remaining)].actor_id if len(remaining) > 1 else None,
                    round_number=combat.round_number + absolute // count)
        return CombatContext.model_validate(data), skipped
    raise ValueError("战斗中没有仍可行动的角色；请由 Keeper 处理战斗收尾。")
