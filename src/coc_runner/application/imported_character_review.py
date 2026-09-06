from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, field_validator

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.character_sheet_review import validate_reviewed_character_resources
from coc_runner.domain.models import Character, CharacterAttributes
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
    mp: int = Field(ge=0, le=99)
    san: int = Field(ge=0, le=99)
    luck: int = Field(ge=0, le=99)
    armor: int = Field(ge=0, le=99)
    skills: dict[str, int] = Field(min_length=1, max_length=120)
    starting_inventory: list[str] = Field(default_factory=list, max_length=60)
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
            raise ValueError("技能名须为 1–80 个字符。")
        if len({key.strip() for key in value}) != len(value):
            raise ValueError("不能重复填写同一技能。")
        return {key.strip(): score for key, score in value.items()}

    @field_validator("starting_inventory")
    @classmethod
    def validate_inventory(cls, value: list[str]) -> list[str]:
        if any(not item.strip() or len(item) > 200 for item in value):
            raise ValueError("每项装备须为 1–200 个字符。")
        return [item.strip() for item in value]


@dataclass(frozen=True)
class ImportedCharacterReviewPreview:
    extraction: CharacterSheetExtraction
    changed_fields: list[str]
    character: Character
    maximum_sanity: int


def require_imported_character(source: KnowledgeSourceState) -> CharacterSheetExtraction:
    if (
        source.source_kind != KnowledgeSourceKind.CHARACTER_SHEET
        or source.source_format != KnowledgeSourceFormat.XLSX
        or source.source_metadata.get("creation_origin") == "manual_web_builder"
        or source.character_sheet_extraction is None
        or source.character_sheet_review is None
    ):
        raise ValueError("只能复核已提取的 XLSX 人物卡；手动创建的人物卡请使用原编辑入口。")
    return source.character_sheet_extraction


def imported_character_fingerprint(source: KnowledgeSourceState) -> str:
    require_imported_character(source)
    payload = json.dumps(source.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def require_imported_character_version(
    source: KnowledgeSourceState, expected_fingerprint: str,
) -> None:
    if expected_fingerprint != imported_character_fingerprint(source):
        raise ConflictError("人物卡已在另一个页面更新；没有覆盖较新版本。请重新打开复核页。")


def preview_imported_character_review(
    source: KnowledgeSourceState, draft: ImportedCharacterReviewDraft,
) -> ImportedCharacterReviewPreview:
    extraction = require_imported_character(source)
    character = Character(
        id=extraction.character_id,
        name=draft.investigator_name,
        occupation=draft.occupation,
        age=draft.age,
        attributes=draft.attributes,
        skills=draft.skills,
        weapons=extraction.weapons,
        melee_weapons=extraction.melee_weapons,
        armor_value=draft.armor,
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
            **{key: getattr(draft, key) for key in ("hp", "mp", "san", "luck", "armor")},
        },
    )
    # Copy the full extraction, retaining unsupported auxiliary values and cell provenance.
    approved = CharacterSheetExtraction.model_validate({
        **extraction.model_dump(), **updates,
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
    if not draft.keeper_review_confirmed or not draft.reviewer_name or not draft.review_note:
        raise ValueError("请填写 Keeper 姓名、复核说明，并明确勾选确认后再保存。")
    if len(source.character_sheet_revisions) >= 100:
        raise ValueError("这张来源已达到 100 次复核上限；请另存为新人物卡来源。")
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
