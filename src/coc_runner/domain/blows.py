"""One investigator goes for another: who is struck, with what, and what it does to them.

Only what the player has written counts, and only if it is a blow and not a threat. The dice and the sheet do the rest."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
import re

from coc_runner.domain.dice import (
    RollOutcome, compute_damage_bonus_expression, maximum_damage_expression, roll_damage_expression,
)
from coc_runner.domain.combat import compose_melee_damage_expression, melee_impaling_extra_damage_expression
from coc_runner.domain.going_by import goes_by
from coc_runner.domain.models import Character

_SPOKEN = re.compile("“[^”]*”?|「[^」]*」?")
_NOT_DONE = re.compile("如果|要是|只要|敢|再不|别|不|没|假装|作势|吓唬|吓一吓|差点|替|帮|为了|免得|以防|小心|会不会|能不能|吗|？|\\?")
_HITS = "打(?![量听开扫招交扰探断赌])|揍|殴打|捅|刺|砍|劈|掐|勒|扼|踹|踢|撞|扑(?:向|倒)|按倒|割|抹|咬|射|敲晕|敲(?=.{0,6}(?:头|脑))|(?<=[腿头脸背手腕膝肩臂骨])敲|砸|抽|扇|开枪|开火|扣动?扳机|杀|弄死|推下|推进(?=井|水|火|河|海|炉|坑|锅)|推倒|摔|一[拳刀脚枪棍斧]|一(?:巴掌|耳光)"
_ON = "(?:了|在|向|中|住|晕|昏|死|倒|断|开|烂|伤|穿|进|过)*"
_HIS_THINGS = "(?:的?(?:身后|背后|旁边|身边|前面|面前|房|门|车|包|箱|东西|话|电话|名字|主意|行李|手电|灯|枪(?!口)|刀))"
_WHERE = re.compile("喉咙|脖子|咽喉|脑袋|头|脸|鼻子|眼睛|胸口|心口|肚子|腹部|腰|后背|背上|肩膀?|胳膊|手腕|手指|手|大腿|腿|膝盖|脚")


def _blow_on(called: str) -> re.Pattern[str]:
    called = f"(?:{called})(?![^，。；的]{{0,5}}(?:下来|出来|下|走|掉|过|给)的|(?!的?[左右]?(?:{_WHERE.pattern})(?![里中]))[^，。；的]{{1,6}}的(?![左右]?(?:{_WHERE.pattern})))"  # “I cut up the meat that 周叙 has torn off”: nobody cuts 周叙.
    return re.compile(
        f"(?:{_HITS}){_ON}(?:{called})(?!{_HIS_THINGS})"
        f"|(?:朝|向|对|冲|往|照|对准|瞄准)(?:着|准)?(?:{called})(?!{_HIS_THINGS})[^，。；]{{0,8}}?(?:{_HITS}|挥|抡)"
        f"|(?:把|将|给|抓住|揪住|按住|拽住)(?:{called})(?!{_HIS_THINGS})[^，。；]{{0,10}}?(?:{_HITS})"
        f"|(?:朝|向|对|冲|往|照)?(?:着|准)?(?:{called})的?(?:{_WHERE.pattern})[^，。；]{{0,8}}?(?:{_HITS})")


def struck(text: str, me: str, others: Iterable[str]) -> str:
    """Whom of ``others`` this deed hits. “我砸开江宁身后的门” is about a door."""
    others = [name for name in others if name != me]
    held = ""
    for part in re.split("[，。！；\n]", _SPOKEN.sub("", text)):
        if _NOT_DONE.search(part):
            continue
        for name in others:
            called = "|".join(map(re.escape, goes_by(name, [me, *others])))
            if _blow_on(called).search(part):
                return name
            if re.search(f"(?:揪|按|抓|拽|扯|拖|追|扑|冲|跨)[住向上到过着]*(?:{called})(?!{_HIS_THINGS})", part):
                held = name
        if held and re.match(f"(?:就|便|又)?(?:是)?(?:{_HITS})", part.strip()) and _WHERE.search(part):
            return held  # “我揪住江宁，一拳砸在鼻子上”
    return ""


def nurses(text: str, me: str, others: Iterable[str]) -> str:
    """Whose bleeding somebody is trying to stop."""
    others = [name for name in others if name != me]
    told = _SPOKEN.sub("", text)
    if not re.search("包扎|止血|急救|抢救|救(?:活|醒|人|他|她|治)?|按住[^，。]{0,8}伤口|扎紧|缝|心肺|人工呼吸", told) or re.search("不救|别救|见死不救", told):
        return ""
    return next((name for name in others if any(called in told for called in goes_by(name, [me, *others]))), "")


@dataclass(frozen=True, slots=True)
class Weapon:
    label: str
    damage: str
    skill: str = "斗殴"
    gun: bool = False
    impaling: bool = False


_FISTS = Weapon("拳脚", "1d3+db")
# What lies about in a house does what the nearest thing in the book does.
_AT_HAND = (
    (re.compile("斧"), Weapon("斧子", "1d6+1+db", impaling=True)),
    (re.compile("砍刀|柴刀|军刀|长刀|大刀"), Weapon("砍刀", "1d8+db", impaling=True)),
    (re.compile("菜刀|剁刀|屠刀"), Weapon("菜刀", "1d4+2+db", impaling=True)),
    (re.compile("刀|匕首|剪刀|锥|碎玻璃|玻璃片|捅|割|抹"), Weapon("刀", "1d4+db", impaling=True)),
    (re.compile("球棒|铁棍|撬棍|铁锹|锄|大锤|铁管"), Weapon("铁棍", "1d8+db")),
    (re.compile("棍|棒|锤|扳手|灯[架座]|烛台|酒瓶|瓶子|石头|砖|椅|凳|镇纸|枪托|拐杖"), Weapon("硬家伙", "1d6+db")),
    (re.compile("推下|推进"), Weapon("这一摔", "1d6")),
)


def in_hand(text: str, sheet: Character) -> Weapon:
    """What the blow is struck with: a weapon from the sheet if it is named, or whatever the words put into the hand."""
    told = _SPOKEN.sub("", text)
    if re.search("开枪|开火|扳机|一枪|射|[对瞄]准.{0,12}枪|枪口", told) and "枪托" not in told:
        gun = next((one for one in sheet.weapons if one.name in told), next(iter(sheet.weapons), None))
        return Weapon(gun.name, gun.damage_expression, gun.skill_name, gun=True, impaling=gun.impaling) if gun else Weapon("枪", "1d10", "手枪", gun=True, impaling=True)
    for one in sheet.melee_weapons:
        if one.name in told or any(len(word) > 1 and word in told for word in re.split("[、 ]", one.name)):
            return Weapon(one.name, compose_melee_damage_expression(damage_expression=one.damage_expression, damage_bonus_mode=one.damage_bonus_mode),
                          one.skill_name, impaling=one.impaling)
    found = next((weapon for words, weapon in _AT_HAND if words.search(told)), None)
    if found:
        return found
    if "咬" in told:
        return Weapon("牙", _FISTS.damage)
    thing = re.search("(?:抄起|抓起|抡起|举起|拎起|捡起|操起|端起)[^，。；]*?([^，。；的里上下旁边根砸扔抽拍打甩敲朝往照对冲向就]{2,5})(?=[，。；砸扔抽拍打甩敲朝往照对冲向就]|$)", told)
    return Weapon(thing[1], _FISTS.damage) if thing and re.search("砸|扔|抽|拍|打|甩|敲", told) else _FISTS


def damage_done(weapon: Weapon, sheet: Character, outcome: str, *, throw: str) -> int:
    """The same throw every time it is asked for, so that a telling that had to start over does not hurt twice as much.

    ``throw``: the id of the deed."""
    seed = int(sha256(throw.encode()).hexdigest()[:12], 16)
    bonus = compute_damage_bonus_expression(strength=sheet.attributes.strength, size=sheet.attributes.size)
    if outcome not in {RollOutcome.EXTREME_SUCCESS, RollOutcome.CRITICAL_SUCCESS}:
        return roll_damage_expression(weapon.damage, db_expression=bonus, seed=seed)
    most = maximum_damage_expression(weapon.damage, db_expression=bonus)
    if not weapon.impaling:
        return most
    return most + roll_damage_expression(melee_impaling_extra_damage_expression(re.sub("[+-](?:half)?db", "", weapon.damage)), seed=seed)


@dataclass(frozen=True, slots=True)
class Blow:
    """What came of it. ``hurt`` is whoever it landed on: a mate who hits back may turn it round."""

    by: str
    on: str
    weapon: Weapon
    lands: bool
    turned: bool = False
    damage: int = 0
    how_bad: str = ""
    grabs: str = ""  # He is after something the other one holds, and nobody bleeds.
    late: str = ""  # Who has snatched it a moment before.
    marks: bool = False  # Somebody in the story, whose hit points nobody counts. What it did to him has to be seen all the same.

    @property
    def hurt(self) -> str:
        return "" if self.grabs else self.by if self.turned else self.on if self.lands else ""

    def told(self) -> str:
        """For the one who tells it, and what is told if nobody can."""
        if self.late:
            return f"{self.by}也去抢{self.on}的{self.grabs}，晚了一步，{self.grabs}已经到了{self.late}手里。"
        if self.grabs:
            return f"{self.by}从{self.on}那里抢走了{self.grabs}。" if self.lands else f"{self.by}去抢{self.on}的{self.grabs}，{self.on}攥着没松手。"
        if self.turned:
            return f"{self.by}冲{self.on}动了手，反倒先挨了{self.on}一下。{self.by}{self.how_bad}。"
        if self.lands:
            return f"{self.by}{'这一下' if self.weapon.label == '拳脚' else f'用{self.weapon.label}'}{'打中' if self.marks else '伤到'}了{self.on}。{self.on}{self.how_bad}。"
        # Somebody of the story may be tied up, or have grown into the wall: that he was missed is all there is to say.
        return f"{self.by}冲{self.on}动了手，{'没有打中' if self.marks else f'{self.on}没被打中' if self.weapon.gun else f'{self.on}躲开了'}。"


_MARKS = re.compile("血|伤口|口子|窟窿|骨|断|裂|肿|淤|青紫|豁|翻开|皮开|牙|晕|昏|倒(?:在|下|地)")


def wound(text: str, on: str, weapon: Weapon, *, deep: bool) -> str:
    """What is to be seen where it landed."""
    where = found[0] if (found := _WHERE.search(_SPOKEN.sub("", text).partition(on)[2])) else "肩膀" if weapon.impaling or weapon.gun else "脸"
    if weapon.gun:
        return f"的{where}上多了一个窟窿，血从后面喷出来，溅了一片" if deep else f"的{where}上炸开一个血洞，人往后一仰"
    if weapon.impaling:
        return f"的{where}上豁开一道口子，深得看得见骨头，血一股一股往外冒" if deep else f"的{where}上开了一道口子，肉往两边翻着，血顺着往下淌"
    if weapon.label in {"拳脚", "牙"}:
        return f"的{where}上闷响了一声，人弯下腰去，吐出来半颗牙" if deep else f"的{where}肿了起来，吐出来的唾沫里带着血"
    return f"的{where}里咔的一声，骨头断了，断茬把皮顶起来一块" if deep else f"的{where}上皮开肉绽，血糊了一片"


def how_bad(damage: int, *, before: int, most: int) -> str:
    """In words, for the numbers stay on the sheet. The same lines the rules draw."""
    if before <= 0 and damage:
        return "当场断了气"
    if not damage:
        return "没有伤着"
    heavy = damage * 2 >= most
    if damage >= before:
        return "倒在地上，血止不住，眼看就要断气" if heavy else "倒下去，不省人事"
    return "伤得很重，随时会倒下" if heavy else "受了伤，还站得住"


def at_odds(told: str, blow: Blow) -> bool:
    """The dice say one thing and the telling another."""
    if blow.grabs:
        kept_it = re.search("没(?:有)?(?:松手|抢到|夺到|够着|拿到|撒手|松开|得手)|不(?:松|放|撒)手|扑了?个?空|落空|晚了一步", told)
        has_it = re.search("(?:抢|夺|拽|扯|掏|拿)(?:走|过来?|到手?|下来?|出来?|了)|到(?:了)?手|(?:掉|落|塞|揣)进", told)
        if not told:
            return False
        return bool(kept_it) or not has_it if blow.lands else bool(re.search("脱了?手|掉[在到了]", told)) or not (kept_it or blow.on in told and re.search("攥|护住|抽回|躲开|按住", told)) or bool(blow.late) and blow.late not in told
    if blow.marks and blow.lands and told and not _MARKS.search(told):
        return True  # An axe in his leg, and he only “shrinks back a little”.
    away = re.search("(?:躲|闪|避)(?:开|过|了过去)|没(?:有)?(?:打|捅|刺|砍|射|踢|砸)中|落空|扑了?个?空|擦着|(?:打|砸|撞|落|扎|钉)[在到进][^，。]{0,6}(?:墙|地|门|桌|柜|空|椅|柱)|打偏|打在墙上|挡(?:住|开|下)", told)
    if told and not (blow.lands or blow.turned) and not away:
        return True  # He swings, and nobody hears what came of it.
    return bool(told) and (blow.hurt or blow.on) not in told or bool(blow.lands and away) or bool(
        not blow.lands and not away and re.search("打中|捅进|捅中|刺进|刺中|砍中|射中|血|倒下|倒在", told) and not blow.turned)


