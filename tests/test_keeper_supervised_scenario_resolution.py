from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import (
    KeeperScenarioResolutionRequest,
    OpenDevelopmentPhaseRequest,
    ScenarioConclusion,
    ScenarioConclusionOutcome,
    ScenarioScaffold,
    SessionStatus,
    UpdateSessionLifecycleRequest,
    ViewerRole,
)
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion


FULL_CONCLUSION_ID = "conclusion.fog_harbor_resolved"


def _create_session(client: TestClient) -> tuple[str, str, str]:
    response = client.post(
        "/app/setup",
        data={
            "keeper_name": "结局验收 KP",
            "playtest_group": "scenario-resolution-test",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = response.headers["location"].removeprefix("/app/sessions/")
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    return session_id, snapshot["keeper_id"], snapshot["participants"][0]["actor_id"]


def _start_session(client: TestClient, session_id: str, keeper_id: str) -> None:
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=keeper_id,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=snapshot["state_version"],
        ),
    )


def _play_round(
    client: TestClient,
    *,
    session_id: str,
    keeper_id: str,
    investigator_id: str,
    action_text: str,
) -> None:
    service = client.app.state.session_service
    before_action = service.snapshot_session(session_id)
    action = client.post(
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        data={
            "action_text": action_text,
            "expected_state_version": before_action["state_version"],
        },
        follow_redirects=False,
    )
    assert action.status_code == 303
    before_draft = service.snapshot_session(session_id)
    draft = client.post(
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        data={"expected_state_version": before_draft["state_version"]},
        follow_redirects=False,
    )
    assert draft.status_code == 303
    pending = [
        item
        for item in service.snapshot_session(session_id)["draft_actions"]
        if item["review_status"] == "pending"
    ]
    assert len(pending) == 1
    before_review = service.snapshot_session(session_id)
    review = client.post(
        f"/app/sessions/{session_id}/draft-actions/{pending[0]['draft_id']}/review",
        data={
            "reviewer_id": keeper_id,
            "decision": "approve",
            "final_text": pending[0]["draft_text"],
            "editor_notes": "Keeper 已核对公开范围与 fail-forward。",
            "expected_state_version": before_review["state_version"],
        },
        follow_redirects=False,
    )
    assert review.status_code == 303


def _play_complete_fog_harbor(
    client: TestClient,
    *,
    session_id: str,
    keeper_id: str,
    investigator_id: str,
) -> None:
    actions = (
        "我沿潮湿脚印检查码头石阶。",
        "我去旅店询问阿岚并核对林守潮未寄出的短信。",
        "我逐项核对第三夜账册缺页和复写纸压痕。",
        "我检查钟锤下的新铜销、钢索和退潮刻度。",
        "我沿钢索抵达潮洞，回应三短一长信号并寻找林守潮。",
        "我拆开受潮货签夹层，固定搬运日期、暗号与走私证据。",
    )
    for action_text in actions:
        _play_round(
            client,
            session_id=session_id,
            keeper_id=keeper_id,
            investigator_id=investigator_id,
            action_text=action_text,
        )
    _confirm_fog_harbor_rescue(client, session_id=session_id, keeper_id=keeper_id)


def _confirm_fog_harbor_rescue(client: TestClient, *, session_id: str, keeper_id: str) -> None:
    # Discovering the signal is not the rescue itself. The Keeper must attest
    # the actual result before the module may unlock its successful endings.
    service = client.app.state.session_service
    assert "beat.fog_harbor_rescue" not in service.snapshot_session(session_id)["progress_state"]["completed_beats"]
    confirmed = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": keeper_id,
            "expected_state_version": service.snapshot_session(session_id)["state_version"],
            "narration_text": "调查员用安全绳接应林守潮，将他带离涨潮水线。Keeper 核对后确认救援完成。",
            "visibility_scope": "public",
            "narration_confirmed": True,
            "confirmed_beat_id": "beat.fog_harbor_rescue",
            "beat_outcome_confirmed": True,
        },
    )
    assert confirmed.status_code == 201, confirmed.text


def test_fog_harbor_has_complete_fail_forward_finale_and_valid_conclusions(
    client: TestClient,
) -> None:
    scenario = build_fog_harbor_bells_scenario()

    assert len(scenario.scenes) == 5
    assert len(scenario.clues) == 6
    assert len(scenario.beats) == 6
    assert len(scenario.npcs) == 5
    combat_npc = next(
        npc for npc in scenario.npcs if npc.npc_id == "npc.fog_harbor.he"
    )
    assert combat_npc.combat_profile is not None
    assert {item.outcome for item in scenario.conclusions} == {
        ScenarioConclusionOutcome.RESOLVED,
        ScenarioConclusionOutcome.PARTIAL,
        ScenarioConclusionOutcome.ABANDONED,
    }
    assert all(clue.core_clue_flag for clue in scenario.clues)
    assert all(clue.alternate_paths and clue.fail_forward_text for clue in scenario.clues)

    session_id, keeper_id, _ = _create_session(client)
    _start_session(client, session_id, keeper_id)
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    conclusion = next(
        item for item in session.scenario.conclusions if item.conclusion_id == FULL_CONCLUSION_ID
    )
    assessment = assess_scenario_conclusion(session, conclusion)
    assert assessment.eligible is False
    assert "beat.fog_harbor_smuggling_evidence" in assessment.missing_completed_beat_ids
    assert "clue.fog_harbor_smuggling_manifest" in assessment.missing_discovered_clue_ids


def test_scenario_conclusion_schema_rejects_unknown_refs_and_duplicates() -> None:
    base = build_fog_harbor_bells_scenario().model_dump(mode="python")
    base["conclusions"] = [
        ScenarioConclusion(
            conclusion_id="conclusion.invalid",
            title="无效结局",
            outcome=ScenarioConclusionOutcome.FAILED,
            public_epilogue="这条结局只用于验证。",
            required_completed_beat_ids=["beat.missing"],
        ).model_dump(mode="python")
    ]
    with pytest.raises(ValidationError, match="unknown beat"):
        ScenarioScaffold.model_validate(base)

    duplicate = build_fog_harbor_bells_scenario().model_dump(mode="python")
    duplicate["conclusions"].append(dict(duplicate["conclusions"][0]))
    with pytest.raises(ValidationError, match="conclusion_id.*must be unique"):
        ScenarioScaffold.model_validate(duplicate)


def test_structured_scenario_cannot_use_legacy_lifecycle_completion(
    client: TestClient,
) -> None:
    session_id, keeper_id, _ = _create_session(client)
    _start_session(client, session_id, keeper_id)
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)

    with pytest.raises(ValueError, match="structured scenario conclusions"):
        service.update_keeper_session_lifecycle(
            session_id,
            UpdateSessionLifecycleRequest(
                operator_id=keeper_id,
                target_status=SessionStatus.COMPLETED,
                expected_state_version=before["state_version"],
            ),
        )
    assert service.snapshot_session(session_id) == before
    page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "Keeper 结局确认" in page.text
    assert 'name="target_status" value="completed"' not in page.text


def test_runtime_work_blocks_even_explicit_scenario_override(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client)
    _start_session(client, session_id, keeper_id)
    service = client.app.state.session_service
    before_action = service.snapshot_session(session_id)
    submitted = client.post(
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        data={
            "action_text": "我先检查码头脚印，但尚未等待 Keeper 裁定。",
            "expected_state_version": before_action["state_version"],
        },
        follow_redirects=False,
    )
    assert submitted.status_code == 303
    before_resolution = service.snapshot_session(session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": before_resolution["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": "不得跳过未裁定行动。",
            "override_reason": "测试明确 override 仍不能绕过运行中流程。",
            "resolution_confirmed": True,
            "override_confirmed": True,
        },
    )
    assert response.status_code == 409
    assert "unresolved_player_turn" in response.text
    assert service.snapshot_session(session_id) == before_resolution


def test_resolution_api_rejects_unconfirmed_stale_and_unknown_requests_without_mutation(
    client: TestClient,
) -> None:
    session_id, keeper_id, _ = _create_session(client)
    _start_session(client, session_id, keeper_id)
    service = client.app.state.session_service
    baseline = service.snapshot_session(session_id)

    unconfirmed = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": baseline["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": "未确认的结局不能落盘。",
            "resolution_confirmed": False,
            "override_confirmed": False,
        },
    )
    assert unconfirmed.status_code == 400
    assert service.snapshot_session(session_id) == baseline

    stale = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": baseline["state_version"] - 1,
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": "过期页面不能落盘。",
            "resolution_confirmed": True,
            "override_confirmed": False,
        },
    )
    assert stale.status_code == 409
    assert service.snapshot_session(session_id) == baseline

    unknown = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": baseline["state_version"],
            "conclusion_id": "conclusion.fog_harbor.nonexistent",
            "public_epilogue": "未知结局不能落盘。",
            "resolution_confirmed": True,
            "override_confirmed": False,
        },
    )
    assert unknown.status_code == 404
    assert service.snapshot_session(session_id) == baseline


def test_explicit_override_is_keeper_only_but_public_epilogue_is_visible(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client)
    _start_session(client, session_id, keeper_id)
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    public_epilogue = "调查员主动撤回岸上，保留已核验事实。<script>not executable</script>"
    response = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": before["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": public_epilogue,
            "keeper_note": "私密：不要向玩家透露幕后名单。",
            "override_reason": "玩家明确选择提前撤离，Keeper 以当前证据状态收束。",
            "resolution_confirmed": True,
            "override_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["resolution"]["eligibility_met"] is False
    assert payload["resolution"]["override_reason"]
    assert payload["resolution"]["keeper_note"].startswith("私密")

    safe_view = service.get_session_view(
        session_id,
        viewer_id=investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    serialized = json.dumps(safe_view, ensure_ascii=False)
    assert safe_view["session_status"] == "completed"
    assert "conclusions" not in safe_view["scenario"]
    assert safe_view["scenario_resolution"]["public_epilogue"] == public_epilogue
    assert "私密：不要向玩家透露幕后名单" not in serialized
    assert "玩家明确选择提前撤离" not in serialized
    assert "eligibility_blockers" not in serialized
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/{investigator_id}"
    )
    assert "本局结局" in player_page.text
    assert "&lt;script&gt;not executable&lt;/script&gt;" in player_page.text
    assert "私密：不要向玩家透露幕后名单" not in player_page.text


def test_complete_six_round_run_resolves_and_rollback_restores_active_state(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client)
    _start_session(client, session_id, keeper_id)
    _play_complete_fog_harbor(
        client,
        session_id=session_id,
        keeper_id=keeper_id,
        investigator_id=investigator_id,
    )
    service = client.app.state.session_service
    before_resolution = service.snapshot_session(session_id)
    assert before_resolution["progress_state"]["completed_beats"] == [
        "beat.fog_harbor_arrival",
        "beat.fog_harbor_witness",
        "beat.fog_harbor_contradiction",
        "beat.fog_harbor_tower_mechanism",
        "beat.fog_harbor_rescue",
        "beat.fog_harbor_smuggling_evidence",
    ]
    full = next(
        item
        for item in before_resolution["scenario"]["conclusions"]
        if item["conclusion_id"] == FULL_CONCLUSION_ID
    )
    ready_page = client.get(f"/app/sessions/{session_id}/keeper")
    full_form = ready_page.text.split(
        f'name="conclusion_id" value="{FULL_CONCLUSION_ID}"',
        maxsplit=1,
    )[1].split("</form>", maxsplit=1)[0]
    assert "条件已满足" in full_form
    assert 'name="override_reason"' not in full_form
    assert '<button class="button-button danger" type="submit">' in full_form
    response = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": before_resolution["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": full["public_epilogue"],
            "keeper_note": "完整证据链已人工核验。",
            "resolution_confirmed": True,
            "override_confirmed": False,
        },
    )
    assert response.status_code == 201, response.text
    resolved = service.snapshot_session(session_id)
    assert resolved["status"] == "completed"
    assert resolved["scenario_resolution"]["eligibility_met"] is True
    assert resolved["scenario_resolution"]["eligibility_blockers"] == []
    assert resolved["scenario_resolution"]["override_reason"] is None
    public_action = resolved["authoritative_actions"][-1]["structured_action"]
    assert public_action["type"] == "keeper_supervised_scenario_resolution"
    assert "keeper_note" not in public_action
    assert "override_reason" not in public_action

    duplicate = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "expected_state_version": resolved["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": full["public_epilogue"],
            "resolution_confirmed": True,
            "override_confirmed": False,
        },
    )
    assert duplicate.status_code == 409
    assert service.snapshot_session(session_id) == resolved

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    recap_page = client.get(f"/app/sessions/{session_id}/recap")
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/{investigator_id}"
    )
    for page in (keeper_page, recap_page, player_page):
        assert "钟声止于退潮" in page.text
        assert "幕间成长" in page.text
        assert "COC7th核心规则书v1.2.1.pdf" in page.text
        assert "COC七版规则空白卡.xlsx" in page.text
    assert "本局已结束，等待 Keeper 安排" in player_page.text
    assert 'href="#investigator-action-tools">声明下一步行动</a>' not in player_page.text

    development = service.open_investigator_development_phase(
        session_id,
        OpenDevelopmentPhaseRequest(
            operator_id=keeper_id,
            interval_label="雾港钟声结局后的幕间成长",
            interval_confirmed=True,
            luck_recovery_enabled=True,
            expected_state_version=resolved["state_version"],
        ),
    )
    assert "PDF p79 / 印刷页71" in development.phase.rules_reference
    assert "COC七版规则空白卡.xlsx" in development.phase.character_sheet_reference
    assert development.phase.eligible_actor_ids == [investigator_id]

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": before_resolution["state_version"]},
    )
    assert rollback.status_code == 200, rollback.text
    restored = service.snapshot_session(session_id)
    assert restored["status"] == "active"
    assert "scenario_resolution" not in restored
    assert restored["active_development_phase"] is None
