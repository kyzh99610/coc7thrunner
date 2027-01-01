"""Drafts from the local model for a D&D table: a few ways forward, or one person's answer.

Only the DM sees them, only the DM sends them on, and nothing here changes the table or is saved.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from coc_runner.application.local_llm_service import (
    LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable, NpcReplyPayload, TableIdea, TableIdeasPayload, require_this_computer,
)
from coc_runner.application.npc_voice import as_narration, plain_text, runs
from coc_runner.dnd.models import Person, Table
from coc_runner.dnd.play import check_name
from coc_runner.dnd.rules import Refusal

_TABLES = 8
_SAME = 5  # so many characters in a row are no accident


@dataclass(frozen=True, slots=True)
class Help:
    """What the model came up with, and the moment it was meant for."""

    moment: str = ""
    ideas: tuple[TableIdea, ...] = ()
    person: str = ""
    deed_id: str = ""  # whose words it answers
    words: str = ""  # a line the DM can change and send
    holding_back: str = ""
    slips: tuple[str, ...] = ()  # what the line would give away


def _moment(table: Table) -> str:
    """Changes as soon as the DM tells the table something new."""
    last = next((one.entry_id for one in reversed(table.log) if one.kind in {"say", "scene"}), "")
    return f"{table.scene.scene_id}:{last}"


def kept_help(table: Table, llm: LocalLLMService) -> Help:
    kept = llm.dnd_help.get(table.table_id)
    return kept if isinstance(kept, Help) and kept.moment == _moment(table) else Help()


def _keep(table: Table, llm: LocalLLMService, found: Help) -> None:
    llm.dnd_help.pop(table.table_id, None)
    while len(llm.dnd_help) >= _TABLES:
        llm.dnd_help.pop(next(iter(llm.dnd_help)), None)
    llm.dnd_help[table.table_id] = found


def _about(table: Table) -> str:
    return " ".join((table.scene.title, table.scene.read_aloud, table.scene.notes, *(one.text for one in table.log[-12:] if one.kind in {"say", "deed"})))


def _people_near(table: Table) -> list[Person]:
    """Those whom the scene or the last few lines speak of."""
    words = _about(table)
    return [one for one in table.adventure.people if any(part and part in words for part in (one.name, one.name.split("·")[0]))][:4]


def _recently(table: Table) -> list[str]:
    return [one.text[:400] for one in table.log if one.kind == "say" and one.only is None][-5:]


def _ideas_context(table: Table) -> dict[str, Any]:
    scene = table.scene
    return {
        "place": {"name": scene.title, "looks_like": scene.read_aloud[:500], "notes": scene.notes[:700]},
        # Counted, not named: a model that knows the names starts playing them.
        "adventurers_here": sum(hero.fate == "up" for hero in table.heroes),
        "people": [{"name": one.name, "about": one.about[:300]} for one in _people_near(table)],
        "foes": [{"name": one.kind.name, "hidden": one.hidden, "friendly": one.friendly} for one in table.foes if one.hp][:8],
        "not_found_yet": [{"what": one.when or check_name(one.what), "roll": check_name(one.what), "text": one.passed[:250]}
                          for one in scene.checks if one.check_id not in table.done_checks][:6],
        "ways_on": [{"name": target.title, "how": one.how, "been_there": target.scene_id in table.visited}
                    for one in scene.exits if (target := table.adventure.scene(one.to))][:6],
        "tried": [one.text[:300] for one in table.log if one.kind == "deed"][-6:],
        "recently": _recently(table),
    }


def _ready(table: Table, llm: LocalLLMService) -> None:
    if table.status != "playing":
        raise Refusal("开场以后才能用。")
    require_this_computer(llm)


def think_of_ideas(table: Table, llm: LocalLLMService) -> None:
    _ready(table, llm)
    context = _ideas_context(table)
    result = llm.generate_assistant(LocalLLMAssistantRequest(
        workspace_key="dnd_ideas", task_key="ways_forward", task_label="给主持人出主意", context=context), TableIdeasPayload)
    if not isinstance(result.assistant, TableIdeasPayload):
        raise LocalTurnDraftUnavailable(f"这次没想出能用的主意，可以再试一次。{result.error_message or ''}")
    known = {one["name"] for one in context["ways_on"]} | {one["what"] for one in context["not_found_yet"]}
    _keep(table, llm, Help(_moment(table), ideas=tuple(one if one.leads_to in known else one.model_copy(update={"leads_to": ""}) for one in result.assistant.ideas)))


def answer_for(table: Table, llm: LocalLLMService, *, person: str, deed_id: str = "", asked: str = "") -> None:
    """``deed_id``: which player's words are answered. ``asked``: the DM writes them down instead."""
    _ready(table, llm)
    who = next((one for one in table.adventure.people if one.name == person), None)
    if who is None:
        raise Refusal("先选替谁说话。")
    deed = next((one for one in table.deeds if one.deed_id == deed_id), None)
    words = asked.strip() or (deed.text if deed else "")
    if not words:
        raise Refusal("先选回谁的话，或者写下对方说了什么。")
    rolls = [{"what": one.what, "total": one.total, "passed": one.good} for one in table.results if deed and one.hero_id == deed.hero_id][-3:]
    result = llm.generate_assistant(LocalLLMAssistantRequest(
        workspace_key="dnd_reply", task_key="answer", task_label=f"{who.name}的回应", context={
            "you_are": {"name": who.name, "about": who.about[:900], "glad_to_say": who.tells}, "place": {"name": table.scene.title, "looks_like": table.scene.read_aloud[:300]},
            "asked": words[:600], "rolls": rolls, "recently": _recently(table)}), NpcReplyPayload)
    if not isinstance(result.assistant, NpcReplyPayload):
        raise LocalTurnDraftUnavailable(f"这次没拟出能用的话，可以再试一次。{result.error_message or ''}")
    line = as_narration(who.name, result.assistant)
    _keep(table, llm, Help(_moment(table), person=who.name, deed_id=deed.deed_id if deed and not asked.strip() else "", words=line, holding_back=result.assistant.holding_back.strip(), slips=_slips(table, who, line, words)))


def _slips(table: Table, who: Person, line: str, asked: str) -> tuple[str, ...]:
    """What the line gives away that nobody at the table has heard yet."""
    heard = runs(asked, *(one.text for one in table.log if one.only is None), *(scene.read_aloud for scene in table.adventure.scenes if scene.scene_id in table.visited), size=_SAME)
    said = runs(line, size=_SAME) - heard
    told = [f"还没查出来的“{check.when or check_name(check.what)}”" for scene in table.adventure.scenes for check in scene.checks
            if check.check_id not in table.done_checks and said & runs(check.passed, size=_SAME)]
    told += [f"{one.name}的底细" for one in table.adventure.people if said & runs(one.about, size=_SAME)]
    names = plain_text(" ".join((asked, *(one.text for one in table.log if one.only is None))))
    told += [f"还没人听过的名字“{one.name}”" for one in table.adventure.people if one is not who and one.name in line and plain_text(one.name) not in names]
    return tuple(dict.fromkeys(told))[:4]
