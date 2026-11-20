from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.models import StartCombatContextRequest
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.timed_plot import TimedPlotEntry, next_timed_plot_stop
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import draft_data, event_path, request_data
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE = "暗室草图，只供 Keeper 阅读"


def url(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/world-time/advance-to-next-event"


def prepare(client: TestClient) -> str:
    data = draft_data()
    data["timed_plot"][1].update(game_day=2, hour=8, minute=0, title=PRIVATE)
    sid = create(client, form_payload(count=4) | draft_form_values(ScenarioAuthoringDraft.model_validate(data)))
    now = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": now.keeper_id, "expected_state_version": now.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    assert clock(client, sid, day=5).status_code == 201
    return sid


def fields(client: TestClient, sid: str, **changes: object) -> dict[str, object]:
    now = state(client, sid)
    return {"operator_id": now.keeper_id, "expected_state_version": now.state_version, "advance_confirmed": "true", **changes}


def jump(client: TestClient, sid: str, **overrides: object) -> Response:
    return client.post(url(sid), data=fields(client, sid, **overrides), follow_redirects=False)


def test_next_stop_uses_earliest_unresolved_group_and_respects_interval_cap() -> None:
    current = WorldTimeState(clock_configured=True, game_day=4, minute_of_day=23 * 60 + 45)
    base = dict(title="事件", keeper_note="待核对", scene_id=None)
    upcoming = [
        TimedPlotEntry(plan_id="later", game_day=6, minute_of_day=0, **base),
        TimedPlotEntry(plan_id="near.a", game_day=5, minute_of_day=10, **base),
        TimedPlotEntry(plan_id="near.b", game_day=5, minute_of_day=10, **base),
        TimedPlotEntry(plan_id="old.skip", game_day=3, minute_of_day=10, status="skipped",
                       resolution_event_id="old", **base),
    ]
    found = next_timed_plot_stop(current, upcoming)
    assert found is not None
    assert (found.game_day, found.minute_of_day, found.elapsed_minutes, found.event_count) == (5, 10, 25, 2)
    due = TimedPlotEntry(plan_id="now", game_day=4, minute_of_day=current.minute_of_day, **base)
    assert next_timed_plot_stop(current, [*upcoming, due]) is None
    assert next_timed_plot_stop(None, upcoming) is None
    assert next_timed_plot_stop(current, []) is None
    far = TimedPlotEntry(plan_id="far", game_day=11, minute_of_day=current.minute_of_day, **base)
    at_limit = next_timed_plot_stop(current, [far])
    assert at_limit is not None and at_limit.elapsed_minutes == 10080
    assert next_timed_plot_stop(current, [far.model_copy(update={"minute_of_day": current.minute_of_day + 1})]) is None


def test_explicit_jump_stops_in_one_write_then_requires_all_due_events_to_be_handled(client: TestClient) -> None:
    sid = prepare(client)
    before = state(client, sid)
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "推进到下一个固定事件时点" in keeper
    assert "下一时点：<strong>第 6 日 08:00</strong> · 经过 8 小时 30 分钟 · 2 条" in keeper
    assert not any(e.status != "pending" for e in before.timed_plot)
    stale = fields(client, sid)
    assert jump(client, sid, advance_confirmed="false").status_code == 400
    assert state(client, sid) == before
    result = jump(client, sid)
    assert result.status_code == 303 and result.headers["location"].endswith("#keeper-timed-plot")
    assert result.headers["cache-control"] == "no-store"
    arrived = state(client, sid)
    clock_state = arrived.canonical_state.world_time_state
    assert (clock_state.game_day, clock_state.minute_of_day, clock_state.elapsed_minutes_total) == (6, 480, 510)
    assert arrived.state_version == before.state_version + 1
    assert arrived.timed_plot == before.timed_plot
    assert arrived.scenario == before.scenario and arrived.progress_state == before.progress_state
    assert arrived.investigator_scenes == before.investigator_scenes
    assert arrived.character_states == before.character_states
    assert PRIVATE not in arrived.timeline[-1].model_dump_json()
    assert client.post(url(sid), data=stale, follow_redirects=False).status_code == 409
    assert jump(client, sid).status_code == 400
    assert state(client, sid) == arrived
    page = client.get(result.headers["location"]).text
    assert '先处理<a href="#keeper-timed-plot">已到点的固定事件' in page
    assert '<div class="toolbar"><a class="button-link ghost" href="#keeper-timed-plot">核对、发布或跳过</a>' in page
    assert client.post(event_path(arrived, 0), json=request_data(arrived, decision="skip", text="现场无人，实际跳过。")).status_code == 201
    still_due = state(client, sid)
    assert jump(client, sid).status_code == 400 and state(client, sid) == still_due
    assert client.post(event_path(still_due, 1), json=request_data(still_due, text="大厅钟响，大家听见了公开通知。")).status_code == 201
    cleared = state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert state(resumed, sid) == cleared
        assert "下一时点：<strong>第 7 日 08:00</strong>" in resumed.get(f"/app/sessions/{sid}/keeper").text
        assert jump(resumed, sid).status_code == 303
        assert state(resumed, sid).canonical_state.world_time_state.game_day == 7


@pytest.mark.parametrize("tampered", ["duplicate", "reason", "minutes", "no-confirmation", "json", "oversize"])
def test_only_explicit_current_request_form_is_accepted(client: TestClient, tampered: str) -> None:
    sid = prepare(client)
    before = state(client, sid)
    payload = f"operator_id={before.keeper_id}&expected_state_version={before.state_version}&advance_confirmed=true"
    raw = {
        "duplicate": payload + "&advance_confirmed=false",
        "reason": payload + "&reason=Keeper-only%20secret",
        "minutes": payload + "&elapsed_minutes=1440",
        "no-confirmation": payload.replace("=true", "=false"),
        "oversize": payload + "&" + "a" * 17000,
    }
    if tampered == "json":
        response = client.post(url(sid), json=fields(client, sid), follow_redirects=False)
    else:
        response = client.post(url(sid), content=raw[tampered], headers={"content-type": "application/x-www-form-urlencoded"},
                               follow_redirects=False)
    assert response.status_code == 400
    assert state(client, sid) == before


def test_role_does_not_see_or_submit_shortcut_even_with_correct_operator_field(client: TestClient) -> None:
    sid = prepare(client)
    before = state(client, sid)
    with _network_client(client.app) as player:
        actor = "investigator-1"
        _join(player, actor, sid)
        page = player.get(f"/app/sessions/{sid}/investigator/{actor}")
        assert page.status_code == 200 and url(sid) not in page.text and PRIVATE not in page.text
        assert player.post(url(sid), data=fields(client, sid), headers={"origin": LOCAL_ORIGIN}).status_code == 403
    assert jump(client, sid, operator_id="investigator-1").status_code == 403
    assert state(client, sid) == before


def test_pending_private_declaration_blocks_clock_shortcut_until_resolved(client: TestClient) -> None:
    sid = prepare(client)
    actor = "investigator-2"
    declaration = "我需要先私下核对证词，再决定是否等到天亮。"
    keeper_href = f"/app/sessions/{sid}/keeper"
    stale_fields = fields(client, sid)
    assert url(sid) in client.get(keeper_href).text
    with _network_client(client.app) as player, _network_client(client.app) as peer:
        _join(player, actor, sid)
        _join(peer, "investigator-3", sid)
        submitted = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": state(client, sid).state_version,
            "action_text": declaration, "private_action": "true",
        }, headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"}, follow_redirects=False)
        assert submitted.status_code == 201
        pending = state(client, sid)
        page = client.get(keeper_href).text
        assert 'href="#keeper-first-turn-surface">调查员声明等待裁定' in page
        assert 'id="keeper-first-turn-surface"' in page and url(sid) not in page
        assert client.post(url(sid), data=stale_fields, follow_redirects=False).status_code == 409
        rejected = jump(client, sid)
        assert rejected.status_code == 409 and "不能快捷跳时" in rejected.text
        assert state(client, sid) == pending

        manual = client.post(f"/sessions/{sid}/keeper/world-time/advance", json={
            "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
            "elapsed_minutes": 5, "elapsed_interval_confirmed": True, "reason": "桌上已经过五分钟。",
        })
        assert manual.status_code == 201
        still_pending = state(client, sid)
        assert still_pending.canonical_state.world_time_state.elapsed_minutes_total == 5
        assert still_pending.authoritative_actions == pending.authoritative_actions
        assert jump(client, sid).status_code == 409 and state(client, sid) == still_pending

        adjudicated = client.post(f"/sessions/{sid}/keeper/narration", json={
            "operator_id": still_pending.keeper_id, "expected_state_version": still_pending.state_version,
            "narration_text": "证词已核对，你可以决定接下来如何调查。",
            "source_player_action_ids": [submitted.json()["receipt_action_id"]],
            "narration_confirmed": True, "visibility_scope": "investigator_private", "recipient_actor_id": actor,
        })
        assert adjudicated.status_code == 201
        assert url(sid) in client.get(keeper_href).text
        assert jump(client, sid).status_code == 303
        stopped = state(client, sid)
        assert stopped.canonical_state.world_time_state.elapsed_minutes_total == 510
        assert stopped.timed_plot == pending.timed_plot
        assert declaration not in stopped.timeline[-1].model_dump_json()
        assert declaration not in peer.get(f"/app/sessions/{sid}/investigator/investigator-3/recap").text


def test_two_confirmations_can_only_advance_once(client: TestClient) -> None:
    sid = prepare(client)
    version = state(client, sid).state_version
    same = fields(client, sid)

    def confirm_once(_: int) -> int:
        with TestClient(client.app) as request:
            return request.post(url(sid), data=same, follow_redirects=False).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirm_once, range(2))) == [303, 409]
    saved = state(client, sid)
    assert saved.state_version == version + 1 and saved.canonical_state.world_time_state.elapsed_minutes_total == 510


def test_active_combat_blocks_the_shortcut_without_a_time_change(client: TestClient) -> None:
    sid = prepare(client)
    current = state(client, sid)
    client.app.state.session_service.start_combat_context(sid, StartCombatContextRequest(operator_id=current.keeper_id))
    before = state(client, sid)
    response = jump(client, sid)
    assert response.status_code == 400 and "战斗尚未结束" in response.text
    assert 'id="keeper-next-timed-plot"' not in response.text
    assert state(client, sid) == before


def test_planned_or_unconfigured_session_has_no_shortcut(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(draft_data())
    sid = create(client, form_payload(count=2) | draft_form_values(draft))
    planned = state(client, sid)
    assert jump(client, sid).status_code == 400 and state(client, sid) == planned
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": planned.keeper_id, "expected_state_version": planned.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    active = state(client, sid)
    assert not active.timed_plot
    response = jump(client, sid)
    assert response.status_code == 400 and 'id="keeper-next-timed-plot"' not in response.text
    assert state(client, sid) == active
