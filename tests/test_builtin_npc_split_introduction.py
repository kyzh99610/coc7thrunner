from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import KeeperInvestigatorSceneRequest
from coc_runner.main import create_app
from tests.test_midnight_archive_playable_module import KEEPER, _reveal, _snapshot, _start


NPC = "npc.archive_restorer"
NAME = "陶简"
IN_SIGHT = "修复师陶简正在找"  # Whoever comes down here sees him at work, introduced or not.
NOTE = "陶简在阅览室回应面前这组调查员，说明铜筒只是烘干设备。"


def _introduce(client: TestClient, sid: str) -> Response:
    return client.post(f"/sessions/{sid}/keeper/npcs/{NPC}/state", json={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "stance": "谨慎配合", "known_to_investigators": True, "present_in_current_scene": True,
        "public_note": NOTE, "update_confirmed": True,
    })


def _move(client: TestClient, sid: str, actors: list[str], target: str) -> None:
    client.app.state.session_service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER, expected_state_version=_snapshot(client, sid)["state_version"],
        actor_ids=actors, target_scene_id=target, reason="调查员明确决定分组核对现场。", transition_confirmed=True,
    ))


@pytest.mark.parametrize("players,away", [(2,1), (3,1), (3,2), (4,1), (4,2), (4,3)])
def test_unpositioned_builtin_npc_is_introduced_only_to_current_group(
    client: TestClient, players: int, away: int,
) -> None:
    sid = _start(client, players)
    _reveal(client, sid, "clue.burned_memo")
    actors = [f"investigator-{i}" for i in range(1, players + 1)]
    _move(client, sid, actors[:away], "scene.archive_basement_stairs")
    before = _snapshot(client, sid)
    npc = next(item for item in before["scenario"]["npcs"] if item["npc_id"] == NPC)
    assert npc.get("initial_scene_id") is None and before["scenario"].get("authoring_source") is None
    response = _introduce(client, sid)
    assert response.status_code == 201
    runtime = response.json()["npc_state"]
    assert runtime["visibility_scope"] == "shared_subset"
    assert runtime["visible_to"] == actors[away:]
    event = response.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset" and event["visible_to"] == actors[away:]
    after = _snapshot(client, sid)
    for key in ("character_states", "behavior_memory", "draft_actions", "reviewed_actions"):
        assert after[key] == before[key]
    assert after["progress_state"]["npc_attitudes"] == {**before["progress_state"]["npc_attitudes"], NPC: "谨慎配合"}
    for key in before["progress_state"]:
        if key not in {"npc_attitudes", "last_updated_at"}:
            assert after["progress_state"][key] == before["progress_state"][key]
    for actor in actors:
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}")
        assert page.status_code == 200
        assert (NAME in page.text.replace(IN_SIGHT, "")) == (actor in actors[away:])
        recap = client.get(f"/app/sessions/{sid}/investigator/{actor}/recap/export?format=json")
        assert (NOTE in recap.text) == (actor in actors[away:])
    assert NOTE not in client.get(f"/app/sessions/{sid}/recap/export?format=json").text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == after
        assert NAME not in restarted.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text.replace(IN_SIGHT, "")


def test_an_empty_keeper_focus_cannot_introduce_an_unknown_builtin_npc(client: TestClient) -> None:
    sid = _start(client, 4)
    _reveal(client, sid, "clue.burned_memo")
    _move(client, sid, [f"investigator-{i}" for i in range(1, 5)], "scene.archive_basement_stairs")
    before = _snapshot(client, sid)
    result = _introduce(client, sid)
    assert result.status_code == 400
    assert _snapshot(client, sid) == before


def test_meeting_a_new_group_does_not_retroactively_share_old_npc_words(client: TestClient) -> None:
    sid = _start(client, 4)
    _reveal(client, sid, "clue.burned_memo")
    _move(client, sid, ["investigator-1", "investigator-2"], "scene.archive_basement_stairs")
    assert _introduce(client, sid).status_code == 201
    response = client.post(f"/app/sessions/{sid}/keeper/npc-conversations", data={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "npc_id": NPC, "kind": "statement", "text": "只对先到两人说明的私下证言。",
        "publish_to_witnesses": "true", "record_confirmed": "true",
    })
    assert response.status_code == 200
    recorded = _snapshot(client, sid)["npc_conversations"][-1]
    assert recorded["heard_by_actor_ids"] == ["investigator-3", "investigator-4"]
    _move(client, sid, ["investigator-1", "investigator-2"], "scene.archive_reading_room")
    assert _introduce(client, sid).status_code == 201
    final = _snapshot(client, sid)
    assert final["canonical_state"]["npc_runtime"][NPC]["visibility_scope"] == "public"
    assert final["npc_conversations"][-1] == recorded
    for actor in ("investigator-1", "investigator-2"):
        html = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        assert NAME in html and "只对先到两人说明的私下证言" not in html
