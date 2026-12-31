from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.domain.models import ViewerRole
from tests.helpers import start_authored, story
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _completed_source, _counts, _create_follow_up, _form, _prefix


def _setup(count: int = 1) -> dict[str, str]:
    form = form_payload(count=count)
    form.update(campaign_settings_version="1", campaign_era="1980s", financial_reference="modern",
                campaign_era_review_confirmed="true", starting_inventory_confirmed="true")
    for number in range(1, count + 1):
        form[f"investigator_{number}_inventory"] = f"第{number}人的手电\r\n\r\n第{number}人的记录本"
    return form


@pytest.mark.parametrize(("hint", "era", "finances"), [
    (None, "1980s", "modern"), ("modern", "modern", "modern"), ("1920s", "1920s", "1920s")])
def test_a_new_campaign_follows_the_scenarios_own_era(client: TestClient, hint: str | None, era: str, finances: str) -> None:
    form = form_payload(count=1)
    form["suggested_campaign_era"] = hint or ""
    settings = client.app.state.session_service.repository.get(create(client, form)).campaign_settings
    assert (settings.era.value, settings.financial_reference.value) == (era, finances)


def test_reviewed_era_overrides_suggestion_without_rewriting_it(client: TestClient) -> None:
    form = _setup() | {"suggested_campaign_era": "modern", "campaign_era": "1920s", "financial_reference": "1920s"}
    sid = create(client, form)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    assert state.campaign_settings.era.value == "1920s"
    assert state.campaign_settings.financial_reference.value == "1920s"
    public = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    assert "suggested_campaign_era" not in public.model_dump_json()
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export").json()
    assert exported["suggested_campaign_era"] == "modern"
    assert "campaign_era" not in exported and "financial_reference" not in exported


@pytest.mark.parametrize("format", ["coc-original-scenario/v1", "coc-scenario-workcopy/v1"])
def test_import_rejects_unknown_suggested_era(client: TestClient, format: str) -> None:
    payload = ({**draft_payload(), "suggested_campaign_era": "future"} if format == "coc-original-scenario/v1"
               else {"format": format, "fields": {"suggested_campaign_era": "future"}})
    before = _counts(client)
    response = client.post("/app/scenarios/import", files={
        "scenario_file": ("scenario.json", json.dumps(payload).encode(), "application/json"),
    })
    assert response.status_code == 400
    assert _counts(client) == before


def test_preview_preserves_setup_without_requiring_party_or_granting_gear(client: TestClient) -> None:
    form = _setup(0) | {"investigator_3_inventory": "待确认物品", "starting_inventory_confirmed": "",
                        "financial_reference": "", "campaign_era_review_confirmed": ""}
    before = _counts(client)
    result = client.post("/app/scenarios/preview", data=story(form))
    assert result.status_code == 200
    assert _counts(client) == before


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_original_start_keeps_gear_owner_and_public_campaign_context(client: TestClient, count: int) -> None:
    form = _setup(count)
    sid = create(client, form)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert before.campaign_settings.era.value == "1980s"
    assert before.campaign_settings.financial_reference.value == "modern"
    for number in range(1, count + 1):
        role = f"investigator-{number}"
        expected = [f"第{number}人的手电", f"第{number}人的记录本"]
        assert before.character_states[role].inventory == expected
        assert before.participants[number - 1].starting_inventory == expected
        view = service.get_session_view(sid, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert "隐藏真相标记" not in view
        assert expected[0] in view
        for other in range(1, count + 1):
            if other != number:
                assert f"第{other}人的手电" not in view
    assert create(client, form) == sid
    assert service.repository.get(sid) == before
    changed = form | {"investigator_1_inventory": "另一件物品"}
    assert start_authored(client, changed).status_code == 409
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("era,reference", [("1920s", "1920s"), ("modern", "modern")])
def test_original_start_accepts_explicit_nondefault_era(client: TestClient, era: str, reference: str) -> None:
    sid = create(client, _setup() | {"campaign_era": era, "financial_reference": reference})
    settings = client.app.state.session_service.repository.get(sid).campaign_settings
    assert settings.era.value == era and settings.financial_reference.value == reference


def test_empty_seats_do_not_shift_starting_inventory_ownership(client: TestClient) -> None:
    form = _setup(0) | {"investigator_3_name": "第三席", "investigator_3_inventory": "第三席的相机"}
    sid = create(client, form)
    state = client.app.state.session_service.repository.get(sid)
    assert len(state.participants) == 1 and state.participants[0].display_name == "第三席"
    assert state.character_states["investigator-1"].inventory == ["第三席的相机"]


@pytest.mark.parametrize("change", [
    {"starting_inventory_confirmed": ""},
    {"investigator_1_inventory": "手电\n手电"},
    {"investigator_1_inventory": "X" * 121},
    {"investigator_1_inventory": "含\x01控制字符"},
    {"investigator_1_inventory": "\n".join(str(i) for i in range(61))},
    {"investigator_1_source_id": "imported-card"},
    {"investigator_4_inventory": "空席不能领走的物品"},
    {"campaign_era_review_confirmed": ""},
    {"financial_reference": ""},
    {"campaign_era": "future"},
    {"campaign_settings_version": "99"},
])
def test_invalid_campaign_setup_keeps_form_and_creates_no_partial_game(client: TestClient, change: dict[str, str]) -> None:
    form = _setup() | change
    counts = _counts(client)
    result = start_authored(client, form)
    assert result.status_code == 400
    assert "末班渡轮的空信封" in result.text
    assert 'name="investigator_1_inventory"' in result.text
    for raw in ("validation error", "input_value=", "errors.pydantic.dev"):
        assert raw not in result.text
    assert _counts(client) == counts


def test_gear_failure_keeps_safe_escaped_text_and_requires_fresh_confirmation(client: TestClient) -> None:
    form = _setup() | {"investigator_1_inventory": '<img src=x onerror="private()">',
                       "starting_inventory_confirmed": ""}
    response = start_authored(client, form)
    assert response.status_code == 400
    assert "&lt;img src=x onerror=" in response.text and '<img src=x onerror="private()">' not in response.text
    assert not client.app.state.session_service.repository.list_session_ids()


def test_scenario_draft_preserves_suggested_but_not_reviewed_era_or_gear(client: TestClient) -> None:
    client.get("/app/scenarios/new")
    form = _setup() | {"workcopy_id": uuid4().hex, "workcopy_revision": "0", "suggested_campaign_era": "modern"}
    counts = _counts(client)
    response = client.post("/app/scenarios/workcopies/save", data=story(form))
    assert response.status_code == 200
    item = client.app.state.scenario_workcopy_service.get(client.cookies.get(WRITER_COOKIE), form["workcopy_id"])
    assert item.content.fields["suggested_campaign_era"] == "modern"
    for field in ("investigator_1_inventory", "campaign_era", "financial_reference",
                  "starting_inventory_confirmed", "campaign_era_review_confirmed"):
        assert field not in item.content.fields
    reopened = client.get(f'/app/scenarios/workcopies/{form["workcopy_id"]}')
    assert reopened.status_code == 200 and "第1人的手电" not in reopened.text
    assert EditorForm(reopened.text).values["suggested_campaign_era"] == "modern"
    backup = client.get(f'/app/scenarios/workcopies/{form["workcopy_id"]}/export')
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("scenario.cocdraft", backup.content, "application/json"),
    })
    assert imported.status_code == 200
    assert EditorForm(imported.text).values["suggested_campaign_era"] == "modern"
    assert _counts(client) == counts


def test_follow_up_editor_cannot_replace_carried_era_or_inventory(client: TestClient) -> None:
    source_id = _completed_source(client)
    service = client.app.state.session_service
    source, counts = service.repository.get(source_id), _counts(client)
    page = client.get(_prefix(source_id))
    assert page.status_code == 200
    assert 'name="campaign_era"' not in page.text and 'name="investigator_1_inventory"' not in page.text
    form = {"title": "续场不覆盖人物", "expected_state_version": str(source.state_version)}
    for field, value in (("campaign_era", "modern"), ("investigator_1_inventory", "不能重发"),
                         ("starting_inventory_confirmed", "true")):
        assert client.post(_prefix(source_id) + "/preview", data=form | {field: value}).status_code == 400
        assert service.repository.get(source_id) == source
        assert _counts(client) == counts


def test_follow_up_exposes_mismatch_but_keeps_campaign_settings(client: TestClient) -> None:
    source_id = _completed_source(client, era="1920s")
    service = client.app.state.session_service
    source, counts = service.repository.get(source_id), _counts(client)
    payload = draft_payload() | {"suggested_campaign_era": "modern"}
    imported = client.post(_prefix(source_id) + "/import", files={
        "scenario_file": ("scenario.json", json.dumps(payload).encode(), "application/json"),
    })
    assert imported.status_code == 200
    assert 'name="campaign_era"' not in imported.text and 'name="financial_reference"' not in imported.text
    assert _counts(client) == counts
    child_id = _create_follow_up(client, source_id, _form(client, source_id) | {"suggested_campaign_era": "modern"})
    child = service.repository.get(child_id)
    assert child.campaign_settings == source.campaign_settings
    assert child.scenario.authoring_source.suggested_campaign_era.value == "modern"
    assert service.repository.get(source_id) == source
