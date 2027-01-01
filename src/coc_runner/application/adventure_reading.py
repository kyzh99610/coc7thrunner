"""A D&D adventure somebody already has, turned into scenes, checks and fights for the table.

The model takes the notes. Every number comes from the open rules: foes borrow an entry of the bestiary, and there are
never more of them than four heroes of that level can hope to stand against.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
import re
from typing import Any

from pydantic import Field

from coc_runner.application.auto_table_words import sentences
from coc_runner.application.local_llm_service import LocalTurnDraftUnavailable
from coc_runner.application.reading_notes import (
    NotedPlace, Notes, Reader, Views, alike, bare, cut_to, find_name, first_look, form, joined, list_of, made_up, missed, opening, pick, same_name, what_they_say, words, worth_noting,
)
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.models import Adventure, Ending, Exit, FoeGroup, FoeKind, Person, Reward, Scene, SceneCheck
from coc_runner.dnd.rules import SKILLS, how_hard

MOST_PLACES, MOST_FINDS, MOST_PER_PLACE, MOST_PEOPLE, MOST_KINDS = 16, 60, 8, 24, 24
_AT_ONCE = 6
_NO_ROLL, _NO_FOE = "不用掷", "不是敌人"
_SKILLS = {name: key for key, (name, _) in SKILLS.items()}
_HARD = {"容易": 10, "普通": 13, "困难": 15}
_LOOKS, _ASKS = re.compile("搜|翻|找|检查|查看|辨认|研究|拆"), re.compile("说服|劝|谈|讨价|安抚|求")
_PARTY = 4
_AT_THE_TABLE = re.compile(r"检定|豁免|投掷|掷骰|骰子|卡片|玩家|地下城主|(?<![A-Za-z])(?:DM(?![A-Za-z])|(?:DC|dc|[dD]) ?\d)|\d[dD]\d")
_ROLLED_FOR = re.compile("随机(?:决定|选|确定|安排)|[投掷骰].{0,10}(?:决定|确定)")  # “Roll a d8 for which barrel it is.”
_COINS = {"gp": ("金币", 100), "sp": ("银币", 10), "cp": ("铜币", 1), "ep": ("银金币", 50), "pp": ("铂金币", 1000)}
_FURNITURE = re.compile("(?:空|旧|破|简易|木|石)*(?:家具|桌子?|椅子?|长椅|床|柜子?|架子?)")
_MANY_OF = re.compile("药水|药剂|卷轴|箭|宝石|珠宝|口粮|火把|绳|圣水|油")


class FindNote(Notes):
    title: str = ""
    text: str = ""
    place: str = ""
    how: str = ""
    skill: str = ""
    dc: int = 0


class PersonNote(Notes):
    name: str = ""
    role: str = ""
    wants: str = ""
    place: str = ""


class FoeNote(Notes):
    name: str = ""
    count: int = 1
    place: str = ""
    somewhere: bool = False  # The book did not say where, or said “G8”.


class LootNote(Notes):
    what: str = ""
    gold: int = 0
    place: str = ""
    where: str = ""


class WayNote(Notes):
    start: str = Field(default="", alias="from")
    to: str = ""
    how: str = ""


class EndingNote(Notes):
    title: str = ""
    text: str = ""


class PlaceNote(Notes):
    name: str = ""
    seen: str = ""
    notes: str = ""


class PartNotes(Notes):
    truth: str = ""
    opening: str = ""
    levels: str = ""
    places: list[PlaceNote] = Field(default_factory=list)
    finds: list[FindNote] = Field(default_factory=list)
    people: list[PersonNote] = Field(default_factory=list)
    foes: list[FoeNote] = Field(default_factory=list)
    loot: list[LootNote] = Field(default_factory=list)
    ways: list[WayNote] = Field(default_factory=list)
    endings: list[EndingNote] = Field(default_factory=list)


class ChosenPlace(Notes):
    name: str = ""
    includes: list[str] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)


class ChosenPlaces(Notes):
    places: list[ChosenPlace] = Field(default_factory=list)


class Story(Notes):
    title: str = ""
    hook: str = ""
    truth: str = ""
    from_level: int = 1
    to_level: int = 1


class SortedFind(Notes):
    same_as: str = ""
    when: str = ""
    skill: str = ""
    how_hard: str = "普通"
    passed: str = ""
    failed: str = ""


class SortedFinds(Notes):
    finds: dict[str, SortedFind] = Field(default_factory=dict)


class SortedFoe(Notes):
    kind: str = ""
    boss: bool = False


class SortedFoes(Notes):
    foes: dict[str, SortedFoe] = Field(default_factory=dict)


class Endings(Notes):
    endings: list[EndingNote] = Field(default_factory=list)


@dataclass(slots=True)
class AdventureRead:
    """What came out of the file."""

    adventure: Adventure
    remarks: list[str] = field(default_factory=list)


def _number(most: int) -> dict[str, Any]:
    return {"type": "integer", "minimum": 0, "maximum": most}


_PART_FORM = form(
    truth=words(300), opening=words(400), levels=words(12),
    places=list_of(form(name=words(24), seen=words(240), notes=words(300)), 5),
    finds=list_of(form(title=words(24), text=words(240), place=words(24), how=words(60), skill=pick((_NO_ROLL, *_SKILLS)), dc=_number(30)), 7),
    people=list_of(form(name=words(24), role=words(60), wants=words(120), place=words(24)), 5),
    foes=list_of(form(name=words(20), count=_number(30), place=words(24)), 5),
    loot=list_of(form(what=words(60), gold=_number(50000), place=words(24), where=words(40)), 4),
    ways=list_of(form(**{"from": words(24), "to": words(24), "how": words(40)}), 5),
    endings=list_of(form(title=words(24), text=words(400)), 3),
)


@dataclass(slots=True)
class AdventureReader(Reader):
    _places: dict[str, NotedPlace] = field(default_factory=dict)
    _people: dict[str, PersonNote] = field(default_factory=dict)
    _finds: list[FindNote] = field(default_factory=list)
    _foes: list[FoeNote] = field(default_factory=list)
    _loot: list[LootNote] = field(default_factory=list)
    _ways: list[WayNote] = field(default_factory=list)
    _endings: list[EndingNote] = field(default_factory=list)
    _truths: list[tuple[str, str]] = field(default_factory=list)
    _openings: list[str] = field(default_factory=list)
    _levels: list[str] = field(default_factory=list)
    _remarks: list[str] = field(default_factory=list)
    _book: str = ""

    def read(self, pieces: Sequence[str], name: str = "") -> AdventureRead:
        steps, lost, self._book = len(pieces) + 7, 0, "\n".join(pieces)
        for number, piece in enumerate(pieces):
            self.tell(number, steps, f"在读第 {number + 1} 段，一共 {len(pieces)} 段")
            lost += not self._take_notes(piece)
        if lost:
            self._remarks.append(f"有 {lost} 段没读懂，跳过去了。对照原文看看少了什么。")
        if not self._places:
            raise LocalTurnDraftUnavailable("从这个文件里没读出能去的地方。它可能不是冒险，或者模型太小。换一个大些的模型再试。")
        self.tell(len(pieces), steps, "在理地点")
        places = self._choose_places()
        homes = {one: place.name for place in places for one in (place.name, *place.includes)}
        nearest = places[0].name
        for name in self._places:  # What was left out is played in the place before it, not forgotten.
            nearest = homes.setdefault(name, nearest)
        self.tell(len(pieces) + 1, steps, "在写开场")
        story = self._tell_story(pieces[0][:600], name)
        self.tell(len(pieces) + 2, steps, "在写一进门看见什么")
        self._look_around(places, story)
        self.tell(len(pieces) + 3, steps, "在理要查的事")
        checks = self._sort_finds(homes, story)
        self.tell(len(pieces) + 4, steps, "在找怪物的数据")
        fights, kinds = self._sort_foes(homes)
        self.tell(len(pieces) + 5, steps, "在理结局")
        endings = self._choose_endings(places[-1].name, story)
        self.tell(len(pieces) + 6, steps, "在写人物肯说的话")
        says = self._let_them_talk(story, [check for known in checks.values() for check in known])
        return AdventureRead(self._adventure(story, places, homes, checks, fights, kinds, endings, says), self._remarks)

    # --- reading ---------------------------------------------------------------------------------------------------

    def _take_notes(self, piece: str, again: bool = True) -> bool:
        notes = self.ask("adventure_part", {
            "known_places": [one.name for one in sorted(self._places.values(), key=lambda one: -one.mentions)[:24]], "known_people": list(self._people)[:24], "text": piece,
        }, _PART_FORM, PartNotes)
        if notes is None:
            lines = piece.splitlines()
            half = len(lines) // 2
            return bool(again and half) and all([self._take_notes("\n".join(lines[:half]), False), self._take_notes("\n".join(lines[half:]), False)])
        for place in notes.places:
            place.name = _numbered(place.name)
            if bare(place.name):
                known = self._place(place.name)
                known.seen.append(place.seen)
                known.notes.append(place.notes)
        for person in notes.people:
            if bare(person.name) and not re.search("角色们|玩家|冒险者", person.name):
                met = self._people.setdefault(find_name(person.name, self._people) or person.name, person)
                met.role, met.wants, met.place = met.role or person.role, met.wants or person.wants, met.place or person.place
        # Whatever is said to be in “E5” or nowhere at all is in the place this page was about.
        about = next((known for one in reversed(notes.places) if (known := find_name(one.name, self._places))), "") or next(reversed(self._places), "")
        for thing in (*notes.finds, *notes.foes, *notes.loot):
            known_place = find_name(_numbered(thing.place), self._places)
            thing.place = known_place or about
            if isinstance(thing, FoeNote):
                thing.somewhere = not known_place
        self._finds += [one for one in notes.finds if one.title.strip() and one.text.strip() and not made_up(one.text, piece)]
        self._foes += [one for one in notes.foes if bare(one.name) and one.count]
        self._loot += [one for one in notes.loot if (one.what.strip() or one.gold) and (not one.gold or str(one.gold) in re.sub(r"[,，\s]", "", piece))]
        self._ways += [one for one in notes.ways if bare(one.start) and bare(one.to)]
        self._endings += [one for one in notes.endings if one.title.strip() and one.text.strip()]
        self._truths.append((notes.truth, piece))
        self._openings.append(notes.opening)
        self._levels += [notes.levels] if re.search(r"\d", notes.levels) else []
        return True

    def _place(self, name: str) -> NotedPlace:
        known = self._places.setdefault(find_name(name, self._places) or name, NotedPlace(name))
        known.mentions += 1
        return known

    # --- sorting ---------------------------------------------------------------------------------------------------

    def _choose_places(self) -> list[ChosenPlace]:
        busy = Counter(find_name(one.place, self._places) for one in (*self._finds, *self._foes, *self._loot))
        names = sorted(self._places, key=lambda name: -(busy[name] * 2 + self._places[name].mentions))[:40]
        names = [name for name in self._places if name in names]  # In the order of the book again.
        ways = [(start, to, one.how) for one in self._ways if (start := find_name(one.start, names)) and (to := find_name(one.to, names)) and start != to]
        answer = self.ask("adventure_places", {
            "places": [{"name": name, "to_do": busy[name], "seen": cut_to(next(filter(None, self._places[name].seen), ""), 50)} for name in names],
            "ways": [{"from": start, "to": to} for start, to, _ in dict.fromkeys(ways)][:40],
        }, form(places=list_of(form(name=pick(names), includes=list_of(pick(names), 10), next=list_of(pick(names), 4)), MOST_PLACES, min(2, len(names)))), ChosenPlaces)
        chosen: list[ChosenPlace] = []
        for place in answer.places if answer else []:
            if place.name in self._places and place.name not in {name for one in chosen for name in (one.name, *one.includes)}:
                chosen.append(place)
        taken = {name for one in chosen for name in (one.name, *one.includes)}
        for name in sorted(names, key=lambda name: -busy[name]):  # A place with a lot to do was not meant to be forgotten.
            if name not in taken and (busy[name] >= 3 or not chosen) and len(chosen) < MOST_PLACES:
                chosen.insert(max(len(chosen) - 1, 0), ChosenPlace(name=name))
        kept = {one.name for one in chosen}
        for place in chosen:
            place.includes = [name for name in place.includes if name in self._places and name not in kept]
        homes = {one: place.name for place in chosen for one in (place.name, *place.includes)}
        for place in chosen:
            written = [homes[to] for start, to, _ in ways if homes.get(start) == place.name and to in homes]
            place.next = [name for name in dict.fromkeys([*written, *(homes.get(name, "") for name in place.next)]) if name and name != place.name][:5]
        self._connect(chosen)
        return chosen

    def _connect(self, places: list[ChosenPlace]) -> None:
        """Every place can be reached, in the order of the book where the book does not say how."""
        by_name = {one.name: one for one in places}
        while True:
            seen, queue = {places[0].name}, [places[0]]
            while queue:
                for name in queue.pop().next:
                    if name not in seen:
                        seen.add(name)
                        queue.append(by_name[name])
            cut_off = next((number for number, one in enumerate(places) if one.name not in seen), None)
            if cut_off is None:
                return
            places[cut_off - 1].next.append(places[cut_off].name)

    def _tell_story(self, beginning: str, name: str) -> Story:
        from_the_book = max(self._truths, key=lambda one: len(one[0]), default=("", ""))[1]
        level = {"type": "integer", "minimum": 1, "maximum": 20}
        story = self.ask("adventure_story", {
            "file_name": name, "first_lines": beginning[:300], "levels": self._levels[:4], "openings": joined(self._openings, 500),
            "truths": joined((truth for truth, _ in self._truths), 900), "from_the_book": from_the_book,
        }, form(title=words(40), hook=words(500), truth=words(1000), from_level=level, to_level=level), Story) or Story()
        story.title = story.title.strip(" 《》") or re.sub(r"\.\w+$", "", name) or "读进来的冒险"
        story.hook = opening(story.hook)
        story.hook = story.hook or cut_to(next(filter(None, self._openings), ""), 500) or "（开场白没读出来，自己写几句。）"
        story.truth = story.truth.strip() or joined((truth for truth, _ in self._truths), 1500)
        story.to_level = max(story.from_level, story.to_level)
        return story

    def _look_around(self, places: list[ChosenPlace], story: Story) -> None:
        """What is read out on entering. The book tells it to the Dungeon Master, secret doors and ambushes and all."""
        numbered = {str(number): self._places[place.name] for number, place in enumerate(places, 1)}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            answer = self.ask("adventure_views", {
                "truth": cut_to(story.truth, 300), "places": {key: {"name": one.name, "seen": joined(one.seen[:4], 300), "notes": joined(one.notes[:2], 160)} for key, one in batch.items()},
            }, form(views=form(**{key: words(180) for key in batch})), Views)
            for key, one in batch.items():
                looks = [at_first_sight(text) for text in ((answer.views.get(key, "") if answer else ""), first_look(one.seen))]
                one.seen = [next((text for text in looks if len(text) >= 12), ""), *one.seen[1:]]

    def _sort_finds(self, homes: dict[str, str], story: Story) -> dict[str, list[SceneCheck]]:
        unique: list[FindNote] = []
        for one in self._finds:
            if find_name(one.place, homes) and not _ROLLED_FOR.search(f"{one.how}。{one.text}") and not any(same_name(one.title, old.title) or alike(one.text, old.text) for old in unique):
                unique.append(one)
        numbered = {str(number): one for number, one in enumerate(unique[:MOST_FINDS], 1)}
        made: dict[str, list[SceneCheck]] = {}
        for start in range(0, len(numbered), _AT_ONCE):
            batch = dict(list(numbered.items())[start:start + _AT_ONCE])
            answer = self.ask("adventure_finds", {
                "truth": cut_to(story.truth, 300),
                "finds": {key: {"title": one.title, "text": one.text, "place": homes[find_name(one.place, homes)], "how": one.how, "skill": one.skill} for key, one in batch.items()},
            }, form(finds=form(**{key: form(
                same_as=pick(["", *(one for one in batch if int(one) < int(key))]), when=words(40), skill=pick((_NO_ROLL, *_SKILLS)), how_hard=pick(_HARD), passed=words(200), failed=words(100))
                for key in batch})), SortedFinds) or SortedFinds()
            for key, note in batch.items():
                one, place = answer.finds.get(key) or SortedFind(), homes[find_name(note.place, homes)]
                if one.same_as or len(made.setdefault(place, [])) >= MOST_PER_PLACE:
                    continue
                # What the book asks a roll for comes first. Searching and talking somebody round is never for nothing either.
                skill = next((name for name in (note.skill, one.skill) if name in _SKILLS), "") or (
                    "调查" if _LOOKS.search(f"{note.how}{one.when}") else "游说" if _ASKS.search(f"{note.how}{one.when}") else "")
                passed = told(one.passed.strip()) or told(note.text) or plain(note.text)
                made[place].append(SceneCheck(
                    what=_SKILLS.get(skill, "perception"), when=cut_to(re.sub("(?:的时候|时)$", "", plain(next((said for said in (one.when, note.how) if said.strip() and not _AT_THE_TABLE.search(said)), note.title))), 60), passed=passed,
                    dc=(note.dc if 5 <= note.dc <= 25 else _HARD.get(one.how_hard, 13)) if skill else 5,
                    failed=(told(missed(one.failed.strip())) or "这一下没看出什么。") if skill else passed))  # What anybody would notice is never missed.
        return made

    def _sort_foes(self, homes: dict[str, str]) -> tuple[dict[str, dict[str, int]], dict[str, FoeKind]]:
        """How many of whom in which place, and whose numbers they borrow."""
        fights: dict[str, dict[str, int]] = {}
        front = homes.get(next(iter(self._places), ""), "")

        def only_mentioned(one: FoeNote, place: str) -> bool:
            """The first pages tell of the beast that waits further in. It does not stand on the doorstep as well."""
            return (one.somewhere or one.count == 1 and place == front) and any(
                not other.somewhere and other is not one and same_name(one.name, other.name) and homes.get(find_name(other.place, homes), "") not in {"", place} for other in self._foes)
        for one in self._foes:
            if (place := homes.get(find_name(one.place, homes), "")) and not only_mentioned(one, place):
                here = fights.setdefault(place, {})
                name = find_name(one.name, [known for group in fights.values() for known in group]) or one.name
                here[name] = max(here.get(name, 0), one.count)
        named = list(dict.fromkeys(name for group in fights.values() for name in group))[:MOST_KINDS]
        kinds = {name: BESTIARY[name] for name in named if name in BESTIARY}
        unknown = {str(number): name for number, name in enumerate((name for name in named if name not in kinds), 1)}
        for start in range(0, len(unknown), 8):
            batch = dict(list(unknown.items())[start:start + 8])
            where = {name: next(place for place, group in fights.items() if name in group) for name in batch.values()}
            answer = self.ask("adventure_foes", {"foes": {key: {"name": name, "place": where[name], "count": fights[where[name]][name]} for key, name in batch.items()}, "kinds": "、".join(BESTIARY)},
                              form(foes=form(**{key: form(kind=pick((_NO_FOE, *BESTIARY)), boss={"type": "boolean"}) for key in batch})), SortedFoes) or SortedFoes()
            beasts = {key: name for key, name in batch.items() if (answer.foes.get(key) or SortedFoe()).kind == _NO_FOE and not _MORTALS.search(name) and not find_name(name, self._people)}
            if beasts:  # The book has them fight. Nothing that looks like them in the list is no reason to let them vanish.
                again = self.ask("adventure_foes", {"foes": {key: {"name": name, "place": where[name], "count": fights[where[name]][name]} for key, name in beasts.items()}, "kinds": "、".join(BESTIARY)},
                                 form(foes=form(**{key: form(kind=pick(BESTIARY), boss={"type": "boolean"}) for key in beasts})), SortedFoes)
                answer.foes.update(again.foes if again else {})
            for key, name in batch.items():
                if like := BESTIARY.get((answer.foes.get(key) or SortedFoe()).kind):
                    kinds[name] = like.model_copy(update={"name": name[:40], "note": f"借“{like.name}”的数据。{like.note}"})
        if borrowed := [f"{name}（{next(like.name for like in BESTIARY.values() if like.attacks == kind.attacks)}）" for name, kind in kinds.items() if name not in BESTIARY]:
            self._remarks.append(f"有些敌人书里的数据带不过来，先借了像的：{'、'.join(borrowed[:8])}。不合适就在剧本里换。")
        return {place: {name: count for name, count in group.items() if name in kinds} for place, group in fights.items()}, kinds

    def _choose_endings(self, last: str, story: Story) -> list[EndingNote]:
        answer = self.ask("adventure_endings", {
            "truth": story.truth, "last_place": last, "endings": [{"title": one.title, "text": cut_to(one.text, 160)} for one in self._endings[:10]],
        }, form(endings=list_of(form(title=words(28), text=words(500)), 4, 2)), Endings)
        return [one for one in (answer.endings if answer else self._endings[:4]) if one.title.strip() and one.text.strip()]

    # --- the adventure ---------------------------------------------------------------------------------------------

    def _let_them_talk(self, story: Story, checks: list[SceneCheck]) -> dict[str, list[str]]:
        talkers = {one.name: {"who": cut_to(one.role, 120), "place": one.place, "wants": cut_to(joined(worth_noting(one.wants), 120), 120)} for one in list(self._people.values())[:MOST_PEOPLE]}
        said = what_they_say(self, talkers, truth=story.truth, book=self._book, secrets=[story.truth, *(truth for truth, _ in self._truths)], finds=[one.passed for one in checks if one.passed])
        if any(said.values()):
            self._remarks.append("人物“有人问就肯说的话”是照着书拟的。开团前看一眼，说多了的去掉。")
        return said

    def _adventure(self, story: Story, places: list[ChosenPlace], homes: dict[str, str], checks: dict[str, list[SceneCheck]], fights: dict[str, dict[str, int]],
                   kinds: dict[str, FoeKind], endings: list[EndingNote], says: Mapping[str, list[str]]) -> Adventure:
        ids = {place.name: f"scene-{number}" for number, place in enumerate(places, 1)}
        how = {(homes.get(find_name(one.start, homes), ""), homes.get(find_name(one.to, homes), "")): one.how for one in self._ways}
        scenes, grim = [], []
        for number, place in enumerate(places):
            known = [self._places[name] for name in (place.name, *place.includes)]
            level = story.from_level + number * (story.to_level - story.from_level) // max(1, len(places) - 1)
            group, hard = fitting([(kinds[name], count) for name, count in fights.get(place.name, {}).items()], level)
            grim += [place.name] if hard else []
            inside = [f"{one.name}：{cut_to(next(filter(None, one.seen), ''), 80)}" for one in known[1:] if any(one.seen)]
            rewards = [_reward(one) for one in self._loot if homes.get(find_name(one.place, homes)) == place.name]
            scenes.append(Scene(
                scene_id=ids[place.name], title=place.name[:40], read_aloud=cut_to(known[0].seen[0], 500) or f"你们来到了{place.name}。",
                notes=joined([*(text for one in known for text in one.notes), *inside], 1600), checks=checks.get(place.name, []), foes=group,
                fight_note="照书上的写法，这一场四个人很难硬打。让他们有机会绕开、谈一谈，或者跑。" if hard else "", meant_for=level if group and story.to_level > story.from_level else 0,
                rewards=_once(rewards)[:12], exits=[Exit(to=ids[name], how=cut_to(how.get((place.name, name), ""), 60)) for name in place.next if name in ids]))
        _one_of_each(scenes)
        if grim:
            self._remarks.append(f"很凶的一场：{'、'.join(grim[:5])}。开团前想好退路。")
        quiet = [one.title for one in scenes if not one.checks and not one.foes and not one.rewards]
        if quiet:
            self._remarks.append(f"这些地方没读出能做的事：{'、'.join(quiet[:6])}。补一两样，或者删掉。")
        people = [Person(name=one.name[:40], about=joined([one.role, *worth_noting(one.wants), f"常在{one.place}" if one.place else ""], 300), tells=says.get(one.name, [])) for one in list(self._people.values())[:MOST_PEOPLE]]
        used = {group.kind for scene in scenes for group in scene.foes}
        return Adventure(
            title=story.title[:40], hook=cut_to(plain(story.hook), 800), notes=cut_to(story.truth, 2000), start_level=story.from_level,
            levels=f"{story.from_level} 级" if story.to_level == story.from_level else f"{story.from_level} 到 {story.to_level} 级",
            people=people, foe_kinds=[kind for name, kind in kinds.items() if name not in BESTIARY and kind.name in used], scenes=scenes,
            endings=[Ending(title=plain(one.title.strip())[:40] or "收场", text=cut_to(plain(re.sub("角色们|冒险者们", "你们", one.text)), 800)) for one in endings])


def fitting(foes: Sequence[tuple[FoeKind, int]], level: int) -> tuple[list[FoeGroup], bool]:
    """As many as the book says, or as many as four heroes of this level can stand against. True if even one of each is too much."""
    many = [[kind, count] for kind, count in foes]

    def danger() -> str:
        return how_hard(sum(kind.xp * count for kind, count in many), [level] * _PARTY)
    while crowd := [one for one in many if one[1] > 1]:
        if sum(count for _, count in many) > 2 * _PARTY:  # Whatever they are worth, so many get too many turns.
            max(crowd, key=lambda one: one[1])[1] -= 1
        elif danger() in ("很危险", "几乎打不过"):
            max(crowd, key=lambda one: one[0].xp * one[1])[1] -= 1
        else:
            break
    return ([FoeGroup(kind=kind.name, base=1, per_hero=0) if count == 1 else FoeGroup(kind=kind.name, base=0, per_hero=round(count / _PARTY, 2)) for kind, count in many],
            danger() == "几乎打不过")


_MORTALS = re.compile("[人民士工师童孩妇]$|村民|居民|天气|陷阱|机关|风暴|雪崩")
_HIDDEN = re.compile("[密暗秘]门|密道|暗道|暗格|陷阱|机关|埋伏|潜伏|伏击|伪装|假扮|冒充|变为人|化作人|躲藏|隐藏|藏着|藏有|隐形")
_FOR_THE_MASTER = re.compile("角色|队伍|玩家|冒险者|帮手|检定|豁免|难度|困难地形|回合|战斗|DC|如果|你们[^，。]{0,12}(?:发现|找到|摸到|搜到|搜出|翻出)(?!自己)|特征与|其实|实际上|真正")


def at_first_sight(text: str) -> str:
    """What anybody sees on walking in. A hidden door that is read out is not hidden."""
    kept = []
    for sentence in sentences(" ".join(text.split())):
        if not _FOR_THE_MASTER.search(sentence):
            parts = [part for part in re.findall("[^，；]+[，；]?", sentence) if not _HIDDEN.search(part)]
            kept.append(re.sub("[，；]$", "。", "".join(parts)) if sum(map(len, parts)) >= 6 else "")
    return plain("".join(kept))


def _numbered(name: str) -> str:
    """“E5.圣坛” is the shrine."""
    return re.sub(r"^[A-Z]{1,2}\d{1,3}[a-z]?[.．、：: ]*(?=.{2})", "", name.strip())


_ON_THE_MAP = r"(?<![A-Za-z0-9掷投])(?<![掷投] )[A-Z]{1,2}\d{1,3}[a-z]?(?![A-Za-z0-9])"


def plain(text: str) -> str:
    """The players have no map with “B6” on it."""
    text = re.sub(rf" ?{_ON_THE_MAP} ?(?:到|至|和|、|-|–) ?{_ON_THE_MAP} ?的?(?:区域|房间)?", "这一带", text)
    text = re.sub(rf" ?{_ON_THE_MAP} ?号?区(?!域) ?", "那边", text)
    text = re.sub(rf"在 ?{_ON_THE_MAP} ?号?(?:区域?|房间)?(?=[，。；！？]|$)", "在那里", text)
    return re.sub(rf"[（(]{_ON_THE_MAP}(?: ?号?(?:区域?|房间))?[）)]| ?{_ON_THE_MAP} ?(?:号?(?:区域|房间)的?)? ?", "", text).strip()


def told(text: str) -> str:
    """What is said to the players, without the dice and the handouts in it."""
    kept = []
    for sentence in sentences(text):
        parts, gone = [], False
        for part in re.findall("[^，；]+[，；]?", sentence):
            gone = bool(_AT_THE_TABLE.search(part) or gone and re.match("还是|或者?|以及|并且?", part))  # “…, or by magic” goes with what it was the other half of.
            parts += [] if gone else [part]
        if parts:
            kept.append(re.sub("[，；。！？]$", "", "".join(parts)) + (sentence[-1] if sentence[-1] in "。！？" else ""))
    return re.sub("([，；])[，；]+", r"\1", plain(re.sub(r"(\d) ?(gp|sp|cp|ep|pp)(?![A-Za-z]) ?", lambda found: f"{found[1]} 枚{_COINS[found[2]][0]}", "".join(kept))))


def _reward(note: LootNote) -> Reward:
    """Coins are money, and nobody takes the chairs along."""
    items, copper = [], 0
    for part in (part.strip() for part in re.split("[、，,；;]", note.what)):
        if coins := re.fullmatch(r"(\d+) ?(?:枚)?(gp|sp|cp|ep|pp|金币|银币|铜币|铂金币|银金币)", part):
            copper += int(coins[1]) * next(worth for short, (name, worth) in _COINS.items() if coins[2] in (short, name))
        elif part and not re.fullmatch("无|没有|暂无|未知|不明|(?:一些|若干)?(?:金|银|铜|钱)币", part) and not _FURNITURE.fullmatch(part):
            items.append(part[:60])
    return Reward(where=cut_to(note.where, 60) or "在这里", items=items[:6], gold=min(max(note.gold, copper // 100), 9999))


def _one_of_each(scenes: list[Scene]) -> None:
    """What the first pages promise lies somewhere in particular later on. It is handed over there, and once."""
    later: set[str] = set()
    for scene in reversed(scenes):
        here: set[str] = set()
        for reward in scene.rewards:
            reward.items = [item for item in reward.items if item not in later or _MANY_OF.search(item)]
            here |= set(reward.items)
        later |= here
        scene.rewards = [reward for reward in scene.rewards if reward.items or reward.gold]


def _once(rewards: list[Reward]) -> list[Reward]:
    """The same chest, read about twice. And none with nothing in it."""
    kept: list[Reward] = []
    for one in rewards:
        if (one.items or one.gold) and not any(set(one.items) & set(old.items) or one.gold and one.gold == old.gold for old in kept):
            kept.append(one)
    return kept
