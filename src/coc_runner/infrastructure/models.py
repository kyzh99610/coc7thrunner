from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from coc_runner.infrastructure.database import Base
from coc_runner.infrastructure.packed_text import PackedText


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SessionRecord(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False)
    language_preference: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    session_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class LocalAIConfigurationRecord(Base):
    __tablename__ = "local_ai_configuration"

    setting_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    configuration_json: Mapped[str] = mapped_column(Text, nullable=False)


class ChatSettingRecord(Base):
    """Which chat service is used, and which group plays which campaign. Stays on this computer."""
    __tablename__ = "chat_settings"

    setting_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    body_json: Mapped[str] = mapped_column(Text, nullable=False)


class ScenarioWorkCopyRecord(Base):
    __tablename__ = "scenario_workcopies"

    draft_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class KeeperReviewWorkCopyRecord(Base):
    __tablename__ = 'keeper_review_workcopies'

    session_id: Mapped[str] = mapped_column(String(80), ForeignKey('sessions.session_id', ondelete='CASCADE'), primary_key=True)
    draft_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class InvestigatorActionWorkCopyRecord(Base):
    __tablename__ = "investigator_action_workcopies"

    session_id: Mapped[str] = mapped_column(String(80), ForeignKey("sessions.session_id", ondelete="CASCADE"), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    credential_fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)


class InvestigatorRollKeyRecord(Base):
    __tablename__ = "investigator_roll_keys"

    key_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    secret_hex: Mapped[str] = mapped_column(String(64), nullable=False)


class InvestigatorWorkCopyRecord(Base):
    __tablename__ = "investigator_workcopies"

    draft_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class SessionRoleAccessRecord(Base):
    __tablename__ = "session_role_access"

    session_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    secret_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class SessionRoleCredentialRecord(Base):
    __tablename__ = "session_role_credentials"

    session_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("session_role_access.session_id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(String(80), primary_key=True)
    secret_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now,
    )


class SessionSnapshotRecord(Base):
    __tablename__ = "session_snapshots"

    snapshot_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    session_json: Mapped[str] = mapped_column(PackedText, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class SessionCheckpointRecord(Base):
    __tablename__ = "session_checkpoints"

    checkpoint_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_session_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_session_version: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class KnowledgeSourceRecord(Base):
    __tablename__ = "knowledge_sources"

    source_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    source_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    source_format: Mapped[str] = mapped_column(String(40), nullable=False)
    ruleset: Mapped[str] = mapped_column(String(40), nullable=False)
    document_identity: Mapped[str] = mapped_column(String(200), nullable=False)
    source_title_zh: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class RuleChunkRecord(Base):
    __tablename__ = "rule_chunks"

    chunk_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    topic_key: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    overrides_topic: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    visibility: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    is_authoritative: Mapped[bool] = mapped_column(Boolean, nullable=False)
    chunk_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class SessionPictureRecord(Base):
    """One picture, kept once under its own fingerprint however many campaigns or saves mention it."""
    __tablename__ = "session_pictures"

    picture_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    media_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class DndTableRecord(Base):
    __tablename__ = "dnd_tables"

    table_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    roles_json: Mapped[str] = mapped_column(Text, nullable=False)  # hero ids that own a join code
    table_json: Mapped[str] = mapped_column(PackedText, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class DndTableStepRecord(Base):
    """The table as it was after each step, so that any of them can be taken back."""
    __tablename__ = "dnd_table_steps"

    table_id: Mapped[str] = mapped_column(String(80), ForeignKey("dnd_tables.table_id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    table_json: Mapped[str] = mapped_column(PackedText, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
