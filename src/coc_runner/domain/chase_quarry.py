from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

from coc_runner.domain.chase import (
    ChaseActionType, ChaseObstacleKind, ChaseRulesProfile, ChaseStatus,
    apply_chase_delay, chase_outcome_meets_difficulty,
)
from coc_runner.domain.dice import D100Roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ChaseContext, ChaseMovementRecord, ChaseObstacleState, LanguagePreference


class QuarryChaseActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    chase_id: str = Field(min_length=1, max_length=120)
    expected_state_version: int = Field(ge=1)
    action_type: Literal['move', 'end_turn'] = 'move'
    positions_to_move: int = Field(default=1, ge=0, le=12)
    cautious_action_points: int = Field(default=0, ge=0, le=2)
    check_name: str | None = Field(default=None, min_length=1, max_length=80)
    check_kind: Literal['skill', 'attribute'] = 'skill'
    language_preference: LanguagePreference | None = None

    @field_validator('check_name')
    @classmethod
    def normalize_check_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError('检定名称不能为空白。')
        return value.strip() if value else None

    @model_validator(mode='after')
    def validate_choices(self) -> 'QuarryChaseActionRequest':
        if self.action_type == 'end_turn':
            if self.positions_to_move or self.cautious_action_points or self.check_name:
                raise ValueError('结束目标行动不能包含移动或检定。')
        elif self.positions_to_move < 1:
            raise ValueError('请至少前进一个位置，或明确选择结束行动。')
        return self


class KeeperQuarryChaseActionRequest(QuarryChaseActionRequest):
    operator_id: str = Field(min_length=1, max_length=80)
    verified_target_value: int | None = Field(default=None, ge=1, le=99)
    value_verified: bool = False


class InvestigatorQuarryChaseActionRequest(QuarryChaseActionRequest):
    actor_id: str = Field(min_length=1, max_length=80)


def quarry_obstacle_for_move(chase: ChaseContext, positions: int) -> ChaseObstacleState | None:
    obstacles = sorted((o for o in chase.obstacles if not o.removed
                        and chase.quarry_position < o.position <= chase.quarry_position + positions),
                       key=lambda o: o.position)
    if len(obstacles) > 1:
        raise ValueError('一次目标行动最多处理一个场地要素，请缩短移动距离。')
    return obstacles[0] if obstacles else None


def validate_quarry_action(chase: ChaseContext, request: QuarryChaseActionRequest) -> ChaseObstacleState | None:
    turn = chase.quarry_turn
    if (chase.rules_profile != ChaseRulesProfile.POSITIONED_COC7 or chase.status != ChaseStatus.ACTIVE
            or chase.chase_id != request.chase_id or chase.current_turn_actor_id != chase.quarry_id
            or turn is None or turn.round_number != chase.round_number):
        raise ConflictError('当前不是这名目标的可执行追逐行动位，请刷新核对。')
    if request.action_type == 'end_turn':
        return None
    if request.positions_to_move + request.cautious_action_points > turn.movement_actions_remaining:
        raise ValueError('目标当前 AP 不足；不会借用下一轮行动点。')
    if chase.quarry_position + request.positions_to_move > 1000:
        raise ValueError('移动超过当前追逐位置范围。')
    obstacle = quarry_obstacle_for_move(chase, request.positions_to_move)
    if request.cautious_action_points and (obstacle is None or obstacle.kind != ChaseObstacleKind.HAZARD):
        raise ValueError('只有实际跨越险境时才可投入谨慎行动点。')
    if obstacle is not None and not request.check_name:
        raise ValueError('跨越场地要素必须指定技能或属性。')
    if obstacle is None and request.check_name:
        raise ValueError('本次没有未移除的场地要素，不需免费额外检定。')
    return obstacle


def resolve_quarry_movement(
    chase: ChaseContext, request: QuarryChaseActionRequest, *, receipt_id: str,
    obstacle: ChaseObstacleState | None, roll: D100Roll | None, target: int | None, delay: int,
) -> tuple[ChaseMovementRecord, int]:
    if (obstacle is not None and (roll is None or target is None)) or (obstacle is None and roll is not None):
        raise ValueError('场地检定回执必须与实际跨越的要素相符。')
    before = chase.quarry_turn.movement_actions_remaining
    ending = request.action_type == 'end_turn'
    success = chase_outcome_meets_difficulty(roll.outcome, obstacle.difficulty) if obstacle is not None else None
    spent = 0 if ending else request.positions_to_move + request.cautious_action_points
    moved = 0 if ending else request.positions_to_move
    if obstacle is not None and not success:
        steps = obstacle.position - chase.quarry_position
        spent = steps + request.cautious_action_points
        moved = steps - (obstacle.kind == ChaseObstacleKind.BARRIER)
    remaining = 0 if ending else before - spent
    debt = chase.quarry_delayed_movement_actions
    if delay:
        remaining, debt = apply_chase_delay(movement_actions_remaining=remaining,
            delayed_movement_actions=debt, delay=delay)
    record = ChaseMovementRecord(
        receipt_action_id=receipt_id, actor_id=chase.quarry_id, display_name=chase.quarry_name,
        action_type=ChaseActionType(request.action_type), round_number=chase.round_number,
        position_before=chase.quarry_position, position_after=chase.quarry_position + moved,
        requested_positions=request.positions_to_move, moved_positions=int(moved), movement_actions_before=before,
        movement_actions_spent=spent, movement_actions_remaining=remaining,
        movement_actions_forfeited=before if ending else 0, cautious_action_points=request.cautious_action_points,
        obstacle_id=obstacle.obstacle_id if obstacle else None, obstacle_kind=obstacle.kind if obstacle else None,
        skill_name=request.check_name, skill_value=target, roll=roll, effective_success=success,
        delay_actions=delay, barrier_blocked=bool(obstacle and obstacle.kind == ChaseObstacleKind.BARRIER and not success),
    )
    return record, debt
