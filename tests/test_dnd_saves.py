"""D&D tables in the save file: backups, restoring, what the launcher shows, and the players' entrance."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
import sqlite3
import zlib

import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError, create_campaign_backup, export_campaign_bundle, list_campaign_backups, prepare_campaign_restore,
)
from coc_runner.launcher_player_gateway import PlayerGatewaySelection, plan_player_gateway_handoff, playable_protected_sessions
from coc_runner.launcher_saves import restore_question, summarize_saves
from tests.dnd_party import Evening


@pytest.fixture
def evening(tmp_path: Path) -> Iterator[Evening]:
    (tmp_path / "local-data").mkdir()
    with Evening(Settings(db_url=f"sqlite:///{_saves(tmp_path).as_posix()}"), title="周五晚上", heroes="ready") as evening:
        evening.sit_down()
        evening.desk()
        evening.dm.press("/do/start")
        yield evening


def _saves(root: Path) -> Path:
    return root / "local-data" / "campaigns.sqlite"


def _close(evening: Evening) -> None:
    for seat in (evening.dm, *evening.seats.values()):
        seat.browser.__exit__(None, None, None)


def test_a_backup_brings_the_table_back_with_every_step(evening: Evening, tmp_path: Path) -> None:
    evening.desk()
    evening.dm.press("/do/narrate", text="天黑了。")
    then = evening.table()
    _close(evening)
    backup = create_campaign_backup(tmp_path)
    bundle = export_campaign_bundle(tmp_path, tmp_path / "带走.cocsave")
    assert backup.session_count == 1 and [one.session_count for one in list_campaign_backups(tmp_path)][:1] == [1]
    evening.restart()
    evening.desk()
    evening.dm.press("/do/delete")
    evening.dm.open("/app/dnd/new")
    evening.dm.press("/app/dnd/new", title="另一桌", player_1="老白")
    _close(evening)
    for source in (backup.path, bundle):
        with prepare_campaign_restore(tmp_path, source) as preview:
            assert preview.session_count == 1 and preview.recent_scenario_titles == ("周五晚上",)
            assert "《周五晚上》" in restore_question(preview)
            preview.restore()
        evening.restart()
        assert evening.table() == then and len(evening.app.state.dnd.tables.steps(evening.table_id)) == then.version
        assert evening.own(then.heroes[0].hero_id).has("/do/act")
        _close(evening)
    evening.restart()


def test_a_code_that_was_changed_stays_changed_after_an_older_backup(evening: Evening, tmp_path: Path) -> None:
    hero_id = evening.table().heroes[0].hero_id
    old = evening.codes[hero_id]
    _close(evening)
    backup = create_campaign_backup(tmp_path)
    evening.restart()
    evening.dm.open(f"{evening.base}/access")
    evening.dm.send(next(form for form in evening.dm.page.forms if form.action.endswith("/access/rotate") and any(one.value == hero_id for one in form.controls)))
    access = evening.app.state.session_role_access
    new = access.code_for(evening.table_id, hero_id)
    assert new != old
    _close(evening)
    with prepare_campaign_restore(tmp_path, backup.path) as preview:
        preview.restore()
    evening.restart()
    assert evening.app.state.session_role_access.code_for(evening.table_id, hero_id) == new


def test_a_damaged_table_is_never_backed_up_as_if_it_were_whole(evening: Evening, tmp_path: Path) -> None:
    _close(evening)
    for damage in (b"x", zlib.compress(b"{}")):
        with closing(sqlite3.connect(_saves(tmp_path))) as db, db:
            good, = db.execute("SELECT table_json FROM dnd_tables").fetchone()
            db.execute("UPDATE dnd_tables SET table_json = ?", (damage,))
        with pytest.raises(CampaignArchiveError, match="invalid_session_payload"):
            create_campaign_backup(tmp_path)
        with closing(sqlite3.connect(_saves(tmp_path))) as db, db:
            db.execute("UPDATE dnd_tables SET table_json = ?", (good,))
    evening.restart()


def test_the_launcher_names_the_table_played_last_whichever_game_it_is(evening: Evening, tmp_path: Path) -> None:
    summary = summarize_saves(tmp_path)
    assert summary.tables == 1 and summary.latest_title == "周五晚上"
    evening.dm.open("/app/setup")
    evening.dm.press("/app/setup", investigator_1_name="林舟")
    after = summarize_saves(tmp_path)
    assert after.tables == 2 and after.latest_title != "周五晚上"
    evening.desk()
    evening.dm.press("/do/narrate", text="天黑了。")
    with closing(sqlite3.connect(_saves(tmp_path))) as db, db:
        db.execute("UPDATE dnd_tables SET updated_at = '2999-01-01 00:00:00.000000'")
    assert summarize_saves(tmp_path).latest_title == "周五晚上"
    choices = playable_protected_sessions(_saves(tmp_path))
    assert [title for _, title in choices][0] == "周五晚上（DnD）" and len(choices) == 2 and choices[0][0] == evening.table_id


def test_a_save_from_before_dnd_still_opens(evening: Evening, tmp_path: Path) -> None:
    _close(evening)
    with closing(sqlite3.connect(_saves(tmp_path))) as db, db:
        db.execute("DROP TABLE dnd_table_steps")
        db.execute("DROP TABLE dnd_tables")
    assert summarize_saves(tmp_path).tables == 0 and playable_protected_sessions(_saves(tmp_path)) == ()
    old = create_campaign_backup(tmp_path)
    evening.restart()
    assert evening.app.state.dnd.tables.list() == []
    _close(evening)
    with prepare_campaign_restore(tmp_path, old.path) as preview:
        assert preview.session_count == 0
        preview.restore()
    evening.restart()


def test_the_players_entrance_moves_on_to_the_next_adventure(evening: Evening, tmp_path: Path) -> None:
    here = PlayerGatewaySelection(LanInvestigatorAccess(evening.table_id, "192.168.24.8", 8443), tmp_path / "cert.pem", tmp_path / "key.pem")
    with pytest.raises(ValueError, match="还没结束"):
        plan_player_gateway_handoff(_saves(tmp_path), here)
    evening.app.state.dnd.change(evening.table_id, lambda play: play.finish("天亮了", "大家回家。"), label="结局")
    assert playable_protected_sessions(_saves(tmp_path)) == ()
    with pytest.raises(ValueError, match="还没有下一场"):
        plan_player_gateway_handoff(_saves(tmp_path), here)
    evening.dm.open(f"/app/dnd/new?after={evening.table_id}")
    evening.dm.press("/app/dnd/new", title="第二夜")
    plan = plan_player_gateway_handoff(_saves(tmp_path), here)
    after = next(one for one in evening.app.state.dnd.tables.list() if one.title == "第二夜")
    assert (plan.source_title, plan.next_title, plan.next_gateway.access.session_id) == ("周五晚上", "第二夜", after.table_id)
    assert plan.next_gateway.access.port == 8443 and not plan.previous_browser_join_allowed
