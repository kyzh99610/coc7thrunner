from __future__ import annotations

from sqlalchemy import exists, literal, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_action_workcopy import InvestigatorActionWorkCopy, InvestigatorActionWorkCopyOwner
from coc_runner.domain.models import SessionStatus
from coc_runner.infrastructure.models import InvestigatorActionWorkCopyRecord, SessionRecord


class SqlAlchemyInvestigatorActionWorkCopyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get(self, owner: InvestigatorActionWorkCopyOwner) -> InvestigatorActionWorkCopy:
        with self._session_factory() as db:
            row = db.get(InvestigatorActionWorkCopyRecord, (owner.session_id, owner.actor_id, owner.credential_fingerprint))
            return InvestigatorActionWorkCopy(row.revision, row.text) if row else InvestigatorActionWorkCopy()

    def save(
        self, owner: InvestigatorActionWorkCopyOwner, *, expected_revision: int, text: str | None,
    ) -> InvestigatorActionWorkCopy:
        current = exists().where(SessionRecord.session_id == owner.session_id)
        if text is not None:
            current = current.where(SessionRecord.status.in_((SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value)))
        if expected_revision == 0:
            statement = insert(InvestigatorActionWorkCopyRecord).from_select(
                ["session_id", "actor_id", "credential_fingerprint", "revision", "text"],
                select(literal(owner.session_id), literal(owner.actor_id), literal(owner.credential_fingerprint),
                       literal(1), literal(text)).where(current),
            ).on_conflict_do_nothing(index_elements=["session_id", "actor_id", "credential_fingerprint"])
        else:
            # Keep an empty revision after clearing to reject submissions from old tabs.
            statement = update(InvestigatorActionWorkCopyRecord).where(
                InvestigatorActionWorkCopyRecord.session_id == owner.session_id,
                InvestigatorActionWorkCopyRecord.actor_id == owner.actor_id,
                InvestigatorActionWorkCopyRecord.credential_fingerprint == owner.credential_fingerprint,
                InvestigatorActionWorkCopyRecord.revision == expected_revision, current,
            ).values(revision=expected_revision + 1, text=text)
        with self._session_factory.begin() as db:
            if db.execute(statement).rowcount != 1:
                raise ConflictError("本案已结束或已有新版私人草稿。本页文字没有覆盖已保存的版本。")
        return InvestigatorActionWorkCopy(expected_revision + 1, text)
