from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

if TYPE_CHECKING:
    from coc_runner.domain.models import AuthoritativeAction, SessionState


PLAYER_DECLARATION_WITHDRAWAL = "player_declaration_withdrawal"


def is_keeper_declaration_author(
    *, actor_id: str, actor_type: str, keeper_id: str | None = None,
) -> bool:
    """Reference metadata is context, not authority over a human declaration."""
    return actor_type == "keeper" and (keeper_id is None or actor_id == keeper_id)


def declaration_attendance_block_reason(session: SessionState, actor_id: str) -> str | None:
    attendance = session.participant_attendance.get(actor_id)
    if attendance is not None and attendance.status == "absent":
        return "你现在算缺席，请先让主持人把你加回来。"
    return None


class PlayerDeclarationWithdrawalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1, max_length=80)
    source_player_action_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1, strict=True)
    reason: str = Field(min_length=1, max_length=300)
    withdrawal_confirmed: Literal[True]

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


def declaration_has_consequences(action: AuthoritativeAction) -> bool:
    return bool(
        any(action.effects.model_dump().values())
        or action.applied_effects or action.applied_beat_transitions
        or action.structured_action.get("development_mark_added") is True
    )


def withdrawn_player_action_ids(session: SessionState) -> frozenset[str]:
    """Recognize only append-only withdrawals by the original human author."""
    human_ids = {participant.actor_id for participant in session.participants if participant.kind == "human"}
    declarations: dict[str, AuthoritativeAction] = {}
    withdrawn: set[str] = set()
    for action in session.authoritative_actions:
        if (action.source_type != "human_player" or action.actor_type != "investigator"
                or action.actor_id not in human_ids):
            continue
        if action.structured_action.get("type") == "free_text_action":
            declarations[action.action_id] = action
            continue
        if action.structured_action.get("type") != PLAYER_DECLARATION_WITHDRAWAL:
            continue
        source_id = action.structured_action.get("source_player_action_id")
        source = declarations.get(source_id) if isinstance(source_id, str) else None
        if (source is not None and action.actor_id == source.actor_id
                and action.visibility_scope == source.visibility_scope
                and set(action.visible_to) == set(source.visible_to)
                and action.created_at >= source.created_at
                and not declaration_has_consequences(source)
                and not declaration_has_consequences(action)):
            withdrawn.add(source.action_id)
    return frozenset(withdrawn)


def declaration_withdrawal_block_reason(
    session: SessionState, source: AuthoritativeAction, *,
    pending_action_ids: tuple[str, ...], has_rule_evidence: bool,
    under_review: bool, check_requested: bool, current_time: datetime,
) -> str | None:
    if session.status != "active":
        return "团暂停时不能撤回行动。"
    if source.action_id not in pending_action_ids:
        return "这次行动已经有结果，或者已经撤回了。"
    if (source.source_type != "human_player" or source.actor_type != "investigator"
            or source.structured_action.get("type") != "free_text_action"):
        return "只能撤回自己还没有结果的行动。"
    if (source.created_at.utcoffset() is None or current_time.utcoffset() is None
            or source.created_at > current_time):
        return "这次行动的提交时间比电脑现在的时间还晚，请先检查系统时间。"
    if declaration_has_consequences(source):
        return "这次行动已经带来变化，不能撤回；想改就和主持人说。"
    if has_rule_evidence:
        return "已经掷过骰子，不能撤回重来。"
    if under_review:
        return "主持人正在写这次行动的结果，想改就直接说一声。"
    if check_requested:
        return "主持人要你先掷骰。想改行动，就请主持人取消这次掷骰。"
    return None
