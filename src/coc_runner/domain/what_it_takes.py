"""What somebody has to lay his hands on before a big thing has happened. Nobody has been cut loose while not one blade has moved."""
from __future__ import annotations

import re
from typing import NamedTuple

# Only deeds of the hand. For talking somebody round, handing over or bringing home there are too many words.
_BY_HAND = tuple(map(re.compile, (
    "[割切锯剪撬劈砍]开|砸|撞",
    "割(?!开)|切(?!开)|砍|剜|锯|剪|劈|剖|削|剁|剔|撬开?|扯断|砸断|[刀斧]",
    "[拉扳拔扯推按][下掉断开起]|电?闸|开关|断电|停电|关掉|切断|剪断|砸",
    "烧|毁|撕|砸|炸|点火|点着|点燃|[扔丢投塞][进到]|碎|熔|劈|砍|踩|浇",
    "锁|闩|封|堵|钉",
    "装|扛|搬|抬|运|开走|放行|上车|发动",
    "埋|葬|挖|填|土",
)))


# “I look up the night of the power cut”, “whoever touches the switch”, “I swing the lever of the switch at his legs”: none of that is a hand on the switch.
_NOT_DONE = re.compile("停电(?:那|的|记录|时|之?前|之?后|夜|过)|闸(?:刀)?杆|谁(?!也|都)|别(?!人)|不[许准能要]")
_ONLY_LOOKED_AT = re.compile("[看照查翻找问盯][^，]{0,8}(?:闸|开关|停电)")


def brings_about(text: str, title: str) -> bool:
    """Whether this deed could be how it came to the thing in the ``title``. Where that is not a thing done by hand, anything could."""
    kinds = [kind for kind in _BY_HAND if kind.search(title)]
    return not kinds or any(kind.search(clause) and _the_same_thing(clause, title) and not _NOT_DONE.search(clause)
                            and not (_ONLY_LOOKED_AT.search(clause) and not re.search("[拉扳拔扯推按砸关剪切断]", clause)) for clause in re.split("[，。；！？：“”\n]", text) for kind in kinds)


MAX_FIRST_STEPS = 800


class Step(NamedTuple):
    what: str
    words: list[str]
    then: str = ""  # Read out as soon as it is done, so that the players see that something has moved.


def first_steps(text: str) -> list[Step]:
    """“让他想起等的是谁：小满、红头绳。他朝家里喊了一声。”, a line each: what has to happen first, the words of which one shows that
    somebody has done it, and behind the full stop what comes of it."""
    found = []
    for line in filter(None, map(str.strip, text.splitlines())):
        what, _, rest = re.sub("^[-·•]\\s*", "", line).replace(":", "：", 1).partition("：")
        words, _, then = rest.partition("。")
        found.append(Step(what.strip().rstrip("。，"), [word for part in re.split("[、，,；;/ ]", words) if (word := part.strip("“” "))], then.strip()))
    return found


def check_first_steps(text: str) -> None:
    steps = first_steps(text)
    if len(steps) > 4:
        raise ValueError("“先要做到的事”最多写四行。")
    for what, words, _ in steps:
        if not 2 <= len(what) <= 40 or not words or any(len(word) < 2 for word in words):
            raise ValueError("“先要做到的事”一行一件，写成“让他想起等的是谁：小满、红头绳”。冒号前面说要做到什么，后面列几个词，每个至少两个字。")


def _the_same_thing(clause: str, title: str) -> bool:
    """“I pull open the door of the cold store” has not pulled the switch of the cold store."""
    switch = "闸|开关|电|铁丝|牌子"
    return not re.search("[闸电]|开关", title) or bool(re.search(switch, clause))


__all__ = ["MAX_FIRST_STEPS", "Step", "brings_about", "check_first_steps", "first_steps"]
