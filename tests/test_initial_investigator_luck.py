from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _apply_manual_investigator_age_adjustment,
    _build_manual_investigator_draft_from_form,
    _manual_investigator_form_values_from_source,
)
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.api.web_character_luck import apply_initial_luck_to_form, render_initial_luck_section
from coc_runner.api.web_character_point_buy import apply_point_buy_to_form
from coc_runner.api.web_character_rolls import apply_standard_roll_to_form
from coc_runner.application.investigator_creation import (
    build_manual_investigator_preview, build_manual_investigator_source,
    manual_investigator_draft_from_source,
)
from coc_runner.application.investigator_rolls import InvestigatorRollService
from coc_runner.domain.character_rolls import (
    InitialInvestigatorLuckRoll, StandardInvestigatorRoll, roll_initial_investigator_luck,
)
from coc_runner.domain.investigator_workcopy import CHARACTER_CONFIRMATIONS, InvestigatorWorkCopy
from coc_runner.main import create_app
from tests.test_investigator_point_buy import _values
from tests.test_investigator_workcopies import ROOT, _item, _partial
from tests.test_investigator_workcopy_portability import _export, _upload
from tests.test_manual_investigator_creation import _form
from tests.test_standard_investigator_rolls import _input


def _roll(values: dict[str, str], service: InvestigatorRollService) -> InitialInvestigatorLuckRoll:
    receipt = service.luck_for_draft(values["creation_request_id"])
    values["luck_replace_confirmed"] = "confirmed"
    apply_initial_luck_to_form(values, receipt)
    return receipt


@pytest.mark.parametrize("die,expected", [(1, 15), (6, 90)])
def test_initial_luck_uses_exactly_three_d6_separate_from_attributes(die: int, expected: int) -> None:
    draws: list[int] = []

    def draw() -> int:
        draws.append(die)
        return die

    record = roll_initial_investigator_luck(draw)
    assert draws == [die] * 3 and record.starting_luck == expected
    assert record.generation_status == "generated_draft"
    assert record.verification_tag is None
    assert "attributes" not in record.model_dump()


@pytest.mark.parametrize("dice", [(0, 1, 1), (1, 1, 7), (True, 1, 1), (1.0, 1, 1),
                                 ("1", 1, 1), (None, 1, 1), (1, 1), (1, 1, 1, 1)])
def test_invalid_or_wrong_number_of_dice_fail_closed(dice: tuple[object, ...]) -> None:
    with pytest.raises(ValueError):
        InitialInvestigatorLuckRoll(dice=dice)


def test_same_draft_repeats_across_concurrency_restart_and_creation_method() -> None:
    service = InvestigatorRollService(secret=b"synthetic-luck-key")
    draft_id = "a" * 32
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(service.luck_for_draft, [draft_id] * 12))
    assert all(receipt == receipts[0] for receipt in receipts)
    assert receipts[0].dice == service.for_draft(draft_id).dice[-3:]
    restarted = InvestigatorRollService(secret=b"synthetic-luck-key")
    assert restarted.verify_luck(draft_id, receipts[0].model_dump_json()) == receipts[0]
    assert receipts[0].starting_luck == service.for_draft(draft_id).starting_luck


def test_identical_three_dice_do_not_allow_copying_other_draft_or_workspace_attestation(monkeypatch: pytest.MonkeyPatch) -> None:
    # All 216 Luck outcomes are guessable; matching dice alone is not provenance.
    monkeypatch.setattr(InvestigatorRollService, "for_draft", lambda self, _: StandardInvestigatorRoll(dice=(3,) * 24))
    first = InvestigatorRollService(secret=b"first-key")
    record = first.luck_for_draft("a" * 32)
    assert record.dice == first.luck_for_draft("b" * 32).dice
    with pytest.raises(ValueError, match="已变更或不属于"):
        first.verify_luck("b" * 32, record.model_dump_json())
    with pytest.raises(ValueError, match="已变更或不属于"):
        InvestigatorRollService(secret=b"other-key").verify_luck("a" * 32, record.model_dump_json())


@pytest.mark.parametrize("raw", ["{", '{"dice":[1,1,1]}', '{"dice":[1,1,1],"verification_tag":"' + "0" * 64 + '"}'])
def test_invalid_unsigned_and_forged_records_are_rejected_without_input_dump(raw: str) -> None:
    with pytest.raises(ValueError) as caught:
        InvestigatorRollService(secret=b"key").verify_luck("a" * 32, raw)
    assert "input_value" not in str(caught.value) and "errors.pydantic" not in str(caught.value)


def test_only_luck_changes_and_allocation_skill_grid_and_private_input_are_preserved() -> None:
    values = _values() | {"keeper_review_confirmed": "confirmed", "keeper_point_buy_review_confirmed": "confirmed",
        "skill_grid_row_count": "2", "skill_row_0_name": "待补技能", "skill_row_0_base": "",
        "skill_row_0_occupation": "", "skill_row_0_interest": "7"}
    apply_point_buy_to_form(values)
    before = dict(values)
    receipt = _roll(values, InvestigatorRollService(secret=b"key"))
    changed = {"starting_luck", "luck_roll_receipt", "external_luck_reference", "luck_replace_confirmed",
               "keeper_review_confirmed", "keeper_point_buy_review_confirmed"}
    assert {key: value for key, value in before.items() if key not in changed} == {
        key: value for key, value in values.items() if key not in changed}
    assert values["starting_luck"] == str(receipt.starting_luck)
    assert all(values[key] == "" for key in ("luck_replace_confirmed", "keeper_review_confirmed", "keeper_point_buy_review_confirmed"))


@pytest.mark.parametrize("extra", [{}, {"luck_replace_confirmed": "confirmed", "age_adjustment_applied": "confirmed"},
    {"luck_replace_confirmed": "confirmed", "standard_roll_receipt": "old"},
    {"luck_replace_confirmed": "confirmed", "external_roll_reference": "external"}])
def test_confirmation_age_and_existing_standard_are_checked_before_any_generation(client: TestClient, monkeypatch: pytest.MonkeyPatch, extra: dict[str, str]) -> None:
    monkeypatch.setattr(client.app.state.investigator_rolls, "luck_for_draft", lambda _: pytest.fail("invalid preflight must not roll"))
    result = client.post("/app/investigators/new", data=_form() | extra | {"intent": "roll_initial_luck"})
    assert result.status_code == 400
    assert not client.app.state.knowledge_service.list_sources()


def test_get_is_non_generating_and_repeated_explicit_post_does_not_save(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    original = client.app.state.investigator_rolls.luck_for_draft
    monkeypatch.setattr(client.app.state.investigator_rolls, "luck_for_draft", lambda _: pytest.fail("GET must not roll"))
    assert "初始幸运独立掷骰" in client.get("/app/investigators/new").text
    monkeypatch.setattr(client.app.state.investigator_rolls, "luck_for_draft", original)
    values = _form() | {"intent": "roll_initial_luck", "luck_replace_confirmed": "confirmed"}
    first = client.post("/app/investigators/new", data=values)
    second = client.post("/app/investigators/new", data=values)
    assert first.status_code == second.status_code == 200
    assert _input(first.text, "luck_roll_receipt") == _input(second.text, "luck_roll_receipt")
    assert _input(first.text, "attribute_strength") == values["attribute_strength"]
    assert "尚未保存或定稿" in first.text
    assert not client.app.state.knowledge_service.list_sources()
    assert not client.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("intent", ["preview", "save", "prepare_point_buy", "apply_age_adjustment"])
def test_bad_local_attestation_cannot_reach_preparation_preview_or_finalization(client: TestClient, intent: str) -> None:
    values = _values()
    record = _roll(values, client.app.state.investigator_rolls)
    values["luck_roll_receipt"] = record.model_copy(update={"verification_tag": "0" * 64}).model_dump_json()
    result = client.post("/app/investigators/new", data=values | {"intent": intent, "keeper_review_confirmed": "confirmed"})
    assert result.status_code == 400 and "初始幸运记录已变更" in result.text
    assert not client.app.state.knowledge_service.list_sources()


def test_teenager_draws_second_luck_once_and_undo_reapply_reuses_it(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    values = _form() | {"age": "17", "age_strength_loss": "5"}
    record = _roll(values, client.app.state.investigator_rolls)
    calls: list[int] = []

    def roller(sides: int) -> int:
        calls.append(sides)
        return 6

    monkeypatch.setattr(client.app.state.investigator_rolls, "age_dice", lambda _: roller)
    first = client.post("/app/investigators/new", data=values | {"intent": "apply_age_adjustment"})
    assert first.status_code == 200 and calls == [6, 6, 6]
    assert _input(first.text, "starting_luck") == "90"
    adjusted = dict(values)
    keys = ("age_adjustment_applied", "age_adjustment_applied_age", "age_adjustment_before",
            "attribute_strength", "attribute_education", "starting_luck")
    adjusted.update({key: _input(first.text, key) for key in keys})
    duplicate = client.post("/app/investigators/new", data=adjusted | {"intent": "apply_age_adjustment"})
    assert duplicate.status_code == 400 and calls == [6, 6, 6]
    undone = client.post("/app/investigators/new", data=adjusted | {"intent": "undo_age_adjustment"})
    assert _input(undone.text, "starting_luck") == str(record.starting_luck)
    assert _input(undone.text, "luck_roll_receipt") == record.model_dump_json()
    values.update({key: _input(undone.text, key) for key in keys})
    reapplied = client.post("/app/investigators/new", data=values | {"intent": "apply_age_adjustment"})
    assert _input(reapplied.text, "starting_luck") == "90" and calls == [6] * 6


def test_standard_to_point_buy_retains_signed_luck_not_attribute_rolls(client: TestClient) -> None:
    values = _values()
    standard = client.app.state.investigator_rolls.for_draft(values["creation_request_id"])
    values.update(standard_roll_receipt=standard.model_dump_json(), point_buy_replace_confirmed="confirmed")
    before = dict(values)
    result = client.post("/app/investigators/new", data=values | {"intent": "prepare_point_buy"})
    assert result.status_code == 200
    signed = client.app.state.investigator_rolls.verify_luck(values["creation_request_id"], _input(result.text, "luck_roll_receipt"))
    assert signed.dice == standard.dice[-3:] and _input(result.text, "standard_roll_receipt") == ""
    assert _input(result.text, "starting_luck") == before["starting_luck"]
    assert _input(result.text, "attribute_strength") == before["attribute_strength"]
    apply_initial_luck_to_form(values := _values() | {"luck_replace_confirmed": "confirmed"}, signed)
    apply_standard_roll_to_form(values, standard)
    assert not values["luck_roll_receipt"] and not values["external_luck_reference"]
    assert values["starting_luck"] == str(signed.starting_luck)


def test_foreign_standard_to_point_buy_retains_only_unsigned_luck() -> None:
    values = _values() | {"external_roll_reference": StandardInvestigatorRoll(dice=(2,) * 24).model_dump_json(),
                          "point_buy_replace_confirmed": "confirmed"}
    before = values["starting_luck"]
    apply_point_buy_to_form(values)
    assert InitialInvestigatorLuckRoll.model_validate_json(values["external_luck_reference"]).starting_luck == 30
    assert not values.get("luck_roll_receipt") and not values["external_roll_reference"]
    assert values["starting_luck"] == before


def test_point_buy_preparation_rejects_mixed_sources_without_partially_changing_values() -> None:
    values = _values()
    _roll(values, InvestigatorRollService(secret=b"key"))
    values.update(standard_roll_receipt=StandardInvestigatorRoll(dice=(2,) * 24).model_dump_json(),
                  point_buy_replace_confirmed="confirmed")
    before = dict(values)
    with pytest.raises(ValueError, match="混入"):
        apply_point_buy_to_form(values)
    assert values == before


def test_smaller_teenage_second_draw_never_reduces_original_luck() -> None:
    values = _form() | {"age": "17", "age_strength_loss": "5"}
    record = _roll(values, InvestigatorRollService(secret=b"key"))
    _apply_manual_investigator_age_adjustment(values, roll=lambda _: 1)
    assert values["starting_luck"] == str(max(record.starting_luck, 15))
    assert values["luck_roll_receipt"] == record.model_dump_json()


@pytest.mark.parametrize("kind", ["two_luck", "unsigned_local", "signed_external", "standard_and_luck"])
def test_ambiguous_or_false_local_source_records_are_rejected_by_draft_and_archive(kind: str) -> None:
    values = _form()
    record = _roll(values, InvestigatorRollService(secret=b"key"))
    if kind == "two_luck":
        values["external_luck_reference"] = record.as_external_reference().model_dump_json()
    elif kind == "unsigned_local":
        values["luck_roll_receipt"] = record.as_external_reference().model_dump_json()
    elif kind == "signed_external":
        values["external_luck_reference"], values["luck_roll_receipt"] = record.model_dump_json(), ""
    else:
        values["standard_roll_receipt"] = StandardInvestigatorRoll(dice=(2,) * 24).model_dump_json()
    with pytest.raises(ValueError):
        _build_manual_investigator_draft_from_form(values)
    fields = {key: value for key, value in values.items()
              if key not in {"character_workcopy_id", "character_workcopy_revision", *CHARACTER_CONFIRMATIONS}}
    with pytest.raises(ValueError):
        InvestigatorWorkCopy(fields=fields)


def test_signed_luck_cannot_finalize_without_age_handling_and_fresh_keeper_review(client: TestClient) -> None:
    values = _form()
    _roll(values, client.app.state.investigator_rolls)
    blocked = client.post("/app/investigators/new", data=values | {"intent": "save", "keeper_review_confirmed": "confirmed"})
    assert blocked.status_code == 400 and "尚未应用年龄补正" in blocked.text
    _apply_manual_investigator_age_adjustment(values, roll=client.app.state.investigator_rolls.age_dice(values["creation_request_id"]))
    blocked = client.post("/app/investigators/new", data=values | {"intent": "save"})
    assert blocked.status_code == 400 and "保存前必须由 Keeper" in blocked.text
    assert not client.app.state.knowledge_service.list_sources()


def test_final_human_value_original_luck_and_edit_provenance_roundtrip_separately(client: TestClient) -> None:
    values = _form()
    record = _roll(values, client.app.state.investigator_rolls)
    _apply_manual_investigator_age_adjustment(values, roll=lambda _: 1)
    values.update(starting_luck="51", keeper_review_confirmed="confirmed")
    preview = build_manual_investigator_preview(_build_manual_investigator_draft_from_form(values))
    assert preview.initial_luck_summary == {"record_kind": "local_receipt", "dice": list(record.dice),
        "original_luck": record.starting_luck, "current_luck": 51, "current_values_differ": record.starting_luck != 51}
    assert record.verification_tag not in preview.model_dump_json()
    saved = client.post("/app/investigators/new", data=values | {"intent": "save"}, follow_redirects=False)
    assert saved.status_code == 303
    detail = client.get(saved.headers["location"])
    assert "创建时初始幸运" in detail.text and "当前值：51" in detail.text
    assert record.verification_tag not in detail.text
    source_id = saved.headers["location"].rsplit("/", 1)[1]
    source = client.app.state.knowledge_service.get_source(source_id)
    restored = manual_investigator_draft_from_source(source)
    assert restored.luck_roll_receipt == record and restored.starting_luck == 51
    fields, fingerprint, _ = _manual_investigator_form_values_from_source(source)
    edited = client.post(f"/app/knowledge/{source_id}/edit-investigator", data=fields | {
        "intent": "save", "expected_fingerprint": fingerprint, "keeper_review_confirmed": "confirmed",
        "luck_roll_receipt": "forged", "external_luck_reference": "forged", "starting_luck": "52",
    }, follow_redirects=False)
    assert edited.status_code == 303
    restored = manual_investigator_draft_from_source(client.app.state.knowledge_service.get_source(source_id))
    assert restored.luck_roll_receipt == record and restored.starting_luck == 52


def test_private_draft_restart_preserves_luck_and_clears_confirmation(client: TestClient) -> None:
    values = _partial(client)
    record = _roll(values, client.app.state.investigator_rolls)
    values["luck_replace_confirmed"] = "confirmed"
    assert client.post(ROOT + "/save", data=values).status_code == 200
    assert not _item(client, values).content.fields.keys() & CHARACTER_CONFIRMATIONS
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        page = restarted.get(ROOT + "/" + values["character_workcopy_id"])
        assert page.status_code == 200 and _input(page.text, "luck_roll_receipt") == record.model_dump_json()
        assert restarted.app.state.investigator_rolls.verify_luck(values["creation_request_id"], _input(page.text, "luck_roll_receipt")) == record
        assert not re.search(r'name="luck_replace_confirmed"[^>]*checked', page.text)
        assert _input(page.text, "attribute_strength") == ""


def test_portable_import_strips_attestation_and_never_recalculates_or_promotes_it(client: TestClient) -> None:
    values = _partial(client)
    record = _roll(values, client.app.state.investigator_rolls)
    values["starting_luck"] = "51"
    response = _upload(client, _export(client, values))
    assert response.status_code == 200 and "外来初始幸运参考（未由本机验证）" in response.text
    assert _input(response.text, "starting_luck") == "51" and _input(response.text, "luck_roll_receipt") == ""
    assert _input(response.text, "creation_request_id") != values["creation_request_id"]
    reference = InitialInvestigatorLuckRoll.model_validate_json(_input(response.text, "external_luck_reference"))
    assert reference.dice == record.dice and reference.verification_tag is None
    assert record.verification_tag not in response.text
    fields = _form() | {"external_luck_reference": reference.model_dump_json(), "starting_luck": "51", "keeper_review_confirmed": "confirmed"}
    source, _ = build_manual_investigator_source(_build_manual_investigator_draft_from_form(fields))
    assert source.source_metadata["initial_luck_record_kind"] == "external_unverified"
    assert any("幸运" in warning and "未验证" in warning for warning in source.character_sheet_review.warnings)


def test_luck_markup_escapes_current_values_without_executable_assets() -> None:
    record = InvestigatorRollService(secret=b"key").luck_for_draft("a" * 32)
    html = render_initial_luck_section({"luck_roll_receipt": record.model_dump_json(), "starting_luck": "<script>bad</script>"}, is_edit=False)
    assert "&lt;script&gt;bad&lt;/script&gt;" in html and "<script>" not in html
    assert not re.search(r'<(?:script|img)\b|\bsrc=', html)


def test_local_keeper_access_is_checked_before_generation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    origin = "http://127.0.0.1:8931"
    with TestClient(client.app, base_url=origin, client=("127.0.0.1", 42000)) as network:
        network.get("/app/setup")
        setup = network.post("/app/setup", data={"keeper_name": "权限测试主持", "investigator_1_name": "权限测试调查员",
            "scenario_template": "fog_harbor_bells", "campaign_settings_version": "1", "campaign_era": "1980s",
            "financial_reference": "modern", "campaign_era_review_confirmed": "true"}, headers={"origin": origin}, follow_redirects=False)
        assert setup.status_code == 303
        network.cookies.clear()
        monkeypatch.setattr(client.app.state.investigator_rolls, "luck_for_draft", lambda _: pytest.fail("unauthorized request must not roll"))
        denied = network.post("/app/investigators/new", data=_form() | {"intent": "roll_initial_luck", "luck_replace_confirmed": "confirmed"})
        assert denied.status_code == 403
