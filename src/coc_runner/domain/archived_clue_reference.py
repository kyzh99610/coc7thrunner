from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS
from coc_runner.domain.models import ClueProgressState, InvestigatorCaseMemory, SessionState


class ArchivedClueActionReference(BaseModel):
    source_session_id: str = Field(min_length=9, max_length=80, pattern=r"^session-[A-Za-z0-9._-]+$")
    source_scenario_title: str = Field(min_length=1, max_length=160, strict=True)
    title: str = Field(min_length=1, max_length=120, strict=True)
    text: str = Field(min_length=1, max_length=8192, strict=True)
    status: ClueProgressState | None = None
    archived_at: datetime
    summary_only: bool = Field(strict=True)
    text_is_excerpt: bool = Field(strict=True)
    document_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    archive_ref: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$", exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def require_known_status(self) -> ArchivedClueActionReference:
        if self.status is not None and self.status not in CLUE_STATUS_LABELS:
            raise ValueError("未获知的材料不能作为旧案引用。")
        return self

    @property
    def reference_key(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode("utf-8")).hexdigest()


def archived_clue_source(memory: Mapping[str, Any], clue: Mapping[str, Any]) -> ArchivedClueActionReference | None:
    original = clue.get("full_text")
    summary_only = not isinstance(original, str) or not original.strip()
    text = clue.get("summary") if summary_only else original
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        return ArchivedClueActionReference(
            source_session_id=memory.get("source_session_id"), source_scenario_title=memory.get("scenario_title"),
            title=clue.get("title"), text=text[:8192], status=clue.get("status"),
            archived_at=memory.get("resolved_at"), summary_only=summary_only, text_is_excerpt=len(text) > 8192,
            document_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            archive_ref=clue.get("archive_ref"),
        )
    except ValidationError:
        return None


def archived_clue_sources(history: Sequence[InvestigatorCaseMemory]) -> list[ArchivedClueActionReference]:
    result = []
    for memory in history:
        payload = memory.model_dump(mode="json", exclude={"known_clues", "investigation_findings"})
        for clue in memory.known_clues:
            reference = archived_clue_source(payload, clue.model_dump(mode="json"))
            if reference is not None:
                result.append(reference)
    return result


def archived_clue_action_reference(
    session: SessionState, *, actor_id: str, reference_key: str, candidate_witness_ids: list[str],
) -> tuple[ArchivedClueActionReference, list[str]]:
    state = session.character_states.get(actor_id)
    matches = [item for item in archived_clue_sources(state.case_memory_history if state else [])
               if item.reference_key == reference_key]
    if len(matches) != 1:
        raise ValueError("无法引用未获知的往期线索；请从自己的案件档案重新选择材料。")
    audience = [actor_id]
    for witness in dict.fromkeys(candidate_witness_ids):
        other = session.character_states.get(witness)
        if witness != actor_id and other is not None and any(
            item.reference_key == reference_key for item in archived_clue_sources(other.case_memory_history)
        ):
            audience.append(witness)
    return matches[0], audience


def archived_clue_reference_payload(structured_action: Mapping[str, Any]) -> dict[str, Any]:
    raw = structured_action.get("archived_clue_reference")
    if not isinstance(raw, dict):
        return {}
    try:
        safe = ArchivedClueActionReference.model_validate(raw)
    except ValidationError:
        return {}
    return {"archived_clue_reference": safe.model_dump(mode="json")}
