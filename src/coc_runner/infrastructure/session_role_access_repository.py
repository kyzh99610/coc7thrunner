from __future__ import annotations

import secrets

from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.infrastructure.models import SessionRecord, SessionRoleAccessRecord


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
