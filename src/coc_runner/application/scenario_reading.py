"""A scenario somebody already has, turned into a draft for the editor by the local model.

The model only takes notes and sorts them: one short piece at a time, always in a fixed form. What goes where, what a
draft has to have and how long it may be is decided here. Nothing is played from it until a person has looked it over.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
import re
from typing import Any

from pydantic import Field, ValidationError

from coc_runner.application.auto_table_words import sentences, tidy
from coc_runner.application.local_llm_service import LocalTurnDraftUnavailable
from coc_runner.application.npc_voice import runs
from coc_runner.application.reading_notes import (
    NotedPlace, Notes, Reader, Views, alike, bare, cut_to, find_name, first_look, form, joined, list_of, made_up, missed, opening, pick, same_name, what_they_say, words, worth_noting,
)
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft

MOST_PLACES, MOST_CLUES, MOST_PEOPLE, MOST_ENDINGS = 12, 36, 20, 6
_AT_ONCE = 6  # Clues sorted in one go.
_FIRST, _LATER, _LAST = "一开始", "查到以后", "最后"
_THEY, _NOBODY = "调查员", "只有主持人知道"
_ALIVE, _CROWD, _THING, _DEAD, _PLAYED = "活人", "一群人", "不是人", "已经死了", "玩家的角色"
_MOST_CORE = 8  # A case hangs on a handful of things. With twenty of them nobody ever gets to the end.
_RESULTS = {"解决了": "resolved", "解决了一半": "partial", "失败了": "failed"}


class PlaceNote(Notes):
    name: str = ""
    seen: str = ""
    notes: str = ""


class ClueNote(Notes):
    title: str = ""
    text: str = ""
    place: str = ""
    how: str = ""


class PersonNote(Notes):
    name: str = ""
    role: str = ""
    wants: str = ""
    wont: str = ""
    place: str = ""


class EndingNote(Notes):
    title: str = ""
    when: str = ""
    text: str = ""


class PartNotes(Notes):
    truth: str = ""
    opening: str = ""
    places: list[PlaceNote] = Field(default_factory=list)
    clues: list[ClueNote] = Field(default_factory=list)
    people: list[PersonNote] = Field(default_factory=list)
    endings: list[EndingNote] = Field(default_factory=list)


class Story(Notes):
    title: str = ""
    era: str = ""
    hook: str = ""
    truth: str = ""


class ChosenPlace(Notes):
    name: str = ""
    includes: list[str] = Field(default_factory=list)
    goal: str = ""
    opens: str = _FIRST


class ChosenPlaces(Notes):
    places: list[ChosenPlace] = Field(default_factory=list)


class SortedPerson(Notes):
    same_as: str = ""
    what: str = ""
    looks: str = ""
    place: str = ""


class SortedPeople(Notes):
    people: dict[str, SortedPerson] = Field(default_factory=dict)


class SortedClue(Notes):
    found_by: str = ""
    same_as: str = ""
    place: str = ""
    important: bool = False
    other_place: str = ""
    other_way: str = ""
    if_failed: str = ""


class SortedClues(Notes):
    clues: dict[str, SortedClue] = Field(default_factory=dict)


class ChosenEnding(Notes):
    title: str = ""
    result: str = "解决了"
    place: str = ""
    deed: str = ""
    deed_note: str = ""
    needs: list[str] = Field(default_factory=list)
    text: str = ""


class ChosenEndings(Notes):
    endings: list[ChosenEnding] = Field(default_factory=list)


@dataclass(slots=True)
class Reading:
    """What came out of the file."""

    draft: ScenarioAuthoringDraft
    remarks: list[str] = field(default_factory=list)  # What the person should look at first.


# --- what a piece of the book may hold -------------------------------------------------------------------------------

_PART_FORM = form(
    truth=words(300), opening=words(400),
    places=list_of(form(name=words(24), seen=words(240), notes=words(300)), 5),
    clues=list_of(form(title=words(24), text=words(300), place=words(24), how=words(80)), 8),
    people=list_of(form(name=words(24), role=words(60), wants=words(120), wont=words(120), place=words(24)), 6),
    endings=list_of(form(title=words(24), when=words(120), text=words(400)), 4),
)


@dataclass(slots=True)
class _Person:
    name: str
    role: str = ""
    wants: list[str] = field(default_factory=list)
    wont: list[str] = field(default_factory=list)
    tells: list[str] = field(default_factory=list)
    place: str = ""
    mentions: int = 0
    looks: str = ""
    what: str = ""


# --- reading -------------------------------------------------------------------------------------------------------

@dataclass(slots=True)
class ScenarioReader(Reader):
    _places: dict[str, NotedPlace] = field(default_factory=dict)
    _people: dict[str, _Person] = field(default_factory=dict)
    _clues: list[ClueNote] = field(default_factory=list)
    _endings: list[EndingNote] = field(default_factory=list)
    _truths: list[tuple[str, str]] = field(default_factory=list)  # With the piece of the book each was read in.
    _openings: list[str] = field(default_factory=list)
    _remarks: list[str] = field(default_factory=list)
    _book: str = ""

    def read(self, pieces: Sequence[str], name: str = "") -> Reading:
        steps, self._book = len(pieces) + 7, "\n".join(pieces)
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
        self.tell(len(pieces) + 3, steps, "在写场景")
        self._look_around(places, story)
        self.tell(len(pieces) + 4, steps, "在理线索")
        clues = self._sort_clues(places, story)
        self.tell(len(pieces) + 5, steps, "在理结局")
        endings = self._choose_endings(places, clues, story)
        self.tell(len(pieces) + 6, steps, "在写人物肯说的话")
        self._let_them_talk(clues, story)
        return Reading(self._draft(name, story, places, clues, endings), self._remarks)

    def _take_notes(self, piece: str, again: bool = True) -> bool:
        def often(known: dict[str, Any]) -> list[str]:
            return [one.name for one in sorted(known.values(), key=lambda one: -one.mentions)[:24]]

        notes = self.ask("scenario_part", {"known_places": often(self._places), "known_people": often(self._people), "text": piece}, _PART_FORM, PartNotes)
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
            if bare(place.name):
                known = self._place(place.name)
                known.seen.append(place.seen)
                known.notes.append(place.notes)
        for person in notes.people:
            if not bare(person.name) or re.search("调查员|玩家", person.name):
                continue
            known = self._people.setdefault(find_name(person.name, self._people) or person.name, _Person(person.name))
            known.role = known.role or person.role
            known.wants += worth_noting(person.wants)
            known.wont += worth_noting(person.wont)
            known.place = known.place or person.place
            known.mentions += 1
        for clue in notes.clues:
            if clue.title.strip() and clue.text.strip() and not made_up(clue.text, piece):
                self._clues.append(clue)
        self._endings += [one for one in notes.endings if one.title.strip() and one.text.strip()]
        self._truths.append((notes.truth, piece))
        self._openings.append(notes.opening)

    def _place(self, name: str) -> NotedPlace:
        known = self._places.setdefault(find_name(name, self._places) or name, NotedPlace(name))
        known.mentions += 1
        return known

    # --- sorting ---------------------------------------------------------------------------------------------------

    def _choose_places(self) -> list[ChosenPlace]:
        found = {name: sum(find_name(clue.place, self._places) == name for clue in self._clues) for name in self._places}
        names = sorted(self._places, key=lambda name: -(found[name] * 2 + self._places[name].mentions))[:40]
        names = [name for name in self._places if name in names]  # In the order of the book again.
        answer = self.ask("scenario_places", {"opening": joined(self._openings, 300), "places": [{"name": name, "clues": found[name], "seen": cut_to(next(filter(None, self._places[name].seen), ""), 50)}
                                                 for name in names]},
                           form(places=list_of(form(name=pick(names), includes=list_of(pick(names), 10), goal=words(80), opens=pick((_FIRST, _LATER, _LAST))),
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
        story = self.ask("scenario_story", {
            "file_name": name, "first_lines": beginning[:200], "openings": joined(self._openings, 500),
            "truths": joined((truth for truth, _ in self._truths), 900), "from_the_book": self._explained(),
        }, form(title=words(40), era=pick(CAMPAIGN_ERA_LABELS.values()), hook=words(500), truth=words(1000)), Story) or Story()
        story.title = story.title.strip(" 《》") or re.sub(r"\.\w+$", "", name) or "读进来的剧本"
        # What happens if they say no is for the Keeper.
        story.hook = opening(story.hook).replace("调查员们", "你们")
        story.hook = story.hook or cut_to(next(filter(None, self._openings), ""), 500) or "（开场白没读出来，自己写几句。）"
        story.truth = story.truth.strip() or joined((truth for truth, _ in self._truths), 1500) or "（真相没读出来，自己写几句。）"
        return story

    def _explained(self) -> str:
        """The piece that says most about what is really going on, word for word: notes taken apart from each other mix people up."""
        def weight(one: tuple[str, str]) -> int:
            return len(one[0]) + 200 * bool(re.search("真相|守[秘密]人(?:须知|信息|需知)|背景故事|幕后|KP ?信息", one[1]))

        return max(self._truths, key=weight, default=("", ""))[1]

    def _look_around(self, places: list[ChosenPlace], story: Story) -> None:
        """What is read out on entering. The book tells it to the Keeper, with what happened there and who did it."""
        never = [one.name for one in self._people.values() if one.what == _THING]
        numbered = {str(number): place for number, place in enumerate(places, 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = {key: self._places[place.name] for key, place in list(numbered.items())[start:start + _AT_ONCE] if place.name in self._places}
            answer = self.ask("scenario_views", {
                "truth": cut_to(story.truth, 300), "places": {key: {"name": one.name, "seen": joined(one.seen[:4], 300), "notes": joined(one.notes[:2], 160)} for key, one in batch.items()},
            }, form(views=form(**{key: words(180) for key in batch})), Views) if batch else None
            for key, one in batch.items():
                told = [in_plain_sight(text, never) for text in ((answer.views.get(key, "") if answer else ""), first_look(one.seen))]
                one.seen = [next((text for text in told if len(text) >= 12), ""), *one.seen[1:]]

    def _sort_people(self, places: list[ChosenPlace], story: Story) -> None:
        """Who is the same person under two names, who is no person at all, and what anybody can see of them."""
        homes = {name: place.name for place in places for name in (place.name, *place.includes)}
        people = sorted(self._people.values(), key=lambda one: -one.mentions)[:MOST_PEOPLE + 8]
        numbered = {str(number): one for number, one in enumerate(people, 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            before = [key for key in numbered if int(key) <= start + len(batch)]
            answer = self.ask("scenario_people", {
                "truth": cut_to(story.truth, 300), "places": list(dict.fromkeys(homes.values())), "earlier": {key: numbered[key].name for key in before if key not in batch},
                "people": {key: {"name": one.name, "role": one.role, "wants": cut_to(joined(one.wants[:2], 120), 120), "place": homes.get(find_name(one.place, homes), "") or one.place} for key, one in batch.items()},
            }, form(people=form(**{key: form(
                same_as=pick(["", *(one for one in before if int(one) < int(key))]), what=pick((_ALIVE, _CROWD, _THING, _DEAD, _PLAYED)), looks=words(60), place=pick(["", *homes.values()]))
                for key in batch})), SortedPeople) or SortedPeople()
            for key, one in batch.items():
                sorted_one = answer.people.get(key) or SortedPerson()
                twin = self._by_title(one.name) or numbered.get(sorted_one.same_as)
                # Two people share a name often enough in a family. Only a name that is part of the other one is the same person, or “a stranger” who has one.
                if twin and twin is not one and self._people.get(twin.name) is twin and (
                        _untitled(one.name) in bare(twin.name) or _untitled(twin.name) in bare(one.name) or bool(_NAMELESS.match(one.name)) != bool(_NAMELESS.match(twin.name))):
                    self._are_one(twin, one)
                    continue
                one.looks, one.what = sorted_one.looks, _DEAD if sorted_one.what not in (_DEAD, _PLAYED) and _LONG_GONE.search(one.role) else sorted_one.what
                if one.what == _THING and _WORKS_FOR_A_LIVING.search(one.role) and not _MONSTROUS.search(one.name + one.role):
                    one.what = _ALIVE
                if one.what in (_ALIVE, _DEAD) and (gone := dead_in_the_book(one.name, self._book, self._people)) is not None:
                    one.what = _DEAD if gone else _ALIVE
                    if not gone:
                        one.looks = "，".join(part for part in re.split("[，,]", one.looks.replace("生前", "")) if not re.search("死|尸|已故|遗体|墓", part))
                one.place = homes.get(find_name(one.place, homes), "") or (sorted_one.place if sorted_one.place in homes else "")
        for one in list(self._people.values()):
            if twin := self._by_trade(one):
                self._are_one(twin, one)
        self._people = {name: one for name, one in self._people.items() if one.what != _PLAYED}

    def _are_one(self, twin: _Person, one: _Person) -> None:
        twin.name = max(one.name, twin.name, key=lambda name: (not _NAMELESS.match(name), _untitled(name) == bare(name) and not _BY_TRADE.fullmatch(name), len(name)))
        twin.wants, twin.wont, twin.place, twin.mentions = [*twin.wants, *one.wants], [*twin.wont, *one.wont], twin.place or one.place, twin.mentions + one.mentions
        self._people = {name: known for name, known in self._people.items() if known is not one}

    def _by_title(self, name: str) -> _Person | None:
        """“伯特总管” when the book has one 伯特·特纳 and no other 伯特. A family name alone could be any of the family."""
        first, known = _untitled(name), []
        for one in self._people.values():
            parts = re.split("[·•・ ]", one.name)
            if one.name == name:
                continue
            if first != bare(name):
                same = bare(parts[0]) == first or len(parts) == 1 and len(first) >= 2 and bare(one.name).startswith(first)
            else:  # 迅 is 灰原迅 to everybody who likes him.
                same = len(first) == 1 and len(parts) == 1 and len(one.name) >= 3 and one.name.endswith(first)
            known += [one] if same else []
        return known[0] if len(known) == 1 else None

    def _by_trade(self, one: _Person) -> _Person | None:
        """“The landlady” of a place where somebody with a name is the landlady."""
        known = [each for each in self._people.values() if each is not one and one.place and each.place == one.place and re.search(f"{re.escape(one.name)}(?!的)", f"{each.role}，{each.looks}") and not _BY_TRADE.fullmatch(each.name)]
        return known[0] if _BY_TRADE.fullmatch(one.name) and len(known) == 1 else None

    def _sort_clues(self, places: list[ChosenPlace], story: Story) -> list[tuple[ClueNote, SortedClue]]:
        homes = {name: place.name for place in places for name in (place.name, *place.includes)}
        names = [place.name for place in places]
        unique: list[ClueNote] = []
        for clue in self._clues:
            twin = next((one for one in unique if same_name(one.title, clue.title) or alike(one.text, clue.text)), None)
            if twin is None:
                unique.append(clue)
            elif len(clue.text) > len(twin.text):
                twin.text = clue.text
        sorted_ones: list[tuple[ClueNote, SortedClue]] = []
        numbered = {str(number): clue for number, clue in enumerate(unique[:MOST_CLUES * 2], 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            before = [*[key for key in numbered if int(key) <= start][-20:], *batch]
            answer = self.ask("scenario_clues", {
                "truth": cut_to(story.truth, 400), "places": names,
                "earlier": {key: numbered[key].title for key in before if key not in batch},
                "clues": {key: {"title": clue.title, "text": cut_to(clue.text, 120), "place": homes.get(find_name(clue.place, homes), "") or clue.place, "how": clue.how}
                          for key, clue in batch.items()},
            }, form(clues=form(**{key: form(
                found_by=pick((_THEY, _NOBODY)), same_as=pick(["", *(one for one in before if int(one) < int(key))]), place=pick(names), important={"type": "boolean"},
                other_place=pick(names), other_way=words(80), if_failed=words(100)) for key in batch})), SortedClues) or SortedClues()
            for key, clue in batch.items():
                one = answer.clues.get(key) or SortedClue()
                known = homes.get(find_name(clue.place, homes), "")
                one.place = known or (one.place if one.place in names else names[0])  # What the book says comes first.
                if one.found_by == _NOBODY or _nobody_finds(clue.text):
                    self._place(one.place).notes.append(clue.text)
                elif not one.same_as and (found := as_found(clue.text)):
                    sorted_ones.append((clue.model_copy(update={"text": found}), one))
        if len(sorted_ones) > MOST_CLUES:
            self._remarks.append(f"线索太多，只留了 {MOST_CLUES} 条，先留重要的。")
            sorted_ones = sorted(sorted_ones, key=lambda pair: not pair[1].important)[:MOST_CLUES]
        return sorted_ones

    def _let_them_talk(self, clues: list[tuple[ClueNote, SortedClue]], story: Story) -> None:
        talkers = [one for one in sorted(self._people.values(), key=lambda one: -one.mentions)[:MOST_PEOPLE] if one.what in ("", _ALIVE, _CROWD)]
        said = what_they_say(self, {one.name: {"who": one.looks or one.role, "place": one.place, "wants": cut_to(joined(one.wants[:2], 120), 120), "hides": cut_to(joined(one.wont[:2], 120), 120)}
                                    for one in talkers}, truth=story.truth, book=self._book,
                             secrets=[story.truth, *(text for one in talkers for text in one.wont)], finds=[clue.text for clue, _ in clues])
        for one in talkers:
            one.tells = said.get(one.name, [])
        if any(said.values()):
            self._remarks.append("人物“有人问就肯说的话”是照着书拟的。开团前看一眼，说多了的删掉。")

    def _choose_endings(self, places: list[ChosenPlace], clues: list[tuple[ClueNote, SortedClue]], story: Story) -> list[ChosenEnding]:
        names, needed = [place.name for place in places], list(dict.fromkeys(clue.title for clue, one in clues if one.important))[:16]
        answer = self.ask("scenario_endings", {
            "truth": story.truth, "endings": [{"title": one.title, "when": cut_to(one.when, 80), "text": cut_to(one.text, 140)} for one in self._endings[:10]],
            "places": names, "clues": needed,
        }, form(endings=list_of(form(
            title=words(24), result=pick(_RESULTS), place=pick(names), deed=words(40), deed_note=words(160),
            needs=list_of(pick(needed or [""]), 2), text=words(500)), MOST_ENDINGS, 2)), ChosenEndings)
        return [one for one in (answer.endings if answer else []) if one.title.strip()]

    # --- the draft -------------------------------------------------------------------------------------------------

    def _draft(self, name: str, story: Story, places: list[ChosenPlace], clues: list[tuple[ClueNote, SortedClue]], endings: list[ChosenEnding]) -> ScenarioAuthoringDraft:
        # “At the manor, its master is waiting for you”: then that is where it begins.
        begins = [place for place in places if re.search(f"{re.escape(place.name)}(?:内|里|中|门口)?[，,]?[^。]{{0,30}}(?:等待|等着|等候|迎接|接待)着?你们", story.hook)]
        if len(begins) == 1:
            places = sorted(places, key=lambda place: place is not begins[0])
        number = {place.name: key for key, place in enumerate(places, 1)}
        homes = {alias: number[place.name] for place in places for alias in (place.name, *place.includes)}
        rows, helped = [], 0
        for key, (clue, one) in enumerate(clues, 1):
            scene, other = number[one.place], number.get(one.other_place)
            how = cut_to(clue.how, 200) or "在这里找一找"
            way = cut_to(one.other_way, 200)
            core = one.important and bool(other and other != scene and way and way != how and one.if_failed.strip())
            helped += core
            rows.append({"key": key, "title": cut_to(clue.title, 60), "text": cut_to(anywhere(clue.text, one.place) if core else clue.text, 600), "core_clue_flag": core, "primary_scene": scene, "primary_method": how,
                         **({"alternate_scene": other, "alternate_method": way, "fail_forward": cut_to(missed(one.if_failed.strip()), 300) or "这里没看出更多，得换个地方打听。"} if core else {})})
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
            inside = [f"{one.name}：{cut_to(next(filter(None, one.seen), ''), 80)}" for one in known[1:] if any(one.seen)]
            scenes.append({"key": key, "title": cut_to(place.name, 60), "summary": cut_to(known[0].seen[0] if known and known[0].seen else "", 500) or f"你们来到了{place.name}。",
                           "objective": cut_to(place.goal, 200) or "看看这里有什么。",
                           "keeper_notes": joined([*(text for one in known for text in one.notes), *inside], 1600),
                           "entry_policy": "open" if key == 1 or place.opens == _FIRST else "keeper", "known_at_start": False})
        people = []
        for person in sorted(self._people.values(), key=lambda one: -one.mentions)[:MOST_PEOPLE]:
            if person.role.startswith(("调查员", "玩家")) or _KIN.fullmatch(person.name):
                continue
            seen, hidden = _public(person.looks or person.role)
            seen = without_name(seen, person.name)
            hidden = person.role if person.looks else hidden
            mask = next((other.name for other in self._people.values() if other is not person and goes_by(
                    person.name, other.name, [person.role, *person.wants, *person.wont], [other.role, *other.wants, *other.wont], self._book)), "")
            about = f"和{mask}是同一个人，眼下用{mask}这个名字。身份揭开以前，别让他以{person.name}的名字出场。" if mask else {_DEAD: "故事开始前就死了。", _THING: "不是人。"}.get(person.what, "") or ("一开始不在场，要等他自己出现或者被找到。" if _MISSING.search(f"{person.role}，{person.looks}") or lost_in_the_book(person.name, self._book) else "")
            people.append({"key": len(people) + 1, "name": cut_to(person.name, 40), "role": cut_to(seen, 120) or "剧本里的人", "motive": joined([about, *person.wants[:2], hidden], 300) or "没读出来，自己补一句。",
                           "tells": "\n".join(person.tells), "boundary": joined(person.wont[:2], 300) or "没有特别要瞒的。", # Whatever is no living person does not stand in the door to be introduced. It comes when the Keeper lets it.
                           "initial_scene": None if about or not seen or not person.what and _MONSTROUS.search(person.name + person.role) else seen_at(person.name, [(scene["key"], scene["summary"]) for scene in scenes]) or homes.get(find_name(person.place, homes) if person.place else "")})
        endings = endings[:MOST_ENDINGS]
        if endings and not any(one.result == "解决了" for one in endings):
            # However dark the module, one of its ends is the best the table can hope for.
            best = next((one for one in endings if one.result == "解决了一半"), None)
            if best:
                best.result = "解决了"
                self._remarks.append(f"剧本里没写圆满的结局，先把“{cut_to(best.title, 30)}”当作最好的一种。")
        outcomes, finished = [], []
        for one in endings:
            deed = cut_to(one.deed, 60)
            if deed and deed not in {row["title"] for row in outcomes}:
                outcomes.append({"key": len(outcomes) + 1, "scene": number.get(one.place, len(places)), "title": deed, "keeper_note": cut_to(one.deed_note, 300) or "有人真的动手去做，才算。"})
            elif not deed or any(row["title"] == deed for row in outcomes):
                continue
            one.title, one.text = (re.sub("守秘人|主持人|\\bKP\\b", "有人", text) for text in (one.title, one.text))  # The Keeper walks into no cave.
            finished.append({"key": len(finished) + 1, "title": cut_to(one.title, 60), "outcome": _RESULTS.get(one.result, "resolved"), "epilogue": cut_to(re.sub("(?:所有|全体)?调查员们?", "你们", one.text), 800) or "故事到这里结束。",
                             "required_outcomes": [outcomes[-1]["key"]],
                             "required_clues": sorted({core_keys[title] for title in one.needs if title in core_keys}) if one.result == "解决了" else []})
        if not finished:
            finished = [{"key": 1, "title": "收场", "outcome": "resolved", "epilogue": "（结局没读出来，自己写几句。）"}]
            self._remarks.append("没读出结局。")
        if helped:
            self._remarks.append(f"{helped} 条核心线索的“另一条路”是 AI 补的，不一定合你的意思。")
        era = next((key for key, label in CAMPAIGN_ERA_LABELS.items() if label == story.era), None)
        made = {"title": cut_to(story.title, 60), "hook": cut_to(story.hook, 800), "keeper_truth": cut_to(story.truth, 2000), "suggested_campaign_era": era,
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


_LONG_GONE = re.compile(r"(?:^|[，,])(?:早?已|[一二三四五六七八九十百两几\d]+年前)?(?:遇害|遇难|去世|死去|身亡)|已故|死者|尸体|死于|世纪(?:的|前|贵族)")  # Not “whose husband died”.
_MISSING = re.compile("(?:^|[，,、。；])(?:(?:已经?|离奇|神秘)*失踪(?!案|者)(?!的?[^，,]{0,4}(?:妹|姐|弟|兄|哥|妻|夫|父|母|儿|友|同学|同事|家属))|下落不明|被绑架|被囚禁|[后已]?牺牲了?自己)")  # Not the sister who looks for him.
_WORKS_FOR_A_LIVING = re.compile("保镖|学生|刑警|警[员察探官]|记者|医生|护士|老板|店主|店员|工人|员工|人员|秘书|司机|教授|职员|经理|导师|讲师|[老教]师|作家|主编|编辑|程序员|工程师|律师|侦探|[探店院校馆船队]长|牧师|神父|演员|歌手|画家|侍者|服务[员生]|[管厨]家?[家师]|商人|村民|房东|军官|士兵")
_NAMELESS = re.compile(r"^(?:那|这|一)?(?:个|名|位)?(?:神秘|陌生|无名|可疑|受伤|年轻|年老|黑衣|蒙面)?的?(?:男子|女子|男人|女人|男孩|女孩|小孩|老人|老头|老妇人?|青年|少年|少女|陌生人|人影|怪人|来客|委托人|凶手)$")
_TITLE = re.compile("(?<=..)(?:总管|医生|大夫|博士|教授|警探|警官|探长|局长|巡官|神父|牧师|修女|院长|馆长|船长|先生|太太|夫人|小姐|女士|老板|经理|会长|编辑|律师|上尉|少校|中士|刑警|警部|[店社校队]长|老师|师傅|主任|护士|阿姨|奶奶|爷爷)$")
_KIN = re.compile("(?:[我你他她]的?)?(?:父亲|母亲|爸爸|妈妈|丈夫|妻子|恋人|爱人|男友|女友|儿子|女儿|哥哥|弟弟|姐姐|妹妹|爷爷|奶奶|朋友|同伴|家人)")  # Whose?
_BY_TRADE = re.compile("老板娘?|店[主长]|房东(?:太太)?|医生|护士|校长|馆长|社长|村长|神父|牧师|管家|司机")


def _untitled(name: str) -> str:
    return _TITLE.sub("", bare(name))


def dead_in_the_book(name: str, book: str, others: Iterable[str] = ()) -> bool | None:
    """Whether the book buries somebody or has them talk, when it says so often enough. A model that sees one page at a time mixes up the late lady and the villain."""
    called = re.escape(_untitled(re.split("[·•・]", name)[0]))
    if len(called) < 2:
        return None
    family = max(name[:2], name[-2:], key=book.count)
    if len(name) >= 4 and re.fullmatch("[\u4e00-\u9fff]+", name) and book.count(family) > 5 * book.count(called) and not any(other != name and family in other for other in others):
        called = f"{family}(?!的|家|夫人|太太)"  # 桐原忠一郎 on the list of persons, and 桐原 ever after.
    gone = len(re.findall(f"(?:已故|过世|去世|死去|亡故|病逝)的?[^，。；\n]{{0,6}}{called}|{called}[^，。；！？\n]{{0,8}}(?:去世|过世|已故|病逝|死后|亡故|遗嘱|葬礼|遗体|尸体|生前|下葬|遗产|遗物|早已死|已经死|已死|的墓|墓穴|坟)", book))
    busy = len(re.findall(f"{called}[^，。；！？\n]{{0,5}}(?:：|说|问|回答|表示|告诉|点头|摇头|微笑|走|会|将|正在|看着|邀请|希望|要求|打算|愿意)", book))
    if gone >= 5 and gone > 1.5 * busy:
        return True
    return False if busy >= 8 and busy >= 4 * gone else None


def lost_in_the_book(name: str, book: str) -> bool:
    """Whether the book keeps saying that somebody is missing. Whoever everybody is looking for does not stand in the hall."""
    called = re.escape(_untitled(re.split("[·•・]", name)[0]))
    return len(called) >= 2 and len(re.findall(
        f"{called}(?:[·•・][^，。；\n]{{1,8}}?)?(?:已经?|突然|神秘|离奇|为什么|怎么|也|就|是[^，。]{{0,6}})*失踪|失踪(?!案|后|前|当|那|了|时)[^，。；！？\n]{{0,8}}{called}", book)) >= 3


def seen_at(name: str, scenes: Iterable[tuple[int, str]]) -> int | None:
    """Where the players read on arriving that this very person sits or stands. Notes about somebody often name some other place of theirs."""
    called = re.escape(re.split("[·•・]", name)[0])
    there = [key for key, seen in scenes if re.search(f"{called}(?:医生|先生|太太|小姐)?(?:正|坐|站|低头|守|紧|跪|靠|蹲|忙|握|迎|拿|端|抱|倒|躺|在)", seen)
             and not re.search(f"(?:远处|听说|传来|谈论|照片|画像|写着|告示|名叫)[^。]{{0,16}}{called}", seen)]
    return there[0] if len(called) >= 2 and len(there) == 1 else None


def goes_by(name: str, other: str, about: Iterable[str], about_other: Iterable[str], book: str) -> bool:
    """Whether ``other`` is only the name ``name`` goes by. The two of them do not stand in one room."""
    real, mask = (f"(?:{re.escape(one)}|{re.escape(re.split('[·•・]', one)[0])})" for one in (name, other))
    false = "(?:化名|假名|假身份|伪装身份|笔名|艺名)"
    called = f"{false}[为是叫“‘\"：: ]*{mask}"
    return any(re.search(f"{real}的{false}", note) for note in about_other) or any(re.search(called, note) for note in about) or bool(
        re.search(f"{mask}[^。；\\n]{{0,8}}是{real}的{false}|{real}[^。；\\n]{{0,8}}{called}", book))


_BY_DICE = re.compile(r"(?:如果|若|假如)?(?:调查员们?)?(?:可以?|能够?)?(?:通过|进行|成功)?(?:一次|一个)?(?:成功的)?[\u4e00-\u9fff/／或、]{0,14}?检定(?:成功)?(?:后|的话|时)?[，,]?(?:则|就)?(?:可以?|能够?|会)?(?:得知|发现|听出|看出|知道|注意到|意识到)?[：:，,]?")
_THEY_SEE = re.compile(r"(?:^|(?<=[，。；]))调查员们?(?:可以?|能够?|会|将)?(?:得知|发现|看到|看见|听到|听见|注意到|了解到|知道|意识到)?(?:了(?=[一几个些两三本张封把件]))?[：:，]?")


_IF_THEY = re.compile(r"(?:如果|若|当|假如)[^，。]{0,4}调查员[^，。]*，")
_FOR_KEEPERS = re.compile(r"守秘人|主持人|需(?:要)?判断是否|玩家(?:们)?(?:有机会|可以?|需|若|如果)|\bKP\b|\d+ ?(?:MP|HP|SAN)(?![A-Za-z])")
_IN_NUMBERS = re.compile(r"[，,；;]?[^，,；;。！？]*(?:\d[dD]\d|理智值|奖励骰|惩罚骰|\b(?:SAN|[Ss]an ?[Cc]heck)\b|技能(?:值)?[为是]? ?[+＋]? ?\d{2})[^，,；;。！？]*")


_THERE_IS = re.compile(r"([中里上下内旁边])，?调查员们?(?:可以?|能够?|会)?(?:发现|看到|看见|找到)(?:到)?了?(?![，。：])")
_GIVES_AWAY = re.compile(
    "怪物|凶手|真相|幕后|实为|其实|实际上|真正的?身份|假扮|伪装|冒充|替换|附身|几天后|日后|随后|将会|会被|之后会|即将|曾经?在?这里|调查员(?:需|可|应|若|如果)|检定|侦查目光|或许能|线索|证据|秘密|阴谋|你们[^，。]{0,12}(?:发现|找到|摸到|搜到|搜出|翻出)(?!自己)|失踪的真")


def in_plain_sight(text: str, never: Sequence[str] = ()) -> str:
    """What anybody sees on walking in. Sentences that say what it means are left to the Keeper."""
    kept = [part for part in sentences(tidy(text)) if not _GIVES_AWAY.search(part) and not re.match("若(?!干|隐)|如果|假如|要是", part) and not any(name in part for name in never)]
    return re.sub("(?:所有|全体)?调查员们?", "你们", "".join(kept)).strip()


def as_found(text: str) -> str:
    """What is found, the way it can be told at the table: no “a successful Spot Hidden reveals”, nothing about what the Keeper should do if."""
    text = re.sub(r"[（(]?(?:线索|资料|附录) ?[A-Z]{1,4}\d{0,3}(?![A-Za-z])[）)]?[：:]?", "", text)  # “Clue L13” is on the Keeper's list and not on the machine.
    text = re.sub(r"(?:若|如果)?掷出 ?\d+[，,：: ]*|[，,]? ?[+＋]\d+(?=[。；]|$)", "", re.sub(r"^[^，。—]{1,12} ?— ?[（(]([^（）()]{6,})[）)]", r"\1", text))
    parts = [_IN_NUMBERS.sub("", part).lstrip("，,；;") for part in sentences(tidy(text)) if not _FOR_KEEPERS.search(part)]
    parts = [re.sub("(?:你们|调查员们?)?(?:有)?可能(?:会)?(?=听到|听见|看到|看见|发现|闻到)", "", part) for part in parts]
    made = "".join(_THEY_SEE.sub("", _THERE_IS.sub(r"\1有", _BY_DICE.sub("", _IF_THEY.sub("", part)))) for part in parts if len(part) > 1)
    made = "".join(part for part in sentences(re.sub("[，、；：]+(?=[。！？])", "", made)) if len(bare(part)) > 3)  # What is left of “医学检定。”
    return re.sub("(?:所有|全体)?调查员们?", "你们", made).strip(" ，；：")


def _public(role: str) -> tuple[str, str]:
    """What anybody can see of a person, and what the book lets slip about them in the same breath."""
    pieces = [piece.strip() for piece in re.split("[，,；;。]", role) if piece.strip()]
    secret = [piece for piece in pieces if _SECRET.search(piece)]
    seen = [piece for piece in pieces if piece not in secret and "调查员" not in piece and "玩家" not in piece]
    if not seen:  # “被囚禁并改造的十四岁修女” is still a nun of fourteen.
        seen = [rest for piece in secret if len(rest := piece.rpartition("的")[2]) >= 2 and rest != piece and not _SECRET.search(rest)]
    kept = [piece for number, piece in enumerate(seen) if not number or len("，".join(seen[:number + 1])) <= 40]
    return "，".join(kept), "，".join([*secret, *seen[len(kept):]])


def anywhere(text: str, place: str) -> str:
    """“书店角落的《无名书》页边有笔记” has to read well in the second place it can turn up in, too."""
    if (found := re.match("(?:在)?([^，。：；《》“”]{2,12}?)的(?=[^，。]{4})", text)) and runs(found[1], size=2) & runs(place, size=2):
        return text[found.end():]
    return text


def without_name(seen: str, name: str) -> str:
    """The name has just been said: “这里有个人：灯守，灯守，满脸疲惫”, “柚木千鹤，饭店翻译柚木千鹤”. “犬饲千寻” stays whole."""
    called = re.escape(name)
    seen = re.sub(rf"(^|[，,]){called}(?=[，,]|$)", "", seen).strip("，,") or seen
    if len(name) < 3 or re.search("房东|[店老]板|先生|太太|[阿婆爷叔姨嫂]$", name):
        return re.sub(rf"(?<=.[岁的师员长士家]){called}(?=[，,]|$)", "", seen)
    return re.sub(rf"(?<=[一-龥 \d][一-龥])(?<![叫是名为姓号称和与跟找像若]){called}(?=[，,]|$)", "", seen)


_CARRIED = re.compile("书(?!房)|账本|本子|抄本|[一这那]本(?!质)|信(?:件|纸|中|里|上|封)|[封来写的]信(?!徒)|[剪日海]报|报[纸告道]|日记|日志|笔记|手稿|纸|卡片|档案|记录|文件|照片|录音|画|碑|刻|写|印|地图|图[纸案]|告诉|说|讲|承认|提到|口供|证词|传闻|传说")
_LORE = re.compile("本质|化身|真身|第二人格|真实身份|幕后|旧日支配者|外神|实为|奈亚拉托提普|克苏鲁|犹格|莎布|哈斯塔")


def _nobody_finds(text: str) -> bool:
    """The truth itself, without anybody who says it or anything it is written on. Or the Keeper's own timetable."""
    return bool(_LORE.search(text)) and not _CARRIED.search(text) or len(re.findall(r"\d+ ?月 ?\d+ ?日", text)) >= 3 and "调查员" in text


_MONSTROUS = re.compile("怪物|怪兽|生物|触手|触须|幽灵|鬼魂|亡灵|尸体|神话|已故|死者|溺亡|被吃|机械造物|人形")


_SECRET = re.compile("污染|感染|惨叫|不敢面对|暗示|活化|头颅|保持不死|引导|蛊惑|同党|共生|自愿|掩盖|恐惧|谣言|孢|祭品|献祭|牺牲|[是都]编的|骗子|假的|冒牌|扮成|扮作|异化|招安|炼制|提取|尸体|进化|肢解|活化|曾为|曾经|盲信|憎恨|害死|负罪|罪恶感|幕后|真身|真凶|凶手|真实身份|实为|其实|伪装|冒充|化名|化身|黑手|教团|邪教|教徒|信徒|崇拜|怪物|被[^，]{0,8}(?:附身|替换|侵蚀|囚禁|改造|误认|吃|选中|招安|收买)|误认|意图|企图|试图|计划|知道.{0,12}(?:秘密|真相|弱点)|知晓|推手|打字机受害者|已故|已解体|死者|主谋|叛徒|卧底|间谍|第二人格|体内|浓度|偷(?!懒)|盗|窃|残害|杀(?:害|人|死)|谋杀|吞噬|异变|变异|机械化|疑似|受害者|实际|自称|曾[是犯获经被因]|现受|惊讶|并未|徘徊")
