from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import (
    FOG_HARBOR_CORE_CLUE_IDS,
    FOG_HARBOR_SCENARIO_ID,
    build_fog_harbor_demo_turn_draft,
    require_isolated_demo_database,
)
from coc_runner.config import Settings
from coc_runner.domain.models import ClueProgressState, ReviewStatus, SessionStatus, ViewerRole
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario


def _create_fog_harbor_session(client: TestClient) -> tuple[str, str, str]:
    response = client.post(
        "/app/setup",
        data={
            "keeper_name": "雷霆试玩 KP",
            "playtest_group": "isolated-demo-play-loop",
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
    state_version = client.app.state.session_service.snapshot_session(session_id)[
        "state_version"
    ]
    response = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": keeper_id,
            "target_status": "active",
            "expected_state_version": state_version,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith(
        f"/app/sessions/{session_id}/keeper?demo_result=lifecycle-updated"
    )
    page = client.get(response.headers["location"])
    assert "进行中" in page.text
    assert "刷新当前页面不会重复执行" in page.text


def _submit_action(
    client: TestClient,
    session_id: str,
    investigator_id: str,
    action_text: str,
) -> None:
    state_version = client.app.state.session_service.snapshot_session(session_id)[
        "state_version"
    ]
    response = client.post(
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        data={
            "action_text": action_text,
            "expected_state_version": state_version,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert "行动已提交给 Keeper" in page.text
    assert action_text in page.text
    assert "等待 Keeper" in page.text


def _prepare_draft(client: TestClient, session_id: str) -> dict[str, object]:
    state_version = client.app.state.session_service.snapshot_session(session_id)[
        "state_version"
    ]
    response = client.post(
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        data={"expected_state_version": state_version},
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert "本轮待审草稿已准备" in page.text
    assert "采用修改后文本" in page.text
    assert "原样批准" in page.text
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    pending = [
        draft
        for draft in snapshot["draft_actions"]
        if draft["review_status"] == ReviewStatus.PENDING.value
    ]
    assert len(pending) == 1
    return pending[0]


def _review_draft(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    draft_id: str,
    *,
    decision: str,
    final_text: str,
) -> None:
    state_version = client.app.state.session_service.snapshot_session(session_id)[
        "state_version"
    ]
    response = client.post(
        f"/app/sessions/{session_id}/draft-actions/{draft_id}/review",
        data={
            "reviewer_id": keeper_id,
            "decision": decision,
            "final_text": final_text,
            "editor_notes": "Keeper 已核对公开范围。",
            "expected_state_version": state_version,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "receipt_review_audit_id=" in response.headers["location"]
    page = client.get(response.headers["location"])
    assert "刷新不会再次审稿" in page.text
    if decision == "reject":
        assert "草稿已退回" in page.text
    else:
        assert "已采纳并写入当前会话历史" in page.text


def _clue(snapshot: dict[str, object], clue_id: str) -> dict[str, object]:
    scenario = snapshot["scenario"]
    assert isinstance(scenario, dict)
    clues = scenario["clues"]
    assert isinstance(clues, list)
    return next(clue for clue in clues if clue["clue_id"] == clue_id)


def test_ledger_evidence_unlocks_tower_without_moving_party(client: TestClient) -> None:
    from tests.test_keeper_supervised_scenario_resolution import _play_round

    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    for action in (
        "我检查码头脚印。",
        "我去旅店询问阿岚并核对未寄出的短信。",
    ):
        _play_round(
            client,
            session_id=session_id,
            keeper_id=keeper_id,
            investigator_id=investigator_id,
            action_text=action,
        )
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    assert before["current_scene"]["scene_id"] == "scene.fog_harbor_inn"
    _submit_action(client, session_id, investigator_id, "我留在旅店核对账册缺页和复写纸压痕。")
    for decision in ("reject", "approve"):
        draft = _prepare_draft(client, session_id)
        assert draft["effects"]["scene_transitions"] == []
        assert service.snapshot_session(session_id)["current_scene"] == before["current_scene"]
        _review_draft(
            client, session_id, keeper_id, draft["draft_id"],
            decision=decision, final_text=draft["draft_text"],
        )
        snapshot = service.snapshot_session(session_id)
        assert snapshot["current_scene"] == before["current_scene"]
        for field in ("active_scene_id", "current_location_ref"):
            assert snapshot["canonical_state"][field] == before["canonical_state"][field]
        for scene_id, runtime in before["canonical_state"]["scene_runtime"].items():
            for field in ("entry_count", "last_entered_at", "last_exited_at"):
                assert snapshot["canonical_state"]["scene_runtime"][scene_id][field] == runtime[field]
        assert snapshot["canonical_state"]["world_time_state"]["scene_transition_count"] == (
            before["canonical_state"]["world_time_state"]["scene_transition_count"]
        )
        assert _clue(snapshot, "clue.fog_harbor_missing_ledger_page")["discovered_by"] == (
            [] if decision == "reject" else [investigator_id]
        )
        revealed = snapshot["progress_state"]["revealed_scene_refs"]
        assert ("scene.fog_harbor_tower_mechanism" in revealed) == (decision == "approve")
    view = service.get_session_view(
        session_id, viewer_id=investigator_id, viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert view.current_scene.scene_id == "scene.fog_harbor_inn"
    _play_round(
        client, session_id=session_id, keeper_id=keeper_id,
        investigator_id=investigator_id,
        action_text="我离开旅店前往钟楼，检查钟锤下的新铜销与钢索。",
    )
    assert service.snapshot_session(session_id)["current_scene"]["scene_id"] == (
        "scene.fog_harbor_tower_mechanism"
    )


def test_fog_harbor_scenario_is_structured_for_fail_forward_play() -> None:
    scenario = build_fog_harbor_bells_scenario()

    assert scenario.scenario_id == FOG_HARBOR_SCENARIO_ID
    assert scenario.title == "雾港钟声"
    assert scenario.start_scene_id == "scene.fog_harbor_dock"
    assert len(scenario.scenes) == 5
    assert len(scenario.npcs) == 5
    combat_npc = next(
        npc for npc in scenario.npcs if npc.npc_id == "npc.fog_harbor.he"
    )
    assert combat_npc.name == "贺凛"
    assert combat_npc.combat_profile is not None
    assert combat_npc.combat_profile.max_hit_points == 12
    assert {clue.clue_id for clue in scenario.clues} == set(
        FOG_HARBOR_CORE_CLUE_IDS
    )
    assert [beat.beat_id for beat in scenario.beats] == [
        "beat.fog_harbor_arrival",
        "beat.fog_harbor_witness",
        "beat.fog_harbor_contradiction",
        "beat.fog_harbor_tower_mechanism",
        "beat.fog_harbor_rescue",
        "beat.fog_harbor_smuggling_evidence",
    ]
    assert len(scenario.conclusions) == 4
    assert all(clue.core_clue_flag for clue in scenario.clues)
    assert all(clue.alternate_paths and clue.fail_forward_text for clue in scenario.clues)
    assert all(clue.visibility_scope.value == "kp_only" for clue in scenario.clues)


def test_demo_database_guard_accepts_only_project_local_ignored_roots() -> None:
    root = Path.cwd()

    accepted = require_isolated_demo_database(
        "sqlite:///./build-artifacts/play-loop-sprint/demo.db",
        project_root=root,
    )
    assert accepted == (root / "build-artifacts/play-loop-sprint/demo.db").resolve()

    for db_url in (
        "sqlite:///./data/coc_runner.db",
        "sqlite:///./other/demo.db",
        "postgresql://localhost/demo",
    ):
        with pytest.raises(ValueError):
            require_isolated_demo_database(db_url, project_root=root)


def test_fog_harbor_web_loop_approves_two_rounds_and_keeps_investigator_safe(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    setup_page = client.get("/app/setup?scenario_template=fog_harbor_bells")
    assert setup_page.status_code == 200
    assert 'value="fog_harbor_bells"' in setup_page.text
    fog_input = setup_page.text.split('value="fog_harbor_bells"', 1)[1].split("/>", 1)[0]
    assert "checked" in fog_input

    planned_page = client.get(
        f"/app/sessions/{session_id}/investigator/{investigator_id}"
    )
    assert "本局尚未开始" in planned_page.text
    assert "潮洞机械" not in planned_page.text

    _start_session(client, session_id, keeper_id)
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/{investigator_id}"
    )
    assert "进行中" in investigator_page.text
    assert "我的调查回顾" in investigator_page.text
    assert "isolated-demo-play-loop" not in investigator_page.text
    assert "提交行动给 Keeper" in investigator_page.text
    assert "潮洞机械" not in investigator_page.text
    safe_view = client.app.state.session_service.get_session_view(
        session_id,
        viewer_id=investigator_id,
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert safe_view.session_status == SessionStatus.ACTIVE
    assert safe_view.playtest_group == "isolated-demo-play-loop"

    first_action = "我沿潮湿脚印检查石阶，并确认它在哪里突然中断。"
    _submit_action(client, session_id, investigator_id, first_action)
    first_draft = _prepare_draft(client, session_id)
    snapshot_before_review = client.app.state.session_service.snapshot_session(session_id)
    assert _clue(
        snapshot_before_review, "clue.fog_harbor_footprints"
    )["status"] == ClueProgressState.UNDISCOVERED.value
    reviewed_count_before = len(snapshot_before_review["reviewed_actions"])

    edited_first_result = (
        "Keeper 修订：码头与钟楼方向的鞋印纹路一致，并在异常干燥的门槛前中断。"
    )
    _review_draft(
        client,
        session_id,
        keeper_id,
        str(first_draft["draft_id"]),
        decision="edit",
        final_text=edited_first_result,
    )
    first_reviewed = client.app.state.session_service.snapshot_session(session_id)
    assert len(first_reviewed["reviewed_actions"]) == reviewed_count_before + 1
    assert first_reviewed["reviewed_actions"][-1]["final_text"] == edited_first_result
    assert first_reviewed["authoritative_actions"][-1]["text"] == edited_first_result
    assert _clue(
        first_reviewed, "clue.fog_harbor_footprints"
    )["status"] == ClueProgressState.SHARED_WITH_PARTY.value

    recap = client.get(f"/app/sessions/{session_id}/investigator/{investigator_id}")
    assert edited_first_result in recap.text
    assert "半串潮湿脚印" in recap.text
    assert "Keeper 已确认公开结果" in recap.text
    assert "潮洞机械" not in recap.text

    second_action = "我去潮线旅店询问阿岚，并核对林守潮留下的短信。"
    _submit_action(client, session_id, investigator_id, second_action)
    second_draft = _prepare_draft(client, session_id)
    _review_draft(
        client,
        session_id,
        keeper_id,
        str(second_draft["draft_id"]),
        decision="approve",
        final_text=str(second_draft["draft_text"]),
    )
    second_reviewed = client.app.state.session_service.snapshot_session(session_id)
    assert _clue(
        second_reviewed, "clue.fog_harbor_unsent_message"
    )["status"] == ClueProgressState.SHARED_WITH_PARTY.value
    assert second_reviewed["current_scene"]["scene_id"] == "scene.fog_harbor_inn"
    public_claim = second_reviewed["reviewed_actions"][-1]["final_structured_action"]
    assert public_claim["public_npc_claim"]["npc_id"] == "npc.fog_harbor.alan"
    assert public_claim["demo_round"] == 2

    second_recap = client.get(
        f"/app/sessions/{session_id}/investigator/{investigator_id}"
    )
    assert "未寄出的短信" in second_recap.text
    assert "潮线旅店公共厅" in second_recap.text
    assert "现在可以声明下一轮行动" in second_recap.text
    assert "藏起了缺页账册" not in second_recap.text

    _submit_action(
        client,
        session_id,
        investigator_id,
        "我把阿岚的时间证言与第三夜账册逐项核对。",
    )
    third_draft = _prepare_draft(client, session_id)
    _review_draft(
        client,
        session_id,
        keeper_id,
        str(third_draft["draft_id"]),
        decision="approve",
        final_text=str(third_draft["draft_text"]),
    )
    continuing_segment = client.get(f"/app/sessions/{session_id}/keeper")
    assert "全部核心调查线索均已通过 Keeper 审查公开" not in continuing_segment.text
    assert "等待 Investigator 提交下一条行动声明" in continuing_segment.text
    assert "本轮 0/1 人已提交" in continuing_segment.text
    assert "准备本轮待审草稿" not in continuing_segment.text


def test_rejected_demo_draft_never_applies_effects_and_can_be_rebuilt(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, "我沿潮湿脚印检查石阶。")
    draft = _prepare_draft(client, session_id)
    before_reject = client.app.state.session_service.snapshot_session(session_id)

    _review_draft(
        client,
        session_id,
        keeper_id,
        str(draft["draft_id"]),
        decision="reject",
        final_text=str(draft["draft_text"]),
    )
    rejected = client.app.state.session_service.snapshot_session(session_id)
    assert len(rejected["reviewed_actions"]) == len(before_reject["reviewed_actions"])
    assert len(rejected["authoritative_actions"]) == len(
        before_reject["authoritative_actions"]
    )
    assert _clue(
        rejected, "clue.fog_harbor_footprints"
    )["status"] == ClueProgressState.UNDISCOVERED.value
    assert rejected["draft_actions"][-1]["review_status"] == ReviewStatus.REJECTED.value

    rebuilt = _prepare_draft(client, session_id)
    assert rebuilt["structured_action"]["revision_number"] == 2
    assert "第 2 版" in rebuilt["rationale_summary"]
    assert rebuilt["draft_text"] == draft["draft_text"]
    assert "Keeper" not in rebuilt["draft_text"]
    _review_draft(
        client,
        session_id,
        keeper_id,
        str(rebuilt["draft_id"]),
        decision="approve",
        final_text=str(rebuilt["draft_text"]),
    )


def test_demo_turn_route_fails_closed_when_runtime_settings_point_to_production(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, "我检查码头上的潮湿脚印。")
    original_settings = client.app.state.settings
    client.app.state.settings = Settings(db_url="sqlite:///./data/coc_runner.db")
    try:
        response = client.post(
            f"/app/sessions/{session_id}/keeper/demo-turn-draft",
            data={
                "expected_state_version": client.app.state.session_service.snapshot_session(
                    session_id
                )["state_version"]
            },
            follow_redirects=False,
        )
    finally:
        client.app.state.settings = original_settings

    assert response.status_code == 303
    assert "demo_error=database-not-isolated" in response.headers["location"]
    assert "隔离 demo 范围" in client.get(response.headers["location"]).text
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    assert snapshot["draft_actions"] == []


@pytest.mark.parametrize("action_text", [
    "我暂时不调查，在安全的房间里喝茶休息，等待同伴回来。",
    "我整理自己的行李，并讨论明天的计划。",
    "我不检查码头脚印，留在房间里休息。",
    "我在旅店喝茶，等待同伴回来。",
    "如果去调查潮洞，可能会有危险。",
    "我考虑是否询问阿岚。",
])
def test_unmatched_action_does_not_award_an_unrelated_clue(
    client: TestClient, action_text: str,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, action_text)
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    draft = _prepare_draft(client, session_id)
    assert draft["structured_action"]["clue_id"] is None
    assert draft["effects"]["clue_state_effects"] == []
    assert draft["effects"]["scene_transitions"] == []
    assert draft["structured_action"]["player_action_excerpt"] == action_text
    _review_draft(client, session_id, keeper_id, draft["draft_id"],
                  decision="edit", final_text="你们留在房间内整理行装，暂未获得新发现。")
    after = service.snapshot_session(session_id)
    assert after["scenario"] == before["scenario"]
    assert after["character_states"] == before["character_states"]
    _submit_action(client, session_id, investigator_id, "我检查码头石阶上的脚印。")
    next_draft = _prepare_draft(client, session_id)
    assert next_draft["structured_action"]["clue_id"] == "clue.fog_harbor_footprints"


def test_refused_destination_does_not_override_an_affirmative_investigation(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id,
                   "我不调查旅店，转而检查码头上的脚印。")
    draft = _prepare_draft(client, session_id)
    assert draft["structured_action"]["clue_id"] == "clue.fog_harbor_footprints"
    assert draft["effects"]["scene_transitions"] == []


def test_revisiting_known_footprints_does_not_reveal_the_next_unrelated_clue(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, "我检查码头的脚印。")
    draft = _prepare_draft(client, session_id)
    _review_draft(client, session_id, keeper_id, draft["draft_id"],
                  decision="approve", final_text=draft["draft_text"])
    _submit_action(client, session_id, investigator_id, "我再次查看刚才的脚印。")
    repeated = _prepare_draft(client, session_id)
    assert repeated["structured_action"]["clue_id"] is None
    assert repeated["effects"]["clue_state_effects"] == []
    assert repeated["effects"]["scene_transitions"] == []


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_offtrack_party_draft_preserves_failed_rule_evidence(
    client: TestClient, participant_count: int,
) -> None:
    from tests.test_investigator_luck_spend_workflow import (
        _create_active_session, _record_failed_check, _use_rolls,
    )

    session_id, keeper_id, actor_ids = _create_active_session(
        client, luck_values=(50,) * participant_count,
    )
    service = client.app.state.session_service
    for actor_id in actor_ids:
        _submit_action(client, session_id, actor_id, "我整理行李，等待同伴回来。")
    _use_rolls(client, [99])
    source_id = next(
        action["action_id"]
        for action in service.snapshot_session(session_id)["authoritative_actions"]
        if action["actor_id"] == actor_ids[0]
        and action["structured_action"].get("type") == "free_text_action"
    )
    receipt = _record_failed_check(
        client, session_id, actor_ids[0], source_player_action_id=source_id,
    )
    before = service.snapshot_session(session_id)
    draft = _prepare_draft(client, session_id)
    payload = draft["structured_action"]
    assert payload["clue_id"] is None
    assert payload["source_actor_ids"] == actor_ids
    assert payload["rule_check_receipts"][0]["receipt_action_id"] == receipt["action_id"]
    assert payload["failed_rule_check_count"] == 1
    assert payload["fail_forward_required"] is False
    assert "核心线索仍按" not in draft["draft_text"]
    _review_draft(client, session_id, keeper_id, draft["draft_id"],
                  decision="edit", final_text="整理行装暂未完成，你们继续商量下一步。")
    after = service.snapshot_session(session_id)
    assert after["character_states"] == before["character_states"]
    assert after["scenario"] == before["scenario"]
    for actor_id in actor_ids:
        _submit_action(client, session_id, actor_id, "我准备去码头查看脚印。")


def test_planner_rejects_duplicate_pending_draft(client: TestClient) -> None:
    session_id, keeper_id, investigator_id = _create_fog_harbor_session(client)
    _start_session(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, "我检查码头与钟楼方向的脚印。")
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    first = build_fog_harbor_demo_turn_draft(session)
    client.app.state.session_service.submit_kp_draft(session_id, first.request)
    updated, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)

    with pytest.raises(ValueError, match="draft_already_pending"):
        build_fog_harbor_demo_turn_draft(updated)
