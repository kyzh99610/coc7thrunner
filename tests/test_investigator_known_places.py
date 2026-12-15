from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import WEB_APP_SHELL_SCRIPT
from coc_runner.api.web_investigator_places import render_investigator_places
from coc_runner.config import Settings
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest, PlayerActionRequest, SessionStatus,
    UpdateSessionLifecycleRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_investigator_navigation_and_recap import _join
from tests.test_web_session_role_access import LOCAL_ORIGIN, _copy_cookies, _network_client


START = "scene.places.dock"
INN = "scene.places.inn"
HIDDEN = "scene.places.secret"
SECRET = "未公开的地下机械室"
NOTE = "Keeper 内部路线与危险条件"


def _start(client: TestClient, count: int = 4) -> str:
    assert client.get("/app/setup").status_code == 200
    scenes = [
        {"scene_id": START, "title": "雾港码头", "summary": "渡船已离岸。", "revealed": True},
        {"scene_id": INN, "title": "潮线旅店", "summary": "柜台旁可以核对来客记录。",
         "revealed": True, "linked_clue_ids": ["clue.known", "clue.hidden"], "keeper_notes": [NOTE]},
        {"scene_id": HIDDEN, "title": SECRET, "summary": NOTE, "visibility_scope": "kp_only"},
        {"scene_id": "scene.places.unrevealed", "title": "尚未发现的塔顶", "summary": NOTE},
    ]
    scenes.extend({"scene_id": f"scene.places.private{i}", "title": f"个人地点{i}",
                   "summary": f"个人地点描述{i}", "revealed": True,
                   "visibility_scope": "investigator_private", "visible_to": [f"investigator-{i}"]}
                  for i in range(1, count + 1))
    response = client.post("/sessions/start", headers={"origin": LOCAL_ORIGIN}, json={
        "keeper_name": "地点导航 Keeper",
        "scenario": make_scenario(start_scene_id=START, scenes=scenes, clues=[
            {"clue_id": "clue.known", "title": "公开登记记录", "text": "一条已获知记录。",
             "status": "discovered", "visibility_scope": "public"},
            {"clue_id": "clue.hidden", "title": "隐藏名单", "text": NOTE, "visibility_scope": "kp_only"},
        ]),
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, count + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    service = client.app.state.session_service
    state = service.snapshot_session(sid)
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=state["keeper_id"], target_status=SessionStatus.ACTIVE,
        expected_state_version=state["state_version"],
    ))
    return sid


def _section(html: str) -> str:
    return html.split('<section id="investigator-known-places"', 1)[1].split("</section>", 1)[0]


def _url(sid: str, actor: str = "investigator-1") -> str:
    return f"/app/sessions/{sid}/investigator/{actor}"


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_directory_uses_only_role_known_places_and_clues_without_writes(client: TestClient, players: int) -> None:
    sid = _start(client, players)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for i in range(1, players + 1):
        page = client.get(_url(sid, f"investigator-{i}"))
        assert page.status_code == 200
        section = _section(page.text)
        assert "雾港码头" in section and "潮线旅店" in section
        assert "公开登记记录" in section
        assert "你在这里" in section and "已获知地点" in section
        assert "提出前往：潮线旅店" in section
        assert f'data-adopt-travel-destination="{INN}"' in section
        assert "填入前往请求（不提交）" in section
        assert f'data-adopt-travel-destination="scene.places.private{i}"' not in section
        assert "加入私密行动文字（不提交）" in section
        assert "提出前往：雾港码头" not in section
        assert "不是移动结果" in section and 'data-adopt-mode="append"' in section
        assert "隐藏名单" not in section and HIDDEN not in section and SECRET not in section
        assert "尚未发现的塔顶" not in section and NOTE not in section
        for peer in range(1, players + 1):
            assert (f"个人地点{peer}" in section) is (peer == i)
        assert f'{_url(sid, f"investigator-{i}")}#investigator-known-places' in page.text
        assert "entry_count" not in section and "gate" not in section
    assert service.snapshot_session(sid) == before


def test_travel_intent_requires_explicit_declaration_then_keeper_movement(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    page = client.get(_url(sid))
    assert "提出前往：潮线旅店" in _section(page.text)
    result = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=before["state_version"],
        action_text="我想前往潮线旅店，先确认路线与进入条件，再决定如何调查。",
    ))
    declared = service.snapshot_session(sid)
    assert declared["current_scene"] == before["current_scene"]
    assert declared["canonical_state"] == before["canonical_state"]
    assert 'data-adopt-mode="append"' not in _section(client.get(_url(sid)).text)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=before["keeper_id"], expected_state_version=declared["state_version"],
        actor_ids=["investigator-1"], target_scene_id=INN,
        source_player_action_ids=[result.authoritative_action.action_id],
        reason="Keeper 确认可以前往核对来客。", transition_confirmed=True,
    ))
    own = _section(client.get(_url(sid)).text)
    assert "提出前往：潮线旅店" not in own and "提出前往：雾港码头" in own
    peer = _section(client.get(_url(sid, "investigator-2")).text)
    assert "提出前往：雾港码头" not in peer and "提出前往：潮线旅店" in peer
    moved = service.snapshot_session(sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _section(resumed.get(_url(sid)).text) == own
        assert resumed.app.state.session_service.snapshot_session(sid) == moved


def test_private_current_place_uses_keeper_safe_framing_without_peer_location_leak(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=before["keeper_id"], expected_state_version=before["state_version"],
        actor_ids=["investigator-1"], target_scene_id=HIDDEN, keeper_override_confirmed=True,
        public_title="靠海的房间", public_summary="墙上传来潮声。", reason="确认分队抵达",
        transition_confirmed=True,
    ))
    for i in range(1, 5):
        section = _section(client.get(_url(sid, f"investigator-{i}")).text)
        assert ("靠海的房间" in section) is (i == 1)
        assert ("墙上传来潮声。" in section) is (i == 1)
        assert NOTE not in section and SECRET not in section and HIDDEN not in section


@pytest.mark.parametrize("status", ["planned", "paused", "completed"])
def test_inactive_session_has_readonly_places_without_plan_buttons(client: TestClient, status: str) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.status = SessionStatus(status)
    state.state_version += 1
    service.repository.save(state, reason="test_places_lifecycle", expected_version=version)
    before = service.snapshot_session(sid)
    section = _section(client.get(_url(sid)).text)
    assert "潮线旅店" in section and "当前仅回看" in section
    assert "data-adopt-source" not in section
    assert service.snapshot_session(sid) == before


def test_absent_actor_has_no_travel_intent_controls(client: TestClient) -> None:
    from coc_runner.domain.models import ParticipantAttendanceState

    sid = _start(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.participant_attendance["investigator-1"] = ParticipantAttendanceState(
        actor_id="investigator-1", status="absent", absence_reason="离桌", updated_by_operator_id=state.keeper_id,
    )
    state.state_version += 1
    service.repository.save(state, reason="test_places_absence", expected_version=version)
    assert "data-adopt-source" not in _section(client.get(_url(sid)).text)
    assert "data-adopt-source" in _section(client.get(_url(sid, "investigator-2")).text)


def test_protected_roles_live_reading_and_restart_stay_scoped(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'places.sqlite').as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as keeper, _network_client(app) as player, _network_client(app) as stranger:
        sid = _start(keeper)
        _join(player, "investigator-1", sid)
        service = app.state.session_service
        before = service.snapshot_session(sid)

        def forbidden(*args, **kwargs):
            raise AssertionError("Player place reading must not use Keeper data or a provider")

        monkeypatch.setattr(service, "get_keeper_workspace", forbidden)
        monkeypatch.setattr(service, "snapshot_session", forbidden)
        monkeypatch.setattr(app.state.local_llm_service, "generate_assistant", forbidden)
        page = player.get(_url(sid))
        live = player.get(_url(sid) + "/live")
        assert live.status_code == 200 and live.json()["read_only"] is True
        assert _section(live.json()["html"]) == _section(page.text)
        assert "个人地点2" not in page.text and SECRET not in page.text
        assert stranger.get(_url(sid)).status_code == 403
        assert player.get(_url(sid, "investigator-2")).status_code == 403
        with _network_client(create_app(settings)) as resumed:
            _copy_cookies(player, resumed)
            assert _section(resumed.get(_url(sid)).text) == _section(page.text)
            assert resumed.app.state.session_service.snapshot_session(sid) == before


def test_places_escape_titles_summaries_and_drafts_and_keep_empty_state() -> None:
    payload = '</textarea><img src="https://external.invalid/x" onerror="alert(1)">'
    view = {"current_scene": {"scene_id": START, "title": "码头", "summary": "已公开"},
            "scenario": {"scenes": [{"scene_id": INN, "title": payload, "summary": payload}]}}
    html = render_investigator_places(view, can_plan=True)
    assert payload not in html and "&lt;/textarea&gt;" in html
    assert "<img" not in html and "<script" not in html and "<form" not in html
    assert "尚未获知其他地点" in render_investigator_places({})


@pytest.mark.parametrize("scenario", [
    "append", "duplicate", "maxlength", "replace", "missing_target",
    "travel_ready", "travel_unknown", "travel_existing", "travel_reference", "travel_comparison", "travel_length",
    "travel_private_ready", "travel_private_existing", "travel_private_no_privacy",
])
def test_shipped_text_adoption_keeps_travel_intent_local_and_preserves_existing_input(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable for isolated JavaScript behavior tests")
    result = subprocess.run(
        [node, str(Path(__file__).parent / "js" / "investigator_places.test.cjs")],
        input=json.dumps({"script": WEB_APP_SHELL_SCRIPT, "scenario": scenario}),
        capture_output=True, text=True, encoding="utf-8", timeout=15, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
