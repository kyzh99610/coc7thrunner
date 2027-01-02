"""What an AI player wants to do has to be his own idea, and something that can be done where he stands.

Three players with the same small model ask the same person the same question, or leaf through papers that lie in another house.
Whoever does gets to think once more and is told why. That makes a better round than a stock phrase."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
import re

from coc_runner.application.npc_voice import runs
from coc_runner.application.what_stands import mate_asked
from coc_runner.domain.belongings import part_of_the_house

NOT_CLEAR = "上一次没说清楚要做什么。盯住眼前一样具体的东西，或者一个人。"
DONE_BEFORE = "这件事已经做过了，再做也是一样。换一件别的事。"
SAME_QUESTION = "队友已经在问「{}」了。别再问这一句：去看一样东西，或者问另一件事。"
ELSEWHERE = "{0}不在这里，那边的东西现在碰不到。要么动身去{0}，要么查眼前的东西。"
IN_VAIN = "「{}」已经问过好几遍，没有问出来。别再追这一句：换一样东西查，或者动手去做。"
ASKED_BEFORE = "「{}」上一轮已经有人问过了。照刚才听到的往下走：问一件新的事，或者动手去做。"
NOTHING_MORE = "{}已经翻来覆去看过好几回，没有别的了。去看另一样东西，问另一件事，或者动身去别处。"
PUT_IT_AWAY = "{}前两回刚用过，收起来。这次空着手去做，或者用这里有的东西。"
MATES_KNOW_NO_MORE = "{}是你的队友，这里的事他知道的不比你多。自己动手去看、去试，或者问在场的别人。"
NOT_AROUND = "{}不在这里，现在问不到。问眼前的人，查眼前的东西，或者动身去找。"
NOT_THERE = "{}，这样拿不到。要么找有它的人要、跟他抢，要么做别的。"
ONLY_GRABS = "已经连着伸手抢了两轮。换个法子：套话、骗、拿东西换、掉包、叫人作证，或者先放一放，去查案子。"
NO_MORE = "{}，再也没有了。别再提它，做别的。"
RIGHT_HERE = "{}就在你旁边，不用去别处找。有话当面说，或者做别的。"
LETS_IT_PASS = "刚才有这么一件事，「{}」，你像没看见一样。这一轮先冲这个人来：还手、夺回来、当面质问、躲开、告诉别人，挑一样。"
NOT_INVENTED = "{}那时候还没有。换一样那个年代有的东西。"

# Better said twice than a stock phrase: with these the second idea is good enough.
NOT_ON_ANYBODY = "别再挨个看谁身上有没有{}了，已经有人看过，没有。做一件别的事。"
BUILT_IN = "{}是装死在这里的，拿不到手里，也抡不起来。要动它就在原地动，不然换一件事做。"
AGAINST_HIMSELF = "only_you_know 里写着你不能让“{}”这件事成，怎么自己动手去办？换一件：拦住别人，或者抢先办你自己的事。"
_NO_GREAT_HARM = tuple(line.partition("{}")[2] or line for line in (LETS_IT_PASS, NOT_THERE, ASKED_BEFORE, NOTHING_MORE, PUT_IT_AWAY, IN_VAIN, ONLY_GRABS))

_TOWARDS = re.compile("(?:去|到|往|回|进|奔|赶|冲|跑|溜|摸|上|下|离开|走|从|向|朝|通|在|是|叫|找|说起?|提到?|问|画着|写着|标着|关于|[“「（])(?:了|着|那个?|这个?)?$")
_ABOUT_THE_WORLD = re.compile("谁|哪|几[个点年天层]|多少|什么|有没|是不是|[吗？?]$")
_BETWEEN_US = re.compile("你|咱|我们|要不要|敢不敢|一起|先|怕|伤|累|冷|饿|疼|痛|信|觉得|打算|怎么办|准备")


_ONE_WAY_TO_ASK = (("多少年|几年|多长时间|多少天|几天|多少日子", "多久"), ("什么时候|啥时候|何时|哪一?[年天日]|几时", "何时"), ("什么人|哪个人|何人", "谁"), ("到底|究竟|[这那]|[个根张只把件块条截道]|[是的了着在呢吗啊吧]|一直|可曾|曾经", ""))


def _gist(question: str) -> set[str]:
    """“How many years has this nail been in?” and “since when, exactly, is the nail there” are the same few words."""
    for ways, one in _ONE_WAY_TO_ASK:
        question = re.sub(ways, one, question)
    return runs(question, size=2)


def question_in(text: str) -> str:
    """“I lift the lamp: ‘Who lit it?’” asks who lit it, and so does “I ask the widow who lit it”."""
    if said := "".join(re.findall("[“「]([^”」]*[？?])", text)):
        return said
    found = re.search("(?:问|打听|请教)(?:了|着|一下|一?声)?([^。“「]{4,})", re.sub("[“「][^”」]*[”」]?", "", text))
    return found[1] if found else ""


def asks_the_same(text: str, others: Iterable[str]) -> str:
    """The question somebody else is asking in this very round, if this is it once more."""
    mine = _gist(question_in(text))
    for other in others:
        theirs = _gist(said := question_in(other))
        both = mine & theirs
        to_the_point = len(both) >= 3 and any(re.fullmatch("谁[^，]|[^，]谁|[^多]多|[^何]何|时[^，]", pair) for pair in both)
        if min(len(mine), len(theirs)) >= 3 and (len(both) >= .6 * min(len(mine), len(theirs)) or to_the_point):
            return re.sub("^[，,：: ]+", "", said)[:30]
    return ""


def asked_a_round_ago(text: str, lately: Iterable[str]) -> str:
    """A friend's question, nearly word for word, after everybody has heard the answer."""
    mine = runs(question_in(text), size=2)
    return question_in(text).strip("，,：: ")[:30] if len(mine) >= 4 and any(len(mine & runs(question_in(old), size=2)) >= .8 * len(mine) for old in lately) else ""


def to_nobody(text: str) -> str:
    """In an empty place “who tied this?” is asked of the air. What he does along with it is enough."""
    deed = re.sub("[：:，,]?[“「][^”」]*[”」]", "", text).strip("，。,. ")
    return f"{deed}。" if len(deed) >= 8 and "“" in text and _ABOUT_THE_WORLD.search(asked := question_in(text)) and not _BETWEEN_US.search(asked) and not deed.endswith(("喊", "说", "道", "问")) else text


def worn_out_thing(text: str, earlier: Sequence[str], things: Iterable[str]) -> str:
    """The nail in the wall, which this table has now looked at from every side."""
    deed = re.sub("[“「][^”」]*[”」]?", "", text)
    return next((thing for thing in things if thing[-2:] in deed and sum(thing[-2:] in old for old in earlier) >= 3), "")


_PROPS = re.compile("听诊器|放大镜|手电筒?|急救包|手帕|笔记本|本子|相机|怀表")


def same_prop(text: str, mine: Sequence[str]) -> str:
    """The doctor and his stethoscope, on the wall, on the pipe and on the gong."""
    found = _PROPS.search(re.sub("[“「][^”」]*[”」]?", "", text))
    return found[0] if found and sum(found[0][:2] in old for old in mine[-4:]) >= 2 else ""


def without_echo(text: str, heard: Iterable[str]) -> str:
    """“That nail has been there eleven years, like him”, says the widow, and then the player says it too."""
    said = re.search("[：:，,]?[“「]([^”」]{6,})[”」]", text)
    mine = runs(said[1], size=3) if said else set()
    if not said or not mine or any(len(mine & runs(line, size=3)) >= .8 * len(mine) for line in heard) is False:
        return text
    deed = text.replace(said[0], "").strip("，。,. ")
    return f"{deed}。" if len(deed) >= 6 and not deed.endswith(("喊", "说", "道", "问")) else ""


def without_staring(text: str, before: Iterable[str]) -> str:
    """“I fix my eyes on him and ask”, all three of them, every round. He may just ask. And not everything is done “一把”."""
    before = list(before)
    if any("一把" in old for old in before):
        text = re.sub("^(我)一把(?=[抢夺拽扯抄抓揪抽撕推拉掀])", r"\1", text)
    if not any("盯着" in old or "盯住" in old for old in before):
        return text
    return re.sub("^我(?:死死|紧紧)?盯[着住]([^，。：“”]{1,8}?)(?:的(?:眼睛|脸))?，?(?:问道?|追问|逼问)(?:他|她|它)?(?=[^，。：“”])", r"我问\1，", text)


def asked_in_vain(text: str, earlier: Iterable[str]) -> str:
    """The question the whole table has been running after for three rounds, if this is it again."""
    return question_in(text).strip("，,：: ")[:30] if sum(bool(asks_the_same(text, [one])) for one in earlier) >= 3 else ""


def far_away(text: str, here: str, places: Iterable[str]) -> str:
    """The other place whose things he lays his hands on from here. Whoever sets out for it, or only speaks of it, does no such thing."""
    told = re.sub("(?:问|打听|告诉|请教|聊)[^。；]*", "", re.sub("[“「][^”」]*[”」]?", "", text))
    for place in sorted({place for place in places if place != here and place not in here and here not in place}, key=len, reverse=True):
        if len(place) < 3:  # “码头” is in every other sentence. Only “I leaf through the 船行 papers” lays hands on it.
            if re.search(f"(?:翻|摸|撬|拆|掀|抽|搜|检查|查看)(?:开|了|看|一下)?{re.escape(place)}", told):
                return place
            continue
        for found in re.finditer(re.escape(place), told):
            if _TOWARDS.search(told[:found.start()]) or re.search(f"(?:去|到|往|回|进|赶到|冲到|走到){re.escape(place)}", told):
                break
            return place
    return ""


_A_THING = re.compile("(?<![第每])(?:[一两二三四五六七八九十几半数]|那|好几)(?:[张辆把只本盏捆份块圈杯条扇台座封支根排串盒箱包件面幅叠枚瓶壶具副架堆双袋卷页摞])(?:[^，。；：、“”！？]{0,12}的)?([^，。；：、“”！？的着]{2,9})")
_IT_LIES = re.compile("[停放摆压挂搁贴靠堆落倒立站躺散铺盖插横露写刻标留夹朝向对从在是有被还已正也都又很没不和跟与上下里外边旁前后中间着了过亮响摊移推说按晃拉扯飘挪递照]")


def things_in(summary: str) -> list[str]:
    """What somebody could pick up or walk up to in a room: “a yellow handcar stands outermost” has a yellow handcar in it."""
    found = [word[:cut.start()] if (cut := _IT_LIES.search(word, 1)) else word for word in _A_THING.findall(summary)]
    return [word for word in dict.fromkeys(found) if 2 <= len(word) <= 6 and not re.search("^(?:人|小时|分钟|年|天|声|步|次|手)|[人们]$", word)]


def looks_for(text: str, mates: Iterable[str]) -> str:
    """“I run to the newspaper office to find him”, and he is standing next to her. ``mates``: whoever does."""
    told = re.sub("[“「][^”」]*[”」]?", "", text)
    return next((name for name in mates if re.search(f"(?:去|到|往|回|进)[^，。；]{{0,12}}(?:找|寻|问){re.escape(name)}(?!的|要的|说的|手里|身上)|(?:跑去|出去|四处|到处)?找{re.escape(name)}(?:在哪|去了哪)", told)), "")


def will_do(objection: str) -> bool:
    return objection.endswith(_NO_GREAT_HARM)


def own_part(text: str, others: Iterable[str]) -> str:
    """Only the question is somebody else's, and what he does along with it is his own: then he does it without a word."""
    deed = re.sub("[：:，,]?[“「][^”」]*[”」]", "", text).strip("，。,. ")
    return f"{deed}。" if "“" in text and len(deed) >= 8 and asks_the_same(text, others) and not question_in(f"{deed}。") and not deed.endswith(("喊", "说", "道")) else text


def why_not(text: str, *, me: str, taken: Sequence[str], players: Iterable[str], here: str = "", places: Iterable[str] = (),
            away: str = "", too_early: str = "", again: bool = False, earlier: Iterable[str] = (), lately: Iterable[str] = (), elsewhere: str = "", worn: str = "", prop: str = "", not_there: str = "", wronged: str = "", against: str = "", mark: str = "", right_here: str = "") -> str:
    """What is wrong with this idea, for the one who had it, or nothing. ``again``: he or somebody else has done the same already.
    ``away``: whom he turns to, and that one is not here. ``earlier``: what everybody has done in the rounds before, and ``lately`` in the last.
    ``elsewhere``: the place where the thing is that he wants to touch. ``worn``: what has been looked at often enough. ``prop``: what he always takes out.
    ``not_there``: who has the thing he is after, or what became of it. ``wronged``: what a mate has just done to him, and he says nothing about it. ``mark``: what nobody here has on his skin. ``right_here``: the mate he sets out to find, who is next to him."""
    if not text:
        return NOT_CLEAR
    if too_early:
        return NOT_INVENTED.format(too_early)
    if wronged:
        return LETS_IT_PASS.format(wronged)
    if against:
        return AGAINST_HIMSELF.format(against)
    if mark:
        return NOT_ON_ANYBODY.format(mark)
    if fixed := part_of_the_house(text):
        return BUILT_IN.format(fixed)
    if right_here:
        return RIGHT_HERE.format(right_here)
    if not_there:
        return not_there if not_there == ONLY_GRABS else NO_MORE.format(not_there) if not not_there.endswith(("身上", "动过")) else NOT_THERE.format(not_there)
    if asked := asks_the_same(text, taken):
        return SAME_QUESTION.format(asked)
    if asked := asked_in_vain(text, earlier):
        return IN_VAIN.format(asked)
    if again:
        return DONE_BEFORE
    if asked := asked_a_round_ago(text, lately):
        return ASKED_BEFORE.format(asked)
    if worn:
        return NOTHING_MORE.format(worn)
    if prop:
        return PUT_IT_AWAY.format(prop)
    if place := far_away(text, here, places) or elsewhere:
        return ELSEWHERE.format(place)
    if away:
        return NOT_AROUND.format(away)
    mate, asked = mate_asked(text, players, me), question_in(text)
    return MATES_KNOW_NO_MORE.format(mate) if mate and _ABOUT_THE_WORLD.search(asked) and not _BETWEEN_US.search(asked) else ""
