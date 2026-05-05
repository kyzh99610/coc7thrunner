from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.ai_table_turn_loop_service import (
    AiTableTurnLoopMode,
    AiTableTurnLoopPhase,
    AiTableTurnLoopRequest,
    AiTableTurnLoopOperation,
    AiTableTurnResumeRequest,
    AiTableTurnStopReason,
    SupervisedAiTableTurnLoopService,
)
from coc_runner.application.ai_turn_loop_service import (
    AiRawModelOutput,
    AiTableRole,
    AiTurnContext,
    AiTurnProposal,
    ScriptedAiModelAgent,
    ScriptedAiModelHarness,
)
from tests.test_ai_turn_loop import (
    _FORBIDDEN_AI_PROVENANCE_MARKERS,
    _CapturingUrlOpener,
    _FakeUrlopenResponse,
    _MaliciousPlayerSnapshotAgent,
    _MockProviderTransport,
    _keeper_state,
    _local_http_provider_agent,
    _manual_live_localhost_provider_agent,
    _local_provider_agent,
    _provider_agent,
    _valid_local_http_keeper_response,
    _valid_local_http_player_response,
    _valid_local_keeper_response,
    _valid_local_player_response,
    _valid_provider_keeper_response,
    _valid_provider_player_response,
    _MockLocalHttpClient,
)
from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session
from tests.test_session_import import KEEPER_ID


class _FailIfCalledAgent:
    def __init__(self) -> None:
        self.called = False

    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        self.called = True
        raise AssertionError("agent should not be called for stale table loop start")


def _table_loop_service(client: TestClient) -> SupervisedAiTableTurnLoopService:
    return SupervisedAiTableTurnLoopService(client.app.state.session_service)


def _assert_no_secret_markers(payload: object) -> None:
    serialized = str(payload)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def _draft_by_id(state: dict, draft_id: str) -> dict:
    return next(
        draft
        for draft in state["visible_draft_actions"]
        if draft["draft_id"] == draft_id
    )


def _review_draft(
    client: TestClient,
    session_id: str,
    draft_id: str,
    decision: str,
):
    return client.post(
        f"/sessions/{session_id}/draft-actions/{draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": decision},
    )


def test_table_loop_enqueue_review_only_stops_after_keeper_pending_review(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
            expected_state_version=before_state["state_version"],
        )
    )

    assert result.trace.result_status == AiTableTurnLoopPhase.PENDING_HUMAN_REVIEW.value
    assert result.continuation_policy.can_continue is False
    assert (
        result.continuation_policy.stop_reason
        == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    )
    assert result.continuation_policy.pending_review_count == 1
    assert result.canonical_state_mutated_by_ai is False
    assert result.authoritative_execution_invoked_by_ai is False
    assert result.human_approval_required is True
    assert result.keeper_step is not None
    assert result.player_step is None
    assert result.keeper_step.canonical_state_mutated is False
    assert result.keeper_step.trace.result_status == "enqueued_review"
    assert result.keeper_step.trace.authoritative_execution_invoked is False
    assert result.phases == [
        "keeper_context_built",
        "keeper_proposal",
        "keeper_enqueued",
        "pending_human_review",
    ]
    assert len(result.draft_ids) == 1
    assert result.review_item_ids == result.draft_ids
    assert result.state_version_after > before_state["state_version"]

    after_state = _keeper_state(client, session_id)
    keeper_draft = _draft_by_id(after_state, result.keeper_step.draft_action_id or "")
    assert keeper_draft["structured_action"]["ai_provenance"]["role"] == "keeper"
    assert result.continuation_policy.blocking_draft_ids == [keeper_draft["draft_id"]]
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_resume_player_after_keeper_approve(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    keeper_draft_id = start.draft_ids[0]

    approve_response = _review_draft(client, session_id, keeper_draft_id, "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=after_approve["state_version"],
            keeper_draft_id=keeper_draft_id,
        )
    )

    assert resumed.operation == AiTableTurnLoopOperation.RESUME
    assert resumed.resumed_from == "player_after_keeper_review"
    assert resumed.resume_validated == "keeper_review_completed"
    assert resumed.trace.result_status == "pending_human_review"
    assert resumed.continuation_policy.can_continue is False
    assert (
        resumed.continuation_policy.stop_reason
        == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    )
    assert resumed.keeper_step is None
    assert resumed.player_step is not None
    assert resumed.player_step.trace.result_status == "enqueued_review"
    assert resumed.player_step.trace.actor_id == "ai-1"
    assert resumed.draft_ids == [resumed.player_step.draft_action_id]
    assert resumed.review_item_ids == resumed.draft_ids
    assert resumed.approved_review_ids == []
    assert resumed.phases == [
        "resume_validated",
        "projection_rebuilt_after_keeper",
        "player_context_built",
        "player_proposal",
        "player_enqueued",
        "pending_human_review",
    ]
    after_resume = _keeper_state(client, session_id)
    player_draft = _draft_by_id(after_resume, resumed.draft_ids[0])
    assert player_draft["structured_action"]["ai_provenance"]["role"] == "player"
    assert resumed.canonical_state_mutated_by_ai is False
    assert resumed.authoritative_execution_invoked_by_ai is False
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_blocks_while_keeper_draft_pending(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    before_resume = _keeper_state(client, session_id)
    player_agent = _FailIfCalledAgent()

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=before_resume["state_version"],
            keeper_draft_id=start.draft_ids[0],
            player_agent=player_agent,
        )
    )

    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.PENDING_HUMAN_REVIEW
    assert resumed.trace.result_status == "pending_human_review"
    assert resumed.resume_validated == "keeper_draft_pending"
    assert resumed.player_step is None
    assert resumed.draft_ids == []
    assert resumed.review_item_ids == []
    assert player_agent.called is False
    assert _keeper_state(client, session_id)["state_version"] == before_resume["state_version"]
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_after_keeper_reject_stops_without_player_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    keeper_draft_id = start.draft_ids[0]
    reject_response = _review_draft(client, session_id, keeper_draft_id, "reject")
    assert reject_response.status_code == 200
    before_resume = _keeper_state(client, session_id)
    player_agent = _FailIfCalledAgent()

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=before_resume["state_version"],
            keeper_draft_id=keeper_draft_id,
            player_agent=player_agent,
        )
    )

    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.PRIOR_REVIEW_REJECTED
    assert resumed.trace.result_status == "prior_review_rejected"
    assert resumed.resume_validated == "keeper_draft_rejected"
    assert resumed.player_step is None
    assert resumed.draft_ids == []
    assert resumed.review_item_ids == []
    assert player_agent.called is False
    assert _keeper_state(client, session_id)["state_version"] == before_resume["state_version"]
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_stateless_fresh_state_resume_after_keeper_approve(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    approve_response = _review_draft(client, session_id, start.draft_ids[0], "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=after_approve["state_version"],
        )
    )

    assert resumed.resume_validated == "fresh_state_no_pending_review"
    assert resumed.player_step is not None
    assert resumed.player_step.trace.result_status == "enqueued_review"
    assert resumed.draft_ids
    assert (
        resumed.continuation_policy.stop_reason
        == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    )
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_stale_expected_version_rejects_before_agent_work(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    current_state = _keeper_state(client, session_id)
    player_agent = _FailIfCalledAgent()

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=current_state["state_version"] + 10,
            player_agent=player_agent,
        )
    )

    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.STALE_CONTEXT
    assert resumed.trace.result_status == "rejected_stale_context"
    assert resumed.phases == ["rejected_stale_context"]
    assert resumed.draft_ids == []
    assert resumed.review_item_ids == []
    assert player_agent.called is False
    assert _keeper_state(client, session_id)["state_version"] == current_state["state_version"]
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_pending_review_guard_blocks_stateless_resume(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    before_resume = _keeper_state(client, session_id)
    player_agent = _FailIfCalledAgent()

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=before_resume["state_version"],
            player_agent=player_agent,
        )
    )

    assert (
        resumed.continuation_policy.stop_reason
        == AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY
    )
    assert resumed.trace.result_status == "pending_review_queue_not_empty"
    assert resumed.resume_validated == "fresh_state_no_pending_review"
    assert resumed.continuation_policy.blocking_draft_ids == start.draft_ids
    assert resumed.player_step is None
    assert player_agent.called is False
    assert _keeper_state(client, session_id)["state_version"] == before_resume["state_version"]
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_test_approve_mode_uses_human_review_path_and_rebuilds_projection(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST,
            expected_state_version=before_state["state_version"],
        )
    )

    assert result.trace.result_status == "completed_test_approve"
    assert result.continuation_policy.can_continue is True
    assert result.continuation_policy.stop_reason == AiTableTurnStopReason.NONE
    assert result.continuation_policy.pending_review_count == 0
    assert result.canonical_state_mutated_by_ai is False
    assert result.authoritative_execution_invoked_by_ai is False
    assert result.human_approval_required is False
    assert "keeper_approved" in result.phases
    assert "player_approved" in result.phases
    assert "projection_rebuilt_after_keeper" in result.phases
    assert "projection_rebuilt_after_player" in result.phases
    assert len(result.draft_ids) == 2
    assert len(result.approved_review_ids) == 2
    assert result.keeper_step is not None
    assert result.player_step is not None
    assert result.keeper_step.trace.authoritative_execution_invoked is False
    assert result.player_step.trace.authoritative_execution_invoked is False

    after_state = _keeper_state(client, session_id)
    assert after_state["state_version"] == result.state_version_after
    assert after_state["state_version"] > before_state["state_version"]
    reviewed_draft_ids = {
        reviewed["draft_id"] for reviewed in after_state["visible_reviewed_actions"]
    }
    assert set(result.draft_ids).issubset(reviewed_draft_ids)
    authoritative_draft_ids = {
        action["draft_id"] for action in after_state["visible_authoritative_actions"]
    }
    assert set(result.draft_ids).issubset(authoritative_draft_ids)
    _assert_no_secret_markers(result.trace.to_payload())


def test_table_loop_stale_expected_version_rejects_before_agent_work(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    current_state = _keeper_state(client, session_id)
    keeper_agent = _FailIfCalledAgent()
    player_agent = _FailIfCalledAgent()

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=current_state["state_version"] + 10,
            keeper_agent=keeper_agent,
            player_agent=player_agent,
        )
    )

    assert result.trace.result_status == "rejected_stale_context"
    assert result.continuation_policy.can_continue is False
    assert result.continuation_policy.stop_reason == AiTableTurnStopReason.STALE_CONTEXT
    assert result.phases == ["rejected_stale_context"]
    assert result.draft_ids == []
    assert result.review_item_ids == []
    assert result.canonical_state_mutated_by_ai is False
    assert result.authoritative_execution_invoked_by_ai is False
    assert _keeper_state(client, session_id)["state_version"] == current_state["state_version"]
    assert keeper_agent.called is False
    assert player_agent.called is False
    assert result.errors == [
        {
            "phase": "table_turn_start",
            "code": "ai_stale_context",
            "message": "expected_state_version does not match current session version",
            "expected_state_version": current_state["state_version"] + 10,
            "current_state_version": current_state["state_version"],
        }
    ]
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_safety_phase_limit_stops_before_agent_work(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    keeper_agent = _FailIfCalledAgent()
    player_agent = _FailIfCalledAgent()
    monkeypatch.setattr(SupervisedAiTableTurnLoopService, "_MAX_PHASES", 1)

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            keeper_agent=keeper_agent,
            player_agent=player_agent,
        )
    )

    assert result.continuation_policy.can_continue is False
    assert (
        result.continuation_policy.stop_reason
        == AiTableTurnStopReason.SAFETY_PHASE_LIMIT_REACHED
    )
    assert result.trace.result_status == "safety_phase_limit_reached"
    assert result.phases == ["keeper_context_built", "safety_phase_limit_reached"]
    assert result.draft_ids == []
    assert result.review_item_ids == []
    assert keeper_agent.called is False
    assert player_agent.called is False
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_preflight_pending_review_guard_blocks_new_loop(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    existing = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )
    before_state = _keeper_state(client, session_id)
    keeper_agent = _FailIfCalledAgent()
    player_agent = _FailIfCalledAgent()

    blocked = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            keeper_agent=keeper_agent,
            player_agent=player_agent,
        )
    )

    assert existing.draft_ids
    assert blocked.continuation_policy.can_continue is False
    assert (
        blocked.continuation_policy.stop_reason
        == AiTableTurnStopReason.PENDING_REVIEW_QUEUE_NOT_EMPTY
    )
    assert blocked.trace.result_status == "pending_review_queue_not_empty"
    assert blocked.draft_ids == []
    assert blocked.review_item_ids == []
    assert blocked.continuation_policy.pending_review_count == 1
    assert blocked.continuation_policy.blocking_draft_ids == existing.draft_ids
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert keeper_agent.called is False
    assert player_agent.called is False
    _assert_no_secret_markers(blocked.to_payload())


def test_table_loop_can_explicitly_allow_existing_pending_review(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    existing = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
        )
    )

    allowed = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
            allow_existing_pending_review=True,
        )
    )

    assert allowed.trace.result_status == "pending_human_review"
    assert allowed.draft_ids != []
    assert allowed.continuation_policy.can_continue is False
    assert (
        allowed.continuation_policy.stop_reason
        == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    )
    assert allowed.continuation_policy.pending_review_count == 2
    assert set(existing.draft_ids).issubset(
        set(allowed.continuation_policy.blocking_draft_ids)
    )
    assert set(allowed.draft_ids).issubset(
        set(allowed.continuation_policy.blocking_draft_ids)
    )
    _assert_no_secret_markers(allowed.to_payload())


def test_table_loop_supports_provider_shaped_agents_with_sanitized_envelopes(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    keeper_transport = _MockProviderTransport([_valid_provider_keeper_response()])
    player_transport = _MockProviderTransport([_valid_provider_player_response()])

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST,
            keeper_agent=_provider_agent(keeper_transport),
            player_agent=_provider_agent(player_transport),
        )
    )

    assert result.trace.result_status == "completed_test_approve"
    assert result.continuation_policy.stop_reason == AiTableTurnStopReason.NONE
    assert result.keeper_step is not None
    assert result.player_step is not None
    assert result.keeper_step.trace.agent_source == "openai_like_mock"
    assert result.player_step.trace.agent_source == "openai_like_mock"
    assert len(keeper_transport.requests) == 1
    assert len(player_transport.requests) == 1
    assert keeper_transport.requests[0].role.value == "keeper"
    assert player_transport.requests[0].role.value == "player"
    assert player_transport.requests[0].actor_id == "ai-1"
    _assert_no_secret_markers(player_transport.requests[0].to_payload())
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_resume_supports_local_mock_provider_service_level(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    keeper_transport = _MockProviderTransport([_valid_local_keeper_response()])

    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
            keeper_agent=_local_provider_agent(keeper_transport),
        )
    )

    assert start.keeper_step is not None
    assert start.player_step is None
    assert start.keeper_step.trace.agent_source == "local_mock"
    assert start.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert len(keeper_transport.requests) == 1
    assert keeper_transport.requests[0].provider_family == "local_provider"
    assert keeper_transport.requests[0].role.value == "keeper"
    _assert_no_secret_markers(start.to_payload())

    approve_response = _review_draft(client, session_id, start.draft_ids[0], "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)
    player_transport = _MockProviderTransport([_valid_local_player_response()])

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=after_approve["state_version"],
            keeper_draft_id=start.draft_ids[0],
            player_agent=_local_provider_agent(player_transport),
        )
    )

    assert resumed.player_step is not None
    assert resumed.player_step.trace.agent_source == "local_mock"
    assert resumed.player_step.trace.result_status == "enqueued_review"
    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert resumed.draft_ids == [resumed.player_step.draft_action_id]
    assert resumed.canonical_state_mutated_by_ai is False
    assert resumed.authoritative_execution_invoked_by_ai is False
    assert len(player_transport.requests) == 1
    assert player_transport.requests[0].provider_family == "local_provider"
    assert player_transport.requests[0].role.value == "player"
    assert player_transport.requests[0].actor_id == "ai-1"
    _assert_no_secret_markers(player_transport.requests[0].to_payload())
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_supports_local_http_mock_provider_service_level(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    keeper_client = _MockLocalHttpClient([_valid_local_http_keeper_response()])

    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
            keeper_agent=_local_http_provider_agent(keeper_client),
        )
    )

    assert start.keeper_step is not None
    assert start.player_step is None
    assert start.keeper_step.trace.agent_source == "local_mock"
    assert start.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert len(keeper_client.requests) == 1
    assert keeper_client.requests[0].body["provider_family"] == "local_http"
    assert keeper_client.requests[0].body["role"] == "keeper"
    _assert_no_secret_markers(start.to_payload())

    approve_response = _review_draft(client, session_id, start.draft_ids[0], "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)
    player_client = _MockLocalHttpClient([_valid_local_http_player_response()])

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=after_approve["state_version"],
            keeper_draft_id=start.draft_ids[0],
            player_agent=_local_http_provider_agent(player_client),
        )
    )

    assert resumed.player_step is not None
    assert resumed.player_step.trace.agent_source == "local_mock"
    assert resumed.player_step.trace.result_status == "enqueued_review"
    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert resumed.draft_ids == [resumed.player_step.draft_action_id]
    assert resumed.canonical_state_mutated_by_ai is False
    assert resumed.authoritative_execution_invoked_by_ai is False
    assert len(player_client.requests) == 1
    assert player_client.requests[0].body["provider_family"] == "local_http"
    assert player_client.requests[0].body["role"] == "player"
    assert player_client.requests[0].body["actor_id"] == "ai-1"
    _assert_no_secret_markers(player_client.requests[0].to_payload())
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_resume_supports_manual_live_localhost_mock_opener_service_level(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    keeper_opener = _CapturingUrlOpener(
        [
            _FakeUrlopenResponse(
                body=json.dumps(_valid_local_keeper_response().raw_json)
            )
        ]
    )

    start = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_REVIEW_ONLY,
            keeper_agent=_manual_live_localhost_provider_agent(keeper_opener),
        )
    )

    assert start.keeper_step is not None
    assert start.player_step is None
    assert start.keeper_step.trace.agent_source == "local_mock"
    assert start.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert len(keeper_opener.requests) == 1
    keeper_body = json.loads(keeper_opener.requests[0][0].data.decode("utf-8"))
    assert keeper_body["provider_family"] == "local_http"
    assert keeper_body["role"] == "keeper"
    assert "operator_snapshot_digest" in keeper_body["sanitized_context"]
    _assert_no_secret_markers(start.to_payload())

    approve_response = _review_draft(client, session_id, start.draft_ids[0], "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)
    player_opener = _CapturingUrlOpener(
        [
            _FakeUrlopenResponse(
                body=json.dumps(_valid_local_player_response().raw_json)
            )
        ]
    )

    resumed = _table_loop_service(client).resume_table_turn(
        AiTableTurnResumeRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            expected_state_version=after_approve["state_version"],
            keeper_draft_id=start.draft_ids[0],
            player_agent=_manual_live_localhost_provider_agent(player_opener),
        )
    )

    assert resumed.player_step is not None
    assert resumed.player_step.trace.agent_source == "local_mock"
    assert resumed.player_step.trace.result_status == "enqueued_review"
    assert resumed.continuation_policy.stop_reason == AiTableTurnStopReason.MODE_REQUIRES_HUMAN_REVIEW
    assert resumed.draft_ids == [resumed.player_step.draft_action_id]
    assert resumed.canonical_state_mutated_by_ai is False
    assert resumed.authoritative_execution_invoked_by_ai is False
    assert len(player_opener.requests) == 1
    player_body = json.loads(player_opener.requests[0][0].data.decode("utf-8"))
    assert player_body["provider_family"] == "local_http"
    assert player_body["role"] == "player"
    assert player_body["actor_id"] == "ai-1"
    assert "operator_snapshot_digest" not in player_body["sanitized_context"]
    _assert_no_secret_markers(player_body)
    _assert_no_secret_markers(resumed.to_payload())


def test_table_loop_scripted_adapter_error_stops_without_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            keeper_agent=ScriptedAiModelAgent(
                ScriptedAiModelHarness(
                    [
                        AiRawModelOutput(
                            provider_name="scripted",
                            role=AiTableRole.KEEPER,
                            raw_text="{",
                        )
                    ]
                )
            ),
        )
    )

    assert result.keeper_step is not None
    assert result.player_step is None
    assert result.keeper_step.validation.policy_decision == "reject_model_output"
    assert result.continuation_policy.can_continue is False
    assert result.continuation_policy.stop_reason == AiTableTurnStopReason.ADAPTER_ERROR
    assert result.trace.result_status == "rejected_adapter"
    assert result.draft_ids == []
    assert result.review_item_ids == []
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_provider_failure_stops_without_orphan_player_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    player_transport = _MockProviderTransport(
        error=RuntimeError("AI_PLAYER_SECRET_MARKER raw_model_output raw_context")
    )

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST,
            player_agent=_provider_agent(player_transport),
        )
    )

    assert result.keeper_step is not None
    assert result.player_step is not None
    assert result.keeper_step.trace.result_status == "enqueued_review"
    assert result.player_step.trace.result_status == "rejected_provider_error"
    assert result.errors[0]["code"] == "provider_transport_error"
    assert result.errors[0]["retry_allowed"] is False
    assert result.errors[0]["retry_after"] is None
    assert len(result.draft_ids) == 1
    assert len(result.approved_review_ids) == 1
    assert result.canonical_state_mutated_by_ai is False
    assert result.authoritative_execution_invoked_by_ai is False
    assert "player_enqueued" not in result.phases
    assert len(player_transport.requests) == 1
    _assert_no_secret_markers(result.to_payload())


def test_table_loop_validator_rejects_malicious_player_phase_without_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)

    result = _table_loop_service(client).run_one_table_turn(
        AiTableTurnLoopRequest(
            session_id=session_id,
            player_actor_id="ai-1",
            mode=AiTableTurnLoopMode.ENQUEUE_AND_APPROVE_FOR_TEST,
            player_agent=_MaliciousPlayerSnapshotAgent(),
        )
    )

    assert result.keeper_step is not None
    assert result.player_step is not None
    assert result.keeper_step.trace.result_status == "enqueued_review"
    assert result.player_step.validation.is_valid is False
    assert result.player_step.draft_action_id is None
    assert result.player_step.trace.result_status == "rejected_validation"
    assert result.continuation_policy.stop_reason == AiTableTurnStopReason.VALIDATION_REJECTED
    assert "player_enqueued" not in result.phases
    assert result.draft_ids == [result.keeper_step.draft_action_id]
    assert {error["phase"] for error in result.errors} == {"player"}
    assert _keeper_state(client, session_id)["state_version"] == result.state_version_after
    _assert_no_secret_markers(result.to_payload())
