from __future__ import annotations

import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from typing import Any

from coc_runner.config import Settings
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.helpers import all_sessions
from tests.test_session_role_revocation import _codes, _join, _rotate, _setup
from tests.test_web_session_role_access import _network_client


def _export_campaign_versions(
    root: Path,
) -> tuple[Settings, str, str, dict[str, str], dict[str, str], dict[str, Any], Path, Path]:
    db = root / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as keeper:
        first = _setup(keeper, "a")
        older = export_campaign_bundle(root, root / "without-second-case.cocsave")
        second = _setup(keeper, "b")
        assert first != second
        codes = _codes(keeper, second)
        later = export_campaign_bundle(root, root / "with-second-case.cocsave")
        game = app.state.session_service.snapshot_session(second)
        assert _rotate(keeper, second, "investigator-1", codes["investigator-1"]).status_code == 303
        newest = _codes(keeper, second)
        assert newest["investigator-1"] != codes["investigator-1"]
    return settings, first, second, codes, newest, game, older, later


def test_restoring_an_older_campaign_cannot_reenable_a_revoked_seat_later(tmp_path: Path) -> None:
    settings, first, second, revoked, current, game, earlier, later = _export_campaign_versions(tmp_path)
    db = tmp_path / "local-data" / "campaigns.sqlite"
    sources = {path: sha256(path.read_bytes()).digest() for path in (earlier, later)}
    original = sha256(db.read_bytes()).digest()
    with prepare_campaign_restore(tmp_path, earlier) as preview:
        assert preview.current_session_count == 2 and preview.session_count == 1
    assert sha256(db.read_bytes()).digest() == original
    with prepare_campaign_restore(tmp_path, earlier) as preview:
        assert preview.restore().previous_path is not None
    intermediate = create_app(settings)
    with _network_client(intermediate) as player:
        assert {s.session_id for s in all_sessions(intermediate.state.session_service)} == {first}
        assert not intermediate.state.session_role_access.is_protected(second)
        assert player.get(f"/app/sessions/{second}/join").status_code == 404

    intermediate_save = export_campaign_bundle(tmp_path, tmp_path / "after-detaching-case.cocsave")
    sources[intermediate_save] = sha256(intermediate_save.read_bytes()).digest()
    with prepare_campaign_restore(tmp_path, intermediate_save) as preview:
        assert preview.current_session_count == preview.session_count == 1
        preview.restore()
    with prepare_campaign_restore(tmp_path, later) as preview:
        assert preview.current_session_count == 1 and preview.session_count == 2
        assert preview.restore().previous_path is not None
    returned = create_app(settings)
    with _network_client(returned) as old_browser, _network_client(returned) as seat, _network_client(returned) as peer:
        assert _join(old_browser, second, revoked["investigator-1"]).status_code == 403
        assert _join(seat, second, current["investigator-1"]).status_code == 303
        assert _join(peer, second, revoked["investigator-2"]).status_code == 303
        assert seat.get(f"/app/sessions/{second}/investigator/investigator-2").status_code == 403
        assert returned.state.session_service.snapshot_session(second) == game
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert all(sha256(path.read_bytes()).digest() == before for path, before in sources.items())


def test_restore_does_not_transfer_a_role_to_a_different_access_identity(tmp_path: Path) -> None:
    settings, _, sid, _, current, _, earlier, later = _export_campaign_versions(tmp_path)
    with prepare_campaign_restore(tmp_path, earlier) as preview:
        preview.restore()

    independent = tmp_path / "other-campaign"
    with prepare_campaign_restore(independent, later) as preview:
        different_db = preview.restore().restored_path
    with closing(sqlite3.connect(different_db)) as conn, conn:
        conn.execute("UPDATE session_role_access SET secret_hex=? WHERE session_id=?", ("c4" * 32, sid))
    different_settings = Settings(db_url=f"sqlite:///{different_db.as_posix()}", local_llm_enabled=False)
    different_app = create_app(different_settings)
    with _network_client(different_app):
        different_code = different_app.state.session_role_access.code_for(sid, "investigator-1")
    assert different_code != current["investigator-1"]
    same_id_backup = export_campaign_bundle(independent, independent / "independent-protection.cocsave")
    with prepare_campaign_restore(tmp_path, same_id_backup) as preview:
        preview.restore()
    unrelated = create_app(settings)
    with _network_client(unrelated) as wrong, _network_client(unrelated) as right:
        assert _join(wrong, sid, current["investigator-1"]).status_code == 403
        assert _join(right, sid, different_code).status_code == 303
    with prepare_campaign_restore(tmp_path, later) as preview:
        preview.restore()
    original = create_app(settings)
    with _network_client(original) as old, _network_client(original) as replaced:
        assert _join(old, sid, different_code).status_code == 403
        assert _join(replaced, sid, current["investigator-1"]).status_code == 303
