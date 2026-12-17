from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.application import npc_investigation
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.dice import D100Roll, roll_d100
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_investigation import HOLD, payload, prepared_path, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fields, _introduce, _post, _start
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_investigation_promises import promise
from tests.test_original_scenario_authoring import create, form_payload


def routes() -> ScenarioAuthoringDraft:
    data = payload()
    first = data["npc_investigation_plans"][1]
    first.update(skill_value=65, difficulty="hard", dice_modifier=0)
    data["npc_investigation_plans"] = [
        dict(first, key=4, title="辨认维修人", assignment="按钟背签名去找维修人。", previous_search=8, after_result="met"),
        first,
        dict(first, key=6, title="另查售票底单", assignment="向售票员核对交接班的底单。", duration_minutes=25,
             previous_search=8, after_result="missed"),
        dict(first, key=7, title="询问值班员", assignment="请值班员辨认笔迹。", requires_witnessed_promise=True,
             previous_search=6, after_result="either"),
    ]
    return ScenarioAuthoringDraft.model_validate(data)


def open_case(client: TestClient) -> str:
    sid = create(client, form_payload(count=2) | draft_form_values(routes()))
    current = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    return sid


def fixed_total(monkeypatch: pytest.MonkeyPatch, total: int) -> list[int]:
    calls: list[int] = []

    def roll(target: int, *, bonus_dice: int, penalty_dice: int) -> D100Roll:
        calls.append(target)
        for seed in range(1000):
            result = roll_d100(target, seed=seed, bonus_dice=bonus_dice, penalty_dice=penalty_dice)
            if result.total == total:
                return result
        raise AssertionError("seeded roll missing")

    monkeypatch.setattr(npc_investigation, "roll_d100", roll)
    return calls


def settle_first(client: TestClient, sid: str) -> SessionState:
    assert start(client, state(client, sid), 1).status_code == 303
    _advance(client, sid, minutes=10)
    assert _post(client, state(client, sid), "roll").status_code == 303
    return state(client, sid)


def test_authoring_forward_references_survive_portable_and_incomplete_drafts(client: TestClient) -> None:
    draft = routes()
    assert export_authored_draft(draft.compile("a" * 32)) == draft
    assert "previous_search" not in draft.npc_investigation_plans[1].model_dump()
    uploaded = client.post("/app/scenarios/import", files={
        "scenario_file": ("routes.json", draft.model_dump_json().encode(), "application/json"),
    })
    fields = EditorForm(uploaded.text).values
    assert parse_draft(fields) == draft
    preview = client.post("/app/scenarios/preview", data=fields)
    assert preview.status_code == 200 and "接续「核对候船厅时刻」" in preview.text
    assert "未达到难度后" in preview.text and "检定结算后，不限成败" in preview.text
    fields["search_4_after_result"] = ""
    assert client.post("/app/scenarios/preview", data=fields).status_code == 400
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        opened = resumed.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        restored = EditorForm(opened.text).values
        assert restored["search_4_previous_search"] == "8" and not restored["search_4_after_result"]
        assert parse_draft(restored | {"search_4_after_result": "met"}) == draft


@pytest.mark.parametrize("previous, result", [(4, "missed"), (7, "met"), (8, "met"), (3, "either"),
                                              (None, "missed"), (4, None), (4, "unknown"), (True, "met")])
def test_invalid_dependencies_cannot_enter_module(previous: int | None, result: str | None) -> None:
    data = routes().model_dump()
    data["npc_investigation_plans"][1].update(previous_search=previous, after_result=result)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_cannot_use_another_npc_as_prerequisite() -> None:
    data = routes().model_dump()
    data["npcs"].append(dict(data["npcs"][0], key=2, name="售票员"))
    data["npc_investigation_plans"][0]["npc"] = 2
    with pytest.raises(ValidationError, match="同一位 NPC"):
        ScenarioAuthoringDraft.model_validate(data)


def test_cancel_is_not_failure_and_improvised_task_cannot_bypass_route(client: TestClient) -> None:
    sid = open_case(client)
    fresh = state(client, sid)
    alternate = fresh.scenario.npc_investigation_plans[2]
    assert start(client, fresh, 2).status_code == 400
    rejected = _start(client, fresh, assignment="  ".join(alternate.assignment), clue_id="")
    assert rejected.status_code == 400 and "前置查访条件" in rejected.text
    assert state(client, sid) == fresh
    assert start(client, fresh, 1).status_code == 303
    _advance(client, sid, minutes=10)
    due = state(client, sid)
    assert start(client, due, 2).status_code == 400
    assert _post(client, due, "cancel", reason="任务取消，另找线索。").status_code == 303
    cancelled = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "上一项已取消，不算检定失败" in page
    assert "本路线不适用" in page
    for index in (0, 2, 3):
        assert prepared_path(cancelled, index) not in page
        assert start(client, cancelled, index).status_code == 400
    assert state(client, sid) == cancelled


@pytest.mark.parametrize("total, allowed, blocked", [(32, 0, 2), (40, 2, 0), (100, 2, 0)])
def test_actual_difficulty_governs_private_next_step(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, allowed: int, blocked: int,
) -> None:
    calls = fixed_total(monkeypatch, total)
    sid = open_case(client)
    stale = state(client, sid)
    rolled = settle_first(client, sid)
    plans = rolled.scenario.npc_investigation_plans
    first, = rolled.npc_investigations
    assert first.status == "rolled" and first.succeeded == (total <= 32)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert prepared_path(rolled, allowed) in page and prepared_path(rolled, blocked) not in page
    assert f'href="#npc-plan-{plans[allowed].plan_id}"' in page
    assert f'href="#npc-plan-{plans[blocked].plan_id}"' not in page
    assert ("本路线不适用" in page) == (blocked == 2)
    assert start(client, stale, allowed).status_code in (400, 409)
    assert start(client, rolled, blocked).status_code == 400
    assert state(client, sid) == rolled
    if total == 100:
        assert _post(client, rolled, "withhold", reason=HOLD).status_code == 303
    current = state(client, sid)
    assert start(client, current, allowed).status_code == 303
    assert start(client, current, allowed).status_code in (400, 409)
    registered = state(client, sid)
    assert len(registered.npc_investigations) == 2 and calls == [65]
    assert registered.canonical_state == rolled.canonical_state
    assert registered.progress_state == rolled.progress_state
    service = client.app.state.session_service
    outputs = [service.export_readable_session_record(sid).model_dump_json()]
    for actor in ("investigator-1", "investigator-2"):
        outputs.append(service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json())
        recap = client.get(f"/app/sessions/{sid}/investigator/{actor}/recap")
        assert recap.status_code == 200
        outputs.append(recap.text)
    for output in outputs:
        assert all(plan.title not in output and plan.assignment not in output and plan.plan_id not in output for plan in plans)
        assert first.task_id not in output and "roll_total" not in output and HOLD not in output


def test_second_check_survives_midnight_and_third_needs_promise(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fixed_total(monkeypatch, 40)
    sid = open_case(client)
    rolled = settle_first(client, sid)
    assert _post(client, rolled, "report", narration="挂钟上的名字磨掉了。", delivery="in_person",
                 **{"recipient__investigator-1": "true"}).status_code == 303
    assert start(client, state(client, sid), 2).status_code == 303
    pending = state(client, sid)
    second = pending.npc_investigations[1]
    assert (second.due_day, second.due_minute) == (6, 5)
    path = f"/app/sessions/{sid}/keeper/npc-investigation/{second.task_id}/roll"
    assert client.post(path, data=_fields(pending)).status_code == 400
    _advance(client, sid, minutes=25)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        due = state(resumed, sid)
        assert start(resumed, due, 3).status_code == 400
        assert resumed.post(path, data=_fields(due), follow_redirects=False).status_code == 303
        resolved = state(resumed, sid)
        assert start(resumed, resolved, 3).status_code == 400
        assert promise(resumed, resolved, 3).status_code == 303
        assert start(resumed, state(resumed, sid), 3).status_code == 303
        assert len(state(resumed, sid).npc_investigations) == 3 and calls == [65, 65]


def test_restored_routes_need_prior_private_roll_in_order(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_total(monkeypatch, 40)
    sid = open_case(client)
    assert start(client, settle_first(client, sid), 2).status_code == 303
    current = state(client, sid)
    assert SessionState.model_validate_json(current.model_dump_json()) == current
    save = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, fields = restore_form(client, sid, "autosave", save.snapshot_id)
    restored = client.post(path, data=fields | {"expected_snapshot_version": str(save.version)}, follow_redirects=False)
    assert restored.status_code == 303
    copy_id = restored.headers["location"].split("/")[3]
    assert copy_id != sid and state(client, copy_id).npc_investigations == current.npc_investigations
    for key in ("task_id", "source_plan_id", "roll_total"):
        data = current.model_dump(mode="json")
        event = next(item for item in data["timeline"] if item["event_id"] == current.npc_investigations[0].resolution_event_id)
        event["structured_payload"].pop(key)
        with pytest.raises(ValidationError, match="私有检定记录"):
            SessionState.model_validate(data)
    data = current.model_dump(mode="json")
    data["npc_investigations"].reverse()
    with pytest.raises(ValidationError, match="前置查访"):
        SessionState.model_validate(data)
    data = current.model_dump(mode="json")
    data["npc_investigations"][1]["start_elapsed"] = 9
    with pytest.raises(ValidationError, match="不能早于"):
        SessionState.model_validate(data)
