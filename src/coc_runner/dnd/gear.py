"""What things cost and weigh, and which of them do something when they are used. Prices follow the SRD."""

from __future__ import annotations

from dataclasses import dataclass
import re

from coc_runner.dnd.rules import ARMOR, WEAPONS

COINS_TO_THE_POUND = 50


@dataclass(frozen=True, slots=True)
class Ware:
    name: str
    price: int  # copper
    weight: float  # pounds
    shelf: str
    note: str = ""


def _shelf(shelf: str, *wares: tuple) -> tuple[Ware, ...]:
    return tuple(Ware(ware[0], ware[1], ware[2], shelf, *ware[3:]) for ware in wares)


_GP, _SP = 100, 10
WARES = {ware.name: ware for ware in (
    *_shelf("常用的", ("治疗药水", 50 * _GP, .5, "喝下去恢复 2d4+2 点生命"), ("治疗包", 5 * _GP, 3, "能用 10 次，稳住一个倒下的人，不用掷骰"),
            ("口粮", 5 * _SP, 2, "一个人一天的"), ("水袋", 2 * _SP, 5), ("火把", 1, 1, "照亮 20 尺，1 小时"), ("油灯", 5 * _GP, 2, "照亮 30 尺，一瓶油 6 小时"),
            ("灯油", 1 * _SP, 1), ("火绒盒", 5 * _SP, 1), ("绳索 50 尺", 1 * _GP, 10), ("丝绳 50 尺", 10 * _GP, 5), ("抓钩", 2 * _GP, 4), ("撬棍", 2 * _GP, 5),
            ("锤子", 1 * _GP, 3), ("岩钉", 5, .25), ("铺盖", 1 * _GP, 7), ("毯子", 5 * _SP, 3), ("双人帐篷", 2 * _GP, 20), ("背包", 2 * _GP, 5), ("麻袋", 1, .5)),
    *_shelf("能派上用场的", ("解毒剂", 50 * _GP, 0, "1 小时内，对毒素的豁免有优势"), ("炼金火", 50 * _GP, 1, "扔出去打中，每轮 1d4 火焰伤害，用动作扑灭"),
            ("强酸", 25 * _GP, 1, "扔出去打中，2d6 强酸伤害"), ("圣水", 25 * _GP, 1, "扔中不死生物或者邪魔，2d6 光耀伤害"),
            ("滚珠一袋", 1 * _GP, 2, "撒满 10 尺见方，敏捷豁免 DC 10，没过就倒地"), ("铁蒺藜一袋", 1 * _GP, 2, "撒满 5 尺见方，敏捷豁免 DC 15，没过停下并受 1 点伤害"),
            ("捕兽夹", 5 * _GP, 25, "敏捷豁免 DC 13，没过受 1d4 伤害并被夹住"), ("铁链 10 尺", 5 * _GP, 10), ("镣铐", 2 * _GP, 6), ("锁", 10 * _GP, 1), ("钢镜", 5 * _GP, .5),
            ("粉笔", 1, 0), ("蜡烛", 1, 0), ("哨子", 5, 0), ("铃铛", 1 * _GP, 0), ("放大镜", 100 * _GP, 0), ("望远镜", 1000 * _GP, 1), ("梯子 10 尺", 1 * _SP, 25)),
    *_shelf("工具和书", ("盗贼工具", 25 * _GP, 1), ("草药工具", 5 * _GP, 3), ("易容工具", 25 * _GP, 3), ("钓具", 1 * _GP, 4), ("鲁特琴", 35 * _GP, 2), ("笛子", 2 * _GP, 1),
            ("骰子", 1 * _SP, 0), ("纸牌", 5 * _SP, 0), ("圣徽", 5 * _GP, 1), ("材料包", 25 * _GP, 2), ("法术书", 50 * _GP, 3), ("奥术法器", 10 * _GP, 1), ("书", 25 * _GP, 5),
            ("墨水和笔", 10 * _GP, 0), ("纸", 2 * _SP, 0), ("普通衣服", 5 * _SP, 3), ("旅行衣服", 2 * _GP, 4), ("漂亮衣服", 15 * _GP, 6)),
    *_shelf("箭矢", ("箭", 5, .05), ("弩矢", 5, .075), ("弹丸", 1, .075), ("吹针", 2, .02)),
    *_shelf("武器", ("短棒", 1 * _SP, 2), ("匕首", 2 * _GP, 1), ("巨棒", 2 * _SP, 10), ("手斧", 5 * _GP, 2), ("标枪", 5 * _SP, 2), ("轻锤", 2 * _GP, 2), ("硬头锤", 5 * _GP, 4),
            ("长棍", 2 * _SP, 4), ("镰刀", 1 * _GP, 2), ("矛", 1 * _GP, 3), ("飞镖", 5, .25), ("投石索", 1 * _SP, 0), ("轻弩", 25 * _GP, 5), ("短弓", 25 * _GP, 2),
            ("短剑", 10 * _GP, 2), ("弯刀", 25 * _GP, 3), ("细剑", 25 * _GP, 2), ("长剑", 15 * _GP, 3), ("战斧", 10 * _GP, 4), ("战锤", 15 * _GP, 2), ("链枷", 10 * _GP, 2),
            ("晨星", 15 * _GP, 4), ("战镐", 5 * _GP, 2), ("三叉戟", 5 * _GP, 4), ("鞭子", 2 * _GP, 3), ("骑枪", 10 * _GP, 6), ("巨剑", 50 * _GP, 6), ("巨斧", 30 * _GP, 7),
            ("巨锤", 10 * _GP, 10), ("长戟", 20 * _GP, 6), ("长柄刀", 20 * _GP, 6), ("长矛", 5 * _GP, 18), ("长弓", 50 * _GP, 2), ("手弩", 75 * _GP, 3), ("重弩", 50 * _GP, 18),
            ("吹箭筒", 10 * _GP, 1)),
    *_shelf("护甲", ("布甲", 5 * _GP, 8), ("皮甲", 10 * _GP, 10), ("镶钉皮甲", 45 * _GP, 13), ("兽皮甲", 10 * _GP, 12), ("链甲衫", 50 * _GP, 20), ("鳞甲", 50 * _GP, 45),
            ("胸甲", 400 * _GP, 20), ("半身板甲", 750 * _GP, 40), ("环甲", 30 * _GP, 40), ("链甲", 75 * _GP, 55), ("板条甲", 200 * _GP, 60), ("板甲", 1500 * _GP, 65),
            ("盾牌", 10 * _GP, 6)),
    *_shelf("吃住和赶路", ("一顿饭", 3 * _SP, 0), ("一杯麦酒", 4, 0), ("普通客房一晚", 5 * _SP, 0), ("上等客房一晚", 2 * _GP, 0), ("驮骡", 8 * _GP, 0), ("骑乘马", 75 * _GP, 0),
            ("小划艇", 50 * _GP, 0)),
)}
SERVICES = frozenset(ware.name for ware in WARES.values() if ware.shelf == "吃住和赶路")
# Bought and packed by the piece, sold by the bundle.
BUNDLES = {"箭": 20, "弩矢": 20, "弹丸": 20, "吹针": 50, "岩钉": 10}
THROWN = {"强酸": ("2d6", "强酸"), "炼金火": ("1d4", "火焰"), "圣水": ("2d6", "光耀")}
HEALING = {"神莓": "1", "极效治疗药水": "10d4+20", "超级治疗药水": "8d4+8", "高级治疗药水": "4d4+4", "治疗药水": "2d4+2"}
HEALERS_KIT = "治疗包"
KIT_USES = 10
RATION = "口粮"
SHIELD = "盾牌"
_PLUS = re.compile(r"^(?P<name>.+?)\s*[（(]?\+(?P<plus>[1-3])[）)]?$")
_GUARD = re.compile(r"护甲等级\s*\+(\d)")
# Armour that slows whoever is not strong enough for it.
NEEDS_STRENGTH = {"链甲": 13, "板条甲": 15, "板甲": 15}
HEAVY = frozenset({"环甲", "链甲", "板条甲", "板甲"})


def plain(name: str) -> tuple[str, int]:
    """``长剑 +1`` is a longsword with a bonus of one."""
    found = _PLUS.match(name)
    return (found["name"].strip(), int(found["plus"])) if found and found["name"].strip() in {*WEAPONS, *ARMOR, SHIELD} else (name, 0)


def guards(name: str) -> int:
    """A ring or cloak that says how much armour class it gives."""
    found = _GUARD.search(name)
    return int(found[1]) if found else 0


def healing_dice(name: str) -> str:
    return next((dice for potion, dice in HEALING.items() if potion in name), "")


def weight_of(name: str, count: int = 1) -> float:
    ware = WARES.get(plain(name)[0])
    return ware.weight * count if ware else 0


def coins(copper: int) -> str:
    """``12 金 5 银``"""
    parts = ((copper // 100, "金"), (copper // 10 % 10, "银"), (copper % 10, "铜"))
    return " ".join(f"{number} {name}" for number, name in parts if number) or "不要钱"
