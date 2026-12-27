from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_arrival import arrival_listeners
from coc_runner.domain.npc_schedule import NpcScheduleEntry, next_schedule_stop
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, setup as authored
from tests.test_keeper_clock_plan import plan, setup as hard_stop, skip
from tests.test_keeper_npc_schedule import (
    OTHER, PRIVATE, PUBLIC_ARCHIVE_ID, PUBLIC_START_ID, _advance, _cancel, _clock, _execute,
    _move_actor, _register, _setup,
)
from tests.test_npc_parallel_progress import parallel_case
from tests.test_personal_npc_pledges import A, B, C, SEATS, answer, offer, scoped, setup, state
from tests.test_simultaneous_endings import move


LINE = "信封还夹在你的蓝大衣里。<script>私话</script>"
PUBLIC = "有人提着灯进了更衣间。"
TITLE = "幕后：替失踪者还信"


def visit(c: TestClient, n: int = 4) -> tuple[str, NpcScheduleEntry]:
    sid, npc = setup(c, n)
    _clock(c, sid)
    initial = state(c, sid)
    for actor in SEATS[:min(n, 2)]:
        move(c, state(c, sid), actor, 1)
    entry = _register(
        c, sid, npc_id=npc, expected_origin_scene_id=initial.current_scene.scene_id,
        target_scene_id=initial.scenario.scenes[1].scene_id, hour=0, minute=10, title=TITLE,
    )
    return sid, entry


def arrive(c: TestClient, before: SessionState, entry: NpcScheduleEntry, **changes: str) -> Response:
    return c.post(f"/app/sessions/{before.session_id}/keeper/npcs/{entry.npc_id}/location", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "target_scene_id": entry.target_scene_id, "schedule_id": entry.schedule_id,
        "reason": PRIVATE, "relocation_confirmed": "true", "arrival_listener_id": A,
        "arrival_conversation_confirmed": "true", "arrival_words": LINE, **changes,
    }, follow_redirects=False)


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_late_visit_does_not_move_the_keeper_or_include_bystanders(client: TestClient, n: int) -> None:
    sid, entry = visit(client, n)
    desk = f"/app/sessions/{sid}/keeper"
    before = state(client, sid)
    page = client.get(desk).text
    assert "人物日程停点" in page and "40 分钟后" in page and "按计划耗时推进" in page
    assert 'name="arrival_listener_id"' not in page
    assert plan(client, sid, "start", hours=2, minutes=0, label="等夜班").status_code == 303
    now = state(client, sid)
    assert now.canonical_state.world_time_state.minute_of_day == 10
    assert now.pending_clock_plan.remaining_minutes == 80
    assert now.npc_schedule == before.npc_schedule and now.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    page = client.get(desk).text
    choices = page.split('name="arrival_listener_id"', 1)[1].split("</select>", 1)[0]
    assert A in choices and (B in choices) == (n >= 2) and C not in choices
    arrival = page.split("目的地目击说明（可空）", 1)[1].split("</span>", 1)[0]
    assert "工友1" in arrival and ("工友2" in arrival) == (n >= 2) and "工友3" not in arrival
    if n > 2:
        departure = page.split("出发地目击说明（可空）", 1)[1].split("</span>", 1)[0]
        assert "工友3" in departure and "工友1" not in departure
    assert "核对已到点的人物日程" in page and "只移动，不搭话" in choices
    assert all(TITLE not in scoped(client, sid, actor) for actor in SEATS[:n])
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restored:
        saved = arrive(restored, now, entry, arrival_note=PUBLIC, witness_notes_confirmed="true")
        assert saved.status_code == 303 and "npc-schedule-addressed" in saved.headers["location"]
        resolved = state(restored, sid)
        assert resolved.state_version == now.state_version + 1
        assert resolved.investigator_scenes == now.investigator_scenes and resolved.current_scene == now.current_scene
        assert resolved.canonical_state.npc_runtime[entry.npc_id].active_scene_id == entry.target_scene_id
        record, = resolved.npc_conversations
        assert record.private_address and record.heard_by_actor_ids == [A] and record.source_scene_id == entry.target_scene_id
        assert resolved.npc_schedule[0].arrival_record_id == record.record_id
        assert f'href="#npc-conversation-{record.record_id}"' in restored.get(desk).text
        for i, actor in enumerate(SEATS[:n]):
            view = scoped(restored, sid, actor)
            assert (PUBLIC in view) == (i < 2)
            assert (LINE in view) == (i == 0)
            assert all(secret not in view for secret in (entry.schedule_id, TITLE, PRIVATE, "arrival_listener_id"))
            player = f"/app/sessions/{sid}/investigator/{actor}"
            for suffix in ("", "/recap"):
                html = restored.get(player + suffix).text
                assert (escape(LINE) in html) == (i == 0) and LINE not in html
                assert PRIVATE not in html and TITLE not in html
            public = restored.get(player + "/recap/export?format=json&scope=public")
            assert public.status_code == 200 and "信封还夹在你的蓝大衣里" not in public.text
        assert plan(restored, sid, "resume").status_code == 303
        end = state(restored, sid)
        assert end.pending_clock_plan is None and end.canonical_state.world_time_state.minute_of_day == 90
        assert end.npc_conversations == [record]
    assert offer(client, sid, entry.npc_id, record=record.record_id, text="是那件藏在柜底的衣服吗？").status_code == 201
    assert answer(client, state(client, sid), entry.npc_id, "statement", text="对，别惊动值班员。").status_code == 303
    result = state(client, sid)
    assert result.npc_conversations[-1].reply_to_record_id == record.record_id
    for actor in SEATS[:n]:
        assert ("别惊动值班员" in scoped(client, sid, actor)) == (actor == A)


def test_simultaneous_schedules_stop_once_and_resume_recalculates(client: TestClient) -> None:
    sid = _setup(client)
    _clock(client, sid)
    first = _register(client, sid, hour=0, minute=10)
    second = _register(client, sid, npc_id=OTHER, hour=0, minute=10, title="另一人也去档案室")
    third = _register(client, sid, expected_origin_scene_id=PUBLIC_ARCHIVE_ID,
                      target_scene_id=PUBLIC_START_ID, hour=0, minute=20)
    start = state(client, sid)
    stop = next_schedule_stop(start.canonical_state.world_time_state, start.npc_schedule)
    assert stop and stop.minutes == 40 and stop.entries == (first, second)
    assert plan(client, sid, "start", hours=2, minutes=0, label="等人").status_code == 303
    assert _cancel(client, sid, third).status_code == 201
    assert plan(client, sid, "resume").status_code == 303
    after = state(client, sid)
    assert not after.pending_clock_plan and after.canonical_state.world_time_state.minute_of_day == 90
    assert after.npc_schedule[:2] == [first, second]
    assert after.canonical_state.npc_runtime == start.canonical_state.npc_runtime


def test_module_plans_use_case_calendar_and_direct_advance_still_works(client: TestClient) -> None:
    sid = authored(client)
    assert clock(client, sid, day=5).status_code == 201
    assert plan(client, sid, "start", hours=36, minutes=0, label="看守").status_code == 303
    first = state(client, sid)
    assert first.canonical_state.world_time_state.game_day == 6
    assert first.canonical_state.world_time_state.minute_of_day == 480
    assert plan(client, sid, "discard").status_code == 303
    _advance(client, sid, 1560)
    after = state(client, sid)
    assert after.canonical_state.world_time_state.minute_of_day == 600 and after.npc_schedule == first.npc_schedule


def test_earlier_search_and_mandatory_plot_stop_keep_priority(client: TestClient) -> None:
    sid = parallel_case(client)
    s = state(client, sid)
    now = s.canonical_state.world_time_state
    day, minutes = divmod(now.minute_of_day + 11, 1440)
    _register(client, sid, game_day=now.game_day + day, hour=minutes // 60, minute=minutes % 60,
              npc_id=s.scenario.npcs[0].npc_id, expected_origin_scene_id=s.current_scene.scene_id,
              target_scene_id=next(row.scene_id for row in s.scenario.scenes if row.scene_id != s.current_scene.scene_id))
    assert plan(client, sid, "start", hours=0, minutes=30, label="访谈").status_code == 303
    assert state(client, sid).pending_clock_plan.remaining_minutes == 22
    assert plan(client, sid, "resume").status_code == 303
    assert state(client, sid).pending_clock_plan.remaining_minutes == 19
    assert plan(client, sid, "resume").status_code == 303
    assert state(client, sid).pending_clock_plan.remaining_minutes == 17
    sid = hard_stop(client)
    s = state(client, sid)
    event = s.timed_plot[0]
    _register(client, sid, game_day=event.game_day, hour=event.minute_of_day // 60, minute=event.minute_of_day % 60,
              npc_id=s.scenario.npcs[0].npc_id, expected_origin_scene_id=s.current_scene.scene_id,
              target_scene_id=next(row.scene_id for row in s.scenario.scenes if row.scene_id != s.current_scene.scene_id))
    assert plan(client, sid, "start", hours=10, minutes=20, label="等联络").status_code == 303
    assert plan(client, sid, "resume").status_code == 409
    skip(client, sid, 0)
    assert plan(client, sid, "resume").status_code == 303
    assert state(client, sid).npc_schedule[0].status == "pending"


def test_listener_is_rechecked_and_dialogue_is_never_downgraded_to_just_movement(client: TestClient) -> None:
    sid, entry = visit(client)
    _advance(client, sid, 40)
    before = state(client, sid)
    for wrong in ({"arrival_listener_id": C}, {"arrival_listener_id": ""}, {"arrival_words": " "},
                  {"arrival_conversation_confirmed": "false"}, {"schedule_id": ""},
                  {"arrival_note": LINE, "witness_notes_confirmed": "true"}):
        res = arrive(client, before, entry, **wrong)
        assert res.status_code == 400 and LINE not in res.text
        if "arrival_conversation_confirmed" in wrong:
            assert escape(LINE) in res.text and 'name="arrival_conversation_confirmed" value="true" checked' not in res.text
    assert state(client, sid) == before
    move(client, before, A, 2)
    changed = state(client, sid)
    assert arrive(client, before, entry).status_code == 409
    assert arrive(client, changed, entry).status_code == 400
    assert state(client, sid) == changed and arrival_listeners(changed, entry) == [B]
    assert _execute(client, sid, entry).status_code == 201
    assert not state(client, sid).npc_conversations


def test_only_present_known_and_capable_people_can_speak(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client, audience=[A])
    _clock(client, sid)
    for actor in (A, B):
        _move_actor(client, sid, actor)
    entry = _register(client, sid)
    _advance(client, sid)
    current = state(client, sid)
    assert arrival_listeners(current, entry) == [A]
    current.character_states[A].is_unconscious = True
    assert arrival_listeners(current, entry) == []
    current.character_states[A].is_unconscious = False
    current.canonical_state.npc_runtime[entry.npc_id].combat_status = NpcCombatStatus.DEFEATED
    assert arrival_listeners(current, entry) == []
    assert arrive(client, state(client, sid), entry, arrival_listener_id=B).status_code == 400
    monkeypatch.setattr(client.app.state.session_service, "has_role_isolation", lambda _: False)
    assert 'name="arrival_listener_id"' not in client.get(f"/app/sessions/{sid}/keeper").text
    assert arrive(client, state(client, sid), entry).status_code == 403
    assert state(client, sid).npc_schedule == [entry]


def test_duplicate_submission_and_forged_archive_cannot_redirect_a_conversation(client: TestClient) -> None:
    sid, entry = visit(client)
    _advance(client, sid, 40)
    before = state(client, sid)
    path = f"/app/sessions/{sid}/keeper/npcs/{entry.npc_id}/location"
    duplicate = urlencode({"operator_id": before.keeper_id, "expected_state_version": before.state_version,
                           "target_scene_id": entry.target_scene_id, "schedule_id": entry.schedule_id,
                           "reason": PRIVATE, "relocation_confirmed": "true", "arrival_listener_id": A,
                           "arrival_words": LINE, "arrival_conversation_confirmed": "true"})
    assert client.post(path, content=duplicate + "&arrival_listener_id=" + B).status_code == 400
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda who: arrive(client, before, entry, arrival_listener_id=who), (A, B)))
    assert sorted(r.status_code for r in responses) == [303, 409]
    after = state(client, sid)
    assert len(after.npc_conversations) == 1 and after.state_version == before.state_version + 1
    for mode in ("detach", "wrong_scene", "wrong_hearer"):
        data = after.model_copy(deep=True)
        if mode == "detach":
            data.npc_schedule[0].arrival_record_id = None
        elif mode == "wrong_scene":
            data.npc_conversations[0].source_scene_id = data.current_scene.scene_id
        else:
            row = data.npc_conversations[0]
            row.heard_by_actor_ids = [C]
            next(e for e in data.timeline if e.event_id == row.source_event_id).visible_to = [C]
        with pytest.raises(ValidationError):
            SessionState.model_validate_json(data.model_dump_json())
