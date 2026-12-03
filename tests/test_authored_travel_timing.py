from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.timed_plot import TimedPlotEntry
from coc_runner.domain.travel_timing import forecast_travel_arrival, parallel_travel_minutes
from tests.test_authored_opening_time import activate, clock_form, keeper_url
from tests.test_fog_harbor_opening_routes import _move
from tests.test_investigator_travel_request import choose, group_confirm, state, view
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload


FIRST_ROUTE = {"origin_scene": 1, "destination_scene": 3, "estimated_minutes": 18}
SECOND_ROUTE = {"origin_scene": 2, "destination_scene": 3, "estimated_minutes": 40}
SECRET = "这一刻柜员会把纸条藏起来"


def timed_draft(*, second_route: bool = True) -> ScenarioAuthoringDraft:
    form = draft_payload()
    for row in form["scenes"]:
        row.update(entry_policy="open", known_at_start=True)
    form["scenes"].append({"key": 4, "title": "仍未介绍的隐蔽栈道", "summary": "水声盖住了脚步。",
                           "objective": "绕去现场", "entry_policy": "keeper"})
    return ScenarioAuthoringDraft.model_validate({
        **form, "suggested_opening_time": "23:40", "suggested_opening_date": "1983-08-26",
        "travel_estimates": [FIRST_ROUTE, *([SECOND_ROUTE] if second_route else []),
                             {"origin_scene": 1, "destination_scene": 4, "estimated_minutes": 19}],
        "timed_plot": [{"key": 1, "scene": None, "game_day": 2, "hour": 0, "minute": 10,
                        "title": "午夜船讯", "keeper_note": SECRET}],
    })


@pytest.mark.parametrize("rows", [
    [FIRST_ROUTE, FIRST_ROUTE | {"estimated_minutes": 17}],
    [FIRST_ROUTE | {"destination_scene": 1}], [FIRST_ROUTE | {"origin_scene": 11}],
    [FIRST_ROUTE | {"estimated_minutes": True}], [FIRST_ROUTE | {"estimated_minutes": "40"}],
    [FIRST_ROUTE | {"estimated_minutes": 0}], [FIRST_ROUTE | {"estimated_minutes": 1441}],
])
def test_invalid_and_ambiguous_route_estimates_rejected(rows: list[dict[str, object]]) -> None:
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(draft_payload() | {"travel_estimates": rows})


def test_round_trip_directionality_and_legacy_exports() -> None:
    source = timed_draft()
    values = draft_form_values(source)
    assert values["travel_estimates_text"] == "1,3,18\n2,3,40\n1,4,19"
    assert parse_draft(values | {"travel_estimates_text": "1，3，18\r\n2,3,40\r\n1,4,19"}) == source
    assert export_authored_draft(source.compile("a" * 32)) == source
    assert "travel_estimates" not in ScenarioAuthoringDraft.model_validate(draft_payload()).portable_json()
    assert parse_draft(values | {"travel_estimates_text": "1,3,18\n3,1,9"}).travel_estimates[1].estimated_minutes == 9
    with pytest.raises(ValueError, match="第 1 行"):
        parse_draft(values | {"travel_estimates_text": "1 → 3: 18"})


def test_distinct_departures_are_not_summed_and_pending_events_at_arrival_count() -> None:
    before = WorldTimeState(clock_configured=True, game_day=1, minute_of_day=1420)
    rows = [TimedPlotEntry(plan_id=f"event.{minute}", game_day=2, minute_of_day=minute,
                          title="测试", keeper_note=SECRET, scene_id=None,
                          **({"status": "skipped", "resolution_event_id": "skip"} if minute == 5 else {}))
            for minute in (5, 15, 20, 21)]
    arrived = forecast_travel_arrival(before, 40, rows)
    assert arrived is not None and (arrived.game_day, arrived.minute_of_day, arrived.pending_before_arrival) == (2, 20, 2)
    assert parallel_travel_minutes((18, 40, 18)) == 40
    assert parallel_travel_minutes((18, None)) is None
    assert parallel_travel_minutes(()) is None
    assert forecast_travel_arrival(WorldTimeState(), 18, rows) is None
    assert before.minute_of_day == 1420 and rows[-1].status == "pending"


def test_imported_editor_preview_workcopy_and_invalid_atomicity(client: TestClient) -> None:
    draft = timed_draft()
    response = client.post("/app/scenarios/import", files={"scenario_file": ("travel.json", draft.portable_json())})
    assert response.status_code == 200 and "路程参考 · 仅 Keeper" in response.text
    assert "渡口候船厅 → 堤岸灯塔：预计 18 分钟" in response.text
    form = EditorForm(response.text).values
    saved = client.post("/app/scenarios/workcopies/save", data=form)
    assert saved.status_code == 200
    copy = EditorForm(saved.text).values["workcopy_id"]
    backup = client.get(f"/app/scenarios/workcopies/{copy}/export")
    assert backup.json()["fields"]["travel_estimates_text"] == form["travel_estimates_text"]
    exported = client.post("/app/scenarios/export", data=form)
    assert exported.status_code == 200 and ScenarioAuthoringDraft.model_validate(exported.json()) == draft
    bad = client.post("/app/scenarios/create", data=form_payload() | form | {
        "authoring_confirmed": "true", "travel_estimates_text": "1,3,20\n1,3,30",
    })
    assert bad.status_code == 400 and "不能填写两次" in bad.text
    assert client.app.state.session_service.repository.list_sessions() == []


@pytest.mark.parametrize("second_route", [True, False])
def test_keeper_plans_regroup_without_moving_people_advancing_time_or_revealing_routes(
    client: TestClient, second_route: bool,
) -> None:
    sid = create(client, form_payload(count=4) | draft_form_values(timed_draft(second_route=second_route)))
    activate(client, sid)
    kpath = keeper_url(sid)
    form = clock_form(client, sid) | {"time_position_confirmed": "true"}
    assert client.post(kpath + "/world-time/initialize", data=form, follow_redirects=False).status_code == 303
    initial = state(client, sid)
    place = initial.scenario.scenes[2].scene_id
    hidden = initial.scenario.scenes[3].scene_id
    assert _move(client, sid, initial.keeper_id, ["investigator-2"], initial.scenario.scenes[1].scene_id).status_code == 303
    assert choose(client, state(client, sid), travel_destination_scene_id=hidden).status_code == 400
    for seat in (1, 2, 3):
        assert choose(client, state(client, sid), actor=f"investigator-{seat}", travel_destination_scene_id=place,
                      action_text=f"我愿意去灯塔会合；这是第 {seat} 席的私下请求。").status_code == 303
    pending = state(client, sid)
    keeper = client.get(kpath)
    assert keeper.status_code == 200 and "1983-08-26 · 第 1 日 23:58 抵达" in keeper.text
    regroup = keeper.text.split("分头抵达会合：堤岸灯塔", 1)[1].split("</details>", 1)[0]
    if second_route:
        assert "预计 40 分钟，1983-08-27 · 第 2 日 00:20 抵达" in regroup
        assert "抵达前有 1 条固定事件待核对" in regroup and "预计 58 分钟" not in regroup
    else:
        assert "不推算全部会合时间" in regroup and "00:20" not in regroup
    assert state(client, sid) == pending
    for seat in range(1, 5):
        actor = f"investigator-{seat}"
        payload = view(client, sid, actor)
        html = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        for secret in (SECRET, "travel_estimates", "仍未介绍的隐蔽栈道", "预计 40 分钟", "00:20"):
            assert secret not in payload and secret not in html
    by_actor = {a.actor_id: a for a in inspect_player_turn(pending).source_actions}
    selected = [by_actor[actor].action_id for actor in ("investigator-1", "investigator-2")]
    assert group_confirm(client, pending, selected, arrival_mode="regroup").status_code == 303
    after = state(client, sid)
    assert after.canonical_state.world_time_state == pending.canonical_state.world_time_state
    assert after.timed_plot == pending.timed_plot and after.scenario == pending.scenario
    assert [a.actor_id for a in inspect_player_turn(after).source_actions] == ["investigator-3"]
    assert [investigator_scene(after, actor).scene_id == place for actor in by_actor] == [True, True, False]
