from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperLiveControlRequest, KeeperObjectiveControlRequest, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.api.web_keeper_objectives import render_keeper_objectives
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _completed_source, _counts, _create_follow_up, _form as follow_up_form
from tests.test_keeper_supervised_scenario_resolution import _start_session
from tests.test_keeper_supervised_scene_transition import (
    _start_session as private_scene_session, _transition, PRIVATE_VAULT_ID, PRIVATE_OBJECTIVE, PRIVATE_NOTE,
)
from tests.test_web_session_role_access import _network_client, _setup_payload, LOCAL_ORIGIN


REASON = "目标私密依据：已当面核对邮差出示的原始交接记录。"


def _active(client: TestClient, count: int = 2) -> tuple[str, str]:
    sid = create(client, form_payload(count=count))
    state = client.app.state.session_service.repository.get(sid)
    _start_session(client, sid, state.keeper_id)
    return sid, state.scenario.scenes[0].scene_objectives[0].objective_id


def _form(client: TestClient, sid: str) -> dict[str, str]:
    state = client.app.state.session_service.repository.get(sid)
    return {"operator_id": state.keeper_id, "expected_state_version": str(state.state_version),
            "reason": REASON, "objective_confirmed": "true"}


def _path(sid: str, objective: str, operation: str = "complete") -> str:
    return f"/app/sessions/{sid}/keeper/objectives/{objective}/{operation}"


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_default_keeper_can_complete_and_reopen_without_revealing_or_resolving_actions(client: TestClient, count: int) -> None:
    sid, objective = _active(client, count)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    declared = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "action_text": "我请值班员核对邮差最后露面的时间。", "expected_state_version": state.state_version,
    }, follow_redirects=False)
    assert declared.status_code == 303
    before = service.repository.get(sid)
    pending = inspect_player_turn(before).source_action_ids
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "调查目标与进度" in page and "发现线索不等于已完成调查目标" in page
    assert _path(sid, objective) in page
    counts = _counts(client)
    form = _form(client, sid)
    result = client.post(_path(sid, objective), data=form, follow_redirects=False)
    assert result.status_code == 303 and "receipt_event_id=" in result.headers["location"]
    assert result.headers["location"].endswith("#keeper-objectives")
    completed = service.repository.get(sid)
    assert completed.state_version == before.state_version + 1
    current, = [o for o in completed.progress_state.active_scene_objectives if o.objective_id == objective]
    assert current.resolved
    event = completed.timeline[-1]
    assert event.visibility_scope.value == "kp_only" and event.structured_payload["reason"] == REASON
    assert event.structured_payload["control_type"] == "objective_complete"
    assert _counts(client) == (counts[0], counts[1] + 1)
    assert inspect_player_turn(completed).source_action_ids == pending
    for field in ("scenario", "current_scene", "character_states", "npc_conversations", "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert getattr(completed, field) == getattr(before, field), field
    for number in range(1, count + 1):
        role = f"investigator-{number}"
        view = service.get_session_view(sid, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert REASON not in view and "隐藏真相标记" not in view
        assert "/keeper/objectives/" not in client.get(f"/app/sessions/{sid}/investigator/{role}").text
    receipt = client.get(result.headers["location"])
    assert "调查目标已确认完成" in receipt.text and REASON in receipt.text
    assert "已完成的目标（1）" in receipt.text and _path(sid, objective, "reopen") in receipt.text
    assert client.get(result.headers["location"]).status_code == 200
    assert service.repository.get(sid) == completed
    replay = client.post(_path(sid, objective), data=form)
    assert replay.status_code == 409 and service.repository.get(sid) == completed
    reopened = client.post(_path(sid, objective, "reopen"), data=_form(client, sid), follow_redirects=False)
    assert reopened.status_code == 303
    final = service.repository.get(sid)
    assert not next(o for o in final.progress_state.active_scene_objectives if o.objective_id == objective).resolved
    assert not any(o.objective_id == objective for o in final.progress_state.completed_objective_history)
    assert inspect_player_turn(final).source_action_ids == pending
    assert final.scenario == before.scenario and final.character_states == before.character_states
    assert final.authoritative_actions == before.authoritative_actions
    old_receipt = client.get(result.headers["location"]).text
    assert "这是当时的主持记录" in old_receipt and "待核对" in old_receipt


@pytest.mark.parametrize("change", [
    {"objective_confirmed": ""}, {"objective_confirmed": "yes"}, {"reason": "短"},
    {"reason": "X" * 301}, {"expected_state_version": ""}, {"expected_state_version": "abc"},
    {"expected_state_version": "２"}, {"expected_state_version": "0"}, {"expected_state_version": "1"},
    {"operator_id": "wrong-keeper"}, {"override": "true"},
])
def test_invalid_or_stale_objective_forms_do_not_write(client: TestClient, change: dict[str, str]) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    counts = _counts(client)
    response = client.post(_path(sid, objective), data=_form(client, sid) | change)
    assert response.status_code in {400, 403, 409}
    assert service.repository.get(sid) == before and _counts(client) == counts
    assert "input_value=" not in response.text and "errors.pydantic.dev" not in response.text


def test_failed_confirmation_keeps_escaped_reason_and_requires_fresh_confirmation(client: TestClient) -> None:
    sid, objective = _active(client)
    reason = '<script>privateObjective()</script> 已核对目标依据'
    response = client.post(_path(sid, objective), data=_form(client, sid) | {"reason": reason, "objective_confirmed": ""})
    assert response.status_code == 400
    assert escape(reason) in response.text and reason not in response.text
    field = re.search(r'<input[^>]*name="objective_confirmed"[^>]*>', response.text)
    assert field is not None and "checked" not in field.group()
    assert 'id="keeper-tools-investigation"' in response.text
    assert "已保留依据" in response.text


@pytest.mark.parametrize("operation", ["complete", "reopen"])
def test_two_tabs_cannot_apply_same_version_twice(client: TestClient, operation: str) -> None:
    sid, objective = _active(client)
    if operation == "reopen":
        assert client.post(_path(sid, objective), data=_form(client, sid), follow_redirects=False).status_code == 303
    service = client.app.state.session_service
    before = service.repository.get(sid)
    form = _form(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: client.post(_path(sid, objective, operation), data=form, follow_redirects=False), range(2)))
    assert sorted(r.status_code for r in replies) == [303, 409]
    assert service.repository.get(sid).state_version == before.state_version + 1


@pytest.mark.parametrize("malformation", ["duplicate", "oversize", "json", "encoding", "operation", "objective"])
def test_forged_objective_transport_or_target_fails_closed(client: TestClient, malformation: str) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before, counts = service.repository.get(sid), _counts(client)
    path, form = _path(sid, objective), _form(client, sid)
    if malformation == "duplicate":
        response = client.post(path, content=urlencode(form) + "&objective_confirmed=false", headers={"content-type": "application/x-www-form-urlencoded"})
    elif malformation == "oversize":
        response = client.post(path, content=b"reason=" + b"x" * 8193, headers={"content-type": "application/x-www-form-urlencoded"})
    elif malformation == "json":
        response = client.post(path, json=form)
    elif malformation == "encoding":
        response = client.post(path, content=b"reason=%ff", headers={"content-type": "application/x-www-form-urlencoded"})
    elif malformation == "operation":
        response = client.post(_path(sid, objective, "erase"), data=form)
    else:
        response = client.post(_path(sid, "objective.not-present"), data=form)
    assert response.status_code in {400, 404, 422}
    assert service.repository.get(sid) == before and _counts(client) == counts


def test_planned_and_completed_campaigns_do_not_allow_objective_controls(client: TestClient) -> None:
    sid = create(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    objective = state.scenario.scenes[0].scene_objectives[0].objective_id
    assert client.post(_path(sid, objective), data=_form(client, sid)).status_code == 400
    assert service.repository.get(sid) == state
    old_id = _completed_source(client)
    old = service.repository.get(old_id)
    objective = old.scenario.scenes[0].scene_objectives[0].objective_id
    _create_follow_up(client, old_id, follow_up_form(client, old_id))
    counts = _counts(client)
    assert client.post(_path(old_id, objective), data=_form(client, old_id)).status_code == 400
    assert service.repository.get(old_id) == old and _counts(client) == counts
    html = client.get(f"/app/sessions/{old_id}/keeper").text
    assert "不会修改旧案" in html


def test_service_itself_rejects_stale_objective_decision(client: TestClient) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ConflictError):
        service.complete_keeper_objective(sid, objective, KeeperObjectiveControlRequest(
            operator_id=before.keeper_id, expected_state_version=before.state_version - 1,
            reason=REASON, objective_confirmed=True,
        ))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("prefix", ["/app", "/playtest"])
def test_protected_player_cannot_submit_keeper_objective_or_read_private_reason(tmp_path: Path, prefix: str) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'objectives.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as player:
        keeper.get("/app/setup")
        result = keeper.post("/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert result.status_code == 303
        sid = result.headers["location"].split("/")[3]
        state = app.state.session_service.repository.get(sid)
        _start_session(keeper, sid, state.keeper_id)
        state = app.state.session_service.repository.get(sid)
        objective = state.progress_state.active_scene_objectives[0].objective_id
        access = keeper.get(f"/app/sessions/{sid}/access").text
        code = re.search(r'<code class="role-code" data-actor-id="investigator-1">([0-9a-f]{64})</code>', access).group(1)
        player.get(f"/app/sessions/{sid}/join")
        assert player.post(f"/app/sessions/{sid}/join", data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        counts = _counts(keeper)
        path = _path(sid, objective).replace("/app/", prefix + "/", 1)
        blocked = player.post(path, data=_form(keeper, sid), headers={"origin": LOCAL_ORIGIN})
        assert blocked.status_code == 403 and _counts(keeper) == counts
        response = keeper.post(path, data=_form(keeper, sid), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == (303 if prefix == "/app" else 200)
        own = player.get(f"/app/sessions/{sid}/investigator/investigator-1").text
        assert REASON not in own and "/keeper/objectives/" not in own
        assert player.get(response.headers["location"] if prefix == "/app" else f"/playtest/sessions/{sid}/keeper").status_code == 403


def test_private_scene_objective_stays_private_after_keeper_completion(client: TestClient) -> None:
    sid = private_scene_session(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    transition = _transition(client, sid, expected_state_version=before.state_version,
        target_scene_id=PRIVATE_VAULT_ID, override=True, public_title="封闭保管室",
        public_summary="Keeper 已允许进入的调查地点。")
    assert transition.status_code == 201, transition.text
    state = service.repository.get(sid)
    objective, = [o for o in state.progress_state.active_scene_objectives if o.text == PRIVATE_OBJECTIVE]
    result = client.post(_path(sid, objective.objective_id), data=_form(client, sid), follow_redirects=False)
    assert result.status_code == 303
    for number in range(1, 4):
        role = f"investigator-{number}"
        view = service.get_session_view(sid, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        for secret in (REASON, PRIVATE_OBJECTIVE, PRIVATE_NOTE):
            assert secret not in view


def test_same_wording_in_two_scenes_is_tracked_by_objective_identity(client: TestClient) -> None:
    payload = draft_payload()
    payload["scenes"][1]["objective"] = payload["scenes"][0]["objective"]
    form = form_payload()
    form.update(draft_form_values(ScenarioAuthoringDraft.model_validate(payload)))
    sid = create(client, form)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    _start_session(client, sid, state.keeper_id)
    state = service.repository.get(sid)
    first, second = [scene.scene_objectives[0].objective_id for scene in state.scenario.scenes[:2]]
    assert client.post(_path(sid, first), data=_form(client, sid), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    transition = _transition(client, sid, expected_state_version=state.state_version,
        target_scene_id=state.scenario.scenes[1].scene_id, operator_id=state.keeper_id, override=True)
    assert transition.status_code == 201
    state = service.repository.get(sid)
    assert not next(o for o in state.progress_state.active_scene_objectives if o.objective_id == second).resolved
    assert client.post(_path(sid, second), data=_form(client, sid), follow_redirects=False).status_code == 303
    assert client.post(_path(sid, first, "reopen"), data=_form(client, sid), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    assert not next(o for o in state.progress_state.active_scene_objectives if o.objective_id == first).resolved
    assert next(o for o in state.progress_state.active_scene_objectives if o.objective_id == second).resolved
    assert any(o.objective_id == second for o in state.progress_state.completed_objective_history)
    assert payload["scenes"][0]["objective"] in state.progress_state.completed_objectives


def test_saved_objective_receipt_does_not_survive_rollback_or_accept_forged_event(client: TestClient) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    result = client.post(_path(sid, objective), data=_form(client, sid), follow_redirects=False)
    assert result.status_code == 303
    rolled_back = client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version})
    assert rolled_back.status_code == 200
    state = service.repository.get(sid)
    page = client.get(result.headers["location"])
    assert "这条回执已不在当前可见的正式记录中" in page.text
    assert "调查目标已确认完成" not in page.text and REASON not in page.text
    forged = client.get(f"/app/sessions/{sid}/keeper?demo_result=keeper-objective-completed&receipt_event_id=event-not-real")
    assert "调查目标已确认完成" not in forged.text
    assert service.repository.get(sid) == state


@pytest.mark.parametrize("change", [
    {"expected_state_version": ""}, {"expected_state_version": "1"},
    {"objective_confirmed": ""}, {"reason": ""},
])
def test_legacy_objective_post_cannot_bypass_current_version_and_confirmation(client: TestClient, change: dict[str, str]) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before, counts = service.repository.get(sid), _counts(client)
    legacy = _path(sid, objective).replace("/app/", "/playtest/", 1)
    response = client.post(legacy, data=_form(client, sid) | change)
    assert response.status_code in {400, 409, 422}
    assert service.repository.get(sid) == before and _counts(client) == counts


def test_legacy_goal_form_and_default_form_share_the_same_state_guard(client: TestClient) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    form = _form(client, sid)
    html = client.get(f"/playtest/sessions/{sid}/keeper").text
    legacy_path = _path(sid, objective).replace("/app/", "/playtest/", 1)
    block = re.search(r'<form[^>]*action="' + re.escape(legacy_path) + r'#live-control"[^>]*>(.*?)</form>', html, re.S)
    assert block is not None
    assert 'name="expected_state_version"' in block.group(1)
    assert 'name="reason"' in block.group(1) and 'name="objective_confirmed"' in block.group(1)
    assert client.post(_path(sid, objective), data=form, follow_redirects=False).status_code == 303
    completed = service.repository.get(sid)
    assert client.post(legacy_path, data=form).status_code == 409
    assert service.repository.get(sid) == completed
    stale_reopen = _form(client, sid)
    legacy_reopen = _path(sid, objective, "reopen").replace("/app/", "/playtest/", 1)
    assert client.post(legacy_reopen, data=stale_reopen).status_code == 200
    reopened = service.repository.get(sid)
    assert client.post(_path(sid, objective, "reopen"), data=stale_reopen).status_code == 409
    assert service.repository.get(sid) == reopened


def test_unversioned_programmatic_objective_request_is_rejected(client: TestClient) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="旧表单未执行"):
        service.complete_keeper_objective(sid, objective, KeeperLiveControlRequest(operator_id=before.keeper_id))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("operation", ["complete", "reopen"])
def test_conflicting_objective_keeps_unsent_reason_without_reversing_intent(client: TestClient, operation: str) -> None:
    sid, objective = _active(client)
    service = client.app.state.session_service
    if operation == "reopen":
        assert client.post(_path(sid, objective), data=_form(client, sid), follow_redirects=False).status_code == 303
    unsent = '<img src=x onerror="privateReason()"> 另一窗口前写下的私密目标依据。'
    stale = _form(client, sid) | {"reason": unsent}
    assert client.post(_path(sid, objective, operation), data=_form(client, sid), follow_redirects=False).status_code == 303
    before, counts = service.repository.get(sid), _counts(client)
    response = client.post(_path(sid, objective, operation), data=stale)
    assert response.status_code == 409
    copy = re.search(r'<section[^>]*id="keeper-objective-unsent-reason"[^>]*>(.*?)</section>', response.text, re.S)
    assert copy is not None
    assert "未提交的目标依据" in copy.group(1) and "readonly" in copy.group(1)
    assert escape(unsent) in copy.group(1) and unsent not in response.text
    assert 'name="reason"' not in copy.group(1) and "<form" not in copy.group(1)
    assert "当前返回页" in copy.group(1) and "不自动" in copy.group(1)
    opposite = "reopen" if operation == "complete" else "complete"
    form = re.search(r'<form[^>]*action="' + re.escape(_path(sid, objective, opposite)) + r'"[^>]*>(.*?)</form>', response.text, re.S)
    assert form is not None and escape(unsent) not in form.group(1)
    assert "checked" not in form.group(1)
    assert service.repository.get(sid) == before and _counts(client) == counts
    assert unsent not in service.repository.get(sid).model_dump_json()
    fresh = client.get(f"/app/sessions/{sid}/keeper")
    assert unsent not in fresh.text and "keeper-objective-unsent-reason" not in fresh.text


def test_unavailable_objective_still_shows_read_only_unsent_reason() -> None:
    html = render_keeper_objectives({"session_id": "session-test", "keeper_id": "keeper-1", "state_version": 5,
        "status": "completed", "progress_state": {"active_scene_objectives": []}, "scenario": {"scenes": []}},
        values={"objective_id": "objective-gone", "operation": "reopen", "reason": "仍需保留的未提交私密依据。"})
    assert "未提交的目标依据" in html and "仍需保留的未提交私密依据。" in html
    assert "readonly" in html and "<form" not in html


def test_rejected_unreadable_objective_form_does_not_claim_input_was_preserved(client: TestClient) -> None:
    sid, objective = _active(client)
    before = client.app.state.session_service.repository.get(sid)
    result = client.post(_path(sid, objective), json={"reason": "这个请求未作为表单接收。"})
    assert result.status_code == 400 and "已保留依据" not in result.text
    assert client.app.state.session_service.repository.get(sid) == before
