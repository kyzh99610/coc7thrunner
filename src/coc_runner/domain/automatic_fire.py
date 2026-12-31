from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from coc_runner.compat import StrEnum
from coc_runner.domain.dice import RollOutcome


class FirearmFiringMode(StrEnum):
    DISCRETE = "discrete"
    BURST = "burst"
    FULL_AUTO = "full_auto"


@dataclass(frozen=True, slots=True)
class FirearmRateProfile:
    card_notation: str
    maximum_discrete_shots: int
    burst_size: int | None
    full_auto_supported: bool

    def supports(self, mode: FirearmFiringMode) -> bool:
        if mode == FirearmFiringMode.DISCRETE:
            return self.maximum_discrete_shots > 0
        if mode == FirearmFiringMode.BURST:
            return self.burst_size is not None
        return self.full_auto_supported


@dataclass(frozen=True, slots=True)
class AutomaticFireVolleyPlan:
    volley_number: int
    bullets: int


@dataclass(frozen=True, slots=True)
class AutomaticFireSweepTargetPlan:
    target_id: str
    allocated_rounds: int
    volleys: tuple[AutomaticFireVolleyPlan, ...]


@dataclass(frozen=True, slots=True)
class AutomaticFireSweepTransition:
    from_target_id: str
    to_target_id: str
    distance_feet: int
    rounds_wasted: int


@dataclass(frozen=True, slots=True)
class AutomaticFireSweepPlan:
    targets: tuple[AutomaticFireSweepTargetPlan, ...]
    transitions: tuple[AutomaticFireSweepTransition, ...]
    allocated_rounds: int
    transition_rounds: int
    total_rounds: int


@dataclass(frozen=True, slots=True)
class AutomaticFireVolleyParameters:
    bonus_dice: int
    penalty_dice: int
    required_outcome: RollOutcome | None
    accumulated_penalty_dice: int
    difficulty_increases: int
    impossible: bool


@dataclass(frozen=True, slots=True)
class AutomaticFireHitProfile:
    bullets_hit: int
    impaling_bullets: int


@dataclass(frozen=True, slots=True)
class AutomaticFireSkillResolution:
    skill_name: str
    skill_value: int
    uses_separate_full_auto_skill: bool


def resolve_automatic_fire_skill_name(
    *,
    card_skill_name: str,
    mode: FirearmFiringMode,
    reviewed_full_auto_skill_name: str | None = None,
) -> str:
    """Resolve the rule-backed skill name for a burst or full-auto attack."""

    base_skill_name = str(card_skill_name).strip()
    if not base_skill_name:
        raise ValueError("人物卡武器栏缺少射击技能名称。")
    if mode != FirearmFiringMode.FULL_AUTO:
        return base_skill_name

    base_family = _automatic_fire_skill_family(base_skill_name)
    if reviewed_full_auto_skill_name is not None:
        reviewed_name = str(reviewed_full_auto_skill_name).strip()
        reviewed_family = _automatic_fire_skill_family(reviewed_name)
        if reviewed_family not in {"submachine_gun", "machine_gun"}:
            raise ValueError("全自动射击要使用射击（冲锋枪）或射击（机枪）技能。")
        if base_family == "rifle_shotgun" and reviewed_family != "submachine_gun":
            raise ValueError("步枪类武器的全自动射击要使用射击（冲锋枪）技能。")
        return reviewed_name

    if base_family in {"submachine_gun", "machine_gun"}:
        return base_skill_name
    if base_family == "rifle_shotgun":
        # The blank card's AK-47 row explicitly switches from Rifle to SMG skill.
        return "射击（冲锋枪）"
    raise ValueError(
        "人物卡没写明这件武器用冲锋枪还是机枪技能，请主持人补上。"
    )


def resolve_reviewed_automatic_fire_skill(
    *,
    card_skill_name: str,
    card_skill_value: int,
    mode: FirearmFiringMode,
    reviewed_full_auto_skill_name: str | None = None,
    reviewed_full_auto_skill_value: int | None = None,
) -> AutomaticFireSkillResolution:
    """Resolve a reviewed NPC-style automatic-fire skill without inferring a value."""

    base_skill_name = str(card_skill_name).strip()
    if not 1 <= int(card_skill_value) <= 100:
        raise ValueError("人物卡武器栏射击技能值要在 1 到 100 之间。")
    if mode != FirearmFiringMode.FULL_AUTO:
        return AutomaticFireSkillResolution(
            skill_name=base_skill_name,
            skill_value=int(card_skill_value),
            uses_separate_full_auto_skill=False,
        )

    has_reviewed_name = bool(str(reviewed_full_auto_skill_name or "").strip())
    has_reviewed_value = reviewed_full_auto_skill_value is not None
    if has_reviewed_name != has_reviewed_value:
        raise ValueError("全自动射击要同时填技能名和数值。")

    skill_name = resolve_automatic_fire_skill_name(
        card_skill_name=base_skill_name,
        mode=mode,
        reviewed_full_auto_skill_name=(
            reviewed_full_auto_skill_name if has_reviewed_name else None
        ),
    )
    if has_reviewed_name:
        if reviewed_full_auto_skill_value is None:
            raise ValueError("全自动射击要同时填技能名和数值。")
        if not 1 <= int(reviewed_full_auto_skill_value) <= 100:
            raise ValueError("全自动射击技能值要在 1 到 100 之间。")
        return AutomaticFireSkillResolution(
            skill_name=skill_name,
            skill_value=int(reviewed_full_auto_skill_value),
            uses_separate_full_auto_skill=(skill_name != base_skill_name),
        )
    if skill_name != base_skill_name:
        raise ValueError(
            f"{base_skill_name}只能单发，全自动射击要用{skill_name}。"
        )
    return AutomaticFireSkillResolution(
        skill_name=base_skill_name,
        skill_value=int(card_skill_value),
        uses_separate_full_auto_skill=False,
    )


def parse_firearm_rate_profile(attacks_per_round: str) -> FirearmRateProfile:
    """Interpret the blank card's public rate notation without guessing weapon facts."""

    normalized = (
        str(attacks_per_round)
        .strip()
        .casefold()
        .replace("（", "(")
        .replace("）", ")")
        .replace("／", "/")
        .replace(" ", "")
    )
    full_auto_supported = bool(
        "全自动" in normalized
        or "fullauto" in normalized
        or re.search(r"(?:^|or|/)自动(?:$|or|/)", normalized)
    )
    burst_match = re.search(r"(?P<size>\d+)(?:发)?(?:连射|burst)", normalized)
    burst_size = int(burst_match.group("size")) if burst_match else None
    if burst_size not in {2, 3}:
        burst_size = None

    discrete_text = re.sub(r"\d+(?:发)?(?:连射|burst)", "", normalized)
    discrete_text = discrete_text.replace("fullauto", "").replace("全自动", "")
    discrete_text = re.sub(r"(?:^|or|/)自动(?:$|or|/)", "", discrete_text)
    discrete_values = [int(value) for value in re.findall(r"\d+", discrete_text)]
    allowed_values = [value for value in discrete_values if 1 <= value <= 3]
    if allowed_values:
        maximum_discrete_shots = max(allowed_values)
    elif full_auto_supported or burst_size is not None:
        maximum_discrete_shots = 0
    else:
        # Unknown legacy card text keeps the old fail-closed single-shot behavior.
        maximum_discrete_shots = 1

    return FirearmRateProfile(
        card_notation=normalized,
        maximum_discrete_shots=maximum_discrete_shots,
        burst_size=burst_size,
        full_auto_supported=full_auto_supported,
    )


def automatic_fire_volley_capacity(skill_value: int) -> int:
    if not 1 <= skill_value <= 100:
        raise ValueError("automatic-fire skill must be between 1 and 100")
    return max(3, skill_value // 10)


def automatic_fire_transition_rounds(distance_feet: int) -> int:
    """Convert a Keeper-confirmed target separation to unaimed transition rounds.

    The source rule spends one round per metre/yard while the muzzle moves between
    targets. Combat position facts use whole feet, so any partial yard is rounded
    up rather than silently understating ammunition expenditure.
    """

    if not 0 <= distance_feet <= 12000:
        raise ValueError("目标间距要在 0 到 12000 英尺之间。")
    return (distance_feet + 2) // 3


def build_automatic_fire_sweep_plan(
    *,
    target_allocations: Sequence[tuple[str, int]],
    transition_distances_feet: Sequence[int],
    skill_value: int,
    rate_profile: FirearmRateProfile,
) -> AutomaticFireSweepPlan:
    """Build an ordered multi-target full-auto plan from explicit distance facts."""

    normalized_targets = [
        (str(target_id).strip(), int(rounds_to_fire))
        for target_id, rounds_to_fire in target_allocations
    ]
    if not 2 <= len(normalized_targets) <= 8:
        raise ValueError("多目标全自动扫射要按顺序选择 2 到 8 个目标。")
    if any(not target_id for target_id, _rounds in normalized_targets):
        raise ValueError("扫射目标标识不能为空。")
    target_ids = [target_id for target_id, _rounds in normalized_targets]
    if len(target_ids) != len(set(target_ids)):
        raise ValueError("扫射时，同一个人不能选两次。")
    if len(transition_distances_feet) != len(normalized_targets) - 1:
        raise ValueError("请填相邻两个人隔多远。")

    target_plans: list[AutomaticFireSweepTargetPlan] = []
    next_volley_number = 1
    for target_id, allocated_rounds in normalized_targets:
        local_volleys = build_automatic_fire_volley_plan(
            mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=allocated_rounds,
            skill_value=skill_value,
            rate_profile=rate_profile,
        )
        global_volleys = tuple(
            AutomaticFireVolleyPlan(
                volley_number=next_volley_number + index,
                bullets=volley.bullets,
            )
            for index, volley in enumerate(local_volleys)
        )
        next_volley_number += len(global_volleys)
        target_plans.append(
            AutomaticFireSweepTargetPlan(
                target_id=target_id,
                allocated_rounds=allocated_rounds,
                volleys=global_volleys,
            )
        )

    transitions = tuple(
        AutomaticFireSweepTransition(
            from_target_id=target_ids[index],
            to_target_id=target_ids[index + 1],
            distance_feet=int(distance_feet),
            rounds_wasted=automatic_fire_transition_rounds(int(distance_feet)),
        )
        for index, distance_feet in enumerate(transition_distances_feet)
    )
    allocated_rounds = sum(
        target.allocated_rounds for target in target_plans
    )
    transition_rounds = sum(item.rounds_wasted for item in transitions)
    total_rounds = allocated_rounds + transition_rounds
    if total_rounds > 500:
        raise ValueError("一次扫射不能超过 500 发。")
    return AutomaticFireSweepPlan(
        targets=tuple(target_plans),
        transitions=transitions,
        allocated_rounds=allocated_rounds,
        transition_rounds=transition_rounds,
        total_rounds=total_rounds,
    )


def build_automatic_fire_volley_plan(
    *,
    mode: FirearmFiringMode,
    rounds_to_fire: int,
    skill_value: int,
    rate_profile: FirearmRateProfile,
) -> tuple[AutomaticFireVolleyPlan, ...]:
    if mode == FirearmFiringMode.DISCRETE:
        raise ValueError("discrete firearm attacks do not use volley planning")
    if not rate_profile.supports(mode):
        raise ValueError("人物卡每轮栏不支持所选自动射击模式。")
    if not 1 <= rounds_to_fire <= 500:
        raise ValueError("自动射击的弹数要在 1 到 500 之间。")

    if mode == FirearmFiringMode.BURST:
        if rate_profile.burst_size is None or rounds_to_fire != rate_profile.burst_size:
            raise ValueError("短点射打几发，要照人物卡“每轮”一栏写的来。")
        bullet_groups = (rounds_to_fire,)
    else:
        volley_capacity = automatic_fire_volley_capacity(skill_value)
        if rounds_to_fire < 3:
            raise ValueError("全自动射击的每阵齐射至少需要 3 发子弹。")
        volley_count = (rounds_to_fire + volley_capacity - 1) // volley_capacity
        if rounds_to_fire < volley_count * 3:
            raise ValueError("这些子弹分不成每阵至少 3 发，请换个数。")
        remaining_rounds = rounds_to_fire
        groups: list[int] = []
        for remaining_volleys in range(volley_count, 0, -1):
            bullets = min(
                volley_capacity,
                remaining_rounds - (remaining_volleys - 1) * 3,
            )
            groups.append(bullets)
            remaining_rounds -= bullets
        bullet_groups = tuple(groups)

    return tuple(
        AutomaticFireVolleyPlan(volley_number=index, bullets=bullets)
        for index, bullets in enumerate(bullet_groups, start=1)
    )


def resolve_automatic_fire_volley_parameters(
    *,
    volley_number: int,
    base_required_outcome: RollOutcome,
    range_bonus_dice: int = 0,
    aimed: bool = False,
    cover_penalty_dice: int = 0,
    brawl_penalty_dice: int = 0,
) -> AutomaticFireVolleyParameters:
    if volley_number < 1:
        raise ValueError("automatic-fire volley number must be positive")
    if range_bonus_dice < 0:
        raise ValueError("range bonus dice must not be negative")
    if cover_penalty_dice not in {0, 1}:
        raise ValueError("cover penalty dice must be zero or one")
    if brawl_penalty_dice not in {0, 1}:
        raise ValueError("brawl penalty dice must be zero or one")

    accumulated_penalty = volley_number - 1 + cover_penalty_dice + brawl_penalty_dice
    bonus_dice = range_bonus_dice + int(aimed and volley_number == 1)
    net_penalty = accumulated_penalty - bonus_dice
    if net_penalty <= 0:
        return AutomaticFireVolleyParameters(
            bonus_dice=min(2, -net_penalty),
            penalty_dice=0,
            required_outcome=base_required_outcome,
            accumulated_penalty_dice=accumulated_penalty,
            difficulty_increases=0,
            impossible=False,
        )

    difficulty_increases = max(0, net_penalty - 2)
    required_outcome = _increase_required_outcome(
        base_required_outcome,
        difficulty_increases,
    )
    return AutomaticFireVolleyParameters(
        bonus_dice=0,
        penalty_dice=min(2, net_penalty),
        required_outcome=required_outcome,
        accumulated_penalty_dice=accumulated_penalty,
        difficulty_increases=difficulty_increases,
        impossible=required_outcome is None,
    )


def resolve_automatic_fire_hit_profile(
    *,
    volley_bullets: int,
    roll_outcome: RollOutcome,
    required_outcome: RollOutcome,
) -> AutomaticFireHitProfile:
    if volley_bullets < 1:
        raise ValueError("automatic-fire volley must contain at least one bullet")
    if not _outcome_meets_required_level(roll_outcome, required_outcome):
        return AutomaticFireHitProfile(bullets_hit=0, impaling_bullets=0)

    if roll_outcome in {
        RollOutcome.CRITICAL_SUCCESS,
        RollOutcome.EXTREME_SUCCESS,
    }:
        impaling_allowed = required_outcome in {
            RollOutcome.SUCCESS,
            RollOutcome.HARD_SUCCESS,
        }
        return AutomaticFireHitProfile(
            bullets_hit=volley_bullets,
            impaling_bullets=(
                max(1, volley_bullets // 2) if impaling_allowed else 0
            ),
        )
    return AutomaticFireHitProfile(
        bullets_hit=max(1, volley_bullets // 2),
        impaling_bullets=0,
    )


def _increase_required_outcome(
    base_required_outcome: RollOutcome,
    increases: int,
) -> RollOutcome | None:
    ladder = (
        RollOutcome.SUCCESS,
        RollOutcome.HARD_SUCCESS,
        RollOutcome.EXTREME_SUCCESS,
        RollOutcome.CRITICAL_SUCCESS,
    )
    if base_required_outcome not in ladder:
        raise ValueError("unsupported automatic-fire base difficulty")
    target_index = ladder.index(base_required_outcome) + increases
    return ladder[target_index] if target_index < len(ladder) else None


def _outcome_meets_required_level(
    outcome: RollOutcome,
    required_outcome: RollOutcome,
) -> bool:
    rank = {
        RollOutcome.CRITICAL_SUCCESS: 4,
        RollOutcome.EXTREME_SUCCESS: 3,
        RollOutcome.HARD_SUCCESS: 2,
        RollOutcome.SUCCESS: 1,
        RollOutcome.FAILURE: 0,
        RollOutcome.FUMBLE: 0,
    }
    return rank[outcome] >= rank[required_outcome]


def _automatic_fire_skill_family(skill_name: str) -> str:
    normalized = (
        str(skill_name)
        .casefold()
        .replace("射击", "")
        .replace("firearms", "")
        .replace("（", "")
        .replace("）", "")
        .replace("(", "")
        .replace(")", "")
        .replace("-", "")
        .replace("_", "")
        .replace("／", "")
        .replace("/", "")
        .replace(" ", "")
        .strip()
    )
    if "冲锋枪" in normalized or "submachinegun" in normalized or normalized == "smg":
        return "submachine_gun"
    if "机枪" in normalized or "machinegun" in normalized:
        return "machine_gun"
    if (
        "步枪" in normalized
        or "霰弹枪" in normalized
        or "rifle" in normalized
        or "shotgun" in normalized
    ):
        return "rifle_shotgun"
    return normalized
