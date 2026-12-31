from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_travel_request import view
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _fields, _fix_roll, _introduce, _post, _start
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import setup
from tests.test_npc_midway import FIRST, PRIVATE, SECOND, SENT, begin, notify

REASON = "去取秘密名单 <script>甲</script>"


def other(client: TestClient, current: SessionState, decision: str, **kwargs: str) -> Response:
    task = current.npc_investigations[1]
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-investigation/{task.task_id}/{decision}",
                       data=_fields(current, **kwargs), follow_redirects=False)


@pytest.mark.parametrize("minutes", [5, 18])
def test_worked_time_survives_midnight_restart_and_two_interruptions(
    client: TestClient, minutes: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch)
    sid = setup(client, 2)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), midway_message=PRIVATE, reply_delay_minutes="7").status_code == 303
    keeper = f"/app/sessions/{sid}/keeper"
    _advance(client, sid, minutes)
    if minutes == 18:
        assert notify(client, state(client, sid)).status_code == 303
    before = state(client, sid)
    assert _post(client, before, "suspend", reason=REASON).status_code == 303
    frozen = state(client, sid)
    assert frozen.canonical_state == before.canonical_state and frozen.scenario == before.scenario
    assert frozen.authoritative_actions == before.authoritative_actions
    assert plan(client, sid, "start", hours=1, minutes=0, label="赶去码头").status_code == 303
    held = state(client, sid)
    assert not held.pending_clock_plan
    task, = held.npc_investigations
    assert task.status == "suspended" and task.worked_minutes(60 + minutes) == minutes
    page = client.get(keeper).text
    assert escape(REASON) in page and REASON not in page and "data-resume-search" in page
    assert "data-midway-message" not in page and "预计回信：" not in page
    assert f"还需 {30 - minutes} 分钟" in page
    for action in ("roll", "suspend"):
        assert _post(client, held, action, **({"reason": "再停一次"} if action == "suspend" else {})).status_code == 400
    assert notify(client, held).status_code == 400
    assert state(client, sid) == held and not calls
    with TestClient(create_app(client.app.state.settings)) as reopened:
        assert state(reopened, sid) == held
        assert _post(reopened, held, "resume").status_code == 303
        current = state(reopened, sid)
        task, = current.npc_investigations
        assert (task.start_elapsed, task.due_day, task.due_minute, task.reply_elapsed) == (0, 6, 60, 97)
        if minutes == 5:
            assert notify(reopened, current).status_code == 400
            assert plan(reopened, sid, "start", hours=0, minutes=15, label="等消息").status_code == 303
            at_half = state(reopened, sid)
            assert at_half.pending_clock_plan.remaining_minutes == 5
            assert notify(reopened, at_half).status_code == 303
            assert plan(reopened, sid, "discard").status_code == 303
        else:
            assert notify(reopened, current).status_code == 400
        assert _post(reopened, state(reopened, sid), "suspend", reason="再等一班船").status_code == 303
        _advance(reopened, sid, 9)
        assert _post(reopened, state(reopened, sid), "resume").status_code == 303
        current = state(reopened, sid)
        assert len(current.npc_investigations[0].breaks) == 2
        assert notify(reopened, current).status_code == 400
        _advance(reopened, sid, 98 - current.canonical_state.world_time_state.elapsed_minutes_total)
        assert _post(reopened, state(reopened, sid), "roll").status_code == 400 and not calls
        _advance(reopened, sid, 1)
        due = state(reopened, sid)
        assert _post(reopened, due, "suspend", reason="不能再停").status_code == 400
        assert _post(reopened, due, "roll").status_code == 303 and calls == [60]
        rolled = state(reopened, sid)
        assert rolled.npc_investigations[0].reply_elapsed == 106
        assert _post(reopened, rolled, "withhold", reason="还没收到").status_code == 400
        _advance(reopened, sid, 7)
        assert _post(reopened, state(reopened, sid), "withhold", reason="不交付").status_code == 303
        for actor in (FIRST, SECOND):
            data = view(reopened, sid, actor)
            assert (SENT in data) is (actor == FIRST)
            assert "秘密名单" not in data and "再等一班船" not in data and task.task_id not in data
            assert "秘密名单" not in reopened.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text


def test_pause_frees_one_slot_but_resume_cannot_double_book_or_replay(client: TestClient) -> None:
    sid = begin(client, 1)
    initial = state(client, sid)
    for invalid in ({"reason": "长" * 301}, {"reason": REASON, "confirmed": "false"}, {"reason": REASON, "stopped_at": "5"}):
        assert _post(client, initial, "suspend", **invalid).status_code == 400
    assert state(client, sid) == initial
    assert _post(client, initial, "suspend", reason=REASON).status_code == 303
    assert _start(client, state(client, sid), assignment="去办另一件急事", clue_id="").status_code == 303
    busy = state(client, sid)
    assert _post(client, busy, "resume").status_code == 400
    keeper = f"/app/sessions/{sid}/keeper"
    assert "data-resume-search" not in client.get(keeper).text
    _advance(client, sid, 12)
    assert other(client, state(client, sid), "suspend", reason="改期").status_code == 303
    current = state(client, sid)
    assert _post(client, current, "resume", remaining_minutes="0").status_code == 400
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: _post(client, current, "resume").status_code, range(2)))
    assert sorted(statuses) == [303, 409]
    resumed = state(client, sid)
    first, second = resumed.npc_investigations
    assert (first.due_elapsed, second.worked_minutes(12)) == (43, 12)
    assert other(client, resumed, "resume").status_code == 400
    assert other(client, resumed, "cancel", reason="已撤回").status_code == 303
    assert other(client, state(client, sid), "resume").status_code == 400
    assert state(client, sid).npc_investigations[0] == first


def test_import_rejects_forged_pause_receipts_and_order(client: TestClient) -> None:
    sid = begin(client, 2)
    _advance(client, sid, 16)
    assert notify(client, state(client, sid)).status_code == 303
    assert _post(client, state(client, sid), "suspend", reason=REASON).status_code == 303
    _advance(client, sid, 10)
    assert _post(client, state(client, sid), "resume").status_code == 303
    current = state(client, sid)
    assert SessionState.model_validate_json(current.model_dump_json()) == current
    for defect in ("strip", "missing", "scope", "actor", "time", "reason", "swap", "due", "during", "ref"):
        data = current.model_dump(mode="json")
        task = data["npc_investigations"][0]
        gap = task["breaks"][0]
        events = data["timeline"]
        if defect == "strip":
            data["npc_investigations"].clear()
        elif defect == "missing":
            task.pop("breaks")
        elif defect == "scope":
            events[-3]["visibility_scope"] = "public"
        elif defect == "actor":
            events[-1]["actor_id"] = SECOND
        elif defect == "time":
            gap["stopped_at"] += 1
        elif defect == "reason":
            gap["reason"] = "篡改原因"
        elif defect == "swap":
            events[-3], events[-1] = events[-1], events[-3]
        elif defect == "due":
            task["due_minute"] -= 1
        elif defect == "during":
            events[-4], events[-3] = events[-3], events[-4]
        else:
            events[-1]["structured_payload"]["task_id"] = "wrong"
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_keeper_only_interruptions(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'hold.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = begin(keeper, 2)
        player.get(f"/app/sessions/{sid}/join")
        player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, FIRST)})
        for action, opts in (("suspend", {"reason": REASON}), ("resume", {})):
            now = state(keeper, sid)
            route = f"/app/sessions/{sid}/keeper/npc-investigation/{now.npc_investigations[0].task_id}/{action}"
            assert keeper.post(route, data=_fields(now, **opts), headers={"origin": "http://foreign.test"}).status_code == 403
            denied = _post(player, now, action, **opts)
            assert denied.status_code == 403 and "秘密名单" not in denied.text
            assert state(keeper, sid) == now
            assert _post(keeper, now, action, **opts).status_code == 303
