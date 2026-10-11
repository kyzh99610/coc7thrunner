from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ViewerRole
from coc_runner.domain.secrets import filter_session_for_viewer
from coc_runner.main import create_app
from tests import test_investigator_clue_sharing as shares


KEEPER_NOTE = "仅批准本次桌面信息交换。"


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_share_decision_keeps_keeper_note_out_of_every_player_projection(
    client: TestClient, decision: str,
) -> None:
    sid = shares._start_session(client)
    request = shares._request_share(client, sid)
    assert request.status_code == 201
    response = shares._decide_share(
        client, sid, request.json()["clue_share_request_action_id"],
        decision=decision, expected_state_version=3,
    )
    assert response.status_code == 201
    action_id = response.json()["authoritative_action"]["action_id"]
    saved = shares._snapshot(client, sid)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    keeper = filter_session_for_viewer(session, viewer_id="keeper-1", viewer_role=ViewerRole.KEEPER)
    assert KEEPER_NOTE in keeper.model_dump_json()
    for actor in ("investigator-1", "investigator-2", "investigator-3"):
        view = shares._view(client, sid, actor)
        assert KEEPER_NOTE not in json.dumps(view, ensure_ascii=False)
        actions = [item for item in view["visible_authoritative_actions"] if item["action_id"] == action_id]
        sees_decision = actor == "investigator-1" or (decision == "approve" and actor == "investigator-2")
        assert bool(actions) is sees_decision
        if actions:
            assert actions[0]["structured_action"]["decision"] == decision
            assert "keeper_note" not in actions[0]["structured_action"]
        events = [item for item in view["visible_events"] if item["structured_payload"].get("authoritative_action_id") == action_id]
        assert bool(events) is sees_decision
        assert all("keeper_note" not in item["structured_payload"] for item in events)
        for suffix in ("", "/recap", "/live"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            assert KEEPER_NOTE not in page.text
    assert KEEPER_NOTE not in client.get(f"/app/sessions/{sid}/recap").text
    assert shares._snapshot(client, sid) == saved
    # Existing saves must become safe on read, without rewriting their history.
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert shares._snapshot(restarted, sid) == saved
        for actor in ("investigator-1", "investigator-2", "investigator-3"):
            assert KEEPER_NOTE not in json.dumps(shares._view(restarted, sid, actor), ensure_ascii=False)
