from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.canonical_state import NpcCombatStatus
from coc_runner.domain.models import KeeperNpcDialogueResolutionRequest, PlayerActionRequest, StartChaseRequest
from coc_runner.main import create_app
from tests.test_keeper_npc_scene_travel import (
    KEEPER_ID, NPC, OTHER, SECRET, PUBLIC_START_ID, PUBLIC_ARCHIVE_ID,
    _setup, _split, _state, _view, _whole,
)


def _npc_view(client: TestClient, sid: str, npc_id: str, actor: str = "investigator-1") -> dict:
    return next(npc for npc in _view(client, sid, actor)["canonical_projection"]["npcs"] if npc["npc_id"] == npc_id)


def _return(client: TestClient, sid: str):
    return _whole(client, sid, target_scene_id=PUBLIC_START_ID, keeper_override_confirmed=True,
                  accompanying_npc_ids=[], npc_travel_confirmed=False, reason="回到前厅继续核对证言。")


def _answer(client: TestClient, sid: str, text: str) -> None:
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我向留守人核对刚才的说法。",
    )).authoritative_action
    service.resolve_keeper_npc_dialogue(sid, OTHER, KeeperNpcDialogueResolutionRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
        source_player_action_id=source.action_id, kind="statement", text=text, dialogue_confirmed=True,
    ))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_npcs_wait_at_their_own_location_and_can_be_questioned_on_return(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    _answer(client, sid, "留守人说昨晚收到一份未签名的送货单。")
    before = _state(client, sid)
    assert _whole(client, sid).status_code == 201
    away = _state(client, sid)
    assert away.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    remote = _npc_view(client, sid, OTHER)
    assert remote["present_in_scene"] is False
    assert remote["active_scene_id"] is None
    assert remote["stance"] == "当前地点尚未确认"
    assert remote.get("combat_status") is None
    assert not remote.get("combat_capable", False)
    assert away.npc_conversations == before.npc_conversations
    assert _return(client, sid).status_code == 201
    returned = _state(client, sid)
    assert returned.canonical_state.npc_runtime == away.canonical_state.npc_runtime
    assert returned.character_states == away.character_states
    assert returned.npc_conversations == before.npc_conversations
    for i in range(1, count + 1):
        assert _npc_view(client, sid, OTHER, f"investigator-{i}")["present_in_scene"] is True
        assert _npc_view(client, sid, NPC, f"investigator-{i}")["present_in_scene"] is False
    _answer(client, sid, "他仍保留着那张送货单，愿意再次核对。")
    assert len(_state(client, sid).npc_conversations) == len(before.npc_conversations) + 1
    visible = json.dumps(_view(client, sid, "investigator-1"), ensure_ascii=False)
    assert "未签名的送货单" in visible and "愿意再次核对" in visible
    assert SECRET not in visible


def test_split_then_whole_party_merge_does_not_erase_staying_npc(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    _split(client, sid)
    assert _whole(client, sid, accompanying_npc_ids=[], npc_travel_confirmed=False).status_code == 201
    merged = _state(client, sid)
    assert merged.investigator_scenes == {}
    assert merged.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is False
    assert _return(client, sid).status_code == 201
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is True


def test_return_does_not_broaden_private_npc_knowledge(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1"])
    assert _whole(client, sid, accompanying_npc_ids=[], npc_travel_confirmed=False).status_code == 201
    assert _return(client, sid).status_code == 201
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is True
    for i in (2, 3, 4):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert OTHER not in text and NPC not in text and SECRET not in text
    assert _state(client, sid).canonical_state.npc_runtime[OTHER].visible_to == ["investigator-1"]


def test_departed_npc_is_not_reintroduced_or_healed_by_return(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    npc = state.canonical_state.npc_runtime[OTHER]
    npc.combat_capable = True
    npc.max_hit_points = 10
    npc.current_hit_points = 0
    npc.combat_status = NpcCombatStatus.DEFEATED
    expected_version = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, reason="test_seed_injury", expected_version=expected_version)
    departed = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER_ID, "expected_state_version": state.state_version,
        "narration_text": "留守人已被送往休养。", "narration_confirmed": True,
        "npc_outcome": {"npc_id": OTHER, "stance": "休养中", "present_in_current_scene": False, "update_confirmed": True},
    })
    assert departed.status_code == 201, departed.text
    before = _state(client, sid).canonical_state.npc_runtime[OTHER]
    assert _whole(client, sid).status_code == 201
    assert _return(client, sid).status_code == 201
    after = _state(client, sid).canonical_state.npc_runtime[OTHER]
    assert after == before
    assert not after.present_in_scene and after.active_scene_id is None
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is False


def test_offsite_npc_cannot_reply_and_rejected_request_is_unchanged(client: TestClient) -> None:
    sid = _setup(client)
    assert _whole(client, sid).status_code == 201
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我想继续追问前厅的留守人。",
    )).authoritative_action
    before = _state(client, sid)
    with pytest.raises(ValueError):
        service.resolve_keeper_npc_dialogue(sid, OTHER, KeeperNpcDialogueResolutionRequest(
            operator_id=KEEPER_ID, expected_state_version=before.state_version,
            source_player_action_id=source.action_id, kind="statement", text="异地回答不应成立。", dialogue_confirmed=True,
        ))
    assert _state(client, sid) == before


def test_repeated_views_restart_and_rollback_preserve_placements_without_extra_writes(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    assert _whole(client, sid).status_code == 201
    away = _state(client, sid)
    for _ in range(3):
        assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
        assert _npc_view(client, sid, OTHER)["present_in_scene"] is False
    assert _state(client, sid) == away
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid) == away
        assert _return(resumed, sid).status_code == 201
        assert _npc_view(resumed, sid, OTHER)["present_in_scene"] is True
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = _state(client, sid)
    assert restored.current_scene == before.current_scene
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime


@pytest.mark.parametrize("location", [None, "scene.removed"])
def test_missing_npc_placement_is_not_guessed_on_load_or_return(client: TestClient, location: str | None) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = _state(client, sid)
    state.canonical_state.npc_runtime[OTHER].active_scene_id = location
    expected_version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason="test_seed_unknown_placement", expected_version=expected_version)
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is False
    assert _whole(client, sid).status_code == 201
    assert _return(client, sid).status_code == 201
    assert _npc_view(client, sid, OTHER)["present_in_scene"] is False
    assert _state(client, sid).canonical_state.npc_runtime[OTHER].active_scene_id is None


def test_travel_form_explains_staying_placement_and_escapes_location(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _render_keeper_npc_travel_controls

    sid = _setup(client)
    snapshot = _state(client, sid).model_dump(mode="json")
    snapshot["scenario"]["scenes"][0]["title"] = '<script>alert("location")</script>'
    html = _render_keeper_npc_travel_controls(snapshot)
    assert "未选人物保留原地点" in html
    assert "返回该地点可继续互动" in html
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_chase_cannot_pull_known_offsite_npc_into_whole_party_scene(client: TestClient) -> None:
    sid = _setup(client)
    assert _whole(client, sid).status_code == 201
    before = _state(client, sid)
    with pytest.raises(ValueError, match="NPC 不在主持人当前场景"):
        client.app.state.session_service.start_chase_context(sid, StartChaseRequest(
            operator_id=KEEPER_ID, expected_state_version=before.state_version,
            quarry_id=OTHER, quarry_movement_rate=7, pursuer_actor_ids=["investigator-1"],
            starting_lead=5, escape_threshold=8, obstacle_label="门前湿滑台阶", max_rounds=2,
        ))
    assert _state(client, sid) == before


def test_demo_draft_does_not_relocate_existing_offsite_npc(client: TestClient) -> None:
    from coc_runner.application.demo_play_loop import build_fog_harbor_demo_turn_draft
    from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
    from tests.helpers import make_participant

    response = client.post("/sessions/start", json={
        "keeper_name": "KP", "keeper_id": KEEPER_ID, "scenario": fog_harbor_bells_payload(),
        "participants": [make_participant("investigator-1", "调查员1")],
    })
    assert response.status_code == 201
    sid = response.json()["session_id"]
    assert client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active",
    }).status_code == 200
    service = client.app.state.session_service
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我核对阿岚留下的短信。",
    ))
    state = _state(client, sid)
    npc = state.canonical_state.npc_runtime["npc.fog_harbor.alan"]
    npc.active_scene_id = "scene.fog_harbor_inn"
    npc.present_in_scene = True
    npc.known_to_investigators = True
    before = state.model_dump(mode="json")
    draft = build_fog_harbor_demo_turn_draft(state)
    assert draft.clue_id == "clue.fog_harbor_unsent_message"
    assert draft.npc_id is None
    assert not draft.request.effects.npc_state_effects
    assert "public_npc_claim" not in draft.request.structured_action
    assert state.model_dump(mode="json") == before
