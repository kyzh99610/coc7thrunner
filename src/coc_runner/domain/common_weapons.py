"""Weapons a table reaches for, so that nobody has to type ten numbers to pick up a revolver.

A person's own skill value is left out: it comes from their card.
"""
from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.combat import parse_melee_damage_profile
from coc_runner.domain.firearm_profiles import parse_firearm_damage_profile
from coc_runner.domain.models import CharacterMeleeWeaponProfile, CharacterWeaponProfile

_HANDGUN, _LONG, _SMG = "射击（手枪）", "射击（步枪/霰弹枪）", "射击（冲锋枪）"


@dataclass(frozen=True, slots=True)
class CommonWeapon:
    name: str
    skill: str
    damage: str
    impaling: bool = True
    reach: str = ""
    rate: str = "1"
    capacity: int = 0
    malfunction: int = 100

    @property
    def is_gun(self) -> bool:
        return bool(self.reach)

    def line(self) -> str:
        """The same line the character form takes, with the skill value left to the card."""
        pierces = "是" if self.impaling else "否"
        if self.is_gun:
            return " | ".join((self.name, self.skill, "", self.damage, self.reach, pierces, self.rate,
                               str(self.capacity), str(self.malfunction), "0"))
        return " | ".join((self.name, self.skill, "", self.damage, pierces))

    def profile(
        self, *, weapon_id: str, skill_value: int, reserve_ammo: int = 0,
    ) -> CharacterWeaponProfile | CharacterMeleeWeaponProfile:
        if self.is_gun:
            shot = parse_firearm_damage_profile(damage_notation=self.damage, range_notation=self.reach)
            return CharacterWeaponProfile(
                weapon_id=weapon_id, name=self.name, skill_name=self.skill, card_skill_value=skill_value,
                damage_expression=shot.damage_expression, base_range_yards=shot.base_range_yards,
                range_damage_bands=list(shot.range_damage_bands), impaling=self.impaling, attacks_per_round=self.rate,
                magazine_capacity=self.capacity, malfunction_threshold=self.malfunction, starting_reserve_ammo=reserve_ammo,
            )
        blow = parse_melee_damage_profile(self.damage)
        return CharacterMeleeWeaponProfile(
            weapon_id=weapon_id, name=self.name, skill_name=self.skill, card_skill_value=skill_value,
            damage_expression=blow.damage_expression, damage_bonus_mode=blow.damage_bonus_mode, impaling=self.impaling,
        )


COMMON_WEAPONS = (
    CommonWeapon("小刀", "斗殴", "1d4+DB"),
    CommonWeapon("菜刀", "斗殴", "1d4+2+DB"),
    CommonWeapon("砍刀", "斗殴", "1d8+DB"),
    CommonWeapon("警棍", "斗殴", "1d6+DB", impaling=False),
    CommonWeapon("球棒、铁棍", "斗殴", "1d8+DB", impaling=False),
    CommonWeapon("指虎", "斗殴", "1d3+1+DB", impaling=False),
    CommonWeapon("手斧", "斧", "1d6+1+DB"),
    CommonWeapon("伐木斧", "斧", "1d8+2+DB"),
    CommonWeapon("剑杖、细剑", "剑", "1d6+DB"),
    CommonWeapon("军刀、长剑", "剑", "1d8+1+DB"),
    CommonWeapon("长鞭", "鞭子", "1d3+半DB", impaling=False),
    CommonWeapon(".32 左轮手枪", _HANDGUN, "1d8", reach="15", rate="1(3)", capacity=6),
    CommonWeapon(".38 左轮手枪", _HANDGUN, "1d10", reach="15", rate="1(3)", capacity=6),
    CommonWeapon("9 毫米自动手枪", _HANDGUN, "1d10", reach="15", rate="1(3)", capacity=8, malfunction=99),
    CommonWeapon(".45 自动手枪", _HANDGUN, "1d10+2", reach="15", rate="1(3)", capacity=7),
    CommonWeapon("现代 9 毫米手枪", _HANDGUN, "1d10", reach="15", rate="1(3)", capacity=17, malfunction=98),
    CommonWeapon(".22 步枪", _LONG, "1d6+1", reach="30", capacity=6, malfunction=99),
    CommonWeapon("军用步枪", _LONG, "2d6+4", reach="110", capacity=5),
    CommonWeapon("双管霰弹枪", _LONG, "4d6/2d6/1d6", impaling=False, reach="10/20/50", rate="1(2)", capacity=2),
    CommonWeapon("泵动霰弹枪", _LONG, "4d6/2d6/1d6", impaling=False, reach="10/20/50", capacity=5),
    CommonWeapon("汤普森冲锋枪", _SMG, "1d10+2", reach="20", rate="1或全自动", capacity=20, malfunction=96),
)
