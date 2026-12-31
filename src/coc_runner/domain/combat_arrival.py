from __future__ import annotations

from collections.abc import Mapping, Sequence

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.combat import CombatActorKind, CombatStatus, FightingManeuverEffect
from coc_runner.domain.investigator_location import investigators_at_scene
from coc_runner.domain.models import (
    CombatContext, CombatTurnEntry, KeeperCombatArrivalRequest, ParticipantAttendanceStatus,
    ParticipantKind, SessionState, SessionStatus,
)


def next_available_combat_actor(
    order: Sequence[CombatTurnEntry], index: int, round_number: int, available: Mapping[str, int],
) -> str | None:
    if len(order) < 2:
        return None
    for step in range(1, len(order) + 1):
        absolute = index + step
        candidate = order[absolute % len(order)]
        if round_number + absolute // len(order) >= available.get(candidate.actor_id, 1):
            return candidate.actor_id
    return None


def plan_combat_arrival(session: SessionState, request: KeeperCombatArrivalRequest) -> CombatContext:
    """Insert one human-confirmed arrival without restarting or replaying the current turn."""
    combat = session.combat_context
    if session.status != SessionStatus.ACTIVE or combat is None or combat.status != CombatStatus.ACTIVE:
        raise ValueError("战斗中才能确认增援入场。")
    if request.target_scene_id != session.current_scene.scene_id:
        raise ValueError("增援只能去打架的地方。")
    if not request.transition_confirmed:
        raise ValueError("请先确认玩家到达并参与战斗的意愿、路线风险和入场时机。")
    if (not 0 <= combat.current_turn_index < len(combat.turn_order)
            or combat.turn_order[combat.current_turn_index].actor_id != combat.current_actor_id):
        raise ValueError("战斗行动位记录不一致，请先检查存档。")
    if any((combat.pending_npc_attack, combat.pending_npc_fighting_maneuver,
            combat.pending_investigator_npc_melee_attack,
            combat.pending_investigator_npc_fighting_maneuver)):
        raise ValueError("先处理完这次攻击或战技，再让增援入场。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ValueError("还有伤害没算，算完再让增援进来。")
    actor_id = request.actor_ids[0]
    participant = next((p for p in session.participants if p.actor_id == actor_id), None)
    if participant is None or participant.kind != ParticipantKind.HUMAN:
        raise ValueError("请选择本团已有的真人调查员入场。")
    if actor_id in combat.participant_actor_ids:
        raise ValueError("这名调查员已在战斗顺序中，不能再次入场。")
    state = session.character_states[actor_id]
    attendance = session.participant_attendance.get(actor_id)
    if (state.current_hit_points == 0 or state.is_unconscious or state.is_dying or state.death_confirmed
            or (attendance is not None and attendance.status != ParticipantAttendanceStatus.PRESENT)):
        raise ValueError("他动不了或缺席，不能加入战斗。")
    if any(e.effect in {FightingManeuverEffect.RESTRAIN, FightingManeuverEffect.KNOCK_DOWN}
           for e in state.fighting_maneuver_effects):
        raise ValueError("他被抓住或倒在地上，先处理。")
    if set(request.npc_distance_feet) != set(combat.selected_npc_ids):
        raise ValueError("请写清他离每个对手多远。")
    for npc_id in combat.selected_npc_ids:
        runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
        if runtime is None:
            raise ValueError("战斗人物资料缺失，请先检查存档。")
        known = runtime.known_to_investigators and (
            runtime.visibility_scope == CanonicalVisibilityScope.PUBLIC
            or (runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET and actor_id in runtime.visible_to)
        )
        if not known and not request.npc_introductions_confirmed:
            raise ValueError("战斗里有他不认识的人，请先勾选介绍。")

    entry = CombatTurnEntry(actor_id=actor_id, display_name=participant.display_name,
                            dexterity=participant.character.attributes.dexterity,
                            actor_kind=CombatActorKind.INVESTIGATOR)
    order = [item.model_copy(deep=True) for item in combat.turn_order]
    ties = [item for item in order if item.initiative == entry.initiative]
    if ties and not request.tie_order_confirmed:
        raise ValueError("有人敏捷一样，请主持人先定谁先动。")
    if request.tie_before_actor_id is not None:
        if request.tie_before_actor_id not in {item.actor_id for item in ties}:
            raise ValueError("指定的同敏捷位置不属于同敏捷组。")
        insert_at = next(i for i, item in enumerate(order) if item.actor_id == request.tie_before_actor_id)
    else:
        insert_at = next((i for i, item in enumerate(order) if item.initiative < entry.initiative), len(order))
    order.insert(insert_at, entry)
    current_index = next(i for i, item in enumerate(order) if item.actor_id == combat.current_actor_id)
    eligible_round = combat.round_number + (request.arrival_timing == "next_round")
    if request.arrival_timing == "remaining_round":
        departed_this_round = any(
            event.created_at >= combat.started_at
            and event.structured_payload.get("round_number") == combat.round_number
            and event.structured_payload.get("control_type") in {"combat_investigator_withdrawal", "combat_investigator_rescue"}
            and actor_id in {event.structured_payload.get("actor_id"), event.structured_payload.get("assisted_actor_id")}
            for event in session.timeline
        )
        if departed_this_round or insert_at <= current_index:
            raise ValueError("这一轮已经过了他的位置，请选下一轮。")
    available = {**combat.action_available_from_round, actor_id: int(eligible_round)}
    debt = combat.departed_action_debts.get(actor_id, 0)
    next_actor = next_available_combat_actor(order, current_index, combat.round_number, available)
    data = combat.model_dump()
    data.update(turn_order=[item.model_dump() for item in order],
                participant_actor_ids=[item.actor_id for item in order],
                observer_actor_ids=list(dict.fromkeys([*(combat.observer_actor_ids
                    if combat.observer_actor_ids is not None else investigators_at_scene(session)), actor_id])),
                participant_npc_distance_feet={**combat.participant_npc_distance_feet,
                                               actor_id: dict(request.npc_distance_feet)},
                current_turn_index=current_index, next_actor_id=next_actor,
                action_available_from_round=available,
                forfeited_action_counts={**combat.forfeited_action_counts, **({actor_id: debt} if debt else {})},
                departed_action_debts={actor: count for actor, count in combat.departed_action_debts.items()
                                       if actor != actor_id},
                manual_tie_break_required=len({item.initiative for item in order}) != len(order))
    return CombatContext.model_validate(data)
