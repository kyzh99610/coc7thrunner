from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from coc_runner.domain.chase import ChaseDifficulty, ChaseObstacleKind, ChaseRulesProfile, ChaseStatus
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ChaseObstacleState, LanguagePreference, SessionState, SessionStatus


class KeeperChaseObstacleRemovalRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    chase_id: str = Field(min_length=1, max_length=120)
    obstacle_id: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=300)
    removal_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator('reason')
    @classmethod
    def require_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("请写一句障碍是怎么没的。")
        return value.strip()


class KeeperChaseObstaclePlacementRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    chase_id: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=120)
    position: int = Field(ge=1, le=1000)
    kind: ChaseObstacleKind = ChaseObstacleKind.HAZARD
    difficulty: ChaseDifficulty = ChaseDifficulty.REGULAR
    placement_confirmed: bool = False
    language_preference: LanguagePreference | None = None

    @field_validator('label')
    @classmethod
    def require_label(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('请填写调查员可见的场地名称。')
        return value.strip()


def plan_chase_obstacle_placement(session: SessionState, request: KeeperChaseObstaclePlacementRequest) -> ChaseObstacleState:
    chase = session.chase_context
    if (session.status != SessionStatus.ACTIVE or chase is None or chase.status != ChaseStatus.ACTIVE
            or chase.rules_profile != ChaseRulesProfile.POSITIONED_COC7 or chase.chase_id != request.chase_id):
        raise ConflictError('只有按格子跑的追逐才能放障碍。')
    if not request.placement_confirmed:
        raise ValueError('请确认场地位置与公开名称。')
    if (chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack
            or any(s.pending_damage_context for s in session.character_states.values())):
        raise ConflictError('先处理完攻击或伤害。')
    if len(chase.obstacles) >= 20:
        raise ValueError("障碍太多了，最多 20 个。")
    if request.position <= max([chase.quarry_position, *[p.position for p in chase.pursuers]]):
        raise ValueError("新场地要在所有参与者前方，不能追改已经走过的路线。")
    if any(o.position == request.position and not o.removed for o in chase.obstacles):
        raise ValueError("这个位置已经有还没移除的场地要素。")
    return ChaseObstacleState(label=request.label, position=request.position, kind=request.kind, difficulty=request.difficulty)


def plan_chase_obstacle_removal(
    session: SessionState, request: KeeperChaseObstacleRemovalRequest,
) -> ChaseObstacleState:
    if not request.removal_confirmed:
        raise ValueError('请确认场地要素已经被移除，而不只是某人成功越过。')
    chase = session.chase_context
    if (session.status != SessionStatus.ACTIVE or chase is None
            or chase.rules_profile != ChaseRulesProfile.POSITIONED_COC7
            or chase.status != ChaseStatus.ACTIVE or chase.chase_id != request.chase_id):
        raise ConflictError("现在没有能改障碍的追逐。")
    if (chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack
            or any(s.pending_damage_context for s in session.character_states.values())):
        raise ConflictError("先把攻击和伤害处理完，再改追逐场地。")
    obstacle = next((o for o in chase.obstacles if o.obstacle_id == request.obstacle_id), None)
    if obstacle is None or obstacle.removed:
        raise ConflictError("这个障碍已经没有了。")
    return obstacle.model_copy(deep=True, update={'removed': True})
