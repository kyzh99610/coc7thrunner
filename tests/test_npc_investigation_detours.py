from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.npc_investigation_breaks import INTERRUPT
from tests.test_authored_npc_schedule import state
from tests.test_investigator_travel_request import view
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _fix_roll, _post
from tests.test_keeper_npc_relocation import _relocate
from tests.test_keeper_npc_scene_travel import NPC, OTHER, PUBLIC_START_ID, _setup, _split, _whole
from tests.test_keeper_npc_schedule import _advance, _clock, _execute, _register
from tests.test_npc_midway import FIRST, SECOND, begin, notify


def test_detour_freezes_work_until_explicit_resume_at_original_scene(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch)
    sid = begin(client, 2)
    _advance(client, sid, 5)
    before = state(client, sid)
    task, = before.npc_investigations
    keeper = f"/app/sessions/{sid}/keeper"
    warning = "离开会暂停查访，还需 26 分钟"
    assert warning in client.get(keeper).text
    assert warning not in view(client, sid, FIRST)
    move = {"operator_id": before.keeper_id, "npc_id": task.npc_id,
            "target_scene_id": before.scenario.scenes[2].scene_id}
    assert _relocate(client, sid, **move).status_code == 201
    assert _relocate(client, sid, **move, expected_state_version=before.state_version).status_code == 409
    away = state(client, sid)
    held, = away.npc_investigations
    assert away.state_version == before.state_version + 1 and held.status == "suspended"
    gap, = held.breaks
    assert gap.stopped_at == 5 and gap.resumed_at is None
    assert away.timeline[-2].structured_payload["type"] == INTERRUPT
    assert away.timeline[-2].created_at == away.timeline[-1].created_at
    assert "data-resume-search" not in client.get(keeper).text
    assert warning not in client.get(keeper).text
    assert _post(client, away, "resume").status_code == 400
    assert state(client, sid) == away
    assert plan(client, sid, "start", hours=1, minutes=0, label="外出查访").status_code == 303
    current = state(client, sid)
    assert current.pending_clock_plan is None and current.canonical_state.world_time_state.elapsed_minutes_total == 65
    assert notify(client, current).status_code == 400
    move["target_scene_id"] = task.scene_id
    assert _relocate(client, sid, **move).status_code == 201
    back = state(client, sid)
    assert back.npc_investigations == away.npc_investigations
    assert "data-resume-search" in client.get(keeper).text
    assert "1 项 NPC 调查待核对：续办" in client.get(keeper).text
    assert _post(client, back, "roll").status_code == 400 and not calls
    assert _post(client, back, "resume").status_code == 303
    assert plan(client, sid, "start", hours=0, minutes=30, label="再核对半小时").status_code == 303
    halfway = state(client, sid)
    assert halfway.pending_clock_plan.remaining_minutes == 19
    assert notify(client, halfway).status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    due = state(client, sid)
    assert due.pending_clock_plan.remaining_minutes == 4
    assert due.npc_investigations[0].due_elapsed == due.canonical_state.world_time_state.elapsed_minutes_total == 91
    assert _post(client, due, "roll").status_code == 303 and calls == [60]
    for actor in (FIRST, SECOND):
        data = view(client, sid, actor)
        assert gap.reason not in data and INTERRUPT not in data and task.task_id not in data


def _search(client: TestClient, sid: str, npc: str = NPC) -> None:
    result = _post(client, state(client, sid), "start", npc_id=npc, assignment="核对访客名单",
                   skill="图书馆使用", skill_value="60", difficulty="hard", dice_modifier="1",
                   duration_minutes="30", clue_id="")
    assert result.status_code == 303, result.text


@pytest.mark.parametrize("split", [True, False])
def test_moving_with_players_freezes_only_the_companion_who_leaves(client: TestClient, split: bool) -> None:
    sid = _setup(client, 4)
    _clock(client, sid)
    _search(client, sid)
    _search(client, sid, OTHER)
    _advance(client, sid, 9)
    if split:
        _split(client, sid)
    else:
        assert _whole(client, sid).status_code == 201
    _advance(client, sid, 25)
    moved, stayed = state(client, sid).npc_investigations
    assert moved.status == "suspended" and moved.worked_minutes(34) == 9
    assert stayed.status == "pending" and not stayed.breaks and stayed.worked_minutes(34) == 30


def test_only_executed_schedule_interrupts_work(client: TestClient) -> None:
    sid = _setup(client, 3)
    _clock(client, sid)
    _search(client, sid)
    entry = _register(client, sid, game_day=1, hour=23, minute=40)
    assert _execute(client, sid, entry).status_code == 400
    _advance(client, sid, 12)
    before = state(client, sid)
    assert before.npc_investigations[0].status == "pending"
    assert _execute(client, sid, entry).status_code == 201
    after = state(client, sid)
    assert after.npc_schedule[0].status == "executed"
    assert after.state_version == before.state_version + 1
    assert after.npc_investigations[0].breaks[0].stopped_at == 12


def test_arriving_after_finished_work_does_not_lose_the_roll(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fix_roll(monkeypatch)
    sid = _setup(client, 1)
    _clock(client, sid)
    _search(client, sid)
    _advance(client, sid, 30)
    assert _relocate(client, sid).status_code == 201
    assert _relocate(client, sid, target_scene_id=PUBLIC_START_ID).status_code == 201
    back = state(client, sid)
    assert not back.npc_investigations[0].breaks
    assert _post(client, back, "roll").status_code == 303 and calls == [60]


def test_confirmed_departure_in_keeper_narration_stops_clock(client: TestClient) -> None:
    sid = begin(client, 2)
    _advance(client, sid, 7)
    before = state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "narration_text": "邮差匆匆告辞了。", "narration_confirmed": True,
        "npc_outcome": {"npc_id": before.npc_investigations[0].npc_id, "stance": "着急",
                        "present_in_current_scene": False, "update_confirmed": True},
    })
    assert result.status_code == 201, result.text
    current = state(client, sid)
    paused, = current.npc_investigations
    assert paused.status == "suspended" and paused.breaks[0].stopped_at == 7
    assert "邮差匆匆告辞了" in view(client, sid, FIRST)
    assert paused.breaks[0].reason not in view(client, sid, SECOND)
