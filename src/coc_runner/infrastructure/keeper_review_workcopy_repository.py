from __future__ import annotations

from collections.abc import Collection

from pydantic import ValidationError
from sqlalchemy import exists, literal, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.keeper_review_workcopy import KeeperReviewText, SavedKeeperReviewWorkCopy
from coc_runner.infrastructure.models import KeeperReviewWorkCopyRecord, SessionRecord


class SqlAlchemyKeeperReviewWorkCopyRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_many(self, session_id: str, draft_ids: Collection[str]) -> dict[str, SavedKeeperReviewWorkCopy]:
        if not draft_ids:
            return {}
        result: dict[str, SavedKeeperReviewWorkCopy] = {}
        with self._session_factory() as db:
            for row in db.scalars(select(KeeperReviewWorkCopyRecord).where(
                KeeperReviewWorkCopyRecord.session_id == session_id, KeeperReviewWorkCopyRecord.draft_id.in_(draft_ids),
            )):
                try:
                    text = KeeperReviewText.model_validate_json(row.content_json) if row.content_json is not None else None
                except ValidationError:
                    text = None
                result[row.draft_id] = SavedKeeperReviewWorkCopy(row.draft_id, row.revision, text)
        return result

    def save(
        self, session_id: str, draft_id: str, *, session_version: int, expected_revision: int,
        text: KeeperReviewText | None,
    ) -> SavedKeeperReviewWorkCopy:
        if expected_revision < 0 or (expected_revision == 0 and text is None):
            raise ValueError('审稿副本版本无效。')
        current = exists().where(SessionRecord.session_id == session_id, SessionRecord.current_version == session_version)
        content = text.model_dump_json() if text is not None else None
        if expected_revision == 0:
            statement = insert(KeeperReviewWorkCopyRecord).from_select(
                ['session_id', 'draft_id', 'revision', 'content_json'],
                select(literal(session_id), literal(draft_id), literal(1), literal(content)).where(current),
            ).on_conflict_do_nothing(index_elements=['session_id', 'draft_id'])
        else:
            # Keep the revision when discarded so an older tab cannot recreate the lost copy.
            statement = update(KeeperReviewWorkCopyRecord).where(
                KeeperReviewWorkCopyRecord.session_id == session_id, KeeperReviewWorkCopyRecord.draft_id == draft_id,
                KeeperReviewWorkCopyRecord.revision == expected_revision, current,
            ).values(revision=expected_revision + 1, content_json=content)
        with self._session_factory.begin() as db:
            if db.execute(statement).rowcount != 1:
                raise ConflictError('桌面或私人审稿副本已改变。本页文字没有覆盖已保存的版本。')
        return SavedKeeperReviewWorkCopy(draft_id, expected_revision + 1, text)
