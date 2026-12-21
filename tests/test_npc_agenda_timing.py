from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.npc_agenda import next_priority_stop, next_searches
from coc_runner.main import create_app
from tests.test_authored_npc_investigation import start
from tests.test_authored_npc_schedule import state
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _post
from tests.test_keeper_npc_schedule import _advance
from tests.test_npc_agenda import choose
from tests.test_npc_dispatch import dispatch
from tests.test_npc_investigation_routes import fixed_total
from tests.test_npc_investigation_timing import mail_case


def test_priority_window_is_inclusive_and_only_holds_remaining_time(client: TestClient) -> None:
    title = "问邮局 <对岸>&时间"
    sid = mail_case(client, count=1, title=title)
    url = f"/app/sessions/{sid}/keeper"
    assert "仅提醒，不会自动停表" in client.get(url).text
    assert choose(client, state(client, sid), 1).status_code == 303
    ready = state(client, sid)
    key = ready.scenario.npc_investigation_plans[1].plan_id
    html = client.get(url).text
    assert "优先待办：" + escape(title) in html and title not in html
    assert "下一个查访停点在 1 分钟后" in html and "核对优先待办" in html
    assert f'name="assign__{key}"' not in html
    assert dispatch(client, ready, key).status_code == 400
    assert plan(client, sid, "start", hours=0, minutes=15, label="等对岸来电").status_code == 303
    opened = state(client, sid)
    assert opened.pending_clock_plan.remaining_minutes == 14 and not opened.npc_investigations
    assert "1 项优先待办可以出发" in client.get(url).text
    assert next_priority_stop(opened).minutes == 4
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert plan(resumed, sid, "resume").status_code == 303
        deadline = state(resumed, sid)
        assert deadline.pending_clock_plan.remaining_minutes == 10
        assert deadline.canonical_state.world_time_state.elapsed_minutes_total == 5
        assert not next_priority_stop(deadline) and not deadline.npc_investigations
        assert dispatch(resumed, opened, key).status_code == 409
        assert dispatch(resumed, deadline, key).status_code == 303
        assert plan(resumed, sid, "resume").status_code == 303
        finished = state(resumed, sid)
        task, = finished.npc_investigations
        assert task.start_elapsed == 5 and task.status == "pending" and task.roll is None
        assert not finished.pending_clock_plan and finished.canonical_state.world_time_state.elapsed_minutes_total == 15
        assert "项优先待办可以出发" not in resumed.get(url).text


@pytest.mark.parametrize("mode", ["clear", "direct", "ignore"])
def test_can_pass_a_window_without_approving_anything(client: TestClient, mode: str) -> None:
    sid = mail_case(client, earliest_start={"day": 1, "time": "23:35"})
    assert choose(client, state(client, sid), 1).status_code == 303
    if mode == "direct":
        _advance(client, sid, 10)
    else:
        if mode == "clear":
            assert choose(client, state(client, sid), 1, clear=True).status_code == 303
        assert plan(client, sid, "start", hours=0, minutes=10, label="转去看码头").status_code == 303
        if mode == "ignore":
            assert state(client, sid).pending_clock_plan.remaining_minutes == 5
            assert plan(client, sid, "resume").status_code == 303
    now = state(client, sid)
    assert now.canonical_state.world_time_state.elapsed_minutes_total == 10
    assert not now.npc_investigations and not now.pending_clock_plan and not next_priority_stop(now)
    assert start(client, now, 1).status_code == 400


@pytest.mark.parametrize("total, opens", [(32, False), (40, True)])
def test_priority_waits_for_roll_then_reply_not_disclosed_branch(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, opens: bool,
) -> None:
    calls = fixed_total(monkeypatch, total)
    sid = mail_case(client, count=3)
    _advance(client, sid, 1)
    assert start(client, state(client, sid), 1).status_code == 303
    assert choose(client, state(client, sid), 2).status_code == 303
    assert plan(client, sid, "start", hours=1, minutes=0, label="等候两岸消息").status_code == 303
    due = state(client, sid)
    assert due.pending_clock_plan.remaining_minutes == 50 and not calls
    assert _post(client, due, "roll").status_code == 303
    rolled = state(client, sid)
    option, = next_searches(rolled)
    assert "等待上一项回信" in option.blocker and next_priority_stop(rolled).minutes == 30
    assert dispatch(client, rolled, option.plan.plan_id).status_code == 400
    assert plan(client, sid, "resume").status_code == 303
    arrived = state(client, sid)
    assert arrived.pending_clock_plan.remaining_minutes == 20 and not next_priority_stop(arrived)
    assert arrived.canonical_state.world_time_state.elapsed_minutes_total == 41
    assert not arrived.npc_investigations[0].report_elapsed and calls == [65]
    assert bool(next_searches(arrived)[0].blocker) is not opens
    assert dispatch(client, arrived, option.plan.plan_id).status_code == (303 if opens else 400)
    assert plan(client, sid, "resume").status_code == 303
    assert not state(client, sid).pending_clock_plan
