"""What somebody has to lay his hands on before a big thing has happened. Nobody has been cut loose while not one blade has moved."""
from __future__ import annotations

import re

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


def _the_same_thing(clause: str, title: str) -> bool:
    """“I pull open the door of the cold store” has not pulled the switch of the cold store."""
    switch = "闸|开关|电|铁丝|牌子"
    return not re.search("[闸电]|开关", title) or bool(re.search(switch, clause))


__all__ = ["brings_about"]
