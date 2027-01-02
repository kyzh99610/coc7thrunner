"""What the local model is shown when it runs or plays a D&D table, the shape of its answer, and what is never let through."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import re
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, Field

from coc_runner.application.auto_table_words import NO_CHANGE, cut, for_model, mended, one_side, sentences, some_people, speaks_up, spoken_without, talks_round, tempers, without_slips
from coc_runner.application.npc_voice import plain_text, runs
from coc_runner.application.own_ideas import things_in
from coc_runner.application.straight_answers import LEAD, answers_to, everyday, fitting, has_to_do, lets_slip, offer, offers_to_all, plain_facts, spoken_of, straight
from coc_runner.application.what_stands import Somebody, as_the_story_goes, asked_by_mates, bearing_on, mate_asked, somebody, statements, turned_to, whoever_it_was
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.core import check_name
from coc_runner.dnd.models import Adventure, Deed, Entry, Hero, Person, Result, Reward, Scene, SceneCheck, Sitting, Table
from coc_runner.dnd.rules import SKILLS
from coc_runner.dnd.spells import SPELLS, SPELLS_ALSO_CALLED
from coc_runner.dnd.view import PlayerView, health, view_for
from coc_runner.domain.check_suggestions import lays_hands_on
from coc_runner.domain.company import asked_along, sent_away
from coc_runner.domain.table_claims import only_tried, unfounded, without_claims
from coc_runner.domain.table_talk import wants_an_answer
from coc_runner.toolbox.finding import find

NO_ROLL = "不用掷"
_LOOKING = {"investigation", "perception", "arcana", "history", "nature", "religion", "survival"}  # skills one can search a room with
HARD = {"容易": 10, "中等": 15, "难": 20}
RESTS = {"不休息": "", "短休": "short", "长休": "long"}
NO, YES = "否", "是"
_TELLTALE = 6


class HeroRuling(BaseModel):
    finds: str = ""
    roll: str = NO_ROLL
    hard: str = "中等"


class DndRuling(BaseModel):
    rulings: dict[str, HeroRuling]
    goes_to: str = ""
    stays: str = ""  # Why nobody goes there after all. Never the model's to say.
    together: str = ""  # Somebody wants to split up, and everybody goes this way first.
    fight: str = NO
    gives: str = ""
    rest: str = "不休息"
    ending: str = ""
    claims: dict[str, str] = Field(default_factory=dict)  # What is said to whoever claimed something untrue. Never the model's to say.
    results: dict[str, str] = Field(default_factory=dict)
    after: str = ""


class DndTelling(BaseModel):
    results: dict[str, str]
    after: str = ""


class RoundTold(BaseModel):
    words: str = Field(min_length=2, max_length=600)


@dataclass(frozen=True, slots=True)
class Offers:
    """Everything the Dungeon Master may choose from now, by the words the model uses for it."""

    checks: dict[str, SceneCheck]
    ways: dict[str, Scene]
    rewards: dict[str, Reward]
    endings: tuple[str, ...]
    fight: bool
    rests: tuple[str, ...] = ()
    claims: Mapping[str, str] = field(default_factory=dict)  # by hero name: the answer to something that is not so


def on_file(table: Table, hero: Hero) -> tuple[list[str], list[str]]:
    """What this hero has and knows, and what the Dungeon Master has told them."""
    gained = [one.passed for scene in table.adventure.scenes for one in scene.checks if one.check_id in table.done_checks]
    carries = [*(one.name for one in (*hero.items, *hero.attacks, *hero.features)), *_own_spells(hero), hero.story, hero.background, *gained]
    people = {one.hero_id for one in table.heroes}
    return carries, [one.text for one in table.log if one.who not in people and one.kind != "talk" and (one.only is None or hero.hero_id in one.only)]


def _own_spells(hero: Hero) -> set[str]:
    return {SPELLS_ALSO_CALLED.get(spell.name, spell.name) for spell in hero.spells}


def as_tried(table: Table, deeds: Sequence[Deed]) -> tuple[Deed, ...]:
    """The deeds without what they say about how things went: that is not for the players to write, nor for a model to read."""
    heroes, claims = {hero.hero_id: hero for hero in table.heroes}, empty_claims(table, deeds)

    def tried(deed: Deed) -> Deed:
        if heroes[deed.hero_id].name in claims:
            return deed  # That gets an answer of its own.
        text = only_tried(deed.text, record=[*(line for lines in on_file(table, heroes[deed.hero_id]) for line in lines), table.scene.read_aloud])
        return deed.model_copy(update={"text": text}) if re.search(r"\w", text) else deed
    return tuple(map(tried, deeds))


def empty_claims(table: Table, deeds: Sequence[Deed]) -> dict[str, str]:
    """By name: what the Dungeon Master says to somebody who has, did, rolled or casts something the record does not know of."""
    found, heroes = {}, {hero.hero_id: hero for hero in table.heroes}
    for deed in deeds:
        hero = heroes[deed.hero_id]
        own, (carries, told) = _own_spells(hero), on_file(table, hero)
        bag = "".join(carries)
        if claim := unfounded(deed.text, carries=carries, record=told, spells=[name for name in (*SPELLS, *SPELLS_ALSO_CALLED)
                                                                               if SPELLS_ALSO_CALLED.get(name, name) not in own and name not in bag]):
            found.setdefault(hero.name, claim.answer)
    return found


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _one_of(values: Iterable[str]) -> dict[str, Any]:
    return {"type": "string", "enum": list(dict.fromkeys(values))}


# --- the players -----------------------------------------------------------------------------------------------------

def _spoken(view: PlayerView, most: int) -> list[str]:
    told = [(one.name, one.text) if one.kind == "deed" else ("", f"{one.name}：（{one.text}）" if one.kind == "talk" else one.text)
            for one in view.log if one.kind in {"say", "deed", "scene", "loot", "talk"} and one.text]
    return [cut(f"{who}：{text}" if who else text, 260) for who, text in without_claims(told[-3 * most:])[-most:]]


def player_context(table: Table, heroes: Sequence[Hero], said_now: Sequence[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only what stands on these players' own pages."""
    views = [view_for(table, hero.hero_id) for hero in heroes]
    first, given = views[0], table.auto.tempers if table.auto else {}
    private = {one.entry_id for view in views for one in view.log if one.private}
    playing, called = [], {hero.hero_id: hero.name for hero in table.heroes}
    for hero, view in zip(heroes, views, strict=True):
        temper = tempers().get(given.get(hero.hero_id, ""))
        deeds = [cut(one.text, 120) for one in view.log if one.kind == "deed" and one.who == hero.hero_id]
        playing.append({
            "name": hero.name, **({"temper": one_side(temper, len(deeds))} if temper else {}), "calling": f"{hero.people} {hero.calling} {hero.level} 级",
            "state": health(hero), "good_at": [check_name(skill) for skill in hero.skills][:6],
            "spells": [one.name for one in view.me.spells][:10], "carries": [one.name for one in view.me.items][:10],
            "nature": [cut(text, 80) for text in (hero.look, hero.story) if text],
            "done_before": deeds[-4:],
            **({"asked_you": asked} if (asked := asked_by_mates([*((called[one.who], one.text) for one in first.log if one.kind == "deed" and one.who in called and one.entry_id not in private),
                                                                 *((line.partition("：")[0], line.partition("：")[2]) for line in said_now)], hero.name, list(called.values()))) else {}),
        })
    shown = next((one.text for one in reversed(first.log) if one.kind == "say" and one.entry_id not in private), "")
    context = {
        "you_play": playing, **({"why_you_came": cut(table.adventure.hook, 260)} if table.adventure.hook else {}), "place": {"name": first.scene_title, "looks_like": cut(table.scene.read_aloud, 300) if table.scene.read_aloud[:40] in "".join(one.text for one in first.log) else ""},
        "others": [{"name": one.name, "about": one.about, "state": one.state} for one in first.others if one.who not in {hero.hero_id for hero in heroes}],
        "recently": [text for text in _spoken(first, 8)] or [shown], "teammates_now": list(said_now),
    }
    schema = _object({hero.name: _object({"does": {"type": "string"}, "says": {"type": "string"}}) for hero in heroes})
    return context, schema


def spare_deed(table: Table, hero: Hero, taken: Sequence[str]) -> str:
    before = "".join([*[one.text for one in table.log if one.kind == "deed"][-12:], *taken])
    friend = next((one.name for one in table.heroes if one is not hero and one.fate == "up"), "")
    heard = "".join([table.scene.read_aloud, *(one.text for one in table.log[-12:] if one.kind == "say" and one.only is None)])
    ideas = [*(f"我凑近看看{thing}，有没有哪里不对。" for thing in things_in(table.scene.read_aloud)), "我把这里从头到尾仔细看一遍，留意不对劲的地方。", *(f"我去问{one.name}，这里最近出过什么怪事。" for one in table.adventure.people if one.name in heard), "我守在门口听着外面的动静，让同伴先忙。",
             *(f"我用“{SKILLS[skill][0]}”的本事，把这里再查一遍。" for skill in hero.skills if skill in _LOOKING),
             *([f"我跟着{friend}，替他照看背后。"] if friend else []), "我把火把举高，照照头顶和墙角。", "我请大家先别出声，听听周围的动静。", "我们换个地方看看吧，这里差不多了。"]
    return next((one for one in ideas if one not in before), ideas[-1])


# --- the Dungeon Master ----------------------------------------------------------------------------------------------

def all_ai(table: Table) -> bool:
    return table.auto is not None and table.auto.dm and all(hero.hero_id in table.auto.seats for hero in table.heroes)


def _in_view(table: Table, said: str) -> list[SceneCheck]:
    """What belongs to the next room in the book and lies in plain view of this one: the dead orcs in front of the mine."""
    told, words = runs(table.scene.read_aloud, size=2), runs(said, size=2)
    return [one for way in table.scene.exits if (target := table.adventure.scene(way.to)) for one in target.checks
            if one.check_id not in table.done_checks and len(name := runs(one.when, size=2)) >= 2 and name & told and len(name & words) >= .6 * len(name)]


def offers(table: Table, *, said: str = "") -> Offers:
    """``said``: what the players are doing just now."""
    scene, auto = table.scene, table.auto
    met = auto is not None and scene.scene_id in auto.met
    ways = {target.title: target for one in scene.exits if (target := table.adventure.scene(one.to))}
    new = [one for one in ways.values() if one.scene_id not in table.visited]
    if all_ai(table):
        # People may wander through rooms they have seen. A table of AI would never stop, so it only turns back towards something new.
        # In the last place of the story it does not turn back at all, whatever side room it has missed.
        towards = "" if _last_place(table) else way_to_something_new(table)
        ways = {title: one for title, one in ways.items() if one in new or title == towards}
    return Offers(
        checks={one.when or check_name(one.what): one for one in [*scene.checks, *_in_view(table, said)] if one.check_id not in table.done_checks},
        ways=ways, rewards={one.where or "、".join(one.items): one for one in scene.rewards if one.reward_id not in table.given},
        # The curtain only falls where the road ends and nobody is left to fight.
        endings=tuple(one.title for one in table.adventure.endings) if not new and (met or not scene.foes) and _at_the_end(table) else (),
        fight=bool(scene.foes) and not met or any(foe.fights for foe in table.foes),
        rests=_rests(table),
    )


def _depths(table: Table) -> dict[str, int]:
    """How many steps each place is from the first one."""
    depth, queue = {table.adventure.scenes[0].scene_id: 0}, [table.adventure.scenes[0]]
    while queue:
        here = queue.pop(0)
        for one in here.exits:
            if one.to not in depth and (target := table.adventure.scene(one.to)):
                depth[one.to] = depth[here.scene_id] + 1
                queue.append(target)
    return depth


def _last_place(table: Table) -> bool:
    depth = _depths(table)
    last = [scene_id for scene_id, steps in depth.items() if steps == max(depth.values())]
    return table.scene_id in last and all(scene_id in table.visited or scene_id == table.scene_id for scene_id in last)


def _at_the_end(table: Table) -> bool:
    """One of the last places of the story, or nothing left to see. A dead end halfway through a big house is neither."""
    depth = _depths(table)
    here_at = depth.get(table.scene.scene_id)
    return here_at is None or here_at >= max(depth.values()) - 1 or not way_to_something_new(table)


def _rests(table: Table) -> tuple[str, ...]:
    """Nobody lies down for the night who is neither hurt nor spent."""
    going = [hero for hero in table.heroes if hero.made and hero.fate == "up"]
    hurt = any(hero.hp < hero.max_hp for hero in going)
    spent = any(slot.left < slot.most for hero in going for slot in hero.slots.values()) or any(one.left < one.most and one.rest for hero in going for one in hero.resources)
    if not hurt and not spent:
        return ()
    return ("不休息", "短休", "长休") if hurt and any(hero.hit_dice_left for hero in going) else ("不休息", "长休")


def way_to_something_new(table: Table) -> str:
    """The exit that leads, in the fewest steps, to a scene nobody has seen yet."""
    queue = [(target, target) for one in table.scene.exits if (target := table.adventure.scene(one.to))]
    seen = {table.scene.scene_id}
    while queue:
        first, here = queue.pop(0)
        if here.scene_id not in table.visited:
            return first.title
        if here.scene_id not in seen:
            seen.add(here.scene_id)
            queue += [(first, target) for one in here.exits if (target := table.adventure.scene(one.to)) and target.scene_id not in seen]
    return ""


def company(table: Table, said: Iterable[str]) -> list[str]:
    """Who walks with the heroes from here on."""
    text, before = "\n".join(said), table.auto.along if table.auto else []
    near = {one["name"] for one in _people(table, "")}

    def comes(person: Person) -> bool:
        word = next((one for one in (person.name, person.name.split("·")[0]) if one and one in text), "")
        if word and sent_away(text, word):
            return False
        return person.name in before or person.name in near and bool(word) and asked_along(text, word)
    return [one.name for one in table.adventure.people if comes(one)][:8]


_CALLED = re.compile("(?:问|打听|请教|说服|劝|求)(?:了|问|一下)?(?:那个|这个|那位|这位)?([^，。：:“”？?、我你他她]{2,6}?)(?:[，：:“]|能不能|是不是|有没有|要不要)")
_IN_WORDS = re.compile("[问聊说谈劝哄骗求]|打听|商量|开口|安慰|道别|告诉|答应")
_ASKS_ON = re.compile("[问劝求说][他她：:，“]")
_ABOUT = re.compile("(?:打听|关于|有关|提起|说起|谈起|聊聊|[见找]过|认识|知道)[^，。：:“”？?]{0,4}$")


def _is_here(table: Table, who: Person) -> bool:
    """Nobody keeps a list of who stands where: they walk along, the scene is about them, or they have spoken since it began. To be spoken of is not enough."""
    begins = max((at for at, one in enumerate(table.log) if one.kind == "scene"), default=0)
    told = "\n".join(one.text for one in table.log[begins:] if one.kind in {"say", "scene"})
    trade = re.match("[^，。\\d]{2,6}(?<!岁)(?=[，。])", who.about)
    called = "|".join([*(f"{re.escape(part)}(?!的)" for part in dict.fromkeys((who.name, who.name.split("·")[0]))), *([re.escape(trade[0])] if trade else [])])
    return (who.name in (table.auto.along if table.auto else [])
            or bool(re.search(f"(?:^|[。！？，；\\n])[^。！？，；：\\n]{{0,8}}?(?:{called})", f"{table.scene.read_aloud}\n{table.scene.notes}"))
            or bool(re.search(f"(?:{called})[^。！？\\n“”「」]{{0,30}}[“「]", told)))


def asks_somebody(table: Table, text: str) -> str:
    """Whom a question is for, or whoever is being talked round: somebody by name, or “the people in the inn”."""
    if lays_hands_on(text) or not speaks_up(text):
        return ""
    here, to = [one for one in table.adventure.people if _is_here(table, one)], turned_to(text, [one.name for one in table.adventure.people])
    if to and (mine := next((one.name for one in here if one.name.split("·")[0] in to), "")):
        return mine
    if to and (mine := next((one.name for one in here if re.match(f"{re.escape(to)}(?!的)", one.about)), "") or next((
            one.name for one in here if re.search("的?(?:客人|人|家伙)$", to) and has_to_do(re.sub("的?(?:客人|人|家伙)$", "", to), re.split("[。\\n]", one.about)[0])), "")):
        return mine  # “The guest in the coat”: the adventure knows one in a long coat.
    if to and any(part in to for one in table.adventure.people for part in (one.name, one.name.split("·")[0])):
        return ""  # Somebody the story knows, who is not one of these.
    named = [(text.index(part), one.name) for one in here for part in (one.name, one.name.split("·")[0]) if part in text and not _ABOUT.search(text[:text.index(part)]) and not text[text.index(part) + len(part):].startswith(("的", "在哪", "去哪"))]
    if named:
        return min(named)[1]
    if called := _CALLED.search(text):  # “the miller”, when the adventure says that somebody is the miller
        if who := next((one.name for one in here if called[1] in one.about[:40]), ""):
            return who
    if crowd := some_people(text):  # “the guest in the long coat”: the adventure knows one in a long coat
        looks = crowd.split("的")[0] if "的" in crowd else ""
        return next((one.name for one in here if looks and has_to_do(looks, re.split("[。\\n]", one.about)[0])), crowd)
    lately = "".join(one.text for one in table.log[-6:] if one.kind in {"say", "scene", "deed"}) if _ASKS_ON.search(text) else ""
    return max(((lately.rfind(part), one.name) for one in here for part in (one.name, one.name.split("·")[0]) if part in lately), default=(0, ""))[1]


def only_asks(table: Table, text: str) -> bool:
    """A civil question. Nobody rolls dice to be told the time."""
    return bool(asks_somebody(table, text)) and not talks_round(text)


def by_talking(table: Table, check: SceneCheck, who: str, asked: str = "") -> bool:
    """What somebody tells, or what shows while they talk: a question may lead to it, and to nothing that lies in a drawer or is up to somebody else."""
    meant = [one.name for one in table.adventure.people if any(part in check.when for part in (one.name, one.name.split("·")[0]))]
    if everyday(asked) and has_to_do(asked, check.when, check.passed, but=(who, who.split("·")[0])) < 2:
        return False  # How long he has been in service has nothing to do with what he is hiding.
    return (not meant or who in meant) and (check.what in {"persuasion", "deception", "intimidation", "performance", "insight"} or bool(_IN_WORDS.search(check.when)))


def can_say(table: Table, said: str, name: str) -> list[str]:
    """What somebody has to offer whoever asks them: what the adventure lets them say, or where else to look."""
    who = next((one for one in table.adventure.people if one.name == name), None)
    told = [one.text for one in table.log if one.kind in {"say", "scene"}]
    lines, called = fitting(who.tells, said, told=told) if who else [], (name, name.split("·")[0])
    if lines and has_to_do(said, lines[0], but=called):
        return lines
    places = {one.to: target for one in table.scene.exits if (target := table.adventure.scene(one.to)) is not None and target.scene_id not in table.visited}
    score, place = max(((has_to_do(said, check.when, check.passed, but=called), target.title) for target in places.values() for check in target.checks
                        if check.check_id not in table.done_checks), default=(0, ""))
    return [*([LEAD.format(place)] if score >= 2 and not any(f"去{place}看看" in one for one in told[-12:]) else []), *lines]


def _people(table: Table, said: str, says: Mapping[str, Mapping[str, Any]] = MappingProxyType({})) -> list[dict[str, Any]]:
    words = " ".join((table.scene.title, table.scene.read_aloud, table.scene.notes, said, *(one.text for one in table.log[-10:] if one.kind in {"say", "deed"})))
    along = table.auto.along if table.auto else []
    near = sorted((one for one in table.adventure.people if one.name in along or any(part and part in words for part in (one.name, one.name.split("·")[0]))),
                  key=lambda one: (one.name not in says, one.name not in along))
    return [{"name": one.name, "about": cut(one.about, 260), **({"walks_with_them": "是"} if one.name in along else {}), **says.get(one.name, {})} for one in near[:4]]


def cast(table: Table) -> list[Somebody]:
    return [somebody(one.name, one.about) for one in table.adventure.people]


def talks_to(table: Table, text: str) -> str:
    """Whom these words are for, even somebody the adventure has no entry for. Nobody else answers them."""
    return asks_somebody(table, text) or (turned_to(text, [one.name for one in table.adventure.people]) if speaks_up(text) and not mate_asked(text, [hero.name for hero in table.heroes], "") else "")


def here(table: Table) -> list[str]:
    return [one.name for one in table.adventure.people if _is_here(table, one)]


def stands(table: Table, heard_by: Sequence[str], text: str, who: str = "") -> list[str]:
    """What these heroes have been told that bears on this, by anybody."""
    people = cast(table)
    told = [one.text for one in table.log if one.kind in {"say", "scene"} and (one.only is None or set(heard_by) <= set(one.only))]
    return bearing_on(text, statements(told[-90:], people, [hero.name for hero in table.heroes]), who=who, cast=people)


def own_lines(table: Table, text: str, who: str) -> list[str]:
    """What the adventure lets this person say about it, and then everybody else: that is true before anybody has heard it."""
    return as_the_story_goes(text, who, [(one.name, one.tells) for one in table.adventure.people], cast(table))


def same_answers(table: Table, does: str) -> set[str]:
    """Where in the log this very question was answered before. Two people may give the same answer to it."""
    heroes = {hero.hero_id for hero in table.heroes}
    return answers_to(does, [(str(at), each.text, each.kind == "deed" and each.who in heroes) for at, each in enumerate(table.log) if each.kind in {"deed", "say"}],
                      [*(each.name for each in table.adventure.people), *(hero.name for hero in table.heroes)]) if talks_to(table, does) else set()


def answered_before(table: Table, heard_by: Sequence[str], asked: str) -> list[tuple[str, str]]:
    """(who, the words): what these heroes were told when this very question was asked before, in whatever words it was answered."""
    then = same_answers(table, asked)
    told = [one.text for at, one in enumerate(table.log) if str(at) in then and one.kind == "say" and (one.only is None or set(heard_by) <= set(one.only))]
    return whoever_it_was(statements(told, cast(table), [hero.name for hero in table.heroes]), asks_somebody(table, asked))


def _on_record(table: Table, heard_by: Sequence[str], asked: Iterable[str]) -> dict[str, list[str]]:
    """For whoever is asked now: what has been said about it, so that the answer fits."""
    lines = [line for text in asked if (name := asks_somebody(table, text))
             for line in [*(line for _, line in answered_before(table, heard_by, text)[-2:]), *stands(table, heard_by, text, name)]]
    return {"stands": list(dict.fromkeys(lines))[:7]} if lines else {}


def mentioned(table: Table, *said: str) -> dict[str, str]:
    """Only for whoever asks: a daughter who is hiding is not put in the picture unasked."""
    return spoken_of("".join(text for text in said if asks_somebody(table, text)), ((one.name, one.about) for one in table.adventure.people))


def _place(table: Table) -> dict[str, Any]:
    beaten = [group.kind for group in table.scene.foes] if table.auto and table.scene_id in table.auto.met and not any(foe.fights for foe in table.foes) else []
    return {"name": table.scene.title, "looks_like": cut(table.scene.read_aloud, 400), "keeper_notes": cut(table.scene.notes, 900), **({"beaten": beaten} if beaten else {})}


def _recently(table: Table, heard_by: Sequence[str], most: int) -> list[str]:
    called = {hero.hero_id: hero.name for hero in table.heroes}
    told = [(called[one.who], one.text) if one.who in called and one.kind == "deed" else ("", (f"{called[one.who]}：" if one.who in called else "") + f"（{one.text}）" if one.kind == "talk" else one.text)
            for one in table.log if one.kind in {"say", "deed", "scene", "talk"} and one.text and (one.only is None or set(heard_by) <= set(one.only))]
    return [for_model(cut(f"{who}：{text}" if who else text, 260)) for who, text in without_claims(told[-3 * most:])[-most:]]


def asked(table: Table) -> list[Entry]:
    """Questions across the table that the AI at its head has not dealt with. Those asked privately are never mixed with the others."""
    auto, people = table.auto or Sitting(), {hero.hero_id for hero in table.heroes} - set(table.auto.seats if table.auto else ())
    places = [place for place, one in enumerate(table.log) if one.entry_id == auto.heard]
    waiting = [one for one in table.log[places[-1] + 1 if places else 0:] if one.kind == "talk" and one.who in people and wants_an_answer(one.text)]
    return [one for one in waiting if one.only == waiting[0].only][:4]


def answer_context(table: Table, questions: Sequence[Entry]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only what the one who asks may know: the answer is read by nobody before the players do."""
    hero = next(one for one in table.heroes if one.hero_id == questions[0].who)
    view, said = view_for(table, hero.hero_id), "".join(one.text for one in questions)
    called = {one.hero_id: one.name for one in table.heroes}
    context = {
        "asked": [{"who": called[one.who], "says": for_model(one.text)} for one in questions],
        "place": {"name": view.scene_title, "looks_like": cut(table.scene.read_aloud, 400)},
        "recently": _recently(table, questions[0].only or [one.hero_id for one in table.heroes], 8),
        "party": [f"{one.name}，{one.people} {one.calling} {one.level} 级，{health(one)}" for one in table.heroes],
        "card": {"name": hero.name, "carries": [one.name for one in view.me.items][:14], "spells": [one.name for one in view.me.spells][:12],
                 "numbers": {name: hero.skill_bonus(key, ability) for key, (name, ability) in SKILLS.items() if name in said}},
        "rules": [cut(told, 260) for one in questions for _, told in find(one.text, rules="dnd5", chair="player", limit=2)][:3],
    }
    return context, _object({"answer": {"type": "string"}})


def _foes(table: Table, offered: Offers) -> list[str]:
    if not offered.fight:
        return []
    return [one.name for one in table.foes if one.fights] or [f"{group.kind} {group.count(len(table.heroes))} 个" for group in table.scene.foes]


def _ways(table: Table, offered: Offers) -> list[dict[str, Any]]:
    return [{"name": target.title, "how": next((one.how for one in table.scene.exits if one.to == target.scene_id), ""), "been_there": target.scene_id in table.visited}
            for target in offered.ways.values()]


def ruling_context(table: Table, deeds: Sequence[Deed], offered: Offers, *, pace: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    called = {hero.hero_id: hero.name for hero in table.heroes}
    names = list(dict.fromkeys(called[deed.hero_id] for deed in deeds))
    public = not any(deed.private for deed in deeds)
    says = offers_to_all((name, offer(can_say(table, deed.text, name), deed.text, name)) for deed in deeds if (name := asks_somebody(table, deed.text)))
    context = {
        "place": _place(table), "people": _people(table, "".join(deed.text for deed in deeds), says), **({"spoken_of": found} if (found := mentioned(table, *(deed.text for deed in deeds))) else {}),
        "can_be_found": [{"title": title, "roll": "不用掷" if one.sure else check_name(one.what), "text": cut(one.passed, 200)} for title, one in offered.checks.items()][:8],
        "ways": _ways(table, offered),
        "foes": _foes(table, offered), **({"fight_note": cut(table.scene.fight_note, 300)} if offered.fight and table.scene.fight_note else {}),
        "rewards": list(offered.rewards), "party": [f"{hero.name}，{health(hero)}" for hero in table.heroes],
        "recently": plain_facts(_recently(table, [deed.hero_id for deed in deeds], 7)),
        "actions": [{"who": called[deed.hero_id], "does": for_model(cut(deed.text, 300)), **({"speaks_to": name} if (name := talks_to(table, deed.text)) else {})} for deed in deeds],
        **_on_record(table, [deed.hero_id for deed in deeds], [deed.text for deed in deeds]),
        **({"endings": [{"title": one.title, "about": cut(one.text, 160)} for one in table.adventure.endings]} if offered.endings else {}),
        **({"pace": pace} if pace else {}),
    }
    rolls = [NO_ROLL, *(name for name, _ in SKILLS.values())]
    schema = _object({
        "rulings": _object({name: _object({"finds": _one_of(["", *offered.checks]), "roll": _one_of(rolls), "hard": _one_of(HARD)}) for name in names}),
        **({"goes_to": _one_of(["", *offered.ways])} if offered.ways and public else {}),
        **({"fight": _one_of([NO, YES])} if offered.fight and public else {}),
        **({"gives": _one_of(["", *offered.rewards])} if offered.rewards else {}),
        **({"rest": _one_of(offered.rests)} if offered.rests and public else {}),
        **({"ending": _one_of(["", *offered.endings])} if offered.endings and public else {}),
        "results": _object({name: {"type": "string"} for name in names}), "after": {"type": "string"},
    })
    return context, schema


@dataclass(frozen=True, slots=True)
class Told:
    """One hero's action once the dice are down."""

    hero_id: str
    name: str
    does: str
    roll: Mapping[str, Any] | None = None
    learns: str = ""
    missed: str | None = None  # what the adventure says about failing, if the roll failed
    tries: str = ""  # what the roll was for, in the adventure's words

    @property
    def failed(self) -> bool:
        return self.missed is not None or self.roll is not None and not self.roll.get("passed")


def answers(table: Table, told: Sequence[Told]) -> dict[str, list[str]]:
    """By hero: what whoever they asked may say. Nothing for those who found what they were after, or could not talk anybody round."""
    return {one.name: can_say(table, one.does, name) for one in told if not one.learns and not one.failed and (name := asks_somebody(table, one.does))}


def telling_context(table: Table, told: Sequence[Told], *, then: Mapping[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    mine = answers(table, told)
    says = offers_to_all((name, offer(mine[one.name], one.does, name)) for one in told if one.name in mine and (name := asks_somebody(table, one.does)))
    context = {
        "place": _place(table), "people": _people(table, "".join(one.does for one in told), says), **({"spoken_of": found} if (found := mentioned(table, *(one.does for one in told))) else {}), "ways": _ways(table, offers(table)), "recently": plain_facts(_recently(table, [one.hero_id for one in told], 5)),
        "actions": [{"who": one.name, "does": for_model(cut(one.does, 300)), **({"tries": one.tries} if one.tries else {}), "roll": one.roll, "learns": cut(one.learns, 400),
                     **({"speaks_to": name} if (name := asks_somebody(table, one.does)) else {}), **({"goes_wrong": cut(one.missed, 200)} if one.missed else {})} for one in told],
        **_on_record(table, [one.hero_id for one in told], [one.does for one in told]),
        **({"then": dict(then)} if then else {}),
    }
    return context, _object({"results": _object({one.name: {"type": "string"} for one in told}), "after": {"type": "string"}})


def round_context(table: Table, lines: Sequence[str], *, over: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    return ({"place": table.scene.title, "heroes": [f"{hero.name}，{hero.people} {hero.calling}，{health(hero)}" for hero in table.heroes],
             "what_happened": [cut(one, 160) for one in lines][-30:], **({"over": over} if over else {})},
            _object({"words": {"type": "string"}}))


def nearest(offered: Offers, said: str) -> str:
    told = runs(said, size=2)
    return max(offered.checks, key=lambda title: len(told & runs(title, offered.checks[title].passed, size=2)), default="")


def guess_ruling(table: Table, deeds: Sequence[Deed], offered: Offers) -> DndRuling:
    """A plain, fair ruling when the model has none to give: the words decide."""
    called = {hero.hero_id: hero.name for hero in table.heroes}
    said = plain_text("".join(deed.text for deed in deeds))
    return DndRuling(
        rulings={called[deed.hero_id]: HeroRuling(finds=nearest(offered, deed.text)) for deed in deeds},
        goes_to=next((title for title in offered.ways if plain_text(title) in said), ""),
        fight=YES if offered.fight and re.search("攻击|动手|砍|射|杀", said) else NO)


def plain_result(one: Told, turn: int = 0, *, goes_to: str = "", hears: str = "", says: Sequence[str] = (), knows: Mapping[str, str] = MappingProxyType({})) -> str:
    if one.learns:
        return f"{one.name}：{one.learns}"
    if hears and not one.missed:
        return straight(hears, says, turn, asked=one.does, refuses=one.failed, warmer=bool(one.roll), knows=knows)
    if one.missed is not None:
        return one.missed or f"{one.name}忙了好一阵，没有弄明白。"
    return f"{one.name}动身往{goes_to}去。" if goes_to else f"{one.name}{NO_CHANGE[turn % len(NO_CHANGE)]}"


# --- keeping secrets -------------------------------------------------------------------------------------------------

_COMMON = {name for name, one in BESTIARY.items() if one.sort in {"类人", "野兽"} and not re.search("狗头人|人鱼|哥布林|精灵|兽人|地精|豺狼人|蜥蜴人|灰矮人", name)}
_SPOILS = re.compile("|".join([*map(re.escape, sorted(set(BESTIARY) - _COMMON, key=len, reverse=True)), "龙(?!裔|头|卷)", "蛋(?!糕|液)", "恶魔", "魔鬼", "巫妖", "巨人", "鬼魂"]))


def _spoilers(table: Table, secret: str, fair: str) -> set[str]:
    """“Something in the box stirs, like a dragon's egg”: one word is enough to give a story away. Whatever waits in this very place may be called by its name."""
    fair += "".join([*(group.kind for group in table.scene.foes), *(foe.name for foe in table.foes), *(hero.people for hero in table.heroes)])
    return {word for word in _SPOILS.findall(secret) if word not in fair}


def withhold(table: Table, text: str, *, allowed: Iterable[str]) -> str:
    """Drop every sentence that gives away what nobody at the table has earned. Nobody reads this text before the players do."""
    story: Adventure = table.adventure
    fair = [*allowed, story.hook, *(one.text for one in table.log if one.only is None), *(scene.read_aloud for scene in story.scenes if scene.scene_id in table.visited),
            *(one.passed for scene in story.scenes for one in scene.checks if one.check_id in table.done_checks), *(line for one in story.people for line in (one.name, *one.tells)),
            *(one.title for one in story.scenes)]
    hidden = [story.notes, *(scene.notes for scene in story.scenes), *(scene.fight_note for scene in story.scenes), *(one.about for one in story.people),
              *(scene.read_aloud for scene in story.scenes if scene.scene_id not in table.visited), *(one.text for one in story.endings),
              *(part for scene in story.scenes for one in scene.checks if one.check_id not in table.done_checks for part in (one.passed, one.failed))]
    kept_back = [line for one in story.people for line in one.about.split("\n")[1:]]
    secret, spoilers = runs(*hidden, size=_TELLTALE) - runs(*fair, size=_TELLTALE), _spoilers(table, "\n".join(hidden), "\n".join(fair))

    def tells(part: str) -> bool:
        return bool(runs(part, size=_TELLTALE) & secret or spoilers & set(_SPOILS.findall(part))) or lets_slip(part, kept_back, fair)
    return mended(one for part in sentences(without_slips(text)) if not tells(one := spoken_without(part, tells)))


__all__ = ["DndRuling", "DndTelling", "HARD", "HeroRuling", "NO_ROLL", "Offers", "Person", "RESTS", "Result", "RoundTold", "Told", "YES", "all_ai"]
