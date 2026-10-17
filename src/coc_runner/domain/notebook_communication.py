from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.investigator_notebook import InvestigatorNotebookEntry, NotebookRevision

MAX_SHARE_REQUESTS = 128
MAX_COMMUNICATIONS = 1024


class ExcerptContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=600)

    @field_validator("title", "text")
    @classmethod
    def nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("请填写要交流的摘要标题和内容。")
        return value


class NotebookShareRequest(ExcerptContent):
    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1, strict=True)
    source_revision: int = Field(ge=1, le=32, strict=True)
    target_actor_ids: list[str] = Field(min_length=1, max_length=7)
    share_confirmed: bool = False

    @field_validator("target_actor_ids")
    @classmethod
    def unique_targets(cls, values: list[str]) -> list[str]:
        if any(not value or len(value) > 80 for value in values) or len(set(values)) != len(values):
            raise ValueError("交流对象不可重复或留空。")
        return values


class NotebookShareDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1, strict=True)
    decision: Literal["approve", "reject"]
    final: ExcerptContent | None = None
    reason: str = Field(default="", max_length=400)
    decision_confirmed: bool = False

    @model_validator(mode="after")
    def validate_decision(self) -> NotebookShareDecision:
        if self.decision == "approve" and self.final is None:
            raise ValueError("批准交流前请核对最终摘要。")
        if self.decision == "reject" and (self.final is not None or not self.reason.strip()):
            raise ValueError("不批准时请只填写原因，不交付摘要。")
        return self


class NotebookShareWithdrawal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1, strict=True)
    withdrawal_confirmed: bool = False


class SharedNotebookExcerpt(ExcerptContent):
    share_id: str = Field(min_length=1, max_length=80)
    source_actor_id: str = Field(min_length=1, max_length=80)
    source_actor_name: str = Field(min_length=1, max_length=160)
    source_session_id: str = Field(min_length=1, max_length=80)
    operator_id: str = Field(min_length=1, max_length=80)
    approved_at: datetime
    language_preference: Literal["zh-CN", "en-US"] = "zh-CN"
    content_kind: Literal["player_opinion"] = "player_opinion"

    @field_validator("approved_at")
    @classmethod
    def aware_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("交流时间必须包含时区。")
        return value


class NotebookShareRecord(NotebookShareRequest):
    share_id: str = Field(min_length=1, max_length=80)
    source_note_id: str = Field(min_length=1, max_length=80)
    source_snapshot: NotebookRevision
    requested_at: datetime
    status: Literal["pending", "approved", "rejected", "cancelled"] = "pending"
    decided_at: datetime | None = None
    decided_by: str | None = None
    final: SharedNotebookExcerpt | None = None
    reason: str = Field(default="", max_length=400)

    @model_validator(mode="after")
    def validate_record(self) -> NotebookShareRecord:
        if not self.share_confirmed or self.actor_id in self.target_actor_ids:
            raise ValueError("笔记交流需要本人确认并选择其他调查员。")
        times = [self.requested_at, self.source_snapshot.created_at]
        if self.decided_at is not None:
            times.append(self.decided_at)
        if any(time.tzinfo is None or time.utcoffset() is None for time in times):
            raise ValueError("交流记录必须保留带时区的时间。")
        if self.source_snapshot.created_at > self.requested_at:
            raise ValueError("交流来源不能晚于申请。")
        if self.status == "pending":
            if self.decided_at is not None or self.decided_by is not None or self.final is not None or self.reason:
                raise ValueError("待审交流不可包含已交付结果。")
        elif self.decided_at is None or not self.decided_by or self.decided_at < self.requested_at:
            raise ValueError("交流决定缺少有效的操作人或时间。")
        if (self.status == "approved") != (self.final is not None):
            raise ValueError("只有批准的摘要可以交付。")
        if self.final is not None and (
            self.final.share_id != self.share_id or self.final.source_actor_id != self.actor_id
            or self.final.operator_id != self.decided_by or self.final.approved_at != self.decided_at
        ):
            raise ValueError("交流决定与最终摘要不一致。")
        if self.status == "cancelled" and self.decided_by != self.actor_id:
            raise ValueError("只有本人可以撤回待审交流。")
        return self


def require_colocated(actor_id: str, targets: list[str], audience: list[str]) -> None:
    if actor_id in targets or not set([actor_id, *targets]).issubset(audience):
        raise ValueError("只能向同地点且在场的队友交流；有人已离开或缺席，请重聚后再核对。")


def source_entry(record: NotebookShareRecord, entries: list[InvestigatorNotebookEntry]) -> InvestigatorNotebookEntry:
    entry = next((item for item in entries if item.note_id == record.source_note_id and item.actor_id == record.actor_id), None)
    if (entry is None or len(entry.revisions) < record.source_revision
            or entry.revisions[record.source_revision - 1] != record.source_snapshot):
        raise ValueError("笔记交流来源版本不一致；不会猜测或交付被改写的内容。")
    return entry


def prepare_share(
    request: NotebookShareRequest, entry: InvestigatorNotebookEntry, *, audience: list[str], now: datetime,
) -> NotebookShareRecord:
    if not request.share_confirmed:
        raise ValueError("请明确确认只申请交流这段摘要。")
    if entry.actor_id != request.actor_id:
        raise PermissionError("只能申请交流自己的私人笔记。")
    if request.source_revision != len(entry.revisions):
        raise ValueError("笔记版本已变化，请刷新并重新核对要交流的摘要。")
    require_colocated(request.actor_id, request.target_actor_ids, audience)
    return NotebookShareRecord(
        **request.model_dump(), share_id=f"note-share-{uuid4().hex}", source_note_id=entry.note_id,
        source_snapshot=entry.latest.model_copy(deep=True), requested_at=now,
    )


def validate_communication_state(
    records: list[NotebookShareRecord], communications: dict[str, list[SharedNotebookExcerpt]],
    notebooks: dict[str, list[InvestigatorNotebookEntry]], actor_ids: set[str], human_ids: set[str],
) -> None:
    if len({record.share_id for record in records}) != len(records):
        raise ValueError("交流申请 ID 不可重复。")
    for record in records:
        if record.actor_id not in human_ids or not set(record.target_actor_ids).issubset(actor_ids):
            raise ValueError("交流申请只能关联当前本团调查员。")
        source_entry(record, notebooks.get(record.actor_id, []))
    known: dict[str, SharedNotebookExcerpt] = {}
    for actor, entries in communications.items():
        if actor not in actor_ids or len(entries) > MAX_COMMUNICATIONS or len({item.share_id for item in entries}) != len(entries):
            raise ValueError("交流摘要必须属于本团调查员，且每人至多 1024 条不重复记录。")
        for item in entries:
            if item.share_id in known and known[item.share_id] != item:
                raise ValueError("同一交流的已交付摘要不能互相矛盾。")
            known[item.share_id] = item
    for record in records:
        holders = {actor for actor, entries in communications.items() if any(item.share_id == record.share_id for item in entries)}
        if record.final is None:
            if holders:
                raise ValueError("未批准的交流不能交付。")
        elif holders != {record.actor_id, *record.target_actor_ids} or known.get(record.share_id) != record.final:
            raise ValueError("交流交付范围或最终内容不一致。")
