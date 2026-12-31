from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_npc_investigation import payload, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_fog_harbor_npc_assist import MESSAGE
from tests.test_investigator_travel_request import view
from tests.test_keeper_clock_plan import PRIVATE_PLAN, plan, setup as timed_case, skip
from tests.test_keeper_npc_investigation import _fix_roll, _introduce, _post, _start
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import setup
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_briefing_investigation import SHIFT, shift_case
from tests.test_npc_clue_briefing import SHEN, meet, reply, show
from tests.test_npc_midway import PRIVATE, SENT, begin, notify


def parallel_case(client: TestClient) -> str:
    sid = shift_case(client)
    meet(client, sid, SHEN)
    assert show(client, state(client, sid), MESSAGE) == 303
    assert reply(client, state(client, sid), kind="promise", investigation_plan_id=SHIFT,
                 text="我帮你比对换班签条。") == 303
    for index in (0, -1):
        assert start(client, state(client, sid), index).status_code == 303
    return sid


def test_inn_parallel_tasks_two_private_deliveries_one_shared_clock(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    rolls = _fix_roll(monkeypatch)
    sid = parallel_case(client)
    before = state(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    page = client.get(keeper).text
    progress = page.split('aria-label="分头查访进度"')[1].split("</nav>")[0]
    assert progress.index("阿岚") < progress.index("沈青")
    assert "阿岚 · 阿岚" not in progress and "沈青 · 沈青" not in progress
    assert "8 分钟后中途报信" in progress and "13 分钟后中途报信" in progress
    assert "下一个查访停点在 8 分钟后" in page and 'id="keeper-clock-plan"' in page
    assert plan(client, sid, "start", hours=0, minutes=35, label=PRIVATE_PLAN).status_code == 303
    first = state(client, sid)
    assert first.pending_clock_plan.remaining_minutes == 27
    assert first.canonical_state.world_time_state.elapsed_minutes_total == 8
    assert notify(client, first).status_code == 400
    alan = "今晚哪一班？我等你回话。"
    assert notify(client, first, index=1, message=alan, **{
        "recipient__investigator-1": "false", "recipient__investigator-2": "true",
    }).status_code == 303
    assert "途中已报信" in client.get(keeper).text
    with TestClient(create_app(client.app.state.settings)) as reopened:
        assert notify(reopened, state(reopened, sid), index=1).status_code == 400
        for minute in (13, 15, 25, 35):
            assert plan(reopened, sid, "resume").status_code == 303
            current = state(reopened, sid)
            assert current.canonical_state.world_time_state.elapsed_minutes_total == minute
            remaining = current.pending_clock_plan.remaining_minutes if current.pending_clock_plan else 0
            assert remaining == 35 - minute
            if minute == 13:
                assert notify(reopened, current).status_code == 303
        assert current.canonical_state.world_time_state.game_day == 6
        assert current.canonical_state.world_time_state.minute_of_day == 5
        assert current.scenario.clues == before.scenario.clues
        assert not rolls and all(t.status == "pending" for t in current.npc_investigations)
        for i in range(1, 5):
            data = view(reopened, sid, f"investigator-{i}")
            assert (SENT in data) is (i == 1)
            assert (alan in data) is (i == 2)
            assert PRIVATE_PLAN not in data
            for task in current.npc_investigations:
                assert task.midway_message not in data and task.task_id not in data


def test_authored_private_note_round_trip_and_window(client: TestClient) -> None:
    original = payload()
    old = ScenarioAuthoringDraft.model_validate(original)
    assert "midway_message" not in old.model_dump_json()
    original["npc_investigation_plans"][1]["midway_message"] = PRIVATE
    authored = ScenarioAuthoringDraft.model_validate(original)
    compiled = authored.compile("b" * 32)
    assert export_authored_draft(compiled) == authored
    assert compiled.npc_investigation_plans[1].midway_message == PRIVATE
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("search.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert imported.status_code == 200 and PRIVATE not in imported.text
    rendered = EditorForm(imported.text).values
    assert parse_draft(rendered) == authored
    assert client.post("/app/scenarios/workcopies/save", data=story(rendered)).status_code == 200
    page = client.post("/app/scenarios/preview", data=story(rendered))
    assert page.status_code == 200 and escape(PRIVATE) in page.text and PRIVATE not in page.text
    assert "出发 5 分钟后可报信" in page.text
    fields = draft_form_values(authored)
    assert parse_draft(fields | {"search_8_midway_message": ""}) == old
    for bad in ({"search_8_duration_minutes": "1"}, {"search_8_midway_message": "问" * 401}):
        assert client.post("/app/scenarios/preview", data=story(fields | bad)).status_code == 400


@pytest.mark.parametrize("duration", ["1020", "1022"])
def test_mandatory_stop_never_bypassed_by_same_or_later_midpoint(client: TestClient, duration: str) -> None:
    sid = timed_case(client)
    _introduce(client, sid)
    assert _start(client, state(client, sid), midway_message=PRIVATE, duration_minutes=duration).status_code == 303
    assert plan(client, sid, "start", hours=9, minutes=0, label=PRIVATE_PLAN).status_code == 303
    stopped = state(client, sid)
    assert stopped.pending_clock_plan.remaining_minutes == 30
    assert plan(client, sid, "resume").status_code == 409 and state(client, sid) == stopped
    skip(client, sid, 0)
    assert plan(client, sid, "resume").status_code == 303
    if duration == "1022":
        assert state(client, sid).pending_clock_plan.remaining_minutes == 29
        assert plan(client, sid, "resume").status_code == 303
    final = state(client, sid)
    assert final.canonical_state.world_time_state.elapsed_minutes_total == 540
    assert not final.pending_clock_plan and not final.npc_investigations[0].midway_receipt


def test_resume_can_decline_letter_and_pause_at_delayed_reply(client: TestClient) -> None:
    sid = setup(client, 1)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), midway_message=PRIVATE, reply_delay_minutes="7").status_code == 303
    assert plan(client, sid, "start", hours=1, minutes=0, label=PRIVATE_PLAN).status_code == 303
    assert state(client, sid).pending_clock_plan.remaining_minutes == 45
    assert plan(client, sid, "resume").status_code == 303
    due = state(client, sid)
    assert due.pending_clock_plan.remaining_minutes == 30 and notify(client, due).status_code == 400
    assert _post(client, due, "roll").status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    waiting = state(client, sid)
    assert waiting.pending_clock_plan.remaining_minutes == 23
    task, = waiting.npc_investigations
    assert not task.midway_receipt and task.status == "rolled" and task.report_event_id is None
    assert plan(client, sid, "discard").status_code == 303
    assert state(client, sid).npc_investigations == [task]


def test_cancel_recalculates_and_direct_advance_does_not_pause(client: TestClient) -> None:
    sid = begin(client, 1)
    assert plan(client, sid, "start", hours=1, minutes=0, label=PRIVATE_PLAN).status_code == 303
    assert _post(client, state(client, sid), "cancel", reason="临时折返").status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    final = state(client, sid)
    assert not final.pending_clock_plan and final.canonical_state.world_time_state.elapsed_minutes_total == 60
    assert _start(client, final, midway_message=PRIVATE).status_code == 303
    _advance(client, sid, 35)
    assert state(client, sid).canonical_state.world_time_state.elapsed_minutes_total == 95
    assert notify(client, state(client, sid), index=1).status_code == 400
