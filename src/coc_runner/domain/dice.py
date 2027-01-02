from __future__ import annotations

import random
import re
from collections.abc import Sequence
from math import floor

from pydantic import BaseModel, Field

from coc_runner.compat import StrEnum


class InvestigationRule(StrEnum):
    STANDARD = "standard"
    WIDE = "wide_criticals"


class RollOutcome(StrEnum):
    CRITICAL_SUCCESS = "critical_success"
    EXTREME_SUCCESS = "extreme_success"
    HARD_SUCCESS = "hard_success"
    SUCCESS = "success"
    FAILURE = "failure"
    FUMBLE = "fumble"


class OpposedCheckResolution(StrEnum):
    ACTOR_WIN = "actor_win"
    OPPONENT_WIN = "opponent_win"
    DRAW = "draw"
    DOUBLE_FAILURE = "double_failure"


class AttackDefenseMode(StrEnum):
    """``CAUGHT``: the blow was never seen coming; only the Keeper may say so."""
    DODGE = "dodge"
    COUNTERATTACK = "counterattack"
    CAUGHT = "caught"


class AttackResolution(StrEnum):
    HIT = "hit"
    MISS = "miss"
    DODGE_SUCCESS = "dodge_success"
    COUNTERATTACK_SUCCESS = "counterattack_success"
    KP_REVIEW = "kp_review"


class HitLocation(StrEnum):
    RIGHT_LEG = "right_leg"
    LEFT_LEG = "left_leg"
    ABDOMEN = "abdomen"
    CHEST = "chest"
    RIGHT_ARM = "right_arm"
    LEFT_ARM = "left_arm"
    HEAD = "head"


class WoundAftermath(BaseModel):
    heavy_wound: bool = False
    unconscious: bool = False
    dying: bool = False
    stable: bool = False
    rescue_window_open: bool = False
    fatal_risk: bool = False
    kp_follow_up_required: bool = False


class D100Roll(BaseModel):
    seed: int | None = None
    unit_die: int = Field(ge=0, le=9)
    tens_dice: list[int] = Field(default_factory=list)
    selected_tens: int = Field(ge=0, le=9)
    total: int = Field(ge=1, le=100)
    target: int = Field(ge=1)
    bonus_dice: int = Field(default=0, ge=0)
    penalty_dice: int = Field(default=0, ge=0)
    outcome: RollOutcome

    def for_investigation(self, rule: InvestigationRule, target: int) -> D100Roll:
        """Grade the selected natural result, never roll or select dice again."""
        return self.model_copy(update={
            "target": target, "outcome": evaluate_d100_roll(self.total, target, rule=rule),
        })

    def needing(self, number: int) -> D100Roll:
        """The same dice for a task that leaves only this much to roll under."""
        fumbled = self.outcome == RollOutcome.FAILURE and self.total >= 96 and number < 50
        return self.model_copy(update={"outcome": RollOutcome.FUMBLE}) if fumbled else self


def d100_success_thresholds(target: int) -> tuple[int, int, int]:
    """Return regular, hard, and extreme targets used by the dice engine."""
    if target < 1:
        raise ValueError("target must be positive")
    return target, max(1, target // 2), max(1, target // 5)


def evaluate_d100_roll(
    total: int, target: int, *, rule: InvestigationRule = InvestigationRule.STANDARD, needed: int | None = None,
) -> RollOutcome:
    """``needed``: what a harder task leaves to roll under. Below 50, 96 and up is already a fumble."""
    if not 1 <= total <= 100:
        raise ValueError("d100 total must be between 1 and 100")
    normal, hard, extreme = d100_success_thresholds(target)

    wide = InvestigationRule(rule) == InvestigationRule.WIDE
    if total == 1 or (wide and total <= 5):
        return RollOutcome.CRITICAL_SUCCESS
    if total == 100 or (total >= 96 and (wide or min(target, needed or target) < 50)):
        return RollOutcome.FUMBLE
    if total <= extreme:
        return RollOutcome.EXTREME_SUCCESS
    if total <= hard:
        return RollOutcome.HARD_SUCCESS
    if total <= normal:
        return RollOutcome.SUCCESS
    return RollOutcome.FAILURE


def evaluate_luck_adjustment(total: int, target: int, *, rule: InvestigationRule) -> RollOutcome:
    """Luck buys the numerical threshold, not a natural critical under the optional rule."""
    outcome = evaluate_d100_roll(total, target)
    if rule == InvestigationRule.WIDE and outcome == RollOutcome.CRITICAL_SUCCESS:
        return RollOutcome.EXTREME_SUCCESS
    return outcome


def opposed_success_rank(roll: D100Roll, rule: InvestigationRule) -> int:
    if rule == InvestigationRule.WIDE and roll.total == 1:
        return 6
    return {
        RollOutcome.CRITICAL_SUCCESS: 5,
        RollOutcome.EXTREME_SUCCESS: 4,
        RollOutcome.HARD_SUCCESS: 3,
        RollOutcome.SUCCESS: 2,
        RollOutcome.FAILURE: 1,
        RollOutcome.FUMBLE: 0,
    }[roll.outcome]


def evaluate_opposed_rolls(
    actor_roll: D100Roll,
    opponent_roll: D100Roll,
    *,
    rule: InvestigationRule = InvestigationRule.STANDARD,
    even_goes_to: str = "higher",
) -> OpposedCheckResolution:
    """``even_goes_to``: who wins if both did equally well, where it is not the higher value."""
    actor_failed = actor_roll.outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
    opponent_failed = opponent_roll.outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
    if actor_failed and opponent_failed:
        return OpposedCheckResolution.DOUBLE_FAILURE
    if actor_failed:
        return OpposedCheckResolution.OPPONENT_WIN
    if opponent_failed:
        return OpposedCheckResolution.ACTOR_WIN

    actor_priority = opposed_success_rank(actor_roll, rule)
    opponent_priority = opposed_success_rank(opponent_roll, rule)
    if actor_priority > opponent_priority:
        return OpposedCheckResolution.ACTOR_WIN
    if opponent_priority > actor_priority:
        return OpposedCheckResolution.OPPONENT_WIN
    if even_goes_to != "higher":
        return OpposedCheckResolution.ACTOR_WIN if even_goes_to == "actor" else OpposedCheckResolution.OPPONENT_WIN
    if actor_roll.target > opponent_roll.target:
        return OpposedCheckResolution.ACTOR_WIN
    if opponent_roll.target > actor_roll.target:
        return OpposedCheckResolution.OPPONENT_WIN
    return OpposedCheckResolution.DRAW


def evaluate_melee_attack_resolution(
    actor_roll: D100Roll,
    defender_roll: D100Roll | None,
    defense_mode: AttackDefenseMode,
) -> AttackResolution:
    if defender_roll is None:
        return AttackResolution.MISS if actor_roll.outcome == RollOutcome.FUMBLE else AttackResolution.HIT
    actor_failed = actor_roll.outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
    defender_failed = defender_roll.outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}
    if actor_failed and defender_failed:
        return AttackResolution.MISS
    if defender_failed:
        return AttackResolution.HIT
    if actor_failed:
        return (
            AttackResolution.COUNTERATTACK_SUCCESS
            if defense_mode == AttackDefenseMode.COUNTERATTACK
            else AttackResolution.DODGE_SUCCESS
        )

    outcome_priority = {
        RollOutcome.CRITICAL_SUCCESS: 5,
        RollOutcome.EXTREME_SUCCESS: 4,
        RollOutcome.HARD_SUCCESS: 3,
        RollOutcome.SUCCESS: 2,
        RollOutcome.FAILURE: 1,
        RollOutcome.FUMBLE: 0,
    }
    actor_priority = outcome_priority[actor_roll.outcome]
    defender_priority = outcome_priority[defender_roll.outcome]
    if actor_priority > defender_priority:
        return AttackResolution.HIT
    if defender_priority > actor_priority:
        return (
            AttackResolution.COUNTERATTACK_SUCCESS
            if defense_mode == AttackDefenseMode.COUNTERATTACK
            else AttackResolution.DODGE_SUCCESS
        )

    # CoC 7e melee uses mode-specific ties rather than the generic opposed-check
    # skill-value tiebreak: dodge favors the defender; counterattack favors the attacker.
    if defense_mode == AttackDefenseMode.DODGE:
        return AttackResolution.DODGE_SUCCESS
    return AttackResolution.HIT


def resolve_hit_location(roll_value: int) -> HitLocation:
    if not 1 <= roll_value <= 20:
        raise ValueError("hit location roll must be between 1 and 20")
    if roll_value <= 4:
        return HitLocation.RIGHT_LEG
    if roll_value <= 8:
        return HitLocation.LEFT_LEG
    if roll_value <= 11:
        return HitLocation.ABDOMEN
    if roll_value == 12:
        return HitLocation.CHEST
    if roll_value <= 15:
        return HitLocation.RIGHT_ARM
    if roll_value <= 18:
        return HitLocation.LEFT_ARM
    return HitLocation.HEAD


def roll_hit_location(*, seed: int | None = None) -> tuple[int, HitLocation]:
    rng = random.Random(seed)
    roll_value = rng.randint(1, 20)
    return roll_value, resolve_hit_location(roll_value)


def evaluate_heavy_wound(*, final_damage: int, max_hit_points: int) -> bool:
    if final_damage < 0:
        raise ValueError("final_damage must be non-negative")
    if max_hit_points <= 0:
        raise ValueError("max_hit_points must be positive")
    return final_damage * 2 >= max_hit_points


def evaluate_wound_aftermath(
    *,
    final_damage: int,
    hp_after: int,
    max_hit_points: int,
) -> WoundAftermath:
    if hp_after < 0:
        raise ValueError("hp_after must be non-negative")
    heavy_wound = evaluate_heavy_wound(
        final_damage=final_damage,
        max_hit_points=max_hit_points,
    )
    unconscious = hp_after == 0
    dying = unconscious and heavy_wound
    stable = unconscious and not dying
    rescue_window_open = dying
    return WoundAftermath(
        heavy_wound=heavy_wound,
        unconscious=unconscious,
        dying=dying,
        stable=stable,
        rescue_window_open=rescue_window_open,
        fatal_risk=dying,
        kp_follow_up_required=heavy_wound or dying,
    )


def compute_damage_bonus_expression(*, strength: int, size: int) -> str:
    total = strength + size
    if total <= 64:
        return "-2"
    if total <= 84:
        return "-1"
    if total <= 124:
        return "0"
    if total <= 164:
        return "1d4"
    if total <= 204:
        return "1d6"
    extra_d6 = 2 + max(0, (total - 205) // 80)
    return f"{extra_d6}d6"


_DAMAGE_TERM_PATTERN = re.compile(r"([+-]?)(halfdb|db|\d+d\d+|\d+)")


def roll_damage_expression(
    expression: str,
    *,
    db_expression: str | None = None,
    seed: int | None = None,
) -> int:
    rng = random.Random(seed)
    total = _evaluate_damage_expression(
        expression,
        db_expression=db_expression,
        rng=rng,
        allow_db_term=True,
    )
    return max(0, total)


def maximum_damage_expression(
    expression: str,
    *,
    db_expression: str | None = None,
) -> int:
    """Return the deterministic maximum for the supported damage grammar."""

    return max(
        0,
        _maximum_damage_expression(
            expression,
            db_expression=db_expression,
            allow_db_term=True,
        ),
    )


def _maximum_damage_expression(
    expression: str,
    *,
    db_expression: str | None,
    allow_db_term: bool,
) -> int:
    normalized = expression.replace(" ", "").lower()
    if not normalized:
        raise ValueError("damage expression must not be empty")
    total = 0
    current_index = 0
    for match in _DAMAGE_TERM_PATTERN.finditer(normalized):
        if match.start() != current_index:
            raise ValueError(f"unsupported damage expression: {expression}")
        sign_token, term = match.groups()
        sign = -1 if sign_token == "-" else 1
        if term in {"db", "halfdb"}:
            if not allow_db_term or db_expression is None:
                raise ValueError(
                    "damage expression references db without a resolved damage bonus"
                )
            term_value = _maximum_damage_expression(
                db_expression,
                db_expression=None,
                allow_db_term=False,
            )
            if term == "halfdb":
                term_value = floor(term_value / 2)
        elif "d" in term:
            count_text, sides_text = term.split("d", maxsplit=1)
            count = int(count_text)
            sides = int(sides_text)
            if count <= 0 or sides <= 0:
                raise ValueError("damage dice counts and sides must be positive")
            term_value = count * sides
        else:
            term_value = int(term)
        total += sign * term_value
        current_index = match.end()
    if current_index != len(normalized):
        raise ValueError(f"unsupported damage expression: {expression}")
    return total


def _evaluate_damage_expression(
    expression: str,
    *,
    db_expression: str | None,
    rng: random.Random,
    allow_db_term: bool,
) -> int:
    normalized = expression.replace(" ", "").lower()
    if not normalized:
        raise ValueError("damage expression must not be empty")
    total = 0
    current_index = 0
    for match in _DAMAGE_TERM_PATTERN.finditer(normalized):
        if match.start() != current_index:
            raise ValueError(f"unsupported damage expression: {expression}")
        sign_token, term = match.groups()
        sign = -1 if sign_token == "-" else 1
        term_value = _resolve_damage_term(
            term,
            db_expression=db_expression,
            rng=rng,
            allow_db_term=allow_db_term,
        )
        total += sign * term_value
        current_index = match.end()
    if current_index != len(normalized):
        raise ValueError(f"unsupported damage expression: {expression}")
    return total


def _resolve_damage_term(
    term: str,
    *,
    db_expression: str | None,
    rng: random.Random,
    allow_db_term: bool,
) -> int:
    if term in {"db", "halfdb"}:
        if not allow_db_term or db_expression is None:
            raise ValueError("damage expression references db without a resolved damage bonus")
        value = _evaluate_damage_expression(
            db_expression,
            db_expression=None,
            rng=rng,
            allow_db_term=False,
        )
        return floor(value / 2) if term == "halfdb" else value
    if "d" in term:
        count_text, sides_text = term.split("d", maxsplit=1)
        count = int(count_text)
        sides = int(sides_text)
        if count <= 0 or sides <= 0:
            raise ValueError("damage dice counts and sides must be positive")
        return sum(rng.randint(1, sides) for _ in range(count))
    return int(term)


def select_d100_digits(
    unit_die: int, tens_dice: Sequence[int], *, bonus_dice: int = 0, penalty_dice: int = 0,
) -> tuple[int, int]:
    """Choose a recorded tens face by its complete percentile value."""
    if bonus_dice < 0 or penalty_dice < 0 or (bonus_dice and penalty_dice):
        raise ValueError("d100 pool requires one non-negative modifier")
    if len(tens_dice) != 1 + bonus_dice + penalty_dice:
        raise ValueError("d100 tens pool does not match its modifier")
    if not 0 <= unit_die <= 9 or any(not 0 <= face <= 9 for face in tens_dice):
        raise ValueError("d100 faces must be between 0 and 9")
    candidates = [(face, (face * 10 + unit_die) or 100) for face in tens_dice]
    if bonus_dice:
        return min(candidates, key=lambda digit: digit[1])
    if penalty_dice:
        return max(candidates, key=lambda digit: digit[1])
    return candidates[0]


def roll_d100(
    target: int,
    *,
    seed: int | None = None,
    bonus_dice: int = 0,
    penalty_dice: int = 0,
) -> D100Roll:
    if bonus_dice and penalty_dice:
        raise ValueError("bonus dice and penalty dice cannot both be non-zero")
    if bonus_dice < 0 or penalty_dice < 0:
        raise ValueError("bonus dice and penalty dice must be non-negative")
    if target < 1:
        raise ValueError("target must be positive")

    rng = random.Random(seed)
    unit_die = rng.randint(0, 9)
    extra_tens = bonus_dice or penalty_dice
    tens_dice = [rng.randint(0, 9) for _ in range(extra_tens + 1)]

    selected_tens, total = select_d100_digits(
        unit_die, tens_dice, bonus_dice=bonus_dice, penalty_dice=penalty_dice,
    )

    return D100Roll(
        seed=seed,
        unit_die=unit_die,
        tens_dice=tens_dice,
        selected_tens=selected_tens,
        total=total,
        target=target,
        bonus_dice=bonus_dice,
        penalty_dice=penalty_dice,
        outcome=evaluate_d100_roll(total, target),
    )
