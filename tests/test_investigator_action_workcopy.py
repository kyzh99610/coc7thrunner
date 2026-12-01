from __future__ import annotations

from contextlib import ExitStack, closing
from pathlib import Path
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.infrastructure.local_campaign_archive import (
    create_campaign_backup,
    export_campaign_bundle,
    prepare_campaign_restore,
)
from coc_runner.main import create_app
from tests.test_paused_turn_reentry import _role
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE = "不告诉任何人的计划：沿后巷核对旧票根。 </textarea><script>draft-only</script>"
NEWER = "准备提问，但先看看记录原件。"
SUBMIT = {"operation": "save", "workcopy_revision": "0", "workcopy_text": PRIVATE}


def _settings(root: Path) -> Settings:
    return Settings(db_url=f"sqlite:///{(root / 'local-data/campaigns.sqlite').as_posix()}", local_llm_enabled=False)


def _new_case(app: FastAPI, keeper: TestClient) -> tuple[str, dict[str, str]]:
    keeper.headers["origin"] = LOCAL_ORIGIN
    assert keeper.get("/app/setup").status_code == 200
    response = keeper.post("/app/setup", follow_redirects=False, data={
        "keeper_name": "行动草稿验证主持", "investigator_1_name": "先到者", "investigator_2_name": "后来者",
        "scenario_template": "whispering_guesthouse",
    })
    assert response.status_code == 303
    sid = response.headers["location"].split("/")[3]
    assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = app.state.session_service.repository.get(sid)
    assert keeper.post(f"/app/sessions/{sid}/keeper/lifecycle", follow_redirects=False, data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }).status_code == 303
    return sid, {role: app.state.session_role_access.code_for(sid, role)
                 for role in ("keeper", "investigator-1", "investigator-2")}


def _post(client: TestClient, path: str, data: dict[str, str]) -> Response:
    return client.post(path + "/action-workcopy", data=data, follow_redirects=False)


def test_my_draft_survives_closing_and_is_not_game_history(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    with _network_client(app) as host, _network_client(app) as player:
        sid, codes = _new_case(app, host)
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        before = app.state.session_service.repository.get(sid)
        assert "保存私人行动草稿" in player.get(own).text
        receipt = _post(player, own, SUBMIT)
        assert receipt.status_code == 303 and receipt.headers["location"] == (
            own + "?action_workcopy=saved#investigator-private-action-workcopy"
        )
        assert "draft-only" not in receipt.headers["location"]
        assert app.state.session_service.repository.get(sid) == before

    restarted = create_app(cfg)
    with ExitStack() as stack:
        clients = {actor: stack.enter_context(_network_client(restarted)) for actor in codes}
        paths = {actor: _role(client, sid, actor, codes[actor]) for actor, client in clients.items()}
        owner = clients["investigator-1"]
        page = owner.get(paths["investigator-1"])
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store" and "Cookie" in page.headers["vary"]
        assert "&lt;/textarea&gt;&lt;script&gt;draft-only&lt;/script&gt;" in page.text and PRIVATE not in page.text
        assert "把已保存的草稿填回行动框" in page.text
        assert "draft-only" not in owner.get(paths["investigator-1"] + "/recap/export?format=json").text
        assert "draft-only" not in owner.get(paths["investigator-1"] + "/live").text
        for other in ("keeper", "investigator-2"):
            assert "draft-only" not in clients[other].get(paths[other]).text
            assert "draft-only" not in clients[other].get(paths["investigator-1"]).text
            assert _post(clients[other], paths["investigator-1"], SUBMIT).status_code == 403
        assert restarted.state.session_service.repository.get(sid) == before


def test_stale_tabs_and_old_join_codes_cannot_change_my_copy(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with _network_client(app) as host, _network_client(app) as player, _network_client(app) as other_tab:
        sid, codes = _new_case(app, host)
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        _role(other_tab, sid, "investigator-1", codes["investigator-1"])
        assert _post(player, own, SUBMIT).status_code == 303
        stale = _post(other_tab, own, SUBMIT | {"workcopy_text": "旧标签尝试写回"})
        assert stale.status_code == 409 and "旧标签尝试写回" in stale.text and "draft-only" in stale.text
        assert _post(player, own, SUBMIT | {"workcopy_revision": "1", "workcopy_text": NEWER}).status_code == 303
        clear = {"operation": "clear", "workcopy_revision": "2", "clear_confirmed": "true"}
        assert _post(player, own, clear | {"clear_confirmed": "false"}).status_code == 400
        assert _post(player, own, clear).status_code == 303
        assert _post(other_tab, own, SUBMIT | {"workcopy_revision": "2"}).status_code == 409
        assert NEWER not in player.get(own).text
        assert _post(player, own, SUBMIT | {"workcopy_revision": "3"}).status_code == 303
        renewed = app.state.session_role_access.rotate_code(sid, "investigator-1", codes["investigator-1"])
        assert _post(other_tab, own, SUBMIT | {"workcopy_revision": "4"}).status_code == 403
        _role(player, sid, "investigator-1", renewed)
        assert "draft-only" not in player.get(own).text
        assert _post(player, own, SUBMIT | {"workcopy_text": NEWER}).status_code == 303
        assert NEWER in player.get(own).text and "draft-only" not in player.get(own).text


@pytest.mark.parametrize("data", [
    SUBMIT | {"shared_with_party": "true"},
    SUBMIT | {"workcopy_revision": "9999999999"},
    SUBMIT | {"workcopy_text": ""},
    SUBMIT | {"workcopy_text": "字" * 1201},
    SUBMIT | {"workcopy_text": "内容\x00包含空字节"},
])
def test_invalid_or_authoritative_fields_never_save(data: dict[str, str], tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with _network_client(app) as host, _network_client(app) as player:
        sid, codes = _new_case(app, host)
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        assert _post(player, own, data).status_code == 400
        assert "私人行动草稿 · 已保存" not in player.get(own).text
        assert _post(player, own, SUBMIT).status_code == 303


def test_rotated_copies_stay_scoped_in_portable_recovery(tmp_path: Path) -> None:
    old_root = tmp_path / "first"
    app = create_app(_settings(old_root))
    with _network_client(app) as host, _network_client(app) as player:
        sid, codes = _new_case(app, host)
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        assert _post(player, own, SUBMIT).status_code == 303
    archive = export_campaign_bundle(old_root, tmp_path / "private-copy.cocsave")
    new_root = tmp_path / "second"
    with prepare_campaign_restore(new_root, archive) as preview:
        assert preview.restore().session_count == 1
    app = create_app(_settings(new_root))
    with _network_client(app) as player:
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        assert "draft-only" in player.get(own).text
        renewed = app.state.session_role_access.rotate_code(sid, "investigator-1", codes["investigator-1"])
    with prepare_campaign_restore(new_root, archive) as preview:
        assert preview.restore().session_count == 1
    with _network_client(create_app(_settings(new_root))) as player:
        _role(player, sid, "investigator-1", renewed)
        assert "draft-only" not in player.get(own).text


def test_campaign_can_restore_an_older_save_without_the_draft_table(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    with _network_client(app) as host:
        sid, codes = _new_case(app, host)
    with closing(sqlite3.connect(tmp_path / "local-data/campaigns.sqlite")) as db, db:
        db.execute("DROP TABLE investigator_action_workcopies")
    old = create_campaign_backup(tmp_path)
    with _network_client(create_app(cfg)) as player:
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        assert _post(player, own, SUBMIT).status_code == 303
    with prepare_campaign_restore(tmp_path, old.path) as preview:
        assert preview.restore().session_count == 1
    with _network_client(create_app(cfg)) as player:
        _role(player, sid, "investigator-1", codes["investigator-1"])
        assert "draft-only" not in player.get(own).text
        assert "保存私人行动草稿" in player.get(own).text


def test_investigator_can_remove_own_draft_after_case_close(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with _network_client(app) as host, _network_client(app) as player:
        sid, codes = _new_case(app, host)
        own = _role(player, sid, "investigator-1", codes["investigator-1"])
        assert _post(player, own, SUBMIT).status_code == 303
        current = app.state.session_service.repository.get(sid)
        closed = host.post(f"/app/sessions/{sid}/keeper/scenario-resolution", follow_redirects=False, data={
            "operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "conclusion_id": "conclusion.guesthouse_withdrawal", "resolution_confirmed": "true",
            "public_epilogue": "调查员决定先撤回，改天再回来核对。",
        })
        assert closed.status_code == 303
        terminal = app.state.session_service.repository.get(sid)
        page = player.get(own)
        assert "清除私人草稿" in page.text and "保存私人行动草稿" not in page.text
        assert _post(player, own, SUBMIT | {"workcopy_revision": "1"}).status_code == 409
        assert _post(player, own, {
            "operation": "clear", "workcopy_revision": "1", "clear_confirmed": "true",
        }).status_code == 303
        assert "draft-only" not in player.get(own).text
        assert app.state.session_service.repository.get(sid) == terminal


def test_lan_player_draft_is_shared_only_with_the_same_signed_seat(tmp_path: Path) -> None:
    cfg = _settings(tmp_path)
    app = create_app(cfg)
    host_ip = "192.168.24.8"
    origin = f"https://{host_ip}:8443"
    with _network_client(app) as host:
        sid, codes = _new_case(app, host)
        own = f"/app/sessions/{sid}/investigator/investigator-1"
        neighbor = own.removesuffix("1") + "2"
        join = f"/app/sessions/{sid}/join"
        gate = create_app(cfg, investigator_guest=LanInvestigatorAccess(sid, host_ip, 8443))
        with TestClient(gate, base_url=origin, client=("192.168.24.15", 45000)) as guest:
            assert guest.get(join).status_code == 200
            assert guest.post(join, data={"code": codes["investigator-1"]}, headers={"origin": origin},
                              follow_redirects=False).status_code == 303
            guest.headers["origin"] = origin
            assert _post(guest, own, SUBMIT).status_code == 303
            assert "draft-only" in guest.get(own).text and guest.get(neighbor).status_code == 403
            assert _post(guest, neighbor, SUBMIT).status_code == 403
            assert guest.get(f"/app/sessions/{sid}/keeper").status_code == 403
        with _network_client(app) as player:
            _role(player, sid, "investigator-1", codes["investigator-1"])
            assert "draft-only" in player.get(own).text
