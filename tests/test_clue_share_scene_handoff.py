from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import re
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from httpx import Response

from coc_runner.api.web_clue_share_scene import render_clue_share_scene_choices
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorClueShareRequest, KeeperClueShareDecisionRequest, SessionState, ViewerRole, VisibilityScope,
)
from coc_runner.domain.scene_knowledge import (
    KeeperSceneIntroductionRequest, is_scene_known_to_investigator, plan_shared_scene_introductions,
)
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _resolve, _source
from tests.test_scoped_scene_knowledge import _investigation, CAVE, LEDGER, MECHANISM
from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN
from tests.test_investigator_navigation_and_recap import _join


REMOTE_FORM = {"remote_contact_channel": "courier", "remote_contact_confirmed": "true"}


@dataclass
class Handoff:
    sid: str
    keeper: str
    actors: list[str]
    request_id: str


def _shareable(client: TestClient) -> Handoff:
    case = _investigation(client)
    _submit(client, case.sid, case.actors[1], "核对柜员允许查看的账册与压痕。")
    assert _resolve(client, case.sid, case.keeper, _source(client, case.sid, case.actors[1]), LEDGER,
                    outcome="shared_with_original_group").status_code == 303
    return Handoff(case.sid, case.keeper, case.actors, "")


def _pending(client: TestClient, targets: tuple[int, ...] = (2,)) -> Handoff:
    case = _shareable(client)
    service = client.app.state.session_service
    state = service.repository.get(case.sid)
    request = service.request_investigator_clue_share(case.sid, InvestigatorClueShareRequest(
        actor_id=case.actors[0], clue_id=LEDGER, target_actor_ids=[case.actors[index] for index in targets],
        expected_state_version=state.state_version,
    ))
    return Handoff(case.sid, case.keeper, case.actors, request.clue_share_request_action_id)


def _state(client: TestClient, case: Handoff) -> SessionState:
    state = client.app.state.session_service.repository.get(case.sid)
    assert state is not None
    return state


def _payload(client: TestClient, case: Handoff, **changes: object) -> dict[str, Any]:
    contact = {"remote_contact_channel": "courier", "remote_contact_confirmed": True} if changes.get("decision") != "reject" else {}
    return {"operator_id": case.keeper, "decision": "approve",
            "expected_state_version": _state(client, case).state_version,
            "scene_introduction_ids": [MECHANISM], "scene_introductions_confirmed": True, **contact, **changes}


def _decide(client: TestClient, case: Handoff, **changes: object) -> Response:
    return client.post(f"/sessions/{case.sid}/keeper/clue-share-requests/{case.request_id}/decision",
                       json=_payload(client, case, **changes))


@pytest.mark.parametrize('queue', [False, True])
def test_player_names_a_known_place_and_keeper_can_only_deliver_requested_places(client: TestClient, queue: bool) -> None:
    case = _shareable(client)
    source, _, recipient, peer = case.actors
    service = client.app.state.session_service
    state = _state(client, case)
    service.introduce_keeper_scene(case.sid, CAVE, KeeperSceneIntroductionRequest(
        operator_id=case.keeper, expected_state_version=state.state_version,
        actor_ids=[source], introduction_confirmed=True,
    ))
    root = f'/app/sessions/{case.sid}/investigator'
    current = _state(client, case)
    heading = next(scene.title for scene in current.scenario.scenes if scene.scene_id == MECHANISM)
    page = client.get(f'{root}/{source}').text
    form = next(value for value in re.findall(r'<form\b.*?</form>', page, re.S)
                if '/clue-share-requests"' in value and f'name="clue_id" value="{LEDGER}"' in value)
    assert '可选：请一并介绍你已知的地点' in form and 'name="scene_requests_explicit"' in form
    assert f'name="request_scene__{MECHANISM}"' in form and f'name="request_scene__{CAVE}"' in form
    assert not re.search(r'<input[^>]*\bchecked\b', form)
    submission = {'clue_id': LEDGER, 'expected_state_version': str(current.state_version),
                  f'share_target__{recipient}': 'true', 'scene_requests_explicit': 'true',
                  f'request_scene__{MECHANISM}': 'true'}
    posted = client.post(f'{root}/{source}/clue-share-requests', data=submission, follow_redirects=False)
    assert posted.status_code == 303 and 'demo_result=clue-share-requested' in posted.headers['location']
    pending = _state(client, case)
    (request,) = pending_clue_share_requests(pending.authoritative_actions)
    case.request_id = request.action_id
    assert request.structured_action['requested_scene_introduction_ids'] == [MECHANISM]
    assert request.visible_to == [source] and pending.scenario == current.scenario
    assert f'同时提请介绍：{heading}' in client.get(posted.headers['location']).text
    for actor in (recipient, peer):
        other = client.get(f'{root}/{actor}').text
        assert heading not in other and request.action_id not in other

    keeper = f'/app/sessions/{case.sid}/keeper'
    query = urlencode({'source': 'collaboration', 'prompt': f'clue_share:{case.request_id}'})
    options = client.get(f'{keeper}/prompts?{query}' if queue else keeper).text
    review = next(value for value in re.findall(r'<form\b.*?</form>', options, re.S)
                  if f'clue-share-requests/{case.request_id}/decision' in value and 'value="approve"' in value)
    assert '核对调查员请求一并介绍的地点' in review
    assert f'name="introduce_scene__{MECHANISM}"' in review and f'name="introduce_scene__{CAVE}"' not in review
    assert not re.search(r'<input[^>]*\bchecked\b', review)
    rejected = _decide(client, case, scene_introduction_ids=[MECHANISM, CAVE])
    assert rejected.status_code == 400 and 'clue_share_scene_introduction_not_requested' in rejected.text
    assert _state(client, case) == pending
    target = f'{keeper}/clue-share-requests/{case.request_id}/decision'
    if queue:
        target += f'?{query}&return_to_queue=true'
    approved = client.post(target, data={'operator_id': case.keeper, 'expected_state_version': str(pending.state_version),
                                         'decision': 'approve', 'decision_confirmed': 'true',
                                         f'introduce_scene__{MECHANISM}': 'true', 'scene_introductions_confirmed': 'true',
                                         **REMOTE_FORM},
                           follow_redirects=False)
    assert approved.status_code == 303 and 'demo_error' not in approved.headers['location']
    after = _state(client, case)
    assert after.state_version == pending.state_version + 1
    assert after.timeline[-1].visible_to == [recipient]
    assert after.current_scene == pending.current_scene and after.investigator_scenes == pending.investigator_scenes
    assert after.canonical_state.scene_gate_runtime == pending.canonical_state.scene_gate_runtime
    assert heading in client.get(f'{root}/{recipient}').text and heading not in client.get(f'{root}/{peer}').text


def test_new_clue_only_request_does_not_offer_places_at_either_review_surface(client: TestClient) -> None:
    case = _shareable(client)
    current = _state(client, case)
    source, _, recipient, _ = case.actors
    posted = client.post(f'/app/sessions/{case.sid}/investigator/{source}/clue-share-requests', data={
        'clue_id': LEDGER, 'expected_state_version': str(current.state_version),
        f'share_target__{recipient}': 'true', 'scene_requests_explicit': 'true',
    }, follow_redirects=False)
    assert posted.status_code == 303
    saved = _state(client, case)
    (request,) = pending_clue_share_requests(saved.authoritative_actions)
    case.request_id = request.action_id
    assert request.structured_action['requested_scene_introduction_ids'] == []
    assert _decide(client, case).status_code == 400
    assert _state(client, case) == saved
    base = f'/app/sessions/{case.sid}/keeper'
    for path in (base, f'{base}/prompts?' + urlencode({'source': 'collaboration', 'prompt': f'clue_share:{case.request_id}'})):
        assert '本次只请求分享线索，未请求介绍地点。' in client.get(path).text
    assert _decide(client, case, scene_introduction_ids=[], scene_introductions_confirmed=False).status_code == 201
    assert _state(client, case).scenario.scenes == saved.scenario.scenes


@pytest.mark.parametrize('scene_id', [CAVE, 'scene.unknown'])
def test_cannot_request_unseen_place_using_a_valid_clue(client: TestClient, scene_id: str) -> None:
    case = _shareable(client)
    before = _state(client, case)
    response = client.post(f'/sessions/{case.sid}/investigator/clue-share-requests', json={
        'actor_id': case.actors[0], 'clue_id': LEDGER, 'target_actor_ids': [case.actors[2]],
        'expected_state_version': before.state_version, 'requested_scene_introduction_ids': [scene_id],
    })
    assert response.status_code == 400 and 'clue_share_scene_introduction_request_not_known' in response.text
    assert _state(client, case) == before


def test_approved_handoff_is_targeted_atomic_and_does_not_move_or_unlock_anything(client: TestClient) -> None:
    case = _pending(client)
    before = _state(client, case)
    assert _decide(client, case).status_code == 201
    after = _state(client, case)
    assert after.state_version == before.state_version + 1
    assert after.authoritative_actions[:-1] == before.authoritative_actions
    assert after.timeline[:-2] == before.timeline
    assert after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes and after.current_scene == before.current_scene
    assert after.canonical_state.scene_gate_runtime == before.canonical_state.scene_gate_runtime
    assert after.canonical_state.objective_runtime == before.canonical_state.objective_runtime
    assert after.progress_state.completed_beats == before.progress_state.completed_beats
    old_clue = next(item for item in before.scenario.clues if item.clue_id == LEDGER)
    new_clue = next(item for item in after.scenario.clues if item.clue_id == LEDGER)
    assert new_clue.owner_actor_ids == old_clue.owner_actor_ids
    assert new_clue.discovered_by == old_clue.discovered_by
    scene = next(item for item in after.scenario.scenes if item.scene_id == MECHANISM)
    assert scene.known_to_actor_ids == case.actors[:3]
    for i, actor in enumerate(case.actors):
        view = client.app.state.session_service.get_session_view(case.sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert (scene.title in view.model_dump_json()) == (i < 3)
    introduction = after.timeline[-1]
    assert introduction.structured_payload == {"type": "keeper_scene_introduction", "scene_id": MECHANISM,
                                               "clue_share_request_action_id": case.request_id}
    assert introduction.visible_to == [case.actors[2]]
    assert not pending_clue_share_requests(after.authoritative_actions)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, case) == after


def test_multiple_descriptions_use_each_original_audience_without_unlocking_a_locked_route(client: TestClient) -> None:
    case = _pending(client, targets=(2, 3))
    service = client.app.state.session_service
    service.introduce_keeper_scene(case.sid, CAVE, KeeperSceneIntroductionRequest(
        operator_id=case.keeper, expected_state_version=_state(client, case).state_version,
        actor_ids=[case.actors[0], case.actors[3]], introduction_confirmed=True,
    ))
    before = _state(client, case)
    assert _decide(client, case, scene_introduction_ids=[MECHANISM, CAVE]).status_code == 201
    after = _state(client, case)
    assert after.state_version == before.state_version + 1
    assert after.canonical_state.scene_gate_runtime == before.canonical_state.scene_gate_runtime
    assert after.investigator_scenes == before.investigator_scenes
    assert after.timeline[:-3] == before.timeline
    introductions = {event.structured_payload["scene_id"]: event for event in after.timeline[-2:]}
    assert introductions[MECHANISM].visible_to == case.actors[2:]
    assert introductions[CAVE].visible_to == [case.actors[2]]
    cave = next(scene for scene in after.scenario.scenes if scene.scene_id == CAVE)
    assert not is_scene_known_to_investigator(cave, case.actors[1])


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_ordinary_decision_preserves_existing_knowledge_policy(client: TestClient, decision: str) -> None:
    case = _pending(client)
    before = _state(client, case)
    assert _decide(client, case, decision=decision, scene_introduction_ids=[],
                   scene_introductions_confirmed=False).status_code == 201
    after = _state(client, case)
    assert after.scenario.scenes == before.scenario.scenes
    assert len(after.timeline) == len(before.timeline) + 1
    if decision == "reject":
        assert after.scenario.clues == before.scenario.clues


@pytest.mark.parametrize("changes", [
    {"scene_introductions_confirmed": False},
    {"scene_introductions_confirmed": "true"},
    {"scene_introduction_ids": []},
    {"scene_introduction_ids": [MECHANISM, MECHANISM]},
    {"scene_introduction_ids": [" "]},
    {"scene_introduction_ids": [f"scene.{i}" for i in range(13)]},
    {"expected_state_version": None},
    {"decision": "reject"},
])
def test_new_handoff_requires_explicit_valid_current_approval(changes: dict) -> None:
    with pytest.raises(ValidationError):
        KeeperClueShareDecisionRequest.model_validate({
            "operator_id": "keeper", "decision": "approve", "expected_state_version": 3,
            "scene_introduction_ids": [MECHANISM], "scene_introductions_confirmed": True, **changes,
        })


@pytest.mark.parametrize("scene_id", [CAVE, "scene.unknown", "scene.fog_harbor_inn"])
def test_unknown_unlearned_or_already_known_locations_reject_the_entire_decision(
    client: TestClient, scene_id: str,
) -> None:
    case = _pending(client)
    before = _state(client, case)
    response = _decide(client, case, scene_introduction_ids=[MECHANISM, scene_id])
    assert response.status_code == 400
    assert _state(client, case) == before
    assert len(pending_clue_share_requests(before.authoritative_actions)) == 1


def test_stale_version_does_not_allow_delivery(client: TestClient) -> None:
    case = _pending(client)
    before = _state(client, case)
    assert _decide(client, case, expected_state_version=before.state_version - 1).status_code == 409
    assert _state(client, case) == before


def test_save_failure_discards_both_clue_and_location_delivery(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    case = _pending(client)
    before = _state(client, case)
    repository = client.app.state.session_service.repository

    def fail_save(*args: object, **kwargs: object) -> None:
        raise ConflictError("synthetic version conflict at save")

    monkeypatch.setattr(repository, "save", fail_save)
    assert _decide(client, case).status_code == 409
    assert _state(client, case) == before


def test_snapshot_insert_failure_rolls_back_database_update_and_leaves_request_pending(client: TestClient) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord

    case = _pending(client)
    before = _state(client, case)

    def fail(*args: object) -> None:
        raise RuntimeError("synthetic handoff snapshot failure")

    event.listen(SessionSnapshotRecord, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="handoff snapshot failure"):
            _decide(client, case)
    finally:
        event.remove(SessionSnapshotRecord, "before_insert", fail)
    assert _state(client, case) == before
    assert len(pending_clue_share_requests(_state(client, case).authoritative_actions)) == 1


def test_private_registry_cannot_be_shared_even_with_forged_source_knowledge(client: TestClient) -> None:
    case = _pending(client)
    service = client.app.state.session_service
    state = _state(client, case)
    scene = next(item for item in state.scenario.scenes if item.scene_id == CAVE)
    scene.visibility_scope = VisibilityScope.KP_ONLY
    scene.revealed = True
    scene.known_to_actor_ids = [case.actors[0]]
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="synthetic_private_registry")
    before = _state(client, case)
    assert _decide(client, case, scene_introduction_ids=[MECHANISM, CAVE]).status_code == 400
    assert _state(client, case) == before


def test_known_place_in_request_is_rechecked_after_knowledge_changes(client: TestClient) -> None:
    case = _pending(client)
    state = _state(client, case)
    next(scene for scene in state.scenario.scenes if scene.scene_id == MECHANISM).known_to_actor_ids = [case.actors[1]]
    version = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, expected_version=version, reason="synthetic_visibility_change")
    before = _state(client, case)
    assert _decide(client, case).status_code == 400
    assert _state(client, case) == before


def test_concurrent_plain_and_location_approvals_make_only_one_decision(client: TestClient) -> None:
    case = _pending(client)
    service = client.app.state.session_service
    before = _state(client, case)

    def decide(with_scene: bool) -> bool | None:
        request = KeeperClueShareDecisionRequest.model_validate(_payload(
            client, case, expected_state_version=before.state_version,
            scene_introduction_ids=[MECHANISM] if with_scene else [], scene_introductions_confirmed=with_scene,
        ))
        try:
            service.decide_investigator_clue_share(case.sid, request, clue_share_request_action_id=case.request_id)
            return with_scene
        except (ConflictError, ValueError):
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(decide, [False, True]))
    winners = [result for result in outcomes if result is not None]
    assert len(winners) == 1
    after = _state(client, case)
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    scene = next(item for item in after.scenario.scenes if item.scene_id == MECHANISM)
    assert is_scene_known_to_investigator(scene, case.actors[2]) == winners[0]


@pytest.mark.parametrize("queue", [False, True])
def test_both_keeper_forms_preview_unselected_places_and_commit_one_scoped_handoff(
    client: TestClient, queue: bool,
) -> None:
    case = _pending(client)
    base = f"/app/sessions/{case.sid}/keeper"
    query = urlencode({"source": "collaboration", "prompt": f"clue_share:{case.request_id}"})
    page = client.get(base + "/prompts?" + query if queue else base)
    assert page.status_code == 200
    form = next(value for value in re.findall(r'<form\b.*?</form>', page.text, re.S)
                if f"clue-share-requests/{case.request_id}/decision" in value and 'value="approve"' in value)
    assert "可选：同时介绍本次交流的已知地点" in form
    assert f'name="introduce_scene__{MECHANISM}"' in form
    assert "钟楼内部只见一组停摆齿轮" not in form
    assert not re.search(r'<input[^>]*\bchecked\b', form)
    body = {"operator_id": case.keeper, "expected_state_version": str(_state(client, case).state_version),
            "decision": "approve", f"introduce_scene__{MECHANISM}": "true", "scene_introductions_confirmed": "true",
            **REMOTE_FORM}
    if queue:
        body["decision_confirmed"] = "true"
    target = base + f"/clue-share-requests/{case.request_id}/decision" + ("?" + query + "&return_to_queue=true" if queue else "")
    before = _state(client, case)
    response = client.post(target, data=body, follow_redirects=False)
    assert response.status_code == 303, response.text[:600]
    after = _state(client, case)
    assert after.state_version == before.state_version + 1
    assert after.scenario.scenes != before.scenario.scenes
    for _ in range(2):
        assert client.get(response.headers["location"]).status_code == 200
    assert _state(client, case) == after
    if queue:
        assert "本次一并介绍的地点（已保存原文）" in client.get(response.headers["location"]).text


def test_other_investigator_cannot_approve_the_handoff_on_real_role_boundary(client: TestClient) -> None:
    case = _pending(client)
    before = _state(client, case)
    browser = _network_client(client.app)
    try:
        _join(browser, case.actors[2], case.sid)
        response = browser.post(f"/sessions/{case.sid}/keeper/clue-share-requests/{case.request_id}/decision",
                                json=_payload(client, case), headers={"origin": LOCAL_ORIGIN})
        assert response.status_code == 403
        assert _state(client, case) == before
    finally:
        browser.close()


def test_form_escapes_content_and_never_offers_keeper_only_or_source_unknown_places() -> None:
    scenes = [
        {"scene_id": "safe", "title": '<img src=x onerror="attack">', "summary": "<script>text</script>",
         "revealed": True, "known_to_actor_ids": ["source"]},
        {"scene_id": "private", "title": "NEVER_SHOW_PRIVATE", "summary": "secret", "revealed": True,
         "visibility_scope": "kp_only"},
        {"scene_id": "unknown", "title": "NEVER_SHOW_UNKNOWN", "summary": "secret", "known_to_actor_ids": []},
    ]
    html = render_clue_share_scene_choices({"scenario": {"scenes": scenes}}, source_actor_id="source", target_actor_ids=["target"])
    assert "NEVER_SHOW" not in html and "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html and "&lt;img" in html


@pytest.mark.parametrize("targets", [[], ["foreign"], ["investigator-3", "investigator-3"]])
def test_pure_plan_does_not_invent_or_merge_recipients(client: TestClient, targets: list[str]) -> None:
    case = _pending(client)
    with pytest.raises(ValueError, match="clue_share_scene_introduction_invalid"):
        plan_shared_scene_introductions(_state(client, case), source_actor_id=case.actors[0],
                                        target_actor_ids=targets, scene_ids=[MECHANISM])


def test_queue_rejects_duplicate_location_fields_before_any_delivery(client: TestClient) -> None:
    case = _pending(client)
    before = _state(client, case)
    url = f"/app/sessions/{case.sid}/keeper/clue-share-requests/{case.request_id}/decision?return_to_queue=true&source=collaboration"
    body = urlencode([
        ("operator_id", case.keeper), ("expected_state_version", str(before.state_version)),
        ("decision", "approve"), ("decision_confirmed", "true"),
        (f"introduce_scene__{MECHANISM}", "true"), (f"introduce_scene__{MECHANISM}", "true"),
        ("scene_introductions_confirmed", "true"),
    ])
    response = client.post(url, content=body, headers={"content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400
    assert _state(client, case) == before
