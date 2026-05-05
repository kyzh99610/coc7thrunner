from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.ai_table_turn_loop_service import (
    AiTableTurnLoopRequest,
    SupervisedAiTableTurnLoopService,
)
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.test_ai_turn_loop import _FORBIDDEN_AI_PROVENANCE_MARKERS, _keeper_state
from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session
from tests.test_session_import import KEEPER_ID


@pytest.fixture
def internal_ai_table_loop_client() -> TestClient:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"coc_runner_internal_table_loop_{uuid4().hex}"
    run_dir.mkdir()
    db_path = run_dir / "coc_runner_test.db"
    app = create_app(
        Settings(
            db_url=f"sqlite:///{db_path.as_posix()}",
            enable_internal_ai_table_loop_api=True,
        )
    )
    with TestClient(app) as test_client:
        yield test_client
    shutil.rmtree(run_dir, ignore_errors=True)


def _assert_no_secret_markers(payload: object) -> None:
    serialized = str(payload)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def _post_table_turn(
    client: TestClient,
    session_id: str,
    payload: dict,
):
    return client.post(
        f"/sessions/{session_id}/ai/supervised-table-turn",
        json=payload,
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


def test_supervised_table_turn_api_is_disabled_by_default(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    def fail_if_called(self, request: AiTableTurnLoopRequest):  # pragma: no cover
        raise AssertionError("disabled table loop API must not run service")

    def fail_resume_if_called(self, request):  # pragma: no cover
        raise AssertionError("disabled table loop API must not run resume service")

    monkeypatch.setattr(
        SupervisedAiTableTurnLoopService,
        "run_one_table_turn",
        fail_if_called,
    )
    monkeypatch.setattr(
        SupervisedAiTableTurnLoopService,
        "resume_table_turn",
        fail_resume_if_called,
    )
    response = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "ai_table_turn_api_disabled"
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(detail)

    resume_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )
    assert resume_response.status_code == 403
    assert resume_response.json()["detail"]["code"] == "ai_table_turn_api_disabled"
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(resume_response.json()["detail"])


def test_internal_table_turn_api_fake_enqueue_only_creates_review_drafts(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": before_state["state_version"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "enqueue_review_only"
    assert payload["canonical_state_mutated_by_ai"] is False
    assert payload["authoritative_execution_invoked_by_ai"] is False
    assert payload["human_approval_required"] is True
    assert payload["can_continue"] is False
    assert payload["stop_reason"] == "mode_requires_human_review"
    assert payload["pending_review_count"] == 1
    assert payload["phases"][-1] == "pending_human_review"
    assert payload["keeper_step_trace"]["result_status"] == "enqueued_review"
    assert payload["player_step_trace"] is None
    assert len(payload["draft_ids"]) == 1
    assert payload["review_item_ids"] == payload["draft_ids"]
    assert payload["approved_review_ids"] == []

    after_state = _keeper_state(client, session_id)
    assert after_state["state_version"] == payload["state_version_after"]
    assert after_state["state_version"] > before_state["state_version"]
    visible_draft_ids = {
        draft["draft_id"] for draft in after_state["visible_draft_actions"]
    }
    assert set(payload["draft_ids"]).issubset(visible_draft_ids)
    assert set(payload["draft_ids"]).issubset(set(payload["blocking_draft_ids"]))
    reviewed_draft_ids = {
        reviewed["draft_id"] for reviewed in after_state["visible_reviewed_actions"]
    }
    assert set(payload["draft_ids"]).isdisjoint(reviewed_draft_ids)
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_resume_after_keeper_approve_creates_player_draft(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    start_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "start",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )
    assert start_response.status_code == 200
    keeper_draft_id = start_response.json()["draft_ids"][0]
    approve_response = _review_draft(client, session_id, keeper_draft_id, "approve")
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)

    resume_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "resume_phase": "player_after_keeper_review",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": after_approve["state_version"],
            "keeper_draft_id": keeper_draft_id,
        },
    )

    assert resume_response.status_code == 200
    payload = resume_response.json()
    assert payload["operation"] == "resume"
    assert payload["resumed_from"] == "player_after_keeper_review"
    assert payload["resume_validated"] == "keeper_review_completed"
    assert payload["stop_reason"] == "mode_requires_human_review"
    assert payload["can_continue"] is False
    assert payload["keeper_step_trace"] is None
    assert payload["player_step_trace"]["role"] == "player"
    assert payload["player_step_trace"]["actor_id"] == "ai-1"
    assert len(payload["draft_ids"]) == 1
    assert payload["review_item_ids"] == payload["draft_ids"]
    assert payload["approved_review_ids"] == []
    assert payload["canonical_state_mutated_by_ai"] is False
    assert payload["authoritative_execution_invoked_by_ai"] is False
    after_resume = _keeper_state(client, session_id)
    visible_draft_ids = {
        draft["draft_id"] for draft in after_resume["visible_draft_actions"]
    }
    assert set(payload["draft_ids"]).issubset(visible_draft_ids)
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_resume_blocks_while_keeper_review_pending(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    start_response = _post_table_turn(
        client,
        session_id,
        {"mode": "enqueue_review_only", "player_actor_id": "ai-1"},
    )
    assert start_response.status_code == 200
    before_resume = _keeper_state(client, session_id)

    resume_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": before_resume["state_version"],
            "keeper_draft_id": start_response.json()["draft_ids"][0],
        },
    )

    assert resume_response.status_code == 409
    payload = resume_response.json()
    assert payload["operation"] == "resume"
    assert payload["stop_reason"] == "pending_human_review"
    assert payload["resume_validated"] == "keeper_draft_pending"
    assert payload["player_step_trace"] is None
    assert payload["draft_ids"] == []
    assert payload["review_item_ids"] == []
    assert _keeper_state(client, session_id)["state_version"] == before_resume["state_version"]
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_resume_after_keeper_reject_stops(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    start_response = _post_table_turn(
        client,
        session_id,
        {"mode": "enqueue_review_only", "player_actor_id": "ai-1"},
    )
    assert start_response.status_code == 200
    keeper_draft_id = start_response.json()["draft_ids"][0]
    reject_response = _review_draft(client, session_id, keeper_draft_id, "reject")
    assert reject_response.status_code == 200
    before_resume = _keeper_state(client, session_id)

    resume_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": before_resume["state_version"],
            "keeper_draft_id": keeper_draft_id,
        },
    )

    assert resume_response.status_code == 409
    payload = resume_response.json()
    assert payload["stop_reason"] == "prior_review_rejected"
    assert payload["resume_validated"] == "keeper_draft_rejected"
    assert payload["draft_ids"] == []
    assert payload["review_item_ids"] == []
    assert _keeper_state(client, session_id)["state_version"] == before_resume["state_version"]
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_stateless_resume_after_keeper_approve(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    start_response = _post_table_turn(
        client,
        session_id,
        {"mode": "enqueue_review_only", "player_actor_id": "ai-1"},
    )
    assert start_response.status_code == 200
    approve_response = _review_draft(
        client,
        session_id,
        start_response.json()["draft_ids"][0],
        "approve",
    )
    assert approve_response.status_code == 200
    after_approve = _keeper_state(client, session_id)

    resume_response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": after_approve["state_version"],
        },
    )

    assert resume_response.status_code == 200
    payload = resume_response.json()
    assert payload["resume_validated"] == "fresh_state_no_pending_review"
    assert payload["player_step_trace"]["result_status"] == "enqueued_review"
    assert payload["draft_ids"]
    assert payload["stop_reason"] == "mode_requires_human_review"
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_resume_stale_version_returns_409(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_table_turn(
        client,
        session_id,
        {
            "operation": "resume",
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": before_state["state_version"] + 10,
        },
    )

    assert response.status_code == 409
    payload = response.json()
    assert payload["operation"] == "resume"
    assert payload["trace"]["result_status"] == "rejected_stale_context"
    assert payload["stop_reason"] == "stale_context"
    assert payload["draft_ids"] == []
    assert payload["review_item_ids"] == []
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_test_approve_mode_uses_review_path(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_and_approve_for_test",
            "player_actor_id": "ai-1",
            "expected_state_version": before_state["state_version"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["canonical_state_mutated_by_ai"] is False
    assert payload["authoritative_execution_invoked_by_ai"] is False
    assert payload["human_approval_required"] is False
    assert payload["can_continue"] is True
    assert payload["stop_reason"] == "none"
    assert payload["pending_review_count"] == 0
    assert "keeper_approved" in payload["phases"]
    assert "player_approved" in payload["phases"]
    assert len(payload["draft_ids"]) == 2
    assert len(payload["approved_review_ids"]) == 2

    after_state = _keeper_state(client, session_id)
    assert after_state["state_version"] == payload["state_version_after"]
    assert after_state["state_version"] > before_state["state_version"]
    reviewed_draft_ids = {
        reviewed["draft_id"] for reviewed in after_state["visible_reviewed_actions"]
    }
    authoritative_draft_ids = {
        action["draft_id"] for action in after_state["visible_authoritative_actions"]
    }
    assert set(payload["draft_ids"]).issubset(reviewed_draft_ids)
    assert set(payload["draft_ids"]).issubset(authoritative_draft_ids)
    _assert_no_secret_markers(payload)


@pytest.mark.parametrize(
    "payload, expected_code",
    [
        ({"mode": "bogus", "player_actor_id": "ai-1"}, "ai_table_turn_invalid"),
        ({"mode": "enqueue_review_only"}, "ai_table_turn_actor_required"),
    ],
)
def test_internal_table_turn_api_invalid_request_rejects_without_mutation(
    internal_ai_table_loop_client: TestClient,
    payload: dict,
    expected_code: str,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_table_turn(client, session_id, payload)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == expected_code
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(detail)


def test_internal_table_turn_api_stale_expected_version_returns_409(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    response = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "expected_state_version": before_state["state_version"] + 10,
        },
    )

    assert response.status_code == 409
    payload = response.json()
    assert payload["trace"]["result_status"] == "rejected_stale_context"
    assert payload["stop_reason"] == "stale_context"
    assert payload["can_continue"] is False
    assert payload["draft_ids"] == []
    assert payload["review_item_ids"] == []
    assert payload["canonical_state_mutated_by_ai"] is False
    assert payload["authoritative_execution_invoked_by_ai"] is False
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_preflight_pending_review_guard(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    first = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )
    assert first.status_code == 200
    before_state = _keeper_state(client, session_id)

    blocked = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )

    assert blocked.status_code == 409
    payload = blocked.json()
    assert payload["stop_reason"] == "pending_review_queue_not_empty"
    assert payload["can_continue"] is False
    assert payload["draft_ids"] == []
    assert payload["review_item_ids"] == []
    assert payload["pending_review_count"] == 1
    assert payload["blocking_draft_ids"] == first.json()["draft_ids"]
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(payload)


def test_internal_table_turn_api_allows_existing_pending_review_only_explicitly(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    first = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
        },
    )
    assert first.status_code == 200

    allowed = _post_table_turn(
        client,
        session_id,
        {
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "allow_existing_pending_review": True,
        },
    )

    assert allowed.status_code == 200
    payload = allowed.json()
    assert payload["stop_reason"] == "mode_requires_human_review"
    assert payload["can_continue"] is False
    assert payload["pending_review_count"] == 2
    assert set(first.json()["draft_ids"]).issubset(set(payload["blocking_draft_ids"]))
    assert set(payload["draft_ids"]).issubset(set(payload["blocking_draft_ids"]))
    _assert_no_secret_markers(payload)


@pytest.mark.parametrize(
    "agent_field, requested_agent",
    [
        ("keeper_agent", "openai"),
        ("player_agent", "anthropic"),
        ("keeper_agent", "provider"),
        ("player_agent", "local"),
        ("keeper_agent", "llm"),
        ("player_agent", "scripted"),
        ("keeper_agent", "unknown-provider"),
    ],
)
def test_internal_table_turn_api_rejects_non_fake_agents(
    internal_ai_table_loop_client: TestClient,
    agent_field: str,
    requested_agent: str,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    payload = {
        "mode": "enqueue_review_only",
        "player_actor_id": "ai-1",
        "keeper_agent": "fake",
        "player_agent": "fake",
    }
    payload[agent_field] = requested_agent

    response = _post_table_turn(client, session_id, payload)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["scope"] == "ai_table_turn_agent"
    assert detail["requested_agent"] == requested_agent
    assert detail["code"] in {
        "ai_agent_provider_disabled",
        "ai_agent_provider_unknown",
    }
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(detail)


@pytest.mark.parametrize(
    "agent_field, requested_agent",
    [
        ("player_agent", "openai"),
        ("player_agent", "anthropic"),
        ("player_agent", "provider"),
        ("player_agent", "local"),
        ("player_agent", "llm"),
        ("player_agent", "scripted"),
        ("keeper_agent", "unknown-provider"),
    ],
)
def test_internal_table_turn_api_resume_rejects_non_fake_agents(
    internal_ai_table_loop_client: TestClient,
    agent_field: str,
    requested_agent: str,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    payload = {
        "operation": "resume",
        "mode": "enqueue_review_only",
        "player_actor_id": "ai-1",
        "keeper_agent": "fake",
        "player_agent": "fake",
    }
    payload[agent_field] = requested_agent

    response = _post_table_turn(client, session_id, payload)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["scope"] == "ai_table_turn_agent"
    assert detail["requested_agent"] == requested_agent
    assert detail["code"] in {
        "ai_agent_provider_disabled",
        "ai_agent_provider_unknown",
    }
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(detail)


def test_supervised_step_endpoint_remains_fake_only_after_table_loop_hook(
    internal_ai_table_loop_client: TestClient,
) -> None:
    client = internal_ai_table_loop_client
    session_id = _start_keeper_dashboard_session(client)

    fake_response = client.post(
        f"/sessions/{session_id}/ai/supervised-step",
        json={"role": "keeper", "mode": "dry_run", "agent": "fake"},
    )
    provider_response = client.post(
        f"/sessions/{session_id}/ai/supervised-step",
        json={"role": "keeper", "mode": "dry_run", "agent": "openai"},
    )

    assert fake_response.status_code == 200
    assert provider_response.status_code == 400
    assert provider_response.json()["provider_error"] is None
    _assert_no_secret_markers(provider_response.json())
