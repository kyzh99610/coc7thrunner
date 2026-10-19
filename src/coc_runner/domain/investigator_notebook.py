from __future__ import annotations

from datetime import datetime
from typing import Literal, TYPE_CHECKING
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.compat import StrEnum
from coc_runner.domain.notebook_evidence import (
    MAX_NOTEBOOK_EVIDENCE, NotebookEvidenceLink, NotebookEvidenceSelection,
    NotebookEvidenceSource, resolve_notebook_evidence,
)

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


class NotebookStatus(StrEnum):
    QUESTION = "question"
    HYPOTHESIS = "hypothesis"
    CLOSED = "closed"


NOTEBOOK_STATUS_LABELS = {
    NotebookStatus.QUESTION: "待追问",
    NotebookStatus.HYPOTHESIS: "个人猜想",
    NotebookStatus.CLOSED: "暂不跟进",
}
MAX_NOTEBOOK_ENTRIES = 128
MAX_NOTEBOOK_REVISIONS = 32


def _note_text(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("笔记标题和内容不能留空。")
    return value


class NotebookContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=1200)
    status: NotebookStatus = NotebookStatus.QUESTION

    _normalize_content = field_validator("title", "text")(_note_text)


class InvestigatorNotebookRequest(NotebookContent):
    actor_id: str = Field(min_length=1, max_length=80)
    expected_state_version: int = Field(ge=1)
    evidence_selections: list[NotebookEvidenceSelection] | None = Field(
        default=None, max_length=MAX_NOTEBOOK_EVIDENCE,
    )


class NotebookRevision(NotebookContent):
    session_id: str = Field(min_length=1, max_length=80)
    language_preference: Literal["zh-CN", "en-US"] = "zh-CN"
    created_at: datetime
    saved_at_version: int | None = Field(default=None, ge=1, exclude_if=lambda value: value is None)
    evidence_links: list[NotebookEvidenceLink] = Field(
        default_factory=list, max_length=MAX_NOTEBOOK_EVIDENCE, exclude_if=lambda value: not value,
    )

    @model_validator(mode="after")
    def unique_evidence(self) -> "NotebookRevision":
        if len({link.evidence_key for link in self.evidence_links}) != len(self.evidence_links):
            raise ValueError("同一版本的依据不能重复关联。")
        return self


class InvestigatorNotebookEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note_id: str = Field(min_length=1, max_length=80)
    actor_id: str = Field(min_length=1, max_length=80)
    source_session_id: str = Field(min_length=1, max_length=80)
    source_scenario_title: str = Field(min_length=1, max_length=160)
    revisions: list[NotebookRevision] = Field(min_length=1, max_length=MAX_NOTEBOOK_REVISIONS)

    @property
    def latest(self) -> NotebookRevision:
        return self.revisions[-1]

    @model_validator(mode="after")
    def validate_history(self) -> "InvestigatorNotebookEntry":
        if self.revisions[0].session_id != self.source_session_id:
            raise ValueError("笔记来源必须对应最初记录的场次。")
        times = [revision.created_at for revision in self.revisions]
        if any(time.tzinfo is None or time.utcoffset() is None for time in times) or times != sorted(times):
            raise ValueError("笔记修订时间必须带时区，且按顺序保留。")
        return self


def revise_notebook(
    entries: list[InvestigatorNotebookEntry], request: InvestigatorNotebookRequest, *,
    note_id: str | None, session_id: str, scenario_title: str,
    language_preference: Literal["zh-CN", "en-US"], now: datetime,
    evidence_sources: list[NotebookEvidenceSource] | None = None,
) -> tuple[list[InvestigatorNotebookEntry], InvestigatorNotebookEntry]:
    """Player opinions are saved separately from world facts and action declarations."""
    content = {field: getattr(request, field) for field in ("title", "text", "status")}
    original = next((entry for entry in entries if entry.note_id == note_id and entry.actor_id == request.actor_id), None)
    if note_id is not None and original is None:
        raise ValueError("找不到你要修订的私人笔记；请刷新页面。")
    content["evidence_links"] = resolve_notebook_evidence(
        request.evidence_selections, evidence_sources or [], original.latest.evidence_links if original else [],
    )
    revision = NotebookRevision(**content, session_id=session_id, language_preference=language_preference,
                                created_at=now, saved_at_version=request.expected_state_version + 1)
    if note_id is None:
        if len(entries) >= MAX_NOTEBOOK_ENTRIES:
            raise ValueError("已达 128 条私人笔记上限；不会静默丢弃旧笔记。")
        if any(all(getattr(entry.latest, field) == value for field, value in content.items()) for entry in entries):
            raise ValueError("这条笔记已经保存；请刷新后修订原笔记。")
        entry = InvestigatorNotebookEntry(
            note_id=f"note-{uuid4().hex}", actor_id=request.actor_id,
            source_session_id=session_id, source_scenario_title=scenario_title, revisions=[revision],
        )
        return [*entries, entry], entry
    assert original is not None
    if len(original.revisions) >= MAX_NOTEBOOK_REVISIONS:
        raise ValueError("此笔记已保留 32 次修订；请另写一条笔记，不会覆盖旧版本。")
    if all(getattr(original.latest, field) == value for field, value in content.items()):
        raise ValueError("笔记没有变化；原版本已保留。")
    entry = InvestigatorNotebookEntry.model_validate({
        **original.model_dump(), "revisions": [*original.revisions, revision],
    })
    return [entry if item.note_id == note_id else item.model_copy(deep=True) for item in entries], entry


def draft_context_version_drift(session: SessionState, created_at_version: int) -> int:
    """Only proven notebook saves are context-neutral; unknown legacy versions remain conservative."""
    note_versions = {
        revision.saved_at_version
        for entries in session.investigator_notebooks.values()
        for entry in entries
        for revision in entry.revisions
        if revision.session_id == session.session_id and revision.saved_at_version is not None
        and created_at_version < revision.saved_at_version <= session.state_version
    }
    return session.state_version - created_at_version - len(note_versions)
