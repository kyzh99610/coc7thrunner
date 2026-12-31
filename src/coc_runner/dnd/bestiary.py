"""Common foes the DM can put on the table at any time. Their numbers can be changed there."""

from __future__ import annotations

from coc_runner.dnd.models import FoeAttack, FoeKind
from coc_runner.dnd.rules import ABILITIES


def foe(name: str, ac: int, hp: int, scores: tuple[int, ...], attacks: tuple[FoeAttack, ...], *, xp: int, speed: int = 30,
        note: str = "", skills: dict[str, int] | None = None, saves: dict[str, int] | None = None,
        halves: tuple[str, ...] = (), ignores: tuple[str, ...] = (), doubles: tuple[str, ...] = ()) -> FoeKind:
    return FoeKind(name=name, ac=ac, hp=hp, speed=speed, scores=dict(zip(ABILITIES, scores, strict=True)), attacks=list(attacks),
                   xp=xp, note=note, skills=skills or {}, saves=saves or {}, halves=list(halves), ignores=list(ignores),
                   doubles=list(doubles))


def hit(name: str, bonus: int, dice: str, kind: str, *, ranged: bool = False, reach: str = "5 尺", **more: object) -> FoeAttack:
    return FoeAttack.model_validate({"name": name, "hit": bonus, "dice": dice, "kind": kind, "ranged": ranged, "reach": reach, **more})


BESTIARY = {one.name: one for one in (
    foe("巨鼠", 12, 7, (7, 15, 11, 2, 10, 4), (hit("啃咬", 4, "1d4+2", "穿刺"),), xp=25, note="同伴在旁边时攻击有优势。"),
    foe("狗头人", 12, 5, (7, 15, 9, 8, 7, 8), (hit("匕首", 4, "1d4+2", "穿刺"), hit("投石索", 4, "1d4+2", "钝击", ranged=True, reach="30/120 尺")),
        xp=25, note="同伴在旁边时攻击有优势。阳光下攻击有劣势。胆子小，会设陷阱。"),
    foe("土匪", 12, 11, (11, 12, 12, 10, 10, 10), (hit("弯刀", 3, "1d6+1", "挥砍"), hit("轻弩", 3, "1d8+1", "穿刺", ranged=True, reach="80/320 尺")),
        xp=25, note="为钱卖命，不会为钱送命。"),
    foe("狂信徒", 12, 9, (11, 12, 10, 10, 11, 10), (hit("弯刀", 3, "1d6+1", "挥砍"),), xp=25, note="对魅惑和恐慌的豁免有优势。"),
    foe("卫兵", 16, 11, (13, 12, 12, 10, 11, 10), (hit("矛", 3, "1d6+1", "穿刺"),), xp=25, skills={"perception": 2}),
    foe("骷髅", 13, 13, (10, 14, 15, 6, 8, 5), (hit("短剑", 4, "1d6+2", "穿刺"), hit("短弓", 4, "1d6+2", "穿刺", ranged=True, reach="80/320 尺")),
        xp=50, ignores=("毒素",), doubles=("钝击",), note="不会累，不会中毒。"),
    foe("僵尸", 8, 22, (13, 6, 16, 3, 6, 5), (hit("重拳", 3, "1d6+1", "钝击"),), xp=50, speed=20, ignores=("毒素",),
        note="降到 0 时做体质豁免，DC 是 5+这次的伤害，成功就剩 1 点。光耀伤害和重击不能豁免。"),
    foe("哥布林", 15, 7, (8, 14, 10, 10, 8, 8), (hit("弯刀", 4, "1d6+2", "挥砍"), hit("短弓", 4, "1d6+2", "穿刺", ranged=True, reach="80/320 尺")),
        xp=50, skills={"stealth": 6}, note="附赠动作可以撤离或者躲起来。"),
    foe("狼", 13, 11, (12, 15, 12, 3, 12, 6), (hit("撕咬", 4, "2d4+2", "穿刺", note="命中后，目标 DC 11 力量豁免，失败就倒地。"),), xp=50, speed=40,
        skills={"perception": 3, "stealth": 4}, note="同伴在旁边时攻击有优势。"),
    foe("巨蛙", 11, 18, (12, 13, 11, 2, 10, 3), (hit("咬", 3, "1d6+1", "穿刺", condition="被擒抱", note="已经咬住一个的时候，可以把它吞下去。"),), xp=50,
        note="会游泳，跳得远。"),
    foe("巨蜘蛛", 14, 26, (14, 16, 12, 2, 11, 4),
        (hit("毒牙", 5, "1d8+3", "穿刺", note="命中后 DC 11 体质豁免，失败多受 2d8 毒素伤害，成功减半。"),
         hit("喷网", 5, "", "", ranged=True, reach="30/60 尺", condition="束缚", note="DC 12 力量检定可以挣脱。")), xp=200, skills={"stealth": 7}),
    foe("兽人", 13, 15, (16, 12, 16, 7, 11, 10), (hit("巨斧", 5, "1d12+3", "挥砍"), hit("标枪", 5, "1d6+3", "穿刺", reach="5 尺，投掷 30/120 尺")),
        xp=100, note="附赠动作可以朝敌人多移动一倍。"),
    foe("大地精", 18, 11, (13, 12, 12, 10, 10, 9), (hit("长剑", 3, "1d8+1", "挥砍", note="身边有同伴时，每轮一次多 2d6 伤害。"),
                                               hit("长弓", 3, "1d8+1", "穿刺", ranged=True, reach="150/600 尺")), xp=100),
    foe("食尸鬼", 12, 22, (13, 15, 10, 7, 10, 6),
        (hit("利爪", 4, "2d4+2", "挥砍", note="命中后 DC 10 体质豁免，失败就麻痹 1 分钟，每轮结束可以再豁免。精灵不受影响。"),
         hit("咬", 2, "2d6+2", "穿刺")), xp=200, ignores=("毒素",)),
    foe("熊地精", 16, 27, (15, 14, 13, 8, 11, 9), (hit("晨星", 4, "2d8+2", "穿刺", note="偷袭时多 2d6。"),
                                            hit("标枪", 4, "1d6+2", "穿刺", reach="5 尺，投掷 30/120 尺")), xp=200, skills={"stealth": 6}),
    foe("土匪头子", 15, 65, (15, 16, 14, 14, 11, 14), (hit("弯刀", 5, "1d6+3", "挥砍", note="一次动作打三下：两刀一匕首。"), hit("匕首", 5, "1d4+3", "穿刺")),
        xp=450, saves={"str": 4, "dex": 5, "wis": 2}, note="反应：招架，一次近战命中自己的护甲等级加 2。"),
    foe("食人魔", 11, 59, (19, 8, 16, 5, 7, 7), (hit("巨棒", 6, "2d8+4", "钝击"), hit("标枪", 6, "2d6+4", "穿刺", reach="5 尺，投掷 30/120 尺")), xp=450, speed=40),
    foe("狼人", 12, 58, (15, 13, 14, 10, 11, 10), (hit("撕咬", 4, "1d8+2", "穿刺", note="一次动作可以咬一下再抓一下。"), hit("利爪", 4, "2d4+2", "挥砍")),
        xp=700, note="普通武器伤不了它，要用银的或者魔法的。", skills={"perception": 4}),
    foe("枭熊", 13, 59, (20, 12, 17, 3, 12, 7), (hit("喙", 7, "1d10+5", "穿刺", note="一次动作啄一下再抓一下。"), hit("爪", 7, "2d8+5", "挥砍")),
        xp=700, speed=40, skills={"perception": 3}),
    foe("巨魔", 15, 84, (18, 13, 20, 7, 9, 7), (hit("爪", 7, "2d6+4", "挥砍", note="一次动作咬一下、抓两下。"), hit("咬", 7, "1d6+4", "穿刺")), xp=1800,
        note="每轮开始恢复 10 点生命，被火焰或强酸伤到就停一轮。"),
    foe("幼年绿龙", 18, 136, (19, 12, 17, 16, 13, 15),
        (hit("撕咬", 7, "2d10+4", "穿刺", reach="10 尺", note="一次动作咬一下、抓两下，咬中再多 2d6 毒素伤害。"), hit("爪", 7, "2d6+4", "挥砍"),
         hit("毒息", 0, "12d6", "毒素", reach="30 尺锥形", save="con", dc=14, half=True, note="用过以后，每轮开始掷 1d6，5 或 6 才能再用。")),
        xp=3900, speed=40, ignores=("毒素",), saves={"dex": 4, "con": 6, "wis": 4, "cha": 5}, skills={"perception": 7, "stealth": 4}),
)}
