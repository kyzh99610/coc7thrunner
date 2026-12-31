"""What classes and peoples can do, spells that go on, and what is in the bags."""
from __future__ import annotations

import pytest

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.cards import known_spell, level_up, make_hero
from coc_runner.dnd.ideas import TABLES
from coc_runner.dnd.models import Hero, Resource
from coc_runner.dnd.packs import purse
from coc_runner.dnd.play import Play
from coc_runner.dnd.powers import beasts
from coc_runner.dnd.rules import Refusal
from coc_runner.dnd.view import view_for
from tests.dnd_party import brawl, cleric, falls, fighter, room, told, wizard


def one_of(calling: str, name: str = "阿岚", *, people: str = "人类", **more: object) -> Hero:
    return make_hero(name=name, calling=calling, people=people, hero_id=f"hero-{name}", **more)  # type: ignore[arg-type]


def counter(hero: Hero, name: str) -> Resource:
    return next(one for one in hero.resources if one.name == name)


def use(play: Play, name: str, *faces: int, by: int = 0, **more: object) -> None:
    hero = play.table.heroes[by]
    falls(play, *faces)
    play.use(hero.who, counter(hero, name).resource_id, **more)  # type: ignore[arg-type]


def cast(play: Play, name: str, *faces: int, at: str | None = None, **more: object) -> None:
    hero = play.table.heroes[0]
    if not any(one.name == name for one in hero.spells):
        hero.spells = [*hero.spells, known_spell(name, play.table.edition)]
    falls(play, *faces)
    play.cast(hero.who, next(one.spell_id for one in hero.spells if one.name == name),
              targets=[play.table.foes[0].who if at is None else at] if at != "" else [], **more)  # type: ignore[arg-type]


def around(play: Play) -> None:
    """Once round the table, back to the first hero."""
    for _ in play.table.fight.order:
        play.next_turn()


# ---------------------------------------------------------------- classes
def test_healing_hands_give_exactly_what_they_take() -> None:
    play = room(one_of("圣武士", level=3), wizard())
    one, two = play.table.heroes
    two.hp = 1
    use(play, "圣疗", count=4, target=two.who)
    assert (two.hp, counter(one, "圣疗").left) == (5, 11)
    play.set_condition(two.who, "中毒")
    use(play, "圣疗", count=1, target=two.who, choice="解毒")
    assert not two.has("中毒") and counter(one, "圣疗").left == 6


def test_channelled_divinity_turns_the_dead_and_crumbles_the_weak() -> None:
    play = brawl(cleric(level=5), foe="僵尸", count=2)
    falls(play, 1)
    ghoul = play.bring("妖鬼")[0]
    hero, one, two = play.table.heroes[0], *play.table.foes[:2]
    use(play, "引导神力", 1, 20, 1, targets=[one.who, two.who, ghoul.who], choice="驱散不死")
    assert one.hp == 0 and two.hp == two.max_hp and not two.has("被驱散")
    assert ghoul.has("被驱散") and ghoul.hp  # too strong to crumble at this level
    play.adjust(ghoul.who, "hurt", "1")
    assert not ghoul.has("被驱散")
    with pytest.raises(Refusal, match="不死"):
        counter(hero, "引导神力").left = 1
        use(play, "引导神力", targets=[], choice="驱散不死")


def test_a_life_cleric_lifts_the_wounded_no_further_than_half() -> None:
    play = room(cleric(level=3), fighter(level=3))
    one, two = play.table.heroes
    one.hp, two.hp = 1, two.max_hp // 2 - 2
    use(play, "引导神力", targets=[one.who, two.who], choice="维持生命")
    assert (one.hp, two.hp) == (one.max_hp // 2, two.max_hp // 2)


def test_song_dice_are_spent_on_one_roll() -> None:
    play = brawl(one_of("吟游诗人"), fighter())
    bard, friend = play.table.heroes
    use(play, "诗人激励", target=friend.who)
    with pytest.raises(Refusal, match="还留着"):
        use(play, "诗人激励", target=friend.who)
    with pytest.raises(Refusal, match="不能给自己"):
        use(play, "诗人激励", target=bard.who)
    play.next_turn()
    foe = play.table.foes[0]
    falls(play, 8, 2, 1)  # 8 + 5 + 2 reaches 15
    play.attack(friend.who, friend.attacks[0].attack_id, foe.who, lent=["诗人激励"])
    assert foe.hp < foe.max_hp and not friend.has("诗人激励")


def test_a_monk_strikes_again_for_a_point_of_ki() -> None:
    play = brawl(one_of("武僧", level=5), foe="食人魔")
    hero, foe = play.table.heroes[0], play.table.foes[0]
    fist = next(one for one in hero.attacks if one.name == "徒手")
    points = counter(hero, "气").left
    use(play, "气", choice="疾风连击")
    for _ in range(2):
        falls(play, 1)
        play.attack(hero.who, fist.attack_id, foe.who, bonus_action=True)
    assert "已经用过" not in play.table.log[-1].dm_text and counter(hero, "气").left == points - 1
    falls(play, 18, 1)
    play.attack(hero.who, fist.attack_id, foe.who)
    use(play, "气", 1, choice="震慑拳")
    assert foe.has("震慑") and counter(hero, "气").left == points - 2


def test_a_sorcerer_trades_points_and_slots() -> None:
    play = room(one_of("术士", level=5))
    hero = play.table.heroes[0]
    counter(hero, "术法点").left, hero.slots[2].left = 5, 0
    use(play, "术法点", count=3, choice="换法术位")
    assert (counter(hero, "术法点").left, hero.slots[2].left) == (2, 1)
    use(play, "术法点", count=2, choice="换点数")
    assert (counter(hero, "术法点").left, hero.slots[2].left) == (4, 0)
    with pytest.raises(Refusal, match="没有 2 环"):
        use(play, "术法点", count=2, choice="换点数")
    with pytest.raises(Refusal, match="2、3、5、6、7"):
        use(play, "术法点", count=4, choice="换法术位")


@pytest.mark.parametrize(("edition", "hp", "own"), [("2014", 11, 3), ("2024", 0, 0)])
def test_a_druid_becomes_a_wolf_and_comes_back(edition: str, hp: int, own: int) -> None:
    play = brawl(one_of("德鲁伊", level=2), foe="食人魔", edition=edition)
    hero = play.table.heroes[0]
    before = hero.hp
    use(play, "荒野形态", choice="狼")
    assert hero.shape.name == "狼" and hero.shape.hp == hp and hero.guard == 13 and hero.modifier("dex") == 2 and hero.modifier("wis") == hero.scores["wis"] // 2 - 5
    with pytest.raises(Refusal, match="不能施法"):
        cast(play, "治愈真言", at=hero.who)
    around(play)
    foe = play.table.foes[0]
    falls(play, 15, 1, 1, 1)  # the bite, two dice, and the ogre's save against falling over
    play.attack(hero.who, "shape:0", foe.who)
    assert foe.has("倒地")
    if own:
        play.adjust(hero.who, "hurt", str(hp + own))
        assert hero.shape is None and hero.hp == before - own  # what the wolf could not take
    else:
        assert hero.temp_hp == 2
        play.adjust(hero.who, "hurt", "5")
        assert hero.shape and hero.hp == before - 3
        play.turn_back(hero.who)
        assert hero.shape is None


def test_young_druids_do_not_fly_or_swim_and_nobody_becomes_a_swarm() -> None:
    names = {level: {one.name for one in beasts(level, "2014")} for level in (2, 4, 8)}
    assert "狼" in names[2] and not {"鹰", "毒蛇", "黑熊"} & names[2]
    assert {"毒蛇", "黑熊"} <= names[4] and "鹰" not in names[4]
    assert {"鹰", "棕熊"} <= names[8] and not {"鼠群", "蝙蝠群", "虫群"} & names[8]
    play = room(one_of("德鲁伊", level=2))
    play.table.adventure.foe_kinds = [BESTIARY["狼"].model_copy(update={"name": "会说话的狼"})]
    assert "会说话的狼" not in repr(view_for(play.table, play.table.heroes[0].who))


def test_a_breath_takes_everybody_in_front() -> None:
    play = brawl(one_of("战士", people="龙裔"), count=2)
    one, two = play.table.foes
    use(play, "吐息", 6, 6, 1, 20, targets=[one.who, two.who])
    assert one.hp == 0 and two.hp == 1  # twelve, and half of it


def test_wizards_get_slots_back_on_a_short_rest() -> None:
    play = room(wizard(level=5))
    hero = play.table.heroes[0]
    for slot in hero.slots.values():
        slot.left = 0
    with pytest.raises(Refusal, match="短休"):
        use(play, "奥术回想")
    play.rest("short")
    use(play, "奥术回想")
    assert [hero.slots[ring].left for ring in (1, 2, 3)] == [0, 0, 1]
    play.rest("over"), play.rest("long")
    assert all(slot.left == slot.most for slot in hero.slots.values()) and counter(hero, "奥术回想").left == 1


# ---------------------------------------------------------------- spells that go on
def test_a_mark_moves_only_when_its_bearer_is_down() -> None:
    play = brawl(one_of("游侠", level=2), count=2)
    hero, (one, two) = play.table.heroes[0], play.table.foes
    cast(play, "猎人印记")
    left = hero.slots[1].left
    around(play)
    with pytest.raises(Refusal, match="还没倒下"):
        cast(play, "猎人印记", at=two.who, again=True)
    play.adjust(one.who, "hurt", "99")
    cast(play, "猎人印记", at=two.who, again=True)
    assert two.has("猎人印记") and not one.has("猎人印记") and hero.slots[1].left == left
    play.let_go(hero.who)
    assert not two.has("猎人印记")


def test_letting_go_ends_what_was_held_even_while_a_save_is_open() -> None:
    play = brawl(cleric(level=5), wizard())
    one, two = play.table.heroes
    cast(play, "人类定身术", at=two.who)
    assert play.table.asks[-1].hero_id == two.who
    play.let_go(one.who)
    falls(play, 1)
    play.answer(play.table.asks[-1].ask_id)
    assert not two.has("麻痹")


def test_flying_carries_somebody_and_ends_with_the_concentration() -> None:
    play = brawl(wizard(level=5), fighter())
    one, two = play.table.heroes
    cast(play, "飞行术", at=two.who)
    assert play.pace(two) == 60 and two.flies
    play.let_go(one.who)
    assert play.pace(two) < 60 and not two.flies


def test_laughter_lays_them_low_until_they_shake_it_off() -> None:
    play = brawl(wizard())
    foe = play.table.foes[0]
    cast(play, "狂笑术", 1)
    assert foe.has("失能") and foe.has("倒地")
    play.next_turn()
    with pytest.raises(Refusal, match="动不了"):
        play.foe_attack(foe.who, 0, [play.table.heroes[0].who])
    falls(play, 20)
    play.next_turn()
    assert not foe.has("失能") and foe.has("倒地")


def test_two_spells_in_a_turn_are_pointed_out_to_the_dm() -> None:
    play = brawl(cleric(level=3))
    hero = play.table.heroes[0]
    hero.hp = 1
    cast(play, "治愈真言", 1, at=hero.who)
    cast(play, "疗伤术", 1, at=hero.who)
    assert any("只能是戏法" in one.dm_text for one in play.table.log[-3:])


def test_rituals_take_time_but_no_slot() -> None:
    play = room(wizard())
    hero = play.table.heroes[0]
    left = hero.slots[1].left
    cast(play, "侦测魔法", at="", ritual=True)
    assert hero.slots[1].left == left
    fight = brawl(wizard())
    with pytest.raises(Refusal, match="仪式"):
        cast(fight, "侦测魔法", at="", ritual=True)


# ---------------------------------------------------------------- growing
def test_a_level_brings_the_path_and_the_style() -> None:
    hero = one_of("战士", level=2)
    level_up(hero, 6, path="勇士", edition="2014")
    assert (hero.level, hero.path, hero.crit_from) == (3, "勇士", 19)
    ranger = one_of("游侠")
    level_up(ranger, 6, style="箭术", edition="2014")
    bow = next(one for one in ranger.attacks if one.ranged)
    assert ranger.style == "箭术" and ranger.attack_bonus(bow) == ranger.modifier("dex") + 2 + 2 and ranger.slots[1].most == 2


# ---------------------------------------------------------------- bags, money, shops
def test_a_shop_takes_the_price_and_pays_half() -> None:
    play = room(fighter())
    hero = play.table.heroes[0]
    hero.gold, hero.silver, hero.copper = 20, 0, 0
    with pytest.raises(Refusal, match="没有店"):
        play.buy(hero.who, "火把")
    play.open_shop(True, 150)
    play.buy(hero.who, "箭")
    assert purse(hero) == 2000 - 150 and next(one for one in hero.items if one.name == "箭").count == 20
    play.open_shop(True)
    play.buy(hero.who, "短剑")
    assert purse(hero) == 850
    play.sell(hero.who, next(one.item_id for one in hero.items if one.name == "短剑"))
    assert purse(hero) == 1350
    with pytest.raises(Refusal, match="钱不够"):
        play.buy(hero.who, "板甲")


def test_what_is_worn_counts_and_what_is_not_does_not() -> None:
    play = room(fighter())
    hero = play.table.heroes[0]
    start = hero.ac
    play.take_off(hero.who, "shield")
    assert hero.ac == start - 2 and any(one.name == "盾牌" and not one.worn for one in hero.items)
    play.wear(hero.who, next(one.item_id for one in hero.items if one.name == "盾牌"))
    assert hero.ac == start
    play.take_off(hero.who, "armor")
    assert hero.ac == 10 + hero.modifier("dex") + 2
    play.give(hero.who, items=["板甲+1", "防护戒指"])
    play.wear(hero.who, next(one.item_id for one in hero.items if one.name == "板甲+1"))
    assert hero.ac == 18 + 1 + 2 + (hero.style == "防御")


def test_the_shared_bag_keeps_every_coin() -> None:
    play = room(fighter(), wizard(), cleric())
    one, two, three = play.table.heroes
    before = sum(purse(hero) for hero in play.table.heroes)
    play.share_money(one.who, 505)
    play.split_stash()
    assert play.table.stash_copper == 505 % 3 and sum(purse(hero) for hero in play.table.heroes) + play.table.stash_copper == before
    with pytest.raises(Refusal, match="公共钱袋里只有"):
        play.share_money(two.who, 500, out=True)
    item = one.items[0]
    name, count = item.name, item.count
    play.hand_over(one.who, item.item_id, "stash", count)
    play.take_from_stash(three.who, play.table.stash[0].item_id, count)
    assert not play.table.stash and sum(each.count for each in three.items if each.name == name) >= count
    with pytest.raises(Refusal, match="没有它了"):
        play.take_from_stash(two.who, item.item_id)


def test_the_party_eats_once_a_day() -> None:
    play = room(fighter(), wizard())
    one, two = play.table.heroes
    for hero in (one, two):
        hero.items = [item for item in hero.items if item.name != "口粮"]
    play.give(one.who, items=["口粮"])
    play.rest("long")
    assert play.table.day == 2 and not any(item.name == "口粮" for item in one.items)


# ---------------------------------------------------------------- help for the DM
def test_ideas_are_for_the_dm_alone() -> None:
    play = room(fighter())
    for about in TABLES:
        play.dice = type("Dice", (), {"roll": lambda self, sides: sides})()
        play.idea(about)
        idea = play.table.log[-1]
        assert idea.only == [] and idea.dm_text and not idea.text
        assert idea.dm_text not in repr(view_for(play.table, play.table.heroes[0].who))
    with pytest.raises(Refusal):
        play.idea("没有这一张")


def test_a_group_check_counts_the_successes() -> None:
    play = room(fighter(), wizard(), cleric())
    heroes = play.table.heroes
    play.ask([one.who for one in heroes], what="insight", dc=12, together=True)
    for face in (20, 20, 1):
        ask = play.table.asks[0]
        falls(play, *[face] * (2 if ask.mode != "normal" else 1))
        play.answer(ask.ask_id)
    assert "大家" in " ".join(told(play, 2)) and any(one.good for one in play.table.log[-2:])
