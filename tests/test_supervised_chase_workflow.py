from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.main import create_app
from coc_runner.domain.chase import ChaseDifficulty, ChaseRulesProfile, ChaseStatus
from coc_runner.domain.dice import D100Roll, RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorChaseActionRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    StartCombatContextRequest,
    StartChaseRequest,
    UpdateChaseStageRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot, _import_snapshot


def _start_active_chase_session(
    client: TestClient,
    *,
    include_bystander: bool = True,
) -> tuple[str, int]:
    fast = make_participant("investigator-1", "林舟")
    fast["character"]["attributes"].update(
        {"strength": 70, "dexterity": 75, "size": 55}
    )
    fast["character"]["skills"]["跳跃"] = 70
    steady = make_participant("investigator-2", "周岚")
    steady["character"]["skills"]["跳跃"] = 60
    participants = [fast, steady]
    if include_bystander:
        bystander = make_participant("investigator-3", "顾青")
        bystander["character"]["skills"]["跳跃"] = 55
        participants.append(bystander)
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(
                npcs=[
                    {
                        "npc_id": "npc.runner",
                        "name": "携箱逃客",
                        "role": "可疑逃离者",
                        "keeper_notes": ["SECRET_CHASE_TRUTH"],
                    }
                ]
            ),
            "participants": participants,
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    activate = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activate.status_code == 200
    return session_id, _get_snapshot(client, session_id)["state_version"]


def _fixed_rolls(monkeypatch: pytest.MonkeyPatch, rolls: Iterator[D100Roll]) -> None:
    def fixed_roll(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        del seed
        roll = next(rolls)
        return roll.model_copy(
            update={
                "target": target,
                "bonus_dice": bonus_dice,
                "penalty_dice": penalty_dice,
            }
        )

    monkeypatch.setattr(session_service_module, "roll_d100", fixed_roll)


def _roll(total: int, outcome: RollOutcome) -> D100Roll:
    return D100Roll(
        unit_die=total % 10,
        tens_dice=[(total // 10) % 10],
        selected_tens=(total // 10) % 10,
        total=total,
        target=60,
        outcome=outcome,
    )


def _start_chase(client: TestClient, session_id: str, version: int):
    return client.app.state.session_service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            starting_lead=5,
            escape_threshold=8,
            difficulty=ChaseDifficulty.REGULAR,
            obstacle_label="穿过堆满渔网的窄巷",
            max_rounds=4,
            expected_state_version=version,
        ),
    )


def test_keeper_starts_public_safe_chase_with_derived_movement_rates(
    client: TestClient,
) -> None:
    session_id, version = _start_active_chase_session(client)

    response = _start_chase(client, session_id, version)

    assert response.chase_context.quarry_name == "携箱逃客"
    assert response.chase_context.current_gap == 5
    assert response.chase_context.status == ChaseStatus.ACTIVE
    assert [entry.movement_rate for entry in response.chase_context.pursuers] == [8, 7]
    keeper_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert keeper_view["chase_context"] == investigator_view["chase_context"]
    assert "keeper_notes" not in str(investigator_view["chase_context"])

    bystander_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-3"
    )
    assert bystander_page.status_code == 200
    assert "旁观" in bystander_page.text
    assert "你不是本场追逐者" in bystander_page.text
    assert "SECRET_CHASE_TRUTH" not in bystander_page.text


def test_two_investigators_act_once_per_round_and_keeper_confirms_caught_candidate(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_chase_session(client)
    started = _start_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(30, RollOutcome.HARD_SUCCESS),
                _roll(50, RollOutcome.SUCCESS),
                _roll(10, RollOutcome.EXTREME_SUCCESS),
            ]
        ),
    )
    service = client.app.state.session_service

    first = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=started.state_version,
        ),
    )
    assert first.gap_before == 5
    assert first.gap_after == 2
    assert first.authoritative_action.visibility_scope.value == "public"
    assert first.authoritative_action.structured_action["type"] == (
        "deterministic_chase_check_receipt"
    )

    with pytest.raises(ConflictError, match="本轮已经完成"):
        service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-1",
                skill_name="跳跃",
                expected_state_version=first.state_version,
            ),
        )

    second = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            skill_name="跳跃",
            expected_state_version=first.state_version,
        ),
    )
    assert second.gap_after == 1
    assert second.chase_context.round_number == 2
    assert second.chase_context.acted_actor_ids == []
    assert second.authoritative_action.structured_action["chase_round"] == 1
    assert second.chase_context.action_history[-1].round_number == 1

    third = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=second.state_version,
        ),
    )
    assert third.gap_after == 0
    assert third.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert third.chase_context.outcome_candidate.value == "caught"

    before_wrong_decision = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="候选不一致"):
        service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=KeeperChaseDecision.CONFIRM_ESCAPED,
                expected_state_version=third.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before_wrong_decision

    resolved = service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.CONFIRM_CAUGHT,
            expected_state_version=third.state_version,
        ),
    )
    assert resolved.chase_context.status == ChaseStatus.CAUGHT
    assert resolved.chase_context.resolved_by_operator_id == KEEPER_ID


def test_chase_rejects_stale_bystander_ai_and_unknown_skill_without_mutation(
    client: TestClient,
) -> None:
    session_id, version = _start_active_chase_session(client)
    started = _start_chase(client, session_id, version)
    service = client.app.state.session_service
    baseline = _get_snapshot(client, session_id)

    with pytest.raises(PermissionError, match="不是这场追逐"):
        service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-3",
                skill_name="跳跃",
                expected_state_version=started.state_version,
            ),
        )
    with pytest.raises(ValueError, match="不在当前角色"):
        service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-1",
                skill_name="不存在技能",
                expected_state_version=started.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == baseline

    with pytest.raises(ConflictError):
        service.start_chase_context(
            session_id,
            StartChaseRequest(
                operator_id=KEEPER_ID,
                quarry_id="npc.runner",
                quarry_movement_rate=7,
                pursuer_actor_ids=["investigator-1"],
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == baseline


def test_round_limit_is_only_an_escape_candidate_and_keeper_can_continue_or_abort(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_chase_session(client, include_bystander=False)
    service = client.app.state.session_service
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            starting_lead=3,
            escape_threshold=8,
            max_rounds=1,
            expected_state_version=version,
        ),
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(90, RollOutcome.FAILURE),
                _roll(90, RollOutcome.FAILURE),
            ]
        ),
    )
    first = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=started.state_version,
        ),
    )
    second = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            skill_name="跳跃",
            expected_state_version=first.state_version,
        ),
    )
    assert second.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert second.chase_context.outcome_candidate.value == "escaped"
    assert second.chase_context.outcome_reason == "round_limit"
    assert second.chase_context.current_gap < second.chase_context.escape_threshold

    before_wrong_operator = _get_snapshot(client, session_id)
    with pytest.raises(PermissionError):
        service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id="not-the-keeper",
                decision=KeeperChaseDecision.CONFIRM_ESCAPED,
                expected_state_version=second.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before_wrong_operator

    continued = service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.CONTINUE,
            expected_state_version=second.state_version,
        ),
    )
    assert continued.chase_context.status == ChaseStatus.ACTIVE
    assert continued.chase_context.outcome_candidate is None
    assert continued.chase_context.round_number == 2
    assert continued.chase_context.max_rounds == 2

    aborted = service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.ABORT,
            expected_state_version=continued.state_version,
        ),
    )
    assert aborted.chase_context.status == ChaseStatus.ABORTED
    with pytest.raises(ConflictError, match="已经结束"):
        service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=KeeperChaseDecision.ABORT,
                expected_state_version=aborted.state_version,
            ),
        )


def test_chase_and_combat_are_mutually_exclusive_and_completion_clears_chase(
    client: TestClient,
) -> None:
    session_id, version = _start_active_chase_session(client)
    started = _start_chase(client, session_id, version)
    service = client.app.state.session_service

    with pytest.raises(ValueError, match="追逐尚未结束"):
        service.start_combat_context(
            session_id,
            StartCombatContextRequest(operator_id=KEEPER_ID),
        )
    assert _get_snapshot(client, session_id)["state_version"] == started.state_version

    complete = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "completed"},
    )
    assert complete.status_code == 200
    assert _get_snapshot(client, session_id)["chase_context"] is None


def test_active_chase_round_trips_through_session_export_import(
    client: TestClient,
) -> None:
    session_id, version = _start_active_chase_session(client, include_bystander=False)
    started = _start_chase(client, session_id, version)
    source_snapshot = _get_snapshot(client, session_id)

    imported = _import_snapshot(client, source_snapshot)
    restored = _get_snapshot(client, imported["new_session_id"])

    assert restored["chase_context"] == source_snapshot["chase_context"]
    assert restored["chase_context"]["chase_id"] == started.chase_context.chase_id
    assert restored["chase_context"]["status"] == "active"
    assert restored["session_id"] != session_id


def test_main_keeper_and_investigator_workspaces_complete_supervised_chase_flow(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_chase_session(client, include_bystander=False)

    keeper_before = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_before.status_code == 200
    assert "追逐流程" in keeper_before.text
    assert 'name="rules_profile"' in keeper_before.text
    assert f'<option value="{ChaseRulesProfile.LEGACY_GAP.value}" selected>' in keeper_before.text
    assert "房规默认简化追逐" in keeper_before.text
    assert "开始追逐" in keeper_before.text

    start_response = client.post(
        f"/app/sessions/{session_id}/keeper/chase/start",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(version),
            "quarry_id": "npc.runner",
            "quarry_movement_rate": "7",
            "starting_lead": "1",
            "escape_threshold": "8",
            "max_rounds": "4",
            "difficulty": "regular",
            "obstacle_label": "跃过积水木箱",
        },
    )
    assert start_response.status_code == 200
    assert "已建立 Keeper 监督的追逐" in start_response.text
    assert "携箱逃客" in start_response.text
    assert "等待玩家行动" in start_response.text
    assert "规则模式：legacy_gap（房规简化追逐）" in start_response.text
    assert "不使用 DEX 顺序或行动点" in start_response.text
    assert _get_snapshot(client, session_id)["chase_context"]["rules_profile"] == "legacy_gap"

    investigator_before = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_before.status_code == 200
    assert "追逐现场" in investigator_before.text
    assert "由你选择本轮使用的技能" in investigator_before.text
    assert (
        '<select name="skill_name" required><option value="" selected disabled>'
        '请选择符合当前风险的技能</option>'
    ) in investigator_before.text
    assert "进行本轮追逐检定" in investigator_before.text
    assert "跃过积水木箱" in investigator_before.text
    assert "房规简化追逐" in investigator_before.text
    assert "每轮选择一次关键技能检定" in investigator_before.text
    assert "AP 1/1" not in investigator_before.text
    assert "先做速度检定，再按 DEX 顺序" not in investigator_before.text
    assert "SECRET_CHASE_TRUTH" not in investigator_before.text

    missing_skill = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(_get_snapshot(client, session_id)["state_version"]),
            "skill_name": "",
        },
    )
    assert missing_skill.status_code == 400
    assert _get_snapshot(client, session_id)["chase_context"]["action_history"] == []

    _fixed_rolls(
        monkeypatch,
        iter([_roll(10, RollOutcome.EXTREME_SUCCESS)]),
    )
    action_version = _get_snapshot(client, session_id)["state_version"]
    action_response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(action_version),
            "skill_name": "跳跃",
        },
    )
    assert action_response.status_code == 200
    assert "本轮追逐检定" in action_response.text
    assert "距离：1 → 0" in action_response.text
    assert "等待 Keeper 确认、继续或中止" in action_response.text

    after_action = _get_snapshot(client, session_id)
    assert len(after_action["chase_context"]["action_history"]) == 1
    duplicate_response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(action_version),
            "skill_name": "跳跃",
        },
    )
    assert duplicate_response.status_code in {400, 409}
    duplicate_snapshot = _get_snapshot(client, session_id)
    assert duplicate_snapshot == after_action

    keeper_candidate = client.get(f"/app/sessions/{session_id}/keeper")
    assert "确定性候选：<strong>caught</strong>" in keeper_candidate.text
    assert "确认已经追上" in keeper_candidate.text
    assert "继续追逐一轮" in keeper_candidate.text
    decision_response = client.post(
        f"/app/sessions/{session_id}/keeper/chase/decision",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(after_action["state_version"]),
            "decision": "confirm_caught",
        },
    )
    assert decision_response.status_code == 200
    assert "Keeper 已记录追逐决定" in decision_response.text
    assert "上一场追逐" in decision_response.text
    assert "caught" in decision_response.text

    investigator_after = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "追逐已结束：caught" in investigator_after.text
    assert "SECRET_CHASE_TRUTH" not in investigator_after.text


def test_simplified_chase_stage_updates_only_between_rounds_and_preserves_receipts(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_chase_session(client, include_bystander=False)
    service = client.app.state.session_service
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            starting_lead=5,
            escape_threshold=8,
            difficulty=ChaseDifficulty.REGULAR,
            obstacle_label="湿滑栈道",
            public_stage_goal="越过栈道",
            max_rounds=4,
            expected_state_version=version,
        ),
    )
    before = client.get(f"/app/sessions/{session_id}/keeper")
    assert 'action="/app/sessions/' in before.text
    assert 'name="public_stage_goal"' in before.text
    assert "越过栈道" in before.text
    assert "SECRET_CHASE_TRUTH" not in client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text

    revised = client.post(
        f"/app/sessions/{session_id}/keeper/chase/stage",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(started.state_version),
            "public_stage_goal": "找到防波堤出口",
            "risk_node_label": "铁栅门",
            "difficulty": "hard",
        },
    )
    assert revised.status_code == 200
    assert "追逐阶段已更新" in revised.text
    first_stage = _get_snapshot(client, session_id)["chase_context"]
    assert len(first_stage["stage_history"]) == 1
    assert first_stage["stage_history"][0]["stage_number"] == 1
    assert first_stage["stage_history"][0]["public_goal"] == "找到防波堤出口"
    assert first_stage["difficulty"] == "hard"
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "当前公开阶段目标（阶段 1）：找到防波堤出口" in player_page.text
    assert "铁栅门" in player_page.text
    assert "SECRET_CHASE_TRUTH" not in player_page.text

    _fixed_rolls(
        monkeypatch,
        iter([
            _roll(50, RollOutcome.SUCCESS),
            _roll(50, RollOutcome.SUCCESS),
            _roll(30, RollOutcome.HARD_SUCCESS),
        ]),
    )
    first_action = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=_get_snapshot(client, session_id)["state_version"],
        ),
    )
    assert first_action.effective_success is False
    middle = _get_snapshot(client, session_id)
    assert middle["chase_context"]["action_history"][0]["stage_number"] == 1
    blocked = client.post(
        f"/app/sessions/{session_id}/keeper/chase/stage",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(middle["state_version"]),
            "public_stage_goal": "穿过岔路",
            "risk_node_label": "积水木箱",
            "difficulty": "regular",
        },
    )
    assert blocked.status_code in {400, 409}
    assert _get_snapshot(client, session_id) == middle

    service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            skill_name="跳跃",
            expected_state_version=middle["state_version"],
        ),
    )
    round_two = _get_snapshot(client, session_id)
    assert round_two["chase_context"]["round_number"] == 2
    updated = service.update_chase_stage(
        session_id,
        UpdateChaseStageRequest(
            operator_id=KEEPER_ID,
            public_stage_goal="穿过岔路",
            risk_node_label="积水木箱",
            difficulty=ChaseDifficulty.REGULAR,
            expected_state_version=round_two["state_version"],
        ),
    )
    assert updated.chase_context.current_gap == round_two["chase_context"]["current_gap"]
    assert [item.stage_number for item in updated.chase_context.stage_history] == [1, 2]
    assert [item.started_round for item in updated.chase_context.stage_history] == [1, 2]
    with pytest.raises(ConflictError):
        service.update_chase_stage(
            session_id,
            UpdateChaseStageRequest(
                operator_id=KEEPER_ID,
                public_stage_goal="过期提交",
                risk_node_label="过期障碍",
                difficulty=ChaseDifficulty.EXTREME,
                expected_state_version=round_two["state_version"],
            ),
        )
    third_action = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=updated.state_version,
        ),
    )
    assert third_action.effective_success is True
    final = _get_snapshot(client, session_id)["chase_context"]
    assert [item["stage_number"] for item in final["action_history"]] == [1, 1, 2]
    assert [item["difficulty"] for item in final["action_history"]] == ["hard", "hard", "regular"]
    assert final["stage_history"][0]["risk_node_label"] == "铁栅门"
    assert final["stage_history"][1]["risk_node_label"] == "积水木箱"
    assert "阶段 2" in client.get(f"/app/sessions/{session_id}/keeper").text
    with TestClient(create_app(client.app.state.settings)) as resumed:
        restored = _get_snapshot(resumed, session_id)["chase_context"]
        assert restored["stage_history"] == final["stage_history"]
        assert restored["action_history"] == final["action_history"]
        assert "穿过岔路" in resumed.get(
            f"/app/sessions/{session_id}/investigator/investigator-2"
        ).text


def test_chase_stage_change_rejects_wrong_keeper_and_positioned_chase(
    client: TestClient,
) -> None:
    session_id, version = _start_active_chase_session(client, include_bystander=False)
    started = _start_chase(client, session_id, version)
    original = _get_snapshot(client, session_id)
    with pytest.raises(PermissionError):
        client.app.state.session_service.update_chase_stage(
            session_id,
            UpdateChaseStageRequest(
                operator_id="investigator-1",
                public_stage_goal="夺取箱子",
                risk_node_label="拐角",
                difficulty=ChaseDifficulty.HARD,
                expected_state_version=started.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == original

    malicious = '<img src=x onerror=alert(1)>'
    safe_stage = client.post(
        f"/app/sessions/{session_id}/keeper/chase/stage",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(started.state_version),
            "public_stage_goal": malicious,
            "risk_node_label": "拐角 <script>alert(1)</script>",
            "difficulty": "hard",
        },
    )
    assert safe_stage.status_code == 200
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert malicious not in safe_stage.text
    assert malicious not in player_page.text
    assert "&lt;img src=x onerror=alert(1)&gt;" in player_page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in player_page.text

    positioned_id, positioned_version = _start_active_chase_session(
        client, include_bystander=False
    )
    positioned = client.app.state.session_service.start_chase_context(
        positioned_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            expected_state_version=positioned_version,
        ),
    )
    with pytest.raises(ValueError, match="只有房规简化追逐"):
        client.app.state.session_service.update_chase_stage(
            positioned_id,
            UpdateChaseStageRequest(
                operator_id=KEEPER_ID,
                public_stage_goal="夺取箱子",
                risk_node_label="拐角",
                difficulty=ChaseDifficulty.HARD,
                expected_state_version=positioned.state_version,
            ),
        )
    assert _get_snapshot(client, positioned_id)["chase_context"]["stage_history"] == []
