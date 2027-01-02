"""Whoever is asked answers for himself, and what has been told at this table stays as it was told.

A small model lets the landlord speak up when his guard was asked, and has a guest arrive this morning who was counted last night.
So it is shown what has been said about the matter, the words of bystanders are taken out of an answer, and what it writes is
held against the record once more before anybody hears it."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
import math
import re
from typing import Any

from pydantic import BaseModel

from coc_runner.application.npc_voice import runs, sentences
from coc_runner.application.straight_answers import _about, dodges, has_to_do, plain_facts

TRADE = re.compile("[院校馆社所局镇村族船队警店会]长|警[察官探员]|巡[查警]|老板娘?|店主|店员|掌柜|伙计|医生|大夫|护士|神父|牧师|修女|管家|司机|保镖|护卫|侦探|记者|秘书|助手|经理|园丁|厨[师子]|护工|保安|灵媒|房东|服务员|侍者|酒保|教授|老师|守卫|门卫|商人|铁匠|渔夫|猎人|向导")
_STRANGER = re.compile(f"(?:一[个位名]|那[个位名]?|这[个位名]?|旁边的?|另一[个位名])*[^，。“”]{{0,8}}?(?:{TRADE.pattern}|[客工村]人|[房旅酒乘]客|男人|女人|老人|孩子|小伙子?|姑娘|邻居|街坊|学生|水手)")
_ONTO = re.compile("[对向朝跟问看望盯给把替拦劝和与叫](?:着|了|住|向)?(?:一旁的?|旁边的?)?$|指(?:着|了指|向)(?:一旁的?|旁边的?)?$|(?:听见|看见|想起|提到|提起|说起|关于|告诉|打断)(?:了)?$")
_SAYS_SO = re.compile("[说答道问喊叫嚷嘟囔咕哝笑骂吼念]")
_PRONOUN = re.compile("^(?:随后|接着|然后|这时|但|可|不过)?(?:他|她|对方)(?!们)")
_THEN = re.compile("^(?:随后|接着|然后|这时|只见|一旁的?|旁边的?|可是|但是?|不过|直到)+")


@dataclass(frozen=True, slots=True)
class Somebody:
    """A person in the story and every word that means this person."""

    name: str
    called: tuple[str, ...]
    looks: str = ""  # “the guest in the long coat”


def somebody(name: str, about: str, *also: str) -> Somebody:
    first = re.split("[。\n]", about)[0]
    trades = [found[0] for part in re.split("[，、]", first)[:2] if (found := TRADE.search(part)) and "的" not in part]
    return Somebody(name, tuple(dict.fromkeys(word for word in (name, name.split("·")[0], *also, *trades) if len(word) > 1)) or (name,), first[:40])


@dataclass(frozen=True, slots=True)
class Speech:
    sentence: str
    who: str = ""  # a name, a stranger's trade, or nothing if there is no telling
    words: str = ""  # what stands between the quotation marks


def _named(text: str, cast: Sequence[Somebody], *, begins: bool) -> str:
    """The person a clause begins with, or the last one it mentions."""
    found = [(text.rindex(word) if not begins else text.index(word), len(word), one.name) for one in cast for word in one.called if word in text]
    if begins:
        found = [(at, size, name) for at, size, name in found if at <= 1 and not text[at + size:].startswith(("的", "身", "面前", "旁"))]
        return min(found, key=lambda each: (each[0], -each[1]))[2] if found else ""
    return max(found)[2] if found else ""


def _whose(lead: str, before: str, last: str, cast: Sequence[Somebody], players: Sequence[str]) -> str:
    """Who opens his mouth after these words. ``before``: everything told up to here, ``last``: who spoke last."""
    clauses, story = [part for part in re.split("[，；：。]", lead) if part.strip()], [one for one in cast if one.name not in players]
    for index in range(len(clauses) - 1, -1, -1):
        clause = _THEN.sub("", clauses[index].strip())
        if who := _named(clause, cast, begins=True):
            return who
        if _PRONOUN.match(clause):
            if (newcomer := re.search("(?:是|叫)([一-鿿]{2,4})$", clauses[index - 1].strip())) and index and not any(newcomer[1] in one.called for one in cast):
                return newcomer[1]  # “The one who opens the gate is 焦顺, he says”: not in the list of people, and it is he who says it.
            return _named(before + "，".join(clauses[:index]), story, begins=False) or last
        if (found := _STRANGER.match(clause)):
            return next((one.name for one in story if len(runs(found[0], size=2) & runs(one.looks, one.name, size=2)) >= 2), found[0].split("的")[-1])
    return last if not clauses else ""


def speeches(text: str, cast: Sequence[Somebody], players: Sequence[str] = ()) -> Iterator[Speech]:
    """Every sentence, and who says what is said in it."""
    everybody, so_far, last = [*cast, *(Somebody(name, (name,)) for name in players)], "", ""
    parts = sentences(text)
    for sentence, follows in zip(parts, [*parts[1:], ""], strict=False):
        lead, quote, rest = sentence.partition("“")
        if not quote:
            yield Speech(sentence)
        else:
            words, _, behind = rest.partition("”")
            tail = re.split("[，。：]", (behind.strip("。 ") or follows if "“" not in follows else behind).lstrip("，"))[0]  # “I come from the north,” the guest says.
            who = _whose(tail if not lead.strip() and _SAYS_SO.search(tail) else lead, so_far, last, everybody, players)
            last = who or last
            yield Speech(sentence, who, words)
        so_far += sentence


def _takes_himself_for_another(words: str, who: str, called: Iterable[str]) -> bool:
    """“I have been with Mr Crane for three years”, says Mr Crane: the model has put his servant's words in his mouth."""
    return any(len(name) > 1 and re.search(f"我[^，。！？]{{0,4}}(?:跟|陪|替|给|帮|问|找|伺候|服侍|保护|认识)[^，。！？]{{0,3}}{re.escape(name)}", words) for name in {who, *who.split("·"), *(name for name in called if who.endswith(name))}) or _sent_to_himself(words, who)


def _sent_to_himself(words: str, who: str) -> bool:
    """“If you want to know, go and ask Zhou”, says Zhou."""
    return any(len(name) > 1 and re.search(f"(?:去|得|该|要|找|直接|自己|你们?)问(?:问)?{re.escape(name)}(?!的|家|们)|(?:去|得|该|要)找{re.escape(name)}(?!的|家|们)", words) for name in {who, who.split("·")[0]})


def in_his_own_words(text: str, who: str, cast: Sequence[Somebody], players: Sequence[str] = (), *, keep: str = "") -> str:
    """The answer of the one who was asked, without the bystanders who were quicker. Nothing at all if only they have answered.

    ``keep``: what has to be said, whoever says it."""
    if "“" not in text or all(one.name != who for one in cast):
        return text
    if _NOBODY_YET.match(text) and next(speeches(text, cast, players)).who in {"", who}:
        text = f"{next(each.called for each in cast if each.name == who)[0]}{'说：' if text.startswith('“') else ''}{text}"  # “Without looking up: ‘Seven years.’” Who was it?
    kept: list[str] = []
    dropped, answered, needed, called = False, False, runs(keep, size=2), next(each.called for each in cast if each.name == who)
    for one in speeches(text, cast, players):
        somebody_else = one.who and one.who != who and one.who not in players or _takes_himself_for_another(one.words, who, called)
        if one.words and somebody_else and len(runs(one.words, size=2) & needed) < 4:
            dropped = True
            continue
        if dropped and not one.words and _PRONOUN.match(one.sentence.strip()):
            continue  # “He taps his foot”: that goes with him.
        dropped, answered = False, answered or bool(one.words and one.who in {who, ""})
        kept.append(one.sentence)
    left = "".join(kept).strip()
    if left == text.strip():
        return by_his_name(text, called[0])
    return by_his_name(left, called[0]) if answered or any(word in left for word in called) else ""


def without_bystanders(text: str, cast: Sequence[Somebody], players: Sequence[str] = (), *, but: Iterable[str] = ()) -> str:
    """Somebody has been asked and has answered. That nobody else has to add anything ends the round."""
    fine = {"", *players, *but}
    return "".join(one.sentence for one in speeches(text, cast, players) if not one.words or one.who in fine).strip()


_NOBODY_YET = re.compile("“|(?:头也|没[看抬回接有]|瞥|盯着|抬[起头眼]|摇了?摇?头|点了?点?头|笑了|叹了|皱|低[着下]头|指了?指|想了|放下|愣了|耸|摆了?摆|压低|望着|擦着|哼了|冷冷|把)")


_ADDRESSED = re.compile("(?:问|请教|告诉|打听|喊住?|劝|骗|求|对|向|跟|和)(?:了|着|一下|一?声)?(?:那个|这个|那位|这位)?([^，。：:“”「」？?！!、；\\s]{1,14}?)(?:说道?|道|问道?|喊道?|搭话|搭腔|打招呼|开口)?[，：:“「]|[给递](?:了|到)?([^，。：:“”「」？?！!、；\\s]{2,14}?)(?:看|瞧|过目)(?:看|一眼|一看)?[，：:“「]")
_WALKS_UP = re.compile("(?:走到|凑到|凑近|走近|靠近|走向|拦住|拉住|盯着|盯住|对着|看着|转向)([^，。：:“”的]{1,10}?(?:的[^，。：:“”]{1,4}?)?)(?:面前|身边|跟前|旁边|身旁)?，[^，。“”]{0,6}$")
_POINTED = re.compile("[照看指走望朝面转伸冲奔跑扑靠凑射打扔投倒挪移推拉]$")
_NO_NAME = re.compile("^(?:[他她它你您我咱]们?|对方|自己|大家|大伙儿?|所有人|别人|人|谁|一下|一句|清楚|明白|话|起|题|候|路)$")


def addressed(text: str) -> str:
    """“I ask the bodyguard Hill: since when has the cook been here?” is for the bodyguard, whoever else is in the question."""
    found = next((one for one in _ADDRESSED.finditer(text) if not _POINTED.search(text[:one.start()])), None)  # “I point the lamp at the stove and ask the widow”
    who = (found[1] or found[2]) if found else ""
    if who and not re.match("[他她它](?!们)|对方", who) and not _NO_NAME.match(who):
        return who
    him = re.search("(?:问|告诉|劝|求|对|跟|向)(?:了|着|一下)?(?:[他她它](?!们)|对方)", text)
    before = _WALKS_UP.search(text[:him.start()]) if him else None  # “I walk up to the guest in the coat and ask him”
    return before[1] if before and not re.search("[边口前旁后里上下门窗桌墙炉]$", before[1]) and not _NO_NAME.match(before[1]) else ""


_LIKE_A_PERSON = re.compile(f"{TRADE.pattern}|[人客头孩婆嫂婶娘爷奶叔伯舅哥姐弟妹们手兵员工徒]$|先生|小姐|太太|师傅|姑娘|小伙|[老小阿][一-鿿]$|夫(?=[老小阿])|[^，。]长$")  # “更夫老葛”
_A_QUESTION = re.compile("什么|啥|哪|谁|怎么|怎样|咋|多少|[几吗呢]|为何|是不是|有没有|能不能|会不会|[是认记]不")


def turned_to(text: str, known: Iterable[str]) -> str:
    """“I pat the driver on the shoulder and ask about the load for the city”: nobody is called “the load for the city”."""
    who, known = addressed(text), list(known)
    if not who or any(word in who for word in known):
        return who
    return "" if _A_QUESTION.search(who) or not _LIKE_A_PERSON.search(who) and any(word in text for word in known) else who


def mate_asked(text: str, players: Iterable[str], asker: str) -> str:
    """“I ask Lin: who has the key?” is for whoever plays Lin, not for the Keeper."""
    for name in players:
        called = "|".join(re.escape(part) for part in {name, *name.split("·")} if len(part) > 1)
        if name != asker and called and re.search(f"(?:问|请教|告诉|喊|叫)(?:了|着|一下|一?声)?(?:{called})(?!的|家|们)|(?:对|向|跟|和|朝)(?:着)?(?:{called})(?:说|问|道|讲|喊|商量|打听|[：:，]?[“「])", text):
            return name
    # “I hold the pipe against Jiang's chest: did you see it or not?” Nobody else is being asked.
    said = re.search("([^，。；“”]+)[：:，,]?“[^”]*你[^”]*”?[^“”]*$", text)
    if said and not re.search("(?:问|对|向|跟|朝|冲)", said[1]):
        return next((name for name in players if name != asker and name in said[1]), "")
    return ""


def opens_his_mouth(text: str) -> str:
    """“He does not answer, he only looks at her, his voice shaking: ‘It has grown into it.’” Then he does answer."""
    return re.sub("(?:没有?|不)(?:答话|说话|回答|吭声|出声|接话|应声|开口|作声|言语)，(?:只是|只)?(?=[^。！？“”]{0,24}[：:]“)", "", text)


def left_to_him(text: str, mate: str) -> str:
    """The Keeper neither answers for that player nor has them shrug it off: “Zhou says nothing and puts the stethoscope away.”"""
    called = "|".join(re.escape(part) for part in sorted({mate, *mate.split("·")}, key=len, reverse=True) if len(part) > 1)
    kept = [re.sub(f"[，；](?:可是?|但是?|不过|而)?(?:{called})(?!的|那|家)[^“”]*?([。！？])$", r"\1", part) for part in sentences(text) if not re.match(f"\\s*(?:{called})(?!的|那|家)", part)]
    left = "".join(kept).strip()
    return "" if re.fullmatch(f"[^。！？“”]*问[^。！？“”]*(?:{called})[^。！？“”]*[。！？]?", left) else left


UP_TO_HIM = "{0}听见了。怎么回答，由{0}自己说。"


def asked_by_mates(said: Iterable[tuple[str, str]], me: str, players: Sequence[str]) -> list[str]:
    """What the others at the table have asked me since I last opened my mouth. (who, the words), the latest last."""
    mine: list[str] = []
    for who, text in said:
        if who == me:
            mine = []
        elif who in players and mate_asked(text, [me], who):
            mine.append(text if text.startswith(who) else f"{who}：{text}")
    return list(dict.fromkeys(mine))[-2:]


_HE = re.compile("^(?:他|她)(?!们|俩|的)")


def by_his_name(text: str, name: str) -> str:
    """What is left of an answer may start with “he”, and the sentence with his name is gone."""
    return _HE.sub(name, text) if name else text


# --- what has been told ----------------------------------------------------------------------------------------------

_MOVES = re.compile("^(?:从“|你们(?:决定|动身|离开)|这里有个人|[^，。]{2,8}动身)")
_NO_IDEA = re.compile("^(?:还是那句话：|(?:这个?|这事)?我(?:真的?)?(?:答不上来|不知道|说不准|没留意过?)。(?:要说别的，)?)")  # Whoever did not know yesterday may know today.
_SAYS_SOMETHING = re.compile("[零一两二三四五六七八九十百千\\d]+[个年天点次岁位人枚块条只间层号月日]|今[早天晚]|昨[天晚夜]|前天|去年|上[周个]|从[来没]|没有?|不[在见是认会]|一直|只有|已经|早就|走了|死")


def statements(told: Iterable[str], cast: Sequence[Somebody], players: Sequence[str] = ()) -> list[tuple[str, str]]:
    """(who said it, the words): everything the players have been told, sentence by sentence, without the candles."""
    made: dict[str, str] = {}
    for text in told:
        for one in speeches(text.replace("「", "“").replace("」", "”"), cast, players):
            line = _NO_IDEA.sub("", one.words) if one.words else "".join(plain_facts([one.sentence])).strip()
            if len(line) < 6 or one.who in players or not one.words and (_MOVES.match(line) or any(line.startswith(name) for name in players)):
                continue
            line = f"{one.who or '有人'}说：「{line[:70]}」" if one.words else line[:80]
            made.pop(line, None)
            made[line] = one.who
    return [(who, line) for line, who in made.items()]


def whoever_it_was(said: Iterable[tuple[str, str]], asked: str) -> list[tuple[str, str]]:
    """Only what has been spoken. An answer without a name in front of it is the answer of the one who was asked."""
    return [(who or asked, line if who else line.replace("有人说：", f"{asked}说：", 1)) for who, line in said if who or asked and line.startswith("有人说：")]


def bearing_on(text: str, said: Sequence[tuple[str, str]], *, who: str = "", cast: Sequence[Somebody] = (), most: int = 5) -> list[str]:
    """What has been said about this before, oldest first, and the last words of whoever is asked now."""
    names = "|".join(map(re.escape, sorted({word for one in cast for word in one.called if one.name == who}, key=len, reverse=True)))
    wanted = _about(re.sub(names, "，", text) if names else text)
    each = [_about(re.sub("^[^「]{1,12}说：", "", line)) for _, line in said]
    common = Counter(pair for one in each for pair in one)
    worth = [sum(math.log((len(said) + 1) / common[pair]) + .3 for pair in one & wanted) for one in each]
    near = [at for at in sorted(range(len(said)), key=lambda at: -worth[at]) if worth[at] >= 1.2][:most]
    own = [at for at, (speaker, _) in enumerate(said) if who and speaker == who][-2:]
    return [said[at][1] for at in sorted({*near[:most - len(own)], *own})]


def what_about(does: str, new: str, who: str, cast: Sequence[Somebody]) -> str:
    """What to look up before he may say this: the question, and his answer without the people he happens to mention.

    “There is one key, and I have it, as Mr. Wilde told me to say” is about the key. Everything ever said of Mr. Wilde would come up instead."""
    names = sorted({word for one in cast for word in one.called if word not in does}, key=len, reverse=True) if who else []
    return does + (re.sub("|".join(map(re.escape, names)), "，", new) if names else new)


def as_the_story_goes(text: str, who: str, tells: Sequence[tuple[str, Sequence[str]]], cast: Sequence[Somebody] = ()) -> list[str]:
    """What the module has people say about this, whether or not anybody has asked them yet. His own lines first."""
    lines = [(name, f"{name}说：「{line}」") for name, each in tells for line in each]
    return [line for mine in (True, False) for line in bearing_on(text, [one for one in lines if (one[0] == who) is mine], cast=cast, most=2)] if who else []


def in_order_of_weight(answers: Sequence[tuple[str, str]], module: Sequence[str], who: str) -> list[str]:
    """Answers to this very question first. Whoever has given one keeps to it, even if the module meant him to say something else."""
    spoke = any(name == who for name, _ in answers)
    return [*(line for _, line in answers[-3:]), *(line for line in module if not (spoke and line.startswith(f"{who}说：")))]


def besides_the_clue(text: str, clue: str) -> str:
    """What somebody says in passing while a clue comes to light. The clue itself is always true, whatever has been said before."""
    return "".join(part for part in re.findall("[^。！？…”]*“[^”]*”", text) if not runs(part.partition("“")[2], size=3) & runs(clue, size=3))


# --- holding it against the record -----------------------------------------------------------------------------------

NOTHING = "没有"
STEADY = "{}的结果跟前面讲过的对不上。前面讲的是：{} 那句算数：照着它重讲，别再提相反的说法。"
OUT_OF_TURN = "{0}问的是{1}，上一遍却是别人抢着答。这次只让{1}开口，旁边的人不出声。"


class Steady(BaseModel):
    clash: str = NOTHING


class SideBySide(BaseModel):
    about: str = NOTHING
    before_says: str = ""
    now_says: str = ""
    verdict: str = ""


def told_this_round(told: Sequence[tuple[str, str]], name: str, cast: Sequence[Somebody], players: Sequence[str], text: str) -> list[str]:
    """What the others hear in this same round, before it is this one's turn. “He came on Wednesday” and “in the autumn” do not go together."""
    before = [line for who, line in told[:next((at for at, (who, _) in enumerate(told) if who == name), 0)]]
    return [line for _, line in statements(before, cast, players) if _about(line) & _about(text)][-2:]


def worth_checking(text: str) -> bool:
    """Something somebody says, or a figure, a day, an absence. “He pushes the door open” is no claim."""
    return bool(re.search("[“「][^”」]{5,}", text) or _SAYS_SOMETHING.search(text))


def could_clash(new: str, stands: Iterable[str]) -> list[str]:
    """Without the lines that are in it word for word: a checker that is asked about those finds fault with them."""
    said = runs(new, size=2)
    return [line for line in dict.fromkeys(stands) if len((words := runs(re.sub("^[^「]{1,12}说：", "", line), size=2)) & said) < .7 * max(1, len(words))]


def insists(line: str, who: str, asked: str, heard: Iterable[str] = ()) -> str:
    """Twice the model had him say something else. Then he says what he has said before, or what the module gives him to say, if it is about this.

    ``heard``: everything told so far. “As I said” is for somebody who has said it."""
    found = re.match("([^「]{1,14})说：「(?:还是那句话：)*(.+)」$", line)
    if not found or not who or who != found[1] or not has_to_do(asked, found[2], but=(who,)):
        return ""
    return f"{who}说：“{'还是那句话：' if any(found[2][:12] in text.replace('「', '“') for text in heard) else ''}{found[2]}”"


def as_he_told_it(before: Sequence[tuple[str, str]], who: str, heard: Iterable[str]) -> str:
    """Asked the same thing once more, and the model has nothing for it: then he says what he said the first time. Not “I cannot tell”."""
    line = next((line for name, line in reversed(before) if name == who and not dodges(line)), "")
    return insists(line, who, line, heard) if line and who else ""


_YEARS_AGO = re.compile("([一两二三四五六七八九十百\\d]+) ?年(?:以|之)?前|([去前])年")
_SO_MANY = re.compile("([零一两二三四五六七八九十百千\\d]+) ?(个?[年天月](?!前|以前|之前)|个?晚上?|夜|点|[个位人口]|岁|次|枚|块|里|条|只|间|层|件)")
_WEEKDAY = re.compile("(?:礼拜|星期|周)([一二三四五六日天])")


def _counted(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {"礼拜": set(_WEEKDAY.findall(text)), "年前": {(many or {"去": "一", "前": "二"}[last]).replace("两", "二") for many, last in _YEARS_AGO.findall(text)}}
    for many, unit in _SO_MANY.findall(text):
        found.setdefault({"晚": "夜", "晚上": "夜", "位": "人", "口": "人"}.get(unit.removeprefix("个") or unit, unit.removeprefix("个") or unit), set()).add(many.replace("两", "二"))
    return found


def another_figure(new: str, does: str, stands: Iterable[str]) -> str:
    """The first line that gives another number for what may well be the same thing. A small model that is shown nine lines at once reads over it."""
    mine, asked = _counted(new), does.partition("：")[2] or does
    said = runs(_SO_MANY.sub("，", f"{asked}，{new}"), size=2)
    for line in stands:
        theirs = _counted(line)
        if any(theirs.get(unit) and many and not theirs[unit] & many for unit, many in mine.items()) and said & runs(_SO_MANY.sub("，", re.sub("^[^「]{1,12}说：", "", line)), size=2):
            return line
    return ""


_BOTH, _ONE = "都能是真的", "只能有一个是真的"
_FIGURES = re.compile("[零一两二三四五六七八九十百千\\d]|[没不未无]")
_SILENT = re.compile("没有?[提说]|未[提说]|不(?:知道|清楚|确定|记得)|记不清")


def clash(ask: Callable[[str, dict[str, Any], dict[str, Any], type[BaseModel]], Any], new: str, does: str, stands: Sequence[str], here: Sequence[str] = ()) -> str:
    """The line of what has been told that cannot be true if this is, or nothing. ``here``: who stands in the room, whatever somebody says about it.

    A small model that is asked “which of these does it contradict?” finds one far too often, even where two people agree.
    Shown that one line and the new one side by side, it takes most of it back."""
    if not re.search("[“「]", new):
        stands = [line for line in stands if "说：「" not in line]  # “Nobody uses that door”, he says, and there are the footprints. That is what looking is for.
    if not worth_checking(new) or not (stands := could_clash(new, stands)):
        return ""
    lines = {str(at): line for at, line in enumerate([*([f"现在就在这里的人：{'、'.join(here)}。"] if here else []), *stands], 1)}
    new = new.replace("“", "「").replace("”", "」")
    found = ask("steady", {"stands": lines, "does": does, "new": new}, _asked_for(clash=[NOTHING, *lines]), Steady)
    before = lines.get(found.clash, "") if found else ""
    if not (before := before or another_figure(new, does, stands)):
        return ""
    pair = ask("steady_pair", {"before": before, "does": does, "now": new}, _asked_for(about=[], before_says=[], now_says=[], verdict=[_BOTH, _ONE]), SideBySide)
    if not pair or pair.verdict != _ONE or pair.about == NOTHING or _SILENT.search(pair.before_says) or _SILENT.search(pair.now_says):
        return ""
    return "" if _alike(pair.before_says, pair.now_says) else before


def _alike(one: str, other: str) -> bool:
    """“She throws the cloth over her shoulder”, twice: that cannot be at odds with itself."""
    first, second = runs(one, size=2), runs(other, size=2)
    return sorted(_FIGURES.findall(one)) == sorted(_FIGURES.findall(other)) and len(first & second) >= .7 * max(1, min(len(first), len(second)))


def _asked_for(**fields: Sequence[str]) -> dict[str, Any]:
    return {"type": "object", "properties": {name: {"type": "string", **({"enum": list(choices)} if choices else {})} for name, choices in fields.items()},
            "required": list(fields), "additionalProperties": False}
