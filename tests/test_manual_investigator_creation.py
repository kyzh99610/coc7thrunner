from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _build_manual_investigator_draft_from_form,
    _default_manual_investigator_form_values,
)
from coc_runner.application.investigator_creation import (
    MANUAL_INVESTIGATOR_PROFILE,
    MANUAL_INVESTIGATOR_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
    ManualInvestigatorDraft,
    build_manual_investigator_preview,
    build_manual_investigator_source,
    parse_manual_inventory_lines,
    parse_manual_skill_lines,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    CharacterAttributes,
    ViewerRole,
    VisibilityScope,
)
from knowledge.schemas import KnowledgeSourceFormat, KnowledgeSourceKind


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
        skills={
            "侦查": 70,
            "图书馆使用": 65,
            "心理学": 55,
            "话术": 50,
        },
        starting_inventory=["笔记本", "手电筒", "便携相机"],
        personal_description="总穿一件旧风衣。",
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
    assert extraction.campaign_notes == "PLAYER-PRIVATE-INK-MARK"
    assert extraction.secrets == "KEEPER-ONLY-EDITOR-TRUTH"
    assert extraction.field_provenance["core_stats.strength"].source_anchor == (
        "attributes.strength"
    )
    assert source.source_metadata["player_private_notes_present"] == "true"
    assert source.source_metadata["keeper_secret_present"] == "true"
    assert "PLAYER-PRIVATE-INK-MARK" not in str(source.source_metadata)
    assert "KEEPER-ONLY-EDITOR-TRUTH" not in str(source.source_metadata)


def test_manual_builder_requires_keeper_confirmation_before_source_creation() -> None:
    with pytest.raises(ValueError, match="Keeper"):
        build_manual_investigator_source(
            _draft(keeper_review_confirmed=False)
        )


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
    ):
        assert label in html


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
    invalid["skills_text"] = "侦查=70\n心理学=50"
    response = client.post(
        "/app/investigators/new",
        data={**invalid, "intent": "save"},
    )
    assert response.status_code == 400
    assert "至少填写 3 项" in response.text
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
    assert "PLAYER-PRIVATE-WEB-NOTE" not in detail.text
    assert "KEEPER-ONLY-WEB-SECRET" not in detail.text
    assert setup.status_code == 200
    assert f'value="{source_id}" selected' in setup.text
    assert "沈砚" in setup.text
    assert "待人工复核" not in setup.text.split(f'value="{source_id}"', maxsplit=1)[1].split(
        "</option>", maxsplit=1
    )[0]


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
    for forbidden in (
        "PLAYER-PRIVATE-WEB-NOTE",
        "KEEPER-ONLY-WEB-SECRET",
        "PUBLIC-BACKGROUND-COAT",
    ):
        assert forbidden not in peer_payload
        assert forbidden not in peer_html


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
    assert draft.player_private_notes == "PLAYER-PRIVATE-WEB-NOTE"
    assert draft.keeper_secret == "KEEPER-ONLY-WEB-SECRET"
    assert draft.keeper_review_confirmed is True
