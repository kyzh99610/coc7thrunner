"""Join links that the Keeper copies work from outside for as long as the launcher's entrance is open."""
from __future__ import annotations

from pathlib import Path

import pytest

from coc_runner.config import Settings
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.launcher_files import RUN_DIRECTORY
from coc_runner.launcher_player_gateway import PlayerGatewaySelection
from coc_runner.launcher_service import BackgroundService, PlayerEntrance
from coc_runner.main import create_app
from coc_runner.player_entrance_note import NOTE, clear_note, invite_url_for, leave_note
from tests.helpers import opened_session
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client, _setup_payload


def test_only_the_keeper_learns_the_address_and_only_while_it_is_open(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'links.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as player:
        assert keeper.get("/app/setup").status_code == 200
        sid = opened_session(keeper.post(
            "/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False))
        where = f"/app/sessions/{sid}/access/entrance"
        assert keeper.get(where).json() == {"invite_url": ""}
        app.state.launcher_folder = tmp_path
        assert keeper.get(where).json() == {"invite_url": ""}
        url = f"https://192.168.1.20:8443/app/sessions/{sid}/join"
        leave_note(tmp_path, session_id=sid, invite_url=url)
        assert keeper.get(where).json() == {"invite_url": url}
        join = f"/app/sessions/{sid}/join"
        code = app.state.session_role_access.code_for(sid, "investigator-1")
        assert player.get(join).status_code == 200
        assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert player.get(where).status_code == 403
        assert "这个浏览器就换成那位玩家" in keeper.get(join).text and "这个浏览器就换成" not in player.get(join).text
        clear_note(tmp_path)
        assert keeper.get(where).json() == {"invite_url": ""}


@pytest.mark.parametrize("note", ["", "[]", '{"session_id": "s1", "invite_url": "http://192.168.1.20/app/sessions/s1/join"}',
                                  '{"session_id": "s1", "invite_url": "https://192.168.1.20/app/sessions/s2/join"}',
                                  '{"session_id": "s2", "invite_url": "https://192.168.1.20/app/sessions/s1/join"}'])
def test_a_damaged_or_foreign_note_says_nothing(tmp_path: Path, note: str) -> None:
    (tmp_path / NOTE).write_text(note, encoding="utf-8")
    assert invite_url_for(tmp_path, "s1") == ""


def test_the_entrance_leaves_its_note_when_it_opens_and_takes_it_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    access = LanInvestigatorAccess("session-one", "192.168.1.20", 8443)
    entrance = PlayerEntrance(tmp_path)
    entrance.selection = PlayerGatewaySelection(access, tmp_path / "cert.pem", tmp_path / "key.pem")
    folder = tmp_path / RUN_DIRECTORY

    def now(state: str) -> None:
        def poll(self: BackgroundService) -> str:
            self.state = state
            return state
        monkeypatch.setattr(BackgroundService, "poll", poll)
        assert entrance.poll() == state

    now("starting")
    assert invite_url_for(folder, "session-one") == ""
    now("running")
    assert invite_url_for(folder, "session-one") == access.invite_url
    entrance._fail("网络变了。")
    assert invite_url_for(folder, "session-one") == "" and entrance.state == "failed"
