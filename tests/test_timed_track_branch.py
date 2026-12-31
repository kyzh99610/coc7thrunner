from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.web_timed_plot import render_timed_plot_run_sheet
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from tests.helpers import story
from tests.test_authored_investigator_tracks import TRACK, _change, _route
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_personal_timed_plot import ACTORS, ENCOUNTERS, assert_views, authored_data
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


BRANCH = {"track_key": 1, "threshold": 3, "below_note": "岸上核对旧钟声", "reached_note": "潮痕暗记<仅主持>"}


def _data(**edits: Any) -> dict[str, Any]:
    data = authored_data()
    data["investigator_tracks"] = [TRACK]
    data["timed_plot"][0].update({"track_branch": BRANCH, **edits})
    return data


def _active(client: TestClient, count: int) -> str:
    draft = ScenarioAuthoringDraft.model_validate(_data())
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(draft))
    url = f"/app/sessions/{sid}/keeper"
    assert client.get(url).status_code == 200
    game = state(client, sid)
    result = client.post(url + "/lifecycle", data={
        "operator_id": game.keeper_id, "expected_state_version": game.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303 and clock(client, sid).status_code == 201
    assert 'name="expected_track_value"' not in client.get(url).text
    _advance(client, sid, minutes=1140)
    return sid


def test_branch_import_workcopy_and_run_sheet(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(_data())
    compiled = draft.compile("a" * 32)
    assert export_authored_draft(compiled) == draft
    assert "潮痕暗记&lt;仅主持&gt;" in render_timed_plot_run_sheet(compiled)
    opened = client.post("/app/scenarios/import", files={
        "scenario_file": ("branch.json", draft.model_dump_json(), "application/json"),
    })
    assert opened.status_code == 200
    fields = EditorForm(opened.text).values
    assert fields["timed_3_track_key"] == "1" and fields["timed_3_threshold"] == "3"
    assert parse_draft(fields) == draft
    fields["timed_3_reached_note"] = "第一行\r\n第二行"
    fields["timed_3_threshold"] = ""
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields))
    assert saved.status_code == 200
    backup = client.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"] + "/export")
    copy = ScenarioWorkCopy.model_validate_json(backup.content)
    assert copy.fields["timed_3_reached_note"] == "第一行\n第二行"
    with pytest.raises(ValueError, match="定时事件"):
        parse_draft(copy.fields)
    completed = parse_draft(copy.fields | {"timed_3_threshold": "3"})
    assert completed.timed_plot[0].track_branch.reached_note == "第一行\n第二行"


@pytest.mark.parametrize("bad", [
    {"threshold": True}, {"threshold": 0}, {"threshold": 13}, {"track_key": 2}, {"below_note": " "},
    {"reached_note": "超" * 401}, {"auto_publish": True},
])
def test_invalid_branch_rejected(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(_data(track_branch=BRANCH | bad))


def test_shared_branch_rejected() -> None:
    with pytest.raises(ValidationError, match="定时事件"):
        ScenarioAuthoringDraft.model_validate(_data(individual_narration=False))


def test_personal_branches_use_delivery_value_and_never_broadcast(client: TestClient) -> None:
    sid = _active(client, 2)
    url = f"/app/sessions/{sid}/keeper"
    first = state(client, sid)
    assert client.post(_route(sid), data=_change(first, value="3"), follow_redirects=False).status_code == 303
    changed = state(client, sid)
    assert not changed.timed_plot[0].personal_receipts
    panel = client.get(url).text.split('id="keeper-timed-plot"', 1)[1].split('id="keeper-npc-schedule"', 1)[0]
    assert "调查员 1 · 潮引 3（达到 3）" in panel and "潮痕暗记&lt;仅主持&gt;" in panel
    assert "调查员 2 · 潮引 2（不到 3）" in panel and "岸上核对旧钟声" in panel
    assert panel.count('name="expected_track_value"') == 2 and "<仅主持>" not in panel
    sent = client.post(event_path(changed, 0, web=True), data=request_data(
        changed, confirmed="true", recipient_actor_id=ACTORS[0], text=ENCOUNTERS[0], expected_track_value="3",
    ), follow_redirects=False)
    assert sent.status_code == 303
    delivered = state(client, sid)
    assert delivered.timed_plot[0].track_at_delivery == {ACTORS[0]: 3}
    assert delivered.canonical_state == changed.canonical_state
    assert delivered.investigator_track_values == changed.investigator_track_values
    assert client.post(_route(sid), data=_change(delivered, value="0"), follow_redirects=False).status_code == 303
    assert "调查员 1 发布时计数 3" in client.get(url).text
    current = state(client, sid)
    assert client.post(event_path(current, 0), json=request_data(
        current, recipient_actor_id=ACTORS[1], text=ENCOUNTERS[1], expected_track_value=2,
    )).status_code == 201
    final = state(client, sid)
    assert final.timed_plot[0].status == "narrated"
    assert final.timed_plot[0].track_at_delivery == {ACTORS[0]: 3, ACTORS[1]: 2}
    assert SessionState.model_validate_json(final.model_dump_json()) == final
    assert_views(client.app, sid, received=2, count=2)
    for actor in ACTORS[:2]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        for secret in ("潮痕暗记", "岸上核对旧钟声", "track_at_delivery", "track_branch", "expected_track_value"):
            assert secret not in view.model_dump_json()
    for field, value in (("track_at_delivery", {}), ("track_at_delivery", {ACTORS[0]: 13, ACTORS[1]: 2}),
                         ("track_branch", BRANCH | {"threshold": 4})):
        tampered = final.model_dump(mode="json")
        tampered["timed_plot"][0][field] = value
        with pytest.raises(ValidationError, match="计数"):
            SessionState.model_validate(tampered)


def test_missing_stale_wrong_value_and_absent_actor_never_send(client: TestClient) -> None:
    sid = _active(client, 3)
    game = state(client, sid)
    path = event_path(game, 0)
    data = request_data(game, recipient_actor_id=ACTORS[0], text=ENCOUNTERS[0])
    assert client.post(path, json=data).status_code == 409
    assert client.post(path, json=data | {"expected_track_value": 3}).status_code == 409
    assert client.post(path, json=request_data(game, decision="skip", expected_track_value=2)).status_code == 400
    with _network_client(client.app) as player:
        player.headers["origin"] = LOCAL_ORIGIN
        _join(player, ACTORS[0], sid)
        assert player.post(path, json=data | {"expected_track_value": 2}).status_code == 403
    assert state(client, sid) == game
    move(client, game, ACTORS[2], 1)
    current = state(client, sid)
    assert client.post(path, json=request_data(current, recipient_actor_id=ACTORS[2], expected_track_value=2)).status_code == 400
    stale = client.post("/app" + path, data=data | {"confirmed": "true", "expected_track_value": "2"})
    assert stale.status_code == 409 and ENCOUNTERS[0] in stale.text
    assert ENCOUNTERS[0] + "</textarea>" not in stale.text and state(client, sid) == current
    assert client.post(path, json=request_data(current, recipient_actor_id=ACTORS[0], expected_track_value=2)).status_code == 201
    sent = state(client, sid)
    assert client.post(path, json=request_data(sent, recipient_actor_id=ACTORS[0], expected_track_value=2)).status_code == 400
    assert client.post(path, json=request_data(sent, decision="skip", text="已核对，余下两人不适用。")).status_code == 201
    closed = state(client, sid).timed_plot[0]
    assert closed.status == "skipped" and closed.track_at_delivery == {ACTORS[0]: 2}
