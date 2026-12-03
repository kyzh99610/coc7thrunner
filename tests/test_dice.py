from __future__ import annotations

import pytest

from coc_runner.domain.dice import (
    AttackDefenseMode,
    AttackResolution,
    D100Roll,
    HitLocation,
    OpposedCheckResolution,
    RollOutcome,
    compute_damage_bonus_expression,
    d100_success_thresholds,
    evaluate_d100_roll,
    evaluate_heavy_wound,
    evaluate_melee_attack_resolution,
    evaluate_opposed_rolls,
    evaluate_ranged_attack_resolution,
    evaluate_wound_aftermath,
    resolve_hit_location,
    roll_d100,
    roll_damage_expression,
    select_d100_digits,
)


def test_d100_roll_is_reproducible_with_seed() -> None:
    first = roll_d100(target=60, seed=42)
    second = roll_d100(target=60, seed=42)

    assert first.total == second.total
    assert first.unit_die == second.unit_die
    assert first.tens_dice == second.tens_dice
    assert first.outcome == second.outcome


@pytest.mark.parametrize(
    ("seed", "bonus", "penalty", "faces", "value"),
    [
        (113, 1, 0, [4, 0], 40),
        (113, 0, 1, [4, 0], 100),
        (165, 1, 0, [0, 6], 60),
        (165, 0, 1, [0, 6], 100),
        (86, 2, 0, [8, 5, 0], 50),
        (86, 0, 2, [8, 5, 0], 100),
        (165, 0, 0, [0], 100),
    ],
)
def test_d100_compares_complete_values_when_zero_digits_can_mean_one_hundred(
    seed: int, bonus: int, penalty: int, faces: list[int], value: int,
) -> None:
    roll = roll_d100(60, seed=seed, bonus_dice=bonus, penalty_dice=penalty)
    assert roll.unit_die == 0 and roll.tens_dice == faces
    assert roll.total == value and roll.selected_tens == (value % 100) // 10
    assert roll.outcome == (RollOutcome.FUMBLE if value == 100 else RollOutcome.SUCCESS)


def test_d100_zero_tens_is_still_the_lowest_candidate_with_nonzero_units() -> None:
    assert select_d100_digits(7, [4, 0], bonus_dice=1) == (0, 7)
    assert select_d100_digits(7, [4, 0], penalty_dice=1) == (4, 47)


def test_d100_roll_classification_matches_thresholds() -> None:
    assert evaluate_d100_roll(total=1, target=60) == RollOutcome.CRITICAL_SUCCESS
    assert evaluate_d100_roll(total=12, target=60) == RollOutcome.EXTREME_SUCCESS
    assert evaluate_d100_roll(total=30, target=60) == RollOutcome.HARD_SUCCESS
    assert evaluate_d100_roll(total=55, target=60) == RollOutcome.SUCCESS
    assert evaluate_d100_roll(total=88, target=60) == RollOutcome.FAILURE
    assert evaluate_d100_roll(total=100, target=60) == RollOutcome.FUMBLE


def test_character_sheet_d100_thresholds_match_engine_for_odd_and_low_values() -> None:
    assert d100_success_thresholds(65) == (65, 32, 13)
    assert d100_success_thresholds(1) == (1, 1, 1)
    assert evaluate_d100_roll(total=13, target=65) == RollOutcome.EXTREME_SUCCESS
    assert evaluate_d100_roll(total=32, target=65) == RollOutcome.HARD_SUCCESS
    assert evaluate_d100_roll(total=65, target=65) == RollOutcome.SUCCESS
    with pytest.raises(ValueError, match="target must be positive"):
        d100_success_thresholds(0)


def test_attack_resolution_helpers_keep_authoritative_hit_and_defense_logic_local() -> None:
    actor_roll = D100Roll(
        unit_die=3,
        tens_dice=[2],
        selected_tens=2,
        total=23,
        target=55,
        outcome=RollOutcome.HARD_SUCCESS,
    )
    defender_roll = D100Roll(
        unit_die=2,
        tens_dice=[6],
        selected_tens=6,
        total=62,
        target=40,
        outcome=RollOutcome.FAILURE,
    )
    counterattack_roll = D100Roll(
        unit_die=8,
        tens_dice=[1],
        selected_tens=1,
        total=18,
        target=50,
        outcome=RollOutcome.HARD_SUCCESS,
    )
    failed_attack_roll = D100Roll(
        unit_die=3,
        tens_dice=[7],
        selected_tens=7,
        total=73,
        target=55,
        outcome=RollOutcome.FAILURE,
    )
    draw_roll = D100Roll(
        unit_die=2,
        tens_dice=[4],
        selected_tens=4,
        total=42,
        target=60,
        outcome=RollOutcome.SUCCESS,
    )
    double_failure_roll = D100Roll(
        unit_die=3,
        tens_dice=[8],
        selected_tens=8,
        total=83,
        target=55,
        outcome=RollOutcome.FAILURE,
    )

    assert evaluate_melee_attack_resolution(
        actor_roll=actor_roll,
        defender_roll=defender_roll,
        defense_mode=AttackDefenseMode.DODGE,
    ) == AttackResolution.HIT
    assert evaluate_melee_attack_resolution(
        actor_roll=failed_attack_roll,
        defender_roll=counterattack_roll,
        defense_mode=AttackDefenseMode.COUNTERATTACK,
    ) == AttackResolution.COUNTERATTACK_SUCCESS
    assert evaluate_melee_attack_resolution(
        actor_roll=draw_roll,
        defender_roll=draw_roll,
        defense_mode=AttackDefenseMode.DODGE,
    ) == AttackResolution.DODGE_SUCCESS
    assert evaluate_melee_attack_resolution(
        actor_roll=draw_roll,
        defender_roll=draw_roll,
        defense_mode=AttackDefenseMode.COUNTERATTACK,
    ) == AttackResolution.HIT
    assert evaluate_melee_attack_resolution(
        actor_roll=double_failure_roll,
        defender_roll=double_failure_roll,
        defense_mode=AttackDefenseMode.DODGE,
    ) == AttackResolution.MISS
    assert evaluate_ranged_attack_resolution(actor_roll) == AttackResolution.HIT
    assert evaluate_ranged_attack_resolution(double_failure_roll) == AttackResolution.MISS


def test_opposed_check_uses_target_value_to_break_equal_success_levels() -> None:
    lower_skill_hard_success = D100Roll(
        unit_die=7,
        tens_dice=[0],
        selected_tens=0,
        total=7,
        target=20,
        outcome=RollOutcome.HARD_SUCCESS,
    )
    higher_skill_hard_success = D100Roll(
        unit_die=8,
        tens_dice=[2],
        selected_tens=2,
        total=28,
        target=80,
        outcome=RollOutcome.HARD_SUCCESS,
    )
    exact_tie = higher_skill_hard_success.model_copy(update={"total": 25})

    assert (
        evaluate_opposed_rolls(lower_skill_hard_success, higher_skill_hard_success)
        == OpposedCheckResolution.OPPONENT_WIN
    )
    assert (
        evaluate_opposed_rolls(higher_skill_hard_success, lower_skill_hard_success)
        == OpposedCheckResolution.ACTOR_WIN
    )
    assert (
        evaluate_opposed_rolls(higher_skill_hard_success, exact_tie)
        == OpposedCheckResolution.DRAW
    )


def test_damage_expression_helpers_support_stable_db_and_static_modifier_combinations() -> None:
    assert compute_damage_bonus_expression(strength=50, size=60) == "0"
    assert compute_damage_bonus_expression(strength=70, size=60) == "1d4"
    assert compute_damage_bonus_expression(strength=95, size=80) == "1d6"
    assert roll_damage_expression("1d1+db", db_expression="1d1", seed=7) == 2
    assert roll_damage_expression("1d1+2", seed=7) == 3


def test_hit_location_and_heavy_wound_helpers_keep_authoritative_combat_consequences_local() -> None:
    assert resolve_hit_location(1) == HitLocation.RIGHT_LEG
    assert resolve_hit_location(12) == HitLocation.CHEST
    assert resolve_hit_location(20) == HitLocation.HEAD

    assert evaluate_heavy_wound(final_damage=5, max_hit_points=11) is False
    assert evaluate_heavy_wound(final_damage=6, max_hit_points=11) is True


def test_wound_aftermath_prefers_rescuable_states_over_immediate_auto_death() -> None:
    heavy_but_conscious = evaluate_wound_aftermath(
        final_damage=6,
        hp_after=5,
        max_hit_points=11,
    )
    assert heavy_but_conscious.heavy_wound is True
    assert heavy_but_conscious.unconscious is False
    assert heavy_but_conscious.dying is False
    assert heavy_but_conscious.stable is False
    assert heavy_but_conscious.rescue_window_open is False
    assert heavy_but_conscious.kp_follow_up_required is True

    dying_but_rescuable = evaluate_wound_aftermath(
        final_damage=6,
        hp_after=0,
        max_hit_points=11,
    )
    assert dying_but_rescuable.heavy_wound is True
    assert dying_but_rescuable.unconscious is True
    assert dying_but_rescuable.dying is True
    assert dying_but_rescuable.stable is False
    assert dying_but_rescuable.rescue_window_open is True
    assert dying_but_rescuable.fatal_risk is True

    unconscious_but_stable = evaluate_wound_aftermath(
        final_damage=3,
        hp_after=0,
        max_hit_points=11,
    )
    assert unconscious_but_stable.heavy_wound is False
    assert unconscious_but_stable.unconscious is True
    assert unconscious_but_stable.dying is False
    assert unconscious_but_stable.stable is True
    assert unconscious_but_stable.rescue_window_open is False
    assert unconscious_but_stable.fatal_risk is False
