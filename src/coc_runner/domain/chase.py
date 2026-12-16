from __future__ import annotations

from dataclasses import dataclass

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import RollOutcome


STANDARD_MOVEMENT_RATE = 8

COC7_CHASE_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf：第七章追逐（PDF p115-125）；"
    "附录追逐规则摘要（PDF p364）"
)
COC7_CHASE_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx：人物卡 STR/DEX/SIZ/MOV/移动方式"
)
COC7_CHASE_CONFLICT_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf：第七章 7.4 Part4 Conflict（PDF p120-121）；"
    "同地点近战、攻击消耗 1 点移动行动、目标可选择闪避或反击"
)
COC7_CHASE_CONFLICT_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx：人物卡 H34 斗殴、B51:AM52 武器栏"
)
COC7_CHASE_RANGED_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf：第七章 7.4 Part4 Conflict，"
    "追逐中的远程攻击（PDF p124）；停下射击消耗 1 点移动行动，"
    "移动射击每次攻击额外 1 个惩罚骰，射程由 Keeper 判断"
)
COC7_CHASE_RANGED_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx：人物卡 H38/J38 火器技能，"
    "B51:AM52 武器栏（技能、伤害、射程、每轮、装弹、故障）"
)


class ChaseRulesProfile(StrEnum):
    LEGACY_GAP = "legacy_gap"
    POSITIONED_COC7 = "positioned_coc7"


class ChaseDirection(StrEnum):
    PURSUIT = "pursuit"
    ESCAPE = "escape"


class ChaseQuarryKind(StrEnum):
    NPC = "npc"
    INVESTIGATOR = "investigator"


class ChaseActionType(StrEnum):
    LEGACY_CHECK = "legacy_check"
    SPEED_CHECK = "speed_check"
    MOVE = "move"
    END_TURN = "end_turn"


class ChaseFirearmMode(StrEnum):
    STOP_AND_SHOOT = "stop_and_shoot"
    SHOOT_WHILE_MOVING = "shoot_while_moving"


class ChaseObstacleKind(StrEnum):
    HAZARD = "hazard"
    BARRIER = "barrier"


class ChaseDifficulty(StrEnum):
    REGULAR = "regular"
    HARD = "hard"
    EXTREME = "extreme"


class ChaseOutcomeCandidate(StrEnum):
    CAUGHT = "caught"
    ESCAPED = "escaped"
    UNRESOLVED = "unresolved"


class ChaseStatus(StrEnum):
    SETUP = "setup"
    ACTIVE = "active"
    AWAITING_KEEPER_RESOLUTION = "awaiting_keeper_resolution"
    CAUGHT = "caught"
    ESCAPED = "escaped"
    ABORTED = "aborted"


@dataclass(frozen=True, slots=True)
class ChaseGapResolution:
    gap_delta: int
    effective_success: bool


def speed_check_movement_adjustment(outcome: RollOutcome) -> int:
    """Resolve the bounded MOV change from a chase speed check."""
    if outcome in {RollOutcome.CRITICAL_SUCCESS, RollOutcome.EXTREME_SUCCESS}:
        return 1
    if outcome in {RollOutcome.FAILURE, RollOutcome.FUMBLE}:
        return -1
    return 0


def chase_dex_tie_rank(outcome: RollOutcome) -> int:
    """Rank equal-DEX opposed checks; failed checks remain tied and reroll."""
    return {
        RollOutcome.CRITICAL_SUCCESS: 4,
        RollOutcome.EXTREME_SUCCESS: 3,
        RollOutcome.HARD_SUCCESS: 2,
        RollOutcome.SUCCESS: 1,
        RollOutcome.FAILURE: 0,
        RollOutcome.FUMBLE: 0,
    }[outcome]


def adjusted_chase_movement_rate(
    *,
    base_movement_rate: int,
    speed_check_adjustment: int,
) -> int:
    if not 1 <= base_movement_rate <= 12:
        raise ValueError("base movement rate must be between 1 and 12")
    if speed_check_adjustment not in {-1, 0, 1}:
        raise ValueError("speed check adjustment must be -1, 0, or 1")
    return max(1, min(12, base_movement_rate + speed_check_adjustment))


def chase_action_point_budget(
    *,
    adjusted_movement_rate: int,
    slowest_adjusted_movement_rate: int,
) -> int:
    if not 1 <= adjusted_movement_rate <= 12:
        raise ValueError("adjusted movement rate must be between 1 and 12")
    if not 1 <= slowest_adjusted_movement_rate <= 12:
        raise ValueError("slowest adjusted movement rate must be between 1 and 12")
    if adjusted_movement_rate < slowest_adjusted_movement_rate:
        raise ValueError("adjusted movement rate cannot be below the chase baseline")
    return 1 + adjusted_movement_rate - slowest_adjusted_movement_rate


def allocate_pursuer_start_positions(
    adjusted_movement_rates: dict[str, int],
) -> dict[str, int]:
    if not adjusted_movement_rates:
        raise ValueError("at least one pursuer movement rate is required")
    if any(not actor_id.strip() for actor_id in adjusted_movement_rates):
        raise ValueError("pursuer actor ids must not be blank")
    if any(not 1 <= movement_rate <= 12 for movement_rate in adjusted_movement_rates.values()):
        raise ValueError("pursuer adjusted movement rates must be between 1 and 12")
    slowest_rate = min(adjusted_movement_rates.values())
    return {
        actor_id: movement_rate - slowest_rate
        for actor_id, movement_rate in adjusted_movement_rates.items()
    }


def apply_chase_delay(
    *,
    movement_actions_remaining: int,
    delayed_movement_actions: int,
    delay: int,
) -> tuple[int, int]:
    if movement_actions_remaining < 0 or delayed_movement_actions < 0:
        raise ValueError("movement action values must be non-negative")
    if not 1 <= delay <= 3:
        raise ValueError("chase delay must be between 1 and 3")
    applied_now = min(movement_actions_remaining, delay)
    return (
        movement_actions_remaining - applied_now,
        delayed_movement_actions + delay - applied_now,
    )


def reset_chase_action_points(
    *,
    movement_actions_per_round: int,
    delayed_movement_actions: int,
) -> tuple[int, int]:
    if movement_actions_per_round < 1:
        raise ValueError("movement actions per round must be positive")
    if delayed_movement_actions < 0:
        raise ValueError("delayed movement actions must be non-negative")
    applied_delay = min(movement_actions_per_round, delayed_movement_actions)
    return (
        movement_actions_per_round - applied_delay,
        delayed_movement_actions - applied_delay,
    )


def compute_movement_rate(
    *,
    strength: int,
    dexterity: int,
    size: int,
    age: int,
) -> int:
    """Base investigator MOV before chase adjustments (chapter 3, sheet AF10)."""
    for label, value in {
        "strength": strength,
        "dexterity": dexterity,
        "size": size,
    }.items():
        if not 1 <= value <= 99:
            raise ValueError(f"{label} must be between 1 and 99")
    if not 15 <= age <= 99:
        raise ValueError("age must be between 15 and 99")

    base_rate = STANDARD_MOVEMENT_RATE
    if strength > size and dexterity > size:
        base_rate += 1
    elif strength < size and dexterity < size:
        base_rate -= 1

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
    direction: ChaseDirection = ChaseDirection.PURSUIT,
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
    # Legacy names describe the human side and its opponent. In escape mode,
    # successful human checks and superior human MOV both increase separation.
    pursuit_delta = base_delta - pace_adjustment
    return ChaseGapResolution(
        gap_delta=-pursuit_delta if direction == ChaseDirection.ESCAPE else pursuit_delta,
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
