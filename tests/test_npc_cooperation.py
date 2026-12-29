from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.npc_agenda import next_searches
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.test_authored_npc_investigation import payload, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fields, _fix_roll, _post, _start
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_dispatch import dispatch
from tests.test_npc_investigation_breaks import other
from tests.test_original_scenario_authoring import create, form_payload


def paired() -> ScenarioAuthoringDraft:
    raw = payload()
    raw["npcs"].append(dict(raw["npcs"][0], key=2, name="方舟", role="夜班钟表匠"))
    pair = raw["npc_investigation_plans"][1]
    pair.update(partner=2, assignment="一人对表，一人读暗记。", midway_message="请找第二块表。")
    raw["npc_investigation_plans"] = [
        pair, dict(pair, key=6, npc=2, partner=None, title="钟表匠拆表", assignment="拆开表壳。"),
    ]
    return ScenarioAuthoringDraft.model_validate(raw)


def begin(client: TestClient, count: int = 2) -> SessionState:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(paired()))
    client.get(f"/app/sessions/{sid}/keeper")
    current = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    assert clock(client, sid).status_code == 201
    return state(client, sid)


def move(client: TestClient, sid: str, scene: int, *, person: int = 1) -> SessionState:
    before = state(client, sid)
    npc = before.scenario.npcs[person].npc_id
    response = client.post(f"/sessions/{sid}/keeper/npcs/{npc}/location", json={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "target_scene_id": before.scenario.scenes[scene].scene_id, "reason": "交班换岗。", "relocation_confirmed": True,
    })
    assert response.status_code == 201, response.text
    return state(client, sid)


def test_author_can_pair_two_people_and_keep_legacy_solo_format(client: TestClient) -> None:
    draft = paired()
    module = draft.compile("e" * 32)
    assert module.npc_investigation_plans[0].partner_id == module.npcs[1].npc_id
    assert "partner_id" not in module.npc_investigation_plans[1].model_dump()
    assert export_authored_draft(module) == draft
    uploaded = client.post("/app/scenarios/import", files={
        "scenario_file": ("pair.json", draft.model_dump_json().encode(), "application/json"),
    })
    assert "双人查访 · 方舟协作" in uploaded.text
    values = EditorForm(uploaded.text).values
    assert values["search_8_partner"] == "2" and parse_draft(values) == draft
    saved = client.post("/app/scenarios/workcopies/save", data=values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    for value in ("1", "8", "1.0"):
        with pytest.raises(ValueError):
            parse_draft({**values, "search_8_partner": value})


def test_dispatch_never_books_a_partner_twice_or_reveals_their_role(client: TestClient) -> None:
    current = begin(client, 4)
    sid = current.session_id
    pair, solo = current.scenario.npc_investigation_plans
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "让老陈和方舟一起出发" in page and "都在场，愿意一起查访" in page
    assert dispatch(client, current, solo.plan_id, pair.plan_id).status_code == 400
    assert start(client, current, confirmed="false").status_code == 400
    assert start(client, current, partner_id=solo.npc_id).status_code == 400
    assert _start(client, current, npc_id=solo.npc_id, assignment=pair.assignment, clue_id="").status_code == 400
    assert state(client, sid) == current
    assert dispatch(client, current, pair.plan_id).status_code == 303
    assert dispatch(client, current, solo.plan_id).status_code == 409
    active = state(client, sid)
    assert set(active.active_npc_searches) == set(pair.npc_ids)
    assert not next_searches(active)
    assert _start(client, active, npc_id=solo.npc_id, clue_id="").status_code == 400
    assert start(client, active, 1).status_code == 400
    assert state(client, sid) == active
    service = client.app.state.session_service
    pages = [service.export_readable_session_record(sid).model_dump_json()]
    for actor in active.participants:
        pages.append(service.get_session_view(sid, viewer_role=ViewerRole.INVESTIGATOR, viewer_id=actor.actor_id).model_dump_json())
        pages.append(client.get(f"/app/sessions/{sid}/investigator/{actor.actor_id}").text)
    for text in pages:
        assert all(token not in text for token in ("协作人：方舟", pair.plan_id, pair.assignment, active.npc_investigations[0].task_id))
    assert _post(client, active, "cancel", reason="两人意见不一，各自调查。").status_code == 303
    assert start(client, state(client, sid), 1).status_code == 303


@pytest.mark.parametrize("person", [0, 1])
def test_either_departure_pauses_across_midnight_and_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, person: int,
) -> None:
    current = begin(client)
    sid = current.session_id
    calls = _fix_roll(monkeypatch)
    assert start(client, current).status_code == 303
    _advance(client, sid, 6)
    paused = move(client, sid, 1, person=person)
    assert not paused.active_npc_searches
    assert paused.npc_investigations[0].status == "suspended"
    assert _post(client, paused, "resume").status_code == 400
    _advance(client, sid, 60)
    with TestClient(create_app(client.app.state.settings)) as reopened:
        held = state(reopened, sid)
        assert held.npc_investigations[0].worked_minutes(66) == 6
        assert _post(reopened, held, "roll").status_code == 400
        back = move(reopened, sid, 0, person=person)
        assert start(reopened, back, 1).status_code == 303
        busy = state(reopened, sid)
        assert _post(reopened, busy, "resume").status_code == 400
        assert other(reopened, busy, "cancel", reason="优先对表。").status_code == 303
        ready = state(reopened, sid)
        assert "两位同伴都回到" in reopened.get(f"/app/sessions/{sid}/keeper").text
        assert _post(reopened, ready, "resume").status_code == 303
        assert _post(reopened, ready, "resume").status_code == 409
        _advance(reopened, sid, 3)
        assert _post(reopened, state(reopened, sid), "roll").status_code == 400
        _advance(reopened, sid, 1)
        assert not calls
        assert _post(reopened, state(reopened, sid), "roll").status_code == 303
        rolled = state(reopened, sid)
        assert not rolled.active_npc_searches and calls == [50]
        assert rolled.npc_investigations[0].due_elapsed == 70


def test_competing_assignments_only_reserve_once(client: TestClient) -> None:
    current = begin(client, 1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda i: start(client, current, i).status_code, (0, 1)))
    assert sorted(results) == [303, 409]
    saved = state(client, current.session_id)
    assert len(saved.npc_investigations) == 1 and saved.scenario.npcs[1].npc_id in saved.active_npc_searches


def test_restored_pair_needs_original_private_departure(client: TestClient) -> None:
    current = begin(client, 3)
    assert start(client, current).status_code == 303
    active = state(client, current.session_id)
    for change in ("start", "spec", "audience", "time", "duplicate", "strip"):
        raw = active.model_dump(mode="json")
        event = raw["timeline"][-1]
        if change == "start":
            event["structured_payload"].pop("partner_id")
        if change in {"spec", "strip"}:
            raw["npc_investigations"][0].pop("partner_id")
        if change == "strip":
            raw["scenario"]["npc_investigation_plans"][0].pop("partner_id")
        if change == "audience":
            event["visible_to"] = ["investigator-1"]
        if change == "time":
            event["recorded_world_time"]["minute_of_day"] -= 1
        if change == "duplicate":
            raw["timeline"].append(event)
        with pytest.raises(ValidationError):
            SessionState.model_validate(raw)
