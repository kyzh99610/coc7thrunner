"""Getting hold of weapons during a campaign, running out of ammunition, and clearing a jam."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from coc_runner.domain.combat import (
    resolve_investigator_firearm_skill_value, resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.character_creation import effective_investigator_skill_scores, untrained_weapon_value
from coc_runner.domain.dice import D100Roll
from coc_runner.domain.models import (
    CharacterMeleeWeaponProfile, CharacterWeaponProfile, InvestigatorFirearmReloadRequest, KeeperLiveControlRequest,
    SessionCharacterState, SessionParticipant,
)

WEAPON_CHANGE = "keeper_weapon_change"
FIREARM_REPAIR = "investigator_firearm_repair"
MAX_WEAPONS_OF_A_KIND = 12
REPAIR_SKILL = "机械维修"


class KeeperWeaponChangeRequest(KeeperLiveControlRequest):
    expected_state_version: int = Field(ge=1)
    operation: Literal["gain", "drop", "ammo", "repair"]
    weapon_id: str = Field(default="", max_length=120)
    gun: CharacterWeaponProfile | None = None
    blade: CharacterMeleeWeaponProfile | None = None
    loaded_ammo: int | None = Field(default=None, ge=0, le=500)
    reserve_ammo: int | None = Field(default=None, ge=0, le=5000)
    skill_value: int | None = Field(default=None, ge=1, le=100)
    reason: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def names_one_weapon(self) -> KeeperWeaponChangeRequest:
        if self.operation == "gain":
            if (self.gun is None) == (self.blade is None):
                raise ValueError("请选一件武器。")
        elif not self.weapon_id:
            raise ValueError("请选是哪一件武器。")
        elif self.operation == "ammo" and (self.loaded_ammo is None or self.reserve_ammo is None):
            raise ValueError("请写枪里几发、备用几发。")
        return self


class KeeperWeaponChangeResult(BaseModel):
    message: str
    session_id: str
    state_version: int
    actor_id: str
    weapon_name: str


class InvestigatorFirearmRepairRequest(InvestigatorFirearmReloadRequest):
    """The same turn, weapon and page version as reloading."""


class InvestigatorFirearmRepairResult(BaseModel):
    message: str
    session_id: str
    viewer_id: str
    state_version: int
    weapon_name: str
    skill_name: str = ""
    skill_target_value: int | None = None
    skill_roll: D100Roll | None = None
    repair_actions_remaining: int | None = None
    malfunction_cleared: bool = False


def investigator_skills(participant: SessionParticipant, state: SessionCharacterState) -> dict[str, int]:
    return effective_investigator_skill_scores(
        attributes=participant.character.attributes, listed_skills=participant.character.skills,
        current_skills=state.skill_baseline,
    )


def weapon_skill_on_card(name: str, *, gun: bool, skills: dict[str, int], written: int | None = None) -> int:
    """What this person scores with it; ``written`` is what the Keeper typed for a skill the card does not have."""
    written = written or untrained_weapon_value(name, skills)
    try:
        if gun:
            return resolve_investigator_firearm_skill_value(skill_name=name, skills=skills, card_skill_value=written)
        return resolve_investigator_melee_weapon_skill_value(skill_name=name, skills=skills, card_skill_value=written or 0)
    except ValueError as exc:
        raise ValueError(f"人物卡上没有{name}这项技能，请写上成功率。") from exc


def repair_skill(weapon: CharacterWeaponProfile, skills: dict[str, int]) -> tuple[str, int]:
    """Clearing a jam takes the gun's own skill or Mechanical Repair, whichever this person does better."""
    choices = [(REPAIR_SKILL, skills.get(REPAIR_SKILL, 0))]
    choices.insert(0, (weapon.skill_name, weapon_skill_on_card(
        weapon.skill_name, gun=True, skills=skills, written=weapon.card_skill_value)))
    return max(choices, key=lambda choice: choice[1])
