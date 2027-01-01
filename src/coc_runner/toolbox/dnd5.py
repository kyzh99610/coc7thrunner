"""Dungeons & Dragons, fifth edition: sums and facts, all from what the program itself plays by (SRD 5.1 and 5.2.1)."""
from __future__ import annotations

from collections.abc import Collection
from difflib import get_close_matches
from typing import Annotated, Literal

from pydantic import Field

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.models import FoeAttack, FoeKind
from coc_runner.dnd.rules import (
    ABILITIES, CALLINGS, CASTING, MODES, SKILLS, STATES, TIRED_2014, D20, FairDice, attack_mode, average_hp, how_hard, modifier, proficiency,
    rating, read_amount, roll_amount, roll_d20, signed, spell_slots,
)
from coc_runner.dnd.spells import SPELLS, SPELLS_ALSO_CALLED, spell_facts
from coc_runner.toolbox.tool import NOT_HERE, ONLY_IF_SAID, Given, Tool

DICE = FairDice()
Level = Annotated[int, Field(ge=1, le=20)]
Edition = Literal["2014", "2024"]
_DYING = ("生命到 0，昏迷。自己的回合开始时掷 d20，10 以上算成功：三次成功稳住，三次失败死亡。掷出 20 回 1 点生命醒过来，掷出 1 算两次失败。"
          "这时再挨打算一次失败，重击算两次。得到一点治疗就醒。")
# Not states the table keeps on a creature, but people ask for them in the same breath.
TROUBLES = {**STATES,
    "力竭": "一级一级加，" + "；".join(f"{level} 级{cost}" for level, cost in enumerate(TIRED_2014) if level) + "；6 级死亡，前面几级的坏处都还在。长休减一级。"
            "2024 版改成每级让掷 d20 减 2、速度少 5 尺，6 级死亡。",
    "专注": "一次只能维持一个专注的法术。受伤时掷体质豁免，DC 是 10 和伤害一半里大的那个，失败法术就断；昏迷、失能也会断。",
    "濒死": _DYING, "死亡豁免": _DYING}


def _named(name: str, known: Collection[str], what: str) -> str:
    """The entry somebody means, even if the name is a little off."""
    wanted = name.strip().strip("“”「」《》")
    for whole in (wanted, f"{wanted}术"):  # “火球” is how people say it.
        if whole in known:
            return whole
    inside = [one for one in known if wanted and (wanted in one or one in wanted)]
    near = inside or get_close_matches(wanted, known, n=3, cutoff=.5)
    close = inside or get_close_matches(wanted, known, n=2, cutoff=.7)  # “治疗真言” is “治愈真言”; “力竭” is not “抗力”.
    if len(close) == 1:
        return close[0]
    raise LookupError(f"{NOT_HERE}叫“{wanted}”的{what}。" + (f"相近的有：{chr(0x3001).join(near[:6])}。" if near else "") + "别编数字。")


class Check(Given):
    score: int | None = Field(None, ge=1, le=30, description="属性值，例如 16。已经知道总加值就填 bonus")
    level: Level = Field(1, description="人物等级")
    proficient: bool = Field(False, description="这项熟练吗")
    expert: bool = Field(False, description="专精（熟练加倍）吗")
    bonus: int | None = Field(None, ge=-20, le=40, description="总加值，知道就填这个，不用再填属性值")
    dc: int | None = Field(None, ge=1, le=40, description="难度（DC）")
    roll: int | None = Field(None, ge=1, le=20, description="d20 已经掷出的点数。没掷过就不填，由工具来掷")
    mode: Literal["正常", "优势", "劣势"] = Field("正常", description="没提就是正常，优势和劣势同时有也是正常", json_schema_extra=ONLY_IF_SAID)


def check(given: Check) -> str:
    if given.bonus is None and given.score is None:
        raise ValueError("要填 score（属性值）或者 bonus（总加值）。")
    said, bonus = "", given.bonus
    if bonus is None:
        base, skilled = modifier(given.score or 10), proficiency(given.level) * (2 if given.expert else 1 if given.proficient else 0)
        bonus = base + skilled
        said = f"属性 {given.score} 调整值 {signed(base)}" + (f"，{given.level} 级{'专精' if given.expert else '熟练'} {signed(skilled)}" if skilled else "") + f"，总加值 {signed(bonus)}。"
    mode = next(key for key, name in MODES.items() if name == given.mode)
    rolled = D20((given.roll,), given.roll, bonus) if given.roll else roll_d20(bonus, DICE, mode=mode)
    said += f"{'工具掷出：' if not given.roll else ''}{rolled.text}。"
    if given.dc is not None:
        said += f"DC {given.dc}，" + ("成功。" if rolled.total >= given.dc else f"失败，差 {given.dc - rolled.total} 点。")
    return said + "属性检定和豁免里，20 不是必成，1 也不是必败；只有攻击是。" if given.dc is not None and rolled.kept in (1, 20) else said


class Attack(Given):
    bonus: int | None = Field(None, ge=-10, le=30, description="命中加值，例如 +5 写 5。只问优势还是劣势才不填")
    ac: int | None = Field(None, ge=1, le=40, description="目标的护甲等级。只问优势还是劣势才不填")
    roll: int | None = Field(None, ge=1, le=20, description="d20 已经掷出的点数。没掷过就不填")
    damage: str = Field("", max_length=40, description="伤害骰，例如 1d8+3。填了就把伤害也掷出来")
    ranged: bool = Field(False, description="是不是远程攻击")
    attacker: list[str] = Field(default_factory=list, max_length=6, description="出手的人身上的状态，例如 [\"中毒\"]")
    target: list[str] = Field(default_factory=list, max_length=6, description="目标身上的状态，例如 [\"倒地\"]")
    mode: Literal["正常", "优势", "劣势"] = Field("正常", description="问题里说了的优势或劣势，状态带来的不算；没提就是正常", json_schema_extra=ONLY_IF_SAID)


def attack(given: Attack) -> str:
    states = [[_named(one, STATES, "状态") for one in side if one.strip()] for side in (given.attacker, given.target)]
    chosen = next(key for key, name in MODES.items() if name == given.mode)
    mode = attack_mode(chosen, attacker=states[0], target=states[1], ranged=given.ranged)
    said = f"这次攻击{'有' if mode != 'normal' else ''}{MODES[mode]}。" if any(states) or mode != "normal" or given.ac is None else ""
    if given.bonus is None or given.ac is None:
        if given.roll or given.bonus is not None or given.ac is not None:
            raise ValueError("要判中没中，bonus（命中加值）和 ac（护甲等级）都要填。")
        return said + "".join(f"{one}：{STATES[one]}" for one in dict.fromkeys([*states[0], *states[1]]))
    rolled = D20((given.roll,), given.roll, given.bonus) if given.roll else roll_d20(given.bonus, DICE, mode=mode)
    close = not given.ranged and {"麻痹", "昏迷"} & set(states[1])
    lands = rolled.kept == 20 or rolled.kept != 1 and rolled.total >= given.ac
    critical = lands and (rolled.kept == 20 or bool(close))
    said += f"{'工具掷出：' if not given.roll else ''}{rolled.text}，对护甲等级 {given.ac}，"
    said += "重击，伤害骰加倍（加值不加倍）。" if critical else "命中。" if lands else "掷出 1，必定不中。" if rolled.kept == 1 else "没打中。"
    if lands and given.damage:
        amount = read_amount(given.damage, what="伤害")
        said += f"伤害 {roll_amount(amount.times(2) if critical else amount, DICE).text}。"
    return said


class SpellAsked(Given):
    name: str = Field(max_length=40, description="法术的中文名，例如 火球术")
    slot: int = Field(0, ge=0, le=9, description="用几环法术位来放，不填就是法术本来的环位")
    level: Level = Field(1, description="施法者等级，看戏法伤害时要")
    edition: Edition = Field("2014", description="哪一版规则；没提就是 2014")


_HOW = {"attack": "掷法术命中", "save": "目标掷豁免", "heal": "恢复生命", "hit": "必定命中", "sleep": "按生命总数放倒", "effect": "没有伤害，看效果"}


def spell(given: SpellAsked) -> str:
    one = spell_facts(_named(SPELLS_ALSO_CALLED.get(given.name, given.name), SPELLS, "法术"), given.edition)
    slot = max(one.level, given.slot)
    parts = [f"{one.name}：{f'{one.level} 环' if one.level else '戏法'}，{one.cast}", f"距离 {one.reach}" if one.reach else "", "要专注" if one.concentration else "不用专注",
             "可以当仪式" if one.ritual else "", f"{ABILITIES[one.save]}豁免" if one.save else _HOW.get(one.how, "")]
    said = "，".join(filter(None, parts)) + "。"
    grown = 1 + (given.level >= 5) + (given.level >= 11) + (given.level >= 17)
    if one.dice:
        amount = read_amount(one.dice)
        if one.grows == "dice":
            amount = amount.times(grown)
        for _ in range(slot - one.level if one.more else 0):
            amount = amount.plus(read_amount(one.more))
        shots = (grown if one.grows == "shots" else one.shots) + one.more_shots * (slot - one.level)
        said += (f"{f'{slot} 环放' if slot > one.level else ''}{'恢复' if one.how == 'heal' else '伤害'} {_gathered(amount)}{one.kind}"
                 + (f"，共 {shots} 发，每发各算" if shots > 1 else "") + ("，豁免成功减半" if one.half else "")
                 + ("，再加施法属性调整值" if one.add_ability else "") + "。")
        if one.more or one.more_shots:
            said += f"每高一环{f'多 {one.more}' if one.more else f'多 {one.more_shots} 发'}。"
    return said + (f"会让目标{one.condition}：{STATES[one.condition]}" if one.condition in STATES else "") + one.note


def _gathered(amount: object) -> str:
    """``8d6+1d6`` reads better as ``9d6``."""
    dice: dict[int, int] = {}
    for count, sides in amount.dice:  # type: ignore[attr-defined]
        dice[sides] = dice.get(sides, 0) + count
    flat = amount.flat  # type: ignore[attr-defined]
    return "+".join([*(f"{count}d{sides}" for sides, count in dice.items()), *([str(flat)] if flat else [])])


class FoeAsked(Given):
    name: str = Field(max_length=40, description="怪物的中文名，例如 哥布林")


def _blow(one: FoeAttack) -> str:
    aim = f"命中 {signed(one.hit)}" if not one.save or one.then else f"{ABILITIES[one.save]}豁免 DC {one.dc}"
    hurt = f"{one.dice}{one.kind}" if one.dice else ""
    also = f"再加 {one.also}{one.also_kind}" if one.also else ""
    after = f"之后{ABILITIES[one.save]}豁免 DC {one.dc}，失败{f'受 {one.then_dice}{one.then_kind}' if one.then_dice else ''}{one.condition}" if one.then and one.save else one.condition
    again = {0: "", 7: "一场一次"}.get(one.recharge, f"用过以后每轮掷 d6，{one.recharge} 以上恢复")
    return f"{one.name}（{'，'.join(filter(None, [aim, one.reach, hurt, also, after, '成功减半' if one.half else '', again, one.note.rstrip('。')]))}）"


def monster(given: FoeAsked) -> str:
    return describe(BESTIARY[_named(given.name, BESTIARY, "怪物")])


def describe(one: FoeKind) -> str:
    scores = "、".join(f"{ABILITIES[key]} {value}（{signed(modifier(value))}）" for key, value in one.scores.items())
    marks = [f"豁免：{'、'.join(f'{ABILITIES[key]} {signed(value)}' for key, value in one.saves.items())}" if one.saves else "",
             f"技能：{'、'.join(f'{SKILLS[key][0]} {signed(value)}' for key, value in one.skills.items())}" if one.skills else "",
             f"{'、'.join(one.halves)}伤害减半" if one.halves else "", f"不怕{'、'.join(one.ignores)}伤害" if one.ignores else "",
             f"{'、'.join(one.doubles)}伤害加倍" if one.doubles else "", f"不会{'、'.join(one.unmoved)}" if one.unmoved else "",
             {"half": "普通武器的伤害减半", "none": "普通武器伤不了它"}.get(one.plain, ""), "身边有同伴时攻击有优势" if one.pack else "",
             f"一个动作打：{'、'.join(one.combo)}" if one.combo else "",
             f"每轮开始恢复 {one.regrows} 点生命{f'，受到{chr(0x3001).join(one.burns)}伤害就停一轮' if one.burns else ''}"
             if one.regrows and "每轮开始恢复" not in one.note else ""]
    return (f"{one.name}（{one.sort}，挑战等级 {rating(one.xp)}，{one.xp} 经验）：护甲等级 {one.ac}，生命 {one.hp}，速度 {one.speed} 尺{f'，飞行 {one.flies} 尺' if one.flies else ''}。"
            f"{scores}。攻击：{'；'.join(map(_blow, one.attacks))}。" + "".join(f"{mark}。" for mark in marks if mark) + one.note)


class StateAsked(Given):
    name: str = Field(max_length=40, description="状态或增益的中文名，例如 麻痹、倒地、祝福")


def state(given: StateAsked) -> str:
    name = _named(given.name, TROUBLES, "状态")
    return f"{name}：{TROUBLES[name]}"


class FightAsked(Given):
    foes: list[str] = Field(min_length=1, max_length=20, description="怪物，几只就写几次，例如 [\"哥布林\", \"哥布林\", \"食人魔\"]，也可以写 \"哥布林 x3\"")
    levels: list[Level] = Field(min_length=1, max_length=10, description="每个人物的等级，例如 [3, 3, 3, 2]")


def fight(given: FightAsked) -> str:
    there: list[FoeKind] = []
    for text in given.foes:
        name, _, many = text.replace("×", "x").replace("*", "x").rpartition("x")
        name, count = (name, int(many)) if name and many.strip().isdigit() else (text, 1)
        there += [BESTIARY[_named(name, BESTIARY, "怪物")]] * min(count, 30)
    xp = sum(one.xp for one in there)
    return (f"{len(there)} 个敌人对 {len(given.levels)} 个人（{'、'.join(map(str, given.levels))} 级）来说：{how_hard(xp, given.levels)}。"
            f"赢了一共 {xp} 经验，每人分到 {xp // len(given.levels)}。" + ("敌人比人物多一倍以上，实际会更难。" if len(there) > 2 * len(given.levels) else ""))


class HeroAsked(Given):
    calling: str = Field(max_length=20, description="职业，例如 牧师")
    level: Level = Field(1, description="等级")
    constitution: int = Field(10, ge=1, le=30, description="体质")
    casting_score: int | None = Field(None, ge=1, le=30, description="施法属性值，要算法术 DC 时填")
    edition: Edition = Field("2014", description="哪一版规则；没提就是 2014")


def hero(given: HeroAsked) -> str:
    one = CALLINGS[_named(given.calling, CALLINGS, "职业")]
    skilled = proficiency(given.level)
    said = (f"{one.name} {given.level} 级：熟练加值 {signed(skilled)}，生命骰 d{one.hit_die}，生命按平均算 {average_hp(one.hit_die, given.level, given.constitution)}，"
            f"豁免熟练 {'、'.join(ABILITIES[key] for key in one.saves)}。")
    slots = spell_slots(one.casting, given.level, edition=given.edition)
    if slots:
        said += f"{CASTING[one.casting]}，法术位：{'、'.join(f'{ring} 环 {count} 个' for ring, count in slots.items())}，施法属性是{ABILITIES[one.spell_ability]}。"
        if given.casting_score:
            bonus = modifier(given.casting_score) + skilled
            said += f"法术豁免 DC {8 + bonus}，法术命中 {signed(bonus)}。"
    return said


class DiceAsked(Given):
    dice: str = Field(max_length=40, description="骰子，例如 2d6+3、1d100")


def dice(given: DiceAsked) -> str:
    return roll_amount(read_amount(given.dice), DICE).text + "。"


_DND = ("dnd5",)
TOOLS = (
    Tool("dnd_check", "《龙与地下城》：掷或者判一次属性检定、技能检定、豁免，算好加值，和 DC 比。", Check, check, _DND),
    Tool("dnd_attack", "《龙与地下城》：判一次攻击中不中、是不是重击。双方的状态会不会带来优势劣势，它来算；只问优势还是劣势，填两边的状态就行。", Attack, attack, _DND),
    Tool("dnd_spell", "《龙与地下城》：查一个法术的环位、动作、距离、豁免、伤害和效果，升环也会算。", SpellAsked, spell, _DND),
    Tool("dnd_state", "《龙与地下城》：查一种状态或增益有什么影响，例如麻痹、倒地、祝福，也管力竭和濒死时的死亡豁免。", StateAsked, state, _DND),
    Tool("dnd_hero", "《龙与地下城》：查一个职业在某一级的熟练加值、生命、法术位和法术 DC。", HeroAsked, hero, _DND),
    Tool("dnd_monster", "《龙与地下城》：查一种怪物的护甲、生命、攻击和本事。只给主持人。", FoeAsked, monster, _DND, keeper_only=True),
    Tool("dnd_fight", "《龙与地下城》：一场遭遇对这队人有多难，值多少经验。只给主持人。", FightAsked, fight, _DND, keeper_only=True),
)
ROLL = Tool("roll_dice", "掷骰子，例如 2d6+3。要随机的时候一定用它，别自己编点数。", DiceAsked, dice, ("coc7", "dnd5"))
