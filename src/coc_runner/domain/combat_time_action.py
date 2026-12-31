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
            raise ValueError("这里不能同时改剧本计数，请分两次做。")
        if self.npc_outcome is not None or self.confirmed_beat_id is not None:
            raise ValueError("这里不能同时改人物状态或剧情，请分两次做。")
        return self


def plan_no_roll_combat_action(
    session: SessionState, *, actor_id: str, request: KeeperCombatNoRollActionRequest,
) -> CombatActionContext:
    combat = session.combat_context
    if session.status != SessionStatus.ACTIVE or combat is None:
        raise ConflictError("现在没有在打的战斗。")
    if combat.started_at != request.combat_started_at or combat.round_number != request.combat_round_number:
        raise ConflictError("战斗已经往前走了，请看一眼现在轮到谁。")
    if not any(p.actor_id == actor_id and p.kind == ParticipantKind.HUMAN for p in session.participants):
        raise ValueError("这里只处理玩家已经交上来的行动。")
    slot = ordinary_combat_action_slot(session, actor_id)
    if slot is None:
        raise ValueError("这位调查员不在这场战斗里。")
    if combat.round_number < combat.action_available_from_round.get(actor_id, 1):
        raise ConflictError("还没轮到这位调查员。")
    return slot
