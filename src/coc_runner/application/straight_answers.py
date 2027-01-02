"""Somebody who is asked says something, and nobody hears about the wind and the candles every single round.

A small model that has nothing to tell lets people avert their eyes instead. So it is given what they are glad to say,
what it writes is looked at once more, and pictures it has used a moment ago are taken out again."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import re
from types import MappingProxyType
from typing import Any

from coc_runner.application.npc_voice import plain_text, runs, sentences

_ASIDE = re.compile("什么|怎么|怎样|为什么|哪[里儿个些]?|谁|多少|几[个年次天]|有没有|是不是|能不能|知不知道|知道|听说|最近|平时|刚才|到底|究竟|来着|这里|那里|这儿|这个|那个|你们?|您|我们?|他们?|她们?|问|说|告诉|打听|接着|又|再|一遍|先生|小姐|太太|博士|警探")
_SHUTS = re.compile("躲闪|闪[烁躲避]|回避|避而不答|避开|(?:没有?|不|未)(?:再|马上|立刻|直接|做)?(?:回答|回应|作答|应声|应答|搭理|搭话|理睬|接话|接茬|开口|理会|多说|多言|多谈|多做解释|解释)|不[愿肯](?:再)?(?:多)?(?:说|谈|言|透露|回答|开口)?|沉默|一言不发|咽了回去|欲言又止|含糊|支吾|岔开|闭口|闭上嘴|移开|别开|摇头不语|语塞|答不(?:出|上来)|说不出(?:话|个所以然)|没(?:有)?再提|不再理")
_SAYS_LITTLE = re.compile("不该问|别(?:再)?(?:问|打听|盯|看|碰|管|提)|不(?:能|便|方便|好)(?:多|告诉|说|透露)|无可奉告|以后(?:就|会)知道|知道(?:太多|了)?(?:对你)?(?:没好处|不好)|不知道为好|重要的是|只是代号|说来话长|什么都(?:没|不)|与你们?无关|不关你|一言难尽|有些(?:事|东西|话)|小心|当心|嘘|安静|让人害怕|(?:很|挺|非常)安全|一切都?好")


def _about(text: str) -> set[str]:
    return runs(_ASIDE.sub("，", text), size=2)


_HIMSELF = re.compile("[你您](?!们)")


def _put_to(text: str, names: Sequence[str]) -> str:
    """Who is asked, as far as the words before the colon tell."""
    lead = text.partition("：")[0]
    return next((name for name in names if any(len(part) > 1 and part in lead for part in name.split("·"))), lead)


def same_matter(asked: str, earlier: str, names: Iterable[str] = ()) -> bool:
    """“How many guests are there?”, put to somebody else or a second time. Then the same answer is the right one.

    “How long have you been here?”, put to another man, is another question, and wants another answer."""
    names = list(names)
    if _HIMSELF.search(asked) and _HIMSELF.search(earlier) and "：" in asked and "：" in earlier and _put_to(asked, names) != _put_to(earlier, names):
        return False
    asked, earlier = (text.partition("：")[2] or text for text in (asked, earlier))
    of_him = any(part in asked and part in earlier for name in names for part in name.split("·") if len(part) > 1)
    for name in sorted(names, key=len, reverse=True):
        asked = asked.replace(name, "，")
    mine, theirs = _about(asked), _about(earlier)
    return bool(of_him and mine and mine <= theirs) or len(mine) >= 2 and len(mine & theirs) >= max(2, .4 * len(mine))


def answers_to(asked: str, log: Iterable[tuple[str, str, bool]], names: Iterable[str] = ()) -> set[str]:
    """Which entries of the log (key, text, whether a player said it) came right after this very question had been asked before."""
    names, open_questions, answered, found = list(names), [], False, set()
    for key, text, by_player in log:
        if by_player:
            open_questions, answered = [*([] if answered else open_questions), text], False
        else:
            answered = True
            if any(same_matter(asked, one, names) for one in open_questions):
                found.add(key)
    return found


_DULL = frozenset("的了着过是在有和他她它你我们这那一个只不也都就很到把被给说里上下中人来去会能要想还没，。！？：；、“”「」…—（）()《》 \n")


def lets_slip(part: str, secrets: Iterable[str], fair: Sequence[str]) -> bool:
    """“There is a shoe under those needles, the one he picked up”: nothing in it is copied, and still it is what he has been hiding.

    Nearly every word of the secret is there, and nothing the players know of accounts for that."""
    said = frozenset(part) - _DULL
    slips = [said & words for one in secrets for each in re.split("(?<=[。！？；])|\n", one.removeprefix("瞒着：")) if len(words := frozenset(each) - _DULL) >= 5 and len(said & words) >= .8 * len(words)]
    return any(not any(len(one - frozenset(line)) <= 1 for line in fair) for one in slips)


def not_twice(text: str, said: Iterable[str]) -> str:
    """“The office is not here”, and then, for everybody, “his office is not in this place”. Once is enough."""
    told = [runs(one, size=2) for one in said]

    def again(sentence: str) -> bool:
        mine = runs(sentence, size=2)
        return len(mine) >= 6 and any(len(mine & one) >= .5 * len(mine) for one in told)
    return "".join(one for one in sentences(text) if not again(one)).strip()


def told_already(line: str, told: Iterable[str]) -> bool:
    mine = runs(line, size=2)
    return any(len(mine & runs(one, size=2)) >= .5 * len(mine) for one in told)


def fitting(lines: Sequence[str], asked: str, *, told: Sequence[str] = (), most: int = 3) -> list[str]:
    """What somebody has to say that comes closest to the question, without what they have said before."""
    wanted = _about(asked)
    left = [line for line in lines if not told_already(line, told)]
    return sorted(left, key=lambda line: -len(wanted & _about(line)) - _dates(asked, line))[:most]


_WHEN = re.compile("什么时候|何时|哪一?天|几点|几时|多久")
_DEEDS = frozenset("到来走去关开锁散停见丢死坏换修送卸搬")


def _dates(asked: str, line: str) -> int:
    """“When did you get here?” is answered by “I came this morning”, though the two have not one word in common."""
    wanted = _WHEN.sub("", asked.partition("：")[2] or asked)
    return int(bool(_WHEN.search(asked) and _A_TIME.search(line) and _DEEDS & set(wanted) & set(line) and ("我" not in line or _HIMSELF.search(wanted))))


def has_to_do(asked: str, *texts: str, but: Iterable[str] = ()) -> int:
    """How much a question has in common with something, apart from the name of whoever is asked."""
    for name in but:
        asked = asked.replace(name, "，")
    return len(_about(asked) & _about("，".join(texts))) + max((_dates(asked, text) for text in texts), default=0)


def offer(lines: Sequence[str], asked: str, name: str) -> dict[str, Any]:
    """For the model: lines that answer, or a line to add once the question has been answered. Shown the second kind as the first, it reads them out instead of an answer."""
    fits = bool(lines) and has_to_do(asked, lines[0], but=(name, name.split("·")[0]))
    if everyday(asked) and not fits:
        return {"everyday": EVERYDAY}
    return {} if not lines else {"can_say": list(lines)} if fits or lines[0].startswith(LEAD[:5]) else {"by_the_way": lines[0]}


def offers_to_all(asked: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """By name. Two players ask the same person at once: one wants to know how old he is, the other what he has seen. He needs the words for both."""
    found: dict[str, dict[str, Any]] = {}
    for name, one in asked:
        mine = found.setdefault(name, {})
        lines = list(dict.fromkeys([*mine.get("can_say", []), *one.get("can_say", [])]))
        mine.update({**one, **({"can_say": lines} if lines else {})})
        if lines:
            mine.pop("by_the_way", None)
    return found


EVERYDAY = "问的是剧本没写的寻常小事，他自己当然知道：照他的身份编一个平常的答案，说出具体的数、地方或者名字。"
_EVERYDAY = re.compile("几年|多少年|多久|多大(?:年纪|岁数|了|？|$)|几岁|年纪|哪里人|哪儿人|什么地方人|老家|姓什么|贵姓|结婚|成家|几个孩子|几口人|睡得|睡好|吃[的过了]|哪一?行|(?:做|干|靠)什么(?:的|活|营生|过)|忙什么|生意|买卖|累不累|身体|爱[吃喝看听]|喜欢|天气|平时|平常")


def everyday(asked: str) -> bool:
    """“How long have you run this inn?” Nobody has to look that up, and no module says it. “I cannot tell” is a strange answer to it."""
    return bool(_EVERYDAY.search(asked))


LEAD = "这我说不准，你们去{}看看，兴许有用。"
_DONT_KNOW = ("{}摇摇头：“这个我真不知道。”", "{}想了想：“这我答不上来。”", "{}摊开手：“这事我没留意过。”")
_NOT_TO_YOU = ("{}板起脸：“这事我不想谈。”", "{}摆摆手：“你们问别人去吧。”", "{}把话截住：“到此为止。”")


def straight(who: str, lines: Sequence[str], turn: int, *, asked: str = "", refuses: bool = False, warmer: bool = False, knows: Mapping[str, str] = MappingProxyType({})) -> str:
    """What the one who was asked says when the model found nothing: something true, or a plain no. ``knows``: who the people they were asked about are."""
    if len(knows) == 1 and not refuses and re.search("叫什么|名字|是谁|哪位|怎么称呼", asked):
        return f"{who}想了想：“叫{next(iter(knows))}。”"
    if refuses or not lines:
        return (_NOT_TO_YOU if refuses else _DONT_KNOW)[turn % 3].format(who)
    answers = lines[0].startswith(LEAD[:5]) or has_to_do(asked, lines[0], but=(who,))
    return f"{who}{'的口气松动了' if warmer else '想了想'}：“{'' if answers else '这个我答不上来。要说别的，'}{lines[0]}”"


_WANTS_A_FIGURE = re.compile("几|多少|多久|多大|多长|什么时候|何时|哪[一]?[天年]")
_A_TIME = re.compile("天[没刚快不][亮黑]|鸡叫|今[早天晚年]|昨[天晚夜]|[前去]年|前[天晚]|早上|上午|中午|下午|傍晚|晚上|夜里|半夜|天一?[亮黑]")
_ROUGHLY = re.compile("[零两二三四五六七八九十百千半几\\d]|一[个年天点次岁位人枚块条只间层号月日件把辆头把]|[春夏秋冬]|上[个]?[周月]|礼拜|星期|周末|刚|一直|从小|打小|[好多]些?年|不久|很久|早就|小时候|一辈子|没[有几]"
                      "|不[知晓]|不清楚|记不|说不[准好上]|答不|没(?:数|留意|注意|问|听|记)|不(?:能|该|想|方便|便|好)[说讲告提]|别问|谁知道|问(?:他|她|别人)")


_A_COUNT = re.compile("[零一两二三四五六七八九十百千半几\\d]+(个?多?半?[年月]|个?多?星期|个?多?礼拜|点|[天日夜]|个?晚上?|[个位口人]|岁)[半钟整]?|(?:礼拜|星期|周)[一二三四五六日天]")
_TIME_OF_DAY = re.compile("早上|上午|中午|下午|傍晚|晚上|夜里|半夜|天一?[亮黑]")
_IN_YEARS = (re.compile("几年|多少年|几个?月|几天|多少天|多久|多长时间"), re.compile("[年月天日夜]|晚|星期|礼拜"), True)
_KINDS_OF_FIGURES = (_IN_YEARS, (re.compile("几点|几时"), re.compile("点"), False), (re.compile("几个人|多少人|几口|几位|几个伙计"), re.compile("[个位口人]$"), True), (re.compile("多大|几岁|多少岁"), re.compile("岁"), True))


def _of_that_kind(asked: str, words: str) -> str:
    """“How many years has he been here?”, “I lock up at ten”: that is a figure, but not the one that was asked for."""
    fits = next(((unit, no_hours) for wanted, unit, no_hours in _KINDS_OF_FIGURES if wanted.search(asked)), None)
    if fits is None:
        return words
    words = _A_COUNT.sub(lambda found: found[0] if fits[0].search(found[1] or "礼拜") else "", words)
    return _TIME_OF_DAY.sub("", words) if fits[1] else words


def beside_the_point(asked: str, text: str) -> bool:
    """“Since when has he been with you?”, and the answer is what a reliable man he is. Whoever asks for a number or a day wants one, or hears that there is none."""
    words = re.sub("[一两二三四五六七八九十几\\d]+([道遍句趟声番根])", lambda found: found[0] if found[1] in asked else "", "".join(re.findall("[“「]([^“”「」]*)[”」]?", text)))
    words, question = _of_that_kind(asked.partition("：")[2] or asked, words), asked.partition("：")[2] or asked
    if words and re.search("几点|几时", question) and not (_A_TIME.search(words) or re.search("[点时]|不[知清记]|记不|答不|没[注留听数]", words)):
        return True  # “I know it to the minute” does not say which.
    return bool(words) and bool(_WANTS_A_FIGURE.search(question)) and not (_ROUGHLY.search(words) or _A_TIME.search(words))


BESIDE_THE_POINT = "{}问的是数目或者时间，上一遍没有答上。这次第一句就说出来：几年、几点、哪一天、多少个。他真的不知道，就直说不知道。"


_LOOKED = re.compile("[记写标列登印刻画]得(?:很|都|十分|非常)?(?:清清楚楚|明明白白|一清二楚|清楚|明白|仔细)|一目了然|(?:名字|人名|日期|号码|编号|数目|内容|地址|字迹)(?:都|全)?(?:在上面|在里面|写着|记着|能认出来)(?=[。，])")
_TO_MEASURE = re.compile("[量数看查算念认对](?!不)[^，。“]{0,10}?(?:多[宽长高深大重少厚]|几(?:个|层|级|道|条|张|把|点)|有几|谁的(?:名字|字|笔迹|签名)|谁(?:借|签|写|来|领|登记)|哪[天年一](?!样)|什么(?:字|名字|日期|编号|号))")
_NOT_TO_BE_SEEN = re.compile("没(?:有)?(?:写|标|记|留|印|刻|登记|签|名字|日期|字|人)|看不[清出]|认不[清出]|模糊|糊[了成掉]|空[着白]的?|涂掉|撕掉|划掉|烧[掉没]|磨[掉平]|不见了")


def keeps_it_back(does: str, text: str) -> bool:
    """“The names are all written down quite clearly.” Which names? Whoever reads, counts or measures is told what it says there."""
    if not text or re.search("[“「《][^”」》]", text) or _A_FIGURE.search(text) or _NOT_TO_BE_SEEN.search(text):
        return False
    return bool(_LOOKED.search(text) or _TO_MEASURE.search(re.sub("[“「][^”」]*[”」]?", "", does)))


KEPT_BACK = "{}去看、去量、去翻了，上一遍却没说看到的是什么。这次直接讲出来：上面写着什么、多宽、几个、谁的名字。剧本里没有的小事，给一个平常的说法；牵涉真相的，就说死上面没有写。"


def says_again(asked: str, text: str, who: str) -> bool:
    """He has said it before, and it answers this question too. That beats “I cannot tell”."""
    words = "".join(re.findall("[“「]([^“”「」]*)[”」]?", text))
    return bool(words) and not dodges(text) and bool(
        has_to_do(asked, words, but=(who, who.split("·")[0])) or _WANTS_A_FIGURE.search(asked) and (_A_FIGURE.search(words) or _A_TIME.search(words)))


_A_FIGURE = re.compile("[零一两二三四五六七八九十百千半\\d]+(?:个|年|天|点|次|岁|位|人|枚|块|里|条|只|间|层|号|月|日|指|掌|拳|步|寸|尺|米|厘米|公分|斤|度|格|行|张|本|道)")
_LETS_OUT = re.compile("说(?!服)|[答讲]|提[到起醒]|补充|告诉|点[点了]?[点头]|摇[摇了]?头|承认|报出|表示|抱怨|嘟囔|嘀咕|念叨|[指递推拿掏翻让松放开给带领写画交]|[叫称]")


def dodges(text: str, can_say: Sequence[str] = ()) -> bool:
    """“She averts her eyes”, “some things are better left alone”: the question has been asked for nothing."""
    quoted = re.findall("[“「]([^“”「」]*)[”」]?", text)
    if any(len(runs(line, size=2) & runs(text, size=2)) >= .4 * len(runs(line, size=2)) for line in can_say):
        return False
    if quoted:
        meant = [part for part in re.split("[，。！？；…—、,.!?]+", "。".join(quoted)) if part.strip() and not _SAYS_LITTLE.search(part)]
        return sum(map(len, meant)) < 7 and not any(_A_FIGURE.search(part) for part in meant)
    return bool(_SHUTS.search(text)) or not _LETS_OUT.search(text)


def keeps_quiet(text: str) -> bool:
    return bool(_SHUTS.search(text))


def no_shrugs(text: str) -> str:
    """The closing words of a round are no place to say once more that somebody kept quiet."""
    return "".join(one for one in sentences(text) if "“" in one or not _SHUTS.search(one))


_KIN = re.compile("女儿|儿子|孩子|弟弟|妹妹|哥哥|姐姐|丈夫|妻子|老婆|太太|爷爷|奶奶|祖父|祖母|外公|外婆|父亲|母亲|爸|妈|爹|舅舅|叔叔|姑姑|徒弟|学徒|师傅|老板|东家|雇主|护卫|保镖|管家|司机|秘书|助手|搭档")


def spoken_of(asked: str, people: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Who “your daughter” is, as the story has it. Left to itself, a model gives her another name."""
    words, found = set(_KIN.findall(asked)), {}
    for name, about in people:
        whose = next((part for part in re.split("[，、]", re.split("[。；\n]", about)[0]) if any(re.search(f"{word}(?![的娘])", part) for word in words)), "")
        if whose and name not in asked and not re.search("其实|瞒着|真实|假扮|冒充", whose):
            found[name] = whose[:30]
    return dict(list(found.items())[:3])


# --- pictures that have been used ------------------------------------------------------------------------------------

_PICTURES = {
    "eyes": "眼神|目光|视线|眼底|眼里|眼中|瞳孔", "face": "神色|神情|脸色|面色|表情|嘴角|指节|背影|微微一[怔愣颤]", "voice": "声音(?:低沉|沙哑|颤抖|发颤|平淡|很轻|里)|语气",
    "air": "空气|气氛|气息|弥漫|味道", "quiet": "死寂|寂静|沉默|静得|静悄悄|鸦雀无声", "wind": "风声|窗外|寒意|阴风|夜风|冷风|寒风", "fog": "雾",
    "light": "烛[光火]|灯光|灯火|光线|昏暗|月光|阴影|影子|火光|摇曳", "noise": "声响|低语|嘶吼|拖[拽行]|脚步声|轰鸣|老歌|留声机|翻书声|走调|哄笑|水声|水流声|回荡",
    "bent": "(?:没(?:有)?|不)抬头|头[也都]?(?:没|不)抬|低着头", "threat": "逼近|(?:什么|有)东西|越来越近|蠢蠢欲动|蠕动|爬[来行向]",
}
_QUOTE = re.compile("[“「]([^“”「」]+)[”」]")
_PICTURE = {name: re.compile(words) for name, words in _PICTURES.items()}
_HE = re.compile("^(?:他|她|对方)(?!们)")
_SHIFTY = re.compile("(?:眼神|目光|视线|眼睛|神色)[^，。“”]{0,8}(?:躲闪|闪[烁躲避]|游移|飘忽|回避|不定|躲开|移开)|(?:避开|躲开)[^，。“”]{0,8}(?:目光|视线|眼睛)|欲言又止"
                     "|(?:似乎|显然|好像|仿佛)?不[想愿][^，。“”]{0,3}多(?:说|谈|言|讲|提)|支支?吾吾|含糊其[辞词]")
_NOT_SHIFTY = re.compile("(?:并?没有?|不再|毫不|不)(?:躲闪|回避|闪躲|含糊)[，、]?")  # The model has been told not to, and says that it does not.
_SHE_SAID = re.compile("[^，。“”]{0,8}[说道喊吼][道着]?。")  # What was said has gone.
_YES_OR_NO = re.compile("(?:不|是|对|没有?|有|好|行|可以|谢谢|当然|不行|不知道|我|的|了|吧)+")
_ONCE_MORE = re.compile("再(?:看|读|念|听|说|讲|问)|重(?:新|复|读|看)|又(?:看|读|问)|刚才(?:说|讲|写)|一遍")
# A wound or a thing with too many eyes is what they have come for. It may be looked at twice.
_FLESH = re.compile("血(?![色缘统型])|肉(?!眼)|骨(?!气|干|折)|内脏|肠子|脑浆|脓|皮(?:肤|下|开|翻)|伤口|刀口|断[肢臂指手腿]|残肢|尸|溃烂|腐烂|蛆|触[手须]|獠牙|鳞|黏液|粘液|眼[珠球眶]|[几数两三四五六七八九十多无]+[只颗个]眼")
_LIKE = re.compile("仿佛|好像|似乎|像(?:是)?|就像|宛如")
_NOTHING_THERE = re.compile("(?:没有?|并未|未)(?:再)?(?:发现|找到|看[见到出]|听[见到出]|别的|异[常样])|什么(?:也|都)没|空(?:的|无一)|不在")


def pictures(text: str) -> set[str]:
    return {name for name, words in _PICTURE.items() if words.search(text)}


def _pieces(sentence: str) -> list[str]:
    """Clauses with their commas. What somebody says stays in one piece, with the words that lead up to it."""
    made, start, quoted = [], 0, False
    for index, sign in enumerate(sentence):
        if sign in "“”":
            quoted = sign == "“"
        if sign in "，；" and not quoted:
            made.append(sentence[start:index + 1])
            start = index + 1
    return [piece for piece in [*made, sentence[start:]] if piece]


AMBIENCE = {"air", "quiet", "wind", "fog", "light", "noise"}


def lately(told: Sequence[str], *, most: int = 5) -> set[str]:
    """What the last few tellings have painted already."""
    return set().union(*map(pictures, told[-most:]))


def plain_facts(told: Iterable[str]) -> list[str]:
    """What has happened, without the candles: a model shown its own candles lights them again."""
    return [left for text in told if (left := without_old_pictures(text, used=set(_PICTURE)))]


def _without_shifty_words(piece: str, used: set[str]) -> str:
    """“…, his eyes wandering: “The key hangs in the hall.””: he has answered, so leave his eyes alone."""
    lead, quote, rest = piece.partition("“")
    seen = pictures(lead)
    return f"说：“{rest}" if quote and lead and (_SHIFTY.search(lead) or seen and seen <= used) else piece


def without_old_pictures(text: str, *, used: set[str], names: Iterable[str] = (), does: str = "", keep: str = "", told: Iterable[str] = ()) -> str:
    """Leave out the clauses that only paint what has been painted a moment ago, or say once more what was ``told``.

    ``keep``: what has to stay. ``does``: what the players are after just now. ``names``: whoever a clause may be about."""
    text = _NOT_SHIFTY.sub("", text)
    told, names, wanted, looked = list(told), sorted(names, key=len, reverse=True), runs(keep, size=2), pictures(does + keep)
    used, before, kept = used - looked, runs(*told, size=3), []
    each, again = [runs(one, size=2) for one in told], bool(_ONCE_MORE.search(does))
    theirs = wanted | runs(does, size=2)

    def heard(sentence: str) -> bool:
        mine = runs(sentence, size=2)
        return len(mine) >= 12 and not again and "“" not in sentence and len(mine & wanted) < .4 * len(mine) and any(len(mine & one) >= .7 * len(mine) for one in each)
    words = {plain_text(one) for text_ in told for one in _QUOTE.findall(text_)}

    def parroted(sentence: str) -> bool:
        """“Thirteen,” she says, for the fourth time."""
        quoted = [plain_text(one) for one in _QUOTE.findall(sentence)]
        return bool(quoted) and not again and all(len(one) <= 8 and one in words and not _YES_OR_NO.fullmatch(one) for one in quoted)
    for sentence in sentences(text):
        if heard(sentence) or parroted(sentence) or _SHE_SAID.fullmatch(sentence.strip()) and not (kept and kept[-1].rstrip().endswith("”")):
            continue
        made, who, cut_off, fleshly = "", "", False, bool(_FLESH.search(sentence))
        for piece in _pieces(sentence):
            mine, seen, sense = runs(piece, size=2), pictures(piece), runs(re.sub("^(?:随后|接着|然后|这时|说完)，?", "", piece), size=3)
            matters = "“" in piece or fleshly or "：" in piece or _NOTHING_THERE.search(piece) or len(mine & theirs) >= .4 * max(len(mine), 1)
            if not matters and (seen and seen <= used or len(sense) >= 6 and len(sense & before) >= .8 * len(sense) or cut_off and _LIKE.match(piece)) or (
                    "“" not in piece and "eyes" not in looked and _SHIFTY.search(piece) and len(mine & wanted) < .4 * max(len(mine), 1)):
                who, cut_off = next((name for name in names if piece.startswith(name)), he[0] if (he := _HE.match(piece)) else who), True
                continue
            if "“" in piece and "eyes" not in looked:
                name = next((name for name in names if piece.startswith(name)), "")
                piece = name + _without_shifty_words(piece.removeprefix(name), used)
            if who and not any(name in piece[:len(name) + 2] for name in names):
                piece = f"{who}{'说：' if piece.startswith('“') else ''}{_HE.sub('', piece)}"
            used, who, cut_off = used | seen - looked, "", False
            made += piece
        if made and made[-1] in "，；":
            made = f"{made[:-1]}。"
        if made == sentence or len(plain_text(made)) >= (14 if pictures(made) and "“" not in made else 3):
            kept.append(made)
    return re.sub(r"\n{2,}", "\n", "".join(kept)).strip()


def said_before(said: str, before: Iterable[str]) -> bool:
    """The same answer with one word changed."""
    mine = runs(said, size=2)
    return len(mine) >= 6 and any(len(mine & runs(one, size=2)) >= .75 * len(mine) for one in before)
