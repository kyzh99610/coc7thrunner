from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.models import EventType, ParticipantKind, SessionParticipant, SessionState, SessionStatus
from knowledge.schemas import KnowledgeSourceFormat, KnowledgeSourceKind, KnowledgeSourceState


class SetupSeatCardRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    actor_id: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1, max_length=160)
    source_fingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    expected_state_version: int = Field(ge=1)
    assignment_confirmed: bool = Field(default=False, strict=True)


def is_reviewed_investigator_card(source: KnowledgeSourceState) -> bool:
    metadata = source.source_metadata
    extraction = source.character_sheet_extraction
    if not (
        source.source_kind == KnowledgeSourceKind.CHARACTER_SHEET
        and metadata.get('card_category') != 'owned_npc'
        and extraction is not None
        and source.character_sheet_review is not None
        and not source.character_sheet_review.manual_review_required
    ):
        return False
    if source.source_format == KnowledgeSourceFormat.JSON:
        fingerprint = metadata.get('creation_fingerprint')
        return (metadata.get('creation_status') == 'keeper_confirmed'
                and metadata.get('creation_origin') == 'manual_web_builder'
                and bool(fingerprint) and fingerprint == extraction.source_metadata.get('creation_fingerprint'))
    return (source.source_format == KnowledgeSourceFormat.XLSX and metadata.get('creation_status') == 'keeper_reviewed'
            and bool(source.character_sheet_revisions) and source.character_sheet_revisions[-1].approved_extraction == extraction)


def setup_card_fingerprint(source: KnowledgeSourceState) -> str:
    payload = json.dumps(source.model_dump(mode='json'), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def seat_card_blockers(session: SessionState) -> dict[str, str]:
    """For every investigator, why the card can no longer be swapped; empty when it still can."""
    table = ""
    if session.status != SessionStatus.PLANNED:
        table = "已经开场了"
    elif session.continuity is not None:
        table = "接着上一场的团不能换卡"
    elif (
        session.authoritative_actions or session.draft_actions or session.reviewed_actions
        or session.rollback_invalidation_history or len(session.timeline) != 1
        or session.timeline[0].event_type != EventType.SESSION_STARTED
        or session.investigator_notebooks or session.investigator_track_values or session.shared_track_values
    ):
        table = "这局已经有行动或记录了"
    found: dict[str, str] = {}
    for seat in session.participants:
        if seat.kind != ParticipantKind.HUMAN:
            continue
        current = session.character_states.get(seat.actor_id)
        if table:
            found[seat.actor_id] = table
        elif current is None:
            found[seat.actor_id] = "人物状态读不出来"
        elif seat.imported_character_source_id is not None or current.import_source_id is not None:
            found[seat.actor_id] = "已经用上做好的卡了"
        elif seat.starting_inventory and not seat.provisional_setup_card or seat.character.weapons or seat.character.melee_weapons:
            found[seat.actor_id] = "开团时已经配了物品或武器"
        elif not seat.provisional_setup_card or seat.suggestion_hooks or any(seat.secrets.model_dump().values()):
            found[seat.actor_id] = "这张卡是专门写的"
        else:
            found[seat.actor_id] = ""
    return found


def untouched_setup_seats(session: SessionState) -> tuple[SessionParticipant, ...]:
    blockers = seat_card_blockers(session)
    return tuple(seat for seat in session.participants if blockers.get(seat.actor_id, "-") == "")
