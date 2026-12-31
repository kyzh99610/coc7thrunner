from __future__ import annotations

import json
import secrets
from itertools import groupby

from sqlalchemy.exc import IntegrityError
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import InstrumentedAttribute, Session, sessionmaker
from sqlalchemy.sql.selectable import ScalarSelect

from coc_runner.application.session_role_access import ReentryCredential
from coc_runner.infrastructure.models import (
    DndTableRecord, SessionRecord, SessionRoleAccessRecord, SessionRoleCredentialRecord,
)


class SqlAlchemySessionRoleAccessRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def reserve(self, session_id: str) -> bool:
        try:
            with self._session_factory.begin() as db:
                if db.get(SessionRoleAccessRecord, session_id) is not None:
                    return False
                db.add(
                    SessionRoleAccessRecord(
                        session_id=session_id,
                        secret_hex=secrets.token_hex(32),
                    )
                )
                db.flush()
        except IntegrityError:
            if self.secret_for(session_id) is not None:
                return False
            raise
        return True

    def secret_for(self, session_id: str) -> bytes | None:
        with self._session_factory() as db:
            record = db.get(SessionRoleAccessRecord, session_id)
            return bytes.fromhex(record.secret_hex) if record is not None else None

    def protected_session_ids(self) -> list[str]:
        with self._session_factory() as db:
            return [
                session_id
                for saved in (SessionRecord, DndTableRecord)
                for session_id in db.scalars(select(SessionRoleAccessRecord.session_id).join(
                    saved, _id_of(saved) == SessionRoleAccessRecord.session_id))
            ]

    def list_reentry_credentials(self) -> list[ReentryCredential]:
        with self._session_factory() as db:
            sqlite = db.get_bind().dialect.name == "sqlite"
            roles = _sqlite_reentry_roles() if sqlite else SessionRecord.session_json
            return [
                *_credentials(db, SessionRecord, roles, projected=sqlite),
                *_credentials(db, DndTableRecord, DndTableRecord.roles_json, projected=True),
            ]

    def credential_secret_for(self, session_id: str, role: str) -> bytes | None:
        with self._session_factory() as db:
            value = db.execute(
                select(SessionRoleAccessRecord.secret_hex, SessionRoleCredentialRecord.secret_hex)
                .outerjoin(SessionRoleCredentialRecord, (
                    (SessionRoleCredentialRecord.session_id == SessionRoleAccessRecord.session_id)
                    & (SessionRoleCredentialRecord.role == role)
                ))
                .where(SessionRoleAccessRecord.session_id == session_id)
            ).first()
            return bytes.fromhex(value[1] or value[0]) if value is not None else None

    def replace_credential_secret(
        self, session_id: str, role: str, expected: bytes, replacement: bytes,
    ) -> bool:
        try:
            with self._session_factory.begin() as db:
                # A conditional write prevents a second stale tab from rotating again.
                result = db.execute(
                    update(SessionRoleCredentialRecord)
                    .where(
                        SessionRoleCredentialRecord.session_id == session_id,
                        SessionRoleCredentialRecord.role == role,
                        SessionRoleCredentialRecord.secret_hex == expected.hex(),
                    )
                    .values(secret_hex=replacement.hex())
                )
                if result.rowcount == 1:
                    return True
                if db.get(SessionRoleCredentialRecord, (session_id, role)) is not None:
                    return False
                parent = db.get(SessionRoleAccessRecord, session_id)
                if parent is None or parent.secret_hex != expected.hex():
                    return False
                db.add(SessionRoleCredentialRecord(
                    session_id=session_id, role=role, secret_hex=replacement.hex(),
                ))
                db.flush()
                return True
        except IntegrityError:
            return False


def _id_of(saved: type[SessionRecord] | type[DndTableRecord]) -> InstrumentedAttribute[str]:
    return SessionRecord.session_id if saved is SessionRecord else DndTableRecord.table_id


def _credentials(
    db: Session, saved: type[SessionRecord] | type[DndTableRecord], roles: ScalarSelect[str] | InstrumentedAttribute[str], *, projected: bool,
) -> list[ReentryCredential]:
    rows = db.execute(
        select(
            SessionRoleAccessRecord.session_id, SessionRoleAccessRecord.secret_hex,
            roles, SessionRoleCredentialRecord.role, SessionRoleCredentialRecord.secret_hex,
        )
        .join(saved, _id_of(saved) == SessionRoleAccessRecord.session_id)
        .outerjoin(SessionRoleCredentialRecord, SessionRoleCredentialRecord.session_id == SessionRoleAccessRecord.session_id)
        .order_by(SessionRoleAccessRecord.session_id)
    ).yield_per(32)
    credentials: list[ReentryCredential] = []
    for session_id, group in groupby(rows, key=lambda row: row[0]):
        _, initial, roles_json, first_role, first_secret = next(group)
        overrides = {first_role: first_secret} if first_role is not None else {}
        overrides.update((role, secret) for _, _, _, role, secret in group if role is not None)
        for role in _reentry_roles(roles_json, projected=projected):
            secret_hex = overrides.get(role, initial)
            try:
                secret = bytes.fromhex(secret_hex)
            except (TypeError, ValueError):
                continue
            if len(secret) == 32:
                credentials.append(ReentryCredential(session_id, role, secret))
    return credentials


def _sqlite_reentry_roles() -> ScalarSelect[str]:
    # Invalid saves still have a Keeper credential for the read-only recovery page.
    payload = case((func.json_valid(SessionRecord.session_json) == 1, SessionRecord.session_json), else_="{}")
    entries = func.json_each(payload, "$.participants").table_valued("value", "type")
    actor = case((entries.c.type == "object", entries.c.value), else_="{}")
    return (
        select(func.json_group_array(func.json_extract(actor, "$.actor_id")))
        .select_from(entries)
        .where(func.json_extract(actor, "$.kind") == "human", func.json_type(actor, "$.actor_id") == "text")
        .correlate(SessionRecord)
        .scalar_subquery()
    )


def _reentry_roles(value: str | None, *, projected: bool) -> tuple[str, ...]:
    if value is None:
        return ("keeper",)
    try:
        decoded = json.loads(value)
    except (ValueError, RecursionError):
        return ("keeper",)
    if projected:
        ids = decoded if isinstance(decoded, list) else []
    else:
        participants = decoded.get("participants") if isinstance(decoded, dict) else None
        ids = [
            item.get("actor_id") for item in participants
            if isinstance(item, dict) and item.get("kind") == "human"
        ] if isinstance(participants, list) else []
    roles = dict.fromkeys(("keeper", *(role for role in ids if isinstance(role, str) and role)))
    return tuple(roles)
