from __future__ import annotations

from pydantic import ConfigDict, Field, model_validator

from coc_runner.domain.chase_investigation import ChaseActionContext, ordinary_chase_action_slot
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNarrationRequest, SessionState, SessionStatus


NO_ROLL_CHASE_TASK = "no_roll_chase_task"


class KeeperChaseNoRollActionRequest(KeeperNarrationRequest):
    model_config = ConfigDict(extra="forbid")

    chase_id: str = Field(min_length=1, max_length=120)
    chase_action_point_cost: int = Field(ge=1, le=12, strict=True)
    source_player_action_ids: list[str] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def only_resolve_timed_action(self) -> "KeeperChaseNoRollActionRequest":
        if self.track_settlement is not None:
            raise ValueError("无骰追逐操作不能同时登记剧本计数。")
        if self.npc_outcome is not None or self.confirmed_beat_id is not None:
            raise ValueError("这里不能同时改人物状态或剧情，请分两次做。")
        return self


def plan_no_roll_chase_action(
    session: SessionState, *, actor_id: str, chase_id: str, cost: int,
) -> ChaseActionContext:
    if session.status != SessionStatus.ACTIVE:
        raise ConflictError("本局暂停了，先继续本局。")
    if session.chase_context is None or session.chase_context.chase_id != chase_id:
        raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
    if type(cost) is not int or not 1 <= cost <= 12:
        raise ValueError("行动点要填 1–12 的整数。")
    slot = ordinary_chase_action_slot(session, actor_id, cost=cost)
    if slot is None:
        raise ValueError("只有正在追逐的玩家才能用行动点做事。")
    return slot
