"""Common spells and class features, in our own words: enough to start playing, and all of it can be edited on the card."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KnownSpell:
    name: str
    level: int
    how: str  # attack | save | heal | hit | effect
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
    condition: str = ""
    reach: str = ""
    cast: str = "动作"
    note: str = ""


SPELLS = {one.name: one for one in (
    KnownSpell("火焰箭", 0, "attack", "1d10", "火焰", grows="dice", reach="120 尺", note="能点燃没人拿着的东西。"),
    KnownSpell("冷冻射线", 0, "attack", "1d8", "冷冻", grows="dice", reach="60 尺", note="命中后，目标到你下一轮开始前速度少 10 尺。"),
    KnownSpell("电爪", 0, "attack", "1d8", "闪电", grows="dice", reach="触摸", note="打穿金属甲的有优势。命中后目标这一轮没有反应。"),
    KnownSpell("魔能爆", 0, "attack", "1d10", "力场", grows="shots", reach="120 尺", note="5、11、17 级各多一束，每束分别掷。"),
    KnownSpell("圣火术", 0, "save", "1d8", "光耀", save="dex", grows="dice", reach="60 尺", note="掩体不起作用。"),
    KnownSpell("恶言相加", 0, "save", "1d4", "心灵", save="wis", grows="dice", reach="60 尺", note="失败的目标下一次攻击有劣势。"),
    KnownSpell("毒气喷涌", 0, "save", "1d12", "毒素", save="con", grows="dice", reach="10 尺"),
    KnownSpell("燃火术", 0, "attack", "1d8", "火焰", grows="dice", reach="30 尺", note="掌心里的一团火，不扔出去时也能照亮 10 尺。"),
    KnownSpell("光亮术", 0, "effect", reach="触摸", note="一件东西发光 1 小时，20 尺明亮。"),
    KnownSpell("法师之手", 0, "effect", reach="30 尺", note="一只看不见的手，能开门、拿 10 磅以下的东西，1 分钟。"),
    KnownSpell("次级幻象", 0, "effect", reach="30 尺", note="一个声音或者 5 尺见方的静止影像，1 分钟。"),
    KnownSpell("魔法伎俩", 0, "effect", reach="10 尺", note="点灯、弄干净、变个小玩意儿。"),
    KnownSpell("神导术", 0, "effect", reach="触摸", concentration=True, note="目标 1 分钟内一次属性检定加 1d4。"),
    KnownSpell("修复术", 0, "effect", reach="触摸", cast="1 分钟", note="接好一处断裂或破口。"),
    KnownSpell("德鲁伊伎俩", 0, "effect", reach="30 尺", note="看出明天的天气，让花开，点灭小火。"),
    KnownSpell("飞弹术", 1, "hit", "1d4+1", "力场", shots=3, more_shots=1, reach="120 尺", note="三发飞弹，不用掷命中，可以分给不同的目标。"),
    KnownSpell("燃烧之手", 1, "save", "3d6", "火焰", save="dex", half=True, more="1d6", reach="15 尺锥形"),
    KnownSpell("雷鸣波", 1, "save", "2d8", "雷鸣", save="con", half=True, more="1d8", reach="15 尺立方", note="失败的还会被推开 10 尺。300 尺外都听得见。"),
    KnownSpell("睡眠术", 1, "effect", "5d8", more="2d8", reach="90 尺，20 尺半径", note="掷出的总数按生命从低到高依次放倒，受伤或被叫醒就醒。"),
    KnownSpell("法师护甲", 1, "effect", reach="触摸", note="没穿甲的目标护甲等级变成 13+敏捷，8 小时。"),
    KnownSpell("护盾术", 1, "effect", reach="自己", cast="反应", note="护甲等级加 5，直到你下一轮开始，也挡得住触发它的那一下。"),
    KnownSpell("侦测魔法", 1, "effect", reach="自己，30 尺", concentration=True, note="感觉得到附近的魔法，10 分钟。可以作为仪式施放。"),
    KnownSpell("魅惑人类", 1, "save", save="wis", condition="魅惑", reach="30 尺", note="1 小时。在打架时对方豁免有优势，过后知道自己被迷过。"),
    KnownSpell("疗伤术", 1, "heal", "1d8", add_ability=True, more="1d8", reach="触摸"),
    KnownSpell("治愈真言", 1, "heal", "1d4", add_ability=True, more="1d4", reach="60 尺", cast="附赠动作"),
    KnownSpell("祝福术", 1, "effect", reach="30 尺", concentration=True, note="最多三个人，攻击和豁免都加 1d4，1 分钟。"),
    KnownSpell("引导箭", 1, "attack", "4d6", "光耀", more="1d6", reach="120 尺", note="命中后，下一个打这个目标的人有优势。"),
    KnownSpell("命令术", 1, "save", save="wis", reach="60 尺", note="一个词的命令：过来、放下、逃、趴下、停。失败的目标下一轮照做。"),
    KnownSpell("虔诚护盾", 1, "effect", reach="60 尺", concentration=True, cast="附赠动作", note="目标护甲等级加 2，10 分钟。"),
    KnownSpell("致伤术", 1, "attack", "3d10", "黯蚀", more="1d10", reach="触摸"),
    KnownSpell("纠缠术", 1, "save", save="str", condition="束缚", concentration=True, reach="90 尺，20 尺见方", note="用动作再做一次力量检定可以挣脱。"),
    KnownSpell("妖火", 1, "save", save="dex", concentration=True, reach="60 尺，20 尺见方", note="失败的发光，打它们有优势，也藏不起来。1 分钟。"),
    KnownSpell("神莓术", 1, "effect", reach="触摸", note="十颗莓果，每颗恢复 1 点生命，也够一天吃的。"),
    KnownSpell("猎人印记", 1, "effect", reach="90 尺", concentration=True, cast="附赠动作", note="你的武器打中它多 1d6 伤害，追踪它有优势。"),
    KnownSpell("妖术", 1, "effect", reach="90 尺", concentration=True, cast="附赠动作", note="你打中它多 1d6 黯蚀伤害，再选一项属性，它的检定有劣势。"),
    KnownSpell("地狱叱喝", 1, "save", "2d10", "火焰", save="dex", half=True, more="1d10", reach="60 尺", cast="反应", note="有人伤了你的时候用。"),
    KnownSpell("嘶声低语", 1, "save", "3d6", "心灵", save="wis", half=True, more="1d6", reach="60 尺", note="失败的要马上用反应逃开。"),
    KnownSpell("狂笑术", 1, "save", save="wis", condition="倒地", concentration=True, reach="30 尺", note="笑得站不起来，每轮结束和受伤时可以再豁免。"),
    KnownSpell("英雄气概", 1, "effect", reach="触摸", concentration=True, note="不会恐慌，每轮开始得到等于施法属性的临时生命，1 分钟。"),
    KnownSpell("防护善恶", 1, "effect", reach="触摸", concentration=True, note="怪异、邪魔、元素、妖精、不死打目标有劣势，10 分钟。"),
    KnownSpell("灼热斩击", 1, "effect", "1d6", "火焰", more="1d6", concentration=True, reach="自己", cast="附赠动作", note="下一次武器命中多这些伤害，目标每轮还会烧着。"),
    KnownSpell("迷踪步", 2, "effect", reach="自己，30 尺", cast="附赠动作", note="瞬间移到 30 尺内看得见的空地。"),
    KnownSpell("灼热射线", 2, "attack", "2d6", "火焰", shots=3, more_shots=1, reach="120 尺", note="三道射线，分别掷命中。每高一环多一道。"),
    KnownSpell("粉碎音波", 2, "save", "3d8", "雷鸣", save="con", half=True, more="1d8", reach="60 尺，10 尺半径"),
    KnownSpell("蛛网术", 2, "save", save="dex", condition="束缚", concentration=True, reach="60 尺，20 尺见方", note="会烧着。用动作做力量检定可以挣脱。"),
    KnownSpell("隐形术", 2, "effect", reach="触摸", concentration=True, note="隐形 1 小时，攻击或施法就现形。"),
    KnownSpell("镜影术", 2, "effect", reach="自己", note="三个分身替你挨打，1 分钟。"),
    KnownSpell("人类定身术", 2, "save", save="wis", condition="麻痹", concentration=True, reach="60 尺", note="每轮结束可以再豁免。每高一环多一个目标。"),
    KnownSpell("灵体武器", 2, "attack", "1d8", "力场", add_ability=True, reach="60 尺", cast="附赠动作", note="持续 1 分钟，每轮可以用附赠动作移动它再打。"),
    KnownSpell("次级复原术", 2, "effect", reach="触摸", note="解除目盲、耳聋、麻痹、中毒中的一种，或者一种病。"),
    KnownSpell("援助术", 2, "effect", reach="30 尺", note="最多三个人，生命上限和现有生命各加 5，8 小时。"),
    KnownSpell("沉默术", 2, "effect", reach="120 尺，20 尺半径", concentration=True, note="里面没有声音，也施放不了要念咒的法术。"),
    KnownSpell("月华之光", 2, "save", "2d10", "光耀", save="con", half=True, more="1d10", concentration=True, reach="120 尺，5 尺半径", note="走进去或者在里面开始自己这一轮就要豁免。"),
    KnownSpell("行动无踪", 2, "effect", reach="自己，30 尺", concentration=True, note="你和同伴的隐匿检定加 10，1 小时。"),
    KnownSpell("火球术", 3, "save", "8d6", "火焰", save="dex", half=True, more="1d6", reach="150 尺，20 尺半径"),
    KnownSpell("闪电束", 3, "save", "8d6", "闪电", save="dex", half=True, more="1d6", reach="100 尺直线"),
    KnownSpell("反制法术", 3, "effect", reach="60 尺", cast="反应", note="打断三环以下的法术，更高的要做施法属性检定。"),
    KnownSpell("解除魔法", 3, "effect", reach="120 尺", note="结束三环以下的法术，更高的要做施法属性检定。"),
    KnownSpell("飞行术", 3, "effect", reach="触摸", concentration=True, note="飞行速度 60 尺，10 分钟。"),
    KnownSpell("加速术", 3, "effect", reach="30 尺", concentration=True, note="速度加倍，护甲等级加 2，每轮多一个动作。结束后歇一轮。"),
    KnownSpell("回生术", 3, "effect", reach="触摸", note="一分钟内死去的人恢复 1 点生命。要一颗值 300 金币的钻石。"),
    KnownSpell("灵体卫士", 3, "save", "3d8", "光耀", save="wis", half=True, more="1d8", concentration=True, reach="自己，15 尺半径", note="敌人走进来或者在里面开始自己这一轮就要豁免。"),
    KnownSpell("群体治愈真言", 3, "heal", "1d4", add_ability=True, more="1d4", reach="60 尺", cast="附赠动作", note="最多六个人。"),
    KnownSpell("恐惧术", 3, "save", save="wis", condition="恐慌", concentration=True, reach="30 尺锥形", note="失败的丢下手里的东西逃跑。"),
    KnownSpell("吸血鬼之触", 3, "attack", "3d6", "黯蚀", more="1d6", concentration=True, reach="触摸", note="你恢复造成伤害的一半。"),
    KnownSpell("召雷术", 3, "save", "3d10", "闪电", save="dex", half=True, more="1d10", concentration=True, reach="120 尺", note="之后每轮可以用动作再召一道。"),
)}

# What a newcomer of each class starts with. The first ones come first; higher spells only once they can be cast.
STARTER_SPELLS: dict[str, tuple[str, ...]] = {
    "吟游诗人": ("恶言相加", "魔法伎俩", "治愈真言", "狂笑术", "雷鸣波", "魅惑人类", "粉碎音波", "隐形术", "恐惧术"),
    "牧师": ("圣火术", "神导术", "光亮术", "疗伤术", "祝福术", "引导箭", "治愈真言", "灵体武器", "次级复原术", "灵体卫士", "回生术"),
    "德鲁伊": ("燃火术", "德鲁伊伎俩", "纠缠术", "疗伤术", "妖火", "神莓术", "月华之光", "行动无踪", "召雷术"),
    "圣武士": ("疗伤术", "虔诚护盾", "灼热斩击", "防护善恶", "次级复原术", "援助术"),
    "游侠": ("猎人印记", "疗伤术", "神莓术", "行动无踪", "沉默术"),
    "术士": ("火焰箭", "电爪", "法师之手", "魔法伎俩", "护盾术", "燃烧之手", "灼热射线", "迷踪步", "火球术", "反制法术"),
    "邪术师": ("魔能爆", "次级幻象", "妖术", "魅惑人类", "地狱叱喝", "迷踪步", "人类定身术", "吸血鬼之触", "恐惧术"),
    "法师": ("火焰箭", "法师之手", "光亮术", "飞弹术", "护盾术", "法师护甲", "睡眠术", "侦测魔法", "燃烧之手", "灼热射线", "蛛网术", "迷踪步",
            "火球术", "反制法术", "飞行术"),
}


@dataclass(frozen=True, slots=True)
class Feature:
    """``uses`` may name an ability or ``level``; a number stands for itself; empty means there is nothing to count."""

    level: int
    name: str
    note: str
    uses: str = ""
    rest: str = ""  # short | long


FEATURES: dict[str, tuple[Feature, ...]] = {
    "野蛮人": (
        Feature(1, "狂暴", "附赠动作，1 分钟：力量检定和豁免有优势，力量近战伤害加 2，挥砍、穿刺、钝击伤害减半。", "2", "long"),
        Feature(2, "鲁莽攻击", "这一轮的力量近战攻击有优势，但别人打你也有优势。"),
        Feature(2, "危险感知", "看得见的危险，敏捷豁免有优势。"),
        Feature(5, "额外攻击", "一次攻击动作可以打两下。"),
    ),
    "吟游诗人": (
        Feature(1, "诗人激励", "附赠动作，给 60 尺内一个人一颗 1d6，10 分钟内加在一次检定、攻击或豁免上。", "cha", "long"),
        Feature(2, "万事通", "不熟练的检定也加一半熟练加值。"),
        Feature(2, "休憩之歌", "短休时，花了生命骰的同伴多恢复 1d6。"),
        Feature(3, "专精", "两项技能的熟练加值加倍。"),
    ),
    "牧师": (
        Feature(1, "神圣领域", "选好你侍奉的神和领域，把它给的能力写在这里。"),
        Feature(2, "引导神力", "驱散不死：30 尺内的不死生物过不了感知豁免就逃开，1 分钟。", "1", "short"),
    ),
    "德鲁伊": (
        Feature(1, "德鲁伊语", "懂得德鲁伊的秘密语言，会留下和看出暗记。"),
        Feature(2, "荒野形态", "变成见过的野兽，时间是等级的一半（小时）。", "2", "short"),
    ),
    "战士": (
        Feature(1, "战斗风格", "选一种，例如防御（穿甲时护甲等级加 1）或对决（单手武器伤害加 2）。"),
        Feature(1, "回气", "附赠动作，恢复 1d10+等级 点生命。", "1", "short"),
        Feature(2, "动作如潮", "这一轮多一个动作。", "1", "short"),
        Feature(3, "武术范型", "选一条路，例如勇士（掷出 19 也算重击）。"),
        Feature(5, "额外攻击", "一次攻击动作可以打两下。"),
    ),
    "武僧": (
        Feature(1, "武艺", "徒手和武僧武器可以用敏捷，伤害至少 1d4。攻击后可以用附赠动作再打一拳。"),
        Feature(2, "气", "花 1 点：疾风连击（附赠动作打两拳）、坚强防御（闪避）、疾步如风（撤离或冲刺）。", "level", "short"),
        Feature(3, "拨挡飞弹", "用反应减少远程武器伤害 1d10+敏捷+等级。"),
        Feature(5, "额外攻击", "一次攻击动作可以打两下。"),
    ),
    "圣武士": (
        Feature(1, "神圣感知", "感觉得到 60 尺内的天界生物、邪魔和不死生物。", "cha", "long"),
        Feature(1, "圣疗", "触摸治伤，一共能恢复等级×5 点生命。这里每格代表 1 点。", "level5", "long"),
        Feature(2, "至圣斩", "武器命中后花一个法术位，多 2d8 光耀伤害，每高一环多 1d8。"),
        Feature(5, "额外攻击", "一次攻击动作可以打两下。"),
    ),
    "游侠": (
        Feature(1, "宿敌", "选一类敌人，追踪它们、回想它们的事有优势。"),
        Feature(1, "自然探索者", "选一种地形，在那里赶路、找吃的都不会迷路。"),
        Feature(2, "战斗风格", "选一种，例如箭术（远程武器命中加 2）。"),
        Feature(5, "额外攻击", "一次攻击动作可以打两下。"),
    ),
    "游荡者": (
        Feature(1, "偷袭", "每轮一次。攻击有优势，或者目标身边 5 尺有你的同伴时，灵巧或远程武器多 {sneak}d6 伤害。"),
        Feature(1, "专精", "两项技能的熟练加值加倍。"),
        Feature(1, "盗贼黑话", "懂得行里的暗语和记号。"),
        Feature(2, "灵巧动作", "附赠动作可以冲刺、撤离或者躲藏。"),
        Feature(5, "直觉闪避", "看得见的人打中你，用反应让伤害减半。"),
    ),
    "术士": (
        Feature(1, "术法起源", "你的魔法从哪里来，例如龙族血脉或狂野魔法。"),
        Feature(2, "术法点", "可以换成法术位，3 级起也能改变法术的效果。", "level", "long"),
    ),
    "邪术师": (
        Feature(1, "异界宗主", "和你做交易的是谁，例如邪魔、至高妖精或旧日支配者。"),
        Feature(2, "魔能祈唤", "选两项，例如魔能爆每束加魅力调整值的伤害。"),
    ),
    "法师": (
        Feature(1, "奥术回想", "每天一次，短休后恢复几个法术位，环数加起来不超过等级的一半（向上取整）。", "1", "long"),
        Feature(2, "奥术传承", "选一个学派，例如塑能（自己的法术不会伤到同伴）。"),
    ),
}
