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
Ability = Literal["", "str", "dex", "con", "int", "wis", "cha"]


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
    magic: bool = False  # magic, or silver, without a bonus
    dice: Line = "1d6"
    both_hands: Line = ""  # damage when held in two hands
    finesse: bool = False
    light: bool = False
    ammo: Line = ""  # what it shoots
    add_ability: bool = True
    kind: Line = "挥砍"
    ranged: bool = False
    reach: Line = "5 尺"
    note: Line = ""


class Spell(Part):
    spell_id: str = Field(default_factory=lambda: new_id("spell"))
    name: Name
    level: int = Field(default=0, ge=0, le=9)
    how: Literal["attack", "save", "heal", "hit", "sleep", "effect"] = "effect"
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
    condition: Line = ""  # left on whoever fails the save, or on the targets of an effect
    rounds: int = Field(default=0, ge=0, le=600)  # how long that lasts; 0 is until something ends it
    again: bool = False  # a new save at the end of each turn
    ritual: bool = False
    reach: Line = ""
    cast: Line = "动作"
    note: Line = ""


class Resource(Part):
    resource_id: str = Field(default_factory=lambda: new_id("resource"))
    name: Name
    most: Count = 1
    left: Count = 1
    rest: Literal["short", "one", "long", ""] = "long"  # ``one``: one comes back after a short rest, all after a long one


class Feature(Part):
    name: Line
    note: Prose = ""


class Item(Part):
    item_id: str = Field(default_factory=lambda: new_id("item"))
    name: Name
    count: int = Field(default=1, ge=1, le=9999)
    uses: int = Field(default=0, ge=0, le=100)  # left in one that is already begun
    note: Line = ""
    worn: bool = False  # its armour class counts


class Condition(Part):
    """A condition, or the help and hindrance of a spell or a friend."""

    name: Line
    rounds: int | None = Field(default=None, ge=1, le=600)
    by: str = ""  # who brought it about
    held: Line = ""  # the spell behind it; when its caster stops concentrating on that, it goes
    save: Ability = ""  # may be shaken off with this save at the end of each of its turns
    dc: int = Field(default=10, ge=1, le=60)
    dice: Line = ""  # a die to add, or damage to come
    hp: Count = 0  # more hit points at most while it lasts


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

    @property
    def guard(self) -> int:
        """The armour class at this moment."""
        names = set(self.condition_names)
        bark = next((int(one.dice or 16) for one in self.conditions if one.name == "树肤"), 0)
        cover = 5 if "大半掩体" in names else 2 if "半掩体" in names else 0
        return max(1, max(self.own_guard, bark) + cover + 2 * ("虔诚护盾" in names) + 2 * ("加速" in names) + 5 * ("护盾术" in names) - 2 * ("减速" in names))

    @property
    def own_guard(self) -> int:
        return self.ac

    @property
    def flies(self) -> bool:
        """In the air, rough ground costs nothing extra."""
        return self.has("飞行") or self.wings > 0

    @property
    def wings(self) -> int:
        """Feet in the air without a spell."""
        return 0

    @property
    def pace(self) -> int:
        """Feet in one move at this moment."""
        names = set(self.condition_names)
        if {"被擒抱", "束缚", "震慑", "麻痹", "石化", "昏迷"} & names:
            return 0
        speed = max(self.own_speed, self.wings, 60 * ("飞行" in names)) * (2 if "加速" in names else 1)
        return speed // 2 if "减速" in names else speed

    @property
    def own_speed(self) -> int:
        return self.speed


class FoeAttack(Part):
    name: Name
    hit: Small = 0
    dice: Line = ""
    kind: Line = "挥砍"
    also: Line = ""  # more damage of another type
    also_kind: Line = ""
    ranged: bool = False
    reach: Line = "5 尺"
    save: Ability = ""  # the target saves instead of being hit; or, with ``then``, after being hit
    then: bool = False
    dc: int = Field(default=10, ge=1, le=40)
    half: bool = False
    then_dice: Line = ""  # damage for whoever fails the save after a hit
    then_kind: Line = ""
    condition: Line = ""  # what a failed save, or the hit, leaves behind
    rounds: int = Field(default=10, ge=0, le=600)
    again: bool = False  # a new save at the end of each turn
    recharge: int = Field(default=0, ge=0, le=7)  # used up, and back on this face of a d6 or higher; 7 is once a fight
    note: Line = ""


class Shape(Part):
    """The beast a druid has become."""

    name: Name
    ac: int = Field(default=10, ge=1, le=40)
    max_hp: int = Field(default=1, ge=0, le=9999)
    hp: int = Field(default=1, ge=0, le=9999)
    speed: Count = 30
    flies: Count = 0
    flyby: bool = False
    scores: Scores
    attacks: list[FoeAttack] = Field(default_factory=list, max_length=8)
    combo: list[Line] = Field(default_factory=list, max_length=8)
    note: Prose = ""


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
    style: Line = ""  # fighting style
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
    shape: Shape | None = None
    running: dict[str, int] = Field(default_factory=dict)  # spells that can be used again without a slot, and their ring
    shot: dict[str, int] = Field(default_factory=dict)  # arrows gone in this fight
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

    def modifier(self, ability: str) -> int:
        scores = self.shape.scores if self.shape and ability in {"str", "dex", "con"} else self.scores
        return modifier(scores[ability])

    def knows(self, feature: str) -> bool:
        return any(one.name == feature for one in self.features)

    @property
    def armored(self) -> bool:
        return not self.armor.startswith("无甲") and self.armor not in {"龙鳞（天生）", "法师护甲", ""}

    @property
    def own_guard(self) -> int:
        if self.shape:
            return self.shape.ac
        mage = 13 + self.modifier("dex") + (2 if self.shield else 0) + self.ac_bonus if self.has("法师护甲") and not self.armored else 0
        return max(self.ac, mage)

    @property
    def own_speed(self) -> int:
        return self.shape.speed if self.shape else self.speed

    @property
    def wings(self) -> int:
        return self.shape.flies if self.shape else self.speed if self.knows("龙翼") else 0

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
        blessed = max(1, self.modifier("cha")) if self.has("神圣武器") else 0
        return (self.modifier(attack.ability) + attack.bonus + (self.proficiency if attack.proficient else 0) + (2 if self.style == "箭术" and attack.ranged else 0)
                + blessed)


class FoeKind(Part):
    """One entry of the bestiary."""

    name: Name
    ac: int = Field(default=10, ge=1, le=40)
    hp: int = Field(default=5, ge=1, le=9999)
    speed: Count = 30
    flies: Count = 0  # speed in the air
    flyby: bool = False  # nobody can strike at it as it flies away
    scores: Scores = Field(default_factory=lambda: dict.fromkeys(ABILITIES, 10))
    saves: dict[str, Small] = Field(default_factory=dict)
    skills: dict[str, Small] = Field(default_factory=dict)
    attacks: list[FoeAttack] = Field(default_factory=list, max_length=8)
    halves: list[Line] = Field(default_factory=list)
    ignores: list[Line] = Field(default_factory=list)
    doubles: list[Line] = Field(default_factory=list)
    unmoved: list[Line] = Field(default_factory=list)  # conditions that never take hold
    sort: Line = ""  # 野兽, 不死, 邪魔 …
    combo: list[Line] = Field(default_factory=list, max_length=8)  # the attacks of one action, by name
    pack: bool = False  # advantage while a friend stands by
    gang: Line = ""  # more damage once a turn while a friend stands by, or with advantage
    plain: Literal["", "half", "none"] = ""  # what ordinary weapons do to it
    silver: bool = False  # silver works as well as magic
    bodiless: bool = False  # by the newer rules even a magic blade does only half
    tough: bool = False  # may stay up with one hit point instead of falling
    regrows: Count = 0  # hit points at the start of each turn
    burns: list[Line] = Field(default_factory=list)  # damage that stops that
    magic_proof: bool = False  # advantage on saves against spells
    xp: int = Field(default=0, ge=0, le=999999)
    note: Prose = ""


class Foe(Creature):
    foe_id: str = Field(default_factory=lambda: new_id("foe"))
    kind: FoeKind
    friendly: bool = False
    hidden: bool = False  # the players have not noticed it yet
    captive: bool = False  # knocked out rather than killed
    used: list[Line] = Field(default_factory=list)  # attacks that have to recharge
    burnt: bool = False  # does not regrow this turn

    @property
    def who(self) -> str:
        return self.foe_id

    @property
    def wings(self) -> int:
        return self.kind.flies

    @property
    def fights(self) -> bool:
        return bool(self.hp) and not self.friendly and not self.captive

    def save_bonus(self, ability: str) -> int:
        return self.kind.saves.get(ability, self.modifier(ability))

    @property
    def initiative(self) -> int:
        return self.modifier("dex")

    @property
    def sort(self) -> str:
        return self.kind.sort


class Ground(Part):
    """A simple map of squares, five feet each, for groups that like to see where everybody stands."""

    wide: int = Field(default=14, ge=6, le=24)
    high: int = Field(default=10, ge=6, le=20)
    walls: list[str] = Field(default_factory=list, max_length=480)  # "x,y"
    rough: list[str] = Field(default_factory=list, max_length=480)
    spots: dict[str, str] = Field(default_factory=dict)  # who stands where
    moved: int = Field(default=0, ge=0)  # feet, this turn
    dashed: int = Field(default=0, ge=0, le=5)
    leap: int = Field(default=0, ge=0, le=9999)  # feet a spell will carry whoever's turn it is
    free: list[str] = Field(default_factory=list)  # who has disengaged


# ---------------------------------------------------------------- the adventure
class SceneCheck(Part):
    check_id: str = Field(default_factory=lambda: new_id("check"))
    what: Line  # a skill or ability key
    dc: int = Field(default=12, ge=1, le=40)
    when: Line = ""  # what a hero would be doing
    passed: Prose = ""
    failed: Prose = ""

    @property
    def sure(self) -> bool:
        """Nobody can miss it: the book asks for no roll, and it says the same either way."""
        return bool(self.passed) and self.failed == self.passed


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
    ground: Ground | None = None  # drawn beforehand
    fight_note: Prose = ""
    meant_for: int = Field(default=0, ge=0, le=20)  # the level everybody should have by the time they get here
    rewards: list[Reward] = Field(default_factory=list, max_length=12)
    exits: list[Exit] = Field(default_factory=list, max_length=12)


class Person(Part):
    name: Name
    about: Prose = ""
    tells: list[Line] = Field(default_factory=list, max_length=8, exclude_if=lambda value: not value)  # What they say to anybody who asks, in their own words.


class Ending(Part):
    title: Name
    text: Prose = ""


class Adventure(Part):
    adventure_id: str = Field(default_factory=lambda: new_id("adventure"))
    title: Name
    hook: Prose = ""  # everyone reads this before the first session
    notes: Prose = ""
    levels: Line = ""
    start_level: int = Field(default=1, ge=1, le=20)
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


class Harm(Part):
    amount: Count
    kind: Line = ""


class Ask(Part):
    """A roll somebody at the table still has to make, or a blow they may still answer."""

    ask_id: str = Field(default_factory=lambda: new_id("ask"))
    group_id: str = ""
    hero_id: str
    kind: Literal["check", "save", "initiative", "death", "concentration", "hit", "chance"] = "check"
    what: Line = ""
    dc: int | None = Field(default=None, ge=1, le=9999)  # half of a huge blow, to keep concentrating
    mode: Mode = "normal"
    tell: bool = True  # say at once whether it worked
    reason: Line = ""
    check_id: str = ""
    dice: Line = ""  # damage when it fails
    kind_of_damage: Line = ""
    half: bool = False
    condition: Line = ""
    rounds: int = Field(default=10, ge=0, le=600)
    again: bool = False
    held: Line = ""  # the spell behind it
    sheds: Line = ""  # the condition that a good roll shakes off
    magic: bool = False
    together: bool = False  # the group makes it when half of them do
    by: str = ""  # whose attack or spell this is
    total: int = 0  # a hit: what was rolled,
    crit: bool = False
    ranged: bool = False
    harm: list[Harm] = Field(default_factory=list)  # and what it does unless it is answered
    place: int = -1  # which attack of that foe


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
    group_id: str = ""  # rolled together with the others of this group


class Entry(Part):
    """One line of the table's record. ``dm_text`` is only ever for the DM."""

    entry_id: str = Field(default_factory=lambda: new_id("entry"))
    at: datetime = Field(default_factory=now)
    kind: Literal["say", "deed", "roll", "fight", "note", "scene", "loot", "talk"] = "note"  # "talk" is said across the table, not in the story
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


class Chance(Part):
    foe_id: str
    hero_id: str


class Fight(Part):
    round: int = Field(default=0, ge=0)  # 0 while people still roll initiative
    order: list[Turn] = Field(default_factory=list)
    at: int = Field(default=0, ge=0)
    spent: list[Literal["动作", "附赠动作", "移动"]] = Field(default_factory=list)
    reacted: list[str] = Field(default_factory=list)
    surprised: list[str] = Field(default_factory=list)
    actions: int = Field(default=1, ge=0, le=5)  # in this turn
    swings: int = Field(default=0, ge=0, le=20)  # blows left in the attack action already begun
    extra: int = Field(default=0, ge=0, le=20)  # blows left in the bonus action already paid for
    once: list[Line] = Field(default_factory=list)  # what works once a turn and has been used
    cast: list[int] = Field(default_factory=list)  # rings of the spells cast this turn
    aimed: dict[str, str] = Field(default_factory=dict)  # whom each creature went for last
    stubborn: dict[str, int] = Field(default_factory=dict)  # how often somebody's rage kept them up
    chances: list[Chance] = Field(default_factory=list)  # heroes who walked away from a foe
    ground: Ground | None = None

    @property
    def current(self) -> str:
        return self.order[self.at].who if self.round and self.order else ""


class Sitting(Part):
    """Which places the local AI has taken over, and how far it has got. Off unless the host switches it on."""

    dm: bool = False
    seats: list[str] = Field(default_factory=list, max_length=MAX_HEROES)
    tempers: dict[str, str] = Field(default_factory=dict)  # by hero
    met: list[str] = Field(default_factory=list)  # scenes whose foes have come out
    told: str = ""  # the last line of the record that has been put into words
    quiet: int = Field(default=0, ge=0)  # rounds without a step forward
    heard: str = ""  # the last question across the table that has been dealt with
    along: list[str] = Field(default_factory=list, max_length=8)  # who from the story walks with the heroes

    @property
    def on(self) -> bool:
        return self.dm or bool(self.seats)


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
    sung: list[str] = Field(default_factory=list)  # who has had the bard's song in this rest
    day: int = Field(default=1, ge=1, le=9999)
    stash: list[Item] = Field(default_factory=list, max_length=80)  # what belongs to everybody
    stash_copper: int = Field(default=0, ge=0, le=99999999)
    shop: bool = False  # players may buy and sell by themselves
    shop_rate: int = Field(default=100, ge=10, le=1000)  # per cent of the usual price
    fight_xp: int = Field(default=0, ge=0, le=999999)  # what the last fight was worth, not given out yet
    dm_notes: Prose = ""
    ending: Ending | None = None
    came_from: str = ""
    same_as: int | None = None  # after an undo: the version this one repeats
    seen: list[str] = Field(default_factory=list)  # one-time keys of forms that already counted
    auto: Sitting | None = None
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

