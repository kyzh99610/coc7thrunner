from __future__ import annotations

from collections.abc import Sequence

from coc_runner.compat import StrEnum


COC7_GROUP_SKILL_CHECK_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.4 复数玩家为一项技能检定掷骰"
    "（书页 66 / PDF 74）"
)
COC7_GROUP_SKILL_CHECK_SHEET_REFERENCE = "COC七版规则空白卡.xlsx · 人物卡技能字段"
GROUP_SKILL_CHECK_HOUSE_RULE_REFERENCE = "house_rules.md 4.2, 6.1-6.5"


class GroupSkillCheckResolutionMode(StrEnum):
    ANY_SUCCESS = "any_success"
    ALL_SUCCEED = "all_succeed"


def evaluate_group_skill_check(
    *,
    mode: GroupSkillCheckResolutionMode,
    participant_successes: Sequence[bool],
) -> bool:
    successes = tuple(participant_successes)
    if not 2 <= len(successes) <= 4:
        raise ValueError("group skill checks require 2-4 participant results")
    if mode == GroupSkillCheckResolutionMode.ANY_SUCCESS:
        return any(successes)
    if mode == GroupSkillCheckResolutionMode.ALL_SUCCEED:
        return all(successes)
    raise ValueError(f"unsupported group skill check mode: {mode}")
