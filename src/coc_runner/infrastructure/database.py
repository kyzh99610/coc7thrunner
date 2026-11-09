from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


class Database:
    SQLITE_BUSY_TIMEOUT_SECONDS = 1.0

    def __init__(self, db_url: str) -> None:
        if _targets_protected_production_db(db_url):
            raise ValueError(
                "data/coc_runner.db is read-only; choose an isolated local SQLite database."
            )
        self.db_url = db_url
        self._ensure_sqlite_directory()
        connect_args = (
            {
                "check_same_thread": False,
                "timeout": self.SQLITE_BUSY_TIMEOUT_SECONDS,
            }
            if db_url.startswith("sqlite")
            else {}
        )
        self.engine = create_engine(db_url, future=True, connect_args=connect_args)
        if db_url.startswith("sqlite"):
            event.listen(self.engine, "connect", self._configure_sqlite_connection)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def create_all(self) -> None:
        from coc_runner.infrastructure.models import (
            KnowledgeSourceRecord,
            RuleChunkRecord,
            SessionCheckpointRecord,
            SessionRecord,
            SessionRoleAccessRecord,
            SessionRoleCredentialRecord,
            SessionSnapshotRecord,
            ScenarioWorkCopyRecord,
            LocalAIConfigurationRecord,
            InvestigatorRollKeyRecord,
            InvestigatorWorkCopyRecord,
        )

        Base.metadata.create_all(
            self.engine,
            tables=[
                SessionRecord.__table__,
                SessionRoleAccessRecord.__table__,
                SessionRoleCredentialRecord.__table__,
                SessionSnapshotRecord.__table__,
                SessionCheckpointRecord.__table__,
                KnowledgeSourceRecord.__table__,
                RuleChunkRecord.__table__,
                ScenarioWorkCopyRecord.__table__,
                LocalAIConfigurationRecord.__table__,
                InvestigatorRollKeyRecord.__table__,
                InvestigatorWorkCopyRecord.__table__,
            ],
        )

    def _ensure_sqlite_directory(self) -> None:
        if not self.db_url.startswith("sqlite:///"):
            return
        raw_path = self.db_url.removeprefix("sqlite:///")
        path = Path(raw_path)
        if path != Path(":memory:"):
            path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def _configure_sqlite_connection(cls, dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute(
                f"PRAGMA busy_timeout = {int(cls.SQLITE_BUSY_TIMEOUT_SECONDS * 1000)}"
            )
        finally:
            cursor.close()


def _targets_protected_production_db(db_url: str) -> bool:
    if not db_url.startswith("sqlite"):
        return False
    database_name = make_url(db_url).database
    if not database_name or database_name == ":memory:":
        return False
    decoded_name = unquote(database_name)
    if decoded_name.casefold().startswith("file:"):
        decoded_name = decoded_name[5:].split("?", 1)[0]
    parts = tuple(
        part.casefold()
        for part in decoded_name.replace("\\", "/").split("/")
        if part and part != "."
    )
    if parts[-2:] == ("data", "coc_runner.db"):
        return True
    protected_path = Path(__file__).resolve().parents[3] / "data" / "coc_runner.db"
    return Path(decoded_name).resolve(strict=False) == protected_path.resolve(strict=False)
