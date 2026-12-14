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
            raise ValueError("无骰追逐操作不能同时登记剧本计量。")
        if self.npc_outcome is not None or self.confirmed_beat_id is not None:
            raise ValueError("无骰追逐操作只结算声明和 AP；NPC 状态与重大剧情结果请分别确认。")
        return self


def plan_no_roll_chase_action(
    session: SessionState, *, actor_id: str, chase_id: str, cost: int,
) -> ChaseActionContext:
    if session.status != SessionStatus.ACTIVE:
        raise ConflictError("请先恢复会话，再结算无骰追逐操作。")
    if session.chase_context is None or session.chase_context.chase_id != chase_id:
        raise ConflictError("追逐已经改变，请刷新后核对；不会使用旧表单扣除 AP。")
    if type(cost) is not int or not 1 <= cost <= 12:
        raise ValueError("无骰追逐操作的 AP 消耗必须为 1–12 的整数。")
    slot = ordinary_chase_action_slot(session, actor_id, cost=cost)
    if slot is None:
        raise ValueError("无骰 AP 操作仅用于当前定位式追逐中的真人参与者。")
    return slot
