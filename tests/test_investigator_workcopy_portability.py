from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.api.routes.web_app import _manual_investigator_form_values_from_source
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.api.web_character_rolls import apply_standard_roll_to_form
from coc_runner.application.investigator_creation import manual_investigator_draft_from_source
from coc_runner.config import Settings
from coc_runner.domain.character_rolls import StandardInvestigatorRoll
from coc_runner.domain.investigator_workcopy import CHARACTER_CONFIRMATIONS, InvestigatorWorkCopy
from coc_runner.main import create_app
from tests.test_investigator_workcopies import ROOT, _item, _partial
from tests.test_manual_investigator_creation import _form
from tests.test_standard_investigator_rolls import _input


def _upload(client: TestClient, content: bytes, *, data: dict[str, str] | None = None) -> Response:
    return client.post(ROOT + "/import", files={"character_draft_file": ("../private.coccharacter", content, "application/json")}, data=data)


def _export(client: TestClient, form: dict[str, str]) -> bytes:
    assert client.post(ROOT + "/save", data=form).status_code == 200
    response = client.get(ROOT + "/" + form["character_workcopy_id"] + "/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="investigator-draft.coccharacter"'
    assert response.headers["cache-control"] == "no-store"
    return response.content


def _imported_form(page: str, original: dict[str, str]) -> dict[str, str]:
    values = dict(original)
    for key in ("creation_request_id", "character_workcopy_id", "character_workcopy_revision",
                "standard_roll_receipt", "external_roll_reference"):
        values[key] = _input(page, key)
    values.update(dict.fromkeys(CHARACTER_CONFIRMATIONS, ""))
    return values


def test_private_backup_is_content_only_and_never_exports_owner_or_roll_key(client: TestClient) -> None:
    form = _partial(client)
    content = _export(client, form)
    payload = json.loads(content)
    assert set(payload) == {"format", "fields"}
    assert payload["format"] == "coc-investigator-workcopy/v1"
    assert payload["fields"]["keeper_secret"] == form["keeper_secret"]
    assert payload["fields"]["player_private_notes"] == form["player_private_notes"]
    assert client.cookies.get(WRITER_COOKIE).encode() not in content
    assert not {"owner_hash", "secret_hex", "draft_id", "revision", *CHARACTER_CONFIRMATIONS} & payload["fields"].keys()
    assert client.app.state.knowledge_service.list_sources() == []
    assert client.app.state.session_service.repository.list_sessions() == []


def test_new_browser_import_does_not_grant_access_to_original_or_overwrite_it(client: TestClient) -> None:
    form = _partial(client)
    content = _export(client, form)
    original = _item(client, form)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as other:
        other.get(ROOT)
        denied = other.get(ROOT + "/" + form["character_workcopy_id"] + "/export")
        assert denied.status_code == 404 and form["keeper_secret"] not in denied.text
        response = _upload(other, content)
        assert response.status_code == 200 and "尚未保存" in response.text
        values = _imported_form(response.text, form)
        assert values["creation_request_id"] != form["creation_request_id"]
        assert values["character_workcopy_id"] != form["character_workcopy_id"]
        assert values["character_workcopy_revision"] == "0"
        assert other.app.state.investigator_workcopy_service.list(other.cookies.get(WRITER_COOKIE)) == []
        assert other.post(ROOT + "/save", data=values).status_code == 200
        assert len(other.app.state.investigator_workcopy_service.list(other.cookies.get(WRITER_COOKIE))) == 1
    assert _item(client, form) == original
    assert len(client.app.state.investigator_workcopy_service.list(client.cookies.get(WRITER_COOKIE))) == 1


def test_import_retains_exact_incomplete_fields_and_does_not_preconfirm(client: TestClient) -> None:
    form = _partial(client) | {"personal_description": '  <script>不执行</script>\n逐行保留  ',
        "skill_grid_row_count": "2", "skill_row_0_name": "摄影", "skill_row_0_base": "",
        "skill_row_0_occupation": "", "skill_row_1_name": "待分配", "keeper_review_confirmed": "confirmed"}
    response = _upload(client, _export(client, form))
    assert response.status_code == 200
    assert "&lt;script&gt;不执行&lt;/script&gt;" in response.text and "<script>不执行</script>" not in response.text
    assert _input(response.text, "age") == "" and _input(response.text, "attribute_strength") == ""
    assert _input(response.text, "skill_row_0_base") == ""
    assert "技能点尚无法核对" in response.text
    for field in CHARACTER_CONFIRMATIONS:
        assert not re.search(rf'name="{field}"[^>]*checked', response.text)


def test_reopened_grid_budget_uses_saved_rows_not_stale_text(client: TestClient) -> None:
    client.get(ROOT)
    form = _form() | {"skill_grid_row_count": "3"}
    for index, (name, base, occupation) in enumerate((("侦查", "25", "30"), ("图书馆使用", "20", "20"), ("信用评级", "0", "9"))):
        form.update({f"skill_row_{index}_name": name, f"skill_row_{index}_base": base,
                     f"skill_row_{index}_occupation": occupation, f"skill_row_{index}_interest": "0"})
    response = client.post(ROOT + "/save", data=form)
    assert response.status_code == 200 and "职业点：已分配 59 /" in response.text
    assert _item(client, form).content.fields["skills_text"] == form["skills_text"]


def test_other_workspace_keeps_dice_as_unverified_reference_and_age_progress(tmp_path: Path, client: TestClient) -> None:
    form = _partial(client) | {"age": "30", "investigator_name": "跨设备记者"}
    from coc_runner.domain.character_background import CREATION_BACKGROUND_REQUIRED_FIELDS
    form.update({key: _form()[key] for key in CREATION_BACKGROUND_REQUIRED_FIELDS})
    receipt = client.app.state.investigator_rolls.for_draft(form["creation_request_id"])
    apply_standard_roll_to_form(form, receipt)
    adjusted = client.post("/app/investigators/new", data=form | {"intent": "apply_age_adjustment"})
    assert adjusted.status_code == 200
    for key in ("attribute_education", "age_adjustment_applied", "age_adjustment_applied_age", "age_adjustment_before"):
        form[key] = _input(adjusted.text, key)
    form["skills_text"] = "侦查=25+10+0\n图书馆使用=20+10+0\n信用评级=0+9+0"
    form["skill_entry_mode"] = "text"
    content = _export(client, form)
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'other.sqlite').as_posix()}"))) as other:
        response = _upload(other, content)
        assert response.status_code == 200 and "外来骰点参考（未由本机验证）" in response.text
        values = _imported_form(response.text, form)
        assert values["standard_roll_receipt"] == ""
        assert StandardInvestigatorRoll.model_validate_json(values["external_roll_reference"]) == receipt
        assert _input(response.text, "attribute_education") == form["attribute_education"]
        assert _input(response.text, "age_adjustment_applied") == "confirmed"
        assert other.post(ROOT + "/save", data=values).status_code == 200
        values["character_workcopy_revision"] = "1"
        final = other.post("/app/investigators/new", data=values | {"intent": "save"}, follow_redirects=False)
        assert final.status_code == 400
        final = other.post("/app/investigators/new", data=values | {
            "intent": "save", "keeper_review_confirmed": "confirmed",
        }, follow_redirects=False)
        assert final.status_code == 303
        source_id = final.headers["location"].rsplit("/", 1)[1]
        source = other.app.state.knowledge_service.get_source(source_id)
        assert "外来骰点记录：未由本机验证" in other.get(final.headers["location"]).text
        saved = manual_investigator_draft_from_source(source)
        assert saved.standard_roll_receipt is None and saved.external_roll_reference == receipt
        assert source.character_sheet_extraction.source_metadata["external_roll_reference_verified"] == "false"
        assert "standard_roll_receipt_json" not in source.character_sheet_extraction.source_metadata
        assert any("未验证参考" in warning for warning in source.character_sheet_review.warnings)
        reopened, fingerprint, _ = _manual_investigator_form_values_from_source(source)
        assert reopened["external_roll_reference"] == receipt.model_dump_json()
        edited = other.post(f"/app/knowledge/{source_id}/edit-investigator", data=reopened | {
            "expected_fingerprint": fingerprint, "intent": "save", "keeper_review_confirmed": "confirmed",
            "external_roll_reference": "forged",
        }, follow_redirects=False)
        assert edited.status_code == 303
        assert manual_investigator_draft_from_source(other.app.state.knowledge_service.get_source(source_id)).external_roll_reference == receipt


def test_file_never_promotes_claimed_dice_or_overwrites_current_attributes(client: TestClient) -> None:
    form = _form()
    form["standard_roll_receipt"] = StandardInvestigatorRoll(dice=tuple([6] * 24)).model_dump_json()
    original = InvestigatorWorkCopy(fields={key: value for key, value in form.items()
                                          if key not in {"character_workcopy_id", "character_workcopy_revision", *CHARACTER_CONFIRMATIONS}})
    response = _upload(client, original.model_dump_json().encode())
    assert response.status_code == 200
    assert _input(response.text, "standard_roll_receipt") == ""
    assert _input(response.text, "attribute_strength") == form["attribute_strength"] != "90"
    assert "外来骰点参考（未由本机验证）" in response.text


def test_new_local_roll_replaces_reference_only_after_explicit_user_action(client: TestClient) -> None:
    form = _partial(client)
    form["external_roll_reference"] = StandardInvestigatorRoll(dice=tuple([1] * 24)).model_dump_json()
    response = client.post("/app/investigators/new", data=form | {"intent": "roll_standard_attributes"})
    assert response.status_code == 400 and _input(response.text, "external_roll_reference") == form["external_roll_reference"]
    response = client.post("/app/investigators/new", data=form | {"intent": "roll_standard_attributes", "roll_replace_confirmed": "confirmed"})
    assert response.status_code == 200 and _input(response.text, "external_roll_reference") == ""
    assert client.app.state.investigator_rolls.verify(form["creation_request_id"], _input(response.text, "standard_roll_receipt"))


@pytest.mark.parametrize("payload", [
    b"{", b"\xff", b"[]", b'{"fields":{}}',
    b'{"format":"coc-investigator-workcopy/v2","fields":{}}',
    b'{"format":"coc-investigator-workcopy/v1","fields":{"creation_request_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","keeper_secret":"one","keeper_secret":"two"}}',
    b'{"format":"coc-investigator-workcopy/v1","fields":{},"format":"coc-investigator-workcopy/v1"}',
    b"[" * 1100 + b"]" * 1100,
    b"x" * (128 * 1024 + 1),
], ids=["broken-json", "invalid-utf8", "array", "missing-version", "unsupported-version",
        "duplicate-field", "duplicate-envelope", "deep-json", "oversize"])
def test_bad_archives_fail_closed_without_saving_or_echoing_content(client: TestClient, payload: bytes) -> None:
    client.get(ROOT)
    response = _upload(client, payload)
    assert response.status_code == 400 and "未载入人物草稿" in response.text
    assert client.app.state.investigator_workcopy_service.list(client.cookies.get(WRITER_COOKIE)) == []
    assert client.app.state.knowledge_service.list_sources() == []
    assert "0 MiB" not in response.text


@pytest.mark.parametrize("extra", ["keeper_review_confirmed", "owner_hash", "secret_hex", "character_workcopy_id", "external_roll_reference_verified"])
def test_archive_cannot_smuggle_authority_or_access_fields(client: TestClient, extra: str) -> None:
    form = _partial(client)
    payload = json.loads(_export(client, form))
    payload["fields"][extra] = "confirmed"
    response = _upload(client, json.dumps(payload).encode())
    assert response.status_code == 400
    assert len(client.app.state.investigator_workcopy_service.list(client.cookies.get(WRITER_COOKIE))) == 1


def test_extra_multipart_controls_cannot_preconfirm_import(client: TestClient) -> None:
    form = _partial(client)
    response = _upload(client, _export(client, form), data={"keeper_review_confirmed": "confirmed"})
    assert response.status_code == 400


def test_two_receipt_sources_are_rejected_and_reference_roundtrip_stays_unverified(client: TestClient) -> None:
    form = _partial(client)
    content = json.loads(_export(client, form))
    receipt = StandardInvestigatorRoll(dice=tuple([1] * 24)).model_dump_json()
    content["fields"].update(standard_roll_receipt=receipt, external_roll_reference=receipt)
    assert _upload(client, json.dumps(content).encode()).status_code == 400
    content["fields"].pop("standard_roll_receipt")
    response = _upload(client, json.dumps(content).encode())
    assert response.status_code == 200
    assert _input(response.text, "external_roll_reference") == receipt
    assert _input(response.text, "standard_roll_receipt") == ""
