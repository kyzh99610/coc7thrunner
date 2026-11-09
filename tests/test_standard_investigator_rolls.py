from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _default_manual_investigator_form_values,
    _manual_investigator_form_values_from_source,
)
from coc_runner.api.web_character_rolls import apply_standard_roll_to_form, render_standard_roll_section
from coc_runner.application.investigator_creation import manual_investigator_draft_from_source
from coc_runner.application.investigator_rolls import InvestigatorRollService
from coc_runner.domain.character_rolls import StandardInvestigatorRoll, roll_standard_investigator


def _input(html: str, name: str) -> str:
    match = re.search(rf'<input\b[^>]*name="{re.escape(name)}"[^>]*value="([^"]*)"', html)
    assert match is not None, name
    return unescape(match.group(1))


def _rolled_values(client: TestClient) -> dict[str, str]:
    values = _default_manual_investigator_form_values()
    receipt = client.app.state.investigator_rolls.for_draft(values["creation_request_id"])
    apply_standard_roll_to_form(values, receipt)
    return values


@pytest.mark.parametrize(("die", "ordinary", "large"), [(1, 15, 40), (6, 90, 90)])
def test_standard_formulas_and_exact_dice_count(die: int, ordinary: int, large: int) -> None:
    count = 0

    def roller() -> int:
        nonlocal count
        count += 1
        return die

    receipt = roll_standard_investigator(roller)
    assert count == 24
    assert receipt.generation_status == "generated_draft"
    for name, value in receipt.results().items():
        assert value == (large if name in {"size", "intelligence", "education"} else ordinary)
    assert receipt.attributes.education == large
    assert receipt.starting_luck == ordinary


@pytest.mark.parametrize("invalid", [0, 7, True, 1.5, "2", None])
def test_invalid_dice_fail_closed(invalid: object) -> None:
    with pytest.raises(ValueError):
        StandardInvestigatorRoll(dice=(*([1] * 23), invalid))


@pytest.mark.parametrize("count", [23, 25])
def test_incomplete_or_extra_dice_fail_closed(count: int) -> None:
    with pytest.raises(ValueError):
        StandardInvestigatorRoll(dice=tuple([1] * count))


def test_mixed_dice_order_and_json_roundtrip() -> None:
    dice = iter([1, 2, 3, 4, 5, 6, 1, 2, 3, 4, 5, 6] * 2)
    receipt = roll_standard_investigator(lambda: next(dice))
    assert receipt.results() == {
        "strength": 30, "constitution": 75, "size": 45, "dexterity": 60,
        "appearance": 45, "intelligence": 65, "power": 60, "education": 55,
        "starting_luck": 75,
    }
    assert StandardInvestigatorRoll.model_validate_json(receipt.model_dump_json()) == receipt


def test_duplicate_concurrent_submissions_reuse_rolls_without_shared_mutable_cache() -> None:
    service = InvestigatorRollService(secret=b"synthetic-key")
    with ThreadPoolExecutor(max_workers=4) as executor:
        receipts = list(executor.map(service.for_draft, ["a" * 32] * 16))
    assert all(receipt == receipts[0] for receipt in receipts)
    assert service.for_draft("b" * 32) != receipts[0]
    assert InvestigatorRollService(secret=b"other-key").for_draft("a" * 32) != receipts[0]
    assert service.verify("a" * 32, receipts[0].model_dump_json()) == receipts[0]
    with pytest.raises(ValueError):
        service.verify("b" * 32, receipts[0].model_dump_json())
    with pytest.raises(ValueError):
        service.for_draft("../injected")


def test_age_dice_repeat_without_consuming_original_rolls() -> None:
    service = InvestigatorRollService(secret=b"synthetic-key")
    before = service.for_draft("a" * 32)
    first, second = service.age_dice("a" * 32), service.age_dice("a" * 32)
    assert [first(sides) for sides in [100, 10, 6, 6, 6]] == [second(sides) for sides in [100, 10, 6, 6, 6]]
    assert service.for_draft("a" * 32) == before


def test_get_never_rolls_or_saves(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object) -> None:
        raise AssertionError("GET must not roll")

    monkeypatch.setattr(client.app.state.investigator_rolls, "for_draft", forbidden)
    response = client.get("/app/investigators/new")
    assert response.status_code == 200
    assert "标准掷骰建卡" in response.text
    assert _input(response.text, "standard_roll_receipt") == ""
    assert 'value="roll_standard_attributes" formnovalidate' in response.text


def test_roll_requires_explicit_replacement_ack_and_no_age_adjustment(client: TestClient) -> None:
    values = _default_manual_investigator_form_values()
    values["intent"] = "roll_standard_attributes"
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "请先确认替换" in response.text
    assert _input(response.text, "standard_roll_receipt") == ""
    values.update(roll_replace_confirmed="confirmed", age_adjustment_applied="confirmed")
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "请先撤销年龄补正" in response.text


def test_roll_preserves_identity_and_secrets_clears_points_and_review_without_save(client: TestClient) -> None:
    values = _default_manual_investigator_form_values()
    values.update(
        investigator_name="掷骰记者", player_private_notes="私有草稿", keeper_secret="KP秘密",
        keeper_review_confirmed="confirmed", keeper_skill_rule_override_confirmed="confirmed",
        roll_replace_confirmed="confirmed", intent="roll_standard_attributes",
    )
    original_inventory = values["inventory_text"]
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 200
    receipt = StandardInvestigatorRoll.model_validate_json(_input(response.text, "standard_roll_receipt"))
    assert _input(response.text, "investigator_name") == "掷骰记者"
    assert original_inventory in response.text
    assert "私有草稿" in response.text and "KP秘密" in response.text
    assert "尚未保存" in response.text
    assert not re.search(r'name="keeper_review_confirmed"[^>]*checked', response.text)
    assert not re.search(r'name="roll_replace_confirmed"[^>]*checked', response.text)
    assert all(_input(response.text, f"skill_row_{index}_occupation") == "0" for index in range(5))
    for name, expected in receipt.results().items():
        assert int(_input(response.text, name if name == "starting_luck" else f"attribute_{name}")) == expected
    repeated = client.post("/app/investigators/new", data=values)
    assert _input(repeated.text, "standard_roll_receipt") == receipt.model_dump_json()
    assert client.app.state.knowledge_service.list_sources() == []


def test_roll_rebases_attribute_derived_skills_and_clears_points(client: TestClient) -> None:
    values = _default_manual_investigator_form_values()
    values["skills_text"] = "闪避=32+0+10\n母语（中文）=75+0+0\n信用评级=0+20+0"
    apply_standard_roll_to_form(values, StandardInvestigatorRoll(dice=tuple([1] * 24)))
    assert values["skills_text"] == "闪避=7+0+0\n母语（中文）=40+0+0\n信用评级=0+0+0"


def test_tampered_receipt_cannot_be_saved_and_manual_fallback_preserves_values(client: TestClient) -> None:
    values = _rolled_values(client)
    receipt = json.loads(values["standard_roll_receipt"])
    receipt["dice"][0] = 7 - receipt["dice"][0]
    values.update(standard_roll_receipt=json.dumps(receipt), investigator_name="测试记者", intent="save", keeper_review_confirmed="confirmed")
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "原始骰点记录已变更" in response.text
    fallback = client.post("/app/investigators/new", data={**values, "intent": "use_manual_attributes"})
    assert fallback.status_code == 200
    assert _input(fallback.text, "standard_roll_receipt") == ""
    assert _input(fallback.text, "attribute_strength") == values["attribute_strength"]
    assert not re.search(r'name="keeper_review_confirmed"[^>]*checked', fallback.text)
    assert client.app.state.knowledge_service.list_sources() == []


@pytest.mark.parametrize("age", [17, 30, 42])
def test_age_adjustment_is_repeatable_reversible_and_keeps_original_rolls(client: TestClient, age: int) -> None:
    values = _rolled_values(client)
    values.update(age=str(age), age_strength_loss="5" if age != 30 else "0", intent="apply_age_adjustment")
    first = client.post("/app/investigators/new", data=values)
    second = client.post("/app/investigators/new", data=values)
    assert first.status_code == second.status_code == 200
    for name in ["attribute_education", "starting_luck", "age_adjustment_before", "standard_roll_receipt"]:
        assert _input(first.text, name) == _input(second.text, name)
    adjusted = dict(values)
    for name in ["age_adjustment_before", "age_adjustment_applied", "age_adjustment_applied_age", "attribute_education", "attribute_strength", "attribute_appearance", "starting_luck"]:
        adjusted[name] = _input(first.text, name)
    duplicate = client.post("/app/investigators/new", data=adjusted)
    assert duplicate.status_code == 400
    undone = client.post("/app/investigators/new", data={**adjusted, "intent": "undo_age_adjustment"})
    assert undone.status_code == 200
    assert _input(undone.text, "attribute_strength") == values["attribute_strength"]
    assert _input(undone.text, "starting_luck") == values["starting_luck"]
    assert _input(undone.text, "standard_roll_receipt") == values["standard_roll_receipt"]


def test_human_final_values_and_original_rolls_roundtrip_separately(client: TestClient) -> None:
    from coc_runner.domain.character_background import CREATION_BACKGROUND_REQUIRED_FIELDS
    from tests.test_manual_investigator_creation import _form
    from coc_runner.api.routes.web_app import (
        _apply_manual_investigator_age_adjustment, _build_manual_investigator_draft_from_form,
    )

    values = _rolled_values(client)
    values.update({key: _form()[key] for key in CREATION_BACKGROUND_REQUIRED_FIELDS})
    _apply_manual_investigator_age_adjustment(
        values, roll=client.app.state.investigator_rolls.age_dice(values["creation_request_id"]),
    )
    values.update(investigator_name="新建记者", attribute_strength="51", keeper_review_confirmed="confirmed")
    values["skills_text"] = "侦查=25+20+0\n图书馆使用=20+10+0\n信用评级=0+9+0"
    response = client.post("/app/investigators/new", data={**values, "intent": "save"}, follow_redirects=False)
    assert response.status_code == 303, response.text
    repeated = client.post("/app/investigators/new", data={**values, "intent": "save"}, follow_redirects=False)
    assert repeated.status_code == 303
    assert repeated.headers["location"] == response.headers["location"]
    assert len(client.app.state.knowledge_service.list_sources()) == 1
    source_id = "manual-character-" + values["creation_request_id"]
    source = client.app.state.knowledge_service.get_source(source_id)
    saved = manual_investigator_draft_from_source(source)
    assert saved.attributes.strength == 51
    assert saved.standard_roll_receipt.model_dump_json() == values["standard_roll_receipt"]
    form, fingerprint, _ = _manual_investigator_form_values_from_source(source)
    assert form["standard_roll_receipt"] == values["standard_roll_receipt"]
    assert _build_manual_investigator_draft_from_form(form).standard_roll_receipt == saved.standard_roll_receipt
    edit = client.get(f"/app/knowledge/{source_id}/edit-investigator")
    assert edit.status_code == 200
    assert "创建时的掷骰记录" in edit.text
    assert 'value="roll_standard_attributes"' not in edit.text
    # Saved receipts are durable source data, not unfinished forms tied to a server seed.
    client.app.state.investigator_rolls = InvestigatorRollService(secret=b"restarted-runtime")
    updated = client.post(f"/app/knowledge/{source_id}/edit-investigator", data={
        **form, "standard_roll_receipt": "forged", "expected_fingerprint": fingerprint,
        "attribute_strength": "52", "keeper_review_confirmed": "confirmed", "intent": "save",
    }, follow_redirects=False)
    assert updated.status_code == 303
    saved = manual_investigator_draft_from_source(client.app.state.knowledge_service.get_source(source_id))
    assert saved.attributes.strength == 52
    assert saved.standard_roll_receipt.model_dump_json() == values["standard_roll_receipt"]


def test_rolled_save_requires_age_handling_and_keeper_confirmation(client: TestClient) -> None:
    values = _rolled_values(client)
    values.update(investigator_name="未补正记者", keeper_review_confirmed="confirmed", intent="save")
    values["skills_text"] = "侦查=25+20+0\n图书馆使用=20+10+0\n信用评级=0+9+0"
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "尚未应用年龄补正" in response.text
    values.update(age_adjustment_applied="confirmed", age_adjustment_applied_age=values["age"], keeper_review_confirmed="")
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "保存前必须由 Keeper 确认" in response.text
    assert client.app.state.knowledge_service.list_sources() == []


def test_receipt_output_escapes_client_values() -> None:
    receipt = StandardInvestigatorRoll(dice=tuple([1] * 24))
    html = render_standard_roll_section({
        "standard_roll_receipt": receipt.model_dump_json(),
        "attribute_strength": '<script>alert("bad")</script>',
    }, is_edit=False)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_roll_endpoint_requires_local_keeper_access_before_generation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin = "http://127.0.0.1:8930"
    network = TestClient(client.app, base_url=origin, client=("127.0.0.1", 42000))
    assert network.get("/app/setup").status_code == 200
    created = network.post("/app/setup", data={
        "keeper_name": "权限测试主持", "investigator_1_name": "权限测试调查员",
        "scenario_template": "fog_harbor_bells", "campaign_settings_version": "1",
        "campaign_era": "1980s", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true",
    }, headers={"origin": origin}, follow_redirects=False)
    assert created.status_code == 303
    network.cookies.clear()

    def forbidden(*args: object) -> None:
        raise AssertionError("unauthorized request must not generate")

    monkeypatch.setattr(client.app.state.investigator_rolls, "for_draft", forbidden)
    values = _default_manual_investigator_form_values()
    response = network.post("/app/investigators/new", data={
        **values, "intent": "roll_standard_attributes", "roll_replace_confirmed": "confirmed",
    })
    assert response.status_code == 403
    network.close()
    assert client.app.state.knowledge_service.list_sources() == []


def test_existing_manual_fingerprints_remain_unchanged() -> None:
    import hashlib
    from coc_runner.application.investigator_creation import _draft_fingerprint
    from tests.test_manual_investigator_creation import _draft

    new_fields = {"social_background", "core_motivation", "fears_and_weaknesses",
                  "luck_roll_receipt", "external_luck_reference",
                  "point_buy_allocation", "keeper_point_buy_review_confirmed", "point_buy_current_values_reason",
                  "keeper_background_override", "keeper_background_override_reason"}
    draft = _draft().model_copy(update=dict.fromkeys(new_fields - {"keeper_background_override", "keeper_point_buy_review_confirmed"}))
    legacy_payload = draft.model_dump(mode="json", exclude={"keeper_review_confirmed", "standard_roll_receipt", "external_roll_reference", *new_fields})
    legacy = hashlib.sha256(json.dumps(legacy_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert _draft_fingerprint(draft) == legacy
    assert legacy == "f7d16d59ad776bc6547195f974e13ebd51ef41d69163f17eb1c8ea283f6c7fe5"
