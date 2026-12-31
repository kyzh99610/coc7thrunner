"""Common foes, animals and people the DM can put on the table at any time. Their numbers can be changed there.

The numbers come from the System Reference Document 5.1 (CC BY 4.0); the words are our own.
"""

from __future__ import annotations

import re

from coc_runner.dnd.models import FoeAttack, FoeKind
from coc_runner.dnd.rules import ABILITIES

_BODILESS = ("强酸", "冷冻", "火焰", "闪电", "雷鸣")
_NO_BODY = ("被擒抱", "麻痹", "石化", "中毒", "倒地", "束缚")
_SWARM = ("魅惑", "恐慌", "被擒抱", "麻痹", "石化", "倒地", "束缚", "震慑")
_BLOWS = ("挥砍", "穿刺", "钝击")
_OOZE = ("目盲", "魅惑", "耳聋", "恐慌", "倒地")
_MADE = ("魅惑", "恐慌", "麻痹", "石化", "中毒")


def foe(name: str, sort: str, ac: int, hp: int, scores: tuple[int, ...], *attacks: FoeAttack, xp: int, speed: int = 30, **more: object) -> FoeKind:
    note = str(more.get("note", ""))
    wings = re.match(r"飞行 (\d+) 尺", note)
    return FoeKind.model_validate({"name": name, "sort": sort, "ac": ac, "hp": hp, "speed": speed, "flies": int(wings[1]) if wings else speed if note.startswith("飞着走") else 0, "scores": dict(zip(ABILITIES, scores, strict=True)),
                                   "attacks": list(attacks), "xp": xp, **more})


def hit(name: str, bonus: int, dice: str, kind: str = "", *, ranged: bool = False, reach: str = "5 尺", **more: object) -> FoeAttack:
    return FoeAttack.model_validate({"name": name, "hit": bonus, "dice": dice, "kind": kind or "挥砍", "ranged": ranged, "reach": reach, **more})


def shot(name: str, bonus: int, dice: str, kind: str, reach: str, **more: object) -> FoeAttack:
    return hit(name, bonus, dice, kind, ranged=True, reach=reach, **more)


def venom(save: str, dc: int, dice: str = "", kind: str = "毒素", *, half: bool = False, condition: str = "", rounds: int = 10, again: bool = False) -> dict[str, object]:
    """What a bite does besides the wound, unless the target saves."""
    return {"save": save, "then": True, "dc": dc, "then_dice": dice, "then_kind": kind if dice else "", "half": half, "condition": condition, "rounds": rounds, "again": again}


def burst(name: str, save: str, dc: int, dice: str = "", kind: str = "", *, reach: str = "", half: bool = True, recharge: int = 0, **more: object) -> FoeAttack:
    """Something everybody in the way saves against."""
    return FoeAttack.model_validate({"name": name, "save": save, "dc": dc, "dice": dice, "kind": kind or "挥砍", "reach": reach, "half": half and bool(dice), "recharge": recharge, **more})


_THROWN = "5 尺，投掷 30/120 尺"
_SPEAR = "5 尺，投掷 20/60 尺"
_UNDEAD: dict[str, object] = {"ignores": ("毒素",), "unmoved": ("中毒",)}

_PEOPLE = (
    foe("平民", "类人", 10, 4, (10, 10, 10, 10, 10, 10), hit("木棍", 2, "1d4", "钝击"), xp=10),
    foe("土匪", "类人", 12, 11, (11, 12, 12, 10, 10, 10), hit("弯刀", 3, "1d6+1", "挥砍"), shot("轻弩", 3, "1d8+1", "穿刺", "80/320 尺"), xp=25,
        note="为钱卖命，不会为钱送命。"),
    foe("狂信徒", "类人", 12, 9, (11, 12, 10, 10, 11, 10), hit("弯刀", 3, "1d6+1", "挥砍"), xp=25, skills={"deception": 2, "religion": 2},
        note="对魅惑和恐慌的豁免有优势。"),
    foe("卫兵", "类人", 16, 11, (13, 12, 12, 10, 11, 10), hit("矛", 3, "1d6+1", "穿刺", reach=_SPEAR), xp=25, skills={"perception": 2}),
    foe("贵族", "类人", 15, 9, (11, 12, 11, 12, 14, 16), hit("刺剑", 3, "1d8+1", "穿刺"), xp=25, skills={"deception": 5, "insight": 4, "persuasion": 5},
        note="反应：招架，一次近战命中自己的护甲等级加 2。"),
    foe("部落战士", "类人", 12, 11, (13, 11, 12, 8, 11, 8), hit("矛", 3, "1d6+1", "穿刺", reach=_SPEAR), xp=25, pack=True),
    foe("侍僧", "类人", 10, 9, (10, 10, 10, 10, 14, 11), hit("木棍", 2, "1d4", "钝击"), burst("圣火", "dex", 12, "1d8", "光耀", reach="60 尺", half=False), xp=50,
        skills={"medicine": 4, "religion": 2}, note="会一环的治愈真言、祝福术、庇护术，三个法术位。"),
    foe("斥候", "类人", 13, 16, (11, 14, 12, 11, 13, 11), hit("短剑", 4, "1d6+2", "穿刺"), shot("长弓", 4, "1d8+2", "穿刺", "150/600 尺"), xp=100,
        combo=("长弓", "长弓"), skills={"nature": 4, "perception": 5, "stealth": 6, "survival": 5}),
    foe("打手", "类人", 11, 32, (15, 11, 14, 10, 10, 11), hit("硬头锤", 4, "1d6+2", "钝击"), shot("重弩", 2, "1d10", "穿刺", "100/400 尺"), xp=100,
        combo=("硬头锤", "硬头锤"), pack=True, skills={"intimidation": 2}),
    foe("密探", "类人", 12, 27, (10, 15, 10, 12, 14, 16), hit("短剑", 4, "1d6+2", "穿刺"), shot("手弩", 4, "1d6+2", "穿刺", "30/120 尺"), xp=200,
        combo=("短剑", "短剑"), gang="2d6", skills={"deception": 5, "insight": 4, "investigation": 5, "perception": 6, "persuasion": 5, "sleight": 4, "stealth": 4},
        note="附赠动作可以冲刺、撤离或者躲藏。"),
    foe("狂战士", "类人", 13, 67, (16, 12, 17, 9, 11, 9), hit("巨斧", 5, "1d12+3", "挥砍"), xp=450,
        note="可以豁出去打：这一轮攻击有优势，到它下一轮为止别人打它也有优势。"),
    foe("狂热教徒", "类人", 13, 22, (11, 14, 12, 10, 13, 14), hit("匕首", 4, "1d4+2", "穿刺", reach=_SPEAR),
        hit("致伤术", 3, "3d10", "黯蚀", recharge=7), burst("圣火", "dex", 11, "1d8", "光耀", reach="60 尺", half=False),
        burst("人类定身术", "wis", 11, reach="60 尺", condition="麻痹", again=True, recharge=7, note="要专注，被打断就结束。"), xp=450,
        combo=("匕首", "匕首"), skills={"deception": 4, "persuasion": 4, "religion": 2}, note="对魅惑和恐慌的豁免有优势。"),
    foe("祭司", "类人", 13, 27, (10, 10, 12, 13, 16, 13), hit("硬头锤", 2, "1d6", "钝击"), burst("圣火", "dex", 13, "2d8", "光耀", reach="60 尺", half=False),
        burst("灵体守卫", "wis", 13, "3d8", "光耀", reach="身边 15 尺", recharge=7, note="要专注。走进来或者在里面开始一轮的人豁免。"), xp=450, speed=25,
        skills={"medicine": 7, "persuasion": 3, "religion": 4}, note="会疗伤术、灵体武器、解除魔法。附赠动作花一个法术位，这一轮近战多 3d6 光耀伤害。"),
    foe("德鲁伊", "类人", 11, 27, (10, 12, 13, 12, 15, 11), hit("长棍", 4, "1d8+2", "钝击", note="已经施了橡棍术。"), shot("燃火术", 4, "1d8", "火焰", "30 尺"),
        burst("雷鸣波", "con", 12, "2d8", "雷鸣", reach="身前 15 尺", recharge=7, note="失败的推开 10 尺。"),
        burst("纠缠术", "str", 12, reach="90 尺内的 20 尺方块", condition="束缚", recharge=7, note="要专注。力量检定可以挣脱。"), xp=450,
        skills={"medicine": 4, "nature": 3, "perception": 4}),
    foe("土匪头子", "类人", 15, 65, (15, 16, 14, 14, 11, 14), hit("弯刀", 5, "1d6+3", "挥砍"), hit("匕首", 5, "1d4+3", "穿刺", reach=_SPEAR), xp=450,
        combo=("弯刀", "弯刀", "匕首"), saves={"str": 4, "dex": 5, "wis": 2}, skills={"athletics": 4, "deception": 4},
        note="反应：招架，一次近战命中自己的护甲等级加 2。"),
    foe("老兵", "类人", 17, 58, (16, 13, 14, 10, 11, 10), hit("长剑", 5, "1d8+3", "挥砍"), hit("短剑", 5, "1d6+3", "穿刺"), shot("重弩", 3, "1d10+1", "穿刺", "100/400 尺"), xp=700,
        combo=("长剑", "长剑", "短剑"), skills={"athletics": 5, "perception": 2}),
    foe("骑士", "类人", 18, 52, (16, 11, 14, 11, 11, 15), hit("巨剑", 5, "2d6+3", "挥砍"), shot("重弩", 2, "1d10", "穿刺", "100/400 尺"), xp=700,
        combo=("巨剑", "巨剑"), saves={"con": 4, "wis": 2}, note="对恐慌的豁免有优势。一天一次，一分钟里 30 尺内的同伴攻击和豁免多加 1d4。"),
    foe("角斗士", "类人", 16, 112, (18, 15, 16, 10, 12, 15), hit("矛", 7, "2d6+4", "穿刺", reach=_SPEAR), hit("盾击", 7, "2d4+4", "钝击", **venom("str", 15, condition="倒地")), xp=1800,
        combo=("矛", "矛", "盾击"), saves={"str": 7, "dex": 5, "con": 6}, skills={"athletics": 10, "intimidation": 5}),
    foe("法师", "类人", 12, 40, (9, 14, 11, 17, 12, 11), hit("匕首", 5, "1d4+2", "穿刺", reach=_SPEAR), shot("火焰箭", 6, "2d10", "火焰", "120 尺"),
        burst("火球术", "dex", 14, "8d6", "火焰", reach="150 尺内，20 尺半径", recharge=7), burst("寒冰锥", "con", 14, "8d8", "冷冻", reach="60 尺锥形", recharge=7), xp=2300,
        saves={"int": 6, "wis": 4}, skills={"arcana": 6, "history": 6}, note="事先放好法师护甲，护甲等级是 15。会护盾术、反制法术、迷踪步、高等隐形术。"),
    foe("刺客", "类人", 15, 78, (11, 16, 14, 13, 11, 10), hit("短剑", 6, "1d6+3", "穿刺", **venom("con", 15, "7d6", half=True)),
        shot("轻弩", 6, "1d8+3", "穿刺", "80/320 尺", **venom("con", 15, "7d6", half=True)), xp=3900, combo=("短剑", "短剑"), gang="4d6", halves=("毒素",),
        saves={"dex": 6, "int": 4}, skills={"acrobatics": 6, "deception": 3, "perception": 3, "stealth": 9}, note="打还没轮到过的人有优势，打中没防备的人就是重击。"),
)

_TRIBES = (
    foe("狗头人", "类人", 12, 5, (7, 15, 9, 8, 7, 8), hit("匕首", 4, "1d4+2", "穿刺"), shot("投石索", 4, "1d4+2", "钝击", "30/120 尺"), xp=25, pack=True,
        note="阳光下攻击有劣势。胆子小，会设陷阱。"),
    foe("人鱼", "类人", 11, 11, (10, 13, 12, 11, 11, 12), hit("矛", 2, "1d6", "穿刺", reach=_SPEAR), xp=25, speed=10, skills={"perception": 2}, note="游泳速度 40 尺，水里陆上都能呼吸。"),
    foe("哥布林", "类人", 15, 7, (8, 14, 10, 10, 8, 8), hit("弯刀", 4, "1d6+2", "挥砍"), shot("短弓", 4, "1d6+2", "穿刺", "80/320 尺"), xp=50,
        skills={"stealth": 6}, note="附赠动作可以撤离或者躲起来。"),
    foe("卓尔精灵", "类人", 15, 13, (10, 14, 10, 11, 11, 12), hit("短剑", 4, "1d6+2", "穿刺"),
        shot("手弩", 4, "1d6+2", "穿刺", "30/120 尺", **venom("con", 13, condition="中毒", rounds=600), note="毒箭：豁免差 5 点以上就睡过去，挨打或者被摇醒为止。"), xp=50,
        skills={"perception": 2, "stealth": 4}, note="一天一次：黑暗术、妖火。阳光下攻击有劣势。"),
    foe("兽人", "类人", 13, 15, (16, 12, 16, 7, 11, 10), hit("巨斧", 5, "1d12+3", "挥砍"), hit("标枪", 5, "1d6+3", "穿刺", reach=_THROWN), xp=100,
        skills={"intimidation": 2}, note="附赠动作可以朝敌人多移动一倍。"),
    foe("大地精", "类人", 18, 11, (13, 12, 12, 10, 10, 9), hit("长剑", 3, "1d8+1", "挥砍"), shot("长弓", 3, "1d8+1", "穿刺", "150/600 尺"), xp=100, gang="2d6",
        note="身边有同伴时，每轮一次多 2d6 伤害。"),
    foe("豺狼人", "类人", 15, 22, (14, 12, 11, 6, 10, 7), hit("矛", 4, "1d6+2", "穿刺", reach=_SPEAR), hit("啃咬", 4, "1d4+2", "穿刺"), shot("长弓", 3, "1d8+1", "穿刺", "150/600 尺"), xp=100,
        note="近战打倒一个以后，附赠动作可以走半速再咬一口。"),
    foe("蜥蜴人", "类人", 15, 22, (15, 10, 13, 7, 12, 7), hit("重木棒", 4, "1d6+2", "钝击"), hit("啃咬", 4, "1d6+2", "穿刺"), hit("标枪", 4, "1d6+2", "穿刺", reach=_THROWN), xp=100,
        combo=("重木棒", "啃咬"), skills={"perception": 3, "stealth": 4, "survival": 5}, note="游泳速度 30 尺，能憋气 15 分钟。"),
    foe("沙华鱼人", "类人", 12, 22, (13, 11, 12, 12, 13, 9), hit("矛", 3, "1d6+1", "穿刺", reach=_SPEAR), hit("啃咬", 3, "1d4+1", "穿刺"), hit("爪", 3, "1d4+1", "挥砍"), xp=100,
        combo=("啃咬", "矛"), skills={"perception": 5}, note="打受了伤的人有优势。游泳速度 40 尺，能和鲨鱼说话。"),
    foe("熊地精", "类人", 16, 27, (15, 14, 13, 8, 11, 9), hit("晨星", 4, "2d8+2", "穿刺", note="第一轮打没防备的人，多 2d6。"), hit("标枪", 4, "2d6+2", "穿刺", reach=_THROWN), xp=200,
        skills={"stealth": 6, "survival": 2}),
    foe("灰矮人", "类人", 16, 26, (14, 11, 14, 11, 10, 9), hit("战镐", 4, "1d8+2", "穿刺", note="变大以后是 2d8+2。"), hit("标枪", 4, "1d6+2", "穿刺", reach=_THROWN), xp=200, speed=25,
        halves=("毒素",), note="一场一次：变大一分钟，力量武器伤害骰加倍；或者隐形。阳光下攻击有劣势。"),
    foe("鹰身女妖", "怪兽", 11, 38, (12, 13, 12, 7, 10, 13), hit("爪", 3, "2d4+1", "挥砍"), hit("木棒", 3, "1d4+1", "钝击"),
        burst("魅歌", "wis", 11, reach="300 尺", condition="魅惑", again=True, note="被迷住的人失能，只能朝它走过去。挨打或者走近危险时再豁免一次。"), xp=200, speed=20,
        combo=("爪", "木棒"), note="飞行 40 尺。"),
    foe("半人马", "怪兽", 12, 45, (18, 14, 14, 9, 13, 11), hit("长枪", 6, "1d10+4", "穿刺", reach="10 尺", note="直冲 30 尺以后命中，多 3d6。"), hit("蹄子", 6, "2d6+4", "钝击"),
        shot("长弓", 4, "1d8+2", "穿刺", "150/600 尺"), xp=450, speed=50, combo=("长枪", "蹄子"), skills={"athletics": 6, "perception": 3, "survival": 3}),
    foe("牛头人", "怪兽", 14, 76, (18, 11, 16, 6, 16, 9), hit("巨斧", 6, "2d12+4", "挥砍"), hit("顶", 6, "2d8+4", "穿刺", **venom("str", 14, condition="倒地"), note="直冲 10 尺以后多 2d8，还会顶开 10 尺。"),
        xp=700, speed=40, skills={"perception": 7}, note="可以豁出去打：这一轮攻击有优势，别人打它也有优势。走过的迷宫不会忘。"),
)

_BEASTS = (
    foe("老鼠", "野兽", 10, 1, (2, 11, 9, 2, 10, 4), hit("啃咬", 0, "1", "穿刺"), xp=10, speed=20),
    foe("猫", "野兽", 12, 2, (3, 15, 10, 3, 12, 7), hit("爪", 0, "1", "挥砍"), xp=10, speed=40, skills={"perception": 3, "stealth": 4}, note="攀爬 30 尺。"),
    foe("鹰", "野兽", 13, 1, (5, 16, 8, 2, 14, 6), hit("利爪", 5, "1", "挥砍"), xp=10, speed=10, skills={"perception": 4}, note="飞行 60 尺。"),
    foe("猫头鹰", "野兽", 11, 1, (3, 13, 8, 2, 12, 7), hit("利爪", 3, "1", "挥砍"), xp=10, speed=5, skills={"perception": 3, "stealth": 3}, note="飞行 60 尺，飞走不会挨借机攻击。", flyby=True),
    foe("巨鼠", "野兽", 12, 7, (7, 15, 11, 2, 10, 4), hit("啃咬", 4, "1d4+2", "穿刺"), xp=25, pack=True),
    foe("血鹰", "野兽", 12, 7, (6, 14, 10, 3, 14, 5), hit("喙", 4, "1d4+2", "穿刺"), xp=25, speed=10, pack=True, skills={"perception": 4}, note="飞行 60 尺。"),
    foe("毒蛇", "野兽", 13, 2, (2, 16, 11, 1, 10, 3), hit("毒牙", 5, "1", "穿刺", **venom("con", 10, "2d4", half=True)), xp=25, note="游泳 30 尺。"),
    foe("巨蟹", "野兽", 15, 13, (13, 15, 11, 1, 9, 3), hit("钳子", 3, "1d6+1", "钝击", condition="被擒抱", dc=11), xp=25, skills={"stealth": 4}, note="两只钳子，各夹一个。游泳 30 尺。"),
    foe("獒犬", "野兽", 12, 5, (13, 14, 12, 3, 12, 7), hit("撕咬", 3, "1d6+1", "穿刺", **venom("str", 11, condition="倒地")), xp=25, speed=40, skills={"perception": 3}),
    foe("矮种马", "野兽", 10, 11, (15, 10, 13, 2, 11, 7), hit("蹄子", 4, "2d4+2", "钝击"), xp=25, speed=40),
    foe("驮骡", "野兽", 10, 11, (14, 10, 13, 2, 10, 5), hit("蹄子", 2, "1d4+2", "钝击"), xp=25, speed=40, note="负重按大一号算，不容易被绊倒。"),
    foe("骑乘马", "野兽", 10, 13, (16, 10, 12, 2, 11, 7), hit("蹄子", 5, "2d4+3", "钝击"), xp=50, speed=60),
    foe("狼", "野兽", 13, 11, (12, 15, 12, 3, 12, 6), hit("撕咬", 4, "2d4+2", "穿刺", **venom("str", 11, condition="倒地")), xp=50, speed=40, pack=True,
        skills={"perception": 3, "stealth": 4}),
    foe("巨蛙", "野兽", 11, 18, (12, 13, 11, 2, 10, 3), hit("咬", 3, "1d6+1", "穿刺", condition="被擒抱", dc=11, note="已经咬住一个的时候，可以把它吞下去。"), xp=50,
        skills={"perception": 2, "stealth": 3}, note="会游泳，跳得远。"),
    foe("黑豹", "野兽", 12, 13, (14, 15, 10, 3, 14, 7), hit("撕咬", 4, "1d6+2", "穿刺"), hit("爪", 4, "1d4+2", "挥砍", note="直冲 20 尺以后命中，DC 12 力量豁免，失败就倒地，还能再咬一口。"), xp=50, speed=50,
        skills={"perception": 4, "stealth": 6}, note="攀爬 40 尺。"),
    foe("野猪", "野兽", 11, 11, (13, 11, 12, 2, 9, 5), hit("獠牙", 3, "1d6+1", "挥砍", note="直冲 20 尺以后多 1d6，DC 11 力量豁免，失败就倒地。"), xp=50, speed=40,
        note="休息一次之前，一次伤害不超过 7 点又让它降到 0，就剩 1 点。"),
    foe("巨型蝙蝠", "野兽", 13, 22, (15, 16, 11, 2, 12, 6), hit("啃咬", 4, "1d6+2", "穿刺"), xp=50, speed=10, note="飞行 60 尺，不用眼睛也知道周围有什么。"),
    foe("巨型猫头鹰", "野兽", 12, 19, (13, 15, 12, 8, 13, 10), hit("利爪", 3, "2d6+1", "挥砍"), xp=50, speed=5, skills={"perception": 5, "stealth": 4}, note="飞行 60 尺，飞走不会挨借机攻击。", flyby=True),
    foe("巨狼蛛", "野兽", 13, 11, (12, 16, 13, 3, 12, 4), hit("毒牙", 3, "1d6+1", "穿刺", **venom("con", 11, "2d6", half=True)), xp=50, speed=40, skills={"perception": 3, "stealth": 7}),
    foe("巨蜈蚣", "野兽", 13, 4, (5, 14, 12, 1, 7, 3), hit("毒牙", 4, "1d4+2", "穿刺", **venom("con", 11, "3d6")), xp=50, note="被毒倒的人不会死，昏过去一小时。"),
    foe("巨毒蛇", "野兽", 14, 11, (10, 18, 13, 2, 10, 3), hit("毒牙", 6, "1d4+4", "穿刺", reach="10 尺", **venom("con", 11, "3d6", half=True)), xp=50, skills={"perception": 2}, note="游泳 30 尺。"),
    foe("蟒蛇", "野兽", 12, 13, (15, 14, 12, 1, 10, 3), hit("撕咬", 4, "1d6+2", "穿刺"), hit("缠绕", 4, "1d8+2", "钝击", condition="束缚", dc=14), xp=50, note="缠住一个的时候不能再缠别人。"),
    foe("驼鹿", "野兽", 10, 13, (16, 10, 12, 2, 10, 6), hit("鹿角", 5, "1d6+3", "钝击", note="直冲 20 尺以后多 2d6，DC 13 力量豁免，失败就倒地。"), hit("蹄子", 5, "2d4+3", "钝击", note="只能踩倒地的。"), xp=50, speed=50),
    foe("鼠群", "野兽", 10, 24, (9, 11, 9, 2, 10, 3), hit("啃咬", 2, "2d6", "穿刺", note="生命剩一半以下时只有 1d6。"), xp=50, halves=_BLOWS, unmoved=_SWARM, note="一大群，可以钻进别人站的地方。不能恢复生命。"),
    foe("蝙蝠群", "野兽", 12, 22, (5, 15, 10, 2, 12, 4), hit("啃咬", 4, "2d4", "穿刺", note="生命剩一半以下时只有 1d4。"), xp=50, halves=_BLOWS, unmoved=_SWARM, note="飞行 30 尺。不能恢复生命。"),
    foe("虫群", "野兽", 12, 22, (3, 13, 10, 1, 7, 1), hit("啃咬", 3, "4d4", "穿刺", note="生命剩一半以下时只有 2d4。"), xp=100, speed=20, halves=_BLOWS, unmoved=_SWARM, note="攀爬 20 尺。不能恢复生命。"),
    foe("黑熊", "野兽", 11, 19, (15, 10, 14, 2, 12, 7), hit("撕咬", 3, "1d6+2", "穿刺"), hit("爪", 3, "2d4+2", "挥砍"), xp=100, speed=40, combo=("撕咬", "爪"), skills={"perception": 3}, note="攀爬 30 尺。"),
    foe("战马", "野兽", 11, 19, (18, 12, 13, 2, 12, 7), hit("蹄子", 6, "2d6+4", "钝击", note="直冲 20 尺以后命中，DC 14 力量豁免，失败就倒地，还能再踩一下。"), xp=100, speed=60),
    foe("猿猴", "野兽", 12, 19, (16, 14, 14, 6, 12, 7), hit("拳头", 5, "1d6+3", "钝击"), shot("石头", 5, "1d6+3", "钝击", "25/50 尺"), xp=100, combo=("拳头", "拳头"),
        skills={"athletics": 5, "perception": 3}, note="攀爬 30 尺。"),
    foe("鳄鱼", "野兽", 12, 19, (15, 10, 13, 2, 10, 5), hit("撕咬", 4, "1d10+2", "穿刺", condition="束缚", dc=12), xp=100, speed=20, skills={"stealth": 2}, note="游泳 30 尺。咬住一个的时候不能咬别人。"),
    foe("棕熊", "野兽", 11, 34, (19, 10, 16, 2, 13, 7), hit("撕咬", 5, "1d8+4", "穿刺"), hit("爪", 5, "2d6+4", "挥砍"), xp=200, speed=40, combo=("撕咬", "爪"), skills={"perception": 3}, note="攀爬 30 尺。"),
    foe("恐狼", "野兽", 14, 37, (17, 15, 15, 3, 12, 7), hit("撕咬", 5, "2d6+3", "穿刺", **venom("str", 13, condition="倒地")), xp=200, speed=50, pack=True, skills={"perception": 3, "stealth": 4}),
    foe("狮子", "野兽", 12, 26, (17, 15, 13, 3, 12, 8), hit("撕咬", 5, "1d8+3", "穿刺"), hit("爪", 5, "1d6+3", "挥砍", note="直冲 20 尺以后命中，DC 13 力量豁免，失败就倒地，还能再咬一口。"), xp=200, speed=50, pack=True,
        skills={"perception": 3, "stealth": 6}),
    foe("老虎", "野兽", 12, 37, (17, 15, 14, 3, 12, 8), hit("撕咬", 5, "1d10+3", "穿刺"), hit("爪", 5, "1d8+3", "挥砍", note="直冲 20 尺以后命中，DC 13 力量豁免，失败就倒地，还能再咬一口。"), xp=200, speed=40,
        skills={"perception": 3, "stealth": 6}),
    foe("巨鹰", "野兽", 13, 26, (16, 17, 13, 8, 14, 10), hit("喙", 5, "1d6+3", "穿刺"), hit("利爪", 5, "2d6+3", "挥砍"), xp=200, speed=10, combo=("喙", "利爪"), skills={"perception": 4}, note="飞行 80 尺。"),
    foe("巨蜘蛛", "野兽", 14, 26, (14, 16, 12, 2, 11, 4), hit("毒牙", 5, "1d8+3", "穿刺", **venom("con", 11, "2d8", half=True)),
        shot("喷网", 5, "", "", "30/60 尺", condition="束缚", dc=12, recharge=5), xp=200, skills={"stealth": 7}, note="在墙上天花板上都能走。"),
    foe("巨蟾蜍", "野兽", 11, 39, (15, 13, 13, 2, 10, 3), hit("咬", 4, "1d10+2", "穿刺", also="1d10", also_kind="毒素", condition="被擒抱", dc=13, note="已经咬住一个的时候，可以把它吞下去。"), xp=200, speed=20, note="游泳 40 尺。"),
    foe("巨鬣狗", "野兽", 12, 45, (16, 14, 14, 2, 12, 7), hit("撕咬", 5, "2d6+3", "穿刺"), xp=200, speed=50, skills={"perception": 3}, note="打倒一个以后，附赠动作可以走半速再咬一口。"),
    foe("北极熊", "野兽", 12, 42, (20, 10, 16, 2, 13, 7), hit("撕咬", 7, "1d8+5", "穿刺"), hit("爪", 7, "2d6+5", "挥砍"), xp=450, speed=40, combo=("撕咬", "爪"), skills={"perception": 3}, note="游泳 30 尺。"),
    foe("巨型野猪", "野兽", 12, 42, (17, 10, 16, 2, 7, 5), hit("獠牙", 5, "2d6+3", "挥砍", note="直冲 20 尺以后多 2d6，DC 13 力量豁免，失败就倒地。"), xp=450, speed=40,
        note="休息一次之前，一次伤害不超过 10 点又让它降到 0，就剩 1 点。"),
    foe("巨蟒", "野兽", 12, 60, (19, 14, 12, 1, 10, 3), hit("撕咬", 6, "2d6+4", "穿刺", reach="10 尺"), hit("缠绕", 6, "2d8+4", "钝击", condition="束缚", dc=16), xp=450, skills={"perception": 2}, note="游泳 30 尺。"),
    foe("巨蝎", "野兽", 15, 52, (15, 13, 15, 1, 9, 3), hit("钳子", 4, "1d8+2", "钝击", condition="被擒抱", dc=12), hit("尾刺", 4, "1d10+2", "穿刺", **venom("con", 12, "4d10", half=True)), xp=700, speed=40,
        combo=("钳子", "钳子", "尾刺")),
    foe("大象", "野兽", 12, 76, (22, 9, 17, 3, 11, 6), hit("象牙", 8, "3d8+6", "穿刺", note="直冲 20 尺以后命中，DC 12 力量豁免，失败就倒地，还能再踩一下。"), hit("踩", 8, "3d10+6", "钝击", note="只能踩倒地的。"), xp=1100, speed=40),
    foe("巨猿", "野兽", 12, 157, (23, 14, 18, 7, 12, 7), hit("拳头", 9, "3d10+6", "钝击", reach="10 尺"), shot("巨石", 9, "7d6+6", "钝击", "50/100 尺"), xp=2900, speed=40, combo=("拳头", "拳头"),
        skills={"athletics": 9, "perception": 4}, note="攀爬 40 尺。"),
)

_DEAD = (
    foe("骷髅", "不死", 13, 13, (10, 14, 15, 6, 8, 5), hit("短剑", 4, "1d6+2", "穿刺"), shot("短弓", 4, "1d6+2", "穿刺", "80/320 尺"), xp=50, **_UNDEAD, doubles=("钝击",), note="不会累，不会中毒。"),
    foe("僵尸", "不死", 8, 22, (13, 6, 16, 3, 6, 5), hit("重拳", 3, "1d6+1", "钝击"), xp=50, speed=20, **_UNDEAD, saves={"wis": 0}, tough=True,
        note="降到 0 时自己做体质豁免，成功就剩 1 点。光耀伤害和重击不能豁免。"),
    foe("暗影", "不死", 12, 16, (6, 14, 13, 6, 10, 8), hit("吸取力量", 4, "2d6+2", "黯蚀", note="目标的力量少 1d4，休息以后恢复，降到 0 就死。"), xp=100, speed=40, skills={"stealth": 4},
        halves=_BODILESS, ignores=("黯蚀", "毒素"), doubles=("光耀",), unmoved=("恐慌", *_NO_BODY), plain="half", bodiless=True, note="附赠动作可以在暗处躲起来。阳光下攻击和检定有劣势。"),
    foe("食尸鬼", "不死", 12, 22, (13, 15, 10, 7, 10, 6), hit("利爪", 4, "2d4+2", "挥砍", **venom("con", 10, condition="麻痹", again=True), note="精灵不会被麻痹。"), hit("咬", 2, "2d6+2", "穿刺"), xp=200,
        ignores=("毒素",), unmoved=("中毒", "魅惑")),
    foe("幽影", "不死", 12, 22, (1, 14, 11, 10, 10, 11), hit("吸取生命", 4, "3d6", "黯蚀", note="DC 10 体质豁免，失败时生命上限也少这么多，长休后恢复。"), xp=200, speed=50,
        halves=_BODILESS, ignores=("黯蚀", "毒素"), unmoved=("魅惑", "昏迷", *_NO_BODY), plain="half", bodiless=True, note="飞着走，能穿过墙和人。"),
    foe("食人魔僵尸", "不死", 8, 85, (19, 6, 18, 3, 6, 5), hit("晨星", 6, "2d8+4", "钝击"), xp=450, **_UNDEAD, saves={"wis": 0}, tough=True, note="降到 0 时自己做体质豁免，成功就剩 1 点。"),
    foe("妖鬼", "不死", 13, 36, (16, 17, 10, 11, 10, 8), hit("利爪", 5, "2d6+3", "挥砍", **venom("con", 10, condition="麻痹", again=True)), hit("咬", 3, "2d8+3", "穿刺"),
        burst("恶臭", "con", 10, reach="身边 5 尺", condition="中毒", rounds=1), xp=450, halves=("黯蚀",), ignores=("毒素",), unmoved=("中毒", "魅惑"), note="自己和 30 尺内的食尸鬼不容易被驱散。"),
    foe("鬼火", "不死", 19, 22, (1, 28, 10, 13, 14, 11), hit("电击", 4, "2d8", "闪电"), xp=450, speed=50, halves=("强酸", "冷冻", "火焰", "黯蚀", "雷鸣"), ignores=("闪电", "毒素"),
        unmoved=("昏迷", *_NO_BODY), plain="half", bodiless=True, note="飞着走。附赠动作可以吸走濒死的人的命（DC 10 体质豁免），自己恢复 3d6。能隐形。"),
    foe("牛头人骷髅", "不死", 12, 67, (18, 11, 15, 6, 8, 5), hit("巨斧", 6, "2d12+4", "挥砍"), hit("顶", 6, "2d8+4", "穿刺", **venom("str", 14, condition="倒地"), note="直冲 10 尺以后多 2d8。"), xp=450, speed=40, **_UNDEAD, doubles=("钝击",)),
    foe("尸妖", "不死", 14, 45, (15, 14, 16, 10, 13, 15), hit("长剑", 4, "1d8+2", "挥砍"), hit("吸取生命", 4, "1d6+2", "黯蚀", note="DC 13 体质豁免，失败时生命上限也少这么多。死在它手里的人会变成僵尸。"),
        shot("长弓", 4, "1d8+2", "穿刺", "150/600 尺"), xp=700, combo=("长剑", "长剑"), halves=("黯蚀",), ignores=("毒素",), unmoved=("中毒",), plain="half", silver=True, skills={"perception": 3, "stealth": 4}),
    foe("木乃伊", "不死", 11, 58, (16, 8, 15, 6, 10, 12), hit("腐烂之拳", 5, "2d6+3", "钝击", also="3d6", also_kind="黯蚀", note="DC 12 体质豁免，失败就染上木乃伊腐病，不能恢复生命，要解除诅咒。"),
        burst("恐怖凝视", "wis", 11, reach="60 尺", condition="恐慌", rounds=1, note="差 5 点以上就麻痹。"), xp=700, speed=20, saves={"wis": 2}, ignores=("黯蚀", "毒素"), doubles=("火焰",),
        unmoved=("魅惑", "恐慌", "麻痹", "中毒"), plain="half"),
    foe("幽灵", "不死", 11, 45, (7, 13, 10, 10, 12, 17), hit("枯萎之触", 5, "4d6+3", "黯蚀"), burst("可怖形貌", "wis", 13, reach="60 尺", condition="恐慌", again=True, note="差 5 点以上会老 1d4×10 岁。"),
        burst("附身", "cha", 13, reach="5 尺", condition="失能", recharge=6, note="它钻进这个人的身体，身体归它用。"), xp=1100, speed=40,
        halves=("强酸", "火焰", "闪电", "雷鸣"), ignores=("冷冻", "黯蚀", "毒素"), unmoved=("魅惑", "恐慌", *_NO_BODY), plain="half", bodiless=True, note="飞着走，能穿过墙和人，能躲进灵界。"),
    foe("怨灵", "不死", 13, 67, (6, 16, 16, 12, 14, 15), hit("吸取生命", 6, "4d8+3", "黯蚀", note="DC 14 体质豁免，失败时生命上限也少这么多。能把刚死的人变成幽影。"), xp=1800, speed=60,
        halves=_BODILESS, ignores=("黯蚀", "毒素"), unmoved=("魅惑", *_NO_BODY), plain="half", bodiless=True, note="飞着走，能穿过墙和人。阳光下攻击有劣势。"),
    foe("吸血鬼衍体", "不死", 15, 82, (16, 16, 16, 11, 10, 12), hit("爪", 6, "2d4+3", "挥砍", note="也可以不造成伤害，改成擒抱（挣脱 DC 13）。"),
        hit("吸血", 6, "1d6+3", "穿刺", also="2d6", also_kind="黯蚀", note="只能咬被抓住或者动不了的人。目标的生命上限少掉黯蚀的部分，它恢复那么多。"), xp=1800, combo=("爪", "吸血"), saves={"dex": 6, "wis": 3},
        skills={"perception": 3, "stealth": 6}, halves=("黯蚀",), plain="half", regrows=10, burns=("光耀",), note="在墙上天花板上都能走。没有邀请进不了屋子，怕阳光和流水。"),
    foe("吸血鬼", "不死", 16, 144, (18, 18, 18, 17, 15, 18), hit("徒手", 9, "1d8+4", "钝击", note="也可以不造成伤害，改成擒抱（挣脱 DC 18）。"),
        hit("吸血", 9, "1d6+4", "穿刺", also="3d6", also_kind="黯蚀", note="只能咬被抓住或者动不了的人。目标的生命上限少掉黯蚀的部分，它恢复那么多。"),
        burst("魅惑凝视", "wis", 17, reach="30 尺", condition="魅惑", rounds=600), xp=10000, combo=("徒手", "吸血"), saves={"dex": 9, "wis": 7, "cha": 9}, skills={"perception": 7, "stealth": 9},
        halves=("黯蚀",), plain="half", regrows=20, burns=("光耀",), note="一天三次，豁免失败可以改成成功。别人的回合结束时可以走一段、打一拳，咬人算两次，一轮三次。能变成蝙蝠和雾。"),
)

_ODD = (
    foe("吸血蚊蝠", "怪兽", 14, 2, (4, 16, 11, 2, 8, 6), hit("吸血", 5, "1d4+3", "穿刺", note="叮在身上，它每轮开始再吸 1d4+3。拔下来要一个动作。"), xp=25, speed=10, note="飞行 40 尺，吸够 10 点就飞走。"),
    foe("石化鸡蛇", "怪兽", 11, 27, (6, 12, 12, 2, 13, 5), hit("啄", 3, "1d4+1", "穿刺", **venom("con", 11, condition="束缚", again=True), note="身体开始变硬：下一次豁免也没过，就石化一天。"), xp=100, speed=20, note="飞行 40 尺。"),
    foe("锈蚀怪", "怪兽", 14, 27, (13, 12, 13, 2, 13, 6), hit("啃咬", 3, "1d8+1", "穿刺"), burst("触须", "dex", 11, reach="5 尺", note="碰到的铁器护甲或武器 -1，到 -5 就坏了。"), xp=100, speed=40, note="用铁武器打它，武器会生锈。"),
    foe("座狼", "怪兽", 13, 26, (16, 13, 13, 7, 11, 8), hit("撕咬", 5, "2d6+3", "穿刺", **venom("str", 13, condition="倒地")), xp=100, speed=50, skills={"perception": 4}),
    foe("死亡犬", "怪兽", 12, 39, (15, 14, 14, 3, 13, 6), hit("撕咬", 4, "1d6+2", "穿刺", **venom("con", 12, condition="中毒", rounds=600), note="染上病，每天再豁免一次。"), xp=200, speed=40, combo=("撕咬", "撕咬"),
        skills={"perception": 5, "stealth": 4}),
    foe("骏鹰", "怪兽", 11, 19, (17, 13, 13, 2, 12, 8), hit("喙", 5, "1d10+3", "穿刺"), hit("爪", 5, "2d6+3", "挥砍"), xp=200, speed=40, combo=("喙", "爪"), skills={"perception": 5}, note="飞行 60 尺，能骑。"),
    foe("狮鹫", "怪兽", 12, 59, (18, 15, 16, 2, 13, 8), hit("喙", 6, "1d8+4", "穿刺"), hit("爪", 6, "2d6+4", "挥砍"), xp=450, combo=("喙", "爪"), skills={"perception": 5}, note="飞行 80 尺，能骑。"),
    foe("蛛人", "怪兽", 13, 44, (14, 15, 13, 7, 12, 8), hit("毒牙", 4, "1d8+2", "穿刺", also="1d8", also_kind="毒素", **venom("con", 11, condition="中毒", again=True)), hit("爪", 4, "2d4+2", "挥砍"),
        shot("喷网", 4, "", "", "30/60 尺", condition="束缚", dc=11, recharge=5), xp=450, combo=("毒牙", "爪"), skills={"perception": 3, "stealth": 4, "survival": 3}, note="在墙上天花板上都能走。"),
    foe("拟形怪", "怪兽", 12, 58, (17, 12, 15, 5, 13, 8), hit("伪足", 5, "1d8+3", "钝击", condition="被擒抱", dc=13, note="粘住了，打粘住的人有优势。"), hit("啃咬", 5, "1d8+3", "穿刺", also="1d8", also_kind="强酸"), xp=450, speed=15,
        ignores=("强酸",), unmoved=("倒地",), skills={"stealth": 5}, note="不动的时候和普通箱子、门一模一样。"),
    foe("掘地虫", "怪兽", 14, 39, (17, 11, 13, 1, 13, 6), hit("撕咬", 5, "2d6+3", "挥砍", also="1d6", also_kind="强酸", condition="被擒抱", dc=13),
        burst("酸液喷射", "dex", 13, "3d6", "强酸", reach="30 尺直线", recharge=6, note="咬着人的时候不能喷。"), xp=450, note="掘地 10 尺。"),
    foe("枭熊", "怪兽", 13, 59, (20, 12, 17, 3, 12, 7), hit("喙", 7, "1d10+5", "穿刺"), hit("爪", 7, "2d8+5", "挥砍"), xp=700, speed=40, combo=("喙", "爪"), skills={"perception": 3}),
    foe("寒冬狼", "怪兽", 13, 75, (18, 13, 14, 7, 12, 8), hit("撕咬", 6, "2d6+4", "穿刺", **venom("str", 14, condition="倒地")), burst("寒息", "dex", 12, "4d8", "冷冻", reach="15 尺锥形", recharge=5), xp=700, speed=50, pack=True,
        ignores=("冷冻",), skills={"perception": 5, "stealth": 3}),
    foe("相位蜘蛛", "怪兽", 13, 32, (15, 15, 12, 6, 10, 6), hit("毒牙", 4, "1d10+2", "穿刺", **venom("con", 11, "4d8", half=True)), xp=700, skills={"stealth": 6}, note="附赠动作可以躲进灵界，或者从里面出来。"),
    foe("石化蜥蜴", "怪兽", 12, 52, (16, 8, 15, 2, 8, 7), hit("撕咬", 5, "2d6+3", "穿刺", also="2d6", also_kind="毒素"),
        burst("石化凝视", "con", 12, reach="30 尺", condition="束缚", again=True, note="在它附近开始一轮又看着它的人豁免。下一次也没过就石化。可以不看它：打它有劣势。"), xp=700, speed=20),
    foe("蝎尾狮", "怪兽", 14, 68, (17, 16, 17, 7, 12, 8), hit("撕咬", 5, "1d8+3", "穿刺"), hit("爪", 5, "1d6+3", "挥砍"), shot("尾刺", 5, "1d8+3", "穿刺", "100/200 尺", note="一共 24 根，长休后长回来。"), xp=700,
        combo=("撕咬", "爪", "爪"), note="飞行 50 尺。在天上时一次动作射三根尾刺。"),
    foe("变形怪", "怪兽", 14, 52, (11, 18, 14, 11, 12, 14), hit("重击", 6, "1d6+4", "钝击", note="第一轮打没防备的人，多 3d6。"), xp=700, combo=("重击", "重击"), unmoved=("魅惑",), skills={"deception": 6, "insight": 3},
        note="能变成见过的任何人，能读表面的想法。"),
    foe("狼人", "类人", 12, 58, (15, 13, 14, 10, 11, 10), hit("撕咬", 4, "1d8+2", "穿刺", note="对方是人类时 DC 12 体质豁免，失败就染上狼人诅咒。"), hit("利爪", 4, "2d4+2", "挥砍"), hit("矛", 4, "1d6+2", "穿刺", reach=_SPEAR), xp=700,
        combo=("撕咬", "利爪"), plain="none", silver=True, skills={"perception": 4}, note="普通武器伤不了它，要用银的或者魔法的。"),
    foe("鼠人", "类人", 12, 33, (10, 15, 12, 11, 10, 8), hit("啃咬", 4, "1d4+2", "穿刺", note="对方是人类时 DC 11 体质豁免，失败就染上鼠人诅咒。"), hit("短剑", 4, "1d6+2", "穿刺"), shot("手弩", 4, "1d6+2", "穿刺", "30/120 尺"), xp=450,
        combo=("短剑", "啃咬"), plain="none", silver=True, skills={"perception": 2, "stealth": 4}, note="普通武器伤不了它，要用银的或者魔法的。"),
    foe("美杜莎", "怪兽", 15, 127, (10, 15, 16, 12, 13, 15), hit("蛇发", 5, "1d4+2", "穿刺", also="4d6", also_kind="毒素"), hit("短剑", 5, "1d6+2", "穿刺"), shot("长弓", 5, "1d8+2", "穿刺", "150/600 尺", also="2d6", also_kind="毒素"),
        burst("石化凝视", "con", 14, reach="30 尺", condition="束缚", again=True, note="差 5 点以上立刻石化；下一次也没过就石化。照镜子她自己也要豁免。"), xp=2300, combo=("蛇发", "短剑", "短剑"),
        skills={"deception": 5, "insight": 4, "perception": 4, "stealth": 5}),
    foe("掘地鲨", "怪兽", 17, 94, (19, 11, 21, 2, 10, 5), hit("撕咬", 7, "4d12+4", "穿刺"), burst("致命跳跃", "dex", 16, "6d6+8", "钝击", reach="落地的地方", condition="倒地"), xp=1800, speed=40, skills={"perception": 6}, note="掘地 40 尺。"),
    foe("奇美拉", "怪兽", 14, 114, (19, 11, 19, 3, 14, 10), hit("撕咬", 7, "2d6+4", "穿刺"), hit("羊角", 7, "1d12+4", "钝击"), hit("爪", 7, "2d6+4", "挥砍"), burst("火息", "dex", 15, "7d8", "火焰", reach="15 尺锥形", recharge=5), xp=2300,
        combo=("撕咬", "羊角", "爪"), skills={"perception": 8}, note="飞行 60 尺。"),
    foe("九头蛇", "怪兽", 15, 172, (20, 12, 20, 2, 10, 7), hit("撕咬", 8, "1d10+5", "穿刺", reach="10 尺"), xp=3900, combo=("撕咬",) * 5, skills={"perception": 6},
        note="有几个头就咬几口，这里按五个头算。一轮受到 25 点伤害就掉一个头，没用火烧的话，下一轮长出两个，恢复 20 点。"),
    foe("凝胶怪", "泥怪", 6, 84, (14, 3, 20, 1, 6, 1), hit("伪足", 4, "3d6", "强酸"), burst("吞没", "dex", 12, "3d6", "强酸", half=False, condition="束缚", note="被裹在里面，每轮开始受 6d6 强酸伤害，DC 12 力量检定可以出来。"), xp=450, speed=15,
        unmoved=_OOZE, note="透明的，DC 15 察觉才看得见。"),
    foe("灰泥怪", "泥怪", 8, 22, (12, 6, 16, 1, 6, 2), hit("伪足", 3, "1d6+1", "钝击", also="2d6", also_kind="强酸", note="没有魔法的金属护甲会被腐蚀，护甲 -1。"), xp=100, speed=10, halves=("强酸", "冷冻", "火焰"), unmoved=_OOZE, skills={"stealth": 2},
        note="不动的时候像一滩水。用金属武器打它，武器会 -1。"),
    foe("赭冻怪", "泥怪", 8, 45, (15, 6, 14, 2, 6, 1), hit("伪足", 4, "2d6+2", "钝击", also="1d6", also_kind="强酸"), xp=450, speed=10, halves=("强酸",), ignores=("闪电", "挥砍"), unmoved=_OOZE,
        note="被闪电或挥砍打到会分成两个，生命各一半（至少要有 10 点）。"),
    foe("黑布丁怪", "泥怪", 7, 85, (16, 5, 16, 1, 6, 1), hit("伪足", 5, "1d6+3", "钝击", also="4d8", also_kind="强酸", note="没有魔法的护甲 -1。"), xp=1100, speed=20, ignores=("强酸", "冷冻", "闪电", "挥砍"), unmoved=_OOZE,
        note="碰到它的武器会 -1。被闪电或挥砍打到会分成两个。"),
    foe("活化盔甲", "构装", 18, 33, (14, 11, 13, 1, 3, 1), hit("重击", 4, "1d6+2", "钝击"), xp=200, speed=25, combo=("重击", "重击"), ignores=("毒素", "心灵"), unmoved=("目盲", "耳聋", *_MADE), note="不动的时候就是一套盔甲。"),
    foe("飞剑", "构装", 17, 17, (12, 15, 11, 1, 5, 1), hit("剑刃", 3, "1d8+1", "挥砍"), xp=50, speed=50, saves={"dex": 4}, ignores=("毒素", "心灵"), unmoved=("目盲", "耳聋", *_MADE), note="飞着走。不动的时候就是一把剑。"),
    foe("绞杀毯", "构装", 12, 33, (17, 14, 10, 1, 3, 1), hit("裹住", 5, "2d6+3", "钝击", condition="束缚", dc=13, note="裹住以后每轮开始再受这么多。打它的伤害有一半落在被裹住的人身上。"), xp=450, speed=10, ignores=("毒素", "心灵"),
        unmoved=("目盲", "耳聋", *_MADE), note="不动的时候就是一块地毯。"),
    foe("石像鬼", "元素", 15, 52, (15, 11, 16, 6, 11, 7), hit("啃咬", 4, "1d6+2", "穿刺"), hit("爪", 4, "1d6+2", "挥砍"), xp=450, combo=("啃咬", "爪"), ignores=("毒素",), unmoved=("石化", "中毒"), plain="half", note="飞行 60 尺。不动的时候就是一座石像。"),
    foe("血肉魔像", "构装", 9, 93, (19, 9, 18, 6, 10, 5), hit("重击", 7, "2d8+4", "钝击"), xp=1800, combo=("重击", "重击"), ignores=("闪电", "毒素"), unmoved=_MADE, plain="none", magic_proof=True,
        note="闪电会让它恢复生命。怕火：被烧到以后，下一轮攻击和检定有劣势。生命剩 40 以下可能发狂。"),
    foe("石魔像", "构装", 17, 178, (22, 9, 20, 3, 11, 1), hit("重击", 10, "3d8+6", "钝击"), burst("迟缓", "wis", 17, reach="10 尺", condition="减速", again=True, recharge=5), xp=5900, combo=("重击", "重击"), ignores=("毒素", "心灵"),
        unmoved=_MADE, plain="none", magic_proof=True),
)

_WILD = (
    foe("活化灌木", "植物", 9, 10, (3, 8, 11, 10, 10, 6), hit("抽打", 1, "1d4-1", "挥砍"), xp=10, speed=20, halves=("穿刺",), doubles=("火焰",), note="不动的时候就是一丛灌木。"),
    foe("紫菌", "植物", 5, 18, (3, 1, 10, 1, 3, 1), hit("腐烂之触", 2, "1d8", "黯蚀", reach="10 尺", note="一次动作碰 1d4 下。"), xp=50, speed=5, unmoved=("目盲", "耳聋", "恐慌")),
    foe("活化树", "植物", 13, 59, (19, 6, 15, 10, 10, 7), hit("重击", 6, "3d6+4", "钝击", reach="10 尺"), xp=450, speed=20, halves=("钝击", "穿刺"), doubles=("火焰",), note="不动的时候就是一棵树。"),
    foe("蔓生怪", "植物", 15, 136, (18, 8, 16, 5, 10, 5), hit("重击", 7, "2d8+4", "钝击", note="两下都打中同一个人，就把它裹进去（挣脱 DC 14），每轮开始再受 2d8+4，不能呼吸。"), xp=1800, speed=20, combo=("重击", "重击"),
        halves=("冷冻", "火焰"), ignores=("闪电",), unmoved=("目盲", "耳聋"), skills={"stealth": 2}, note="闪电会让它恢复生命。"),
    foe("树人", "植物", 16, 138, (23, 8, 21, 12, 16, 12), hit("重击", 10, "3d6+6", "钝击"), shot("巨石", 10, "4d10+6", "钝击", "60/180 尺"), xp=5000, combo=("重击", "重击"), halves=("钝击", "穿刺"), doubles=("火焰",), note="一天一次，能叫醒两棵树来帮忙。"),
    foe("小精灵", "精类", 15, 2, (3, 18, 10, 14, 13, 11), shot("短弓", 6, "1", "穿刺", "40/160 尺", **venom("con", 10, condition="中毒", rounds=10)), hit("长剑", 2, "1", "挥砍"), xp=50, speed=10,
        skills={"perception": 3, "stealth": 8}, note="飞行 40 尺，能隐形，碰一下就知道对方的心情。"),
    foe("闪现犬", "精类", 13, 22, (12, 17, 12, 10, 13, 11), hit("撕咬", 3, "1d6+1", "穿刺", note="咬之前或之后可以闪到 40 尺外，掷 1d6，4 以上才能再闪。"), xp=50, speed=40, skills={"perception": 3, "stealth": 5}),
    foe("萨特", "精类", 14, 31, (12, 16, 11, 12, 10, 14), hit("头槌", 3, "2d4+1", "钝击"), hit("短剑", 5, "1d6+3", "穿刺"), shot("短弓", 5, "1d6+3", "穿刺", "80/320 尺"), xp=100, speed=40, magic_proof=True,
        skills={"perception": 2, "performance": 6, "stealth": 5}, note="爱热闹，几杯酒就能说动。"),
    foe("树精", "精类", 16, 22, (10, 12, 11, 14, 15, 18), hit("橡棍", 6, "1d8+4", "钝击"), burst("精类魅惑", "wis", 14, reach="30 尺", condition="魅惑", rounds=600), xp=200, magic_proof=True, skills={"perception": 4, "stealth": 5},
        note="能从一棵树走进另一棵树，和鸟兽草木说话。"),
    foe("海鬼婆", "精类", 14, 52, (16, 13, 16, 12, 12, 13), hit("爪", 5, "2d6+3", "挥砍"), burst("丑陋容貌", "wis", 11, reach="60 尺", condition="恐慌", again=True, note="在她附近开始一轮又看得见她的人豁免。"),
        burst("死亡瞪视", "wis", 11, reach="30 尺", note="只对正在怕她的人有用，失败就降到 0 点生命。"), xp=450, note="游泳 40 尺。能装成难看的凡人。"),
    foe("绿鬼婆", "精类", 17, 82, (18, 12, 16, 13, 14, 14), hit("爪", 6, "2d8+4", "挥砍"), xp=700, skills={"arcana": 3, "deception": 4, "perception": 4, "stealth": 3}, note="能装成别人，能隐形着走，会学人和野兽的声音。喜欢做交易。"),
    foe("独角兽", "天界", 12, 67, (18, 14, 15, 11, 17, 16), hit("蹄子", 7, "2d6+4", "钝击"), hit("角", 7, "1d8+4", "穿刺", note="直冲 20 尺以后多 2d8，DC 15 力量豁免，失败就倒地。"), xp=1800, speed=50, combo=("蹄子", "角"), ignores=("毒素",),
        unmoved=("魅惑", "麻痹", "中毒"), magic_proof=True, note="一天三次，用角碰一下恢复 2d8+2 并解毒。"),
    foe("食人魔", "巨人", 11, 59, (19, 8, 16, 5, 7, 7), hit("巨棒", 6, "2d8+4", "钝击"), hit("标枪", 6, "2d6+4", "穿刺", reach=_THROWN), xp=450, speed=40),
    foe("双头巨人", "巨人", 12, 85, (21, 8, 17, 6, 10, 8), hit("战斧", 7, "2d8+5", "挥砍"), hit("晨星", 7, "2d8+5", "穿刺"), xp=1100, speed=40, combo=("战斧", "晨星"), skills={"perception": 4}, note="总有一个头醒着。"),
    foe("巨魔", "巨人", 15, 84, (18, 13, 20, 7, 9, 7), hit("爪", 7, "2d6+4", "挥砍"), hit("咬", 7, "1d6+4", "穿刺"), xp=1800, combo=("咬", "爪", "爪"), regrows=10, burns=("火焰", "强酸"), skills={"perception": 2},
        note="每轮开始恢复 10 点生命，被火焰或强酸伤到就停一轮。倒下以后没烧过，会再站起来。"),
    foe("山丘巨人", "巨人", 13, 105, (21, 8, 19, 5, 9, 6), hit("巨棒", 8, "3d8+5", "钝击", reach="10 尺"), shot("巨石", 8, "3d10+5", "钝击", "60/240 尺"), xp=1800, speed=40, combo=("巨棒", "巨棒"), skills={"perception": 2}),
    foe("食人魔法师", "巨人", 16, 110, (19, 11, 16, 14, 12, 15), hit("长柄刀", 7, "2d10+4", "挥砍", reach="10 尺"), hit("爪", 7, "1d8+4", "挥砍"), burst("寒冰锥", "con", 13, "8d8", "冷冻", reach="60 尺锥形", recharge=7), xp=2900,
        combo=("长柄刀", "长柄刀"), saves={"dex": 3, "con": 6, "wis": 4, "cha": 5}, skills={"arcana": 5, "deception": 8, "perception": 4}, regrows=10, note="能变成别的样子，能隐形，能飞 30 尺。"),
    foe("石巨人", "巨人", 17, 126, (23, 15, 20, 10, 12, 9), hit("巨棒", 9, "3d8+6", "钝击", reach="15 尺"), shot("巨石", 9, "4d10+6", "钝击", "60/240 尺", **venom("str", 17, condition="倒地")), xp=2900, speed=40, combo=("巨棒", "巨棒"),
        saves={"dex": 5, "con": 8, "wis": 4}, skills={"athletics": 12, "perception": 4}),
    foe("霜巨人", "巨人", 15, 138, (23, 9, 21, 9, 10, 12), hit("巨斧", 9, "3d12+6", "挥砍", reach="10 尺"), shot("巨石", 9, "4d10+6", "钝击", "60/240 尺"), xp=3900, speed=40, combo=("巨斧", "巨斧"),
        saves={"con": 8, "wis": 3, "cha": 4}, ignores=("冷冻",), skills={"athletics": 9, "perception": 3}),
    foe("火巨人", "巨人", 18, 162, (25, 9, 23, 10, 14, 13), hit("巨剑", 11, "6d6+7", "挥砍", reach="10 尺"), shot("巨石", 11, "4d10+7", "钝击", "60/240 尺"), xp=5000, combo=("巨剑", "巨剑"),
        saves={"dex": 3, "con": 10, "cha": 5}, ignores=("火焰",), skills={"athletics": 11, "perception": 6}),
)

_PLANES = (
    foe("怯魔", "邪魔", 11, 18, (11, 11, 12, 5, 8, 3), hit("啃咬", 2, "1d6", "穿刺"), hit("爪", 2, "2d4", "挥砍"), burst("恶臭云", "con", 11, reach="身边 10 尺", condition="中毒", rounds=1, recharge=7, note="中了的人这一轮只能做动作或者附赠动作，不能反应。"), xp=50, speed=20,
        combo=("啃咬", "爪"), halves=("冷冻", "火焰", "闪电"), ignores=("毒素",), unmoved=("中毒",)),
    foe("小魔鬼", "邪魔", 13, 10, (6, 17, 13, 11, 12, 14), hit("毒刺", 5, "1d4+3", "穿刺", **venom("con", 11, "3d6", half=True)), xp=200, speed=20, magic_proof=True, halves=("冷冻",), ignores=("火焰", "毒素"), unmoved=("中毒",), plain="half", silver=True,
        skills={"deception": 4, "insight": 3, "persuasion": 4, "stealth": 5}, note="飞行 40 尺，能隐形，能变成老鼠、乌鸦、蜘蛛。"),
    foe("夸塞魔", "邪魔", 13, 7, (5, 17, 10, 7, 10, 10), hit("爪", 4, "1d4+3", "穿刺", **venom("con", 10, "2d4", condition="中毒", again=True)), burst("惊吓", "wis", 10, reach="20 尺", condition="恐慌", again=True, recharge=7), xp=200, speed=40, magic_proof=True,
        halves=("冷冻", "火焰", "闪电"), ignores=("毒素",), unmoved=("中毒",), plain="half", skills={"stealth": 5}, note="能隐形，能变成蝙蝠、蜈蚣、蟾蜍。"),
    foe("地狱犬", "邪魔", 15, 45, (17, 12, 14, 6, 13, 6), hit("撕咬", 5, "1d8+3", "穿刺", also="2d6", also_kind="火焰"), burst("火息", "dex", 12, "6d6", "火焰", reach="15 尺锥形", recharge=5), xp=700, speed=50, pack=True, ignores=("火焰",), skills={"perception": 5}),
    foe("须魔", "邪魔", 13, 52, (16, 15, 15, 9, 11, 11), hit("胡须", 5, "1d8+2", "穿刺", **venom("con", 12, condition="中毒", again=True), note="中毒的时候不能恢复生命。"), hit("长柄刀", 5, "1d10+3", "挥砍", reach="10 尺", note="伤口流血：DC 12 体质豁免，失败就每轮开始少 1d10，要包扎。"), xp=700,
        combo=("胡须", "长柄刀"), saves={"str": 5, "con": 4, "wis": 2}, magic_proof=True, halves=("冷冻",), ignores=("火焰", "毒素"), unmoved=("中毒",), plain="half", silver=True),
    foe("魅魔", "邪魔", 15, 66, (8, 17, 13, 15, 12, 20), hit("爪", 5, "1d6+3", "挥砍"), burst("魅惑", "wis", 15, reach="30 尺", condition="魅惑", rounds=600), burst("夺命之吻", "con", 15, "5d10+5", "心灵", reach="5 尺", note="只能吻被迷住或者愿意的人。生命上限也少这么多。"), xp=1100,
        halves=("冷冻", "火焰", "闪电", "毒素"), plain="half", skills={"deception": 9, "insight": 5, "perception": 5, "persuasion": 9, "stealth": 7}, note="飞行 60 尺，能变成任何人的样子。"),
    foe("火精", "元素", 15, 39, (17, 12, 15, 12, 13, 10), hit("战锤", 5, "1d8+3", "钝击", also="1d6", also_kind="火焰"), xp=450, saves={"con": 4}, ignores=("火焰", "毒素"), unmoved=("中毒",), note="碰它一下就受 1d10 火焰伤害。"),
    foe("气元素", "元素", 15, 90, (14, 20, 14, 6, 10, 6), hit("重击", 8, "2d8+5", "钝击"), burst("旋风", "str", 13, "3d8+2", "钝击", reach="自己站的地方", recharge=4, condition="倒地", note="失败的还会被甩开 20 尺。"), xp=1800, speed=90, combo=("重击", "重击"),
        halves=("闪电", "雷鸣"), ignores=("毒素",), unmoved=("昏迷", *_NO_BODY), plain="half", bodiless=True, note="飞着走。"),
    foe("土元素", "元素", 17, 126, (20, 8, 20, 5, 10, 5), hit("重击", 8, "2d8+5", "钝击", reach="10 尺"), xp=1800, combo=("重击", "重击"), ignores=("毒素",), doubles=("雷鸣",), unmoved=("麻痹", "石化", "中毒", "昏迷"), plain="half", bodiless=True, note="能在土石里走。"),
    foe("火元素", "元素", 13, 102, (10, 17, 16, 6, 10, 7), hit("触碰", 6, "2d6+3", "火焰", note="会点着东西和人，每轮开始受 1d10 火焰伤害，花一个动作扑灭。"), xp=1800, speed=50, combo=("触碰", "触碰"), ignores=("火焰", "毒素"), unmoved=("昏迷", *_NO_BODY),
        plain="half", bodiless=True, note="碰它一下就受 1d10 火焰伤害。水会伤到它。"),
    foe("水元素", "元素", 14, 114, (18, 14, 18, 5, 10, 8), hit("重击", 7, "2d8+4", "钝击"), burst("淹没", "str", 15, "2d8+4", "钝击", reach="自己站的地方", recharge=4, condition="束缚", note="没过的人被裹住，不能呼吸，每轮开始再受这么多。"), xp=1800,
        combo=("重击", "重击"), halves=("强酸",), ignores=("毒素",), unmoved=("昏迷", *_NO_BODY), plain="half", bodiless=True, note="游泳 90 尺。被冷冻伤到会变慢。"),
    foe("吉尼巨灵", "元素", 17, 161, (21, 15, 22, 15, 16, 20), hit("弯刀", 9, "2d6+5", "挥砍", also="1d6", also_kind="闪电"), burst("旋风", "str", 18, reach="120 尺", condition="束缚", note="要专注。"), xp=7200, combo=("弯刀",) * 3, saves={"dex": 6, "wis": 7, "cha": 9},
        ignores=("闪电", "雷鸣"), note="飞行 90 尺，会不少法术。求它帮忙要有礼貌。"),
)


def _dragon(name: str, kind: str, ac: int, hp: int, scores: tuple[int, ...], strike: int, breath: FoeAttack, *, extra: str, xp: int, young: bool = False, claws: int = 0, **more: object) -> FoeKind:
    flat = (scores[0] - 10) // 2
    bite = hit("撕咬", strike, f"{'2d10' if young else '1d10'}+{flat}", "穿刺", reach="10 尺" if young else "5 尺", also=extra, also_kind=kind)
    attacks = (bite, hit("爪", strike, f"2d6+{flat}", "挥砍"), breath) if young else (bite, breath)
    extra_note = more.pop("note", "")
    return foe(name, "龙", ac, hp, scores, *attacks, xp=xp, speed=40 if young else 30, ignores=(kind,), unmoved=("中毒",) if kind == "毒素" else (), combo=("撕咬", "爪", "爪") if young else (),
               note=f"飞行 {80 if young else 60} 尺。{extra_note}", **more)


_DRAGONS = (
    foe("伪龙", "龙", 13, 7, (6, 15, 13, 10, 12, 10), hit("啃咬", 4, "1d4+2", "穿刺"), hit("尾刺", 4, "1d4+2", "穿刺", **venom("con", 11, condition="中毒", rounds=600), note="差 5 点以上就睡过去。"), xp=50, speed=15, magic_proof=True,
        skills={"perception": 3, "stealth": 4}, note="飞行 60 尺。猫一样大，肯和投缘的人作伴。"),
    _dragon("白龙幼崽", "冷冻", 16, 32, (14, 10, 14, 5, 10, 11), 4, burst("寒息", "con", 12, "5d8", "冷冻", reach="15 尺锥形", recharge=5), extra="1d4", xp=450, saves={"dex": 2, "con": 4, "wis": 2, "cha": 2}, skills={"perception": 4, "stealth": 2}),
    _dragon("黑龙幼崽", "强酸", 17, 33, (15, 14, 13, 10, 11, 13), 4, burst("酸息", "dex", 11, "5d8", "强酸", reach="20 尺直线", recharge=5), extra="1d4", xp=450, saves={"dex": 4, "con": 3, "wis": 2, "cha": 3}, skills={"perception": 4, "stealth": 4}),
    _dragon("绿龙幼崽", "毒素", 17, 38, (15, 12, 13, 14, 11, 13), 4, burst("毒息", "con", 11, "6d6", "毒素", reach="15 尺锥形", recharge=5), extra="1d6", xp=450, saves={"dex": 3, "con": 3, "wis": 2, "cha": 3}, skills={"perception": 4, "stealth": 3}),
    _dragon("蓝龙幼崽", "闪电", 17, 52, (17, 10, 15, 12, 11, 15), 5, burst("电息", "dex", 12, "4d10", "闪电", reach="30 尺直线", recharge=5), extra="1d6", xp=700, saves={"dex": 2, "con": 4, "wis": 2, "cha": 4}, skills={"perception": 4, "stealth": 2}),
    _dragon("红龙幼崽", "火焰", 17, 75, (19, 10, 17, 12, 11, 15), 6, burst("火息", "dex", 13, "7d6", "火焰", reach="15 尺锥形", recharge=5), extra="1d6", xp=1100, saves={"dex": 2, "con": 5, "wis": 2, "cha": 4}, skills={"perception": 4, "stealth": 2}),
    foe("双足飞龙", "龙", 13, 110, (19, 10, 16, 5, 12, 6), hit("撕咬", 7, "2d6+4", "穿刺", reach="10 尺"), hit("尾刺", 7, "2d6+4", "穿刺", reach="10 尺", **venom("con", 15, "7d6", half=True)), hit("爪", 7, "2d8+4", "挥砍"), xp=2300, speed=20,
        combo=("撕咬", "尾刺"), skills={"perception": 4}, note="飞行 80 尺。在天上时可以用爪代替一下。"),
    _dragon("幼年白龙", "冷冻", 17, 133, (18, 10, 18, 6, 11, 12), 7, burst("寒息", "con", 15, "10d8", "冷冻", reach="30 尺锥形", recharge=5), extra="1d8", xp=2300, young=True, saves={"dex": 3, "con": 7, "wis": 3, "cha": 4}, skills={"perception": 6, "stealth": 3}),
    _dragon("幼年黑龙", "强酸", 18, 127, (19, 14, 17, 12, 11, 15), 7, burst("酸息", "dex", 14, "11d8", "强酸", reach="30 尺直线", recharge=5), extra="1d8", xp=2900, young=True, saves={"dex": 5, "con": 6, "wis": 3, "cha": 5}, skills={"perception": 6, "stealth": 5}),
    _dragon("幼年绿龙", "毒素", 18, 136, (19, 12, 17, 16, 13, 15), 7, burst("毒息", "con", 14, "12d6", "毒素", reach="30 尺锥形", recharge=5), extra="2d6", xp=3900, young=True, saves={"dex": 4, "con": 6, "wis": 4, "cha": 5},
            skills={"deception": 5, "perception": 7, "stealth": 4}),
    _dragon("幼年蓝龙", "闪电", 18, 152, (21, 10, 19, 14, 13, 17), 9, burst("电息", "dex", 16, "10d10", "闪电", reach="60 尺直线", recharge=5), extra="1d10", xp=5000, young=True, saves={"dex": 4, "con": 8, "wis": 5, "cha": 7}, skills={"perception": 9, "stealth": 4}),
    _dragon("幼年红龙", "火焰", 18, 178, (23, 10, 21, 14, 11, 19), 10, burst("火息", "dex", 17, "16d6", "火焰", reach="30 尺锥形", recharge=5), extra="1d6", xp=5900, young=True, saves={"dex": 4, "con": 9, "wis": 4, "cha": 8}, skills={"perception": 8, "stealth": 4}),
    foe("成年红龙", "龙", 19, 256, (27, 10, 25, 16, 13, 21), hit("撕咬", 14, "2d10+8", "穿刺", reach="10 尺", also="2d6", also_kind="火焰"), hit("爪", 14, "2d6+8", "挥砍"), hit("尾巴", 14, "2d8+8", "钝击", reach="15 尺"),
        burst("可怕的气势", "wis", 19, reach="120 尺", condition="恐慌", again=True, note="过了的人一天里不再怕它。"), burst("火息", "dex", 21, "18d6", "火焰", reach="60 尺锥形", recharge=5), xp=18000, speed=40, combo=("撕咬", "爪", "爪"),
        saves={"dex": 6, "con": 13, "wis": 7, "cha": 11}, ignores=("火焰",), skills={"perception": 13, "stealth": 6}, note="飞行 80 尺。一天三次，豁免失败可以改成成功。别人的回合结束时可以甩尾巴，或者扇翅膀（算两次，DC 22 敏捷，2d6+8 并倒地），一轮三次。"),
)

SHELVES: dict[str, tuple[FoeKind, ...]] = {
    "人": _PEOPLE, "部族": _TRIBES, "野兽": _BEASTS, "不死": _DEAD, "怪兽和造物": _ODD, "精怪、植物和巨人": _WILD, "邪魔和元素": _PLANES, "龙": _DRAGONS,
}
BESTIARY = {one.name: one for shelf in SHELVES.values() for one in shelf}
