from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.web_app import (
    _build_manual_investigator_draft_from_form, _manual_investigator_form_values_from_source,
)
from coc_runner.api.web_character_point_buy import apply_point_buy_to_form, render_point_buy_section
from coc_runner.application.investigator_creation import (
    build_manual_investigator_preview, build_manual_investigator_source, manual_investigator_draft_from_source,
)
from coc_runner.domain.character_point_buy import InvestigatorPointBuy
from coc_runner.domain.character_rolls import StandardInvestigatorRoll
from coc_runner.domain.investigator_workcopy import CHARACTER_CONFIRMATIONS, InvestigatorWorkCopy
from tests.test_manual_investigator_creation import _draft, _form
from tests.test_standard_investigator_rolls import _input


PRIVATE = "KEEPER-ONLY-玩家为本团明确选用了较低体型的特例。"
CHANGE = "KEEPER-ONLY-年龄补正后的教育和外貌已经逐项核对。"


def _values() -> dict[str, str]:
    return _form() | {"attribute_strength": "40", "attribute_intelligence": "60"}


def _allocation() -> InvestigatorPointBuy:
    return InvestigatorPointBuy(attributes=_draft().attributes.model_copy(update={"strength": 40, "intelligence": 60}))


def _prepared() -> dict[str, str]:
    values = _values()
    apply_point_buy_to_form(values)
    return values


def test_default_budget_and_structured_pre_age_record() -> None:
    allocation = _allocation()
    assert allocation.allocated == allocation.budget == 460
    assert allocation.method == "coc7_point_buy_v1" and allocation.generation_status == "generated_draft"
    assert "luck" not in allocation.model_dump_json()


@pytest.mark.parametrize("budget", [459, 461, 119, 721, True, 460.0, "460"])
def test_budget_must_be_explicit_integer_and_exactly_allocated(budget: object) -> None:
    with pytest.raises(ValidationError):
        InvestigatorPointBuy(budget=budget, attributes=_allocation().attributes)


def test_custom_campaign_budget_is_not_silently_changed_to_core_default() -> None:
    attributes = _allocation().attributes.model_copy(update={"strength": 30})
    allocation = InvestigatorPointBuy(budget=450, attributes=attributes)
    assert allocation.budget == allocation.allocated == 450


@pytest.mark.parametrize("value", [14, 91, True, 40.0, "40"])
def test_range_and_integer_checks_are_not_bypassed_by_exception(value: object) -> None:
    values = _allocation().attributes.model_dump() | {"strength": value}
    with pytest.raises(ValidationError):
        InvestigatorPointBuy(attributes=values, minimum_exception_reason=PRIVATE)


@pytest.mark.parametrize("name", ["size", "intelligence"])
def test_low_size_or_intelligence_requires_documented_exception(name: str) -> None:
    attributes = _allocation().attributes.model_copy(update={name: 35})
    budget = sum(attributes.model_dump().values())
    with pytest.raises(ValidationError, match="特例理由"):
        InvestigatorPointBuy(budget=budget, attributes=attributes)
    allocation = InvestigatorPointBuy(budget=budget, attributes=attributes, minimum_exception_reason=PRIVATE)
    assert allocation.minimum_exception_reason == PRIVATE


def test_unused_exception_reason_is_not_silently_attached_to_normal_allocation() -> None:
    with pytest.raises(ValidationError, match="清空"):
        InvestigatorPointBuy(attributes=_allocation().attributes, minimum_exception_reason=PRIVATE)


def test_establishing_draft_does_not_change_luck_skill_points_or_background() -> None:
    values = _values() | {"keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed"}
    before = dict(values)
    apply_point_buy_to_form(values)
    for key in [key for key in before if key.startswith("attribute_")] + ["starting_luck", "skills_text", "player_private_notes", "keeper_secret"]:
        assert values[key] == before[key]
    assert values["keeper_review_confirmed"] == values["keeper_point_buy_review_confirmed"] == ""


def test_age_adjusted_values_cannot_be_recaptured_as_a_new_point_buy_baseline() -> None:
    with pytest.raises(ValueError, match="撤销年龄"):
        apply_point_buy_to_form(_values() | {"age_adjustment_applied": "confirmed"})


def test_replacing_original_roll_reference_needs_explicit_choice() -> None:
    values = _values() | {"external_roll_reference": StandardInvestigatorRoll(dice=tuple([1] * 24)).model_dump_json()}
    with pytest.raises(ValueError, match="明确确认"):
        apply_point_buy_to_form(values)
    values["point_buy_replace_confirmed"] = "confirmed"
    apply_point_buy_to_form(values)
    assert not values["external_roll_reference"] and not values["standard_roll_receipt"]


def test_final_card_needs_fresh_keeper_point_buy_review_and_records_no_public_reason() -> None:
    values = _prepared() | {"keeper_review_confirmed": "confirmed"}
    draft = _build_manual_investigator_draft_from_form(values)
    with pytest.raises(ValueError, match="购点卡定稿前"):
        build_manual_investigator_source(draft)
    values["keeper_point_buy_review_confirmed"] = "confirmed"
    draft = _build_manual_investigator_draft_from_form(values)
    source, preview = build_manual_investigator_source(draft)
    assert preview.point_buy_summary["allocated"] == 460
    assert source.source_metadata["point_buy_budget"] == "460"
    restored = manual_investigator_draft_from_source(source)
    assert restored.point_buy_allocation == _allocation()
    assert restored.keeper_point_buy_review_confirmed is False
    assert restored.keeper_review_confirmed is False


def test_current_final_values_differ_from_base_only_after_explained_manual_review() -> None:
    values = _prepared() | {"keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed",
                            "attribute_education": "80"}
    draft = _build_manual_investigator_draft_from_form(values)
    assert build_manual_investigator_preview(draft).point_buy_summary["current_values_differ"] is True
    with pytest.raises(ValueError, match="差异|说明"):
        build_manual_investigator_source(draft)
    values["point_buy_current_values_reason"] = CHANGE
    source, preview = build_manual_investigator_source(_build_manual_investigator_draft_from_form(values))
    assert source.character_sheet_extraction.core_stats["education"] == 80
    assert source.source_metadata["point_buy_current_values_differ"] == "true"
    assert CHANGE not in preview.model_dump_json() and CHANGE not in json.dumps(source.source_metadata)
    assert manual_investigator_draft_from_source(source).point_buy_current_values_reason == CHANGE


def test_low_attribute_reason_is_not_in_public_summary() -> None:
    values = _values() | {"attribute_size": "35", "point_buy_budget": "435",
        "point_buy_minimum_exception_reason": PRIVATE, "keeper_point_buy_review_confirmed": "confirmed"}
    apply_point_buy_to_form(values)
    preview = build_manual_investigator_preview(_build_manual_investigator_draft_from_form(values))
    assert preview.point_buy_summary["minimum_exception_used"] is True
    assert PRIVATE not in preview.model_dump_json()


@pytest.mark.parametrize("key,value", [("point_buy_budget", "450"), ("point_buy_minimum_exception_reason", PRIVATE)])
def test_changed_policy_fields_need_new_baseline_not_silent_stale_plan(key: str, value: str) -> None:
    values = _prepared() | {key: value}
    with pytest.raises(ValueError, match="重新建立"):
        _build_manual_investigator_draft_from_form(values)


def test_backup_preserves_baseline_but_never_confirmation() -> None:
    values = _prepared() | {"point_buy_current_values_reason": CHANGE}
    fields = {key: value for key, value in values.items()
              if key not in {"character_workcopy_id", "character_workcopy_revision", *CHARACTER_CONFIRMATIONS}}
    restored = InvestigatorWorkCopy.import_archive(InvestigatorWorkCopy(fields=fields).model_dump_json().encode(), creation_request_id="d" * 32)
    assert restored.fields["point_buy_allocation"] == values["point_buy_allocation"]
    assert not restored.fields.keys() & CHARACTER_CONFIRMATIONS


def test_web_preparation_is_non_persisting_and_final_review_required(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    values = _values()
    response = client.post("/app/investigators/new", data=values | {"intent": "prepare_point_buy"})
    assert response.status_code == 200 and "购点基准草案已建立" in response.text
    assert "460 / 460" in response.text
    values["point_buy_allocation"] = _input(response.text, "point_buy_allocation")
    assert not client.app.state.knowledge_service.list_sources()
    assert not client.app.state.session_service.repository.list_sessions()
    no_age = client.post("/app/investigators/new", data=values | {"intent": "save", "keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed"})
    assert no_age.status_code == 400 and "年龄补正" in no_age.text
    monkeypatch.setattr(client.app.state.investigator_rolls, "age_dice", lambda _: lambda sides: 1)
    adjusted = client.post("/app/investigators/new", data=values | {"intent": "apply_age_adjustment"})
    assert adjusted.status_code == 200
    for key in ("age_adjustment_applied", "age_adjustment_applied_age", "age_adjustment_before"):
        values[key] = _input(adjusted.text, key)
    blocked = client.post("/app/investigators/new", data=values | {"intent": "save", "keeper_review_confirmed": "confirmed"})
    assert blocked.status_code == 400
    saved = client.post("/app/investigators/new", data=values | {"intent": "save", "keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed"}, follow_redirects=False)
    assert saved.status_code == 303
    detail = client.get(saved.headers["location"])
    assert "创建时购点基准：460 / 460" in detail.text


def test_edit_cannot_forge_original_baseline_or_remove_it_to_bypass_review(client: TestClient) -> None:
    values = _prepared() | {"keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed"}
    result = client.app.state.knowledge_service.create_manual_investigator(_build_manual_investigator_draft_from_form(values))
    original = result.source
    source_id = original.source_id
    fields, fingerprint, _ = _manual_investigator_form_values_from_source(original)
    result = client.post(f"/app/knowledge/{source_id}/edit-investigator", data=fields | {
        "intent": "save", "expected_fingerprint": fingerprint, "keeper_review_confirmed": "confirmed",
        "point_buy_allocation": "", "point_buy_budget": "120", "attribute_strength": "99",
    })
    assert result.status_code == 400
    assert client.app.state.knowledge_service.get_source(source_id) == original


def test_point_buy_markup_escapes_private_reasons_and_never_executes() -> None:
    values = _prepared() | {"point_buy_current_values_reason": '<script>private</script>'}
    html = render_point_buy_section(values, is_edit=False)
    assert '<script>private' not in html and '&lt;script&gt;private' in html
    assert '购点基准' in html and '幸运不计入' in html


@pytest.mark.parametrize("values", [{"starting_luck": 50}, {"education": None}])
def test_missing_or_extra_attributes_are_not_ignored(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        InvestigatorPointBuy(attributes=_allocation().attributes.model_dump() | values)


@pytest.mark.parametrize("key", ["point_buy_budget", "attribute_strength"])
def test_blank_input_does_not_silently_choose_a_budget_or_zero_stat(key: str) -> None:
    with pytest.raises(ValueError, match="请填写整数"):
        apply_point_buy_to_form(_values() | {key: ""})


def test_age_apply_and_undo_clear_point_buy_review_but_keep_the_baseline(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    values = _prepared() | {"keeper_point_buy_review_confirmed": "confirmed"}
    original = values["point_buy_allocation"]
    monkeypatch.setattr(client.app.state.investigator_rolls, "age_dice", lambda _: lambda sides: 1)
    adjusted = client.post("/app/investigators/new", data=values | {"intent": "apply_age_adjustment"})
    assert adjusted.status_code == 200
    assert _input(adjusted.text, "point_buy_allocation") == original
    assert 'name="keeper_point_buy_review_confirmed" value="confirmed" checked' not in adjusted.text
    for key in ("age_adjustment_applied", "age_adjustment_applied_age", "age_adjustment_before"):
        values[key] = _input(adjusted.text, key)
    restored = client.post("/app/investigators/new", data=values | {"intent": "undo_age_adjustment"})
    assert restored.status_code == 200
    assert _input(restored.text, "point_buy_allocation") == original
    assert 'name="keeper_point_buy_review_confirmed" value="confirmed" checked' not in restored.text


def test_private_allocation_reason_is_absent_from_saved_card_detail(client: TestClient) -> None:
    values = _values() | {"attribute_size": "35", "point_buy_budget": "435",
        "point_buy_minimum_exception_reason": PRIVATE, "keeper_point_buy_review_confirmed": "confirmed"}
    apply_point_buy_to_form(values)
    values.update(keeper_review_confirmed="confirmed", keeper_point_buy_review_confirmed="confirmed")
    result = client.app.state.knowledge_service.create_manual_investigator(_build_manual_investigator_draft_from_form(values))
    assert PRIVATE not in client.get(f"/app/knowledge/{result.source.source_id}").text


@pytest.mark.parametrize("key,value", [
    ("point_buy_minimum_exception_reason", PRIVATE),
    ("point_buy_current_values_reason", CHANGE),
    ("keeper_point_buy_review_confirmed", "confirmed"),
])
def test_unused_point_buy_input_is_never_discarded_by_manual_finalization(client: TestClient, key: str, value: str) -> None:
    values = _form(confirmed=True) | {key: value, "intent": "save"}
    result = client.post("/app/investigators/new", data=values)
    assert result.status_code == 400 and "尚未建立购点基准" in result.text
    assert not client.app.state.knowledge_service.list_sources()
    if value != "confirmed":
        assert value in result.text


def test_budget_error_is_readable_chinese_without_internal_input_dump(client: TestClient) -> None:
    values = _values() | {"attribute_strength": "50", "point_buy_current_values_reason": CHANGE}
    result = client.post("/app/investigators/new", data=values | {"intent": "prepare_point_buy"})
    assert result.status_code == 400 and "购点分配合计 470，本团预算 460" in result.text
    assert "input_value=" not in result.text and "errors.pydantic.dev" not in result.text
    assert CHANGE in result.text
    assert not client.app.state.knowledge_service.list_sources()
