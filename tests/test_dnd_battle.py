"""Rules of a fight beyond the plain blow: the map, creatures' own tricks, answers to a blow, classes with a weapon in hand."""
from __future__ import annotations

import pytest

from coc_runner.dnd.bestiary import BESTIARY, SHELVES
from coc_runner.dnd.cards import make_hero
from coc_runner.dnd.models import Hero
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import RATING_XP, STATES, Refusal, read_amount
from coc_runner.dnd.view import view_for
from tests.dnd_party import brawl, falls, fighter, told, wizard


def one_of(calling: str, name: str = "阿岚", *, people: str = "人类", **more: object) -> Hero:
    return make_hero(name=name, calling=calling, people=people, hero_id=f"hero-{name}", **more)  # type: ignore[arg-type]


def mapped(*heroes: Hero, foe: str = "哥布林", count: int = 1, edition: str = "2014", at: tuple[str, ...] = ("2,2",), foes_at: tuple[str, ...] = ("3,2",)) -> Play:
    """A fight on the map with everybody set down on purpose."""
    play = brawl(*heroes, foe=foe, count=count, edition=edition)
    play.lay_ground()
    for creature in play.everybody():
        play.table.fight.ground.spots.pop(creature.who)
    for creature, spot in zip([*play.table.heroes, *play.table.foes], (*at, *foes_at), strict=True):
        play.put(creature.who, spot)
    return play


def blow(play: Play, *faces: int, weapon: str = "", **more: object) -> None:
    hero = play.table.heroes[0]
    falls(play, *faces)
    arm = next((one for one in hero.attacks if weapon in one.name), hero.attacks[0])
    play.attack(hero.who, arm.attack_id, play.table.foes[0].who, **more)  # type: ignore[arg-type]
    assert not play.dice.faces  # type: ignore[attr-defined]


def tough(play: Play, hp: int = 200) -> None:
    for foe in play.table.foes:
        foe.max_hp = foe.hp = hp


# ---------------------------------------------------------------- the bestiary
def test_every_creature_can_be_put_down_and_used() -> None:
    assert sum(len(shelf) for shelf in SHELVES.values()) == len(BESTIARY) >= 150
    for kind in BESTIARY.values():
        names = [one.name for one in kind.attacks]
        assert len(set(names)) == len(names), kind.name
        assert set(kind.combo) <= set(names), kind.name
        assert kind.xp in RATING_XP.values() or not kind.xp, kind.name
        assert set(kind.unmoved) <= set(STATES), kind.name
        for attack in kind.attacks:
            for dice in (attack.dice, attack.also, attack.then_dice):
                assert not dice or read_amount(dice), (kind.name, attack.name)
            assert not attack.condition or attack.condition in STATES, (kind.name, attack.name)
            assert attack.save or not attack.then, (kind.name, attack.name)


def test_a_whole_action_goes_on_to_the_next_target_when_the_first_falls() -> None:
    play = brawl(fighter(), wizard(), foe="土匪头子", first=False)
    one, two = play.table.heroes
    one.hp, foe = 2, play.table.foes[0]
    assert foe.kind.combo and len(foe.kind.combo) == 3
    falls(play, 19, 3, 19, 3, 19, 1)
    play.foe_attack(foe.who, -1, [one.who, two.who])
    assert one.fate == "dying" and two.hp < two.max_hp and one.death_fails == 0


def test_breath_comes_back_only_on_the_right_face() -> None:
    play = brawl(fighter(), foe="红龙幼崽")
    foe, hero = play.table.foes[0], play.table.heroes[0]
    breath = next(place for place, one in enumerate(foe.kind.attacks) if one.recharge)
    play.next_turn()
    falls(play, *[1] * 7)
    play.foe_attack(foe.who, breath, [hero.who])
    assert play.table.asks[-1].kind == "save" and foe.used == [foe.kind.attacks[breath].name]
    with pytest.raises(Refusal, match="还没缓过来"):
        play.foe_attack(foe.who, breath, [hero.who])
    falls(play, 4)
    play.next_turn(), play.next_turn()
    assert foe.used
    falls(play, 5)
    play.next_turn(), play.next_turn()
    assert not foe.used


def test_a_troll_grows_back_until_fire_touches_it() -> None:
    play = brawl(fighter(), foe="巨魔")
    troll = play.table.foes[0]
    troll.hp = 40
    play.next_turn()
    assert troll.hp == 50
    play.next_turn()
    play.adjust(troll.who, "hurt", "5", kind="火焰")
    play.next_turn()
    assert troll.hp == 45
    play.next_turn(), play.next_turn()
    assert troll.hp == 55


def test_a_zombie_may_stay_on_its_feet_but_not_against_radiance() -> None:
    play = brawl(fighter(), foe="僵尸", count=2)
    one, two = play.table.foes
    falls(play, 19)  # 19 + 3 against 5 + 25
    play.adjust(one.who, "hurt", "25")
    assert one.hp == 0
    two.hp = 3
    falls(play, 20)
    play.adjust(two.who, "hurt", "10")
    assert two.hp == 1 and "没有倒下" in told(play)[0]
    play.adjust(two.who, "hurt", "10", kind="光耀")
    assert two.hp == 0


def test_a_pack_is_braver_together() -> None:
    play = mapped(fighter(), foe="狼", count=2, foes_at=("3,2", "9,9"))
    hero, (one, two) = play.table.heroes[0], play.table.foes
    play.next_turn()
    falls(play, 5)  # alone: a single die
    play.foe_attack(one.who, 0, [hero.who])
    play.put(two.who, "1,2")
    falls(play, 5, 6)  # with a friend at the hero's side: two
    play.foe_attack(one.who, 0, [hero.who])
    assert not play.dice.faces


@pytest.mark.parametrize(("edition", "arm", "bonus", "taken"), [
    ("2014", "长剑", 0, 0), ("2014", "长剑", 1, 5), ("2014", "银长剑", 0, 4), ("2024", "长剑", 0, 4),
])
def test_a_werewolf_laughs_at_ordinary_steel(edition: str, arm: str, bonus: int, taken: int) -> None:
    play = brawl(fighter(), foe="狼人", edition=edition)
    hero, foe = play.table.heroes[0], play.table.foes[0]
    hero.attacks[0].name, hero.attacks[0].bonus, before = arm, bonus, foe.hp
    hero.style = ""
    falls(play, 15, 1)
    play.attack(hero.who, hero.attacks[0].attack_id, foe.who)
    assert before - foe.hp == taken


# ---------------------------------------------------------------- the map
def test_steps_cost_feet_and_rough_ground_costs_double() -> None:
    play = mapped(fighter(), foes_at=("12,8",))
    hero = play.table.heroes[0]
    hero.speed = 25
    play.step(hero.who, "4,2")
    assert play.left_to_walk(hero.who) == 15
    for spot in ("5,1", "5,2", "5,3"):
        play.draw(spot, "rough")
    assert play.ways(hero.who)[(5, 2)][0] == 10 and (6, 2) in play.ways(hero.who)
    with pytest.raises(Refusal, match="走不到"):
        play.step(hero.who, "7,2")
    play.quick(hero.who, "冲刺")
    assert play.left_to_walk(hero.who) == 40


def test_walls_have_to_be_walked_around() -> None:
    play = mapped(fighter(), foes_at=("12,8",))
    hero = play.table.heroes[0]
    hero.speed = 25
    for row in range(0, 5):
        play.draw(f"3,{row}", "wall")
    assert (3, 2) not in play.ways(hero.who) and (4, 2) not in play.ways(hero.who)
    assert play.ways(hero.who)[(4, 5)][0] == 20  # down to the fourth row, and round the end of the wall
    with pytest.raises(Refusal, match="站着人"):
        play.draw("2,2", "wall")
    with pytest.raises(Refusal, match="站不下"):
        play.put(hero.who, "3,2")


def test_lying_down_means_crawling_and_getting_up_costs_half() -> None:
    play = mapped(fighter(), foes_at=("12,8",))
    hero = play.table.heroes[0]
    hero.speed = 30
    play.set_condition(hero.who, "倒地")
    assert play.ways(hero.who)[(3, 2)][0] == 10
    play.quick(hero.who, "站起来")
    assert not hero.has("倒地") and play.left_to_walk(hero.who) == 15


def test_wings_do_not_mind_the_ground() -> None:
    play = mapped(fighter(), foe="狮鹫", foes_at=("12,8",))
    griffon = play.table.foes[0]
    play.draw("11,8", "rough")
    play.next_turn()
    assert play.left_to_walk(griffon.who) == 80 and play.ways(griffon.who)[(11, 8)][0] == 5


def test_a_weapon_only_reaches_so_far() -> None:
    play = mapped(fighter(), foes_at=("4,2",))
    with pytest.raises(Refusal, match="10 尺外，最远 5 尺"):
        blow(play, weapon="长剑")
    play.dice.faces.clear()
    hero = play.table.heroes[0]
    assert not play.table.fight.spent
    play.put(hero.who, "3,2")
    blow(play, 2, weapon="长剑")


def test_shooting_with_an_enemy_at_your_elbow_is_hard() -> None:
    play = mapped(one_of("游侠"), foes_at=("3,2",))
    blow(play, 12, 3, weapon="弓")
    assert play.table.foes[0].hp == play.table.foes[0].max_hp


def test_walking_off_gives_an_opening_unless_one_breaks_away() -> None:
    play = mapped(fighter())
    hero, foe = play.table.heroes[0], play.table.foes[0]
    play.step(hero.who, "1,2")
    assert [(one.foe_id, one.hero_id) for one in play.table.fight.chances] == [(foe.who, hero.who)]
    falls(play, 18, 3)
    play.take_chance(foe.who, hero.who, 0)
    assert hero.hp < hero.max_hp and foe.who in play.table.fight.reacted
    with pytest.raises(Refusal, match="过去了"):
        play.take_chance(foe.who, hero.who, 0)
    careful = mapped(fighter())
    careful.quick(careful.table.heroes[0].who, "撤离")
    careful.step(careful.table.heroes[0].who, "1,2")
    assert not careful.table.fight.chances


def test_a_foe_that_walks_off_gives_the_hero_the_opening() -> None:
    play = mapped(fighter())
    hero, foe = play.table.heroes[0], play.table.foes[0]
    play.next_turn()
    play.step(foe.who, "6,2")
    ask = play.table.asks[-1]
    assert (ask.kind, ask.hero_id) == ("chance", hero.who)
    falls(play, 15, 5)
    play.answer(ask.ask_id, choice=hero.attacks[0].attack_id)
    assert not foe.hp and hero.who in play.table.fight.reacted


def test_nobody_learns_from_the_map_where_something_hides() -> None:
    play = mapped(fighter(), foe="哥布林", count=2, foes_at=("9,9", "4,2"))
    hero, lurking = play.table.heroes[0], play.table.foes[1]
    lurking.hidden = True
    seen = view_for(play.table, hero.who)
    assert (4, 2) in play.ways(hero.who) and lurking.who not in repr(seen)
    assert "4,2" not in {spot for _, spot in seen.fight.ground.spots.items()} and "4,2" in seen.fight.ground.ways
    play.step(hero.who, "4,2")
    assert not lurking.hidden and play.spot(hero.who)[0] == 3 and "撞见了" in " ".join(told(play, 3))


def test_a_ground_that_was_kept_is_there_next_time() -> None:
    play = mapped(fighter())
    play.draw("7,7", "wall"), play.draw("8,7", "rough")
    play.keep_ground()
    play.end_fight()
    play.dice.faces = [1]
    play.start_fight()
    ground = play.table.fight.ground
    assert (ground.walls, ground.rough, len(ground.spots)) == (["7,7"], ["8,7"], 2) and not play.table.scene.ground.spots


# ---------------------------------------------------------------- answers to a blow
def test_the_shield_spell_is_offered_only_when_it_helps() -> None:
    play = brawl(wizard(), first=False)
    hero, foe = play.table.heroes[0], play.table.foes[0]
    if not any(one.name == "护盾术" for one in hero.spells):
        from coc_runner.dnd.cards import known_spell
        hero.spells = [*hero.spells, known_spell("护盾术", "2014")]
    guard = hero.guard
    falls(play, guard - 4 + 5, 3)  # beats the armour class by five: no spell would help
    play.foe_attack(foe.who, 0, [hero.who])
    assert not play.table.asks and hero.hp < hero.max_hp
    hero.hp = hero.max_hp
    falls(play, guard - 4, 3)
    play.foe_attack(foe.who, 0, [hero.who])
    ask = play.table.asks[-1]
    assert ask.kind == "hit" and hero.hp == hero.max_hp
    slots = hero.slots[1].left
    play.answer(ask.ask_id, choice="护盾术")
    assert (hero.hp, hero.slots[1].left, hero.guard) == (hero.max_hp, slots - 1, guard + 5)
    falls(play, guard - 4)
    play.foe_attack(foe.who, 0, [hero.who])
    assert told(play)[0].endswith("没打中。") and not play.table.asks


def test_a_rogue_halves_one_blow_a_round() -> None:
    play = brawl(one_of("游荡者", level=5), foe="食人魔", first=False)
    hero, foe = play.table.heroes[0], play.table.foes[0]
    for left, asks in ((hero.max_hp - (8 + 4 + 4) // 2, 1), (hero.max_hp - 8 - 16, 0)):
        falls(play, 15, 8, 4)
        play.foe_attack(foe.who, 0, [hero.who])
        assert len(play.table.asks) == asks
        if asks:
            play.answer(play.table.asks[0].ask_id, choice="直觉闪避")
        assert hero.hp == left


# ---------------------------------------------------------------- classes with a weapon in hand
def test_sneak_attack_needs_a_reason_and_works_once_a_turn() -> None:
    play = brawl(one_of("游荡者", level=3), foe="食人魔")
    tough(play)
    foe = play.table.foes[0]
    blow(play, 15, 1)
    plain = 200 - foe.hp
    blow(play, 15, 1, 1, 1, flank=True, bonus_action=True)
    assert 200 - foe.hp == plain * 2 + 2
    blow(play, 15, 1, flank=True)
    assert 200 - foe.hp == plain * 3 + 2


def test_smite_burns_a_slot_only_on_a_hit() -> None:
    play = brawl(one_of("圣武士", level=5), foe="僵尸")
    hero, foe = play.table.heroes[0], play.table.foes[0]
    tough(play)
    before = hero.slots[1].left
    blow(play, 1, smite="1")
    assert hero.slots[1].left == before
    blow(play, 15, 1, 1, 1, 1, smite="1")  # weapon, then 2d8 and one more against the undead
    assert hero.slots[1].left == before - 1 and "至圣斩（1 环）" in " ".join(told(play, 3))
    play.next_turn(), play.next_turn()
    blow(play, 15, 1, smite="c1")
    assert hero.slots[1].left == before - 1


def test_a_reckless_barbarian_gives_as_good_as_they_get() -> None:
    play = brawl(one_of("野蛮人", level=2), foe="食人魔")
    tough(play)
    hero, foe = play.table.heroes[0], play.table.foes[0]
    rage = next(one for one in hero.resources if one.name == "狂暴")
    play.use(hero.who, rage.resource_id)
    blow(play, 2, 15, *[1] * len(_dice(hero)), reckless=True)
    assert foe.hp == 200 - len(_dice(hero)) - hero.modifier("str") - 2
    play.next_turn()
    falls(play, 2, 16, 8, 8)
    play.foe_attack(foe.who, 0, [hero.who])
    assert hero.hp == hero.max_hp - 10  # 20 blunt, halved
    with pytest.raises(Refusal, match="还不会"):
        other = brawl(fighter())
        blow(other, reckless=True)


def _dice(hero: Hero) -> list[int]:
    return [sides for count, sides in read_amount(hero.attacks[0].dice).dice for _ in range(count)]


def test_the_attack_action_holds_as_many_blows_as_the_level() -> None:
    play = brawl(fighter(level=5), foe="食人魔")
    tough(play)
    hero = play.table.heroes[0]
    blow(play, 1), blow(play, 1)
    assert play.table.fight.spent == ["动作"] and "已经用过" not in play.table.log[-1].dm_text
    blow(play, 1)
    assert "已经用过动作" in play.table.log[-1].dm_text
    surge = next(one for one in hero.resources if one.name == "动作如潮")
    play.next_turn(), play.next_turn()
    play.use(hero.who, surge.resource_id)
    for _ in range(4):
        blow(play, 1)
    assert "已经用过" not in play.table.log[-1].dm_text


def test_arrows_run_out_and_half_come_back() -> None:
    play = brawl(one_of("游侠"), foe="食人魔")
    tough(play)
    hero = play.table.heroes[0]
    quiver = next(one for one in hero.items if one.name == "箭")
    quiver.count = 4
    for _ in range(3):
        blow(play, 1, weapon="长弓")
        play.next_turn(), play.next_turn()
    assert quiver.count == 1
    blow(play, 1, weapon="长弓")
    assert not any(one.name == "箭" for one in hero.items) and "最后一支箭" in " ".join(told(play, 2))
    play.end_fight()
    assert next(one for one in hero.items if one.name == "箭").count == 2


def test_the_newer_masteries_do_what_they_say() -> None:
    play = brawl(fighter(), foe="食人魔", edition="2024")
    tough(play)
    hero, foe = play.table.heroes[0], play.table.foes[0]
    blow(play, 15, 1, weapon="长剑")  # sap: the next blow of the ogre is a bad one
    assert foe.has("被嘲弄")
    play.next_turn()
    falls(play, 19, 2)
    play.foe_attack(foe.who, 0, [hero.who])
    assert not foe.has("被嘲弄") and hero.hp == hero.max_hp


def test_wrestling_follows_the_edition() -> None:
    play = brawl(fighter())
    hero, foe = play.table.heroes[0], play.table.foes[0]
    falls(play, 12, 10)
    play.quick(hero.who, "擒抱", target=foe.who)
    assert foe.has("被擒抱") and foe.pace == 0
    newer = brawl(fighter(), edition="2024")
    falls(newer, 1)
    newer.quick(newer.table.heroes[0].who, "推倒", target=newer.table.foes[0].who)
    assert newer.table.foes[0].has("倒地") and newer.table.log[-2].dm_text.startswith("哥布林的敏捷豁免")


def test_the_dying_can_be_helped_and_can_roll_outside_a_fight() -> None:
    play = brawl(fighter(), wizard())
    one, two = play.table.heroes
    play.adjust(two.who, "hurt", str(two.hp))
    falls(play, 9)  # 9 and no medicine: 9 + 1
    play.quick(one.who, "急救", target=two.who)
    assert two.fate in {"stable", "dying"}
    two.fate = "dying"
    play.end_fight()
    assert two.fate == "dying"
    play.death_save(two.who)
    ask = play.table.asks[-1]
    assert (ask.kind, ask.hero_id) == ("death", two.who)
    falls(play, 20)
    play.answer(ask.ask_id)
    assert (two.fate, two.hp) == ("up", 1)
