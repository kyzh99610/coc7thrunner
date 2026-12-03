from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scene_knowledge import KEEPER_SCENE_TRAVEL_PERMISSION
from coc_runner.main import create_app
from tests.test_authored_opening_time import activate
from tests.test_investigator_travel_request import choose, confirm, state, view
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _start(client: TestClient) -> SessionState:
    payload = draft_payload()
    payload["scenes"][2].update(entry_policy="clues", required_clues=[1])
    draft = ScenarioAuthoringDraft.model_validate(payload)
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=4) | draft_form_values(draft))
    activate(client, sid)
    return state(client, sid)


def _permissions_form(current: SessionState, actors: tuple[str, ...], **changes: Any) -> dict[str, Any]:
    return {
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        **{f"introduce_actor__{actor}": "true" for actor in actors},
        "introduction_confirmed": "true", "travel_permission_confirmed": "true", **changes,
    }


def _introduce(client: TestClient, current: SessionState, actors: tuple[str, ...], index: int = 1, **changes: Any):
    scene = current.scenario.scenes[index]
    route = f"/app/sessions/{current.session_id}/keeper/scenes/{scene.scene_id}/introduction"
    return client.post(route, data=_permissions_form(current, actors, **changes), follow_redirects=False)


def test_open_to_selected_seats_then_confirm_own_request_without_moving_others(client: TestClient) -> None:
    before = _start(client)
    sid = before.session_id
    first, second, third, fourth = (f"investigator-{i}" for i in range(1, 5))
    start, destination, evidence_only = before.scenario.scenes
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert "开放前往：邮政仓库" in keeper.text and "开放前往：堤岸灯塔" not in keeper.text
    assert _introduce(client, before, (first, second), travel_permission_confirmed="false").status_code == 303
    introduced = state(client, sid)
    assert destination.title in view(client, sid, first) and destination.title not in view(client, sid, third)
    stale = _introduce(client, before, (first,))
    assert stale.status_code == 409
    denied = _introduce(client, introduced, (first,), introduction_confirmed="false")
    assert denied.status_code == 400 and state(client, sid) == introduced
    assert _introduce(client, introduced, (first, fourth)).status_code == 303
    opened = state(client, sid)
    assert opened.state_version == introduced.state_version + 1
    assert opened.canonical_state == introduced.canonical_state
    assert opened.canonical_state.scene_gate_runtime[destination.scene_id].status == CanonicalSceneGateStatus.LOCKED
    assert opened.investigator_scenes == introduced.investigator_scenes
    assert opened.authoritative_actions == introduced.authoritative_actions
    assert opened.scenario.clues == introduced.scenario.clues
    permission, = [event for event in opened.timeline if event.structured_payload.get("type") == KEEPER_SCENE_TRAVEL_PERMISSION]
    assert permission.visible_to == [first, fourth]
    assert permission.text in view(client, sid, first) and permission.text in view(client, sid, fourth)
    assert permission.text not in view(client, sid, second) and destination.title not in view(client, sid, third)
    assert evidence_only.title not in view(client, sid, first)
    assert _introduce(client, opened, (first, fourth)).status_code == 400 and state(client, sid) == opened
    without_request = client.post(f"/app/sessions/{sid}/keeper/investigator-movement", data={
        "operator_id": opened.keeper_id, "expected_state_version": opened.state_version,
        "move_actor__investigator-1": "true", "target_scene_id": destination.scene_id,
        "transition_confirmed": "true", "reason": "尚未有本人前往请求",
    }, follow_redirects=False)
    assert without_request.status_code == 400 and state(client, sid) == opened

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        current = state(reopened, sid)
        assert current == opened
        assert choose(reopened, current, actor=third, travel_destination_scene_id=destination.scene_id).status_code == 400
        assert choose(reopened, current, actor=second, travel_destination_scene_id=destination.scene_id).status_code == 303
        assert choose(reopened, state(reopened, sid), actor=first, travel_destination_scene_id=destination.scene_id).status_code == 303
        pending = state(reopened, sid)
        assert pending.investigator_scenes == opened.investigator_scenes
        sources = {item.actor_id: item.action_id for item in inspect_player_turn(pending).source_actions}
        assert confirm(reopened, pending, sources[second]).status_code == 409
        assert state(reopened, sid) == pending
        assert confirm(reopened, pending, sources[first]).status_code == 303
        resolved = state(reopened, sid)
        assert investigator_scene(resolved, first).scene_id == destination.scene_id
        assert all(investigator_scene(resolved, other).scene_id == start.scene_id for other in (second, third, fourth))
        assert [item.actor_id for item in inspect_player_turn(resolved).source_actions] == [second]
        assert resolved.canonical_state.scene_gate_runtime[destination.scene_id].status == CanonicalSceneGateStatus.LOCKED
        public = reopened.app.state.session_service.export_readable_session_record(sid).model_dump_json()
        assert permission.text not in public and KEEPER_SCENE_TRAVEL_PERMISSION not in public


def test_cannot_use_scoped_permission_to_bypass_evidence_or_keeper_role(client: TestClient) -> None:
    current = _start(client)
    sid = current.session_id
    first = "investigator-1"
    assert _introduce(client, current, (first,), index=2).status_code == 400
    assert _introduce(client, current, (first,), source_discovery_event_id="missing").status_code == 400
    assert _introduce(client, current, ("unknown",)).status_code == 400
    with _network_client(client.app) as player:
        code = client.app.state.session_role_access.code_for(sid, first)
        join = f"/app/sessions/{sid}/join"
        assert player.get(join).status_code == 200
        assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        route = f"/app/sessions/{sid}/keeper/scenes/{current.scenario.scenes[1].scene_id}/introduction"
        response = player.post(route, data=_permissions_form(current, (first,)), headers={"origin": LOCAL_ORIGIN})
        assert response.status_code == 403
    assert state(client, sid) == current
