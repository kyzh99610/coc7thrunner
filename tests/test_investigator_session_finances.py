from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.session_service import SessionService
from coc_runner.api.routes.web_app import _parse_usd_to_cents
from coc_runner.domain.investigator_finances import (
    COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
    InvestigatorFinancialEra,
    InvestigatorPurchaseResolutionKind,
    resolve_keeper_supervised_purchase,
)
from coc_runner.domain.models import ActionEffects, SessionCharacterState
from knowledge.schemas import CharacterSheetExtraction
from tests.helpers import make_participant, make_scenario


def _participant(actor_id: str, name: str, *, credit_rating: int = 20) -> dict:
    participant = make_participant(actor_id, name)
    participant["character"]["skills"]["信用评级"] = credit_rating
    return participant


def _start_financial_session(client: TestClient, *, two_players: bool = False) -> str:
    participants = [_participant("investigator-1", "林舟")]
    if two_players:
        participants.append(_participant("investigator-2", "顾言", credit_rating=30))
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(),
            "participants": participants,
        },
    )
    assert response.status_code == 201
    return response.json()["session_id"]


def _purchase(
    client: TestClient,
    session_id: str,
    *,
    item_name: str,
    price_cents: int,
    standard_living: bool = False,
    expected_state_version: int | None = None,
    operator_id: str = "keeper-1",
    add_to_inventory: bool = True,
):
    return client.post(
        f"/sessions/{session_id}/keeper/purchases",
        json={
            "operator_id": operator_id,
            "actor_id": "investigator-1",
            "item_name": item_name,
            "price_cents": price_cents,
            "consistent_with_living_standard": standard_living,
            "add_to_inventory": add_to_inventory,
            "expected_state_version": expected_state_version,
        },
    )


def test_purchase_resolver_requires_explicit_living_standard_adjudication() -> None:
    exempt = resolve_keeper_supervised_purchase(
        item_name="晚餐",
        price_cents=500,
        current_cash_cents=4_000,
        spending_level_cents=1_000,
        consistent_with_living_standard=True,
    )
    charged = resolve_keeper_supervised_purchase(
        item_name="晚餐",
        price_cents=500,
        current_cash_cents=4_000,
        spending_level_cents=1_000,
        consistent_with_living_standard=False,
    )

    assert exempt.resolution == InvestigatorPurchaseResolutionKind.WITHIN_LIVING_STANDARD
    assert exempt.cash_after_cents == 4_000
    assert charged.resolution == InvestigatorPurchaseResolutionKind.CASH_DEDUCTED
    assert charged.cash_after_cents == 3_500


def test_purchase_resolver_never_auto_converts_other_assets() -> None:
    decision = resolve_keeper_supervised_purchase(
        item_name="昂贵设备",
        price_cents=5_000,
        current_cash_cents=4_000,
        spending_level_cents=1_000,
        consistent_with_living_standard=False,
    )

    assert decision.purchase_completed is False
    assert decision.resolution == InvestigatorPurchaseResolutionKind.ASSET_CONVERSION_REQUIRED
    assert decision.cash_after_cents == 4_000
    assert "不自动购买" in decision.message_zh


def test_session_initializes_exact_1920s_finances_from_credit_rating(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client)
    state = client.get(f"/sessions/{session_id}/snapshot").json()["character_states"][
        "investigator-1"
    ]["financial_state"]

    assert state == {
        **state,
        "era": "1920s",
        "credit_rating": 20,
        "living_standard": "average",
        "living_standard_label": "标准",
        "current_cash_cents": 4_000,
        "other_assets_cents": 100_000,
        "other_assets_open_ended": False,
        "spending_level_cents": 1_000,
        "purchase_history": [],
    }


def test_old_character_state_without_credit_rating_omits_financial_state(
    client: TestClient,
) -> None:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    session_id = response.json()["session_id"]
    character_state = client.get(f"/sessions/{session_id}/snapshot").json()[
        "character_states"
    ]["investigator-1"]

    assert "financial_state" not in character_state
    legacy_state = SessionCharacterState(
        actor_id="investigator-legacy",
        current_hit_points=10,
        current_magic_points=10,
        current_sanity=50,
    )
    assert "financial_state" not in legacy_state.model_dump(mode="json")
    assert "financial_effects" not in ActionEffects().model_dump(mode="json")


def test_keeper_purchase_can_use_living_standard_without_cash_deduction(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client)
    response = _purchase(
        client,
        session_id,
        item_name="热餐与干净床铺",
        price_cents=800,
        standard_living=True,
        expected_state_version=1,
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["purchase"]["resolution"] == "within_living_standard"
    assert payload["purchase"]["cash_deducted_cents"] == 0
    assert payload["financial_state"]["current_cash_cents"] == 4_000
    owner = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    assert "热餐与干净床铺" in owner["own_character_state"]["inventory"]


def test_keeper_purchase_deducts_full_cash_and_is_private_to_owner(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client, two_players=True)
    response = _purchase(
        client,
        session_id,
        item_name="私人物品 <折叠刀>",
        price_cents=1_500,
        expected_state_version=1,
    )

    assert response.status_code == 201
    assert response.json()["financial_state"]["current_cash_cents"] == 2_500
    owner = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    peer = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    keeper = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert owner["own_character_state"]["financial_state"]["purchase_history"][0][
        "item_name"
    ] == "私人物品 <折叠刀>"
    assert "私人物品 <折叠刀>" not in json.dumps(peer, ensure_ascii=False)
    assert peer["own_character_state"]["financial_state"]["credit_rating"] == 30
    assert keeper["visible_character_states_by_actor"]["investigator-1"][
        "financial_state"
    ]["current_cash_cents"] == 2_500


def test_insufficient_cash_is_atomic_and_requires_separate_asset_conversion(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client)
    before = client.get(f"/sessions/{session_id}/snapshot").json()
    response = _purchase(
        client,
        session_id,
        item_name="昂贵相机",
        price_cents=5_000,
        expected_state_version=1,
    )
    after = client.get(f"/sessions/{session_id}/snapshot").json()

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == (
        "investigator_purchase_asset_conversion_required"
    )
    assert after["state_version"] == before["state_version"]
    assert after["timeline"] == before["timeline"]
    assert after["authoritative_actions"] == before["authoritative_actions"]
    assert after["character_states"] == before["character_states"]


def test_keeper_purchase_rejects_unauthorized_operator_and_stale_version(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client)
    unauthorized = _purchase(
        client,
        session_id,
        item_name="手套",
        price_cents=100,
        operator_id="not-the-keeper",
    )
    first = _purchase(
        client,
        session_id,
        item_name="手套",
        price_cents=100,
        expected_state_version=1,
    )
    stale = _purchase(
        client,
        session_id,
        item_name="围巾",
        price_cents=100,
        expected_state_version=1,
    )

    assert unauthorized.status_code == 403
    assert first.status_code == 201
    assert stale.status_code == 409


def test_player_cannot_submit_financial_effect_even_as_authoritative_action(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client)
    response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我自行从现金中扣款。",
            "structured_action": {"type": "purchase"},
            "effects": {
                "financial_effects": [
                    {
                        "actor_id": "investigator-1",
                        "cash_delta_cents": -100,
                        "purchase_record": {
                            "item_name": "未授权物品",
                            "price_cents": 100,
                            "resolution": "cash_deducted",
                            "cash_before_cents": 4_000,
                            "cash_after_cents": 3_900,
                            "cash_deducted_cents": 100,
                            "added_to_inventory": True,
                            "adjudicated_by_operator_id": "investigator-1",
                            "rules_reference": COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE,
                        },
                    }
                ]
            },
        },
    )

    assert response.status_code == 400
    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()
    assert snapshot["state_version"] == 1
    assert snapshot["character_states"]["investigator-1"]["financial_state"][
        "current_cash_cents"
    ] == 4_000


def test_purchase_rolls_back_cash_inventory_and_history(client: TestClient) -> None:
    session_id = _start_financial_session(client)
    purchase = _purchase(
        client,
        session_id,
        item_name="便携相机",
        price_cents=1_500,
        expected_state_version=1,
    )
    assert purchase.status_code == 201

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback.status_code == 200
    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()
    state = snapshot["character_states"]["investigator-1"]
    assert state["financial_state"]["current_cash_cents"] == 4_000
    assert state["financial_state"]["purchase_history"] == []
    assert "便携相机" not in state["inventory"]


def test_manual_import_financial_metadata_recalculates_modern_profile() -> None:
    extraction = CharacterSheetExtraction(
        character_id="character-modern",
        investigator_name="现代调查员",
        core_stats={
            "strength": 50,
            "constitution": 50,
            "size": 50,
            "dexterity": 50,
            "appearance": 50,
            "intelligence": 50,
            "power": 50,
            "education": 50,
        },
        skills={"信用评级": 20},
        source_metadata={
            "creation_status": "keeper_confirmed",
            "credit_rating_review_status": "verified",
            "financial_era": "modern",
            "credit_rating": "20",
            "living_standard": "average",
            "cash_cents": "80000",
            "other_assets_cents": "2000000",
            "other_assets_open_ended": "false",
            "spending_level_cents": "20000",
        },
        extraction_confidence=1.0,
    )

    profile = SessionService._financial_profile_from_import_metadata(extraction)
    assert profile is not None
    assert profile.era == InvestigatorFinancialEra.MODERN
    assert profile.cash_cents == 80_000
    assert profile.other_assets_cents == 2_000_000

    extraction.source_metadata["cash_cents"] = "79999"
    with pytest.raises(ValueError, match="invalid_imported_investigator_financial_metadata"):
        SessionService._financial_profile_from_import_metadata(extraction)


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("12", 1_200),
        ("12.5", 1_250),
        ("$12.50", 1_250),
        ("1,234.56", 123_456),
        ("0.00", 0),
    ],
)
def test_keeper_purchase_form_parses_usd_without_float_rounding(
    raw_value: str,
    expected: int,
) -> None:
    assert _parse_usd_to_cents(raw_value) == expected


@pytest.mark.parametrize("raw_value", ["", "-1", "12.345", "1e3", "nan"])
def test_keeper_purchase_form_rejects_unsafe_usd_values(raw_value: str) -> None:
    with pytest.raises(ValueError):
        _parse_usd_to_cents(raw_value)


def test_keeper_and_owner_workspaces_render_private_finance_and_escape_items(
    client: TestClient,
) -> None:
    session_id = _start_financial_session(client, two_players=True)
    keeper_before = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_before.status_code == 200
    assert "调查员财务与购买" in keeper_before.text
    assert "由 Keeper 确认购买" in keeper_before.text
    assert "价格（美元）" in keeper_before.text
    assert "现金不足时不会自动变卖资产" in keeper_before.text
    assert "PDF p36-37" in keeper_before.text
    assert "COC七版规则空白卡" in keeper_before.text

    purchased = client.post(
        f"/app/sessions/{session_id}/keeper/purchases",
        data={
            "operator_id": "keeper-1",
            "actor_id": "investigator-1",
            "item_name": "相机 <script>alert(1)</script>",
            "price_usd": "15.00",
            "add_to_inventory": "true",
            "expected_state_version": "1",
        },
    )
    owner = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    peer = client.get(f"/app/sessions/{session_id}/investigator/investigator-2")

    assert purchased.status_code == 200
    assert "调查员购买已由 Keeper 记录" in purchased.text
    assert "相机 &lt;script&gt;alert(1)&lt;/script&gt;" in purchased.text
    assert "相机 <script>" not in purchased.text
    assert owner.status_code == 200
    assert "信用评级与个人财务" in owner.text
    assert "仅你与 Keeper 可见" in owner.text
    assert "相机 &lt;script&gt;alert(1)&lt;/script&gt;" in owner.text
    assert "相机 &lt;script&gt;alert(1)&lt;/script&gt;" not in peer.text
    assert "玩家行动或 AI 草稿不能直接修改现金与资产" in owner.text


def test_invalid_keeper_purchase_form_is_non_mutating(client: TestClient) -> None:
    session_id = _start_financial_session(client)
    response = client.post(
        f"/app/sessions/{session_id}/keeper/purchases",
        data={
            "operator_id": "keeper-1",
            "actor_id": "investigator-1",
            "item_name": "错误价格项目",
            "price_usd": "12.345",
            "add_to_inventory": "true",
            "expected_state_version": "1",
        },
    )
    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()

    assert response.status_code == 400
    assert "最多保留两位小数" in response.text
    assert snapshot["state_version"] == 1
    assert snapshot["character_states"]["investigator-1"]["inventory"] == []
    assert snapshot["character_states"]["investigator-1"]["financial_state"][
        "purchase_history"
    ] == []


def test_completed_session_rejects_keeper_purchase(client: TestClient) -> None:
    session_id = _start_financial_session(client)
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": "keeper-1",
            "target_status": "active",
            "expected_state_version": "1",
        },
    )
    completed = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": "keeper-1",
            "target_status": "completed",
            "expected_state_version": "2",
        },
    )
    purchase = _purchase(
        client,
        session_id,
        item_name="结局后物品",
        price_cents=100,
        expected_state_version=3,
    )

    assert started.status_code == 200
    assert completed.status_code == 200
    assert purchase.status_code == 400
    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()
    assert snapshot["state_version"] == 3
    assert snapshot["character_states"]["investigator-1"]["financial_state"][
        "purchase_history"
    ] == []
