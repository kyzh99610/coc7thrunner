from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import ColumnElement, and_, case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from coc_runner.domain.errors import ConflictError, StoredSessionUnreadable
from coc_runner.domain.personal_memory import reset_stale_offers
from coc_runner.domain.npc_midway import reset_stale_replies
from coc_runner.domain.npc_letter import reset_stale_letters
from coc_runner.domain.models import (
    ActorType,
    AuditActionType,
    AuditLogEntry,
    EventType,
    SessionCheckpoint,
    SessionCheckpointSummary,
    SessionEvent,
    SessionState,
    VisibilityScope,
)
from coc_runner.domain.rollback import (
    append_rollback_invalidation_record,
    build_rollback_invalidation_audit_details,
    build_rollback_invalidation_record,
)
from coc_runner.domain.session_autosave import AutosaveSummary, StoredAutosave
from coc_runner.infrastructure.models import (
    InvestigatorActionWorkCopyRecord,
    KeeperReviewWorkCopyRecord,
    SessionCheckpointRecord,
    SessionPictureRecord,
    SessionRecord,
    SessionRoleAccessRecord,
    SessionRoleCredentialRecord,
    SessionSnapshotRecord,
)
from coc_runner.infrastructure.packed_text import plain
from coc_runner.infrastructure.session_lineage import follow_up_evidence
from coc_runner.infrastructure.stored_session_payload import read_stored_session

_LOG = logging.getLogger(__name__)
UNSTORABLE = "这一步没有保存：存进去以后会读不出来。桌面还是刚才的样子，换个写法再试一次。"


_SAVED_TEXT = (SessionRecord.session_json, plain(SessionSnapshotRecord.session_json), SessionCheckpointRecord.snapshot_json)
_PICTURE = re.compile(r'"picture_id": ?"([0-9a-f]{64})"')


class SessionRepository(Protocol):
    def create(self, session: SessionState, *, reason: str) -> None:
        ...

    def list_session_ids(self) -> list[str]:
        ...

    def list_follow_up_sessions(
        self, source_session_id: str, *, require_readable: bool = False,
    ) -> list[SessionState]:
        ...

    def has_follow_up_session(self, source_session_id: str) -> bool:
        ...

    def get(self, session_id: str) -> SessionState | None:
        ...

    def current_version(self, session_id: str) -> int | None:
        ...

    def list_autosaves(
        self, session_id: str, *, before: str | None = None, limit: int = 21,
    ) -> list[AutosaveSummary]:
        ...

    def get_autosave(self, session_id: str, snapshot_id: str) -> StoredAutosave | None:
        ...

    def save(
        self, session: SessionState, *, reason: str, expected_version: int,
    ) -> None:
        ...

    def rollback(self, session_id: str, *, target_version: int, event_text: str) -> SessionState:
        ...

    def create_checkpoint(self, checkpoint: SessionCheckpoint) -> None:
        ...

    def list_checkpoints(self, source_session_id: str) -> list[SessionCheckpointSummary]:
        ...

    def has_checkpoints_for_session(self, source_session_id: str) -> bool:
        ...

    def get_checkpoint(self, source_session_id: str, checkpoint_id: str) -> SessionCheckpoint | None:
        ...

    def save_checkpoint_metadata(self, checkpoint: SessionCheckpoint) -> None:
        ...

    def delete_checkpoint(self, source_session_id: str, checkpoint_id: str) -> None:
        ...

    def delete(self, session_id: str) -> None:
        ...

    def save_picture(self, picture_id: str, media_type: str, content: bytes) -> None:
        ...

    def load_picture(self, picture_id: str) -> tuple[str, bytes] | None:
        ...


class SqlAlchemySessionRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def create(self, session: SessionState, *, reason: str) -> None:
        try:
            with self.session_factory.begin() as db:
                if reason == "keeper_follow_up_session_started":
                    self._require_unchanged_follow_up_source(db, session)
                serialized = self._serialize_session(session)
                now = datetime.now(timezone.utc)
                db.add(
                    SessionRecord(
                        session_id=session.session_id,
                        current_version=session.state_version,
                        language_preference=session.language_preference.value,
                        status=session.status.value,
                        session_json=serialized,
                        created_at=now,
                        updated_at=now,
                    )
                )
                db.add(
                    self._build_snapshot_record(
                        session,
                        reason=reason,
                        serialized=serialized,
                    )
                )
        except IntegrityError as exc:
            raise ConflictError("session_create_conflict") from exc
        except OperationalError as exc:
            self._raise_if_sqlite_busy(exc)
            raise

    @staticmethod
    def _require_unchanged_follow_up_source(db: Session, session: SessionState) -> None:
        continuity = session.continuity
        if continuity is None:
            raise ValueError("连续团创建缺少来源记录。")
        if db.get_bind().dialect.name == "sqlite":
            # Lock before reading; SQLite ignores SELECT FOR UPDATE.
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        parent = db.execute(
            select(SessionRecord)
            .where(SessionRecord.session_id == continuity.previous_session_id)
            .with_for_update()
        ).scalar_one_or_none()
        if (parent is None or parent.current_version != continuity.previous_session_version
                or parent.status != "completed"):
            raise ConflictError("上一场的记录变了，没有创建下一场。请刷新再试。")
        evidence = follow_up_evidence(db, continuity.previous_session_id)
        if evidence.linked_ids:
            raise ConflictError("follow_up_session_already_exists")
        if evidence.unresolved:
            raise ConflictError("follow_up_lineage_unavailable")

    def get(self, session_id: str) -> SessionState | None:
        with self.session_factory() as db:
            record = db.get(SessionRecord, session_id)
            if record is None:
                return None
            return self._read_current(record)

    def current_version(self, session_id: str) -> int | None:
        """The stored version alone, cheap enough to ask several times a second."""
        with self.session_factory() as db:
            return db.scalar(select(SessionRecord.current_version).where(SessionRecord.session_id == session_id))

    @staticmethod
    def _read_current(record: SessionRecord) -> SessionState:
        return read_stored_session(record.session_json, session_id=record.session_id,
                                   state_version=record.current_version,
                                   header=(record.status, record.language_preference))

    def list_session_ids(self) -> list[str]:
        with self.session_factory() as db:
            return list(db.execute(select(SessionRecord.session_id).order_by(
                SessionRecord.updated_at.desc(), SessionRecord.session_id.desc(),
            )).scalars())

    def list_autosaves(
        self, session_id: str, *, before: str | None = None, limit: int = 21,
    ) -> list[AutosaveSummary]:
        if not 1 <= limit <= 50:
            raise ValueError("自动存档每页数量要在 1 到 50 之间。")
        with self.session_factory() as db:
            saved = plain(SessionSnapshotRecord.session_json)

            def newest_event(field: str) -> ColumnElement[str]:
                # A damaged save still gets a row; it only has nothing to say about itself.
                found = func.json_extract(saved, f"$.timeline[#-1].{field}")
                return func.coalesce(case((func.json_valid(saved) == 1, found)), "")

            statement = select(
                SessionSnapshotRecord.snapshot_id, SessionSnapshotRecord.session_id,
                SessionSnapshotRecord.version, SessionSnapshotRecord.reason,
                SessionSnapshotRecord.created_at,
                newest_event("text").label("last_event"), newest_event("event_id").label("last_event_id"),
            ).where(SessionSnapshotRecord.session_id == session_id)
            if before is not None:
                cursor = db.execute(select(
                    SessionSnapshotRecord.version, SessionSnapshotRecord.snapshot_id,
                ).where(
                    SessionSnapshotRecord.snapshot_id == before,
                    SessionSnapshotRecord.session_id == session_id,
                )).one_or_none()
                if cursor is None:
                    raise ValueError("自动存档翻页位置无效，请从最新记录重新查看。")
                statement = statement.where(or_(
                    SessionSnapshotRecord.version < cursor.version,
                    and_(SessionSnapshotRecord.version == cursor.version,
                         SessionSnapshotRecord.snapshot_id < cursor.snapshot_id),
                ))
            rows = db.execute(statement.order_by(
                SessionSnapshotRecord.version.desc(), SessionSnapshotRecord.snapshot_id.desc(),
            ).limit(limit)).mappings()
            return [AutosaveSummary.model_validate(dict(row)) for row in rows]

    def get_autosave(self, session_id: str, snapshot_id: str) -> StoredAutosave | None:
        with self.session_factory() as db:
            record = db.execute(select(SessionSnapshotRecord).where(
                SessionSnapshotRecord.session_id == session_id,
                SessionSnapshotRecord.snapshot_id == snapshot_id,
            )).scalar_one_or_none()
            if record is None:
                return None
            return StoredAutosave(
                snapshot_id=record.snapshot_id, session_id=record.session_id,
                version=record.version, reason=record.reason, created_at=record.created_at,
                snapshot_payload=json.loads(record.session_json),
            )

    def list_follow_up_sessions(
        self, source_session_id: str, *, require_readable: bool = False,
    ) -> list[SessionState]:
        with self.session_factory() as db:
            evidence = follow_up_evidence(db, source_session_id)
            if require_readable and (evidence.unresolved or evidence.linked_ids != evidence.readable_ids):
                raise ConflictError("follow_up_lineage_unavailable")
            if not evidence.readable_ids:
                return []
            statement = select(SessionRecord).where(
                SessionRecord.session_id.in_(evidence.readable_ids),
            ).order_by(
                SessionRecord.updated_at.desc(), SessionRecord.session_id.desc(),
            )
            sessions: list[SessionState] = []
            for record in db.execute(statement).scalars():
                try:
                    child = self._read_current(record)
                except StoredSessionUnreadable:
                    continue
                if child.continuity is not None and child.continuity.previous_session_id == source_session_id:
                    sessions.append(child)
            if require_readable and len(sessions) != len(evidence.readable_ids):
                raise ConflictError("follow_up_lineage_unavailable")
            return sessions

    def has_follow_up_session(self, source_session_id: str) -> bool:
        with self.session_factory() as db:
            return bool(follow_up_evidence(db, source_session_id).linked_ids)

    @staticmethod
    def _require_no_follow_up(db: Session, session_id: str) -> None:
        evidence = follow_up_evidence(db, session_id)
        if evidence.linked_ids:
            raise ConflictError("follow_up_source_read_only")
        if evidence.unresolved:
            raise ConflictError("follow_up_lineage_unavailable")

    def save(
        self, session: SessionState, *, reason: str, expected_version: int,
    ) -> None:
        if session.state_version != expected_version + 1:
            raise ValueError(
                "session state_version must advance exactly once before repository save"
            )
        try:
            with self.session_factory.begin() as db:
                serialized = self._serialize_session(session)
                now = datetime.now(timezone.utc)
                statement = (
                    update(SessionRecord)
                    .where(
                        SessionRecord.session_id == session.session_id,
                        SessionRecord.current_version == expected_version,
                    )
                    .values(
                        current_version=session.state_version,
                        language_preference=session.language_preference.value,
                        status=session.status.value,
                        session_json=serialized,
                        updated_at=now,
                    )
                )
                result = db.execute(statement)
                if result.rowcount != 1:
                    current_version = db.execute(
                        select(SessionRecord.current_version).where(
                            SessionRecord.session_id == session.session_id
                        )
                    ).scalar_one_or_none()
                    if current_version is None:
                        raise LookupError(f"session {session.session_id} was not found")
                    raise ConflictError(
                        f"expected session version {expected_version}, found {current_version}"
                    )
                # The UPDATE holds the same parent lock used by follow-up creation.
                # Reject before commit so a concurrent continuation cannot fork the sheet.
                self._require_no_follow_up(db, session.session_id)
                db.add(
                    self._build_snapshot_record(
                        session,
                        reason=reason,
                        serialized=serialized,
                    )
                )
        except OperationalError as exc:
            self._raise_if_sqlite_busy(exc)
            raise

    def rollback(self, session_id: str, *, target_version: int, event_text: str) -> SessionState:
        with self.session_factory.begin() as db:
            try:
                if db.get_bind().dialect.name == "sqlite":
                    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                record = db.execute(
                    select(SessionRecord)
                    .where(SessionRecord.session_id == session_id)
                    .with_for_update()
                ).scalar_one_or_none()
            except OperationalError as exc:
                self._raise_if_sqlite_busy(exc)
                raise
            if record is None:
                raise LookupError(f"session {session_id} was not found")
            self._require_no_follow_up(db, session_id)
            current_session = self._read_current(record)

            snapshot_statement = (
                select(SessionSnapshotRecord)
                .where(
                    SessionSnapshotRecord.session_id == session_id,
                    SessionSnapshotRecord.version == target_version,
                )
                .limit(1)
            )
            snapshot_record = db.execute(snapshot_statement).scalar_one_or_none()
            if snapshot_record is None:
                raise ValueError(
                    f"session {session_id} does not have snapshot version {target_version}"
                )

            restored = read_stored_session(snapshot_record.session_json, session_id=session_id,
                                           state_version=target_version)
            reset_stale_offers(current_session, restored)
            reset_stale_replies(current_session, restored)
            reset_stale_letters(current_session, restored)
            restored.audit_log = list(current_session.audit_log)
            new_version = record.current_version + 1
            now = datetime.now(timezone.utc)
            invalidation_record = build_rollback_invalidation_record(
                current_session=current_session,
                restored_session=restored,
                rollback_version=new_version,
                rolled_back_from_version=record.current_version,
                rolled_back_to_version=target_version,
                created_at=now,
            )
            restored.rollback_invalidation_history = (
                append_rollback_invalidation_record(
                    current_session.rollback_invalidation_history,
                    invalidation_record,
                )
            )
            invalidated_details = build_rollback_invalidation_audit_details(
                invalidation_record
            )
            restored.timeline.append(
                SessionEvent(
                    event_type=EventType.ROLLBACK,
                    actor_type=ActorType.SYSTEM,
                    visibility_scope=VisibilityScope.PUBLIC,
                    text=event_text,
                    structured_payload={
                        "rolled_back_from_version": record.current_version,
                        "rolled_back_to_version": target_version,
                    },
                    created_at=now,
                    language_preference=restored.language_preference,
                )
            )
            restored.state_version = new_version
            restored.updated_at = now
            restored.audit_log.append(
                AuditLogEntry(
                    action=AuditActionType.ROLLBACK,
                    session_version=new_version,
                    details={
                        "rolled_back_from_version": record.current_version,
                        "rolled_back_to_version": target_version,
                        **invalidated_details,
                    },
                    created_at=now,
                )
            )

            serialized = self._serialize_session(restored)
            record.current_version = restored.state_version
            record.language_preference = restored.language_preference.value
            record.status = restored.status.value
            record.session_json = serialized
            record.updated_at = now
            db.add(
                self._build_snapshot_record(
                    restored,
                    reason=f"rollback_to_{target_version}",
                    serialized=serialized,
                )
            )
            return restored

    def create_checkpoint(self, checkpoint: SessionCheckpoint) -> None:
        with self.session_factory.begin() as db:
            existing = db.get(SessionCheckpointRecord, checkpoint.checkpoint_id)
            if existing is not None:
                raise ValueError(f"checkpoint {checkpoint.checkpoint_id} already exists")
            db.add(
                SessionCheckpointRecord(
                    checkpoint_id=checkpoint.checkpoint_id,
                    source_session_id=checkpoint.source_session_id,
                    source_session_version=checkpoint.source_session_version,
                    label=checkpoint.label,
                    note=checkpoint.note,
                    created_by=checkpoint.created_by,
                    snapshot_json=json.dumps(
                        checkpoint.snapshot_payload,
                        ensure_ascii=False,
                    ),
                    created_at=checkpoint.created_at,
                )
            )

    def list_checkpoints(self, source_session_id: str) -> list[SessionCheckpointSummary]:
        with self.session_factory() as db:
            statement = (
                select(SessionCheckpointRecord)
                .where(SessionCheckpointRecord.source_session_id == source_session_id)
                .order_by(
                    SessionCheckpointRecord.created_at.desc(),
                    SessionCheckpointRecord.checkpoint_id.desc(),
                )
            )
            records = db.execute(statement).scalars().all()
            return [self._build_checkpoint_summary(record) for record in records]

    def has_checkpoints_for_session(self, source_session_id: str) -> bool:
        with self.session_factory() as db:
            statement = (
                select(SessionCheckpointRecord.checkpoint_id)
                .where(SessionCheckpointRecord.source_session_id == source_session_id)
                .limit(1)
            )
            return db.execute(statement).scalar_one_or_none() is not None

    def get_checkpoint(self, source_session_id: str, checkpoint_id: str) -> SessionCheckpoint | None:
        with self.session_factory() as db:
            statement = (
                select(SessionCheckpointRecord)
                .where(
                    SessionCheckpointRecord.source_session_id == source_session_id,
                    SessionCheckpointRecord.checkpoint_id == checkpoint_id,
                )
                .limit(1)
            )
            record = db.execute(statement).scalar_one_or_none()
            if record is None:
                return None
            return SessionCheckpoint(
                checkpoint_id=record.checkpoint_id,
                source_session_id=record.source_session_id,
                source_session_version=record.source_session_version,
                label=record.label,
                note=record.note,
                created_by=record.created_by,
                created_at=record.created_at,
                snapshot_payload=json.loads(record.snapshot_json),
            )

    def save_checkpoint_metadata(self, checkpoint: SessionCheckpoint) -> None:
        with self.session_factory.begin() as db:
            statement = (
                select(SessionCheckpointRecord)
                .where(
                    SessionCheckpointRecord.source_session_id == checkpoint.source_session_id,
                    SessionCheckpointRecord.checkpoint_id == checkpoint.checkpoint_id,
                )
                .limit(1)
            )
            record = db.execute(statement).scalar_one_or_none()
            if record is None:
                raise LookupError(f"checkpoint {checkpoint.checkpoint_id} was not found")
            record.label = checkpoint.label
            record.note = checkpoint.note

    def delete_checkpoint(self, source_session_id: str, checkpoint_id: str) -> None:
        with self.session_factory.begin() as db:
            statement = (
                select(SessionCheckpointRecord)
                .where(
                    SessionCheckpointRecord.source_session_id == source_session_id,
                    SessionCheckpointRecord.checkpoint_id == checkpoint_id,
                )
                .limit(1)
            )
            record = db.execute(statement).scalar_one_or_none()
            if record is None:
                raise LookupError(f"checkpoint {checkpoint_id} was not found")
            db.delete(record)

    def delete(self, session_id: str) -> None:
        """Remove one campaign with its saves, drafts and join codes. A later part must go first."""
        try:
            with self.session_factory.begin() as db:
                if db.get_bind().dialect.name == "sqlite":
                    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                if db.get(SessionRecord, session_id) is None:
                    raise LookupError(f"session {session_id} was not found")
                if follow_up_evidence(db, session_id).linked_ids:
                    raise ConflictError("session_delete_has_follow_up")
                pictures = self._pictures_mentioned(db, session_id)
                for owner in (
                    InvestigatorActionWorkCopyRecord.session_id, KeeperReviewWorkCopyRecord.session_id,
                    SessionCheckpointRecord.source_session_id, SessionSnapshotRecord.session_id,
                    SessionRoleCredentialRecord.session_id, SessionRoleAccessRecord.session_id,
                    SessionRecord.session_id,
                ):
                    db.execute(delete(owner.class_).where(owner == session_id))
                for picture_id in pictures:
                    if not any(db.scalar(select(saved).where(saved.contains(picture_id)).limit(1)) for saved in _SAVED_TEXT):
                        db.execute(delete(SessionPictureRecord).where(SessionPictureRecord.picture_id == picture_id))
        except OperationalError as exc:
            self._raise_if_sqlite_busy(exc)
            raise

    @staticmethod
    def _pictures_mentioned(db: Session, session_id: str) -> set[str]:
        found: set[str] = set()
        for saved, owner in zip(_SAVED_TEXT, (
                SessionRecord.session_id, SessionSnapshotRecord.session_id, SessionCheckpointRecord.source_session_id), strict=True):
            for text in db.scalars(select(saved).where(owner == session_id, saved.contains('"picture_id"'))):
                found.update(_PICTURE.findall(text))
        return found

    def save_picture(self, picture_id: str, media_type: str, content: bytes) -> None:
        with self.session_factory.begin() as db:
            if db.get(SessionPictureRecord, picture_id) is None:
                db.add(SessionPictureRecord(picture_id=picture_id, media_type=media_type, content=content))

    def load_picture(self, picture_id: str) -> tuple[str, bytes] | None:
        with self.session_factory() as db:
            record = db.get(SessionPictureRecord, picture_id)
            return (record.media_type, record.content) if record is not None else None

    @staticmethod
    def _serialize_session(session: SessionState) -> str:
        """The text to store, read back first: a save that nobody can open must never replace one that opens."""
        serialized = json.dumps(session.model_dump(mode="json"), ensure_ascii=False)
        try:
            SessionState.model_validate_json(serialized)
        except ValidationError as exc:
            _LOG.error("refused to store %s version %s: %s", session.session_id, session.state_version,
                       [error["msg"] for error in exc.errors(include_input=False, include_url=False)][:5])
            raise ConflictError(UNSTORABLE) from None
        return serialized

    @staticmethod
    def _raise_if_sqlite_busy(exc: OperationalError) -> None:
        message = str(exc.orig if exc.orig is not None else exc).lower()
        if "database is locked" in message or "database table is locked" in message:
            raise ConflictError("database_temporarily_busy") from exc

    @staticmethod
    def _build_snapshot_record(
        session: SessionState,
        *,
        reason: str,
        serialized: str,
    ) -> SessionSnapshotRecord:
        return SessionSnapshotRecord(
            snapshot_id=f"snapshot-{uuid4().hex}",
            session_id=session.session_id,
            version=session.state_version,
            reason=reason,
            session_json=serialized,
            created_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _build_checkpoint_summary(record: SessionCheckpointRecord) -> SessionCheckpointSummary:
        return SessionCheckpointSummary(
            checkpoint_id=record.checkpoint_id,
            source_session_id=record.source_session_id,
            source_session_version=record.source_session_version,
            label=record.label,
            note=record.note,
            created_by=record.created_by,
            created_at=record.created_at,
        )
