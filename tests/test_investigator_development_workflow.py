from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import (
    DiceExecutionRequest,
    DiceCheckKind,
    LocalDiceExecutionBackend,
)
from coc_runner.domain.chase import ChaseDifficulty
from coc_runner.domain.development import (
    COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE,
    COC7_DEVELOPMENT_RULE_REFERENCE,
    COC7_LUCK_RECOVERY_RULE_REFERENCE,
    is_development_excluded_skill,
    resolve_luck_recovery,
    resolve_skill_development,
    resolve_skill_mastery_sanity,
    skill_development_mark_eligibility,
)
from coc_runner.domain.dice import D100Roll, RollOutcome, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    CloseDevelopmentPhaseRequest,
    InvestigatorChaseActionRequest,
    InvestigatorFirstAidRequest,
    InvestigatorLuckRecoveryRequest,
    InvestigatorMeleeAttackRequest,
    InvestigatorPushedCheckExecutionRequest,
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    InvestigatorSkillDevelopmentRequest,
    KeeperPushCheckDecision,
    KeeperPushCheckDecisionRequest,
    LanguagePreference,
    OpenDevelopmentPhaseRequest,
    SessionState,
    SessionStatus,
    StartChaseRequest,
    UpdateSessionLifecycleRequest,
)
from tests.helpers import make_participant, make_scenario


KEEPER_ID = "keeper-development-test"


def _scripted_roller(
    totals: list[int],
    captured: list[tuple[int, int, int]] | None = None,
) -> Callable[..., D100Roll]:
    iterator: Iterator[int] = iter(totals)

    def roll(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(iterator)
        if captured is not None:
            captured.append((target, bonus_dice, penalty_dice))
        selected_tens = 0 if total == 100 else total // 10
        unit_die = 0 if total == 100 else total % 10
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    return roll


def _scripted_development_roller(
    expected: list[tuple[int, int]],
) -> Callable[[int], int]:
    iterator = iter(expected)

    def roll(sides: int) -> int:
        expected_sides, value = next(iterator)
        assert sides == expected_sides
        return value

    return roll


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 1,
    mastery_skill: bool = False,
) -> str:
    participants = [
        make_participant(f"investigator-{index}", f"调查员{index}")
        for index in range(1, participant_count + 1)
    ]
    participants[0]["character"]["skills"].update(
        {
            "信用评级": 45,
            "克苏鲁神话": 10,
            "密码分析": 89 if mastery_skill else 65,
        }
    )
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(),
            "participants": participants,
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=session.state_version,
        ),
    )
    return session_id


def _snapshot(client: TestClient, session_id: str) -> SessionState:
    return client.app.state.session_service._load_session(
        session_id,
        language=LanguagePreference.ZH_CN,
    )


def _pause_session(client: TestClient, session_id: str) -> SessionState:
    service = client.app.state.session_service
    session = _snapshot(client, session_id)
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.PAUSED,
            expected_state_version=session.state_version,
        ),
    )
    return _snapshot(client, session_id)


def _open_phase(
    client: TestClient,
    session_id: str,
    *,
    luck_recovery_enabled: bool = True,
) -> SessionState:
    service = client.app.state.session_service
    session = _snapshot(client, session_id)
    service.open_investigator_development_phase(
        session_id,
        OpenDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            interval_label="第一章结束",
            interval_confirmed=True,
            luck_recovery_enabled=luck_recovery_enabled,
            expected_state_version=session.state_version,
        ),
    )
    return _snapshot(client, session_id)


def test_development_rules_match_core_rulebook_and_blank_sheet() -> None:
    assert is_development_excluded_skill("信用评级") is True
    assert is_development_excluded_skill("Credit Rating") is True
    assert is_development_excluded_skill("克苏鲁神话") is True
    assert is_development_excluded_skill("Cthulhu Mythos") is True
    assert skill_development_mark_eligibility(
        skill_name="侦查",
        check_succeeded=True,
        bonus_dice=0,
    ) == (True, "eligible")
    assert skill_development_mark_eligibility(
        skill_name="侦查",
        check_succeeded=True,
        bonus_dice=1,
    ) == (False, "bonus_dice_used")
    assert skill_development_mark_eligibility(
        skill_name="侦查",
        check_succeeded=False,
        bonus_dice=0,
    ) == (False, "check_failed")

    failed = resolve_skill_development(
        current_skill=70,
        improvement_roll=70,
        increase_roll=None,
    )
    assert failed.improvement_succeeded is False
    assert failed.skill_after == 70
    above_one_hundred = resolve_skill_development(
        current_skill=100,
        improvement_roll=97,
        increase_roll=10,
    )
    assert above_one_hundred.improvement_succeeded is True
    assert above_one_hundred.skill_after == 110

    luck = resolve_luck_recovery(
        current_luck=95,
        recovery_roll=96,
        increase_roll=10,
    )
    assert luck.luck_increase_rolled == 10
    assert luck.luck_recovered == 4
    assert luck.luck_after == 99

    mastery = resolve_skill_mastery_sanity(
        skill_before=89,
        skill_after=92,
        current_sanity=88,
        cthulhu_mythos=8,
        sanity_die_results=(4, 5),
    )
    assert mastery.mastery_reached is True
    assert mastery.maximum_sanity == 91
    assert mastery.sanity_recovered == 3
    assert mastery.sanity_after == 91
    assert "COC7th核心规则书" in COC7_DEVELOPMENT_RULE_REFERENCE
    assert "幸运恢复" in COC7_LUCK_RECOVERY_RULE_REFERENCE
    assert "COC七版规则空白卡" in COC7_CHARACTER_SHEET_DEVELOPMENT_REFERENCE


def test_d100_and_attack_contracts_accept_skills_above_one_hundred() -> None:
    assert evaluate_d100_roll(24, 120) == RollOutcome.EXTREME_SUCCESS
    assert evaluate_d100_roll(60, 120) == RollOutcome.HARD_SUCCESS
    assert evaluate_d100_roll(99, 120) == RollOutcome.SUCCESS
    assert evaluate_d100_roll(100, 120) == RollOutcome.FUMBLE
    request = DiceExecutionRequest(
        session_id="session-development",
        actor_id="investigator-1",
        check_kind=DiceCheckKind.OPPOSED,
        label="剑术",
        target_value=110,
        opposed_label="闪避",
        opposed_target_value=105,
    )
    assert request.target_value == 110
    assert request.opposed_target_value == 105
    melee = InvestigatorMeleeAttackRequest(
        actor_id="investigator-1",
        target_actor_id="investigator-2",
        attack_label="剑术",
        attack_target_value=110,
        defense_mode="dodge",
        defense_label="闪避",
        defense_target_value=105,
    )
    assert melee.attack_target_value == 110


def test_success_marks_once_but_bonus_failure_and_excluded_skills_do_not(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([30, 40, 20, 90, 20, 5, 20])
    )

    results = []
    checks = [
        ("图书馆使用", 0, 0),
        ("图书馆使用", 0, 0),
        ("心理学", 1, 0),
        ("侦查", 0, 0),
        ("信用评级", 0, 0),
        ("克苏鲁神话", 0, 0),
        ("密码分析", 0, 1),
    ]
    for skill_name, bonus_dice, penalty_dice in checks:
        session = _snapshot(client, session_id)
        results.append(
            service.perform_investigator_skill_check(
                session_id,
                InvestigatorSkillCheckRequest(
                    actor_id="investigator-1",
                    skill_name=skill_name,
                    bonus_dice=bonus_dice,
                    penalty_dice=penalty_dice,
                    expected_state_version=session.state_version,
                ),
            )
        )

    assert results[0].development_mark_added is True
    assert results[1].development_mark_eligible is True
    assert results[1].development_mark_added is False
    assert results[1].development_mark_reason == "already_marked"
    assert results[2].development_mark_reason == "bonus_dice_used"
    assert results[3].development_mark_reason == "check_failed"
    assert results[4].development_mark_reason == "skill_excluded"
    assert results[5].development_mark_reason == "skill_excluded"
    assert results[6].development_mark_added is True
    snapshot = _snapshot(client, session_id)
    assert [
        mark.skill_name
        for mark in snapshot.character_states["investigator-1"].skill_development_marks
    ] == ["图书馆使用", "密码分析"]
    for actor_id in ("investigator-2", "investigator-3", "investigator-4"):
        assert snapshot.character_states[actor_id].skill_development_marks == []


def test_pushed_success_adds_mark_after_the_original_failure(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([90, 20])
    )
    session = _snapshot(client, session_id)
    failed = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=session.state_version,
        ),
    )
    assert failed.success is False
    assert failed.development_mark_added is False
    requested = service.request_investigator_pushed_check(
        session_id,
        InvestigatorPushCheckRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=failed.authoritative_action.action_id,
            justification="改用逐行比对并复查字符间距。",
            expected_state_version=failed.state_version,
        ),
    )
    decided = service.decide_investigator_pushed_check(
        session_id,
        KeeperPushCheckDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperPushCheckDecision.APPROVE,
            failure_consequence="错误归档会令后续检索承受一枚惩罚骰。",
            expected_state_version=requested.state_version,
        ),
        push_request_action_id=requested.push_request_action_id,
    )
    pushed = service.perform_investigator_pushed_check(
        session_id,
        InvestigatorPushedCheckExecutionRequest(
            actor_id="investigator-1",
            push_authorization_action_id=decided.authoritative_action.action_id,
            expected_state_version=decided.state_version,
        ),
    )
    assert pushed.success is True
    assert pushed.authoritative_action.structured_action["development_mark_added"] is True
    assert [
        mark.skill_name
        for mark in _snapshot(client, session_id)
        .character_states["investigator-1"]
        .skill_development_marks
    ] == ["密码分析"]


def test_chase_marks_only_when_the_roll_meets_the_effective_difficulty(
    client: TestClient,
) -> None:
    participant = make_participant("investigator-1", "追逐调查员")
    participant["character"]["skills"]["跳跃"] = 65
    created = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(
                npcs=[
                    {
                        "npc_id": "npc.runner",
                        "name": "携箱逃客",
                        "role": "公开目标",
                        "keeper_notes": ["仅 Keeper 可见"],
                    }
                ]
            ),
            "participants": [participant],
        },
    )
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    service = client.app.state.session_service
    initial = _snapshot(client, session_id)
    activated = service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=initial.state_version,
        ),
    )
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1"],
            starting_lead=4,
            escape_threshold=9,
            difficulty=ChaseDifficulty.HARD,
            obstacle_label="跨过湿滑栈桥",
            max_rounds=3,
            expected_state_version=activated.state_version,
        ),
    )
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([40, 30])
    )
    regular_only = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=started.state_version,
        ),
    )
    assert regular_only.roll.outcome == RollOutcome.SUCCESS
    assert regular_only.effective_success is False
    assert regular_only.authoritative_action.structured_action[
        "development_mark_added"
    ] is False
    hard_success = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            skill_name="跳跃",
            expected_state_version=regular_only.state_version,
        ),
    )
    assert hard_success.effective_success is True
    assert hard_success.authoritative_action.structured_action[
        "development_mark_added"
    ] is True


def test_first_aid_success_marks_the_healers_skill_only(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    session = _snapshot(client, session_id)
    expected_version = session.state_version
    healer = next(
        participant
        for participant in session.participants
        if participant.actor_id == "investigator-2"
    )
    healer.character.skills["急救"] = 60
    target_state = session.character_states["investigator-1"]
    target_state.current_hit_points = 0
    target_state.heavy_wound_active = True
    target_state.is_unconscious = True
    target_state.is_dying = True
    target_state.rescue_window_open = True
    session.state_version += 1
    service.repository.save(
        session,
        reason="development_first_aid_fixture",
        expected_version=expected_version,
    )
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20])
    )
    result = service.perform_investigator_first_aid(
        session_id,
        InvestigatorFirstAidRequest(
            actor_id="investigator-2",
            target_actor_id="investigator-1",
            skill_name="急救",
            expected_state_version=session.state_version,
        ),
    )
    assert result.success is True
    snapshot = _snapshot(client, session_id)
    assert [
        mark.skill_name
        for mark in snapshot.character_states["investigator-2"].skill_development_marks
    ] == ["急救"]
    assert snapshot.character_states["investigator-1"].skill_development_marks == []


def test_keeper_supervised_growth_luck_mastery_and_resume_use_updated_skill(
    client: TestClient,
) -> None:
    session_id = _start_session(client, mastery_skill=True)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20])
    )
    session = _snapshot(client, session_id)
    marked = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=session.state_version,
        ),
    )
    assert marked.development_mark_added is True

    paused = _pause_session(client, session_id)
    opened = service.open_investigator_development_phase(
        session_id,
        OpenDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            interval_label="第一章结束",
            interval_confirmed=True,
            luck_recovery_enabled=True,
            expected_state_version=paused.state_version,
        ),
    )
    assert opened.phase.status.value == "open"
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([97, 80])
    )
    service.development_die_roller = _scripted_development_roller(
        [(10, 3), (6, 4), (6, 5), (10, 10)]
    )
    grown = service.perform_investigator_skill_development(
        session_id,
        InvestigatorSkillDevelopmentRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=opened.state_version,
        ),
    )
    assert grown.record.improvement_succeeded is True
    assert grown.record.skill_before == 89
    assert grown.record.skill_after == 92
    assert grown.record.sanity_recovered == 9
    assert grown.authoritative_event.visibility_scope.value == "investigator_private"
    after_growth = _snapshot(client, session_id)
    assert after_growth.character_states["investigator-1"].skill_baseline["密码分析"] == 92
    assert after_growth.character_states["investigator-1"].current_sanity == 69
    assert after_growth.character_states["investigator-1"].skill_development_marks == []

    with pytest.raises(ConflictError, match="重新加载"):
        service.perform_investigator_skill_development(
            session_id,
            InvestigatorSkillDevelopmentRequest(
                actor_id="investigator-1",
                skill_name="密码分析",
                expected_state_version=opened.state_version,
            ),
        )
    luck = service.perform_investigator_luck_recovery(
        session_id,
        InvestigatorLuckRecoveryRequest(
            actor_id="investigator-1",
            expected_state_version=after_growth.state_version,
        ),
    )
    assert luck.record.recovery_succeeded is True
    assert luck.record.luck_before == 50
    assert luck.record.luck_after == 60
    with pytest.raises(ConflictError, match="已经处理"):
        service.perform_investigator_luck_recovery(
            session_id,
            InvestigatorLuckRecoveryRequest(
                actor_id="investigator-1",
                expected_state_version=after_growth.state_version,
            ),
        )

    after_luck = _snapshot(client, session_id)
    closed = service.close_investigator_development_phase(
        session_id,
        CloseDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            expected_state_version=after_luck.state_version,
        ),
    )
    assert closed.phase.status.value == "closed"
    closed_session = _snapshot(client, session_id)
    assert closed_session.active_development_phase is None
    assert len(closed_session.development_phase_history) == 1
    restored = SessionState.model_validate(closed_session.model_dump(mode="json"))
    assert restored.character_states["investigator-1"].skill_baseline["密码分析"] == 92

    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=closed_session.state_version,
        ),
    )
    captured: list[tuple[int, int, int]] = []
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([50], captured)
    )
    resumed = _snapshot(client, session_id)
    service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=resumed.state_version,
        ),
    )
    assert captured == [(92, 0, 0)]


def test_phase_gate_requires_keeper_interval_and_explicit_skip(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    service = client.app.state.session_service
    active = _snapshot(client, session_id)
    with pytest.raises(ValueError, match="暂停或已完成"):
        service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=KEEPER_ID,
                interval_label="错误时点",
                interval_confirmed=True,
                expected_state_version=active.state_version,
            ),
        )
    paused = _pause_session(client, session_id)
    with pytest.raises(ValueError, match="必须确认"):
        service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=KEEPER_ID,
                interval_label="未确认时点",
                interval_confirmed=False,
                expected_state_version=paused.state_version,
            ),
        )
    opened = _open_phase(client, session_id)
    with pytest.raises(ValueError, match="尚未处理幸运恢复"):
        service.close_investigator_development_phase(
            session_id,
            CloseDevelopmentPhaseRequest(
                operator_id=KEEPER_ID,
                expected_state_version=opened.state_version,
            ),
        )
    with pytest.raises(ValueError, match="幕间成长"):
        service.update_keeper_session_lifecycle(
            session_id,
            UpdateSessionLifecycleRequest(
                operator_id=KEEPER_ID,
                target_status=SessionStatus.ACTIVE,
                expected_state_version=opened.state_version,
            ),
        )
    closed = service.close_investigator_development_phase(
        session_id,
        CloseDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            skip_remaining_confirmed=True,
            expected_state_version=opened.state_version,
        ),
    )
    assert closed.phase.skipped_remaining is True
    assert closed.phase.unresolved_luck_actor_ids_at_close == ["investigator-1"]


def test_luck_recovery_requires_an_explicit_end_of_play_session_interval(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    _pause_session(client, session_id)
    opened = _open_phase(
        client,
        session_id,
        luck_recovery_enabled=False,
    )
    service = client.app.state.session_service
    assert opened.active_development_phase is not None
    assert opened.active_development_phase.luck_recovery_enabled is False
    with pytest.raises(ValueError, match="未启用"):
        service.perform_investigator_luck_recovery(
            session_id,
            InvestigatorLuckRecoveryRequest(
                actor_id="investigator-1",
                expected_state_version=opened.state_version,
            ),
        )
    closed = service.close_investigator_development_phase(
        session_id,
        CloseDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            expected_state_version=opened.state_version,
        ),
    )
    assert closed.phase.unresolved_luck_actor_ids_at_close == []


def test_four_investigator_views_isolate_marks_luck_and_private_receipts(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20])
    )
    session = _snapshot(client, session_id)
    service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=session.state_version,
        ),
    )
    _pause_session(client, session_id)
    opened = _open_phase(client, session_id)
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([80])
    )
    service.development_die_roller = _scripted_development_roller([(10, 4)])
    luck = service.perform_investigator_luck_recovery(
        session_id,
        InvestigatorLuckRecoveryRequest(
            actor_id="investigator-1",
            expected_state_version=opened.state_version,
        ),
    )

    target_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    other_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
    ).json()
    keeper_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert [
        mark["skill_name"]
        for mark in target_view["own_character_state"]["skill_development_marks"]
    ] == ["密码分析"]
    assert other_view["own_character_state"]["skill_development_marks"] == []
    assert other_view["visible_character_states_by_actor"] == {}
    assert target_view["active_development_phase"][
        "luck_recovery_completed_actor_ids"
    ] == ["investigator-1"]
    assert other_view["active_development_phase"][
        "luck_recovery_completed_actor_ids"
    ] == []
    assert luck.message in [event["text"] for event in target_view["visible_events"]]
    assert luck.message not in [event["text"] for event in other_view["visible_events"]]
    assert set(
        keeper_view["active_development_phase"][
            "luck_recovery_completed_actor_ids"
        ]
    ) == {"investigator-1"}
    assert "visible_character_states_by_actor" in keeper_view


def test_ai_investigator_cannot_execute_human_development_actions(
    client: TestClient,
) -> None:
    participants = [
        make_participant("investigator-1", "人类调查员"),
        make_participant("ai-investigator-1", "AI 调查员", kind="ai"),
    ]
    created = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(),
            "participants": participants,
        },
    )
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    service = client.app.state.session_service
    initial = _snapshot(client, session_id)
    activated = service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=initial.state_version,
        ),
    )
    paused = service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.PAUSED,
            expected_state_version=activated.state_version,
        ),
    )
    opened = service.open_investigator_development_phase(
        session_id,
        OpenDevelopmentPhaseRequest(
            operator_id=KEEPER_ID,
            interval_label="本次游戏结束",
            interval_confirmed=True,
            luck_recovery_enabled=True,
            expected_state_version=paused.state_version,
        ),
    )
    assert opened.phase.eligible_actor_ids == ["investigator-1"]
    with pytest.raises(PermissionError, match="人类调查员"):
        service.perform_investigator_luck_recovery(
            session_id,
            InvestigatorLuckRecoveryRequest(
                actor_id="ai-investigator-1",
                expected_state_version=opened.state_version,
            ),
        )


def test_app_routes_render_and_process_supervised_development(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20])
    )
    session = _snapshot(client, session_id)
    service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="密码分析",
            expected_state_version=session.state_version,
        ),
    )
    paused = _pause_session(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "幕间成长" in keeper_page.text
    assert "核心规则书 5.11" in keeper_page.text
    assert "空白人物卡" in keeper_page.text

    opened = client.post(
        f"/app/sessions/{session_id}/keeper/development/open",
        data={
            "operator_id": KEEPER_ID,
            "interval_label": "第一章结束",
            "interval_confirmed": "true",
            "luck_recovery_enabled": "true",
            "expected_state_version": str(paused.state_version),
        },
    )
    assert opened.status_code == 200
    assert "幕间成长阶段已更新" in opened.text
    keeper_open_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "调查员1：成长勾 1；幸运恢复 待处理" in keeper_open_page.text
    assert "核心规则书 5.11" in keeper_open_page.text
    assert "空白人物卡" in keeper_open_page.text
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_page.status_code == 200
    assert "幕间成长：第一章结束" in investigator_page.text
    assert "密码分析" in investigator_page.text
    assert "/development/skill" in investigator_page.text
    assert "/development/luck" in investigator_page.text

    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([97, 80])
    )
    service.development_die_roller = _scripted_development_roller([(10, 2), (10, 4)])
    current = _snapshot(client, session_id)
    grown = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/development/skill",
        data={
            "skill_name": "密码分析",
            "expected_state_version": str(current.state_version),
        },
    )
    assert grown.status_code == 200
    assert "技能成长已处理" in grown.text
    current = _snapshot(client, session_id)
    recovered = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/development/luck",
        data={"expected_state_version": str(current.state_version)},
    )
    assert recovered.status_code == 200
    assert "幸运恢复已处理" in recovered.text
    current = _snapshot(client, session_id)
    closed = client.post(
        f"/app/sessions/{session_id}/keeper/development/close",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(current.state_version),
        },
    )
    assert closed.status_code == 200
    assert "阶段状态：closed" in closed.text
