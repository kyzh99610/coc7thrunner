from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.web_timed_plot import event_recorded_time_label
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.game_calendar import calendar_day_one, game_calendar_date
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.world_time import RecordedWorldTime
from tests.test_authored_npc_schedule import state
from tests.test_authored_opening_time import activate, clock_form, keeper_url
from tests.test_keeper_next_timed_plot import jump
from tests.test_keeper_timed_plot import event_path, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form


FIRST = "当晚仅在场者听到街头广播。"
SECOND = "午夜过后，灯牌重新亮了。"
SECRET = "此时谁在幕后挪动了指针"


def calendar_draft() -> ScenarioAuthoringDraft:
    source = draft_payload()
    source["endings"][0].pop("required_clues")
    return ScenarioAuthoringDraft.model_validate({
        **source, "suggested_opening_date": "1984-02-29", "suggested_opening_time": "23:55",
        "timed_plot": [
            {"key": 1, "scene": 1, "game_day": 1, "hour": 23, "minute": 55, "title": "夜晚事件", "keeper_note": SECRET},
            {"key": 2, "scene": 1, "game_day": 2, "hour": 0, "minute": 5, "title": "跨日事件", "keeper_note": SECRET},
        ],
    })


@pytest.mark.parametrize("date_value", [19840826, True, "1900-02-29", "1983-4-26", "0000-01-01", "1984-13-01", "1984-06-31"])
def test_calendar_requires_a_real_iso_date(date_value: object) -> None:
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate({**draft_payload(), "suggested_opening_date": date_value})


def test_ordinal_arithmetic_and_legacy_serialization() -> None:
    assert calendar_day_one("1984-03-01", 2) == "1984-02-29"
    assert game_calendar_date("1999-12-31", 2) == "2000-01-01"
    assert game_calendar_date("9999-12-31", 2) is None
    with pytest.raises(ValueError, match="无法对应"):
        calendar_day_one("0001-01-01", 2)
    assert "calendar_day_one" not in WorldTimeState().model_dump(mode="json")
    assert RecordedWorldTime(game_day=1, minute_of_day=0).model_dump() == {"game_day": 1, "minute_of_day": 0}
    assert "suggested_opening_date" not in ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump()


def test_date_suggestion_round_trip_is_not_a_runtime_date(client: TestClient) -> None:
    draft = calendar_draft()
    assert parse_draft(draft_form_values(draft)) == draft
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("calendar.json", draft.portable_json())})
    assert imported.status_code == 200 and "剧本建议开场日期：1984-02-29" in imported.text
    assert "1984-03-01 · 第 2 日 00:05" in imported.text
    fields = EditorForm(imported.text).values
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    key = EditorForm(saved.text).values["workcopy_id"]
    base = f"/app/scenarios/workcopies/{key}"
    assert EditorForm(client.get(base).text).values["suggested_opening_date"] == "1984-02-29"
    assert client.get(base + "/export").json()["fields"]["suggested_opening_date"] == "1984-02-29"
    bad = client.post("/app/scenarios/preview", data=fields | {"suggested_opening_date": "1983-02-29"})
    assert bad.status_code == 400 and "请填写实际存在的公历日期" in bad.text
    assert client.app.state.session_service.repository.list_sessions() == []


@pytest.mark.parametrize("initial_date,anchor_afterward", [("1984-02-29", False), ("", True)])
def test_confirmed_calendar_crosses_midnight_without_publishing_or_changing_old_records(
    client: TestClient, initial_date: str, anchor_afterward: bool,
) -> None:
    draft = calendar_draft()
    sid = create(client, form_payload() | draft_form_values(draft))
    kpath = keeper_url(sid)
    activate(client, sid)
    fields = clock_form(client, sid)
    assert fields["calendar_date"] == "1984-02-29"
    initial = state(client, sid)
    assert initial.canonical_state.world_time_state.calendar_day_one is None
    public = client.app.state.session_service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    assert "1984-02-29" not in public.model_dump_json() and SECRET not in public.model_dump_json()
    assert client.post(kpath + "/world-time/initialize", data=fields | {"calendar_date": "1983-02-29"},
                       follow_redirects=False).status_code == 400
    assert state(client, sid) == initial
    assert client.post(kpath + "/world-time/initialize", data=fields | {"calendar_date": initial_date,
                       "time_position_confirmed": "true"}, follow_redirects=False).status_code == 303
    start = state(client, sid)

    def publish(index: int, text: str) -> RecordedWorldTime:
        current = state(client, sid)
        response = client.post(event_path(current, index), json=request_data(current, text=text))
        assert response.status_code == 201, response.text
        recorded = next(item for item in state(client, sid).timeline if item.text == text).recorded_world_time
        assert recorded is not None
        return recorded

    initial_publication = publish(0, FIRST)
    assert initial_publication.calendar_date == (initial_date or None)
    if anchor_afterward:
        previous = state(client, sid)
        endpoint = kpath + "/world-time/calendar"
        info = {"operator_id": previous.keeper_id, "expected_state_version": previous.state_version,
                "calendar_date": "1984-02-29", "calendar_anchor_confirmed": "true"}
        assert client.post(endpoint, data=info | {"operator_id": "investigator-1"}, follow_redirects=False).status_code == 403
        assert client.post(endpoint, data=info | {"calendar_anchor_confirmed": "false"}, follow_redirects=False).status_code == 400
        assert state(client, sid) == previous
        assert client.post(endpoint, data=info, follow_redirects=False).status_code == 303
        anchored = state(client, sid)
        assert anchored.canonical_state.world_time_state == previous.canonical_state.world_time_state.model_copy(
            update={"calendar_day_one": "1984-02-29"},
        )
        assert anchored.timed_plot == previous.timed_plot and anchored.character_states == previous.character_states
        for version in (previous.state_version, anchored.state_version):
            assert client.post(endpoint, data=info | {"expected_state_version": version}, follow_redirects=False).status_code == 409
        assert state(client, sid) == anchored

    now = state(client, sid)
    assert "1984-03-01 · 第 2 日 00:05" in client.get(kpath).text
    assert jump(client, sid).status_code == 303
    midnight = state(client, sid)
    clock = midnight.canonical_state.world_time_state
    assert (clock.game_day, clock.minute_of_day, clock.elapsed_minutes_total) == (2, 5, 10)
    assert midnight.timed_plot == now.timed_plot
    assert midnight.scenario == start.scenario
    assert midnight.investigator_scenes == start.investigator_scenes
    assert "1984-03-01 · 第 2 日 00:05" in client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert SECOND not in client.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text
    assert publish(1, SECOND).calendar_date == "1984-03-01"
    end = state(client, sid)
    assert next(row.recorded_world_time for row in end.timeline if row.text == FIRST) == initial_publication
    assert ("1984-02-29" in event_recorded_time_label(initial_publication, "")) is not anchor_afterward
    recap = client.get(f"/app/sessions/{sid}/investigator/investigator-1/recap")
    assert "1984-03-01 · 第 2 日 00:05" in recap.text and SECRET not in recap.text


def test_follow_up_keeps_confirmed_date_instead_of_new_draft_suggestion(client: TestClient) -> None:
    sid = create(client, form_payload() | draft_form_values(calendar_draft()))
    activate(client, sid)
    before = state(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version, "game_day": 2, "hour": 14,
        "minute": 0, "reason": "确认本案实际开场日期。", "calendar_date": "1984-12-31", "time_position_confirmed": True,
    })
    assert response.status_code == 201, response.text
    started = state(client, sid)
    assert started.canonical_state.world_time_state.calendar_day_one == "1984-12-30"
    resolved = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": before.keeper_id, "expected_state_version": started.state_version,
        "conclusion_id": started.scenario.conclusions[0].conclusion_id,
        "public_epilogue": "调查完毕， Keeper 与玩家确认收场。", "resolution_confirmed": True,
    })
    assert resolved.status_code == 201, resolved.text
    parent = state(client, sid)
    child = _create_follow_up(client, sid, _form(client, sid) | {"suggested_opening_date": "2026-08-12"})
    followed = state(client, child)
    assert followed.campaign_world_memory_history[-1].calendar_day_one == "1984-12-30"
    assert followed.canonical_state.world_time_state.calendar_day_one == "1984-12-30"
    assert "1984-12-31 · 第 2 日 14:00" in client.get(keeper_url(child)).text
    assert state(client, sid) == parent
