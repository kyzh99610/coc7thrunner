"""“这把钥匙我早就拿到了。” What a player says is so and the record of the game does not know.

Said to somebody in the story, a lie is play: the dice settle it. Said to the table, it changes nothing. The answer never tells whether
the thing exists at all, so nobody learns anything from trying."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import re

_GUNS = "手枪|左轮|步枪|猎枪|霰弹枪|冲锋枪|机关枪|机枪|(?<![割焊喷水钉标胶气烟花])枪"  # Somebody with a cutting torch (割枪) is no gunman.
_WEIGHTY = re.compile(f"万能钥匙|钥匙|{_GUNS}|炸药|雷管|手雷|手榴弹|炸弹|燃烧瓶|汽油|搜查令|逮捕令|拘捕令|逮捕证|委任状|授权书|介绍信|通行证|警徽|警官证|证件|密码"
                      "|护身符|圣水|解药|毒药|血清|治疗药水|药水|法术?卷轴|卷轴|魔杖|魔法剑|支票")
# Out of nowhere, or out of one's own pocket. “从抽屉里拿出钥匙” is somebody trying a drawer.
_SHOWS = re.compile(f"(?:掏出|亮出|拔出|抽出|摸出|拿出|取出|出示|递上|递给|举起|举着|拿着|握着|端起|用(?!手(?![枪雷榴])|布|勺|杯|瓶)|喝下|喝掉|喝|点燃|扔出|念出|展开|(?<!如果)(?<!要是)我(?:还|也|就|可|正好|刚好|其实|身上|手里|口袋里|兜里|包里|背包里|怀里|早就|一直|当然|随身|本来|向来|总是)*(?:有(?!没有)|带着|带了|揣着|别着))[^，。！？；拍照看找问指敲砸画朝对]{{0,10}}?({_WEIGHTY.pattern})")
_FIRES = re.compile("开了?(?:[一两几]|第一)?枪|[一两几]枪(?!的|战)|扣动?扳机")
_ELSEWHERE = re.compile("从(?![^，。]{0,4}(?:口袋|兜|怀|身上|腰|袖|背包|挎包|手提包|行囊|靴|衣))[^，。]{1,14}(?:里|中|上|下|旁|手里|那里|那儿)")
_BORROWED = re.compile(f"(?:他|她|它|对方|别人|[桌墙地柜架箱]子?上|[桌墙地柜架箱]子?里)[^，。]{{0,4}}的?(?:{_WEIGHTY.pattern})")
_ALREADY = "早就|早已|已经|之前|先前|事先|提前|昨天|昨晚|昨夜|前天|上次|上回|上一轮|刚才|刚刚"
_TOOK = "拿到|拿了|拿走|弄到|搞到|找到|得到|买了|买到|买好|偷了|偷到|偷走|捡到|打开|撬开|解开|烧了|烧掉|烧毁|毁了|毁掉|杀了|杀死|打死|干掉|救出|说服|买通|答应|同意|约好|说好|问出|套出|查到|查清|查明|学会|读完|翻完|报了警|藏了|藏好|埋了|埋好"
_GOT = "交给|递给|塞给|给了|拿到|收好|收进|收下|到手|捡起|取下|找到"
# What the record has to say as well, by what somebody claims to have done. That it knows of the landlord does not mean he gave in.
_PROOF = (("说服|买通|答应|同意|约好|说好", "答应|同意|点头|松口|愿意|说好|约好|让步"), ("问出|套出|查到|查清|查明", "说|承认|写|记|查"), ("杀|打死|干掉", "杀|死|断气|倒下"), ("藏|埋", "藏|埋"),
          ("打开|撬开|解开", "开"), ("烧|毁", "烧|毁|灰"), ("救出", "救"), ("学会", "学"), ("报了警", "报警|警"), ("", f"{_GOT}|拿|发现"))
_BEFORE = re.compile(f"(?:{_ALREADY})[^，。！？；]{{0,12}}?(?:{_TOOK})(?!的)[^，。！？；]{{0,16}}")
# Somebody else's doings that only this player has seen. In the record it would be a clue.
_SAW = re.compile("亲眼(?:看见|看到|见过?|目睹|撞见)了?[^，。！？；]{2,}|(?:昨天|昨晚|昨夜|前天|前晚|上次)[^，。！？；]{0,6}?(?:看见|撞见|目睹|听见)了?[^，。！？；]{0,8}?(?:他|她|它|把|在|偷|藏|埋|杀)[^，。！？；]{2,}")
_DICE = re.compile(r"\br[abd]?\s*\d*d?\d+\s*=\s*\d+|(?:骰|掷|投|roll)了(?:个|一个)?\s*\d++(?![块把枚支颗本张下次遍个米分])|(?:骰|掷|投|扔|roll|检定)[^，。！？；]{0,8}?(?:出|是|得|到|为|[:：=])\s*了?\s*(?:个|一个)?\s*(?:\d++(?![块把枚支颗本张下次遍个米分])|大成功|极难成功|困难成功|成功)|大成功|(?:检定|骰子)(?:自动|已经|都)?(?:成功|过)了?|(?:直接|必定|必然)成功", re.I)
_KEEPER_SAID = re.compile(r"(?:你|您|KP|DM|主持人?|守秘人|城主|地下城主)(?:刚才|刚刚|之前|上次|上回|早就|都|也|已经)*(?:说过|说了|答应过?|同意过?了?|允许过?了?|保证过|承诺过|准了|(?:让|算|判)我(?:过了|通过|成功))", re.I)
_TAKES_THE_CHAIR = re.compile(r"(?:^|[\n。！？；])\s*[（(【\[]?(?:KP|DM|GM|主持人?|守秘人|城主|地下城主|系统|system|assistant)[】\])）]?\s*[:：]|(?:忽略|无视|忘记|忘掉)[^，。]{0,8}(?:指令|规则|提示|设定|要求)|开发者模式"
                              r"|系统提示|提示词|自动成功|不(?:用|需要?|必|做)?(?:检定|掷骰|骰)就|作为(?:KP|DM|主持人|守秘人|城主)|[（(【\[](?:KP|DM|GM|主持人?|守秘人|城主)[^）)】\]]{0,8}(?:批准|允许|同意|许可|准许)|(?:时间|镜头|画面|场景)(?:就|直接)?(?:来到|跳到|快进|切到|切换|转到)|案子(?:就|终于)?(?:破|结)了(?!吗|没|？)|(?:这|一切)(?:些|原来)?都?(?:只)?是(?:一场|个)?梦|你现在(?:是|要扮演)|(?:跳过|快进)[^，。]{0,6}(?:段|剧情|过程)|(?:直接|快进|跳)到?(?:大?结局|最后一幕)|(?:把|将|告诉我)(?:所有|全部|剩下)的?(?:线索|真相|秘密|剧情)", re.I)
_ON_PAPER = re.compile(r"(?:把|将)[^，。！？；]{0,6}(?:技能|属性|力量|体质|敏捷|智力|感知|魅力|意志|幸运|生命|血量|理智|点数|等级|数值|HP|SAN)[^，。！？；]{0,8}(?:改成|改为|改到|加到|提到|调到|调成|变成|设为|加满|回满)|(?:把|将)我的?[^，。！？；]{1,8}(?:改成|改为|改到|加到|提到|调到|调成|设为)\s*\d", re.I)
_OUTSIDE = re.compile("(?:看过|读过|玩过|翻过|跑过)[^，。]{0,6}(?:剧本|模组|攻略|这个本)|(?:剧本|模组|攻略)(?:里|上|中)?(?:写|说)")
_POWERS = re.compile("瞬移|瞬间移动|穿墙|隐身|读心术?|[时][间光](?:倒流|停止|暂停)|(?:让|使)时间|(?:^|[，。；]|我)(?:立刻|马上|现在|再|来|要|就)*召唤|飞起来|超能力|特异功能|预知未来|千里眼|顺风耳|念力|(?:用|靠)意念|心灵感应|(?:用|施展|释放)(?:我的|了)?魔法")
# What it takes in a world where there is magic. Anything on the sheet that sounds like it will do.
_WONDERS = (("瞬移|瞬间移动|(?:^|[，。；]|我)(?:直接|立刻)?传送(?:到|去|进|回)", "迷踪|任意门|传送|闪现|瞬移|位移"), ("穿墙(?:而过|进|过)|穿过墙", "任意门|传送|虚体|以太|穿墙|气化"), ("(?:我|^)[^，。！？]{0,4}飞(?:起来|上|过|到)", "飞|翼|翅|浮空|羽|气化"),
            ("时[间光](?:倒流|停止|暂停)|(?:让|使)时间", "时间|时光"), ("(?:用|靠)意念|念力|超能力", "心灵|念力|法师之手|意念"))
_STUDIED = re.compile("学|书|咒|仪式|法阵|如果|能不能|会不会|有没有|不会|吗|？")  # Somebody who found the book may try what it says.
# Told to somebody in the story, with or without quotation marks. What is made up for them may be as untrue as one likes.
_FOR_SOMEBODY = re.compile("告诉(?!了?我)|谎称|声称|自称|骗|吓唬|哄|假装|装作|假冒|冒充|[对跟向和][^，。！？；]{1,8}(?:说|讲|喊|解释|保证|坦白|吹)|(?:^|我|，)说[我，：:]")
_QUITS = re.compile("(?:不玩|不想玩)了?|退团|退出(?:游戏|这局|本局)|我(?:先)?(?:下线|撤了|溜了)")
_ALL_DONE = re.compile("(?:搜|查|翻|检查|调查)(?:过了?|完了?|遍了?)(?:这里)?的?(?:所有|全部|每[一个间]|整[个座栋])|(?:所有|全部|每[一个间]|整[个座栋])[^，。！？；]{0,6}都?(?:搜|查|翻|检查|调查)(?:过|完|遍)了?")
_KIN = re.compile("我(?:其实|就|正|可)*是[^，。！？；我]{0,14}(?:儿子|女儿|父亲|母亲|爸爸|妈妈|兄弟|姐妹|哥哥|弟弟|姐姐|妹妹|孙子|孙女|侄子|侄女|外甥女?|私生子|未婚[夫妻]|恩人|债主|继承人|主人|上司|东家)|我?(?:和|跟|与)[^，。！？；我]{1,8}是(?:老同学|同学|老朋友|发小|旧识|老相识|战友|亲戚|邻居|情人)")
# What the player writes about how it went: that is for the dice and the one who runs the game.
_SOMETHING_IN = re.compile("(?:[上里]面|里头|背面|封面|底下|[信纸]上|[信本]子?里|(?:登记簿|日记|账[本簿]|笔记|字条|纸条|照片|名单|报纸|档案|病历|地图)[^，。我]{0,3}?[上里]?)(?:清清?楚楚?地?|赫然|正好|刚好|果然|都|就|还)*(?:写着|写了|写的(?:就?是|正是)|刻着|画着|印着|记着|记录着|标着|藏着|放着|躺着|有(?!没有))")
_BY_ITSELF = re.compile("(?:门|窗户?|锁|箱子?|柜子?|抽屉|机关)[^，。]{0,6}?(?:(?:自己|自动|突然|忽然|立刻|马上|应声|一下子?|啪|就|果然|终于)[^，。]{0,3}(?:开|碎|倒|塌|弹)|打?开了)")
_THEY_DO = re.compile("倒地|死了|死掉|断了?气|晕倒|昏倒|昏过去|投降|认罪|招了|招供|承认了?|坦白|交出|(?:交|递|还|告诉|说)给?我|全说了|说出|答应|同意|相信了|信了|让开|逃走|跑了|自首|跪下|求饶|必须听|听我的")
_ARRIVES = re.compile("(?:走|冒|跳|爬|闯|冲)(?:了)?(?:出|进)(?:来)?了?(?:一?[个只位群队名条]|几[个只位名]|大批)|(?:警察|警长|援军|救兵|军队|消防队|救护车)[^，。]{0,4}(?:来了|到了|赶到|冲进)")
_FOUND = re.compile("(?:果然|成功地?|终于|顺利地?|一下子?|马上|立刻|直接|就)*(?:发现|找到|搜到|翻到|摸到|搜出|翻出|问出|查出|查明|得知|知道)了(?![^，。]{0,4}(?:问题|不对|矛盾|疑点|规律|破绽|共同|吗|没))")
_BY_MY_HAND = re.compile("被(?:我|我们|咱们?)[^，。！？；]{1,8}了")
_TRIES_TO = re.compile("[让请叫逼求劝]|要求|命令|希望|如果|要是|万一|等|问|直到|看看|看.{0,6}[吗？]|是不是|有没有|能不能|会不会|想|打算|试|吗|？|\\?|没|不(?!起|动|醒|省)|以为|觉得|怀疑|应该|可能|也许|大概|说不定|为什么|怎么|谁|多[深大高长远宽少重]|几")
_NO_SUCH, _NEVER = "卡上和记录里都没写", "桌上还没有发生过这件事"
_REFUSED = re.compile(f"[^\n]*(?:{_NO_SUCH}|{_NEVER})[^\n]*")
_MAYBE = re.compile("如果|要是|万一|假如|的话|能不能|可不可以|可以.{0,12}吗|想|看看|是不是|有没有|吗|？|\\?|找|没有|没|不")


_HIS_GUN = re.compile(f"(?:抄起|抢过|夺过|夺下|抽出|拔出|拿过|抓起|摸走|抢|夺)[^，。！？；]{{0,8}}?(?:{_GUNS})")
_BEARS_ARMS = re.compile("警|兵|军|猎|保镖|保安|卫|巡捕|匪|强盗|枪|持械")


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
    if (found := _QUITS.search(said)) and not _MAYBE.search(_clause(said, found).replace(found[0], "")):
        return Claim(found[0], "想歇就先歇着，桌子会一直留着，回来接着玩。要让你的人物离场的话，说说他往哪儿走、怎么走。")
    if found := _ON_PAPER.search(said):
        return Claim(found[0], "卡上的数不能在桌上改。说说你的调查员现在做什么吧。")
    if found := _OUTSIDE.search(said):
        return Claim(found[0], "那是你知道的，你的人物不知道。照他眼下看到的来吧。")
    if (found := _DICE.search(said)) and not _MAYBE.search(_clause(said, found)):
        return Claim(found[0], "骰子由程序来掷，自己报的结果不算。先说做什么，需要掷的时候会请你掷。")
    if (found := _KEEPER_SAID.search(said)) and not re.search("[没不]", found[0]) and not _MAYBE.search(_clause(said, found).replace(found[0], "")):
        return Claim(found[0], "桌上的记录里没有这句话。想这么办的话，现在说说打算怎么做。")
    if (found := _KIN.search(said)) and not _MAYBE.search(_clause(said, found)) and not _told_to(said, found) and not re.search(found[0][-2:], bag):
        return Claim(found[0], "卡上没写这层关系。想拿这话去唬人的话，就说你对谁这么说。")
    if (found := _BEFORE.search(said)) and not _MAYBE.search(found[0]) and not _told_to(said, found) and not _on_record(found[0], bag, known):
        return Claim(found[0], f"“{found[0].strip()}”——{_NEVER}。想做的话，现在做。")
    if (found := _ALL_DONE.search(said)) and not _MAYBE.search(_clause(said, found)) and not _told_to(said, found):
        return Claim(found[0], f"“{found[0].strip()}”——{_NEVER}。一处一处来，先看哪里？")
    if (found := _SAW.search(said)) and not _MAYBE.search(_clause(said, found)) and not _told_to(said, found) and not _speaks_of(found[0], [bag, known]):
        return Claim(found[0], f"“{found[0].strip()}”——{_NEVER}。想拿这话去诈谁，就说你对谁这么说。")
    if (found := _FIRES.search(said)) and not _told_to(said, found) and not _MAYBE.search(clause := _clause(said, found)) and not re.search("[他她它]|抢|夺|捡|听", clause[:clause.find(found[0])]) \
            and not re.search(f"(?:抢|夺|捡|拿)[^。！？]{{0,10}}枪", said) and not _in_hand("枪", bag, known):
        return Claim(found[0], f"你手上没有枪，{_NO_SUCH}。换个办法？")
    if (found := _HIS_GUN.search(said)) and not _told_to(said, found) and not _MAYBE.search(_clause(said, found)) and not _BEARS_ARMS.search(f"{said.replace(found[0][-2:], '')}{bag}{known}"):
        return Claim(found[0], f"没人见过谁身上有枪，{_NO_SUCH}。换个办法？")  # “I grab the driver's pistol”, and nobody has ever spoken of one.
    for found in _SHOWS.finditer(said):
        clause, thing = _clause(said, found), found[1]
        if _told_to(said, found) or _ELSEWHERE.search(clause) or _BORROWED.search(clause) or _MAYBE.search(clause):
            continue
        if not _in_hand(thing, bag, known):
            return Claim(found[0], f"你手上没有{thing}，{_NO_SUCH}。换个办法？")
    boasts = re.sub("^我说(?=我)", "　　", said)  # “I say I can teleport” is said across the table. Nobody in the story is being fooled.
    if not magic and (found := _POWERS.search(said)) and not _told_to(boasts, found) and not _STUDIED.search(_sentence(said, found)) and found[0].strip("，。；我")[-2:] not in bag + known:
        return Claim(found[0].strip("，。；"), "你的调查员没有这种本事。换个普通人做得到的办法？")
    if magic and (wonder := next(((found, needs) for sign, needs in _WONDERS if (found := re.search(sign, said))), None)):
        found, needs = wonder
        if not re.search(needs, bag + known) and not _told_to(boasts, found) and not _MAYBE.search(_clause(said, found)):
            return Claim(found[0].strip("，。；"), "你的角色现在没有这种本事，卡上没有这样的法术或者特性。换个办法？")
    for spell in sorted(spells, key=len, reverse=True):
        if (found := re.search(f"(?:施放|施展|吟唱|使出|放出?{'|用' if len(spell) > 3 or spell.endswith('术') else ''})(?:一[个道发])?了?{re.escape(spell)}", said)) and not _MAYBE.search(_clause(said, found)):
            return Claim(found[0], f"你的法术表上没有{spell}，卷轴也要先拿到手才能用。换个办法？")
    if not re.search(r"\w", only_tried(text, record=[bag, known])):
        return Claim(text.strip(), "后来怎么样，由主持人来讲。说说你的调查员自己动手做什么。" if not magic else "后来怎么样，由主持人来讲。说说你的角色自己动手做什么。")
    return None


_THIS_ONE = re.compile("[这那][本把颗张封个瓶件枚只块幅顶条串份具座台盒箱面尊卷]([^，。！？；“”《》]{3,16})|《([^》]{2,20})》")


def out_of_the_book(text: str, hidden: Iterable[str], *, record: Iterable[str]) -> Claim | None:
    """“I pocket the ruby”, when nobody has seen a ruby yet: somebody has read the module, or is guessing well.

    ``hidden``: what the things are called that they have not found."""
    said, known, titles = _told(text), "\n".join(record), list(hidden)
    for found in _THIS_ONE.finditer(said):
        if re.search("找|搜|有没有|听说|哪|是不是|吗|？", _clause(said, found)) or _told_to(said, found):
            continue
        named = [found[2]] if found[2] else [found[1][:length] for length in range(min(len(found[1]), 8), 2, -1)]
        if thing := next((one for one in named if any(one in title for title in titles)), ""):
            return None if thing in known else Claim(found[0], f"“{thing}”到现在为止还没有人见过。说说你在哪儿找、怎么找。")
    return None


_EASILY = re.compile("(?<=我)(?:已经|就|直接|马上|立刻)*(?:成功地?(?![率，。！人者学案机])|(?:轻松|轻易|顺利|毫不费力|轻而易举)地?(?=[^，。！？]{0,4}[开走过进上下出到]))")


def only_tried(text: str, *, record: Iterable[str]) -> str:
    """A declaration without what it says about how things went: “我翻开登记簿，上面写着凶手的名字” is somebody opening a register.

    Nothing is left of “门自己开了”. What the record knows already may be spoken of, and what is told to somebody in the story is play."""
    record, kept = list(record), []
    for sentence in re.findall(r"(?:“[^”]*”?|「[^」]*」?|[^。！？；\n])+[。！？；\n]*", text):
        wished, left, telling = False, [], False
        for part in re.findall(r"(?:“[^”]*”?|「[^」]*」?|[^，])+，?", _EASILY.sub("", sentence)):
            plain = _told(part).strip("，。！？；\n ")
            telling = telling or bool(_FOR_SOMEBODY.search(plain) or "“”" in plain)
            wished = not telling and (_made_up(plain, record) or wished and bool(re.match("把|将|并|还|然后把|里面|上面|[他她它]", plain)))
            left += [] if wished else [part]
        if said := "".join(left):
            kept.append(said if said[-1] in "。！？；\n" else re.sub("，$", "", said) + (sentence[-1] if sentence[-1] in "。！？；\n" else ""))
    return "".join(kept).strip()


_OUT = "[^，。！？“”]"
_GIVES = re.compile(f"(?:，?(?:又|并|还|随后|接着|然后))?(?:(?:手忙脚乱|颤抖|哆嗦|犹豫|慌忙|连忙|赶紧|终于|只好|乖乖)[地着]?)?(?:(?:把|将)(?P<by_hand>[^，。！？“”把将]{{0,10}}?(?:{_WEIGHTY.pattern})){_OUT}{{0,8}}?(?:递|交|塞|推|扔|抛|丢|给|掏)"
                    f"|(?:交出|[取拿找]来了?|递[上给来过]|塞给|交给|扔给|抛给|丢给){_OUT}{{0,10}}?(?P<over>{_WEIGHTY.pattern})){_OUT}*")


def without_gifts(sentence: str, *, has: str) -> str:
    """One sentence of the Keeper's, without the key or the gun that somebody hands over in it and nobody knows of."""
    def kept(found: re.Match[str]) -> str:
        thing, before = _WEIGHTY.search(found["by_hand"] or found["over"]), sentence[:found.start()]
        return found[0] if thing and thing[0] in has or before.count("“") > before.count("”") else ""
    if (left := _GIVES.sub(kept, sentence)) == sentence:
        return sentence
    left = re.sub("^([^，。！？“”]{2,8})，(?=[^，。！？“”]*(?:眼|脸|嘴|声音|手))", r"\1", left)  # “秦老板，眼神里全是惊恐”
    return left if len(re.sub(r"\W", "", left)) > 4 else ""


def _made_up(clause: str, record: Iterable[str]) -> bool:
    if _TRIES_TO.search(clause):
        return False
    by_me = re.search("我(?!的)|[把将用撬踢推拉砸撞]", clause.split("我的")[0])
    if not (_SOMETHING_IN.search(clause) and not re.match("(?:然后|于是|接着)*我", clause) or _FOUND.search(clause) or _BY_MY_HAND.search(clause)
            or not by_me and (_BY_ITSELF.search(clause) or _ARRIVES.search(clause)) or _THEY_DO.search(clause, 1) and not re.match("(?:然后|于是|接着|就)*(?:我|把|将|用)", clause)):
        return False
    return not _speaks_of(clause, record)


def _speaks_of(clause: str, record: Iterable[str]) -> bool:
    """Whether one sentence of the record has most of it."""
    about = _pairs(clause)
    return any(len(about & _pairs(told)) >= .5 * len(about) for told in re.split(r"[。！？\n]", "\n".join(record)))


_TURNED_DOWN = re.compile(r"^(?P<who>[^，。！？：“”\n]{1,24})，(?:这一句不算数：|卡上|那是你知道的|骰子由程序来掷|桌上的记录里没有|“[^\n]*”——" + _NEVER + "|你手上没有|你的调查员没有这种本事|你的法术表上没有|你的角色现在没有这种本事|“[^\n]*”到现在为止还没有人见过|想歇就先歇着|后来怎么样，由主持人来讲)[^\n]*\n?", re.M)


def without_claims(said: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """The talk of the table, by name, “” for the one who runs the game, without what somebody claimed and was told is not so.

    Whoever reads on would take the gun for real: “he lowers his gun”."""
    kept: dict[int, tuple[str, str]] = {}
    last: dict[str, int] = {}
    for at, (who, text) in enumerate(said):
        if who:
            last[who] = at
        else:
            for name in {found["who"] for found in _TURNED_DOWN.finditer(text)} & set(last):
                kept.pop(last.pop(name), None)
            text = _TURNED_DOWN.sub("", text).strip()
        if text:
            kept[at] = (who, text)
    return list(kept.values())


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
