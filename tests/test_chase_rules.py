from __future__ import annotations

import pytest

from coc_runner.domain.chase import (
    ChaseDifficulty,
    ChaseOutcomeCandidate,
    adjusted_chase_movement_rate,
    allocate_pursuer_start_positions,
    apply_chase_delay,
    apply_chase_gap_delta,
    chase_action_point_budget,
    chase_dex_tie_rank,
    chase_outcome_meets_difficulty,
    compute_movement_rate,
    reset_chase_action_points,
    resolve_chase_gap_delta,
    speed_check_movement_adjustment,
)
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.models import ChaseContext


def test_movement_rate_uses_physical_comparison_and_age_without_randomness() -> None:
    assert compute_movement_rate(strength=70, dexterity=75, size=55, age=25) == 8
    assert compute_movement_rate(strength=50, dexterity=60, size=55, age=25) == 7
    assert compute_movement_rate(strength=40, dexterity=45, size=60, age=25) == 6
    assert compute_movement_rate(strength=70, dexterity=75, size=55, age=40) == 7
    assert compute_movement_rate(strength=70, dexterity=75, size=55, age=80) == 3


@pytest.mark.parametrize(
    ("outcome", "expected_adjustment"),
    [
        (RollOutcome.CRITICAL_SUCCESS, 1),
        (RollOutcome.EXTREME_SUCCESS, 1),
        (RollOutcome.HARD_SUCCESS, 0),
        (RollOutcome.SUCCESS, 0),
        (RollOutcome.FAILURE, -1),
        (RollOutcome.FUMBLE, -1),
    ],
)
def test_speed_check_adjusts_movement_rate_within_rule_bounds(
    outcome: RollOutcome,
    expected_adjustment: int,
) -> None:
    adjustment = speed_check_movement_adjustment(outcome)

    assert adjustment == expected_adjustment
    assert adjusted_chase_movement_rate(
        base_movement_rate=7,
        speed_check_adjustment=adjustment,
    ) == 7 + expected_adjustment


def test_positioned_chase_allocates_locations_and_action_points_from_slowest_mov() -> None:
    positions = allocate_pursuer_start_positions(
        {"fast": 9, "steady": 7, "middle": 8}
    )

    assert positions == {"fast": 2, "steady": 0, "middle": 1}
    assert chase_action_point_budget(
        adjusted_movement_rate=9,
        slowest_adjusted_movement_rate=7,
    ) == 3
    assert chase_action_point_budget(
        adjusted_movement_rate=7,
        slowest_adjusted_movement_rate=7,
    ) == 1


def test_chase_delay_spends_current_actions_then_carries_bounded_debt() -> None:
    remaining, debt = apply_chase_delay(
        movement_actions_remaining=1,
        delayed_movement_actions=0,
        delay=3,
    )
    assert (remaining, debt) == (0, 2)
    assert reset_chase_action_points(
        movement_actions_per_round=3,
        delayed_movement_actions=debt,
    ) == (1, 0)


def test_equal_dex_opposed_rank_keeps_failed_checks_tied_for_reroll() -> None:
    assert chase_dex_tie_rank(RollOutcome.CRITICAL_SUCCESS) == 4
    assert chase_dex_tie_rank(RollOutcome.HARD_SUCCESS) == 2
    assert chase_dex_tie_rank(RollOutcome.SUCCESS) == 1
    assert chase_dex_tie_rank(RollOutcome.FAILURE) == 0
    assert chase_dex_tie_rank(RollOutcome.FUMBLE) == 0


@pytest.mark.parametrize(
    ("outcome", "difficulty", "expected"),
    [
        (RollOutcome.SUCCESS, ChaseDifficulty.REGULAR, True),
        (RollOutcome.SUCCESS, ChaseDifficulty.HARD, False),
        (RollOutcome.HARD_SUCCESS, ChaseDifficulty.HARD, True),
        (RollOutcome.HARD_SUCCESS, ChaseDifficulty.EXTREME, False),
        (RollOutcome.EXTREME_SUCCESS, ChaseDifficulty.EXTREME, True),
        (RollOutcome.FUMBLE, ChaseDifficulty.REGULAR, False),
    ],
)
def test_chase_difficulty_is_deterministic(
    outcome: RollOutcome,
    difficulty: ChaseDifficulty,
    expected: bool,
) -> None:
    assert chase_outcome_meets_difficulty(outcome, difficulty) is expected


def test_gap_delta_combines_success_quality_and_relative_pace() -> None:
    fast_success = resolve_chase_gap_delta(
        outcome=RollOutcome.SUCCESS,
        difficulty=ChaseDifficulty.REGULAR,
        pursuer_movement_rate=8,
        quarry_movement_rate=7,
    )
    slow_success = resolve_chase_gap_delta(
        outcome=RollOutcome.SUCCESS,
        difficulty=ChaseDifficulty.REGULAR,
        pursuer_movement_rate=6,
        quarry_movement_rate=7,
    )
    failed_hard_check = resolve_chase_gap_delta(
        outcome=RollOutcome.SUCCESS,
        difficulty=ChaseDifficulty.HARD,
        pursuer_movement_rate=7,
        quarry_movement_rate=7,
    )
    fumble = resolve_chase_gap_delta(
        outcome=RollOutcome.FUMBLE,
        difficulty=ChaseDifficulty.REGULAR,
        pursuer_movement_rate=6,
        quarry_movement_rate=7,
    )

    assert (fast_success.gap_delta, fast_success.effective_success) == (-2, True)
    assert (slow_success.gap_delta, slow_success.effective_success) == (0, True)
    assert (
        failed_hard_check.gap_delta,
        failed_hard_check.effective_success,
    ) == (1, False)
    assert (fumble.gap_delta, fumble.effective_success) == (3, False)


def test_gap_boundaries_return_candidates_without_finalizing_the_chase() -> None:
    assert apply_chase_gap_delta(current_gap=1, gap_delta=-2, escape_threshold=6) == (
        0,
        ChaseOutcomeCandidate.CAUGHT,
    )
    assert apply_chase_gap_delta(current_gap=5, gap_delta=3, escape_threshold=6) == (
        6,
        ChaseOutcomeCandidate.ESCAPED,
    )
    assert apply_chase_gap_delta(current_gap=3, gap_delta=-1, escape_threshold=6) == (
        2,
        None,
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"strength": 0, "dexterity": 50, "size": 50, "age": 30},
        {"strength": 50, "dexterity": 50, "size": 50, "age": 12},
    ],
)
def test_movement_rate_rejects_impossible_character_inputs(kwargs: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        compute_movement_rate(**kwargs)


def _valid_chase_context_payload() -> dict[str, object]:
    return {
        "quarry_id": "npc.runner",
        "quarry_name": "携箱逃客",
        "quarry_movement_rate": 7,
        "pursuers": [
            {
                "actor_id": "investigator-1",
                "display_name": "林舟",
                "movement_rate": 8,
            }
        ],
        "starting_lead": 3,
        "current_gap": 3,
        "escape_threshold": 8,
    }


@pytest.mark.parametrize(
    "invalid_updates",
    [
        {"acted_actor_ids": ["investigator-1", "investigator-1"]},
        {
            "status": "caught",
            "outcome_candidate": "escaped",
            "outcome_reason": "gap_threshold",
            "current_gap": 8,
            "resolved_at": "2026-08-02T00:00:00Z",
            "resolved_by_operator_id": "keeper-1",
        },
        {
            "status": "active",
            "outcome_candidate": "escaped",
            "outcome_reason": "round_limit",
            "max_rounds": 1,
        },
        {
            "action_history": [
                {
                    "receipt_action_id": "action-1",
                    "actor_id": "not-a-pursuer",
                    "display_name": "越界角色",
                    "round_number": 1,
                    "skill_name": "跳跃",
                    "skill_value": 60,
                    "roll": {
                        "unit_die": 0,
                        "tens_dice": [3],
                        "selected_tens": 3,
                        "total": 30,
                        "target": 60,
                        "outcome": "hard_success",
                    },
                    "difficulty": "regular",
                    "effective_success": True,
                    "gap_before": 3,
                    "gap_delta": -2,
                    "gap_after": 1,
                }
            ]
        },
        {
            "stage_history": [
                {
                    "stage_number": 2,
                    "started_round": 1,
                    "public_goal": "追上目标",
                    "risk_node_label": "穿越当前障碍",
                    "difficulty": "regular",
                }
            ]
        },
        {
            "stage_history": [
                {
                    "stage_number": 1,
                    "started_round": 2,
                    "public_goal": "追上目标",
                    "risk_node_label": "穿越当前障碍",
                    "difficulty": "regular",
                }
            ]
        },
        {
            "stage_history": [
                {
                    "stage_number": 1,
                    "started_round": 1,
                    "public_goal": "追上目标",
                    "risk_node_label": "不同的障碍",
                    "difficulty": "regular",
                }
            ]
        },
        {
            "stage_history": [
                {
                    "stage_number": 1,
                    "started_round": 1,
                    "public_goal": "   ",
                    "risk_node_label": "穿越当前障碍",
                    "difficulty": "regular",
                }
            ]
        },
        {
            "rules_profile": "positioned_coc7",
            "stage_history": [
                {
                    "stage_number": 1,
                    "started_round": 1,
                    "public_goal": "追上目标",
                    "risk_node_label": "穿越当前障碍",
                    "difficulty": "regular",
                }
            ],
        },
    ],
)
def test_chase_context_rejects_inconsistent_restored_state(
    invalid_updates: dict[str, object],
) -> None:
    payload = _valid_chase_context_payload()
    payload.update(invalid_updates)

    with pytest.raises(ValueError):
        ChaseContext.model_validate(payload)
