from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, computed_field, field_validator, model_validator

from coc_runner.domain.automatic_fire import FirearmFiringMode, resolve_reviewed_automatic_fire_skill
from coc_runner.domain.combat import melee_impaling_extra_damage_expression, parse_melee_damage_profile
from coc_runner.domain.firearm_profiles import (
    FIREARM_DAMAGE_EXPRESSION_PATTERN, FirearmDamageBand, validate_firearm_damage_bands,
)


class ScenarioNpcFirearmProfile(BaseModel):
    weapon_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9._:-]+$")
    name: str = Field(min_length=1, max_length=120)
    skill_name: str = Field(default="射击（手枪）", min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=99)
    full_auto_skill_name: str | None = Field(default=None, min_length=1, max_length=80, exclude_if=lambda value: value is None)
    full_auto_skill_value: int | None = Field(default=None, ge=1, le=99, exclude_if=lambda value: value is None)
    damage_expression: str = Field(min_length=1, max_length=40, pattern=FIREARM_DAMAGE_EXPRESSION_PATTERN)
    base_range_yards: int = Field(ge=1, le=5000)
    range_damage_bands: list[FirearmDamageBand] = Field(default_factory=list, max_length=3, exclude_if=lambda value: not value)
    impaling: bool = False
    attacks_per_round: str = Field(default="1", min_length=1, max_length=20)
    magazine_capacity: int = Field(ge=1, le=500)
    starting_loaded_ammo: int = Field(ge=0, le=500)
    starting_reserve_ammo: int = Field(default=0, ge=0, le=5000)
    malfunction_threshold: int = Field(ge=1, le=100)
    source_anchor: str | None = Field(default=None, max_length=160)

    @field_validator("name", "skill_name", "full_auto_skill_name", "attacks_per_round", "source_anchor", mode="before")
    @classmethod
    def normalize_firearm_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("damage_expression", mode="before")
    @classmethod
    def normalize_firearm_damage_expression(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_firearm_profile(self) -> ScenarioNpcFirearmProfile:
        if self.starting_loaded_ammo > self.magazine_capacity:
            raise ValueError("NPC firearm loaded ammo cannot exceed magazine capacity")
        if (self.full_auto_skill_name is None) != (self.full_auto_skill_value is None):
            raise ValueError("NPC full-auto skill name and value must be reviewed together")
        if self.full_auto_skill_name is not None:
            resolve_reviewed_automatic_fire_skill(
                card_skill_name=self.skill_name, card_skill_value=self.skill_value,
                mode=FirearmFiringMode.FULL_AUTO, reviewed_full_auto_skill_name=self.full_auto_skill_name,
                reviewed_full_auto_skill_value=self.full_auto_skill_value,
            )
        validate_firearm_damage_bands(
            damage_expression=self.damage_expression, base_range_yards=self.base_range_yards,
            range_damage_bands=self.range_damage_bands,
        )
        return self


class ScenarioNpcCombatProfile(BaseModel):
    strength: int = Field(ge=1, le=600)
    constitution: int = Field(ge=1, le=600)
    size: int = Field(ge=1, le=600)
    dexterity: int = Field(ge=1, le=99)
    fighting_brawl: int = Field(ge=1, le=99)
    dodge: int = Field(ge=1, le=99)
    armor_value: int = Field(default=0, ge=0, le=99)
    attack_label: str = Field(default="格斗（斗殴）", min_length=1, max_length=80)
    damage_expression: str = Field(default="1d3+db", min_length=1, max_length=40,
                                   pattern=r"^(?:\d+d\d+|\d+)(?:[+-](?:db|\d+d\d+|\d+))*$")
    melee_impaling: bool = Field(default=False, exclude_if=lambda value: not value)
    blows_per_round: int = Field(default=1, ge=1, le=6, exclude_if=lambda value: value == 1)
    firearm_profile: ScenarioNpcFirearmProfile | None = Field(default=None, exclude_if=lambda value: value is None)

    @computed_field
    @property
    def max_hit_points(self) -> int:
        return max(1, (self.constitution + self.size) // 10)

    @property
    def melee_impaling_extra_expression(self) -> str | None:
        if not self.melee_impaling:
            return None
        return melee_impaling_extra_damage_expression(parse_melee_damage_profile(self.damage_expression).damage_expression)

    @model_validator(mode='after')
    def validate_melee_impaling(self) -> ScenarioNpcCombatProfile:
        if self.melee_impaling and self.melee_impaling_extra_expression is None:
            raise ValueError("能贯穿的武器要写清额外伤害。")
        return self


def preparation_fields_only(value: object) -> object:
    if isinstance(value, dict):
        if set(value) - ScenarioNpcCombatProfile.model_fields.keys():
            raise ValueError("这里只填开场时的战斗数值，不能带入正在变化的生命值或状态。")
        firearm = value.get("firearm_profile")
        if isinstance(firearm, dict):
            if set(firearm) - ScenarioNpcFirearmProfile.model_fields.keys():
                raise ValueError("人物枪械资料含不支持的运行状态字段。")
            bands = firearm.get("range_damage_bands", [])
            for band in bands if isinstance(bands, list) else []:
                if isinstance(band, dict) and set(band) - FirearmDamageBand.model_fields.keys():
                    raise ValueError("人物枪械分段只允许射程与伤害。")
    return value


def bounded_preparation_damage(profile: ScenarioNpcCombatProfile) -> ScenarioNpcCombatProfile:
    expressions = [profile.damage_expression]
    if profile.firearm_profile is not None:
        expressions += [profile.firearm_profile.damage_expression]
        expressions += [band.damage_expression for band in profile.firearm_profile.range_damage_bands]
    # Preparation must not schedule unbounded dice work in a later turn.
    for expression in expressions:
        for count, sides in re.findall(r"(\d+)d(\d+)", expression.lower()):
            if not (1 <= int(count) <= 100 and 1 <= int(sides) <= 1000):
                raise ValueError("伤害骰写成 1d6 这样，最多 100 个。")
    return profile


NpcCombatPreparation = Annotated[
    ScenarioNpcCombatProfile, BeforeValidator(preparation_fields_only), AfterValidator(bounded_preparation_damage),
]
