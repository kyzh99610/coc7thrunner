from __future__ import annotations

from dataclasses import dataclass

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import RollOutcome


class ChaseDifficulty(StrEnum):
    REGULAR = "regular"
    HARD = "hard"
    EXTREME = "extreme"


class ChaseOutcomeCandidate(StrEnum):
    CAUGHT = "caught"
    ESCAPED = "escaped"


class ChaseStatus(StrEnum):
    ACTIVE = "active"
    AWAITING_KEEPER_RESOLUTION = "awaiting_keeper_resolution"
    CAUGHT = "caught"
    ESCAPED = "escaped"
    ABORTED = "aborted"


@dataclass(frozen=True, slots=True)
class ChaseGapResolution:
    gap_delta: int
    effective_success: bool


def compute_movement_rate(
    *,
    strength: int,
    dexterity: int,
    size: int,
    age: int,
) -> int:
    """Return a compact CoC-style movement rating without external rule text."""
    for label, value in {
        "strength": strength,
        "dexterity": dexterity,
        "size": size,
    }.items():
        if not 1 <= value <= 99:
            raise ValueError(f"{label} must be between 1 and 99")
    if not 15 <= age <= 99:
        raise ValueError("age must be between 15 and 99")

    if strength > size and dexterity > size:
        base_rate = 8
    elif strength < size and dexterity < size:
        base_rate = 6
    else:
        base_rate = 7

    age_penalty = 0 if age < 40 else min(5, 1 + (age - 40) // 10)
    return max(1, base_rate - age_penalty)


def chase_outcome_meets_difficulty(
    outcome: RollOutcome,
    difficulty: ChaseDifficulty,
) -> bool:
    outcome_rank = {
        RollOutcome.CRITICAL_SUCCESS: 4,
        RollOutcome.EXTREME_SUCCESS: 3,
        RollOutcome.HARD_SUCCESS: 2,
        RollOutcome.SUCCESS: 1,
        RollOutcome.FAILURE: 0,
        RollOutcome.FUMBLE: 0,
    }[outcome]
    required_rank = {
        ChaseDifficulty.REGULAR: 1,
        ChaseDifficulty.HARD: 2,
        ChaseDifficulty.EXTREME: 3,
    }[difficulty]
    return outcome_rank >= required_rank


def resolve_chase_gap_delta(
    *,
    outcome: RollOutcome,
    difficulty: ChaseDifficulty,
    pursuer_movement_rate: int,
    quarry_movement_rate: int,
) -> ChaseGapResolution:
    if not 1 <= pursuer_movement_rate <= 12:
        raise ValueError("pursuer movement rate must be between 1 and 12")
    if not 1 <= quarry_movement_rate <= 12:
        raise ValueError("quarry movement rate must be between 1 and 12")

    effective_success = chase_outcome_meets_difficulty(outcome, difficulty)
    pace_adjustment = max(
        -1,
        min(1, pursuer_movement_rate - quarry_movement_rate),
    )
    if effective_success:
        base_delta = {
            RollOutcome.CRITICAL_SUCCESS: -3,
            RollOutcome.EXTREME_SUCCESS: -3,
            RollOutcome.HARD_SUCCESS: -2,
            RollOutcome.SUCCESS: -1,
        }[outcome]
    else:
        base_delta = 2 if outcome == RollOutcome.FUMBLE else 1
    return ChaseGapResolution(
        gap_delta=base_delta - pace_adjustment,
        effective_success=effective_success,
    )


def apply_chase_gap_delta(
    *,
    current_gap: int,
    gap_delta: int,
    escape_threshold: int,
) -> tuple[int, ChaseOutcomeCandidate | None]:
    if current_gap < 0:
        raise ValueError("current gap must be non-negative")
    if not 2 <= escape_threshold <= 20:
        raise ValueError("escape threshold must be between 2 and 20")
    next_gap = max(0, min(escape_threshold, current_gap + gap_delta))
    if next_gap == 0:
        return next_gap, ChaseOutcomeCandidate.CAUGHT
    if next_gap >= escape_threshold:
        return next_gap, ChaseOutcomeCandidate.ESCAPED
    return next_gap, None
