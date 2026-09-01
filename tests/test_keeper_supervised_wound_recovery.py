from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.chase import ChaseDifficulty
from coc_runner.domain.dice import D100Roll, RollOutcome, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KeeperWoundRecoveryRequest,
    LanguagePreference,
    PendingDamageContext,
    SessionState,
    StartChaseRequest,
    StartCombatContextRequest,
)
from coc_runner.domain.recovery import (
    RecoveryRestQuality,
    WOUND_RECOVERY_RULE_REFERENCE,
    WOUND_RECOVERY_SHEET_REFERENCE,
    WoundRecoveryTrack,
    resolve_recovery_check_modifier,
    resolve_wound_recovery,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot, _import_snapshot


def _start_session(client: TestClient, *, participant_count: int = 4) -> str:
    participants = [
        make_participant(f"investigator-{index}", f"调查员{index}")
        for index in range(1, participant_count + 1)
    ]
    participants[1]["character"]["skills"]["医学"] = 70
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(
                npcs=[
                    {
                        "npc_id": "npc.runner",
                        "name": "离场证人",
                        "role": "公开身份",
                        "keeper_notes": ["SECRET_RECOVERY_TEST"],
                    }
                ]
            ),
            "participants": participants,
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200
    return session_id


def _injure(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str = "investigator-1",
    hit_points: int,
    heavy_wound: bool,
    stable_unconscious: bool = False,
) -> int:
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    state = session.character_states[actor_id]
    state.current_hit_points = hit_points
    state.heavy_wound_active = heavy_wound
    state.is_unconscious = stable_unconscious
    state.is_stable = stable_unconscious
    state.is_dying = False
    state.rescue_window_open = False
    state.death_confirmed = False
    service._sync_wound_condition_labels(state)
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_wound_recovery_fixture",
        expected_version=expected_version,
    )
    return session.state_version


def _scripted_roller(
    totals: list[int],
    captured: list[tuple[int, int, int]],
):
    iterator: Iterator[int] = iter(totals)

    def roll(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(iterator)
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


def test_rule_module_resolves_regular_and_major_wound_recovery() -> None:
    regular = resolve_wound_recovery(
        current_hit_points=8,
        max_hit_points=11,
        heavy_wound_active=False,
        elapsed_days=10,
    )
    assert regular.track == WoundRecoveryTrack.REGULAR_DAILY
    assert regular.hp_recovered == 3
    assert regular.hp_after == 11

    major = resolve_wound_recovery(
        current_hit_points=1,
        max_hit_points=11,
        heavy_wound_active=True,
        elapsed_days=7,
        constitution_outcome=RollOutcome.EXTREME_SUCCESS,
        recovery_die_results=(2, 3),
    )
    assert major.track == WoundRecoveryTrack.MAJOR_WEEKLY
    assert major.recovery_dice_expression == "2d3"
    assert major.hp_after == 6
    assert major.heavy_wound_cleared is True

    failed = resolve_wound_recovery(
        current_hit_points=1,
        max_hit_points=11,
        heavy_wound_active=True,
        elapsed_days=7,
        constitution_outcome=RollOutcome.FAILURE,
    )
    assert failed.hp_recovered == 0
    assert failed.heavy_wound_after is True


def test_recovery_modifiers_cancel_and_cap_at_two_dice() -> None:
    assert resolve_recovery_check_modifier(
        rest_quality=RecoveryRestQuality.GOOD,
        medical_outcome=RollOutcome.SUCCESS,
    ) == (2, 0)
    assert resolve_recovery_check_modifier(
        rest_quality=RecoveryRestQuality.GOOD,
        medical_outcome=RollOutcome.FUMBLE,
    ) == (0, 0)
    assert resolve_recovery_check_modifier(
        rest_quality=RecoveryRestQuality.POOR,
        medical_outcome=RollOutcome.FUMBLE,
    ) == (0, 2)


def test_keeper_records_regular_recovery_privately_in_a_four_investigator_session(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    version = _injure(client, session_id, hit_points=5, heavy_wound=False)
    before = _get_snapshot(client, session_id)

    response = client.app.state.session_service.record_keeper_wound_recovery(
        session_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            elapsed_days=3,
            elapsed_interval_confirmed=True,
        ),
    )

    assert response.recovery.track == WoundRecoveryTrack.REGULAR_DAILY
    assert response.recovery.hp_before == 5
    assert response.recovery.hp_recovered == 3
    assert response.recovery.hp_after == 8
    assert response.recovery.rules_reference == WOUND_RECOVERY_RULE_REFERENCE
    assert response.recovery.character_sheet_reference == WOUND_RECOVERY_SHEET_REFERENCE
    assert response.authoritative_event.visibility_scope.value == "investigator_private"
    after = _get_snapshot(client, session_id)
    assert after["character_states"]["investigator-1"]["current_hit_points"] == 8
    assert len(after["character_states"]["investigator-1"]["wound_recovery_history"]) == 1
    for actor_id in ("investigator-2", "investigator-3", "investigator-4"):
        assert after["character_states"][actor_id] == before["character_states"][actor_id]
        view = client.get(
            f"/sessions/{session_id}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        ).json()
        assert response.message not in [event["text"] for event in view["visible_events"]]
    target_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert response.message in [event["text"] for event in target_view["visible_events"]]

    with pytest.raises(ConflictError, match="重新加载"):
        client.app.state.session_service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=version,
                elapsed_days=1,
                elapsed_interval_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == after

    restored = SessionState.model_validate(after).model_dump(mode="json")
    assert restored["character_states"]["investigator-1"]["wound_recovery_history"] == after[
        "character_states"
    ]["investigator-1"]["wound_recovery_history"]


def test_major_wound_week_uses_medicine_and_rest_then_clears_at_half_hp(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_session(client, participant_count=3)
    version = _injure(
        client,
        session_id,
        hit_points=1,
        heavy_wound=True,
        stable_unconscious=True,
    )
    captured: list[tuple[int, int, int]] = []
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20, 10], captured)
    )
    recovery_results = iter([2, 3])
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: next(recovery_results),
    )

    response = client.app.state.session_service.record_keeper_wound_recovery(
        session_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            elapsed_days=7,
            rest_quality=RecoveryRestQuality.GOOD,
            medical_caregiver_actor_id="investigator-2",
            elapsed_interval_confirmed=True,
        ),
    )

    assert captured == [(70, 0, 0), (55, 2, 0)]
    assert response.recovery.medical_skill_roll is not None
    assert response.recovery.constitution_roll is not None
    assert response.recovery.constitution_roll.outcome == RollOutcome.EXTREME_SUCCESS
    assert response.recovery.recovery_dice_expression == "2d3"
    assert response.recovery.recovery_die_results == [2, 3]
    assert response.recovery.hp_after == 6
    assert response.recovery.heavy_wound_after is False
    assert response.authoritative_event.visibility_scope.value == "shared_subset"
    snapshot = _get_snapshot(client, session_id)
    target_state = snapshot["character_states"]["investigator-1"]
    assert target_state["heavy_wound_active"] is False
    assert target_state["is_unconscious"] is False
    assert target_state["is_stable"] is False
    caregiver_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
    ).json()
    unrelated_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-3"},
    ).json()
    assert response.message in [event["text"] for event in caregiver_view["visible_events"]]
    assert response.message not in [event["text"] for event in unrelated_view["visible_events"]]


def test_failed_major_wound_recovery_records_zero_hp_and_keeps_major_wound(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _injure(client, session_id, hit_points=4, heavy_wound=True)
    captured: list[tuple[int, int, int]] = []
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([90], captured)
    )

    response = client.app.state.session_service.record_keeper_wound_recovery(
        session_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            elapsed_days=7,
            rest_quality=RecoveryRestQuality.POOR,
            elapsed_interval_confirmed=True,
        ),
    )

    assert captured == [(55, 0, 1)]
    assert response.recovery.hp_recovered == 0
    assert response.recovery.hp_after == 4
    assert response.recovery.recovery_dice_expression is None
    assert response.recovery.heavy_wound_after is True


def test_recovery_rejects_unconfirmed_time_and_active_combat_without_mutation(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _injure(client, session_id, hit_points=5, heavy_wound=False)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="明确确认"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=version,
                elapsed_days=1,
                elapsed_interval_confirmed=False,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    started = service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    combat_snapshot = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="战斗尚未结束"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=started.state_version,
                elapsed_days=1,
                elapsed_interval_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == combat_snapshot


def test_recovery_rejects_active_chase_pending_damage_and_regular_care_options(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _injure(client, session_id, hit_points=5, heavy_wound=False)
    service = client.app.state.session_service

    with pytest.raises(ValueError, match="不使用休养环境或医学奖励骰"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=version,
                elapsed_days=1,
                medical_caregiver_actor_id="investigator-2",
                elapsed_interval_confirmed=True,
            ),
        )
    unchanged = _get_snapshot(client, session_id)

    chase = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1"],
            starting_lead=3,
            escape_threshold=8,
            difficulty=ChaseDifficulty.REGULAR,
            obstacle_label="穿过走廊",
            max_rounds=3,
            expected_state_version=unchanged["state_version"],
        ),
    )
    chase_snapshot = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="追逐尚未结束"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=chase.state_version,
                elapsed_days=1,
                elapsed_interval_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == chase_snapshot

    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.chase_context = None
    session.character_states["investigator-2"].pending_damage_context = PendingDamageContext(
        source_actor_id="investigator-2",
        target_actor_id="investigator-1",
        target_display_name="调查员1",
        attack_mode="melee",
        attack_label="拳击",
    )
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_pending_damage_recovery_blocker",
        expected_version=expected_version,
    )
    pending_snapshot = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="待结算伤害"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=pending_snapshot["state_version"],
                elapsed_days=1,
                elapsed_interval_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == pending_snapshot


def test_main_and_legacy_keeper_pages_record_regular_recovery_with_version_gate(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _injure(client, session_id, hit_points=5, heavy_wound=False)

    main_page = client.get(f"/app/sessions/{session_id}/keeper")
    legacy_page = client.get(f"/playtest/sessions/{session_id}/keeper")
    for page in (main_page, legacy_page):
        assert page.status_code == 200
        assert "Keeper 监督的伤势恢复" in page.text
        assert "记录普通伤势恢复" in page.text
        assert "COC7th核心规则书v1.2.1.pdf · p96（PDF p104）" in page.text
        assert "COC七版规则空白卡.xlsx · 人物卡 B125:L129" in page.text
        assert f'name="expected_state_version" value="{version}"' in page.text

    response = client.post(
        f"/app/sessions/{session_id}/keeper/wounds/investigator-1/recover",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_days": 2,
            "rest_quality": "standard",
            "elapsed_interval_confirmed": "true",
        },
    )
    assert response.status_code == 200
    assert "经过 2 天休养，恢复 2 HP" in response.text
    assert "最近恢复：2 天 · +2 HP · 5 → 7" in response.text
    investigator_main = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    investigator_legacy = client.get(
        f"/playtest/sessions/{session_id}/investigator/investigator-1"
    )
    for page in (investigator_main, investigator_legacy):
        assert page.status_code == 200
        assert "最近伤势恢复：2 天 · +2 HP · 5 → 7；由 Keeper 确认。" in page.text

    stale = client.post(
        f"/playtest/sessions/{session_id}/keeper/wounds/investigator-1/recover",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_days": 1,
            "rest_quality": "standard",
            "elapsed_interval_confirmed": "true",
        },
    )
    assert stale.status_code == 409
    assert "重新加载" in stale.text
    assert _get_snapshot(client, session_id)["character_states"]["investigator-1"][
        "current_hit_points"
    ] == 7
