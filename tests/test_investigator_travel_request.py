from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus, CanonicalSceneStatus
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.investigator_travel_request import TRAVEL_REQUEST_KEY
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_scene_transition import (
    KEEPER_ID, PRIVATE_VAULT_ID, PUBLIC_ARCHIVE_ID, PUBLIC_START_ID, _scenario,
)
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TRAVEL_TEXT = "我想独自查看那处有潮水声的记录，先问看守能否同行。"
ARRIVAL_TEXT = "看守同意后，你独自抵达档案室。"


def state(client: TestClient, sid: str) -> SessionState:
    found = client.app.state.session_service.repository.get(sid)
    assert found is not None
    return found


def start(client: TestClient, *, count: int = 4) -> SessionState:
    scenario = _scenario()
    scenario["scenes"][1]["known_to_actor_ids"] = ["investigator-1"]
    response = client.post("/sessions/start", json={
        "keeper_name": "Keeper", "keeper_id": KEEPER_ID, "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, count + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    response = client.post(f"/playtest/sessions/{sid}/keeper/lifecycle",
                           data={"operator_id": KEEPER_ID, "target_status": "active"})
    assert response.status_code == 200, response.text
    return state(client, sid)


def view(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def choose(client: TestClient, initial: SessionState, *, actor: str = "investigator-1", **fields: Any):
    sid = initial.session_id
    with _network_client(client.app) as player:
        join = f"/app/sessions/{sid}/join"
        assert player.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, actor)
        assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        return player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": initial.state_version, "action_text": TRAVEL_TEXT,
            "travel_destination_scene_id": PUBLIC_ARCHIVE_ID, "private_action": "false",
            "keep_action_draft": "true", **fields,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def approve(client: TestClient, pending: SessionState, source_id: str, **fields: Any):
    return client.post(f"/app/sessions/{pending.session_id}/keeper/investigator-movement", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        "move_actor__investigator-1": "true", "target_scene_id": PUBLIC_ARCHIVE_ID,
        f"resolve_player_action__{source_id}": "true", "transition_confirmed": "true",
        "reason": ARRIVAL_TEXT, **fields,
    }, follow_redirects=False)


def confirm(client: TestClient, pending: SessionState, source_id: str, **fields: Any):
    return client.post(f"/app/sessions/{pending.session_id}/keeper/travel-request/confirm", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        "source_player_action_id": source_id, "transition_confirmed": "true", "reason": ARRIVAL_TEXT,
        **fields,
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


@pytest.mark.parametrize("count", [1, 4])
def test_player_chooses_a_known_location_and_keeper_moves_only_the_requester(client: TestClient, count: int) -> None:
    initial = start(client, count=count)
    sid = initial.session_id
    base = f"/app/sessions/{sid}"
    page = client.get(base + "/investigator/investigator-1").text
    assert "请求前往已知地点" in page
    assert PUBLIC_ARCHIVE_ID in page and PRIVATE_VAULT_ID not in page
    if count > 1:
        peer = client.get(base + "/investigator/investigator-2").text
        assert PUBLIC_ARCHIVE_ID not in peer and "港务档案室" not in peer

    submitted = choose(client, initial)
    assert submitted.status_code == 303, submitted.text
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    assert source.structured_action[TRAVEL_REQUEST_KEY] == {
        "destination_scene_id": PUBLIC_ARCHIVE_ID, "destination_title": "港务档案室",
    }
    assert source.visible_to == ["investigator-1"]
    assert pending.current_scene == initial.current_scene
    assert pending.investigator_scenes == initial.investigator_scenes
    assert pending.canonical_state == initial.canonical_state
    assert pending.progress_state == initial.progress_state
    assert pending.character_states == initial.character_states
    assert not source.applied_effects and not source.applied_beat_transitions
    assert not pending.draft_actions
    own = client.get(base + "/investigator/investigator-1").text
    assert "请求前往：<strong>港务档案室</strong>" in own and "仍在原地点" in own
    if count > 1:
        for other in range(2, count + 1):
            projection = view(client, sid, f"investigator-{other}")
            assert all(secret not in projection for secret in (TRAVEL_TEXT, TRAVEL_REQUEST_KEY, PUBLIC_ARCHIVE_ID))
    assert choose(client, initial).status_code == 409
    assert state(client, sid) == pending

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == pending
        keeper = reopened.get(base + "/keeper").text
        assert "调查员1 请求前往 港务档案室" in keeper
        assert "确认按请求抵达" in keeper and TRAVEL_TEXT in keeper
        wrong = approve(reopened, pending, source.action_id, target_scene_id=PUBLIC_START_ID)
        assert wrong.status_code == 400 and "与调查员的请求不一致" in wrong.text
        assert confirm(reopened, pending, source.action_id, transition_confirmed="false").status_code == 400
        assert confirm(reopened, pending, source.action_id, target_scene_id=PRIVATE_VAULT_ID).status_code == 400
        assert state(reopened, sid) == pending
        result = confirm(reopened, pending, source.action_id)
        assert result.status_code == 303, result.text
        accepted = state(reopened, sid)
        assert not inspect_player_turn(accepted).source_actions
        assert investigator_scene(accepted, "investigator-1").scene_id == PUBLIC_ARCHIVE_ID
        assert accepted.current_scene == initial.current_scene
        assert ARRIVAL_TEXT in view(reopened, sid, "investigator-1")
        for other in range(2, count + 1):
            actor = f"investigator-{other}"
            assert investigator_scene(accepted, actor).scene_id == PUBLIC_START_ID
            assert ARRIVAL_TEXT not in view(reopened, sid, actor)
        assert confirm(reopened, pending, source.action_id).status_code == 409
        assert confirm(reopened, accepted, source.action_id).status_code == 409
        assert state(reopened, sid) == accepted


def test_unknown_hidden_and_other_investigators_destinations_do_not_leave_evidence(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    for actor, destination in (
        ("investigator-1", PRIVATE_VAULT_ID), ("investigator-1", "scene.missing"),
        ("investigator-1", PUBLIC_START_ID), ("investigator-2", PUBLIC_ARCHIVE_ID),
    ):
        rejected = choose(client, initial, actor=actor, travel_destination_scene_id=destination)
        assert rejected.status_code == 400 and "只能选择自己已知" in rejected.text, rejected.text
        assert "绝密潮汐祭坛" not in rejected.text
        if actor == "investigator-2":
            assert "港务档案室" not in rejected.text
        assert state(client, sid) == initial
    forged = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-1", "action_text": TRAVEL_TEXT,
        "structured_action": {"type": "free_text_action", TRAVEL_REQUEST_KEY: {
            "destination_scene_id": PRIVATE_VAULT_ID, "destination_title": "伪造名称",
        }},
    })
    assert forged.status_code == 400 and "不能由请求改写" in forged.text
    assert state(client, sid) == initial


def test_keeper_cannot_submit_a_travel_request_in_a_players_name(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    with _network_client(client.app) as keeper:
        join = f"/app/sessions/{sid}/join"
        assert keeper.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, "keeper")
        assert keeper.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        investigator = f"/app/sessions/{sid}/investigator/investigator-1"
        assert keeper.get(investigator).status_code == 200
        denied = keeper.post(investigator + "/action", data={
            "action_text": TRAVEL_TEXT, "expected_state_version": initial.state_version,
            "travel_destination_scene_id": PUBLIC_ARCHIVE_ID,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403 and "只能由调查员本人提交" in denied.text
        denied = keeper.post(f"/sessions/{sid}/player-action", json={
            "actor_id": "investigator-1", "action_text": TRAVEL_TEXT,
            "expected_state_version": initial.state_version, "travel_destination_scene_id": PUBLIC_ARCHIVE_ID,
        }, headers={"origin": LOCAL_ORIGIN})
        assert denied.status_code == 403
    assert state(client, sid) == initial


def test_forged_keeper_form_is_rejected_for_protected_investigator(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    access = client.app.state.session_role_access
    assert access.is_protected(sid)
    with _network_client(client.app) as investigator:
        join = f"/app/sessions/{sid}/join"
        assert investigator.get(join).status_code == 200
        assert investigator.post(join, data={"code": access.code_for(sid, "investigator-1")},
                                 headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        rejected = confirm(investigator, pending, source.action_id)
        assert rejected.status_code == 403, rejected.text
    assert state(client, sid) == pending


def test_locked_destination_cannot_be_opened_by_confirming_a_travel_request(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    pending.canonical_state.scene_gate_runtime[PUBLIC_ARCHIVE_ID].status = CanonicalSceneGateStatus.LOCKED
    pending.canonical_state.scene_runtime[PUBLIC_ARCHIVE_ID].status = CanonicalSceneStatus.LOCKED
    pending.canonical_state.available_scene_gate_refs.remove(PUBLIC_ARCHIVE_ID)
    pending.progress_state.revealed_scene_refs = [
        scene_id for scene_id in pending.progress_state.revealed_scene_refs if scene_id != PUBLIC_ARCHIVE_ID
    ]
    pending.scenario.scenes[1].revealed = False
    version = pending.state_version
    pending.state_version += 1
    client.app.state.session_service.repository.save(pending, reason="test_lock", expected_version=version)
    locked = state(client, sid)
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "暂不能按原请求直接抵达" in keeper and "确认按请求抵达" not in keeper
    assert confirm(client, locked, source.action_id).status_code == 409
    assert state(client, sid) == locked


def test_withdrawn_request_does_not_move_the_investigator(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    with _network_client(client.app) as investigator:
        join = f"/app/sessions/{sid}/join"
        assert investigator.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, "investigator-1")
        assert investigator.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                                 follow_redirects=False).status_code == 303
        withdrawn = investigator.post(f"/app/sessions/{sid}/investigator/investigator-1/action/withdraw", data={
            "source_player_action_id": source.action_id, "expected_state_version": pending.state_version,
            "reason": "我决定先留在前厅听完报告。", "withdrawal_confirmed": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert withdrawn.status_code == 303, withdrawn.status_code
    after = state(client, sid)
    assert after.investigator_scenes == initial.investigator_scenes
    assert not inspect_player_turn(after).source_actions
    assert confirm(client, after, source.action_id).status_code == 409
    assert state(client, sid) == after


def test_failed_travel_preserves_private_text_without_reselecting_destination(client: TestClient) -> None:
    initial = start(client)
    response = choose(client, initial, travel_destination_scene_id=PRIVATE_VAULT_ID)
    assert response.status_code == 400
    assert TRAVEL_TEXT in response.text
    assert 'data-live-draft-private="true"' in response.text
    assert 'name="private_action" value="true" checked' in response.text
    assert PRIVATE_VAULT_ID not in response.text
    assert state(client, initial.session_id) == initial
