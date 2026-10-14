from __future__ import annotations

from typing import TypedDict

from coc_runner.domain.chase import ChaseRulesProfile, ChaseStatus
from coc_runner.domain.chase_participation import validate_chase_investigator
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState


class ChaseActionContext(TypedDict):
    chase_id: str
    round_number: int
    actor_id: str
    position: int
    action_points_before: int
    action_point_cost: int
    action_points_after: int


def is_positioned_chase_participant(session: SessionState, actor_id: str) -> bool:
    chase = session.chase_context
    return bool(chase and chase.rules_profile == ChaseRulesProfile.POSITIONED_COC7
                and chase.status in {ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION}
                and actor_id not in chase.withdrawn_actor_ids
                and any(entry.actor_id == actor_id for entry in chase.pursuers))


def ordinary_chase_action_slot(
    session: SessionState, actor_id: str, *, cost: int = 1,
) -> ChaseActionContext | None:
    if is_positioned_chase_quarry(session, actor_id):
        raise ValueError('被追逐的调查员请使用本人的脱身行动，不能免费执行普通检定。')
    if not is_positioned_chase_participant(session, actor_id):
        if cost != 1:
            raise ValueError("AP 消耗只用于当前定位式追逐参与者。")
        return None
    chase = session.chase_context
    assert chase is not None
    if chase.status != ChaseStatus.ACTIVE or chase.current_turn_actor_id != actor_id:
        raise ValueError("只能在本人的定位式追逐行动位指定操作检定。")
    validate_chase_investigator(session, actor_id)
    if chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack:
        raise ConflictError("请先结算已经声明的追逐攻击。")
    if any(state.pending_damage_context is not None for state in session.character_states.values()):
        raise ConflictError("请先结算待处理伤害，再预留追逐操作。")
    actor = next(entry for entry in chase.pursuers if entry.actor_id == actor_id)
    if not actor.qualified or not 1 <= cost <= actor.movement_actions_remaining:
        raise ValueError("当前行动点不足以预留本次操作；不会借用下一轮 AP。")
    return {"chase_id": chase.chase_id, "round_number": chase.round_number, "actor_id": actor_id,
            "position": actor.position, "action_points_before": actor.movement_actions_remaining,
            "action_point_cost": cost, "action_points_after": actor.movement_actions_remaining - cost}


def validate_chase_action_reservation(
    session: SessionState, actor_id: str, slot: ChaseActionContext,
) -> None:
    integer_fields = ('round_number', 'position', 'action_points_before', 'action_point_cost', 'action_points_after')
    if not isinstance(slot, dict) or any(type(slot.get(key)) is not int for key in integer_fields):
        raise ConflictError("预留操作的结构记录无效，请先核对存档。")
    chase = session.chase_context
    if (not is_positioned_chase_participant(session, actor_id) or chase is None
            or chase.status != ChaseStatus.ACTIVE or chase.current_turn_actor_id != actor_id):
        raise ConflictError("追逐行动位已改变，不能执行或返还旧操作的预留。")
    actor = next(entry for entry in chase.pursuers if entry.actor_id == actor_id)
    if (slot.get('chase_id') != chase.chase_id or slot.get('round_number') != chase.round_number
            or slot.get('actor_id') != actor_id or slot.get('position') != actor.position
            or slot.get('action_points_after') != actor.movement_actions_remaining
            or not 1 <= slot.get('action_point_cost', 0) <= 12
            or slot.get('action_points_before') != actor.movement_actions_remaining + slot['action_point_cost']
            or slot['action_points_before'] > actor.movement_actions_per_round):
        raise ConflictError("预留操作的轮次、位置或 AP 已改变，请先核对存档。")


def is_positioned_chase_quarry(session: SessionState, actor_id: str) -> bool:
    chase = session.chase_context
    return bool(chase and chase.rules_profile == ChaseRulesProfile.POSITIONED_COC7
                and chase.status in {ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION}
                and chase.quarry_id == actor_id)


def reject_unbound_chase_check(session: SessionState, actor_id: str) -> None:
    if is_positioned_chase_participant(session, actor_id) or is_positioned_chase_quarry(session, actor_id):
        raise ValueError("追逐中的其他操作需由 Keeper 在你的行动位指定单项检定并预留 AP；不能免费掷骰。")
