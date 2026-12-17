from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.api.web_npc_investigation import npc_investigation_attention, render_investigation_clock_hint
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_investigation import prepared_path, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fields, _introduce, _post, _start
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_investigation_routes import fixed_total, routes
from tests.test_original_scenario_authoring import create, form_payload


NOTE = "对岸复电：售票底单比挂钟慢了十二分钟。"


def mail_draft(**changes: Any) -> ScenarioAuthoringDraft:
    data = routes().model_dump()
    first = data["npc_investigation_plans"][1]
    first.update(earliest_start={"day": 1, "time": "23:31"}, latest_start={"day": 1, "time": "23:35"},
                 reply_delay_minutes=30, title="请老陈向对岸发电报")
    first.update(changes)
    return ScenarioAuthoringDraft.model_validate(data)


def mail_case(client: TestClient, *, count: int = 2, **changes: Any) -> str:
    sid = create(client, form_payload(count=count) | draft_form_values(mail_draft(**changes)))
    current = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    _introduce(client, sid)
    assert clock(client, sid, day=5).status_code == 201
    return sid


def send(client: TestClient, sid: str, *, waited: int = 10) -> SessionState:
    _advance(client, sid, minutes=1)
    assert start(client, state(client, sid), 1).status_code == 303
    _advance(client, sid, minutes=waited)
    assert _post(client, state(client, sid), "roll").status_code == 303
    return state(client, sid)


def report(client: TestClient, current: SessionState) -> int:
    return _post(client, current, "report", narration=NOTE, delivery="remote",
                 **{"recipient__investigator-1": "true"}).status_code


def attention(current: SessionState) -> int:
    return npc_investigation_attention(current.model_dump(mode="json"))


def test_time_fields_round_trip_and_preserve_partial_workcopy(client: TestClient) -> None:
    draft = mail_draft(reply_delay_minutes=1080)
    assert export_authored_draft(draft.compile("b" * 32)) == draft
    assert parse_draft(draft_form_values(draft)) == draft
    assert "reply_delay_minutes" not in routes().model_dump_json()
    loaded = client.post("/app/scenarios/import", files={
        "scenario_file": ("mail.json", draft.model_dump_json().encode(), "application/json"),
    })
    assert loaded.status_code == 200
    fields = EditorForm(loaded.text).values
    assert parse_draft(fields) == draft
    preview = client.post("/app/scenarios/preview", data=fields)
    assert "本案第 1 日 23:31" in preview.text and "办完后等回信 18 小时" in preview.text
    invalid = client.post("/app/scenarios/preview", data=fields | {"search_8_latest_time": "24:30"})
    assert invalid.status_code == 400 and "24 小时时刻" in invalid.text and "最晚出发 / 时刻" in invalid.text
    fields["search_8_latest_time"] = ""
    assert client.post("/app/scenarios/preview", data=fields).status_code == 400
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        opened = resumed.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        restored = EditorForm(opened.text).values
        assert restored["search_8_latest_day"] == "1" and restored["search_8_latest_time"] == ""
        assert parse_draft(restored | {"search_8_latest_time": "23:35"}) == draft


@pytest.mark.parametrize("invalid", [
    {"earliest_start": {"day": True, "time": "00:00"}}, {"latest_start": {"day": 0, "time": "12:00"}},
    {"earliest_start": {"day": 1, "time": "24:00"}}, {"latest_start": {"day": 1, "time": "23:60"}},
    {"latest_start": {"day": 1, "time": "23:30"}}, {"reply_delay_minutes": -1},
    {"reply_delay_minutes": 10081}, {"reply_delay_minutes": True},
])
def test_invalid_windows_and_delays_fail_closed(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        mail_draft(**invalid)


def test_impossible_chain_accounts_for_every_delay_and_duration() -> None:
    data = mail_draft().model_dump()
    last = data["npc_investigation_plans"][3]
    # 23:31 + 10 work + 30 wait + 25 work = 00:36 the following day.
    last["latest_start"] = {"day": 2, "time": "00:35"}
    with pytest.raises(ValidationError, match="前置查访"):
        ScenarioAuthoringDraft.model_validate(data)
    last["latest_start"]["time"] = "00:36"
    ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("elapsed, allowed", [(0, False), (1, True), (5, True), (6, False)])
def test_case_relative_inclusive_departure_only(client: TestClient, elapsed: int, allowed: bool) -> None:
    sid = mail_case(client, count=1)
    if elapsed:
        _advance(client, sid, minutes=elapsed)
    initial = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "最早 第 5 日 23:31" in page and "最晚 第 5 日 23:35" in page
    if elapsed == 0:
        assert "查访提醒 · 第 5 日 23:31（还差 1 分钟）" in page
    if elapsed == 1:
        assert "查访提醒 · 第 5 日 23:35（还差 4 分钟）" in page
    if elapsed == 5:
        assert "即将截止" in page
    assert (prepared_path(initial, 1) in page) == allowed
    assert start(client, initial, 1, reply_delay_minutes="0").status_code == 400
    forged = _start(client, initial, assignment=initial.scenario.npc_investigation_plans[1].assignment, clue_id="")
    assert forged.status_code == 400 and "时间约定" in forged.text
    response = start(client, initial, 1)
    if allowed:
        assert response.status_code == 303
        assert state(client, sid).npc_investigations[0].reply_delay_minutes == 30
    else:
        assert response.status_code == 400 and state(client, sid) == initial
        assert ("已错过出发时段" if elapsed else "尚未开放") in page


def test_single_minute_window_after_midnight_escapes_private_clock_hint(client: TestClient) -> None:
    point = {"day": 2, "time": "00:02"}
    sid = mail_case(client, title="<script>private</script>", earliest_start=point, latest_start=point)
    before = state(client, sid)
    hint = render_investigation_clock_hint(before.model_dump(mode="json"))
    assert "第 6 日 00:02" in hint and "还差 32 分钟" in hint and hint.count("仅此时可出发") == 1
    assert "<script>" not in hint and "&lt;script&gt;" in hint
    assert start(client, before, 1).status_code == 400
    _advance(client, sid, minutes=32)
    assert start(client, state(client, sid), 1).status_code == 303


def test_reply_survives_restart_and_is_not_an_automatic_report(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = fixed_total(monkeypatch, 40)
    sid = mail_case(client, count=4)
    sent = send(client, sid)
    first, = sent.npc_investigations
    assert first.status == "rolled" and first.reply_label() == "第 6 日 00:11"
    assert attention(sent) == 0
    keeper_url = f"/app/sessions/{sid}/keeper"
    waiting = client.get(keeper_url).text
    assert "等待回信" in waiting and "还需 30 分钟" in waiting
    assert "查访提醒 · 第 6 日 00:11（还差 30 分钟）" in waiting
    assert f"{first.task_id}/report" not in waiting and f"{first.task_id}/withhold" not in waiting
    assert "后续方向：" not in waiting
    assert all(prepared_path(sent, i) not in waiting for i in (0, 2))
    assert _post(client, sent, "withhold", reason="尚未收到").status_code == 400
    assert start(client, sent, 0).status_code == start(client, sent, 2).status_code == 400
    assert report(client, sent) == 400 and state(client, sid) == sent
    _advance(client, sid, minutes=29)
    before = state(client, sid)
    assert report(client, before) == 400 and attention(before) == 0
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == before
        assert start(resumed, before, 2).status_code == 400
        _advance(resumed, sid, minutes=1)
        ready = state(resumed, sid)
        assert ready.npc_investigations == sent.npc_investigations and attention(ready) == 1
        assert ready.progress_state == sent.progress_state and calls == [65]
        page = resumed.get(keeper_url).text
        assert "回信已到，待核对" in page and f"{first.task_id}/report" in page
        assert prepared_path(ready, 2) in page and prepared_path(ready, 0) not in page
        assert report(resumed, before) in (400, 409)
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(lambda _: report(resumed, ready), range(2))) == [303, 409]
        final = state(resumed, sid)
        assert final.npc_investigations[0].report_elapsed == 41 and attention(final) == 0
        assert start(resumed, final, 2).status_code == 303
        service = resumed.app.state.session_service
        for number in range(1, 5):
            view = service.get_session_view(sid, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR)
            public = view.model_dump_json()
            assert (NOTE in public) == (number == 1)
            assert all(word not in public for word in ("请老陈向对岸发电报", "reply_delay_minutes", "report_elapsed",
                                                       "earliest_start", "latest_start", first.task_id))
        assert calls == [65]


def test_separate_errand_while_awaiting_reply_and_autosave_resume(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_total(monkeypatch, 22)
    sid = mail_case(client, reply_delay_minutes=1080)
    sent = send(client, sid)
    assert _start(client, sent, assignment="趁空问问搬运工", clue_id="", duration_minutes="20").status_code == 303
    current = state(client, sid)
    assert [task.status for task in current.npc_investigations] == ["rolled", "pending"]
    assert "还差 20 分钟" in render_investigation_clock_hint(current.model_dump(mode="json"))
    save = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, fields = restore_form(client, sid, "autosave", save.snapshot_id)
    restored = client.post(path, data=fields | {"expected_snapshot_version": str(save.version)}, follow_redirects=False)
    assert restored.status_code == 303
    copy_id = restored.headers["location"].split("/")[3]
    assert copy_id != sid
    _advance(client, copy_id, minutes=1079)
    hint = render_investigation_clock_hint(state(client, copy_id).model_dump(mode="json"))
    assert "1 项查访已到点" in hint and "还差 1 分钟" in hint
    assert report(client, state(client, copy_id)) == 400
    _advance(client, copy_id, minutes=1)
    assert report(client, state(client, copy_id)) == 303
    assert state(client, sid) == current


def test_late_settlement_does_not_restart_wait_and_bad_save_fails_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_total(monkeypatch, 40)
    sid = mail_case(client)
    received = send(client, sid, waited=55)
    assert report(client, received) == 303
    assert start(client, state(client, sid), 2).status_code == 303
    current = state(client, sid)
    assert current.npc_investigations[0].report_elapsed == 56
    for index, field, value in ((0, "reply_delay_minutes", 0), (0, "report_elapsed", 40), (0, "report_elapsed", 57),
                                (0, "due_minute", 0), (0, "start_elapsed", 0), (1, "start_elapsed", 40)):
        forged = current.model_dump(mode="json")
        forged["npc_investigations"][index][field] = value
        with pytest.raises(ValidationError):
            SessionState.model_validate(forged)


def test_unplanned_delayed_reply_also_needs_keeper_decision(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_total(monkeypatch, 32)
    sid = mail_case(client, earliest_start=None, latest_start=None)
    current = state(client, sid)
    assert _start(client, current, reply_delay_minutes="-1", clue_id="").status_code == 400
    assert _start(client, current, reply_delay_minutes="20", clue_id="", duration_minutes="10").status_code == 303
    _advance(client, sid, minutes=10)
    assert _post(client, state(client, sid), "roll").status_code == 303
    assert report(client, state(client, sid)) == 400
    _advance(client, sid, minutes=20)
    assert _post(client, state(client, sid), "withhold", reason="留作核查").status_code == 303
    assert report(client, state(client, sid)) == 400
