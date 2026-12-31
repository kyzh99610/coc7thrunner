from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.expression import SQLColumnExpression

from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from coc_runner.infrastructure.packed_text import plain


@dataclass(frozen=True)
class FollowUpEvidence:
    linked_ids: frozenset[str]
    readable_ids: frozenset[str]
    unresolved: bool


def _sqlite_header(
    payload: SQLColumnExpression[str], session_id: SQLColumnExpression[str], version: SQLColumnExpression[int],
) -> tuple[ColumnElement[str | None], ColumnElement[bool]]:
    safe_payload = case((func.json_valid(payload) == 1, payload), else_=literal('{}'))
    kind = func.json_type(safe_payload, '$.continuity')
    previous = func.json_extract(safe_payload, '$.continuity.previous_session_id')
    readable = case((and_(
        func.json_extract(safe_payload, '$.session_id') == session_id,
        func.json_extract(safe_payload, '$.state_version') == version,
        or_(
            and_(or_(kind.is_(None), kind == 'null'), ~session_id.startswith('session-followup-')),
            and_(kind == 'object', func.json_type(safe_payload, '$.continuity.previous_session_id') == 'text',
                 func.length(previous) > 0),
        ),
    ), True), else_=False)
    return case((readable, previous), else_=None), readable


def _decoded_header(payload: str | None, session_id: str, version: int) -> tuple[str | None, bool]:
    try:
        obj = json.loads(payload) if payload is not None else None
    except ValueError:
        return None, False
    if not isinstance(obj, dict) or obj.get('session_id') != session_id or obj.get('state_version') != version:
        return None, False
    continuity = obj.get('continuity')
    if continuity is None:
        return None, not session_id.startswith('session-followup-')
    previous = continuity.get('previous_session_id') if isinstance(continuity, dict) else None
    return (previous, True) if isinstance(previous, str) and previous else (None, False)


def follow_up_evidence(db: Session, source_id: str) -> FollowUpEvidence:
    opening = aliased(SessionSnapshotRecord)
    initial = and_(opening.session_id == SessionRecord.session_id, opening.version == 1)
    if db.get_bind().dialect.name == 'sqlite':
        previous, valid = _sqlite_header(SessionRecord.session_json, SessionRecord.session_id,
                                         SessionRecord.current_version)
        original, original_valid = _sqlite_header(plain(opening.session_json), SessionRecord.session_id, opening.version)
        rows = db.execute(select(SessionRecord.session_id, previous, valid, original, original_valid)
                          .outerjoin(opening, initial)
                          .where(or_(previous == source_id, original == source_id, ~valid)))
    else:
        # Other backends do not share SQLite's JSON functions.
        records = db.execute(select(SessionRecord.session_id, SessionRecord.current_version,
                                    SessionRecord.session_json, opening.session_json).outerjoin(opening, initial))
        rows = ((session_id, *_decoded_header(latest, session_id, version),
                 *_decoded_header(first, session_id, 1)) for session_id, version, latest, first in records)

    linked: set[str] = set()
    readable: set[str] = set()
    unverified: set[str] = set()
    unresolved = False
    for session_id, previous_id, valid, original_id, original_valid in rows:
        # The opening snapshot can establish the relationship, but must never
        # stand in for the current playable state or grant access to it.
        if previous_id == source_id or original_id == source_id:
            linked.add(session_id)
            if valid and previous_id == source_id and (not original_valid or original_id == previous_id):
                readable.add(session_id)
            else:
                unverified.add(session_id)
        if not valid and not original_valid:
            unresolved = True
    return FollowUpEvidence(frozenset(linked), frozenset(readable - unverified), unresolved)
