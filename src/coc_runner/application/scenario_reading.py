"""A scenario somebody already has, turned into a draft for the editor by the local model.

The model only takes notes and sorts them: one short piece at a time, always in a fixed form. What goes where, what a
draft has to have and how long it may be is decided here. Nothing is played from it until a person has looked it over.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from coc_runner.application.auto_table_words import sentences, tidy
from coc_runner.application.local_llm_service import LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable
from coc_runner.application.reading_room import Stopped
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft

MOST_PLACES, MOST_CLUES, MOST_PEOPLE, MOST_ENDINGS = 12, 36, 20, 6
_AT_ONCE = 6  # Clues sorted in one go.
_FIRST, _LATER, _LAST = "一开始", "查到以后", "最后"
_THEY, _NOBODY = "调查员", "只有主持人知道"
_ALIVE, _CROWD, _THING, _DEAD, _PLAYED = "活人", "一群人", "不是人", "已经死了", "玩家的角色"
_MOST_CORE = 8  # A case hangs on a handful of things. With twenty of them nobody ever gets to the end.
_RESULTS = {"解决了": "resolved", "解决了一半": "partial", "失败了": "failed"}


class _Notes(BaseModel):
    """Whatever the model leaves out is simply not known."""


class PlaceNote(_Notes):
    name: str = ""
    seen: str = ""
    notes: str = ""


class ClueNote(_Notes):
    title: str = ""
    text: str = ""
    place: str = ""
    how: str = ""


class PersonNote(_Notes):
    name: str = ""
    role: str = ""
    wants: str = ""
    wont: str = ""
    place: str = ""


class EndingNote(_Notes):
    title: str = ""
    when: str = ""
    text: str = ""


class PartNotes(_Notes):
    truth: str = ""
    opening: str = ""
    places: list[PlaceNote] = Field(default_factory=list)
    clues: list[ClueNote] = Field(default_factory=list)
    people: list[PersonNote] = Field(default_factory=list)
    endings: list[EndingNote] = Field(default_factory=list)


class Story(_Notes):
    title: str = ""
    era: str = ""
    hook: str = ""
    truth: str = ""


class ChosenPlace(_Notes):
    name: str = ""
    includes: list[str] = Field(default_factory=list)
    goal: str = ""
    opens: str = _FIRST


class ChosenPlaces(_Notes):
    places: list[ChosenPlace] = Field(default_factory=list)


class SortedPerson(_Notes):
    same_as: str = ""
    what: str = ""
    looks: str = ""
    place: str = ""


class SortedPeople(_Notes):
    people: dict[str, SortedPerson] = Field(default_factory=dict)


class SortedClue(_Notes):
    found_by: str = ""
    same_as: str = ""
    place: str = ""
    important: bool = False
    other_place: str = ""
    other_way: str = ""
    if_failed: str = ""


class SortedClues(_Notes):
    clues: dict[str, SortedClue] = Field(default_factory=dict)


class ChosenEnding(_Notes):
    title: str = ""
    result: str = "解决了"
    place: str = ""
    deed: str = ""
    deed_note: str = ""
    needs: list[str] = Field(default_factory=list)
    text: str = ""


class ChosenEndings(_Notes):
    endings: list[ChosenEnding] = Field(default_factory=list)


@dataclass(slots=True)
class Reading:
    """What came out of the file."""

    draft: ScenarioAuthoringDraft
    remarks: list[str] = field(default_factory=list)  # What the person should look at first.


# --- forms ---------------------------------------------------------------------------------------------------------

def _text(longest: int) -> dict[str, Any]:
    return {"type": "string", "maxLength": longest}


def _form(**fields: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _list(item: dict[str, Any], most: int, least: int = 0) -> dict[str, Any]:
    return {"type": "array", "items": item, "maxItems": most, **({"minItems": least} if least else {})}


def _pick(choices: Iterable[str]) -> dict[str, Any]:
    return {"type": "string", "enum": list(dict.fromkeys(choices))}


_PART_FORM = _form(
    truth=_text(300), opening=_text(400),
    places=_list(_form(name=_text(24), seen=_text(240), notes=_text(300)), 5),
    clues=_list(_form(title=_text(24), text=_text(300), place=_text(24), how=_text(80)), 8),
    people=_list(_form(name=_text(24), role=_text(60), wants=_text(120), wont=_text(120), place=_text(24)), 6),
    endings=_list(_form(title=_text(24), when=_text(120), text=_text(400)), 4),
)


# --- names ---------------------------------------------------------------------------------------------------------

def _bare(name: str) -> str:
    return re.sub(r"[\s·•・．.,，、:：'\"“”「」『』《》()（）\[\]【】\-—]", "", re.sub(r"[(（\[【].*?[)）\]】]", "", name)).lower()


def _same_name(one: str, other: str) -> bool:
    one, other = _bare(one), _bare(other)
    if not one or not other:
        return False
    short, long = sorted((one, other), key=len)
    return short == long or len(short) >= 2 and len(short) * 3 >= len(long) and (long.startswith(short) or long.endswith(short))


def _find(name: str, among: Iterable[str]) -> str:
    among = list(among)
    return next((one for one in among if _bare(one) == _bare(name)), "") or next((one for one in among if _same_name(one, name)), "")


def _cut(text: str, longest: int) -> str:
    """Whole sentences as far as they fit."""
    text = " ".join(text.split())
    if len(text) <= longest:
        return text
    kept = text[:longest]
    end = max(kept.rfind(mark) for mark in "。！？；”」")
    return kept[:end + 1] if end > longest // 3 else kept


def _joined(pieces: Iterable[str], longest: int) -> str:
    """One after the other without saying anything twice."""
    made = ""
    for piece in pieces:
        piece = " ".join(piece.split())
        if piece and piece not in made and len(made) + len(piece) < longest:
            made += ("" if not made or made[-1] in "。！？；”」" else "。") + piece
    return made


@dataclass(slots=True)
class _Place:
    name: str
    seen: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    mentions: int = 0


@dataclass(slots=True)
class _Person:
    name: str
    role: str = ""
    wants: list[str] = field(default_factory=list)
    wont: list[str] = field(default_factory=list)
    place: str = ""
    mentions: int = 0
    looks: str = ""
    what: str = ""


# --- reading -------------------------------------------------------------------------------------------------------

@dataclass(slots=True)
class ScenarioReader:
    llm: LocalLLMService
    tell: Callable[[int, int, str], None] = lambda done, of, doing: None
    go_on: Callable[[], bool] = lambda: True
    calls: int = 0
    _places: dict[str, _Place] = field(default_factory=dict)
    _people: dict[str, _Person] = field(default_factory=dict)
    _clues: list[ClueNote] = field(default_factory=list)
    _endings: list[EndingNote] = field(default_factory=list)
    _truths: list[tuple[str, str]] = field(default_factory=list)  # With the piece of the book each was read in.
    _openings: list[str] = field(default_factory=list)
    _remarks: list[str] = field(default_factory=list)

    def read(self, pieces: Sequence[str], name: str = "") -> Reading:
        steps = len(pieces) + 5
        lost = 0
        for number, piece in enumerate(pieces):
            self.tell(number, steps, f"在读第 {number + 1} 段，一共 {len(pieces)} 段")
            lost += not self._take_notes(piece)
        if lost:
            self._remarks.append(f"有 {lost} 段没读懂，跳过去了。对照原文看看少了什么。")
        if not self._places and not self._clues:
            raise LocalTurnDraftUnavailable("从这个文件里没读出地点和线索。它可能不是剧本，或者模型太小。换一个大些的模型再试。")
        self.tell(len(pieces), steps, "在理地点")
        places = self._choose_places()
        self.tell(len(pieces) + 1, steps, "在写开场和真相")
        story = self._tell_story(pieces[0][:600], name)
        self.tell(len(pieces) + 2, steps, "在理人物")
        self._sort_people(places, story)
        self.tell(len(pieces) + 3, steps, "在理线索")
        clues = self._sort_clues(places, story)
        self.tell(len(pieces) + 4, steps, "在理结局")
        endings = self._choose_endings(places, clues, story)
        return Reading(self._draft(name, story, places, clues, endings), self._remarks)

    def _ask[Answer: BaseModel](self, step: str, context: dict[str, Any], form: dict[str, Any], answer: type[Answer], room: int = 1800) -> Answer | None:
        for heat in (0.1, 0.4):
            if not self.go_on():
                raise Stopped
            self.calls += 1
            result = self.llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key=f"scenario_{step}", task_key=f"scenario_{step}", task_label="整理剧本", context=context,  # type: ignore[arg-type]
                answer_schema=form, temperature=heat, max_output_tokens=room), answer)
            if isinstance(result.assistant, answer):
                return result.assistant
            if not result.unusable:
                raise LocalTurnDraftUnavailable(result.error_message or "本地 AI 现在用不了。")
        return None

    def _take_notes(self, piece: str, again: bool = True) -> bool:
        def often(known: dict[str, Any]) -> list[str]:
            return [one.name for one in sorted(known.values(), key=lambda one: -one.mentions)[:24]]

        notes = self._ask("part", {"known_places": often(self._places), "known_people": often(self._people), "text": piece}, _PART_FORM, PartNotes)
        if notes is None:  # Too much happens in it for one answer.
            lines = piece.splitlines()
            half = len(lines) // 2
            if not again or not half:
                return False
            return all([self._take_notes("\n".join(lines[:half]), False), self._take_notes("\n".join(lines[half:]), False)])
        self._keep(notes, piece)
        return True

    def _keep(self, notes: PartNotes, piece: str) -> None:
        for place in notes.places:
            if _bare(place.name):
                known = self._place(place.name)
                known.seen.append(place.seen)
                known.notes.append(place.notes)
        for person in notes.people:
            if not _bare(person.name) or re.search("调查员|玩家", person.name):
                continue
            known = self._people.setdefault(_find(person.name, self._people) or person.name, _Person(person.name))
            known.role = known.role or person.role
            known.wants += _said(person.wants)
            known.wont += _said(person.wont)
            known.place = known.place or person.place
            known.mentions += 1
        for clue in notes.clues:
            if clue.title.strip() and clue.text.strip() and not _made_up(clue.text, piece):
                self._clues.append(clue)
        self._endings += [one for one in notes.endings if one.title.strip() and one.text.strip()]
        self._truths.append((notes.truth, piece))
        self._openings.append(notes.opening)

    def _place(self, name: str) -> _Place:
        known = self._places.setdefault(_find(name, self._places) or name, _Place(name))
        known.mentions += 1
        return known

    # --- sorting ---------------------------------------------------------------------------------------------------

    def _choose_places(self) -> list[ChosenPlace]:
        found = {name: sum(_find(clue.place, self._places) == name for clue in self._clues) for name in self._places}
        names = sorted(self._places, key=lambda name: -(found[name] * 2 + self._places[name].mentions))[:40]
        names = [name for name in self._places if name in names]  # In the order of the book again.
        answer = self._ask("places", {"places": [{"name": name, "clues": found[name], "seen": _cut(next(filter(None, self._places[name].seen), ""), 50)}
                                                 for name in names]},
                           _form(places=_list(_form(name=_pick(names), includes=_list(_pick(names), 10), goal=_text(80), opens=_pick((_FIRST, _LATER, _LAST))),
                                              MOST_PLACES, min(2, len(names)))), ChosenPlaces) if names else None
        chosen: list[ChosenPlace] = []
        for place in answer.places if answer else []:
            if place.name in self._places and place.name not in {name for one in chosen for name in (one.name, *one.includes)}:
                chosen.append(place)
        taken = {name for one in chosen for name in (one.name, *one.includes)}
        for name in sorted(names, key=lambda name: -found[name]):  # A place with a lot to find was not meant to be forgotten.
            if name not in taken and (found[name] >= 3 or len(chosen) < 2) and len(chosen) < MOST_PLACES:
                chosen.append(ChosenPlace(name=name))
        for number in range(len(chosen), 2):
            chosen.append(ChosenPlace(name="开场" if not number else "别处"))
            self._remarks.append("没读出够多的地点。自己补一个。")
        for place in chosen:
            place.includes = [name for name in place.includes if name in self._places and name not in {one.name for one in chosen}]
        return chosen

    def _tell_story(self, beginning: str, name: str) -> Story:
        story = self._ask("story", {
            "file_name": name, "first_lines": beginning[:200], "openings": _joined(self._openings, 500),
            "truths": _joined((truth for truth, _ in self._truths), 900), "from_the_book": self._explained(),
        }, _form(title=_text(40), era=_pick(CAMPAIGN_ERA_LABELS.values()), hook=_text(500), truth=_text(1000)), Story) or Story()
        story.title = story.title.strip(" 《》") or re.sub(r"\.\w+$", "", name) or "读进来的剧本"
        # What happens if they say no is for the Keeper.
        story.hook = "".join(part for part in sentences(story.hook) if not re.search(r"如果|若(?!干)|否则|最终|随后[会将]|[会将]在?随后", part)).replace("调查员们", "你们").strip()
        story.hook = story.hook or _cut(next(filter(None, self._openings), ""), 500) or "（开场白没读出来，自己写几句。）"
        story.truth = story.truth.strip() or _joined((truth for truth, _ in self._truths), 1500) or "（真相没读出来，自己写几句。）"
        return story

    def _explained(self) -> str:
        """The piece that says most about what is really going on, word for word: notes taken apart from each other mix people up."""
        def weight(one: tuple[str, str]) -> int:
            return len(one[0]) + 200 * bool(re.search("真相|守[秘密]人(?:须知|信息|需知)|背景故事|幕后|KP ?信息", one[1]))

        return max(self._truths, key=weight, default=("", ""))[1]

    def _sort_people(self, places: list[ChosenPlace], story: Story) -> None:
        """Who is the same person under two names, who is no person at all, and what anybody can see of them."""
        homes = {name: place.name for place in places for name in (place.name, *place.includes)}
        people = sorted(self._people.values(), key=lambda one: -one.mentions)[:MOST_PEOPLE + 8]
        numbered = {str(number): one for number, one in enumerate(people, 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            before = [key for key in numbered if int(key) <= start + len(batch)]
            answer = self._ask("people", {
                "truth": _cut(story.truth, 300), "places": list(dict.fromkeys(homes.values())), "earlier": {key: numbered[key].name for key in before if key not in batch},
                "people": {key: {"name": one.name, "role": one.role, "wants": _cut(_joined(one.wants[:2], 120), 120), "place": homes.get(_find(one.place, homes), "") or one.place} for key, one in batch.items()},
            }, _form(people=_form(**{key: _form(
                same_as=_pick(["", *(one for one in before if int(one) < int(key))]), what=_pick((_ALIVE, _CROWD, _THING, _DEAD, _PLAYED)), looks=_text(60), place=_pick(["", *homes.values()]))
                for key in batch})), SortedPeople) or SortedPeople()
            for key, one in batch.items():
                sorted_one = answer.people.get(key) or SortedPerson()
                twin = numbered.get(sorted_one.same_as)
                # Two people share a name often enough in a family. Only a name that is part of the other one is the same person.
                if twin and twin is not one and (_bare(one.name) in _bare(twin.name) or _bare(twin.name) in _bare(one.name)) and self._people.get(twin.name) is twin:
                    twin.name, twin.mentions = max(one.name, twin.name, key=len), twin.mentions + one.mentions
                    twin.wants, twin.wont, twin.place = [*twin.wants, *one.wants], [*twin.wont, *one.wont], twin.place or one.place
                    self._people = {name: known for name, known in self._people.items() if known is not one}
                    continue
                one.looks, one.what = sorted_one.looks, sorted_one.what
                one.place = homes.get(_find(one.place, homes), "") or (sorted_one.place if sorted_one.place in homes else "")
        self._people = {name: one for name, one in self._people.items() if one.what != _PLAYED}

    def _sort_clues(self, places: list[ChosenPlace], story: Story) -> list[tuple[ClueNote, SortedClue]]:
        homes = {name: place.name for place in places for name in (place.name, *place.includes)}
        names = [place.name for place in places]
        unique: list[ClueNote] = []
        for clue in self._clues:
            twin = next((one for one in unique if _same_name(one.title, clue.title) or _alike(one.text, clue.text)), None)
            if twin is None:
                unique.append(clue)
            elif len(clue.text) > len(twin.text):
                twin.text = clue.text
        sorted_ones: list[tuple[ClueNote, SortedClue]] = []
        numbered = {str(number): clue for number, clue in enumerate(unique[:MOST_CLUES * 2], 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            before = [*[key for key in numbered if int(key) <= start][-20:], *batch]
            answer = self._ask("clues", {
                "truth": _cut(story.truth, 400), "places": names,
                "earlier": {key: numbered[key].title for key in before if key not in batch},
                "clues": {key: {"title": clue.title, "text": _cut(clue.text, 120), "place": homes.get(_find(clue.place, homes), "") or clue.place, "how": clue.how}
                          for key, clue in batch.items()},
            }, _form(clues=_form(**{key: _form(
                found_by=_pick((_THEY, _NOBODY)), same_as=_pick(["", *(one for one in before if int(one) < int(key))]), place=_pick(names), important={"type": "boolean"},
                other_place=_pick(names), other_way=_text(80), if_failed=_text(100)) for key in batch})), SortedClues) or SortedClues()
            for key, clue in batch.items():
                one = answer.clues.get(key) or SortedClue()
                known = homes.get(_find(clue.place, homes), "")
                one.place = known or (one.place if one.place in names else names[0])  # What the book says comes first.
                if one.found_by == _NOBODY or _nobody_finds(clue.text):
                    self._place(one.place).notes.append(clue.text)
                elif not one.same_as and (found := as_found(clue.text)):
                    sorted_ones.append((clue.model_copy(update={"text": found}), one))
        if len(sorted_ones) > MOST_CLUES:
            self._remarks.append(f"线索太多，只留了 {MOST_CLUES} 条，先留重要的。")
            sorted_ones = sorted(sorted_ones, key=lambda pair: not pair[1].important)[:MOST_CLUES]
        return sorted_ones

    def _choose_endings(self, places: list[ChosenPlace], clues: list[tuple[ClueNote, SortedClue]], story: Story) -> list[ChosenEnding]:
        names, needed = [place.name for place in places], list(dict.fromkeys(clue.title for clue, one in clues if one.important))[:16]
        answer = self._ask("endings", {
            "truth": story.truth, "endings": [{"title": one.title, "when": _cut(one.when, 80), "text": _cut(one.text, 140)} for one in self._endings[:10]],
            "places": names, "clues": needed,
        }, _form(endings=_list(_form(
            title=_text(24), result=_pick(_RESULTS), place=_pick(names), deed=_text(40), deed_note=_text(160),
            needs=_list(_pick(needed or [""]), 2), text=_text(500)), MOST_ENDINGS, 2)), ChosenEndings)
        return [one for one in (answer.endings if answer else []) if one.title.strip()]

    # --- the draft -------------------------------------------------------------------------------------------------

    def _draft(self, name: str, story: Story, places: list[ChosenPlace], clues: list[tuple[ClueNote, SortedClue]], endings: list[ChosenEnding]) -> ScenarioAuthoringDraft:
        number = {place.name: key for key, place in enumerate(places, 1)}
        homes = {alias: number[place.name] for place in places for alias in (place.name, *place.includes)}
        rows, helped = [], 0
        for key, (clue, one) in enumerate(clues, 1):
            scene, other = number[one.place], number.get(one.other_place)
            how = _cut(clue.how, 200) or "在这里找一找"
            way = _cut(one.other_way, 200)
            core = one.important and bool(other and other != scene and way and way != how and one.if_failed.strip())
            helped += core
            rows.append({"key": key, "title": _cut(clue.title, 60), "text": _cut(clue.text, 600), "core_clue_flag": core, "primary_scene": scene, "primary_method": how,
                         **({"alternate_scene": other, "alternate_method": way, "fail_forward": _cut(one.if_failed, 300)} if core else {})})
        if not rows:
            rows = [{"key": 1, "title": "第一条线索", "text": "（没读出线索，自己写一条。）", "core_clue_flag": False, "primary_scene": 1, "primary_method": "在这里找一找"}]
            self._remarks.append("没读出线索。")
        wanted = [title for ending in endings for title in ending.needs]
        for row in sorted((row for row in rows if row["core_clue_flag"]), key=lambda row: row["title"] not in wanted)[_MOST_CORE:]:
            row["core_clue_flag"] = False
            del row["alternate_scene"], row["alternate_method"], row["fail_forward"]
            helped -= 1
        core_keys = {row["title"]: row["key"] for row in rows if row["core_clue_flag"]}
        scenes = []
        for key, place in enumerate(places, 1):
            known = [self._places[one] for one in (place.name, *place.includes) if one in self._places]
            inside = [f"{one.name}：{_cut(next(filter(None, one.seen), ''), 80)}" for one in known[1:] if any(one.seen)]
            scenes.append({"key": key, "title": _cut(place.name, 60), "summary": _cut(_first_look([text for one in known[:1] for text in one.seen]), 500) or f"你们来到了{place.name}。",
                           "objective": _cut(place.goal, 200) or "看看这里有什么。",
                           "keeper_notes": _joined([*(text for one in known for text in one.notes), *inside], 1600),
                           "entry_policy": "open" if key == 1 or place.opens == _FIRST else "keeper", "known_at_start": False})
        people = []
        for person in sorted(self._people.values(), key=lambda one: -one.mentions)[:MOST_PEOPLE]:
            if person.role.startswith(("调查员", "玩家")):
                continue
            seen, hidden = _public(person.looks or person.role)
            hidden = person.role if person.looks else hidden
            about = {_DEAD: "故事开始前就死了。", _THING: "不是人。"}.get(person.what, "")
            people.append({"key": len(people) + 1, "name": _cut(person.name, 40), "role": _cut(seen, 120) or "剧本里的人", "motive": _joined([about, *person.wants[:2], hidden], 300) or "没读出来，自己补一句。",
                           "boundary": _joined(person.wont[:2], 300) or "没有特别要瞒的。", # Whatever is no living person does not stand in the door to be introduced. It comes when the Keeper lets it.
                           "initial_scene": None if about or not person.what and _MONSTROUS.search(person.name + person.role) else homes.get(_find(person.place, homes) if person.place else "")})
        outcomes, finished = [], []
        for one in endings[:MOST_ENDINGS]:
            deed = _cut(one.deed, 60)
            if deed and deed not in {row["title"] for row in outcomes}:
                outcomes.append({"key": len(outcomes) + 1, "scene": number.get(one.place, len(places)), "title": deed, "keeper_note": _cut(one.deed_note, 300) or "有人真的动手去做，才算。"})
            elif not deed or any(row["title"] == deed for row in outcomes):
                continue
            finished.append({"key": len(finished) + 1, "title": _cut(one.title, 60), "outcome": _RESULTS.get(one.result, "resolved"), "epilogue": _cut(re.sub("(?:所有|全体)?调查员们?", "你们", one.text), 800) or "故事到这里结束。",
                             "required_outcomes": [outcomes[-1]["key"]],
                             "required_clues": sorted({core_keys[title] for title in one.needs if title in core_keys}) if one.result == "解决了" else []})
        if not finished:
            finished = [{"key": 1, "title": "收场", "outcome": "resolved", "epilogue": "（结局没读出来，自己写几句。）"}]
            self._remarks.append("没读出结局。")
        if helped:
            self._remarks.append(f"{helped} 条核心线索的“另一条路”是 AI 补的，不一定合你的意思。")
        era = next((key for key, label in CAMPAIGN_ERA_LABELS.items() if label == story.era), None)
        made = {"title": _cut(story.title, 60), "hook": _cut(story.hook, 800), "keeper_truth": _cut(story.truth, 2000), "suggested_campaign_era": era,
                "scenes": scenes, "clues": rows, "npcs": people, "endings": finished, "keeper_outcomes": outcomes}
        try:
            return ScenarioAuthoringDraft.model_validate(made)
        except ValidationError:
            # Whatever does not fit together is left for the person: everything open, no ending tied to a clue.
            for scene in made["scenes"]:
                scene["entry_policy"] = "open"
            for ending in made["endings"]:
                ending["required_clues"] = []
            self._remarks.append("有几处对不上，地点都先放开了，结局也没有要求线索。")
            return ScenarioAuthoringDraft.model_validate(made)


_BY_DICE = re.compile(r"(?:如果|若|假如)?(?:调查员们?)?(?:可以?|能够?)?(?:通过|进行|成功)?(?:一次|一个)?(?:成功的)?[\u4e00-\u9fff/／或、]{0,14}?检定(?:成功)?(?:后|的话|时)?[，,]?(?:则|就)?(?:可以?|能够?|会)?(?:得知|发现|听出|看出|知道|注意到|意识到)?[：:，,]?")
_THEY_SEE = re.compile(r"(?:^|(?<=[，。；]))调查员们?(?:可以?|能够?|会|将)?(?:得知|发现|看到|看见|听到|听见|注意到|了解到|知道|意识到)?[：:，]?")


_IF_THEY = re.compile(r"(?:如果|若|当|假如)[^，。]{0,4}调查员[^，。]*，")
_FOR_KEEPERS = re.compile(r"守秘人|主持人|\bKP\b|\d[dD]\d|理智值|\bSAN\b")


def as_found(text: str) -> str:
    """What is found, the way it can be told at the table: no “a successful Spot Hidden reveals”, nothing about what the Keeper should do if."""
    parts = [part for part in sentences(tidy(text)) if not _FOR_KEEPERS.search(part)]
    made = "".join(_THEY_SEE.sub("", _BY_DICE.sub("", _IF_THEY.sub("", part))) for part in parts)
    return re.sub("(?:所有|全体)?调查员们?", "你们", made).strip(" ，；：")


def _public(role: str) -> tuple[str, str]:
    """What anybody can see of a person, and what the book lets slip about them in the same breath."""
    pieces = [piece.strip() for piece in re.split("[，,；;。]", role) if piece.strip()]
    secret = [piece for piece in pieces if _SECRET.search(piece)]
    seen = [piece for piece in pieces if piece not in secret and "调查员" not in piece]
    if not seen:  # “被囚禁并改造的十四岁修女” is still a nun of fourteen.
        seen = [rest for piece in secret if len(rest := piece.rpartition("的")[2]) >= 2 and rest != piece and not _SECRET.search(rest)]
    kept = [piece for number, piece in enumerate(seen) if not number or len("，".join(seen[:number + 1])) <= 40]
    return "，".join(kept), "，".join([*secret, *seen[len(kept):]])


_CARRIED = re.compile("书(?!房)|账本|本子|抄本|[一这那]本(?!质)|信(?:件|纸|中|里|上|封)|[封来写的]信(?!徒)|[剪日海]报|报[纸告道]|日记|日志|笔记|手稿|纸|卡片|档案|记录|文件|照片|录音|画|碑|刻|写|印|地图|图[纸案]|告诉|说|讲|承认|提到|口供|证词|传闻|传说")
_LORE = re.compile("本质|化身|真身|第二人格|真实身份|幕后|旧日支配者|外神|实为|奈亚拉托提普|克苏鲁|犹格|莎布|哈斯塔")


def _nobody_finds(text: str) -> bool:
    """The truth itself, without anybody who says it or anything it is written on. Or the Keeper's own timetable."""
    return bool(_LORE.search(text)) and not _CARRIED.search(text) or len(re.findall(r"\d+ ?月 ?\d+ ?日", text)) >= 3 and "调查员" in text


_MONSTROUS = re.compile("怪物|怪兽|生物|触手|触须|幽灵|鬼魂|亡灵|尸体|神话|已故|死者|溺亡|被吃|机械造物|人形")


_SECRET = re.compile("幕后|真身|真凶|凶手|真实身份|实为|其实|伪装|冒充|化名|化身|黑手|教团|邪教|教徒|信徒|崇拜|怪物|被[^，]{0,8}(?:附身|替换|侵蚀|囚禁|改造|误认|吃|选中|招安|收买)|误认|意图|企图|试图|计划|知道.{0,12}(?:秘密|真相|弱点)|知晓|推手|打字机受害者|已故|已解体|死者|主谋|叛徒|卧底|间谍|第二人格|体内|浓度|偷(?!懒)|盗|窃|残害|杀(?:害|人|死)|谋杀|吞噬|异变|变异|机械化|疑似|受害者|实际|自称|曾[是犯获经被因]|现受|惊讶|并未|徘徊")


def _first_look(seen: Sequence[str]) -> str:
    """The book describes a place when it first speaks of it. Later on it is about some corner of it."""
    return next((text for text in seen if len(text) >= 25), max(seen, key=len, default=""))


def _said(text: str) -> list[str]:
    return [] if re.fullmatch(r"\W*(?:(?:暂?无(?:具体|明确|特别|相关)?(?:的)?(?:信息|欲望|说明|描述|要求)|无|没有|不详|未知|未提及|不明|暂无|已死亡|(?:文本|文中|原文|剧本)?(?:中)?(?:未|没有)(?:明确)?(?:说明|提及|提到))\W*)*", text) else [text]


def _made_up(text: str, piece: str) -> bool:
    """A long number that is not in the book was not read there."""
    there = re.sub(r"[,，\s]", "", piece)
    return any(number not in there for number in re.findall(r"\d{3,}", re.sub(r"[,，\s]", "", text)))


def _alike(one: str, other: str) -> bool:
    def pairs(text: str) -> set[str]:
        text = _bare(text)
        return {text[i:i + 2] for i in range(len(text) - 1)}

    first, second = pairs(one), pairs(other)
    return bool(first and second) and len(first & second) / min(len(first), len(second)) > .7


