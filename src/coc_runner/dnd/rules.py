"""The numbers of D&D 5e, and dice. Facts follow the System Reference Documents 5.1 and 5.2.1.

Both are published under CC BY 4.0; ``CREDITS`` has to stay on a page people can open."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import random
import re
from typing import Literal, Protocol


CREDITS = (
    "This work includes material taken from the System Reference Document 5.1 (“SRD 5.1”) by Wizards of the Coast LLC and available at "
    "https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 "
    "International License available at https://creativecommons.org/licenses/by/4.0/legalcode.",
    "This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at "
    "https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at "
    "https://creativecommons.org/licenses/by/4.0/legalcode.",
)


class Refusal(ValueError):
    """Something the rules or the state of the table do not allow. The text is shown to the person."""


class NoTable(LookupError):
    """There is no such table, or nobody sits in that seat."""


ABILITIES = {"str": "力量", "dex": "敏捷", "con": "体质", "int": "智力", "wis": "感知", "cha": "魅力"}
SKILLS: dict[str, tuple[str, str]] = {
    "athletics": ("运动", "str"),
    "acrobatics": ("体操", "dex"), "sleight": ("巧手", "dex"), "stealth": ("隐匿", "dex"),
    "investigation": ("调查", "int"), "arcana": ("奥秘", "int"), "history": ("历史", "int"),
    "nature": ("自然", "int"), "religion": ("宗教", "int"),
    "perception": ("察觉", "wis"), "insight": ("洞悉", "wis"), "animal": ("驯兽", "wis"),
    "medicine": ("医药", "wis"), "survival": ("求生", "wis"),
    "persuasion": ("游说", "cha"), "deception": ("欺瞒", "cha"), "intimidation": ("威吓", "cha"),
    "performance": ("表演", "cha"),
}
DAMAGE_TYPES = ("挥砍", "穿刺", "钝击", "火焰", "冷冻", "闪电", "雷鸣", "强酸", "毒素", "光耀", "黯蚀", "力场", "心灵")
EXHAUSTION = "力竭"
# What the 2014 rules add at each level, on top of the ones before it. In 2024 every level costs 2 on d20 rolls and 5 feet.
TIRED_2014 = ("", "属性检定有劣势", "速度减半", "攻击和豁免也有劣势", "生命上限减半", "一步也走不动")
CONDITIONS = {
    "目盲": "看不见。自己攻击有劣势，别人打自己有优势。",
    "耳聋": "听不见。",
    "魅惑": "不能攻击迷住自己的人，对方和自己打交道有优势。",
    "恐慌": "看得见害怕的东西时，检定和攻击有劣势，也不能主动靠近它。",
    "被擒抱": "不能移动。",
    "束缚": "不能移动。自己攻击有劣势，别人打自己有优势，敏捷豁免有劣势。",
    "倒地": "只能爬，或者花一半速度站起来。自己攻击有劣势，近战打自己有优势，远程打自己有劣势。",
    "中毒": "攻击和属性检定有劣势。",
    "隐形": "别人看不见。自己攻击有优势，别人打自己有劣势。",
    "失能": "不能做动作，也没有反应。",
    "震慑": "什么都做不了。力量和敏捷豁免直接失败，别人打自己有优势。",
    "麻痹": "什么都做不了。力量和敏捷豁免直接失败，别人打自己有优势，贴身命中就是重击。",
    "石化": "变成了石头，什么都做不了，受到的伤害减半。",
    "昏迷": "倒在地上，什么都不知道。别人打自己有优势，贴身命中就是重击。",
    "闪避": "看得见的人打自己有劣势，敏捷豁免有优势。到自己下一轮开始为止。",
}
# Help and hindrance from spells, abilities and friends. They sit in the same list as the conditions and wear off the same way.
BOONS = {
    "飞行": "会飞，一轮能飞 60 尺，地面难不难走都一样。",
    "祝福": "攻击和豁免都多加一颗 1d4。",
    "灾祸": "攻击和豁免都要减去一颗 1d4。",
    "诗人激励": "一次检定、攻击或者豁免可以多加这颗骰子，用掉就没了。",
    "神导": "一次属性检定可以多加 1d4。",
    "抗力": "一次豁免可以多加 1d4。",
    "得到帮助": "下一次攻击或者检定有优势。",
    "躲藏": "没有人看见。下一次攻击有优势，打完就露出来了。",
    "狂暴": "力量检定和豁免有优势，力量近战更疼，挥砍、穿刺、钝击伤害减半。不能施法，也不能专注。",
    "鲁莽攻击": "到自己下一轮开始为止，力量近战攻击有优势，别人打自己也有优势。",
    "先天术法": "术士法术的命中有优势，豁免 DC 加 1。",
    "神圣武器": "武器命中加上魅力。",
    "虔诚护盾": "护甲等级加 2。",
    "法师护甲": "没穿甲的时候，护甲等级是 13+敏捷。",
    "护盾术": "护甲等级加 5，到自己下一轮开始为止。",
    "加速": "护甲等级加 2，速度加倍，敏捷豁免有优势，每轮多一个动作。结束后歇一轮。",
    "减速": "护甲等级和敏捷豁免减 2，速度减半，没有反应，一轮只能做一个动作或者附赠动作。",
    "树肤": "护甲等级至少是 16。",
    "援助": "生命上限变高了。",
    "英雄气概": "不会恐慌，每一轮开始都有临时生命。",
    "神恩": "武器每次打中多 1d4 光耀伤害。",
    "灼热斩击": "下一次武器打中多火焰伤害。",
    "猎人印记": "被人盯上了。标记的人用武器打中它，多 1d6 伤害。",
    "妖术": "被人下了咒。下咒的人打中它，多 1d6 黯蚀伤害，它有一项属性的检定有劣势。",
    "妖火": "身上发着光。打它有优势，也藏不起来。",
    "引导箭": "身上闪着光。下一次打它的攻击有优势。",
    "被嘲弄": "下一次攻击有劣势。",
    "露出破绽": "打中它的人，下一次打它有优势。",
    "朦胧": "身影模糊，打它有劣势。",
    "石肤": "普通武器的挥砍、穿刺、钝击伤害减半。",
    "防护善恶": "怪异、邪魔、元素、精类、天界、不死打它有劣势。",
    "庇护": "想打它的人先过感知豁免。自己动手就没了。",
    "防死结界": "下一次生命要降到 0 的时候，剩 1 点。",
    "被驱散": "怕得只想逃开，没有反应。受到伤害就醒过来。",
    "半掩体": "躲在矮墙、桌子或者别人身后。护甲等级和敏捷豁免加 2。",
    "大半掩体": "只露出一点点。护甲等级和敏捷豁免加 5。",
}
STATES = {**CONDITIONS, **BOONS}
UNTIL_NEXT_TURN = frozenset({"闪避", "护盾术", "鲁莽攻击"})  # gone when the creature's own next turn begins
ONCE = frozenset({"得到帮助", "躲藏", "被嘲弄"})  # gone after the attack they helped or hindered
HELPLESS = frozenset({"失能", "震慑", "麻痹", "石化", "昏迷"})
AUTO_FAIL = frozenset({"震慑", "麻痹", "石化", "昏迷"})

Mode = Literal["normal", "advantage", "disadvantage"]
MODES: dict[str, str] = {"normal": "正常", "advantage": "优势", "disadvantage": "劣势"}

XP_FOR_LEVEL = (0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000, 85000, 100000, 120000, 140000,
                165000, 195000, 225000, 265000, 305000, 355000)
_FULL_SLOTS = (
    (2,), (3,), (4, 2), (4, 3), (4, 3, 2), (4, 3, 3), (4, 3, 3, 1), (4, 3, 3, 2), (4, 3, 3, 3, 1), (4, 3, 3, 3, 2),
    (4, 3, 3, 3, 2, 1), (4, 3, 3, 3, 2, 1), (4, 3, 3, 3, 2, 1, 1), (4, 3, 3, 3, 2, 1, 1), (4, 3, 3, 3, 2, 1, 1, 1),
    (4, 3, 3, 3, 2, 1, 1, 1), (4, 3, 3, 3, 2, 1, 1, 1, 1), (4, 3, 3, 3, 3, 1, 1, 1, 1), (4, 3, 3, 3, 3, 2, 1, 1, 1),
    (4, 3, 3, 3, 3, 2, 2, 1, 1),
)
CASTING = {"none": "不会施法", "full": "全职施法者", "half": "半职施法者", "third": "三分之一施法者", "pact": "契约魔法（短休恢复）"}


def modifier(score: int) -> int:
    return (score - 10) // 2


def proficiency(level: int) -> int:
    return 2 + (level - 1) // 4


def signed(value: int) -> str:
    return f"+{value}" if value >= 0 else f"−{-value}"


def spell_slots(casting: str, level: int, *, edition: str = "2014") -> dict[int, int]:
    """Slots per spell level for one class, when fully rested."""
    if casting == "pact":
        count = 1 if level == 1 else 2 if level < 11 else 3 if level < 17 else 4
        return {min(5, (level + 1) // 2): count}
    if casting == "half" and level == 1 and edition == "2014" or casting == "third" and level < 3:
        return {}
    step = {"full": 1, "half": 2, "third": 3}.get(casting)
    if step is None:
        return {}
    return {place + 1: count for place, count in enumerate(_FULL_SLOTS[-(-level // step) - 1])}


def level_for_xp(xp: int) -> int:
    return sum(xp >= need for need in XP_FOR_LEVEL)


# What one hero can take on in one fight, in experience: an easy one, a fair one, a hard one. From the SRD 5.2.1; it fits both editions.
_FIGHT_BUDGET = (
    (50, 75, 100), (100, 150, 200), (150, 225, 400), (250, 375, 500), (500, 750, 1100), (600, 1000, 1400), (750, 1300, 1700), (1000, 1700, 2100),
    (1300, 2000, 2600), (1600, 2300, 3100), (1900, 2900, 4100), (2200, 3700, 4700), (2600, 4200, 5400), (2900, 4900, 6200), (3300, 5400, 7800),
    (3800, 6100, 9800), (4500, 7200, 11700), (5000, 8700, 14200), (5500, 10700, 17200), (6400, 13200, 22000),
)


def how_hard(xp: int, levels: Sequence[int]) -> str:
    """How a fight worth this much experience will feel to heroes of these levels."""
    easy, fair, hard = (sum(_FIGHT_BUDGET[level - 1][step] for level in levels) for step in range(3))
    if not xp or not levels:
        return ""
    if xp <= easy // 2:
        return "随手就能打发"
    return "轻松" if xp <= easy else "正好" if xp <= fair else "吃力" if xp <= hard else "很危险" if xp <= hard * 2 else "几乎打不过"


# Experience by challenge rating, from 0 up. Some abilities only work on foes below a rating.
RATING_XP = {"0": 10, "1/8": 25, "1/4": 50, "1/2": 100, "1": 200, "2": 450, "3": 700, "4": 1100, "5": 1800, "6": 2300, "7": 2900, "8": 3900, "9": 5000,
             "10": 5900, "11": 7200, "12": 8400, "13": 10000, "14": 11500, "15": 13000, "16": 15000, "17": 18000, "18": 20000, "19": 22000, "20": 25000}


def rating(xp: int) -> str:
    return next((name for name, worth in RATING_XP.items() if xp <= worth), "20+")


# ---------------------------------------------------------------- dice
class Dice(Protocol):
    def roll(self, sides: int) -> int: ...


class FairDice:
    def __init__(self) -> None:
        self._random = random.SystemRandom()

    def roll(self, sides: int) -> int:
        return self._random.randint(1, sides)


@dataclass(frozen=True, slots=True)
class Amount:
    """A dice expression such as ``2d6+1d4+3``."""

    dice: tuple[tuple[int, int], ...]  # (signed count, sides)
    flat: int = 0

    def __str__(self) -> str:
        text = "".join(f"{'+' if count > 0 else '-'}{abs(count)}d{sides}" for count, sides in self.dice)
        text += f"{self.flat:+d}" if self.flat or not self.dice else ""
        return text.removeprefix("+")

    def plus(self, other: "Amount") -> "Amount":
        return Amount((*self.dice, *other.dice), self.flat + other.flat)

    def times(self, factor: int) -> "Amount":
        """More dice, the same flat bonus: critical hits and cantrips that grow."""
        return Amount(tuple((count * factor, sides) for count, sides in self.dice), self.flat)


_TERM = re.compile(r"([+-]?)(?:(\d{0,2})d(\d{1,3})|(\d{1,4}))")
MAX_DICE = 60


def read_amount(text: str, *, what: str = "骰子") -> Amount:
    """Read ``1d8+3``. Full-width signs, spaces and ``D`` are fine."""
    clean = re.sub(r"\s+", "", str(text)).translate(str.maketrans("＋－−–Ｄ", "+---d")).lower()
    dice: list[tuple[int, int]] = []
    flat, place = 0, 0
    while place < len(clean):
        term = _TERM.match(clean, place)
        if term is None or (place and not term.group(1)):
            raise Refusal(f"“{what}”看不懂。写成 1d8+3 这样。")
        sign = -1 if term.group(1) == "-" else 1
        if term.group(3):
            count, sides = int(term.group(2) or 1), int(term.group(3))
            if not count or sides not in {2, 3, 4, 6, 8, 10, 12, 20, 100}:
                raise Refusal(f"“{what}”里没有 {count}d{sides} 这种骰子。")
            dice.append((sign * count, sides))
        else:
            flat += sign * int(term.group(4))
        place = term.end()
    if not clean:
        raise Refusal(f"“{what}”还没写。写成 1d8+3 这样。")
    if sum(abs(count) for count, _ in dice) > MAX_DICE:
        raise Refusal(f"“{what}”一次最多掷 {MAX_DICE} 颗骰子。")
    return Amount(tuple(dice), flat)


@dataclass(frozen=True, slots=True)
class Rolled:
    amount: str
    faces: tuple[int, ...]
    total: int

    @property
    def text(self) -> str:
        return f"{self.amount} = {self.total}" + (f"（{'、'.join(map(str, self.faces))}）" if len(self.faces) > 1 else "")


def roll_amount(amount: Amount, dice: Dice) -> Rolled:
    faces: list[int] = []
    total = amount.flat
    for count, sides in amount.dice:
        for _ in range(abs(count)):
            face = dice.roll(sides)
            faces.append(face)
            total += face if count > 0 else -face
    return Rolled(str(amount), tuple(faces), total)


def combine(*modes: str) -> Mode:
    """Any number of advantages and any number of disadvantages cancel out."""
    up, down = "advantage" in modes, "disadvantage" in modes
    return "normal" if up == down else "advantage" if up else "disadvantage"


@dataclass(frozen=True, slots=True)
class D20:
    faces: tuple[int, ...]
    kept: int
    bonus: int
    mode: Mode = "normal"
    extra: tuple[Rolled, ...] = field(default=())

    @property
    def total(self) -> int:
        return self.kept + self.bonus + sum(part.total for part in self.extra)

    @property
    def text(self) -> str:
        """``优势 d20（7、15）15+5 = 20``"""
        head = "" if self.mode == "normal" else f"{MODES[self.mode]} "
        faces = "" if len(self.faces) == 1 else f"（{'、'.join(map(str, self.faces))}）"
        parts = "".join(f"{part.total:+d}" for part in self.extra)
        return f"{head}d20{faces} {self.kept}{self.bonus:+d}{parts} = {self.total}"


def roll_d20(bonus: int, dice: Dice, *, mode: str = "normal", extra: Sequence[Amount] = (), lucky: bool = False, floor: int = 1) -> D20:
    """``lucky``: a one is thrown again, once. ``floor``: anything lower counts as this."""
    mode = combine(mode)
    faces = [dice.roll(20) for _ in range(1 if mode == "normal" else 2)]
    if lucky and 1 in faces:
        faces[faces.index(1)] = dice.roll(20)
    kept = max(floor, min(faces) if mode == "disadvantage" else max(faces))
    return D20(tuple(faces), kept, bonus, mode, tuple(roll_amount(part, dice) for part in extra))


# ---------------------------------------------------------------- what conditions do to rolls
def attack_mode(chosen: str, *, attacker: Sequence[str], target: Sequence[str], ranged: bool, tired: bool = False, strong: bool = False) -> Mode:
    """Conditions on both sides, together with what the person at the table chose. ``strong``: a melee blow that uses strength."""
    modes = [chosen]
    if {"目盲", "恐慌", "束缚", "中毒", "倒地", "被嘲弄", "被驱散"} & set(attacker) or tired:
        modes.append("disadvantage")
    if {"隐形", "躲藏", "得到帮助"} & set(attacker) or strong and "鲁莽攻击" in attacker:
        modes.append("advantage")
    if {"目盲", "束缚", "震慑", "麻痹", "石化", "昏迷", "鲁莽攻击", "妖火", "引导箭"} & set(target):
        modes.append("advantage")
    if "朦胧" in target and not HELPLESS & set(target):
        modes.append("disadvantage")
    if "倒地" in target:
        modes.append("disadvantage" if ranged else "advantage")
    if "隐形" in target and "妖火" not in target or "闪避" in target and not HELPLESS & set(target):
        modes.append("disadvantage")
    return combine(*modes)


def save_mode(chosen: str, ability: str, conditions: Sequence[str], *, tired: bool = False) -> Mode:
    modes = [chosen]
    if ability == "dex" and "束缚" in conditions or tired:
        modes.append("disadvantage")
    if ability == "dex" and ("闪避" in conditions and not HELPLESS & set(conditions) or "加速" in conditions) or ability == "str" and "狂暴" in conditions:
        modes.append("advantage")
    return combine(*modes)


def check_mode(chosen: str, conditions: Sequence[str], *, tired: bool = False, ability: str = "") -> Mode:
    helped = "得到帮助" in conditions or ability == "str" and "狂暴" in conditions
    return combine(chosen, "disadvantage" if tired or {"恐慌", "中毒", "被驱散"} & set(conditions) else "normal", "advantage" if helped else "normal")


def fails_outright(ability: str, conditions: Sequence[str]) -> bool:
    return ability in {"str", "dex"} and bool(AUTO_FAIL & set(conditions))


# ---------------------------------------------------------------- classes, peoples, backgrounds
@dataclass(frozen=True, slots=True)
class Calling:
    name: str
    hit_die: int
    saves: tuple[str, str]
    first: tuple[str, ...]  # abilities, most useful first
    skills: tuple[str, ...]  # in the order a newcomer would want them
    picks: int
    armor: str
    weapons: tuple[str, ...]
    shield: bool = False
    casting: str = "none"
    spell_ability: str = ""
    about: str = ""


CALLINGS = {one.name: one for one in (
    Calling("野蛮人", 12, ("str", "con"), ("str", "con", "dex", "wis", "cha", "int"),
            ("athletics", "perception", "survival", "intimidation", "nature", "animal"), 2, "无甲（体质）", ("巨斧", "手斧"),
            about="冲在最前面，发起怒来又疼又难打倒。"),
    Calling("吟游诗人", 8, ("dex", "cha"), ("cha", "dex", "con", "wis", "int", "str"),
            ("persuasion", "performance", "deception", "perception", "insight", "acrobatics",
             *(key for key in SKILLS if key not in {"persuasion", "performance", "deception", "perception", "insight", "acrobatics"})), 3, "皮甲", ("细剑", "匕首"),
            casting="full", spell_ability="cha", about="会说话，会法术，还能给同伴鼓劲。"),
    Calling("牧师", 8, ("wis", "cha"), ("wis", "con", "str", "cha", "dex", "int"),
            ("insight", "medicine", "religion", "persuasion", "history"), 2, "鳞甲", ("硬头锤", "轻弩"), shield=True,
            casting="full", spell_ability="wis", about="治伤、祝福，穿着甲也能打。"),
    Calling("德鲁伊", 8, ("int", "wis"), ("wis", "con", "dex", "int", "cha", "str"),
            ("nature", "perception", "survival", "animal", "medicine", "insight", "arcana", "religion"), 2, "皮甲", ("弯刀", "长棍"),
            shield=True, casting="full", spell_ability="wis", about="借用自然的力量，后来还能变成动物。"),
    Calling("战士", 10, ("str", "con"), ("str", "con", "dex", "wis", "cha", "int"),
            ("athletics", "perception", "intimidation", "survival", "insight", "history", "acrobatics", "animal"), 2, "链甲",
            ("长剑", "轻弩"), shield=True, about="什么武器都会用，站得住也打得准。第一次玩推荐。"),
    Calling("武僧", 8, ("str", "dex"), ("dex", "wis", "con", "str", "int", "cha"),
            ("acrobatics", "stealth", "insight", "athletics", "history", "religion"), 2, "无甲（感知）", ("短剑", "徒手", "飞镖"),
            about="不穿甲，靠身法和拳脚。"),
    Calling("圣武士", 10, ("wis", "cha"), ("str", "cha", "con", "wis", "dex", "int"),
            ("persuasion", "athletics", "insight", "intimidation", "medicine", "religion"), 2, "链甲", ("长剑", "标枪"), shield=True,
            casting="half", spell_ability="cha", about="守着誓言的骑士，能打也能治伤。"),
    Calling("游侠", 10, ("str", "dex"), ("dex", "wis", "con", "str", "int", "cha"),
            ("perception", "survival", "stealth", "nature", "animal", "investigation", "insight", "athletics"), 3, "鳞甲", ("长弓", "短剑"),
            casting="half", spell_ability="wis", about="追踪、射箭，在野外最自在。"),
    Calling("游荡者", 8, ("dex", "int"), ("dex", "con", "int", "wis", "cha", "str"),
            ("stealth", "perception", "sleight", "investigation", "acrobatics", "deception", "insight", "persuasion", "athletics",
             "intimidation", "performance"), 4, "皮甲", ("细剑", "短弓", "匕首"), about="潜行、开锁，抓住破绽一下打狠的。"),
    Calling("术士", 6, ("con", "cha"), ("cha", "con", "dex", "wis", "int", "str"),
            ("arcana", "persuasion", "deception", "insight", "intimidation", "religion"), 2, "无甲", ("匕首", "轻弩"),
            casting="full", spell_ability="cha", about="魔法在血里，招数不多但很猛。"),
    Calling("邪术师", 8, ("wis", "cha"), ("cha", "con", "dex", "wis", "int", "str"),
            ("deception", "arcana", "investigation", "intimidation", "history", "nature", "religion"), 2, "皮甲", ("匕首", "轻弩"),
            casting="pact", spell_ability="cha", about="和某个存在做了交易，短休就能恢复法术。"),
    Calling("法师", 6, ("int", "wis"), ("int", "con", "dex", "wis", "cha", "str"),
            ("arcana", "investigation", "history", "insight", "medicine", "religion"), 2, "无甲", ("长棍", "匕首"),
            casting="full", spell_ability="int", about="会的法术最多，自己也最脆。"),
)}


@dataclass(frozen=True, slots=True)
class People:
    name: str
    speed: int
    traits: tuple[str, ...]
    newer: tuple[str, ...] = ()  # by the 2024 rules
    edition: str = ""  # only in this one

    def gifts(self, edition: str) -> tuple[str, ...]:
        return self.newer if self.newer and edition == "2024" else self.traits


PEOPLES = {one.name: one for one in (
    People("人类", 30, ("多面手：多熟练一项技能",), ("多熟练一项技能", "长休后得到激励", "多一个起源专长：自己写在能力里")),
    People("精灵", 30, ("黑暗视觉 60 尺", "对魅惑的豁免有优势，不会被魔法弄睡着", "熟练察觉")),
    People("矮人", 25, ("黑暗视觉 60 尺", "对毒素的豁免有优势，毒素伤害减半"),
           ("黑暗视觉 120 尺", "对毒素的豁免有优势，毒素伤害减半", "每级多 1 点生命", "附赠动作能感觉到石头里的震动，60 尺，10 分钟")),
    People("半身人", 25, ("走运：掷出 1 可以重掷一次", "对恐慌的豁免有优势", "能从比自己大的人身边钻过去")),
    People("半精灵", 30, ("黑暗视觉 60 尺", "对魅惑的豁免有优势", "多熟练两项技能")),
    People("半兽人", 30, ("黑暗视觉 60 尺", "不肯倒下：生命降到 0 时剩 1 点，长休后恢复", "近战重击多掷一颗武器骰", "熟练威吓")),
    People("侏儒", 25, ("黑暗视觉 60 尺", "对魔法的智力、感知、魅力豁免有优势"), ("黑暗视觉 60 尺", "智力、感知、魅力豁免有优势")),
    People("龙裔", 30, ("吐息：短休后可用一次", "对自己龙族血统的伤害有抗性"), ("吐息：算一下攻击，长休后恢复", "对自己龙族血统的伤害有抗性", "黑暗视觉 60 尺", "5 级起每天能飞 10 分钟")),
    People("提夫林", 30, ("黑暗视觉 60 尺", "火焰伤害减半")),
    People("兽人", 30, (), ("黑暗视觉 120 尺", "不肯倒下：生命降到 0 时剩 1 点，长休后恢复", "附赠动作冲刺，还能得到熟练加值那么多的临时生命"), "2024"),
    People("歌利亚", 35, (), ("个子大，挣脱擒抱有优势，能背的东西加倍", "巨人血统：挑一种，例如反应减少 1d12+体质 的伤害", "5 级起每天能变大 10 分钟"), "2024"),
)}
BACKGROUNDS: dict[str, tuple[str, str]] = {
    "侍僧": ("insight", "religion"), "罪犯": ("deception", "stealth"), "平民英雄": ("animal", "survival"),
    "贵族": ("history", "persuasion"), "贤者": ("arcana", "history"), "士兵": ("athletics", "intimidation"),
    "流浪儿": ("sleight", "stealth"), "艺人": ("acrobatics", "performance"), "工匠": ("insight", "persuasion"),
    "隐士": ("medicine", "religion"), "化外之民": ("athletics", "survival"), "水手": ("athletics", "perception"),
}

# name: (base, how much dexterity counts, stealth is harder)
ARMOR: dict[str, tuple[int, int, bool]] = {
    "无甲": (10, 99, False), "无甲（体质）": (10, 99, False), "无甲（感知）": (10, 99, False), "法师护甲": (13, 99, False),
    "龙鳞（天生）": (13, 99, False), "布甲": (11, 99, True), "皮甲": (11, 99, False), "镶钉皮甲": (12, 99, False), "兽皮甲": (12, 2, False), "链甲衫": (13, 2, False),
    "鳞甲": (14, 2, True), "胸甲": (14, 2, False), "半身板甲": (15, 2, True), "环甲": (14, 0, True), "链甲": (16, 0, True),
    "板条甲": (17, 0, True), "板甲": (18, 0, True),
}


@dataclass(frozen=True, slots=True)
class Weapon:
    name: str
    damage: str
    kind: str
    ranged: bool = False
    finesse: bool = False
    reach: str = "5 尺"
    note: str = ""
    both_hands: str = ""
    light: bool = False
    ammo: str = ""

    @property
    def heavy_grip(self) -> bool:
        """Always held in two hands."""
        return self.note.startswith("双手")


WEAPONS = {one.name: one for one in (
    Weapon("徒手", "1", "钝击"), Weapon("短棒", "1d4", "钝击", light=True), Weapon("匕首", "1d4", "穿刺", finesse=True, reach="5 尺，投掷 20/60 尺", light=True),
    Weapon("巨棒", "1d8", "钝击", note="双手"), Weapon("硬头锤", "1d6", "钝击"), Weapon("长棍", "1d6", "钝击", both_hands="1d8"),
    Weapon("矛", "1d6", "穿刺", reach="5 尺，投掷 20/60 尺", both_hands="1d8"), Weapon("手斧", "1d6", "挥砍", reach="5 尺，投掷 20/60 尺", light=True),
    Weapon("轻锤", "1d4", "钝击", reach="5 尺，投掷 20/60 尺", light=True), Weapon("镰刀", "1d4", "挥砍", light=True),
    Weapon("标枪", "1d6", "穿刺", reach="5 尺，投掷 30/120 尺"), Weapon("飞镖", "1d4", "穿刺", ranged=True, finesse=True, reach="20/60 尺"),
    Weapon("投石索", "1d4", "钝击", ranged=True, reach="30/120 尺", ammo="弹丸"),
    Weapon("短剑", "1d6", "穿刺", finesse=True, light=True), Weapon("弯刀", "1d6", "挥砍", finesse=True, light=True),
    Weapon("细剑", "1d8", "穿刺", finesse=True), Weapon("长剑", "1d8", "挥砍", both_hands="1d10"), Weapon("战斧", "1d8", "挥砍", both_hands="1d10"),
    Weapon("战锤", "1d8", "钝击", both_hands="1d10"), Weapon("链枷", "1d8", "钝击"), Weapon("晨星", "1d8", "穿刺"), Weapon("战镐", "1d8", "穿刺"),
    Weapon("三叉戟", "1d6", "穿刺", reach="5 尺，投掷 20/60 尺", both_hands="1d8"), Weapon("鞭子", "1d4", "挥砍", finesse=True, reach="10 尺"),
    Weapon("骑枪", "1d12", "穿刺", reach="10 尺", note="贴身 5 尺内攻击有劣势"),
    Weapon("巨剑", "2d6", "挥砍", note="双手"), Weapon("巨斧", "1d12", "挥砍", note="双手"), Weapon("巨锤", "2d6", "钝击", note="双手"),
    Weapon("长戟", "1d10", "挥砍", reach="10 尺", note="双手"), Weapon("长柄刀", "1d10", "挥砍", reach="10 尺", note="双手"),
    Weapon("长矛", "1d10", "穿刺", reach="10 尺", note="双手"),
    Weapon("短弓", "1d6", "穿刺", ranged=True, reach="80/320 尺", ammo="箭"), Weapon("长弓", "1d8", "穿刺", ranged=True, reach="150/600 尺", ammo="箭"),
    Weapon("轻弩", "1d8", "穿刺", ranged=True, reach="80/320 尺", ammo="弩矢"), Weapon("手弩", "1d6", "穿刺", ranged=True, reach="30/120 尺", light=True, ammo="弩矢"),
    Weapon("重弩", "1d10", "穿刺", ranged=True, reach="100/400 尺", ammo="弩矢"), Weapon("吹箭筒", "1", "穿刺", ranged=True, reach="25/100 尺", ammo="吹针"),
)}
STYLES = {
    "防御": "穿着甲的时候，护甲等级加 1。",
    "箭术": "远程武器命中加 2。",
    "对决": "一只手拿近战武器、另一只手没有武器的时候，伤害加 2。",
    "巨武器": "双手拿着打，伤害骰掷出 1 或 2 就重掷一次。",
    "双武器": "副手那一下的伤害也加属性。",
    "保护": "拿着盾，身边 5 尺内的同伴被打时，用反应让那一下有劣势。告诉主持人就好。",
}
# What a weapon does in trained hands, by the 2024 rules.
MASTERY = {
    "擦伤": ("巨剑", "长柄刀"), "削弱": ("长剑", "链枷", "硬头锤", "晨星", "矛", "战镐"), "恼扰": ("手斧", "飞镖", "短弓", "细剑", "短剑", "手弩", "吹箭筒"),
    "绊倒": ("战斧", "长棍", "巨锤", "三叉戟", "骑枪"), "拖慢": ("短棒", "标枪", "轻弩", "长弓", "投石索", "鞭子"), "推开": ("巨棒", "长矛", "战锤", "重弩"),
    "横扫": ("巨斧", "长戟"), "轻快": ("匕首", "轻锤", "镰刀", "弯刀"),
}
MASTERY_OF = {weapon: name for name, weapons in MASTERY.items() for weapon in weapons}
MASTERY_NOTES = {
    "擦伤": "没打中也造成等于属性调整值的伤害", "削弱": "打中后，对方下一次攻击有劣势", "恼扰": "打中后，你下一次打它有优势", "绊倒": "打中后，对方体质豁免，没过就倒地",
    "拖慢": "打中后，对方这一轮速度少 10 尺", "推开": "打中后，可以把对方推开 10 尺", "横扫": "打中后，可以再打旁边一个，伤害不加属性", "轻快": "副手那一下算在攻击动作里，不用附赠动作",
}
MASTERS = frozenset({"野蛮人", "战士", "圣武士", "游侠", "游荡者"})


def armor_class(armor: str, scores: dict[str, int], *, shield: bool) -> int:
    base, limit, _ = ARMOR[armor]
    total = base + min(limit, modifier(scores["dex"])) if limit else base
    total += modifier(scores["con"]) if armor == "无甲（体质）" else modifier(scores["wis"]) if armor == "无甲（感知）" else 0
    return total + (2 if shield else 0)


def average_hp(hit_die: int, level: int, constitution: int) -> int:
    return max(level, hit_die + (level - 1) * (hit_die // 2 + 1) + level * modifier(constitution))
