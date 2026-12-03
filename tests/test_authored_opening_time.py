from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from tests.test_authored_npc_schedule import state
from tests.test_keeper_next_timed_plot import jump
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form


PRIVATE = "幕后的报时约定只能留给 Keeper"


def authored() -> ScenarioAuthoringDraft:
    return ScenarioAuthoringDraft.model_validate({
        **draft_payload(), "suggested_opening_time": "20:30",
        "timed_plot": [{"key": 1, "scene": 1, "game_day": 1, "hour": 20, "minute": 50,
                        "title": "夜场的钟声", "keeper_note": PRIVATE}],
    })


def keeper_url(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper"


def clock_form(client: TestClient, sid: str) -> dict[str, str]:
    endpoint = keeper_url(sid) + "/world-time/initialize"
    fragment = client.get(keeper_url(sid)).text.split(f'action="{endpoint}"', 1)[1].split("</form>", 1)[0]
    return EditorForm('<form action="/preview"' + fragment + '</form>').values


def activate(client: TestClient, sid: str) -> None:
    current = state(client, sid)
    response = client.post(keeper_url(sid) + "/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303


def test_round_trip_and_legacy_optional_default() -> None:
    draft = authored()
    assert parse_draft(draft_form_values(draft)) == draft
    assert export_authored_draft(ScenarioScaffold.model_validate_json(draft.compile("a" * 32).model_dump_json())) == draft
    legacy = ScenarioAuthoringDraft.model_validate(draft_payload())
    assert "suggested_opening_time" not in legacy.model_dump(mode="json")
    assert parse_draft(draft_form_values(legacy) | {"suggested_opening_time": " "}) == legacy


@pytest.mark.parametrize("bad", [True, 2030, "24:00", "22:60", "8:30", "20:30:00", "明晚八点"])
def test_opening_time_is_an_optional_24_hour_minute(bad: object) -> None:
    with pytest.raises(ValidationError, match="suggested_opening_time"):
        ScenarioAuthoringDraft.model_validate({**draft_payload(), "suggested_opening_time": bad})


def test_import_private_editor_draft_backup_and_export_preserve_suggestion(client: TestClient) -> None:
    draft = authored()
    expected = draft.model_dump(mode="json")
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("night.json", draft.model_dump_json().encode(), "application/json")})
    assert imported.status_code == 200 and "剧本建议开场时刻：第 1 日 20:30" in imported.text
    fields = EditorForm(imported.text).values
    assert fields["suggested_opening_time"] == "20:30"
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    path = "/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"]
    reopened = client.get(path)
    assert reopened.status_code == 200
    assert EditorForm(reopened.text).values["suggested_opening_time"] == "20:30"
    backup = client.get(path + "/export")
    assert backup.json()["fields"]["suggested_opening_time"] == "20:30"
    exported = client.post("/app/scenarios/export", data=fields)
    assert exported.status_code == 200 and json.loads(exported.content) == expected
    invalid = client.post("/app/scenarios/preview", data=fields | {"suggested_opening_time": "24:00"})
    assert invalid.status_code == 400 and "请填写 24 小时时刻" in invalid.text
    assert client.app.state.session_service.repository.list_sessions() == []


@pytest.mark.parametrize("minute", [30, 35])
def test_keeper_confirms_or_adjusts_night_opening_before_using_timed_event(client: TestClient, minute: int) -> None:
    sid = create(client, form_payload() | draft_form_values(authored()))
    path = keeper_url(sid)
    initial = state(client, sid)
    assert not initial.canonical_state.world_time_state.clock_configured and not initial.timed_plot
    activate(client, sid)
    fields = clock_form(client, sid)
    assert (fields["game_day"], fields["hour"], fields["minute"]) == ("1", "20", "30")
    before = state(client, sid)
    assert not before.canonical_state.world_time_state.clock_configured and not before.timed_plot
    fields.update(minute=str(minute), time_position_confirmed="false")
    assert client.post(path + "/world-time/initialize", data=fields, follow_redirects=False).status_code == 400
    assert state(client, sid) == before
    fields["time_position_confirmed"] = "true"
    assert client.post(path + "/world-time/initialize", data=fields, follow_redirects=False).status_code == 303
    configured = state(client, sid)
    clock = configured.canonical_state.world_time_state
    assert (clock.game_day, clock.minute_of_day, clock.elapsed_minutes_total) == (1, 20 * 60 + minute, 0)
    assert [(entry.game_day, entry.minute_of_day, entry.status) for entry in configured.timed_plot] == [(1, 1250, "pending")]
    assert jump(client, sid).status_code == 303
    arrived = state(client, sid)
    assert arrived.canonical_state.world_time_state.elapsed_minutes_total == 50 - minute
    assert arrived.timed_plot == configured.timed_plot and arrived.current_scene == initial.current_scene
    service = client.app.state.session_service
    for actor in ("investigator-1", "investigator-2"):
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert PRIVATE not in view and "suggested_opening_time" not in view and "夜场的钟声" not in view


def test_continuation_does_not_prefill_a_new_timeline(client: TestClient) -> None:
    parent = _completed_source(client, 2)
    child = _create_follow_up(client, parent, _form(client, parent) | {"suggested_opening_time": "20:30"})
    assert state(client, child).scenario.authoring_source.suggested_opening_time == "20:30"
    activate(client, child)
    assert clock_form(client, child)["hour"] == "8"
    assert not state(client, child).canonical_state.world_time_state.clock_configured
