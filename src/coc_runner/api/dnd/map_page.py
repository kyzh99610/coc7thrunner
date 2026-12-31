"""The battle map: squares of five feet, and who stands on them. Every square one may use is a button, so it works without a script too."""

from __future__ import annotations

from collections.abc import Collection, Mapping
import re
from typing import NamedTuple

from coc_runner.api.dnd.parts import e


class Token(NamedTuple):
    who: str
    name: str
    side: str  # me | hero | friend | foe
    down: bool = False
    now: bool = False
    veiled: bool = False  # the players do not see it


def short(name: str) -> str:
    """``哥布林 2`` becomes ``哥2``."""
    number = re.search(r"(\d+)$", name)
    return name[:1] + (number[1] if number else "")


def render_map(
    *, wide: int, high: int, walls: Collection[str], rough: Collection[str], spots: Mapping[str, str], tokens: Collection[Token],
    open_squares: Mapping[str, str],
) -> str:
    """``open_squares``: what happens on which square, for the reader. The rest is only drawn."""
    standing = {spot: token for token in sorted(tokens, key=lambda one: not one.down) if (spot := spots.get(token.who))}  # the living are drawn over the fallen
    cells = []
    for down in range(high):
        for across in range(wide):
            spot = f"{across},{down}"
            token = standing.get(spot)
            ground = "wall" if spot in walls else "rough" if spot in rough else ""
            css = " ".join(one for one in ("square", ground) if one)
            piece = ""
            if token:
                look = " ".join(one for one in ("token", token.side, "down" if token.down else "", "now" if token.now else "", "veiled" if token.veiled else "") if one)
                piece = f'<span class="{look}" data-aim="{e(token.who)}" title="{e(token.name)}">{e(short(token.name))}</span>'
            what = open_squares.get(spot)
            where = f"第 {down + 1} 行第 {across + 1} 列"
            if what is not None:
                said = f"{where}{f'，{token.name}' if token else ''}{f'，{what}' if what else ''}"
                cells.append(f'<button type="submit" name="spot" value="{spot}" class="{css}{" reach" if what else ""}" aria-label="{e(said)}" title="{e(what or where)}">{piece}</button>')
            else:
                cells.append(f'<span class="{css}">{piece}</span>')
    return f'<div class="battle-map-frame"><div class="battle-map" style="--wide:{wide}">{"".join(cells)}</div></div>'


def key(tokens: Collection[Token]) -> str:
    """Who is behind the short names."""
    rows = "".join(f'<li><span class="token {one.side}{" down" if one.down else ""}">{e(short(one.name))}</span>{e(one.name)}</li>' for one in tokens)
    return f'<ul class="map-key">{rows}</ul>'
