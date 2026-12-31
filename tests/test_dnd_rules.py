"""The numbers of D&D: dice, bonuses, slots, armour, and the cards made from them."""
from __future__ import annotations

import pytest

from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.cards import READY_MADE, level_up, make_hero, ready_made, renewed
from coc_runner.dnd.models import Condition
from coc_runner.dnd.rules import (
    ABILITIES, ARMOR, BACKGROUNDS, CALLINGS, DAMAGE_TYPES, PEOPLES, SKILLS, WEAPONS, Refusal, attack_mode, average_hp, combine, level_for_xp, modifier,
    proficiency, read_amount, roll_amount, roll_d20, save_mode, spell_slots,
)
from coc_runner.dnd.features import FEATURES
from coc_runner.dnd.spells import SPELLS, STARTER_SPELLS
from tests.dnd_party import Loaded, fighter, wizard


@pytest.mark.parametrize("text, shown", [
    ("1d8+3", "1d8+3"), (" 2D6 ＋ 1d4 － 1 ", "2d6+1d4-1"), ("d20", "1d20"), ("7", "7"), ("4d6-2d4", "4d6-2d4"),
])
def test_dice_are_read_the_way_people_type_them(text: str, shown: str) -> None:
    assert str(read_amount(text)) == shown


@pytest.mark.parametrize("text", ["", "三个六面骰", "1d7", "0d6", "1d8 3", "61d6", "1d8+", "__import__('os')"])
def test_anything_else_is_refused(text: str) -> None:
    with pytest.raises(Refusal):
        read_amount(text)


def test_a_critical_hit_doubles_the_dice_and_not_the_bonus() -> None:
    dice = Loaded(4, 5, 1, 2)
    assert roll_amount(read_amount("1d8+1d6+3").times(2), dice).total == 4 + 5 + 1 + 2 + 3


def test_advantage_keeps_the_better_die_and_both_together_cancel() -> None:
    assert roll_d20(2, Loaded(4, 17), mode="advantage").total == 19
    assert roll_d20(2, Loaded(4, 17), mode="disadvantage").total == 6
    assert combine("advantage", "advantage", "disadvantage") == "normal"
    assert roll_d20(2, Loaded(9), mode=combine("advantage", "disadvantage")).faces == (9,)


def test_bonuses_follow_the_published_tables() -> None:
    assert [modifier(score) for score in (1, 8, 9, 10, 11, 15, 20, 30)] == [-5, -1, -1, 0, 0, 2, 5, 10]
    assert [proficiency(level) for level in (1, 4, 5, 8, 9, 13, 17, 20)] == [2, 2, 3, 3, 4, 5, 6, 6]
    assert [level_for_xp(xp) for xp in (0, 299, 300, 900, 6499, 6500, 355000)] == [1, 1, 2, 3, 4, 5, 20]
    assert average_hp(10, 1, 14) == 12 and average_hp(10, 5, 14) == 12 + 4 * 8


def test_spell_slots_by_class_and_level() -> None:
    assert spell_slots("full", 1) == {1: 2}
    assert spell_slots("full", 5) == {1: 4, 2: 3, 3: 2}
    assert spell_slots("full", 20) == {1: 4, 2: 3, 3: 3, 4: 3, 5: 3, 6: 2, 7: 2, 8: 1, 9: 1}
    assert spell_slots("half", 1) == {} and spell_slots("half", 1, edition="2024") == {1: 2}
    assert spell_slots("half", 5) == {1: 4, 2: 2}
    assert spell_slots("third", 2) == {} and spell_slots("third", 3) == {1: 2} and spell_slots("third", 7) == {1: 4, 2: 2}
    assert [spell_slots("pact", level) for level in (1, 2, 3, 9, 11, 17)] == [{1: 1}, {1: 2}, {2: 2}, {5: 2}, {5: 3}, {5: 4}]


def test_conditions_change_attack_rolls_on_both_sides() -> None:
    assert attack_mode("normal", attacker=[], target=["倒地"], ranged=False) == "advantage"
    assert attack_mode("normal", attacker=[], target=["倒地"], ranged=True) == "disadvantage"
    assert attack_mode("normal", attacker=["中毒"], target=["麻痹"], ranged=False) == "normal"
    assert attack_mode("normal", attacker=[], target=["闪避"], ranged=False) == "disadvantage"
    assert attack_mode("normal", attacker=[], target=["闪避", "震慑"], ranged=False) == "advantage"
    assert save_mode("normal", "dex", ["闪避"]) == "advantage" and save_mode("normal", "con", ["闪避"]) == "normal"


@pytest.mark.parametrize("calling", CALLINGS)
@pytest.mark.parametrize("level", [1, 2, 5, 11, 20])
def test_every_class_makes_a_card_that_can_be_played(calling: str, level: int) -> None:
    job = CALLINGS[calling]
    hero = make_hero(name="阿岚", calling=calling, people="人类", background="士兵", level=level)
    assert hero.made and hero.hp == hero.max_hp >= 6 and hero.hit_dice_left == level
    assert hero.scores[job.first[0]] == max(hero.scores.values()) <= 20
    assert hero.attacks and all(read_amount(one.dice) and one.kind in DAMAGE_TYPES for one in hero.attacks)
    assert set(hero.skills) <= set(SKILLS) and len(hero.skills) >= 2 + job.picks
    assert {ring: slot.left for ring, slot in hero.slots.items()} == spell_slots(job.casting, level)
    assert bool(hero.spells) == (job.casting != "none" and (level > 1 or job.casting != "half"))
    assert 10 <= hero.ac <= 20 and all(one.left == one.most >= 1 for one in hero.resources)
    assert type(hero).model_validate_json(hero.model_dump_json()) == hero


def test_the_other_peoples_bring_what_is_theirs() -> None:
    made = {people: make_hero(name="阿岚", calling="战士", people=people) for people in PEOPLES}
    assert made["精灵"].skills["perception"] == 1 and "毒素" in made["矮人"].halves
    assert len(made["半精灵"].skills) == len(made["矮人"].skills) + 2


def test_armour_counts_as_much_dexterity_as_it_allows() -> None:
    assert fighter().ac == 18 and wizard().ac == 11
    monk = make_hero(name="阿岚", calling="武僧", people="人类")
    assert monk.ac == 10 + monk.modifier("dex") + monk.modifier("wis")
    barbarian = make_hero(name="阿岚", calling="野蛮人", people="人类")
    assert barbarian.ac == 10 + barbarian.modifier("dex") + barbarian.modifier("con")


def test_going_up_a_level_adds_hit_points_features_and_slots_and_keeps_what_was_spent() -> None:
    hero = wizard()
    hero.slots[1].left, hero.hp = 0, 3
    level_up(hero, 4)
    assert (hero.level, hero.max_hp, hero.hp) == (2, 8 + 4 + 2, 3 + 4 + 2)
    assert (hero.slots[1].most, hero.slots[1].left) == (3, 1)
    level_up(hero, 4)
    assert hero.slots[2].most == 2 and any(one.level == 2 for one in hero.spells)
    rogue = make_hero(name="小砂", calling="游荡者", people="半身人")
    for _ in range(4):
        level_up(rogue, 5)
    assert "3d6" in next(one.note for one in rogue.features if one.name == "偷袭")


def test_ready_made_heroes_have_a_face_and_a_past_and_are_all_different() -> None:
    heroes = [ready_made(place) for place in range(len(READY_MADE))]
    assert len({hero.calling for hero in heroes}) == len(heroes) and all(hero.look and hero.story for hero in heroes)


def test_a_hero_on_the_way_to_the_next_adventure_is_rested_but_still_the_same_person() -> None:
    hero = wizard()
    hero.hp, hero.slots[1].left, hero.gold, hero.xp, hero.conditions = 1, 0, 57, 300, [Condition(name="中毒")]
    fresh = renewed(hero)
    assert (fresh.hp, fresh.slots[1].left, fresh.gold, fresh.xp, fresh.conditions) == (fresh.max_hp, 2, 57, 300, [])
    assert hero.hp == 1, "the old table keeps its own copy"


def test_the_lists_fit_together() -> None:
    assert all(name in SPELLS for names in STARTER_SPELLS.values() for name in names)
    assert set(FEATURES) <= set(CALLINGS) and all(set(job.weapons) <= set(WEAPONS) and job.armor in ARMOR for job in CALLINGS.values())
    assert all(set(pair) <= set(SKILLS) for pair in BACKGROUNDS.values())
    for spell in SPELLS.values():
        assert spell.dice or spell.condition or spell.note, spell.name
        assert not spell.dice or read_amount(spell.dice)
        assert spell.how != "save" or spell.save in ABILITIES, spell.name
        assert spell.how not in {"attack", "hit"} or spell.kind in DAMAGE_TYPES, spell.name
    for name, kind in BESTIARY.items():
        assert kind.name == name and kind.attacks and kind.xp
        assert all(not one.dice or read_amount(one.dice) for one in kind.attacks), name
        assert all(one.kind in DAMAGE_TYPES for one in kind.attacks if one.dice), name
