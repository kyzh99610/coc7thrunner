from __future__ import annotations

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from coc_runner.domain.combat_investigation import CombatActionContext, ordinary_combat_action_slot
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNarrationRequest, ParticipantKind, SessionState, SessionStatus


NO_ROLL_COMBAT_TASK = "no_roll_combat_task"


class KeeperCombatNoRollActionRequest(KeeperNarrationRequest):
    model_config = ConfigDict(extra="forbid")

    combat_started_at: AwareDatetime
    combat_round_number: int = Field(ge=1, strict=True)
    source_player_action_ids: list[str] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def only_resolve_timed_action(self) -> "KeeperCombatNoRollActionRequest":
        if self.track_settlement is not None:
            raise ValueError("无骰战斗操作不能同时登记剧本计量。")
        if self.npc_outcome is not None or self.confirmed_beat_id is not None:
            raise ValueError("无骰战斗操作只结算声明和完整行动；NPC 状态与重大剧情结果请分别确认。")
        return self


def plan_no_roll_combat_action(
    session: SessionState, *, actor_id: str, request: KeeperCombatNoRollActionRequest,
) -> CombatActionContext:
    combat = session.combat_context
    if session.status != SessionStatus.ACTIVE or combat is None:
        raise ConflictError("请先开始或恢复本局战斗，再结算无骰操作。")
    if combat.started_at != request.combat_started_at or combat.round_number != request.combat_round_number:
        raise ConflictError("战斗或轮次已经改变，请刷新后核对，不会使用旧表单占用行动。")
    if not any(p.actor_id == actor_id and p.kind == ParticipantKind.HUMAN for p in session.participants):
        raise ValueError("这个入口只用于真人调查员已经提交的战斗操作。")
    slot = ordinary_combat_action_slot(session, actor_id)
    if slot is None:
        raise ValueError("所选调查员当前不在进行中的战斗顺序内。")
    if combat.round_number < combat.action_available_from_round.get(actor_id, 1):
        raise ConflictError("调查员尚未到可行动轮次，请先由 Keeper 推进顺序。")
    return slot
