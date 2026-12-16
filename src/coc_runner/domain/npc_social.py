from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.compat import StrEnum


COC7_NPC_SOCIAL_RULE_REFERENCE = "COC7th核心规则书v1.2.1.pdf · 社交技能与心理学"
COC7_NPC_SOCIAL_SHEET_REFERENCE = "COC七版规则空白卡.xlsx · 技能字段"
NPC_SOCIAL_HOUSE_RULE_REFERENCE = "house_rules.md 10.1-10.3"


class PersonalNpcAttitude(BaseModel):
    """Keeper's case-local exception to the general stance. None removes the exception."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    npc_id: str = Field(min_length=1)
    investigator_id: str = Field(min_length=1)
    previous: str | None = Field(min_length=1, max_length=120)
    stance: str | None = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=600)


class NpcSocialCheckMode(StrEnum):
    INFLUENCE = "influence"
    INSIGHT = "insight"


class NpcSocialOutcomeKind(StrEnum):
    NO_CHANGE = "no_change"
    LIMITED_COOPERATION = "limited_cooperation"
    OPPORTUNITY_OPENED = "opportunity_opened"
    REFUSED = "refused"
    BACKFIRED = "backfired"
    INSIGHT_OBTAINED = "insight_obtained"


_INFLUENCE_SKILL_NAMES = ("取悦", "魅惑", "话术", "恐吓", "说服")
_INSIGHT_SKILL_NAMES = ("心理学",)


def classify_npc_social_skill(skill_name: str) -> NpcSocialCheckMode | None:
    normalized = "".join(skill_name.strip().split())
    if _matches_skill_name(normalized, _INFLUENCE_SKILL_NAMES):
        return NpcSocialCheckMode.INFLUENCE
    if _matches_skill_name(normalized, _INSIGHT_SKILL_NAMES):
        return NpcSocialCheckMode.INSIGHT
    return None


def npc_social_outcome_allowed(
    *,
    mode: NpcSocialCheckMode,
    outcome: NpcSocialOutcomeKind,
) -> bool:
    if mode == NpcSocialCheckMode.INSIGHT:
        return outcome in {
            NpcSocialOutcomeKind.NO_CHANGE,
            NpcSocialOutcomeKind.INSIGHT_OBTAINED,
        }
    return outcome != NpcSocialOutcomeKind.INSIGHT_OBTAINED


def _matches_skill_name(value: str, names: tuple[str, ...]) -> bool:
    return any(
        value == name
        or value.startswith(f"{name}(")
        or value.startswith(f"{name}（")
        for name in names
    )
