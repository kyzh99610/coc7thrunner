from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.demo_play_loop import build_fog_harbor_demo_turn_draft
from coc_runner.domain.models import (
    ActionEffects, ClueProgressState, ClueStateEffect, KPDraftRequest, PlayerActionRequest,
    ReviewDraftRequest, StatusEffect, ViewerRole, VisibilityScope,
)
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _session, _post
from tests.helpers import make_participant, make_scenario


PRIVATE_DECLARATION = "仅供本人和 Keeper 核对的私人联络暗号。"
SAFE_RESULT = "你们已经得到可以公开核验的码头时间记录。"


def _private_source(client: TestClient, *, scope: str = "investigator_private", recipients: tuple[int, ...] = (0,)):
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "江宁")
    _start(client, sid, keeper)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actors[0], action_text=PRIVATE_DECLARATION,
        visibility_scope=scope, visible_to=[actors[i] for i in recipients],
        expected_state_version=_session(client, sid).state_version,
    )).authoritative_action
    assert source is not None
    return sid, keeper, actors, source


def _legacy_public_draft(client: TestClient):
    sid, keeper, actors, source = _private_source(client)
    service = client.app.state.session_service
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text=SAFE_RESULT, visibility_scope="public",
        structured_action={"type": "keeper_narration", "source_player_action_ids": [source.action_id],
                           "player_action_excerpt": PRIVATE_DECLARATION,
                           "player_action_excerpts": [{"actor_id": actors[0], "text": PRIVATE_DECLARATION}]},
        expected_state_version=_session(client, sid).state_version,
    )).draft_action
    assert draft is not None
    return sid, keeper, actors, source, draft


def test_default_deterministic_draft_preserves_private_source_audience(client: TestClient) -> None:
    sid, _, actors, _ = _private_source(client)
    plan = build_fog_harbor_demo_turn_draft(_session(client, sid))
    assert plan.request.visibility_scope == "investigator_private"
    assert plan.request.visible_to == [actors[0]]
    assert all(not effect.share_with_party for effect in plan.request.effects.clue_state_effects)


@pytest.mark.parametrize("decision", ["approve", "edit", "manual_override"])
def test_legacy_public_draft_needs_fresh_explicit_audience_confirmation(client: TestClient, decision: str) -> None:
    sid, keeper, _, _, draft = _legacy_public_draft(client)
    service = client.app.state.session_service
    before = _session(client, sid).model_copy(deep=True)
    with pytest.raises(ValueError):
        service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=keeper, decision=decision, final_text=SAFE_RESULT,
            expected_state_version=before.state_version,
        ))
    assert _session(client, sid) == before


def test_publishing_reviewed_result_never_publishes_raw_source_metadata(client: TestClient) -> None:
    sid, keeper, actors, _, draft = _legacy_public_draft(client)
    service = client.app.state.session_service
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="approve", audience_expansion_confirmed=True,
        expected_state_version=_session(client, sid).state_version,
    ))
    for actor in actors[1:]:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert SAFE_RESULT in view
        assert PRIVATE_DECLARATION not in view
    saved = _session(client, sid)
    assert saved.draft_actions[-1].structured_action["player_action_excerpt"] == PRIVATE_DECLARATION
    assert saved.reviewed_actions[-1].final_structured_action["audience_expansion_confirmed"] is True


def test_default_group_result_preserves_original_witnesses_and_survives_restart(client: TestClient) -> None:
    sid, keeper, actors, _ = _private_source(client, scope="shared_subset", recipients=(0, 2))
    service = client.app.state.session_service
    plan = build_fog_harbor_demo_turn_draft(_session(client, sid))
    assert plan.request.visibility_scope == "shared_subset"
    assert plan.request.visible_to == [actors[0], actors[2]]
    assert all(effect.private_to_actor_ids == [actors[0], actors[2]] for effect in plan.request.effects.clue_state_effects)
    draft = service.submit_kp_draft(sid, plan.request.model_copy(update={
        "expected_state_version": _session(client, sid).state_version,
    })).draft_action
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="approve", expected_state_version=_session(client, sid).state_version,
    ))
    with TestClient(create_app(client.app.state.settings)) as resumed:
        saved_service = resumed.app.state.session_service
        for index, actor in enumerate(actors):
            view = saved_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
            assert (draft.draft_text in view) is (index in {0, 2})
            assert (PRIVATE_DECLARATION in view) is (index in {0, 2})


def test_incompatible_private_declarations_cannot_be_silently_combined(client: TestClient) -> None:
    sid, _, actors, _ = _private_source(client)
    service = client.app.state.session_service
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actors[1], action_text="第二人的独立私话", visibility_scope="investigator_private",
        visible_to=[actors[1]], expected_state_version=_session(client, sid).state_version,
    ))
    before = _session(client, sid)
    with pytest.raises(ValueError, match="incompatible_sources"):
        build_fog_harbor_demo_turn_draft(before)
    reply = _post(client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid)
    assert "demo_error=draft-audience-incompatible" in reply.headers["location"]
    assert _session(client, sid) == before


def test_ui_defaults_to_original_audience_and_requires_separate_review_consent(client: TestClient) -> None:
    sid, keeper, actors, _ = _private_source(client)
    service = client.app.state.session_service
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert '<option value="source">保留原声明的共同接收范围（默认）</option>' in page
    prepared = _post(client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
                     data={"draft_result_visibility": "public"})
    assert "demo_result=draft-prepared" in prepared.headers["location"]
    draft = _session(client, sid).draft_actions[-1]
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'name="audience_expansion_confirmed" value="true"' in page
    assert 'name="audience_expansion_confirmed" value="true" checked' not in page
    assert page.index('name="audience_expansion_confirmed"') < page.index('name="review_context_confirmed"')
    before = _session(client, sid)
    rejected = _post(client, f"/app/sessions/{sid}/draft-actions/{draft.draft_id}/review", session_id=sid,
                     data={"reviewer_id": keeper, "decision": "approve"})
    assert "demo_error=draft-audience-expansion-required" in rejected.headers["location"]
    assert _session(client, sid) == before
    approved = _post(client, f"/app/sessions/{sid}/draft-actions/{draft.draft_id}/review", session_id=sid,
                     data={"reviewer_id": keeper, "decision": "approve", "audience_expansion_confirmed": "true"})
    assert "demo_result=review-approved" in approved.headers["location"]
    for actor in actors[1:]:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert draft.draft_text in view and PRIVATE_DECLARATION not in view


@pytest.mark.parametrize("forged", ["draft", "edited_metadata", "deleted_source"])
def test_metadata_cannot_forge_human_audience_consent_or_erase_original_sources(client: TestClient, forged: str) -> None:
    sid, keeper, _, _, draft = _legacy_public_draft(client)
    service = client.app.state.session_service
    if forged == "draft":
        session = _session(client, sid)
        session.draft_actions[-1].structured_action["audience_expansion_confirmed"] = True
        version = session.state_version
        session.state_version += 1
        service.repository.save(session, expected_version=version, reason="test_legacy_forged_flag")
    final = {**draft.structured_action, "audience_expansion_confirmed": True}
    if forged == "deleted_source":
        final.pop("source_player_action_id", None)
        final["source_player_action_ids"] = []
    before = _session(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=keeper, decision="edit", final_text=SAFE_RESULT,
            final_structured_action=final, expected_state_version=before.state_version,
        ))
    assert _session(client, sid) == before


@pytest.mark.parametrize("automatic", [False, True])
def test_private_body_cannot_hide_public_clue_effects_from_the_review_gate(client: TestClient, automatic: bool) -> None:
    service = client.app.state.session_service
    if automatic:
        started = client.post("/sessions/start", json={
            "keeper_name": "Keeper", "participants": [make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"), make_participant("ai-1", "测试 AI", kind="ai")],
            "scenario": make_scenario(clues=[{
                "clue_id": "clue.test-trigger", "title": "时间记录", "text": SAFE_RESULT,
                "visibility_scope": "kp_only", "discovery_triggers": [{
                    "action_types": ["private_test_trigger"], "reveal_to": "party",
                    "status_on_discovery": "shared_with_party"}],
            }]),
        })
        assert started.status_code == 201
        sid, keeper, actors = started.json()["session_id"], "keeper-1", ["investigator-1", "investigator-2"]
        source = service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actors[0], action_text=PRIVATE_DECLARATION, visibility_scope="investigator_private", visible_to=[actors[0]],
            expected_state_version=_session(client, sid).state_version,
        )).authoritative_action
        draft = service.submit_player_action(sid, PlayerActionRequest(
            actor_id="ai-1", action_text="仅向林舟报告候选结果。", visibility_scope="investigator_private", visible_to=[actors[0]],
            structured_action={"type": "private_test_trigger", "source_player_action_ids": [source.action_id]},
            expected_state_version=_session(client, sid).state_version,
        )).draft_action
    else:
        sid, keeper, actors, source = _private_source(client)
        session = _session(client, sid)
        draft = service.submit_kp_draft(sid, KPDraftRequest(
            draft_text="仅向本人报告当前核对结果。", visibility_scope="investigator_private", visible_to=[actors[0]],
            structured_action={"type": "private_test_trigger", "source_player_action_ids": [source.action_id]},
            effects=ActionEffects(clue_state_effects=[ClueStateEffect(
                clue_id=session.scenario.clues[0].clue_id, share_with_party=True, status="shared_with_party")]),
            expected_state_version=session.state_version,
        )).draft_action
    before = _session(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=keeper, decision="approve", expected_state_version=before.state_version))
    assert _session(client, sid) == before
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="approve", audience_expansion_confirmed=True,
        expected_state_version=before.state_version))
    assert _session(client, sid).scenario.clues[0].visibility_scope == "public"


def test_public_review_event_does_not_disclose_another_players_private_effects(client: TestClient) -> None:
    sid, keeper, actors, _, draft = _legacy_public_draft(client)
    service = client.app.state.session_service
    private_note = "复核后的个人秘密仍只存放在本人的人物状态中。"
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="edit", final_text=SAFE_RESULT, audience_expansion_confirmed=True,
        final_effects=ActionEffects(status_effects=[StatusEffect(actor_id=actors[0], add_private_notes=[private_note])]),
        expected_state_version=_session(client, sid).state_version,
    ))
    for index, actor in enumerate(actors):
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert SAFE_RESULT in view
        assert (private_note in view) is (index == 0)
    assert private_note in _session(client, sid).model_dump_json()


@pytest.mark.parametrize("field", ["owner_actor_ids", "add_owner_actor_ids", "discovered_by", "add_discovered_by"])
@pytest.mark.parametrize("split_effects", [False, True])
def test_inferred_private_clue_recipients_require_separate_confirmation(
    client: TestClient, field: str, split_effects: bool,
) -> None:
    sid, keeper, actors, source = _private_source(client)
    service = client.app.state.session_service
    clue = _session(client, sid).scenario.clues[0]
    effects = [ClueStateEffect(clue_id=clue.clue_id,
                              status=None if split_effects else "private_to_actor", **{field: [actors[1]]})]
    if split_effects:
        effects.append(ClueStateEffect(clue_id=clue.clue_id, status="private_to_actor"))
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="只向原行动者报告核对结果。", visibility_scope="investigator_private", visible_to=[actors[0]],
        structured_action={"source_player_action_ids": [source.action_id]},
        effects=ActionEffects(clue_state_effects=effects),
        expected_state_version=_session(client, sid).state_version,
    )).draft_action
    before = _session(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=keeper, decision="approve", expected_state_version=before.state_version))
    assert _session(client, sid) == before
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="approve", audience_expansion_confirmed=True,
        expected_state_version=before.state_version))
    peer = service.get_session_view(sid, viewer_id=actors[1], viewer_role=ViewerRole.INVESTIGATOR)
    assert any(item.clue_id == clue.clue_id for item in peer.scenario.clues)
    assert PRIVATE_DECLARATION not in peer.model_dump_json()


@pytest.mark.parametrize("reference", ["id", "title", "fallback_title"])
def test_discovering_an_existing_public_clue_also_checks_actual_audience(
    client: TestClient, reference: str,
) -> None:
    sid, keeper, actors, source = _private_source(client)
    service = client.app.state.session_service
    session = _session(client, sid)
    clue = session.scenario.clues[0]
    clue.visibility_scope = VisibilityScope.PUBLIC
    clue.status = ClueProgressState.UNDISCOVERED
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_public_undiscovered_clue")
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="仅向本人报告。", visibility_scope="investigator_private", visible_to=[actors[0]],
        structured_action={"source_player_action_ids": [source.action_id]},
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=clue.clue_id if reference == "id" else "missing-reference" if reference == "fallback_title" else None,
            clue_title=clue.title if reference != "id" else None, status="discovered")]),
        expected_state_version=_session(client, sid).state_version,
    )).draft_action
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "这份草稿的结果或效果会传给原声明接收范围以外的人" in page
    before = _session(client, sid)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=keeper, decision="approve", expected_state_version=before.state_version))
    assert _session(client, sid) == before


def test_public_sources_keep_the_existing_public_default(client: TestClient) -> None:
    sid, _, _, _ = _private_source(client, scope="public", recipients=())
    plan = build_fog_harbor_demo_turn_draft(_session(client, sid))
    assert plan.request.visibility_scope == "public" and plan.request.visible_to == []


@pytest.mark.parametrize("value", ["true", 1, "false"])
def test_review_consent_must_be_an_actual_boolean(value: object) -> None:
    with pytest.raises(ValidationError):
        ReviewDraftRequest(reviewer_id="keeper", decision="approve", audience_expansion_confirmed=value)
