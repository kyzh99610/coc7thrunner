from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from coc_runner.domain.archived_clue_reference import ArchivedClueActionReference, archived_clue_reference_payload
from coc_runner.domain.clue_action_reference import ClueActionReference, clue_reference_payload
from coc_runner.domain.models import (
    ClueProgressState, EventType, SessionEvent, SessionState, SessionStatus, ViewerRole,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE, DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE,
)
from coc_runner.domain.npc_conversation import (
    KIND_LABELS, PLEDGE_LABELS, STATUS_LABELS, VisibleNpcConversation,
    npc_conversation_reference_payload, project_npc_conversations,
)
from coc_runner.domain.secrets import is_clue_known_to_investigator, is_visible_to_viewer
from coc_runner.domain.world_time import RecordedWorldTime


class RecordFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


RecordCategory = Literal["开场", "玩家声明", "玩家操作", "规则结果", "正式结果"]
_RULE_RECEIPT_TYPES = frozenset({
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE, COMPANION_RELIEF_RECEIPT,
    DETERMINISTIC_CHASE_CHECK_RECEIPT_ACTION_TYPE, DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE, DETERMINISTIC_SKILL_DEVELOPMENT_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_LUCK_RECOVERY_RECEIPT_ACTION_TYPE,
})
_EVENT_CATEGORIES: dict[EventType, RecordCategory] = {
    EventType.SESSION_STARTED: "开场", EventType.PLAYER_ACTION: "玩家声明",
    EventType.REVIEWED_ACTION: "正式结果", EventType.MANUAL_ACTION: "正式结果",
}


def session_history_category(event: SessionEvent) -> RecordCategory | None:
    """Classify recorded play, excluding unconfirmed content and administrative events."""
    if not event.is_authoritative or event.event_type not in _EVENT_CATEGORIES:
        return None
    kind = event.structured_payload.get("type")
    if isinstance(kind, str) and kind in _RULE_RECEIPT_TYPES:
        return "规则结果"
    if event.event_type == EventType.PLAYER_ACTION and kind is not None and kind != "free_text_action":
        return "玩家操作"
    return _EVENT_CATEGORIES[event.event_type]


class RecordClue(RecordFields):
    title: str
    text: str


class RecordConversation(RecordFields):
    npc_name: str
    kind: str
    text: str
    status: str
    follow_up_notes: list[str] = Field(default_factory=list)
    relayed_by: str | None = None


class RecordConversationReference(RecordConversation):
    source_session_id: str
    created_at: datetime


class RecordEntry(RecordFields):
    created_at: datetime
    recorded_world_time: RecordedWorldTime | None = Field(default=None, exclude_if=lambda value: value is None)
    category: RecordCategory
    author: str
    text: str
    clue_reference: ClueActionReference | None = Field(default=None, exclude_if=lambda value: value is None)
    archived_clue_reference: ArchivedClueActionReference | None = Field(default=None, exclude_if=lambda value: value is None)
    npc_conversation_reference: RecordConversationReference | None = Field(default=None, exclude_if=lambda value: value is None)
    reference_unavailable: bool = Field(default=False, exclude_if=lambda value: not value)


class RecordEnding(RecordFields):
    title: str
    epilogue: str
    follow_up: str | None = None
    own_personal_epilogue: str | None = Field(default=None, exclude_if=lambda value: value is None)


class SessionRecord(RecordFields):
    format: Literal["coc-session-record/v1"] = "coc-session-record/v1"
    language_preference: Literal["zh-CN"] = "zh-CN"
    session_id: str
    scenario_title: str
    state_version: int
    saved_at: datetime
    status: SessionStatus
    audience: Literal["public", "investigator"]
    viewer_name: str | None = None
    entries: list[RecordEntry]
    clues: list[RecordClue]
    npc_conversations: list[RecordConversation]
    ending: RecordEnding | None = None


def _conversation(record: VisibleNpcConversation) -> RecordConversation:
    if record.pledged_words or record.pledge_outcome:
        return RecordConversation(
            npc_name=record.npc_name, kind="私约" if record.pledged_words else "赴约回应",
            text=f"我答应：{record.pledged_words}\n对方回应：{record.text}" if record.pledged_words else record.text,
            status=PLEDGE_LABELS[record.pledge_outcome or record.status], follow_up_notes=record.follow_up_notes,
        )
    return RecordConversation(
        npc_name=record.npc_name, kind=KIND_LABELS[record.kind], text=record.text,
        status=STATUS_LABELS[record.status], follow_up_notes=list(record.follow_up_notes),
        relayed_by=record.relayed_by,
    )


def _entry(event: SessionEvent, category: RecordCategory, author: str) -> RecordEntry:
    # Quote the submitted snapshot, never a lookup of today's clue/NPC or an earlier case.
    clue = clue_reference_payload(event.structured_payload).get("clue_reference")
    archived = archived_clue_reference_payload(event.structured_payload).get("archived_clue_reference")
    try:
        npc = npc_conversation_reference_payload(event.structured_payload).get("npc_conversation_reference")
    except ValidationError:
        npc = None
    npc_reference = None
    if npc is not None:
        projected = VisibleNpcConversation.model_validate(npc)
        npc_reference = RecordConversationReference(
            **_conversation(projected).model_dump(), source_session_id=projected.source_session_id,
            created_at=projected.created_at,
        )
    return RecordEntry(
        created_at=event.created_at, recorded_world_time=event.recorded_world_time,
        category=category, author=author, text=event.text,
        clue_reference=clue, archived_clue_reference=archived, npc_conversation_reference=npc_reference,
        reference_unavailable=any(
            key in event.structured_payload and value is None for key, value in (
                ("clue_reference", clue), ("archived_clue_reference", archived), ("npc_conversation_reference", npc),
            )
        ),
    )


def build_session_record(
    session: SessionState, *, actor_id: str | None = None, include_personal_epilogue: bool = False,
) -> SessionRecord:
    """Export explicit player-visible text, never a serialized session or Keeper view."""
    names = {p.actor_id: p.display_name for p in session.participants}
    if actor_id is not None and actor_id not in names:
        raise LookupError("找不到此调查员，未生成记录。")
    entries = [
        _entry(event, category, names.get(event.actor_id or "", "Keeper" if event.actor_id == session.keeper_id else "桌面记录"))
        for event in session.timeline
        if (category := session_history_category(event)) is not None
        and is_visible_to_viewer(
            visibility_scope=event.visibility_scope, visible_to=event.visible_to,
            viewer_id=actor_id, viewer_role=ViewerRole.INVESTIGATOR,
        )
    ]
    clues = [
        RecordClue(title=clue.title, text=clue.text)
        for clue in session.scenario.clues
        if clue.status not in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
        and is_clue_known_to_investigator(clue, actor_id=actor_id)
    ]
    # Even an all-party witnessed conversation is not automatically a public publication.
    conversations = [
        _conversation(record)
        for record in project_npc_conversations(session.npc_conversations, keeper=False, viewer_id=actor_id)
    ] if actor_id is not None else []
    resolution = session.scenario_resolution
    ending = RecordEnding(
        title=resolution.conclusion_title, epilogue=resolution.public_epilogue,
        follow_up=resolution.public_follow_up_hook,
        own_personal_epilogue=(resolution.personal_epilogues.get(actor_id)
                               if actor_id is not None and include_personal_epilogue else None),
    ) if resolution is not None else None
    return SessionRecord(
        session_id=session.session_id, scenario_title=session.scenario.title,
        state_version=session.state_version, saved_at=session.updated_at, status=session.status,
        audience="investigator" if actor_id is not None else "public", viewer_name=names.get(actor_id or ""),
        entries=entries, clues=clues, npc_conversations=conversations, ending=ending,
    )
