"""Common spells in our own words, from cantrips to the ninth ring. All of it can be edited on the card."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class KnownSpell:
    name: str
    level: int
    how: str  # attack | save | heal | hit | sleep | effect
    dice: str = ""
    kind: str = ""
    save: str = ""
    half: bool = False
    more: str = ""  # added for each slot level above the spell's own
    grows: str = ""  # cantrips get more dice, or more shots, at levels 5, 11 and 17
    shots: int = 1
    more_shots: int = 0  # for each slot level above the spell's own
    add_ability: bool = False
    concentration: bool = False
    condition: str = ""  # what it leaves behind: on whoever fails the save, or on the targets of an effect
    rounds: int = 0  # how long that lasts; 0 is until the concentration or the DM ends it
    again: bool = False  # whoever is caught may save again at the end of each turn
    ritual: bool = False
    reach: str = ""
    cast: str = "动作"
    note: str = ""


_MINUTE, _TEN_MINUTES = 10, 100
_one = KnownSpell


def _focus(*given: object, **more: object) -> KnownSpell:
    return KnownSpell(*given, concentration=True, **more)  # type: ignore[arg-type]


SPELLS = {one.name: one for one in (
    # ---------------------------------------------------------------- cantrips
    _one("火焰箭", 0, "attack", "1d10", "火焰", grows="dice", reach="120 尺", note="能点燃没人拿着的东西。"),
    _one("冷冻射线", 0, "attack", "1d8", "冷冻", grows="dice", reach="60 尺", note="命中后，目标到你下一轮开始前速度少 10 尺。"),
    _one("电爪", 0, "attack", "1d8", "闪电", grows="dice", reach="触摸", note="打穿金属甲的有优势。命中后目标这一轮没有反应。"),
    _one("魔能爆", 0, "attack", "1d10", "力场", grows="shots", reach="120 尺", note="5、11、17 级各多一束，每束分别掷。"),
    _one("寒冷之触", 0, "attack", "1d8", "黯蚀", grows="dice", reach="120 尺", note="命中后，目标到你下一轮开始前不能恢复生命。"),
    _one("燃火术", 0, "attack", "1d8", "火焰", grows="dice", reach="30 尺", note="掌心里的一团火，不扔出去时也能照亮 10 尺。"),
    _one("圣火术", 0, "save", "1d8", "光耀", save="dex", grows="dice", reach="60 尺", note="掩体不起作用。"),
    _one("恶言相加", 0, "save", "1d4", "心灵", save="wis", grows="dice", condition="被嘲弄", rounds=1, reach="60 尺", note="失败的目标下一次攻击有劣势。"),
    _one("毒气喷涌", 0, "save", "1d12", "毒素", save="con", grows="dice", reach="10 尺"),
    _one("强酸飞溅", 0, "save", "1d6", "强酸", save="dex", grows="dice", reach="60 尺", note="可以打两个挨在一起的目标。"),
    _one("光亮术", 0, "effect", reach="触摸", note="一件东西发光 1 小时，20 尺明亮。"),
    _focus("舞光术", 0, "effect", reach="120 尺", note="四团光，跟着你的意思飘，1 分钟。"),
    _one("法师之手", 0, "effect", reach="30 尺", note="一只看不见的手，能开门、拿 10 磅以下的东西，1 分钟。"),
    _one("次级幻象", 0, "effect", reach="30 尺", note="一个声音或者 5 尺见方的静止影像，1 分钟。"),
    _one("魔法伎俩", 0, "effect", reach="10 尺", note="点灯、弄干净、变个小玩意儿。"),
    _one("奇术", 0, "effect", reach="30 尺", note="声音大三倍、眼睛变色、门砰地打开、地面轻轻一震。"),
    _one("传讯术", 0, "effect", reach="120 尺", note="悄悄说一句话，只有对方听得见，还能小声回一句。"),
    _focus("神导术", 0, "effect", condition="神导", rounds=_MINUTE, reach="触摸", note="目标 1 分钟内一次属性检定加 1d4。"),
    _focus("抗力术", 0, "effect", condition="抗力", rounds=_MINUTE, reach="触摸", note="目标 1 分钟内一次豁免加 1d4。"),
    _one("稳定伤势", 0, "effect", reach="触摸", note="一个濒死的人马上稳住。"),
    _one("修复术", 0, "effect", reach="触摸", cast="1 分钟", note="接好一处断裂或破口。"),
    _one("德鲁伊伎俩", 0, "effect", reach="30 尺", note="看出明天的天气，让花开，点灭小火。"),
    _one("橡棍术", 0, "effect", reach="自己", cast="附赠动作", note="1 分钟内，手里的短棒或长棍用施法属性命中，伤害骰变成 d8。"),
    # ---------------------------------------------------------------- first ring
    _one("飞弹术", 1, "hit", "1d4+1", "力场", shots=3, more_shots=1, reach="120 尺", note="三发飞弹，不用掷命中，可以分给不同的目标。"),
    _one("燃烧之手", 1, "save", "3d6", "火焰", save="dex", half=True, more="1d6", reach="15 尺锥形"),
    _one("雷鸣波", 1, "save", "2d8", "雷鸣", save="con", half=True, more="1d8", reach="15 尺立方", note="失败的还会被推开 10 尺。300 尺外都听得见。"),
    _one("七彩法球", 1, "attack", "3d8", "火焰", more="1d8", reach="90 尺", note="施放时选火焰、冷冻、闪电、雷鸣、强酸或者毒素。"),
    _one("睡眠术", 1, "sleep", "5d8", more="2d8", reach="90 尺，20 尺半径", note="掷出的总数按生命从低到高依次放倒，受伤或被叫醒就醒。"),
    _one("油腻术", 1, "save", save="dex", condition="倒地", reach="60 尺，10 尺见方", note="没过的滑倒。以后走进去，或者在里面结束一轮，也要豁免。1 分钟。"),
    _one("云雾术", 1, "effect", concentration=True, reach="120 尺，20 尺半径", note="一团浓雾，里面什么也看不见，1 小时。"),
    _one("法师护甲", 1, "effect", condition="法师护甲", reach="触摸", note="没穿甲的目标护甲等级变成 13+敏捷，8 小时。"),
    _one("护盾术", 1, "effect", condition="护盾术", reach="自己", cast="反应", note="护甲等级加 5，直到你下一轮开始，也挡得住触发它的那一下和飞弹术。"),
    _one("虚假生命", 1, "effect", "1d4+4", more="5", reach="自己", note="得到这么多临时生命，1 小时。"),
    _one("羽落术", 1, "effect", reach="60 尺", cast="反应", note="最多五个正在掉下去的人慢慢落地，不受伤。"),
    _one("跳跃术", 1, "effect", reach="触摸", note="跳得远三倍，1 分钟。"),
    _one("大步奔行", 1, "effect", reach="触摸", note="速度多 10 尺，1 小时。"),
    _one("侦测魔法", 1, "effect", reach="自己，30 尺", concentration=True, ritual=True, note="感觉得到附近的魔法，10 分钟。"),
    _one("鉴定术", 1, "effect", reach="触摸", cast="1 分钟", ritual=True, note="弄明白一件魔法物品是什么、怎么用。"),
    _one("通晓语言", 1, "effect", reach="自己", ritual=True, note="听得懂、看得懂任何语言，1 小时。"),
    _one("无形仆役", 1, "effect", reach="60 尺", ritual=True, note="一个看不见的仆人，替你做简单的活，1 小时。"),
    _one("寻获魔宠", 1, "effect", reach="10 尺", cast="1 小时", ritual=True, note="一只听话的小动物灵体，能借它的眼睛看。要值 10 金币的炭和香。"),
    _one("警报术", 1, "effect", reach="30 尺", cast="1 分钟", ritual=True, note="守着 20 尺见方的地方，有人进来就提醒你，8 小时。"),
    _one("易容术", 1, "effect", reach="自己", note="换一副样子，1 小时。摸上去会露馅。"),
    _one("魅惑人类", 1, "save", save="wis", condition="魅惑", reach="30 尺", note="1 小时。在打架时对方豁免有优势，过后知道自己被迷过。"),
    _one("疗伤术", 1, "heal", "1d8", add_ability=True, more="1d8", reach="触摸"),
    _one("治愈真言", 1, "heal", "1d4", add_ability=True, more="1d4", reach="60 尺", cast="附赠动作"),
    _focus("祝福术", 1, "effect", condition="祝福", rounds=_MINUTE, reach="30 尺", note="最多三个人，攻击和豁免都加 1d4，1 分钟。每高一环多一个人。"),
    _focus("灾祸术", 1, "save", save="cha", condition="灾祸", rounds=_MINUTE, reach="30 尺", note="最多三个目标，没过的攻击和豁免都减 1d4，1 分钟。"),
    _one("引导箭", 1, "attack", "4d6", "光耀", more="1d6", condition="引导箭", rounds=1, reach="120 尺", note="命中后，下一个打这个目标的人有优势。"),
    _one("命令术", 1, "save", save="wis", reach="60 尺", note="一个词的命令：过来、放下、逃、趴下、停。失败的目标下一轮照做。"),
    _focus("虔诚护盾", 1, "effect", condition="虔诚护盾", rounds=_TEN_MINUTES, reach="60 尺", cast="附赠动作", note="目标护甲等级加 2，10 分钟。"),
    _one("庇护术", 1, "effect", condition="庇护", rounds=_MINUTE, reach="30 尺", cast="附赠动作", note="想打它的人先过感知豁免，不然得换个目标。1 分钟。"),
    _one("致伤术", 1, "attack", "3d10", "黯蚀", more="1d10", reach="触摸"),
    _focus("神恩", 1, "effect", condition="神恩", rounds=_MINUTE, reach="自己", cast="附赠动作", note="武器每次打中多 1d4 光耀伤害，1 分钟。"),
    _focus("纠缠术", 1, "save", save="str", condition="束缚", rounds=_MINUTE, reach="90 尺，20 尺见方", note="用动作再做一次力量检定可以挣脱。"),
    _focus("妖火", 1, "save", save="dex", condition="妖火", rounds=_MINUTE, reach="60 尺，20 尺见方", note="失败的发光，打它们有优势，也藏不起来。1 分钟。"),
    _one("神莓术", 1, "effect", reach="触摸", note="十颗莓果，每颗恢复 1 点生命，也够一天吃的。"),
    _one("动物交谈", 1, "effect", reach="自己", ritual=True, note="听得懂野兽说话，10 分钟。"),
    _focus("猎人印记", 1, "effect", condition="猎人印记", reach="90 尺", cast="附赠动作", note="你的武器打中它多 1d6 伤害，追踪它有优势。它倒下后可以换一个目标。"),
    _focus("妖术", 1, "effect", condition="妖术", reach="90 尺", cast="附赠动作", note="你打中它多 1d6 黯蚀伤害，再选一项属性，它的检定有劣势。它倒下后可以换一个目标。"),
    _one("地狱叱喝", 1, "save", "2d10", "火焰", save="dex", half=True, more="1d10", reach="60 尺", cast="反应", note="有人伤了你的时候用。"),
    _one("嘶声低语", 1, "save", "3d6", "心灵", save="wis", half=True, more="1d6", reach="60 尺", note="失败的要马上用反应逃开。"),
    _focus("狂笑术", 1, "save", save="wis", condition="失能", rounds=_MINUTE, again=True, reach="30 尺", note="笑得站不起来，也做不了动作。每轮结束和受伤时可以再豁免。"),
    _focus("英雄气概", 1, "effect", condition="英雄气概", rounds=_MINUTE, reach="触摸", note="不会恐慌，每轮开始得到等于施法属性的临时生命，1 分钟。"),
    _focus("防护善恶", 1, "effect", condition="防护善恶", rounds=_TEN_MINUTES, reach="触摸", note="怪异、邪魔、元素、精类、天界、不死打目标有劣势，10 分钟。"),
    _focus("灼热斩击", 1, "effect", "1d6", "火焰", more="1d6", condition="灼热斩击", rounds=_MINUTE, reach="自己", cast="附赠动作", note="下一次武器命中多这些伤害，目标每轮还会烧着。"),
    # ---------------------------------------------------------------- second ring
    _one("迷踪步", 2, "effect", reach="自己，30 尺", cast="附赠动作", note="瞬间移到 30 尺内看得见的空地。"),
    _one("灼热射线", 2, "attack", "2d6", "火焰", shots=3, more_shots=1, reach="120 尺", note="三道射线，分别掷命中。每高一环多一道。"),
    _one("酸液箭", 2, "attack", "4d4", "强酸", more="1d4", reach="90 尺", note="命中后，目标下一轮结束时再受 2d4。没打中也受一半。"),
    _one("粉碎音波", 2, "save", "3d8", "雷鸣", save="con", half=True, more="1d8", reach="60 尺，10 尺半径"),
    _focus("炽焰法球", 2, "save", "2d6", "火焰", save="dex", half=True, more="1d6", reach="60 尺", note="一颗滚动的火球，每轮用附赠动作推着撞人，1 分钟。"),
    _focus("灼热金属", 2, "hit", "2d8", "火焰", more="1d8", reach="60 尺", note="一件金属烧红了，拿着穿着的人受伤，会想扔掉。每轮可以用附赠动作再烧。"),
    _focus("蛛网术", 2, "save", save="dex", condition="束缚", reach="60 尺，20 尺见方", note="会烧着。用动作做力量检定可以挣脱。"),
    _focus("暗示术", 2, "save", save="wis", condition="魅惑", reach="30 尺", note="一句听上去合理的建议，对方会照着做，最多 8 小时。"),
    _focus("隐形术", 2, "effect", condition="隐形", reach="触摸", note="隐形 1 小时，攻击或施法就现形。每高一环多一个人。"),
    _focus("朦胧术", 2, "effect", condition="朦胧", rounds=_MINUTE, reach="自己", note="身影模糊，打你有劣势，1 分钟。"),
    _one("镜影术", 2, "effect", reach="自己", note="三个分身替你挨打，1 分钟。被打时掷 d20，三个分身 6 以上、两个 8 以上、一个 11 以上，就打在分身上。"),
    _focus("人类定身术", 2, "save", save="wis", condition="麻痹", rounds=_MINUTE, again=True, reach="60 尺", note="每轮结束可以再豁免。每高一环多一个目标。"),
    _one("灵体武器", 2, "attack", "1d8", "力场", add_ability=True, reach="60 尺", cast="附赠动作", note="持续 1 分钟，每轮可以用附赠动作移动它再打，不用再花法术位：再施放一次后把法术位改回来。"),
    _one("次级复原术", 2, "effect", reach="触摸", note="解除目盲、耳聋、麻痹、中毒中的一种，或者一种病。"),
    _one("援助术", 2, "effect", condition="援助", reach="30 尺", note="最多三个人，生命上限和现有生命各加 5，每高一环再加 5，8 小时。"),
    _one("祷疗术", 2, "heal", "2d8", add_ability=True, more="1d8", reach="30 尺", cast="10 分钟", note="最多六个人。"),
    _focus("沉默术", 2, "effect", ritual=True, reach="120 尺，20 尺半径", note="里面没有声音，也施放不了要念咒的法术，10 分钟。"),
    _focus("黑暗术", 2, "effect", reach="60 尺，15 尺半径", note="连黑暗视觉也看不穿的黑，10 分钟。"),
    _focus("侦测思想", 2, "effect", reach="自己，30 尺", note="听见别人表面的念头，想往深处听就要对方感知豁免，1 分钟。"),
    _one("敲击术", 2, "effect", reach="60 尺", note="一道锁、一个门闩打开了。咚的一声，300 尺外都听得见。"),
    _one("看破隐形", 2, "effect", reach="自己", note="看得见隐形的东西，1 小时。"),
    _focus("蛛行术", 2, "effect", reach="触摸", note="在墙和天花板上走，手也空着，1 小时。"),
    _focus("漂浮术", 2, "effect", reach="60 尺", note="把一个人或者东西升到 20 尺高，不愿意的过体质豁免，10 分钟。"),
    _focus("变巨缩小术", 2, "effect", reach="30 尺", note="变大：武器多 1d4，力量检定和豁免有优势。变小：反过来。1 分钟。"),
    _focus("强化属性", 2, "effect", reach="触摸", note="选一项属性，1 小时内它的检定有优势。"),
    _focus("魔化武器", 2, "effect", reach="触摸", cast="附赠动作", note="一件普通武器变成 +1 的魔法武器，1 小时。四环 +2，六环 +3。"),
    _focus("树肤术", 2, "effect", condition="树肤", reach="触摸", note="护甲等级至少是 16，1 小时。"),
    _focus("月华之光", 2, "save", "2d10", "光耀", save="con", half=True, more="1d10", reach="120 尺，5 尺半径", note="走进去或者在里面开始自己这一轮就要豁免。"),
    _focus("行动无踪", 2, "effect", reach="自己，30 尺", note="你和同伴的隐匿检定加 10，1 小时。"),
    # ---------------------------------------------------------------- third ring
    _one("火球术", 3, "save", "8d6", "火焰", save="dex", half=True, more="1d6", reach="150 尺，20 尺半径"),
    _one("闪电束", 3, "save", "8d6", "闪电", save="dex", half=True, more="1d6", reach="100 尺直线"),
    _focus("催眠图纹", 3, "save", save="wis", condition="失能", rounds=_MINUTE, reach="120 尺，30 尺见方", note="没过的愣在原地，受伤或者被摇醒才回过神。"),
    _focus("缓慢术", 3, "save", save="wis", condition="减速", rounds=_MINUTE, again=True, reach="120 尺，40 尺见方", note="最多六个目标，每轮结束可以再豁免。"),
    _focus("臭云术", 3, "save", save="con", condition="中毒", rounds=1, reach="90 尺，20 尺半径", note="在里面开始自己一轮的人要豁免，没过就这一轮光顾着反胃，做不了动作。"),
    _focus("雪雨暴", 3, "save", save="dex", condition="倒地", reach="150 尺，40 尺半径", note="又滑又看不清。在里面施法要专注的，还要过体质豁免。"),
    _one("反制法术", 3, "effect", reach="60 尺", cast="反应", note="打断三环以下的法术，更高的要做施法属性检定。"),
    _one("解除魔法", 3, "effect", reach="120 尺", note="结束三环以下的法术，更高的要做施法属性检定。"),
    _focus("飞行术", 3, "effect", condition="飞行", rounds=_TEN_MINUTES, reach="触摸", note="飞行速度 60 尺，10 分钟。每高一环多一个人。"),
    _focus("加速术", 3, "effect", condition="加速", rounds=_MINUTE, reach="30 尺", note="速度加倍，护甲等级加 2，每轮多一个动作。结束后歇一轮。"),
    _one("闪现术", 3, "effect", reach="自己", note="每轮结束掷 d20，11 以上就躲进另一个位面，下一轮再回来，1 分钟。"),
    _one("回生术", 3, "effect", reach="触摸", note="一分钟内死去的人恢复 1 点生命。要一颗值 300 金币的钻石。"),
    _focus("灵体卫士", 3, "save", "3d8", "光耀", save="wis", half=True, more="1d8", reach="自己，15 尺半径", note="敌人走进来或者在里面开始自己这一轮就要豁免，10 分钟。"),
    _one("群体治愈真言", 3, "heal", "1d4", add_ability=True, more="1d4", reach="60 尺", cast="附赠动作", note="最多六个人。"),
    _one("移除诅咒", 3, "effect", reach="触摸", note="解开一个人或者一样东西上的诅咒。"),
    _focus("降咒", 3, "save", save="wis", reach="触摸", note="一项属性的检定和豁免有劣势，或者打你有劣势，或者每轮可能白白浪费动作。1 分钟。"),
    _focus("恐惧术", 3, "save", save="wis", condition="恐慌", rounds=_MINUTE, reach="30 尺锥形", note="失败的丢下手里的东西逃跑，看不见你时每轮可以再豁免。"),
    _focus("吸血鬼之触", 3, "attack", "3d6", "黯蚀", more="1d6", reach="触摸", note="你恢复造成伤害的一半（自动算）。1 分钟内每轮可以用动作再来一次。"),
    _focus("召雷术", 3, "save", "3d10", "闪电", save="dex", half=True, more="1d10", reach="120 尺", note="之后每轮可以用动作再召一道，10 分钟。"),
    _one("操纵死尸", 3, "effect", reach="10 尺", cast="1 分钟", note="一具尸骨变成听你话的骷髅或者僵尸，24 小时。"),
    _one("亡者交谈", 3, "effect", reach="10 尺", note="问死者五个问题，他只知道生前知道的事。"),
    _one("昼明术", 3, "effect", reach="60 尺，60 尺半径", note="像白天一样亮，1 小时。"),
    _one("水下呼吸", 3, "effect", reach="30 尺", ritual=True, note="最多十个人在水里也能呼吸，24 小时。"),
    _one("短讯术", 3, "effect", reach="不限", note="给认识的人送二十五个字，对方可以马上回。"),
    _one("微型小屋", 3, "effect", reach="自己，10 尺", cast="1 分钟", ritual=True, note="一个暖和干燥的圆顶，外面看不进来，8 小时。"),
    # ---------------------------------------------------------------- fourth ring
    _one("冰风暴", 4, "save", "2d8+4d6", "冷冻", save="dex", half=True, more="1d8", reach="300 尺，20 尺半径", note="其中 2d8 是钝击伤害。地上变得难走。"),
    _focus("火墙术", 4, "save", "5d8", "火焰", save="dex", half=True, more="1d8", reach="120 尺，60 尺长", note="挨着有热的那一面结束一轮，或者穿过去，也受这么多伤。"),
    _one("枯萎术", 4, "save", "8d8", "黯蚀", save="con", half=True, more="1d8", reach="30 尺", note="对植物最厉害。"),
    _focus("放逐术", 4, "save", save="cha", condition="失能", rounds=_MINUTE, reach="60 尺", note="没过的送去别的地方，满一分钟就回不来了（如果本来就不是这里的）。"),
    _focus("变形术", 4, "save", save="wis", reach="60 尺", note="把一个人或者敌人变成野兽，用野兽的数字和生命，1 小时。"),
    _focus("高等隐形术", 4, "effect", condition="隐形", rounds=_MINUTE, reach="触摸", note="隐形 1 分钟，攻击和施法也不会现形。"),
    _focus("石肤术", 4, "effect", condition="石肤", reach="触摸", note="普通武器的伤害减半，1 小时。要值 100 金币的钻石粉。"),
    _focus("黑触手", 4, "save", "3d6", "钝击", save="dex", condition="束缚", rounds=_MINUTE, reach="90 尺，20 尺见方", note="缠住的人每轮再受 3d6。用动作做力量或敏捷检定挣脱。"),
    _one("任意门", 4, "effect", reach="500 尺", note="带一个人瞬间到你说得出的地方。"),
    _one("防死结界", 4, "effect", condition="防死结界", reach="触摸", note="目标下一次生命要降到 0 时，剩 1 点。8 小时。"),
    _one("行动自如", 4, "effect", reach="触摸", note="难走的地方、魔法、绳子都困不住，1 小时。"),
    _focus("召唤林地生物", 4, "effect", reach="60 尺", note="来几个精类生物帮忙，具体是谁由主持人决定，1 小时。"),
    # ---------------------------------------------------------------- fifth ring
    _one("寒冰锥", 5, "save", "8d8", "冷冻", save="con", half=True, more="1d8", reach="60 尺锥形"),
    _one("烈焰打击", 5, "save", "8d6", "火焰", save="dex", half=True, more="1d6", reach="60 尺，10 尺半径", note="一半是火焰，一半是光耀。"),
    _focus("杀云术", 5, "save", "5d8", "毒素", save="con", half=True, more="1d8", reach="120 尺，20 尺半径", note="每轮飘远 10 尺，在里面开始自己一轮的人要再豁免。"),
    _focus("怪物定身术", 5, "save", save="wis", condition="麻痹", rounds=_MINUTE, again=True, reach="90 尺", note="什么生物都行，除了不死生物。每轮结束可以再豁免。"),
    _focus("支配人类", 5, "save", save="wis", condition="魅惑", rounds=_MINUTE, reach="60 尺", note="对方听你的，每次受伤可以再豁免。"),
    _one("群体疗伤术", 5, "heal", "3d8", add_ability=True, more="1d8", reach="60 尺", note="最多六个人。"),
    _one("高等复原术", 5, "effect", reach="触摸", note="去掉一级力竭，或者魅惑、石化、诅咒、属性和生命上限的损失。要值 100 金币的钻石粉。"),
    _one("死者复活", 5, "effect", reach="触摸", cast="1 小时", note="死了十天以内的人活过来。要一颗值 500 金币的钻石。"),
    _focus("力场墙", 5, "effect", reach="120 尺", note="一面看不见的墙，什么也打不穿，10 分钟。"),
    _one("通神术", 5, "effect", reach="自己", cast="1 分钟", ritual=True, note="问神三个能用是或不是回答的问题。"),
    _one("传送法阵", 5, "effect", reach="10 尺", cast="1 分钟", note="画一个圈，通往你知道记号的另一个圈。"),
    # ---------------------------------------------------------------- sixth to ninth ring
    _one("连锁闪电", 6, "save", "10d8", "闪电", save="dex", half=True, reach="150 尺", note="先打一个，再跳到三个旁边的目标。每高一环多一个。"),
    _one("解离术", 6, "save", "10d6+40", "力场", save="dex", more="3d6", reach="60 尺", note="生命降到 0 的话，只剩一撮灰。"),
    _one("治疗术", 6, "heal", "70", more="10", reach="60 尺", note="还能去掉目盲、耳聋和疾病。"),
    _focus("日炎射线", 6, "save", "6d8", "光耀", save="con", half=True, condition="目盲", rounds=1, reach="60 尺直线", note="每轮可以用动作再放一道，1 分钟。"),
    _one("群体暗示术", 6, "save", save="wis", condition="魅惑", reach="60 尺", note="最多十二个人，不用专注，24 小时。"),
    _one("真知术", 6, "effect", reach="触摸", note="看穿黑暗、隐形、幻象和变形，1 小时。"),
    _one("指间死亡", 7, "save", "7d8+30", "黯蚀", save="con", half=True, reach="60 尺", note="死掉的人类会变成听你话的僵尸。"),
    _one("火焰风暴", 7, "save", "7d10", "火焰", save="dex", half=True, reach="150 尺，十块 10 尺立方"),
    _one("延迟火球", 7, "save", "12d6", "火焰", save="dex", half=True, more="1d6", concentration=True, reach="150 尺，20 尺半径", note="每等一轮多 1d6，最多等 1 分钟。"),
    _one("传送术", 7, "effect", reach="10 尺", note="带八个人去你知道的地方，不太熟就可能偏一点。"),
    _one("复生术", 7, "effect", reach="触摸", cast="1 小时", note="死了一百年以内的人活过来，缺什么都长好。要一颗值 1000 金币的钻石。"),
    _one("日炎爆", 8, "save", "12d6", "光耀", save="con", half=True, condition="目盲", rounds=_MINUTE, again=True, reach="150 尺，60 尺半径"),
    _focus("支配怪物", 8, "save", save="wis", condition="魅惑", reach="60 尺", note="什么生物都行，1 小时，每次受伤可以再豁免。"),
    _one("律令震慑", 8, "effect", reach="60 尺", note="生命不超过 150 的目标直接震慑，每轮结束体质豁免。"),
    _one("流星爆", 9, "save", "20d6+20d6", "火焰", save="dex", half=True, reach="1 里，四处 40 尺半径", note="一半是火焰，一半是钝击。"),
    _one("律令死亡", 9, "effect", reach="60 尺", note="生命不超过 100 的目标直接死去。"),
    _one("群体治疗术", 9, "heal", "700", reach="60 尺", note="一共 700 点，分给几个人：选好人以后每人各掷，超过的请主持人改。"),
    _one("时间停止", 9, "effect", reach="自己", note="别人都停下，你连着走 1d4+1 轮。"),
    _one("许愿术", 9, "effect", reach="自己", note="复制一个八环以下的法术，或者说出一个愿望，后果由主持人决定。"),
)}

# Where the 2024 rules changed the numbers.
_IN_2024 = {
    "疗伤术": {"dice": "2d8", "more": "2d8"}, "治愈真言": {"dice": "2d4", "more": "2d4"}, "群体治愈真言": {"dice": "2d4"}, "群体疗伤术": {"dice": "5d8"},
    "恶言相加": {"dice": "1d6"}, "致伤术": {"how": "save", "dice": "2d10", "save": "con", "half": True},
    "毒气喷涌": {"how": "attack", "save": "", "reach": "30 尺"}, "寒冷之触": {"dice": "1d10", "reach": "触摸"}, "电爪": {"note": "命中后目标这一轮不能借机攻击。"},
    "睡眠术": {"how": "save", "dice": "", "more": "", "save": "wis", "condition": "失能", "rounds": _MINUTE, "again": True, "concentration": True,
            "reach": "60 尺，5 尺半径", "note": "没过的先晕乎一轮，再没过一次就睡着，受伤或被叫醒就醒。"},
    "灵体武器": {"concentration": True}, "燃火术": {"cast": "附赠动作", "reach": "60 尺", "note": "附赠动作点着，之后每轮用动作扔出去。"},
    "橡棍术": {"note": "1 分钟内，手里的短棒或长棍用施法属性命中，伤害骰变成 d8，5、11、17 级再变大，也可以改成力场伤害。"},
    "树肤术": {"cast": "附赠动作", "concentration": False, "note": "护甲等级至少是 17，1 小时。"},
    "神导术": {"note": "选一项技能，1 分钟内它的检定都加 1d4。"}, "虚假生命": {"dice": "2d4+4"}, "烈焰打击": {"dice": "10d6"},
}


def spell_facts(name: str, edition: str = "2014") -> KnownSpell:
    known = SPELLS[name]
    return replace(known, **_IN_2024[name]) if edition == "2024" and name in _IN_2024 else known  # type: ignore[arg-type]


# What a newcomer of each class starts with. The first ones come first; higher spells only once they can be cast.
STARTER_SPELLS: dict[str, tuple[str, ...]] = {
    "吟游诗人": ("恶言相加", "魔法伎俩", "治愈真言", "狂笑术", "雷鸣波", "魅惑人类", "粉碎音波", "隐形术", "催眠图纹", "恐惧术", "高等隐形术", "群体疗伤术", "怪物定身术", "群体暗示术", "传送术",
              "律令震慑", "律令死亡"),
    "牧师": ("圣火术", "神导术", "光亮术", "疗伤术", "祝福术", "引导箭", "治愈真言", "虔诚护盾", "灵体武器", "次级复原术", "援助术", "灵体卫士", "回生术", "防死结界", "放逐术", "群体疗伤术", "烈焰打击",
            "死者复活", "治疗术", "火焰风暴", "复生术", "日炎爆", "群体治疗术"),
    "德鲁伊": ("燃火术", "德鲁伊伎俩", "纠缠术", "疗伤术", "妖火", "神莓术", "雷鸣波", "月华之光", "行动无踪", "炽焰法球", "召雷术", "昼明术", "冰风暴", "变形术", "群体疗伤术", "日炎射线", "火焰风暴", "日炎爆"),
    "圣武士": ("疗伤术", "虔诚护盾", "灼热斩击", "祝福术", "防护善恶", "神恩", "次级复原术", "援助术", "魔化武器", "回生术", "解除魔法", "防死结界", "放逐术", "高等复原术"),
    "游侠": ("猎人印记", "疗伤术", "神莓术", "云雾术", "行动无踪", "沉默术", "树肤术", "召雷术", "行动自如", "石肤术"),
    "术士": ("火焰箭", "电爪", "法师之手", "魔法伎俩", "护盾术", "燃烧之手", "七彩法球", "灼热射线", "迷踪步", "火球术", "反制法术", "高等隐形术", "冰风暴", "寒冰锥", "连锁闪电", "解离术", "延迟火球",
            "日炎爆", "许愿术"),
    "邪术师": ("魔能爆", "次级幻象", "妖术", "魅惑人类", "地狱叱喝", "迷踪步", "人类定身术", "吸血鬼之触", "恐惧术", "放逐术", "枯萎术", "怪物定身术"),
    "法师": ("火焰箭", "法师之手", "光亮术", "飞弹术", "护盾术", "法师护甲", "睡眠术", "侦测魔法", "燃烧之手", "灼热射线", "蛛网术", "迷踪步", "隐形术",
            "火球术", "反制法术", "飞行术", "加速术", "冰风暴", "变形术", "高等隐形术", "寒冰锥", "怪物定身术", "力场墙", "连锁闪电", "解离术", "指间死亡", "传送术", "日炎爆", "流星爆", "时间停止"),
}


# The same spells under the names other translations give them.
SPELLS_ALSO_CALLED = {
    "魔法飞弹": "飞弹术", "法术反制": "反制法术", "次级幻影": "次级幻象", "不谐低语": "嘶声低语", "治疗真言": "治愈真言", "群体治疗真言": "群体治愈真言",
    "治疗伤口": "疗伤术", "治疗轻伤": "疗伤术", "隐身术": "隐形术", "高等隐身术": "高等隐形术", "闪电箭": "闪电束", "闪电链": "连锁闪电", "连环闪电": "连锁闪电",
    "雾云术": "云雾术", "迷雾步": "迷踪步", "猎人标记": "猎人印记", "魔能冲击": "魔能爆", "寒冰射线": "冷冻射线", "冰冻射线": "冷冻射线", "神圣火焰": "圣火术",
}
