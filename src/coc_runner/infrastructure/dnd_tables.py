"""Where D&D tables are kept. A save goes through only when nobody else saved in between."""

from __future__ import annotations

from collections.abc import Sequence
import json
import logging

from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from coc_runner.dnd.models import Table
from coc_runner.dnd.rules import NoTable
from coc_runner.dnd.service import Step, StoredTableUnreadable, TableSummary
from coc_runner.infrastructure.models import (
    DndTableRecord, DndTableStepRecord, SessionRoleAccessRecord, SessionRoleCredentialRecord, utc_now,
)

STEPS_KEPT = 300
_LOG = logging.getLogger(__name__)


def read_table(text: str, *, table_id: str = "") -> Table:
    try:
        table = Table.model_validate_json(text)
    except ValidationError as exc:
        raise StoredTableUnreadable(table_id) from exc
    if table_id and table.table_id != table_id:
        raise StoredTableUnreadable(table_id)
    return table


def _written(table: Table) -> str:
    """Never keep a save that could not be opened again."""
    text = table.model_dump_json()
    read_table(text, table_id=table.table_id)
    return text


class SqlAlchemyDndTables:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def add(self, table: Table, label: str) -> None:
        text = _written(table)
        with self._sessions.begin() as db:
            db.add(DndTableRecord(table_id=table.table_id, version=table.version, status=table.status, title=table.title,
                                  roles_json=_roles(table), table_json=text))
            db.flush()
            db.add(DndTableStepRecord(table_id=table.table_id, version=table.version, label=label, table_json=text))

    def load(self, table_id: str) -> Table:
        with self._sessions() as db:
            record = db.get(DndTableRecord, table_id)
            if record is None:
                raise NoTable(table_id)
            return read_table(record.table_json, table_id=table_id)

    def version_of(self, table_id: str) -> int | None:
        with self._sessions() as db:
            return db.scalar(select(DndTableRecord.version).where(DndTableRecord.table_id == table_id))

    def roles_of(self, table_id: str) -> Sequence[str]:
        with self._sessions() as db:
            text = db.scalar(select(DndTableRecord.roles_json).where(DndTableRecord.table_id == table_id))
        if text is None:
            raise NoTable(table_id)
        return json.loads(text)

    def save(self, table: Table, *, label: str) -> bool:
        """``table.version`` is the new version. False when somebody else saved first."""
        text = _written(table)
        with self._sessions.begin() as db:
            done = db.execute(
                update(DndTableRecord)
                .where(DndTableRecord.table_id == table.table_id, DndTableRecord.version == table.version - 1)
                .values(version=table.version, status=table.status, title=table.title, roles_json=_roles(table), table_json=text,
                        updated_at=utc_now())
            )
            if done.rowcount != 1:
                return False
            db.add(DndTableStepRecord(table_id=table.table_id, version=table.version, label=label, table_json=text))
            db.execute(delete(DndTableStepRecord).where(
                DndTableStepRecord.table_id == table.table_id, DndTableStepRecord.version <= table.version - STEPS_KEPT))
        return True

    def list(self) -> Sequence[TableSummary]:
        with self._sessions() as db:
            rows = db.execute(select(
                DndTableRecord.table_id, DndTableRecord.title, DndTableRecord.status, DndTableRecord.updated_at,
            ).order_by(DndTableRecord.updated_at.desc(), DndTableRecord.table_id)).all()
        return [TableSummary(*row) for row in rows]

    def steps(self, table_id: str, limit: int = 60) -> Sequence[Step]:
        with self._sessions() as db:
            rows = db.execute(select(DndTableStepRecord.version, DndTableStepRecord.label, DndTableStepRecord.created_at)
                              .where(DndTableStepRecord.table_id == table_id)
                              .order_by(DndTableStepRecord.version.desc()).limit(limit)).all()
        return [Step(*row) for row in rows]

    def load_step(self, table_id: str, version: int) -> Table | None:
        with self._sessions() as db:
            record = db.get(DndTableStepRecord, (table_id, version))
            return read_table(record.table_json, table_id=table_id) if record else None

    def delete(self, table_id: str) -> None:
        with self._sessions.begin() as db:
            if db.get(DndTableRecord, table_id) is None:
                raise NoTable(table_id)
            db.execute(delete(DndTableStepRecord).where(DndTableStepRecord.table_id == table_id))
            db.execute(delete(DndTableRecord).where(DndTableRecord.table_id == table_id))
            db.execute(delete(SessionRoleCredentialRecord).where(SessionRoleCredentialRecord.session_id == table_id))
            db.execute(delete(SessionRoleAccessRecord).where(SessionRoleAccessRecord.session_id == table_id))


def _roles(table: Table) -> str:
    return json.dumps([hero.hero_id for hero in table.heroes])

