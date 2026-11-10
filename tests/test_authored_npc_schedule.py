from __future__ import annotations

from typing import Any
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from tests.test_authored_npc_continuity import finish
from tests.test_keeper_npc_schedule import _advance, _cancel, _execute
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.restore_helpers import restore_form
from coc_runner.application.session_autosaves import SessionAutosaveService


PRIVATE = "AUTHORED_SCHEDULE_PRIVATE：复核幕后证人保护路线"


def payload() -> dict[str, Any]:
    result = draft_payload()
    result["npcs"][0]["initial_scene"] = 1
    result["npc_schedule"] = [
        {"key": 4, "npc": 1, "expected_origin_scene": 1, "target_scene": 2,
         "game_day": 2, "hour": 8, "minute": 0, "title": "私有早班交接", "keeper_note": PRIVATE},
        {"key": 9, "npc": 1, "expected_origin_scene": 2, "target_scene": 3,
         "game_day": 3, "hour": 9, "minute": 30, "title": "私有次日复核", "keeper_note": PRIVATE},
    ]
    return result


def state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def setup(client: TestClient, count: int = 4) -> str:
    form = form_payload(count=count) | draft_form_values(ScenarioAuthoringDraft.model_validate(payload()))
    sid = create(client, form)
    current = state(client, sid)
    assert not current.npc_schedule
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text
    return sid


def clock(client: TestClient, sid: str, day: int = 5):
    current = state(client, sid)
    return client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "game_day": day, "hour": 23, "minute": 30, "reason": "Keeper 核对本案开场时刻",
        "time_position_confirmed": True,
    })


def test_template_compile_round_trip_and_empty_legacy_compatibility() -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    assert parse_draft(draft_form_values(draft)) == draft
    for namespace in ("a" * 32, "b" * 32):
        module = ScenarioScaffold.model_validate_json(draft.compile(namespace).model_dump_json())
        assert module.npc_schedule[0].plan_id == f"original.{namespace}.schedule.4"
        assert module.npc_schedule[0].npc_id == module.npcs[0].npc_id
        assert module.npc_schedule[0].expected_origin_scene_id == module.npcs[0].initial_scene_id
        assert module.authoring_source == draft
        assert "status" not in module.npc_schedule[0].model_dump()
    legacy = ScenarioAuthoringDraft.model_validate(draft_payload())
    assert "npc_schedule" not in legacy.model_dump_json()
    assert "npc_schedule" not in legacy.compile("c" * 32).model_dump_json()


@pytest.mark.parametrize("change", [
    {"npc": 9}, {"target_scene": 20}, {"expected_origin_scene": 2}, {"target_scene": 1},
    {"game_day": 0}, {"game_day": True}, {"hour": 24}, {"minute": 60},
    {"npc": "1"}, {"status": "executed"}, {"source_plan_id": "foreign"}, {"keeper_note": " "},
])
def test_bad_templates_reject_invalid_references_time_and_runtime_state(change: dict[str, Any]) -> None:
    data = payload()
    data["npc_schedule"][0].update(change)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("kind", ["duplicate_key", "duplicate_time", "broken_route", "unknown_npc", "unknown_scene"])
def test_whole_route_validation_also_protects_direct_scaffold_import(kind: str) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    data = draft.compile("d" * 32).model_dump(mode="json")
    if kind == "duplicate_key":
        data["npc_schedule"][1]["plan_id"] = data["npc_schedule"][0]["plan_id"]
    elif kind == "duplicate_time":
        data["npc_schedule"][1].update(game_day=2, minute_of_day=480)
    elif kind == "broken_route":
        data["npc_schedule"][1]["expected_origin_scene_id"] = data["scenes"][0]["scene_id"]
    elif kind == "unknown_npc":
        data["npc_schedule"][0]["npc_id"] = "foreign.npc"
    else:
        data["npc_schedule"][1]["target_scene_id"] = "foreign.scene"
    with pytest.raises(ValidationError):
        ScenarioScaffold.model_validate(data)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_first_confirmed_clock_loads_private_plans_but_does_not_execute(client: TestClient, count: int) -> None:
    sid = setup(client, count)
    before = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "本模组含 2 条私有日程" in page.text
    assert clock(client, sid).status_code == 201
    loaded = state(client, sid)
    assert [(e.game_day, e.minute_of_day, e.status) for e in loaded.npc_schedule] == [(6, 480, "pending"), (7, 570, "pending")]
    cursors = {"wound_recovery_accounted_through_elapsed_minutes", "magic_point_recovery_accounted_through_elapsed_minutes"}
    for actor, sheet in loaded.character_states.items():
        assert sheet.model_dump(exclude=cursors) == before.character_states[actor].model_dump(exclude=cursors)
        assert sheet.wound_recovery_accounted_through_elapsed_minutes == 0
        assert sheet.magic_point_recovery_accounted_through_elapsed_minutes == 0
    assert loaded.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert len([e for e in loaded.timeline if e.structured_payload.get("type") == "module_npc_schedule_loaded"]) == 1
    for index in range(1, count + 1):
        view = client.app.state.session_service.get_session_view(sid, viewer_id=f"investigator-{index}", viewer_role=ViewerRole.INVESTIGATOR)
        assert PRIVATE not in view.model_dump_json() and "npc_schedule" not in view.model_dump_json()
        for suffix in ("", "/recap"):
            html = client.get(f"/app/sessions/{sid}/investigator/investigator-{index}{suffix}").text
            assert PRIVATE not in html and "私有早班交接" not in html
    assert _execute(client, sid, loaded.npc_schedule[0]).status_code == 400
    assert state(client, sid) == loaded
    assert clock(client, sid).status_code == 400
    assert state(client, sid) == loaded


def test_execute_export_copy_and_restore_do_not_copy_resolutions_or_reseed(client: TestClient) -> None:
    sid = setup(client, 2)
    assert clock(client, sid).status_code == 201
    _advance(client, sid)
    plans = state(client, sid).npc_schedule
    assert _execute(client, sid, plans[0]).status_code == 201
    assert _cancel(client, sid, plans[1]).status_code == 201
    final = state(client, sid)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.json() == ScenarioAuthoringDraft.model_validate(payload()).model_dump(mode="json")
    assert not any(e.schedule_id in exported.text for e in final.npc_schedule)
    fields = EditorForm(client.get(f"/app/sessions/{sid}/keeper/module/copy").text).values
    fields.update(keeper_name="另一位主持", investigator_1_name="新调查员", authoring_confirmed="true",
                  financial_reference="modern", campaign_era_review_confirmed="true", starting_inventory_confirmed="true")
    copied_id = create(client, fields)
    assert not state(client, copied_id).npc_schedule
    assert state(client, copied_id).scenario.npc_schedule[0].plan_id != final.scenario.npc_schedule[0].plan_id
    snapshots = SessionAutosaveService(client.app.state.session_service).list_page(sid)
    saved = snapshots.items[0]
    path, form = restore_form(client, sid, "autosave", saved.snapshot_id)
    response = client.post(path, data=form | {"expected_snapshot_version": str(saved.version)}, follow_redirects=False)
    assert response.status_code == 303
    restored_id = response.headers["location"].split("/")[3]
    assert state(client, restored_id).npc_schedule == final.npc_schedule
    assert _execute(client, restored_id, plans[0]).status_code == 400
    assert state(client, sid) == final


def test_workcopy_backup_restart_import_and_form_errors_keep_private_route(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("plans.json", draft.model_dump_json().encode(), "application/json")})
    assert imported.status_code == 200
    fields = EditorForm(imported.text).values
    assert parse_draft(fields) == draft
    assert 'name="schedule_4_npc"' in imported.text and "模组 NPC 日程" in imported.text
    fields["schedule_4_keeper_note"] = PRIVATE + "<script>not executed</script>"
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    fields = EditorForm(saved.text).values
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        opened = restarted.get("/app/scenarios/workcopies/" + fields["workcopy_id"])
        assert opened.status_code == 200
        assert EditorForm(opened.text).values["schedule_4_keeper_note"] == fields["schedule_4_keeper_note"]
        backup = restarted.get("/app/scenarios/workcopies/" + fields["workcopy_id"] + "/export")
        imported = restarted.post("/app/scenarios/import", files={"scenario_file": ("plans.cocdraft", backup.content, "application/json")})
        bad = EditorForm(imported.text).values | {"schedule_4_hour": "24"}
        result = restarted.post("/app/scenarios/preview", data=bad)
        assert result.status_code == 400 and 'value="24"' in result.text
        assert "&lt;script&gt;not executed&lt;/script&gt;" in result.text
        assert "<script>not executed</script>" not in result.text
        assert not restarted.app.state.session_service.repository.list_sessions()


def test_follow_up_anchors_new_plans_to_inherited_day_without_carrying_old_schedule(client: TestClient) -> None:
    sid = setup(client, 2)
    assert clock(client, sid, day=7).status_code == 201
    assert _cancel(client, sid, state(client, sid).npc_schedule[0]).status_code == 201
    finish(client, sid)
    before = state(client, sid)
    form = _form(client, sid) | draft_form_values(ScenarioAuthoringDraft.model_validate(payload()))
    child_id = _create_follow_up(client, sid, form)
    child = state(client, child_id)
    assert child.canonical_state.world_time_state.game_day == 7
    assert [e.game_day for e in child.npc_schedule] == [8, 9]
    assert all(e.status == "pending" for e in child.npc_schedule)
    assert not {e.schedule_id for e in child.npc_schedule} & {e.schedule_id for e in before.npc_schedule}
    assert all(e.source_plan_id.startswith(child.scenario.scenario_id) for e in child.npc_schedule)
    assert _create_follow_up(client, sid, form) == child_id
    assert state(client, child_id) == child and state(client, sid) == before


def test_clock_range_failure_and_save_failure_commit_neither_clock_nor_plans(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = setup(client, 1)
    before = state(client, sid)
    assert clock(client, sid, day=9999).status_code == 400
    assert state(client, sid) == before
    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated clock save failure")
    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    with pytest.raises(RuntimeError, match="simulated clock save failure"):
        clock(client, sid)
    assert state(client, sid) == before


def test_concurrent_first_clock_loads_each_source_once_and_duplicate_source_import_is_rejected(client: TestClient) -> None:
    sid = setup(client, 1)
    before = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: clock(client, sid).status_code, range(2)))
    assert codes[0] == 201 and codes[1] in {400, 409}
    after = state(client, sid)
    assert after.state_version == before.state_version + 1 and len(after.npc_schedule) == 2
    assert len({entry.source_plan_id for entry in after.npc_schedule}) == 2
    assert len([event for event in after.timeline if event.structured_payload.get("type") == "module_npc_schedule_loaded"]) == 1
    invalid = after.model_dump(mode="json")
    invalid["npc_schedule"][1]["source_plan_id"] = invalid["npc_schedule"][0]["source_plan_id"]
    with pytest.raises(ValidationError, match="重复载入"):
        SessionState.model_validate(invalid)
