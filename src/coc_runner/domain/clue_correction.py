from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import ConfigDict, Field

from coc_runner.domain.models import (
    KeeperLiveControlRequest, ReviewStatus, ScenarioClue, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.secrets import is_clue_known_to_investigator


CLUE_CORRECTION = "keeper_clue_text_corrected"
MAX_CLUE_CORRECTION_TEXT = 8192


class KeeperClueCorrectionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    text: str = Field(min_length=1, max_length=MAX_CLUE_CORRECTION_TEXT)
    reason: str = Field(min_length=1, max_length=400)
    correction_confirmed: bool = Field(strict=True)


def clue_correction_audience(
    clue: ScenarioClue, actor_ids: list[str],
) -> tuple[VisibilityScope, list[str]]:
    known = [actor for actor in actor_ids if is_clue_known_to_investigator(clue, actor_id=actor)]
    if known and clue.visibility_scope == VisibilityScope.PUBLIC:
        return VisibilityScope.PUBLIC, []
    if not known:
        return VisibilityScope.KP_ONLY, []
    return (VisibilityScope.INVESTIGATOR_PRIVATE if len(known) == 1 else VisibilityScope.SHARED_SUBSET), known


@dataclass(frozen=True)
class ClueCorrectionPlan:
    clue: ScenarioClue
    visibility_scope: VisibilityScope
    visible_to: list[str]


def plan_clue_correction(
    session: SessionState, clue_id: str, request: KeeperClueCorrectionRequest, *, now: datetime,
) -> ClueCorrectionPlan:
    if session.status == SessionStatus.COMPLETED:
        raise ValueError("本局已结束，不能更正已封存的线索。")
    if not request.correction_confirmed:
        raise ValueError("请明确确认更正正文与原知情范围；不会自动公开或改写旧记录。")
    matches = [clue for clue in session.scenario.clues if clue.clue_id == clue_id]
    if len(matches) != 1:
        raise LookupError("此线索不存在或身份不唯一，不能猜测要更正的记录。")
    clue = matches[0]
    if clue.text == request.text:
        raise ValueError("正文没有变化，未创建重复更正。")
    if any(
        draft.review_status == ReviewStatus.PENDING and (
            draft.structured_action.get("clue_id") == clue_id
            or any(effect.clue_id == clue_id or effect.clue_title == clue.title
                   for effect in draft.effects.clue_state_effects)
        ) for draft in session.draft_actions
    ):
        raise ValueError("这条线索仍有关联待审草稿；请先审阅或退回，避免沿用旧正文。")
    scope, recipients = clue_correction_audience(clue, [p.actor_id for p in session.participants])
    return ClueCorrectionPlan(
        clue=clue.model_copy(deep=True, update={"text": request.text, "last_updated_at": now}),
        visibility_scope=scope, visible_to=recipients,
    )
