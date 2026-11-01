from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ClueProgressState, SessionState
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from tests.test_keeper_supervised_clue_discovery_resolution import _use_rolls
from tests.test_keeper_supervised_scenario_resolution import (
    _confirm_fog_harbor_rescue,
    _start_session,
)


FULL = "conclusion.fog_harbor_resolved"
PARTIAL = "conclusion.fog_harbor_partial"
MANIFEST = "clue.fog_harbor_smuggling_manifest"
COMPLETE_EVIDENCE = "搬运日期与人名仍可辨认，足以核对完整名单。"
PARTIAL_HINT = "只辨认出搬运日期，人名已模糊；可以询问获救者寻找副本。"


def _snapshot(client: TestClient, sid: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(sid)


def _keeper_post(client: TestClient, sid: str, path: str, **payload: Any) -> Any:
    return client.post(f"/sessions/{sid}/keeper/{path}", json={
        "operator_id": "keeper-1",
        "expected_state_version": _snapshot(client, sid)["state_version"],
        **payload,
    })


def _declare(client: TestClient, sid: str, index: int, text: str) -> str:
    response = client.post(
        f"/app/sessions/{sid}/investigator/investigator-{index}/action",
        data={"action_text": text, "expected_state_version": _snapshot(client, sid)["state_version"]},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return _snapshot(client, sid)["authoritative_actions"][-1]["action_id"]


def _discover(client: TestClient, sid: str, index: int, clue: str, text: str) -> None:
    source = _declare(client, sid, index, text)
    result = _keeper_post(client, sid, f"clues/{clue}/discovery-resolution",
        source_player_action_id=source, no_check_required_confirmed=True,
        no_check_reason="合理检查已取得材料，无需重复掷骰。",
        outcome="shared_with_party", result_narration=text, resolution_confirmed=True,
    )
    assert result.status_code == 201, result.text


def _travel(client: TestClient, sid: str, target: str) -> None:
    sources = [_declare(client, sid, index, "我与队友一同前往下一处调查地点。") for index in range(1, 5)]
    response = _keeper_post(client, sid, "scene-transition",
        target_scene_id=f"scene.fog_harbor_{target}", reason="全员声明后继续调查。",
        source_player_action_ids=sources, transition_confirmed=True, keeper_override_confirmed=False,
    )
    assert response.status_code == 201, response.text


def _play_to_incomplete_evidence(client: TestClient) -> str:
    created = client.post("/app/setup", data={
        "keeper_name": "人工短模组 Keeper", "scenario_template": "fog_harbor_bells",
        **{f"investigator_{index}_name": f"自跑调查员{index}" for index in range(1, 5)},
    }, follow_redirects=False)
    assert created.status_code == 303
    sid = created.headers["location"].removeprefix("/app/sessions/")
    _start_session(client, sid, "keeper-1")
    _discover(client, sid, 1, "clue.fog_harbor_footprints", "脚印朝旅店延伸。")
    _travel(client, sid, "inn")
    _discover(client, sid, 2, "clue.fog_harbor_unsent_message", "向阿岚核对短信与第三夜时间。")
    _discover(client, sid, 3, "clue.fog_harbor_missing_ledger_page", "比对缺页和复写压痕。")
    _travel(client, sid, "bell_tower")
    _travel(client, sid, "tower_mechanism")
    _discover(client, sid, 4, "clue.fog_harbor_tide_mechanism", "顺着铜销检查钢索与退潮刻度。")
    _travel(client, sid, "tide_cave")
    _discover(client, sid, 1, "clue.fog_harbor_cave_signal", "回应信号，定位林守潮。")
    _confirm_fog_harbor_rescue(client, session_id=sid, keeper_id="keeper-1")
    source = _declare(client, sid, 2, "我检查被海水浸湿的货签，辨认完整搬运记录。")
    _use_rolls(client, [90])
    check = client.post(f"/app/sessions/{sid}/investigator/investigator-2/skill-check", data={
        "skill_name": "侦查", "source_player_action_id": source,
        "expected_state_version": _snapshot(client, sid)["state_version"],
    }, follow_redirects=False)
    assert check.status_code == 303, check.text
    receipt = _snapshot(client, sid)["authoritative_actions"][-1]["action_id"]
    partial = _keeper_post(client, sid, f"clues/{MANIFEST}/discovery-resolution",
        source_player_action_id=source, rule_check_receipt_action_id=receipt,
        outcome="partial_fail_forward", result_narration=PARTIAL_HINT, resolution_confirmed=True,
    )
    assert partial.status_code == 201, partial.text
    return sid


def _assessment(client: TestClient, sid: str, conclusion_id: str = FULL) -> Any:
    session = SessionState.model_validate(_snapshot(client, sid))
    conclusion = next(item for item in session.scenario.conclusions if item.conclusion_id == conclusion_id)
    return assess_scenario_conclusion(session, conclusion)


@pytest.mark.parametrize("status", list(ClueProgressState))
@pytest.mark.parametrize("fallback_activated", [False, True])
@pytest.mark.parametrize("beat_completed", [False, True])
def test_ending_requires_actual_evidence_not_only_fallback_progress(
    client: TestClient, status: ClueProgressState, fallback_activated: bool, beat_completed: bool,
) -> None:
    sid = _play_to_incomplete_evidence(client)
    session = SessionState.model_validate(_snapshot(client, sid))
    manifest = next(clue for clue in session.scenario.clues if clue.clue_id == MANIFEST)
    manifest.status = status
    session.progress_state.activated_fail_forward_clues = [MANIFEST] if fallback_activated else []
    evidence_beat = "beat.fog_harbor_smuggling_evidence"
    assert evidence_beat not in session.progress_state.completed_beats
    if beat_completed:
        # Legacy archives can have a completed marker despite incomplete evidence.
        session.progress_state.completed_beats.append(evidence_beat)
    conclusion = next(item for item in session.scenario.conclusions if item.conclusion_id == FULL)
    before = session.model_dump(mode="json")
    assessment = assess_scenario_conclusion(session, conclusion)
    complete = status not in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
    assert assessment.eligible is (complete and beat_completed)
    assert (MANIFEST in assessment.missing_discovered_clue_ids) is not complete
    assert (evidence_beat in assessment.missing_completed_beat_ids) is not beat_completed
    assert session.model_dump(mode="json") == before


def test_four_human_manual_module_keeps_partial_ending_and_blocks_false_full_ending(client: TestClient) -> None:
    sid = _play_to_incomplete_evidence(client)
    before = _snapshot(client, sid)
    assert "beat.fog_harbor_smuggling_evidence" not in before["progress_state"]["completed_beats"]
    assert MANIFEST in before["progress_state"]["activated_fail_forward_clues"]
    assert _assessment(client, sid).eligible is False
    assert _assessment(client, sid, PARTIAL).eligible is True
    assert not before["draft_actions"]
    assert len(before["participants"]) == 4
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "未完成节点：固定秘密搬运证据链" in page
    assert "线索仅部分理解，尚不能支持此结局：受潮货签夹层" in page
    denied = _keeper_post(client, sid, "scenario-resolution", conclusion_id=FULL,
        public_epilogue="错误：完整证据已经保全。", resolution_confirmed=True,
    )
    assert denied.status_code == 400
    assert _snapshot(client, sid) == before
    for index in range(1, 5):
        state = client.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": f"investigator-{index}"})
        assert state.status_code == 200
        text = json.dumps(state.json(), ensure_ascii=False)
        assert PARTIAL_HINT in text
        assert "完整名单只存在于货签夹层中" not in text
        assert "线索仅部分理解，尚不能支持此结局" not in text
    completed = _keeper_post(client, sid, "scenario-resolution", conclusion_id=PARTIAL,
        public_epilogue="救援完成，但货签仍残缺；公开记录保留尚待核验的名单。", resolution_confirmed=True,
    )
    assert completed.status_code == 201, completed.text
    assert _snapshot(client, sid)["status"] == "completed"
    final = _snapshot(client, sid)
    for index in range(1, 5):
        response = client.post(f"/sessions/{sid}/player-action", json={
            "actor_id": f"investigator-{index}", "action_text": "结局确认后不能再继续旧局行动。",
            "expected_state_version": final["state_version"],
        })
        assert response.status_code == 409, response.text
        assert _snapshot(client, sid) == final


def test_follow_up_investigation_upgrades_evidence_without_erasing_fallback_history(client: TestClient) -> None:
    sid = _play_to_incomplete_evidence(client)
    incomplete_version = _snapshot(client, sid)["state_version"]
    _discover(client, sid, 3, MANIFEST, COMPLETE_EVIDENCE)
    after = _snapshot(client, sid)
    assert MANIFEST in after["progress_state"]["activated_fail_forward_clues"]
    assert _assessment(client, sid).eligible is True
    stale = _keeper_post(client, sid, "scenario-resolution", conclusion_id=FULL,
        expected_state_version=incomplete_version, public_epilogue="旧页不能覆盖后续取证。",
        resolution_confirmed=True, override_confirmed=True, override_reason="旧页上证据仍不全。",
    )
    assert stale.status_code == 409
    assert _snapshot(client, sid) == after
    completed = _keeper_post(client, sid, "scenario-resolution", conclusion_id=FULL,
        public_epilogue="救援完成，后续调查也补全了可核验的搬运名单。", resolution_confirmed=True,
    )
    assert completed.status_code == 201, completed.text
    final = _snapshot(client, sid)
    assert final["scenario_resolution"]["eligibility_met"] is True
    duplicate = _keeper_post(client, sid, "scenario-resolution", conclusion_id=FULL,
        public_epilogue="重复提交不得增加另一条结局。", resolution_confirmed=True,
    )
    assert duplicate.status_code == 409
    assert _snapshot(client, sid) == final


def test_keeper_may_explicitly_override_incomplete_evidence_without_public_blocker_leak(client: TestClient) -> None:
    sid = _play_to_incomplete_evidence(client)
    completed = _keeper_post(client, sid, "scenario-resolution", conclusion_id=FULL,
        public_epilogue="救援完成；本次提前收束，不声称残缺货签已构成完整证据。", resolution_confirmed=True,
        override_confirmed=True, override_reason="Keeper 私密：本团选择收束，尚缺副本，未推断名单。",
    )
    assert completed.status_code == 201, completed.text
    resolution = _snapshot(client, sid)["scenario_resolution"]
    assert resolution["eligibility_met"] is False
    assert f"missing_discovered_clue:{MANIFEST}" in resolution["eligibility_blockers"]
    for index in range(1, 5):
        page = client.get(f"/app/sessions/{sid}/investigator/investigator-{index}").text
        assert "本次提前收束" in page
        assert "Keeper 私密：本团选择收束" not in page
        assert f"missing_discovered_clue:{MANIFEST}" not in page
