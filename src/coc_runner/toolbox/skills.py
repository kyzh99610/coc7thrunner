"""The page of rules for each chair, as skill files other programs can read too (agentskills.io: a folder with a SKILL.md)."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from coc_runner.toolbox.tool import Chair, Rules

FOLDER = Path(__file__).resolve().parent / "skills"
NAMES: dict[tuple[Rules, Chair], str] = {
    ("coc7", "keeper"): "coc7-keeper", ("coc7", "player"): "coc7-investigator",
    ("dnd5", "keeper"): "dnd5-dungeon-master", ("dnd5", "player"): "dnd5-player",
}


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    what: str
    body: str


@lru_cache(maxsize=None)
def skill(name: str) -> Skill:
    if name not in NAMES.values():
        raise LookupError(f"没有“{name[:40]}”这页规则。有：{'、'.join(NAMES.values())}。")
    _, head, body = (FOLDER / name / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
    told = dict(line.split(": ", 1) for line in head.strip().splitlines())
    return Skill(told["name"], told["description"], body.strip())


def skill_for(rules: Rules, chair: Chair) -> Skill:
    return skill(NAMES[rules, chair])
