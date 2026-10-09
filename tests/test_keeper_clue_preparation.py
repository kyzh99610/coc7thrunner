from __future__ import annotations

import json
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest,
    KeeperClueCreateRequest,
    KeeperInvestigatorSceneRequest,
    PlayerActionRequest,
    SessionStatus,
)
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues


TITLE = "电台录音带的时间标记"
TEXT = "录音在第三声钟响之前中断。"
PATH = "Keeper 私有：检查备用接线"
HINT = "Keeper 私有：可从录音盒标签继续追查"


def _prepare(client: TestClient, sid: str, **extra: Any) -> Response:
    return client.post(f"/app/sessions/{sid}/keeper/clues", data={
        "operator_id": clues.KEEPER_ID,
        "expected_state_version": str(clues._snapshot(client, sid)["state_version"]),
        "title": TITLE, "text": TEXT,
        "core_clue_flag": "true", "alternate_paths": PATH,
        "fail_forward_text": HINT, "registration_confirmed": "true",
        **extra,
    })


def _created(snapshot: dict[str, Any]) -> dict[str, Any]:
    return next(clue for clue in snapshot["scenario"]["clues"] if clue["title"] == TITLE)


def _scene(snapshot: dict[str, Any], scene_id: str) -> dict[str, Any]:
    return next(scene for scene in snapshot["scenario"]["scenes"] if scene["scene_id"] == scene_id)


def _assert_no_side_effects(before: dict[str, Any], after: dict[str, Any]) -> None:
    for field in ("current_scene", "investigator_scenes", "character_states", "progress_state",
                  "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert after.get(field) == before.get(field), field
    for field in ("world_time_state", "scene_gate_runtime", "npc_runtime", "objective_runtime"):
        assert after["canonical_state"][field] == before["canonical_state"][field], field
    for scene in before["scenario"]["scenes"]:
        saved = _scene(after, scene["scene_id"])
        assert {k: v for k, v in saved.items() if k != "linked_clue_ids"} == {
            k: v for k, v in scene.items() if k != "linked_clue_ids"
        }
    assert after["scenario"]["clues"][:-1] == before["scenario"]["clues"]


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_prepare_clue_at_unvisited_temporary_place_without_moving_or_revealing(
    client: TestClient, players: int,
) -> None:
    sid = clues._start_session(client, participant_count=players)
    response = client.post(f"/app/sessions/{sid}/keeper/scenes", data={
        "operator_id": clues.KEEPER_ID,
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
        "title": "北岸旧电台", "summary": "远处山坡上有一座熄灯的电台。",
        "phase": "investigation", "creation_confirmed": "true",
    })
    assert response.status_code == 200, response.text
    before = clues._snapshot(client, sid)
    destination = before["scenario"]["scenes"][-1]
    response = _prepare(client, sid, target_scene_id=destination["scene_id"])
    assert response.status_code == 200, response.text
    assert "所在地点：北岸旧电台" in response.text
    after = clues._snapshot(client, sid)
    _assert_no_side_effects(before, after)
    clue = _created(after)
    assert clue["visibility_scope"] == "kp_only" and clue["status"] == "undiscovered"
    assert clue["clue_id"] in _scene(after, destination["scene_id"])["linked_clue_ids"]
    assert clue["clue_id"] not in _scene(after, clues.SCENE_ID)["linked_clue_ids"]
    assert after["timeline"][-1]["structured_payload"]["scene_id"] == destination["scene_id"]
    assert after["timeline"][-1]["visibility_scope"] == "kp_only"
    for index in range(1, players + 1):
        actor = f"investigator-{index}"
        state = json.dumps(clues._view(client, sid, viewer_role="investigator", viewer_id=actor), ensure_ascii=False)
        for path in (f"/app/sessions/{sid}/investigator/{actor}",
                     f"/app/sessions/{sid}/investigator/{actor}/live",
                     f"/app/sessions/{sid}/investigator/{actor}/recap", f"/app/sessions/{sid}"):
            public = client.get(path).text
            for secret in (TITLE, TEXT, PATH, HINT, destination["scene_id"], destination["title"]):
                assert secret not in public and secret not in state


def test_omitted_target_keeps_existing_current_scene_behavior(client: TestClient) -> None:
    sid = clues._start_session(client)
    assert _prepare(client, sid).status_code == 200
    snapshot = clues._snapshot(client, sid)
    assert _created(snapshot)["clue_id"] in _scene(snapshot, clues.SCENE_ID)["linked_clue_ids"]


@pytest.mark.parametrize("status", ["planned", "paused"])
def test_preparation_can_be_done_before_start_or_while_paused(client: TestClient, status: str) -> None:
    sid = clues._start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    session.status = SessionStatus(status)
    expected = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=expected, reason="test_preparation_status")
    before = clues._snapshot(client, sid)
    response = _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID)
    assert response.status_code == 200, response.text
    _assert_no_side_effects(before, clues._snapshot(client, sid))


def test_invalid_target_auth_confirmation_and_stale_requests_are_atomic(client: TestClient) -> None:
    sid = clues._start_session(client)
    before = clues._snapshot(client, sid)
    attempts = [
        {"target_scene_id": "scene.not-in-this-session"},
        {"target_scene_id": clues.FUTURE_SCENE_ID, "operator_id": "investigator-1"},
        {"target_scene_id": clues.FUTURE_SCENE_ID, "registration_confirmed": "false"},
        {"target_scene_id": clues.FUTURE_SCENE_ID, "expected_state_version": before["state_version"] - 1},
        {"target_scene_id": clues.FUTURE_SCENE_ID, "alternate_paths": "", "fail_forward_text": ""},
    ]
    for payload, code in zip(attempts, (400, 403, 400, 409, 400), strict=True):
        response = _prepare(client, sid, **payload)
        assert response.status_code == code, response.text
        assert clues._snapshot(client, sid) == before
    assert _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID).status_code == 200
    after = clues._snapshot(client, sid)
    duplicate = _prepare(client, sid, target_scene_id=clues.SCENE_ID)
    stale = _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID,
                     expected_state_version=before["state_version"], title="另一份副联")
    assert duplicate.status_code == 400 and stale.status_code == 409
    assert clues._snapshot(client, sid) == after


def test_scene_id_from_other_session_cannot_be_used(client: TestClient) -> None:
    first = clues._start_session(client)
    second = clues._start_session(client)
    result = client.post(f"/app/sessions/{second}/keeper/scenes", data={
        "operator_id": clues.KEEPER_ID, "expected_state_version": clues._snapshot(client, second)["state_version"],
        "title": "另一团的电台", "summary": "只属于另一团。", "creation_confirmed": "true",
    })
    assert result.status_code == 200
    foreign_id = clues._snapshot(client, second)["scenario"]["scenes"][-1]["scene_id"]
    before = clues._snapshot(client, first)
    foreign_before = clues._snapshot(client, second)
    assert _prepare(client, first, target_scene_id=foreign_id).status_code == 400
    assert clues._snapshot(client, first) == before
    assert clues._snapshot(client, second) == foreign_before


@pytest.mark.parametrize("bad_id", ["", "   ", "x" * 161])
def test_target_scene_schema_rejects_invalid_identifiers(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        KeeperClueCreateRequest(operator_id="keeper", expected_state_version=1,
                               title=TITLE, text=TEXT, registration_confirmed=True,
                               target_scene_id=bad_id)


def test_target_scene_schema_normalizes_whitespace() -> None:
    request = KeeperClueCreateRequest(operator_id="keeper", expected_state_version=1,
                                     title=TITLE, text=TEXT, registration_confirmed=True,
                                     target_scene_id="  scene.side  ")
    assert request.target_scene_id == "scene.side"


def test_keeper_selector_defaults_to_focus_and_escapes_hidden_destination(client: TestClient) -> None:
    scenario = clues._scenario()
    title = '<img src=x onerror="alert(1)">'
    scenario["scenes"][1]["title"] = title
    sid = clues._start_session(client, scenario=scenario)
    before = clues._snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    form = page.text.split('id="keeper-create-clue"', 1)[1].split("</details>", 1)[0]
    assert 'name="target_scene_id"' in form
    assert f'value="{clues.SCENE_ID}" selected' in form
    assert clues.FUTURE_SCENE_ID in form
    assert title not in form and escape(title) in form
    assert "尚未公开" in form and "不会改变主持地点" in form
    assert clues._snapshot(client, sid) == before
    response = _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID)
    assert response.status_code == 200
    assert title not in response.text and escape(title) in response.text


def test_prepared_clue_survives_restart_and_only_finder_learns_it(client: TestClient) -> None:
    sid = clues._start_session(client, participant_count=4)
    before = clues._snapshot(client, sid)
    assert _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID).status_code == 200
    prepared = clues._snapshot(client, sid)
    clue_id = _created(prepared)["clue_id"]
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert clues._snapshot(resumed, sid) == prepared
        service = resumed.app.state.session_service
        service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
            operator_id=clues.KEEPER_ID, expected_state_version=prepared["state_version"],
            actor_ids=["investigator-1"], target_scene_id=clues.FUTURE_SCENE_ID,
            public_title="钟楼上层", public_summary="地上有一盒录音带。",
            reason="单独上楼核对录音。", transition_confirmed=True, keeper_override_confirmed=True,
        ))
        session = service.repository.get(sid)
        action = service.submit_player_action(sid, PlayerActionRequest(
            actor_id="investigator-1", action_text="我私下核对录音的时间标记。",
            visibility_scope="investigator_private", visible_to=["investigator-1"],
            expected_state_version=session.state_version,
        )).authoritative_action
        clues._use_rolls(resumed, [20])
        receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id="investigator-1", skill_name="侦查", source_player_action_id=action.action_id,
            expected_state_version=service.repository.get(sid).state_version,
        )).authoritative_action
        page = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert f'/clues/{clue_id}/discovery-resolution' in page
        response = resumed.post(f"/sessions/{sid}/keeper/clues/{clue_id}/discovery-resolution", json={
            "operator_id": clues.KEEPER_ID, "expected_state_version": service.repository.get(sid).state_version,
            "source_player_action_id": action.action_id, "rule_check_receipt_action_id": receipt.action_id,
            "outcome": "private_to_investigator", "result_narration": "你核对了录音的时间标记。",
            "resolution_confirmed": True,
        })
        assert response.status_code == 201, response.text
        final = clues._snapshot(resumed, sid)
        assert final["current_scene"] == before["current_scene"]
        assert action.action_id not in inspect_player_turn(service.repository.get(sid)).source_action_ids
        for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
            state = json.dumps(clues._view(resumed, sid, viewer_role="investigator", viewer_id=actor), ensure_ascii=False)
            assert (TEXT in state) == (actor == "investigator-1")
            assert PATH not in state and HINT not in state
        rolled_back = resumed.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]})
        assert rolled_back.status_code == 200, rolled_back.text
        restored = clues._snapshot(resumed, sid)
        assert restored["scenario"] == before["scenario"]
        assert restored["current_scene"] == before["current_scene"]


def test_completed_session_cannot_prepare_more_clues(client: TestClient) -> None:
    sid = clues._start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    session.status = SessionStatus.COMPLETED
    expected = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=expected, reason="test_preparation_status")
    before = clues._snapshot(client, sid)
    assert _prepare(client, sid, target_scene_id=clues.FUTURE_SCENE_ID).status_code == 400
    assert clues._snapshot(client, sid) == before
    assert 'id="keeper-create-clue"' not in client.get(f"/app/sessions/{sid}/keeper").text
