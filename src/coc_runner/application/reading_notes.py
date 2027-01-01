"""What reading a scenario for either game has in common: small questions in a fixed form, and names that mean the same."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import re
from typing import Any

from pydantic import BaseModel, Field

from coc_runner.application.npc_voice import runs
from coc_runner.application.local_llm_service import LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable
from coc_runner.application.reading_room import Stopped


class Notes(BaseModel):
    """Whatever the model leaves out is simply not known."""


class Views(Notes):
    views: dict[str, str] = Field(default_factory=dict)


# --- forms ---------------------------------------------------------------------------------------------------------

def words(longest: int) -> dict[str, Any]:
    return {"type": "string", "maxLength": longest}


def form(**fields: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def list_of(item: dict[str, Any], most: int, least: int = 0) -> dict[str, Any]:
    return {"type": "array", "items": item, "maxItems": most, **({"minItems": least} if least else {})}


def pick(choices: Iterable[str]) -> dict[str, Any]:
    return {"type": "string", "enum": list(dict.fromkeys(choices))}


# --- names ---------------------------------------------------------------------------------------------------------

def bare(name: str) -> str:
    return re.sub(r"[\s·•・．.,，、:：'\"“”「」『』《》()（）\[\]【】\-—]", "", re.sub(r"[(（\[【].*?[)）\]】]", "", name)).lower()


def same_name(one: str, other: str) -> bool:
    one, other = bare(one), bare(other)
    if not one or not other:
        return False
    short, long = sorted((one, other), key=len)
    return short == long or len(short) >= 2 and len(short) * 3 >= len(long) and (long.startswith(short) or long.endswith(short))


def find_name(name: str, among: Iterable[str]) -> str:
    among = list(among)
    return next((one for one in among if bare(one) == bare(name)), "") or next((one for one in among if same_name(one, name)), "")


def cut_to(text: str, longest: int) -> str:
    """Whole sentences as far as they fit."""
    text = " ".join(text.split())
    if len(text) <= longest:
        return text
    kept = text[:longest]
    end = max(kept.rfind(mark) for mark in "。！？；”」")
    return kept[:end + 1] if end > longest // 3 else kept


def joined(pieces: Iterable[str], longest: int) -> str:
    """One after the other without saying anything twice."""
    made = ""
    for piece in pieces:
        piece = " ".join(piece.split())
        if piece and piece not in made and len(made) + len(piece) < longest:
            made += ("" if not made or made[-1] in "。！？；”」" else "。") + piece
    return made


@dataclass(slots=True)
class NotedPlace:
    name: str
    seen: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    mentions: int = 0


def first_look(seen: Sequence[str]) -> str:
    """The book describes a place when it first speaks of it. Later on it is about some corner of it."""
    return next((text for text in seen if len(text) >= 25), max(seen, key=len, default=""))


_LATER_ON = re.compile("并非|核心任务|真相|[你]们可(?!以)|调查员可(?!以)|\\d+ ?月 ?\\d+ ?日[^，。]{0,4}\\d+[:：]\\d+|如果|若(?!干)|否则|最终|随后[会将]|[会将]在?随后|密室|隐[蔽藏]|[暗密]门|暗道|暗格|解密|破译|阅读[^，。]{0,20}后")


_ALREADY_THERE = re.compile("^(?:此刻|现在|眼下|这时)?[，,]?你们(?:此刻|现在|正|已经?)*(?:站在|坐在|身处|来到了?|走进|抵达)")


def opening(text: str) -> str:
    """What is read out at the start, without what happens if they say no, and without the cellar they have yet to find.

    Where they are standing is told by the first place, and the two do not always agree."""
    parts = [part for part in re.findall("[^。！？]+[。！？”」]*", text) if not _LATER_ON.search(part)]
    return "".join([part for part in parts if not _ALREADY_THERE.search(part.strip())] or parts).strip()


def worth_noting(text: str) -> list[str]:
    text = re.sub("(?:^|(?<=[。；]))(?:未知|不详|未明确|无明确[^，。；]{0,4})[，,]可能[^。；]*[。；]?", "", text)  # What the book does not say is not guessed at.
    return [] if re.fullmatch(r"\W*(?:(?:暂?无(?:具体|明确|特别|相关)?(?:的)?(?:信息|欲望|说明|描述|要求)|无|没有|不详|未知|未明确|未提及|不明|暂无|已死亡|(?:文本|文中|原文|剧本)?(?:中)?(?:未|没有)(?:明确)?(?:说明|提及|提到))\W*)*", text) else [text]


def made_up(text: str, piece: str) -> bool:
    """A long number that is not in the book was not read there."""
    there = re.sub(r"[,，\s]", "", piece)
    return any(number not in there for number in re.findall(r"\d{3,}", re.sub(r"[,，\s]", "", text)))


def alike(one: str, other: str) -> bool:
    def pairs(text: str) -> set[str]:
        text = bare(text)
        return {text[i:i + 2] for i in range(len(text) - 1)}

    first, second = pairs(one), pairs(other)
    return bool(first and second) and len(first & second) / min(len(first), len(second)) > .7


@dataclass(slots=True)
class Reader:
    """Asks the model one thing at a time, and stops when it is told to."""

    llm: LocalLLMService
    tell: Callable[[int, int, str], None] = lambda done, of, doing: None
    go_on: Callable[[], bool] = lambda: True
    calls: int = 0

    def ask[Answer: BaseModel](self, step: str, context: dict[str, Any], fields: dict[str, Any], answer: type[Answer], room: int = 1800) -> Answer | None:
        for heat in (0.1, 0.4):
            if not self.go_on():
                raise Stopped
            self.calls += 1
            result = self.llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key=step, task_key=step, task_label="整理剧本", context=context,  # type: ignore[arg-type]
                answer_schema=fields, temperature=heat, max_output_tokens=room), answer)
            if isinstance(result.assistant, answer):
                return result.assistant
            if not result.unusable:
                raise LocalTurnDraftUnavailable(result.error_message or "本地 AI 现在用不了。")
        return None


_UNSEEN = re.compile("(?:没|未)(?:有|能)?(?:够|能)?(?:发现|察觉|(?:注意|找|看|意识|认|听|分辨)(?:到|出|清|见))|(?:找|看|认|分|辨)不(?:到|着|出|清)|错过|忽略了|空空如也|空无一物|一无所获|(?:什么|啥)(?:都|也)没|没有任何|搜寻无果")


def missed(text: str) -> str:
    """What failing looks like to whoever failed. “You do not notice the hidden door” tells them there is one."""
    kept: list[str] = []
    for sentence in re.findall("[^。！？]+[。！？]?", text):
        parts, left, gone = re.findall("[^，；]+[，；]?", sentence), [], False
        for part in parts:
            if _UNSEEN.search(part):
                gone = True
            elif not (gone and re.match("或者|只当|只能把|以为|误以为|还以为", part)):
                left.append(re.sub("^(?:但是?|不过|却|然而|直到)", "", part) if gone else part)
                gone = False
        if left:
            kept.append(re.sub("[，；。！？]$", "", "".join(left)) + "。")
    return "".join(kept)


# --- what people say when asked ------------------------------------------------------------------------------------

_TALKS_AT_ONCE = 4
_DEAD = re.compile("已经?死|死亡|死者|尸[体首]|遗体|已故|被[^，。]{1,8}(?:吞|杀|害死)")
_SAYS_NOTHING = re.compile("[A-Z] ?\\d|不知道|不清楚|不晓得|别问|无可奉告|不能说|不好说|说不得|保密|秘密|小心|当心|一切都?好|(?:很|挺|都|最|非常)安全|很安静|希望(?:大家|你们|能)|欢迎|[？?]|调查员|玩家|主持人|守秘人|剧本|^(?:你|您)?(?:千万|可)?别")
_OUT_OF_THIS_WORLD = re.compile("尸[体首]|怪物|祭品|献祭|容器|仪式|附了?[体身]|圈套|凶手|永生|变成了?(?!私立|学校|这样)|没有?脸|诅咒|召唤|那东西|不像活人|魔[法女]|邪[神教]")
_WITNESS = re.compile("看见|看到|撞见|见过|听见|刚才|昨晚|昨天|今早|前天|藏|放[在进]|在[^，。]{1,12}(?:里|上|下面|后座|路口)")
_HEARSAY = re.compile("听[说人]|都(?:在)?[说传]|在传|传[说言闻]|据说|老人(?:们)?说|有人说")


class Talk(Notes):
    says: list[str] = Field(default_factory=list)


class EverybodyTalks(Notes):
    people: dict[str, Talk] = Field(default_factory=dict)


def _without_hello(line: str, name: str, others: Iterable[str]) -> str:
    """“I am the cook, and I saw a light.” Whoever asks knows the cook. Whoever says another one's name has just given themself away."""
    hello = re.match("(?:我(?:是|叫)|大家都?叫我)([^，。]{1,20})[，。]", line)
    if hello is None:
        return line
    if not alike(hello[1], name) and any(len(one) > 1 and one in hello[1] for other in others for one in re.split("[·・•]", other)):
        return ""
    left = line[hello.end():]
    return left if not left or re.match("我|他|她|这|那|你|咱|大家|以前我|最近", left) else f"我{left}"


def _gives_away(line: str, name: str, people: Iterable[str]) -> bool:
    """A monster told as a plain fact, somebody who calls himself by his own name, or words that are for somebody else in the book."""
    own = [part for part in (name, *re.split("[·・•]", name), name[-2:] if len(name) == 3 else "", name[1:] if len(name) > 3 and "·" not in name else "") if len(part) > 1]
    called = [part for one in people for part in (*re.split("[·・•]", one), one[-2:]) if len(part) > 1]
    spoken_to = re.match("([^，]{1,6})，", line)
    return (bool(_OUT_OF_THIS_WORLD.search(line)) and not _HEARSAY.search(line) or any(part in line for part in own)
            or spoken_to is not None and (spoken_to[1] in called or re.search("先生$|小姐$|博士$|警探$|老板$", spoken_to[1]) is not None))


def _about(name: str, book: str, longest: int = 900) -> str:
    """The lines of the book that speak of somebody."""
    called = {name, re.split("[·・•]", name)[0]}
    return joined((cut_to(line, 300) for line in book.splitlines() if any(one in line for one in called)), longest)


def what_they_say(reader: Reader, people: Mapping[str, dict[str, str]], *, truth: str, book: str, secrets: Iterable[str], finds: Iterable[str]) -> dict[str, list[str]]:
    """By name: a few things each of them says to anybody who asks. Without these they have nothing but what they hide, and dodge every question.

    ``secrets`` are never in them, and neither are ``finds``: those are for whoever asks the right thing."""
    kept, found, said, heard, written = runs(*secrets, size=5), [runs(one, size=2) for one in finds], {}, list[set[str]](), runs(book, size=3)

    def made_up_sight(line: str) -> bool:
        """“The plans lie in the carriage”, and the book knows of no carriage: the players would look for it all evening."""
        return bool(_WITNESS.search(line)) and len((mine := runs(line, size=3)) & written) < .2 * len(mine)
    names = [name for name, one in people.items() if not _DEAD.search(one.get("who", ""))]
    for start in range(0, len(names), _TALKS_AT_ONCE):
        batch = {str(number): name for number, name in enumerate(names[start:start + _TALKS_AT_ONCE], 1)}
        answer = reader.ask("people_talk", {
            "truth": cut_to(truth, 300), "people": {key: {"name": name, **people[name], "from_the_book": _about(name, book)} for key, name in batch.items()},
        }, form(people=form(**{key: form(says=list_of(words(80), 4)) for key in batch})), EverybodyTalks)
        for key, name in batch.items():
            lines = [_without_hello(line.strip(" “”「」\""), name, [one for one in names if one != name]) for line in (answer.people.get(key) or Talk()).says] if answer else []
            said[name] = []
            for line in lines:
                mine = runs(line, size=2)
                if 8 <= len(line) <= 60 and not _SAYS_NOTHING.search(line) and not _gives_away(line, name, names) and not made_up_sight(line) and not runs(line, size=5) & kept and not any(len(one & mine) >= .5 * len(mine) for one in (*found, *heard)):
                    said[name].append(line)
                    heard.append(mine)  # Two people with the same words in their mouths are one too many.
            said[name] = said[name][:4]
    return {name: said.get(name, []) for name in people}
