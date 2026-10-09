from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ParticipantAttendanceState, PlayerActionRequest
from coc_runner.domain.npc_last_seen import observe_known_npcs
from coc_runner.main import create_app
from tests.test_keeper_npc_scene_travel import (
    KEEPER_ID, NPC, OTHER, SECRET, PUBLIC_START_ID, PUBLIC_ARCHIVE_ID,
    _setup, _split, _state, _view, _whole,
)
from tests.test_keeper_supervised_scene_transition import (
    PRIVATE_VAULT_ID, PRIVATE_TITLE, PRIVATE_SUMMARY,
)


def _npc(client: TestClient, sid: str, actor: str, npc_id: str = NPC) -> dict:
    return next(item for item in _view(client, sid, actor)["canonical_projection"]["npcs"]
                if item["npc_id"] == npc_id)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_departure_keeps_last_seen_location_without_live_tracking(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    before = _state(client, sid)
    assert _whole(client, sid).status_code == 201
    for i in range(1, count + 1):
        actor = f"investigator-{i}"
        staying = _npc(client, sid, actor, OTHER)
        assert staying["last_seen_scene_title"] == "雾港旅店前厅"
        assert staying["active_scene_id"] is None
        assert staying["last_seen_at"]
        guide = _npc(client, sid, actor)
        assert guide["last_seen_scene_title"] == "港务档案室"
        assert guide["present_in_scene"] is True
        assert (_state(client, sid).canonical_state.npc_last_seen_by_actor[actor][OTHER]
                == before.canonical_state.npc_last_seen_by_actor[actor][OTHER])


def test_split_witnesses_retain_different_last_seen_locations(client: TestClient) -> None:
    sid = _setup(client)
    _split(client, sid, target_scene_id=PRIVATE_VAULT_ID, keeper_override_confirmed=True,
           public_title="海边小室", public_summary="窗外传来潮声。")
    for i in range(1, 5):
        actor = f"investigator-{i}"
        npc = _npc(client, sid, actor)
        assert npc["last_seen_scene_title"] == ("海边小室" if i <= 2 else "雾港旅店前厅")
        text = json.dumps(_view(client, sid, actor), ensure_ascii=False)
        assert ("海边小室" in text) == (i <= 2)
        assert PRIVATE_TITLE not in text and PRIVATE_SUMMARY not in text
        assert PRIVATE_VAULT_ID not in text and SECRET not in text
        assert "npc_last_seen_by_actor" not in text


def test_private_npc_is_not_observed_by_other_investigators(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1"])
    assert _whole(client, sid, accompanying_npc_ids=[], npc_travel_confirmed=False).status_code == 201
    assert _npc(client, sid, "investigator-1")["last_seen_scene_title"] == "雾港旅店前厅"
    assert set(_state(client, sid).canonical_state.npc_last_seen_by_actor) == {"investigator-1"}
    for i in (2, 3, 4):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert NPC not in text and OTHER not in text and SECRET not in text


def test_reading_legacy_save_does_not_guess_remote_history_or_write(client: TestClient) -> None:
    sid = _setup(client)
    assert _whole(client, sid).status_code == 201
    state = _state(client, sid)
    state.canonical_state.npc_last_seen_by_actor.clear()
    expected = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, reason="test_legacy_save", expected_version=expected)
    before = _state(client, sid)
    for _ in range(2):
        assert "last_seen_scene_title" not in _npc(client, sid, "investigator-1", OTHER)
        assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    assert _state(client, sid) == before
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid) == before
        assert "last_seen_scene_title" not in _npc(resumed, sid, "investigator-1", OTHER)


def test_return_restart_and_rollback_preserve_personal_observations(client: TestClient) -> None:
    sid = _setup(client)
    _split(client, sid)
    away = _state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid) == away
        _split(resumed, sid, target_scene_id=PUBLIC_START_ID, keeper_override_confirmed=True,
               accompanying_npc_ids=[], npc_travel_confirmed=False)
        assert _npc(resumed, sid, "investigator-1")["last_seen_scene_title"] == "港务档案室"
        assert _npc(resumed, sid, "investigator-3")["last_seen_scene_title"] == "雾港旅店前厅"
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": away.state_version}).status_code == 200
    assert _state(client, sid).canonical_state.npc_last_seen_by_actor == away.canonical_state.npc_last_seen_by_actor


def test_stale_move_cannot_update_last_seen(client: TestClient) -> None:
    sid = _setup(client)
    stale = _state(client, sid).state_version
    assert _whole(client, sid).status_code == 201
    before = _state(client, sid)
    assert _whole(client, sid, expected_state_version=stale).status_code == 409
    assert _state(client, sid) == before


def test_player_declaration_does_not_refresh_observations_or_world(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=before.state_version,
        action_text="我想追问带路人之前的说法。",
    ))
    assert _state(client, sid).canonical_state == before.canonical_state


@pytest.mark.parametrize("invalid_location", [None, "scene.removed"])
def test_observations_require_valid_presence_and_do_not_mutate_input(client: TestClient, invalid_location: str | None) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    state.canonical_state.npc_last_seen_by_actor.clear()
    state.canonical_state.npc_runtime[NPC].active_scene_id = invalid_location
    state.canonical_state.npc_runtime[OTHER].present_in_scene = False
    before = state.model_dump(mode="json")
    assert observe_known_npcs(state) == {}
    assert state.model_dump(mode="json") == before


def test_absent_investigator_does_not_gain_new_observation(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    state.canonical_state.npc_last_seen_by_actor.clear()
    state.participant_attendance["investigator-4"] = ParticipantAttendanceState(
        actor_id="investigator-4", status="absent", absence_reason="离桌", updated_by_operator_id=KEEPER_ID,
    )
    result = observe_known_npcs(state)
    assert set(result) == {"investigator-1", "investigator-2", "investigator-3"}


def test_hidden_scene_uses_only_player_safe_title(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    state.current_scene.scene_id = PRIVATE_VAULT_ID
    state.current_scene.title = PRIVATE_TITLE
    state.current_scene.summary = PRIVATE_SUMMARY
    state.canonical_state.npc_runtime[NPC].active_scene_id = PRIVATE_VAULT_ID
    observations = observe_known_npcs(state)
    assert observations["investigator-1"][NPC].scene_title == "当前地点"
    assert PRIVATE_TITLE not in json.dumps({actor: {key: item.model_dump(mode="json") for key, item in items.items()}
                                            for actor, items in observations.items()}, ensure_ascii=False)


def test_player_npc_card_escapes_historical_location_and_explains_uncertainty() -> None:
    from coc_runner.api.routes.web_app import _render_investigator_known_npcs

    html = _render_investigator_known_npcs({"canonical_projection": {"npcs": [{
        "npc_id": NPC, "name": "带路人", "known_to_investigators": True, "present_in_scene": False,
        "last_seen_scene_title": '<img src=x onerror="alert(1)">',
    }]}})
    assert "你上次见于" in html and "不是人物的实时位置" in html
    assert "<img" not in html and "&lt;img" in html
