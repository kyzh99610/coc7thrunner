from __future__ import annotations

import hashlib
from typing import Literal, TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.compat import StrEnum

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MAX_NOTEBOOK_EVIDENCE = 4


class EvidenceRelation(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    FOLLOW_UP = "follow_up"


EVIDENCE_RELATION_LABELS = {
    EvidenceRelation.SUPPORTS: "支持这个想法",
    EvidenceRelation.CONTRADICTS: "与这个想法矛盾",
    EvidenceRelation.FOLLOW_UP: "还需追问 / 核对",
}
EVIDENCE_KIND_LABELS = {"clue": "已知线索", "npc_conversation": "NPC 证言 / 约定"}


class NotebookEvidenceSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_session_id: str = Field(min_length=1, max_length=80)
    source_scenario_title: str = Field(min_length=1, max_length=160)
    kind: Literal["clue", "npc_conversation"]
    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=1240)
    source_status: str = Field(min_length=1, max_length=80)

    @property
    def evidence_key(self) -> str:
        snapshot = NotebookEvidenceSource.model_validate(self.model_dump(include=set(NotebookEvidenceSource.model_fields)))
        return hashlib.sha256(snapshot.model_dump_json().encode("utf-8")).hexdigest()


class NotebookEvidenceSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    evidence_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    relation: EvidenceRelation = EvidenceRelation.FOLLOW_UP


class NotebookEvidenceLink(NotebookEvidenceSource):
    relation: EvidenceRelation = EvidenceRelation.FOLLOW_UP


def _excerpt(text: str) -> str:
    return text[:1200] + (" …（节选）" if len(text) > 1200 else "")


def available_notebook_evidence(session: SessionState, actor_id: str) -> list[NotebookEvidenceSource]:
    """Offer only evidence this investigator actually knows, not Keeper metadata."""
    from coc_runner.domain.models import ClueProgressState
    from coc_runner.domain.npc_conversation import KIND_LABELS, STATUS_LABELS, project_npc_conversations
    from coc_runner.domain.secrets import is_clue_known_to_investigator

    sources = [
        NotebookEvidenceSource(
            source_session_id=session.session_id, source_scenario_title=session.scenario.title[:160],
            kind="clue", source_id=clue.clue_id, title=clue.title, text=_excerpt(clue.text),
            source_status=clue.status.value,
        )
        for clue in session.scenario.clues
        if clue.status not in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
        and is_clue_known_to_investigator(clue, actor_id=actor_id)
    ]
    for record in project_npc_conversations(session.npc_conversations, keeper=False, viewer_id=actor_id):
        title = f"{record.npc_name} · {KIND_LABELS[record.kind]}"
        if record.relayed_by:
            title += f"（经 {record.relayed_by} 转述）"
        text = record.text
        if record.follow_up_notes:
            text += "\n最近获知的跟进：" + record.follow_up_notes[-1]
        source_title = session.scenario.title
        if record.source_session_id != session.session_id:
            state = session.character_states.get(actor_id)
            source_title = next((memory.scenario_title for memory in state.case_memory_history
                                 if memory.source_session_id == record.source_session_id), "此前场次") if state else "此前场次"
        sources.append(NotebookEvidenceSource(
            source_session_id=record.source_session_id,
            source_scenario_title=source_title[:160], kind="npc_conversation",
            source_id=record.record_id, title=title[:160], text=_excerpt(text),
            source_status=STATUS_LABELS[record.status],
        ))
    return sources


def resolve_notebook_evidence(
    selections: list[NotebookEvidenceSelection] | None,
    sources: list[NotebookEvidenceSource],
    previous: list[NotebookEvidenceLink],
) -> list[NotebookEvidenceLink]:
    if selections is None:
        return [link.model_copy(deep=True) for link in previous]
    if len(selections) > MAX_NOTEBOOK_EVIDENCE or len({item.evidence_key for item in selections}) != len(selections):
        raise ValueError("每条笔记最多关联 4 条不重复依据。")
    # An old snapshot is usable only from this owner's existing note, not a posted label/body.
    allowed = {source.evidence_key: source for source in [*sources, *previous]}
    result = []
    for selection in selections:
        source = allowed.get(selection.evidence_key)
        if source is None:
            raise ValueError("所选依据不在你当前已知记录或这条笔记的旧依据中；请重新核对。")
        fields = source.model_dump(include=set(NotebookEvidenceSource.model_fields))
        result.append(NotebookEvidenceLink(**fields, relation=selection.relation))
    return result
