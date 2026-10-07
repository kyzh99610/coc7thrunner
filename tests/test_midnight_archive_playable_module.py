from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import KeeperPromptStatus, UpdateKeeperPromptRequest
from coc_runner.domain.scenario_examples import midnight_archive_payload
from coc_runner.main import create_app
from tests.helpers import make_participant


KEEPER = "archive-keeper"
RESOLVED = "conclusion.archive_resolved"


def _start(client: TestClient, players: int = 4, *, scenario: dict | None = None) -> str:
    response = client.post("/sessions/start", json={
        "keeper_name": "档案馆 Keeper", "keeper_id": KEEPER,
        "scenario": scenario or midnight_archive_payload(),
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}")
                         for i in range(1, players + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    activated = client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER, "target_status": "active",
    })
    assert activated.status_code == 200, activated.text
    return sid


def _snapshot(client: TestClient, sid: str) -> dict:
    return client.app.state.session_service.snapshot_session(sid)


def _reveal(client: TestClient, sid: str, clue: str) -> None:
    response = client.post(f"/app/sessions/{sid}/keeper/reveal/clues/{clue}", data={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "reveal_confirmed": "true",
    })
    assert response.status_code == 200, response.text


def _move(client: TestClient, sid: str, scene: str) -> None:
    response = client.post(f"/app/sessions/{sid}/keeper/scene-transition", data={
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "target_scene_id": scene, "reason": "队伍明确选择从此处核验记录。",
        "transition_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text


def _investigate(client: TestClient, sid: str, actor: str, text: str, clue: str) -> None:
    before = _snapshot(client, sid)
    action = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": actor, "action_text": text, "expected_state_version": before["state_version"],
    })
    assert action.status_code == 202, action.text
    declared = _snapshot(client, sid)
    assert declared["scenario"]["clues"] == before["scenario"]["clues"]
    assert declared["current_scene"] == before["current_scene"]
    reviewed = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER, "expected_state_version": declared["state_version"],
        "narration_text": "Keeper 核对行动：可以取得本次指明的材料，未核实的动机仍保留疑问。",
        "source_player_action_ids": [action.json()["authoritative_action"]["action_id"]],
        "narration_confirmed": True,
    })
    assert reviewed.status_code == 201, reviewed.text
    _reveal(client, sid, clue)


def _close_prompts(client: TestClient, sid: str) -> None:
    service = client.app.state.session_service
    view = client.get(f"/sessions/{sid}/state", params={"viewer_role": "keeper"}).json()
    for prompt in view["keeper_workflow"]["active_prompts"]:
        service.update_keeper_prompt_status(sid, prompt["prompt_id"], UpdateKeeperPromptRequest(
            operator_id=KEEPER, expected_state_version=_snapshot(client, sid)["state_version"],
            status=KeeperPromptStatus.COMPLETED,
            add_notes=["已核验现场与证词；本次不发起 SAN 或伤害，没有自动改动人物状态。"],
        ))


def _resolve(client: TestClient, sid: str, conclusion: str = RESOLVED, **changes: object) -> Response:
    payload = {
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "conclusion_id": conclusion,
        "public_epilogue": "队伍保全已核验的材料，未确认的责任仍等待后续调查。",
        "resolution_confirmed": True,
    }
    payload.update(changes)
    return client.post(f"/sessions/{sid}/keeper/scenario-resolution", json=payload)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("path", ["stairs", "yard"])
def test_both_investigation_paths_finish_without_provider_or_automatic_character_effects(
    client: TestClient, players: int, path: str,
) -> None:
    sid = _start(client, players)
    initial = _snapshot(client, sid)
    actor = f"investigator-{players}"
    _investigate(client, sid, actor, "我与守夜人核对闭馆后的借阅目录。", "clue.burned_memo")
    _move(client, sid, "scene.archive_basement_stairs" if path == "stairs" else "scene.archive_repair_shed")
    _investigate(client, sid, actor, "我比较焦痕、铜筒编号和修复师的说明。", "clue.burn_mark")
    if path == "stairs":
        _move(client, sid, "scene.archive_storage")
    _investigate(client, sid, actor, "我比较签收附页与压印副本的差异。", "clue.archive_duplicate_register")
    _investigate(client, sid, actor, "我核对维修单、铭牌与领用时间。", "clue.archive_repair_tag")
    ready = _snapshot(client, sid)
    assert ready["status"] == "active"
    assert ready.get("scenario_resolution") is None
    assert ready["character_states"] == initial["character_states"]
    assert not any(item["review_status"] == "pending" for item in ready["draft_actions"])
    _close_prompts(client, sid)
    result = _resolve(client, sid)
    assert result.status_code == 201, result.text
    completed = _snapshot(client, sid)
    assert completed["status"] == "completed"
    assert completed["scenario_resolution"]["outcome"] == "resolved"
    assert completed["character_states"] == initial["character_states"]
    if path == "yard":
        assert completed["current_scene"]["scene_id"] == "scene.archive_repair_shed"
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == completed
        for i in range(1, players + 1):
            view = restarted.get(f"/sessions/{sid}/state", params={
                "viewer_role": "investigator", "viewer_id": f"investigator-{i}",
            })
            assert view.status_code == 200
            safe = json.dumps(view.json(), ensure_ascii=False)
            assert "签收附页" in safe
            assert "代理借阅人想销毁" not in safe
            assert "并非自动敌人" not in safe


@pytest.mark.parametrize("conclusion", [RESOLVED, "conclusion.archive_partial"])
def test_premature_conclusions_do_not_mutate_data(client: TestClient, conclusion: str) -> None:
    sid = _start(client)
    before = _snapshot(client, sid)
    response = _resolve(client, sid, conclusion)
    assert response.status_code == 400, response.text
    assert _snapshot(client, sid) == before


def test_partial_or_withdrawal_require_keeper_confirmation_and_close_only_this_case(client: TestClient) -> None:
    sid = _start(client)
    _reveal(client, sid, "clue.burned_memo")
    _move(client, sid, "scene.archive_repair_shed")
    _reveal(client, sid, "clue.burn_mark")
    before = _snapshot(client, sid)
    blocked = _resolve(client, sid, "conclusion.archive_partial")
    assert blocked.status_code == 409
    assert _snapshot(client, sid) == before
    _close_prompts(client, sid)
    assert _resolve(client, sid, "conclusion.archive_partial").status_code == 201
    other = _start(client)
    baseline = _snapshot(client, other)
    for changes in [{"resolution_confirmed": False}, {"operator_id": "investigator-1"},
                    {"expected_state_version": baseline["state_version"] - 1}]:
        response = _resolve(client, other, "conclusion.archive_withdrawal", **changes)
        assert response.status_code in {400, 403, 409}
        assert _snapshot(client, other) == baseline
    assert _resolve(client, other, "conclusion.archive_withdrawal").status_code == 201
    final = _snapshot(client, other)
    duplicate = _resolve(client, other, "conclusion.archive_withdrawal")
    assert duplicate.status_code == 409
    assert _snapshot(client, other) == final
    follow = client.post(f"/sessions/{other}/keeper/follow-up", json={
        "operator_id": KEEPER, "expected_state_version": final["state_version"],
        "scenario": midnight_archive_payload(), "carryover_confirmed": True,
    })
    assert follow.status_code == 201, follow.text
    child = _snapshot(client, follow.json()["session_id"])
    assert child["status"] == "planned"
    for actor, state in final["character_states"].items():
        assert child["character_states"][actor]["current_hit_points"] == state["current_hit_points"]
        assert child["character_states"][actor]["current_sanity"] == state["current_sanity"]


def test_fresh_scenario_has_complete_run_sheet_but_keeps_existing_session_content(client: TestClient) -> None:
    scenario = midnight_archive_payload()
    assert len(scenario["scenes"]) == 4
    assert len(scenario["clues"]) == 4
    assert {item["outcome"] for item in scenario["conclusions"]} == {"resolved", "partial", "abandoned"}
    assert all(item["core_clue_flag"] and len(item["alternate_paths"]) >= 2
               and item["fail_forward_text"] for item in scenario["clues"])
    legacy = midnight_archive_payload()
    legacy["title"] = "用户保留的档案馆旧案"
    legacy["conclusions"] = []
    sid = _start(client, scenario=legacy)
    before = _snapshot(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == before
        assert restarted.app.state.session_service.repository.get(sid).scenario.conclusions == []
