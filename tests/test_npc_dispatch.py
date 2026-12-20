from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application import npc_investigation
from coc_runner.domain.models import SessionState, ViewerRole, VisibilityScope
from coc_runner.domain.npc_agenda import next_searches, search_priorities
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_npc_assist import MESSAGE
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _fields, _fix_roll
from tests.test_npc_agenda import choose
from tests.test_npc_briefing_investigation import SHIFT, shift_case
from tests.test_npc_clue_briefing import SHEN, meet, reply, show
from tests.test_npc_investigation_promises import follow
from tests.test_npc_midway import notify

LEDGER = "fog_harbor.search.shen_ledger"


def assembled(client: TestClient) -> str:
    sid = shift_case(client)
    meet(client, sid, SHEN)
    assert show(client, state(client, sid), MESSAGE) == 303
    assert reply(client, state(client, sid), kind="promise", investigation_plan_id=SHIFT,
                 text="我帮你比对换班签条。") == 303
    return sid


def path(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/npc-investigation/dispatch"


def dispatch(client: TestClient, current: SessionState, *ids: str, **values: str) -> Response:
    fields = [*_fields(current, **values).items(), *((f"assign__{key}", "true") for key in ids)]
    return client.post(path(current.session_id), content=urlencode(fields), follow_redirects=False,
                       headers={"content-type": "application/x-www-form-urlencoded"})


def test_four_players_split_searches_start_together_keep_distinct_private_clocks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch)
    sid = assembled(client)
    assert choose(client, state(client, sid), 0).status_code == 303
    ready = state(client, sid)
    assert [row.plan.plan_id for row in next_searches(ready) if not row.blocker] == [LEDGER, SHIFT]
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "data-npc-dispatch" in page and "核对安排与检定" in page
    assert all(f'name="assign__{key}" value="true" />' in page for key in (SHIFT, LEDGER))
    assert dispatch(client, ready, SHIFT, LEDGER).status_code == 303
    assert dispatch(client, ready, LEDGER).status_code == 409
    saved = state(client, sid)
    assert saved.state_version == ready.state_version + 1 and not search_priorities(saved)
    assert saved.canonical_state == ready.canonical_state and saved.npc_conversations == ready.npc_conversations
    assert [(t.source_plan_id, t.start_elapsed, t.due_elapsed, t.status) for t in saved.npc_investigations] == [
        (LEDGER, 0, 25, "pending"), (SHIFT, 0, 15, "pending"),
    ]
    events = saved.timeline[len(ready.timeline):]
    assert [e.structured_payload["task_id"] for e in events] == [t.task_id for t in saved.npc_investigations]
    assert all(e.visibility_scope == VisibilityScope.KP_ONLY and not e.visible_to for e in events)
    service = client.app.state.session_service
    public = [service.export_readable_session_record(sid).model_dump_json()]
    for actor in saved.participants:
        public.append(service.get_session_view(sid, viewer_id=actor.actor_id,
                                              viewer_role=ViewerRole.INVESTIGATOR).model_dump_json())
        public.append(client.get(f"/app/sessions/{sid}/investigator/{actor.actor_id}/recap").text)
    assert all(value not in body for body in public for value in (
        SHIFT, LEDGER, "assign__", "同伴下一步", *(t.assignment for t in saved.npc_investigations),
    ))
    assert plan(client, sid, "start", hours=0, minutes=35, label="守在柜台等消息").status_code == 303
    first = state(client, sid)
    assert first.pending_clock_plan.remaining_minutes == 27
    assert notify(client, first, index=0).status_code == 400
    assert notify(client, first, index=1).status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    second = state(client, sid)
    assert second.pending_clock_plan.remaining_minutes == 22 and not calls
    assert second.npc_investigations[1].midway_receipt.elapsed == 8
    assert notify(client, second, index=0).status_code == 303


def test_only_explicit_valid_rows_and_confirmation_are_accepted(client: TestClient) -> None:
    sid = assembled(client)
    current = state(client, sid)
    for ids in ((), (LEDGER, SHIFT, SHIFT), (SHIFT, "not-here"), (LEDGER, "../x"), ("",)):
        assert dispatch(client, current, *ids).status_code == 400
    for extra in ({"confirmed": "false"}, {"duration_minutes": "0"}, {"assign__" + LEDGER: "false"},
                  {"recipient__investigator-1": "true"}):
        assert dispatch(client, current, SHIFT, **extra).status_code == 400
    assert state(client, sid) == current
    assert follow(client, current, "closed", "顾不上这件事了。").status_code == 303
    after = state(client, sid)
    assert dispatch(client, current, LEDGER, SHIFT).status_code == 409
    assert dispatch(client, after, LEDGER, SHIFT).status_code == 400
    assert state(client, sid) == after
    assert dispatch(client, after, LEDGER).status_code == 303
    assert [t.source_plan_id for t in state(client, sid).npc_investigations] == [LEDGER]


def test_staging_error_and_two_tabs_never_leave_half_a_group(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = assembled(client)
    ready = state(client, sid)
    original = npc_investigation._stage_task

    def interrupted(*args: Any, **kwargs: Any) -> None:
        original(*args, **kwargs)
        if len(args[1].npc_investigations) == 2:
            raise ValueError("模拟第二项登记中断")

    with monkeypatch.context() as m:
        m.setattr(npc_investigation, "_stage_task", interrupted)
        assert dispatch(client, ready, LEDGER, SHIFT).status_code == 400
        assert state(client, sid) == ready
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: dispatch(client, ready, LEDGER, SHIFT).status_code, range(2)))
    assert sorted(results) == [303, 409]
    saved = state(client, sid)
    assert len(saved.npc_investigations) == 2 and saved.state_version == ready.state_version + 1


def test_group_is_keeper_only_and_same_origin(client: TestClient) -> None:
    origin = "http://127.0.0.1:8891"
    app = client.app
    sid = assembled(client)

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        for browser, role in ((keeper, "keeper"), (player, "investigator-1")):
            join = f"/app/sessions/{sid}/join"
            assert browser.get(join).status_code == 200
            code = app.state.session_role_access.code_for(sid, role)
            assert browser.post(join, data={"code": code}, follow_redirects=False).status_code == 303
        now = state(keeper, sid)
        assert keeper.post(path(sid), data=_fields(now, **{"assign__" + SHIFT: "true"}),
                           headers={"origin": "http://foreign.test"}).status_code == 403
        denied = dispatch(player, now, LEDGER, SHIFT)
        assert denied.status_code == 403 and "同伴下一步" not in denied.text
        assert state(keeper, sid) == now
        assert dispatch(keeper, now, SHIFT).status_code == 303
        assert [t.source_plan_id for t in state(keeper, sid).npc_investigations] == [SHIFT]
