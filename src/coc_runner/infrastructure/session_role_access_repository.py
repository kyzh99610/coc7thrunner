from __future__ import annotations

import secrets

from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.infrastructure.models import (
    SessionRecord, SessionRoleAccessRecord, SessionRoleCredentialRecord,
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
            return list(
                db.scalars(
                    select(SessionRoleAccessRecord.session_id).join(
                        SessionRecord,
                        SessionRecord.session_id == SessionRoleAccessRecord.session_id,
                    )
                )
            )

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
