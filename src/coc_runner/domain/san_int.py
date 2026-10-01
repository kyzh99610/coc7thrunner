from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.dice import RollOutcome, evaluate_d100_roll
from coc_runner.domain.sanity_treatment import TREATMENT_RECEIPT, SanityTreatmentRecord, resolve_sanity_treatment

if TYPE_CHECKING:
    from coc_runner.domain.models import AuthoritativeAction, QueuedKPPrompt, SessionState


SAN_INT_RECEIPT_TYPE = "deterministic_san_int_check_receipt"


class SanIntResolution(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    loss_applied: int = Field(ge=5, le=99)
    intelligence: int = Field(ge=1, le=99)
    roll_total: int = Field(ge=1, le=100)
    outcome: RollOutcome
    int_success: bool
    temporary_insanity_review_required: bool


class SanIntOpportunity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_id: str
    source_receipt_action_id: str
    source_label: str
    loss_applied: int = Field(ge=5, le=99)


def resolve_san_int(*, loss_applied: int, intelligence: int, roll_total: int) -> SanIntResolution:
    if not 5 <= loss_applied <= 99 or not 1 <= intelligence <= 99:
        raise ValueError("invalid SAN intelligence check parameters")
    outcome = evaluate_d100_roll(roll_total, intelligence)
    # Understanding the shock is the adverse outcome here; failure avoids this
    # temporary trigger, but cannot negate a cumulative indefinite trigger.
    success = outcome not in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
    return SanIntResolution(
        loss_applied=loss_applied, intelligence=intelligence, roll_total=roll_total,
        outcome=outcome, int_success=success, temporary_insanity_review_required=success,
    )


def san_int_receipt(session: SessionState, prompt_id: str) -> AuthoritativeAction | None:
    return next((action for action in session.authoritative_actions
                 if action.structured_action.get("type") == SAN_INT_RECEIPT_TYPE
                 and action.structured_action.get("san_aftermath_prompt_id") == prompt_id
                 and action.source_type in {"human_player", "manual_operator"}
                 and action.visibility_scope == "investigator_private"), None)


def require_san_loss_source(session: SessionState, prompt: QueuedKPPrompt) -> AuthoritativeAction:
    sources = [a for a in session.authoritative_actions if a.action_id == prompt.source_action_id]
    source = sources[0] if len(sources) == 1 else None
    valid_source = bool(source and source.structured_action.get("type") == "deterministic_san_check_receipt"
                        and source.source_type == "human_player" and source.actor_type == "investigator"
                        and source.actor_id == prompt.san_actor_id)
    if source and source.structured_action.get("type") == TREATMENT_RECEIPT:
        try:
            record = SanityTreatmentRecord.model_validate(source.structured_action.get("record"))
            result = record.resolution
            recomputed = resolve_sanity_treatment(
                method=result.method, roll_total=result.roll_total, sanity_before=result.sanity_before,
                mythos=result.mythos, therapist_skill=result.therapist_skill, difficulty=result.difficulty,
                effect_roll=result.effect_roll, recovery_roll=result.recovery_roll,
                clinical_check_allowed=result.recovery_check_allowed,
            )
            valid_source = (source.source_type == "manual_operator" and source.actor_type == "keeper"
                            and source.actor_id == session.keeper_id and record.actor_id == prompt.san_actor_id
                            and record.session_id == session.session_id and record.receipt_action_id == source.action_id
                            and recomputed == result and result.delta < 0
                            and result.sanity_before == prompt.san_previous_sanity
                            and result.sanity_after == prompt.san_current_sanity
                            and -result.delta == prompt.san_loss_applied)
        except (ValueError, TypeError):
            valid_source = False
    if (prompt.category != "san_aftermath" or source is None or not valid_source
            or source.visibility_scope != "investigator_private" or source.visible_to != [prompt.san_actor_id]
            or source.structured_action.get("applied_sanity_loss") != prompt.san_loss_applied
            or source.structured_action.get("current_sanity") != prompt.san_current_sanity
            or source.structured_action.get("previous_sanity") != prompt.san_previous_sanity
            or source.structured_action.get("source_label") != prompt.san_source_label):
        raise ValueError("未找到可靠关联的原始 SAN 回执；请由 Keeper 人工核对，系统不会猜测补链。")
    return source


def require_san_int_source(session: SessionState, prompt: QueuedKPPrompt) -> AuthoritativeAction:
    if prompt.category != "san_aftermath" or (prompt.san_loss_applied or 0) < 5:
        raise ValueError("这条后续记录没有达到单次损失 5 点的 INT 检定条件。")
    source = require_san_loss_source(session, prompt)
    if int(source.structured_action.get("current_sanity") or 0) <= 0:
        raise ValueError("这次 SAN 已归零，请由 Keeper 处理角色状态，而不是再做临时疯狂 INT 检定。")
    return source


def san_int_opportunities(session: SessionState, actor_id: str) -> list[SanIntOpportunity]:
    state = session.character_states.get(actor_id)
    if state and state.sanity_condition and state.sanity_condition.phase != "recovered":
        return []
    opportunities: list[SanIntOpportunity] = []
    for prompt in session.progress_state.queued_kp_prompts:
        if (prompt.san_actor_id != actor_id or prompt.category != "san_aftermath"
                or prompt.status not in {"pending", "acknowledged"}
                or (prompt.san_loss_applied or 0) < 5 or san_int_receipt(session, prompt.prompt_id)):
            continue
        try:
            source = require_san_int_source(session, prompt)
        except ValueError:
            continue
        opportunities.append(SanIntOpportunity(
            prompt_id=prompt.prompt_id, source_receipt_action_id=source.action_id,
            source_label=str(source.structured_action["source_label"]),
            loss_applied=int(prompt.san_loss_applied or 0),
        ))
    return opportunities
