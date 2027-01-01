"""What a creature does in its own turn when nobody at the table plays it: foes, helpers, and heroes the local AI sits in for.

Plain sense and the rules, and nobody is asked: no model decides a fight. Every blow goes through the same calls a person's buttons use."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Sequence
from typing import NamedTuple

from coc_runner.dnd.ground import Spot, apart, distances, write_spot
from coc_runner.dnd.magic import spell_range
from coc_runner.dnd.models import Ask, Attack, Foe, FoeAttack, Hero, Spell, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import HELPLESS, Amount, Refusal, read_amount

DONE = "动作"
_LOW = 1 / 3  # of the hit points: time to look after oneself
_WORTH_A_SLOT = 15  # hit points of a foe that deserve more than a cantrip
_FAST_HELP = "附赠动作"


class Plan(NamedTuple):
    worth: float
    spot: Spot | None  # where to walk first
    what: int | str  # which attack of a foe (-1 is all of them); the attack or spell of a hero
    prey: tuple[str, ...]


def mean(text: str) -> float:
    """What these dice come to on average."""
    if not text:
        return 0
    amount: Amount = read_amount(text)
    return sum(count * (sides + 1) / 2 for count, sides in amount.dice) + amount.flat


def _chance(bonus: int, guard: int) -> float:
    return min(.95, max(.05, (21 + bonus - guard) / 20))


# ---------------------------------------------------------------- who and where
def enemies(play: Play, me: Hero | Foe) -> list[Hero | Foe]:
    """Everybody this creature knows of and would strike at, those who still stand first."""
    if isinstance(me, Foe) and not me.friendly:
        friends: list[Hero | Foe] = [*(one for one in play.table.heroes if one.fate == "up" and one.hp), *(one for one in play.table.foes if one.friendly and one.hp and not one.hidden)]
        return [one for one in friends if not one.has("隐形")] or friends
    return [one for one in play.table.foes if one.fights and not one.hidden]


def _places(play: Play, who: str) -> list[Spot | None]:
    """Where it stands, then wherever it can walk, the nearest first. Without a map there is only one place."""
    here = play.spot(who)
    if here is None:
        return [None]
    ways = play.ways(who)
    return [here, *sorted(ways, key=lambda spot: (ways[spot][0], spot))]


def _gap(play: Play, spot: Spot | None, other: Hero | Foe) -> int:
    there = play.spot(other.who)
    return 5 if spot is None or there is None else apart(spot, there)


def _near(play: Play, me: Hero | Foe, spot: Spot | None) -> bool:
    return spot is not None and any(_gap(play, spot, other) <= 5 for other in enemies(play, me))


def _walk(play: Play, me: Hero | Foe, spot: Spot | None) -> None:
    if spot is not None and spot != play.spot(me.who):
        play.step(me.who, write_spot(spot))


def _closer(play: Play, me: Hero | Foe) -> None:
    """Nothing is in reach: go towards the nearest enemy."""
    there = enemies(play, me)
    places = [one for one in _places(play, me.who) if one is not None]
    if there and len(places) > 1:
        _walk(play, me, min(places, key=lambda spot: (min(_gap(play, spot, other) for other in there), places.index(spot))))


# ---------------------------------------------------------------- foes and helpers
def _foe_blows(foe: Foe) -> Iterator[tuple[int, list[FoeAttack]]]:
    named = {one.name: one for one in foe.kind.attacks}
    combo = [named[name] for name in foe.kind.combo if name in named]
    if combo:
        yield -1, combo
    for place, one in enumerate(foe.kind.attacks):
        if one.name not in foe.used:
            yield place, [one]


def _foe_plans(play: Play, foe: Foe) -> Iterator[Plan]:
    there, aimed = enemies(play, foe), play.table.fight.aimed.get(foe.who) if play.table.fight else None
    for steps, spot in enumerate(_places(play, foe.who)):
        crowded = _near(play, foe, spot)
        for place, blows in _foe_blows(foe):
            hit = [other for other in there if all(_lands(one, _gap(play, spot, other)) for one in blows)]
            if not hit:
                continue
            first = blows[0]
            many = len(blows) == 1 and bool(first.save) and not first.then
            for other in hit:
                worth = 0.0
                for one in blows:
                    chance = .6 if many else _chance(one.hit, other.guard)
                    flies = one.ranged or _gap(play, spot, other) > distances(one.reach, one.ranged)[0]
                    worth += (mean(one.dice) + mean(one.also) + 2 * bool(one.condition)) * chance * (.6 if flies and crowded else 1)
                prey = (other.who,)
                if many:
                    others = [one for one in hit if one is not other][:2]
                    prey, worth = (other.who, *(one.who for one in others)), worth * (1 + len(others))
                # Whoever it is already fighting, then whoever is close to falling, then the shorter way.
                yield Plan(worth * (1.15 if other.who == aimed else 1) * (1.1 if other.hp <= worth else 1) - .01 * min(steps, 60), spot, place, prey)


def _lands(one: FoeAttack, gap: int) -> bool:
    arm, _, far = distances(one.reach, one.ranged)
    return gap <= max(arm, far)


def foe_acts(play: Play, foe: Foe) -> None:
    """One action and the way to it. The turn itself goes on with ``next_turn`` once every answer is in."""
    fight = play.table.fight
    assert fight is not None
    fight.spent = [*fight.spent, DONE]
    if HELPLESS & set(foe.condition_names):
        return
    plan = max(_foe_plans(play, foe), default=None, key=lambda one: one.worth)
    if plan is None:
        _closer(play, foe)
        return
    _walk(play, foe, plan.spot)
    if foe.hp:  # Somebody may have struck at it on the way.
        play.foe_attack(foe.foe_id, int(plan.what), plan.prey)


def foe_answers(play: Play) -> bool:
    """A hero walked away from a foe, and the foe strikes after them."""
    fight = play.table.fight
    for chance in fight.chances if fight else ():
        foe, hero = play.table.foe(chance.foe_id), play.table.hero(chance.hero_id)
        place = next((place for place, one in enumerate(foe.kind.attacks) if not one.ranged and not (one.save and not one.then) and one.name not in foe.used), None) if foe else None
        if foe and hero and foe.hp and hero.fate == "up" and place is not None and chance.foe_id not in fight.reacted and not HELPLESS & set(foe.condition_names):
            play.take_chance(chance.foe_id, chance.hero_id, place)
            return True
    return False


# ---------------------------------------------------------------- heroes the AI sits in for
def answer(play: Play, ask: Ask) -> None:
    """What this hero does about a blow, an opening, or a roll that is due."""
    hero, choice = play.hero(ask.hero_id), ""
    if ask.kind == "hit":
        choice = next(iter(play.answers(hero, ask.total, ranged=ask.ranged)), "")
    elif ask.kind == "chance":
        blows = [one for one in hero.attacks if not one.ranged] if not hero.shape else []
        choice = max(blows, key=lambda one: _harm(hero, one)).attack_id if blows and (foe := play.table.foe(ask.by)) and foe.hp else ""
    play.answer(ask.ask_id, hero_id=hero.hero_id, choice=choice, lent=play.lent(hero, "save" if ask.kind in {"save", "concentration"} else "check") if ask.kind in {"save", "check"} else ())


def _harm(hero: Hero, one: Attack) -> float:
    return mean(one.dice) + one.bonus + (hero.modifier(one.ability) if one.add_ability else 0) + 2 * (hero.has("狂暴") and not one.ranged)


def _ring(hero: Hero, spell: Spell) -> int | None:
    """The smallest slot that will carry it; nothing when there is none."""
    return 0 if not spell.level else next((ring for ring, slot in sorted(hero.slots.items()) if ring >= spell.level and slot.left), None)


def _spells(hero: Hero, *hows: str) -> list[Spell]:
    if hero.shape or hero.has("狂暴"):
        return []
    return [one for one in hero.spells if one.how in hows and _ring(hero, one) is not None and one.cast in {"", "动作", "附赠动作"}]


def _help_somebody(play: Play, hero: Hero, *, kind: bool) -> bool:
    """Get a friend back up, or oneself away from the edge. True when that took the action."""
    down = [one for one in play.table.heroes if one.fate == "dying"]
    weak = [one for one in play.table.heroes if one.fate == "up" and one.hp < one.max_hp * (.5 if kind and one is not hero else _LOW)]
    wanted = [*down, *sorted(weak, key=lambda one: one.hp / one.max_hp)]
    for friend in wanted:
        for spell in sorted(_spells(hero, "heal"), key=lambda one: (one.cast != _FAST_HELP, one.level)):
            far = spell_range(spell)
            spot = next((spot for spot in _places(play, hero.who) if far is None or _gap(play, spot, friend) <= far or friend is hero), None)
            if spot is None and play.ground:
                continue
            _walk(play, hero, spot)
            play.cast(hero.hero_id, spell.spell_id, targets=[friend.who])
            return spell.cast != _FAST_HELP
        hands = next((one for one in hero.resources if one.name == "圣疗" and one.left), None)
        spot = next((spot for spot in _places(play, hero.who) if _gap(play, spot, friend) <= 5 or friend is hero), None)
        if spot is None and play.ground:
            continue
        if hands:
            _walk(play, hero, spot)
            play.use(hero.hero_id, hands.resource_id, count=min(hands.left, max(1, friend.max_hp // 2)), target=friend.who)
            return not play.new_rules
        if friend in down:
            _walk(play, hero, spot)
            play.quick(hero.hero_id, "急救", target=friend.hero_id)
            return True
    return False


def patch_up(play: Play, helpers: Sequence[str]) -> None:
    """Between two fights, whoever can heal does it for friends at half their strength or less."""
    for hero in play.heroes(helpers):
        while hero.fate == "up":
            weak = [one for one in play.table.heroes if one.fate == "up" and one.hp <= one.max_hp / 2]
            hands = next((one for one in hero.resources if one.name == "圣疗" and one.left), None)
            spell = min(_spells(hero, "heal"), key=lambda one: one.level, default=None)
            if not weak or not hands and not spell:
                break
            friend = min(weak, key=lambda one: one.hp / one.max_hp)
            if hands:
                play.use(hero.hero_id, hands.resource_id, count=min(hands.left, max(1, friend.max_hp // 2)), target=friend.who)
            elif spell:
                play.cast(hero.hero_id, spell.spell_id, targets=[friend.who])


def _hero_plans(play: Play, hero: Hero) -> Iterator[Plan]:
    there, aimed = enemies(play, hero), play.table.fight.aimed.get(hero.who) if play.table.fight else None
    worth_it = len(there) > 2 or any(one.hp > _WORTH_A_SLOT for one in there)
    for steps, spot in enumerate(_places(play, hero.who)):
        crowded = _near(play, hero, spot)
        cost = .01 * min(steps, 60)
        for other in there:
            gap, liked = _gap(play, spot, other), 1.15 if other.who == aimed else 1
            weapons = [(f"shape:{place}", one.reach, one.ranged, mean(one.dice), one.hit) for place, one in enumerate(hero.shape.attacks)] if hero.shape else [
                (one.attack_id, one.reach, one.ranged, _harm(hero, one), hero.attack_bonus(one)) for one in hero.attacks if _loaded(hero, one)]
            for what, reach, ranged, harm, bonus in weapons:
                arm, near, far = distances(reach, ranged)
                if gap > max(arm, far):
                    continue
                flies = gap > arm
                worth = harm * _chance(bonus, other.guard) * (.6 if flies and (crowded or gap > near) else 1)
                yield Plan(worth * liked * (1.1 if other.hp <= harm else 1) - cost, spot, what, (other.who,))
            for spell in _spells(hero, "attack", "save", "hit"):
                far = spell_range(spell)
                if spell.level and not worth_it or far is not None and gap > far or not spell.dice:
                    continue
                chance = _chance(hero.spell_hit, other.guard) if spell.how == "attack" else 1 if spell.how == "hit" else min(.9, max(.1, (hero.spell_dc - 1 - other.save_bonus(spell.save or "dex")) / 20))
                shots = spell.shots if spell.how in {"attack", "hit"} else 1
                worth = mean(spell.dice) * shots * (chance + (1 - chance) / 2 * (spell.how == "save" and spell.half)) * (.6 if spell.how == "attack" and crowded else 1)
                yield Plan(worth * liked - cost, spot, spell.spell_id, (other.who,))


def _loaded(hero: Hero, one: Attack) -> bool:
    return not one.ammo or any(item.name == one.ammo and item.count for item in hero.items)


def hero_acts(play: Play, hero: Hero, *, kind: bool = False) -> None:
    """A whole turn for a hero nobody plays. ``kind``: looks after friends before they fall."""
    fight = play.table.fight
    assert fight is not None
    if hero.fate != "up" or HELPLESS & set(hero.condition_names):
        fight.spent = [*fight.spent, DONE]
        return
    if hero.has("倒地"):
        _try(lambda: play.quick(hero.hero_id, "站起来"))
    for name, wanted in (("狂暴", not hero.has("狂暴")), ("回气", hero.hp < hero.max_hp / 2)):
        power = next((one for one in hero.resources if one.name == name and one.left), None)
        if power and wanted and enemies(play, hero):
            _try(lambda power=power: play.use(hero.hero_id, power.resource_id))  # type: ignore[misc]
    if _help_somebody(play, hero, kind=kind):
        fight.spent = [*fight.spent, DONE] if DONE not in fight.spent else fight.spent
        return
    for _ in range(6):  # No turn holds more blows than that.
        plan = max(_hero_plans(play, hero), default=None, key=lambda one: one.worth)
        if plan is None or play.table.fight is None or hero.fate != "up":
            break
        _walk(play, hero, plan.spot)
        if any(one.spell_id == plan.what for one in hero.spells):
            play.cast(hero.hero_id, str(plan.what), targets=plan.prey)
        else:
            play.attack(hero.hero_id, str(plan.what), plan.prey[0])
        if not fight.swings:
            break
    else:
        fight.swings = 0
    if DONE not in fight.spent:
        _closer(play, hero)
        if enemies(play, hero):
            play.quick(hero.hero_id, "闪避")
        fight.spent = [*fight.spent, DONE] if DONE not in fight.spent else fight.spent


def _try(act: Callable[[], None]) -> None:
    """Nice to have; the turn goes on without it."""
    try:
        act()
    except Refusal:
        return


# ---------------------------------------------------------------- one step at a time
def over(play: Play) -> bool:
    """One side has nobody left who can fight."""
    return not any(one.fights for one in play.table.foes) or not any(one.fate == "up" and one.hp for one in play.table.heroes)


def waits_for(table: Table, seats: Collection[str], *, dm: bool) -> list[str] | None:
    """Which players a fight waits for, an empty list for the person who runs it, or nothing when it can go on by itself."""
    fight = table.fight
    if fight is None or any(one.hero_id in seats for one in table.asks):
        return None
    if table.asks:
        return list(dict.fromkeys(one.hero_id for one in table.asks))
    if dm and not (any(one.fights for one in table.foes) and any(one.fate == "up" and one.hp for one in table.heroes)):
        return None
    if table.hero(fight.current) and fight.current not in seats:
        return [fight.current]
    return None if fight.current in seats or dm else []


def go_on(play: Play, seats: Collection[str], *, dm: bool, kind: Collection[str] = ()) -> bool:
    """The next thing in a fight that nobody at the table has to do. ``seats``: heroes without a player; ``dm``: the foes too.

    False when somebody at the table is to act."""
    table, fight = play.table, play.table.fight
    if fight is None:
        return False
    if mine := next((one for one in table.asks if one.hero_id in seats), None):
        answer(play, mine)
        return True
    if dm and foe_answers(play):
        return True
    if table.asks:
        return False
    if over(play):
        if dm:
            play.end_fight()
        return dm
    current = table.creature(fight.current)
    if isinstance(current, Hero) and current.hero_id in seats:
        if DONE in fight.spent:
            play.next_turn(current.hero_id)
        else:
            hero_acts(play, current, kind=current.hero_id in kind)
        return True
    if isinstance(current, Foe) and dm:
        if DONE in fight.spent:
            play.next_turn()
        else:
            foe_acts(play, current)
        return True
    return False


__all__: Sequence[str] = ["DONE", "answer", "enemies", "foe_acts", "foe_answers", "go_on", "hero_acts", "mean", "over", "waits_for"]
