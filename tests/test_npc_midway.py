from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.config import Settings
from coc_runner.domain.models import ParticipantAttendanceState, SessionState
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_travel_request import view
from tests.test_keeper_npc_investigation import REPORT, SECRET, _fields, _fix_roll, _introduce, _post, _start
from tests.test_keeper_npc_relocation import _save
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import move, setup

PRIVATE = "未核对的草稿</textarea><script>bad()</script>"
SENT = "有人在取挂号信，等我一会儿。<b>先别进门。</b>"
FIRST = "investigator-1"
SECOND = "investigator-2"


def begin(client: TestClient, count: int, *, private: bool = False) -> str:
    sid = setup(client, count)
    _introduce(client, sid, only_first=private)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), midway_message=PRIVATE, duration_minutes="31").status_code == 303
    return sid


def notify(client: TestClient, current: SessionState, *, index: int = 0, **options: str) -> Response:
    task = current.npc_investigations[index]
    fields = _fields(current, message=SENT, contact_confirmed="true", **{"recipient__investigator-1": "true"})
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-investigation/{task.task_id}/midway",
                       data=fields | options, follow_redirects=False)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_edited_midway_message_is_not_a_result_or_clue(
    client: TestClient, count: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = begin(client, count)
    move(client, state(client, sid), FIRST, 1)
    keeper = f"/app/sessions/{sid}/keeper"
    _advance(client, sid, 15)
    early = state(client, sid)
    assert notify(client, early).status_code == 400 and state(client, sid) == early
    assert "data-midway-message" not in client.get(keeper).text
    _advance(client, sid, 1)
    current = state(client, sid)
    page = client.get(keeper).text
    assert "data-midway-message" in page and escape(PRIVATE) in page and PRIVATE not in page
    assert PRIVATE not in view(client, sid, FIRST)
    assert notify(client, current).status_code == 303
    sent = state(client, sid)
    task, = sent.npc_investigations
    assert task.status == "pending" and not task.roll and not calls
    assert task.midway_receipt.recipients == (FIRST,) and task.midway_receipt.elapsed == 16
    event = sent.timeline[-1]
    assert event.event_id == task.midway_receipt.event_id and event.visible_to == [FIRST]
    assert event.recorded_world_time.minute_of_day == 23 * 60 + 46
    assert sent.scenario == current.scenario and sent.canonical_state == current.canonical_state
    assert sent.authoritative_actions == current.authoritative_actions and sent.progress_state == current.progress_state
    assert notify(client, sent).status_code == 400
    assert _post(client, sent, "roll").status_code == 400 and not calls
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == sent
        assert "data-midway-message" not in resumed.get(keeper).text
        for i in range(1, count + 1):
            actor = f"investigator-{i}"
            data = view(resumed, sid, actor)
            assert (SENT in data) is (i == 1)
            for secret in (SECRET, task.task_id, "midway_receipt", "未核对的草稿"):
                assert secret not in data
            player = f"/app/sessions/{sid}/investigator/{actor}"
            html = resumed.get(player).text
            assert ("data-midway-letters" in html) is (i == 1)
            assert SENT not in html and (escape(SENT) in html) is (i == 1)
            assert (escape(SENT) in resumed.get(player + "/recap").text) is (i == 1)
        _advance(resumed, sid, 15)
        assert _post(resumed, state(resumed, sid), "roll").status_code == 303 and calls == [60]
        target = SECOND if count > 1 else FIRST
        assert _post(resumed, state(resumed, sid), "report", delivery="remote", narration=REPORT,
                     share_linked_clue="true", **{f"recipient__{target}": "true"}).status_code == 303
        final = state(resumed, sid)
        assert final.scenario.clues[0].owner_actor_ids == [target]
        assert final.npc_investigations[0].midway_receipt == task.midway_receipt
        assert REPORT in view(resumed, sid, target)
        if count > 1:
            assert REPORT not in view(resumed, sid, FIRST) and SENT not in view(resumed, sid, SECOND)


def test_one_send_only_with_real_contact_and_current_recipients(client: TestClient) -> None:
    sid = begin(client, 3, private=True)
    _advance(client, sid, 20)
    current = state(client, sid)
    for invalid in ({"contact_confirmed": "false"}, {"confirmed": "false"}, {"share_linked_clue": "true"},
                    {"message": " "}, {"message": "x" * 401}, {"recipient__investigator-1": "false"},
                    {"recipient__investigator-2": "true"}, {"recipient__stranger": "true"}):
        assert notify(client, current, **invalid).status_code == 400
    assert state(client, sid) == current
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: notify(client, current).status_code, range(2)))
    assert statuses == [303, 409]
    stale = notify(client, current, message="未送达的第二条")
    assert stale.status_code == 409 and "未送达的第二条" in stale.text and stale.headers["cache-control"] == "no-store"
    sent = state(client, sid)
    assert sent.state_version == current.state_version + 1
    assert "未送达的第二条" not in sent.model_dump_json()
    assert _post(client, sent, "cancel", reason="邮局下班").status_code == 303
    assert SENT in view(client, sid, FIRST)
    assert notify(client, state(client, sid)).status_code == 400


def test_away_too_late_or_unplanned_never_sends(client: TestClient) -> None:
    sid = begin(client, 2)
    _advance(client, sid, 30)
    before = state(client, sid)
    before.participant_attendance[FIRST] = ParticipantAttendanceState(
        actor_id=FIRST, status="absent", absence_reason="离桌", updated_by_operator_id=before.keeper_id,
    )
    _save(client, sid, before)
    assert notify(client, state(client, sid)).status_code == 400
    _advance(client, sid, 1)
    due = state(client, sid)
    assert notify(client, due, **{"recipient__investigator-1": "false", "recipient__investigator-2": "true"}).status_code == 400
    assert state(client, sid) == due and not due.npc_investigations[0].midway_receipt
    assert "data-midway-message" not in client.get(f"/app/sessions/{sid}/keeper").text
    assert _post(client, due, "cancel", reason="结束").status_code == 303
    current = state(client, sid)
    assert _start(client, current, midway_message=PRIVATE, duration_minutes="1").status_code == 400
    assert _start(client, current).status_code == 303
    _advance(client, sid, 20)
    assert notify(client, state(client, sid), index=1,
                  **{"recipient__investigator-1": "false", "recipient__investigator-2": "true"}).status_code == 400


def test_reject_rewritten_audience_timing_and_message_after_restart(client: TestClient) -> None:
    sid = begin(client, 2)
    _advance(client, sid, 17)
    assert notify(client, state(client, sid), **{"recipient__investigator-2": "true"}).status_code == 303
    _advance(client, sid, 5)
    current = state(client, sid)
    assert current.npc_investigations[0].midway_receipt.recipients == (FIRST, SECOND)
    for defect in ("missing", "scope", "actor", "time", "text", "payload", "changed_stamp", "no_task"):
        data = current.model_dump(mode="json")
        task = data["npc_investigations"][0]
        event = data["timeline"][-2]
        if defect == "missing":
            task.pop("midway_receipt")
        elif defect == "no_task":
            data["npc_investigations"].clear()
        elif defect == "scope":
            event["visibility_scope"] = "public"
        elif defect == "actor":
            event["visible_to"] = [FIRST]
        elif defect == "time":
            task["midway_receipt"]["elapsed"] = 16
        elif defect == "text":
            event["text"] = "不曾收到的话"
        elif defect == "payload":
            event["structured_payload"]["task_id"] = task["task_id"]
        else:
            event["recorded_world_time"]["minute_of_day"] -= 1
        with pytest.raises(ValidationError, match="中途报信"):
            SessionState.model_validate(data)


def test_only_keeper_can_dispatch_and_no_cross_origin(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'midway.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = begin(keeper, 2)
        _advance(keeper, sid, 16)
        current = state(keeper, sid)
        player.get(f"/app/sessions/{sid}/join")
        player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, FIRST)})
        denied = notify(player, current)
        assert denied.status_code == 403 and PRIVATE not in denied.text
        route = f"/app/sessions/{sid}/keeper/npc-investigation/{current.npc_investigations[0].task_id}/midway"
        assert keeper.post(route, data=_fields(current), headers={"origin": "http://foreign.test"}).status_code == 403
        assert state(keeper, sid) == current
