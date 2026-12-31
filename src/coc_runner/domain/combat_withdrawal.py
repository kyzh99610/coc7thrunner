from __future__ import annotations

from datetime import datetime

from coc_runner.domain.combat import CombatActorKind, CombatEndReason, CombatStatus, FightingManeuverEffect
from coc_runner.domain.investigator_location import investigator_scene, investigators_at_scene
from coc_runner.domain.combat_arrival import next_available_combat_actor
from coc_runner.domain.models import (
    CombatContext, ParticipantAttendanceStatus, ParticipantKind, SessionState,
)


COC7_WITHDRAWAL_RULE_REFERENCE = "COC7th核心规则书v1.2.1 PDF p85、p91（行动轮与脱离近身战斗）"


def plan_combat_withdrawal(
    session: SessionState, *, actor_id: str, operator_id: str, current_time: datetime,
    assisted_actor_id: str | None = None,
) -> tuple[CombatContext, list[str]]:
    """Consume a Keeper-adjudicated retreat, without rolling or deciding its success."""
    combat = session.combat_context
    if combat is None or combat.status != CombatStatus.ACTIVE:
        raise ValueError("现在没有进行中的战斗。")
    entry = next((item for item in combat.turn_order if item.actor_id == actor_id), None)
    if entry is None or entry.actor_kind != CombatActorKind.INVESTIGATOR:
        raise ValueError("只能撤离仍在战斗顺序中的调查员。")
    if combat.current_actor_id != actor_id:
        raise ValueError("还没轮到他，不能撤离。")
    if (not 0 <= combat.current_turn_index < len(combat.turn_order)
            or combat.turn_order[combat.current_turn_index].actor_id != actor_id):
        raise ValueError("战斗行动位记录不一致，请先检查存档。")
    if investigator_scene(session, actor_id).scene_id != session.current_scene.scene_id:
        raise ValueError("撤离者不在战斗地点。")
    if combat.current_turn_action_recorded:
        raise ValueError("这一轮已经行动过了，下一轮再撤。")
    if any((
        combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
        combat.pending_investigator_npc_melee_attack,
        combat.pending_investigator_npc_fighting_maneuver,
    )):
        raise ValueError("还有攻击没处理完，先处理它。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有一次命中没有算伤害，先处理它。")
    state = session.character_states[actor_id]
    if state.current_hit_points == 0 or state.is_unconscious or state.death_confirmed or state.is_dying:
        raise ValueError("他动不了，不能自己撤离。")
    attendance = session.participant_attendance.get(actor_id)
    if attendance is not None and attendance.status != ParticipantAttendanceStatus.PRESENT:
        raise ValueError("不在场的调查员不能撤离或救人。")
    if any(effect.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for effect in state.fighting_maneuver_effects):
        raise ValueError("他被抓住或倒在地上，先处理。")
    if combat.forfeited_action_counts.get(actor_id, 0):
        raise ValueError("这位调查员的行动仍需跳过，不能用于撤离。")

    departing_ids = {actor_id}
    if assisted_actor_id is not None:
        if assisted_actor_id not in combat_rescue_candidates(session, actor_id):
            raise ValueError("只能带走身边受伤、动不了、又没被抓住的队友。")
        departing_ids.add(assisted_actor_id)
    remaining = [item for item in combat.turn_order if item.actor_id not in departing_ids]
    remaining_ids = {item.actor_id for item in remaining}
    data = combat.model_dump()
    data.update(
        turn_order=[item.model_dump() for item in remaining],
        participant_actor_ids=[item.actor_id for item in remaining],
        observer_actor_ids=[actor for actor in (
            combat.observer_actor_ids if combat.observer_actor_ids is not None
            else investigators_at_scene(session)
        ) if actor not in departing_ids],
        participant_npc_distance_feet={
            actor: distances for actor, distances in combat.participant_npc_distance_feet.items()
            if actor not in departing_ids
        },
        sweep_transition_facts=[fact.model_dump() for fact in combat.sweep_transition_facts
                                if departing_ids.isdisjoint((fact.shooter_actor_id,
                                                             fact.first_target_actor_id,
                                                             fact.second_target_actor_id))],
        forfeited_action_counts={actor: count for actor, count in combat.forfeited_action_counts.items()
                                 if actor not in departing_ids},
        action_available_from_round={actor: number for actor, number in combat.action_available_from_round.items()
                                     if actor not in departing_ids},
        departed_action_debts={**combat.departed_action_debts,
                              **{actor: combat.forfeited_action_counts[actor] for actor in departing_ids
                                 if actor in combat.forfeited_action_counts}},
        current_turn_action_recorded=False,
        manual_tie_break_required=len({item.initiative for item in remaining}) != len(remaining),
        npc_blows_struck=0,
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
        if combat.round_number + absolute // count < combat.action_available_from_round.get(candidate.actor_id, 1):
            continue
        if candidate.actor_kind == CombatActorKind.NPC:
            runtime = session.canonical_state.npc_runtime.get(candidate.actor_id) if session.canonical_state else None
            if runtime is None or runtime.combat_status.value == "defeated":
                continue
        else:
            candidate_state = session.character_states[candidate.actor_id]
            if (candidate_state.current_hit_points == 0 or candidate_state.is_unconscious
                    or candidate_state.death_confirmed or candidate_state.is_dying):
                continue
            if forfeits.get(candidate.actor_id, 0):
                skipped.append(candidate.actor_id)
                forfeits[candidate.actor_id] -= 1
                if not forfeits[candidate.actor_id]:
                    del forfeits[candidate.actor_id]
                continue
        index = next(i for i, item in enumerate(remaining) if item.actor_id == candidate.actor_id)
        round_number = combat.round_number + absolute // count
        data.update(current_turn_index=index, current_actor_id=candidate.actor_id,
                    next_actor_id=next_available_combat_actor(remaining, index, round_number, data['action_available_from_round']),
                    round_number=round_number)
        if round_number != combat.round_number:
            data.update(melee_reactions={})
        return CombatContext.model_validate(data), skipped
    raise ValueError("没有能行动的人了，请结束战斗。")


def combat_rescue_candidates(session: SessionState, rescuer_id: str) -> tuple[str, ...]:
    """List eligible companions; this does not adjudicate carrying capacity or success."""
    combat = session.combat_context
    if combat is None or combat.status != CombatStatus.ACTIVE:
        return ()
    on_site = set(investigators_at_scene(session))
    combat_ids = {entry.actor_id for entry in combat.turn_order
                  if entry.actor_kind == CombatActorKind.INVESTIGATOR}
    candidates: list[str] = []
    for participant in session.participants:
        actor_id = participant.actor_id
        if (actor_id == rescuer_id or participant.kind != ParticipantKind.HUMAN
                or actor_id not in on_site or actor_id not in combat_ids):
            continue
        attendance = session.participant_attendance.get(actor_id)
        state = session.character_states[actor_id]
        if (state.death_confirmed
                or (attendance is not None and attendance.status != ParticipantAttendanceStatus.PRESENT)
                or any(effect.effect == FightingManeuverEffect.RESTRAIN
                       for effect in state.fighting_maneuver_effects)):
            continue
        if (state.current_hit_points < participant.character.max_hit_points
                or state.heavy_wound_active or state.is_unconscious or state.is_dying):
            candidates.append(actor_id)
    return tuple(candidates)
