from __future__ import annotations

from collections.abc import Mapping

from coc_runner.compat import StrEnum


COC7_COMBAT_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第六章（战斗、行动顺序、闪避与反击）"
)
COC7_COMBAT_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx（人物卡、技能注释、武器列表、战斗轮可选规则）"
)


class CombatActorKind(StrEnum):
    INVESTIGATOR = "investigator"
    NPC = "npc"


class NpcCombatStatus(StrEnum):
    READY = "ready"
    WOUNDED = "wounded"
    DEFEATED = "defeated"


class CombatStatus(StrEnum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class CombatEndReason(StrEnum):
    THREAT_NEUTRALIZED = "threat_neutralized"
    OPPONENTS_WITHDREW = "opponents_withdrew"
    INVESTIGATORS_WITHDREW = "investigators_withdrew"
    DEESCALATED = "deescalated"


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
