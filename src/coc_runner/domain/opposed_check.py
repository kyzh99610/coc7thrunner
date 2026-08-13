from __future__ import annotations

from coc_runner.compat import StrEnum


COC7_OPPOSED_CHECK_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.7 对抗检定"
    "（书页 68 / PDF 76）"
)
COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 5.8 奖励骰与惩罚骰"
    "（书页 69 / PDF 77）"
)
COC7_OPPOSED_CHECK_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡技能/属性字段与“对抗检定平手”"
)
OPPOSED_CHECK_HOUSE_RULE_REFERENCE = "house_rules.md 6.1-6.3"


class OpposedCheckReferenceKind(StrEnum):
    SKILL = "skill"
    ATTRIBUTE = "attribute"
