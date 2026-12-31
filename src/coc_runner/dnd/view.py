"""What one player may know. Player pages are built from this and never from the ``Table`` itself."""

from __future__ import annotations

from dataclasses import dataclass

from coc_runner.dnd.models import Ask, Creature, Deed, Ending, Entry, Foe, Hero, Table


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
class FightSeen:
    round: int
    order: tuple[Seen, ...]
    current: str
    spent: tuple[str, ...]
    reacted: bool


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


def health(creature: Creature) -> str:
    if isinstance(creature, Hero):
        if creature.fate == "dead":
            return "死了"
        if not creature.hp:
            return "昏迷" if creature.fate == "stable" else "濒死"
        return f"生命 {creature.hp}/{creature.max_hp}"
    if not creature.hp:
        return "倒下了"
    if creature.captive:
        return "昏过去了"
    if creature.hp >= creature.max_hp:
        return "没受伤"
    return "受了伤" if creature.hp * 2 > creature.max_hp else "伤得很重"


def _seen(creature: Hero | Foe) -> Seen:
    names = tuple(one.name + (f" {one.rounds} 轮" if one.rounds and isinstance(creature, Hero) else "") for one in creature.conditions)
    if isinstance(creature, Hero):
        about = f"{creature.people} {creature.calling} {creature.level} 级" if creature.made else "还在做人物卡"
        return Seen(creature.who, creature.name, health(creature) if creature.made else "", names, "hero", about, creature.look, creature.fate != "up")
    return Seen(creature.who, creature.name, health(creature), names, "friend" if creature.friendly else "foe", down=not creature.hp or creature.captive)


def said(table: Table, entry: Entry, name_of_dm: str) -> Said:
    creature = table.creature(entry.who) if entry.who else None
    return Said(entry.entry_id, entry.at.isoformat(), entry.kind, entry.who, name_of_dm if entry.who == "dm" else creature.name if creature else "",
                entry.text, entry.only is not None, entry.face, entry.good)


def view_for(table: Table, hero_id: str) -> PlayerView:
    me = table.hero(hero_id)
    if me is None:
        raise LookupError(hero_id)
    fight = None
    if table.fight:
        shown = [creature for turn in table.fight.order if (creature := table.creature(turn.who)) and not (isinstance(creature, Foe) and creature.hidden)]
        fight = FightSeen(table.fight.round, tuple(map(_seen, shown)),
                          table.fight.current if any(one.who == table.fight.current for one in shown) else "",
                          tuple(table.fight.spent) if table.fight.current == hero_id else (), hero_id in table.fight.reacted)
    return PlayerView(
        table_id=table.table_id, version=table.version, title=table.title, dm_name=table.dm_name, edition=table.edition, status=table.status,
        hook=table.adventure.hook, scene_title=table.scene.title if table.scene_id else "", me=me,
        others=tuple(_seen(hero) for hero in table.heroes if hero.hero_id != hero_id),
        foes=tuple(_seen(foe) for foe in table.foes if not foe.hidden), fight=fight,
        asks=tuple(ask.model_copy(update={"dc": None, "dice": "", "condition": "", "check_id": ""}) for ask in table.asks if ask.hero_id == hero_id),
        waiting=tuple(dict.fromkeys(hero.name for ask in table.asks if ask.hero_id != hero_id and (hero := table.hero(ask.hero_id)))),
        deeds=tuple(deed for deed in table.deeds if deed.hero_id == hero_id),
        log=tuple(said(table, entry, table.dm_name) for entry in table.log if entry.only is None or hero_id in entry.only),
        short_rest=table.short_rest, ending=table.ending,
    )
