from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _build_manual_investigator_draft_from_form,
    _default_manual_investigator_form_values,
    _investigator_skill_options,
    _render_investigator_check_reference,
)
from coc_runner.application.investigator_creation import (
    MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_PROFILE,
    MANUAL_INVESTIGATOR_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
    ManualInvestigatorDraft,
    build_manual_investigator_preview,
    build_manual_investigator_source,
    manual_investigator_creation_fingerprint,
    manual_investigator_draft_from_source,
    parse_manual_inventory_lines,
    parse_manual_skill_allocation_lines,
    parse_manual_skill_lines,
)
from coc_runner.domain.character_creation import (
    CreditRatingReviewStatus,
    InvestigatorSkillAllocation,
    OccupationPointFormula,
    SkillBaseValueReviewStatus,
    SkillPointBudgetStatus,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    CharacterAttributes,
    ViewerRole,
    VisibilityScope,
)
from knowledge.schemas import (
    KnowledgeSourceFormat,
    KnowledgeSourceKind,
    KnowledgeSourceRegistration,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_ROOT = REPOSITORY_ROOT / "coc7th rules and templates"
RULEBOOK_PATH = REFERENCE_ROOT / "COC7th核心规则书v1.2.1.pdf"
BLANK_CARD_PATH = REFERENCE_ROOT / "COC七版规则空白卡.xlsx"


def _draft(
    *,
    creation_request_id: str = "a" * 32,
    investigator_name: str = "沈砚",
    keeper_review_confirmed: bool = True,
) -> ManualInvestigatorDraft:
    return ManualInvestigatorDraft(
        creation_request_id=creation_request_id,
        investigator_name=investigator_name,
        player_name="测试玩家",
        occupation="现场调查记者",
        era="1920s",
        age=30,
        sex="女",
        residence="雾港",
        hometown="上海",
        attributes=CharacterAttributes(
            strength=50,
            constitution=55,
            size=60,
            dexterity=65,
            appearance=45,
            intelligence=70,
            power=60,
            education=75,
        ),
        starting_luck=52,
        occupation_point_formula=OccupationPointFormula.EDUCATION_X4,
        occupation_credit_rating_minimum=9,
        occupation_credit_rating_maximum=30,
        skill_allocations=[
            InvestigatorSkillAllocation(
                skill_name="侦查",
                base_value=25,
                occupation_points=45,
                personal_interest_points=0,
            ),
            InvestigatorSkillAllocation(
                skill_name="图书馆使用",
                base_value=20,
                occupation_points=45,
                personal_interest_points=0,
            ),
            InvestigatorSkillAllocation(
                skill_name="心理学",
                base_value=10,
                occupation_points=45,
                personal_interest_points=0,
            ),
            InvestigatorSkillAllocation(
                skill_name="话术",
                base_value=5,
                occupation_points=45,
                personal_interest_points=0,
            ),
            InvestigatorSkillAllocation(
                skill_name="信用评级",
                base_value=0,
                occupation_points=20,
                personal_interest_points=0,
            ),
        ],
        starting_inventory=["笔记本", "手电筒", "便携相机"],
        personal_description="总穿一件旧风衣。",
        social_background="在报社与码头工人之间跑线索。",
        core_motivation="查明编辑失踪的原因。",
        fears_and_weaknesses="害怕独自留在没有灯的房间。",
        ideology_and_beliefs="事实应当经得起交叉核对。",
        significant_people="失踪的编辑老师。",
        meaningful_locations="雾港旧报馆。",
        treasured_possessions="刻有日期的钢笔。",
        traits="追问时很有耐心。",
        player_private_notes="PLAYER-PRIVATE-INK-MARK",
        keeper_secret="KEEPER-ONLY-EDITOR-TRUTH",
        keeper_review_confirmed=keeper_review_confirmed,
    )


def _form(
    *,
    preset_id: str = "field_investigator",
    creation_request_id: str = "b" * 32,
    investigator_name: str = "沈砚",
    confirmed: bool = False,
) -> dict[str, str]:
    values = _default_manual_investigator_form_values(preset_id=preset_id)
    values.update(
        {
            "creation_request_id": creation_request_id,
            "investigator_name": investigator_name,
            "player_name": "网页玩家",
            "personal_description": "PUBLIC-BACKGROUND-COAT",
            "social_background": "住在旧报馆的普通记者。",
            "core_motivation": "寻找失踪的编辑并核对证据。",
            "ideology_and_beliefs": "每份证词都需要核实。",
            "significant_people": "失踪的编辑老师。",
            "meaningful_locations": "旧报馆的资料室。",
            "treasured_possessions": "编辑赠送的钢笔。",
            "traits": "有耐心，也乐于倾听。",
            "fears_and_weaknesses": "PRIVATE-WEB-FEAR-OF-DARKNESS",
            "player_private_notes": "PLAYER-PRIVATE-WEB-NOTE",
            "keeper_secret": "KEEPER-ONLY-WEB-SECRET",
            "keeper_review_confirmed": "confirmed" if confirmed else "",
        }
    )
    return values


def _save_manual_card(
    client: TestClient,
    *,
    preset_id: str = "field_investigator",
    creation_request_id: str = "b" * 32,
    investigator_name: str = "沈砚",
) -> str:
    values = _form(
        preset_id=preset_id,
        creation_request_id=creation_request_id,
        investigator_name=investigator_name,
        confirmed=True,
    )
    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    source_id = response.headers["location"].rsplit("/", maxsplit=1)[-1]
    assert source_id == f"manual-character-{creation_request_id}"
    return source_id


def _create_session(client: TestClient, data: dict[str, str]) -> str:
    response = client.post("/app/setup", data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    return response.headers["location"].rsplit("/", maxsplit=1)[-1]


def test_manual_builder_is_anchored_to_repository_rulebook_and_blank_card() -> None:
    assert RULEBOOK_PATH.is_file()
    assert RULEBOOK_PATH.stat().st_size > 0
    assert BLANK_CARD_PATH.is_file()
    assert BLANK_CARD_PATH.stat().st_size > 0
    assert "第三章" in MANUAL_INVESTIGATOR_RULE_REFERENCE
    assert "PDF p23-28" in MANUAL_INVESTIGATOR_RULE_REFERENCE
    assert "第3.2-3.3节" in MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE
    assert "PDF p27-32" in MANUAL_INVESTIGATOR_SKILL_POINT_RULE_REFERENCE
    assert "第三章 3.5" in MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
    assert "PDF p36-37" in MANUAL_INVESTIGATOR_FINANCIAL_RULE_REFERENCE
    assert MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE == BLANK_CARD_PATH.name


def test_manual_draft_derives_coc7e_stats_and_builds_reviewed_safe_source() -> None:
    draft = _draft()

    preview = build_manual_investigator_preview(draft)
    source, source_preview = build_manual_investigator_source(draft)

    assert preview == source_preview
    assert preview.derived_stats == {
        "hp": 11,
        "mp": 12,
        "san": 60,
        "luck": 52,
        "movement_rate": 7,
        "damage_bonus": "0",
    }
    assert preview.skill_point_budget.status == SkillPointBudgetStatus.WITHIN_BUDGET
    assert preview.skill_point_budget.occupation_spent == 200
    assert preview.skill_point_budget.occupation_budget == 300
    assert preview.skill_point_budget.personal_interest_budget == 140
    assert preview.skill_point_budget.personal_interest_spent == 0
    assert preview.skill_base_value_review.status == SkillBaseValueReviewStatus.VERIFIED
    assert preview.skill_base_value_review.verified_skill_count == 5
    assert preview.credit_rating_review.status == CreditRatingReviewStatus.VERIFIED
    assert preview.credit_rating_review.credit_rating == 20
    assert preview.financial_profile is not None
    assert preview.financial_profile.cash_label == "$40"
    assert preview.financial_profile.other_assets_label == "$1,000"
    assert preview.financial_profile.spending_level_label == "$10"
    assert source.source_kind == KnowledgeSourceKind.CHARACTER_SHEET
    assert source.source_format == KnowledgeSourceFormat.JSON
    assert source.default_visibility == VisibilityScope.KP_ONLY
    assert source.source_path is None
    assert source.is_authoritative is True
    assert source.character_sheet_review is not None
    assert source.character_sheet_review.manual_review_required is False
    assert source.character_sheet_review.template_profile_used == MANUAL_INVESTIGATOR_PROFILE
    extraction = source.character_sheet_extraction
    assert extraction is not None
    assert extraction.template_profile == MANUAL_INVESTIGATOR_PROFILE
    assert extraction.starting_inventory == ["笔记本", "手电筒", "便携相机"]
    assert extraction.source_metadata["occupation_point_formula"] == "education_x4"
    assert extraction.source_metadata["occupation_points_spent"] == "200"
    assert extraction.source_metadata["personal_interest_point_budget"] == "140"
    assert extraction.source_metadata["skill_point_budget_status"] == "within_budget"
    assert extraction.source_metadata["skill_base_value_review_status"] == "verified"
    assert extraction.source_metadata["skill_base_value_mismatch_count"] == "0"
    assert extraction.source_metadata["skill_base_value_unrecognized_count"] == "0"
    assert extraction.source_metadata["credit_rating"] == "20"
    assert extraction.source_metadata["credit_rating_review_status"] == "verified"
    assert extraction.source_metadata["living_standard"] == "average"
    assert extraction.source_metadata["cash_cents"] == "4000"
    assert extraction.source_metadata["other_assets_cents"] == "100000"
    assert extraction.source_metadata["spending_level_cents"] == "1000"
    assert '"skill_name":"侦查"' in extraction.source_metadata["skill_allocations_json"]
    assert extraction.campaign_notes == "PLAYER-PRIVATE-INK-MARK"
    assert extraction.secrets == "KEEPER-ONLY-EDITOR-TRUTH"
    assert extraction.field_provenance["core_stats.strength"].source_anchor == (
        "attributes.strength"
    )
    assert source.source_metadata["player_private_notes_present"] == "true"
    assert source.source_metadata["keeper_secret_present"] == "true"
    assert "PLAYER-PRIVATE-INK-MARK" not in str(source.source_metadata)
    assert "KEEPER-ONLY-EDITOR-TRUTH" not in str(source.source_metadata)


def test_saved_manual_source_round_trips_back_to_an_editable_draft() -> None:
    original = _draft()
    source, _ = build_manual_investigator_source(original)

    rebuilt = manual_investigator_draft_from_source(source)

    assert rebuilt.model_dump(
        mode="json",
        exclude={
            "keeper_review_confirmed",
            "keeper_skill_rule_override",
            "keeper_skill_rule_override_reason",
        },
    ) == original.model_dump(
        mode="json",
        exclude={
            "keeper_review_confirmed",
            "keeper_skill_rule_override",
            "keeper_skill_rule_override_reason",
        },
    )
    assert rebuilt.keeper_review_confirmed is False
    assert manual_investigator_creation_fingerprint(source) == (
        source.source_metadata["creation_fingerprint"]
    )
    assert source.character_sheet_extraction is not None
    assert "background_sections_json" in (
        source.character_sheet_extraction.source_metadata
    )
    assert source.source_metadata["manual_revision"] == "1"


def test_manual_source_edit_rebuild_supports_cards_saved_before_edit_metadata() -> None:
    source, _ = build_manual_investigator_source(_draft())
    extraction = source.character_sheet_extraction
    assert extraction is not None
    legacy_extraction_metadata = dict(extraction.source_metadata)
    legacy_extraction_metadata.pop("background_sections_json")
    legacy_extraction_metadata.pop("manual_revision")
    legacy_source_metadata = dict(source.source_metadata)
    legacy_source_metadata.pop("manual_revision")
    legacy_source = source.model_copy(
        update={
            "source_metadata": legacy_source_metadata,
            "character_sheet_extraction": extraction.model_copy(
                update={"source_metadata": legacy_extraction_metadata}
            ),
        }
    )

    rebuilt = manual_investigator_draft_from_source(legacy_source)

    assert rebuilt.personal_description == "总穿一件旧风衣。"
    assert rebuilt.ideology_and_beliefs == "事实应当经得起交叉核对。"
    assert rebuilt.significant_people == "失踪的编辑老师。"
    assert rebuilt.meaningful_locations == "雾港旧报馆。"
    assert rebuilt.treasured_possessions == "刻有日期的钢笔。"
    assert rebuilt.traits == "追问时很有耐心。"


def test_manual_source_edit_rejects_malformed_structured_background_metadata() -> None:
    source, _ = build_manual_investigator_source(_draft())
    extraction = source.character_sheet_extraction
    assert extraction is not None
    malformed_metadata = dict(extraction.source_metadata)
    malformed_metadata["background_sections_json"] = json.dumps(
        {"personal_description": ["不是可编辑文本"]},
        ensure_ascii=False,
    )
    malformed_source = source.model_copy(
        update={
            "character_sheet_extraction": extraction.model_copy(
                update={"source_metadata": malformed_metadata}
            )
        }
    )

    with pytest.raises(ValueError, match="背景字段无法安全还原"):
        manual_investigator_draft_from_source(malformed_source)


def test_manual_builder_requires_keeper_confirmation_before_source_creation() -> None:
    with pytest.raises(ValueError, match="Keeper"):
        build_manual_investigator_source(
            _draft(keeper_review_confirmed=False)
        )


def test_manual_builder_blocks_overspend_until_keeper_records_override() -> None:
    payload = _draft().model_dump(mode="json")
    payload["skill_allocations"] = [
        {
            "skill_name": f"测试技能 {index}",
            "base_value": 0,
            "occupation_points": 80,
            "personal_interest_points": 0,
        }
        for index in range(1, 5)
    ] + [
        {
            "skill_name": "信用评级",
            "base_value": 0,
            "occupation_points": 20,
            "personal_interest_points": 0,
        }
    ]
    overspent = ManualInvestigatorDraft.model_validate(payload)

    preview = build_manual_investigator_preview(overspent)

    assert preview.skill_point_budget.occupation_remaining == -40
    assert preview.skill_point_budget.status == SkillPointBudgetStatus.OVER_BUDGET
    with pytest.raises(ValueError, match="技能点超出规则预算"):
        build_manual_investigator_source(overspent)

    payload["keeper_skill_rule_override"] = True
    payload["keeper_skill_rule_override_reason"] = "自定义低基准职业，经 Keeper 与玩家共同确认。"
    overridden = ManualInvestigatorDraft.model_validate(payload)
    source, overridden_preview = build_manual_investigator_source(overridden)

    assert overridden_preview.skill_point_budget.status == (
        SkillPointBudgetStatus.KEEPER_OVERRIDE
    )
    assert source.source_metadata["skill_rule_override_used"] == "true"
    assert source.source_metadata["skill_rule_override_reason_present"] == "true"
    extraction = source.character_sheet_extraction
    assert extraction is not None
    assert extraction.source_metadata["skill_rule_override_reason_sha256"]
    serialized = source.model_dump_json()
    assert "自定义低基准职业" not in serialized


def test_manual_builder_requires_meaningful_keeper_override_reason() -> None:
    payload = _draft().model_dump(mode="json")
    payload["keeper_skill_rule_override"] = True
    payload["keeper_skill_rule_override_reason"] = "太高"

    with pytest.raises(ValueError, match="至少 8 个字"):
        ManualInvestigatorDraft.model_validate(payload)

    payload["keeper_skill_rule_override"] = False
    payload["keeper_skill_rule_override_reason"] = "这条理由不应在未勾选覆盖时被接受。"
    with pytest.raises(ValueError, match="必须先勾选"):
        ManualInvestigatorDraft.model_validate(payload)


def test_manual_builder_requires_explicit_credit_rating_even_with_override() -> None:
    payload = _draft().model_dump(mode="json")
    payload["skill_allocations"] = [
        item
        for item in payload["skill_allocations"]
        if item["skill_name"] != "信用评级"
    ]
    missing = ManualInvestigatorDraft.model_validate(payload)

    preview = build_manual_investigator_preview(missing)

    assert preview.credit_rating_review.credit_rating is None
    assert preview.credit_rating_review.save_allowed is False
    assert preview.financial_profile is None
    with pytest.raises(ValueError, match="信用评级"):
        build_manual_investigator_source(missing)

    payload["keeper_skill_rule_override"] = True
    payload["keeper_skill_rule_override_reason"] = (
        "Keeper 同意职业例外，但不能替玩家凭空补写信用评级。"
    )
    overridden_missing = ManualInvestigatorDraft.model_validate(payload)
    with pytest.raises(ValueError, match="信用评级"):
        build_manual_investigator_source(overridden_missing)


def test_manual_builder_enforces_credit_point_order_and_allows_reviewed_exception() -> None:
    payload = _draft().model_dump(mode="json")
    credit_allocation = next(
        item
        for item in payload["skill_allocations"]
        if item["skill_name"] == "信用评级"
    )
    credit_allocation["occupation_points"] = 8
    credit_allocation["personal_interest_points"] = 12
    unordered = ManualInvestigatorDraft.model_validate(payload)

    preview = build_manual_investigator_preview(unordered)

    assert preview.credit_rating_review.credit_rating == 20
    assert preview.credit_rating_review.status == (
        CreditRatingReviewStatus.REQUIRES_KEEPER_OVERRIDE
    )
    assert preview.credit_rating_review.save_allowed is False
    with pytest.raises(ValueError, match="职业点投入顺序"):
        build_manual_investigator_source(unordered)

    payload["keeper_skill_rule_override"] = True
    payload["keeper_skill_rule_override_reason"] = (
        "本团自定义职业允许该例外，Keeper 已逐项核对并确认。"
    )
    overridden = ManualInvestigatorDraft.model_validate(payload)
    source, overridden_preview = build_manual_investigator_source(overridden)

    assert overridden_preview.credit_rating_review.status == (
        CreditRatingReviewStatus.KEEPER_OVERRIDE
    )
    assert source.source_metadata["credit_rating_review_status"] == "keeper_override"
    assert "自定义职业允许" not in source.model_dump_json()

def test_manual_builder_blocks_base_value_budget_bypass_until_keeper_override() -> None:
    payload = _draft().model_dump(mode="json")
    payload["skill_allocations"][0] = {
        "skill_name": "侦查",
        "base_value": 70,
        "occupation_points": 0,
        "personal_interest_points": 0,
    }
    tampered = ManualInvestigatorDraft.model_validate(payload)

    preview = build_manual_investigator_preview(tampered)

    assert preview.character.skills["侦查"] == 70
    assert preview.skill_point_budget.occupation_spent == 155
    assert preview.skill_base_value_review.status == (
        SkillBaseValueReviewStatus.REQUIRES_KEEPER_OVERRIDE
    )
    assert preview.skill_base_value_review.mismatch_count == 1
    assert preview.skill_base_value_review.issues[0].expected_base_value == 25
    with pytest.raises(ValueError, match="技能基础值与空白人物卡不一致"):
        build_manual_investigator_source(tampered)

    payload["keeper_skill_rule_override"] = True
    payload["keeper_skill_rule_override_reason"] = (
        "Keeper 已核对本团自定义基础值并承担规则例外审查。"
    )
    overridden = ManualInvestigatorDraft.model_validate(payload)
    source, overridden_preview = build_manual_investigator_source(overridden)

    assert overridden_preview.skill_base_value_review.status == (
        SkillBaseValueReviewStatus.KEEPER_OVERRIDE
    )
    assert source.source_metadata["skill_base_value_review_status"] == (
        "keeper_override"
    )
    serialized = source.model_dump_json()
    assert "承担规则例外审查" not in serialized


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("侦查=60\n心理学：50\n图书馆使用:70", {"侦查": 60, "心理学": 50, "图书馆使用": 70}),
        ("侦查=0\n心理学=50\n图书馆使用=100", {"侦查": 0, "心理学": 50, "图书馆使用": 100}),
    ],
)
def test_manual_skill_parser_accepts_supported_separators(
    raw_value: str,
    expected: dict[str, int],
) -> None:
    assert parse_manual_skill_lines(raw_value) == expected


@pytest.mark.parametrize(
    "raw_value",
    [
        "侦查=60\n心理学=50",
        "侦查=60\n侦查=70\n心理学=50",
        "侦查=101\n心理学=50\n图书馆使用=70",
        "侦查六十\n心理学=50\n图书馆使用=70",
    ],
)
def test_manual_skill_parser_fails_closed(raw_value: str) -> None:
    with pytest.raises(ValueError):
        parse_manual_skill_lines(raw_value)


def test_manual_skill_allocation_parser_matches_blank_card_columns() -> None:
    allocations = parse_manual_skill_allocation_lines(
        "侦查=25+45+0\n心理学：10+30+10\n图书馆使用:20+40+5"
    )

    assert [item.skill_name for item in allocations] == [
        "侦查",
        "心理学",
        "图书馆使用",
    ]
    assert [item.final_score for item in allocations] == [70, 50, 65]
    assert sum(item.occupation_points for item in allocations) == 115
    assert sum(item.personal_interest_points for item in allocations) == 15


@pytest.mark.parametrize(
    "raw_value",
    [
        "侦查=70\n心理学=50\n图书馆使用=65",
        "侦查=25+45\n心理学=10+40+0\n图书馆使用=20+45+0",
        "侦查=25+80+0\n心理学=10+40+0\n图书馆使用=20+45+0",
        "克苏鲁神话=0+1+0\n心理学=10+40+0\n图书馆使用=20+45+0",
    ],
)
def test_manual_skill_allocation_parser_fails_closed(raw_value: str) -> None:
    with pytest.raises(ValueError):
        parse_manual_skill_allocation_lines(raw_value)


def test_manual_inventory_parser_deduplicates_and_enforces_limit() -> None:
    assert parse_manual_inventory_lines("- 手电筒\n手电筒\n• 笔记本") == [
        "手电筒",
        "笔记本",
    ]
    with pytest.raises(ValueError):
        parse_manual_inventory_lines("\n".join(f"物品 {index}" for index in range(31)))


def test_manual_creation_service_is_idempotent_and_rejects_conflicting_reuse(
    client: TestClient,
) -> None:
    service = client.app.state.knowledge_service
    original = _draft(creation_request_id="c" * 32)

    created = service.create_manual_investigator(original)
    replayed = service.create_manual_investigator(original)

    assert created.created is True
    assert replayed.created is False
    assert replayed.source == created.source
    with pytest.raises(ConflictError):
        service.create_manual_investigator(
            _draft(
                creation_request_id="c" * 32,
                investigator_name="不同人物",
            )
        )
    persisted = service.get_source(created.source.source_id)
    assert persisted.character_sheet_extraction is not None
    assert persisted.character_sheet_extraction.investigator_name == "沈砚"


def test_manual_investigator_page_exposes_rules_template_and_four_editable_starts(
    client: TestClient,
) -> None:
    response = client.get("/app/investigators/new")

    assert response.status_code == 200
    html = response.text
    assert "创建原创调查员" in html
    assert "COC7th核心规则书v1.2.1" in html
    assert "第三章" in html
    assert "COC七版规则空白卡.xlsx" in html
    assert "属性 → 职业与技能 → 背景 → Keeper 复核" in html
    assert "4d6/2d6/1d6" in html
    assert "10/20/50" in html
    assert "最多三次离散射击" in html
    assert "系统当前只执行单发" not in html
    for label in (
        "现场调查员",
        "档案研究员",
        "急救医师",
        "机械技师",
        "力量 STR",
        "体质 CON",
        "体型 SIZ",
        "敏捷 DEX",
        "外貌 APP",
        "智力 INT",
        "意志 POW",
        "教育 EDU",
        "职业技能点公式",
        "技能分配文本（技能名=初始+职业点+兴趣点）",
        "兴趣点（INT × 2）",
        "职业信用评级下限",
        "职业信用评级上限",
        "信用评级=0+20+0",
        "Keeper 明确覆盖技能规则",
    ):
        assert label in html
    assert 'name="skill_row_0_name"' in html
    assert 'name="skill_row_0_base"' in html
    assert 'name="skill_row_0_occupation"' in html
    assert 'name="skill_row_0_interest"' in html
    assert 'name="skill_entry_mode"' in html
    assert 'value="add_skill_rows" formnovalidate' in html
    assert 'value="fill_skill_bases" formnovalidate' in html
    assert 'id="manual-skill-suggestions"' in html


def test_manual_investigator_preview_displays_shotgun_damage_and_range_bands(
    client: TestClient,
) -> None:
    values = _form(creation_request_id="7" * 32)
    values["weapons_text"] = (
        "12 号霰弹枪（泵动） | 射击（步枪/霰弹枪） | 25 | "
        "4d6/2d6/1d6 | 10/20/50 | 否 | 1 | 5 | 100 | 10"
    )

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "preview"},
    )

    assert response.status_code == 200
    assert "12 号霰弹枪（泵动）" in response.text
    assert "4d6/2d6/1d6" in response.text
    assert "射程 10/20/50 码" in response.text


def test_manual_investigator_melee_weapons_preview_and_save_structured_card_data(
    client: TestClient,
) -> None:
    values = _form(creation_request_id="6" * 32, confirmed=True)
    values["melee_weapons_text"] = (
        "中型刀具 | 斗殴 | 25 | 1D4+2+DB | 是\n"
        "长鞭 | 鞭子 | 5 | 1D3+半DB | 否"
    )

    preview_response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "preview"},
    )

    assert preview_response.status_code == 200
    assert "已复核近战武器：2 项" in preview_response.text
    assert "中型刀具" in preview_response.text
    assert "1d4+2+DB" in preview_response.text
    assert "可贯穿" in preview_response.text
    assert "长鞭" in preview_response.text
    assert "1d3+半DB" in preview_response.text

    save_response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )

    assert save_response.status_code == 303, save_response.text
    source_id = save_response.headers["location"].rsplit("/", maxsplit=1)[-1]
    persisted = client.app.state.knowledge_service.get_source(source_id)
    extraction = persisted.character_sheet_extraction
    assert extraction is not None
    assert [weapon.name for weapon in extraction.melee_weapons] == [
        "中型刀具",
        "长鞭",
    ]
    assert extraction.melee_weapons[0].damage_expression == "1d4+2"
    assert extraction.melee_weapons[0].damage_bonus_mode.value == "full"
    assert extraction.melee_weapons[0].impaling is True
    assert extraction.melee_weapons[1].damage_bonus_mode.value == "half"
    assert extraction.source_metadata["melee_weapon_count"] == "2"
    assert extraction.field_provenance["melee_weapons"].source_anchor == (
        "melee_weapons"
    )
    assert "melee_weapons" in persisted.character_sheet_review.reliably_extracted_fields


def test_preview_is_escaped_and_does_not_write_knowledge_source(
    client: TestClient,
) -> None:
    before = len(client.app.state.knowledge_service.list_sources())
    values = _form(
        creation_request_id="d" * 32,
        investigator_name="<script>alert('name')</script>",
    )
    values["personal_description"] = "<img src=x onerror=alert('background')>"

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "preview"},
    )

    assert response.status_code == 200
    assert "人物卡预览" in response.text
    assert "HP" in response.text
    assert "伤害加值" in response.text
    assert "技能点预算审查" in response.text
    assert "预算内" in response.text
    assert "技能基础值审查" in response.text
    assert "基础值已核验" in response.text
    assert "信用评级审查" in response.text
    assert "信用评级已核验" in response.text
    assert "财务与生活水平" in response.text
    assert "当前现金" in response.text
    assert "$40" in response.text
    assert "$1,000" in response.text
    assert "基础 +" in response.text
    assert "<script>alert('name')</script>" not in response.text
    assert "<img src=x onerror=alert('background')>" not in response.text
    assert "&lt;script&gt;" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_save_requires_keeper_confirmation_and_invalid_skills_never_write(
    client: TestClient,
) -> None:
    before = len(client.app.state.knowledge_service.list_sources())
    unconfirmed = _form(creation_request_id="e" * 32)

    response = client.post(
        "/app/investigators/new",
        data={**unconfirmed, "intent": "save"},
    )

    assert response.status_code == 400
    assert "保存前必须由 Keeper 确认" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before

    invalid = _form(creation_request_id="f" * 32, confirmed=True)
    invalid["skills_text"] = "侦查=25+45+0\n心理学=10+40+0"
    response = client.post(
        "/app/investigators/new",
        data={**invalid, "intent": "save"},
    )
    assert response.status_code == 400
    assert "至少填写 3 项" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_web_save_blocks_overspend_and_accepts_explicit_keeper_override(
    client: TestClient,
) -> None:
    values = _form(
        creation_request_id="8" * 32,
        investigator_name="预算边界调查员",
        confirmed=True,
    )
    values["occupation_point_formula"] = "education_x4"
    values["occupation_bonus_attribute"] = ""
    values["skills_text"] = "\n".join(
        [f"测试技能 {index}=0+80+0" for index in range(1, 5)]
        + ["信用评级=0+20+0"]
    )

    blocked = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
    )

    assert blocked.status_code == 400
    assert "技能点超出规则预算" in blocked.text
    assert all(
        "预算边界调查员" not in source.source_title_zh
        for source in client.app.state.knowledge_service.list_sources()
    )

    values["keeper_skill_rule_override_confirmed"] = "confirmed"
    values["keeper_skill_rule_override_reason"] = (
        "本团采用低基础自定义职业，Keeper 已与玩家共同确认。"
    )
    saved = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )

    assert saved.status_code == 303
    detail = client.get(saved.headers["location"])
    assert "技能点审查：keeper_override" in detail.text
    assert "Keeper 技能规则覆盖：已使用" in detail.text
    assert "本团采用低基础" not in detail.text


def test_web_save_blocks_forged_or_unknown_base_values_without_override(
    client: TestClient,
) -> None:
    before = len(client.app.state.knowledge_service.list_sources())
    forged = _form(
        creation_request_id="9" * 32,
        investigator_name="基础值绕过测试",
        confirmed=True,
    )
    forged["skills_text"] = forged["skills_text"].replace(
        "侦查=25+45+0",
        "侦查=70+0+0",
    )

    forged_preview = client.post(
        "/app/investigators/new",
        data={**forged, "intent": "preview"},
    )
    blocked = client.post(
        "/app/investigators/new",
        data={**forged, "intent": "save"},
    )

    assert forged_preview.status_code == 200
    assert "提交基础值 70，空白人物卡规则值为 25" in forged_preview.text
    assert blocked.status_code == 400
    assert "技能基础值与空白人物卡不一致" in blocked.text
    assert len(client.app.state.knowledge_service.list_sources()) == before

    unknown = dict(forged)
    unknown["creation_request_id"] = "0" * 32
    unknown["skills_text"] = unknown["skills_text"].replace(
        "侦查=70+0+0",
        "自定义调查术=1+45+0",
    )
    unknown_preview = client.post(
        "/app/investigators/new",
        data={**unknown, "intent": "preview"},
    )
    blocked_unknown = client.post(
        "/app/investigators/new",
        data={**unknown, "intent": "save"},
    )

    assert unknown_preview.status_code == 200
    assert "非标准或未识别的专业化技能" in unknown_preview.text
    assert blocked_unknown.status_code == 400
    assert "技能基础值与空白人物卡不一致" in blocked_unknown.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_saved_manual_card_has_safe_detail_and_is_preselected_for_setup(
    client: TestClient,
) -> None:
    source_id = _save_manual_card(client, creation_request_id="1" * 32)

    detail = client.get(f"/app/knowledge/{source_id}")
    setup = client.get(
        "/app/setup",
        params={"investigator_1_source_id": source_id},
    )

    assert detail.status_code == 200
    assert "Keeper 已确认" in detail.text
    assert "调查员私有备注：已填写" in detail.text
    assert "Keeper-only 秘密：已填写" in detail.text
    assert "COC7th核心规则书v1.2.1" in detail.text
    assert "COC七版规则空白卡.xlsx" in detail.text
    assert "技能点审查：within_budget" in detail.text
    assert "技能基础值审查：verified" in detail.text
    assert "信用评级审查：verified" in detail.text
    assert "信用评级：20（职业范围 9–30）" in detail.text
    assert "生活水平：标准" in detail.text
    assert "当前现金：$40" in detail.text
    assert "Keeper 技能规则覆盖：未使用" in detail.text
    assert "PLAYER-PRIVATE-WEB-NOTE" not in detail.text
    assert "KEEPER-ONLY-WEB-SECRET" not in detail.text
    assert setup.status_code == 200
    assert f'value="{source_id}" selected' in setup.text
    assert "沈砚" in setup.text
    assert "待人工复核" not in setup.text.split(f'value="{source_id}"', maxsplit=1)[1].split(
        "</option>", maxsplit=1
    )[0]


def test_keeper_can_preview_and_update_saved_manual_card_without_mutating_existing_session(
    client: TestClient,
) -> None:
    creation_request_id = "a1" * 16
    source_id = _save_manual_card(
        client,
        creation_request_id=creation_request_id,
    )
    service = client.app.state.knowledge_service
    original_source = service.get_source(source_id)
    original_fingerprint = manual_investigator_creation_fingerprint(original_source)
    original_session_id = _create_session(
        client,
        {
            "keeper_name": "人物卡编辑测试 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
        },
    )
    original_session_snapshot = client.app.state.session_service.snapshot_session(
        original_session_id
    )

    edit_page = client.get(f"/app/knowledge/{source_id}/edit-investigator")

    assert edit_page.status_code == 200
    assert "编辑原创调查员" in edit_page.text
    assert f'action="/app/knowledge/{source_id}/edit-investigator"' in edit_page.text
    assert f'value="{original_fingerprint}"' in edit_page.text
    assert "PLAYER-PRIVATE-WEB-NOTE" in edit_page.text
    assert "KEEPER-ONLY-WEB-SECRET" in edit_page.text
    assert "选择一个可编辑起点" not in edit_page.text

    changed = _form(
        creation_request_id=creation_request_id,
        investigator_name="沈砚（修订）",
        confirmed=True,
    )
    changed["personal_description"] = "修订后的公开描述 <b>不执行</b>"
    changed["player_private_notes"] = "PLAYER-PRIVATE-EDITED-NOTE"
    changed["keeper_secret"] = "KEEPER-ONLY-EDITED-SECRET"
    preview = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **changed,
            "expected_fingerprint": original_fingerprint,
            "intent": "preview",
        },
    )

    assert preview.status_code == 200
    assert "人物卡预览" in preview.text
    assert "沈砚（修订）" in preview.text
    assert "<b>不执行</b>" not in preview.text
    assert service.get_source(source_id) == original_source
    assert (
        client.app.state.session_service.snapshot_session(original_session_id)
        == original_session_snapshot
    )

    saved = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **changed,
            "expected_fingerprint": original_fingerprint,
            "intent": "save",
        },
        follow_redirects=False,
    )

    assert saved.status_code == 303, saved.text
    assert saved.headers["location"].endswith("?edit_result=updated")
    updated_source = service.get_source(source_id)
    assert updated_source.source_id == source_id
    assert updated_source.registered_at == original_source.registered_at
    assert updated_source.source_title_zh == "沈砚（修订） 人物卡"
    assert updated_source.source_metadata["manual_revision"] == "2"
    assert updated_source.source_metadata["previous_creation_fingerprint"] == (
        original_fingerprint
    )
    assert updated_source.character_sheet_extraction is not None
    assert updated_source.character_sheet_extraction.campaign_notes == (
        "PLAYER-PRIVATE-EDITED-NOTE"
    )
    assert updated_source.character_sheet_extraction.secrets == (
        "KEEPER-ONLY-EDITED-SECRET"
    )
    assert (
        client.app.state.session_service.snapshot_session(original_session_id)
        == original_session_snapshot
    )

    detail = client.get(saved.headers["location"])
    assert "人物卡已更新" in detail.text
    assert "已有 session 的角色快照没有被自动修改" in detail.text
    assert "沈砚（修订）" in detail.text
    assert "编辑这张人物卡" in detail.text
    assert "PLAYER-PRIVATE-EDITED-NOTE" not in detail.text
    assert "KEEPER-ONLY-EDITED-SECRET" not in detail.text

    new_session_id = _create_session(
        client,
        {
            "keeper_name": "新版人物卡测试 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
            "investigator_2_name": "同伴",
            "investigator_2_profile": "field_medic",
        },
    )
    new_snapshot = client.app.state.session_service.snapshot_session(new_session_id)
    assert new_snapshot["participants"][0]["display_name"] == "沈砚（修订）"
    peer_page = client.get(
        f"/app/sessions/{new_session_id}/investigator/investigator-2"
    )
    assert "PLAYER-PRIVATE-EDITED-NOTE" not in peer_page.text
    assert "KEEPER-ONLY-EDITED-SECRET" not in peer_page.text


def test_manual_card_edit_rejects_unconfirmed_mismatched_and_stale_forms(
    client: TestClient,
) -> None:
    creation_request_id = "b1" * 16
    source_id = _save_manual_card(
        client,
        creation_request_id=creation_request_id,
    )
    service = client.app.state.knowledge_service
    original = service.get_source(source_id)
    original_fingerprint = manual_investigator_creation_fingerprint(original)

    unconfirmed = _form(
        creation_request_id=creation_request_id,
        investigator_name="未确认修改",
    )
    blocked = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **unconfirmed,
            "expected_fingerprint": original_fingerprint,
            "intent": "save",
        },
    )
    assert blocked.status_code == 400
    assert "保存前必须由 Keeper 确认" in blocked.text
    assert service.get_source(source_id) == original

    mismatched = _form(
        creation_request_id="c1" * 16,
        investigator_name="错误来源",
        confirmed=True,
    )
    blocked = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **mismatched,
            "expected_fingerprint": original_fingerprint,
            "intent": "save",
        },
    )
    assert blocked.status_code == 400
    assert "人物卡编辑请求与来源 ID 不一致" in blocked.text
    assert service.get_source(source_id) == original

    first_edit = _form(
        creation_request_id=creation_request_id,
        investigator_name="先保存的版本",
        confirmed=True,
    )
    first = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **first_edit,
            "expected_fingerprint": original_fingerprint,
            "intent": "save",
        },
        follow_redirects=False,
    )
    assert first.status_code == 303

    stale_edit = _form(
        creation_request_id=creation_request_id,
        investigator_name="旧标签页覆盖",
        confirmed=True,
    )
    stale_edit["keeper_secret"] = "STALE-KEEPER-SECRET"
    stale = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **stale_edit,
            "expected_fingerprint": original_fingerprint,
            "intent": "save",
        },
    )

    assert stale.status_code == 409
    assert "另一个页面更新" in stale.text
    persisted = service.get_source(source_id)
    assert persisted.character_sheet_extraction is not None
    assert persisted.character_sheet_extraction.investigator_name == "先保存的版本"
    assert "STALE-KEEPER-SECRET" not in persisted.model_dump_json()


def test_manual_card_unchanged_save_is_idempotent_and_imported_cards_are_not_editable(
    client: TestClient,
) -> None:
    creation_request_id = "e1" * 16
    source_id = _save_manual_card(
        client,
        creation_request_id=creation_request_id,
    )
    service = client.app.state.knowledge_service
    original = service.get_source(source_id)
    fingerprint = manual_investigator_creation_fingerprint(original)
    unchanged = _form(
        creation_request_id=creation_request_id,
        confirmed=True,
    )

    response = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **unchanged,
            "expected_fingerprint": fingerprint,
            "intent": "save",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("?edit_result=unchanged")
    assert service.get_source(source_id) == original

    imported_id = "imported-xlsx-character-edit-block"
    service.register_source(
        KnowledgeSourceRegistration(
            source_id=imported_id,
            source_kind=KnowledgeSourceKind.CHARACTER_SHEET,
            source_format=KnowledgeSourceFormat.XLSX,
            document_identity="imported-xlsx-character-edit-block.xlsx",
            source_title_zh="外部导入人物卡",
        )
    )
    imported_detail = client.get(f"/app/knowledge/{imported_id}")
    blocked_edit = client.get(
        f"/app/knowledge/{imported_id}/edit-investigator"
    )

    assert "编辑这张人物卡" not in imported_detail.text
    assert blocked_edit.status_code == 400
    assert "只有由本地人物卡创建器保存的调查员卡可以在这里编辑" in (
        blocked_edit.text
    )


def test_manual_card_service_fails_closed_when_atomic_replace_loses_race(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = client.app.state.knowledge_service
    original = service.create_manual_investigator(
        _draft(creation_request_id="d1" * 16)
    ).source
    expected_fingerprint = manual_investigator_creation_fingerprint(original)
    monkeypatch.setattr(
        service.repository,
        "save_source_if_unchanged",
        lambda *_args, **_kwargs: False,
    )

    with pytest.raises(ConflictError, match="保存时检测到人物卡已发生变化"):
        service.update_manual_investigator(
            original.source_id,
            _draft(
                creation_request_id="d1" * 16,
                investigator_name="竞态候选",
            ),
            expected_fingerprint=expected_fingerprint,
        )

    assert service.get_source(original.source_id) == original


def test_manual_card_initializes_session_and_isolates_private_character_fields(
    client: TestClient,
) -> None:
    source_id = _save_manual_card(client, creation_request_id="2" * 32)
    session_id = _create_session(
        client,
        {
            "keeper_name": "隔离测试 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
            "investigator_2_name": "同行者",
            "investigator_2_profile": "field_medic",
        },
    )

    snapshot = client.app.state.session_service.snapshot_session(session_id)
    participant = snapshot["participants"][0]
    character_state = snapshot["character_states"]["investigator-1"]
    assert participant["display_name"] == "沈砚"
    assert participant["character"]["occupation"] == "现场调查员"
    assert participant["character"]["attributes"]["intelligence"] == 70
    assert participant["character"]["skills"]["侦查"] == 70
    assert character_state["current_hit_points"] == 11
    assert character_state["current_magic_points"] == 12
    assert character_state["current_sanity"] == 60
    assert character_state["current_luck"] == 50
    assert character_state["inventory"] == ["笔记本", "手电筒", "便携相机"]
    assert character_state["import_manual_review_required"] is False
    assert character_state["import_review_pending"] is False

    service = client.app.state.session_service
    owner_view = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    keeper_view = service.get_session_view(
        session_id,
        viewer_id=None,
        viewer_role=ViewerRole.KEEPER,
    )
    owner_summary = next(
        item for item in owner_view.participants if item.actor_id == "investigator-1"
    )
    peer_summary = next(
        item for item in peer_view.participants if item.actor_id == "investigator-1"
    )
    keeper_summary = next(
        item for item in keeper_view.participants if item.actor_id == "investigator-1"
    )
    assert owner_summary.character.notes is not None
    assert "PLAYER-PRIVATE-WEB-NOTE" in owner_summary.character.notes
    assert peer_summary.character.notes is None
    assert keeper_summary.character.notes is not None
    assert owner_view.own_character_state is not None
    assert any(
        "PLAYER-PRIVATE-WEB-NOTE" in note
        for note in owner_view.own_character_state.private_notes
    )
    assert "investigator-1" in keeper_view.visible_character_states_by_actor

    peer_payload = peer_view.model_dump_json()
    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    ).text
    owner_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    assert 'id="investigator-check-reference"' in owner_html
    assert "<strong>侦查</strong> · 普通 70 · 困难 35 · 极难 14" in owner_html
    assert "<strong>敏捷</strong> · 普通 65 · 困难 32 · 极难 13" in owner_html
    assert "当前可用；幕间恢复由 Keeper 开启" in owner_html
    assert "house_rules.md 6.1" in owner_html
    assert "当前 campaign 的人工裁定优先" in owner_html
    for forbidden in (
        "PLAYER-PRIVATE-WEB-NOTE",
        "KEEPER-ONLY-WEB-SECRET",
        "PUBLIC-BACKGROUND-COAT",
    ):
        assert forbidden not in peer_payload
        assert forbidden not in peer_html


def test_investigator_check_reference_uses_current_skill_and_escapes_names() -> None:
    skills = _investigator_skill_options(
        {"character": {"skills": {"侦查": 70}}},
        {
            "skill_baseline": {
                "侦查": 83,
                "克苏鲁神话": 0,
                "<script>alert(1)</script>": 20,
            }
        },
    )

    html = _render_investigator_check_reference(
        attributes=[("dexterity", "敏捷", 65)],
        skills=skills,
    )

    assert "<strong>侦查</strong> · 普通 83 · 困难 41 · 极难 16" in html
    assert "<strong>敏捷</strong> · 普通 65 · 困难 32 · 极难 13" in html
    assert "<strong>克苏鲁神话</strong> · 当前 0，暂无可用检定阈值" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>" not in html


def test_four_distinct_manual_cards_form_a_complementary_party(
    client: TestClient,
) -> None:
    presets = (
        ("field_investigator", "林舟", "3" * 32),
        ("archive_researcher", "周岚", "4" * 32),
        ("field_medic", "顾晴", "5" * 32),
        ("mechanic_driver", "陈默", "6" * 32),
    )
    source_ids = [
        _save_manual_card(
            client,
            preset_id=preset_id,
            investigator_name=name,
            creation_request_id=request_id,
        )
        for preset_id, name, request_id in presets
    ]
    setup_payload = {
        "keeper_name": "四人团 KP",
        "scenario_template": "fog_harbor_bells",
    }
    setup_payload.update(
        {
            f"investigator_{index}_source_id": source_id
            for index, source_id in enumerate(source_ids, start=1)
        }
    )

    session_id = _create_session(client, setup_payload)
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    participants = snapshot["participants"]

    assert len(participants) == 4
    assert {item["character"]["occupation"] for item in participants} == {
        "现场调查员",
        "档案研究员",
        "急救医师",
        "机械技师",
    }
    assert len(
        {
            tuple(sorted(item["character"]["skills"]))
            for item in participants
        }
    ) == 4
    assert all(
        snapshot["character_states"][item["actor_id"]]["import_review_pending"]
        is False
        for item in participants
    )


def test_form_parser_keeps_selected_profile_values_and_private_fields() -> None:
    values = _form(
        preset_id="archive_researcher",
        creation_request_id="7" * 32,
        investigator_name="许闻",
        confirmed=True,
    )

    draft = _build_manual_investigator_draft_from_form(values)

    assert draft.occupation == "档案研究员"
    assert draft.attributes.intelligence == 80
    assert draft.skills["历史"] == 70
    assert draft.skills["信用评级"] == 30
    assert draft.occupation_credit_rating_minimum == 20
    assert draft.occupation_credit_rating_maximum == 70
    assert draft.occupation_point_formula == OccupationPointFormula.EDUCATION_X4
    assert draft.skill_allocations[0].base_value == 20
    assert build_manual_investigator_preview(draft).skill_point_budget.within_budget is True
    assert draft.player_private_notes == "PLAYER-PRIVATE-WEB-NOTE"
    assert draft.keeper_secret == "KEEPER-ONLY-WEB-SECRET"
    assert draft.keeper_review_confirmed is True


def test_manual_builder_previews_and_blocks_template_skill_mismatch(
    client: TestClient,
) -> None:
    values = _form(preset_id="archive_researcher", confirmed=True)
    values["skills_text"] += "\n急救=30+1+0"

    preview = client.post(
        "/app/investigators/new", data={**values, "intent": "preview"}
    )
    assert preview.status_code == 200
    assert "职业技能资格审查" in preview.text
    assert "职业点投向模板外技能：急救" in preview.text
    assert "预设不匹配，不能保存" in preview.text

    save = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )
    assert save.status_code != 303
    assert "职业点与原创职业模板不一致" in save.text


def test_manual_builder_keeps_template_during_saved_card_edit(
    client: TestClient,
) -> None:
    source_id = _save_manual_card(client, preset_id="archive_researcher")
    response = client.get(f"/app/knowledge/{source_id}/edit-investigator")

    assert response.status_code == 200
    assert 'name="occupation_template_id"' in response.text
    assert 'value="archive_researcher" selected' in response.text


def _grid_form(values: dict[str, str]) -> dict[str, str]:
    data = dict(values)
    allocations = parse_manual_skill_allocation_lines(data["skills_text"])
    data["skill_entry_mode"] = "grid"
    data["skill_grid_row_count"] = str(len(allocations) + 3)
    for index, allocation in enumerate(allocations):
        data[f"skill_row_{index}_name"] = allocation.skill_name
        data[f"skill_row_{index}_base"] = str(allocation.base_value)
        data[f"skill_row_{index}_occupation"] = str(allocation.occupation_points)
        data[f"skill_row_{index}_interest"] = str(allocation.personal_interest_points)
    for index in range(len(allocations), len(allocations) + 3):
        for field in ("name", "base", "occupation", "interest"):
            data[f"skill_row_{index}_{field}"] = ""
    return data


def test_manual_builder_grid_saves_without_formula_editing(client: TestClient) -> None:
    values = _grid_form(_form(creation_request_id="c" * 32, confirmed=True))
    values["skill_row_1_occupation"] = "44"
    values["skill_row_1_interest"] = "1"
    values["skills_text"] = "克苏鲁神话=0+100+0"

    preview = client.post(
        "/app/investigators/new", data={**values, "intent": "preview"}
    )
    assert preview.status_code == 200
    assert "侦查：25 基础 + 44 职业 + 1 兴趣" in preview.text
    assert "克苏鲁神话=0+100+0" not in preview.text

    saved = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    source = client.app.state.knowledge_service.get_source(
        saved.headers["location"].rsplit("/", 1)[-1]
    )
    assert source.character_sheet_extraction is not None
    allocations = json.loads(
        source.character_sheet_extraction.source_metadata["skill_allocations_json"]
    )
    assert allocations[1]["occupation_points"] == 44
    assert allocations[1]["personal_interest_points"] == 1


def test_manual_builder_adds_grid_rows_without_saving(client: TestClient) -> None:
    values = _grid_form(_form())
    initial_count = int(values["skill_grid_row_count"])
    values[f"skill_row_{initial_count - 3}_name"] = "历史"
    values[f"skill_row_{initial_count - 3}_base"] = "5"
    values[f"skill_row_{initial_count - 3}_occupation"] = "0"
    values[f"skill_row_{initial_count - 3}_interest"] = "1"
    before = len(client.app.state.knowledge_service.list_sources())

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "add_skill_rows"}
    )

    assert response.status_code == 200
    assert f'name="skill_grid_row_count" value="{initial_count + 3}"' in response.text
    assert 'value="历史"' in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_manual_builder_grid_rejects_incomplete_row_without_write(
    client: TestClient,
) -> None:
    values = _grid_form(_form(confirmed=True))
    index = int(values["skill_grid_row_count"]) - 1
    values[f"skill_row_{index}_occupation"] = "3"
    before = len(client.app.state.knowledge_service.list_sources())

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "save"}
    )

    assert response.status_code == 400
    assert "技能第" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_manual_builder_advanced_text_mode_keeps_legacy_input(
    client: TestClient,
) -> None:
    values = _grid_form(_form())
    values["skill_entry_mode"] = "text"
    values["skill_row_0_name"] = "错误的表格值"

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "preview"}
    )

    assert response.status_code == 200
    assert "图书馆使用：20 基础" in response.text
    assert "错误的表格值：" not in response.text


def test_manual_builder_grid_rejects_duplicate_and_excess_rows(
    client: TestClient,
) -> None:
    values = _grid_form(_form(confirmed=True))
    values["skill_row_1_name"] = values["skill_row_0_name"]
    before = len(client.app.state.knowledge_service.list_sources())

    duplicate = client.post(
        "/app/investigators/new", data={**values, "intent": "save"}
    )
    assert duplicate.status_code == 400
    assert "填写了多次" in duplicate.text

    values["skill_row_1_name"] = "侦查"
    values["skill_row_60_name"] = "额外技能"
    excess = client.post(
        "/app/investigators/new", data={**values, "intent": "save"}
    )
    assert excess.status_code == 400
    assert "技能填写超过 60 行" in excess.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_manual_builder_grid_escapes_untrusted_skill_name(
    client: TestClient,
) -> None:
    values = _grid_form(_form())
    values["skill_row_0_name"] = "<script>alert(1)</script>"

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "preview"}
    )

    assert response.status_code == 200
    assert "<script>alert(1)</script>" not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text


def test_manual_builder_fills_known_skill_base_and_saves_interest_skill(
    client: TestClient,
) -> None:
    values = _grid_form(_form(preset_id="archive_researcher", confirmed=True))
    index = int(values["skill_grid_row_count"]) - 3
    values[f"skill_row_{index}_name"] = "潜行"
    values[f"skill_row_{index}_interest"] = "10"

    filled = client.post(
        "/app/investigators/new", data={**values, "intent": "fill_skill_bases"}
    )
    assert filled.status_code == 200
    assert "已补齐可识别技能" in filled.text
    assert re.search(
        rf'name="skill_row_{index}_base"[^>]*value="20"', filled.text
    )

    saved = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    source = client.app.state.knowledge_service.get_source(
        saved.headers["location"].rsplit("/", 1)[-1]
    )
    assert source.character_sheet_extraction is not None
    assert source.character_sheet_extraction.skills["潜行"] == 30


def test_manual_builder_fills_attribute_derived_skill_base(client: TestClient) -> None:
    values = _grid_form(_form(preset_id="archive_researcher"))
    index = int(values["skill_grid_row_count"]) - 3
    values[f"skill_row_{index}_name"] = "闪避"
    values[f"skill_row_{index}_interest"] = "1"

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "preview"}
    )

    assert response.status_code == 200
    assert "闪避：25 基础 + 0 职业 + 1 兴趣" in response.text


def test_manual_builder_unknown_skill_base_fails_closed(client: TestClient) -> None:
    values = _grid_form(_form(confirmed=True))
    index = int(values["skill_grid_row_count"]) - 3
    values[f"skill_row_{index}_name"] = "自制未审技能"
    values[f"skill_row_{index}_interest"] = "1"
    before = len(client.app.state.knowledge_service.list_sources())

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "save"}
    )

    assert response.status_code == 400
    assert "无法自动识别以下技能的初始值" in response.text
    assert "自制未审技能" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_manual_builder_does_not_silently_correct_explicit_base(
    client: TestClient,
) -> None:
    values = _grid_form(_form(confirmed=True))
    values["skill_row_1_base"] = "26"

    response = client.post(
        "/app/investigators/new", data={**values, "intent": "save"}
    )

    assert response.status_code == 400
    assert "技能基础值与空白人物卡不一致" in response.text


def test_manual_builder_shows_skill_budget_before_full_preview(
    client: TestClient,
) -> None:
    response = client.get("/app/investigators/new?preset=archive_researcher")

    assert response.status_code == 200
    assert "技能点分配速览" in response.text
    assert "职业点：已分配 295 / 320，剩余 25" in response.text
    assert "兴趣点（INT × 2）：已分配 0 / 160，剩余 160" in response.text
    assert 'value="check_skill_allocation" formnovalidate' in response.text
    assert "查看可投职业点技能" in response.text


def test_manual_builder_skill_suggestions_follow_selected_era(
    client: TestClient,
) -> None:
    historical = client.get("/app/investigators/new?preset=archive_researcher")
    modern_values = _grid_form(_form(preset_id="archive_researcher"))
    modern_values["era"] = "modern"
    modern = client.post(
        "/app/investigators/new",
        data={**modern_values, "intent": "check_skill_allocation"},
    )

    assert historical.status_code == modern.status_code == 200
    historical_options = re.search(
        r'<datalist id="manual-skill-suggestions">(.*?)</datalist>',
        historical.text,
        flags=re.DOTALL,
    )
    modern_options = re.search(
        r'<datalist id="manual-skill-suggestions">(.*?)</datalist>',
        modern.text,
        flags=re.DOTALL,
    )
    assert historical_options is not None and modern_options is not None
    for expected in ("会计", "聆听", "法律", "科学（生物学）"):
        assert f'value="{expected}"' in historical_options.group(1)
    assert "克苏鲁神话" not in historical_options.group(1)
    assert "计算机使用 Ω" not in historical_options.group(1)
    assert 'value="计算机使用 Ω"' in modern_options.group(1)


def test_manual_builder_checks_changed_skill_points_without_saving(
    client: TestClient,
) -> None:
    values = _grid_form(_form(preset_id="archive_researcher"))
    values["skill_row_0_occupation"] = "45"
    values["skill_row_0_interest"] = "20"
    before = len(client.app.state.knowledge_service.list_sources())

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "check_skill_allocation"},
    )

    assert response.status_code == 200
    assert "职业点：已分配 290 / 320，剩余 30" in response.text
    assert "兴趣点（INT × 2）：已分配 20 / 160，剩余 140" in response.text
    assert "点数预算内" in response.text
    assert len(client.app.state.knowledge_service.list_sources()) == before


def test_manual_builder_budget_guidance_warns_on_overspend_and_template_skill(
    client: TestClient,
) -> None:
    values = _grid_form(_form(preset_id="archive_researcher"))
    index = int(values["skill_grid_row_count"]) - 3
    values["skill_row_0_occupation"] = "70"
    values["skill_row_1_occupation"] = "75"
    values[f"skill_row_{index}_name"] = "潜行"
    values[f"skill_row_{index}_occupation"] = "10"
    values[f"skill_row_{index}_interest"] = "0"

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "check_skill_allocation"},
    )

    assert response.status_code == 200
    assert "职业点：已分配 335 / 320，剩余 -15" in response.text
    assert "超额或待修正" in response.text
    assert "职业点投向模板外技能：潜行" in response.text


def test_manual_builder_budget_guidance_fails_closed_on_incomplete_row(
    client: TestClient,
) -> None:
    values = _grid_form(_form(preset_id="archive_researcher"))
    values["skill_row_0_occupation"] = "not-a-number"

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "check_skill_allocation"},
    )

    assert response.status_code == 200
    assert "技能点尚无法核对" in response.text
    assert "点数预算内" not in response.text


def test_manual_builder_edit_budget_check_preserves_saved_source(
    client: TestClient,
) -> None:
    source_id = _save_manual_card(client, preset_id="archive_researcher")
    before = client.app.state.knowledge_service.get_source(source_id)
    values = _grid_form(_form(preset_id="archive_researcher", confirmed=True))

    response = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **values,
            "expected_fingerprint": manual_investigator_creation_fingerprint(before),
            "intent": "check_skill_allocation",
        },
    )

    assert response.status_code == 200
    assert "职业点：已分配 295 / 320，剩余 25" in response.text
    assert client.app.state.knowledge_service.get_source(source_id) == before


def test_manual_builder_budget_guidance_escapes_untrusted_skill_name(
    client: TestClient,
) -> None:
    values = _grid_form(_form(preset_id="archive_researcher"))
    index = int(values["skill_grid_row_count"]) - 3
    values[f"skill_row_{index}_name"] = "<img src=x onerror=alert(1)>"
    values[f"skill_row_{index}_base"] = "20"
    values[f"skill_row_{index}_occupation"] = "1"
    values[f"skill_row_{index}_interest"] = "0"

    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "check_skill_allocation"},
    )

    assert response.status_code == 200
    assert "<img src=x onerror=alert(1)>" not in response.text
    assert "&lt;img src=x onerror=alert(1)&gt;" in response.text


def test_manual_builder_edit_budget_check_rejects_stale_fingerprint(
    client: TestClient,
) -> None:
    source_id = _save_manual_card(client, preset_id="archive_researcher")
    before = client.app.state.knowledge_service.get_source(source_id)
    values = _grid_form(_form(preset_id="archive_researcher", confirmed=True))

    response = client.post(
        f"/app/knowledge/{source_id}/edit-investigator",
        data={
            **values,
            "expected_fingerprint": "stale-fingerprint",
            "intent": "check_skill_allocation",
        },
    )

    assert response.status_code == 409
    assert "当前表单没有覆盖较新的内容" in response.text
    assert client.app.state.knowledge_service.get_source(source_id) == before
