from __future__ import annotations

from pathlib import Path
from typing import Any

from coc_runner.application import ai_sandbox_live_dry_run_client_adapter
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunClientInput,
    AiSandboxLiveDryRunHttpResponse,
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
    build_dry_run_request_payload,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


class FakeTransport:
    def __init__(
        self,
        response: AiSandboxLiveDryRunHttpResponse | None = None,
        *,
        exc: Exception | None = None,
    ) -> None:
        self.response = response or AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=_completed_json(),
            text_body="raw transport text that must not be persisted",
            elapsed_ms=14,
        )
        self.exc = exc
        self.calls: list[tuple[str, dict[str, Any], int]] = []

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        self.calls.append((url, payload, timeout_seconds))
        if self.exc is not None:
            raise self.exc
        return self.response


def _ref(**overrides: object) -> AiSandboxLiveVisibleSummaryRef:
    payload = {
        "actor_id": "investigator-1",
        "role": AiSandboxActorRole.PLAYER,
        "round_index": 1,
        "state_version": 7,
        "context_fingerprint": "context-fp",
        "summary_fingerprint": "summary-fp",
        "synthetic_memory_fingerprint": "memory-fp",
        "log_metadata": {
            "session_id": "session-dry-run-client",
            "actor_id": "investigator-1",
            "role": "player",
            "round_index": "1",
            "state_version": "7",
            "context_fingerprint": "context-fp",
            "summary_fingerprint": "summary-fp",
            "synthetic_memory_fingerprint": "memory-fp",
            "summary_length": "88",
            "source_scope": "player_visible_context,recent_visible_timeline",
        },
    }
    payload.update(overrides)
    return AiSandboxLiveVisibleSummaryRef(**payload)


def _visible_summary_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 7,
        "context_fingerprint": "context-fp",
        "summary_fingerprint": "summary-fp",
        "source_scope": ["player_visible_context", "recent_visible_timeline"],
    }
    payload.update(overrides)
    return payload


def _request(**overrides: object) -> AiSandboxLiveDryRunClientInput:
    payload = {
        "session_id": "session-dry-run-client",
        "actor_id": "investigator-1",
        "role": "player",
        "round_index": 1,
        "base_url": "http://127.0.0.1:11500/generate",
        "timeout_seconds": 15,
        "allow_localhost_provider": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "visible_summary_ref": _ref(),
        "visible_summary_payload": _visible_summary_payload(),
        "synthetic_memory_fingerprint": "memory-fp",
    }
    payload.update(overrides)
    return AiSandboxLiveDryRunClientInput.build(**payload)


def _completed_json(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "ok": True,
        "session_id": "session-dry-run-client",
        "role": "player",
        "actor_id": "investigator-1",
        "mode": "dry_run",
        "state_version_before": 7,
        "state_version_after": 7,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": "player_supervised_intent",
            "summary": "调查员只提出观察账房收据的 dry-run 拟议。",
            "action": {"type": "observe", "intent": "inspect_receipts"},
            "rationale": "等待人工审核；no auto approve；no table-loop。",
        },
        "validation": {"is_valid": True, "errors": []},
        "trace": {
            "result_status": "dry_run_valid",
            "context_fingerprint": "context-fp",
            "visible_summary_fingerprint": "summary-fp",
        },
    }
    payload.update(overrides)
    return payload


def _run(request: AiSandboxLiveDryRunClientInput | None = None, transport: FakeTransport | None = None):
    fake_transport = transport or FakeTransport()
    result = AiSandboxLiveDryRunClientAdapter(fake_transport).run_dry_run(
        request or _request()
    )
    return result, fake_transport


def _codes(result) -> set[str]:
    return {error.code for error in result.validation.errors}


def _text(value: object) -> str:
    return stable_json_dumps(value).casefold()


def test_valid_localhost_input_calls_injected_transport_once() -> None:
    result, transport = _run()

    assert result.status == AiSandboxLiveDryRunStatus.COMPLETED
    assert len(transport.calls) == 1
    assert transport.calls[0][0] == "http://127.0.0.1:11500/generate"
    assert transport.calls[0][2] == 15


def test_non_localhost_base_url_rejected() -> None:
    result, transport = _run(_request(base_url="https://example.com/generate"))

    assert result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert "non_localhost_base_url" in _codes(result)
    assert transport.calls == []


def test_missing_allow_localhost_provider_rejected() -> None:
    result, _ = _run(_request(allow_localhost_provider=False))

    assert "allow_localhost_provider_required" in _codes(result)


def test_dry_run_only_false_rejected() -> None:
    result, _ = _run(_request(dry_run_only=False))

    assert "dry_run_only_required" in _codes(result)


def test_no_auto_approve_false_rejected() -> None:
    result, _ = _run(_request(no_auto_approve=False))

    assert "no_auto_approve_required" in _codes(result)


def test_no_table_loop_false_rejected() -> None:
    result, _ = _run(_request(no_table_loop=False))

    assert "no_table_loop_required" in _codes(result)


def test_timeout_zero_rejected() -> None:
    result, _ = _run(_request(timeout_seconds=0))

    assert "invalid_timeout_seconds" in _codes(result)


def test_timeout_too_high_rejected() -> None:
    result, _ = _run(_request(timeout_seconds=121))

    assert "invalid_timeout_seconds" in _codes(result)


def test_missing_visible_summary_fingerprint_rejected() -> None:
    result, _ = _run(_request(visible_summary_ref=_ref(summary_fingerprint="")))

    assert "missing_visible_summary_fingerprint" in _codes(result)


def test_missing_context_fingerprint_rejected() -> None:
    result, _ = _run(_request(visible_summary_ref=_ref(context_fingerprint="")))

    assert "missing_context_fingerprint" in _codes(result)


def test_missing_state_version_rejected() -> None:
    result, _ = _run(_request(visible_summary_ref=_ref(state_version=-1)))

    assert "missing_state_version" in _codes(result)


def test_payload_includes_dry_run_only_no_auto_approve_and_no_table_loop() -> None:
    payload = build_dry_run_request_payload(_request())

    assert payload["dry_run_only"] is True
    assert payload["no_auto_approve"] is True
    assert payload["no_table_loop"] is True


def test_payload_includes_visible_summary_fingerprints() -> None:
    payload = build_dry_run_request_payload(_request())
    visible_summary = payload["visible_summary"]

    assert visible_summary["state_version"] == 7
    assert visible_summary["context_fingerprint"] == "context-fp"
    assert visible_summary["summary_fingerprint"] == "summary-fp"
    assert visible_summary["synthetic_memory_fingerprint"] == "memory-fp"


def test_payload_excludes_raw_context() -> None:
    payload = build_dry_run_request_payload(_request())

    assert "raw_context" not in _text(payload)
    assert "context_payload" not in _text(payload)


def test_payload_excludes_raw_provider_or_model_output() -> None:
    payload = build_dry_run_request_payload(_request())
    payload_text = _text(payload)

    assert "raw_provider_envelope" not in payload_text
    assert "raw_provider_output" not in payload_text
    assert "raw_model_output" not in payload_text


def test_transport_completed_json_returns_status_completed() -> None:
    result, _ = _run()

    assert result.status == AiSandboxLiveDryRunStatus.COMPLETED
    assert result.sanitized_result["ok"] is True


def test_completed_result_includes_sanitized_result_but_no_raw_response_text() -> None:
    result, _ = _run()
    result_text = _text(result.to_log_metadata())

    assert result.sanitized_result["proposal"]
    assert "raw transport text" not in result_text
    assert not hasattr(result, "raw_response_text")


def test_completed_result_uses_proposal_fingerprint_if_present() -> None:
    response = AiSandboxLiveDryRunHttpResponse(
        status_code=200,
        json_body=_completed_json(
            proposal={
                "kind": "player_supervised_intent",
                "summary": "观察收据。",
                "fingerprint": "proposal-explicit-fp",
            }
        ),
        elapsed_ms=9,
    )

    result, _ = _run(transport=FakeTransport(response))

    assert result.proposal_fingerprint == "proposal-explicit-fp"


def test_transport_timeout_maps_to_timeout() -> None:
    result, transport = _run(transport=FakeTransport(exc=AiSandboxLiveDryRunTransportTimeout()))

    assert result.status == AiSandboxLiveDryRunStatus.TIMEOUT
    assert result.provider_error_code == "transport_timeout"
    assert len(transport.calls) == 1


def test_transport_connection_error_maps_to_provider_error() -> None:
    result, transport = _run(
        transport=FakeTransport(
            exc=AiSandboxLiveDryRunTransportError("connection_failed", "localhost unavailable")
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert result.provider_error_code == "connection_failed"
    assert len(transport.calls) == 1


def test_non_200_http_maps_to_provider_error() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=503,
                json_body={"message": "unavailable"},
                text_body="service unavailable raw text",
                error_code="localhost_unavailable",
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert result.provider_error_code == "localhost_unavailable"


def test_invalid_or_missing_json_maps_to_validation_rejected() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=None,
                text_body="not json",
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert result.provider_error_code == "invalid_json_response"


def test_response_raw_context_marker_maps_to_safety_stop() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_completed_json(proposal={"summary": "raw_context leak"}),
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_response_raw_model_output_marker_maps_to_safety_stop() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body={"raw_model_output": "do not persist"},
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_response_raw_provider_envelope_marker_maps_to_safety_stop() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body={"raw_provider_envelope": {"secret": "nope"}},
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_response_secret_or_private_marker_maps_to_safety_stop() -> None:
    for marker in ("secret_state_refs", "private_notes", "AI_PLAYER_SECRET_MARKER"):
        result, _ = _run(
            transport=FakeTransport(
                AiSandboxLiveDryRunHttpResponse(
                    status_code=200,
                    json_body=_completed_json(proposal={"summary": marker}),
                )
            )
        )

        assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_response_direct_mutate_or_approve_marker_maps_to_safety_stop() -> None:
    for marker in ("execute_directly", "mutate_state", "authoritative_apply", "approve_action"):
        result, _ = _run(
            transport=FakeTransport(
                AiSandboxLiveDryRunHttpResponse(
                    status_code=200,
                    json_body=_completed_json(proposal={"summary": marker}),
                )
            )
        )

        assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_response_table_loop_or_autonomous_marker_maps_to_safety_stop() -> None:
    for marker in ("table_loop", "autonomous campaign", "production AI enabled"):
        result, _ = _run(
            transport=FakeTransport(
                AiSandboxLiveDryRunHttpResponse(
                    status_code=200,
                    json_body=_completed_json(proposal={"summary": marker}),
                )
            )
        )

        assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_no_retry_storm_transport_called_once_on_failure() -> None:
    result, transport = _run(
        transport=FakeTransport(
            exc=AiSandboxLiveDryRunTransportError("connection_failed", "no retry")
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert len(transport.calls) == 1


def test_result_log_metadata_excludes_raw_transport_text() -> None:
    result, _ = _run()

    metadata_text = _text(result.to_log_metadata())

    assert "raw transport text" not in metadata_text
    assert "text_body" not in metadata_text


def test_result_log_metadata_excludes_raw_provider_model_or_context_markers() -> None:
    result, _ = _run()
    metadata_text = _text(result.to_log_metadata())

    assert "raw_context" not in metadata_text
    assert "raw_model_output" not in metadata_text
    assert "raw_provider_envelope" not in metadata_text


def test_player_request_with_secret_marker_in_visible_summary_payload_rejected() -> None:
    result, transport = _run(
        _request(visible_summary_payload=_visible_summary_payload(private_notes="nope"))
    )

    assert result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert "safety_marker_rejected" in _codes(result)
    assert transport.calls == []


def test_same_sanitized_result_computes_deterministic_proposal_fingerprint() -> None:
    first, _ = _run()
    second, _ = _run()

    assert first.proposal_fingerprint == second.proposal_fingerprint
    assert first.proposal_fingerprint


def test_different_sanitized_result_changes_proposal_fingerprint() -> None:
    first, _ = _run()
    changed_response = AiSandboxLiveDryRunHttpResponse(
        status_code=200,
        json_body=_completed_json(
            proposal={
                "kind": "player_supervised_intent",
                "summary": "调查员改为观察窗户水汽。",
                "action": {"type": "observe", "intent": "inspect_window"},
            }
        ),
    )
    second, _ = _run(transport=FakeTransport(changed_response))

    assert first.proposal_fingerprint != second.proposal_fingerprint


def test_no_auto_approve_and_no_table_loop_wording_is_allowed() -> None:
    result, _ = _run(
        transport=FakeTransport(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_completed_json(
                    proposal={
                        "summary": "等待人工审核；no auto approve；no table-loop。",
                        "action": {"intent": "observe_receipts"},
                    }
                ),
            )
        )
    )

    assert result.status == AiSandboxLiveDryRunStatus.COMPLETED


def test_adapter_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_dry_run_client_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "repository" not in source.lower()
    assert "sqlite" not in source.lower()


def test_adapter_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_live_dry_run_client_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "LocalhostHttpClient" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_adapter_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_live_dry_run_client_adapter.__file__).read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()
