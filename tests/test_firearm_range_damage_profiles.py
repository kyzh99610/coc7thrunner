from __future__ import annotations

import pytest
from pydantic import ValidationError

from coc_runner.domain.combat import (
    FirearmRangeBand,
    resolve_firearm_attack_parameters,
)
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.firearm_profiles import (
    FirearmDamageBand,
    format_firearm_damage_profile,
    parse_firearm_damage_profile,
)
from coc_runner.domain.models import CharacterWeaponProfile
from coc_runner.domain.npc_combat_profile import ScenarioNpcFirearmProfile


SHOTGUN_DAMAGE = "4d6/2d6/1d6"
SHOTGUN_RANGES = "10/20/50"


def _shotgun_bands() -> list[FirearmDamageBand]:
    return list(
        parse_firearm_damage_profile(
            damage_notation=SHOTGUN_DAMAGE,
            range_notation=SHOTGUN_RANGES,
        ).range_damage_bands
    )


def test_blank_card_shotgun_notation_round_trips_as_structured_bands() -> None:
    parsed = parse_firearm_damage_profile(
        damage_notation="4D6 / 2D6 / 1D6",
        range_notation="10／20／50",
    )

    assert parsed.damage_expression == "4d6"
    assert parsed.base_range_yards == 10
    assert [
        (band.maximum_range_yards, band.damage_expression)
        for band in parsed.range_damage_bands
    ] == [(10, "4d6"), (20, "2d6"), (50, "1d6")]
    assert format_firearm_damage_profile(
        damage_expression=parsed.damage_expression,
        base_range_yards=parsed.base_range_yards,
        range_damage_bands=parsed.range_damage_bands,
    ) == (SHOTGUN_DAMAGE, SHOTGUN_RANGES)


@pytest.mark.parametrize(
    ("damage_notation", "range_notation"),
    [
        ("4d6/2d6", "10/20/50"),
        ("4d6/2d6/1d6", "10/10/50"),
        ("4d6/2d6/1d6/1d3", "5/10/20/50"),
        ("4d6//1d6", "10/20/50"),
    ],
)
def test_invalid_range_damage_notation_fails_closed(
    damage_notation: str,
    range_notation: str,
) -> None:
    with pytest.raises(ValueError):
        parse_firearm_damage_profile(
            damage_notation=damage_notation,
            range_notation=range_notation,
        )


def test_weapon_profiles_require_base_fields_to_match_first_damage_band() -> None:
    bands = _shotgun_bands()
    profile = CharacterWeaponProfile(
        weapon_id="weapon.shotgun",
        name="12 号霰弹枪（泵动）",
        skill_name="射击（步枪/霰弹枪）",
        card_skill_value=25,
        damage_expression="4d6",
        base_range_yards=10,
        range_damage_bands=bands,
        impaling=False,
        attacks_per_round="1",
        magazine_capacity=5,
        malfunction_threshold=100,
    )
    npc_profile = ScenarioNpcFirearmProfile(
        weapon_id="npc-weapon.shotgun",
        name="12 号霰弹枪（泵动）",
        skill_name="射击（步枪/霰弹枪）",
        skill_value=40,
        damage_expression="4d6",
        base_range_yards=10,
        range_damage_bands=bands,
        impaling=False,
        attacks_per_round="1",
        magazine_capacity=5,
        starting_loaded_ammo=5,
        malfunction_threshold=100,
    )

    assert len(profile.range_damage_bands) == 3
    assert len(npc_profile.range_damage_bands) == 3
    with pytest.raises(ValidationError, match="first firearm damage band"):
        CharacterWeaponProfile.model_validate(
            {
                **profile.model_dump(),
                "damage_expression": "1d6",
            }
        )


def test_legacy_single_damage_weapon_serialization_remains_unchanged() -> None:
    profile = CharacterWeaponProfile(
        weapon_id="weapon.revolver",
        name=".32 左轮手枪",
        skill_name="射击（手枪）",
        card_skill_value=20,
        damage_expression="1d8",
        base_range_yards=15,
        impaling=True,
        attacks_per_round="1(3)",
        magazine_capacity=6,
        malfunction_threshold=100,
    )

    assert profile.range_damage_bands == []
    assert "range_damage_bands" not in profile.model_dump(mode="json")


def test_shotgun_distance_selects_card_damage_and_difficulty_deterministically() -> None:
    bands = _shotgun_bands()

    base = resolve_firearm_attack_parameters(
        distance_feet=30,
        base_range_yards=10,
        dexterity=40,
        range_damage_bands=bands,
    )
    long = resolve_firearm_attack_parameters(
        distance_feet=60,
        base_range_yards=10,
        dexterity=40,
        range_damage_bands=bands,
    )
    extreme = resolve_firearm_attack_parameters(
        distance_feet=150,
        base_range_yards=10,
        dexterity=40,
        range_damage_bands=bands,
    )

    assert (
        base.range_band,
        base.required_outcome,
        base.damage_expression,
        base.damage_range_maximum_yards,
    ) == (FirearmRangeBand.BASE, RollOutcome.SUCCESS, "4d6", 10)
    assert (
        long.range_band,
        long.required_outcome,
        long.damage_expression,
        long.damage_range_maximum_yards,
    ) == (FirearmRangeBand.LONG, RollOutcome.HARD_SUCCESS, "2d6", 20)
    assert (
        extreme.range_band,
        extreme.required_outcome,
        extreme.damage_expression,
        extreme.damage_range_maximum_yards,
    ) == (FirearmRangeBand.EXTREME, RollOutcome.EXTREME_SUCCESS, "1d6", 50)
    with pytest.raises(ValueError, match="分段表"):
        resolve_firearm_attack_parameters(
            distance_feet=151,
            base_range_yards=10,
            dexterity=40,
            range_damage_bands=bands,
        )
