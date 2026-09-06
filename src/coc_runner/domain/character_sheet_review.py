from __future__ import annotations

from coc_runner.domain.development import cthulhu_mythos_skill_value
from coc_runner.domain.models import Character


IMPORTED_CHARACTER_SANITY_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第八章（PDF p134 / 印刷页126）：理智上限"
)


def validate_reviewed_character_resources(
    character: Character, *, hit_points: int, magic_points: int, sanity: int,
) -> int:
    """Validate current sheet values, without healing or changing the character."""
    if not 0 <= hit_points <= character.max_hit_points:
        raise ValueError("当前 HP 不能高于按属性计算的上限；请复核属性或当前值。")
    if not 0 <= magic_points <= character.max_magic_points:
        raise ValueError("当前 MP 不能高于按属性计算的上限；请复核属性或当前值。")
    # Multiple localized names must not hide a larger Mythos score behind a smaller one.
    mythos = max((cthulhu_mythos_skill_value({name: score}) for name, score in character.skills.items()), default=0)
    maximum_sanity = max(0, 99 - mythos)
    if not 0 <= sanity <= maximum_sanity:
        raise ValueError(f"当前 SAN 超过理智上限 {maximum_sanity}（99 − 克苏鲁神话）；请人工修订。")
    return maximum_sanity
