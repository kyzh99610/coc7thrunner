from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.campaign_settings import CampaignSettings
from coc_runner.domain.combat import (
    compute_combat_build,
    format_melee_damage_profile,
    resolve_investigator_firearm_skill_value,
    resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.development import cthulhu_mythos_skill_value
from coc_runner.domain.dice import compute_damage_bonus_expression, d100_success_thresholds
from coc_runner.domain.investigator_finances import INVESTIGATOR_FINANCIAL_ERA_LABELS, format_usd_cents
from coc_runner.domain.models import InvestigatorView, ParticipantKind, ViewerRole
from coc_runner.domain.sanity_condition import KIND_LABELS, PHASE_LABELS
from coc_runner.domain.character_background import CharacterBackground


class CardCheck(BaseModel):
    name: str
    regular: int
    hard: int
    extreme: int
    development_marked: bool = False


class CardWeapon(BaseModel):
    name: str
    kind: Literal["firearm", "melee"]
    skill_name: str
    skill_value: int
    damage: str
    impaling: bool
    base_range_yards: int | None = None
    range_damage_bands: list[str] = Field(default_factory=list)
    attacks_per_round: str | None = None
    magazine_capacity: int | None = None
    loaded_ammo: int | None = None
    reserve_ammo: int | None = None
    malfunction_threshold: int | None = None
    malfunctioned: bool | None = None


class CardFinances(BaseModel):
    era: str
    living_standard: str
    cash: str
    other_assets: str
    spending_level: str


class InvestigatorCardExport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["investigator-card.v1"] = "investigator-card.v1"
    session_id: str
    actor_id: str
    state_version: int
    saved_at: datetime
    language_preference: str
    campaign_settings: CampaignSettings | None = None
    name: str
    occupation: str
    age: int
    attributes: list[CardCheck]
    hit_points: int
    max_hit_points: int
    sanity: int
    max_sanity: int
    magic_points: int
    max_magic_points: int
    luck: int
    movement_rate: int
    damage_bonus: str
    build: int
    armor: int
    conditions: list[str]
    sanity_condition: str | None = None
    skills: list[CardCheck]
    inventory: list[str]
    weapons: list[CardWeapon]
    finances: CardFinances | None = None
    background: CharacterBackground | None = Field(default=None, exclude_if=lambda value: value is None)
    restorable_save: Literal[False] = False


ATTRIBUTE_LABELS = {
    "strength": "力量 STR", "constitution": "体质 CON", "size": "体型 SIZ",
    "dexterity": "敏捷 DEX", "appearance": "外貌 APP", "intelligence": "智力 INT",
    "power": "意志 POW", "education": "教育 EDU",
}


def _check(name: str, value: int, *, marked: bool = False) -> CardCheck:
    regular, hard, extreme = d100_success_thresholds(value) if value > 0 else (0, 0, 0)
    return CardCheck(name=name, regular=regular, hard=hard, extreme=extreme,
                     development_marked=marked)


def build_investigator_card_export(view: InvestigatorView) -> InvestigatorCardExport:
    """Allowlist current sheet fields from an investigator-scoped projection only."""
    state = view.own_character_state
    person = next((person for person in view.participants if person.actor_id == view.viewer_id), None)
    if (view.viewer_role != ViewerRole.INVESTIGATOR or state is None or person is None
            or state.actor_id != view.viewer_id or person.kind != ParticipantKind.HUMAN):
        raise ValueError("此角色没有可导出的人物卡。")
    character = person.character
    attributes = character.attributes
    skills = effective_investigator_skill_scores(
        attributes=attributes, listed_skills=character.skills, current_skills=state.skill_baseline,
    )
    marked = {mark.skill_name for mark in state.skill_development_marks}
    weapons: list[CardWeapon] = []
    for weapon in character.weapons:
        runtime = state.weapon_states.get(weapon.weapon_id)
        weapons.append(CardWeapon(
            name=weapon.name, kind="firearm", skill_name=weapon.skill_name,
            skill_value=resolve_investigator_firearm_skill_value(
                skill_name=weapon.skill_name, skills=skills, card_skill_value=weapon.card_skill_value,
            ), damage=weapon.damage_expression, impaling=weapon.impaling,
            base_range_yards=weapon.base_range_yards,
            range_damage_bands=[f"{band.maximum_range_yards} yd: {band.damage_expression}"
                                for band in weapon.range_damage_bands],
            attacks_per_round=weapon.attacks_per_round, magazine_capacity=weapon.magazine_capacity,
            loaded_ammo=runtime.loaded_ammo if runtime else None,
            reserve_ammo=runtime.reserve_ammo if runtime else None,
            malfunction_threshold=weapon.malfunction_threshold,
            malfunctioned=runtime.malfunctioned if runtime else None,
        ))
    for weapon in character.melee_weapons:
        weapons.append(CardWeapon(
            name=weapon.name, kind="melee", skill_name=weapon.skill_name,
            skill_value=resolve_investigator_melee_weapon_skill_value(
                skill_name=weapon.skill_name, skills=skills, card_skill_value=weapon.card_skill_value,
            ), damage=format_melee_damage_profile(
                damage_expression=weapon.damage_expression, damage_bonus_mode=weapon.damage_bonus_mode,
            ), impaling=weapon.impaling,
        ))
    conditions = list(dict.fromkeys([*state.status_effects, *state.temporary_conditions]))
    for active, label in (
        (state.heavy_wound_active, "重伤"), (state.is_unconscious, "昏迷"),
        (state.is_dying, "濒死"), (state.is_stable, "已稳定"),
        (state.rescue_window_open, "短时可救"), (state.death_confirmed, "已死亡"),
    ):
        if active and label not in conditions:
            conditions.append(label)
    finance = state.financial_state
    return InvestigatorCardExport(
        session_id=view.session_id, actor_id=person.actor_id, state_version=view.state_version,
        saved_at=view.updated_at, language_preference=view.language_preference.value,
        campaign_settings=view.campaign_settings,
        name=character.name, occupation=character.occupation, age=character.age,
        attributes=[_check(label, getattr(attributes, name)) for name, label in ATTRIBUTE_LABELS.items()],
        hit_points=state.current_hit_points, max_hit_points=character.max_hit_points,
        sanity=state.current_sanity, max_sanity=max(0, 99 - cthulhu_mythos_skill_value(skills)),
        magic_points=state.current_magic_points, max_magic_points=character.max_magic_points,
        luck=state.current_luck, movement_rate=character.movement_rate,
        damage_bonus=compute_damage_bonus_expression(strength=attributes.strength, size=attributes.size),
        build=compute_combat_build(strength=attributes.strength, size=attributes.size), armor=character.armor_value,
        conditions=conditions, skills=[_check(name, value, marked=name in marked)
                                       for name, value in sorted(skills.items())],
        sanity_condition=(f"{KIND_LABELS[state.sanity_condition.kind]} · {PHASE_LABELS[state.sanity_condition.phase]}"
                          if state.sanity_condition else None),
        inventory=list(state.inventory), weapons=weapons,
        background=state.background_dossier.current if state.background_dossier else None,
        finances=CardFinances(
            era=INVESTIGATOR_FINANCIAL_ERA_LABELS[finance.era], living_standard=finance.living_standard_label,
            cash=format_usd_cents(finance.current_cash_cents),
            other_assets=format_usd_cents(finance.other_assets_cents, open_ended=finance.other_assets_open_ended),
            spending_level=format_usd_cents(finance.spending_level_cents),
        ) if finance else None,
    )
