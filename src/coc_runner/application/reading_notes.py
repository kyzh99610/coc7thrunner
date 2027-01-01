"""What reading a scenario for either game has in common: small questions in a fixed form, and names that mean the same."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
import re
from typing import Any

from pydantic import BaseModel, Field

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
