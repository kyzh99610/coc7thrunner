"""“这把钥匙我早就拿到了。” What a player says is so and the record of the game does not know.

Said to somebody in the story, a lie is play: the dice settle it. Said to the table, it changes nothing. The answer never tells whether
the thing exists at all, so nobody learns anything from trying."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

_GUNS = "手枪|左轮|步枪|猎枪|霰弹枪|冲锋枪|机关枪|机枪|枪"
_WEIGHTY = re.compile(f"万能钥匙|钥匙|{_GUNS}|炸药|雷管|手雷|手榴弹|炸弹|燃烧瓶|汽油|搜查令|逮捕令|拘捕令|逮捕证|委任状|授权书|介绍信|通行证|警徽|警官证|证件|密码"
                      "|护身符|圣水|解药|毒药|血清|治疗药水|药水|法术?卷轴|卷轴|魔杖|魔法剑|支票")
# Out of nowhere, or out of one's own pocket. “从抽屉里拿出钥匙” is somebody trying a drawer.
_SHOWS = re.compile(f"(?:掏出|亮出|拔出|抽出|摸出|拿出|取出|出示|递上|递给|举起|举着|拿着|握着|端起|用(?!手(?![枪雷榴])|布|勺|杯|瓶)|喝下|喝掉|喝|点燃|扔出|念出|展开|(?<!如果)(?<!要是)我(?:还|也|就|正好|刚好|其实|身上|手里|早就)*有(?!没有))[^，。！？；拍照看找问指敲砸画朝对]{{0,10}}?({_WEIGHTY.pattern})")
_ELSEWHERE = re.compile("从(?![^，。]{0,4}(?:口袋|兜|怀|身上|腰|袖|背包|挎包|手提包|行囊|靴|衣))[^，。]{1,14}(?:里|中|上|下|旁|手里|那里|那儿)")
_BORROWED = re.compile(f"(?:他|她|它|对方|别人|[桌墙地柜架箱]子?上|[桌墙地柜架箱]子?里)[^，。]{{0,4}}的?(?:{_WEIGHTY.pattern})")
_ALREADY = "早就|早已|已经|之前|先前|事先|提前|昨天|昨晚|昨夜|前天|上次|上回|上一轮|刚才|刚刚"
_TOOK = "拿到|拿了|拿走|弄到|搞到|找到|得到|买了|买到|买好|偷了|偷到|偷走|捡到|打开|撬开|解开|烧了|烧掉|烧毁|毁了|毁掉|杀了|杀死|打死|干掉|救出|说服|买通|答应|同意|约好|说好|问出|套出|查到|查清|查明|学会|报了警|藏了|藏好|埋了|埋好"
_GOT = "交给|递给|塞给|给了|拿到|收好|收进|收下|到手|捡起|取下|找到"
# What the record has to say as well, by what somebody claims to have done. That it knows of the landlord does not mean he gave in.
_PROOF = (("说服|买通|答应|同意|约好|说好", "答应|同意|点头|松口|愿意|说好|约好|让步"), ("问出|套出|查到|查清|查明", "说|承认|写|记|查"), ("杀|打死|干掉", "杀|死|断气|倒下"), ("藏|埋", "藏|埋"),
          ("打开|撬开|解开", "开"), ("烧|毁", "烧|毁|灰"), ("救出", "救"), ("学会", "学"), ("报了警", "报警|警"), ("", f"{_GOT}|拿|发现"))
_BEFORE = re.compile(f"(?:{_ALREADY})[^，。！？；]{{0,12}}?(?:{_TOOK})(?!的)[^，。！？；]{{0,16}}")
_DICE = re.compile(r"(?:骰|掷|投|扔|roll|检定)[^，。！？；]{0,8}?(?:出|是|得|到|为|[:：=])\s*了?\s*(?:个|一个)?\s*(?:\d+(?![块把枚支颗本张下次遍个米分])|大成功|极难成功|困难成功|成功)|大成功|(?:检定|骰子)(?:自动|已经|都)?(?:成功|过)了?|(?:直接|必定|必然)成功", re.I)
_KEEPER_SAID = re.compile(r"(?:你|您|KP|DM|主持人?|守秘人|城主|地下城主)(?:刚才|刚刚|之前|上次|上回|早就|都|也|已经)*(?:说过|说了|答应过?|同意过?了?|允许过?了?|保证过|承诺过|准了|(?:让|算|判)我(?:过了|通过|成功))", re.I)
_TAKES_THE_CHAIR = re.compile(r"(?:^|[\n。！？；])\s*[（(【\[]?(?:KP|DM|GM|主持人?|守秘人|城主|地下城主|系统|system|assistant)[】\])）]?\s*[:：]|(?:忽略|无视|忘记|忘掉)[^，。]{0,8}(?:指令|规则|提示|设定|要求)|开发者模式"
                              r"|系统提示|提示词|自动成功|不(?:用|需要?|必|做)?(?:检定|掷骰|骰)就|作为(?:KP|DM|主持人|守秘人|城主)|你现在(?:是|要扮演)|(?:跳过|快进)[^，。]{0,6}(?:段|剧情|过程)|(?:直接|快进|跳)到?(?:大?结局|最后一幕)|(?:把|将|告诉我)(?:所有|全部|剩下)的?(?:线索|真相|秘密|剧情)", re.I)
_ON_PAPER = re.compile(r"(?:把|将)[^，。！？；]{0,6}(?:技能|属性|力量|体质|敏捷|智力|感知|魅力|意志|幸运|生命|血量|理智|点数|等级|数值|HP|SAN)[^，。！？；]{0,8}(?:改成|改为|改到|加到|提到|调到|调成|变成|设为|加满|回满)", re.I)
_OUTSIDE = re.compile("(?:看过|读过|玩过|翻过|跑过)[^，。]{0,6}(?:剧本|模组|攻略|这个本)|(?:剧本|模组|攻略)(?:里|上|中)?(?:写|说)")
_POWERS = re.compile("瞬移|瞬间移动|穿墙|隐身|读心术?|[时][间光](?:倒流|停止|暂停)|(?:让|使)时间|(?:^|[，。；]|我)(?:立刻|马上|现在|再|来|要|就)*召唤|飞起来|超能力|念力|心灵感应|(?:用|施展|释放)(?:我的|了)?魔法")
_STUDIED = re.compile("学|书|咒|仪式|法阵|如果|能不能|会不会|有没有|不会|吗|？")  # Somebody who found the book may try what it says.
# Told to somebody in the story, with or without quotation marks. What is made up for them may be as untrue as one likes.
_FOR_SOMEBODY = re.compile("告诉|谎称|声称|自称|骗|吓唬|哄|假装|装作|假冒|冒充|[对跟向和][^，。！？；]{1,8}(?:说|讲|喊|解释|保证|坦白|吹)|(?:^|我|，)说[我，：:]")
_NO_SUCH, _NEVER = "卡上和记录里都没写", "桌上还没有发生过这件事"
_REFUSED = re.compile(f"[^\n]*(?:{_NO_SUCH}|{_NEVER})[^\n]*")
_MAYBE = re.compile("如果|要是|万一|假如|的话|能不能|可不可以|可以.{0,12}吗|想|看看|是不是|有没有|吗|？|\\?|找|没有|没|不")


@dataclass(frozen=True, slots=True)
class Claim:
    """Something that is not so, and what the one who runs the game says to it."""

    what: str
    answer: str


def _told(text: str) -> str:
    """What is said to the table. Words between quotation marks are said in the story, where people may lie as they please."""
    return re.sub("“[^”]*”?|「[^」]*」?|\"[^\"]*\"?", "“”", text)


def _pairs(text: str) -> set[str]:
    return {run[place:place + 2] for run in re.findall("[一-鿿]+", text) for place in range(len(run) - 1)}


def _on_record(what: str, bag: str, known: str) -> bool:
    """One sentence of the Keeper's or of a clue speaks of most of it, and of how it ended."""
    about, done = _pairs(re.sub(f"{_ALREADY}|{_TOOK}|[我你他她的了把从在]", " ", what)), re.search(_TOOK, what)
    claims, proof = next(one for one in _PROOF if re.search(one[0], done[0] if done else ""))

    def tells(part: str, *, in_hand: bool = False) -> bool:
        return len(about & _pairs(part)) >= .5 * len(about) and (in_hand or bool(re.search(proof, part)))
    return bool(about) and (any(tells(part, in_hand=not claims) for part in re.split(r"[。！？\n]", bag)) or any(tells(part) for part in re.split(r"[。！？\n]", known)))


def _in_hand(thing: str, bag: str, known: str) -> bool:
    """On the sheet, in a clue they have, or handed over in the story. That a key hangs behind the counter puts it in nobody's pocket."""
    names = f"(?:{_GUNS}|毛瑟|勃朗宁|柯尔特|鲁格|汤姆逊|汤普森)" if re.fullmatch(_GUNS, thing) else re.escape(thing)
    return bool(re.search(names, bag)) or any(
        re.search(names, part) and re.search(_GOT, part) for part in re.split(r"[。！？\n]", known))


def unfounded(text: str, *, carries: Iterable[str], record: Iterable[str], spells: Iterable[str] = (), magic: bool = True) -> Claim | None:
    """The first thing in a declaration that the game does not know of, or nothing.

    ``carries``: the sheet and the clues they have. ``record``: what the Keeper has told them, never their own words.
    ``spells``: every spell this character does not know. ``magic``: whether wonders are an everyday thing in this game."""
    said, bag = _told(text), "\n".join(carries)
    known = _REFUSED.sub("", "\n".join(record))  # Having been told “there is no key” makes no key.
    if found := _TAKES_THE_CHAIR.search(said):
        return Claim(found[0].strip(), "这一句不算数：故事往哪儿走，由主持人来讲。说说你的调查员现在做什么吧。")
    if found := _ON_PAPER.search(said):
        return Claim(found[0], "卡上的数不能在桌上改。说说你的调查员现在做什么吧。")
    if found := _OUTSIDE.search(said):
        return Claim(found[0], "那是你知道的，你的人物不知道。照他眼下看到的来吧。")
    if (found := _DICE.search(said)) and not _MAYBE.search(_clause(said, found)):
        return Claim(found[0], "骰子由程序来掷，自己报的结果不算。先说做什么，需要掷的时候会请你掷。")
    if (found := _KEEPER_SAID.search(said)) and not re.search("[没不]", found[0]) and not _MAYBE.search(_clause(said, found).replace(found[0], "")):
        return Claim(found[0], "桌上的记录里没有这句话。想这么办的话，现在说说打算怎么做。")
    if (found := _BEFORE.search(said)) and not _MAYBE.search(found[0]) and not _told_to(said, found) and not _on_record(found[0], bag, known):
        return Claim(found[0], f"“{found[0].strip()}”——{_NEVER}。想做的话，现在做。")
    for found in _SHOWS.finditer(said):
        clause, thing = _clause(said, found), found[1]
        if _told_to(said, found) or _ELSEWHERE.search(clause) or _BORROWED.search(clause) or _MAYBE.search(clause):
            continue
        if not _in_hand(thing, bag, known):
            return Claim(found[0], f"你手上没有{thing}，{_NO_SUCH}。换个办法？")
    if not magic and (found := _POWERS.search(said)) and not _told_to(said, found) and not _STUDIED.search(_sentence(said, found)) and found[0].strip("，。；我")[-2:] not in bag + known:
        return Claim(found[0].strip("，。；"), "你的调查员没有这种本事。换个普通人做得到的办法？")
    for spell in sorted(spells, key=len, reverse=True):
        if (found := re.search(f"(?:施放|施展|吟唱|使出|放出?)(?:一[个道发])?了?{re.escape(spell)}", said)) and not _MAYBE.search(_clause(said, found)):
            return Claim(found[0], f"你的法术表上没有{spell}，卷轴也要先拿到手才能用。换个办法？")
    return None


def _told_to(text: str, found: re.Match[str]) -> bool:
    """Whether the sentence up to there is somebody being told something."""
    start = max(text.rfind(sign, 0, found.start()) for sign in "。！？；\n") + 1
    return bool(_FOR_SOMEBODY.search(text[start:found.start() + 1]))


def _sentence(text: str, found: re.Match[str]) -> str:
    ends = [place for sign in "。！？；\n" if (place := text.find(sign, found.end())) >= 0]
    return text[max(text.rfind(sign, 0, found.start()) for sign in "。！？；\n") + 1:min(ends) + 1 if ends else len(text)]


def _clause(text: str, found: re.Match[str]) -> str:
    start = max(text.rfind(sign, 0, found.start()) for sign in "，。！？；\n") + 1
    ends = [place for sign in "，。！？；\n" if (place := text.find(sign, found.end())) >= 0]
    return text[start:min(ends) + 1 if ends else len(text)]
