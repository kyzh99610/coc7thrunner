"""Making a hero, and keeping the numbers on the card in step with class and level."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import re

from coc_runner.dnd.features import (
    PATHS, STYLE_LEVELS, Feature as Known, bonus_levels, class_features, martial_die, path_level, quicker, steps, written,
)
from coc_runner.dnd.models import Feature, Hero, Item, Resource, Slots, Spell
from coc_runner.dnd.packs import bare, refresh_ac, weapon_attack
from coc_runner.dnd.rules import (
    ABILITIES, BACKGROUNDS, CALLINGS, PEOPLES, SKILLS, STYLES, WEAPONS, Dice, Refusal, average_hp, proficiency, read_amount, spell_slots,
)
from coc_runner.dnd.spells import STARTER_SPELLS, spell_facts

STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)
_EXTRA_SKILLS = {"人类": 1, "半精灵": 2}
_HALVES = {"矮人": ["毒素"], "提夫林": ["火焰"], "龙裔": ["火焰"]}
_BIRTHRIGHT = {"精灵": "perception", "半兽人": "intimidation"}
# What everybody carries, and what a class cannot do without. ``×`` counts them.
_COMMON = ("背包", "铺盖", "火绒盒", "火把×5", "口粮×5", "水袋")
_PACKS = {
    "战士": ("绳索 50 尺",), "野蛮人": ("绳索 50 尺", "抓钩"), "圣武士": ("圣徽",), "游侠": ("绳索 50 尺", "捕兽夹"), "武僧": ("绳索 50 尺",), "法师": ("法术书", "材料包", "墨水和笔"),
    "术士": ("材料包",), "邪术师": ("奥术法器",), "牧师": ("圣徽", "治疗包"), "德鲁伊": ("材料包", "草药工具"), "游荡者": ("盗贼工具", "绳索 50 尺", "滚珠一袋"),
    "吟游诗人": ("鲁特琴", "漂亮衣服"),
}
_COUNTED = re.compile(r"^(.+)×(\d+)$")


def roll_scores(dice: Dice) -> list[int]:
    """4d6, drop the lowest, six times."""
    return sorted((sum(sorted(dice.roll(6) for _ in range(4))[1:]) for _ in ABILITIES), reverse=True)


def known_spell(name: str, edition: str = "2014") -> Spell:
    known = spell_facts(name, edition)
    return Spell(**{field: getattr(known, field) for field in known.__slots__})


def pack(calling: str, weapons: Sequence[str] = ()) -> list[Item]:
    things = []
    for one in (*_COMMON, *_PACKS.get(calling, ()), *dict.fromkeys(f"{WEAPONS[weapon].ammo}×20" for weapon in weapons if WEAPONS[weapon].ammo)):
        counted = _COUNTED.match(one)
        things.append(Item(name=counted[1], count=int(counted[2])) if counted else Item(name=one))
    return things


def make_hero(
    *, name: str, calling: str, people: str, background: str = "", level: int = 1, player: str = "", style: str = "", path: str = "",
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
    for _ in (one for one in bonus_levels(calling) if one <= level):
        for _ in range(2):
            lowest = next((ability for ability in job.first if points[ability] < 20), None)
            if lowest:
                points[lowest] += 1
    skills = dict.fromkeys(BACKGROUNDS.get(background, ()), 1)
    if people in _BIRTHRIGHT:
        skills[_BIRTHRIGHT[people]] = 1
    for want, options in ((job.picks, job.skills), (_EXTRA_SKILLS.get(people, 0), (*job.skills, *SKILLS))):
        for skill in options:
            if want and skill not in skills:
                skills[skill] = 1
                want -= 1
    hero = Hero(
        **({"hero_id": hero_id} if hero_id else {}),
        name=name, player=player, calling=calling, people=people, background=background, level=level,
        scores={ability: points[ability] for ability in ABILITIES}, saves=list(job.saves), skills=skills,
        armor=job.armor, shield=job.shield, speed=max(30, kin.speed) if edition == "2024" else kin.speed, hit_die=job.hit_die,
        attacks=[weapon_attack(weapon, points, nimble=calling == "武僧") for weapon in job.weapons], casting=job.casting, spell_ability=job.spell_ability,
        halves=_HALVES.get(people, []), features=[Feature(name=f"{people}血统", note="；".join(kin.gifts(edition)) + "。")],
        items=pack(calling, job.weapons), gold=10,
    )
    _birthright(hero, edition)
    known_path = PATHS.get(calling)
    hero.path = path or (known_path.name if known_path and level >= path_level(calling, edition) else "")
    if style and style in STYLES and level >= STYLE_LEVELS.get(calling, 99):
        hero.style = style
    expert = {"游荡者": 1, "吟游诗人": 2 if edition == "2024" else 3}.get(calling)
    if expert and level >= expert:
        for skill in [skill for skill in job.skills if skill in skills][:2]:
            hero.skills[skill] = 2
    learn(hero, edition=edition)
    hero.max_hp = average_hp(job.hit_die, level, points["con"]) + level * _tougher(hero, edition)
    hero.hp, hero.hit_dice_left = hero.max_hp, level
    refresh_ac(hero)
    hero.made = True
    return hero


def _birthright(hero: Hero, edition: str) -> None:
    """Counters that come with a people."""
    if hero.people in {"半兽人", "兽人"}:
        hero.resources.append(Resource(name="不肯倒下", rest="long"))
    if hero.people == "龙裔":
        most = proficiency(hero.level) if edition == "2024" else 1
        hero.resources.append(Resource(name="吐息", most=most, left=most, rest="long" if edition == "2024" else "short"))


def _tougher(hero: Hero, edition: str) -> int:
    """Hit points beyond the die at every level."""
    return (hero.people == "矮人" and edition == "2024") + (hero.path == "龙族血脉")


def learn(hero: Hero, *, edition: str = "2014", since: int = 0) -> None:
    """Add the class features, counters, slots and starter spells of every level above ``since``, and let what was there grow."""
    known = class_features(hero.calling, edition, hero.path)
    for feature in known:
        if feature.level > hero.level or since and feature.level <= since and not _of_path(hero, feature) or any(one.name == feature.name for one in hero.features):
            continue
        hero.features.append(Feature(name=feature.name, note=written(feature, hero.level)))
        if feature.uses and not any(one.name == feature.name for one in hero.resources):
            uses = _uses(hero, feature.uses)
            hero.resources.append(Resource.model_validate({"name": feature.name, "most": uses, "left": uses, "rest": feature.rest}))
    _grow(hero, known, edition)
    _numbers(hero, edition, since)
    before = max(hero.slots, default=0)
    refresh_slots(hero, edition=edition)
    highest = max(hero.slots, default=0)
    path = PATHS.get(hero.calling)
    gifts = path.spells if path and path.name == hero.path else ()
    for name in (*gifts, *STARTER_SPELLS.get(hero.calling, ())) if hero.casting != "none" else ():
        spell = spell_facts(name, edition)
        new = spell.level == 0 and not since or before < spell.level <= highest or name in gifts and spell.level <= highest
        if new and not any(one.name == name for one in hero.spells):
            hero.spells.append(known_spell(name, edition))
    if hero.calling == "邪术师" and hero.level >= 2:
        for one in hero.spells:
            if one.name == "魔能爆":
                one.add_ability = True


def _of_path(hero: Hero, feature: Known) -> bool:
    """A path may be written on the card some levels late; what it gave before still comes."""
    path = PATHS.get(hero.calling)
    return bool(path and path.name == hero.path and any(one.name == feature.name for one in path.features))


def _grow(hero: Hero, known: Sequence[Known], edition: str) -> None:
    """Counters and texts that change with the level."""
    for resource in hero.resources:
        rule = next((one.uses for one in known if one.name == resource.name), "")
        if resource.name == "吐息" and edition == "2024":
            rule = str(proficiency(hero.level))
        most = _uses(hero, rule) if rule else resource.most
        if most > resource.most:
            resource.left, resource.most = resource.left + most - resource.most, most
        if resource.name == "诗人激励" and hero.level >= 5:
            resource.rest = "short"
    for feature in hero.features:
        source = next((one for one in known if one.name == feature.name and "{" in one.note), None)
        if source and feature.note in {written(source, level) for level in range(1, 21)}:
            feature.note = written(source, hero.level)


def _numbers(hero: Hero, edition: str, since: int) -> None:
    """Speed, fists, saves and critical hits."""
    hero.speed += quicker(hero.calling, hero.level, edition) - (quicker(hero.calling, since, edition) if since else 0)
    names = {one.name for one in hero.features}
    if hero.calling == "武僧":
        die = martial_die(hero.level, edition)
        for attack in hero.attacks:
            sides = read_amount(attack.dice).dice
            if attack.name == "徒手":
                attack.ability, attack.dice = "dex" if hero.scores["dex"] >= hero.scores["str"] else "str", die
            elif not attack.ranged and attack.name in WEAPONS and sides and sides[0][1] < read_amount(die).dice[0][1]:
                attack.dice = die
    if "金刚魂" in names:
        hero.saves = list(ABILITIES)  # type: ignore[assignment]
    if "滑溜心智" in names:
        hero.saves = [one for one in ABILITIES if one in {*hero.saves, "wis", *(["cha"] if edition == "2024" else [])}]  # type: ignore[assignment]
    if "精通重击" in names:
        hero.crit_from = min(hero.crit_from, 18 if "卓越重击" in names else 19)
    if "百毒不侵" in names and "毒素" not in hero.ignores:
        hero.ignores = [*hero.ignores, "毒素"]
    if "龙族韧性" in names and hero.armor == "无甲":
        hero.armor = bare(hero)


def _uses(hero: Hero, rule: str) -> int:
    if ":" in rule:
        return max(1, steps(rule, hero.level))
    if rule.startswith("1+"):
        return 1 + max(0, hero.modifier(rule[2:]))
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


def level_up(hero: Hero, gained_hp: int, *, edition: str = "2014", path: str = "", style: str = "") -> None:
    before = hero.level
    hero.level = before + 1
    if path:
        hero.path = path
    elif not hero.path and hero.calling in PATHS and hero.level >= path_level(hero.calling, edition):
        hero.path = PATHS[hero.calling].name
    if style in STYLES:
        hero.style = style
    more = max(1, gained_hp + hero.modifier("con")) + _tougher(hero, edition)
    hero.max_hp += more
    if hero.hp:  # whoever is down stays down
        hero.hp = min(hero.max_hp, hero.hp + more)
    hero.hit_dice_left = min(hero.level, hero.hit_dice_left + 1)
    learn(hero, edition=edition, since=before)
    refresh_ac(hero)


def renewed(hero: Hero) -> Hero:
    """The same person, rested, on the way to the next adventure. Level, belongings and memories stay."""
    fresh = hero.model_copy(deep=True)
    fresh.hp, fresh.temp_hp, fresh.hit_dice_left = fresh.max_hp, 0, fresh.level
    fresh.conditions, fresh.concentrating, fresh.exhaustion = [], "", 0
    fresh.fate, fresh.death_passes, fresh.death_fails = "up", 0, 0
    fresh.shape, fresh.running, fresh.shot = None, {}, {}
    for slot in fresh.slots.values():
        slot.left = slot.most
    for counter in fresh.resources:
        counter.left = counter.most
    return fresh


# Four strangers who can start walking right away.
READY_MADE: tuple[dict[str, str], ...] = (
    {"name": "布琳·石桥", "calling": "战士", "people": "矮人", "background": "士兵", "style": "防御",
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
    hero = make_hero(name=who["name"], calling=who["calling"], people=who["people"], background=who["background"], style=who.get("style", ""),
                     level=level, edition=edition, hero_id=hero_id, player=player)
    hero.look, hero.story = who["look"], who["story"]
    return hero
