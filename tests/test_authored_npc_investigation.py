from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.npc_investigation import NpcInvestigationSpec
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.test_authored_npc_continuity import finish
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fields, _fix_roll, _introduce, _post
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form


PRIVATE = "仅主持人查访线：按夜班交接暗记核对原件。"
TITLE = "老陈进仓库查收据"
HOLD = "证人需要保护，暂不转述调查结果。"


def payload() -> dict[str, Any]:
    result = draft_payload()
    result["npcs"][0]["initial_scene"] = 1
    result["npc_investigation_plans"] = [
        {"key": 4, "title": TITLE, "npc": 1, "scene": 2, "clue": 1, "assignment": PRIVATE,
         "skill": "图书馆使用", "skill_value": 65, "difficulty": "hard", "dice_modifier": 1, "duration_minutes": 40},
        {"key": 8, "title": "核对候船厅时刻", "npc": 1, "scene": 1, "clue": None, "assignment": "核对窗边挂钟。",
         "skill": "侦查", "skill_value": 50, "difficulty": "regular", "dice_modifier": -1, "duration_minutes": 10},
    ]
    return result


def draft() -> ScenarioAuthoringDraft:
    return ScenarioAuthoringDraft.model_validate(payload())


def setup(client: TestClient, count: int = 4) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(draft()))
    client.get(f"/app/sessions/{sid}/keeper")
    current = state(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    return sid


def prepared_path(current: SessionState, index: int = 0) -> str:
    plan = current.scenario.npc_investigation_plans[index]
    return f"/app/sessions/{current.session_id}/keeper/npc-investigation/{plan.plan_id}/prepared"


def start(client: TestClient, current: SessionState, index: int = 0, **values: Any):
    return client.post(prepared_path(current, index), data=_fields(current, **values), follow_redirects=False)


def arrive(client: TestClient, sid: str) -> SessionState:
    current = state(client, sid)
    plan = current.scenario.npc_investigation_plans[0]
    result = client.post(f"/sessions/{sid}/keeper/npcs/{plan.npc_id}/location", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "target_scene_id": plan.scene_id, "reason": "老陈同意去仓库核对档案。", "relocation_confirmed": True,
    })
    assert result.status_code == 201, result.text
    return state(client, sid)


def test_round_trip_is_preparation_only_and_legacy_unchanged() -> None:
    authored = draft()
    assert parse_draft(draft_form_values(authored)) == authored
    module = authored.compile("a" * 32)
    restored = ScenarioScaffold.model_validate_json(module.model_dump_json())
    assert export_authored_draft(restored) == authored
    plan = restored.npc_investigation_plans[0]
    assert (plan.npc_id, plan.scene_id, plan.clue_id) == (restored.npcs[0].npc_id, restored.scenes[1].scene_id, restored.clues[0].clue_id)
    assert plan.plan_id.endswith(".search.4") and "status" not in plan.model_dump() and "roll" not in plan.model_dump()
    assert "npc_investigation_plans" not in ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump_json()


@pytest.mark.parametrize("change", [{"npc": 9}, {"scene": 3}, {"scene": 9}, {"clue": 7}, {"key": 8},
                                    {"duration_minutes": 1441}, {"skill_value": True}, {"dice_modifier": -3},
                                    {"status": "rolled"}, {"roll": {"total": 1}}])
def test_bad_refs_and_runtime_fields_rejected_on_import(change: dict[str, Any]) -> None:
    data = payload()
    data["npc_investigation_plans"][0].update(change)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_direct_scaffold_does_not_allow_wrong_scene_clue() -> None:
    module = draft().compile("c" * 32).model_dump(mode="json")
    module["npc_investigation_plans"][0]["scene_id"] = module["scenes"][2]["scene_id"]
    with pytest.raises(ValidationError, match="已有查访路径"):
        ScenarioScaffold.model_validate(module)


def test_workcopy_import_and_restart_preserve_preparation_without_creating_session(client: TestClient) -> None:
    uploaded = client.post("/app/scenarios/import", files={"scenario_file": ("prepared.json", draft().model_dump_json().encode(), "application/json")})
    assert uploaded.status_code == 200 and "模组预备查访 · 仅 Keeper" in uploaded.text
    fields = EditorForm(uploaded.text).values
    assert parse_draft(fields) == draft()
    saved = client.post("/app/scenarios/workcopies/save", data=fields | {"search_4_assignment": PRIVATE + "<script>"})
    assert saved.status_code == 200 and "&lt;script&gt;" in saved.text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        opened = resumed.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        assert EditorForm(opened.text).values["search_4_assignment"] == PRIVATE + "<script>"
        assert not resumed.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("count", [1, 4])
def test_preparation_never_moves_npc_or_starts_by_clock_and_requires_actual_location(
    client: TestClient, count: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client, count)
    _introduce(client, sid)
    initial = state(client, sid)
    handbook = client.get(f"/app/sessions/{sid}/keeper/module").text
    assert TITLE in handbook and "去主持台核对 NPC 查访" in handbook and PRIVATE in handbook
    assert state(client, sid) == initial
    assert start(client, initial).status_code == 400
    assert clock(client, sid).status_code == 201
    _advance(client, sid, minutes=20)
    timed = state(client, sid)
    assert not timed.npc_investigations and calls == []
    refused = start(client, timed)
    assert refused.status_code == 400 and "尚未到达" in refused.text
    assert state(client, sid) == timed
    arrived = arrive(client, sid)
    assert not arrived.npc_investigations
    assert start(client, arrived, skill_value="99").status_code == 400
    assert start(client, arrived, confirmed="false").status_code == 400
    assert start(client, arrived, expected_state_version=timed.state_version).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: start(client, arrived).status_code, range(2)))
    assert codes == [303, 409]
    started = state(client, sid)
    task = started.npc_investigations[0]
    plan = started.scenario.npc_investigation_plans[0]
    spec_fields = set(NpcInvestigationSpec.model_fields)
    assert task.model_dump(include=spec_fields) == plan.model_dump(include=spec_fields)
    assert task.source_plan_id == plan.plan_id and task.status == "pending" and task.roll is None
    assert (task.start_elapsed, task.due_day, task.due_minute) == (20, 6, 30)
    assert started.canonical_state == arrived.canonical_state and started.investigator_scenes == arrived.investigator_scenes
    assert start(client, started).status_code == 400
    for number in range(1, count + 1):
        actor = f"investigator-{number}"
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        for output in (view.model_dump_json(), client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
            assert all(marker not in output for marker in (PRIVATE, TITLE, plan.plan_id, task.task_id, "npc_investigation_plans"))
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == started
        assert start(resumed, started).status_code == 400
        assert resumed.get(f"/app/sessions/{sid}/keeper/module/export").json() == draft().model_dump(mode="json")


def test_withhold_keeps_dice_and_scope_and_does_not_carry_run_state_to_follow_up(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client, 2)
    assert clock(client, sid, day=7).status_code == 201
    assert start(client, state(client, sid), index=1).status_code == 303
    pending = state(client, sid)
    assert _post(client, pending, "withhold", reason=HOLD).status_code == 400
    _advance(client, sid, minutes=10)
    assert _post(client, state(client, sid), "roll").status_code == 303
    rolled = state(client, sid)
    assert calls == [50]
    assert _post(client, rolled, "withhold", reason=HOLD, confirmed="false").status_code == 400
    assert _post(client, rolled, "withhold", reason=HOLD).status_code == 303
    final = state(client, sid)
    task = final.npc_investigations[0]
    assert task.status == "withheld" and task.roll == rolled.npc_investigations[0].roll
    assert task.withheld_event_id == final.timeline[-1].event_id and final.timeline[-1].visibility_scope.value == "kp_only"
    assert final.canonical_state == rolled.canonical_state and final.authoritative_actions == rolled.authoritative_actions
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "仅留私档" in page and "项 NPC 调查可结算或回报" not in page
    assert _post(client, final, "withhold", reason=HOLD).status_code == 400
    assert _post(client, final, "report", delivery="remote", narration="不会发出", **{"recipient__investigator-1": "true"}).status_code == 400
    assert start(client, final, index=1).status_code == 400
    assert HOLD not in client.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text
    finish(client, sid)
    parent = state(client, sid)
    child = state(client, _create_follow_up(client, sid, _form(client, sid) | draft_form_values(draft())))
    assert child.canonical_state.world_time_state.game_day == parent.canonical_state.world_time_state.game_day
    assert not child.npc_investigations and child.scenario.npc_investigation_plans[0].plan_id != parent.scenario.npc_investigation_plans[0].plan_id
    assert state(client, sid) == parent


def test_network_roles_cannot_read_or_start_private_preparation(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'authored-search.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = setup(keeper, 2)
        assert clock(keeper, sid).status_code == 201
        current = state(keeper, sid)
        player.get(f"/app/sessions/{sid}/join")
        player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, "investigator-1")})
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        denied = start(player, current, index=1)
        assert denied.status_code == 403 and PRIVATE not in denied.text
        assert player.get(f"/app/sessions/{sid}/keeper/module").status_code == 403
        assert keeper.post(prepared_path(current, 1), data=_fields(current), headers={"origin": "http://foreign.test"}).status_code == 403
        assert state(keeper, sid) == current
