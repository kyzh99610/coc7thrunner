from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

from coc_runner.domain.dice import compute_damage_bonus_expression
from coc_runner.domain.models import (
    Character,
    CharacterAttributes,
    LanguagePreference,
    VisibilityScope,
)
from coc_runner.error_details import build_structured_error_detail
from knowledge.schemas import (
    CharacterImportReview,
    CharacterSheetExtraction,
    ImportFieldProvenance,
    KnowledgeSourceFormat,
    KnowledgeSourceKind,
    KnowledgeSourceState,
)


MANUAL_INVESTIGATOR_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第三章（PDF p23-28 / 印刷页15-20）"
)
MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE = "COC七版规则空白卡.xlsx"
MANUAL_INVESTIGATOR_PROFILE = "manual_web_builder_v1"
MANUAL_INVESTIGATOR_SOURCE_PREFIX = "manual-character-"
_CREATION_REQUEST_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")


def _creation_error(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return build_structured_error_detail(
        code=code,
        message=message,
        scope="manual_investigator_creation",
        **extra,
    )


class ManualInvestigatorDraft(BaseModel):
    creation_request_id: str = Field(min_length=32, max_length=32)
    investigator_name: str = Field(min_length=1, max_length=80)
    player_name: str | None = Field(default=None, max_length=80)
    occupation: str = Field(min_length=1, max_length=80)
    era: str = Field(default="1920s", min_length=1, max_length=40)
    age: int = Field(ge=15, le=99)
    sex: str | None = Field(default=None, max_length=40)
    residence: str | None = Field(default=None, max_length=120)
    hometown: str | None = Field(default=None, max_length=120)
    attributes: CharacterAttributes
    starting_luck: int = Field(ge=0, le=99)
    skills: dict[str, int] = Field(min_length=3, max_length=60)
    starting_inventory: list[str] = Field(default_factory=list, max_length=30)
    personal_description: str | None = Field(default=None, max_length=600)
    ideology_and_beliefs: str | None = Field(default=None, max_length=600)
    significant_people: str | None = Field(default=None, max_length=600)
    meaningful_locations: str | None = Field(default=None, max_length=600)
    treasured_possessions: str | None = Field(default=None, max_length=600)
    traits: str | None = Field(default=None, max_length=600)
    player_private_notes: str | None = Field(default=None, max_length=1200)
    keeper_secret: str | None = Field(default=None, max_length=1200)
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    keeper_review_confirmed: bool = False

    @field_validator("creation_request_id")
    @classmethod
    def validate_creation_request_id(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _CREATION_REQUEST_ID_PATTERN.fullmatch(normalized):
            raise ValueError("creation_request_id must be 32 lowercase hexadecimal characters")
        return normalized

    @field_validator(
        "investigator_name",
        "occupation",
        "era",
        mode="before",
    )
    @classmethod
    def normalize_required_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator(
        "player_name",
        "sex",
        "residence",
        "hometown",
        "personal_description",
        "ideology_and_beliefs",
        "significant_people",
        "meaningful_locations",
        "treasured_possessions",
        "traits",
        "player_private_notes",
        "keeper_secret",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        return normalized or None

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, value: dict[str, int]) -> dict[str, int]:
        normalized: dict[str, int] = {}
        for raw_name, raw_score in value.items():
            name = raw_name.strip()
            score = int(raw_score)
            if not name:
                raise ValueError("技能名称不能为空")
            if name in normalized:
                raise ValueError(f"技能名称重复：{name}")
            if not 0 <= score <= 100:
                raise ValueError(f"技能 {name} 的数值必须在 0 到 100 之间")
            normalized[name] = score
        return normalized

    @field_validator("starting_inventory")
    @classmethod
    def normalize_inventory(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw_item in value:
            item = raw_item.strip()
            if item and item not in normalized:
                normalized.append(item)
        return normalized


class ManualInvestigatorPreview(BaseModel):
    source_id: str
    character: Character
    derived_stats: dict[str, int | str]
    skill_count: int = Field(ge=3)
    inventory_count: int = Field(ge=0)
    public_background: str | None = None
    player_private_notes_present: bool = False
    keeper_secret_present: bool = False
    rules_reference: str = MANUAL_INVESTIGATOR_RULE_REFERENCE
    template_reference: str = MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE


class ManualInvestigatorCreationResult(BaseModel):
    source: KnowledgeSourceState
    preview: ManualInvestigatorPreview
    created: bool


def parse_manual_skill_lines(raw_value: str) -> dict[str, int]:
    skills: dict[str, int] = {}
    for line_number, raw_line in enumerate(raw_value.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        separator = next((item for item in ("=", "：", ":") if item in line), None)
        if separator is None:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_line_invalid",
                    f"技能第 {line_number} 行缺少“=”或冒号，例如：侦查=60。",
                    line_number=line_number,
                )
            )
        raw_name, raw_score = line.split(separator, maxsplit=1)
        name = raw_name.strip()
        score_text = raw_score.strip()
        if not name or not score_text.isdigit():
            raise ValueError(
                _creation_error(
                    "manual_character_skill_line_invalid",
                    f"技能第 {line_number} 行必须是“技能名=0到100的整数”。",
                    line_number=line_number,
                )
            )
        if name in skills:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_duplicate",
                    f"技能“{name}”填写了多次，请只保留一行。",
                    skill_name=name,
                )
            )
        score = int(score_text)
        if not 0 <= score <= 100:
            raise ValueError(
                _creation_error(
                    "manual_character_skill_out_of_range",
                    f"技能“{name}”必须在 0 到 100 之间。",
                    skill_name=name,
                )
            )
        skills[name] = score
    if len(skills) < 3:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_few",
                "至少填写 3 项可用于调查的技能。",
                skill_count=len(skills),
            )
        )
    if len(skills) > 60:
        raise ValueError(
            _creation_error(
                "manual_character_skills_too_many",
                "人物卡最多保存 60 项技能。",
                skill_count=len(skills),
            )
        )
    return skills


def parse_manual_inventory_lines(raw_value: str) -> list[str]:
    inventory: list[str] = []
    for raw_line in raw_value.splitlines():
        item = raw_line.strip().lstrip("-•").strip()
        if item and item not in inventory:
            inventory.append(item)
    if len(inventory) > 30:
        raise ValueError(
            _creation_error(
                "manual_character_inventory_too_many",
                "开局装备最多保存 30 项。",
                inventory_count=len(inventory),
            )
        )
    return inventory


def compose_manual_public_background(draft: ManualInvestigatorDraft) -> str | None:
    sections = (
        ("个人描述", draft.personal_description),
        ("思想与信念", draft.ideology_and_beliefs),
        ("重要之人", draft.significant_people),
        ("意义非凡之地", draft.meaningful_locations),
        ("宝贵之物", draft.treasured_possessions),
        ("特质", draft.traits),
    )
    lines = [f"{label}：{value}" for label, value in sections if value]
    return "\n".join(lines) if lines else None


def manual_investigator_source_id(creation_request_id: str) -> str:
    return f"{MANUAL_INVESTIGATOR_SOURCE_PREFIX}{creation_request_id}"


def _draft_fingerprint(draft: ManualInvestigatorDraft) -> str:
    payload = draft.model_dump(
        mode="json",
        exclude={"keeper_review_confirmed"},
    )
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def build_manual_investigator_preview(
    draft: ManualInvestigatorDraft,
) -> ManualInvestigatorPreview:
    public_background = compose_manual_public_background(draft)
    character = Character(
        id=f"character-manual-{draft.creation_request_id}",
        name=draft.investigator_name,
        occupation=draft.occupation,
        age=draft.age,
        language_preference=draft.language_preference,
        attributes=draft.attributes,
        skills=dict(draft.skills),
        starting_luck=draft.starting_luck,
        notes=public_background,
    )
    derived_stats: dict[str, int | str] = {
        "hp": character.max_hit_points,
        "mp": character.max_magic_points,
        "san": character.starting_sanity,
        "luck": character.starting_luck,
        "movement_rate": character.movement_rate,
        "damage_bonus": compute_damage_bonus_expression(
            strength=character.attributes.strength,
            size=character.attributes.size,
        ),
    }
    return ManualInvestigatorPreview(
        source_id=manual_investigator_source_id(draft.creation_request_id),
        character=character,
        derived_stats=derived_stats,
        skill_count=len(draft.skills),
        inventory_count=len(draft.starting_inventory),
        public_background=public_background,
        player_private_notes_present=bool(draft.player_private_notes),
        keeper_secret_present=bool(draft.keeper_secret),
    )


def build_manual_investigator_source(
    draft: ManualInvestigatorDraft,
) -> tuple[KnowledgeSourceState, ManualInvestigatorPreview]:
    if not draft.keeper_review_confirmed:
        raise ValueError(
            _creation_error(
                "manual_character_keeper_confirmation_required",
                "保存前必须由 Keeper 确认属性、技能、背景和私密字段已经复核。",
            )
        )
    preview = build_manual_investigator_preview(draft)
    fingerprint = _draft_fingerprint(draft)
    public_background = preview.public_background
    provenance_base = {
        "source_workbook": "manual_web_builder",
        "source_sheet": "原创调查员表单",
    }
    provenance: dict[str, ImportFieldProvenance] = {
        "investigator_name": ImportFieldProvenance(
            **provenance_base,
            source_anchor="investigator_name",
        ),
        "occupation": ImportFieldProvenance(
            **provenance_base,
            source_anchor="occupation",
        ),
        "starting_inventory": ImportFieldProvenance(
            **provenance_base,
            source_anchor="starting_inventory",
        ),
        "derived_stats.hp": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.constitution+attributes.size",
        ),
        "derived_stats.mp": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.power",
        ),
        "derived_stats.san": ImportFieldProvenance(
            **provenance_base,
            source_anchor="attributes.power",
        ),
        "derived_stats.luck": ImportFieldProvenance(
            **provenance_base,
            source_anchor="starting_luck",
        ),
    }
    for stat_name in CharacterSheetExtraction.REQUIRED_CORE_STATS:
        provenance[f"core_stats.{stat_name}"] = ImportFieldProvenance(
            **provenance_base,
            source_anchor=f"attributes.{stat_name}",
        )
    extraction = CharacterSheetExtraction(
        character_id=preview.character.id,
        investigator_name=draft.investigator_name,
        player_name=draft.player_name,
        occupation=draft.occupation,
        era=draft.era,
        age=draft.age,
        sex=draft.sex,
        residence=draft.residence,
        hometown=draft.hometown,
        core_stats=draft.attributes.model_dump(mode="json"),
        derived_stats=dict(preview.derived_stats),
        skills=dict(draft.skills),
        starting_inventory=list(draft.starting_inventory),
        background_traits=public_background,
        secrets=draft.keeper_secret,
        campaign_notes=draft.player_private_notes,
        template_profile=MANUAL_INVESTIGATOR_PROFILE,
        source_metadata={
            "creation_origin": "manual_web_builder",
            "creation_status": "keeper_confirmed",
            "creation_fingerprint": fingerprint,
            "rules_reference": MANUAL_INVESTIGATOR_RULE_REFERENCE,
            "template_reference": MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
        },
        field_provenance=provenance,
        extraction_confidence=1.0,
        ambiguous_fields=[],
    )
    reliable_fields = [
        "investigator_name",
        "occupation",
        "age",
        "core_stats",
        "derived_stats",
        "skills",
    ]
    for field_name in (
        "player_name",
        "sex",
        "residence",
        "hometown",
        "starting_inventory",
        "background_traits",
        "secrets",
        "campaign_notes",
    ):
        if getattr(extraction, field_name):
            reliable_fields.append(field_name)
    review = CharacterImportReview(
        template_profile_used=MANUAL_INVESTIGATOR_PROFILE,
        reliably_extracted_fields=reliable_fields,
        ambiguous_fields=[],
        manual_review_required=False,
        warnings=[],
    )
    source = KnowledgeSourceState(
        source_id=preview.source_id,
        source_kind=KnowledgeSourceKind.CHARACTER_SHEET,
        source_format=KnowledgeSourceFormat.JSON,
        document_identity=f"manual-investigator:{draft.creation_request_id}",
        source_title_zh=f"{draft.investigator_name} 人物卡",
        source_metadata={
            "card_category": "investigator",
            "creation_origin": "manual_web_builder",
            "creation_status": "keeper_confirmed",
            "creation_fingerprint": fingerprint,
            "player_private_notes_present": str(
                bool(draft.player_private_notes)
            ).lower(),
            "keeper_secret_present": str(bool(draft.keeper_secret)).lower(),
            "rules_reference": MANUAL_INVESTIGATOR_RULE_REFERENCE,
            "template_reference": MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
        },
        default_visibility=VisibilityScope.KP_ONLY,
        is_authoritative=True,
        character_sheet_extraction=extraction,
        character_sheet_review=review,
    )
    return source, preview
