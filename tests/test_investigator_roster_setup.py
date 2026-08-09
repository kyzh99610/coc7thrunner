from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from coc_runner.api.routes.playtest_setup import (
    PLAYTEST_CHARACTER_RULE_REFERENCE,
    PLAYTEST_CHARACTER_TEMPLATE_REFERENCE,
    _build_playtest_setup_character,
    _playtest_investigator_profiles,
)
from coc_runner.application.demo_play_loop import (
    RULE_CHECK_RECEIPT_ACTION_TYPE,
    build_fog_harbor_demo_round_token,
)
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll


TEMPLATE_ROOT = Path(__file__).resolve().parents[1] / "coc7th rules and templates"
SAMPLE_CARD_PATH = TEMPLATE_ROOT / "sample templates" / "Bruce vain.xlsx"


def _session_count(client: TestClient) -> int:
    return len(client.app.state.session_service.list_sessions())


def _register_character_card(
    client: TestClient,
    *,
    source_id: str,
    source_path: Path = SAMPLE_CARD_PATH,
    source_metadata: dict[str, str] | None = None,
) -> None:
    response = client.post(
        "/knowledge/register-source",
        json={
            "source_id": source_id,
            "source_kind": "character_sheet",
            "source_format": "xlsx",
            "source_title_zh": "本地调查员人物卡",
            "document_identity": source_id,
            "source_path": str(source_path),
            "source_metadata": source_metadata or {},
            "default_priority": 0,
            "is_authoritative": False,
        },
    )
    assert response.status_code == 201


def _import_character_card(client: TestClient, *, source_id: str) -> None:
    response = client.post(
        "/knowledge/import-character-sheet",
        json={"source_id": source_id},
    )
    assert response.status_code == 200


def _create_session_id(client: TestClient, data: dict[str, str]) -> str:
    response = client.post("/app/setup", data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    return response.headers["location"].split("/")[-1]


def _use_fixed_rolls(client: TestClient, *totals: int) -> None:
    remaining = iter(totals)

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(remaining)
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=roller
    )


def test_quick_investigator_profiles_are_distinct_rules_anchored_characters() -> None:
    profiles = _playtest_investigator_profiles()

    assert [profile["profile_id"] for profile in profiles] == [
        "field_investigator",
        "archive_researcher",
        "field_medic",
        "mechanic_driver",
    ]
    assert len({profile["occupation"] for profile in profiles}) == 4
    assert len({tuple(sorted(profile["skills"])) for profile in profiles}) == 4
    assert all("信用评级" in profile["skills"] for profile in profiles)
    assert all(
        profile["credit_rating_range"]["minimum"]
        <= profile["skills"]["信用评级"]
        <= profile["credit_rating_range"]["maximum"]
        for profile in profiles
    )
    assert "第三章" in PLAYTEST_CHARACTER_RULE_REFERENCE
    assert PLAYTEST_CHARACTER_TEMPLATE_REFERENCE == "COC七版规则空白卡.xlsx"

    cards = [
        _build_playtest_setup_character(
            f"调查员 {index}",
            profile_id=profile["profile_id"],
        )
        for index, profile in enumerate(profiles, start=1)
    ]
    assert [card["occupation"] for card in cards] == [
        "现场调查员",
        "档案研究员",
        "急救医师",
        "机械技师",
    ]
    assert all("核心规则书" in str(card["notes"]) for card in cards)
    assert all("COC七版规则空白卡.xlsx" in str(card["notes"]) for card in cards)
    assert all("信用评级" in str(card["notes"]) for card in cards)


def test_app_setup_exposes_four_profile_and_import_slots(client: TestClient) -> None:
    response = client.get("/app/setup")

    assert response.status_code == 200
    html = response.text
    assert "调查员编成（1-4 人）" in html
    assert "现场调查员" in html
    assert "档案研究员" in html
    assert "急救医师" in html
    assert "机械技师" in html
    assert "原创开局预设，不是完整点数计算器" in html
    assert "COC7th核心规则书v1.2.1" in html
    assert "COC七版规则空白卡.xlsx" in html
    for index in range(1, 5):
        assert f'name="investigator_{index}_profile"' in html
        assert f'name="investigator_{index}_source_id"' in html


def test_default_four_person_setup_builds_complementary_investigators(
    client: TestClient,
) -> None:
    session_id = _create_session_id(
        client,
        {
            "keeper_name": "编成测试 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
            "investigator_3_name": "顾晴",
            "investigator_4_name": "陈默",
            "investigator_1_luck": "11",
            "investigator_2_luck": "22",
            "investigator_3_luck": "33",
            "investigator_4_luck": "44",
        },
    )

    snapshot = client.app.state.session_service.snapshot_session(session_id)
    participants = snapshot["participants"]
    assert [item["character"]["occupation"] for item in participants] == [
        "现场调查员",
        "档案研究员",
        "急救医师",
        "机械技师",
    ]
    assert [item["character"]["starting_luck"] for item in participants] == [
        11,
        22,
        33,
        44,
    ]
    assert len(
        {
            tuple(sorted(item["character"]["skills"]))
            for item in participants
        }
    ) == 4
    assert "医学" in participants[2]["character"]["skills"]
    assert "机械维修" in participants[3]["character"]["skills"]


def test_four_profiles_complete_one_supervised_round_with_distinct_skills(
    client: TestClient,
) -> None:
    session_id = _create_session_id(
        client,
        {
            "keeper_name": "编成实跑 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
            "investigator_3_name": "顾晴",
            "investigator_4_name": "陈默",
        },
    )
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    keeper_id = snapshot["keeper_id"]
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": keeper_id,
            "target_status": "active",
            "expected_state_version": snapshot["state_version"],
        },
        follow_redirects=False,
    )
    assert started.status_code == 303
    _use_fixed_rolls(client, 20, 20, 20, 20)

    skill_by_actor = {
        "investigator-1": "侦查",
        "investigator-2": "历史",
        "investigator-3": "医学",
        "investigator-4": "机械维修",
    }
    for actor_id, skill_name in skill_by_actor.items():
        before_action = service.snapshot_session(session_id)
        declared = client.post(
            f"/app/sessions/{session_id}/investigator/{actor_id}/action",
            data={
                "action_text": f"我使用{skill_name}推进当前调查。",
                "expected_state_version": before_action["state_version"],
            },
            follow_redirects=False,
        )
        assert declared.status_code == 303
        session, _, _, _ = service.get_keeper_workspace(session_id)
        checked = client.post(
            f"/app/sessions/{session_id}/investigator/{actor_id}/skill-check",
            data={
                "skill_name": skill_name,
                "dice_modifier": "normal",
                "expected_state_version": session.state_version,
                "expected_demo_round_token": build_fog_harbor_demo_round_token(
                    session
                ),
            },
            follow_redirects=False,
        )
        assert checked.status_code == 303
        assert "demo_result=rule-check-recorded" in checked.headers["location"]

    after = service.snapshot_session(session_id)
    receipts = [
        action["structured_action"]
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == RULE_CHECK_RECEIPT_ACTION_TYPE
    ]
    assert [receipt["check_label"] for receipt in receipts] == list(
        skill_by_actor.values()
    )
    assert all(receipt["success"] is True for receipt in receipts)
    for actor_id, skill_name in skill_by_actor.items():
        marks = after["character_states"][actor_id]["skill_development_marks"]
        assert [mark["skill_name"] for mark in marks] == [skill_name]


def test_setup_rejects_unknown_profile_without_creating_session(
    client: TestClient,
) -> None:
    before = _session_count(client)

    response = client.post(
        "/app/setup",
        data={
            "keeper_name": "KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_1_profile": "unknown-profile",
        },
    )

    assert response.status_code == 400
    assert "未知的快速人物卡预设 unknown-profile" in response.text
    assert _session_count(client) == before


def test_app_knowledge_import_makes_safe_character_card_available_to_setup(
    client: TestClient,
) -> None:
    source_id = "app-setup-imported-investigator"
    _register_character_card(client, source_id=source_id)

    before_import = client.get(f"/app/knowledge/{source_id}")
    assert before_import.status_code == 200
    assert "knowledge detail 已支持人物卡提取与建局衔接" in before_import.text
    assert "提取并复核人物卡" in before_import.text
    assert "private_notes" not in before_import.text
    assert "secret_state_refs" not in before_import.text

    imported = client.post(
        f"/app/knowledge/{source_id}/import-character-sheet",
        data={},
    )

    assert imported.status_code == 200
    assert "人物卡已就绪" in imported.text
    assert "待 Keeper 人工复核" in imported.text
    assert "用这张人物卡创建新局" in imported.text
    assert "private_notes" not in imported.text
    assert "secret_state_refs" not in imported.text

    setup = client.get(
        "/app/setup",
        params={"investigator_1_source_id": source_id},
    )
    assert setup.status_code == 200
    assert f'value="{source_id}" selected' in setup.text
    assert "布鲁斯·维恩" in setup.text
    assert "待人工复核" in setup.text
    assert str(SAMPLE_CARD_PATH) not in setup.text
    assert "private_notes" not in setup.text
    assert "secret_state_refs" not in setup.text


def test_imported_card_can_create_session_without_placeholder_name_and_keeps_review_gate(
    client: TestClient,
) -> None:
    source_id = "app-setup-imported-session"
    _register_character_card(client, source_id=source_id)
    _import_character_card(client, source_id=source_id)
    source = client.app.state.knowledge_service.get_source(source_id)
    extraction = source.character_sheet_extraction
    assert extraction is not None

    session_id = _create_session_id(
        client,
        {
            "keeper_name": "人物卡 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "",
            "investigator_1_source_id": source_id,
            "investigator_2_name": "搭档",
            "investigator_2_profile": "field_medic",
        },
    )

    snapshot = client.app.state.session_service.snapshot_session(session_id)
    imported_participant = snapshot["participants"][0]
    imported_state = snapshot["character_states"]["investigator-1"]
    assert imported_participant["display_name"] == extraction.investigator_name
    assert imported_participant["character"]["occupation"] == extraction.occupation
    assert imported_participant["character"]["skills"] == extraction.skills
    assert imported_state["import_source_id"] == source_id
    assert imported_state["import_manual_review_required"] is True
    assert imported_state["import_review_pending"] is True
    assert snapshot["participants"][1]["character"]["occupation"] == "急救医师"

    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    ).text
    for private_text in (
        extraction.secrets,
        extraction.campaign_notes,
    ):
        if private_text:
            assert private_text not in peer_html


def test_setup_rejects_duplicate_imported_card_assignment(client: TestClient) -> None:
    source_id = "app-setup-duplicate-card"
    _register_character_card(client, source_id=source_id)
    _import_character_card(client, source_id=source_id)
    before = _session_count(client)

    response = client.post(
        "/app/setup",
        data={
            "keeper_name": "KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
            "investigator_2_source_id": source_id,
        },
    )

    assert response.status_code == 400
    assert f"人物卡来源 {source_id} 不能分配给多名调查员" in response.text
    assert _session_count(client) == before


def test_setup_rejects_registered_but_unextracted_card_without_creating_session(
    client: TestClient,
) -> None:
    source_id = "app-setup-unextracted-card"
    _register_character_card(client, source_id=source_id)
    before = _session_count(client)

    response = client.post(
        "/app/setup",
        data={
            "keeper_name": "KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
        },
    )

    assert response.status_code == 400
    assert "尚未生成人物卡提取结果" in response.text
    assert _session_count(client) == before


def test_setup_selector_excludes_owned_npc_character_cards(client: TestClient) -> None:
    source_id = "owned-npc-card-not-for-party"
    _register_character_card(
        client,
        source_id=source_id,
        source_metadata={"card_category": "owned_npc"},
    )
    _import_character_card(client, source_id=source_id)

    setup = client.get("/app/setup")

    assert setup.status_code == 200
    assert source_id not in setup.text
