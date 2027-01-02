"""Who has the ledger now. One page cannot be in two coats, and what has been burnt is not torn up again a round later.

Read off what the players have written, for no model keeps count of it."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

_SPOKEN = re.compile("“[^”]*”?|「[^」]*」?")
_TAKES = "[割切剪摘拆拧]下来?|抓起|抄起|拿起|拿走|拿过|抢过来?|抢走|抢下|夺过来?|夺走|夺下|抽走|抽出|扯下|扯过|扯走|撕下|撕掉|撕碎|撕毁|撕了|烧掉|烧了|偷走|偷出|顺走|捡起|收起|摸走|揣起|取下|取走|拽过|抢|夺|偷|撕|烧"
_ON_ME = re.compile("(?:塞|揣|藏|收|装|放|掖|别)(?:进|到|在|入)(?:我|自己)?(?:的|贴身)?的?[^，。]{0,4}(?:口袋|兜|怀|衣|内袋|袖|身上|包里?|背包|鞋|袜|腰)|揣起来|收起来|藏起来|(?:塞|揣)进怀")
_GONE = re.compile("(?:撕|剪|砍|劈|割|砸|摔|踩|踏|炸|折|掰|拧|捏)(?:碎|毁|掉|烂|断|裂|成)|(?:撕|剪|烧|砸|毁)了(?!下)|撕得粉碎|烧(?:掉|毁|成灰)|熔(?:掉|化|了|成)|点着|扔进(?:炉|火|灶|水|河|井|江|海)|丢进(?:炉|火|灶|水|河|井|江|海)|塞进(?:炉|火|灶)|(?:扔|丢|沉)(?:进|到|入|下)(?:了)?(?:河|江|海|湖|井|水|火|炉|灶)|嚼碎|吞下去|咽下去|毁掉|沉(?:进|到|入|下)")
_HOW = (("撕", "撕了"), ("剪", "剪碎了"), ("烧|点着|炉|火|灶", "烧了"), ("熔", "熔掉了"), ("砸|摔|踩|踏|炸", "砸烂了"), ("砍|劈|割|折|掰|拧", "弄断了"), ("水|河|井|江|海|湖|沉", "沉进水里了"), ("嚼|吞|咽", "吞下去了"), ("", "毁了"))
_NO_THING = re.compile("^(?:他|她|它|你|我|人|手|门|东西|口袋|衣领|领子|头发|胳膊|手腕|袖子|这|那|一)?$|手腕$|衣领$|头发$|胳膊$|喉咙$|袖口$|[左右]?肩膀?$|胸口$|脑袋$|脸$|腿$|脚$|指头$|手指$|耳朵$|皮$|电话$|火柴$|烟$")


_SINGLE = "信刀枪书账画笔表酒药钱票灯秤镜像骨印符琴鼓钟铃锣绳箱盒袋牌章册簿肉"
_BUILT_IN = re.compile("(?:电闸|闸|开关|阀门?|炉子|炉灶|灶台|墙|窗户?|柜子?|桌子?|椅子?|床|车|船|井|压缩机|锅炉|地磅)$")  # Nobody walks off with the switch on the wall.
_WITH = "(?:抄起|抓起|拿起|举起|抡起|挥起|拔出|攥着|拿着|挥着|抡着|举着)"


@dataclass(frozen=True, slots=True)
class Taken:
    thing: str
    gone: str = ""  # How it came to its end, or empty while somebody has it.
    out_of: str = ""  # Whose hands it was in.


def _bare(thing: str) -> str:
    """“桌上那张写着乘客姓名的登记联” is the 登记联."""
    thing = re.split("的|手里|手中|怀里|身上|桌上|地上|墙上|口袋里|上(?=[那这])", thing)[-1]
    if single := re.fullmatch(f"(?:了|过|下|来)*[那这一两几半]+[张页本份封捆叠串把块根枚只个件条卷沓副盒盏支]([{_SINGLE}])", thing):
        return single[1]  # “一块肉” is meat.
    thing = re.split("[那这](?:[一两几半])?[张页本份封捆叠串把块根枚只个件条卷沓副盒盏支](?=.{2})", thing)[-1]
    return re.sub("(?<=.)(?:全部?|都|也|一起|统统|通通)$", "", re.sub("^(?:了|过|下|来|整|半|最后|剩下)*(?:[那这一两几半]+)?(?:[张页本份封捆叠串把块根枚只个件条卷沓副盒盏支]+(?=.{2}))?", "", thing).strip())


def taken(text: str, people: Iterable[str] = ()) -> Taken | None:
    """What somebody makes off with or makes away with. To pick a thing up and look at it is neither."""
    told = _SPOKEN.sub("", text)
    if re.search("如果|要是|别|想不想|能不能|要不要|[?？]|假装|(?:想|打算|准备)(?:去|要|把|将)?(?:抢|夺|偷|拿|撕|烧|毁)", told):
        return None
    found = re.search(f"(?<!一)(?:把|将)(?!他|她|你|手)([^，。；]{{1,24}}?)(?={_ON_ME.pattern}|{_GONE.pattern}|(?:{_TAKES}))", told) or re.search(
        f"(?:{_TAKES})([^，。；：]{{2,24}}?)(?=[，。；：]|$|{_ON_ME.pattern}|{_GONE.pattern})", told)
    if not found:
        return None
    thing, near = _bare(found[1]), found[1]
    holder = next((name for name in people if name in near), "")
    if len(thing) < 2 and thing not in _SINGLE or not thing or len(thing) > 8 or _NO_THING.search(thing):
        return None
    rest = told[found.start():]
    if (how := _GONE.search(rest)) and not re.search("撕下", told[:found.end()]):
        return Taken(thing, next(word for sign, word in _HOW if re.search(sign, how[0])), holder)
    if _BUILT_IN.search(thing):
        return None
    return Taken(thing, "", holder) if _ON_ME.search(rest) or re.search("抢|夺|偷|顺走|拿走|抽走|摸走|取走|撕下|扯[下过走]|拽过", found[0]) else None


def undoes(said: str, title: str, note: str = "", people: Iterable[str] = ()) -> bool:
    """“I hold the register over the stove till it is ash” is the big thing the module calls “burning the register”.
    ``note``: where the module says what counts, and by what other names the thing goes."""
    if not _GONE.search(title):
        return False
    if _smashes(said, title):
        return True
    people = list(people)
    counts = title + "".join(part for part in re.split("[。！？\n]", note) if (_GONE.search(part) or "毁" in part) and not re.search("不算|不是", part))
    return any(found.gone and (found.thing in counts or len(found.thing) > 2 and found.thing[-2:] in counts or (also := other_names(found.thing)) and re.search(also, counts)) for part in re.split("[。！？\n]", _WONT_HAVE_IT.sub("", said)) if (found := taken(part, people)))


_BREAKS = "(?:砸|摔|劈|砍|捶|剁|撬|[敲踩撞踏压拧掰](?=[碎烂裂断坏扁]))"
_HARD = "(?:石|桩|地上|地面|墙|岸|堤|礁|柱|[台门]阶|门槛|铁|码头|脚下|桌[角沿]|灶台|船帮)"
_BROKEN = "(?:碎|烂|裂|断|坏|扁)(?:了|它|掉)*$"
_MEANT = re.compile("别|不|没|谁|如果|要是|假装|(?:想|打算|准备)|[吗？?]|差点")


def _to_be_smashed(title: str) -> str:
    """“砸碎铜钟”: 钟. What the thing is called at its shortest, if the title is about smashing one."""
    if not (found := re.search("(?:砸|敲|摔|劈|踩)(?:碎|烂|裂|毁|坏|扁)了?", title)):
        return ""
    before = re.split("把|将", title[:found.start()])
    thing = re.split("[，。、]", before[-1] if len(before) > 1 else title[found.end():])[0]
    return thing[-2:] if thing[-1:] in "子头儿" else thing[-1:]


def is_about(title: str, thing: str) -> bool:
    return bool(thing) and (thing in title or bool(head := _to_be_smashed(title)) and thing.endswith(head) or bool(also := other_names(thing)) and bool(re.search(also, title)))


def _smashes(said: str, title: str) -> bool:
    """“I snatch up the bell and bring it down on the stone post” is what the module calls “smashing the bell”. To beat a man with it, or to strike it, is not."""
    if not (head := re.escape(_to_be_smashed(title))):
        return False
    if re.search(f"{head}[槌锤棒]", _SPOKEN.sub("", said)) and not re.search("碎|裂|烂|扁|斧|石|桩", said):
        return False  # What a mallet does to its bell is ring it.
    its, held = f"{head}(?![槌锤声柄面子头儿的]|上|背[后]|边)|{head}[面背](?:面)?", False
    for clause in re.split("[，。；！\n]", _SPOKEN.sub("，", said)):
        if _MEANT.search(clause):
            held = False
            continue
        named = re.search(its, clause)
        if named and re.search(f"{_BREAKS}[^，]{{0,5}}?(?:{its})|(?:对着|照着?|朝着?|冲着?)[^，]{{0,4}}?(?:{its})[^，]{{0,3}}{_BREAKS}|(?:把|将)[^，]{{0,8}}?(?:{its})(?:给|全|都|一下子?)?{_BREAKS}(?:$|了|掉|{_BROKEN})", clause):
            return True
        if (named or held) and re.search(f"{_BREAKS}(?:[在向到进往]?[^，]{{0,6}}{_HARD}|{_BROKEN})|[往朝向照在][^，]{{0,6}}{_HARD}[^，]{{0,3}}{_BREAKS}", clause):
            return True
        held = bool(named and re.search("抄|抓|拿|举|抡|夺|抢|抱|拎|提|搬|把|接过", clause))
    return False


_WONT_HAVE_IT = re.compile("[^，。！？“”\n]*(?:不让|不许|不准|不能|不肯)[^，。！？“”\n]*")  # “I stand in front of the desk and will not let him tear it up.”
_ALSO_CALLED = tuple(map(re.compile, ("账[本册簿目]|台账|流水账", "合影|照片|相片", "名单|名册|花名册")))


def other_names(thing: str) -> str:
    """“The book” and “the ledger” on the same desk: whoever burns the one has burnt the other. Nothing if it has only the one name."""
    return next((kind.pattern for kind in _ALSO_CALLED if kind.search(thing)), "")


def the_same(one: str, other: str) -> bool:
    return one in other or other in one or bool(other_names(one)) and other_names(one) == other_names(other)


def burnt_with_it(ways: Iterable[str], kept: Iterable[Kept]) -> bool:
    """Every way to find this leads through a thing that is no more."""
    gone, ways = [re.escape(one.thing) + (f"|{also}" if (also := other_names(one.thing)) else "") for one in kept if one.gone and len(one.thing) > 1], [way for way in ways if way]
    return bool(gone and ways) and all(any(re.search(thing, way) for thing in gone) for way in ways)


@dataclass(frozen=True, slots=True)
class Kept:
    thing: str
    by: str
    gone: str = ""
    known_to: frozenset[str] | None = None  # None: it happened before everybody's eyes.

    def known(self, name: str) -> bool:
        return name == self.by or self.known_to is None or name in self.known_to

    def as_known_to(self, name: str) -> str:
        """Where it is, for this player. He can see that it is missing, not who has it."""
        if not self.known(name):
            return f"{self.thing}不在原来的地方了，不知道谁动过"
        who = "你" if name == self.by else self.by
        return f"{self.thing}被{who}{self.gone}" if self.gone else f"{self.thing}在{who}身上"


def hands_over(text: str, others: Iterable[str]) -> tuple[str, str]:
    """(to whom, what): “I push the bell back under the old man's arm” leaves nothing in one's own hands."""
    told, whom = _SPOKEN.sub("", text), "|".join(map(re.escape, sorted(others, key=len, reverse=True)))
    if not whom:
        return "", ""
    gives = f"(?:塞|放|递|交|还|按|推|夹|挂|扔|丢|抛)[^，。；]{{0,3}}?({whom})"
    if found := re.search(f"(?<!一)(?:把|将)([^，。；]{{1,12}}?){gives}", told):
        return ("", "") if _NO_THING.search(thing := _bare(found[1])) else (found[2], thing)
    if (found := re.search(f"，[^，。；]{{0,3}}{gives}", told)) and (had := re.search(f"(?:{_TAKES}|接过|接下)([^，。；：]{{1,12}}?)，", told[:found.start() + 1])):
        return found[1], _bare(had[1])
    return "", ""


def ledger(deeds: Iterable[tuple[str, str, Iterable[str] | None]], players: Iterable[str], others: Iterable[str] = ()) -> list[Kept]:
    """``deeds``: who did what, in order, and who knows of it (``None``: everybody). Only what worked belongs in here.
    ``others``: the people in the story, by all their names."""
    players, kept, others = list(players), dict[str, Kept](), list(others)
    for who, text, knows in deeds:
        to, given = hands_over(text, [*(name for name in players if name != who), *others])
        if to and given:
            had = next((old for old in kept if the_same(old, given)), "")
            if to in players and (had and kept[had].by == who or taken(text, players)):
                kept[had or given] = Kept(had or given, to, "", None if knows is None else frozenset({*knows, to}))
            elif had and to not in players and not kept[had].gone:
                del kept[had]
            continue
        whom, thing = wrests(text, [name for name in players if name != who])
        found = taken(text, players) or (Taken(thing) if thing else None)
        if not found:
            continue
        # A page out of the same pile is the same pile: one name for it.
        name = next((old for old in kept if old == found.thing or min(len(old), len(found.thing)) > 1 and the_same(old, found.thing)), found.thing)
        if whom and name in kept and not kept[name].gone and kept[name].by != whom:
            continue  # Somebody else had been quicker.
        kept[name] = Kept(name, who, found.gone, None if knows is None else frozenset(knows))
    return list(kept.values())


def out_of_reach_now(text: str, me: str, kept: Iterable[Kept], others: Iterable[str], own: Iterable[str] = ()) -> Kept | None:
    """He wants to take, tear, hide or swing what he cannot, because somebody has it or nobody ever will again. ``own``: what he has brought along."""
    others, kept, brought = list(others), list(kept), "".join(own)
    told = _SPOKEN.sub("", text)
    if swung := next((one for one in kept if (one.by != me or one.gone) and one.thing[-1] not in brought
                       and not any(mine.by == me and not mine.gone and the_same(mine.thing, one.thing) for mine in kept) and re.search(f"{_WITH}[^，。；]{{0,8}}{re.escape(one.thing)}", told)), None):
        return swung
    if read := next((one for one in kept if one.gone and len(one.thing) > 1 and re.search(
            f"(?:翻|看|查|读|念|找|拿|抓|抄|捡|打开|撕|烧)(?![^，。；]{{0,8}}(?:灰|碎|残|剩|另|别的|副本))[^，。；]{{0,8}}(?:{re.escape(one.thing)}|{other_names(one.thing) or re.escape(one.thing)})(?![^，。；]{{0,3}}(?:灰|碎|残))", told)), None):
        return read  # Nobody leafs through a book that is ashes.
    found, (whom, _) = taken(text, others), wrests(text, others)
    if not found:
        return None
    there = next((one for one in kept if the_same(one.thing, found.thing)), None)
    if not there or there.by == whom and not there.gone or there.by == me and not there.gone and (found.gone or not _ON_ME.search(text) and found.out_of == ""):
        return None
    return there


_TAKES_UP = re.compile("(?:抢[过走]?|夺[过走]?|抄起|抓起|拿起|举起|抡起|拎起|操起|拿走|拽过|揣[着起]?|手里的?|手中的?)(?:了|着)?[^，。；手]{0,6}?(电闸|闸刀|闸|开关|阀门|炉子|炉灶|灶台|压缩机|锅炉|地磅)(?![的上里旁边箱盒房钩把])")


def part_of_the_house(text: str) -> str:
    """“I snatch the switch from him and swing it at the hook”: the switch is on the wall and stays there."""
    found = _TAKES_UP.search(_SPOKEN.sub("", text))
    return found[1] if found else ""


_GRABS = re.compile("抢|夺|拽(?:过|走|下|出)|扯(?:过|走|下|出)")


def only_grabs(text: str, before: Iterable[str]) -> bool:
    """A third round of snatching: whoever has snatched twice running has to think of something else."""
    lately = list(before)[-2:]
    return len(lately) == 2 and all(_GRABS.search(_SPOKEN.sub("", one)) for one in [*lately, text])


def wrests(text: str, others: Iterable[str]) -> tuple[str, str]:
    """(whom, what) if this is a grab at something a mate is holding."""
    others = list(others)
    told = _SPOKEN.sub("", text)
    for name in others:
        if re.search(f"(?:抢|夺|拽|扯|掰|抠|抽走|搜)[^，。；]{{0,4}}{re.escape(name)}(?:的)?(?:手里|手中|手上|怀里|身上|口袋|兜|内袋|衣|包|攥|拿|藏|抢|偷|那[张本封份])|(?:从|把){re.escape(name)}(?:的)?(?:手里|手中|手上|怀里|身上|口袋|兜|内袋|包)[^，。；]{{0,14}}(?:抢|夺|拽|扯|掰|掏|搜|抽)", told):
            found = taken(text, others)
            out = re.search("(?<!一)(?:把|将)([^，。；]{2,16}?)(?:抢|夺|拽|扯|掰|掏|搜|抽|拿|摸|翻)|(?:抢|夺|拽|扯|掰|掏|搜|抽|拿|摸|翻)(?:过来|出来?|过|下|走|回)?([^，。；过来出下走回][^，。；]{1,15})", told[told.index(name) + len(name):])
            return name, found.thing if found else _bare(out[1] or out[2]) if out else ""
    return "", ""
