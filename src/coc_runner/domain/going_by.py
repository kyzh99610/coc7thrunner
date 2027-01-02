"""What people go by: 埃德温·韦布 is 埃德温 to his friends and 韦布 to the harbour master."""
from __future__ import annotations

from collections.abc import Iterable
import re

_TITLE = re.compile("(?:先生|太太|夫人|女士|小姐|医生|博士|教授|警官|警探|神父|牧师|船长|老板|老师)$")
_DOT = re.compile("[·・•]")


def first_name(name: str) -> str:
    """“维尔德先生” is also just “维尔德”, “卢修斯·莫里哀” just “卢修斯”."""
    short = _DOT.split(_TITLE.sub("", name))[0]
    return short if len(short) >= 2 else name


def other_names(name: str) -> list[str]:
    """文森特·莫雷诺 is Moreno to some, and 柚木千鹤 is 千鹤 to her friends."""
    last = _TITLE.sub("", _DOT.split(name)[-1])
    return [word for word in (last, last[-2:] if re.fullmatch("[一-鿿]{3,5}", last) and last == name else "") if len(word) >= 2]


def goes_by(name: str, everybody: Iterable[str] = ()) -> tuple[str, ...]:
    """Every name that means this person and nobody else: with two 韦布 in the story, 韦布 alone is neither of them."""
    others = {word for other in everybody if other != name for word in (other, first_name(other), *other_names(other))}
    return tuple(dict.fromkeys(word for word in (name, first_name(name), *other_names(name)) if word == name or word not in others))
