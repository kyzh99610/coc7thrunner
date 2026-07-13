from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from coc_runner.application.ai_turn_loop_service import (
    AiProviderRequestEnvelopeBuilder,
    AiTableRole,
    AiTurnProposal,
    DeterministicFakeKeeperAgent,
    DeterministicFakePlayerAgent,
)
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import SessionState
from tests.test_keeper_dashboard_ui import (
    _start_keeper_dashboard_session,
)
from tests.test_session_import import KEEPER_ID


_FORBIDDEN_AI_PROVENANCE_MARKERS = (
    "keeper_operator_turn_snapshot",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "raw_model_output",
    "raw_context",
)


def _keeper_state(client: TestClient, session_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )
    assert response.status_code == 200
    return response.json()


def _draft_ids(client: TestClient, session_id: str) -> set[str]:
    return {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    }


def _post_ai_step(client: TestClient, session_id: str, payload: dict) -> object:
    return client.post(f"/sessions/{session_id}/ai/supervised-step", json=payload)


def _persist_test_session_mutation(
    *,
    service: SessionService,
    session: SessionState,
    reason: str,
) -> None:
    expected_version = session.state_version
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        expected_version=expected_version,
        reason=reason,
    )


def _assert_ai_provenance_safe(provenance: dict) -> None:
    serialized = json.dumps(provenance, ensure_ascii=False, sort_keys=True)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def _assert_ai_error_payload_safe(payload: dict) -> None:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def test_supervised_ai_api_keeper_dry_run_is_deterministic_and_read_only(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    first_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "dry_run"},
    )
    second_response = _post_ai_step(
        client,
        session_id,
        {"role": "kp", "mode": "dry_run"},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first_payload = first_response.json()
    second_payload = second_response.json()
    assert first_payload["role"] == "keeper"
    assert first_payload["mode"] == "dry_run"
    assert first_payload["proposal"]["kind"] == "keeper_supervised_turn_hint"
    assert first_payload["proposal"]["summary"]
    assert first_payload["proposal"]["fingerprint"] == second_payload["proposal"]["fingerprint"]
    assert first_payload["context_fingerprint"] == second_payload["context_fingerprint"]
    assert first_payload["trace"] == second_payload["trace"]
    assert first_payload["trace"]["result_status"] == "dry_run_valid"
    assert first_payload["trace"]["agent_source"] == "deterministic_fake_agent"
    assert first_payload["trace"]["proposal_fingerprint"] == first_payload["proposal"]["fingerprint"]
    assert first_payload["trace"]["context_fingerprint"] == first_payload["context_fingerprint"]
    assert first_payload["trace"]["authoritative_execution_invoked"] is False
    assert first_payload["canonical_state_mutated"] is False
    assert first_payload["validation"] == {
        "is_valid": True,
        "errors": [],
        "policy_decision": "allow_dry_run",
    }
    assert first_payload["requires_human_approval"] is False
    assert first_payload["draft_id"] is None
    assert first_payload["review_item_id"] is None
    assert first_payload["state_version_before"] == before_state["state_version"]
    assert first_payload["state_version_after"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _draft_ids(client, session_id) == before_draft_ids
    assert all(
        "ai_provenance" not in draft["structured_action"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    )


def test_supervised_ai_api_expected_state_version_match_allows_fake_steps(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    current_version = _keeper_state(client, session_id)["state_version"]

    dry_run_response = _post_ai_step(
        client,
        session_id,
        {
            "role": "keeper",
            "mode": "dry_run",
            "expected_state_version": current_version,
        },
    )

    assert dry_run_response.status_code == 200
    dry_run_payload = dry_run_response.json()
    assert dry_run_payload["state_version_before"] == current_version
    assert dry_run_payload["state_version_after"] == current_version
    assert dry_run_payload["expected_state_version"] == current_version
    assert dry_run_payload["current_state_version"] == current_version
    assert dry_run_payload["stale_context"] is False
    assert dry_run_payload["version_consistency"] == "current"
    assert dry_run_payload["trace"]["expected_state_version"] == current_version
    assert dry_run_payload["trace"]["current_state_version"] == current_version
    assert dry_run_payload["trace"]["stale_context"] is False
    assert dry_run_payload["trace"]["version_consistency"] == "current"

    enqueue_response = _post_ai_step(
        client,
        session_id,
        {
            "role": "player",
            "mode": "enqueue_review",
            "actor_id": "ai-1",
            "expected_state_version": current_version,
        },
    )

    assert enqueue_response.status_code == 200
    enqueue_payload = enqueue_response.json()
    assert enqueue_payload["draft_id"] is not None
    assert enqueue_payload["canonical_state_mutated"] is False
    assert enqueue_payload["trace"]["expected_state_version"] == current_version
    assert enqueue_payload["trace"]["stale_context"] is False
    assert enqueue_payload["trace"]["version_consistency"] == "current"


def test_supervised_ai_api_expected_state_version_mismatch_rejects_before_agent(
    client: TestClient,
    monkeypatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    def _fail_if_agent_runs(self, context):
        raise AssertionError("stale expected_state_version must reject before agent proposal")

    monkeypatch.setattr(
        DeterministicFakeKeeperAgent,
        "propose_next_action",
        _fail_if_agent_runs,
    )

    stale_payload = {
        "role": "keeper",
        "mode": "enqueue_review",
        "expected_state_version": before_state["state_version"] + 100,
    }
    first_response = _post_ai_step(client, session_id, stale_payload)
    second_response = _post_ai_step(client, session_id, stale_payload)

    assert first_response.status_code == 409
    assert second_response.status_code == 409
    assert first_response.json() == second_response.json()
    payload = first_response.json()
    assert payload["validation"]["is_valid"] is False
    assert payload["validation"]["policy_decision"] == "reject_stale_context"
    assert payload["validation"]["errors"] == [
        {
            "code": "ai_stale_context",
            "message": payload["validation"]["errors"][0]["message"],
            "field": "expected_state_version",
        }
    ]
    assert payload["proposal"]["kind"] == "rejected_ai_proposal"
    assert payload["draft_id"] is None
    assert payload["review_item_id"] is None
    assert payload["canonical_state_mutated"] is False
    assert payload["state_version_before"] == before_state["state_version"]
    assert payload["state_version_after"] == before_state["state_version"]
    assert payload["expected_state_version"] == before_state["state_version"] + 100
    assert payload["current_state_version"] == before_state["state_version"]
    assert payload["stale_context"] is True
    assert payload["version_consistency"] == "stale"
    assert payload["context_fingerprint"] == "stale_context_not_built"
    assert payload["trace"]["result_status"] == "rejected_stale_context"
    assert payload["trace"]["proposal_fingerprint"] is None
    assert payload["trace"]["validation_error_codes"] == ["ai_stale_context"]
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _draft_ids(client, session_id) == before_draft_ids


def test_supervised_ai_api_keeper_enqueue_creates_review_draft_only(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "enqueue_review"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["canonical_state_mutated"] is False
    assert payload["validation"] == {
        "is_valid": True,
        "errors": [],
        "policy_decision": "allow_review_queue",
    }
    assert payload["requires_human_approval"] is True
    assert payload["draft_id"] is not None
    assert payload["review_item_id"] == payload["draft_id"]
    assert payload["trace"]["result_status"] == "enqueued_review"
    assert payload["trace"]["draft_id"] == payload["draft_id"]
    assert payload["trace"]["review_item_id"] == payload["draft_id"]
    assert payload["trace"]["requires_human_approval"] is True
    assert payload["trace"]["canonical_state_mutated"] is False
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert payload["state_version_after"] > before_state["state_version"]
    keeper_state = _keeper_state(client, session_id)
    draft = next(
        draft
        for draft in keeper_state["visible_draft_actions"]
        if draft["draft_id"] == payload["draft_id"]
    )
    assert draft["review_status"] == "pending"
    assert draft["actor_type"] == "keeper"
    assert draft["structured_action"]["type"] == "ai_keeper_fake_turn_proposal"
    provenance = draft["structured_action"]["ai_provenance"]
    assert provenance["source"] == "supervised_ai"
    assert provenance["agent_source"] == "deterministic_fake_agent"
    assert provenance["role"] == "keeper"
    assert provenance["actor_id"] is None
    assert provenance["mode"] == "enqueue_review"
    assert provenance["context_fingerprint"] == payload["context_fingerprint"]
    assert provenance["proposal_fingerprint"] == payload["proposal"]["fingerprint"]
    assert provenance["validation_status"] == "valid"
    assert provenance["validation_error_codes"] == []
    assert provenance["result_status"] == "enqueued_review"
    assert provenance["state_version_before"] == payload["state_version_before"]
    assert provenance["state_version_after"] == payload["state_version_after"]
    assert provenance["requires_human_approval"] is True
    assert provenance["authoritative_execution_invoked"] is False
    _assert_ai_provenance_safe(provenance)


def test_supervised_ai_api_enqueue_then_human_approve_rebuilds_projection(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    ai_response = _post_ai_step(
        client,
        session_id,
        {"role": "player", "mode": "enqueue_review", "actor_id": "ai-1"},
    )

    assert ai_response.status_code == 200
    ai_payload = ai_response.json()
    draft_id = ai_payload["draft_id"]
    assert draft_id is not None
    assert ai_payload["canonical_state_mutated"] is False
    assert ai_payload["trace"]["authoritative_execution_invoked"] is False
    assert ai_payload["state_version_after"] > before_state["state_version"]

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"] is not None
    assert review_payload["authoritative_action"]["draft_id"] == draft_id
    rebuilt_state = _keeper_state(client, session_id)
    assert rebuilt_state["state_version"] > ai_payload["state_version_after"]
    approved_draft = next(
        draft
        for draft in rebuilt_state["visible_draft_actions"]
        if draft["draft_id"] == draft_id
    )
    assert approved_draft["review_status"] == "approved"
    assert approved_draft["structured_action"]["ai_provenance"]["source"] == "supervised_ai"
    assert approved_draft["structured_action"]["ai_provenance"]["authoritative_execution_invoked"] is False
    investigator_state_response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "ai-1"},
    )
    assert investigator_state_response.status_code == 200
    investigator_state = investigator_state_response.json()
    assert investigator_state.get("keeper_operator_turn_snapshot") is None
    serialized_investigator_state = json.dumps(
        investigator_state,
        ensure_ascii=False,
        sort_keys=True,
    )
    assert "AI supervised draft" not in serialized_investigator_state
    assert "raw_context" not in serialized_investigator_state
    assert "raw_model_output" not in serialized_investigator_state
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_investigator_state


def test_supervised_ai_api_player_dry_run_is_read_only_and_secret_safe(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    session.character_states["ai-1"].private_notes.append("AI_PLAYER_SECRET_MARKER")
    _persist_test_session_mutation(
        service=service,
        session=session,
        reason="test_ai_secret_marker",
    )
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    response = _post_ai_step(
        client,
        session_id,
        {"role": "investigator", "mode": "dry_run", "actor_id": "ai-1"},
    )

    assert response.status_code == 200
    payload = response.json()
    serialized_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    assert payload["role"] == "player"
    assert payload["actor_id"] == "ai-1"
    assert payload["proposal"]["kind"] == "player_supervised_intent"
    assert payload["canonical_state_mutated"] is False
    assert payload["validation"]["is_valid"] is True
    assert payload["draft_id"] is None
    assert payload["trace"]["result_status"] == "dry_run_valid"
    assert payload["trace"]["role"] == "player"
    assert payload["trace"]["actor_id"] == "ai-1"
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert payload["state_version_before"] == before_state["state_version"]
    assert payload["state_version_after"] == before_state["state_version"]
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    assert "keeper_consequence_source_index" not in serialized_payload
    assert "keeper_consequence_source_entry_relations" not in serialized_payload
    assert "keeper_consequence_typed_relation_group_coverages" not in serialized_payload
    assert "keeper_consequence_source_entry_typed_coverage_groups" not in serialized_payload
    assert "keeper_consequence_typed_coverage_group_owner_coverages" not in serialized_payload
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert _draft_ids(client, session_id) == before_draft_ids


def test_supervised_ai_api_player_stale_version_response_is_secret_safe(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    session.character_states["ai-1"].private_notes.append("AI_PLAYER_SECRET_MARKER")
    _persist_test_session_mutation(
        service=service,
        session=session,
        reason="test_ai_stale_secret_marker",
    )
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    response = _post_ai_step(
        client,
        session_id,
        {
            "role": "player",
            "mode": "enqueue_review",
            "actor_id": "ai-1",
            "expected_state_version": before_state["state_version"] + 1,
        },
    )

    assert response.status_code == 409
    payload = response.json()
    serialized_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    assert payload["trace"]["result_status"] == "rejected_stale_context"
    assert payload["trace"]["stale_context"] is True
    assert payload["canonical_state_mutated"] is False
    assert payload["draft_id"] is None
    assert payload["state_version_after"] == before_state["state_version"]
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    assert "keeper_consequence_source_index" not in serialized_payload
    assert "keeper_consequence_source_entry_relations" not in serialized_payload
    assert "keeper_consequence_typed_relation_group_coverages" not in serialized_payload
    assert "keeper_consequence_source_entry_typed_coverage_groups" not in serialized_payload
    assert "keeper_consequence_typed_coverage_group_owner_coverages" not in serialized_payload
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert _draft_ids(client, session_id) == before_draft_ids


def test_supervised_ai_api_player_enqueue_creates_player_review_draft_only(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_ai_step(
        client,
        session_id,
        {"role": "player", "mode": "enqueue_review", "investigator_id": "ai-1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["actor_id"] == "ai-1"
    assert payload["canonical_state_mutated"] is False
    assert payload["validation"]["is_valid"] is True
    assert payload["requires_human_approval"] is True
    assert payload["draft_id"] is not None
    assert payload["trace"]["result_status"] == "enqueued_review"
    assert payload["trace"]["draft_id"] == payload["draft_id"]
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert payload["state_version_after"] > before_state["state_version"]
    keeper_state = _keeper_state(client, session_id)
    draft = next(
        draft
        for draft in keeper_state["visible_draft_actions"]
        if draft["draft_id"] == payload["draft_id"]
    )
    assert draft["review_status"] == "pending"
    assert draft["actor_id"] == "ai-1"
    assert draft["structured_action"]["type"] == "ai_player_fake_intent"
    provenance = draft["structured_action"]["ai_provenance"]
    assert provenance["source"] == "supervised_ai"
    assert provenance["agent_source"] == "deterministic_fake_agent"
    assert provenance["role"] == "player"
    assert provenance["actor_id"] == "ai-1"
    assert provenance["mode"] == "enqueue_review"
    assert provenance["context_fingerprint"] == payload["context_fingerprint"]
    assert provenance["proposal_fingerprint"] == payload["proposal"]["fingerprint"]
    assert provenance["validation_status"] == "valid"
    assert provenance["validation_error_codes"] == []
    assert provenance["result_status"] == "enqueued_review"
    assert provenance["requires_human_approval"] is True
    assert provenance["authoritative_execution_invoked"] is False
    _assert_ai_provenance_safe(provenance)


def test_manual_kp_draft_has_no_ai_provenance_and_still_approves(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)

    draft_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft for review.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )

    assert draft_response.status_code == 202
    draft_payload = draft_response.json()
    draft_id = draft_payload["draft_action"]["draft_id"]
    assert "ai_provenance" not in draft_payload["draft_action"]["structured_action"]
    keeper_state = _keeper_state(client, session_id)
    draft = next(
        draft
        for draft in keeper_state["visible_draft_actions"]
        if draft["draft_id"] == draft_id
    )
    assert "ai_provenance" not in draft["structured_action"]

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"] is not None
    assert review_payload["authoritative_action"]["draft_id"] == draft_id


def test_stale_ai_draft_approve_is_blocked_without_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    ai_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "enqueue_review"},
    )
    assert ai_response.status_code == 200
    ai_draft_id = ai_response.json()["draft_id"]
    assert ai_draft_id is not None

    advance_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft advances the review version.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert advance_response.status_code == 202
    before_failed_approve = _keeper_state(client, session_id)

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert review_response.status_code == 409
    detail = review_response.json()["detail"]
    assert detail["code"] == "stale_ai_provenance"
    assert detail["scope"] == "draft_review_ai_provenance"
    assert detail["draft_id"] == ai_draft_id
    assert detail["version_consistency"] == "stale"
    assert detail["current_state_version"] == before_failed_approve["state_version"]
    assert detail["provenance_state_version"] == ai_response.json()["state_version_after"]
    _assert_ai_error_payload_safe(detail)

    after_failed_approve = _keeper_state(client, session_id)
    assert after_failed_approve["state_version"] == before_failed_approve["state_version"]
    blocked_draft = next(
        draft
        for draft in after_failed_approve["visible_draft_actions"]
        if draft["draft_id"] == ai_draft_id
    )
    assert blocked_draft["review_status"] == "pending"
    assert blocked_draft["structured_action"]["ai_provenance"]["source"] == "supervised_ai"
    assert all(
        action["draft_id"] != ai_draft_id
        for action in after_failed_approve["visible_reviewed_actions"]
    )


def test_stale_ai_draft_override_with_reason_succeeds_and_records_metadata(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    ai_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "enqueue_review"},
    )
    assert ai_response.status_code == 200
    ai_payload = ai_response.json()
    ai_draft_id = ai_payload["draft_id"]
    assert ai_draft_id is not None

    advance_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes the AI draft stale before override.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert advance_response.status_code == 202
    before_override = _keeper_state(client, session_id)
    override_reason = "   <script>human accepts stale risk</script> after reread   "

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": override_reason,
        },
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"] is not None
    assert review_payload["authoritative_action"]["draft_id"] == ai_draft_id
    override_metadata = review_payload["reviewed_action"]["decision"]["stale_ai_override"]
    assert override_metadata == {
        "source": "human_review_override",
        "allowed": True,
        "reason": "&lt;script&gt;human accepts stale risk&lt;/script&gt; after reread",
        "provenance_status": "stale",
        "provenance_state_version_after": ai_payload["state_version_after"],
        "current_state_version_at_approval": before_override["state_version"],
        "reviewer_id": KEEPER_ID,
    }
    serialized_review = json.dumps(review_payload, ensure_ascii=False, sort_keys=True)
    assert "<script>" not in serialized_review
    assert "raw_context" not in serialized_review
    assert "raw_model_output" not in serialized_review
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_review

    rebuilt_state = _keeper_state(client, session_id)
    assert rebuilt_state["state_version"] > before_override["state_version"]
    approved_draft = next(
        draft
        for draft in rebuilt_state["visible_draft_actions"]
        if draft["draft_id"] == ai_draft_id
    )
    assert approved_draft["review_status"] == "approved"
    reviewed_action = next(
        action
        for action in rebuilt_state["visible_reviewed_actions"]
        if action["draft_id"] == ai_draft_id
    )
    assert reviewed_action["decision"]["stale_ai_override"] == override_metadata


def test_stale_ai_override_requires_reason_and_rejects_too_long_reason(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    ai_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "enqueue_review"},
    )
    assert ai_response.status_code == 200
    ai_draft_id = ai_response.json()["draft_id"]
    assert ai_draft_id is not None

    advance_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes stale override validation relevant.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert advance_response.status_code == 202
    before_attempts = _keeper_state(client, session_id)

    missing_reason = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
        },
    )
    blank_reason = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": " \n\t ",
        },
    )
    too_long_reason = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "x" * 301,
        },
    )

    for response in (missing_reason, blank_reason):
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert detail["code"] == "stale_ai_override_reason_required"
        assert detail["version_consistency"] == "stale"
        _assert_ai_error_payload_safe(detail)
    assert too_long_reason.status_code == 409
    too_long_detail = too_long_reason.json()["detail"]
    assert too_long_detail["code"] == "stale_ai_override_reason_too_long"
    assert too_long_detail["max_length"] == 300
    _assert_ai_error_payload_safe(too_long_detail)

    after_attempts = _keeper_state(client, session_id)
    assert after_attempts["state_version"] == before_attempts["state_version"]
    pending_draft = next(
        draft
        for draft in after_attempts["visible_draft_actions"]
        if draft["draft_id"] == ai_draft_id
    )
    assert pending_draft["review_status"] == "pending"
    assert all(
        action["draft_id"] != ai_draft_id
        for action in after_attempts["visible_reviewed_actions"]
    )


def test_stale_ai_draft_reject_still_works_without_authoritative_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    ai_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "enqueue_review"},
    )
    assert ai_response.status_code == 200
    ai_draft_id = ai_response.json()["draft_id"]
    assert ai_draft_id is not None

    advance_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes the AI draft stale.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert advance_response.status_code == 202
    before_reject = _keeper_state(client, session_id)

    reject_response = client.post(
        f"/sessions/{session_id}/draft-actions/{ai_draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "reject"},
    )

    assert reject_response.status_code == 200
    reject_payload = reject_response.json()
    assert reject_payload["authoritative_action"] is None
    after_reject = _keeper_state(client, session_id)
    assert after_reject["state_version"] > before_reject["state_version"]
    rejected_draft = next(
        draft
        for draft in after_reject["visible_draft_actions"]
        if draft["draft_id"] == ai_draft_id
    )
    assert rejected_draft["review_status"] == "rejected"
    assert all(
        action["draft_id"] != ai_draft_id
        for action in after_reject["visible_reviewed_actions"]
    )


def test_manual_draft_without_ai_provenance_can_approve_after_version_advances(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    first_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft remains approvable.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert first_response.status_code == 202
    first_draft_id = first_response.json()["draft_action"]["draft_id"]

    second_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Another manual KP draft advances version.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert second_response.status_code == 202
    before_approve = _keeper_state(client, session_id)
    first_draft = next(
        draft
        for draft in before_approve["visible_draft_actions"]
        if draft["draft_id"] == first_draft_id
    )
    assert "ai_provenance" not in first_draft["structured_action"]

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{first_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "Manual draft ignores stale AI override metadata.",
        },
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"] is not None
    assert review_payload["authoritative_action"]["draft_id"] == first_draft_id
    assert review_payload["reviewed_action"]["decision"]["stale_ai_override"] is None


def test_future_and_malformed_ai_provenance_block_approve_safely(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    current_version = _keeper_state(client, session_id)["state_version"]
    future_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "AI-looking draft with future provenance.",
            "structured_action": {
                "type": "ai_keeper_fake_turn_proposal",
                "source": "deterministic_fake_agent",
                "ai_provenance": {
                    "source": "supervised_ai",
                    "state_version_after": current_version + 100,
                    "validation_status": "valid",
                },
            },
            "visibility_scope": "kp_only",
        },
    )
    assert future_response.status_code == 202
    future_draft_id = future_response.json()["draft_action"]["draft_id"]
    before_future_approve = _keeper_state(client, session_id)

    future_review = client.post(
        f"/sessions/{session_id}/draft-actions/{future_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "Future provenance must not be overrideable.",
        },
    )

    assert future_review.status_code == 409
    future_detail = future_review.json()["detail"]
    assert future_detail["code"] == "stale_ai_provenance"
    assert future_detail["version_consistency"] == "future"
    assert future_detail["current_state_version"] == before_future_approve["state_version"]
    assert future_detail["provenance_state_version"] == current_version + 100
    _assert_ai_error_payload_safe(future_detail)
    assert _keeper_state(client, session_id)["state_version"] == before_future_approve["state_version"]

    malformed_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "AI-looking draft with malformed provenance.",
            "structured_action": {
                "type": "ai_keeper_fake_turn_proposal",
                "source": "deterministic_fake_agent",
                "ai_provenance": {
                    "source": "supervised_ai",
                    "state_version_after": "not-a-version",
                    "raw_context": "AI_PLAYER_SECRET_MARKER",
                },
            },
            "visibility_scope": "kp_only",
        },
    )
    assert malformed_response.status_code == 202
    malformed_draft_id = malformed_response.json()["draft_action"]["draft_id"]
    before_malformed_approve = _keeper_state(client, session_id)

    malformed_review = client.post(
        f"/sessions/{session_id}/draft-actions/{malformed_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "Malformed provenance must not be overrideable.",
        },
    )

    assert malformed_review.status_code == 409
    malformed_detail = malformed_review.json()["detail"]
    assert malformed_detail["code"] == "stale_ai_provenance"
    assert malformed_detail["version_consistency"] == "unknown"
    assert "provenance_state_version" not in malformed_detail
    _assert_ai_error_payload_safe(malformed_detail)
    assert _keeper_state(client, session_id)["state_version"] == before_malformed_approve["state_version"]


def test_supervised_ai_api_invalid_inputs_do_not_create_drafts(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    invalid_role = _post_ai_step(
        client,
        session_id,
        {"role": "npc", "mode": "dry_run"},
    )
    invalid_mode = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "auto_loop"},
    )
    missing_actor = _post_ai_step(
        client,
        session_id,
        {"role": "player", "mode": "dry_run"},
    )
    unknown_session = _post_ai_step(
        client,
        "missing-session",
        {"role": "keeper", "mode": "dry_run"},
    )

    assert invalid_role.status_code == 400
    assert invalid_role.json()["detail"]["code"] == "ai_supervised_step_invalid"
    assert invalid_mode.status_code == 400
    assert invalid_mode.json()["detail"]["code"] == "ai_supervised_step_invalid"
    assert missing_actor.status_code == 400
    assert missing_actor.json()["detail"]["code"] == "ai_supervised_step_actor_required"
    assert unknown_session.status_code == 404
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _draft_ids(client, session_id) == before_draft_ids


def test_supervised_ai_api_rejects_disabled_and_unknown_providers_without_side_effects(
    client: TestClient,
    monkeypatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)
    original_keeper_propose = DeterministicFakeKeeperAgent.propose_next_action

    def _fail_if_fake_agent_runs(self, context):
        raise AssertionError("disabled provider path must not run fake agent proposal generation")

    def _fail_if_envelope_builds(self, *args, **kwargs):
        raise AssertionError("disabled provider path must not build provider request envelopes")

    monkeypatch.setattr(
        DeterministicFakeKeeperAgent,
        "propose_next_action",
        _fail_if_fake_agent_runs,
    )
    monkeypatch.setattr(
        AiProviderRequestEnvelopeBuilder,
        "build",
        _fail_if_envelope_builds,
    )

    provider_payloads = []
    for requested_agent, expected_code in (
        ("llm", "ai_agent_provider_disabled"),
        ("openai", "ai_agent_provider_disabled"),
        ("anthropic", "ai_agent_provider_disabled"),
        ("local", "ai_agent_provider_disabled"),
        ("provider", "ai_agent_provider_disabled"),
        ("scripted", "ai_agent_provider_unknown"),
        ("unknown-provider", "ai_agent_provider_unknown"),
    ):
        response = _post_ai_step(
            client,
            session_id,
            {"role": "keeper", "mode": "dry_run", "agent": requested_agent},
        )
        assert response.status_code == 400
        payload = response.json()
        provider_payloads.append(payload)
        assert payload["agent"] == requested_agent
        assert payload["proposal"]["kind"] == "agent_provider_unavailable"
        assert payload["validation"]["is_valid"] is False
        assert payload["validation"]["policy_decision"] == "reject_agent_provider"
        assert payload["validation"]["errors"] == [
            {
                "code": expected_code,
                "message": payload["validation"]["errors"][0]["message"],
                "field": "agent",
            }
        ]
        assert payload["canonical_state_mutated"] is False
        assert payload["draft_id"] is None
        assert payload["review_item_id"] is None
        assert payload["context_fingerprint"] == "provider_not_created"
        assert payload["trace"]["result_status"] == "rejected_provider"
        assert payload["trace"]["agent_source"] == requested_agent
        assert payload["trace"]["context_fingerprint"] == "provider_not_created"
        assert payload["trace"]["proposal_fingerprint"] is None
        assert payload["trace"]["validation_error_codes"] == [expected_code]
        assert payload["trace"]["authoritative_execution_invoked"] is False
        assert payload["state_version_before"] == before_state["state_version"]
        assert payload["state_version_after"] == before_state["state_version"]

    repeat_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "dry_run", "agent": "openai"},
    )
    assert repeat_response.status_code == 400
    repeat_payload = repeat_response.json()
    openai_payload = provider_payloads[1]
    assert repeat_payload == openai_payload
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _draft_ids(client, session_id) == before_draft_ids

    monkeypatch.setattr(
        DeterministicFakeKeeperAgent,
        "propose_next_action",
        original_keeper_propose,
    )
    valid_fake_response = _post_ai_step(
        client,
        session_id,
        {"role": "keeper", "mode": "dry_run", "agent": "fake"},
    )
    assert valid_fake_response.status_code == 200
    assert valid_fake_response.json()["validation"]["is_valid"] is True


def test_supervised_ai_api_disabled_player_provider_response_is_secret_safe(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    session.character_states["ai-1"].private_notes.append("AI_PLAYER_SECRET_MARKER")
    _persist_test_session_mutation(
        service=service,
        session=session,
        reason="test_ai_provider_secret_marker",
    )
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    response = _post_ai_step(
        client,
        session_id,
        {"role": "player", "mode": "dry_run", "actor_id": "ai-1", "agent": "openai"},
    )

    assert response.status_code == 400
    payload = response.json()
    serialized_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    assert payload["canonical_state_mutated"] is False
    assert payload["state_version_before"] == before_state["state_version"]
    assert payload["state_version_after"] == before_state["state_version"]
    assert payload["draft_id"] is None
    assert payload["validation"]["errors"][0]["code"] == "ai_agent_provider_disabled"
    assert payload["trace"]["result_status"] == "rejected_provider"
    assert payload["trace"]["validation_error_codes"] == ["ai_agent_provider_disabled"]
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    assert "keeper_consequence_source_index" not in serialized_payload
    assert "keeper_consequence_source_entry_relations" not in serialized_payload
    assert "keeper_consequence_typed_relation_group_coverages" not in serialized_payload
    assert "keeper_consequence_source_entry_typed_coverage_groups" not in serialized_payload
    assert "keeper_consequence_typed_coverage_group_owner_coverages" not in serialized_payload
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert _draft_ids(client, session_id) == before_draft_ids


def test_supervised_ai_api_rejects_invalid_agent_proposal_without_secret_echo(
    client: TestClient,
    monkeypatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    session.character_states["ai-1"].private_notes.append("AI_PLAYER_SECRET_MARKER")
    _persist_test_session_mutation(
        service=service,
        session=session,
        reason="test_ai_api_secret_marker",
    )
    before_state = _keeper_state(client, session_id)
    before_draft_ids = _draft_ids(client, session_id)

    def _malicious_proposal(self, context):
        return AiTurnProposal.build(
            role=AiTableRole.PLAYER,
            actor_id=context.actor_id,
            proposal_kind="player_supervised_intent",
            summary="keeper_operator_turn_snapshot contains AI_PLAYER_SECRET_MARKER",
            action_text="Echo private_notes before enqueue.",
            structured_action_payload={
                "type": "ai_player_fake_intent",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
                "keeper_operator_turn_snapshot": {"secret": "AI_PLAYER_SECRET_MARKER"},
            },
            rationale_summary="malicious secret echo",
        )

    monkeypatch.setattr(
        DeterministicFakePlayerAgent,
        "propose_next_action",
        _malicious_proposal,
    )

    response = _post_ai_step(
        client,
        session_id,
        {"role": "player", "mode": "enqueue_review", "actor_id": "ai-1"},
    )

    assert response.status_code == 400
    payload = response.json()
    serialized_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    error_codes = {error["code"] for error in payload["validation"]["errors"]}
    assert payload["validation"]["is_valid"] is False
    assert payload["validation"]["policy_decision"] == "reject"
    assert "player_secret_boundary_violation" in error_codes
    assert "unknown_structured_payload_field" in error_codes
    assert payload["proposal"]["kind"] == "rejected_ai_proposal"
    assert payload["draft_id"] is None
    assert payload["review_item_id"] is None
    assert payload["canonical_state_mutated"] is False
    assert payload["state_version_before"] == before_state["state_version"]
    assert payload["state_version_after"] == before_state["state_version"]
    assert payload["trace"]["result_status"] == "rejected_validation"
    assert set(payload["trace"]["validation_error_codes"]) == error_codes
    assert payload["trace"]["authoritative_execution_invoked"] is False
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    assert _draft_ids(client, session_id) == before_draft_ids
    assert all(
        "ai_provenance" not in draft["structured_action"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    )
