from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.san_int import require_san_int_source, resolve_san_int, san_int_receipt

if TYPE_CHECKING:
    from coc_runner.domain.models import AuthoritativeAction, QueuedKPPrompt, SessionState


InsanityKind = Literal["temporary", "indefinite", "permanent"]
InsanityPhase = Literal["bout", "underlying", "recovered"]
RecoveryBasis = Literal["elapsed_duration", "safe_night_rest", "keeper_ruling"]
SANITY_CONDITION_RECEIPT = "keeper_sanity_condition_transition"
KIND_LABELS = {"temporary": "临时疯狂", "indefinite": "不定性疯狂", "permanent": "永久性疯狂"}
PHASE_LABELS = {"bout": "发作中", "underlying": "潜在疯狂（未康复）", "recovered": "已确认康复"}
_RANK = {"temporary": 1, "indefinite": 2, "permanent": 3}


class SanityCondition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    condition_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    kind: InsanityKind
    phase: InsanityPhase
    origin_session_id: str = Field(min_length=1)
    source_prompt_id: str = Field(min_length=1)
    source_action_id: str = Field(min_length=1)
    latest_trigger_session_id: str = Field(min_length=1)
    latest_trigger_action_id: str = Field(min_length=1)
    confirmed_by: str = Field(min_length=1)
    confirmed_at: datetime
    updated_at: datetime
    manifestation: str = Field(min_length=1, max_length=300)
    reason: str = Field(min_length=5, max_length=300)
    temporary_hours: int | None = Field(default=None, ge=1, le=10)
    recovery_basis: RecoveryBasis | None = None

    @model_validator(mode="after")
    def validate_lifecycle(self) -> SanityCondition:
        if (self.kind == "temporary") != (self.temporary_hours is not None):
            raise ValueError("temporary insanity alone requires a recorded 1D10 hour duration")
        if (self.phase == "recovered") != (self.recovery_basis is not None):
            raise ValueError("recovery requires an explicit basis")
        if self.kind == "permanent" and self.phase != "underlying":
            raise ValueError("permanent insanity has no ordinary recovery transition")
        if self.updated_at < self.confirmed_at:
            raise ValueError("condition update cannot precede confirmation")
        return self


def san_loss_is_blocked(condition: SanityCondition | None) -> bool:
    return condition is not None and condition.phase == "bout"


def require_sanity_condition_source(
    session: SessionState, prompt: QueuedKPPrompt,
) -> AuthoritativeAction:
    sources = [a for a in session.authoritative_actions if a.action_id == prompt.source_action_id]
    source = sources[0] if len(sources) == 1 else None
    if (prompt.category != "san_aftermath" or (prompt.san_loss_applied or 0) <= 0
            or source is None or source.structured_action.get("type") != "deterministic_san_check_receipt"
            or source.source_type != "human_player" or source.actor_type != "investigator"
            or source.actor_id != prompt.san_actor_id
            or source.visibility_scope != "investigator_private" or source.visible_to != [prompt.san_actor_id]
            or source.structured_action.get("applied_sanity_loss") != prompt.san_loss_applied
            or source.structured_action.get("current_sanity") != prompt.san_current_sanity
            or source.structured_action.get("previous_sanity") != prompt.san_previous_sanity
            or source.structured_action.get("source_label") != prompt.san_source_label):
        raise ValueError("没有可靠关联的原始 SAN 回执；请由 Keeper 核对，系统不会猜测诊断来源。")
    if prompt.status == "dismissed":
        raise ValueError("该后续已被撤销，不能用于确认疯狂状态。")
    return source


def eligible_insanity_kinds(session: SessionState, prompt: QueuedKPPrompt) -> tuple[InsanityKind, ...]:
    source = require_sanity_condition_source(session, prompt)
    state = session.character_states.get(str(prompt.san_actor_id))
    if state is None:
        return ()
    previous = state.sanity_condition
    if previous and previous.kind == "permanent":
        return ()
    if any(a.structured_action.get("type") == SANITY_CONDITION_RECEIPT
           and a.structured_action.get("source_san_receipt_action_id") == source.action_id
           for a in session.authoritative_actions):
        return ()
    # Old shocks cannot restart a cured condition or reset an existing duration.
    if previous and source.created_at <= previous.updated_at:
        return ()
    if state.current_sanity == 0:
        return ("permanent",) if prompt.san_current_sanity == 0 else ()
    if prompt.san_current_sanity == 0 or san_loss_is_blocked(previous):
        return ()
    kinds: list[InsanityKind] = []
    if previous and previous.phase == "underlying":
        kinds.append(previous.kind)
    elif (prompt.san_loss_applied or 0) >= 5:
        receipt = san_int_receipt(session, prompt.prompt_id)
        if (receipt and receipt.visible_to == [prompt.san_actor_id]
                and receipt.structured_action.get("source_san_receipt_action_id") == source.action_id
                and receipt.structured_action.get("target_actor_id") == prompt.san_actor_id
                and receipt.structured_action.get("intelligence") == next(
                    p.character.attributes.intelligence for p in session.participants
                    if p.actor_id == prompt.san_actor_id)):
            require_san_int_source(session, prompt)
            result = resolve_san_int(
                loss_applied=int(prompt.san_loss_applied or 0),
                intelligence=int(receipt.structured_action["intelligence"]),
                roll_total=int(receipt.structured_action["roll_total"]),
            )
            if result.int_success:
                kinds.append("temporary")
    if prompt.san_loss_period and prompt.san_loss_period.indefinite_review_suggested:
        kinds.append("indefinite")
    minimum = _RANK[previous.kind] if previous and previous.phase != "recovered" else 0
    return tuple(dict.fromkeys(kind for kind in kinds if _RANK[kind] >= minimum))


def confirm_sanity_condition(
    *, previous: SanityCondition | None, kind: InsanityKind, actor_id: str,
    condition_id: str, session_id: str, prompt_id: str, source_action_id: str,
    operator_id: str, current_time: datetime, manifestation: str, reason: str,
    temporary_hours: int | None, game_day_confirmed: bool,
) -> SanityCondition:
    if kind == "indefinite" and not game_day_confirmed:
        raise ValueError("请由 Keeper 确认累计损失所对应的游戏日边界。")
    if previous and previous.phase != "recovered":
        if previous.phase == "bout" or _RANK[kind] < _RANK[previous.kind]:
            raise ValueError("不能重启当前发作或把尚未康复的疯狂降级。")
        if previous.kind == kind:
            if temporary_hours not in {None, previous.temporary_hours}:
                raise ValueError("复发沿用原临时疯狂时长，不能重新掷骰或重置持续时间。")
            return SanityCondition.model_validate({**previous.model_dump(),
                "phase": "bout", "latest_trigger_session_id": session_id,
                "latest_trigger_action_id": source_action_id, "updated_at": current_time,
                "manifestation": manifestation, "reason": reason,
            })
    return SanityCondition(
        condition_id=condition_id, actor_id=actor_id, kind=kind,
        phase="underlying" if kind == "permanent" else "bout",
        origin_session_id=session_id, source_prompt_id=prompt_id, source_action_id=source_action_id,
        latest_trigger_session_id=session_id, latest_trigger_action_id=source_action_id,
        confirmed_by=operator_id, confirmed_at=current_time, updated_at=current_time,
        manifestation=manifestation, reason=reason, temporary_hours=temporary_hours,
    )


def finish_sanity_bout(condition: SanityCondition, *, reason: str, current_time: datetime) -> SanityCondition:
    if condition.phase != "bout":
        raise ValueError("当前没有可结束的疯狂发作；结束发作也不等于康复。")
    return SanityCondition.model_validate({**condition.model_dump(), "phase": "underlying",
                                          "reason": reason, "updated_at": current_time})


def recover_sanity_condition(
    condition: SanityCondition, *, basis: RecoveryBasis, reason: str, current_time: datetime,
    elapsed_hours: float, safe_rest_confirmed: bool,
) -> SanityCondition:
    if condition.kind == "permanent" or condition.phase != "underlying":
        raise ValueError("请先结束发作；永久性疯狂不能通过普通康复流程解除。")
    if condition.kind == "temporary":
        valid = ((basis == "elapsed_duration" and elapsed_hours >= int(condition.temporary_hours or 0))
                 or (basis == "safe_night_rest" and safe_rest_confirmed))
        if not valid:
            raise ValueError("临时疯狂须已满原记录时长，或由 Keeper 确认安全地点的一夜充分休息。")
    elif basis != "keeper_ruling":
        raise ValueError("不定性疯狂不因休息自动康复；须由 Keeper 明确裁定康复依据。")
    return SanityCondition.model_validate({**condition.model_dump(), "phase": "recovered",
        "recovery_basis": basis, "reason": reason, "updated_at": current_time})
