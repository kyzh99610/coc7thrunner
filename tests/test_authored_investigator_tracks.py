from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import SessionState, SessionStatus, UpdateSessionLifecycleRequest, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _counts, _create_follow_up, _form
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TRACK = {"key": 1, "title": "潮引", "initial": 2, "maximum": 12, "keeper_note": "深海私有规则验收标记"}
REASON = "主持人核对后记录这名调查员的实际经历，不是公开叙事。"


def _draft(**changes: Any) -> ScenarioAuthoringDraft:
    return ScenarioAuthoringDraft.model_validate({**draft_payload(), "investigator_tracks": [TRACK], **changes})


def _start(client: TestClient, *, active: bool = True) -> tuple[str, SessionState]:
    sid = create(client, form_payload() | draft_form_values(_draft()))
    service = client.app.state.session_service
    initial = service.repository.get(sid)
    if active:
        service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
            operator_id=initial.keeper_id, target_status=SessionStatus.ACTIVE, expected_state_version=initial.state_version,
        ))
    return sid, service.repository.get(sid)


def _change(state: SessionState, **edits: str) -> dict[str, str]:
    return {"operator_id": state.keeper_id, "expected_state_version": str(state.state_version), "actor_id": "investigator-1",
            "track_key": "1", "value": "12", "reason": REASON, "confirmed": "true", **edits}


def _route(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/investigator-track"


def test_scenario_tracks_round_trip_through_editor_and_file(client: TestClient) -> None:
    draft = _draft()
    assert parse_draft(draft_form_values(draft)) == draft
    assert export_authored_draft(draft.compile("a" * 32)) == draft
    before = _counts(client)
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("case.json", draft.model_dump_json().encode("utf8"), "application/json"),
    })
    assert imported.status_code == 200
    assert "深海私有规则验收标记" in imported.text
    assert 'name="track_1_maximum"' in imported.text
    assert _counts(client) == before


@pytest.mark.parametrize("bad", [
    [TRACK, TRACK],
    [TRACK | {"initial": 13}],
    [TRACK | {"maximum": 0}],
    [TRACK | {"key": "1"}],
    [TRACK | {"initial": True}],
])
def test_invalid_authored_tracks_fail_closed(bad: list[dict[str, Any]]) -> None:
    with pytest.raises(ValidationError):
        _draft(investigator_tracks=bad)


def test_keeper_change_is_private_and_does_not_execute_rules(client: TestClient) -> None:
    sid, before = _start(client)
    service = client.app.state.session_service
    assert "本案个人计量" in client.get(f"/app/sessions/{sid}/keeper").text
    result = client.post(_route(sid), data=_change(before), follow_redirects=False)
    assert result.status_code == 303, result.text[:200]
    state = service.repository.get(sid)
    assert state.state_version == before.state_version + 1
    assert state.investigator_track_values == {"investigator-1": {1: 12}}
    assert state.character_states == before.character_states and state.canonical_state == before.canonical_state
    assert state.authoritative_actions == before.authoritative_actions and state.draft_actions == before.draft_actions
    assert state.scenario_resolution is None and state.current_scene == before.current_scene
    assert state.audit_log[-1].details["keeper_reason"] == REASON
    for n, value in enumerate((12, 2), 1):
        actor = f"investigator-{n}"
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert view.own_investigator_tracks[0].value == value
        assert (view.visible_events[-1].visible_to == [actor]) == (n == 1)
        encoded = view.model_dump_json()
        assert REASON not in encoded and TRACK["keeper_note"] not in encoded
        assert "investigator_track_values" not in encoded
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}")
        assert page.status_code == 200 and f'<strong>潮引</strong> · {value} / 12' in page.text
        assert REASON not in page.text and TRACK["keeper_note"] not in page.text
    assert SessionState.model_validate_json(state.model_dump_json()) == state
    with pytest.raises(ValidationError):
        SessionState.model_validate(json.loads(state.model_dump_json()) | {"investigator_track_values": {"inventigator-3": {"1": 12}}})


@pytest.mark.parametrize("bad", [
    {"confirmed": ""}, {"reason": ""}, {"value": "-1"}, {"value": "13"}, {"value": "2"},
    {"track_key": "2"}, {"actor_id": "investigator-not-on-table"},
])
def test_invalid_keeper_update_changes_no_rows(client: TestClient, bad: dict[str, str]) -> None:
    sid, before = _start(client)
    counts = _counts(client)
    result = client.post(_route(sid), data=_change(before, **bad), follow_redirects=False)
    assert result.status_code == 400
    assert client.app.state.session_service.repository.get(sid) == before and _counts(client) == counts


def test_investigator_cannot_impersonate_keeper_and_stale_form_cannot_repeat(client: TestClient) -> None:
    sid, before = _start(client)
    service = client.app.state.session_service
    with _network_client(client.app) as player, _network_client(client.app) as keeper:
        for browser, role in ((player, "investigator-1"), (keeper, "keeper")):
            browser.get(f"/app/sessions/{sid}/join")
            code = client.app.state.session_role_access.code_for(sid, role)
            assert browser.post(f"/app/sessions/{sid}/join", data={"code": code},
                                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            browser.headers["origin"] = LOCAL_ORIGIN
        assert player.post(_route(sid), data=_change(before), follow_redirects=False).status_code == 403
        assert service.repository.get(sid) == before
        assert keeper.post(_route(sid), data=_change(before), follow_redirects=False).status_code == 303
        after = service.repository.get(sid)
        assert keeper.post(_route(sid), data=_change(before), follow_redirects=False).status_code == 409
        assert service.repository.get(sid) == after


def test_new_case_resets_tracks_without_changing_old_case(client: TestClient) -> None:
    sid, before = _start(client)
    service = client.app.state.session_service
    assert client.post(_route(sid), data=_change(before), follow_redirects=False).status_code == 303
    parent = service.repository.get(sid)
    result = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": parent.keeper_id, "expected_state_version": parent.state_version,
        "conclusion_id": parent.scenario.conclusions[0].conclusion_id, "public_epilogue": "本案收束。",
        "override_reason": "测试保留原案与续案的独立计量。", "override_confirmed": True, "resolution_confirmed": True,
    })
    assert result.status_code == 201, result.text
    completed = service.repository.get(sid)
    form = _form(client, sid) | draft_form_values(_draft(title="另一个案件", investigator_tracks=[TRACK | {"initial": 4}]))
    child_id = _create_follow_up(client, sid, form)
    child = service.repository.get(child_id)
    assert child.investigator_track_values == {}
    assert service.get_session_view(child_id, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR).own_investigator_tracks[0].value == 4
    assert service.repository.get(sid) == completed
