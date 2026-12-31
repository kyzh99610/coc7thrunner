from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, field_validator

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.character_sheet_review import validate_reviewed_character_resources
from coc_runner.domain.models import (
    Character, CharacterAttributes, CharacterMeleeWeaponProfile, CharacterWeaponProfile,
)
from knowledge.schemas import (
    CharacterImportReview,
    CharacterSheetExtraction,
    CharacterSheetRevision,
    KnowledgeSourceFormat,
    KnowledgeSourceKind,
    KnowledgeSourceState,
)


class ImportedCharacterReviewDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    investigator_name: str = Field(min_length=1, max_length=80)
    occupation: str = Field(min_length=1, max_length=80)
    player_name: str = Field(default="", max_length=80)
    era: str = Field(min_length=1, max_length=80)
    age: int = Field(ge=15, le=99)
    sex: str = Field(default="", max_length=80)
    residence: str = Field(default="", max_length=120)
    hometown: str = Field(default="", max_length=120)
    attributes: CharacterAttributes
    hp: int = Field(ge=0, le=99)
    hp_max: int = Field(ge=1, le=99)
    mp: int = Field(ge=0, le=99)
    san: int = Field(ge=0, le=99)
    luck: int = Field(ge=0, le=99)
    armor: int = Field(ge=0, le=99)
    skills: dict[str, int] = Field(min_length=1, max_length=120)
    starting_inventory: list[str] = Field(default_factory=list, max_length=60)
    # Left out, the weapons stay as the card had them.
    weapons: list[CharacterWeaponProfile] | None = Field(default=None, max_length=12)
    melee_weapons: list[CharacterMeleeWeaponProfile] | None = Field(default=None, max_length=12)
    background_traits: str = Field(default="", max_length=12000)
    campaign_notes: str = Field(default="", max_length=12000)
    secrets: str = Field(default="", max_length=12000)
    reviewer_name: str = Field(default="", max_length=80)
    review_note: str = Field(default="", max_length=1200)
    keeper_review_confirmed: bool = False

    @field_validator("skills")
    @classmethod
    def validate_skill_names(cls, value: dict[str, int]) -> dict[str, int]:
        if any(not key.strip() or len(key) > 80 for key in value):
            raise ValueError("技能名要在 80 个字以内。")
        if len({key.strip() for key in value}) != len(value):
            raise ValueError("同一项技能只能写一次。")
        return {key.strip(): score for key, score in value.items()}

    @field_validator("starting_inventory")
    @classmethod
    def validate_inventory(cls, value: list[str]) -> list[str]:
        if any(not item.strip() or len(item) > 200 for item in value):
            raise ValueError("每件物品要在 200 个字以内。")
        return [item.strip() for item in value]


@dataclass(frozen=True)
class ImportedCharacterReviewPreview:
    extraction: CharacterSheetExtraction
    changed_fields: list[str]
    character: Character
    maximum_sanity: int


def hit_points_by_rule(attributes: CharacterAttributes) -> int:
    return max(1, (attributes.constitution + attributes.size) // 10)


def _reviewed_weapons[Weapon: (CharacterWeaponProfile, CharacterMeleeWeaponProfile)](
    original: list[Weapon], written: list[Weapon] | None, prefix: str,
) -> list[Weapon]:
    """An untouched line keeps its own cell on the card; anything else becomes the Keeper's own entry."""
    if written is None:
        return list(original)
    own = {"weapon_id", "source_anchor"}
    left, kept = list(original), []
    for weapon in written:
        same = next((one for one in left if one.model_dump(exclude=own) == weapon.model_dump(exclude=own)), None)
        same = same or next((one for one in left if one.name == weapon.name), None)
        if same is not None:
            left.remove(same)
            weapon = weapon.model_copy(update={"weapon_id": same.weapon_id, "source_anchor": same.source_anchor})
        kept.append(weapon)
    taken = {weapon.weapon_id for weapon in original}
    number = 0
    for index, weapon in enumerate(kept):
        if weapon.weapon_id in taken:
            continue
        number += 1
        while f"{prefix}-{number}" in taken:
            number += 1
        kept[index] = weapon.model_copy(update={"weapon_id": f"{prefix}-{number}", "source_anchor": None})
    return kept


def require_imported_character(source: KnowledgeSourceState) -> CharacterSheetExtraction:
    if (
        source.source_kind != KnowledgeSourceKind.CHARACTER_SHEET
        or source.source_format != KnowledgeSourceFormat.XLSX
        or source.source_metadata.get("creation_origin") == "manual_web_builder"
        or source.character_sheet_extraction is None
        or source.character_sheet_review is None
    ):
        raise ValueError("手动创建的人物卡请用“编辑”。")
    return source.character_sheet_extraction


def imported_character_fingerprint(source: KnowledgeSourceState) -> str:
    require_imported_character(source)
    payload = json.dumps(source.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def require_imported_character_version(
    source: KnowledgeSourceState, expected_fingerprint: str,
) -> None:
    if expected_fingerprint != imported_character_fingerprint(source):
        raise ConflictError("人物卡在别的页面改过了，请重新打开。")


def preview_imported_character_review(
    source: KnowledgeSourceState, draft: ImportedCharacterReviewDraft,
) -> ImportedCharacterReviewPreview:
    extraction = require_imported_character(source)
    rule_hit_points = hit_points_by_rule(draft.attributes)
    if draft.hp_max < rule_hit_points:
        raise ValueError(f"按体质和体型，生命上限至少 {rule_hit_points}。")
    character = Character(
        id=extraction.character_id,
        name=draft.investigator_name,
        occupation=draft.occupation,
        age=draft.age,
        attributes=draft.attributes,
        skills=draft.skills,
        weapons=_reviewed_weapons(extraction.weapons, draft.weapons, "checked-gun"),
        melee_weapons=_reviewed_weapons(extraction.melee_weapons, draft.melee_weapons, "checked-blade"),
        armor_value=draft.armor,
        extra_hit_points=draft.hp_max - rule_hit_points,
        starting_luck=draft.luck,
    )
    maximum_sanity = validate_reviewed_character_resources(
        character, hit_points=draft.hp, magic_points=draft.mp, sanity=draft.san,
    )
    updates = {
        field: getattr(draft, field) or None
        for field in (
            "investigator_name", "occupation", "player_name", "sex", "residence",
            "hometown", "background_traits", "campaign_notes", "secrets",
        )
    }
    for field, value in updates.items():
        original = getattr(extraction, field)
        if isinstance(original, str) and isinstance(value, str):
            # HTML textareas submit CRLF; a round trip must not rewrite untouched notes.
            normalized_original = original.replace("\r\n", "\n").replace("\r", "\n").strip()
            normalized_value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
            if normalized_original == normalized_value:
                updates[field] = original
    updates.update(
        era=draft.era,
        age=draft.age,
        core_stats={**extraction.core_stats, **draft.attributes.model_dump()},
        skills=dict(draft.skills),
        starting_inventory=list(draft.starting_inventory),
        derived_stats={
            **extraction.derived_stats,
            **{key: getattr(draft, key) for key in ("hp", "hp_max", "mp", "san", "luck", "armor")},
        },
    )
    # Copy the full extraction, retaining unsupported auxiliary values and cell provenance.
    approved = CharacterSheetExtraction.model_validate({
        **extraction.model_dump(), **updates,
        "weapons": [weapon.model_dump() for weapon in character.weapons],
        "melee_weapons": [weapon.model_dump() for weapon in character.melee_weapons],
    })
    before = extraction.model_dump()
    after = approved.model_dump()
    changed = [key for key in after if before.get(key) != after[key]]
    return ImportedCharacterReviewPreview(approved, changed, character, maximum_sanity)


def build_reviewed_imported_character(
    source: KnowledgeSourceState,
    draft: ImportedCharacterReviewDraft,
    *,
    expected_fingerprint: str,
) -> KnowledgeSourceState:
    require_imported_character_version(source, expected_fingerprint)
    if not draft.keeper_review_confirmed or not draft.reviewer_name:
        raise ValueError("要由主持人检查过才能保存。")
    if len(source.character_sheet_revisions) >= 100:
        raise ValueError("这张卡改过太多次了，请另存一张新的。")
    preview = preview_imported_character_review(source, draft)
    extraction = require_imported_character(source)
    previous_review = source.character_sheet_review
    assert previous_review is not None
    revision = CharacterSheetRevision(
        revision=len(source.character_sheet_revisions) + 1,
        reviewer_name=draft.reviewer_name,
        review_note=draft.review_note,
        previous_fingerprint=expected_fingerprint,
        previous_extraction=extraction.model_copy(deep=True),
        approved_extraction=preview.extraction.model_copy(deep=True),
        previous_review=previous_review.model_copy(deep=True),
        changed_fields=preview.changed_fields,
    )
    review = CharacterImportReview.model_validate({
        **previous_review.model_dump(), "manual_review_required": False,
    })
    return source.model_copy(deep=True, update={
        "source_title_zh": f"{draft.investigator_name} 人物卡",
        "character_sheet_extraction": preview.extraction,
        "character_sheet_review": review,
        "character_sheet_revisions": [*source.character_sheet_revisions, revision],
        "source_metadata": {
            **source.source_metadata,
            "creation_status": "keeper_reviewed",
            "import_review_revision": str(revision.revision),
        },
        "updated_at": datetime.now(timezone.utc),
    })
