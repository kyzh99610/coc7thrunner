"""Hanging on while dying: one CON roll a round until someone gives first aid."""
from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionCharacterState, SessionState

DYING_ROLL_RECEIPT = "keeper_dying_roll"


class DyingRoll(BaseModel):
    """The last roll. A failed one waits for the Keeper: the rules say dead, the table may pay a price instead."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    held_on: bool
    combat_round: int | None = Field(default=None, ge=1)


def combat_round(session: SessionState) -> int | None:
    combat = session.combat_context
    return combat.round_number if combat and combat.status == "active" else None


def require_dying_roll(session: SessionState, state: SessionCharacterState) -> None:
    if not state.is_dying or state.death_confirmed:
        raise ValueError("他现在没有生命危险，不用掷。")
    if state.wound_treatment and state.wound_treatment.temporary_hit_point:
        raise ValueError("急救已经稳住他了，过一小时再看伤势。")
    last = state.dying_roll
    if last and not last.held_on:
        raise ValueError("他没撑住。先决定是留一口气，还是确认死亡。")
    if last and last.combat_round is not None and last.combat_round == combat_round(session):
        raise ValueError("这一轮已经掷过了，下一轮再掷。")
