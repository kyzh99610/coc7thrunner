from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ViewerRole
from coc_runner.config import Settings
from coc_runner.domain.models import (
    KeeperObjectiveCreateRequest, SessionState, SceneObjective, ClueProgressState, SessionStatus,
    UpdateSessionLifecycleRequest,
)
from coc_runner.main import create_app
from coc_runner.api.web_keeper_objectives import render_keeper_objectives
from coc_runner.domain.investigation_objectives import plan_improvised_objective, MAX_IMPROVISED_OBJECTIVES
from tests.test_keeper_objective_workflow import _active, _form, _path
from tests.test_original_scenario_follow_up import _counts, _completed_source, _create_follow_up, _form as follow_up_form
from tests.test_original_scenario_authoring import create
from tests.test_keeper_supervised_scene_transition import _start_session as private_session, PRIVATE_VAULT_ID
from tests.test_web_session_role_access import _network_client, _setup_payload, LOCAL_ORIGIN


TEXT = "临场私密目标：核对邮袋修补记录的出处与时间，不先认定经手人身份。"
REASON = "临场私密依据：玩家询问旧修补线，尚未取得修补登记。"


def form(client: TestClient, sid: str) -> dict[str, str]:
    state = client.app.state.session_service.repository.get(sid)
    return {
        "operator_id": state.keeper_id, "expected_state_version": str(state.state_version),
        "target_scene_id": state.scenario.scenes[0].scene_id,
        "objective_text": TEXT, "reason": REASON, "registration_confirmed": "true",
    }


def path(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/objectives"


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_register_private_goal_without_resolving_players_or_advancing_world(client: TestClient, count: int) -> None:
    sid, _ = _active(client, count)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    assert client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "action_text": "我询问邮袋修补记录在哪里核对。", "expected_state_version": state.state_version,
    }, follow_redirects=False).status_code == 303
    before, counts = service.repository.get(sid), _counts(client)
    response = client.post(path(sid), data=form(client, sid), follow_redirects=False)
    assert response.status_code == 303
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert _counts(client) == (counts[0], counts[1] + 1)
    goal, = [o for o in after.progress_state.active_scene_objectives if o.text == TEXT]
    assert not goal.resolved and goal.beat_id is None
    definition, = [o for o in after.scenario.scenes[0].scene_objectives if o.objective_id == goal.objective_id]
    assert definition.keeper_only is True
    assert after.canonical_state.objective_runtime[goal.objective_id].visibility_scope.value == "kp_only"
    event = after.timeline[-1]
    assert event.visibility_scope.value == "kp_only"
    assert event.structured_payload["reason"] == REASON
    assert event.structured_payload["control_type"] == "objective_register"
    assert inspect_player_turn(after).source_action_ids == inspect_player_turn(before).source_action_ids
    for field in ("current_scene", "character_states", "npc_conversations", "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert getattr(after, field) == getattr(before, field), field
    assert after.scenario.clues == before.scenario.clues
    assert after.scenario.beats == before.scenario.beats
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    assert after.progress_state.completed_objective_history == before.progress_state.completed_objective_history
    for number in range(1, count + 1):
        role = f"investigator-{number}"
        view = service.get_session_view(sid, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        root = f"/app/sessions/{sid}/investigator/{role}"
        page = "".join(client.get(root + suffix).text for suffix in ("", "/recap", "/investigation-map.json"))
        assert TEXT not in view + page and REASON not in view + page
    assert "临场调查目标已登记" in client.get(response.headers["location"]).text
    assert REASON in client.get(response.headers["location"]).text
    assert service.repository.get(sid) == after
    assert client.post(_path(sid, goal.objective_id), data=_form(client, sid), follow_redirects=False).status_code == 303
    assert client.post(_path(sid, goal.objective_id, "reopen"), data=_form(client, sid), follow_redirects=False).status_code == 303
    final = service.repository.get(sid)
    assert not next(o for o in final.progress_state.active_scene_objectives if o.objective_id == goal.objective_id).resolved
    assert final.canonical_state.objective_runtime[goal.objective_id].visibility_scope.value == "kp_only"
    assert TEXT not in service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
    restored = SessionState.model_validate_json(final.model_dump_json())
    service.canonical_state_service.synchronize_session_state(session=restored)
    assert restored.canonical_state.objective_runtime[goal.objective_id].visibility_scope.value == "kp_only"


@pytest.mark.parametrize("change", [
    {"registration_confirmed": ""}, {"registration_confirmed": "yes"}, {"reason": "短"},
    {"objective_text": " "}, {"objective_text": "x" * 401}, {"reason": "x" * 301},
    {"expected_state_version": ""}, {"expected_state_version": "true"}, {"expected_state_version": "１"},
    {"expected_state_version": "1"}, {"target_scene_id": "unknown-scene"},
    {"operator_id": "wrong-keeper"}, {"keeper_only": "false"}, {"beat_id": "injected"},
])
def test_invalid_registration_is_non_mutating(client: TestClient, change: dict[str, str]) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    before, counts = service.repository.get(sid), _counts(client)
    response = client.post(path(sid), data=form(client, sid) | change)
    assert response.status_code in {400, 403, 404, 409}
    assert service.repository.get(sid) == before and _counts(client) == counts
    assert "input_value=" not in response.text


def test_registration_conflict_keeps_escaped_input_but_not_confirmation(client: TestClient) -> None:
    sid, _ = _active(client)
    values = form(client, sid) | {"objective_text": '<script>privateGoal()</script>', "reason": '<b>私密依据</b>尚未核对'}
    values["registration_confirmed"] = ""
    response = client.post(path(sid), data=values)
    assert response.status_code == 400
    assert escape(values["objective_text"]) in response.text and values["objective_text"] not in response.text
    assert escape(values["reason"]) in response.text
    assert 'name="registration_confirmed" value="true" required' in response.text
    assert 'name="registration_confirmed" value="true" checked' not in response.text
    assert "keeper-objective-unsent-reason" not in response.text


def test_concurrent_or_repeated_registration_creates_exactly_one_goal(client: TestClient) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    values = form(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: client.post(path(sid), data=values, follow_redirects=False), range(2)))
    assert sorted(r.status_code for r in replies) == [303, 409]
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert len([o for o in after.progress_state.active_scene_objectives if o.text == TEXT]) == 1
    assert client.post(path(sid), data=form(client, sid)).status_code == 400
    assert service.repository.get(sid) == after


@pytest.mark.parametrize("transport", ["duplicate", "json", "oversize", "encoding"])
def test_registration_transport_fails_closed(client: TestClient, transport: str) -> None:
    sid, _ = _active(client)
    before = client.app.state.session_service.repository.get(sid)
    if transport == "json":
        response = client.post(path(sid), json=form(client, sid))
    else:
        body = {"duplicate": urlencode(form(client, sid)) + "&registration_confirmed=false",
                "oversize": "reason=" + "x" * 8193, "encoding": "reason=%ff"}[transport]
        response = client.post(path(sid), content=body, headers={"content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400
    assert client.app.state.session_service.repository.get(sid) == before


def test_private_future_scene_registration_does_not_activate_authored_goals(client: TestClient) -> None:
    sid = private_session(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    response = client.post(path(sid), data=form(client, sid) | {"target_scene_id": PRIVATE_VAULT_ID}, follow_redirects=False)
    assert response.status_code == 303
    after = service.repository.get(sid)
    assert after.current_scene == before.current_scene
    assert after.canonical_state.scene_runtime == before.canonical_state.scene_runtime
    new, = [o for o in after.progress_state.active_scene_objectives if o.text == TEXT]
    assert new.scene_id == PRIVATE_VAULT_ID
    assert len(after.progress_state.active_scene_objectives) == len(before.progress_state.active_scene_objectives) + 1
    view = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
    assert TEXT not in view and PRIVATE_VAULT_ID not in view


def test_registration_not_available_before_start_or_after_end(client: TestClient) -> None:
    for sid in (create(client), _completed_source(client)):
        before = client.app.state.session_service.repository.get(sid)
        response = client.post(path(sid), data=form(client, sid))
        assert response.status_code == 400
        assert "未提交的临场调查目标" in response.text
        assert TEXT in response.text and REASON in response.text
        assert client.app.state.session_service.repository.get(sid) == before


def test_goal_limits_and_duplicate_normalization_are_pure(client: TestClient) -> None:
    sid, _ = _active(client)
    state = client.app.state.session_service.repository.get(sid)
    values = form(client, sid)
    request = KeeperObjectiveCreateRequest.model_validate({**values, "expected_state_version": state.state_version, "registration_confirmed": True})
    state.scenario.scenes[0].scene_objectives.append(SceneObjective(text="ＡＢＣ  条目"))
    with pytest.raises(ValueError, match="相同调查目标"):
        plan_improvised_objective(state, request.model_copy(update={"objective_text": "abc 条目"}))
    state.scenario.scenes[0].scene_objectives.extend(SceneObjective(text=f"目标{i}", keeper_only=True) for i in range(MAX_IMPROVISED_OBJECTIVES))
    before = state.model_dump_json()
    with pytest.raises(ValueError, match="已达 100"):
        plan_improvised_objective(state, request)
    assert state.model_dump_json() == before
    assert "keeper_only" not in SceneObjective(text="旧目标").model_dump()


def test_empty_goal_list_still_has_registration_and_unavailable_input_is_read_only() -> None:
    snapshot = {"session_id": "test", "keeper_id": "keeper", "state_version": 2, "status": "active",
                "scenario": {"scenes": [{"scene_id": "scene-1", "title": "地点"}]}}
    assert "登记临场调查目标" in render_keeper_objectives(snapshot)
    page = render_keeper_objectives({**snapshot, "status": "completed"}, values={"operation": "register", "objective_text": TEXT, "reason": REASON})
    assert "readonly" in page and TEXT in page and REASON in page and "<form" not in page


def test_network_player_cannot_register_goal_or_read_receipt(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'goals.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as player:
        keeper.get("/app/setup")
        result = keeper.post("/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        sid = result.headers["location"].split("/")[3]
        from tests.test_keeper_supervised_scenario_resolution import _start_session
        _start_session(keeper, sid, app.state.session_service.repository.get(sid).keeper_id)
        access = keeper.get(f"/app/sessions/{sid}/access").text
        code = re.search(r'<code class="role-code" data-actor-id="investigator-1">([0-9a-f]{64})</code>', access).group(1)
        player.get(f"/app/sessions/{sid}/join")
        assert player.post(f"/app/sessions/{sid}/join", data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        before = app.state.session_service.repository.get(sid)
        assert player.post(path(sid), data=form(keeper, sid), headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert app.state.session_service.repository.get(sid) == before
        saved = keeper.post(path(sid), data=form(keeper, sid), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert saved.status_code == 303
        assert player.get(saved.headers["location"]).status_code == 403
        assert TEXT not in player.get(f"/app/sessions/{sid}/investigator/investigator-1").text


def test_paused_case_can_record_private_question_and_keep_it_across_cases(client: TestClient) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=state.keeper_id, target_status=SessionStatus.PAUSED, expected_state_version=state.state_version,
    ))
    assert client.post(path(sid), data=form(client, sid), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    version = state.state_version
    # Reviewed evidence fixture satisfies the authored ending; the improvised question remains open.
    state.scenario.clues[0].status = ClueProgressState.SHARED_WITH_PARTY
    state.state_version += 1
    service.repository.save(state, reason="test_reviewed_evidence", expected_version=version)
    result = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "conclusion_id": state.scenario.conclusions[0].conclusion_id,
        "public_epilogue": "调查员整理凭条，保留尚未核验的疑问。", "resolution_confirmed": True,
    })
    assert result.status_code == 201, result.text
    before = service.repository.get(sid)
    child = _create_follow_up(client, sid, follow_up_form(client, sid))
    assert service.repository.get(sid) == before
    archive = service.repository.get(child).campaign_world_memory_history[-1]
    thread, = [t for t in archive.unresolved_threads if t.text == TEXT]
    assert thread.visibility_scope.value == "kp_only" and not thread.public_to_investigators
    assert TEXT in service.build_keeper_context_pack(child).model_dump_json()
    for number in (1, 2):
        view = service.get_session_view(child, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert TEXT not in view and REASON not in view
