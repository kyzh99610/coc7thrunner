"""What is written to disk can always be read again, and a long campaign stays a small file."""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import zlib

import pytest

from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ScenarioNPC
from coc_runner.infrastructure.repositories import UNSTORABLE
from tests.test_full_campaign import Campaign


def _table(tmp_path: Path) -> Campaign:
    table = Campaign(Settings(db_url=f"sqlite:///{(tmp_path / 'table.db').as_posix()}"), "midnight_archive", 2)
    table.keeper.press("/keeper/lifecycle")
    return table


def test_a_state_that_cannot_be_read_back_is_not_saved(tmp_path: Path) -> None:
    table = _table(tmp_path)
    try:
        before = table.state()
        broken = before.model_copy(deep=True)
        broken.state_version += 1
        broken.scenario.start_scene_id = "scene.nowhere"
        repository = table.app.state.session_service.repository
        with pytest.raises(ConflictError, match=UNSTORABLE[:6]):
            repository.save(broken, reason="test", expected_version=before.state_version)
        assert table.state() == before
        assert table.desk().has("/keeper/narration")
    finally:
        table.leave()


def test_a_name_typed_over_two_lines_becomes_one_line(tmp_path: Path) -> None:
    assert ScenarioNPC(npc_id="npc.a", name="守门人\n 老吴").name == "守门人 老吴"


def test_automatic_saves_are_packed_and_older_plain_ones_still_open(tmp_path: Path) -> None:
    table = _table(tmp_path)
    try:
        database = tmp_path / "table.db"
        with closing(sqlite3.connect(database)) as db, db:
            rows = db.execute("SELECT snapshot_id, version, session_json FROM session_snapshots ORDER BY version").fetchall()
            texts = {version: zlib.decompress(packed).decode() for _, version, packed in rows}
            assert max(texts) == table.state().state_version
            assert all(len(packed) * 4 < len(texts[version].encode()) for _, version, packed in rows)
            # The way every save looked before they were packed.
            db.executemany("UPDATE session_snapshots SET session_json = ? WHERE snapshot_id = ?",
                           [(texts[version], name) for name, version, _ in rows])
        repository = table.app.state.session_service.repository
        session_id = table.state().session_id
        listed = repository.list_autosaves(session_id)
        assert [item.version for item in listed] == sorted(texts, reverse=True) and listed[0].last_event
        for item in listed:
            assert repository.get_autosave(session_id, item.snapshot_id).validated_session().state_version == item.version
        table.declare(next(iter(table.seats)), "我把目录翻到最后一页。")
        newest = repository.list_autosaves(session_id)[0]
        assert newest.version == table.state().state_version and "最后一页" in newest.last_event
        assert table.keeper.open(f"{table.base}/keeper/autosaves").has("/restore") is False
    finally:
        table.leave()


def test_a_deleted_campaign_takes_its_packed_saves_along(tmp_path: Path) -> None:
    table = _table(tmp_path)
    try:
        table.app.state.session_service.repository.delete(table.state().session_id)
        with closing(sqlite3.connect(tmp_path / "table.db")) as db:
            assert db.execute("SELECT count(*) FROM session_snapshots").fetchone() == (0,)
    finally:
        table.leave()
