from urllib.parse import urlencode

from fastapi.testclient import TestClient

from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.domain.scenario_handouts import investigator_inserts
from tests.test_authored_npc_placement import move
from tests.test_authored_npc_schedule import state
from tests.test_authored_opening_time import activate, clock_form
from tests.test_handout_delivery import A, B, C, D, give, send
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def opening_tickets(client: TestClient) -> str:
    fields = EditorForm(client.get("/app/scenarios/examples/three-minute-tide").text).values
    sid = create(client, fields | {
        "keeper_name": "守秘人", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
        **{f"investigator_{i}_name": f"接船人{i}" for i in range(1, 5)},
    })
    activate(client, sid)
    time = clock_form(client, sid)
    assert (time["hour"], time["minute"]) == ("18", "50")
    response = client.post(f"/app/sessions/{sid}/keeper/world-time/initialize",
                           data=time | {"time_position_confirmed": "true"}, follow_redirects=False)
    assert response.status_code == 303
    give(client, sid, 0)
    give(client, sid, 1, (A, B, C, D))
    return sid


def test_different_readings_of_the_same_ticket_are_not_transferred_by_clue_sharing(client: TestClient) -> None:
    sid = opening_tickets(client)
    keeper_url = f"/app/sessions/{sid}/keeper"
    move(client, sid, [B], 2)
    assert send(client, state(client, sid), A, B).status_code == 400
    desk = client.get(keeper_url).text
    assert "接船人2：不在当前现场" in desk
    assert "须完整取得《两条分开的声道》和《不同步的倒影》" in desk
    assert send(client, state(client, sid), A).status_code == 303
    _advance(client, sid, 3)
    move(client, sid, [B], 1)
    assert send(client, state(client, sid), B, edition="revised").status_code == 303
    current = state(client, sid)
    clue = current.scenario.clues[0]
    with _network_client(client.app) as player:
        _join(player, A, sid)
        workspace = f"/app/sessions/{sid}/investigator/{A}"
        assert "不包括守秘人单独交给你的附页" in player.get(workspace).text
        request = player.post(workspace + "/clue-share-requests", data={
            "clue_id": clue.clue_id, "expected_state_version": current.state_version, f"share_target__{D}": "true",
            "scene_requests_explicit": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert request.status_code == 303 and "clue-share-requested" in request.headers["location"]
    pending = state(client, sid)
    share, = pending_clue_share_requests(pending.authoritative_actions)
    query = urlencode({"source": "collaboration", "prompt": f"clue_share:{share.action_id}"})
    queue = client.get(f"{keeper_url}/prompts?{query}").text
    assert "017 号" in queue and "附页不随线索转发" in queue
    assert "五个湿指印" not in queue and "我在最后一排" not in queue
    approval = client.post(f"{keeper_url}/clue-share-requests/{share.action_id}/decision?{query}&return_to_queue=true",
                           data={"expected_state_version": pending.state_version, "operator_id": current.keeper_id,
                                 "decision": "approve", "decision_confirmed": "true"}, follow_redirects=False)
    assert approval.status_code == 303 and "demo_error" not in approval.headers["location"]
    for role in (A, B, C, D):
        with _network_client(client.app) as player:
            _join(player, role, sid)
            base = f"/app/sessions/{sid}/investigator/{role}"
            assert ("recap#investigator-inserts" in player.get(base).text) == (role in (A, B))
            recap = player.get(base + "/recap")
            assert recap.status_code == 200 and "017 号" in recap.text
            assert ('id="investigator-inserts"' in recap.text) == (role in (A, B))
            assert ("我在最后一排" in recap.text) == (role == A)
            assert ("五个湿指印" in recap.text) == (role == B)
            assert ("手灯下的票背" in recap.text) == bool(investigator_inserts(state(client, sid), actor_id=role))
