from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KPDraftRequest, PlayerActionRequest, ReviewDraftRequest, SessionState, ViewerRole
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


RESULT = "你核对了借阅存根上的第三次签收时间。"
PRIVATE_SOURCE = "我独自核对与旧案身份有关的借阅存根。"


def _state(client: TestClient, sid: str) -> SessionState:
    state = client.app.state.session_service.repository.get(sid)
    assert state is not None
    return state


def _start(client: TestClient, *, fail_forward: bool = False, party: bool = False, known_public: bool = False) -> str:
    trigger = {"action_types": ["verify_archive_record"], "reveal_to": "party" if party else "actor",
               "assign_to_actor": True}
    clue = {"clue_id": "clue.archive-stub", "title": "第三次签收存根", "text": RESULT,
            "visibility_scope": "kp_only"}
    if fail_forward:
        clue.update(core_clue_flag=True, alternate_paths=["询问保管员", "核对异地副本"],
                    fail_forward_text="存根字迹不清，但保管员能指出副本位置；核对需要额外时间。",
                    fail_forward_triggers=[trigger])
    else:
        clue["discovery_triggers"] = [trigger]
    if known_public:
        clue.update(visibility_scope="public", status="shared_with_party")
    reply = client.post("/sessions/start", json={
        "keeper_name": "模组主持人", "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, 5)],
        "scenario": make_scenario(clues=[clue]),
    })
    assert reply.status_code == 201, reply.text
    return reply.json()["session_id"]


def _source(client: TestClient, sid: str, actor: str) -> str:
    result = client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, action_text=f"{PRIVATE_SOURCE}{actor}", visibility_scope="investigator_private", visible_to=[actor],
        expected_state_version=_state(client, sid).state_version,
    ))
    assert result.authoritative_action is not None
    return result.authoritative_action.action_id


def _draft(client: TestClient, sid: str, sources: list[str], *, actor: str = "investigator-1", party: bool = False) -> str:
    result = client.app.state.session_service.submit_kp_draft(sid, KPDraftRequest(
        draft_text=RESULT, visibility_scope="public" if party else "investigator_private", visible_to=[] if party else [actor],
        structured_action={"type": "verify_archive_record", "source_player_action_ids": sources},
        expected_state_version=_state(client, sid).state_version,
    ))
    assert result.draft_action is not None
    return result.draft_action.draft_id


def _review(client: TestClient, sid: str, draft: str, *, confirm: bool = False, decision: str = "approve") -> None:
    client.app.state.session_service.review_draft_action(sid, draft, ReviewDraftRequest(
        reviewer_id=_state(client, sid).keeper_id, decision=decision, audience_expansion_confirmed=confirm,
        expected_state_version=_state(client, sid).state_version,
    ))


@pytest.mark.parametrize("fail_forward", [False, True])
def test_keeper_review_assigns_triggered_clue_to_original_investigator_not_keeper(
    client: TestClient, fail_forward: bool,
) -> None:
    sid = _start(client, fail_forward=fail_forward)
    source = _source(client, sid, "investigator-1")
    draft = _draft(client, sid, [source])
    pending = _state(client, sid)
    assert pending.scenario.clues[0].status == "undiscovered"
    assert pending.scenario.clues[0].owner_actor_ids == []
    _review(client, sid, draft)
    state = _state(client, sid)
    clue = state.scenario.clues[0]
    assert clue.discovered_by == clue.owner_actor_ids == clue.visible_to == ["investigator-1"]
    assert clue.status == "private_to_actor"
    assert state.keeper_id not in clue.owner_actor_ids
    assert source not in inspect_player_turn(state).source_action_ids
    service = client.app.state.session_service
    for i in range(1, 5):
        view = service.get_session_view(sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        assert (RESULT in view.model_dump_json()) is (i == 1)


def test_independent_private_discovery_preserves_previous_knowledge_after_restart(client: TestClient) -> None:
    sid = _start(client)
    for actor in ("investigator-1", "investigator-2"):
        source = _source(client, sid, actor)
        draft = _draft(client, sid, [source], actor=actor)
        # Adding the second discoverer cannot broadcast the first one's declaration.
        _review(client, sid, draft, confirm=actor == "investigator-2")
    with TestClient(create_app(client.app.state.settings)) as resumed:
        clue = _state(resumed, sid).scenario.clues[0]
        assert set(clue.visible_to) == set(clue.owner_actor_ids) == set(clue.discovered_by) == {"investigator-1", "investigator-2"}
        service = resumed.app.state.session_service
        for i in range(1, 5):
            view = service.get_session_view(sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
            assert (RESULT in view.model_dump_json()) is (i <= 2)
            for actor in ("investigator-1", "investigator-2"):
                if actor != f"investigator-{i}":
                    assert f"{PRIVATE_SOURCE}{actor}" not in view.model_dump_json()


def test_public_keeper_trigger_without_source_does_not_invent_an_investigator_owner(client: TestClient) -> None:
    sid = _start(client, party=True)
    draft = _draft(client, sid, [], party=True)
    _review(client, sid, draft)
    clue = _state(client, sid).scenario.clues[0]
    assert clue.status == "shared_with_party"
    assert clue.owner_actor_ids == clue.discovered_by == []


def test_unbound_private_trigger_fails_without_write_and_can_be_rejected(client: TestClient) -> None:
    sid = _start(client)
    draft = _draft(client, sid, [])
    before = _state(client, sid)
    with pytest.raises(ValueError, match="来源调查员"):
        _review(client, sid, draft)
    assert _state(client, sid) == before
    _review(client, sid, draft, decision="reject")
    assert _state(client, sid).scenario.clues[0].status == "undiscovered"


@pytest.mark.parametrize("count", [2, 3, 4])
def test_joint_trigger_uses_only_selected_declarers_and_needs_disclosure_consent(client: TestClient, count: int) -> None:
    sid = _start(client)
    actors = [f"investigator-{i}" for i in range(1, count + 1)]
    sources = [_source(client, sid, actor) for actor in actors]
    service = client.app.state.session_service
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text=RESULT, visibility_scope="shared_subset", visible_to=actors,
        structured_action={"type": "verify_archive_record", "source_player_action_ids": sources},
        expected_state_version=_state(client, sid).state_version,
    )).draft_action
    before = _state(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        _review(client, sid, draft.draft_id)
    assert _state(client, sid) == before
    _review(client, sid, draft.draft_id, confirm=True)
    clue = _state(client, sid).scenario.clues[0]
    assert clue.visible_to == clue.owner_actor_ids == clue.discovered_by == actors
    for i in range(1, 5):
        actor = f"investigator-{i}"
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert (RESULT in view) is (i <= count)
        for origin in actors:
            if origin != actor:
                assert f"{PRIVATE_SOURCE}{origin}" not in view


@pytest.mark.parametrize("origin", ["missing", "other_session", "forged_actor"])
def test_unverifiable_trigger_source_cannot_assign_or_publish_a_clue(client: TestClient, origin: str) -> None:
    sid = _start(client, party=origin != "forged_actor")
    sources = ["missing-action"]
    if origin == "other_session":
        other = _start(client)
        sources = [_source(client, other, "investigator-1")]
    if origin == "forged_actor":
        service = client.app.state.session_service
        draft = service.submit_kp_draft(sid, KPDraftRequest(
            draft_text=RESULT, visibility_scope="investigator_private", visible_to=["investigator-1"],
            structured_action={"type": "verify_archive_record", "source_actor_ids": ["investigator-1"]},
            expected_state_version=_state(client, sid).state_version,
        )).draft_action.draft_id
    else:
        draft = _draft(client, sid, sources, party=True)
    before = _state(client, sid)
    with pytest.raises(ValueError, match="来源调查员"):
        _review(client, sid, draft, confirm=True)
    assert _state(client, sid) == before


def test_private_trigger_cannot_rehide_an_already_public_clue(client: TestClient) -> None:
    sid = _start(client, known_public=True)
    source = _source(client, sid, "investigator-2")
    draft = _draft(client, sid, [source], actor="investigator-2")
    before = _state(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        _review(client, sid, draft)
    assert _state(client, sid) == before
    _review(client, sid, draft, confirm=True)
    clue = _state(client, sid).scenario.clues[0]
    assert clue.visibility_scope == "public" and clue.status == "shared_with_party"
    assert clue.discovered_by == clue.owner_actor_ids == ["investigator-2"]
    for i in range(1, 5):
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert RESULT in view
        if i != 2:
            assert f"{PRIVATE_SOURCE}investigator-2" not in view


@pytest.mark.parametrize("forged_source", ["existing", "missing"])
def test_investigators_own_action_cannot_reattribute_discovery_through_metadata(
    client: TestClient, forged_source: str,
) -> None:
    sid = _start(client)
    source = _source(client, sid, "investigator-1")
    service = client.app.state.session_service
    result = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-2", action_text="我独自核对存根，不替同伴采取行动。",
        visibility_scope="investigator_private", visible_to=["investigator-2"],
        structured_action={"type": "verify_archive_record",
                           "source_player_action_ids": [source if forged_source == "existing" else "unknown-action"]},
        expected_state_version=_state(client, sid).state_version,
    ))
    assert result.authoritative_action.actor_id == "investigator-2"
    state = _state(client, sid)
    clue = state.scenario.clues[0]
    assert clue.visible_to == clue.owner_actor_ids == clue.discovered_by == ["investigator-2"]
    assert source in inspect_player_turn(state).source_action_ids
    peer = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    assert RESULT not in peer.model_dump_json()


@pytest.mark.parametrize("scope", ["public", "investigator_private", "shared_subset", None])
def test_investigator_result_label_does_not_claim_private_results_are_public(scope: str | None) -> None:
    from coc_runner.api.routes.web_app import _render_investigator_turn_status

    card = _render_investigator_turn_status({
        "session_status": "active", "visible_events": [{
            "event_type": "reviewed_action", "visibility_scope": scope, "text": RESULT,
            "actor_id": "keeper-1", "actor_type": "keeper",
            "created_at": "2026-10-21T12:00:00Z",
        }],
    }, viewer_id="investigator-1")
    assert RESULT in card
    if scope == "public":
        assert "Keeper 已确认公开结果" in card
    else:
        assert "Keeper 已确认限定范围结果" in card
        assert "不代表全桌都已知情" in card
        assert "Keeper 已确认公开结果" not in card
