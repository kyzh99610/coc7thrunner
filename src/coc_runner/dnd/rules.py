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


def roll_d20(bonus: int, dice: Dice, *, mode: str = "normal", extra: Sequence[Amount] = ()) -> D20:
    mode = combine(mode)
    faces = tuple(dice.roll(20) for _ in range(1 if mode == "normal" else 2))
    kept = min(faces) if mode == "disadvantage" else max(faces)
    return D20(faces, kept, bonus, mode, tuple(roll_amount(part, dice) for part in extra))


# ---------------------------------------------------------------- what conditions do to rolls
def attack_mode(chosen: str, *, attacker: Sequence[str], target: Sequence[str], ranged: bool, tired: bool = False) -> Mode:
    """Conditions on both sides, together with what the person at the table chose."""
    modes = [chosen]
    if {"目盲", "恐慌", "束缚", "中毒", "倒地"} & set(attacker) or tired:
        modes.append("disadvantage")
    if "隐形" in attacker:
        modes.append("advantage")
    if {"目盲", "束缚", "震慑", "麻痹", "石化", "昏迷"} & set(target):
        modes.append("advantage")
    if "倒地" in target:
        modes.append("disadvantage" if ranged else "advantage")
    if {"隐形", "闪避"} & set(target) and not HELPLESS & set(target):
        modes.append("disadvantage")
    return combine(*modes)


def save_mode(chosen: str, ability: str, conditions: Sequence[str], *, tired: bool = False) -> Mode:
    modes = [chosen]
    if ability == "dex" and "束缚" in conditions or tired:
        modes.append("disadvantage")
    if ability == "dex" and "闪避" in conditions and not HELPLESS & set(conditions):
        modes.append("advantage")
    return combine(*modes)


def check_mode(chosen: str, conditions: Sequence[str], *, tired: bool = False) -> Mode:
    return combine(chosen, "disadvantage" if tired or {"恐慌", "中毒"} & set(conditions) else "normal")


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


PEOPLES = {one.name: one for one in (
    People("人类", 30, ("多面手：多熟练一项技能",)),
    People("精灵", 30, ("黑暗视觉 60 尺", "对魅惑的豁免有优势，不会被魔法弄睡着", "熟练察觉")),
    People("矮人", 25, ("黑暗视觉 60 尺", "对毒素的豁免有优势，毒素伤害减半")),
    People("半身人", 25, ("走运：掷出 1 可以重掷一次", "对恐慌的豁免有优势", "能从比自己大的人身边钻过去")),
    People("半精灵", 30, ("黑暗视觉 60 尺", "对魅惑的豁免有优势", "多熟练两项技能")),
    People("半兽人", 30, ("黑暗视觉 60 尺", "不肯倒下：生命降到 0 时可以改成 1，长休后恢复", "近战重击多掷一颗武器骰")),
    People("侏儒", 25, ("黑暗视觉 60 尺", "对魔法的智力、感知、魅力豁免有优势")),
    People("龙裔", 30, ("龙息：短休后可用一次", "对自己龙族血统的伤害有抗性")),
    People("提夫林", 30, ("黑暗视觉 60 尺", "火焰伤害减半")),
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
    "皮甲": (11, 99, False), "镶钉皮甲": (12, 99, False), "兽皮甲": (12, 2, False), "链甲衫": (13, 2, False),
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


WEAPONS = {one.name: one for one in (
    Weapon("徒手", "1", "钝击"), Weapon("短棒", "1d4", "钝击"), Weapon("匕首", "1d4", "穿刺", finesse=True, reach="5 尺，投掷 20/60 尺"),
    Weapon("硬头锤", "1d6", "钝击"), Weapon("长棍", "1d6", "钝击", both_hands="1d8"),
    Weapon("矛", "1d6", "穿刺", reach="5 尺，投掷 20/60 尺", both_hands="1d8"), Weapon("手斧", "1d6", "挥砍", reach="5 尺，投掷 20/60 尺"),
    Weapon("标枪", "1d6", "穿刺", reach="5 尺，投掷 30/120 尺"), Weapon("飞镖", "1d4", "穿刺", ranged=True, finesse=True, reach="20/60 尺"),
    Weapon("短剑", "1d6", "穿刺", finesse=True), Weapon("弯刀", "1d6", "挥砍", finesse=True), Weapon("细剑", "1d8", "穿刺", finesse=True),
    Weapon("长剑", "1d8", "挥砍", both_hands="1d10"), Weapon("战斧", "1d8", "挥砍", both_hands="1d10"),
    Weapon("战锤", "1d8", "钝击", both_hands="1d10"), Weapon("链枷", "1d8", "钝击"), Weapon("晨星", "1d8", "穿刺"),
    Weapon("巨剑", "2d6", "挥砍", note="双手"), Weapon("巨斧", "1d12", "挥砍", note="双手"), Weapon("巨锤", "2d6", "钝击", note="双手"),
    Weapon("长戟", "1d10", "挥砍", reach="10 尺", note="双手"), Weapon("短弓", "1d6", "穿刺", ranged=True, reach="80/320 尺"),
    Weapon("长弓", "1d8", "穿刺", ranged=True, reach="150/600 尺"), Weapon("轻弩", "1d8", "穿刺", ranged=True, reach="80/320 尺"),
    Weapon("手弩", "1d6", "穿刺", ranged=True, reach="30/120 尺"), Weapon("重弩", "1d10", "穿刺", ranged=True, reach="100/400 尺"),
)}


def armor_class(armor: str, scores: dict[str, int], *, shield: bool) -> int:
    base, limit, _ = ARMOR[armor]
    total = base + min(limit, modifier(scores["dex"])) if limit else base
    total += modifier(scores["con"]) if armor == "无甲（体质）" else modifier(scores["wis"]) if armor == "无甲（感知）" else 0
    return total + (2 if shield else 0)


def average_hp(hit_die: int, level: int, constitution: int) -> int:
    return max(level, hit_die + (level - 1) * (hit_die // 2 + 1) + level * modifier(constitution))
