from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import (
    DEMO_DRAFT_ACTION_TYPE, build_fog_harbor_demo_turn_draft, inspect_fog_harbor_demo_round,
)
from coc_runner.application.player_turn_resolution import (
    action_resolved_player_action_ids, finalized_rule_check_receipt_ids, inspect_player_turn,
    pending_draft_rule_check_receipt_ids, require_rule_check_adjustment_open,
)
from coc_runner.domain.models import (
    ActionEffects, InvestigatorSkillCheckRequest, KPDraftRequest, PlayerActionRequest, ReviewDraftRequest,
    SessionState, UpdateSessionLifecycleRequest, ViewerRole,
)
from coc_runner.domain.player_declaration import is_keeper_declaration_author
from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend


def _state(client: TestClient, sid: str) -> SessionState:
    state = client.app.state.session_service.repository.get(sid)
    assert state is not None
    return state


def _start(client: TestClient, *, fog: bool = False) -> str:
    response = client.post("/sessions/start", json={
        "keeper_name": "自测主持人", "scenario": fog_harbor_bells_payload() if fog else make_scenario(),
        "participants": [make_participant("investigator-1", "林舟"), make_participant("investigator-2", "周岚"),
                         make_participant("ai-1", "AI 同伴", kind="ai")],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    client.app.state.session_service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id="keeper-1", target_status="active", expected_state_version=_state(client, sid).state_version))
    return sid


def _human(client: TestClient, sid: str, actor: str = "investigator-1") -> str:
    action = client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, action_text=f"{actor} 独立核对码头记录。", structured_action={"type": "free_text_action"},
        expected_state_version=_state(client, sid).state_version,
    )).authoritative_action
    assert action is not None
    return action.action_id


def _ai(client: TestClient, sid: str, sources: list[str], *, fog_metadata: bool = False) -> str:
    draft = client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
        actor_id="ai-1", action_text="我作为 AI 同伴独立整理自己已知的资料。",
        structured_action={"type": DEMO_DRAFT_ACTION_TYPE if fog_metadata else "ai_investigate",
                           "source_player_action_ids": sources, "resolves_player_actions": True,
                           "actor_type": "keeper", "demo_round": 1},
        expected_state_version=_state(client, sid).state_version,
    )).draft_action
    assert draft is not None
    return draft.draft_id


def _review(client: TestClient, sid: str, draft: str, *, decision: str = "approve") -> None:
    client.app.state.session_service.review_draft_action(sid, draft, ReviewDraftRequest(
        reviewer_id="keeper-1", decision=decision, final_text="Keeper 修改后保留的 AI 同伴自身行动。",
        expected_state_version=_state(client, sid).state_version,
    ))


@pytest.mark.parametrize("decision", ["approve", "edit", "manual_override"])
def test_reviewing_ai_action_cannot_lock_or_close_human_declarations(client: TestClient, decision: str) -> None:
    sid = _start(client)
    sources = [_human(client, sid), _human(client, sid, "investigator-2")]
    ai_draft = _ai(client, sid, sources)
    pending = inspect_player_turn(_state(client, sid))
    assert set(pending.source_action_ids) == set(sources)
    assert pending.pending_draft_source_ids == ()
    _review(client, sid, ai_draft, decision=decision)
    after = _state(client, sid)
    ai_action = after.authoritative_actions[-1]
    assert ai_action.actor_type == "investigator" and ai_action.actor_id == "ai-1"
    assert action_resolved_player_action_ids(ai_action) == ()
    assert set(inspect_player_turn(after).source_action_ids) == set(sources)
    keeper_draft = client.app.state.session_service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="Keeper 明确裁定两人的调查结果。", structured_action={"source_player_action_ids": sources},
        visibility_scope="public", effects=ActionEffects(),
        expected_state_version=after.state_version,
    )).draft_action
    _review(client, sid, keeper_draft.draft_id)
    assert inspect_player_turn(_state(client, sid)).source_action_ids == ()


def test_ai_reference_does_not_freeze_or_finalize_human_dice_evidence(client: TestClient) -> None:
    sid = _start(client)
    source = _human(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(90)
    service.dice_execution_backend = backend
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source,
        expected_state_version=_state(client, sid).state_version,
    )).authoritative_action
    original_receipt = receipt.model_copy(deep=True)
    draft = _ai(client, sid, [source])
    assert receipt.action_id not in pending_draft_rule_check_receipt_ids(_state(client, sid))
    require_rule_check_adjustment_open(_state(client, sid), receipt.action_id)
    _review(client, sid, draft)
    after = _state(client, sid)
    assert receipt.action_id not in finalized_rule_check_receipt_ids(after)
    require_rule_check_adjustment_open(after, receipt.action_id)
    assert next(action for action in after.authoritative_actions if action.action_id == receipt.action_id) == original_receipt
    assert len(backend.requests) == 1


def test_saved_ai_review_metadata_does_not_close_human_source_after_restart(client: TestClient) -> None:
    sid = _start(client)
    source = _human(client, sid)
    draft = _ai(client, sid, [source])
    _review(client, sid, draft)
    before = _state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid) == before
        assert source in inspect_player_turn(_state(resumed, sid)).source_action_ids


def test_ai_demo_metadata_cannot_advance_or_block_keeper_round(client: TestClient) -> None:
    sid = _start(client, fog=True)
    source = _human(client, sid)
    draft = _ai(client, sid, [source], fog_metadata=True)
    pending = inspect_fog_harbor_demo_round(_state(client, sid))
    assert pending.round_number == 1 and not pending.pending_draft
    assert build_fog_harbor_demo_turn_draft(_state(client, sid)).source_action_ids == (source,)
    _review(client, sid, draft)
    after = inspect_fog_harbor_demo_round(_state(client, sid))
    assert after.round_number == 1 and after.source_action_ids == (source,)


@pytest.mark.parametrize("actor_id,actor_type,expected", [
    ("keeper-1", "keeper", True), ("ai-1", "investigator", False),
    ("keeper-1", "investigator", False), ("ai-1", "keeper", False), ("system", "system", False),
])
def test_keeper_authority_requires_actual_role_and_session_identity(
    actor_id: str, actor_type: str, expected: bool,
) -> None:
    assert is_keeper_declaration_author(actor_id=actor_id, actor_type=actor_type, keeper_id="keeper-1") is expected


def test_keeper_ui_distinguishes_ai_own_action_and_human_waiting_state(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _render_draft_cards, _render_investigator_turn_status

    sid = _start(client)
    source = _human(client, sid)
    draft_id = _ai(client, sid, [source])
    state = _state(client, sid)
    cards = _render_draft_cards(
        [draft.model_dump(mode="json") for draft in state.draft_actions], snapshot=state.model_dump(mode="json"),
        session_id=sid, reviewer_id=state.keeper_id, current_state_version=state.state_version,
    )
    assert "调查员自身行动草稿（AI 同伴）" in cards
    assert "不会裁定或关闭真人调查员的声明" in cards
    _review(client, sid, draft_id)
    service = client.app.state.session_service
    view = service.get_session_view(sid, viewer_role=ViewerRole.INVESTIGATOR, viewer_id="investigator-1").model_dump(mode="json")
    # Use the same projection enrichment as the real route, without rewriting the save.
    from coc_runner.api.routes.web_app import _player_turn_status_payload
    view["player_turn_status"] = _player_turn_status_payload(_state(client, sid), viewer_id="investigator-1")
    html = _render_investigator_turn_status(view, viewer_id="investigator-1")
    assert "Keeper 已确认公开结果" not in html
    assert view["player_turn_status"]["own_pending_action_id"] == source
    assert "等待 Keeper" in html


@pytest.mark.parametrize("event_type", ["reviewed_action", "manual_action"])
def test_ai_event_is_not_labelled_as_keeper_result(event_type: str) -> None:
    from coc_runner.api.routes.web_app import _render_investigator_turn_status

    html = _render_investigator_turn_status({"session_status": "active", "visible_events": [{
        "event_type": event_type, "actor_id": "ai-1", "actor_type": "investigator", "text": "AI 自身已审阅行动",
        "visibility_scope": "public", "created_at": "2026-10-21T12:00:00Z",
        "structured_payload": {"type": DEMO_DRAFT_ACTION_TYPE, "actor_type": "keeper"},
    }]}, viewer_id="investigator-1")
    assert "AI 自身已审阅行动" not in html
    assert "Keeper 已确认" not in html


def test_ai_reference_does_not_bypass_private_source_review_consent(client: TestClient) -> None:
    sid = _start(client)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", action_text="我私下说明只有 Keeper 知道的旧案身份。",
        visibility_scope="investigator_private", visible_to=["investigator-1"],
        expected_state_version=_state(client, sid).state_version,
    )).authoritative_action
    draft = _ai(client, sid, [source.action_id])
    before = _state(client, sid).model_copy(deep=True)
    with pytest.raises(ValueError, match="扩大原声明接收范围"):
        _review(client, sid, draft)
    assert _state(client, sid) == before
    peer = service.get_session_view(sid, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR)
    assert source.text not in peer.model_dump_json()
    assert inspect_player_turn(before).pending_draft_source_ids == ()
