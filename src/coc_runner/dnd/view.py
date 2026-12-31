"""What one player may know. Player pages are built from this and never from the ``Table`` itself."""

from __future__ import annotations

from dataclasses import dataclass, field

from coc_runner.dnd.models import Ask, Condition, Creature, Deed, Ending, Entry, FoeKind, Foe, Hero, Item, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.powers import beasts
from coc_runner.dnd.rules import FairDice, NoTable


@dataclass(frozen=True, slots=True)
class Seen:
    """Somebody else at the table: no armour class, no exact hit points for foes."""

    who: str
    name: str
    state: str
    conditions: tuple[str, ...]
    kind: str  # hero | friend | foe
    about: str = ""
    look: str = ""
    down: bool = False
    gap: int | None = None  # feet from the player's own hero, on a map
    dead: bool = False


@dataclass(frozen=True, slots=True)
class Said:
    entry_id: str
    at: str
    kind: str
    who: str
    name: str
    text: str
    private: bool
    face: int | None
    good: bool | None


@dataclass(frozen=True, slots=True)
class MapSeen:
    wide: int
    high: int
    walls: frozenset[str]
    rough: frozenset[str]
    spots: dict[str, str]  # who stands where, without anybody who hides
    ways: dict[str, int]  # squares the hero can walk to now, and the feet it takes
    left: int = 0
    leap: int = 0


@dataclass(frozen=True, slots=True)
class FightSeen:
    round: int
    order: tuple[Seen, ...]
    current: str
    spent: tuple[str, ...]
    reacted: bool
    actions: int = 1
    swings: int = 0
    extra: int = 0
    ground: MapSeen | None = None


@dataclass(frozen=True, slots=True)
class PlayerView:
    table_id: str
    version: int
    title: str
    dm_name: str
    edition: str
    status: str
    hook: str
    scene_title: str
    me: Hero
    others: tuple[Seen, ...]
    foes: tuple[Seen, ...]
    fight: FightSeen | None
    asks: tuple[Ask, ...]
    waiting: tuple[str, ...]  # others who still have to roll
    deeds: tuple[Deed, ...]
    log: tuple[Said, ...]
    short_rest: bool
    ending: Ending | None
    day: int = 1
    stash: tuple[Item, ...] = ()
    stash_copper: int = 0
    shop_rate: int | None = None  # nothing while no shop is open
    pace: int = 30
    shapes: tuple[FoeKind, ...] = ()  # what a druid can turn into
    answers: dict[str, tuple[str, ...]] = field(default_factory=dict)  # what the hero can do about each blow


def health(creature: Creature) -> str:
    if isinstance(creature, Hero):
        if creature.fate == "dead":
            return "死了"
        if not creature.hp:
            return "昏迷" if creature.fate == "stable" else "濒死"
        return f"生命 {creature.hp}/{creature.max_hp}"
    if not creature.hp:
        return "倒下了"
    if isinstance(creature, Foe) and creature.captive:
        return "昏过去了"
    if creature.hp >= creature.max_hp:
        return "没受伤"
    return "受了伤" if creature.hp * 2 > creature.max_hp else "伤得很重"


def _seen(creature: Hero | Foe, gap: int | None = None) -> Seen:
    names = tuple(one.name + (f" {one.rounds} 轮" if one.rounds and one.rounds <= 10 and isinstance(creature, Hero) else "") for one in creature.conditions)
    if isinstance(creature, Hero):
        about = f"{creature.people} {creature.calling} {creature.level} 级" if creature.made else "还在做人物卡"
        return Seen(creature.who, creature.name, health(creature) if creature.made else "", names, "hero", about, creature.look, creature.fate != "up", gap, creature.fate == "dead")
    return Seen(creature.who, creature.name, health(creature), names, "friend" if creature.friendly else "foe", down=not creature.hp or creature.captive, gap=gap)


def said(table: Table, entry: Entry, name_of_dm: str) -> Said:
    creature = table.creature(entry.who) if entry.who else None
    return Said(entry.entry_id, entry.at.isoformat(), entry.kind, entry.who, name_of_dm if entry.who == "dm" else creature.name if creature else "",
                entry.text, entry.only is not None, entry.face, entry.good)


def _own_card(hero: Hero) -> Hero:
    """The player's own hero, without the numbers and names behind what others did to it."""
    return hero.model_copy(update={"conditions": [Condition(name=one.name, rounds=one.rounds, held=one.held, dice=one.dice, hp=one.hp) for one in hero.conditions]})


def _own_ask(ask: Ask) -> Ask:
    return Ask(ask_id=ask.ask_id, hero_id=ask.hero_id, kind=ask.kind, what=ask.what, mode=ask.mode, reason=ask.reason, total=ask.total, sheds=ask.sheds,
               ranged=ask.ranged, together=ask.together)


def _map(play: Play, hero: Hero) -> MapSeen | None:
    ground = play.ground
    if ground is None:
        return None
    shown = {who: spot for who, spot in ground.spots.items() if (creature := play.table.creature(who)) and not (isinstance(creature, Foe) and creature.hidden)}
    ways = {f"{across},{down}": cost for (across, down), (cost, _) in play.ways(hero.who).items()} if hero.hp else {}
    mine = play.table.fight is not None and play.table.fight.current == hero.who
    return MapSeen(ground.wide, ground.high, frozenset(ground.walls), frozenset(ground.rough), shown, ways, play.left_to_walk(hero.who), ground.leap if mine else 0)


def _fight(play: Play, hero: Hero) -> FightSeen | None:
    fight = play.table.fight
    if fight is None:
        return None
    shown = [creature for turn in fight.order if (creature := play.table.creature(turn.who)) and not (isinstance(creature, Foe) and creature.hidden)]
    mine = fight.current == hero.who
    return FightSeen(
        fight.round, tuple(_seen(one, play._gap(hero, one)) for one in shown), fight.current if any(one.who == fight.current for one in shown) else "",
        tuple(fight.spent) if mine else (), hero.who in fight.reacted, fight.actions if mine else 1, fight.swings if mine else 0, fight.extra if mine else 0,
        _map(play, hero))


def view_for(table: Table, hero_id: str) -> PlayerView:
    me = table.hero(hero_id)
    if me is None:
        raise NoTable(hero_id)
    play = Play(table, FairDice())
    mine = [ask for ask in table.asks if ask.hero_id == hero_id]
    return PlayerView(
        table_id=table.table_id, version=table.version, title=table.title, dm_name=table.dm_name, edition=table.edition, status=table.status,
        hook=table.adventure.hook, scene_title=table.scene.title if table.scene_id else "", me=_own_card(me),
        others=tuple(_seen(hero, play._gap(me, hero)) for hero in table.heroes if hero.hero_id != hero_id),
        foes=tuple(_seen(foe, play._gap(me, foe)) for foe in table.foes if not foe.hidden), fight=_fight(play, me),
        asks=tuple(map(_own_ask, mine)),
        waiting=tuple(dict.fromkeys(hero.name for ask in table.asks if ask.hero_id != hero_id and (hero := table.hero(ask.hero_id)))),
        deeds=tuple(deed for deed in table.deeds if deed.hero_id == hero_id),
        log=tuple(said(table, entry, table.dm_name) for entry in table.log if entry.only is None or hero_id in entry.only),
        short_rest=table.short_rest, ending=table.ending, day=table.day, stash=tuple(table.stash), stash_copper=table.stash_copper,
        shop_rate=table.shop_rate if table.shop else None, pace=play.pace(me),
        shapes=tuple(beasts(me.level, table.edition)) if any(one.name == "荒野形态" for one in me.resources) else (),
        answers={ask.ask_id: tuple(play.answers(me, ask.total, ranged=ask.ranged)) for ask in mine if ask.kind == "hit"},
    )
