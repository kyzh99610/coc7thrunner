"""Call of Cthulhu, seventh edition: the sums a Keeper's or an investigator's model should leave to the program."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from coc_runner.domain.chase import compute_movement_rate
from coc_runner.domain.combat import compute_combat_build
from coc_runner.domain.development import is_development_excluded_skill
from coc_runner.domain.dice import (
    AttackDefenseMode, AttackResolution, D100Roll, OpposedCheckResolution, RollOutcome, compute_damage_bonus_expression, d100_success_thresholds,
    evaluate_d100_roll, evaluate_melee_attack_resolution, evaluate_opposed_rolls, evaluate_wound_aftermath, roll_d100, select_d100_digits,
)
from coc_runner.domain.san_int import resolve_san_int
from coc_runner.toolbox.tool import ONLY_IF_SAID, Given, Tool

GRADES = {RollOutcome.CRITICAL_SUCCESS: "大成功", RollOutcome.EXTREME_SUCCESS: "极难成功", RollOutcome.HARD_SUCCESS: "困难成功",
          RollOutcome.SUCCESS: "普通成功", RollOutcome.FAILURE: "失败", RollOutcome.FUMBLE: "大失败"}
_LOST = {RollOutcome.FAILURE, RollOutcome.FUMBLE}
_RANK = {"普通": 0, "困难": 1, "极难": 2}
Skill = Annotated[int, Field(ge=1, le=100)]
Points = Annotated[int, Field(ge=1, le=100)]
Trait = Annotated[int, Field(ge=1, le=99)]


def _die(target: int, points: int) -> D100Roll:
    return D100Roll(unit_die=points % 10, tens_dice=[points // 10 % 10], selected_tens=points // 10 % 10, total=points, target=target,
                    outcome=evaluate_d100_roll(points, target))


def _steps(skill: int) -> str:
    _, hard, extreme = d100_success_thresholds(skill)
    return f"技能 {skill}：普通看 {skill}，困难看 {hard}，极难看 {extreme}。"


class Check(Given):
    skill: Skill = Field(description="技能值或属性值")
    roll: Points | None = Field(None, description="已经掷出的点数，00 写 100。没掷过就不填，由工具来掷")
    need: Literal["普通", "困难", "极难"] = Field("普通", description="主持人定的难度；没提就是普通", json_schema_extra=ONLY_IF_SAID)
    bonus: int = Field(0, ge=0, le=3, description="几颗奖励骰")
    penalty: int = Field(0, ge=0, le=3, description="几颗惩罚骰")
    luck: int | None = Field(None, ge=0, le=99, description="他现在的幸运，想知道能不能花幸运时才填")


def check(given: Check) -> str:
    bonus, penalty = (max(0, given.bonus - given.penalty), max(0, given.penalty - given.bonus))
    needed = d100_success_thresholds(given.skill)[_RANK[given.need]]
    thrown = ""
    if given.roll is None:
        die = roll_d100(given.skill, bonus_dice=bonus, penalty_dice=penalty)
        points = die.total
        faces = f"，十位掷出 {'、'.join(f'{face}0' for face in die.tens_dice)}，{'奖励骰取小' if bonus else '惩罚骰取大'}" if bonus or penalty else ""
        thrown = f"没给点数，工具掷出 {points:02d}{faces}。"
    else:
        points = given.roll
    outcome = evaluate_d100_roll(points, given.skill, needed=needed)
    passed = outcome not in _LOST and (points <= needed or outcome == RollOutcome.CRITICAL_SUCCESS)
    said = f"{_steps(given.skill)}{thrown}{points:02d} 是{GRADES[outcome]}。"
    said += f"这次要{given.need}，界线是 {needed}，{'过了' if passed else '没过'}。" if given.need != "普通" else "过了。" if passed else "没过。"
    if passed:
        return said
    if outcome == RollOutcome.FUMBLE:
        return said + "大失败不能孤注一掷，也不能用幸运补。"
    short = points - needed
    if given.luck is not None:
        said += f"差 {short} 点，要花 {short} 点幸运；" + (
            f"他有 {given.luck}，够，花完剩 {given.luck - short}，这次不打成长勾。" if given.luck >= short else f"他只有 {given.luck}，不够。")
    return said + "理智、幸运和战斗以外的检定，可以换个办法孤注一掷一次，再失败后果更重。"


class DiceFaces(Given):
    ones: int = Field(ge=0, le=9, description="个位骰")
    tens: list[int] = Field(min_length=2, max_length=4, description="所有十位骰，例如 [50, 10, 0]")
    kind: Literal["奖励", "惩罚"] = Field(description="奖励骰还是惩罚骰")


def read_faces(given: DiceFaces) -> str:
    tens = [face // 10 if face >= 10 else face for face in given.tens]
    if any(not 0 <= face <= 9 for face in tens):
        raise ValueError("十位骰写成 0、10、20 到 90。")
    extra = len(tens) - 1
    _, total = select_d100_digits(given.ones, tens, **{"bonus_dice" if given.kind == "奖励" else "penalty_dice": extra})
    each = "、".join(f"{(face * 10 + given.ones) or 100:02d}" for face in tens)
    return f"每颗十位配上个位 {given.ones}：{each}。{given.kind}骰取{'小' if given.kind == '奖励' else '大'}，结果是 {total:02d}。"


class Contest(Given):
    first_skill: Skill = Field(description="甲的技能；打架时是出手的人")
    first_roll: Points = Field(description="甲掷出的点数，00 写 100")
    second_skill: Skill = Field(description="乙的技能；打架时是挨打的人的闪避或格斗")
    second_roll: Points = Field(description="乙掷出的点数，00 写 100")
    kind: Literal["对抗", "闪避", "反击"] = Field("对抗", description="普通较劲是对抗；近战里对方躲是闪避，还手是反击")


def contest(given: Contest) -> str:
    one, other = _die(given.first_skill, given.first_roll), _die(given.second_skill, given.second_roll)
    fight = given.kind != "对抗"
    names = ("出手的", f"{given.kind}的") if fight else ("甲", "乙")
    said = "".join(f"{name} {die.target} 掷 {die.total:02d}，{GRADES[die.outcome]}。" for name, die in zip(names, (one, other)))
    if fight:
        mode = AttackDefenseMode.DODGE if given.kind == "闪避" else AttackDefenseMode.COUNTERATTACK
        same = one.outcome == other.outcome and one.outcome not in _LOST
        why = (f"等级一样，{'闪避的占先' if mode == AttackDefenseMode.DODGE else '出手的占先'}，" if same else "")
        return said + why + {
            AttackResolution.HIT: "打中了。", AttackResolution.MISS: "两边都没成，没打中。" if other.outcome in _LOST else "没打中。",
            AttackResolution.DODGE_SUCCESS: "躲开了。", AttackResolution.COUNTERATTACK_SUCCESS: "反被打中。",
        }[evaluate_melee_attack_resolution(one, other, mode)]
    result = evaluate_opposed_rolls(one, other)
    same = one.outcome == other.outcome and result in {OpposedCheckResolution.ACTOR_WIN, OpposedCheckResolution.OPPONENT_WIN}
    return said + ("等级一样，技能高的赢，" if same else "") + {
        OpposedCheckResolution.ACTOR_WIN: "甲赢。", OpposedCheckResolution.OPPONENT_WIN: "乙赢。",
        OpposedCheckResolution.DRAW: "等级和技能都一样，平手。", OpposedCheckResolution.DOUBLE_FAILURE: "两边都失败，谁也没成。",
    }[result]


class Body(Given):
    strength: Trait | None = Field(None, description="力量，调查员的属性都是 1 到 99")
    constitution: Trait | None = Field(None, description="体质")
    size: Trait | None = Field(None, description="体型")
    dexterity: Trait | None = Field(None, description="敏捷")
    power: Trait | None = Field(None, description="意志")
    age: int = Field(25, ge=15, le=99, description="年龄")


def body(given: Body) -> str:
    said = []
    if given.strength and given.size:
        bonus = compute_damage_bonus_expression(strength=given.strength, size=given.size)
        said.append(f"力量加体型是 {given.strength + given.size}，伤害加值{'没有加成（0）' if bonus == '0' else f'是 {bonus if bonus[0] == chr(45) else chr(43) + bonus}'}，"
                    f"体格 {compute_combat_build(strength=given.strength, size=given.size)}。")
    if given.constitution and given.size:
        said.append(f"生命 {(given.constitution + given.size) // 10}。")
    if given.power:
        said.append(f"魔法 {given.power // 5}，开始的理智 {min(99, given.power)}。")
    if given.strength and given.size and given.dexterity:
        base, rate = (compute_movement_rate(strength=given.strength, dexterity=given.dexterity, size=given.size, age=age) for age in (25, given.age))
        said.append(f"移动力 {rate}" + (f"（底数 {base}，{given.age} 岁减 {base - rate}）。" if rate < base else "。"))
    if not said:
        raise ValueError("给的属性还不够。伤害加值要力量和体型，生命要体质和体型，魔法和理智要意志，移动力要力量、敏捷、体型和年龄。")
    return "".join(said)


class Wound(Given):
    damage: int = Field(ge=0, le=500, description="这一下扣掉护甲以后的伤害")
    hp: int = Field(ge=0, le=200, description="挨打以前的生命")
    max_hp: int = Field(ge=1, le=200, description="生命上限")
    already_major: bool = Field(False, description="身上是不是已经有重伤")


def wound(given: Wound) -> str:
    left = max(0, given.hp - given.damage)
    said = f"上限 {given.max_hp} 的一半是 {given.max_hp / 2:g}，这一下 {given.damage} 点。生命 {given.hp} 变成 {left}。"
    if given.damage > given.max_hp:
        return said + "一下超过了生命上限，当场死亡。"
    now = evaluate_wound_aftermath(final_damage=given.damage, hp_after=left, max_hit_points=given.max_hp)
    if left == 0 and (now.heavy_wound or given.already_major):
        return said + "有重伤又归零，是濒死：马上急救稳住，再用医学治；没人管就每轮结束掷体质，失败就死。"
    if left == 0:
        return said + "归零但没有重伤，是昏迷，暂时不会死。"
    if now.heavy_wound:
        return said + "到了一半，是重伤：倒地，掷体质，失败就昏过去。"
    return said + "没到一半，只是轻伤，照常行动。"


class Shock(Given):
    sanity: int = Field(ge=1, le=99, description="丢之前的理智")
    lost: int = Field(ge=0, le=99, description="这一次丢了几点")
    intelligence: Skill | None = Field(None, description="智力（灵感），一次丢 5 点以上时才要")
    roll: Points | None = Field(None, description="灵感掷出的点数，掷过才填")
    lost_today: int = Field(0, ge=0, le=99, description="今天在这之前已经丢了几点")


def shock(given: Shock) -> str:
    left = max(0, given.sanity - given.lost)
    said = f"理智 {given.sanity} 丢 {given.lost} 点，还剩 {left}。"
    if left == 0:
        return said + "理智到 0，永久疯狂，这个人物交给主持人。"
    if given.lost < 5:
        said += "一次不到 5 点，不用掷灵感。"
    elif given.intelligence is None or given.roll is None:
        said += "一次丢了 5 点或更多，要掷灵感（智力）：掷过了反而临时疯狂，没掷过就没有疯。"
    else:
        seen = resolve_san_int(loss_applied=given.lost, intelligence=min(99, given.intelligence), roll_total=given.roll).int_success
        said += f"灵感 {given.intelligence} 掷 {given.roll:02d}，" + ("成功，他看懂了，临时疯狂。" if seen else "失败，没有疯。")
    day, start = given.lost + given.lost_today, given.sanity + given.lost_today
    return said + (f"今天一共丢了 {day} 点，到了开始时 {start} 的五分之一，是不定性疯狂。" if day * 5 >= start
                   else f"今天一共丢了 {day} 点，没到开始时 {start} 的五分之一。")


class Growth(Given):
    skill_name: str = Field(max_length=40, description="技能名")
    skill: int = Field(ge=0, le=99, description="现在的技能值")
    roll: Points = Field(description="成长掷出的点数，00 写 100")


def growth(given: Growth) -> str:
    if is_development_excluded_skill(given.skill_name):
        return f"{given.skill_name}不靠成长检定提高，不打勾，也不涨。"
    if given.roll > given.skill or given.roll > 95:
        why = f"{given.roll:02d} 比 {given.skill} 大" if given.roll > given.skill else f"{given.roll:02d} 超过 95"
        return f"{why}，能涨：再掷 1d10 加上去。"
    return f"{given.roll:02d} 没超过 {given.skill}，不涨。成长要掷得比现在的技能高，或者超过 95。"


_COC = ("coc7",)
TOOLS = (
    Tool("coc_check", "《克苏鲁的呼唤》：判一次技能检定过没过、是哪一级成功，普通、困难、极难的界线各在哪，差几点、花多少幸运。没掷过可以替你掷，也管奖励骰和惩罚骰。", Check, check, _COC),
    Tool("coc_read_dice", "《克苏鲁的呼唤》：个位和几颗十位都掷出来了，读出奖励骰或惩罚骰的结果。", DiceFaces, read_faces, _COC),
    Tool("coc_contest", "《克苏鲁的呼唤》：两个人较劲谁赢。近战里一方打、另一方闪避或反击也用它。", Contest, contest, _COC),
    Tool("coc_body", "《克苏鲁的呼唤》：从属性算伤害加值（DB）、体格、生命、魔法、理智和移动力。", Body, body, _COC),
    Tool("coc_wound", "《克苏鲁的呼唤》：挨了一下以后是轻伤、重伤、昏迷、濒死还是死亡。", Wound, wound, _COC),
    Tool("coc_sanity", "《克苏鲁的呼唤》：丢了理智以后疯不疯，要不要掷灵感。", Shock, shock, _COC),
    Tool("coc_growth", "《克苏鲁的呼唤》：结团后一个打了勾的技能涨不涨。", Growth, growth, _COC),
)
