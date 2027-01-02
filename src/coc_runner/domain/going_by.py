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


_HE = re.compile("“[^”]*”?|「[^」]*」?|[他她](?!们)")


def with_names(text: str, everybody: Iterable[str]) -> str:
    """“I go for 江宁 and snatch the knife out of his hand”: whose hand, for whoever reads only half of the sentence.

    He is the one named last, except that in “while 江宁 has the porter by the collar, I stab him” it is the one who is busy."""
    people = list(everybody)
    called = {word: name for name in people for word in goes_by(name, people)}
    if not called or not re.search("[他她]", text):
        return text
    somebody = "|".join(map(re.escape, sorted(called, key=len, reverse=True)))

    def whose(found: re.Match[str]) -> str:
        before = re.sub("“[^”]*”?|「[^」]*」?", "", text[:found.start()])
        busy = re.search(f"(?:^|[，。；！])[我就便又]*(?:趁|等|见|看见|看到)(?:着|到)?({somebody})[^，。；！]*[，][^，。；！]*$", before)
        last = re.findall(somebody, before)
        return found[0] if found[0][0] in "“「" or not last else called[busy[1] if busy else last[-1]]
    return _HE.sub(whose, text)


def goes_by(name: str, everybody: Iterable[str] = ()) -> tuple[str, ...]:
    """Every name that means this person and nobody else: with two 韦布 in the story, 韦布 alone is neither of them."""
    others = {word for other in everybody if other != name for word in (other, first_name(other), *other_names(other))}
    return tuple(dict.fromkeys(word for word in (name, first_name(name), *other_names(name)) if word == name or word not in others))
