from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from pydantic import BaseModel, Field, field_validator, model_validator

from coc_runner.compat import StrEnum
from coc_runner.domain.canonical_state import CanonicalVisibilityScope, NpcRuntimeState


class NpcConversationKind(StrEnum):
    STATEMENT = "statement"
    PROMISE = "promise"


class NpcConversationStatus(StrEnum):
    OPEN = "open"
    CORROBORATED = "corroborated"
    DISPUTED = "disputed"
    FULFILLED = "fulfilled"
    CLOSED = "closed"


KIND_LABELS = {NpcConversationKind.STATEMENT: "证言", NpcConversationKind.PROMISE: "约定"}
STATUS_LABELS = {
    NpcConversationStatus.OPEN: "待追问 / 核验",
    NpcConversationStatus.CORROBORATED: "已有佐证",
    NpcConversationStatus.DISPUTED: "存在矛盾",
    NpcConversationStatus.FULFILLED: "约定已履行",
    NpcConversationStatus.CLOSED: "Keeper 已结束跟进",
}


def conversation_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("对话记录不能留空。")
    return normalized


def allowed_conversation_statuses(kind: NpcConversationKind) -> tuple[NpcConversationStatus, ...]:
    outcomes = (
        (NpcConversationStatus.CORROBORATED, NpcConversationStatus.DISPUTED)
        if kind == NpcConversationKind.STATEMENT
        else (NpcConversationStatus.FULFILLED,)
    )
    return (NpcConversationStatus.OPEN, *outcomes, NpcConversationStatus.CLOSED)


def npc_conversation_witnesses(
    runtime: NpcRuntimeState, *, current_scene_id: str, scene_witness_ids: list[str]
) -> list[str]:
    if not runtime.present_in_scene or runtime.active_scene_id not in {None, current_scene_id}:
        raise ValueError("NPC 不在当前场景，不能登记为调查员亲耳听见的对话。")
    witnesses = [
        actor_id for actor_id in scene_witness_ids
        if runtime.known_to_investigators and (
            runtime.visibility_scope == CanonicalVisibilityScope.PUBLIC
            or runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET
            and actor_id in runtime.visible_to
        )
    ]
    if not witnesses:
        raise ValueError("当前场景没有已认识此 NPC 的调查员；请先单独介绍 NPC。")
    return witnesses


class NpcConversationFollowUp(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)
    operator_id: str = Field(min_length=1, max_length=80)
    status: NpcConversationStatus
    note: str = Field(min_length=1, max_length=600)
    created_at: datetime

    _normalize_note = field_validator("note")(conversation_text)


class NpcConversationRecord(BaseModel):
    record_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    npc_name: str = Field(min_length=1, max_length=80)
    kind: NpcConversationKind
    text: str = Field(min_length=1, max_length=600)
    source_session_id: str = Field(min_length=1, max_length=80)
    source_scene_id: str = Field(min_length=1, max_length=120)
    source_event_id: str = Field(min_length=1, max_length=80)
    heard_by_actor_ids: list[str] = Field(default_factory=list, max_length=8)
    status: NpcConversationStatus = NpcConversationStatus.OPEN
    follow_ups: list[NpcConversationFollowUp] = Field(default_factory=list, max_length=128)
    created_at: datetime

    _normalize_text = field_validator("text", "npc_name")(conversation_text)

    @model_validator(mode="after")
    def validate_record(self) -> "NpcConversationRecord":
        if len(self.heard_by_actor_ids) != len(set(self.heard_by_actor_ids)) or any(
            not actor_id.strip() for actor_id in self.heard_by_actor_ids
        ):
            raise ValueError("对话知情范围必须是唯一的调查员 ID。")
        if any(item.status not in allowed_conversation_statuses(self.kind) for item in self.follow_ups):
            raise ValueError("证言核验与约定履行不能混用。")
        if self.status != (self.follow_ups[-1].status if self.follow_ups else NpcConversationStatus.OPEN):
            raise ValueError("对话状态必须来自 Keeper 的跟进记录。")
        times = [self.created_at, *(item.created_at for item in self.follow_ups)]
        if any(time.tzinfo is None or time.utcoffset() is None for time in times):
            raise ValueError("对话时间必须包含时区。")
        if times != sorted(times):
            raise ValueError("对话跟进记录必须按时间排列。")
        return self


class VisibleNpcConversation(BaseModel):
    record_id: str
    npc_id: str
    npc_name: str
    kind: NpcConversationKind
    text: str
    source_session_id: str
    status: NpcConversationStatus
    follow_up_notes: list[str] = Field(default_factory=list)
    created_at: datetime


def project_npc_conversations(
    records: list[NpcConversationRecord], *, keeper: bool, viewer_id: str | None
) -> list[VisibleNpcConversation]:
    return [
        VisibleNpcConversation(
            record_id=record.record_id, npc_id=record.npc_id, npc_name=record.npc_name,
            kind=record.kind, text=record.text, source_session_id=record.source_session_id,
            status=record.status, follow_up_notes=[item.note for item in record.follow_ups],
            created_at=record.created_at,
        )
        for record in records
        if keeper or viewer_id is not None and viewer_id in record.heard_by_actor_ids
    ]


def npc_conversation_action_reference(
    records: list[NpcConversationRecord], *, record_id: str, actor_id: str,
    candidate_witness_ids: list[str],
) -> tuple[VisibleNpcConversation, list[str]]:
    record = next((item for item in records if item.record_id == record_id), None)
    if record is None or actor_id not in record.heard_by_actor_ids:
        raise ValueError("无法引用未获知的 NPC 对话；请刷新并选择自己的已知记录。")
    audience = list(dict.fromkeys([
        actor_id,
        *(witness for witness in candidate_witness_ids if witness in record.heard_by_actor_ids),
    ]))
    reference = project_npc_conversations([record], keeper=False, viewer_id=actor_id)[0]
    # The full history remains in the record; an action carries only the latest follow-up.
    return reference.model_copy(update={"follow_up_notes": reference.follow_up_notes[-1:]}), audience


def npc_conversation_reference_payload(structured_action: Mapping[str, Any]) -> dict[str, Any]:
    reference = structured_action.get("npc_conversation_reference")
    if not isinstance(reference, dict):
        return {}
    # Re-project imported metadata rather than forwarding arbitrary nested fields.
    projected = VisibleNpcConversation.model_validate(reference)
    return {"npc_conversation_reference": projected.model_copy(
        update={"follow_up_notes": projected.follow_up_notes[-1:]}
    ).model_dump(mode="json")}


def follow_up_npc_conversation(
    record: NpcConversationRecord, follow_up: NpcConversationFollowUp
) -> NpcConversationRecord:
    if record.follow_ups and (
        record.follow_ups[-1].note == follow_up.note and record.status == follow_up.status
    ):
        raise ValueError("这条跟进说明已经记录；请刷新页面。")
    return NpcConversationRecord.model_validate({
        **record.model_dump(), "status": follow_up.status,
        "follow_ups": [*record.follow_ups, follow_up],
    })


def npc_conversation_context_lines(records: list[VisibleNpcConversation], limit: int = 8) -> list[str]:
    prioritized = sorted(
        records, key=lambda record: (record.status != NpcConversationStatus.OPEN, -record.created_at.timestamp())
    )
    return [
        f"NPC {KIND_LABELS[record.kind]}（记录其说法，不等同事实）：{record.npc_name} · "
        f"{STATUS_LABELS[record.status]} · {record.text[:240]}"
        + (f" · 最新跟进：{record.follow_up_notes[-1][:160]}" if record.follow_up_notes else "")
        for record in prioritized[:limit]
    ]
