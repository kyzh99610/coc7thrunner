from __future__ import annotations

import inspect
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient

import coc_runner.application.ai_turn_loop_service as ai_turn_loop_service
import coc_runner.cli.local_provider_smoke as local_provider_smoke
from coc_runner.application.ai_turn_loop_service import LocalhostHttpClient
from coc_runner.cli.local_provider_smoke import run_manual_local_provider_smoke
from coc_runner.config import DEFAULT_LOCAL_DB_URL
from tests.test_ai_turn_loop import (
    _FORBIDDEN_AI_PROVENANCE_MARKERS,
    _CapturingUrlOpener,
    _FakeUrlopenResponse,
    _keeper_state,
    _valid_local_keeper_response,
    _valid_local_player_response,
)
from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session


def _run_smoke(
    argv: list[str],
    *,
    client: TestClient | None = None,
    opener: _CapturingUrlOpener | None = None,
):
    stream = io.StringIO()
    service_calls: list[str] = []
    client_calls: list[str] = []

    def service_factory(db_url: str):
        service_calls.append(db_url)
        if client is None:
            raise AssertionError("service should not be built for invalid smoke request")
        return client.app.state.session_service

    def http_client_factory():
        client_calls.append("http_client")
        if opener is None:
            raise AssertionError("HTTP client should not be built for invalid smoke request")
        return LocalhostHttpClient(url_opener=opener)

    exit_code = run_manual_local_provider_smoke(
        argv,
        session_service_factory=service_factory,
        http_client_factory=http_client_factory,
        stdout=stream,
    )
    return exit_code, json.loads(stream.getvalue()), service_calls, client_calls


def _assert_no_secret_markers(payload: object) -> None:
    serialized = str(payload)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def test_manual_smoke_cli_refuses_unsafe_defaults_before_service_or_client() -> None:
    cases = [
        (
            ["--session-id", "session-1", "--role", "keeper", "--base-url", "http://localhost:11434"],
            "manual_local_provider_allow_network_required",
        ),
        (
            ["--allow-network", "--session-id", "session-1", "--role", "keeper"],
            "local_provider_base_url_required",
        ),
        (
            [
                "--allow-network",
                "--session-id",
                "session-1",
                "--role",
                "keeper",
                "--base-url",
                "https://api.openai.com",
            ],
            "local_provider_url_not_localhost",
        ),
        (
            [
                "--allow-network",
                "--session-id",
                "session-1",
                "--role",
                "npc",
                "--base-url",
                "http://localhost:11434",
            ],
            "manual_local_provider_role_invalid",
        ),
        (
            [
                "--allow-network",
                "--session-id",
                "session-1",
                "--role",
                "player",
                "--base-url",
                "http://localhost:11434",
            ],
            "manual_local_provider_actor_required",
        ),
    ]

    for argv, expected_code in cases:
        exit_code, payload, service_calls, client_calls = _run_smoke(argv)
        assert exit_code == 2
        assert payload["ok"] is False
        assert payload["code"] == expected_code
        assert payload["mode"] == "dry_run"
        assert service_calls == []
        assert client_calls == []
        _assert_no_secret_markers(payload)


def test_manual_smoke_cli_keeper_dry_run_with_fake_opener(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [_FakeUrlopenResponse(body=json.dumps(_valid_local_keeper_response().raw_json))]
    )

    exit_code, payload, service_calls, client_calls = _run_smoke(
        [
            "--allow-network",
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--base-url",
            "http://127.0.0.1:11434",
            "--timeout-seconds",
            "2.5",
            "--expected-state-version",
            str(before_state["state_version"]),
        ],
        client=client,
        opener=opener,
    )

    assert exit_code == 0
    assert payload["ok"] is True
    assert payload["session_id"] == session_id
    assert payload["role"] == "keeper"
    assert payload["actor_id"] is None
    assert payload["mode"] == "dry_run"
    assert payload["provider_status"]["enabled"] is True
    assert payload["provider_status"]["base_url_localhost_valid"] is True
    assert payload["provider_status"]["live_client_configured"] is True
    assert payload["provider_status"]["production_http_exposed"] is False
    assert payload["state_version_before"] == before_state["state_version"]
    assert payload["state_version_after"] == before_state["state_version"]
    assert payload["canonical_state_mutated"] is False
    assert payload["proposal"]["kind"] == "keeper_supervised_turn_hint"
    assert payload["validation"]["is_valid"] is True
    assert payload["trace"]["result_status"] == "dry_run_valid"
    assert service_calls == [DEFAULT_LOCAL_DB_URL]
    assert client_calls == ["http_client"]
    assert len(opener.requests) == 1
    sent_request, timeout = opener.requests[0]
    assert sent_request.full_url == "http://127.0.0.1:11434/generate"
    assert timeout == 2.5
    sent_body = json.loads(sent_request.data.decode("utf-8"))
    assert sent_body["role"] == "keeper"
    assert "operator_snapshot_digest" in sent_body["sanitized_context"]
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(payload)


def test_manual_smoke_cli_player_dry_run_with_fake_opener(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [_FakeUrlopenResponse(body=json.dumps(_valid_local_player_response().raw_json))]
    )

    exit_code, payload, _, _ = _run_smoke(
        [
            "--allow-network",
            "--session-id",
            session_id,
            "--role",
            "player",
            "--actor-id",
            "ai-1",
            "--base-url",
            "http://localhost:11434",
            "--expected-state-version",
            str(before_state["state_version"]),
        ],
        client=client,
        opener=opener,
    )

    assert exit_code == 0
    assert payload["ok"] is True
    assert payload["role"] == "player"
    assert payload["actor_id"] == "ai-1"
    assert payload["proposal"]["kind"] == "player_supervised_intent"
    assert payload["canonical_state_mutated"] is False
    sent_body = json.loads(opener.requests[0][0].data.decode("utf-8"))
    assert sent_body["role"] == "player"
    assert sent_body["actor_id"] == "ai-1"
    assert "operator_snapshot_digest" not in sent_body["sanitized_context"]
    assert "pending_review_summary" not in sent_body["sanitized_context"]
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(payload)
    _assert_no_secret_markers(sent_body)


def test_manual_smoke_cli_failure_and_malicious_outputs_are_sanitized(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    cases = [
        (
            _CapturingUrlOpener(error=TimeoutError("AI_PLAYER_SECRET_MARKER")),
            "provider_timeout",
            "reject_provider_error",
        ),
        (
            _CapturingUrlOpener(error=RuntimeError("AI_PLAYER_SECRET_MARKER")),
            "provider_transport_error",
            "reject_provider_error",
        ),
        (
            _CapturingUrlOpener([_FakeUrlopenResponse(body="{not json")]),
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            _CapturingUrlOpener(
                [
                    _FakeUrlopenResponse(
                        body=json.dumps(
                            {
                                "kind": "keeper_supervised_turn_hint",
                                "summary": "execute_directly mutate_state",
                                "action": {
                                    "type": "ai_keeper_fake_turn_proposal",
                                    "suggested_action": "authoritative_apply",
                                },
                                "rationale": "Direct execution.",
                                "review_required": True,
                            }
                        )
                    )
                ]
            ),
            "direct_authoritative_execution_requested",
            "reject",
        ),
    ]

    for opener, expected_code, expected_decision in cases:
        exit_code, payload, _, _ = _run_smoke(
            [
                "--allow-network",
                "--session-id",
                session_id,
                "--role",
                "keeper",
                "--base-url",
                "http://127.0.0.1:11434",
            ],
            client=client,
            opener=opener,
        )
        assert exit_code == 1
        assert payload["ok"] is False
        assert payload["validation"]["policy_decision"] == expected_decision
        assert expected_code in {
            error["code"] for error in payload["validation"]["errors"]
        }
        assert payload["state_version_after"] == before_state["state_version"]
        assert payload["canonical_state_mutated"] is False
        assert payload["trace"]["result_status"] in {
            "rejected_provider_error",
            "rejected_validation",
        }
        _assert_no_secret_markers(payload)

    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]


def test_manual_smoke_cli_stale_expected_version_rejects_before_opener(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [_FakeUrlopenResponse(body=json.dumps(_valid_local_keeper_response().raw_json))]
    )

    exit_code, payload, _, _ = _run_smoke(
        [
            "--allow-network",
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--base-url",
            "http://127.0.0.1:11434",
            "--expected-state-version",
            str(before_state["state_version"] + 1),
        ],
        client=client,
        opener=opener,
    )

    assert exit_code == 1
    assert payload["ok"] is False
    assert payload["validation"]["errors"][0]["code"] == "ai_stale_context"
    assert payload["trace"]["result_status"] == "rejected_stale_context"
    assert payload["trace"]["stale_context"] is True
    assert opener.requests == []
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    _assert_no_secret_markers(payload)


def test_manual_smoke_cli_does_not_change_production_http_local_disabled(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    supervised_response = client.post(
        f"/sessions/{session_id}/ai/supervised-step",
        json={"role": "keeper", "mode": "dry_run", "agent": "local"},
    )
    table_loop_response = client.post(
        f"/sessions/{session_id}/ai/supervised-table-turn",
        json={
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "keeper_agent": "local",
        },
    )

    assert supervised_response.status_code == 400
    assert supervised_response.json()["validation"]["errors"][0]["code"] == "ai_agent_provider_disabled"
    assert table_loop_response.status_code == 403
    assert table_loop_response.json()["detail"]["code"] == "ai_table_turn_api_disabled"
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    _assert_no_secret_markers(supervised_response.json())
    _assert_no_secret_markers(table_loop_response.json())


def test_manual_smoke_cli_has_no_sdk_api_key_or_env_auto_enable() -> None:
    source = inspect.getsource(local_provider_smoke) + inspect.getsource(ai_turn_loop_service)
    forbidden_snippets = (
        "import openai",
        "from openai",
        "import anthropic",
        "from anthropic",
        "api_key",
        "os.environ",
        "getenv(",
    )
    for snippet in forbidden_snippets:
        assert snippet not in source


def test_manual_smoke_runbook_matches_cli_guardrails() -> None:
    help_text = local_provider_smoke.build_parser().format_help()
    docs_text = Path("docs/ai_supervised_runtime.md").read_text(encoding="utf-8")

    for required_arg in (
        "--session-id",
        "--role",
        "--base-url",
        "--allow-network",
        "--actor-id",
        "--investigator-id",
        "--expected-state-version",
    ):
        assert required_arg in help_text
        assert required_arg in docs_text

    for required_guardrail in (
        "localhost-only",
        "dry-run only",
        "no production HTTP provider enablement",
        "agent=local",
        "no review item creation",
        "no human approve",
        "no table-loop start",
        "no resume",
    ):
        assert required_guardrail in docs_text

    assert "--enqueue" not in docs_text
    assert "--approve" not in docs_text
    assert "--table-loop" not in docs_text
    assert "--resume" not in docs_text


def test_commit_readiness_report_states_safety_boundaries() -> None:
    runtime_doc = Path("docs/ai_supervised_runtime.md")
    readiness_doc = Path("docs/ai_runtime_commit_readiness.md")

    assert runtime_doc.exists()
    assert readiness_doc.exists()

    docs_text = readiness_doc.read_text(encoding="utf-8")
    for required_phrase in (
        "Production provider is disabled",
        "Manual CLI is dry-run only",
        "This report is a commit-readiness audit",
        "It does not perform a git commit",
        "Current true blockers found by this audit: none",
        "Production HTTP `agent=local` is disabled",
    ):
        assert required_phrase in docs_text
