from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from tests.conftest import client
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_next_timed_plot import fields, jump, url
from tests.test_keeper_timed_plot import PRIVATE, draft_data, event_path, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def prepare(client: TestClient, *, second_checkpoint: bool = True) -> str:
    data = draft_data()
    data["timed_plot"][0]["clock_checkpoint"] = True
    data["timed_plot"][1].update(hour=8, clock_checkpoint=second_checkpoint)
    authored = ScenarioAuthoringDraft.model_validate(data)
    sid = create(client, form_payload(count=3) | draft_form_values(authored))
    current = state(client, sid)
    active = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert active.status_code == 303, active.text
    assert clock(client, sid).status_code == 201
    return sid


def advance(client: TestClient, sid: str, minutes: int) -> Response:
    current = state(client, sid)
    return client.post(f"/sessions/{sid}/keeper/world-time/advance", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "elapsed_minutes": minutes, "reason": "核对经过时间", "elapsed_interval_confirmed": True,
    })


def test_only_flagged_events_must_be_resolved_at_the_clock_boundary(client: TestClient) -> None:
    sid = prepare(client, second_checkpoint=False)
    before = state(client, sid)
    assert [entry.clock_checkpoint for entry in before.timed_plot] == [True, False, False]
    too_far = advance(client, sid, 511)
    assert too_far.status_code == 409 and "第 6 日 08:00" in too_far.text
    assert state(client, sid) == before
    assert advance(client, sid, 500).status_code == 201
    assert advance(client, sid, 10).status_code == 201
    arrived = state(client, sid)
    assert arrived.canonical_state.world_time_state.elapsed_minutes_total == 510
    assert arrived.timed_plot == before.timed_plot and arrived.character_states == before.character_states
    assert "已到剧情停点" in client.get(f"/app/sessions/{sid}/keeper").text
    assert advance(client, sid, 1).status_code == 409 and state(client, sid) == arrived
    assert client.post(event_path(arrived, 0), json=request_data(arrived, decision="skip", text="现场未触发。")).status_code == 201
    assert advance(client, sid, 1).status_code == 201
    assert state(client, sid).timed_plot[1].status == "pending"


def test_two_simultaneous_checkpoints_hold_across_restart(client: TestClient) -> None:
    sid = prepare(client)
    assert jump(client, sid).status_code == 303
    arrived = state(client, sid)
    assert client.post(event_path(arrived, 0), json=request_data(arrived, decision="skip", text="现场未触发。")).status_code == 201
    still_due = state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert state(resumed, sid) == still_due
        assert advance(resumed, sid, 1).status_code == 409 and state(resumed, sid) == still_due
        assert resumed.post(event_path(still_due, 1), json=request_data(still_due, text="大厅时钟响了。")).status_code == 201
        assert advance(resumed, sid, 1).status_code == 201
        after = state(resumed, sid)
        assert after.canonical_state.world_time_state.elapsed_minutes_total == 511
        assert [entry.status for entry in after.timed_plot] == ["skipped", "narrated", "pending"]


def test_explicit_shortcut_preserves_private_pending_declaration(client: TestClient) -> None:
    sid = prepare(client)
    actor = "investigator-2"
    peer_id = "investigator-3"
    declaration = "我还没有做完，先核对我的私人笔记。"
    with _network_client(client.app) as player, _network_client(client.app) as peer:
        _join(player, actor, sid)
        _join(peer, peer_id, sid)
        stale = fields(client, sid, keep_pending_actions_confirmed="true")
        submitted = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": state(client, sid).state_version,
            "action_text": declaration, "private_action": "true",
        }, headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"}, follow_redirects=False)
        assert submitted.status_code == 201, submitted.text
        before = state(client, sid)
        assert "keep_pending_actions_confirmed" in client.get(f"/app/sessions/{sid}/keeper").text
        assert client.post(url(sid), data=stale, follow_redirects=False).status_code == 409
        assert jump(client, sid).status_code == 400
        assert jump(client, sid, keep_pending_actions_confirmed="yes").status_code == 400
        assert peer.post(url(sid), data=fields(client, sid, keep_pending_actions_confirmed="true"),
                         headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert state(client, sid) == before
        assert jump(client, sid, keep_pending_actions_confirmed="true").status_code == 303
        after = state(client, sid)
        assert after.canonical_state.world_time_state.elapsed_minutes_total == 510
        assert inspect_player_turn(after).source_actions == inspect_player_turn(before).source_actions
        assert after.timed_plot == before.timed_plot
        assert after.authoritative_actions == before.authoritative_actions
        assert after.character_states == before.character_states and after.investigator_scenes == before.investigator_scenes
        assert len(after.timeline) == len(before.timeline) + 1
        peer_page = peer.get(f"/app/sessions/{sid}/investigator/{peer_id}")
        assert peer_page.status_code == 200
        for secret in (PRIVATE, declaration, "剧情停点", "clock_checkpoint", url(sid)):
            assert secret not in peer_page.text


def test_checkpoint_authoring_is_strict_and_survives_saved_workcopy(client: TestClient) -> None:
    data = draft_data()
    data["timed_plot"][0]["clock_checkpoint"] = "true"
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)
    data["timed_plot"][0]["clock_checkpoint"] = True
    draft = ScenarioAuthoringDraft.model_validate(data)
    assert "clock_checkpoint" not in draft.timed_plot[1].model_dump()
    assert "clock_checkpoint" not in draft.compile("a" * 32).timed_plot[1].model_dump()
    with pytest.raises(ValueError, match="到点停留"):
        parse_draft(draft_form_values(draft) | {"timed_3_clock_checkpoint": "yes"})
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("checkpoints.json", draft.model_dump_json(), "application/json"),
    })
    assert imported.status_code == 200 and "到点必须停" in imported.text
    parsed = EditorForm(imported.text).values
    assert parsed["timed_3_clock_checkpoint"] == "true" and "timed_5_clock_checkpoint" not in parsed
    assert parse_draft(parsed) == draft
    saved = client.post("/app/scenarios/workcopies/save", data=parsed)
    assert saved.status_code == 200
    with TestClient(create_app(client.app.state.settings)) as reopened:
        reopened.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        restored = reopened.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        assert restored.status_code == 200
        assert parse_draft(EditorForm(restored.text).values) == draft
