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
        return "你当前暂时缺席，不能提交新的调查声明；请先让 Keeper 恢复你的在场状态。"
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
        return "仅进行中的会话可以撤回未裁定行动；暂停时请先等 Keeper 恢复。"
    if source.action_id not in pending_action_ids:
        return "这条声明已结清或已撤回，不能再次撤回。"
    if (source.source_type != "human_player" or source.actor_type != "investigator"
            or source.structured_action.get("type") != "free_text_action"):
        return "只能撤回本人尚未裁定的自由行动声明。"
    if (source.created_at.utcoffset() is None or current_time.utcoffset() is None
            or source.created_at > current_time):
        return "这条声明的提交时间与本机时钟不一致，暂不撤回；请与 Keeper 核对存档和时钟，原文与待办保持不变。"
    if declaration_has_consequences(source):
        return "这条声明已带有状态变化，不能自行撤回；请交给 Keeper 处理。"
    if has_rule_evidence:
        return "这条声明已经检定，骰点与后果必须保留；请交给 Keeper 裁定，不能撤回后重掷。"
    if under_review:
        return "关联草稿正在审查；请先请 Keeper 退回草稿，再讨论改口。"
    if check_requested:
        return "Keeper 已请求检定；请先请 Keeper 取消检定请求，不能自行绕过。"
    return None
