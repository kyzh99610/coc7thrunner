"""Changing a character card piece by piece. Whoever holds the seat may do it, and so may the DM."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import re
from typing import TypeVar

from coc_runner.api.dnd.forms import Form, amount, line, number, one_of, ticked, words
from coc_runner.dnd.cards import known_spell, refresh_ac, refresh_slots, weapon_attack
from coc_runner.dnd.models import Attack, Feature, Hero, Resource, Spell
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import ABILITIES, CASTING, DAMAGE_TYPES, SKILLS, STATES, STYLES, WEAPONS, Refusal
from coc_runner.dnd.spells import SPELLS

T = TypeVar("T")
_GONE = "它已经不在卡上了。"


def split_list(text: str) -> list[str]:
    return [one.strip() for one in re.split(r"[、，,；;\n]", text) if one.strip()]


def _place(rows: Sequence[T], key: str, value: str) -> int | None:
    """Where a row sits, or nothing when the form is for a new one."""
    if not value:
        return None
    place = next((n for n, one in enumerate(rows) if getattr(one, key) == value), None)
    if place is None:
        raise Refusal(_GONE)
    return place


def _put(rows: list[T], place: int | None, one: T, most: int, full: str) -> list[T]:
    if place is not None:
        return [*rows[:place], one, *rows[place + 1:]]
    if len(rows) >= most:
        raise Refusal(full)
    return [*rows, one]


def _basic(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    before = hero.max_hp, hero.level
    hero.name = line(form, "name", "名字", limit=40, needed=True)
    hero.people, hero.path, hero.background = (line(form, key, label) for key, label in (("people", "种族"), ("path", "子职业"), ("background", "背景")))
    hero.calling = line(form, "calling", "职业", needed=True)
    hero.level, hero.xp = number(form, "level", "等级", 1, 20), number(form, "xp", "经验", 0, 999999)
    hero.max_hp, hero.speed = number(form, "max_hp", "生命上限", 1, 9999), number(form, "speed", "速度", 0, 500)
    hero.hp = min(hero.max_hp, hero.hp + max(0, hero.max_hp - before[0])) if hero.hp else 0
    hero.hit_die = int(one_of(form, "hit_die", "生命骰", {"6", "8", "10", "12"}))  # type: ignore[assignment]
    hero.hit_dice_left = max(0, min(hero.level, hero.hit_dice_left + hero.level - before[1]))
    hero.initiative_bonus = number(form, "initiative_bonus", "先攻额外加", -20, 40, 0)
    hero.crit_from = number(form, "crit_from", "掷出几算重击", 15, 20, 20)
    hero.armor, hero.shield = line(form, "armor", "护甲", needed=True), ticked(form, "shield")
    hero.style = one_of(form, "style", "战斗风格", {"", hero.style, *STYLES})
    hero.ac_bonus = number(form, "ac_bonus", "护甲等级额外加", -20, 40, 0)
    hero.halves, hero.ignores = split_list(form.get("halves", ""))[:12], split_list(form.get("ignores", ""))[:12]
    refresh_ac(hero)
    if hero.level != before[1]:
        refresh_slots(hero, edition=play.table.edition)


def _numbers(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.scores = {key: number(form, f"score_{key}", name, 1, 30) for key, name in ABILITIES.items()}
    hero.saves = [key for key in ABILITIES if ticked(form, f"save_{key}")]  # type: ignore[misc]
    ranks = {key: int(one_of(form, f"skill_{key}", name, {"0", "1", "2"}, "0")) for key, (name, _) in SKILLS.items()}
    hero.skills = {key: rank for key, rank in ranks.items() if rank}
    refresh_ac(hero)


def _attack(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    place = _place(hero.attacks, "attack_id", form.get("attack_id", ""))
    old = hero.attacks[place] if place is not None else None
    one = Attack.model_validate({
        **({"attack_id": old.attack_id, "finesse": old.finesse} if old else {}), "name": line(form, "name", "名字", limit=40, needed=True),
        "dice": amount(form, "dice", "伤害骰", needed=True), "both_hands": amount(form, "both_hands", "双手伤害"),
        "kind": one_of(form, "kind", "伤害类型", DAMAGE_TYPES), "ability": one_of(form, "ability", "用哪项属性", ABILITIES),
        "bonus": number(form, "bonus", "魔法加值", -20, 40, 0), "reach": line(form, "reach", "距离"), "note": line(form, "note", "说明"),
        "proficient": ticked(form, "proficient"), "add_ability": ticked(form, "add_ability"), "ranged": ticked(form, "ranged"),
        "light": ticked(form, "light"), "magic": ticked(form, "magic"), "ammo": line(form, "ammo", "弹药", limit=40)})
    hero.attacks = _put(hero.attacks, place, one, 12, "武器最多 12 件，先去掉一件。")


def _attack_add(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.attacks = _put(hero.attacks, None, weapon_attack(one_of(form, "weapon", "武器", WEAPONS), hero.scores, nimble=hero.calling == "武僧"), 12, "武器最多 12 件，先去掉一件。")


def _spell(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    place = _place(hero.spells, "spell_id", form.get("spell_id", ""))
    old = hero.spells[place] if place is not None else None
    grows = (old.grows if old and old.grows else "dice") if ticked(form, "grows") else ""
    how = one_of(form, "how", "怎么算", {"attack", "save", "hit", "heal", "sleep", "effect"})
    one = Spell.model_validate({
        **({"spell_id": old.spell_id} if old else {}), "name": line(form, "name", "名字", limit=40, needed=True),
        "level": number(form, "level", "几环", 0, 9), "how": how, "cast": line(form, "cast", "施放要用", needed=True), "reach": line(form, "reach", "距离"),
        "dice": amount(form, "dice", "骰子", needed=how in {"attack", "hit", "heal", "sleep"}), "kind": one_of(form, "kind", "伤害类型", {"", *DAMAGE_TYPES}),
        "save": one_of(form, "save", "哪项豁免", ABILITIES, "dex") if how == "save" else "", "more": amount(form, "more", "每高一环多"),
        "shots": number(form, "shots", "打几下", 1, 12, 1), "more_shots": number(form, "more_shots", "每高一环多打几下", 0, 4, 0),
        "condition": one_of(form, "condition", "状态", {"", *STATES}), "rounds": number(form, "rounds", "状态几轮", 0, 600, 0),
        "again": ticked(form, "again"), "ritual": ticked(form, "ritual"), "note": line(form, "note", "说明"), "grows": grows,
        "concentration": ticked(form, "concentration"), "half": ticked(form, "half"), "add_ability": ticked(form, "add_ability")})
    hero.spells = _put(hero.spells, place, one, 80, "法术太多了，先去掉几个。")


def _spell_add(play: Play, me: str, form: Form) -> None:
    hero, name = play.hero(me), one_of(form, "spell", "法术", SPELLS)
    if any(one.name == name for one in hero.spells):
        raise Refusal(f"卡上已经有{name}了。")
    hero.spells = _put(hero.spells, None, known_spell(name, play.table.edition), 80, "法术太多了，先去掉几个。")


def _casting(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.casting = one_of(form, "casting", "法术位怎么算", CASTING)  # type: ignore[assignment]
    hero.spell_ability = "" if hero.casting == "none" else one_of(form, "spell_ability", "施法用哪项属性", ABILITIES, "int")  # type: ignore[assignment]
    refresh_slots(hero, edition=play.table.edition)


def _slot(play: Play, me: str, form: Form) -> None:
    slot = play.hero(me).slots.get(number(form, "ring", "几环", 1, 9))
    if slot is None:
        raise Refusal("没有这一环的法术位。")
    slot.left = number(form, "left", "还剩几个", 0, slot.most)


def _feature(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    place = _numbered(hero, form)
    one = Feature(name=line(form, "name", "名字", needed=True), note=words(form, "note", "说明", limit=6000))
    hero.features = _put(hero.features, place, one, 60, "能力太多了，先去掉几项。")


def _numbered(hero: Hero, form: Form) -> int | None:
    if not form.get("place", ""):
        return None
    place = number(form, "place", "能力", 0, 999)
    if place >= len(hero.features):
        raise Refusal(_GONE)
    return place


def _resource(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    place = _place(hero.resources, "resource_id", form.get("resource_id", ""))
    most = number(form, "most", "一共几次", 1, 9999)
    one = Resource.model_validate({
        **({"resource_id": form["resource_id"]} if place is not None else {}), "name": line(form, "name", "名字", limit=40, needed=True), "most": most,
        "left": min(most, number(form, "left", "还剩几次", 0, 9999, most)), "rest": one_of(form, "rest", "怎么恢复", {"short", "one", "long", ""})})
    hero.resources = _put(hero.resources, place, one, 20, "要数次数的太多了，先去掉几项。")


def _drop(rows: str, key: str) -> Callable[[Play, str, Form], None]:
    def drop(play: Play, me: str, form: Form) -> None:
        hero = play.hero(me)
        left = [one for one in getattr(hero, rows) if getattr(one, key) != form.get(key)]
        if len(left) == len(getattr(hero, rows)):
            raise Refusal(_GONE)
        setattr(hero, rows, left)

    return drop


def _feature_drop(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    place = _numbered(hero, form)
    if place is None:
        raise Refusal(_GONE)
    hero.features = [*hero.features[:place], *hero.features[place + 1:]]


def _proficiencies(play: Play, me: str, form: Form) -> None:
    play.hero(me).proficiencies = words(form, "proficiencies", "会用什么", limit=6000)


def _story(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.look, hero.story = words(form, "look", "外貌", limit=6000), words(form, "story", "背景和秘密", limit=6000)


CARD_ACTIONS: Mapping[str, tuple[Callable[[Play, str, Form], None], str]] = {
    "card-basic": (_basic, "改了人物卡"),
    "card-numbers": (_numbers, "改了属性和技能"),
    "card-attack": (_attack, "改了武器"),
    "card-attack-add": (_attack_add, "加了武器"),
    "card-attack-drop": (_drop("attacks", "attack_id"), "去掉了武器"),
    "card-casting": (_casting, "改了施法方式"),
    "card-spell": (_spell, "改了法术"),
    "card-spell-add": (_spell_add, "加了法术"),
    "card-spell-drop": (_drop("spells", "spell_id"), "去掉了法术"),
    "card-slot": (_slot, "改了法术位"),
    "card-feature": (_feature, "改了能力"),
    "card-feature-drop": (_feature_drop, "去掉了能力"),
    "card-resource": (_resource, "改了次数"),
    "card-resource-drop": (_drop("resources", "resource_id"), "去掉了一项次数"),
    "card-proficiencies": (_proficiencies, "改了熟练"),
    "card-story": (_story, "改了外貌和故事"),
}
