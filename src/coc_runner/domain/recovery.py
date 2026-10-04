from __future__ import annotations

from dataclasses import dataclass

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import RollOutcome


WOUND_RECOVERY_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · p96（PDF p104，伤势恢复）"
)
WOUND_RECOVERY_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡 B125:L129（重伤、昏迷、濒死与自然恢复）"
)


class WoundRecoveryTrack(StrEnum):
    REGULAR_DAILY = "regular_daily"
    MAJOR_WEEKLY = "major_weekly"


class RecoveryRestQuality(StrEnum):
    POOR = "poor"
    STANDARD = "standard"
    GOOD = "good"


@dataclass(frozen=True, slots=True)
class WoundRecoveryResolution:
    track: WoundRecoveryTrack
    elapsed_days: int
    hp_before: int
    hp_recovered: int
    hp_after: int
    max_hit_points: int
    heavy_wound_before: bool
    heavy_wound_after: bool
    recovery_dice_expression: str | None

    @property
    def heavy_wound_cleared(self) -> bool:
        return self.heavy_wound_before and not self.heavy_wound_after


def resolve_recovery_check_modifier(
    *,
    rest_quality: RecoveryRestQuality,
    medical_outcome: RollOutcome | None,
) -> tuple[int, int]:
    """Return mutually exclusive CoC bonus/penalty dice for a weekly recovery check."""

    modifier = {
        RecoveryRestQuality.POOR: -1,
        RecoveryRestQuality.STANDARD: 0,
        RecoveryRestQuality.GOOD: 1,
    }[rest_quality]
    if medical_outcome in {
        RollOutcome.CRITICAL_SUCCESS,
        RollOutcome.EXTREME_SUCCESS,
        RollOutcome.HARD_SUCCESS,
        RollOutcome.SUCCESS,
    }:
        modifier += 1
    elif medical_outcome == RollOutcome.FUMBLE:
        modifier -= 1
    if modifier > 0:
        return min(2, modifier), 0
    if modifier < 0:
        return 0, min(2, abs(modifier))
    return 0, 0


def recovery_dice_expression_for_outcome(outcome: RollOutcome) -> str | None:
    if outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}:
        return None
    if outcome in {RollOutcome.CRITICAL_SUCCESS, RollOutcome.EXTREME_SUCCESS}:
        return "2d3"
    return "1d3"


def resolve_wound_recovery(
    *,
    current_hit_points: int,
    max_hit_points: int,
    heavy_wound_active: bool,
    elapsed_days: int,
    constitution_outcome: RollOutcome | None = None,
    recovery_die_results: tuple[int, ...] = (),
) -> WoundRecoveryResolution:
    """Resolve HP recovery without reading clocks, persistence, or narrative state."""

    if max_hit_points <= 0:
        raise ValueError("max_hit_points must be positive")
    if not 0 <= current_hit_points <= max_hit_points:
        raise ValueError("current_hit_points must be between zero and max_hit_points")
    if current_hit_points == max_hit_points and not heavy_wound_active:
        raise ValueError("a fully healed character cannot recover more hit points")
    if not 1 <= elapsed_days <= 30:
        raise ValueError("elapsed_days must be between 1 and 30")
    if any(result < 1 or result > 3 for result in recovery_die_results):
        raise ValueError("recovery die results must be d3 values")

    if not heavy_wound_active:
        if constitution_outcome is not None or recovery_die_results:
            raise ValueError("regular recovery does not use a CON check or recovery dice")
        hp_recovered = min(elapsed_days, max_hit_points - current_hit_points)
        return WoundRecoveryResolution(
            track=WoundRecoveryTrack.REGULAR_DAILY,
            elapsed_days=elapsed_days,
            hp_before=current_hit_points,
            hp_recovered=hp_recovered,
            hp_after=current_hit_points + hp_recovered,
            max_hit_points=max_hit_points,
            heavy_wound_before=False,
            heavy_wound_after=False,
            recovery_dice_expression=None,
        )

    if elapsed_days != 7:
        raise ValueError("major wound recovery must resolve one completed week at a time")
    if constitution_outcome is None:
        raise ValueError("major wound recovery requires a CON check outcome")
    recovery_dice_expression = recovery_dice_expression_for_outcome(constitution_outcome)
    expected_dice_count = {None: 0, "1d3": 1, "2d3": 2}[recovery_dice_expression]
    if len(recovery_die_results) != expected_dice_count:
        raise ValueError("recovery dice do not match the CON check outcome")

    hp_recovered = min(sum(recovery_die_results), max_hit_points - current_hit_points)
    hp_after = current_hit_points + hp_recovered
    return WoundRecoveryResolution(
        track=WoundRecoveryTrack.MAJOR_WEEKLY,
        elapsed_days=elapsed_days,
        hp_before=current_hit_points,
        hp_recovered=hp_recovered,
        hp_after=hp_after,
        max_hit_points=max_hit_points,
        heavy_wound_before=True,
        heavy_wound_after=(hp_after * 2 < max_hit_points and constitution_outcome not in {
            RollOutcome.CRITICAL_SUCCESS, RollOutcome.EXTREME_SUCCESS,
        }),
        recovery_dice_expression=recovery_dice_expression,
    )
