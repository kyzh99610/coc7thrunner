from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy, SavedScenarioWorkCopy
from coc_runner.infrastructure.models import ScenarioWorkCopyRecord


class SqlAlchemyScenarioWorkCopyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _item(record: ScenarioWorkCopyRecord) -> SavedScenarioWorkCopy:
        return SavedScenarioWorkCopy(
            draft_id=record.draft_id, revision=record.revision,
            content=ScenarioWorkCopy.model_validate_json(record.content_json),
            created_at=record.created_at.replace(tzinfo=timezone.utc),
            updated_at=record.updated_at.replace(tzinfo=timezone.utc),
        )

    def get(self, owner: str, draft_id: str) -> SavedScenarioWorkCopy | None:
        with self._session_factory() as db:
            record = db.get(ScenarioWorkCopyRecord, draft_id)
            return self._item(record) if record is not None and record.owner_hash == owner else None

    def list(self, owner: str) -> list[SavedScenarioWorkCopy]:
        with self._session_factory() as db:
            return [self._item(record) for record in db.scalars(
                select(ScenarioWorkCopyRecord).where(ScenarioWorkCopyRecord.owner_hash == owner)
                .order_by(ScenarioWorkCopyRecord.updated_at.desc(), ScenarioWorkCopyRecord.draft_id)
            )]

    def delete(self, owner: str, draft_id: str) -> bool:
        with self._session_factory.begin() as db:
            return bool(db.execute(delete(ScenarioWorkCopyRecord).where(
                ScenarioWorkCopyRecord.draft_id == draft_id, ScenarioWorkCopyRecord.owner_hash == owner)).rowcount)

    def take_all(self, owner: str) -> None:
        with self._session_factory.begin() as db:
            db.execute(update(ScenarioWorkCopyRecord).where(ScenarioWorkCopyRecord.owner_hash != owner).values(owner_hash=owner))

    def save(self, owner: str, draft_id: str, expected_revision: int, content: ScenarioWorkCopy) -> SavedScenarioWorkCopy:
        try:
            with self._session_factory.begin() as db:
                record = db.get(ScenarioWorkCopyRecord, draft_id)
                if record is not None and record.owner_hash != owner:
                    raise LookupError("找不到这份草稿，可能已经删掉了。")
                if record is not None and expected_revision > record.revision:
                    raise ConflictError("页面不是最新的，请从“我的剧本”重新打开。")
                if record is not None and self._item(record).content == content:
                    return self._item(record)
                now = datetime.now(timezone.utc)
                if record is None:
                    if expected_revision != 0:
                        raise ConflictError("这份草稿变过或删掉了，请从“我的剧本”重新打开。")
                    record = ScenarioWorkCopyRecord(draft_id=draft_id, owner_hash=owner, revision=1,
                        content_json=content.model_dump_json(), created_at=now, updated_at=now)
                    db.add(record)
                    db.flush()
                else:
                    result = db.execute(update(ScenarioWorkCopyRecord).where(
                        ScenarioWorkCopyRecord.draft_id == draft_id,
                        ScenarioWorkCopyRecord.owner_hash == owner,
                        ScenarioWorkCopyRecord.revision == expected_revision,
                    ).values(revision=expected_revision + 1, content_json=content.model_dump_json(), updated_at=now),
                        execution_options={"synchronize_session": False})
                    if result.rowcount != 1:
                        raise ConflictError("这份草稿在另一个窗口里改过了。")
                    db.refresh(record)
                return self._item(record)
        except IntegrityError as exc:
            existing = self.get(owner, draft_id)
            if existing is not None and existing.content == content:
                return existing
            raise ConflictError("这份草稿在另一个窗口里改过了。") from exc
