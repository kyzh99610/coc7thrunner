from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.util import asbool

from coc_runner.infrastructure.packed_text import unpack

PROTECTED_SQLITE_ERROR = "data/coc_runner.db is read-only; choose an isolated local SQLite database."


def sqlite_database_file(db_url: str, *, base_dir: Path | None = None) -> Path | None:
    if not db_url.startswith("sqlite"):
        return None
    url = make_url(db_url)
    name = url.database
    if not name or name == ":memory:":
        return None
    if asbool(url.query.get("uri", False)):
        location = urlsplit(name)
        if location.scheme != "file" or location.netloc.casefold() not in {"", "localhost"}:
            raise ValueError("SQLite URI 要指向本机文件。")
        name = unquote(location.path)
        if not name or name == ":memory:":
            return None
        if os.name == "nt" and name.startswith("/") and name[2:3] == ":":
            name = name[1:]
    path = Path(name)
    if path.drive and not path.is_absolute():
        raise ValueError("数据库路径要写完整，不能只写盘符。")
    return (base_dir or Path.cwd()) / path


def require_independent_sqlite_file(path: Path) -> None:
    resolved = path.resolve()
    if tuple(part.casefold() for part in resolved.parts[-2:]) == ("data", "coc_runner.db"):
        raise ValueError(PROTECTED_SQLITE_ERROR)
    try:
        link_count = resolved.stat().st_nlink
    except FileNotFoundError:
        return
    if link_count != 1:
        raise ValueError("SQLite 存档有多个硬链接，已拒绝写入。请使用独立复制的本地存档。")


class Base(DeclarativeBase):
    pass


class Database:
    SQLITE_BUSY_TIMEOUT_SECONDS = 5.0  # A busy computer keeps a file longer than one would think; waiting beats an error page.

    def __init__(self, db_url: str) -> None:
        if _targets_protected_production_db(db_url):
            raise ValueError(PROTECTED_SQLITE_ERROR)
        sqlite_file = sqlite_database_file(db_url)
        if sqlite_file is not None:
            require_independent_sqlite_file(sqlite_file)
            sqlite_file.parent.mkdir(parents=True, exist_ok=True)
        self.db_url = db_url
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
        if sqlite_file is not None:
            @event.listens_for(self.engine, "do_connect")
            def _guard_new_sqlite_connection(*_: object) -> None:
                require_independent_sqlite_file(sqlite_file)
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
            ChatSettingRecord,
            InvestigatorRollKeyRecord,
            InvestigatorWorkCopyRecord,
            KeeperReviewWorkCopyRecord,
            InvestigatorActionWorkCopyRecord,
            SessionPictureRecord,
            DndTableRecord,
            DndTableStepRecord,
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
                ChatSettingRecord.__table__,
                InvestigatorRollKeyRecord.__table__,
                InvestigatorWorkCopyRecord.__table__,
                KeeperReviewWorkCopyRecord.__table__,
                InvestigatorActionWorkCopyRecord.__table__,
                SessionPictureRecord.__table__,
                DndTableRecord.__table__,
                DndTableStepRecord.__table__,
            ],
        )

    @classmethod
    def _configure_sqlite_connection(cls, dbapi_connection, _connection_record) -> None:
        dbapi_connection.create_function("saved_text", 1, unpack, deterministic=True)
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
