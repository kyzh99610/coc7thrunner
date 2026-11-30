from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from coc_runner.infrastructure.database import require_independent_sqlite_file, sqlite_database_file


CAMPAIGN_USE_FILE = ".campaign-use.sqlite"
_CAMPAIGN_PATH_TAIL = ("local-data", "campaigns.sqlite")


class CampaignDatabaseUseError(ValueError):
    pass


def managed_campaign_database(db_url: str) -> Path | None:
    path = sqlite_database_file(db_url)
    if path is not None and tuple(part.casefold() for part in path.parts[-2:]) == _CAMPAIGN_PATH_TAIL:
        return path
    return None


@contextmanager
def campaign_database_use(campaign_db: Path, *, exclusive: bool = False) -> Iterator[None]:
    """Hold a shared runtime or exclusive restore lock without locking gameplay tables."""
    if tuple(part.casefold() for part in campaign_db.parts[-2:]) != _CAMPAIGN_PATH_TAIL:
        raise CampaignDatabaseUseError("unsafe_campaign_use_file")
    path = campaign_db.parent / CAMPAIGN_USE_FILE
    try:
        if path.is_symlink() or path.resolve() != path:
            raise CampaignDatabaseUseError("unsafe_campaign_use_file")
        require_independent_sqlite_file(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=0, isolation_level=None)
    except (OSError, ValueError, sqlite3.DatabaseError) as exc:
        raise CampaignDatabaseUseError("unsafe_campaign_use_file") from exc

    with closing(connection):
        try:
            connection.execute("BEGIN EXCLUSIVE" if exclusive else "BEGIN")
            # BEGIN is deferred for readers. Reading the schema obtains a shared
            # file lock for the service's lifetime, in the same rollback mode as restores.
            connection.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise CampaignDatabaseUseError("unsafe_campaign_use_file")
        except sqlite3.DatabaseError as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
            error = "campaign_in_use" if code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED} else "unsafe_campaign_use_file"
            raise CampaignDatabaseUseError(error) from exc
        yield
