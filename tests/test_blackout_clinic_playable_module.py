from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, roll_d100
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest,
    KeeperPromptStatus,
    UpdateKeeperPromptRequest,
)
from coc_runner.domain.scenario_examples import blackout_clinic_payload
from coc_runner.main import create_app
from tests.helpers import make_participant


KEEPER = "clinic-keeper"
KEY = "clue.cabinet_key"
RESOLVED = "conclusion.clinic_resolved"
HEALTH_FIELDS = (
    "current_hit_points", "current_sanity", "current_magic_points", "current_luck",
    "temporary_conditions", "status_effects", "heavy_wound_active", "is_dying",
)


def _start(client: TestClient, players: int = 4, *, scenario: dict[str, Any] | None = None) -> str:
    response = client.post("/sessions/start", json={
        "keeper_name": "诊所 Keeper", "keeper_id": KEEPER,
        "scenario": scenario or blackout_clinic_payload(),
        "participants": [make_participant(f"investigator-{i}", f"诊所调查员{i}")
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
    return {actor: {key: state[key] for key in HEALTH_FIELDS}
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
        "target_scene_id": scene, "reason": "队伍明确选择核对编号，不读取患者病历或触碰设备。",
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
        "narration_text": "工作人员核对了本次提出的编号与副联；患者诊断及未证实的责任仍不公开。",
        "source_player_action_ids": [action.json()["authoritative_action"]["action_id"]],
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
                add_notes=["队伍只核对纸质记录，未送电、治疗或强开病历柜；其他处置仍交工作人员。"],
            ))


def _resolve(client: TestClient, sid: str, conclusion: str = RESOLVED, **changes: Any) -> Response:
    payload = {
        "operator_id": KEEPER, "expected_state_version": _snapshot(client, sid)["state_version"],
        "conclusion_id": conclusion, "resolution_confirmed": True,
        "public_epilogue": "队伍保全去标识的编号与副联，暂停未核实交接；患者照护与责任仍待相应人员处理。",
    }
    payload.update(changes)
    return client.post(f"/sessions/{sid}/keeper/scenario-resolution", json=payload)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("path", ["records", "equipment"])
def test_both_routes_complete_with_one_to_four_players_and_no_automatic_key_or_treatment(
    client: TestClient, players: int, path: str,
) -> None:
    sid = _start(client, players)
    initial = _snapshot(client, sid)
    actor = f"investigator-{players}"
    _investigate(client, sid, actor, "我请护士只核对夜班进出时间，不要患者姓名。", "clue.intake_log")
    intake = _snapshot(client, sid)
    assert next(clue for clue in intake["scenario"]["clues"] if clue["clue_id"] == KEY)["status"] == "undiscovered"
    assert all(KEY not in state["clue_ids"] for state in intake["character_states"].values())
    _move(client, sid, "scene.clinic_records" if path == "records" else "scene.clinic_service_yard")
    if path == "records":
        _investigate(client, sid, actor, "我请护士见证借用值班钥匙，只查封条。", KEY)
    _investigate(client, sid, actor, "我只比对移动柜编号与去标识的时间抄页。", "clue.clinic_transfer_ledger")
    _investigate(client, sid, actor, "我读取纸质维修单，不送电也不拆设备。", "clue.clinic_power_work_order")
    _move(client, sid, "scene.clinic_observation")
    _investigate(client, sid, actor, "我在护士陪同下核对老余保留的交接副联。", "clue.clinic_handover_receipt")
    ready = _snapshot(client, sid)
    assert ready["status"] == "active"
    assert ready.get("scenario_resolution") is None
    assert not ready["draft_actions"]
    assert _health(ready) == _health(initial)
    if path == "equipment":
        assert all(transition.get("scene_id") != "scene.clinic_records"
                   for action in ready["authoritative_actions"]
                   for transition in (action.get("effects") or {}).get("scene_transitions", []))
        assert next(clue for clue in ready["scenario"]["clues"] if clue["clue_id"] == KEY)["status"] == "undiscovered"
    _close_prompts(client, sid)
    finished = _resolve(client, sid)
    assert finished.status_code == 201, finished.text
    saved = _snapshot(client, sid)
    assert saved["status"] == "completed"
    assert saved["scenario_resolution"]["outcome"] == "resolved"
    assert _health(saved) == _health(initial)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == saved
        for index in range(1, players + 1):
            safe = restarted.get(f"/sessions/{sid}/state", params={
                "viewer_role": "investigator", "viewer_id": f"investigator-{index}",
            })
            assert safe.status_code == 200
            public = json.dumps(safe.json(), ensure_ascii=False)
            assert "移柜登记抄页" in public and "封箱交接副联" in public
            assert "含违规收费记录" not in public
            assert "她知道移柜但不知" not in public
            for other in range(1, players + 1):
                if other != index:
                    assert f"诊所调查员{other} 的私人笔记" not in public


def test_key_can_be_keeper_granted_privately_to_a_non_first_actor(client: TestClient) -> None:
    sid = _start(client)
    _reveal(client, sid, "clue.intake_log")
    _move(client, sid, "scene.clinic_records")
    private = client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": KEEPER, "actor_id": KEEPER, "actor_type": "keeper",
        "expected_state_version": _snapshot(client, sid)["state_version"],
        "action_text": "护士见证把钥匙借给三号调查员，只允许查封条。",
        "visibility_scope": "investigator_private", "visible_to": ["investigator-3"],
        "effects": {"clue_state_effects": [{
            "clue_id": KEY, "status": "private_to_actor", "visibility_scope": "investigator_private",
            "private_to_actor_ids": ["investigator-3"], "owner_actor_ids": ["investigator-3"],
            "visible_to": ["investigator-3"], "discovered_by": ["investigator-3"],
        }]},
    })
    assert private.status_code == 202, private.text
    for index in range(1, 5):
        view = client.get(f"/sessions/{sid}/state", params={
            "viewer_role": "investigator", "viewer_id": f"investigator-{index}",
        }).json()
        key_text = "病历柜背后挂着备用钥匙"
        assert (key_text in json.dumps(view, ensure_ascii=False)) == (index == 3)


def test_failed_core_check_keeps_alternative_evidence_and_hides_full_text(client: TestClient) -> None:
    sid = _start(client)
    action = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-4", "action_text": "我核对夜班登记页，只看进出时间。",
        "expected_state_version": _snapshot(client, sid)["state_version"],
    }).json()["authoritative_action"]
    calls = 0

    def fixed_failure(target: int, *, seed: int | None = None,
                      bonus_dice: int = 0, penalty_dice: int = 0) -> D100Roll:
        nonlocal calls
        calls += 1
        assert calls == 1
        return roll_d100(target, seed=1, bonus_dice=bonus_dice, penalty_dice=penalty_dice)

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=fixed_failure)
    check = client.app.state.session_service.perform_investigator_skill_check(sid,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-4", skill_name="图书馆使用",
            expected_state_version=_snapshot(client, sid)["state_version"],
            source_player_action_id=action["action_id"],
        ))
    receipt = check.authoritative_action
    assert receipt is not None
    before = _snapshot(client, sid)
    payload = {
        "operator_id": KEEPER, "expected_state_version": before["state_version"],
        "source_player_action_id": action["action_id"], "rule_check_receipt_action_id": receipt.action_id,
        "outcome": "no_new_information", "resolution_confirmed": True,
        "result_narration": "记录潮湿，先请护士或护工取进出副联；不读取患者资料。",
    }
    url = f"/sessions/{sid}/keeper/clues/clue.intake_log/discovery-resolution"
    assert client.post(url, json=payload).status_code == 400
    assert _snapshot(client, sid) == before
    payload["outcome"] = "partial_fail_forward"
    accepted = client.post(url, json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["effective_roll_total"] == 92
    assert accepted.json()["success"] is False
    assert calls == 1
    after = _snapshot(client, sid)
    assert _health(after) == _health(before)
    assert "clue.intake_log" in after["progress_state"]["activated_fail_forward_clues"]
    safe = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": "investigator-4",
    }).json()
    assert "最后进入病历室的是一名临时护工" not in json.dumps(safe, ensure_ascii=False)
    _reveal(client, sid, "clue.intake_log")
    assert next(clue for clue in _snapshot(client, sid)["scenario"]["clues"]
                if clue["clue_id"] == "clue.intake_log")["status"] == "shared_with_party"


def test_conclusions_reject_premature_pending_stale_or_unconfirmed_actions(client: TestClient) -> None:
    sid = _start(client)
    before = _snapshot(client, sid)
    assert _resolve(client, sid).status_code == 400
    assert _snapshot(client, sid) == before
    _reveal(client, sid, "clue.intake_log")
    before = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.clinic_partial").status_code == 409
    assert _snapshot(client, sid) == before
    _close_prompts(client, sid)
    before = _snapshot(client, sid)
    for changes in ({"resolution_confirmed": False}, {"operator_id": "investigator-2"},
                    {"expected_state_version": before["state_version"] - 1}):
        assert _resolve(client, sid, "conclusion.clinic_partial", **changes).status_code in {400, 403, 409}
        assert _snapshot(client, sid) == before
    assert _resolve(client, sid, "conclusion.clinic_partial").status_code == 201
    saved = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.clinic_partial").status_code == 409
    assert _snapshot(client, sid) == saved


def test_withdrawal_and_follow_up_do_not_treat_open_medical_questions_as_resolved(client: TestClient) -> None:
    sid = _start(client)
    initial = _snapshot(client, sid)
    assert _resolve(client, sid, "conclusion.clinic_withdrawal").status_code == 201
    saved = _snapshot(client, sid)
    assert saved["scenario_resolution"]["outcome"] == "abandoned"
    assert _health(saved) == _health(initial)
    child = client.post(f"/sessions/{sid}/keeper/follow-up", json={
        "operator_id": KEEPER, "expected_state_version": saved["state_version"],
        "scenario": blackout_clinic_payload(), "carryover_confirmed": True,
    })
    assert child.status_code == 201, child.text
    continued = _snapshot(client, child.json()["session_id"])
    assert continued["status"] == "planned"
    assert _health(continued) == _health(saved)


def test_fresh_clinic_has_alternative_paths_but_saved_old_content_stays_unchanged(client: TestClient) -> None:
    scenario = blackout_clinic_payload()
    assert len(scenario["scenes"]) == 4
    core = [clue for clue in scenario["clues"] if clue["core_clue_flag"]]
    assert len(core) == 4
    assert all(len(clue["alternate_paths"]) >= 2 and clue["fail_forward_text"] for clue in core)
    assert {conclusion["outcome"] for conclusion in scenario["conclusions"]} == {"resolved", "partial", "abandoned"}
    assert all(not effect.get("reveal_clues") and not effect.get("apply_statuses")
               for beat in scenario["beats"] for effect in beat["consequences"])
    middle = next(beat for beat in scenario["beats"] if beat["beat_id"] == "beat.clinic_inspect_records")
    assert "机房纸质记录" in middle["scene_objective"]
    assert "不必借钥匙或读取诊断" in middle["scene_objective"]
    legacy = blackout_clinic_payload()
    legacy["title"] = "旧团自定诊所"
    legacy["conclusions"] = []
    sid = _start(client, scenario=legacy)
    before = _snapshot(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == before
