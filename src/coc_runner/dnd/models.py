"""Everything one D&D table remembers. A save is one ``Table``, stored as JSON."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from coc_runner.dnd.rules import ABILITIES, modifier, proficiency

LONG_TEXT = 6000
MAX_HEROES = 6

Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Prose = Annotated[str, StringConstraints(strip_whitespace=True, max_length=LONG_TEXT)]
Score = Annotated[int, Field(ge=1, le=30)]
Small = Annotated[int, Field(ge=-20, le=40)]
Count = Annotated[int, Field(ge=0, le=9999)]
Money = Annotated[int, Field(ge=0, le=999999)]
Scores = Annotated[dict[str, Score], AfterValidator(lambda given: {key: given.get(key, 10) for key in ABILITIES})]
Mode = Literal["normal", "advantage", "disadvantage"]


def new_id(kind: str) -> str:
    return f"{kind}-{uuid4().hex[:10]}"


def now() -> datetime:
    return datetime.now(timezone.utc)


class Part(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class Attack(Part):
    attack_id: str = Field(default_factory=lambda: new_id("attack"))
    name: Name
    ability: Literal["str", "dex", "con", "int", "wis", "cha"] = "str"
    proficient: bool = True
    bonus: Small = 0  # added to both the attack and the damage: a magic weapon
    dice: Line = "1d6"
    both_hands: Line = ""  # damage when held in two hands
    add_ability: bool = True
    kind: Line = "挥砍"
    ranged: bool = False
    reach: Line = "5 尺"
    note: Line = ""


class Spell(Part):
    spell_id: str = Field(default_factory=lambda: new_id("spell"))
    name: Name
    level: int = Field(default=0, ge=0, le=9)
    how: Literal["attack", "save", "heal", "hit", "effect"] = "effect"
    dice: Line = ""
    kind: Line = ""
    save: Literal["", "str", "dex", "con", "int", "wis", "cha"] = ""
    half: bool = False
    more: Line = ""
    grows: Literal["", "dice", "shots"] = ""  # cantrips at levels 5, 11 and 17
    shots: int = Field(default=1, ge=1, le=12)
    more_shots: int = Field(default=0, ge=0, le=4)  # for each slot level above the spell's own
    add_ability: bool = False
    concentration: bool = False
    condition: Line = ""
    reach: Line = ""
    cast: Line = "动作"
    note: Line = ""


class Resource(Part):
    resource_id: str = Field(default_factory=lambda: new_id("resource"))
    name: Name
    most: Count = 1
    left: Count = 1
    rest: Literal["short", "long", ""] = "long"


class Feature(Part):
    name: Line
    note: Prose = ""


class Item(Part):
    item_id: str = Field(default_factory=lambda: new_id("item"))
    name: Name
    count: int = Field(default=1, ge=1, le=9999)
    note: Line = ""


class Condition(Part):
    name: Line
    rounds: int | None = Field(default=None, ge=1, le=600)


class Slots(Part):
    left: Count = 0
    most: Count = 0


class Creature(Part):
    """What heroes, foes and helpers have in common once dice start rolling."""

    name: Name
    scores: Scores = Field(default_factory=lambda: dict.fromkeys(ABILITIES, 10))
    ac: int = Field(default=10, ge=1, le=40)
    max_hp: int = Field(default=1, ge=1, le=9999)
    hp: int = Field(default=1, ge=0, le=9999)
    temp_hp: Count = 0
    speed: Count = 30
    conditions: list[Condition] = Field(default_factory=list)
    concentrating: Line = ""
    halves: list[Line] = Field(default_factory=list)  # damage types it takes half of
    ignores: list[Line] = Field(default_factory=list)
    doubles: list[Line] = Field(default_factory=list)

    @property
    def who(self) -> str:
        raise NotImplementedError

    def modifier(self, ability: str) -> int:
        return modifier(self.scores[ability])

    def has(self, condition: str) -> bool:
        return any(one.name == condition for one in self.conditions)

    @property
    def condition_names(self) -> list[str]:
        return [one.name for one in self.conditions]


class Hero(Creature):
    hero_id: str = Field(default_factory=lambda: new_id("hero"))
    player: Line = ""
    calling: Line = "战士"
    path: Line = ""  # subclass
    people: Line = "人类"
    background: Line = ""
    level: int = Field(default=1, ge=1, le=20)
    xp: int = Field(default=0, ge=0, le=999999)
    owed_levels: int = Field(default=0, ge=0, le=19)
    saves: list[Literal["str", "dex", "con", "int", "wis", "cha"]] = Field(default_factory=list)
    skills: dict[str, int] = Field(default_factory=dict)  # 1 proficient, 2 expertise
    armor: Line = "无甲"
    shield: bool = False
    ac_bonus: Small = 0
    initiative_bonus: Small = 0
    crit_from: int = Field(default=20, ge=15, le=20)
    hit_die: Literal[6, 8, 10, 12] = 10
    hit_dice_left: int = Field(default=1, ge=0, le=20)
    attacks: list[Attack] = Field(default_factory=list, max_length=12)
    casting: Literal["none", "full", "half", "third", "pact"] = "none"
    spell_ability: Literal["", "str", "dex", "con", "int", "wis", "cha"] = ""
    spells: list[Spell] = Field(default_factory=list, max_length=80)
    slots: dict[int, Slots] = Field(default_factory=dict)
    resources: list[Resource] = Field(default_factory=list, max_length=20)
    features: list[Feature] = Field(default_factory=list, max_length=60)
    proficiencies: Prose = ""  # armour, weapons, tools, languages
    items: list[Item] = Field(default_factory=list, max_length=80)
    gold: Money = 0
    silver: Money = 0
    copper: Money = 0
    exhaustion: int = Field(default=0, ge=0, le=6)
    inspiration: bool = False
    death_passes: int = Field(default=0, ge=0, le=3)
    death_fails: int = Field(default=0, ge=0, le=3)
    fate: Literal["up", "dying", "stable", "dead"] = "up"
    look: Prose = ""  # what the others can see
    story: Prose = ""  # for this player and the DM only
    notes: Prose = ""  # the player's own notebook
    made: bool = False

    @property
    def who(self) -> str:
        return self.hero_id

    @property
    def proficiency(self) -> int:
        return proficiency(self.level)

    def skill_bonus(self, skill: str, ability: str) -> int:
        rank = self.skills.get(skill, 0)
        half = self.proficiency // 2 if not rank and self.calling == "吟游诗人" and self.level >= 2 else 0
        return self.modifier(ability) + rank * self.proficiency + half

    def save_bonus(self, ability: str) -> int:
        return self.modifier(ability) + (self.proficiency if ability in self.saves else 0)

    @property
    def spell_dc(self) -> int:
        return 8 + self.proficiency + self.modifier(self.spell_ability or "int")

    @property
    def spell_hit(self) -> int:
        return self.proficiency + self.modifier(self.spell_ability or "int")

    @property
    def initiative(self) -> int:
        return self.modifier("dex") + self.initiative_bonus

    def attack_bonus(self, attack: Attack) -> int:
        return self.modifier(attack.ability) + attack.bonus + (self.proficiency if attack.proficient else 0)


class FoeAttack(Part):
    name: Name
    hit: Small = 0
    dice: Line = ""
    kind: Line = "挥砍"
    ranged: bool = False
    reach: Line = "5 尺"
    save: Literal["", "str", "dex", "con", "int", "wis", "cha"] = ""  # the target saves instead of being hit
    dc: int = Field(default=10, ge=1, le=40)
    half: bool = False
    condition: Line = ""  # what a failed save, or the hit, leaves behind
    note: Line = ""


class FoeKind(Part):
    """One entry of the bestiary."""

    name: Name
    ac: int = Field(default=10, ge=1, le=40)
    hp: int = Field(default=5, ge=1, le=9999)
    speed: Count = 30
    scores: Scores = Field(default_factory=lambda: dict.fromkeys(ABILITIES, 10))
    saves: dict[str, Small] = Field(default_factory=dict)
    skills: dict[str, Small] = Field(default_factory=dict)
    attacks: list[FoeAttack] = Field(default_factory=list, max_length=8)
    halves: list[Line] = Field(default_factory=list)
    ignores: list[Line] = Field(default_factory=list)
    doubles: list[Line] = Field(default_factory=list)
    xp: Count = 0
    note: Prose = ""


class Foe(Creature):
    foe_id: str = Field(default_factory=lambda: new_id("foe"))
    kind: FoeKind
    friendly: bool = False
    hidden: bool = False  # the players have not noticed it yet
    captive: bool = False  # knocked out rather than killed

    @property
    def who(self) -> str:
        return self.foe_id

    @property
    def fights(self) -> bool:
        return bool(self.hp) and not self.friendly and not self.captive

    def save_bonus(self, ability: str) -> int:
        return self.kind.saves.get(ability, self.modifier(ability))

    @property
    def initiative(self) -> int:
        return self.modifier("dex")


# ---------------------------------------------------------------- the adventure
class SceneCheck(Part):
    check_id: str = Field(default_factory=lambda: new_id("check"))
    what: Line  # a skill or ability key
    dc: int = Field(default=12, ge=1, le=40)
    when: Line = ""  # what a hero would be doing
    passed: Prose = ""
    failed: Prose = ""


class FoeGroup(Part):
    kind: Line
    base: int = Field(default=0, ge=0, le=40)
    per_hero: float = Field(default=1, ge=0, le=10)
    hp_per_hero: int = Field(default=0, ge=0, le=500)  # one big foe grows with the party instead of bringing friends

    def count(self, heroes: int) -> int:
        return max(1, int(self.base + self.per_hero * heroes + 0.5))


class Reward(Part):
    reward_id: str = Field(default_factory=lambda: new_id("reward"))
    where: Line = ""
    items: list[Line] = Field(default_factory=list)
    gold: Count = 0


class Exit(Part):
    to: str
    how: Line = ""


class Scene(Part):
    scene_id: str = Field(default_factory=lambda: new_id("scene"))
    title: Name
    read_aloud: Prose = ""
    notes: Prose = ""
    checks: list[SceneCheck] = Field(default_factory=list, max_length=20)
    foes: list[FoeGroup] = Field(default_factory=list, max_length=10)
    fight_note: Prose = ""
    rewards: list[Reward] = Field(default_factory=list, max_length=12)
    exits: list[Exit] = Field(default_factory=list, max_length=12)


class Person(Part):
    name: Name
    about: Prose = ""


class Ending(Part):
    title: Name
    text: Prose = ""


class Adventure(Part):
    adventure_id: str = Field(default_factory=lambda: new_id("adventure"))
    title: Name
    hook: Prose = ""  # everyone reads this before the first session
    notes: Prose = ""
    levels: Line = ""
    length: Line = ""
    people: list[Person] = Field(default_factory=list, max_length=30)
    foe_kinds: list[FoeKind] = Field(default_factory=list, max_length=60)
    scenes: list[Scene] = Field(default_factory=list, min_length=1, max_length=60)
    endings: list[Ending] = Field(default_factory=list, max_length=12)

    def scene(self, scene_id: str) -> Scene | None:
        return next((one for one in self.scenes if one.scene_id == scene_id), None)


# ---------------------------------------------------------------- the table
class Deed(Part):
    """Something a player wrote, waiting for the DM."""

    deed_id: str = Field(default_factory=lambda: new_id("deed"))
    hero_id: str
    text: Prose
    private: bool = False
    at: datetime = Field(default_factory=now)


class Ask(Part):
    """A roll somebody at the table still has to make."""

    ask_id: str = Field(default_factory=lambda: new_id("ask"))
    group_id: str = ""
    hero_id: str
    kind: Literal["check", "save", "initiative", "death", "concentration"] = "check"
    what: Line = ""
    dc: int | None = Field(default=None, ge=1, le=60)
    mode: Mode = "normal"
    tell: bool = True  # say at once whether it worked
    reason: Line = ""
    check_id: str = ""
    dice: Line = ""  # damage when it fails
    kind_of_damage: Line = ""
    half: bool = False
    condition: Line = ""


class Result(Part):
    """A finished roll the DM has not answered yet."""

    result_id: str = Field(default_factory=lambda: new_id("result"))
    hero_id: str
    what: Line
    total: int
    dc: int | None = None
    good: bool | None = None
    reason: Line = ""
    check_id: str = ""


class Entry(Part):
    """One line of the table's record. ``dm_text`` is only ever for the DM."""

    entry_id: str = Field(default_factory=lambda: new_id("entry"))
    at: datetime = Field(default_factory=now)
    kind: Literal["say", "deed", "roll", "fight", "note", "scene", "loot"] = "note"
    who: str = ""  # hero id, foe id, "dm" or nothing
    text: Prose = ""
    dm_text: Prose = ""
    only: list[str] | None = None  # hero ids; None is everyone at the table; an empty list is the DM alone
    face: int | None = None
    total: int | None = None
    good: bool | None = None


class Turn(Part):
    who: str
    initiative: int
    bonus: int = 0


class Fight(Part):
    round: int = Field(default=0, ge=0)  # 0 while people still roll initiative
    order: list[Turn] = Field(default_factory=list)
    at: int = Field(default=0, ge=0)
    spent: list[Literal["动作", "附赠动作", "移动"]] = Field(default_factory=list)
    reacted: list[str] = Field(default_factory=list)
    surprised: list[str] = Field(default_factory=list)

    @property
    def current(self) -> str:
        return self.order[self.at].who if self.round and self.order else ""


class Table(Part):
    table_id: str
    version: int = Field(default=1, ge=1)
    title: Name
    dm_name: Name = "主持人"
    edition: Literal["2014", "2024"] = "2014"
    status: Literal["lobby", "playing", "ended"] = "lobby"
    adventure: Adventure
    scene_id: str = ""
    visited: list[str] = Field(default_factory=list)
    done_checks: list[str] = Field(default_factory=list)
    given: list[str] = Field(default_factory=list)
    heroes: list[Hero] = Field(default_factory=list, max_length=MAX_HEROES)
    foes: list[Foe] = Field(default_factory=list, max_length=60)
    fight: Fight | None = None
    deeds: list[Deed] = Field(default_factory=list)
    asks: list[Ask] = Field(default_factory=list)
    results: list[Result] = Field(default_factory=list)
    log: list[Entry] = Field(default_factory=list)
    short_rest: bool = False
    fight_xp: int = Field(default=0, ge=0, le=999999)  # what the last fight was worth, not given out yet
    dm_notes: Prose = ""
    ending: Ending | None = None
    came_from: str = ""
    same_as: int | None = None  # after an undo: the version this one repeats
    seen: list[str] = Field(default_factory=list)  # one-time keys of forms that already counted
    created_at: datetime = Field(default_factory=now)

    @property
    def scene(self) -> Scene:
        return self.adventure.scene(self.scene_id) or self.adventure.scenes[0]

    def hero(self, hero_id: str) -> Hero | None:
        return next((one for one in self.heroes if one.hero_id == hero_id), None)

    def foe(self, foe_id: str) -> Foe | None:
        return next((one for one in self.foes if one.foe_id == foe_id), None)

    def creature(self, who: str) -> Hero | Foe | None:
        return self.hero(who) or self.foe(who)

