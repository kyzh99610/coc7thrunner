"""Casting: what it costs, whom it reaches, and what it does to them."""

from __future__ import annotations

from collections.abc import Sequence

from coc_runner.dnd.fighting import Fighting
from coc_runner.dnd.ground import apart, distances, spread
from coc_runner.dnd.models import Foe, Hero, Spell
from coc_runner.dnd.rules import Amount, Refusal, combine, read_amount, roll_amount
from coc_runner.dnd.spells import SPELLS, spell_facts

FREE = -1  # a scroll, a wand, or something the hero may do without a slot
QUICK_CASTS = frozenset({"动作", "附赠动作", "反应"})
# Spells that go on working: what using them once more costs in a turn. Nothing means they do it by themselves.
RUNNING = {
    "灵体武器": "附赠动作", "炽焰法球": "附赠动作", "灼热金属": "附赠动作", "猎人印记": "附赠动作", "妖术": "附赠动作", "召雷术": "动作", "吸血鬼之触": "动作", "日炎射线": "动作",
    "月华之光": "", "灵体卫士": "", "杀云术": "", "火墙术": "", "黑触手": "", "臭云术": "", "雪雨暴": "", "油腻术": "", "蛛网术": "",
}
MARKS = frozenset({"猎人印记", "妖术"})
ELEMENTS = {"七彩法球": ("火焰", "冷冻", "闪电", "雷鸣", "强酸", "毒素")}
RAISING = {"回生术": 1, "死者复活": 1, "复生术": 9999}
JUMPS = {"迷踪步": 30, "任意门": 500}
_CURES = ("麻痹", "目盲", "中毒", "耳聋")
_NOT_ALIVE = frozenset({"不死", "构装"})


def facts(spell: Spell, edition: str = "2014") -> Spell:
    """A card may hold a copy from before the book said this much about the spell. What the player changed stays."""
    if spell.name not in SPELLS:
        return spell
    known = spell_facts(spell.name, edition)
    missing = {field: getattr(known, field) for field in ("condition", "rounds", "again", "ritual") if not getattr(spell, field) and getattr(known, field)}
    if known.how == "sleep" and spell.how == "effect":
        missing["how"] = "sleep"
    return spell.model_copy(update=missing) if missing and (spell.how == known.how or "how" in missing) else spell


def spell_range(spell: Spell) -> int | None:
    """Feet from the caster to the farthest square it can touch; nothing when it goes anywhere."""
    if "触摸" in spell.reach:
        return 5
    if not spell.reach or "不限" in spell.reach or " 里" in spell.reach:
        return None
    if spell.reach == "自己":
        return 0
    return distances(spell.reach, True)[2] + (0 if spell.reach.startswith("自己") else spread(spell.reach))


class Magic(Fighting):
    def cast(
        self, hero_id: str, spell_id: str, *, ring: int = 0, targets: Sequence[str] = (), mode: str = "normal", extra: str = "",
        ritual: bool = False, again: bool = False, around: str = "", element: str = "", lent: Sequence[str] = (), inspired: bool = False,
    ) -> None:
        """``ring``: which slot to burn; 0 takes the smallest one, ``FREE`` none. ``again``: use a spell that is still going on.

        ``around``: on the map, everybody close enough to this creature."""
        hero = self.hero(hero_id)
        self.awake(hero)
        spell = next((one for one in hero.spells if one.spell_id == spell_id), None)
        if spell is None:
            raise Refusal("先选一个法术。")
        spell = facts(spell, self.table.edition)
        self._may_cast(hero, spell, ritual)
        if spell.name in ELEMENTS and element in ELEMENTS[spell.name]:
            spell = spell.model_copy(update={"kind": element})
        prey = self._spell_targets(hero, spell, targets, around)
        added = [*([read_amount(extra, what="再加")] if extra.strip() else []), *(self.borrow(hero, lent, "attack") if spell.how == "attack" else [])]
        if spell.how == "attack":
            mode = combine(mode, "advantage" if self._inspire(hero, inspired) else "normal")
        if again:
            if spell.name not in hero.running:
                raise Refusal(f"{spell.name}已经结束了。")
            ring, cost = hero.running[spell.name], RUNNING.get(spell.name, "动作")
            if spell.name in MARKS:
                self._move_mark(hero, spell.name)
        else:
            ring, cost = self._pay_slot(hero, spell, ring, free=ritual), "" if ritual else spell.cast
        remarks = [self._spend(hero, cost) if cost in QUICK_CASTS else "", "" if again else self._two_spells(hero, spell, ring)]
        aim = f"，目标是{'、'.join(one.name for one in prey)}" if prey else ""
        higher = f"（{ring} 环）" if spell.level and ring > spell.level else ""
        verb = f"{hero.name}的{spell.name}还在继续" if again else f"{hero.name}施放{spell.name}{higher}"
        self.note("fight", f"{verb}{aim}。" + (f"{spell.note}" if spell.how == "effect" and not again else ""), who=hero.who, dm="，".join(one for one in remarks if one))
        self._unseen_no_more(hero)
        if not again:
            if spell.concentration:
                self.concentrate(hero, spell.name)
            if spell.name in RUNNING and (self.table.fight or spell.concentration):
                hero.running = {**hero.running, spell.name: ring}
        if spell.name in JUMPS and self.ground and self.table.fight and self.table.fight.current == hero.who:
            self.ground.leap = JUMPS[spell.name]
        self._spell_lands(hero, spell, ring, prey, mode, added)

    # ------------------------------------------------------------ before it goes off
    def _may_cast(self, hero: Hero, spell: Spell, ritual: bool) -> None:
        if hero.has("狂暴"):
            raise Refusal("狂暴的时候不能施法。")
        if hero.shape and not hero.knows("野兽施法"):
            raise Refusal("变成野兽的时候不能施法。")
        if ritual and not spell.ritual:
            raise Refusal(f"{spell.name}不能当仪式放。")
        if self.table.fight and ritual:
            raise Refusal("仪式要十分钟，打架的时候来不及。")
        if self.table.fight and spell.cast and spell.cast not in QUICK_CASTS:
            raise Refusal(f"{spell.name}要念 {spell.cast}，打架的时候来不及。".replace("  ", " "))

    def _spell_targets(self, hero: Hero, spell: Spell, targets: Sequence[str], around: str) -> list[Hero | Foe]:
        chosen = list(dict.fromkeys(one for one in targets if one))
        if around:
            if self.ground is None:
                raise Refusal("没有战斗地图，要自己勾上波及到谁。")
            self._within(hero, spell, [self._target(around, hero)])
            chosen += [one.who for one in self.caught(around, max(5, spread(spell.reach))) if one.who not in chosen and not (isinstance(one, Foe) and one.hidden)]
            if spell.name in {"灵体卫士"}:
                chosen = [one for one in chosen if self.table.hero(one) is None]
        if spell.name in RAISING:
            prey: list[Hero | Foe] = [self.hero(one) for one in chosen]
        else:
            prey = [self._target(one, hero) for one in chosen]
        if not prey and spell.how == "effect" and spell.condition and spell.name not in MARKS:
            prey = [hero]
        if not prey and (spell.how != "effect" or spell.name in MARKS or spell.name in RAISING):
            raise Refusal(f"{spell.name}要选目标。")
        if not around:
            self._within(hero, spell, prey)
        return prey

    def _within(self, hero: Hero, spell: Spell, prey: Sequence[Hero | Foe]) -> None:
        far = spell_range(spell)
        here = self.spot(hero.who)
        for one in prey:
            there = self.spot(one.who)
            if far is not None and here and there and apart(here, there) > far:
                raise Refusal(f"够不着：{one.name}在 {apart(here, there)} 尺外，{spell.name}最远 {far} 尺。")

    def _pay_slot(self, hero: Hero, spell: Spell, ring: int, *, free: bool) -> int:
        if not spell.level or free or ring == FREE:
            return spell.level
        ring = ring or min((one for one, slot in hero.slots.items() if one >= spell.level and slot.left), default=0)
        slot = hero.slots.get(ring)
        if ring < spell.level or slot is None or not slot.left:
            raise Refusal(f"没有能放{spell.name}的法术位了。")
        slot.left -= 1
        return ring

    def _two_spells(self, hero: Hero, spell: Spell, ring: int) -> str:
        """Both editions limit a second spell in the same turn. The DM decides whether to insist."""
        fight = self.table.fight
        if fight is None or fight.current != hero.who or spell.cast == "反应":
            return ""
        before, quick = fight.cast, spell.cast == "附赠动作"
        fight.cast = [*before, ring + 10 * quick]  # tens: cast as a bonus action
        if self.new_rules:
            return "一轮里只能花一个法术位施法" if ring and any(one % 10 for one in before) else ""
        if quick and any(one % 10 for one in before) or ring and any(one >= 10 for one in before):
            return "用附赠动作施法的那一轮，另一个法术只能是戏法"
        return ""

    def _move_mark(self, hero: Hero, mark: str) -> None:
        for other in self.everybody():
            if any(one.name == mark and one.by == hero.who for one in other.conditions):
                if other.hp:
                    raise Refusal(f"{other.name}还没倒下，{mark}挪不走。")
                self.set_condition(other.who, mark, on=False, quiet=True, by=hero.who)

    # ------------------------------------------------------------ what it does
    def _power(self, hero: Hero, spell: Spell, ring: int) -> tuple[Amount, int]:
        """The dice of one hit, and how many hits there are."""
        steps = 1 + sum(hero.level >= mark for mark in (5, 11, 17))
        over = max(0, ring - spell.level)
        power = read_amount(spell.dice, what=spell.name) if spell.dice else Amount(())
        if spell.grows == "dice":
            power = power.times(steps)
        if spell.more:
            for _ in range(over):
                power = power.plus(read_amount(spell.more, what=spell.name))
        if spell.add_ability:
            power = power.plus(Amount((), hero.modifier(hero.spell_ability or "int")))
        return power, spell.shots + spell.more_shots * over + (steps - 1 if spell.grows == "shots" else 0)

    def spell_dc(self, hero: Hero) -> int:
        return hero.spell_dc + hero.has("先天术法")

    def _spell_lands(self, hero: Hero, spell: Spell, ring: int, prey: Sequence[Hero | Foe], mode: str, added: Sequence[Amount]) -> None:
        power, shots = self._power(hero, spell, ring)
        if spell.how == "attack":
            self._spell_attacks(hero, spell, power, shots, prey, mode, added)
        elif spell.how == "hit":
            for place, one in enumerate(prey):
                count = shots // len(prey) + (place < shots % len(prey))
                if count:
                    self._hurt(one, [(sum(roll_amount(power, self.dice).total for _ in range(count)), spell.kind)], cause=spell.name, by=hero)
        elif spell.how == "save":
            total = roll_amount(power, self.dice).total if spell.dice else 0
            half = spell.half or not spell.level and hero.knows("强力戏法")
            for one in prey:
                self._demand(one, what=spell.save or "dex", dc=self.spell_dc(hero), reason=spell.name, dice=str(total) if total else "", kind_of_damage=spell.kind,
                             half=half, condition=spell.condition, rounds=spell.rounds, again=spell.again, held=spell.name, magic=True, by=hero.who)
        elif spell.how == "heal":
            self._spell_heals(hero, spell, ring, power, prey)
        elif spell.how == "sleep":
            self._lull(hero, spell, roll_amount(power, self.dice).total, prey)
        else:
            self._spell_helps(hero, spell, ring, power, prey)

    def _spell_attacks(self, hero: Hero, spell: Spell, power: Amount, shots: int, prey: Sequence[Hero | Foe], mode: str, added: Sequence[Amount]) -> None:
        near = "触摸" in spell.reach
        mode = combine(mode, "advantage" if hero.has("先天术法") else "normal")
        for place in range(max(shots, len(prey))):
            one = prey[place % len(prey)]
            if not one.hp and isinstance(one, Foe):
                continue
            blow = self._throw_blow(hero, one, spell.name, hero.spell_hit, ranged=not near and spell.name != "灵体武器", mode=combine(mode, self._opening(hero, one)),
                                    extra=added)
            if blow is None:
                continue
            harm = self._harm(power, blow.crit)
            if blow.lands:
                taken = self._hurt(one, [(harm, spell.kind), *self._cursed(hero, one, blow.crit)], crit=blow.crit, by=hero)
                if spell.name == "吸血鬼之触" and taken:
                    self._heal(hero, taken // 2, spell.name)
                if spell.condition and one.hp:
                    self.set_condition(one.who, spell.condition, rounds=spell.rounds or None, by=hero.who, held=spell.name, quiet=True)
            elif spell.name == "酸液箭" or self.new_rules and not spell.level and hero.knows("强力戏法"):
                self._hurt(one, [(harm // 2, spell.kind)], cause="擦到一点", by=hero)

    def _spell_heals(self, hero: Hero, spell: Spell, ring: int, power: Amount, prey: Sequence[Hero | Foe]) -> None:
        full = sum(count * sides for count, sides in power.dice) + power.flat
        total = full if hero.knows("至高治疗") else roll_amount(power, self.dice).total
        devoted = 2 + ring if spell.level and hero.knows("生命信徒") else 0
        for one in prey:
            if isinstance(one, Foe) and one.sort in _NOT_ALIVE and not self.new_rules:
                self.note("fight", f"{spell.name}对{one.name}没有用。", who=one.who)
                continue
            self._heal(one, total + devoted, spell.name)
        if spell.level and hero.knows("蒙福医者") and any(one is not hero for one in prey):
            self._heal(hero, 2 + ring, "蒙福医者")

    def _lull(self, hero: Hero, spell: Spell, total: int, prey: Sequence[Hero | Foe]) -> None:
        """The older sleep: the weakest fall first, until the dice are used up."""
        self.note("roll", f"{spell.name}：一共能放倒 {total} 点生命。", who=hero.who)
        for one in sorted(prey, key=lambda one: one.hp):
            if one.has("昏迷") or not one.hp:
                continue
            fey = isinstance(one, Hero) and one.people in {"精灵", "半精灵"}
            if fey or isinstance(one, Foe) and (one.sort == "不死" or {"魅惑", "昏迷"} & set(one.kind.unmoved)):
                self.note("fight", f"{one.name}睡不着。", who=one.who)
                continue
            if one.hp > total:
                break
            total -= one.hp
            self.set_condition(one.who, "昏迷", rounds=10, by=hero.who, held=spell.name)
            self.set_condition(one.who, "倒地", quiet=True)

    def _spell_helps(self, hero: Hero, spell: Spell, ring: int, power: Amount, prey: Sequence[Hero | Foe]) -> None:
        """Spells without a roll. Most of them are a sentence the DM works with; the common ones do what they say."""
        name = spell.name
        if name in RAISING:
            for one in prey:
                self.bring_back(one.who, RAISING[name])
        elif name == "稳定伤势":
            for one in prey:
                self.steady(one.who)
        elif name == "虚假生命":
            self.lend_hp(hero, roll_amount(power, self.dice).total, name)
        elif name == "神莓术":
            self._pocket(hero, "神莓", 10, "每颗恢复 1 点生命")
        elif name == "次级复原术":
            for one in prey:
                cured = next((each for each in _CURES if one.has(each)), "")
                if cured:
                    self.set_condition(one.who, cured, on=False)
        elif name == "高等复原术":
            for one in prey:
                cured = next((each for each in ("石化", "魅惑") if one.has(each)), "")
                if cured:
                    self.set_condition(one.who, cured, on=False)
                elif isinstance(one, Hero) and one.exhaustion:
                    self.tire(one.hero_id, one.exhaustion - 1)
        elif spell.condition:
            more = self._gift(hero, spell, ring, power)
            for one in prey:
                if name == "法师护甲" and isinstance(one, Hero) and one.armored:
                    self.note("fight", f"{one.name}穿着甲，法师护甲不起作用。", who=one.who)
                self.set_condition(one.who, spell.condition, rounds=spell.rounds or None, by=hero.who, held=name, quiet=True, **more)
        elif spell.dice:
            self.note("roll", f"{name}：{roll_amount(power, self.dice).text}", who=hero.who)

    def _gift(self, hero: Hero, spell: Spell, ring: int, power: Amount) -> dict[str, object]:
        """What a helpful condition carries along."""
        ability = max(1, hero.modifier(hero.spell_ability or "int"))
        return {
            "援助": {"hp": 5 * (max(ring, 2) - 1)}, "神导": {"dice": "1d4"}, "抗力": {"dice": "1d4"}, "英雄气概": {"dice": str(ability)}, "庇护": {"dc": self.spell_dc(hero)},
            "灼热斩击": {"dice": str(power)}, "树肤": {"dice": "17" if self.new_rules else "16"},
        }.get(spell.condition, {})

    def tire(self, hero_id: str, level: int) -> None:
        raise NotImplementedError
