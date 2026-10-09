from __future__ import annotations

import json
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.domain.investigator_location import scene_event_audience
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest,
    KeeperNpcCreateRequest,
    KeeperSceneFocusRequest,
    SessionStatus,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_npc_state import (
    ARCHIVE_SCENE_ID,
    KEEPER_ID,
    OPENING_SCENE_ID,
    _investigator_state,
    _scenario,
    _start_session,
    _update,
)
from tests.test_session_import import _get_snapshot


NAME = "旧电台值班员"
MOTIVE = "私密动机：找回失踪同事的录音"
FEAR = "私密顾虑：被发现毁掉值班簿"
NOTE = "值班员打开录音盒，请你们核对日期。"


def _prepare(client: TestClient, sid: str, **extra: Any) -> Response:
    return client.post(f"/app/sessions/{sid}/keeper/npcs", data={
        "operator_id": KEEPER_ID,
        "expected_state_version": _get_snapshot(client, sid)["state_version"],
        "name": NAME, "role": "夜班值守", "initial_attitude": "戒备",
        "keeper_motivation": MOTIVE, "keeper_fear": FEAR,
        "registration_confirmed": "true", **extra,
    })


def _created(snapshot: dict[str, Any]) -> dict[str, Any]:
    return next(npc for npc in snapshot["scenario"]["npcs"] if npc["name"] == NAME)


def _assert_unchanged_world(before: dict[str, Any], after: dict[str, Any]) -> None:
    for field in ("current_scene", "investigator_scenes", "character_states", "progress_state",
                  "draft_actions", "reviewed_actions", "authoritative_actions"):
        if field == "progress_state":
            old = {key: value for key, value in before[field].items() if key != "npc_attitudes"}
            new = {key: value for key, value in after[field].items() if key != "npc_attitudes"}
            assert old == new
            for npc_id, attitude in before[field]["npc_attitudes"].items():
                assert after[field]["npc_attitudes"][npc_id] == attitude
        else:
            assert before.get(field) == after.get(field), field
    for field in ("scene_gate_runtime", "world_time_state", "objective_runtime", "clue_runtime"):
        assert before["canonical_state"][field] == after["canonical_state"][field], field
    assert before["scenario"]["scenes"] == after["scenario"]["scenes"]
    assert before["scenario"]["clues"] == after["scenario"]["clues"]
    assert before["scenario"]["npcs"] == after["scenario"]["npcs"][:-1]
    for npc_id, runtime in before["canonical_state"]["npc_runtime"].items():
        assert after["canonical_state"]["npc_runtime"][npc_id] == runtime


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("status", ["planned", "active", "paused"])
def test_prepare_hidden_npc_at_unvisited_place_without_moving_or_revealing(
    client: TestClient, players: int, status: str,
) -> None:
    sid = _start_session(client, participant_count=players)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    if session.status.value != status:
        old_version = session.state_version
        session.status = SessionStatus(status)
        session.state_version += 1
        service.repository.save(session, expected_version=old_version, reason="test_preparation_lifecycle")
    created = client.post(f"/app/sessions/{sid}/keeper/scenes", data={
        "operator_id": KEEPER_ID, "expected_state_version": _get_snapshot(client, sid)["state_version"],
        "title": "北岸旧电台", "summary": "山坡上有一座熄灯的电台。", "creation_confirmed": "true",
    })
    assert created.status_code == 200, created.text
    before = _get_snapshot(client, sid)
    target = before["scenario"]["scenes"][-1]
    response = _prepare(client, sid, target_scene_id=target["scene_id"])
    assert response.status_code == 200, response.text
    assert "所在地点：北岸旧电台" in response.text
    after = _get_snapshot(client, sid)
    _assert_unchanged_world(before, after)
    npc = _created(after)
    runtime = after["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["active_scene_id"] == target["scene_id"]
    assert runtime["present_in_scene"] is True
    assert runtime["known_to_investigators"] is False
    assert runtime["visibility_scope"] == "kp_only"
    assert runtime["visible_to"] == []
    assert after["timeline"][-1]["visibility_scope"] == "kp_only"
    assert after["timeline"][-1]["structured_payload"]["scene_id"] == target["scene_id"]
    for index in range(1, players + 1):
        actor = f"investigator-{index}"
        state = json.dumps(_investigator_state(client, sid, actor), ensure_ascii=False)
        for path in (f"/app/sessions/{sid}/investigator/{actor}",
                     f"/app/sessions/{sid}/investigator/{actor}/live",
                     f"/app/sessions/{sid}/investigator/{actor}/recap", f"/app/sessions/{sid}"):
            page = client.get(path).text
            for secret in (NAME, MOTIVE, FEAR, target["scene_id"], target["title"]):
                assert secret not in state and secret not in page
        assert npc["npc_id"] not in after["canonical_state"].get("npc_last_seen_by_actor", {}).get(actor, {})


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_introduce_at_another_groups_place_without_changing_focus(
    client: TestClient, players: int,
) -> None:
    sid = _start_session(client, participant_count=players)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=_get_snapshot(client, sid)["state_version"],
        actor_ids=["investigator-1"], target_scene_id=ARCHIVE_SCENE_ID,
        reason="去档案室询问值班员", transition_confirmed=True,
    ))
    before = _get_snapshot(client, sid)
    response = _prepare(client, sid, target_scene_id=ARCHIVE_SCENE_ID,
                        introduce_now="true", introduction_confirmed="true", public_note=NOTE)
    assert response.status_code == 200, response.text
    after = _get_snapshot(client, sid)
    _assert_unchanged_world(before, after)
    assert after["current_scene"]["scene_id"] == OPENING_SCENE_ID
    npc = _created(after)
    runtime = after["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["active_scene_id"] == ARCHIVE_SCENE_ID
    assert runtime["visibility_scope"] == ("public" if players == 1 else "shared_subset")
    assert runtime["visible_to"] == ([] if players == 1 else ["investigator-1"])
    event = after["timeline"][-1]
    assert "scene_id" not in event["structured_payload"]
    assert event["visible_to"] == runtime["visible_to"]
    for index in range(1, players + 1):
        actor = f"investigator-{index}"
        state = json.dumps(_investigator_state(client, sid, actor), ensure_ascii=False)
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        assert (NAME in state) == (index == 1)
        assert (NOTE in state) == (index == 1)
        assert (NAME in page) == (index == 1)
        assert MOTIVE not in state and FEAR not in state
        assert MOTIVE not in page and FEAR not in page
    observations = after["canonical_state"]["npc_last_seen_by_actor"]
    assert observations["investigator-1"][npc["npc_id"]]["scene_title"] == "港务档案室"
    for index in range(2, players + 1):
        assert npc["npc_id"] not in observations.get(f"investigator-{index}", {})


def test_invalid_preparation_and_introduction_are_atomic(client: TestClient) -> None:
    sid = _start_session(client)
    before = _get_snapshot(client, sid)
    cases = [
        ({"target_scene_id": "scene.unknown"}, 400),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "operator_id": "investigator-1"}, 403),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "registration_confirmed": "false"}, 400),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "expected_state_version": before["state_version"] - 1}, 409),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "introduce_now": "true", "public_note": NOTE}, 400),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "introduce_now": "true",
          "introduction_confirmed": "true", "public_note": NOTE}, 400),
        ({"target_scene_id": ARCHIVE_SCENE_ID, "public_note": NOTE}, 400),
    ]
    for payload, status in cases:
        response = _prepare(client, sid, **payload)
        assert response.status_code == status, response.text
        assert _get_snapshot(client, sid) == before
    assert _prepare(client, sid, target_scene_id=ARCHIVE_SCENE_ID).status_code == 200
    after = _get_snapshot(client, sid)
    assert _prepare(client, sid, target_scene_id=OPENING_SCENE_ID).status_code == 400
    assert _prepare(client, sid, target_scene_id=ARCHIVE_SCENE_ID,
                    name="另一位", expected_state_version=before["state_version"]).status_code == 409
    assert _get_snapshot(client, sid) == after


def test_other_sessions_place_is_not_a_valid_target(client: TestClient) -> None:
    first = _start_session(client)
    second = _start_session(client)
    response = client.post(f"/app/sessions/{second}/keeper/scenes", data={
        "operator_id": KEEPER_ID, "expected_state_version": _get_snapshot(client, second)["state_version"],
        "title": "另一团的电台", "summary": "只有另一团知道。", "creation_confirmed": "true",
    })
    assert response.status_code == 200
    other = _get_snapshot(client, second)
    before = _get_snapshot(client, first)
    assert _prepare(client, first, target_scene_id=other["scenario"]["scenes"][-1]["scene_id"]).status_code == 400
    assert _get_snapshot(client, first) == before
    assert _get_snapshot(client, second) == other


def test_prepared_npc_survives_restart_can_be_introduced_and_rolled_back(client: TestClient) -> None:
    sid = _start_session(client, participant_count=3)
    before = _get_snapshot(client, sid)
    assert _prepare(client, sid, target_scene_id=ARCHIVE_SCENE_ID).status_code == 200
    prepared = _get_snapshot(client, sid)
    npc_id = _created(prepared)["npc_id"]
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _get_snapshot(restarted, sid) == prepared
        service = restarted.app.state.session_service
        service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID, expected_state_version=prepared["state_version"],
            actor_ids=["investigator-1"], target_scene_id=ARCHIVE_SCENE_ID,
            reason="前往档案室", transition_confirmed=True,
        ))
        service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
            operator_id=KEEPER_ID, expected_state_version=_get_snapshot(restarted, sid)["state_version"],
            actor_id="investigator-1", focus_confirmed=True,
        ))
        updated = _update(restarted, sid, npc_id=npc_id,
                          expected_state_version=_get_snapshot(restarted, sid)["state_version"], public_note=NOTE)
        assert updated.status_code == 201, updated.text
        for actor in ("investigator-1", "investigator-2", "investigator-3"):
            state = json.dumps(_investigator_state(restarted, sid, actor), ensure_ascii=False)
            assert (NAME in state) == (actor == "investigator-1")
            assert MOTIVE not in state and FEAR not in state
        response = restarted.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]})
        assert response.status_code == 200, response.text
        final = _get_snapshot(restarted, sid)
        assert final["scenario"] == before["scenario"]
        assert final["current_scene"] == before["current_scene"]
        assert npc_id not in final["canonical_state"]["npc_runtime"]


def test_planned_preparation_does_not_allow_introduction_and_completed_rejects_all(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    for status in (SessionStatus.PLANNED, SessionStatus.COMPLETED):
        session = service.repository.get(sid)
        expected = session.state_version
        session.status = status
        session.state_version += 1
        service.repository.save(session, expected_version=expected, reason="test_preparation_status")
        before = _get_snapshot(client, sid)
        response = _prepare(client, sid, introduce_now="true", introduction_confirmed="true", public_note=NOTE)
        assert response.status_code == 400, response.text
        if status == SessionStatus.COMPLETED:
            assert _prepare(client, sid).status_code == 400
            assert 'id="keeper-create-npc"' not in client.get(f"/app/sessions/{sid}/keeper").text
        else:
            assert 'id="keeper-create-npc"' in client.get(f"/app/sessions/{sid}/keeper").text
        assert _get_snapshot(client, sid) == before


def test_selector_escapes_target_and_omitted_target_preserves_current_place(client: TestClient) -> None:
    scenario = _scenario()
    title = '<img src=x onerror="alert(1)">'
    scenario["scenes"][1]["title"] = title
    sid = _start_session(client, scenario=scenario)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    form = page.split('id="keeper-create-npc"', 1)[1].split("</details>", 1)[0]
    assert 'name="target_scene_id"' in form
    assert f'value="{OPENING_SCENE_ID}" selected' in form
    assert escape(title) in form and title not in form
    assert "不会切换主持视角" in form
    assert _prepare(client, sid).status_code == 200
    after = _get_snapshot(client, sid)
    assert after["canonical_state"]["npc_runtime"][_created(after)["npc_id"]]["active_scene_id"] == OPENING_SCENE_ID


@pytest.mark.parametrize("target", ["", "  ", "x" * 161])
def test_invalid_target_schema_rejected(target: str) -> None:
    with pytest.raises(ValidationError):
        KeeperNpcCreateRequest(operator_id=KEEPER_ID, expected_state_version=1,
                               name=NAME, role="值班员", initial_attitude="戒备",
                               keeper_motivation=MOTIVE, registration_confirmed=True, target_scene_id=target)


def test_scene_audience_can_target_off_focus_and_keeps_legacy_default(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=_get_snapshot(client, sid)["state_version"],
        actor_ids=["investigator-1"], target_scene_id=ARCHIVE_SCENE_ID,
        reason="分头查阅", transition_confirmed=True,
    ))
    session = service.repository.get(sid)
    assert scene_event_audience(session)["visible_to"] == ["investigator-2"]
    assert scene_event_audience(session, scene_id=ARCHIVE_SCENE_ID)["visible_to"] == ["investigator-1"]
    assert scene_event_audience(session, scene_id="scene.empty")["visibility_scope"] == "kp_only"


def test_off_focus_private_place_and_later_arrival_do_not_broaden_introduction(client: TestClient) -> None:
    scenario = _scenario()
    target = scenario["scenes"][1]
    target.update(title="私密电台真名", summary="Keeper 隐藏真相", visibility_scope="kp_only", revealed=False)
    sid = _start_session(client, participant_count=4, scenario=scenario)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=_get_snapshot(client, sid)["state_version"],
        actor_ids=["investigator-1"], target_scene_id=ARCHIVE_SCENE_ID,
        public_title="山坡旧电台", public_summary="门口亮着一盏灯。",
        reason="私下前往电台", transition_confirmed=True, keeper_override_confirmed=True,
    ))
    introduced = _prepare(client, sid, target_scene_id=ARCHIVE_SCENE_ID,
                          introduce_now="true", introduction_confirmed="true", public_note=NOTE)
    assert introduced.status_code == 200, introduced.text
    before_arrival = _get_snapshot(client, sid)
    npc_id = _created(before_arrival)["npc_id"]
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=before_arrival["state_version"],
        actor_ids=["investigator-2"], target_scene_id=ARCHIVE_SCENE_ID,
        public_title="山坡旧电台", public_summary="门口亮着一盏灯。",
        reason="后来才赶到电台", transition_confirmed=True, keeper_override_confirmed=True,
    ))
    after = _get_snapshot(client, sid)
    assert after["current_scene"]["scene_id"] == OPENING_SCENE_ID
    runtime = after["canonical_state"]["npc_runtime"][npc_id]
    assert runtime["visible_to"] == ["investigator-1"]
    assert runtime == before_arrival["canonical_state"]["npc_runtime"][npc_id]
    for index in range(1, 5):
        state = json.dumps(_investigator_state(client, sid, f"investigator-{index}"), ensure_ascii=False)
        assert (NAME in state) == (index == 1)
        assert (NOTE in state) == (index == 1)
        for secret in (MOTIVE, FEAR, "私密电台真名", "Keeper 隐藏真相", ARCHIVE_SCENE_ID):
            assert secret not in state
    public_recap = client.get(f"/app/sessions/{sid}/recap").text.split(
        'id="session-public-recap"', 1
    )[1].split("</section>", 1)[0]
    assert NAME not in public_recap and NOTE not in public_recap


def test_target_scene_schema_trims_whitespace() -> None:
    request = KeeperNpcCreateRequest(operator_id=KEEPER_ID, expected_state_version=1,
                                    name=NAME, role="值班员", initial_attitude="戒备",
                                    keeper_motivation=MOTIVE, registration_confirmed=True,
                                    target_scene_id="  scene.archive  ")
    assert request.target_scene_id == "scene.archive"
