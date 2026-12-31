from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.config import Settings
from coc_runner.domain.models import CombatContext, PendingDamageContext, SessionState, SessionStatus
from coc_runner.domain.npc_schedule import NpcScheduleEntry, npc_schedule_is_due
from coc_runner.main import create_app
from coc_runner.application.session_autosaves import SessionAutosaveService
from tests.restore_helpers import restore_form
from tests.test_keeper_npc_scene_travel import NPC, OTHER, PUBLIC_START_ID, PUBLIC_ARCHIVE_ID, _setup, _state, _view
from tests.test_keeper_npc_relocation import _move_actor, _relocate, _save
from tests.test_keeper_supervised_scene_transition import PRIVATE_VAULT_ID
from tests.test_original_scenario_authoring import create
from tests.helpers import opened_session


PRIVATE = "NPC_SCHEDULE_PRIVATE_只供主持人核对"


def _clock(client: TestClient, sid: str) -> None:
    state = _state(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "game_day": 1, "hour": 23, "minute": 30, "reason": "开场已是深夜", "time_position_confirmed": True,
    })
    assert response.status_code == 201, response.text


def _advance(client: TestClient, sid: str, minutes: int = 510) -> None:
    state = _state(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/world-time/advance", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "elapsed_minutes": minutes, "reason": "主持人确认经过这段调查时间", "elapsed_interval_confirmed": True,
    })
    assert response.status_code == 201, response.text


def _payload(client: TestClient, sid: str, **changes: Any) -> dict[str, Any]:
    state = _state(client, sid)
    return {"operator_id": state.keeper_id, "expected_state_version": state.state_version,
            "npc_id": NPC, "expected_origin_scene_id": PUBLIC_START_ID, "target_scene_id": PUBLIC_ARCHIVE_ID,
            "game_day": 2, "hour": 8, "minute": 0, "title": "第二天早班去档案室", "keeper_note": PRIVATE,
            "registration_confirmed": True, **changes}


def _register(client: TestClient, sid: str, **changes: Any) -> NpcScheduleEntry:
    response = client.post(f"/sessions/{sid}/keeper/npc-schedule", json=_payload(client, sid, **changes))
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    return NpcScheduleEntry.model_validate(response.json()["schedule"])


def _execute(client: TestClient, sid: str, entry: NpcScheduleEntry, **changes: Any):
    state = _state(client, sid)
    return client.post(f"/sessions/{sid}/keeper/npcs/{entry.npc_id}/location", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "target_scene_id": entry.target_scene_id, "schedule_id": entry.schedule_id,
        "reason": PRIVATE + "：核对当前实际位置后执行。", "relocation_confirmed": True, **changes,
    })


def _cancel(client: TestClient, sid: str, entry: NpcScheduleEntry, **changes: Any):
    state = _state(client, sid)
    return client.post(f"/sessions/{sid}/keeper/npc-schedule/{entry.schedule_id}/cancel", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "reason": "玩家改变了人物的路线，原计划不再适用。", "cancellation_confirmed": True, **changes,
    })


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_cross_day_schedule_waits_for_keeper_and_executes_atomically_once(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    _clock(client, sid)
    before = _state(client, sid)
    entry = _register(client, sid)
    registered = _state(client, sid)
    assert registered.canonical_state == before.canonical_state
    assert registered.character_states == before.character_states
    assert registered.progress_state == before.progress_state
    assert registered.timeline[-1].visibility_scope.value == "kp_only"
    assert not npc_schedule_is_due(registered, entry)
    for actor in range(1, count + 1):
        assert PRIVATE not in json.dumps(_view(client, sid, f"investigator-{actor}"), ensure_ascii=False)
    assert _execute(client, sid, entry).status_code == 400
    assert _state(client, sid) == registered
    _advance(client, sid)
    due = _state(client, sid)
    assert npc_schedule_is_due(due, entry)
    assert due.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert due.npc_schedule[0].status == "pending"
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert _execute(client, sid, entry).status_code == 201
    after = _state(client, sid)
    assert after.state_version == due.state_version + 1
    assert after.npc_schedule[0].status == "executed"
    assert after.npc_schedule[0].resolution_event_id == after.timeline[-1].event_id
    assert after.timeline[-1].structured_payload["schedule_id"] == entry.schedule_id
    assert after.canonical_state.npc_runtime[NPC].active_scene_id == PUBLIC_ARCHIVE_ID
    assert after.current_scene == before.current_scene and after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes
    assert after.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    assert _execute(client, sid, entry, expected_state_version=due.state_version).status_code == 409
    assert _execute(client, sid, entry).status_code == 400
    assert _state(client, sid) == after
    assert SessionState.model_validate_json(after.model_dump_json()) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == after


def test_witnesses_are_frozen_separately_and_schedule_never_becomes_public(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    _move_actor(client, sid, "investigator-1")
    entry = _register(client, sid)
    _advance(client, sid)
    result = _execute(client, sid, entry, departure_note="只给前厅的人看见离开。", arrival_note="只给档案室的人看见到场。", witness_notes_confirmed=True)
    assert result.status_code == 201, result.text
    for index in range(1,5):
        text = json.dumps(_view(client, sid, f"investigator-{index}"), ensure_ascii=False)
        assert PRIVATE not in text and entry.schedule_id not in text and "npc_schedule" not in text
        assert ("只给档案室的人看见到场" in text) is (index == 1)
        assert ("只给前厅的人看见离开" in text) is (index != 1)
        for suffix in ("", "/recap"):
            page = client.get(f"/app/sessions/{sid}/investigator/investigator-{index}{suffix}")
            assert page.status_code == 200
            assert PRIVATE not in page.text and entry.schedule_id not in page.text
            assert entry.title not in page.text
            assert ("只给档案室的人看见到场" in page.text) is (index == 1)
            assert ("只给前厅的人看见离开" in page.text) is (index != 1)
    public_event_count = sum(event.structured_payload.get("type") == "keeper_npc_location_witness" for event in _state(client, sid).timeline)
    assert public_event_count == 2


def test_player_carried_npc_is_not_teleported_by_old_plan(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    entry = _register(client, sid, target_scene_id=PRIVATE_VAULT_ID)
    assert _relocate(client, sid).status_code == 201
    _advance(client, sid)
    before = _state(client, sid)
    result = _execute(client, sid, entry)
    assert result.status_code == 400 and "他现在不在出发地" in result.text
    assert _state(client, sid) == before
    assert "先不做：" in client.get(f"/app/sessions/{sid}/keeper").text
    assert _cancel(client, sid, entry).status_code == 201
    cancelled = _state(client, sid)
    assert cancelled.npc_schedule[0].status == "cancelled"
    assert cancelled.canonical_state == before.canonical_state
    assert _cancel(client, sid, entry).status_code == 400
    assert _execute(client, sid, entry).status_code == 400
    assert _state(client, sid) == cancelled


def test_overdue_routes_must_be_handled_in_order_and_can_be_replanned(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    first = _register(client, sid)
    second = _register(client, sid, game_day=3, expected_origin_scene_id=PUBLIC_ARCHIVE_ID, target_scene_id=PRIVATE_VAULT_ID)
    _advance(client, sid, 1950)
    before = _state(client, sid)
    assert _execute(client, sid, second).status_code == 400
    assert _state(client, sid) == before
    assert _cancel(client, sid, first).status_code == 201
    assert _execute(client, sid, second).status_code == 400
    assert _cancel(client, sid, second).status_code == 201
    replacement = _register(client, sid, game_day=3, target_scene_id=PRIVATE_VAULT_ID)
    assert _execute(client, sid, replacement).status_code == 201
    assert [entry.status for entry in _state(client, sid).npc_schedule] == ["cancelled", "cancelled", "executed"]


@pytest.mark.parametrize("changes", [
    {"registration_confirmed":False}, {"operator_id":"investigator-1"}, {"hour":24}, {"minute":60}, {"game_day":0},
    {"npc_id":"missing"}, {"expected_origin_scene_id":"missing"}, {"target_scene_id":"missing"},
    {"target_scene_id":PUBLIC_START_ID}, {"game_day":1,"hour":8}, {"hour":True}, {"status":"executed"},
])
def test_invalid_schedule_never_changes_the_session(client: TestClient, changes: dict[str, Any]) -> None:
    sid = _setup(client, 1)
    _clock(client, sid)
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/npc-schedule", json=_payload(client, sid, **changes))
    assert result.status_code in {400,403,422}
    assert _state(client, sid) == before


def test_conflicting_same_time_and_wrong_execution_binding_are_rejected(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    entry = _register(client, sid)
    before = _state(client, sid)
    assert client.post(f"/sessions/{sid}/keeper/npc-schedule", json=_payload(client, sid, target_scene_id=PRIVATE_VAULT_ID)).status_code == 400
    assert _state(client, sid) == before
    _advance(client, sid)
    due = _state(client, sid)
    assert _execute(client, sid, entry, target_scene_id=PRIVATE_VAULT_ID).status_code == 400
    assert _execute(client, sid, entry, relocation_confirmed=False).status_code == 400
    assert _state(client, sid) == due


@pytest.mark.parametrize("blocker", ["combat", "damage", "planned", "clock_disabled"])
def test_scheduled_move_cannot_bypass_live_rule_or_lifecycle_boundaries(client: TestClient, blocker: str) -> None:
    sid = _setup(client, 1)
    _clock(client, sid)
    entry = _register(client, sid)
    _advance(client, sid)
    state = _state(client, sid)
    if blocker == "combat":
        state.combat_context = CombatContext()
    elif blocker == "damage":
        state.character_states["investigator-1"].pending_damage_context = PendingDamageContext(
            source_actor_id=NPC, target_actor_id="investigator-1", target_display_name="调查员1", attack_mode="melee", attack_label="冲撞")
    elif blocker == "planned":
        state.status = SessionStatus.PLANNED
    else:
        state.canonical_state.world_time_state.clock_configured = False
    _save(client,sid,state)
    before = _state(client,sid)
    assert _execute(client,sid,entry).status_code == 400
    assert _state(client,sid) == before


def test_unintroduced_npc_can_follow_private_schedule_without_becoming_known(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client,sid)
    state = _state(client,sid)
    state.canonical_state.npc_runtime[NPC].known_to_investigators = False
    state.canonical_state.npc_runtime[NPC].visible_to = []
    _save(client,sid,state)
    entry = _register(client,sid,target_scene_id=PRIVATE_VAULT_ID)
    _advance(client,sid)
    before = _state(client,sid)
    assert _execute(client,sid,entry).status_code == 201
    after = _state(client,sid)
    assert not after.canonical_state.npc_runtime[NPC].known_to_investigators
    assert after.canonical_state.npc_runtime[NPC].active_scene_id == PRIVATE_VAULT_ID
    assert after.canonical_state.npc_runtime[NPC].visible_to == before.canonical_state.npc_runtime[NPC].visible_to
    for index in range(1,5):
        text = json.dumps(_view(client,sid,f"investigator-{index}"),ensure_ascii=False)
        assert PRIVATE not in text and PRIVATE_VAULT_ID not in text


def test_schedule_capacity_and_duplicate_ids_fail_without_removing_history(client: TestClient) -> None:
    sid = _setup(client,1)
    _clock(client,sid)
    entry = _register(client,sid)
    state = _state(client,sid)
    state.npc_schedule = [entry.model_copy(update={"schedule_id":f"npc-schedule-{index:032x}","game_day":index+2}) for index in range(128)]
    _save(client,sid,state)
    before = _state(client,sid)
    result = client.post(f"/sessions/{sid}/keeper/npc-schedule",json=_payload(client,sid,game_day=200))
    assert result.status_code == 400 and "128" in result.text
    assert _state(client,sid) == before
    payload = before.model_dump(mode="json")
    payload["npc_schedule"][1]["schedule_id"] = payload["npc_schedule"][0]["schedule_id"]
    with pytest.raises(ValidationError, match="不能重复"):
        SessionState.model_validate(payload)


def test_no_clock_and_closed_session_fail_without_moving_npcs(client: TestClient) -> None:
    sid = _setup(client, 1)
    before = _state(client, sid)
    assert client.post(f"/sessions/{sid}/keeper/npc-schedule", json=_payload(client, sid)).status_code == 400
    assert _state(client, sid) == before
    _clock(client, sid)
    entry = _register(client, sid)
    _advance(client, sid)
    state = _state(client, sid)
    state.status = SessionStatus.COMPLETED
    _save(client, sid, state)
    closed = _state(client, sid)
    assert _execute(client, sid, entry).status_code == 400
    assert _cancel(client, sid, entry).status_code == 400
    assert _state(client, sid) == closed


def test_concurrent_execution_or_cancellation_commits_exactly_one_result(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    entry = _register(client, sid)
    _advance(client, sid)
    before = _state(client, sid)
    def action(cancel: bool) -> int:
        return (_cancel(client, sid, entry, expected_state_version=before.state_version) if cancel else
                _execute(client, sid, entry, expected_state_version=before.state_version)).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(action, [False,True])) == [201,409]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1
    assert after.npc_schedule[0].status in {"cancelled","executed"}
    target = PUBLIC_ARCHIVE_ID if after.npc_schedule[0].status == "executed" else PUBLIC_START_ID
    assert after.canonical_state.npc_runtime[NPC].active_scene_id == target


def test_failed_save_does_not_commit_either_movement_or_consumed_plan(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client)
    _clock(client, sid)
    entry = _register(client, sid)
    _advance(client, sid)
    before = _state(client, sid)
    def fail(*args, **kwargs):
        raise RuntimeError("simulated save failure")
    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    with pytest.raises(RuntimeError, match="simulated save failure"):
        _execute(client, sid, entry)
    assert _state(client, sid) == before


def test_web_registration_and_execution_errors_preserve_text_and_clear_confirmations(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    payload = _payload(client, sid, title="未完成的行程", keeper_note="<script>PRIVATE_FORM</script>", registration_confirmed=False)
    values = {key:str(value) for key,value in payload.items()}
    values["registration_confirmed"] = "false"
    values["time"] = f"{int(values.pop('hour')):02d}:{int(values.pop('minute')):02d}"
    page = client.post(f"/app/sessions/{sid}/keeper/npc-schedule", data=values)
    assert page.status_code == 400
    assert 'value="未完成的行程"' in page.text and "&lt;script&gt;PRIVATE_FORM&lt;/script&gt;" in page.text
    assert "<script>PRIVATE_FORM" not in page.text
    assert 'name="registration_confirmed" value="true" checked' not in page.text
    entry = _register(client, sid)
    _advance(client, sid)
    before = _state(client, sid)
    page = client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/location", data={
        "operator_id":before.keeper_id,"expected_state_version":str(before.state_version),
        "target_scene_id":entry.target_scene_id,"schedule_id":entry.schedule_id,"reason":"保留执行说明",
        "departure_note":"保留离场说明","arrival_note":"保留到场说明","witness_notes_confirmed":"true",
    })
    assert page.status_code == 400
    assert 'value="保留执行说明"' in page.text and "保留离场说明" in page.text and "保留到场说明" in page.text
    assert 'name="relocation_confirmed" value="true" checked' not in page.text
    assert _state(client, sid) == before


def test_the_form_plans_from_wherever_the_person_is_now(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    state = _state(client, sid)
    values = {"operator_id": state.keeper_id, "expected_state_version": str(state.state_version), "npc_id": NPC,
              "expected_origin_scene_id": "@now", "target_scene_id": PUBLIC_ARCHIVE_ID, "game_day": "2",
              "time": "07:05", "title": "去档案馆", "keeper_note": "", "registration_confirmed": "true"}
    url = f"/app/sessions/{sid}/keeper/npc-schedule"
    refused = client.post(url, data=values | {"time": "25:00"})
    assert refused.status_code == 400 and "例如 08:30" in refused.text and 'value="去档案馆"' in refused.text
    assert _state(client, sid) == state
    assert client.post(url, data=values, follow_redirects=False).status_code == 303
    entry, = _state(client, sid).npc_schedule
    assert (entry.game_day, entry.minute_of_day) == (2, 7 * 60 + 5)
    assert entry.expected_origin_scene_id == state.canonical_state.npc_runtime[NPC].active_scene_id


def test_bad_web_fields_and_duplicate_fields_do_not_create_plans(client: TestClient) -> None:
    sid = _setup(client, 1)
    _clock(client, sid)
    before = _state(client, sid)
    for body in ("title=a&title=b", "session_json=not-allowed", "title=" + "x" * (16*1024)):
        result = client.post(f"/app/sessions/{sid}/keeper/npc-schedule", content=body,
                             headers={"content-type":"application/x-www-form-urlencoded"})
        assert result.status_code == 400
    assert _state(client, sid) == before


def test_real_role_and_origin_guards_cover_new_api_and_web_forms(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path/'roles.sqlite').as_posix()}", local_llm_enabled=False))
    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1",43000), headers={"origin":origin})
    with network() as keeper:
        keeper.get("/app/scenarios/new")
        sid = create(keeper)
        keeper.get(f"/app/sessions/{sid}/keeper")
        state = _state(keeper,sid)
        assert keeper.post(f"/app/sessions/{sid}/keeper/lifecycle", data={"operator_id":state.keeper_id,
            "expected_state_version":str(state.state_version),"target_status":"active"}, follow_redirects=False).status_code == 303
        keeper.get(f"/app/sessions/{sid}/keeper")
        state = _state(keeper,sid)
        assert keeper.post(f"/app/sessions/{sid}/keeper/world-time/initialize", data={
            "operator_id":state.keeper_id,"expected_state_version":str(state.state_version),
            "game_day":"1","time":"23:30","reason":"开场已是深夜","time_position_confirmed":"true",
        }, follow_redirects=False).status_code == 303
        keeper.get(f"/app/sessions/{sid}/keeper")
        scenario = _state(keeper,sid).scenario
        payload = _payload(keeper,sid,npc_id=scenario.npcs[0].npc_id,expected_origin_scene_id=None,target_scene_id=scenario.scenes[1].scene_id)
        values = {key:"" if value is None else str(value) for key,value in payload.items()}
        values["registration_confirmed"] = "true"
        values["time"] = f"{int(values.pop('hour')):02d}:{int(values.pop('minute')):02d}"
        assert keeper.post(f"/app/sessions/{sid}/keeper/npc-schedule",data=values,follow_redirects=False).status_code == 303
        entry = _state(keeper,sid).npc_schedule[-1]
        with network() as player, network() as stranger:
            player.get(f"/app/sessions/{sid}/join")
            player.post(f"/app/sessions/{sid}/join",data={"code":app.state.session_role_access.code_for(sid,"investigator-1")})
            for actor in (player,stranger):
                for prefix in ("/sessions","/app/sessions"):
                    result = actor.post(f"{prefix}/{sid}/keeper/npc-schedule",json={"keeper_note":PRIVATE})
                    assert result.status_code == 403 and PRIVATE not in result.text
                    assert actor.post(f"{prefix}/{sid}/keeper/npc-schedule/{entry.schedule_id}/cancel",json={}).status_code == 403
            assert keeper.post(f"/app/sessions/{sid}/keeper/npc-schedule",data={},headers={"origin":"http://foreign.test"}).status_code == 403


def test_old_sessions_omit_empty_schedule_and_malformed_receipts_are_rejected(client: TestClient) -> None:
    sid = _setup(client, 1)
    assert "npc_schedule" not in _state(client,sid).model_dump_json()
    with pytest.raises(ValidationError):
        NpcScheduleEntry(npc_id=NPC,expected_origin_scene_id=None,target_scene_id=PUBLIC_ARCHIVE_ID,
                         game_day=2,minute_of_day=0,title="不完整记录",keeper_note=PRIVATE,status="executed")
    with pytest.raises(ValidationError):
        NpcScheduleEntry(npc_id=NPC,expected_origin_scene_id=None,target_scene_id=PUBLIC_ARCHIVE_ID,
                         game_day=2,minute_of_day=0,title="缺少时区",keeper_note=PRIVATE,created_at="2026-11-10T08:00:00")


@pytest.mark.parametrize("executed", [False, True])
def test_independent_restore_keeps_plan_status_without_replaying_movement(client: TestClient, executed: bool) -> None:
    sid = _setup(client, 2)
    _clock(client,sid)
    entry = _register(client,sid)
    _advance(client,sid)
    if executed:
        assert _execute(client,sid,entry).status_code == 201
    before = _state(client,sid)
    saved = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, form = restore_form(client,sid,"autosave",saved.snapshot_id)
    result = client.post(path,data=form | {"expected_snapshot_version":str(saved.version)},follow_redirects=False)
    assert result.status_code == 303, result.text[-1000:]
    restored_id = opened_session(result)
    restored = _state(client,restored_id)
    assert restored.npc_schedule == before.npc_schedule
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert restored.canonical_state.world_time_state == before.canonical_state.world_time_state
    response = _execute(client,restored_id,entry)
    assert response.status_code == (400 if executed else 201), response.text
    assert _state(client,restored_id).npc_schedule[0].status == "executed"
    assert _state(client,sid) == before
