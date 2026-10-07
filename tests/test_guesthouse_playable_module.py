from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperPromptStatus, UpdateKeeperPromptRequest
from coc_runner.domain.scenario_examples import whispering_guesthouse_payload
from coc_runner.main import create_app
from tests.helpers import make_participant


KEEPER = "guesthouse-keeper"
RESOLVED = "conclusion.guesthouse_resolved"
HEALTH_FIELDS = (
    "current_hit_points", "current_sanity", "current_magic_points", "current_luck",
    "temporary_conditions", "status_effects", "heavy_wound_active", "is_dying",
)


def _start(client: TestClient, players: int = 4, *, scenario: dict[str, Any] | None = None) -> str:
    response = client.post("/sessions/start", json={
        "keeper_name": "旅店 Keeper", "keeper_id": KEEPER,
        "scenario": scenario or whispering_guesthouse_payload(),
        "participants": [make_participant(f"investigator-{i}", f"旅店调查员{i}")
                         for i in range(1, players + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    active = client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER, "target_status": "active",
    })
    assert active.status_code == 200, active.text
    return sid


def _snapshot(client: TestClient, sid: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(sid)


def _health(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {actor: {field: state[field] for field in HEALTH_FIELDS}
            for actor, state in snapshot["character_states"].items()}


def _reveal(client: TestClient, sid: str, clue: str) -> None:
    response = client.post(f"/app/sessions/{sid}/keeper/reveal/clues/{clue}", data={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "reveal_confirmed": "true",
    })
    assert response.status_code == 200, response.text


def _move(client: TestClient, sid: str, scene: str) -> None:
    response = client.post(f"/app/sessions/{sid}/keeper/scene-transition", data={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "target_scene_id": scene, "reason": "队伍选择从安全位置核对，不强拆或擅自判定救援结果。",
        "transition_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text


def _investigate(client: TestClient, sid: str, actor: str, text: str, clue: str) -> None:
    before = _snapshot(client, sid)
    response = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": actor, "action_text": text, "expected_state_version": before["state_version"],
    })
    assert response.status_code == 202, response.text
    declared = _snapshot(client, sid)
    assert declared["scenario"]["clues"] == before["scenario"]["clues"]
    assert declared["current_scene"] == before["current_scene"]
    assert _health(declared) == _health(before)
    reviewed = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER, "expected_state_version": declared["state_version"],
        "narration_text": "队伍核验本次提出的记录或回应，未核实的身份与救援结果仍保留为疑点。",
        "source_player_action_ids": [response.json()["authoritative_action"]["action_id"]],
        "narration_confirmed": True,
    })
    assert reviewed.status_code == 201, reviewed.text
    _reveal(client, sid, clue)


def _close_prompts(client: TestClient, sid: str) -> None:
    view = client.get(f"/sessions/{sid}/state", params={"viewer_role": "keeper"}).json()
    for prompt in view["keeper_workflow"]["active_prompts"]:
        client.app.state.session_service.update_keeper_prompt_status(sid, prompt["prompt_id"],
            UpdateKeeperPromptRequest(
                operator_id=KEEPER, expected_state_version=_snapshot(client, sid)["state_version"],
                status=KeeperPromptStatus.COMPLETED,
                add_notes=["已核对环境与回应；不强拆、不自动救援或添加心理状态，其他处置需单独确认。"],
            ))


def _resolve(client: TestClient, sid: str, conclusion: str = RESOLVED, **changes: Any) -> Any:
    payload = {
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "conclusion_id": conclusion, "resolution_confirmed": True,
        "public_epilogue": "队伍核对管道与回应，选择联络并请求支援；未亲见的伤势和责任仍待核实。",
    }
    payload.update(changes)
    return client.post(f"/sessions/{sid}/keeper/scenario-resolution", json=payload)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("path", ["cellar", "yard"])
def test_both_routes_complete_without_forced_entry_or_investigator_status(
    client: TestClient, players: int, path: str,
) -> None:
    sid = _start(client, players)
    initial = _snapshot(client, sid)
    actor = f"investigator-{players}"
    _investigate(client, sid, actor, "我请老板说明旧图纸，不擅闯账房。", "clue.old_floorplan")
    _move(client, sid, "scene.guesthouse_office" if path == "cellar" else "scene.guesthouse_service_yard")
    _investigate(client, sid, actor, "我在陪同下核对账页或送煤副联的时段。", "clue.office_ledger")
    if path == "cellar":
        _move(client, sid, "scene.guesthouse_cellar")
    _investigate(client, sid, actor, "我核对管道标记，不强拆门或靠近煤架。", "clue.cellar_sigil")
    _investigate(client, sid, actor, "我从安全位置问话，记录三短一长的回应。", "clue.guesthouse_voice_trace")
    ready = _snapshot(client, sid)
    assert ready["status"] == "active"
    assert ready.get("scenario_resolution") is None
    assert not ready["draft_actions"]
    assert _health(ready) == _health(initial)
    if path == "yard":
        entered = {transition["scene_id"] for action in ready["authoritative_actions"]
                   for transition in (action.get("effects") or {}).get("scene_transitions", [])}
        assert "scene.guesthouse_cellar" not in entered
        assert "scene.guesthouse_office" not in entered
    _close_prompts(client, sid)
    result = _resolve(client, sid)
    assert result.status_code == 201, result.text
    saved = _snapshot(client, sid)
    assert saved["status"] == "completed"
    assert saved["scenario_resolution"]["outcome"] == "resolved"
    assert _health(saved) == _health(initial)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == saved
        for index in range(1, players + 1):
            view = restarted.get(f"/sessions/{sid}/state", params={
                "viewer_role": "investigator", "viewer_id": f"investigator-{index}",
            }).json()
            public = json.dumps(view, ensure_ascii=False)
            assert "传声管的三短一长回应" in public
            assert "秦老板怕追究失修责任" not in public
            assert "困在煤架后" not in public
            for other in range(1, players + 1):
                if other != index:
                    assert f"旅店调查员{other} 的私人笔记" not in public


def test_guesthouse_conclusions_block_missing_evidence_pending_and_stale_requests(client: TestClient) -> None:
    sid = _start(client)
    before = _snapshot(client, sid)
    assert _resolve(client, sid).status_code == 400
    assert _snapshot(client, sid) == before
    bypass = client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER, "target_status": "completed",
    })
    assert bypass.status_code == 400
    assert _snapshot(client, sid) == before
    _reveal(client, sid, "clue.old_floorplan")
    before = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.guesthouse_partial").status_code == 409
    assert _snapshot(client, sid) == before
    _close_prompts(client, sid)
    declared = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-4", "action_text": "我想继续询问，尚未退出。",
        "expected_state_version": _snapshot(client, sid)["state_version"],
    })
    assert declared.status_code == 202
    before = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.guesthouse_partial").status_code == 409
    assert _snapshot(client, sid) == before


def test_guesthouse_explicit_partial_ending_is_idempotent_and_does_not_rescue_anyone(client: TestClient) -> None:
    sid = _start(client)
    initial = _snapshot(client, sid)
    _reveal(client, sid, "clue.old_floorplan")
    _close_prompts(client, sid)
    before = _snapshot(client, sid)
    for changes in ({"resolution_confirmed": False}, {"operator_id": "investigator-2"},
                    {"expected_state_version": before["state_version"] - 1}):
        assert _resolve(client, sid, "conclusion.guesthouse_partial", **changes).status_code in {400, 403, 409}
        assert _snapshot(client, sid) == before
    assert _resolve(client, sid, "conclusion.guesthouse_partial").status_code == 201
    saved = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.guesthouse_partial").status_code == 409
    assert _snapshot(client, sid) == saved
    assert _health(saved) == _health(initial)
    public = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": "investigator-1",
    }).text
    assert "魏临" not in public and "困在煤架后" not in public


def test_guesthouse_withdrawal_can_continue_without_overwriting_saved_content(client: TestClient) -> None:
    legacy = whispering_guesthouse_payload()
    legacy["title"] = "旧团自定旅店"
    legacy["conclusions"] = []
    old_sid = _start(client, scenario=legacy)
    old = _snapshot(client, old_sid)
    sid = _start(client)
    before = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.guesthouse_withdrawal").status_code == 201
    saved = _snapshot(client, sid)
    assert saved["scenario_resolution"]["outcome"] == "abandoned"
    assert _health(saved) == _health(before)
    child = client.post(f"/sessions/{sid}/keeper/follow-up", json={
        "operator_id": KEEPER, "expected_state_version": saved["state_version"],
        "scenario": whispering_guesthouse_payload(), "carryover_confirmed": True,
    })
    assert child.status_code == 201, child.text
    continued = _snapshot(client, child.json()["session_id"])
    assert continued["status"] == "planned"
    assert _health(continued) == _health(saved)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, old_sid) == old
        assert _snapshot(restarted, child.json()["session_id"]) == continued


def test_fresh_guesthouse_has_dual_paths_and_no_automatic_status_rescue_or_clue_award() -> None:
    scenario = whispering_guesthouse_payload()
    assert len(scenario["scenes"]) == 4
    assert len(scenario["clues"]) == 4
    assert all(clue["core_clue_flag"] and len(clue["alternate_paths"]) >= 2
               and clue["fail_forward_text"] for clue in scenario["clues"])
    assert {item["outcome"] for item in scenario["conclusions"]} == {"resolved", "partial", "abandoned"}
    assert all(not effect.get("apply_statuses") and not effect.get("reveal_clues")
               for beat in scenario["beats"] for effect in beat["consequences"])
    assert all("investigator-1" not in json.dumps(beat, ensure_ascii=False) for beat in scenario["beats"])
    sanity = next(beat for beat in scenario["beats"] if beat["beat_id"] == "beat.sanity_review")
    assert "不自动扣 SAN" in sanity["scene_objective"]
