"""Making a hero, and keeping the numbers on the card in step with class and level."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from coc_runner.dnd.models import Attack, Feature, Hero, Item, Resource, Slots, Spell
from coc_runner.dnd.rules import (
    ABILITIES, ARMOR, BACKGROUNDS, CALLINGS, PEOPLES, SKILLS, WEAPONS, Dice, Refusal, armor_class, average_hp, spell_slots,
)
from coc_runner.dnd.spells import FEATURES, SPELLS, STARTER_SPELLS

STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)
BONUS_LEVELS = (4, 8, 12, 16, 19)
_EXTRA_SKILLS = {"人类": 1, "半精灵": 2}
_HALVES = {"矮人": ["毒素"], "提夫林": ["火焰"]}
_PACKS = {
    "战士": ("探险背包", "绳索 50 尺", "口粮 5 天"), "法师": ("法术书", "材料包", "墨水和笔"), "牧师": ("圣徽", "治疗包", "口粮 5 天"),
    "游荡者": ("盗贼工具", "绳索 50 尺", "滚珠一袋"), "吟游诗人": ("鲁特琴", "漂亮衣服", "口粮 5 天"),
}


def roll_scores(dice: Dice) -> list[int]:
    """4d6, drop the lowest, six times."""
    return sorted((sum(sorted(dice.roll(6) for _ in range(4))[1:]) for _ in ABILITIES), reverse=True)


def known_spell(name: str) -> Spell:
    known = SPELLS[name]
    return Spell(**{field: getattr(known, field) for field in known.__slots__})


def weapon_attack(name: str, scores: dict[str, int]) -> Attack:
    weapon = WEAPONS[name]
    ability = "dex" if weapon.ranged or weapon.finesse and scores["dex"] >= scores["str"] else "str"
    return Attack(name=name, ability=ability, dice=weapon.damage, kind=weapon.kind, ranged=weapon.ranged,
                  reach=weapon.reach, note=weapon.note, both_hands=weapon.both_hands)


def make_hero(
    *, name: str, calling: str, people: str, background: str = "", level: int = 1, player: str = "",
    scores: Sequence[int] | Mapping[str, int] = STANDARD_ARRAY, edition: str = "2014", hero_id: str = "",
) -> Hero:
    """A card that can be played at once. Loose ``scores`` go where the class needs them most; named ones stay where they are."""
    job, kin = CALLINGS.get(calling), PEOPLES.get(people)
    if job is None or kin is None:
        raise Refusal("先选好职业和种族。")
    if background and background not in BACKGROUNDS:
        raise Refusal("没有这个背景。")
    points = dict(scores) if isinstance(scores, Mapping) else dict(zip(job.first, sorted(scores, reverse=True), strict=True))
    points[job.first[0]] += 2
    points[job.first[1]] += 1
    for _ in (one for one in BONUS_LEVELS if one <= level):
        for _ in range(2):
            lowest = next((ability for ability in job.first if points[ability] < 20), None)
            if lowest:
                points[lowest] += 1
    skills = dict.fromkeys(BACKGROUNDS.get(background, ()), 1)
    if people == "精灵":
        skills["perception"] = 1
    for want, options in ((job.picks, job.skills), (_EXTRA_SKILLS.get(people, 0), (*job.skills, *SKILLS))):
        for skill in options:
            if want and skill not in skills:
                skills[skill] = 1
                want -= 1
    hero = Hero(
        **({"hero_id": hero_id} if hero_id else {}),
        name=name, player=player, calling=calling, people=people, background=background, level=level,
        scores={ability: points[ability] for ability in ABILITIES}, saves=list(job.saves), skills=skills,
        armor=job.armor, shield=job.shield, speed=30 if edition == "2024" else kin.speed, hit_die=job.hit_die,
        attacks=[weapon_attack(weapon, points) for weapon in job.weapons], casting=job.casting, spell_ability=job.spell_ability,
        halves=_HALVES.get(people, []), features=[Feature(name=f"{people}血统", note="；".join(kin.traits) + "。")],
        items=[Item(name=one) for one in _PACKS.get(calling, ("探险背包", "口粮 5 天"))], gold=10,
    )
    expert = {"游荡者": 1, "吟游诗人": 3}.get(calling)
    if expert and level >= expert:
        for skill in [skill for skill in job.skills if skill in skills][:2]:
            hero.skills[skill] = 2
    if calling == "武僧":
        for attack in hero.attacks:
            if attack.name == "徒手":
                attack.ability, attack.dice = "dex", "1d4"
    learn(hero, edition=edition)
    hero.max_hp = average_hp(job.hit_die, level, points["con"])
    hero.hp, hero.hit_dice_left = hero.max_hp, level
    refresh_ac(hero)
    hero.made = True
    return hero


def learn(hero: Hero, *, edition: str = "2014", since: int = 0) -> None:
    """Add the class features, counters, slots and starter spells of every level above ``since``."""
    for feature in FEATURES.get(hero.calling, ()):
        if not since < feature.level <= hero.level or any(one.name == feature.name for one in hero.features):
            continue
        hero.features.append(Feature(name=feature.name, note=feature.note.replace("{sneak}", str((hero.level + 1) // 2))))
        if feature.uses:
            uses = _uses(hero, feature.uses)
            hero.resources.append(Resource(name=feature.name, most=uses, left=uses, rest=feature.rest))
    for resource in hero.resources:  # counters that grow with the level
        rule = next((one.uses for one in FEATURES.get(hero.calling, ()) if one.name == resource.name), "")
        if rule in {"level", "level5"}:
            most = _uses(hero, rule)
            resource.left, resource.most = resource.left + max(0, most - resource.most), most
    for feature in hero.features:
        if feature.name == "偷袭":
            feature.note = next(one.note for one in FEATURES["游荡者"] if one.name == "偷袭").replace("{sneak}", str((hero.level + 1) // 2))
    before = max(hero.slots, default=0)
    refresh_slots(hero, edition=edition)
    highest = max(hero.slots, default=0)
    for name in STARTER_SPELLS.get(hero.calling, ()) if hero.casting != "none" else ():
        known = SPELLS[name]
        new = known.level == 0 and not since or before < known.level <= highest
        if new and not any(one.name == name for one in hero.spells):
            hero.spells.append(known_spell(name))


def _uses(hero: Hero, rule: str) -> int:
    if rule in ABILITIES:
        return max(1, hero.modifier(rule))
    return {"level": hero.level, "level5": hero.level * 5}.get(rule) or int(rule)


def refresh_slots(hero: Hero, *, edition: str = "2014") -> None:
    """Slots by class and level. What was already used stays used."""
    full = spell_slots(hero.casting, hero.level, edition=edition)
    hero.slots = {
        ring: Slots(most=most, left=max(0, most - (old.most - old.left if (old := hero.slots.get(ring)) else 0)))
        for ring, most in full.items()
    }


def refresh_ac(hero: Hero) -> None:
    if hero.armor in ARMOR:
        hero.ac = max(1, min(40, armor_class(hero.armor, hero.scores, shield=hero.shield) + hero.ac_bonus))


def level_up(hero: Hero, gained_hp: int, *, edition: str = "2014") -> None:
    before = hero.level
    hero.level = before + 1
    more = max(1, gained_hp + hero.modifier("con"))
    hero.max_hp += more
    if hero.hp:  # whoever is down stays down
        hero.hp = min(hero.max_hp, hero.hp + more)
    hero.hit_dice_left = min(hero.level, hero.hit_dice_left + 1)
    learn(hero, edition=edition, since=before)


def renewed(hero: Hero) -> Hero:
    """The same person, rested, on the way to the next adventure. Level, belongings and memories stay."""
    fresh = hero.model_copy(deep=True)
    fresh.hp, fresh.temp_hp, fresh.hit_dice_left = fresh.max_hp, 0, fresh.level
    fresh.conditions, fresh.concentrating, fresh.exhaustion = [], "", 0
    fresh.fate, fresh.death_passes, fresh.death_fails = "up", 0, 0
    for slot in fresh.slots.values():
        slot.left = slot.most
    for counter in fresh.resources:
        counter.left = counter.most
    return fresh


# Four strangers who can start walking right away.
READY_MADE: tuple[dict[str, str], ...] = (
    {"name": "布琳·石桥", "calling": "战士", "people": "矮人", "background": "士兵",
     "look": "结实的矮人，灰辫子里编着一枚旧军徽，说话前总要先哼一声。",
     "story": "守过三年边境，回乡时哨站已经空了。想知道当年是谁下令撤走的，也怕答案和自己有关。"},
    {"name": "艾莉雅·晨露", "calling": "牧师", "people": "半精灵", "background": "侍僧",
     "look": "披着洗得发白的旅行斗篷，圣徽是手刻的木头。",
     "story": "神殿让大家等一个神迹，等不下去就自己上路了。每晚都给老师写信，还没寄出过一封。"},
    {"name": "小砂", "calling": "游荡者", "people": "半身人", "background": "流浪儿",
     "look": "个子小，口袋多，眼睛一直在数出口。",
     "story": "从城里的“账房”手下偷跑出来，身上带着不该带走的一把钥匙。最怕听见有人吹三声口哨。"},
    {"name": "伊文·灰羽", "calling": "法师", "people": "人类", "background": "贤者",
     "look": "墨水染黑了指尖，背包里书比干粮多。",
     "story": "毕业论文被导师署了名。发誓要找到一样没有人见过的东西，这次由自己来写。"},
)


def ready_made(place: int, *, level: int = 1, edition: str = "2014", hero_id: str = "", player: str = "") -> Hero:
    who = READY_MADE[place % len(READY_MADE)]
    hero = make_hero(name=who["name"], calling=who["calling"], people=who["people"], background=who["background"],
                     level=level, edition=edition, hero_id=hero_id, player=player)
    hero.look, hero.story = who["look"], who["story"]
    return hero
