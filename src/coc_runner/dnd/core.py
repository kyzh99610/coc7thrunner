"""What every part of the game needs: finding people, writing the record, and rolling a d20 for somebody."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
import re

from coc_runner.dnd.gear import NEEDS_STRENGTH, plain
from coc_runner.dnd.models import Condition, Creature, Entry, Foe, Hero, Table
from coc_runner.dnd.rules import (
    ABILITIES, ARMOR, D20, HELPLESS, SKILLS, Amount, Dice, Refusal, check_mode, combine, read_amount, roll_d20, save_mode,
)

DM = "dm"
MOST_ENTRIES = 4000
# Which rolls a die from a friend may go into.
LENT = {"诗人激励": frozenset({"check", "save", "attack", "initiative", "concentration", "death"}), "神导": frozenset({"check", "initiative"}),
        "抗力": frozenset({"save", "concentration", "death"})}
_NEXT_TO_NUMBER = re.compile(r"(?<=[A-Za-z0-9])(?=[\u4e00-\u9fff])")


def check_name(what: str) -> str:
    if what in SKILLS:
        return f"{ABILITIES[SKILLS[what][1]]}（{SKILLS[what][0]}）"
    return ABILITIES.get(what, "检定")


class Core:
    def __init__(self, table: Table, dice: Dice) -> None:
        self.table, self.dice = table, dice

    @property
    def new_rules(self) -> bool:
        return self.table.edition == "2024"

    # ------------------------------------------------------------ finding people
    def hero(self, hero_id: str) -> Hero:
        hero = self.table.hero(hero_id)
        if hero is None:
            raise Refusal("这张桌子上没有这个人物。")
        return hero

    def foe(self, foe_id: str) -> Foe:
        foe = self.table.foe(foe_id)
        if foe is None:
            raise Refusal("它已经不在场了。")
        return foe

    def creature(self, who: str) -> Hero | Foe:
        creature = self.table.creature(who)
        if creature is None:
            raise Refusal("先选一个目标。")
        return creature

    def heroes(self, hero_ids: Iterable[str]) -> list[Hero]:
        chosen = [self.hero(one) for one in dict.fromkeys(hero_ids)]
        if not chosen:
            raise Refusal("先选至少一个人物。")
        return chosen

    def everybody(self) -> list[Hero | Foe]:
        return [*self.table.heroes, *self.table.foes]

    def going(self) -> None:
        if self.table.status != "playing":
            raise Refusal("还没开场。" if self.table.status == "lobby" else "这场冒险已经结束了。")

    def awake(self, hero: Hero) -> None:
        self.going()
        if hero.fate == "dead":
            raise Refusal(f"{hero.name}已经死了。")
        if hero.hp <= 0 or HELPLESS & set(hero.condition_names):
            raise Refusal(f"{hero.name}现在动不了。")

    def _standing(self) -> list[Hero]:
        return [hero for hero in self.table.heroes if hero.made and hero.fate != "dead"]

    def _target(self, who: str, by: Hero | None = None) -> Hero | Foe:
        prey = self.creature(who)
        if by is not None and isinstance(prey, Foe) and prey.hidden:
            raise Refusal("先选一个目标。")
        if isinstance(prey, Foe) and not prey.hp:
            raise Refusal(f"{prey.name}已经倒下了。")
        if isinstance(prey, Hero) and prey.fate == "dead":
            raise Refusal(f"{prey.name}已经死了。")
        return prey

    # ------------------------------------------------------------ the record
    def note(
        self, kind: str, text: str, *, who: str = "", dm: str = "", only: Sequence[str] | None = None, roll: D20 | None = None,
        good: bool | None = None,
    ) -> Entry:
        if kind not in {"say", "deed", "talk"}:
            text = _NEXT_TO_NUMBER.sub(" ", text)
        entry = Entry.model_validate({
            "kind": kind, "text": text, "who": who, "dm_text": dm, "only": None if only is None else list(only), "good": good,
            "face": roll.kept if roll else None, "total": roll.total if roll else None,
        })
        self.table.log.append(entry)
        del self.table.log[:-MOST_ENTRIES]
        return entry

    def _hidden(self, target: Creature) -> list[str] | None:
        return [] if isinstance(target, Foe) and target.hidden else None

    # ------------------------------------------------------------ a d20 for somebody
    def _weary(self, creature: Creature) -> int:
        return creature.exhaustion * 2 if isinstance(creature, Hero) and self.new_rules else 0

    def _tired(self, creature: Creature, level: int) -> bool:
        """The older rules give disadvantage from a certain level of exhaustion on."""
        return isinstance(creature, Hero) and creature.exhaustion >= level and not self.new_rules

    def pace(self, creature: Creature) -> int:
        """Feet in one move, with everything that slows or hurries."""
        pace = creature.pace
        if isinstance(creature, Hero) and not creature.shape and pace and not creature.people.startswith("矮人"):
            weak = NEEDS_STRENGTH.get(plain(creature.armor)[0], 0) > creature.scores["str"]
            pace = max(0, pace - 10) if weak else pace
        if isinstance(creature, Hero) and creature.exhaustion:
            if self.new_rules:
                return max(0, pace - 5 * creature.exhaustion)
            return 0 if creature.exhaustion >= 5 else pace // 2 if creature.exhaustion >= 2 else pace
        return pace

    @staticmethod
    def lent(hero: Creature, kind: str) -> list[str]:
        """Dice from friends that may go into a roll of this kind."""
        return [one.name for one in hero.conditions if one.dice and kind in LENT.get(one.name, ())]

    def borrow(self, hero: Creature, names: Sequence[str], kind: str) -> list[Amount]:
        """Put such dice into a roll. They are used up, except for the newer guidance, which lasts."""
        wanted = [one for one in hero.conditions if one.name in names and one.name in self.lent(hero, kind)]
        if len(wanted) < len(set(names)):
            raise Refusal("这颗骰子已经用掉了，或者加不到这里。")
        for one in wanted:
            if one.name == "神导" and self.new_rules:
                continue
            hero.conditions = [other for other in hero.conditions if other is not one]
            self._spell_over(one)
        return [read_amount(one.dice) for one in wanted]

    def _spell_over(self, one: Condition) -> None:
        """A spell that has given what it had to give is over, and its caster can let go of it."""
        caster = self.table.creature(one.by) if one.by else None
        if one.held and caster and caster.concentrating == one.held and not any(
                other.held == one.held and other.by == one.by for each in self.everybody() for other in each.conditions):
            caster.concentrating = ""

    @staticmethod
    def _inspire(hero: Hero, wanted: bool) -> bool:
        if wanted and not hero.inspiration:
            raise Refusal("你现在没有激励。")
        if wanted:
            hero.inspiration = False
        return wanted

    @staticmethod
    def _blessed(creature: Creature) -> list[Amount]:
        names = creature.condition_names
        return [*([read_amount("1d4")] if "祝福" in names else []), *([read_amount("-1d4")] if "灾祸" in names else [])]

    def _aura(self, creature: Creature) -> int:
        """What a paladin close by adds to every save."""
        if not isinstance(creature, Hero):
            return 0
        near = [one for one in self.table.heroes if one.knows("守护灵光") and one.hp and not HELPLESS & set(one.condition_names)
                and (one is creature or (self._gap(one, creature) or 0) <= (30 if one.level >= 18 else 10))]
        return max((max(1, one.modifier("cha")) for one in near), default=0)

    def _gap(self, one: Creature, other: Creature) -> int | None:
        """How many feet apart, when the table uses a map."""
        return None

    def save_roll(self, creature: Hero | Foe, ability: str, *, mode: str = "normal", extra: Sequence[Amount] = ()) -> D20:
        nimble = 0 if ability != "dex" else 5 * creature.has("大半掩体") + 2 * (creature.has("半掩体") - creature.has("减速"))
        return roll_d20(creature.save_bonus(ability) + self._aura(creature) - self._weary(creature) + nimble, self.dice,
                        mode=save_mode(mode, ability, creature.condition_names, tired=self._tired(creature, 3)),
                        extra=[*extra, *self._blessed(creature)], lucky=self._lucky(creature))

    @staticmethod
    def _lucky(creature: Creature) -> bool:
        return isinstance(creature, Hero) and creature.people.startswith("半身人")

    def _jack(self, hero: Hero) -> int:
        """A bard's half proficiency on any ability check, by the older rules."""
        return hero.proficiency // 2 if hero.calling == "吟游诗人" and hero.level >= 2 and not self.new_rules else 0

    def check_roll(self, hero: Hero, what: str, mode: str, extra: Sequence[Amount] = ()) -> D20:
        if what in SKILLS:
            ability = SKILLS[what][1]
            bonus = hero.skill_bonus(what, ability)
        elif what in ABILITIES:
            ability, bonus = what, hero.modifier(what) + self._jack(hero)
        else:
            raise Refusal("先选要掷什么。")
        if what == "stealth" and not hero.shape and ARMOR.get(plain(hero.armor)[0], (0, 0, False))[2]:
            mode = combine(mode, "disadvantage")
        roll = roll_d20(bonus - self._weary(hero), self.dice, extra=extra, lucky=self._lucky(hero),
                        mode=check_mode(mode, hero.condition_names, tired=self._tired(hero, 1), ability=ability),
                        floor=10 if hero.knows("可靠才能") and hero.skills.get(what) else 1)
        hero.conditions = [one for one in hero.conditions if one.name != "得到帮助"]
        return roll

    def foe_check(self, foe: Foe, what: str) -> D20:
        ability = SKILLS[what][1]
        return roll_d20(foe.kind.skills.get(what, foe.modifier(ability)), self.dice, mode=check_mode("normal", foe.condition_names, ability=ability))


def passive(creature: Hero | Foe, skill: str) -> int:
    if isinstance(creature, Hero):
        return 10 + creature.skill_bonus(skill, SKILLS[skill][1])
    return 10 + creature.kind.skills.get(skill, creature.modifier(SKILLS[skill][1]))
