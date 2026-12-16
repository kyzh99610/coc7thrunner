from __future__ import annotations

from collections.abc import Iterator
import random

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import coc_runner.application.session_service as session_service_module
from coc_runner.application.scenario_resolution import (
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.domain.chase import (
    ChaseActionType,
    ChaseObstacleKind,
    ChaseOutcomeCandidate,
    ChaseRulesProfile,
    ChaseStatus,
)
from coc_runner.domain.dice import D100Roll, RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ChaseContext,
    DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
    InvestigatorChaseActionRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    PlayerActionRequest,
    StartChaseRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot, _import_snapshot


def _roll(total: int, outcome: RollOutcome) -> D100Roll:
    return D100Roll(
        unit_die=total % 10,
        tens_dice=[(total // 10) % 10],
        selected_tens=(total // 10) % 10,
        total=total,
        target=60,
        outcome=outcome,
    )


def _fixed_rolls(monkeypatch: pytest.MonkeyPatch, rolls: Iterator[D100Roll]) -> None:
    def fixed_roll(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        del seed
        return next(rolls).model_copy(
            update={
                "target": target,
                "bonus_dice": bonus_dice,
                "penalty_dice": penalty_dice,
            }
        )

    monkeypatch.setattr(session_service_module, "roll_d100", fixed_roll)


def _start_active_session(
    client: TestClient,
    *,
    player_count: int = 2,
) -> tuple[str, int]:
    specs = [
        ("investigator-1", "林舟", 70, 75, 55, 70),
        ("investigator-2", "周岚", 50, 60, 55, 65),
        ("investigator-3", "顾青", 65, 70, 55, 60),
        ("investigator-4", "沈砚", 55, 65, 55, 55),
    ]
    participants = []
    for actor_id, name, strength, dexterity, size, constitution in specs[:player_count]:
        participant = make_participant(actor_id, name)
        participant["character"]["attributes"].update(
            {
                "strength": strength,
                "dexterity": dexterity,
                "size": size,
                "constitution": constitution,
            }
        )
        participant["character"]["skills"].update(
            {"跳跃": 70, "闪避": 60, "攀爬": 55}
        )
        participants.append(participant)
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
                        "keeper_notes": ["SECRET_POSITIONED_CHASE_TRUTH"],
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


def _start_positioned_chase(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    player_count: int = 2,
    obstacle_kind: ChaseObstacleKind = ChaseObstacleKind.HAZARD,
    quarry_speed_check_adjustment: int = 0,
    quarry_dexterity: int = 50,
):
    return client.app.state.session_service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=8,
            quarry_dexterity=quarry_dexterity,
            quarry_speed_check_adjustment=quarry_speed_check_adjustment,
            pursuer_actor_ids=[
                f"investigator-{index}" for index in range(1, player_count + 1)
            ],
            starting_lead=3,
            escape_threshold=8,
            obstacle_label="翻越积水木箱",
            obstacle_kind=obstacle_kind,
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4,
            expected_state_version=version,
        ),
    )


def _speed_check(
    client: TestClient,
    session_id: str,
    actor_id: str,
    version: int,
):
    return client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id=actor_id,
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=version,
        ),
    )


def test_restore_mid_setup_keeps_opening_mov_until_the_next_chase(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The two investigators used to have MOV 8 and 7. One already rolled before the upgrade.
    _fixed_rolls(monkeypatch, iter([_roll(40, RollOutcome.SUCCESS), _roll(40, RollOutcome.SUCCESS)]))
    with monkeypatch.context() as old:
        old.setattr("coc_runner.domain.models.compute_movement_rate", lambda **stats: 8 if stats["strength"] == 70 else 7)
        sid, version = _start_active_session(client)
        started = _start_positioned_chase(client, sid, version)
        _speed_check(client, sid, "investigator-1", started.state_version)
        snapshot = _get_snapshot(client, sid)

    restored_id = _import_snapshot(client, snapshot)["new_session_id"]
    restored = _get_snapshot(client, restored_id)
    assert restored["chase_context"] == snapshot["chase_context"]
    assert [p["character"]["movement_rate"] for p in restored["participants"]] == [9, 8]
    result = _speed_check(client, restored_id, "investigator-2", restored["state_version"])
    assert [p.adjusted_movement_rate for p in result.chase_context.pursuers] == [8, 7]
    assert result.chase_context.speed_check_history[-1].base_movement_rate == 7
    closed = client.app.state.session_service.decide_chase_outcome(restored_id, KeeperChaseDecisionRequest(
        operator_id=KEEPER_ID, expected_state_version=result.state_version, decision=KeeperChaseDecision.ABORT,
    ))
    fresh = _start_positioned_chase(client, restored_id, closed.state_version)
    assert [p.movement_rate for p in fresh.chase_context.pursuers] == [9, 8]


def test_speed_checks_assign_adjusted_mov_positions_actions_and_dex_order(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
            ]
        ),
    )

    first = _speed_check(
        client,
        session_id,
        "investigator-1",
        started.state_version,
    )
    second = _speed_check(
        client,
        session_id,
        "investigator-2",
        first.state_version,
    )

    assert first.chase_context.status == ChaseStatus.SETUP
    assert second.chase_context.status == ChaseStatus.ACTIVE
    pursuers = {entry.actor_id: entry for entry in second.chase_context.pursuers}
    assert pursuers["investigator-1"].adjusted_movement_rate == 10
    assert pursuers["investigator-2"].adjusted_movement_rate == 8
    assert pursuers["investigator-1"].position == 2
    assert pursuers["investigator-2"].position == 0
    assert pursuers["investigator-1"].movement_actions_per_round == 3
    assert pursuers["investigator-2"].movement_actions_per_round == 1
    assert second.chase_context.quarry_position == 5
    assert second.chase_context.quarry_movement_actions_per_round == 1
    assert second.chase_context.turn_order_actor_ids == [
        "investigator-1",
        "investigator-2",
        "npc.runner",
    ]
    assert second.chase_context.current_turn_actor_id == "investigator-1"
    assert second.chase_context.obstacles[0].position == 3
    assert second.authoritative_action.structured_action["rule_reference"].startswith(
        "COC7th核心规则书v1.2.1.pdf"
    )
    assert "STR/DEX/SIZ/MOV" in second.authoritative_action.structured_action[
        "character_sheet_reference"
    ]
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in str(second.chase_context)


def test_equal_dex_order_uses_public_opposed_checks_and_rerolls_stalemates(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        quarry_dexterity=75,
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(40, RollOutcome.SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(90, RollOutcome.FAILURE),
                _roll(95, RollOutcome.FAILURE),
                _roll(60, RollOutcome.SUCCESS),
                _roll(20, RollOutcome.HARD_SUCCESS),
            ]
        ),
    )

    first = _speed_check(
        client,
        session_id,
        "investigator-1",
        started.state_version,
    )
    second = _speed_check(
        client,
        session_id,
        "investigator-2",
        first.state_version,
    )

    assert second.chase_context.turn_order_actor_ids == [
        "npc.runner",
        "investigator-1",
        "investigator-2",
    ]
    assert second.chase_context.current_turn_actor_id == "investigator-1"
    history = second.chase_context.dexterity_tie_break_history
    assert [(entry.actor_id, entry.attempt) for entry in history] == [
        ("investigator-1", 1),
        ("npc.runner", 1),
        ("investigator-1", 2),
        ("npc.runner", 2),
    ]
    assert second.authoritative_action.structured_action[
        "dexterity_tie_break_roll_count"
    ] == 4
    assert "同 DEX 已按对抗检定处理" in second.authoritative_action.text
    assert len(second.chase_context.quarry_movement_history) == 1

    keeper = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper.status_code == 200
    assert "DEX 平手对抗记录：4 次掷骰" in keeper.text
    assert "DEX 平手对抗 · 第 2 次" in keeper.text

    duplicate_history = second.chase_context.model_dump(mode="json")
    duplicate_history["dexterity_tie_break_history"].append(
        dict(duplicate_history["dexterity_tie_break_history"][0])
    )
    with pytest.raises(
        ValidationError,
        match="DEX tie-break actor attempts must be unique",
    ):
        ChaseContext.model_validate(duplicate_history)


def test_equal_dex_setup_fails_closed_without_persisting_partial_rolls(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        quarry_dexterity=60,
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(40, RollOutcome.SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                *[_roll(90, RollOutcome.FAILURE) for _ in range(40)],
            ]
        ),
    )

    first = _speed_check(
        client,
        session_id,
        "investigator-1",
        started.state_version,
    )
    before_unresolved_tie = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="连续 20 次对抗仍未分出顺序"):
        _speed_check(
            client,
            session_id,
            "investigator-2",
            first.state_version,
        )

    after_unresolved_tie = _get_snapshot(client, session_id)
    assert after_unresolved_tie == before_unresolved_tie
    chase = ChaseContext.model_validate(after_unresolved_tie["chase_context"])
    assert chase.status == ChaseStatus.SETUP
    assert chase.dexterity_tie_break_history == []
    assert chase.pursuers[1].speed_check_roll is None


def test_positioned_chase_setup_blocks_scenario_resolution(
    client: TestClient,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )

    assert started.chase_context.status == ChaseStatus.SETUP
    assert "active_chase" in collect_scenario_resolution_runtime_blockers(session)


@pytest.mark.parametrize(
    "reserved_action_type",
    [
        DETERMINISTIC_CHASE_SPEED_CHECK_RECEIPT_ACTION_TYPE,
        DETERMINISTIC_CHASE_MOVEMENT_RECEIPT_ACTION_TYPE,
    ],
)
def test_generic_player_action_cannot_forge_positioned_chase_receipts(
    client: TestClient,
    reserved_action_type: str,
) -> None:
    session_id, _ = _start_active_session(client)
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="只能由确定性规则服务创建"):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id="investigator-1",
                action_text="伪造定位式追逐回执",
                expected_state_version=before["state_version"],
                structured_action={"type": reserved_action_type},
            ),
        )

    assert _get_snapshot(client, session_id) == before


def test_high_dex_quarry_moves_in_order_and_roundtrips_public_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        quarry_dexterity=99,
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
            ]
        ),
    )

    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)

    chase = second.chase_context
    assert chase.turn_order_actor_ids == [
        "npc.runner",
        "investigator-1",
        "investigator-2",
    ]
    assert chase.acted_actor_ids == ["npc.runner"]
    assert chase.current_turn_actor_id == "investigator-1"
    assert chase.quarry_position == 6
    assert chase.current_gap == 4
    assert second.gap_before == 3
    assert second.gap_delta == 1
    assert second.gap_after == 4
    assert second.authoritative_action.structured_action[
        "quarry_movement_triggered"
    ] is True
    assert "DEX 顺序已经确定" in second.authoritative_action.text
    assert len(chase.quarry_movement_history) == 1
    quarry_move = chase.quarry_movement_history[0]
    assert quarry_move.round_number == 1
    assert quarry_move.position_before == 5
    assert quarry_move.position_after == 6
    assert quarry_move.movement_actions_spent == 1

    restored = ChaseContext.model_validate(chase.model_dump(mode="json"))
    assert restored == chase


def test_cautious_hazard_uses_bonus_dice_moves_then_carries_delay(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(90, RollOutcome.FAILURE),
            ]
        ),
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression: 2 if expression == "1d3" else 0,
    )
    first_speed = _speed_check(
        client, session_id, "investigator-1", started.state_version
    )
    second_speed = _speed_check(
        client, session_id, "investigator-2", first_speed.state_version
    )
    hp_before = _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ]["current_hit_points"]

    hazard = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            cautious_action_points=2,
            skill_name="跳跃",
            expected_state_version=second_speed.state_version,
        ),
    )

    pursuer = next(
        entry
        for entry in hazard.chase_context.pursuers
        if entry.actor_id == "investigator-1"
    )
    assert hazard.roll is not None and hazard.roll.bonus_dice == 2
    assert hazard.effective_success is False
    assert hazard.position_before == 2
    assert hazard.position_after == 3
    assert hazard.movement_actions_spent == 3
    assert hazard.delay_actions == 2
    assert pursuer.movement_actions_remaining == 0
    assert pursuer.delayed_movement_actions == 2
    assert hazard.chase_context.obstacles[0].cleared_by_actor_ids == [
        "investigator-1"
    ]
    assert hazard.chase_context.current_turn_actor_id == "investigator-2"
    assert hazard.authoritative_action.structured_action["damage_review_required"] is True
    assert (
        _get_snapshot(client, session_id)["character_states"]["investigator-1"][
            "current_hit_points"
        ]
        == hp_before
    )

    next_round = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            expected_state_version=hazard.state_version,
        ),
    )
    delayed = next(
        entry
        for entry in next_round.chase_context.pursuers
        if entry.actor_id == "investigator-1"
    )
    assert next_round.chase_context.round_number == 2
    assert next_round.chase_context.quarry_position == 6
    assert next_round.chase_context.movement_history[-1].round_number == 1
    assert delayed.movement_actions_remaining == 1
    assert delayed.delayed_movement_actions == 0


def test_positioned_actor_can_use_multiple_actions_or_explicitly_end_turn(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(40, RollOutcome.SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(20, RollOutcome.HARD_SUCCESS),
            ]
        ),
    )
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)

    moved = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            skill_name="跳跃",
            expected_state_version=second.state_version,
        ),
    )

    fast = next(
        entry
        for entry in moved.chase_context.pursuers
        if entry.actor_id == "investigator-1"
    )
    assert fast.movement_actions_remaining == 1
    assert moved.chase_context.current_turn_actor_id == "investigator-1"
    assert moved.chase_context.acted_actor_ids == []

    ended = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.END_TURN,
            positions_to_move=0,
            expected_state_version=moved.state_version,
        ),
    )

    assert ended.action_type == ChaseActionType.END_TURN
    assert ended.position_before == ended.position_after == 2
    assert ended.movement_actions_spent == 0
    assert ended.movement_actions_forfeited == 1
    assert ended.movement_actions_remaining == 0
    assert ended.chase_context.current_turn_actor_id == "investigator-2"
    assert ended.chase_context.acted_actor_ids == ["investigator-1"]
    assert ended.chase_context.movement_history[-1].action_type == ChaseActionType.END_TURN
    assert ended.chase_context.movement_history[-1].movement_actions_forfeited == 1
    assert "放弃剩余 1 个行动点" in ended.authoritative_action.text


def test_positioned_chase_rejects_stale_parallel_turn_without_state_drift(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(40, RollOutcome.SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(20, RollOutcome.HARD_SUCCESS),
            ]
        ),
    )
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    ready = _speed_check(client, session_id, "investigator-2", first.state_version)

    advanced = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.END_TURN,
            positions_to_move=0,
            expected_state_version=ready.state_version,
        ),
    )
    snapshot_after_first_turn = _get_snapshot(client, session_id)

    with pytest.raises(ConflictError, match="状态版本冲突"):
        client.app.state.session_service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-2",
                action_type=ChaseActionType.END_TURN,
                positions_to_move=0,
                expected_state_version=ready.state_version,
            ),
        )

    assert advanced.chase_context.current_turn_actor_id == "investigator-2"
    assert _get_snapshot(client, session_id) == snapshot_after_first_turn


def test_failed_barrier_blocks_position_without_applying_hp_damage(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        obstacle_kind=ChaseObstacleKind.BARRIER,
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(90, RollOutcome.FAILURE),
            ]
        ),
    )
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda _: 2)
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)
    baseline = _get_snapshot(client, session_id)

    blocked = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            skill_name="攀爬",
            expected_state_version=second.state_version,
        ),
    )

    assert blocked.barrier_blocked is True
    assert blocked.position_before == blocked.position_after == 2
    assert blocked.chase_context.obstacles[0].cleared_by_actor_ids == []
    assert _get_snapshot(client, session_id)["character_states"] == baseline[
        "character_states"
    ]


def test_barrier_rejects_cautious_bonus_without_mutating_session(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        obstacle_kind=ChaseObstacleKind.BARRIER,
    )
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
            ]
        ),
    )
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)
    baseline = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="谨慎投入的奖励骰仅用于穿越险境"):
        client.app.state.session_service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-1",
                action_type=ChaseActionType.MOVE,
                positions_to_move=1,
                cautious_action_points=1,
                skill_name="攀爬",
                expected_state_version=second.state_version,
            ),
        )

    assert _get_snapshot(client, session_id) == baseline


def test_positioned_chase_model_rejects_duplicate_public_receipt_and_obstacle_ids(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
            ]
        ),
    )
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)
    payload = second.chase_context.model_dump(mode="json")

    duplicate_receipt = dict(payload)
    duplicate_receipt["speed_check_history"] = [
        dict(item) for item in payload["speed_check_history"]
    ]
    duplicate_receipt["speed_check_history"][1]["receipt_action_id"] = (
        duplicate_receipt["speed_check_history"][0]["receipt_action_id"]
    )
    with pytest.raises(ValidationError, match="speed check receipt ids must be unique"):
        ChaseContext.model_validate(duplicate_receipt)

    duplicate_obstacle = dict(payload)
    duplicate_obstacle["obstacles"] = [dict(payload["obstacles"][0])] * 2
    with pytest.raises(ValidationError, match="obstacle ids must be unique"):
        ChaseContext.model_validate(duplicate_obstacle)

    quarry_history = dict(payload)
    quarry_history["quarry_movement_history"] = [
        {
            "round_number": 1,
            "position_before": 5,
            "position_after": 6,
            "movement_actions_spent": 1,
        },
        {
            "round_number": 1,
            "position_before": 6,
            "position_after": 7,
            "movement_actions_spent": 1,
        },
    ]
    with pytest.raises(
        ValidationError,
        match="quarry movement history rounds must be unique and ordered",
    ):
        ChaseContext.model_validate(quarry_history)


@pytest.mark.parametrize("player_count", [1, 2, 3, 4])
def test_positioned_chase_round_progression_supports_one_to_four_investigators(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    player_count: int,
) -> None:
    session_id, version = _start_active_session(client, player_count=player_count)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        player_count=player_count,
    )
    _fixed_rolls(
        monkeypatch,
        iter([_roll(40, RollOutcome.SUCCESS) for _ in range(player_count)]),
    )
    current = started
    for index in range(1, player_count + 1):
        current = _speed_check(
            client,
            session_id,
            f"investigator-{index}",
            current.state_version,
        )

    human_turns = [
        actor_id
        for actor_id in current.chase_context.turn_order_actor_ids
        if actor_id != current.chase_context.quarry_id
    ]
    assert len(human_turns) == player_count
    for actor_id in human_turns:
        assert current.chase_context.current_turn_actor_id == actor_id
        current = client.app.state.session_service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id=actor_id,
                action_type=ChaseActionType.END_TURN,
                positions_to_move=0,
                expected_state_version=current.state_version,
            ),
        )

    chase = current.chase_context
    assert chase.round_number == 2
    assert chase.current_turn_actor_id == human_turns[0]
    assert len(chase.quarry_movement_history) == 1
    assert chase.quarry_movement_history[0].round_number == 1
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in str(chase)


def test_positioned_chase_web_flow_exposes_speed_setup_actions_and_safe_rules_copy(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    keeper_before = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_before.status_code == 200
    assert '<option value="positioned_coc7">完整定位式追逐' in keeper_before.text
    assert '<option value="legacy_gap" selected>简化追逐' in keeper_before.text
    assert "完整定位式追逐专用设置" in keeper_before.text
    assert "目标 DEX" in keeper_before.text
    assert "目标速度检定结果" in keeper_before.text
    assert "险境：失败仍可越过" in keeper_before.text
    assert 'name="starting_lead" type="number" min="1" max="19" value="2"' in keeper_before.text
    assert "追逐检定不能孤注一掷" in keeper_before.text
    assert "STR/DEX/SIZ/MOV" in keeper_before.text
    assert "林舟 · 卡面 MOV 9" in keeper_before.text
    assert "周岚 · 卡面 MOV 8" in keeper_before.text
    assert 'name="quarry_movement_rate" type="number" min="1" max="12" value="8"' in keeper_before.text

    started = client.post(
        f"/app/sessions/{session_id}/keeper/chase/start",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(version),
            "rules_profile": ChaseRulesProfile.POSITIONED_COC7.value,
            "quarry_id": "npc.runner",
            "quarry_movement_rate": "8",
            "quarry_dexterity": "50",
            "quarry_speed_check_adjustment": "0",
            "starting_lead": "3",
            "escape_threshold": "8",
            "max_rounds": "4",
            "difficulty": "regular",
            "obstacle_kind": ChaseObstacleKind.HAZARD.value,
            "obstacle_label": "翻越积水木箱",
        },
    )
    assert started.status_code == 200
    assert "规则模式：positioned_coc7" in started.text
    assert "等待全部 CON 速度检定" in started.text
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in started.text

    investigator_setup = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_setup.status_code == 200
    assert "进行 CON 速度检定" in investigator_setup.text
    assert "极难或大成功使 MOV +1" in investigator_setup.text
    assert "COC七版规则空白卡.xlsx" in investigator_setup.text
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in investigator_setup.text

    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(10, RollOutcome.EXTREME_SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(90, RollOutcome.FAILURE),
            ]
        ),
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression: 2 if expression == "1d3" else 0,
    )
    first_speed = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(_get_snapshot(client, session_id)["state_version"]),
            "action_type": ChaseActionType.SPEED_CHECK.value,
        },
    )
    assert first_speed.status_code == 200
    assert "追逐速度检定" in first_speed.text
    assert "MOV：9 → 10" in first_speed.text

    second_speed = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-2/chase/action",
        data={
            "expected_state_version": str(_get_snapshot(client, session_id)["state_version"]),
            "action_type": ChaseActionType.SPEED_CHECK.value,
        },
    )
    assert second_speed.status_code == 200

    investigator_turn = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "提交位置移动" in investigator_turn.text
    assert "结束本轮（放弃剩余 3 AP）" in investigator_turn.text
    assert "位置 2" in investigator_turn.text
    assert "AP 3/3" in investigator_turn.text
    assert "当前行动者：investigator-1" in investigator_turn.text

    moved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(_get_snapshot(client, session_id)["state_version"]),
            "action_type": ChaseActionType.MOVE.value,
            "positions_to_move": "1",
            "cautious_action_points": "2",
            "skill_name": "跳跃",
        },
    )
    assert moved.status_code == 200
    assert "追逐位置行动" in moved.text
    assert "位置：2 → 3" in moved.text
    assert "行动点消耗：3 / 剩余 0" in moved.text
    assert "延迟行动点：2" in moved.text
    assert "伤害叙事不会自动写入人物状态" in moved.text
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in moved.text

    keeper_after = client.get(f"/app/sessions/{session_id}/keeper")
    assert "调整后 MOV 10" in keeper_after.text
    assert "位置 3" in keeper_after.text
    assert "行动点 0/3" in keeper_after.text
    assert "第七章追逐" in keeper_after.text
    assert "SECRET_POSITIONED_CHASE_TRUTH" not in keeper_after.text


def test_positioned_chase_web_only_offers_affordable_cautious_actions(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(client, session_id, version)
    _fixed_rolls(
        monkeypatch,
        iter(
            [
                _roll(40, RollOutcome.SUCCESS),
                _roll(40, RollOutcome.SUCCESS),
                _roll(20, RollOutcome.HARD_SUCCESS),
            ]
        ),
    )
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    _speed_check(client, session_id, "investigator-2", first.state_version)

    page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    chase_surface = page.text.split('id="investigator-chase-control"', 1)[1].split(
        "</section>",
        1,
    )[0]

    assert "AP 2/2" in chase_surface
    assert '<option value="1">1：获得 1 个奖励骰</option>' in chase_surface
    assert '<option value="2">2：获得 2 个奖励骰</option>' not in chase_surface
    assert "无：仅在不跨越场地要素时可用" in chase_surface

    moved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/action",
        data={
            "expected_state_version": str(
                _get_snapshot(client, session_id)["state_version"]
            ),
            "action_type": ChaseActionType.MOVE.value,
            "positions_to_move": "1",
            "cautious_action_points": "1",
            "skill_name": "跳跃",
        },
    )
    assert moved.status_code == 200
    ended = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-2/chase/action",
        data={
            "expected_state_version": str(
                _get_snapshot(client, session_id)["state_version"]
            ),
            "action_type": ChaseActionType.END_TURN.value,
            "positions_to_move": "0",
        },
    )
    assert ended.status_code == 200
    next_round = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    next_chase_surface = next_round.text.split(
        'id="investigator-chase-control"', 1
    )[1].split("</section>", 1)[0]
    assert "AP 2/2" in next_chase_surface
    assert '<option value="1">1：获得 1 个奖励骰</option>' not in next_chase_surface


def test_speed_gap_is_fail_closed_escape_candidate_and_cannot_continue(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        quarry_speed_check_adjustment=1,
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
    first = _speed_check(client, session_id, "investigator-1", started.state_version)
    second = _speed_check(client, session_id, "investigator-2", first.state_version)

    assert second.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert second.chase_context.outcome_candidate == ChaseOutcomeCandidate.ESCAPED
    assert second.chase_context.outcome_reason == "speed_gap"
    assert all(not entry.qualified for entry in second.chase_context.pursuers)
    with pytest.raises(ValueError, match="速度不足"):
        client.app.state.session_service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=KeeperChaseDecision.CONTINUE,
                expected_state_version=second.state_version,
            ),
        )


def test_four_player_chase_enforces_dex_turn_order_and_advances_round(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_active_session(client, player_count=4)
    started = _start_positioned_chase(
        client,
        session_id,
        version,
        player_count=4,
    )
    _fixed_rolls(
        monkeypatch,
        iter([_roll(40, RollOutcome.SUCCESS) for _ in range(4)]),
    )
    current = started
    for index in range(1, 5):
        current = _speed_check(
            client,
            session_id,
            f"investigator-{index}",
            current.state_version,
        )
    assert current.chase_context.turn_order_actor_ids == [
        "investigator-1",
        "investigator-3",
        "investigator-4",
        "investigator-2",
        "npc.runner",
    ]

    snapshot_before = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError, match="当前轮到"):
        client.app.state.session_service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id="investigator-2",
                action_type=ChaseActionType.END_TURN,
                positions_to_move=0,
                expected_state_version=current.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == snapshot_before

    for actor_id in (
        actor_id
        for actor_id in current.chase_context.turn_order_actor_ids
        if actor_id != current.chase_context.quarry_id
    ):
        current = client.app.state.session_service.perform_investigator_chase_action(
            session_id,
            InvestigatorChaseActionRequest(
                actor_id=actor_id,
                action_type=ChaseActionType.END_TURN,
                positions_to_move=0,
                expected_state_version=current.state_version,
            ),
        )
    assert current.chase_context.round_number == 2
    assert current.chase_context.current_turn_actor_id == "investigator-1"
    assert current.chase_context.quarry_position == 5
    assert len(current.chase_context.movement_history) == 4
    assert len(current.chase_context.quarry_movement_history) == 1


def test_seeded_positioned_chase_state_machine_preserves_public_invariants(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rng = random.Random(20260829)
    total_transitions = 0

    for player_count in range(1, 5):
        session_id, version = _start_active_session(
            client,
            player_count=player_count,
        )
        started = _start_positioned_chase(
            client,
            session_id,
            version,
            player_count=player_count,
        )
        _fixed_rolls(
            monkeypatch,
            iter(
                [
                    *[
                        _roll(40, RollOutcome.SUCCESS)
                        for _ in range(player_count)
                    ],
                    *[_roll(20, RollOutcome.HARD_SUCCESS) for _ in range(100)],
                ]
            ),
        )
        current = started
        for index in range(1, player_count + 1):
            previous_version = current.state_version
            current = _speed_check(
                client,
                session_id,
                f"investigator-{index}",
                current.state_version,
            )
            assert current.state_version == previous_version + 1
            total_transitions += 1

        while current.chase_context.status == ChaseStatus.ACTIVE:
            chase = current.chase_context
            actor_id = chase.current_turn_actor_id
            assert actor_id is not None and actor_id != chase.quarry_id
            pursuer = next(
                entry for entry in chase.pursuers if entry.actor_id == actor_id
            )
            obstacle = next(
                (
                    entry
                    for entry in chase.obstacles
                    if actor_id not in entry.cleared_by_actor_ids
                    and entry.position == pursuer.position + 1
                ),
                None,
            )
            should_move = (
                pursuer.movement_actions_remaining > 1
                and rng.random() < 0.7
            )
            request = InvestigatorChaseActionRequest(
                actor_id=actor_id,
                action_type=(
                    ChaseActionType.MOVE
                    if should_move
                    else ChaseActionType.END_TURN
                ),
                positions_to_move=1 if should_move else 0,
                skill_name="跳跃" if should_move and obstacle is not None else None,
                expected_state_version=current.state_version,
            )
            previous_version = current.state_version
            current = client.app.state.session_service.perform_investigator_chase_action(
                session_id,
                request,
            )
            assert current.state_version == previous_version + 1
            assert ChaseContext.model_validate(
                current.chase_context.model_dump(mode="json")
            ) == current.chase_context
            assert "SECRET_POSITIONED_CHASE_TRUTH" not in str(
                current.chase_context
            )
            total_transitions += 1
            assert total_transitions < 200

        chase = current.chase_context
        assert chase.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
        decision = (
            KeeperChaseDecision.CONFIRM_CAUGHT
            if chase.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
            else KeeperChaseDecision.CONFIRM_ESCAPED
        )
        resolved = client.app.state.session_service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=decision,
                expected_state_version=current.state_version,
            ),
        )
        assert resolved.chase_context.status in {
            ChaseStatus.CAUGHT,
            ChaseStatus.ESCAPED,
        }
        total_transitions += 1

    assert 20 <= total_transitions < 200
