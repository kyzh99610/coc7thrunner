from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_workcopy import InvestigatorWorkCopy, SavedInvestigatorWorkCopy
from coc_runner.infrastructure.models import InvestigatorRollKeyRecord, InvestigatorWorkCopyRecord


def investigator_roll_secret(factory: sessionmaker[Session]) -> bytes:
    # Persist only in the private local DB, never in a form or character export.
    try:
        with factory.begin() as db:
            row = db.get(InvestigatorRollKeyRecord, "standard-v1")
            if row is None:
                row = InvestigatorRollKeyRecord(key_id="standard-v1", secret_hex=secrets.token_hex(32))
                db.add(row)
                db.flush()
            return bytes.fromhex(row.secret_hex)
    except IntegrityError:
        with factory() as db:
            row = db.get(InvestigatorRollKeyRecord, "standard-v1")
            if row is None:
                raise
            return bytes.fromhex(row.secret_hex)


class SqlAlchemyInvestigatorWorkCopyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _item(row: InvestigatorWorkCopyRecord) -> SavedInvestigatorWorkCopy:
        return SavedInvestigatorWorkCopy(
            draft_id=row.draft_id, revision=row.revision,
            content=InvestigatorWorkCopy.model_validate_json(row.content_json),
            created_at=row.created_at.replace(tzinfo=timezone.utc),
            updated_at=row.updated_at.replace(tzinfo=timezone.utc),
        )

    def get(self, owner: str, draft_id: str) -> SavedInvestigatorWorkCopy | None:
        with self._session_factory() as db:
            row = db.get(InvestigatorWorkCopyRecord, draft_id)
            return self._item(row) if row is not None and row.owner_hash == owner else None

    def list(self, owner: str) -> list[SavedInvestigatorWorkCopy]:
        with self._session_factory() as db:
            return [self._item(row) for row in db.scalars(
                select(InvestigatorWorkCopyRecord).where(InvestigatorWorkCopyRecord.owner_hash == owner)
                .order_by(InvestigatorWorkCopyRecord.updated_at.desc(), InvestigatorWorkCopyRecord.draft_id)
            )]

    def delete(self, owner: str, draft_id: str) -> bool:
        with self._session_factory.begin() as db:
            return bool(db.execute(delete(InvestigatorWorkCopyRecord).where(
                InvestigatorWorkCopyRecord.draft_id == draft_id, InvestigatorWorkCopyRecord.owner_hash == owner)).rowcount)

    def take_all(self, owner: str) -> None:
        with self._session_factory.begin() as db:
            db.execute(update(InvestigatorWorkCopyRecord).where(InvestigatorWorkCopyRecord.owner_hash != owner).values(owner_hash=owner))

    def save(self, owner: str, draft_id: str, expected_revision: int,
             content: InvestigatorWorkCopy) -> SavedInvestigatorWorkCopy:
        try:
            with self._session_factory.begin() as db:
                row = db.get(InvestigatorWorkCopyRecord, draft_id)
                if row is not None:
                    if row.owner_hash != owner:
                        raise LookupError("找不到这份草稿，可能已经删掉了。")
                    if expected_revision > row.revision:
                        raise ConflictError("草稿版本无效，请从人物草稿库重新打开。")
                    if self._item(row).content == content:
                        return self._item(row)
                    if self._item(row).content.fields["creation_request_id"] != content.fields["creation_request_id"]:
                        raise ConflictError("这是另一张人物卡，请新建一份。")
                now = datetime.now(timezone.utc)
                if row is None:
                    if expected_revision != 0:
                        raise ConflictError("人物这份草稿变过或删掉了，请从“我的剧本”重新打开。")
                    row = InvestigatorWorkCopyRecord(draft_id=draft_id, owner_hash=owner,
                        revision=1, content_json=content.model_dump_json(), created_at=now, updated_at=now)
                    db.add(row)
                    db.flush()
                else:
                    result = db.execute(update(InvestigatorWorkCopyRecord).where(
                        InvestigatorWorkCopyRecord.draft_id == draft_id,
                        InvestigatorWorkCopyRecord.owner_hash == owner,
                        InvestigatorWorkCopyRecord.revision == expected_revision,
                    ).values(revision=expected_revision + 1, content_json=content.model_dump_json(), updated_at=now),
                        execution_options={"synchronize_session": False})
                    if result.rowcount != 1:
                        raise ConflictError("这份草稿在另一个窗口里改过了。")
                    db.refresh(row)
                return self._item(row)
        except IntegrityError as exc:
            existing = self.get(owner, draft_id)
            if existing is not None and existing.content == content:
                return existing
            raise ConflictError("这份草稿在别的页面存过了，这里没有保存。") from exc
