from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from coc_runner.compat import StrEnum
from coc_runner.domain.automatic_fire import parse_firearm_rate_profile
from coc_runner.domain.dice import D100Roll, RollOutcome, maximum_damage_expression
from coc_runner.domain.firearm_profiles import FirearmDamageBand


COC7_COMBAT_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第六章（战斗、行动顺序、闪避与反击）"
)
COC7_COMBAT_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx（人物卡、技能注释、武器列表、战斗轮可选规则）"
)
COC7_FIREARM_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 PDF p96-102"
    "（远程攻击、近距离、瞄准、多发射击、自动射击齐射、射程难度、"
    "霰弹枪、装填、贯穿与故障）"
)
COC7_MELEE_WEAPON_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 PDF p86-88"
    "（使用武器格斗、伤害、极限伤害与贯穿伤害）"
)
COC7_MELEE_WEAPON_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx 人物卡!B54:AJ56；"
    "武器列表!B3:J29（近战武器名称、技能、伤害、贯穿与伤害加值）"
)
COC7_FIGHTING_MANEUVER_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 PDF p88-89"
    "（战技、体格差惩罚骰、闪避与反击）"
)
COC7_FIGHTING_MANEUVER_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx 人物卡!AM55:AP55；"
    "附表!N3:P10；武器列表!E215（体格与战技比较）"
)


class MeleeDamageBonusMode(StrEnum):
    NONE = "none"
    HALF = "half"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class ParsedMeleeDamageProfile:
    damage_expression: str
    damage_bonus_mode: MeleeDamageBonusMode


class CombatActorKind(StrEnum):
    INVESTIGATOR = "investigator"
    NPC = "npc"


class FightingManeuverEffect(StrEnum):
    RESTRAIN = "restrain"
    DISARM = "disarm"
    KNOCK_DOWN = "knock_down"
    CREATE_DISADVANTAGE = "create_disadvantage"


class FightingManeuverResolution(StrEnum):
    MANEUVER_SUCCESS = "maneuver_success"
    MANEUVER_FAILED = "maneuver_failed"
    DODGE_SUCCESS = "dodge_success"
    COUNTERATTACK_SUCCESS = "counterattack_success"


@dataclass(frozen=True, slots=True)
class CombatBuildComparison:
    actor_build: int
    target_build: int
    build_difference: int
    penalty_dice: int
    maneuver_allowed: bool


class NpcCombatStatus(StrEnum):
    READY = "ready"
    WOUNDED = "wounded"
    DEFEATED = "defeated"


class CombatStatus(StrEnum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class NpcAttackMode(StrEnum):
    MELEE = "melee"
    FIREARM = "firearm"


class FirearmDefenseChoice(StrEnum):
    DIVE_FOR_COVER = "dive_for_cover"
    DO_NOT_DIVE = "do_not_dive"


class CombatEndReason(StrEnum):
    THREAT_NEUTRALIZED = "threat_neutralized"
    OPPONENTS_WITHDREW = "opponents_withdrew"
    INVESTIGATORS_WITHDREW = "investigators_withdrew"
    DEESCALATED = "deescalated"


class FirearmRangeBand(StrEnum):
    POINT_BLANK = "point_blank"
    BASE = "base"
    LONG = "long"
    EXTREME = "extreme"


@dataclass(frozen=True, slots=True)
class FirearmAttackParameters:
    range_band: FirearmRangeBand
    required_outcome: RollOutcome
    bonus_dice: int = 0
    damage_expression: str | None = None
    damage_range_maximum_yards: int | None = None


@dataclass(frozen=True, slots=True)
class FirearmDiceModifiers:
    bonus_dice: int = 0
    penalty_dice: int = 0


def compute_combat_build(*, strength: int, size: int) -> int:
    """Return CoC 7e Build from STR + SIZ using the card's reference table."""

    if strength < 1 or size < 1:
        raise ValueError("STR and SIZ must be positive")
    total = strength + size
    if total <= 64:
        return -2
    if total <= 84:
        return -1
    if total <= 124:
        return 0
    if total <= 164:
        return 1
    if total <= 204:
        return 2
    if total <= 284:
        return 3
    return 4 + ((total - 285) // 80)


def compare_fighting_maneuver_builds(
    *,
    actor_strength: int,
    actor_size: int,
    target_strength: int,
    target_size: int,
) -> CombatBuildComparison:
    """Resolve only the rulebook's Build modifier for a fighting maneuver."""

    actor_build = compute_combat_build(
        strength=actor_strength,
        size=actor_size,
    )
    target_build = compute_combat_build(
        strength=target_strength,
        size=target_size,
    )
    build_difference = max(0, target_build - actor_build)
    return CombatBuildComparison(
        actor_build=actor_build,
        target_build=target_build,
        build_difference=build_difference,
        penalty_dice=min(2, build_difference),
        maneuver_allowed=build_difference < 3,
    )


def fighting_maneuver_effect_label(effect: FightingManeuverEffect) -> str:
    return {
        FightingManeuverEffect.RESTRAIN: "擒抱 / 控制",
        FightingManeuverEffect.DISARM: "缴械",
        FightingManeuverEffect.KNOCK_DOWN: "击倒",
        FightingManeuverEffect.CREATE_DISADVANTAGE: "制造劣势",
    }[effect]


def resolve_investigator_combat_skill_value(
    *,
    skill_name: str,
    skills: Mapping[str, int],
    dexterity: int,
) -> int:
    """Resolve card-backed melee skills, including the blank-sheet base values."""

    aliases = {
        "格斗（斗殴）": ("格斗（斗殴）", "格斗(斗殴)", "斗殴"),
        "闪避": ("闪避",),
    }.get(skill_name, (skill_name,))
    explicit = next(
        (int(skills[name]) for name in aliases if name in skills),
        None,
    )
    if explicit is not None and explicit > 0:
        return explicit
    if skill_name == "格斗（斗殴）":
        return 25
    if skill_name == "闪避":
        return max(1, int(dexterity) // 2)
    raise ValueError(f"人物卡上没有可用的{skill_name}技能值。")


def resolve_investigator_melee_weapon_skill_value(
    *,
    skill_name: str,
    skills: Mapping[str, int],
    card_skill_value: int,
) -> int:
    """Resolve a reviewed melee row against current card skills."""

    requested_family = _melee_skill_family(skill_name)
    for candidate_name, candidate_value in skills.items():
        if _melee_skill_family(candidate_name) == requested_family:
            value = int(candidate_value)
            if value > 0:
                return value
    if 1 <= int(card_skill_value) <= 100:
        return int(card_skill_value)
    raise ValueError(f"人物卡近战武器栏没有可用的{skill_name}技能值。")


def parse_melee_damage_profile(damage_notation: str) -> ParsedMeleeDamageProfile:
    """Parse the blank-card damage notation without executing special effects."""

    normalized = re.sub(r"\s+", "", damage_notation).lower()
    normalized = normalized.replace("１／２", "1/2").replace("半db", "halfdb")
    normalized = normalized.replace("1/2db", "halfdb")
    if normalized.endswith("+halfdb"):
        damage_expression = normalized[: -len("+halfdb")]
        damage_bonus_mode = MeleeDamageBonusMode.HALF
    elif normalized.endswith("+db"):
        damage_expression = normalized[: -len("+db")]
        damage_bonus_mode = MeleeDamageBonusMode.FULL
    else:
        damage_expression = normalized
        damage_bonus_mode = MeleeDamageBonusMode.NONE
    if not re.fullmatch(
        r"(?:\d+d\d+|\d+)(?:[+-](?:\d+d\d+|\d+))*",
        damage_expression,
    ):
        raise ValueError("近战伤害只支持伤害骰、常数与末尾的 DB/半DB。")
    try:
        maximum_damage = maximum_damage_expression(damage_expression)
    except ValueError as exc:
        raise ValueError("近战武器的基础伤害要能造成至少 1 点伤害。") from exc
    if maximum_damage <= 0:
        raise ValueError("近战武器的基础伤害要能造成至少 1 点伤害。")
    return ParsedMeleeDamageProfile(
        damage_expression=damage_expression,
        damage_bonus_mode=damage_bonus_mode,
    )


def format_melee_damage_profile(
    *,
    damage_expression: str,
    damage_bonus_mode: MeleeDamageBonusMode,
) -> str:
    suffix = {
        MeleeDamageBonusMode.NONE: "",
        MeleeDamageBonusMode.HALF: "+半DB",
        MeleeDamageBonusMode.FULL: "+DB",
    }[damage_bonus_mode]
    return f"{damage_expression}{suffix}"


def compose_melee_damage_expression(
    *,
    damage_expression: str,
    damage_bonus_mode: MeleeDamageBonusMode,
) -> str:
    suffix = {
        MeleeDamageBonusMode.NONE: "",
        MeleeDamageBonusMode.HALF: "+halfdb",
        MeleeDamageBonusMode.FULL: "+db",
    }[damage_bonus_mode]
    return f"{damage_expression}{suffix}"


def melee_impaling_extra_damage_expression(damage_expression: str) -> str:
    """Return only the weapon dice rolled again after an impaling extreme hit."""

    normalized = re.sub(r"\s+", "", damage_expression).lower()
    dice_terms: list[str] = []
    current_index = 0
    for match in re.finditer(r"([+-]?)(\d+d\d+|\d+)", normalized):
        if match.start() != current_index:
            raise ValueError("近战武器的伤害写法读不出来。")
        sign, term = match.groups()
        if "d" in term:
            dice_terms.append(f"{sign if dice_terms else sign.lstrip('+')}{term}")
        current_index = match.end()
    if current_index != len(normalized) or not dice_terms:
        raise ValueError("可贯穿武器要包含可额外投掷的武器伤害骰。")
    expression = "".join(dice_terms)
    if maximum_damage_expression(expression) <= 0:
        raise ValueError("可贯穿武器的额外伤害骰要能造成至少 1 点伤害。")
    return expression


def _melee_skill_family(skill_name: str) -> str:
    normalized = re.sub(r"\s+", "", skill_name).casefold()
    normalized = normalized.replace("（", "(").replace("）", ")")
    if normalized.startswith("格斗(") and normalized.endswith(")"):
        normalized = normalized[3:-1]
    return normalized


def resolve_investigator_firearm_skill_value(
    *,
    skill_name: str,
    skills: Mapping[str, int],
    card_skill_value: int | None,
) -> int:
    """Resolve a firearm skill from current card skills, then the reviewed weapon row."""

    requested_family = _firearm_skill_family(skill_name)
    for candidate_name, candidate_value in skills.items():
        if _firearm_skill_family(candidate_name) == requested_family:
            value = int(candidate_value)
            if value > 0:
                return value
    if card_skill_value is not None and 1 <= int(card_skill_value) <= 100:
        return int(card_skill_value)
    raise ValueError(f"人物卡武器栏没有可用的{skill_name}技能值。")


def _point_blank(distance_feet: int, dexterity: int) -> bool:
    """Within a fifth of DEX in feet; with DEX 55 that is 11 feet, and 20 is already too far."""
    return distance_feet * 5 <= dexterity


def resolve_firearm_attack_parameters(
    *,
    distance_feet: int,
    base_range_yards: int,
    dexterity: int,
    range_damage_bands: Sequence[FirearmDamageBand] = (),
) -> FirearmAttackParameters:
    """Resolve range difficulty and any card-backed range-dependent damage."""

    if distance_feet < 0:
        raise ValueError("target distance must not be negative")
    if base_range_yards <= 0:
        raise ValueError("firearm base range must be positive")
    if not 1 <= dexterity <= 99:
        raise ValueError("dexterity must be between 1 and 99")

    if range_damage_bands:
        return _resolve_range_dependent_firearm_parameters(
            distance_feet=distance_feet,
            base_range_yards=base_range_yards,
            dexterity=dexterity,
            range_damage_bands=range_damage_bands,
        )

    base_range_feet = base_range_yards * 3
    if _point_blank(distance_feet, dexterity):
        return FirearmAttackParameters(
            range_band=FirearmRangeBand.POINT_BLANK,
            required_outcome=RollOutcome.SUCCESS,
            bonus_dice=1,
        )
    if distance_feet <= base_range_feet:
        return FirearmAttackParameters(
            range_band=FirearmRangeBand.BASE,
            required_outcome=RollOutcome.SUCCESS,
        )
    if distance_feet <= base_range_feet * 2:
        return FirearmAttackParameters(
            range_band=FirearmRangeBand.LONG,
            required_outcome=RollOutcome.HARD_SUCCESS,
        )
    if distance_feet <= base_range_feet * 4:
        return FirearmAttackParameters(
            range_band=FirearmRangeBand.EXTREME,
            required_outcome=RollOutcome.EXTREME_SUCCESS,
        )
    raise ValueError("目标超出这把武器四倍基础射程。")


def _resolve_range_dependent_firearm_parameters(
    *,
    distance_feet: int,
    base_range_yards: int,
    dexterity: int,
    range_damage_bands: Sequence[FirearmDamageBand],
) -> FirearmAttackParameters:
    if len(range_damage_bands) not in {2, 3}:
        raise ValueError("分段伤害枪械要有两段或三段射程。")
    ranges = [band.maximum_range_yards for band in range_damage_bands]
    if ranges[0] != base_range_yards:
        raise ValueError("分段伤害枪械的首段射程要等于基础射程。")
    if any(current >= following for current, following in zip(ranges, ranges[1:])):
        raise ValueError("分段伤害枪械的射程要严格递增。")

    selected_index = next(
        (
            index
            for index, band in enumerate(range_damage_bands)
            if distance_feet <= band.maximum_range_yards * 3
        ),
        None,
    )
    if selected_index is None:
        raise ValueError("目标超出这把武器分段表的最大射程。")

    selected_band = range_damage_bands[selected_index]
    if selected_index == 0 and _point_blank(distance_feet, dexterity):
        return FirearmAttackParameters(
            range_band=FirearmRangeBand.POINT_BLANK,
            required_outcome=RollOutcome.SUCCESS,
            bonus_dice=1,
            damage_expression=selected_band.damage_expression,
            damage_range_maximum_yards=selected_band.maximum_range_yards,
        )
    range_band, required_outcome = (
        (FirearmRangeBand.BASE, RollOutcome.SUCCESS),
        (FirearmRangeBand.LONG, RollOutcome.HARD_SUCCESS),
        (FirearmRangeBand.EXTREME, RollOutcome.EXTREME_SUCCESS),
    )[selected_index]
    return FirearmAttackParameters(
        range_band=range_band,
        required_outcome=required_outcome,
        damage_expression=selected_band.damage_expression,
        damage_range_maximum_yards=selected_band.maximum_range_yards,
    )


def firearm_outcome_meets_required_level(
    outcome: RollOutcome,
    required_outcome: RollOutcome,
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
        RollOutcome.CRITICAL_SUCCESS: 4,
        RollOutcome.SUCCESS: 1,
        RollOutcome.HARD_SUCCESS: 2,
        RollOutcome.EXTREME_SUCCESS: 3,
    }.get(required_outcome)
    if required_rank is None:
        raise ValueError("unsupported firearm difficulty outcome")
    return outcome_rank >= required_rank


def firearm_deals_extreme_damage(outcome: RollOutcome, required_outcome: RollOutcome) -> bool:
    """At very long range an extreme success only just hits; there it takes a critical."""
    return outcome == RollOutcome.CRITICAL_SUCCESS or (
        outcome == RollOutcome.EXTREME_SUCCESS and required_outcome in {RollOutcome.SUCCESS, RollOutcome.HARD_SUCCESS})


def firearm_roll_needing(roll: D100Roll, required_outcome: RollOutcome) -> D100Roll:
    divisor = {RollOutcome.HARD_SUCCESS: 2, RollOutcome.EXTREME_SUCCESS: 5}.get(required_outcome, 1)
    return roll.needing(1 if required_outcome == RollOutcome.CRITICAL_SUCCESS else max(1, roll.target // divisor))


def firearm_roll_malfunctions(*, roll_total: int, malfunction_threshold: int) -> bool:
    if not 1 <= roll_total <= 100:
        raise ValueError("firearm roll must be between 1 and 100")
    if not 1 <= malfunction_threshold <= 100:
        raise ValueError("malfunction threshold must be between 1 and 100")
    return roll_total >= malfunction_threshold


def resolve_firearm_max_shots_per_round(attacks_per_round: str) -> int:
    """Resolve only the card's discrete-shot allowance; volleys use automatic_fire."""

    return max(
        1,
        parse_firearm_rate_profile(attacks_per_round).maximum_discrete_shots,
    )


def resolve_firearm_dice_modifiers(
    *,
    range_bonus_dice: int,
    aimed: bool,
    multiple_shots: bool,
    cover_penalty_dice: int = 0,
    chase_moving_penalty_dice: int = 0,
    brawl_penalty_dice: int = 0,
) -> FirearmDiceModifiers:
    """Combine rule-backed firearm modifiers into at most two net dice."""

    if range_bonus_dice < 0:
        raise ValueError("range bonus dice must not be negative")
    if cover_penalty_dice not in {0, 1}:
        raise ValueError("cover penalty dice must be zero or one")
    if chase_moving_penalty_dice not in {0, 1}:
        raise ValueError("chase moving penalty dice must be zero or one")
    if brawl_penalty_dice not in {0, 1}:
        raise ValueError("brawl penalty dice must be zero or one")
    net_modifier = (
        range_bonus_dice
        + int(aimed)
        - int(multiple_shots)
        - cover_penalty_dice
        - chase_moving_penalty_dice
        - brawl_penalty_dice
    )
    net_modifier = max(-2, min(2, net_modifier))
    return FirearmDiceModifiers(
        bonus_dice=max(0, net_modifier),
        penalty_dice=max(0, -net_modifier),
    )


def _firearm_skill_family(skill_name: str) -> str:
    normalized = (
        skill_name.casefold()
        .replace("射击", "")
        .replace("（", "")
        .replace("）", "")
        .replace("(", "")
        .replace(")", "")
        .replace("／", "/")
        .replace(" ", "")
        .strip()
    )
    if "手枪" in normalized:
        return "handgun"
    if "步枪" in normalized or "霰弹枪" in normalized:
        return "rifle_shotgun"
    if "冲锋枪" in normalized:
        return "submachine_gun"
    if "机枪" in normalized:
        return "machine_gun"
    if "重武器" in normalized:
        return "heavy_weapons"
    if "弓" in normalized:
        return "bow"
    if "火焰喷射器" in normalized:
        return "flamethrower"
    return normalized
