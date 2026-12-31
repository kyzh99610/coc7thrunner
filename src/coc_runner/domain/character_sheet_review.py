from __future__ import annotations

from coc_runner.domain.development import cthulhu_mythos_skill_value
from coc_runner.domain.models import Character


def validate_reviewed_character_resources(
    character: Character, *, hit_points: int, magic_points: int, sanity: int,
) -> int:
    """Validate current sheet values, without healing or changing the character."""
    if not 0 <= hit_points <= character.max_hit_points:
        raise ValueError("生命值超过上限了，请检查。")
    if not 0 <= magic_points <= character.max_magic_points:
        raise ValueError("魔法值超过上限了，请检查。")
    # Multiple localized names must not hide a larger Mythos score behind a smaller one.
    mythos = max((cthulhu_mythos_skill_value({name: score}) for name, score in character.skills.items()), default=0)
    maximum_sanity = max(0, 99 - mythos)
    if not 0 <= sanity <= maximum_sanity:
        raise ValueError(f"理智最多 {maximum_sanity}（99 减去克苏鲁神话）。")
    return maximum_sanity
