"""What happens at the table: attacks, spells, falling, dying, resting, and who may do what when."""
from __future__ import annotations

import pytest

from coc_runner.dnd.models import Hero
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import Refusal
from tests.dnd_party import brawl, cleric, falls, fighter, room, told, wizard


def _spell(hero: Hero, name: str) -> str:
    return next(one.spell_id for one in hero.spells if one.name == name)


def _strike(play: Play, *faces: int, **more: object) -> None:
    hero, foe = play.table.heroes[0], play.table.foes[0]
    falls(play, *faces)
    play.attack(hero.hero_id, hero.attacks[0].attack_id, foe.who, **more)  # type: ignore[arg-type]


# ---------------------------------------------------------------- attacks
def test_an_attack_that_reaches_the_armour_class_hurts() -> None:
    play = brawl(fighter())
    _strike(play, 10, 3)  # 10 + 5 against 15, then 3 + 3
    assert play.table.foes[0].hp == 1
    assert told(play, 2) == ["布琳用长剑打哥布林：15，打中了。", "哥布林受到 6 点挥砍伤害。"]


def test_an_attack_below_it_does_nothing() -> None:
    play = brawl(fighter())
    _strike(play, 9)
    assert play.table.foes[0].hp == 7 and told(play) == ["布琳用长剑打哥布林：14，没打中。"]


def test_twenty_always_hits_for_double_dice_and_one_always_misses() -> None:
    play = brawl(fighter(), foe="熊地精")
    _strike(play, 20, 2, 4)
    assert play.table.foes[0].hp == 27 - (2 + 4 + 3)
    play.table.foes[0].ac = 1
    play.next_turn(), play.next_turn()
    _strike(play, 1)
    assert "大失手" in told(play)[0]


def test_two_hands_extra_dice_and_inspiration_all_count() -> None:
    hero = fighter()
    hero.inspiration = True
    play = brawl(hero, foe="熊地精")
    _strike(play, 2, 11, 3, 9, 4, both_hands=True, extra_hit="1d4", extra_damage="1d6", inspired=True)
    # advantage 2/11 + 5 + 3 = 19 against 16; 1d10 (9) + 3 + 1d6 (4)
    assert play.table.foes[0].hp == 27 - 16 and not hero.inspiration
    with pytest.raises(Refusal, match="激励"):
        play.attack(hero.hero_id, hero.attacks[0].attack_id, play.table.foes[0].who, inspired=True)


def test_resistance_halves_vulnerability_doubles_immunity_stops() -> None:
    play = brawl(fighter())
    foe = play.table.foes[0]
    foe.max_hp = foe.hp = 40
    foe.halves, foe.doubles, foe.ignores = ["火焰"], ["冷冻"], ["毒素"]
    for kind, left in (("火焰", 35), ("冷冻", 13), ("毒素", 13), ("挥砍", 2)):
        play.adjust(foe.who, "hurt", "11", kind=kind)
        assert foe.hp == left, kind


def test_temporary_hit_points_go_first_and_do_not_add_up() -> None:
    hero = fighter()
    play = room(hero)
    play.adjust(hero.who, "temp", "5")
    play.adjust(hero.who, "temp", "3")
    play.adjust(hero.who, "hurt", "7")
    assert (hero.temp_hp, hero.hp) == (0, 10)


# ---------------------------------------------------------------- whose turn it is
def test_initiative_waits_for_every_player_and_then_the_highest_begins() -> None:
    one, two = fighter(), wizard()
    play = room(one, two, faces=[12])
    play.bring("哥布林")
    play.start_fight()
    first, second = play.table.asks
    falls(play, 5)
    play.answer(first.ask_id)
    assert play.table.fight and not play.table.fight.round
    with pytest.raises(Refusal, match="先攻还没掷完"):
        play.next_turn()
    falls(play, 18)
    play.answer(second.ask_id)
    assert play.table.fight.round == 1 and play.table.fight.current == two.who


def test_players_act_on_their_turn_and_react_once_outside_it() -> None:
    one, two = fighter(), wizard()
    play = brawl(one, two)
    foe = play.table.foes[0]
    with pytest.raises(Refusal, match="不是你的回合"):
        play.quick(two.who, "闪避")
    with pytest.raises(Refusal, match="不是你的回合"):
        play.next_turn(two.who)
    falls(play, 2)
    play.attack(two.who, two.attacks[0].attack_id, foe.who)
    with pytest.raises(Refusal, match="反应也用过了"):
        play.attack(two.who, two.attacks[0].attack_id, foe.who)
    play.next_turn(one.who)
    falls(play, 2)
    play.attack(two.who, two.attacks[0].attack_id, foe.who)  # now it is their turn


def test_a_second_action_is_allowed_but_the_dm_is_told() -> None:
    play = brawl(fighter())
    _strike(play, 2)
    _strike(play, 2)
    assert "已经用过动作" in play.table.log[-1].dm_text and "已经用过" not in play.table.log[-1].text


def test_the_fallen_are_passed_over_and_the_dying_roll_for_their_life() -> None:
    one, two = fighter(), wizard()
    play = brawl(one, two, count=2)
    foes = play.table.foes
    play.adjust(foes[0].who, "hurt", "99")
    play.adjust(two.who, "hurt", "8")
    play.next_turn()
    assert play.table.fight.current == two.who and [ask.kind for ask in play.table.asks] == ["death"]
    play.next_turn()
    assert play.table.fight.current == foes[1].who
    play.next_turn()
    assert play.table.fight.round == 2 and play.table.fight.current == one.who


def test_the_surprised_lose_the_first_round() -> None:
    play = room(fighter())
    play.bring("哥布林")
    falls(play, 20)
    play.start_fight(surprised=[play.table.foes[0].who])
    falls(play, 1)
    play.answer(play.table.asks[0].ask_id)
    assert play.table.fight.current == play.table.heroes[0].who
    play.next_turn()
    assert play.table.fight.round == 2 and play.table.fight.current == play.table.foes[0].who


def test_a_foe_that_arrives_or_leaves_in_the_middle_does_not_shift_the_turn() -> None:
    one, two = fighter(), wizard()
    play = brawl(one, two)
    play.next_turn()
    assert play.table.fight.current == two.who
    falls(play, 20)
    late = play.bring("狼")[0]
    assert play.table.fight.current == two.who and late.who in {one.who for one in play.table.fight.order}
    play.remove_foe(play.table.foes[0].foe_id)
    assert play.table.fight.current == two.who


def test_ending_a_fight_clears_the_fallen_and_remembers_the_experience() -> None:
    play = brawl(fighter(), count=2)
    play.adjust(play.table.foes[0].who, "hurt", "99")
    play.end_fight()
    assert play.table.fight is None and len(play.table.foes) == 1 and play.table.fight_xp == 50 and not play.table.asks


# ---------------------------------------------------------------- falling and dying
def test_three_failures_kill_three_successes_hold() -> None:
    hero = fighter()
    play = brawl(hero)
    play.adjust(hero.who, "hurt", "12")
    assert hero.fate == "dying" and {"昏迷", "倒地"} <= set(hero.condition_names)
    with pytest.raises(Refusal, match="动不了"):
        play.quick(hero.who, "闪避")
    for face in (12, 14, 10):
        play.table.fight.at = 1
        play.next_turn()
        falls(play, face)
        play.answer(next(one for one in play.table.asks if one.kind == "death").ask_id)
    assert hero.fate == "stable" and not hero.hp
    play.adjust(hero.who, "hurt", "1")
    assert hero.fate == "dying" and hero.death_fails == 1
    play.adjust(hero.who, "hurt", "1")
    play.adjust(hero.who, "hurt", "1")
    assert hero.fate == "dead"
    with pytest.raises(Refusal, match="已经死了"):
        play.adjust(hero.who, "heal", "5")
    play.bring_back(hero.hero_id, 3)
    assert hero.fate == "up" and hero.hp == 3 and "昏迷" not in hero.condition_names


@pytest.mark.parametrize("face, hp, fate, fails", [(20, 1, "up", 0), (1, 0, "dying", 2), (9, 0, "dying", 1), (10, 0, "dying", 0)])
def test_a_death_save(face: int, hp: int, fate: str, fails: int) -> None:
    hero = fighter()
    play = brawl(hero, first=False)
    play.adjust(hero.who, "hurt", "12")
    play.next_turn()
    falls(play, face)
    play.answer(play.table.asks[0].ask_id)
    assert (hero.hp, hero.fate, hero.death_fails) == (hp, fate, fails)


def test_a_blow_far_beyond_the_last_hit_point_kills_at_once() -> None:
    hero = fighter()
    play = room(hero)
    play.adjust(hero.who, "hurt", "23")
    assert hero.fate == "dying"
    other = fighter()
    play = room(other)
    play.adjust(other.who, "hurt", "24")
    assert other.fate == "dead"


def test_healing_wakes_whoever_was_down() -> None:
    one, two = fighter(), cleric()
    play = room(one, two)
    play.adjust(one.who, "hurt", "12")
    falls(play, 4)
    play.cast(two.who, _spell(two, "治愈真言"), targets=[one.who])
    assert one.hp == 4 + 3 + 3 and one.fate == "up" and "昏迷" not in one.condition_names  # the die, wisdom, and the blessing of the life domain


# ---------------------------------------------------------------- spells
def test_a_fire_bolt_is_an_attack_and_costs_nothing() -> None:
    hero = wizard()
    play = brawl(hero)
    falls(play, 10, 7)
    play.cast(hero.who, _spell(hero, "火焰箭"), targets=[play.table.foes[0].who])
    assert not play.table.foes[0].hp and hero.slots[1].left == 2


def test_burning_hands_lets_everybody_save_against_one_roll_of_damage() -> None:
    hero = wizard()
    play = brawl(hero, foe="兽人", count=2)
    falls(play, 2, 3, 4, 18, 1)  # damage 9; one orc saves, one does not
    play.cast(hero.who, _spell(hero, "燃烧之手"), targets=[one.who for one in play.table.foes])
    assert [one.hp for one in play.table.foes] == [15 - 4, 15 - 9] and hero.slots[1].left == 1


def test_players_throw_their_own_saves_against_a_spell() -> None:
    one, two = wizard(), fighter()
    play = brawl(one, two)
    falls(play, 2, 3, 4)
    play.cast(one.who, _spell(one, "燃烧之手"), targets=[two.who])
    ask = play.table.asks[0]
    assert (ask.hero_id, ask.kind, ask.what, ask.dc) == (two.who, "save", "dex", one.spell_dc) and two.hp == 12
    falls(play, 20)
    play.answer(ask.ask_id)
    assert two.hp == 12 - 4


def test_magic_missiles_never_miss_and_can_be_shared_out() -> None:
    hero = wizard(level=3)
    play = brawl(hero, foe="兽人", count=2)
    falls(play, 1, 2, 3, 4)
    play.cast(hero.who, _spell(hero, "飞弹术"), ring=2, targets=[one.who for one in play.table.foes])  # four darts
    assert [15 - one.hp for one in play.table.foes] == [1 + 1 + 2 + 1, 3 + 1 + 4 + 1] and hero.slots[2].left == 1


def test_spells_need_a_slot_that_is_big_enough() -> None:
    hero = wizard()
    play = room(hero)
    play.cast(hero.who, _spell(hero, "法师护甲"))
    play.cast(hero.who, _spell(hero, "法师护甲"))
    with pytest.raises(Refusal, match="没有能放"):
        play.cast(hero.who, _spell(hero, "法师护甲"))
    play.cast(hero.who, _spell(hero, "侦测魔法"), ritual=True)


def test_one_concentration_at_a_time_and_a_blow_can_break_it() -> None:
    hero = cleric()
    play = brawl(hero)
    bless, foe = _spell(hero, "祝福术"), play.table.foes[0]
    play.cast(hero.who, bless)
    assert hero.concentrating == "祝福术"
    falls(play, 15, 2)
    play.foe_attack(foe.foe_id, 0, [hero.who])
    ask = play.table.asks[0]
    assert (ask.kind, ask.dc) == ("concentration", 10)
    falls(play, 3, 4)  # the blessing helps with this save too, but not enough
    play.answer(ask.ask_id)
    assert not hero.concentrating and not hero.conditions and "祝福术结束了" in told(play)[0]


def test_cantrips_grow_with_the_level() -> None:
    hero = wizard(level=5)
    play = brawl(hero, foe="食人魔")
    falls(play, 15, 6, 7)
    play.cast(hero.who, _spell(hero, "火焰箭"), targets=[play.table.foes[0].who])
    assert play.table.foes[0].hp == 59 - 13


# ---------------------------------------------------------------- checks
def test_a_check_the_dm_asked_for_comes_back_with_its_answer() -> None:
    hero = fighter()
    play = room(hero)
    play.ask([hero.who], what="athletics", dc=14, reason="翻墙")
    with pytest.raises(Refusal, match="一样的检定"):
        play.ask([hero.who], what="athletics", dc=10)
    falls(play, 9)
    play.answer(play.table.asks[0].ask_id, hero_id=hero.who)
    result = play.table.results[0]
    assert (result.total, result.good, play.table.asks) == (14, True, [])
    assert "DC" not in play.table.log[-1].text and "DC 14" in play.table.log[-1].dm_text


def test_a_failed_save_can_hurt_and_leave_a_condition_that_wears_off() -> None:
    hero = fighter()
    play = brawl(hero)
    play.ask([hero.who], kind="save", what="con", dc=20, reason="毒气", dice="2d4", kind_of_damage="毒素", half=True, condition="中毒")
    falls(play, 5, 2, 3, 4)  # a dwarf has advantage against poison
    play.answer(play.table.asks[0].ask_id)
    assert hero.hp == 12 - 3 and hero.has("中毒")  # a dwarf takes half
    for _ in range(10):
        play.table.fight.at = 0
        play.next_turn()
    assert not hero.has("中毒")


def test_one_player_cannot_roll_for_another() -> None:
    one, two = fighter(), wizard()
    play = room(one, two)
    play.ask([one.who], what="stealth")
    with pytest.raises(Refusal):
        play.answer(play.table.asks[0].ask_id, hero_id=two.who)


def test_a_beaten_foe_can_be_taken_alive() -> None:
    hero = fighter()
    play = brawl(hero)
    foe = play.table.foes[0]
    with pytest.raises(Refusal, match="活口"):
        play.spare(foe.foe_id)
    _strike(play, 15, 8)
    assert foe.hp == 0
    play.spare(foe.foe_id)
    assert foe.captive and foe.has("昏迷") and told(play) == ["哥布林只是昏过去了，还有气。"]
    for _ in range(3):  # It takes no turns.
        play.next_turn()
        assert play.table.fight.current == hero.who
    play.end_fight()
    assert play.table.foes == [foe] and play.table.fight_xp == foe.kind.xp
    with pytest.raises(Refusal, match="没有敌人"):
        play.start_fight()
    play.bring("狼")
    falls(play, 10)
    play.start_fight()
    play.end_fight()
    assert play.table.fight_xp == 0, "the prisoner was already counted"
    play.adjust(foe.who, "heal", "3")
    assert not foe.captive and foe.fights and not foe.has("昏迷")


def test_deep_exhaustion_in_the_older_rules() -> None:
    hero = fighter()
    play = brawl(hero)
    play.tire(hero.who, 4)
    assert hero.hp == hero.max_hp // 2 and "生命上限减半" in told(play)[0]
    play.adjust(hero.who, "heal", "99")
    assert hero.hp == hero.max_hp // 2
    hero.hp, hero.fate = 0, "dying"
    play.next_turn(), play.next_turn()
    falls(play, 18, 3)  # A death save is a saving throw, so the worse die counts.
    play.answer(next(ask for ask in play.table.asks if ask.kind == "death").ask_id)
    assert hero.death_fails == 1
    play.end_fight()
    play.rest("long")
    assert hero.exhaustion == 3 and hero.hp == hero.max_hp


@pytest.mark.parametrize(("edition", "dc"), [("2014", 40), ("2024", 30)])
def test_a_huge_blow_and_concentration(edition: str, dc: int) -> None:
    hero = cleric()
    play = brawl(hero)
    play.table.edition = edition  # type: ignore[assignment]
    hero.max_hp = hero.hp = 200
    play.cast(hero.who, _spell(hero, "祝福术"))
    play.adjust(hero.who, "hurt", "80")
    assert play.table.asks[-1].dc == dc


def test_exhaustion_follows_the_edition() -> None:
    hero = fighter()
    hero.exhaustion = 1
    play = room(hero, faces=[15, 4])
    play.check(hero.who, "athletics")
    assert play.table.log[-1].total == 4 + 5
    other = fighter()
    other.exhaustion = 1
    play = room(other, faces=[15], edition="2024")
    play.check(other.who, "athletics")
    assert play.table.log[-1].total == 15 + 5 - 2


# ---------------------------------------------------------------- rest, growth, belongings
def test_a_short_rest_lets_people_spend_hit_dice_and_a_long_one_restores_everything() -> None:
    one, two = fighter(), wizard()
    play = room(one, two)
    one.hp, two.slots[1].left, one.resources[0].left = 2, 0, 0
    with pytest.raises(Refusal, match="短休"):
        play.spend_hit_die(one.who)
    play.rest("short")
    falls(play, 6)
    play.spend_hit_die(one.who)
    assert one.hp == 10 and not one.hit_dice_left and one.resources[0].left == 1 and two.slots[1].left == 0
    play.rest("long")
    assert one.hp == 12 and one.hit_dice_left == 1 and two.slots[1].left == 2


def test_a_level_waits_until_the_player_takes_it() -> None:
    hero = fighter()
    play = room(hero, faces=[7])
    with pytest.raises(Refusal, match="还不能升级"):
        play.take_level(hero.who, roll=True)
    play.grant_level([hero.who])
    play.take_level(hero.who, roll=True)
    assert (hero.level, hero.owed_levels, hero.max_hp) == (2, 0, 12 + 7 + 2) and any(one.name == "动作如潮" for one in hero.resources)


def test_enough_experience_is_noticed() -> None:
    hero = fighter()
    play = room(hero)
    play.give_xp([hero.who], 299)
    assert not play.table.log[-1].dm_text
    play.give_xp([hero.who], 1)
    assert "够升级了" in play.table.log[-1].dm_text


def test_things_change_hands_and_potions_heal() -> None:
    one, two = fighter(), wizard()
    play = room(one, two)
    play.give(one.who, items=["治疗药水", "治疗药水"], gold=30)
    potion = next(one for one in one.items if one.name == "治疗药水")
    assert potion.count == 2 and one.gold == 40
    play.hand_over(one.who, potion.item_id, two.who, 1)
    two.hp = 1
    falls(play, 2, 3)
    play.use_item(two.who, next(item for item in two.items if item.name == "治疗药水").item_id)
    assert two.hp == 8 and not any(item.name == "治疗药水" for item in two.items) and potion.count == 1
    with pytest.raises(Refusal, match="钱不够"):
        play.give(one.who, gold=-41)
    with pytest.raises(Refusal, match="只有 1 个"):
        play.hand_over(one.who, potion.item_id, two.who, 2)


def test_the_story_only_moves_when_the_table_is_open() -> None:
    play = room(fighter(), playing=False)
    for act in (lambda: play.declare("hero-布琳", "看看"), lambda: play.narrate("天亮了"), lambda: play.rest("long"), play.start_fight):
        with pytest.raises(Refusal, match="还没开场"):
            act()
    play.start()
    play.finish("天亮了", "大家回家。")
    with pytest.raises(Refusal, match="已经结束了"):
        play.declare("hero-布琳", "再看看")
    play.reopen()
    play.declare("hero-布琳", "再看看")
