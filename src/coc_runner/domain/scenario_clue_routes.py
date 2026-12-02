"""Shared evidence-route semantics for authored and compiled scenes."""

from collections.abc import Sequence
from typing import TypeVar

ClueRef = TypeVar("ClueRef", int, str)


def complete_clue_routes(
    required: Sequence[ClueRef], alternatives: Sequence[Sequence[ClueRef]],
) -> tuple[tuple[ClueRef, ...], ...]:
    """Each route includes all of the common evidence."""
    if alternatives:
        return tuple((*required, *branch) for branch in alternatives)
    return (tuple(required),) if required else ()


def distinct_clue_routes(
    required: Sequence[ClueRef], alternatives: Sequence[Sequence[ClueRef]],
) -> bool:
    common = set(required)
    if len(common) != len(required):
        return False
    if not alternatives:
        return True
    branches = [frozenset(branch) for branch in alternatives]
    if len(branches) < 2 or any(
        len(refs) != len(branch) or not refs or common.intersection(refs)
        for refs, branch in zip(branches, alternatives, strict=True)
    ):
        return False
    return not any(a <= b for i, a in enumerate(branches) for j, b in enumerate(branches) if i != j)
