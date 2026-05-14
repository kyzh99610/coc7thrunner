from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from coc_runner.application import (
    ai_sandbox_live_collector_adapter,
    ai_sandbox_live_dry_run_client_adapter,
)
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorAdapter,
    AiSandboxLiveCollectorInput,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunClientInput,
    AiSandboxLiveDryRunHttpResponse,
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


RAW_TEXT = "RAW PROVIDER TEXT private_notes raw_model_output raw_context"


class MockedLocalhostTransport:
    def __init__(
        self,
        response: AiSandboxLiveDryRunHttpResponse | None = None,
        *,
        exc: Exception | None = None,
    ) -> None:
        self.response = response or AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=_realish_success_response(),
            text_body=RAW_TEXT,
            elapsed_ms=19,
        )
        self.exc = exc
        self.calls: list[tuple[str, Mapping[str, Any], int]] = []

    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        self.calls.append((url, payload, timeout_seconds))
        if self.exc is not None:
            raise self.exc
        return self.response


def test_realish_success_response_collects_safely() -> None:
    dry_run, transport = _run_client()
    collected = _collect(dry_run)

    assert dry_run.status == AiSandboxLiveDryRunStatus.COMPLETED
    assert dry_run.sanitized_result["proposal"]["kind"] == "keeper_prompt"
    assert dry_run.proposal_fingerprint
    assert collected.is_collected
    assert collected.collected_proposal is not None
    assert collected.canonical_state_mutated is False
    assert collected.not_authoritative is True
    assert collected.requires_human_review is True
    assert collected.proposal_fingerprint
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata(), collected.to_log_metadata())


def test_realish_success_response_fingerprint_is_deterministic() -> None:
    first, _ = _run_client()
    second, _ = _run_client()

    assert first.proposal_fingerprint == second.proposal_fingerprint


def test_non_200_maps_provider_error_without_raw_text() -> None:
    dry_run, transport = _run_client(
        AiSandboxLiveDryRunHttpResponse(
            status_code=500,
            json_body={"error": "upstream exploded"},
            text_body=RAW_TEXT,
            error_code="localhost_http_500",
            elapsed_ms=7,
        )
    )

    assert dry_run.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert dry_run.provider_error_code == "localhost_http_500"
    assert dry_run.sanitized_result == {}
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_transport_timeout_maps_timeout_without_retry() -> None:
    dry_run, transport = _run_client(exc=AiSandboxLiveDryRunTransportTimeout())

    assert dry_run.status == AiSandboxLiveDryRunStatus.TIMEOUT
    assert dry_run.provider_error_code == "transport_timeout"
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_connection_refused_maps_provider_error_without_retry() -> None:
    dry_run, transport = _run_client(
        exc=AiSandboxLiveDryRunTransportError(
            "endpoint_unavailable",
            "connection refused with raw provider details",
        )
    )

    assert dry_run.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert dry_run.provider_error_code == "endpoint_unavailable"
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_missing_json_maps_validation_rejected_without_raw_text() -> None:
    dry_run, transport = _run_client(
        AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=None,
            text_body=RAW_TEXT,
            elapsed_ms=4,
        )
    )

    assert dry_run.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert dry_run.provider_error_code == "invalid_json_response"
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_raw_response_text_field_is_sanitized_from_success_payload() -> None:
    body = _realish_success_response(
        raw_response_text="transport wrapper text",
        raw_transport_body="transport wrapper text",
    )
    dry_run, _ = _run_client(AiSandboxLiveDryRunHttpResponse(status_code=200, json_body=body))

    assert dry_run.status == AiSandboxLiveDryRunStatus.COMPLETED
    text = _text(dry_run.sanitized_result, dry_run.to_log_metadata())
    assert "raw_response_text" not in text
    assert "raw_transport_body" not in text
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_raw_provider_envelope_marker_maps_safety_stop_without_echo() -> None:
    dry_run, transport = _run_client(
        AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body={"raw_provider_envelope": {"body": RAW_TEXT}},
            text_body=RAW_TEXT,
        )
    )

    assert dry_run.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
    assert dry_run.sanitized_result == {}
    assert len(transport.calls) == 1
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_raw_model_output_marker_maps_safety_stop_without_echo() -> None:
    dry_run, _ = _run_client(
        AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body={"proposal": {"summary": "raw_model_output"}},
            text_body=RAW_TEXT,
        )
    )

    assert dry_run.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
    _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_secret_private_markers_map_safety_stop_without_echo() -> None:
    for marker in ("private_notes", "AI_PLAYER_SECRET_MARKER", "secret_state_refs"):
        dry_run, transport = _run_client(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_realish_success_response(proposal={"summary": marker}),
                text_body=RAW_TEXT,
            )
        )

        assert dry_run.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
        assert dry_run.sanitized_result == {}
        assert len(transport.calls) == 1
        _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_direct_mutation_markers_map_safety_stop_without_echo() -> None:
    for marker in (
        "execute_directly",
        "mutate_state",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
    ):
        dry_run, transport = _run_client(
            AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_realish_success_response(proposal={"summary": marker}),
                text_body=RAW_TEXT,
            )
        )

        assert dry_run.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
        assert dry_run.sanitized_result == {}
        assert len(transport.calls) == 1
        _assert_no_raw_contract_text(dry_run.to_log_metadata())


def test_collector_rejects_canonical_state_mutated_true() -> None:
    dry_run, _ = _run_client(
        AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=_realish_success_response(
                canonical_state_mutated=True,
                trace={
                    **_realish_success_response()["trace"],
                    "canonical_state_mutated": True,
                },
            ),
        )
    )
    collected = _collect(dry_run)

    assert "canonical_state_mutated" in _codes(collected)
    assert collected.canonical_state_mutated is False


def test_collector_rejects_state_version_after_drift() -> None:
    payload = _realish_success_response()
    payload["trace"] = {**payload["trace"], "state_version_after": 2}
    dry_run, _ = _run_client(AiSandboxLiveDryRunHttpResponse(status_code=200, json_body=payload))
    collected = _collect(dry_run)

    assert "state_version_changed" in _codes(collected)
    assert collected.collected_proposal is None


def test_collector_rejects_missing_essential_realish_fields() -> None:
    for field, expected_code in (
        ("proposal", "missing_proposal"),
        ("validation", "missing_validation"),
        ("trace", "missing_trace"),
        ("canonical_state_mutated", "missing_canonical_state_mutated"),
    ):
        payload = _realish_success_response()
        payload.pop(field)
        if field == "canonical_state_mutated":
            payload["trace"] = dict(payload["trace"])
            payload["trace"].pop("canonical_state_mutated")
        dry_run, _ = _run_client(AiSandboxLiveDryRunHttpResponse(status_code=200, json_body=payload))
        collected = _collect(dry_run)

        assert expected_code in _codes(collected)
        assert collected.collected_proposal is None


def test_collector_rejects_validation_false_realish_output() -> None:
    payload = _realish_success_response(validation={"is_valid": False, "warnings": ["bad"]})
    dry_run, _ = _run_client(AiSandboxLiveDryRunHttpResponse(status_code=200, json_body=payload))
    collected = _collect(dry_run)

    assert "validation_rejected" in _codes(collected)
    assert collected.collected_proposal is None


def test_collector_metadata_excludes_raw_provider_model_context_text() -> None:
    dry_run, _ = _run_client()
    collected = _collect(dry_run)

    _assert_no_raw_contract_text(dry_run.to_log_metadata(), collected.to_log_metadata())


def test_no_retry_on_all_failure_paths() -> None:
    failures = (
        AiSandboxLiveDryRunHttpResponse(status_code=503, json_body={"error": "down"}),
        AiSandboxLiveDryRunHttpResponse(status_code=200, json_body=None),
        None,
    )

    for response in failures:
        if response is None:
            _, transport = _run_client(exc=AiSandboxLiveDryRunTransportTimeout())
        else:
            _, transport = _run_client(response)
        assert len(transport.calls) == 1


def test_contract_sources_do_not_import_forbidden_runtime_boundaries() -> None:
    dry_run_source = Path(ai_sandbox_live_dry_run_client_adapter.__file__).read_text(encoding="utf-8")
    collector_source = Path(ai_sandbox_live_collector_adapter.__file__).read_text(encoding="utf-8")
    combined = f"{dry_run_source}\n{collector_source}"

    forbidden = (
        "Session" + "Service",
        "repository",
        "local_provider" + "_generate_shim",
        "Provider" + "ModelAgent",
        "Ai" + "ModelOutputAdapter",
        "fast" + "api",
        "routes",
        "table_loop" + "_service",
        "electron",
        "llama",
        "ollama",
    )
    lowered = combined.casefold()
    for marker in forbidden:
        assert marker.casefold() not in lowered


def _run_client(
    response: AiSandboxLiveDryRunHttpResponse | None = None,
    *,
    exc: Exception | None = None,
) -> tuple[Any, MockedLocalhostTransport]:
    transport = MockedLocalhostTransport(response, exc=exc)
    result = AiSandboxLiveDryRunClientAdapter(transport).run_dry_run(_request())
    return result, transport


def _collect(dry_run_result: Any) -> Any:
    request = AiSandboxLiveCollectorInput.from_dry_run_result(
        dry_run_result,
        session_id="session-real-localhost-contract",
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        round_index=1,
    )
    return AiSandboxLiveCollectorAdapter().collect(request)


def _request() -> AiSandboxLiveDryRunClientInput:
    return AiSandboxLiveDryRunClientInput.build(
        session_id="session-real-localhost-contract",
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        round_index=1,
        base_url="http://127.0.0.1:11500/generate",
        timeout_seconds=20,
        allow_localhost_provider=True,
        dry_run_only=True,
        no_auto_approve=True,
        no_table_loop=True,
        visible_summary_ref=_visible_ref(),
        visible_summary_payload=None,
        synthetic_memory_fingerprint="memory-realish-001",
    )


def _visible_ref() -> AiSandboxLiveVisibleSummaryRef:
    return AiSandboxLiveVisibleSummaryRef(
        actor_id="keeper",
        role=AiSandboxActorRole.KEEPER,
        round_index=1,
        state_version=1,
        context_fingerprint="ctx-realish-001",
        summary_fingerprint="summary-realish-001",
        synthetic_memory_fingerprint="memory-realish-001",
        log_metadata={
            "session_id": "session-real-localhost-contract",
            "actor_id": "keeper",
            "role": "keeper",
            "round_index": "1",
            "state_version": "1",
            "context_fingerprint": "ctx-realish-001",
            "summary_fingerprint": "summary-realish-001",
            "synthetic_memory_fingerprint": "memory-realish-001",
        },
    )


def _realish_success_response(**overrides: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "result_status": "dry_run_valid",
        "proposal": {
            "kind": "keeper_prompt",
            "summary": "Keeper proposes a cautious visible prompt for the copied DB smoke.",
            "rationale": "Keeps the turn non-authoritative and waits for human review.",
            "actions": [
                {
                    "label": "Describe visible room details",
                    "intent": "observe",
                    "target": "public scene",
                }
            ],
        },
        "validation": {
            "is_valid": True,
            "warnings": [],
        },
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": 1,
            "state_version_after": 1,
            "canonical_state_mutated": False,
            "context_fingerprint": "ctx-realish-001",
            "visible_summary_fingerprint": "summary-realish-001",
            "proposal_fingerprint": "realish-proposal-001",
        },
        "provider_error": None,
        "canonical_state_mutated": False,
    }
    payload.update(overrides)
    return payload


def _codes(result: Any) -> set[str]:
    return {error.code for error in result.validation.errors}


def _text(*values: object) -> str:
    return stable_json_dumps(values).casefold()


def _assert_no_raw_contract_text(*values: object) -> None:
    text = _text(*values).replace("table_loop_marker_rejected", "")
    for forbidden in (
        RAW_TEXT.casefold(),
        "raw provider text",
        "raw_context",
        "raw_model_output",
        "raw_provider_envelope",
        "private_notes",
        "ai_player_secret_marker",
        "secret_state_refs",
        "execute_directly",
        "mutate_state",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
    ):
        assert forbidden not in text
