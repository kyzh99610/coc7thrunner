from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from coc_runner.domain.chase import ChaseRulesProfile, ChaseStatus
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
            raise ValueError('请说明场地要素实际已被移除的桌面裁定。')
        return value.strip()


def plan_chase_obstacle_removal(
    session: SessionState, request: KeeperChaseObstacleRemovalRequest,
) -> ChaseObstacleState:
    if not request.removal_confirmed:
        raise ValueError('请明确确认场地要素已经被移除，而不只是某人成功越过。')
    chase = session.chase_context
    if (session.status != SessionStatus.ACTIVE or chase is None
            or chase.rules_profile != ChaseRulesProfile.POSITIONED_COC7
            or chase.status != ChaseStatus.ACTIVE or chase.chase_id != request.chase_id):
        raise ConflictError('只能处置当前进行中的定位式追逐场地，请刷新核对。')
    if (chase.pending_investigator_npc_melee_attack or chase.pending_investigator_npc_firearm_attack
            or any(s.pending_damage_context for s in session.character_states.values())):
        raise ConflictError('请先结算已声明的攻击或伤害，再改变追逐场地。')
    obstacle = next((o for o in chase.obstacles if o.obstacle_id == request.obstacle_id), None)
    if obstacle is None or obstacle.removed:
        raise ConflictError('场地要素不存在或已经移除；本次没有重复修改。')
    return obstacle.model_copy(deep=True, update={'removed': True})
