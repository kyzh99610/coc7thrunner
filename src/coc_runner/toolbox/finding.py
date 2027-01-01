"""Looking a question up without any model: the lines of the rules page, and the facts, that share its words."""
from __future__ import annotations

import re

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.spells import SPELLS, SPELLS_ALSO_CALLED
from coc_runner.toolbox.box import TOOLBOX
from coc_runner.toolbox.dnd5 import TROUBLES
from coc_runner.toolbox.skills import skill_for
from coc_runner.toolbox.tool import Chair, Rules


def terms(value: str) -> set[str]:
    """Words, and every two characters of Chinese that stand together."""
    found: set[str] = set()
    for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", value.lower()):
        found.update({word} if word.isascii() or len(word) == 1 else {word[i:i + 2] for i in range(len(word) - 1)})
    return found


def find(question: str, *, rules: Rules, chair: Chair = "keeper", limit: int = 5) -> list[tuple[str, str]]:
    """(where it stands, what it says), the closest first."""
    return [*(facts(question, chair) if rules == "dnd5" else []), *_lines(question, rules, chair)][:limit]


def facts(question: str, chair: Chair) -> list[tuple[str, str]]:
    shelves = (("法术", "dnd_spell", SPELLS), ("状态", "dnd_state", TROUBLES), *([("怪物", "dnd_monster", BESTIARY)] if chair == "keeper" else []))
    hits = [(label, tool, name) for label, tool, shelf in shelves for name in shelf
            if name in question or len(name) > 2 and name.removesuffix("术") in question]
    hits += [("法术", "dnd_spell", name) for other, name in SPELLS_ALSO_CALLED.items() if other in question and ("法术", "dnd_spell", name) not in hits]
    # “闪电束” also holds “闪电”: only the longest name that stands there is meant.
    whole = [hit for hit in hits if not any(hit[2] != other[2] and hit[2] in other[2] and other[2] in question for other in hits)]
    return [(label, TOOLBOX.use(tool, {"name": name}, chair=chair)[0]) for label, tool, name in whole[:3]]


def _lines(question: str, rules: Rules, chair: Chair) -> list[tuple[str, str]]:
    wanted, place, scored = terms(question), "", []
    for line in skill_for(rules, chair).body.splitlines():
        if line.startswith("#"):
            place = line.strip("# ")
        elif line.startswith("- ") and (score := 2 * len(wanted & terms(line)) + len(wanted & terms(place))) > 1:
            scored.append((score, place, line[2:]))
    scored.sort(key=lambda one: -one[0])
    return [(where, said) for score, where, said in scored if score * 2 >= scored[0][0]]
