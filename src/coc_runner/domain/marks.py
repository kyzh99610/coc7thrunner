"""The mole that proves who somebody is. “我看你左肩那颗痣”, said to everybody in turn, and a small model gives every one of them a mole."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
import re

from coc_runner.domain.going_by import goes_by

_MARK = re.compile("胎记|刺青|纹身|刀疤|伤疤|烫疤|痣|疤|金牙|银牙|义眼|假肢|假手")


def not_on_him(text: str, people: Iterable[str], story: Iterable[str]) -> tuple[str, str] | None:
    """(who, what): a mark the story has given to somebody else. ``story``: everything the module says about anybody, one thing at a time.

    Where the module itself, in the Keeper's own notes too, speaks of such a mark on this one, nothing is said about it."""
    people, found = list(people), _MARK.search(text)
    if not found:
        return None
    called: Mapping[str, tuple[str, ...]] = {name: goes_by(name, people) for name in people}
    meant = [name for name in people if any(each in text for each in called[name])]
    has = {name for name in people for line in story if found[0] in line and any(each in line for each in called[name])}
    return (meant[0], found[0]) if len(meant) == 1 and has and meant[0] not in has else None


__all__ = ["not_on_him"]
