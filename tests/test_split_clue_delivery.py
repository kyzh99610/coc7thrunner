from __future__ import annotations

from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_authored_clue_handouts import QUERY, _draft
from tests.test_authored_opening_time import activate
from tests.test_clue_share_scene_handoff import _pending, _state
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _move, _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import state
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_scoped_scene_knowledge import INN
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


REMOTE_JSON = {"remote_contact_channel": "phone", "remote_contact_confirmed": True}


@pytest.mark.parametrize("queue", [False, True])
def test_cross_location_contact_controls_actual_handoff_and_role_scope(client: TestClient, queue: bool) -> None:
    draft = _draft().model_dump(mode="json")
    draft["scenes"][1].update(entry_policy="open", known_at_start=True)
    sid = create(client, form_payload(count=4) | draft_form_values(ScenarioAuthoringDraft.model_validate(draft)))
    activate(client, sid)
    initial = state(client, sid)
    keep = initial.keeper_id
    clue = initial.scenario.clues[0].clue_id
    keeper = f"/app/sessions/{sid}/keeper"
    investigators = f"/app/sessions/{sid}/investigator"
    assert _move(client, sid, keep, ["investigator-2"], initial.scenario.scenes[1].scene_id).status_code == 303
    _submit(client, sid, "investigator-1", "我核对自己获准查看的完整纸面回执。")
    assert _resolve(client, sid, keep, _source(client, sid, "investigator-1"), clue,
                    outcome="private_to_investigator").status_code == 303
    before = state(client, sid)
    with _network_client(client.app) as source:
        _join(source, "investigator-1", sid)
        sent = source.post(f"{investigators}/investigator-1/clue-share-requests", data={
            "clue_id": clue, "expected_state_version": before.state_version, "share_target__investigator-2": "true",
            "scene_requests_explicit": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert sent.status_code == 303 and "clue-share-requested" in sent.headers["location"]
    pending = state(client, sid)
    request, = pending_clue_share_requests(pending.authoritative_actions)
    direct = f"/sessions/{sid}/keeper/clue-share-requests/{request.action_id}/decision"
    payload = {"operator_id": keep, "decision": "approve", "expected_state_version": pending.state_version}
    denied = client.post(direct, json=payload)
    assert denied.status_code == 400 and "clue_share_remote_contact_required" in denied.text
    assert client.post(direct, json=payload | {"remote_contact_channel": "phone"}).status_code == 422
    assert client.post(direct, json=payload | REMOTE_JSON | {"remote_contact_channel": "teleport"}).status_code == 422
    assert client.post(direct, json=payload | REMOTE_JSON | {"expected_state_version": None}).status_code == 422
    assert state(client, sid) == pending

    params = urlencode({"source": "collaboration", "prompt": f"clue_share:{request.action_id}"})
    page = client.get(f"{keeper}/prompts?{params}" if queue else keeper)
    assert page.status_code == 200 and 'name="remote_contact_channel" required' in page.text
    assert "我确认所选接收者已通过该方式收到完整内容" in page.text
    endpoint = f"{keeper}/clue-share-requests/{request.action_id}/decision"
    if queue:
        endpoint += f"?{params}&return_to_queue=true"
    with _network_client(client.app) as recipient:
        _join(recipient, "investigator-2", sid)
        assert QUERY not in recipient.get(f"{investigators}/investigator-2/recap").text
        unauthorized = recipient.post(endpoint, data=payload | REMOTE_JSON | {"decision_confirmed": "true"},
                                      headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert unauthorized.status_code == 403
    assert state(client, sid) == pending
    passed = client.post(endpoint, data=payload | {"decision_confirmed": "true", "remote_contact_channel": "phone",
                                                  "remote_contact_confirmed": "true"}, follow_redirects=False)
    assert passed.status_code == 303 and "demo_error" not in passed.headers["location"]
    after = state(client, sid)
    assert after.state_version == pending.state_version + 1
    assert after.investigator_scenes == pending.investigator_scenes and after.current_scene == pending.current_scene
    assert after.canonical_state.world_time_state == pending.canonical_state.world_time_state
    decision = after.authoritative_actions[-1]
    assert decision.structured_action["remote_contact_channel"] == "phone"
    assert decision.visible_to == ["investigator-1", "investigator-2"]
    assert "已核实异地交接：电话" in decision.text
    assert after.scenario.clues[0].owner_actor_ids == before.scenario.clues[0].owner_actor_ids
    assert "已核实异地交接：电话" in client.get(f"{keeper}/prompts?{params}").text
    for seat in range(1, 5):
        actor = f"investigator-{seat}"
        with _network_client(client.app) as member:
            _join(member, actor, sid)
            recap = member.get(f"{investigators}/{actor}/recap")
            assert recap.status_code == 200 and (QUERY in recap.text) == (seat <= 2)
            public = member.get(f"{investigators}/{actor}/recap/export?format=json&scope=public")
            assert public.status_code == 200 and QUERY not in public.text and "已核实异地交接" not in public.text


def test_old_contact_stays_pending_after_movement_and_same_place_needs_no_channel(client: TestClient) -> None:
    case = _pending(client)
    source, _, receiver, _ = case.actors
    requested = _state(client, case)
    assert _move(client, case.sid, case.keeper, [receiver], INN).status_code == 303
    reunited = _state(client, case)
    endpoint = f"/sessions/{case.sid}/keeper/clue-share-requests/{case.request_id}/decision"
    payload = {"operator_id": case.keeper, "decision": "approve", "expected_state_version": requested.state_version}
    assert client.post(endpoint, json=payload | REMOTE_JSON).status_code == 409
    payload["expected_state_version"] = reunited.state_version
    denied = client.post(endpoint, json=payload | REMOTE_JSON)
    assert denied.status_code == 400 and "clue_share_remote_contact_not_needed" in denied.text
    assert _state(client, case) == reunited
    allowed = client.post(endpoint, json=payload)
    assert allowed.status_code == 201
    action = _state(client, case).authoritative_actions[-1]
    assert "remote_contact_channel" not in action.structured_action and action.visible_to == [source, receiver]


def test_rejection_of_an_unreachable_contact_does_not_deliver_anything(client: TestClient) -> None:
    case = _pending(client)
    before = _state(client, case)
    path = f"/sessions/{case.sid}/keeper/clue-share-requests/{case.request_id}/decision"
    payload = {"operator_id": case.keeper, "decision": "reject", "expected_state_version": before.state_version}
    assert client.post(path, json=payload | REMOTE_JSON).status_code == 422
    assert _state(client, case) == before
    rejected = client.post(path, json=payload)
    assert rejected.status_code == 201
    after = _state(client, case)
    assert after.scenario == before.scenario
    assert after.authoritative_actions[-1].visible_to == [case.actors[0]]
