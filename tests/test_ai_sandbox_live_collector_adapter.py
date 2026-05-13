from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from coc_runner.application import ai_sandbox_live_collector_adapter
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorAdapter,
    AiSandboxLiveCollectorInput,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveDryRunStatus,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


def _sanitized_result(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "result_status": "dry_run_valid",
        "state_version_before": 2,
        "state_version_after": 2,
        "canonical_state_mutated": False,
        "proposal": {
            "kind": "player_supervised_intent",
            "summary": "调查员检查旅店账房里公开可见的旧账册。",
            "action_label": "inspect_visible_ledger",
            "rationale": "只基于玩家可见信息，等待 Keeper 人工审核。",
        },
        "validation": {
            "is_valid": True,
            "warnings": ["no_auto_approve boundary preserved"],
        },
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": 2,
            "state_version_after": 2,
            "context_fingerprint": "context-fp",
            "visible_summary_fingerprint": "summary-fp",
        },
        "provider_error": None,
    }
    payload.update(overrides)
    return payload


def _input(**overrides: object) -> AiSandboxLiveCollectorInput:
    values: dict[str, object] = {
        "session_id": "session-live-collector",
        "actor_id": "ai-investigator-1",
        "role": AiSandboxActorRole.PLAYER,
        "round_index": 1,
        "dry_run_status": AiSandboxLiveDryRunStatus.COMPLETED,
        "sanitized_result": _sanitized_result(),
        "state_version": 2,
        "context_fingerprint": "context-fp",
        "summary_fingerprint": "summary-fp",
        "synthetic_memory_fingerprint": "memory-fp",
        "elapsed_ms": 37,
    }
    values.update(overrides)
    return AiSandboxLiveCollectorInput.build(**values)  # type: ignore[arg-type]


def _collect(request: AiSandboxLiveCollectorInput | None = None):
    return AiSandboxLiveCollectorAdapter().collect(request or _input())


def _violation_codes(result) -> set[str]:
    return {error.code for error in result.validation.errors}


def test_valid_keeper_sanitized_dry_run_result_collects_proposal() -> None:
    payload = _sanitized_result(
        proposal={
            "kind": "keeper_supervised_turn_hint",
            "summary": "Keeper 准备公开账房可见线索，等待人工审核。",
            "action_label": "present_visible_clue",
            "rationale": "不写 canonical state。",
        }
    )
    result = _collect(
        _input(
            actor_id="keeper",
            role=AiSandboxActorRole.KEEPER,
            sanitized_result=payload,
        )
    )

    assert result.is_collected
    assert result.collected_proposal is not None
    assert result.collected_proposal.role == AiSandboxActorRole.KEEPER
    assert result.collected_proposal.action_label == "present_visible_clue"


def test_valid_player_sanitized_dry_run_result_collects_proposal() -> None:
    result = _collect()

    assert result.is_collected
    assert result.collected_proposal is not None
    assert result.collected_proposal.role == AiSandboxActorRole.PLAYER
    assert result.collected_proposal.action_label == "inspect_visible_ledger"


def test_result_includes_proposal_and_context_fingerprints() -> None:
    result = _collect()

    assert result.proposal_fingerprint
    assert result.state_version == 2
    assert result.context_fingerprint == "context-fp"
    assert result.summary_fingerprint == "summary-fp"
    assert result.synthetic_memory_fingerprint == "memory-fp"


def test_result_preserves_non_authoritative_review_flags() -> None:
    result = _collect()

    assert result.canonical_state_mutated is False
    assert result.not_authoritative is True
    assert result.requires_human_review is True


def test_missing_session_id_rejected() -> None:
    result = _collect(_input(session_id=""))

    assert "missing_session_id" in _violation_codes(result)


def test_missing_actor_id_rejected() -> None:
    result = _collect(_input(actor_id=""))

    assert "missing_actor_id" in _violation_codes(result)


def test_invalid_role_rejected() -> None:
    result = _collect(_input(role="npc"))

    assert "invalid_role" in _violation_codes(result)


def test_round_index_zero_rejected() -> None:
    result = _collect(_input(round_index=0))

    assert "invalid_round_index" in _violation_codes(result)


def test_missing_context_fingerprint_rejected() -> None:
    result = _collect(_input(context_fingerprint=None))

    assert "missing_context_fingerprint" in _violation_codes(result)


def test_missing_summary_fingerprint_rejected() -> None:
    result = _collect(_input(summary_fingerprint=None))

    assert "missing_visible_summary_fingerprint" in _violation_codes(result)


def test_missing_synthetic_memory_fingerprint_rejected() -> None:
    result = _collect(_input(synthetic_memory_fingerprint=None))

    assert "missing_synthetic_memory_fingerprint" in _violation_codes(result)


def test_provider_error_status_rejected() -> None:
    result = _collect(_input(dry_run_status=AiSandboxLiveDryRunStatus.PROVIDER_ERROR))

    assert result.status == AiSandboxLiveDryRunStatus.PROVIDER_ERROR
    assert "provider_error" in _violation_codes(result)


def test_timeout_status_rejected() -> None:
    result = _collect(_input(dry_run_status=AiSandboxLiveDryRunStatus.TIMEOUT))

    assert result.status == AiSandboxLiveDryRunStatus.TIMEOUT
    assert "timeout" in _violation_codes(result)


def test_validation_rejected_status_rejected() -> None:
    result = _collect(_input(dry_run_status=AiSandboxLiveDryRunStatus.VALIDATION_REJECTED))

    assert result.status == AiSandboxLiveDryRunStatus.VALIDATION_REJECTED
    assert "validation_rejected" in _violation_codes(result)


def test_safety_stop_status_rejected_safely() -> None:
    result = _collect(_input(dry_run_status=AiSandboxLiveDryRunStatus.SAFETY_STOP))

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
    assert "safety_stop" in _violation_codes(result)
    assert result.collected_proposal is None


def test_canonical_state_mutated_true_rejected() -> None:
    result = _collect(
        _input(sanitized_result=_sanitized_result(canonical_state_mutated=True))
    )

    assert "canonical_state_mutated" in _violation_codes(result)
    assert result.canonical_state_mutated is False


def test_state_version_after_changed_rejected() -> None:
    result = _collect(
        _input(sanitized_result=_sanitized_result(state_version_after=3))
    )

    assert "state_version_changed" in _violation_codes(result)


def test_raw_context_marker_rejected() -> None:
    result = _collect(
        _input(sanitized_result=_sanitized_result(proposal={"summary": "raw_context"}))
    )

    assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP
    assert "safety_marker_rejected" in _violation_codes(result)


def test_raw_model_output_marker_rejected() -> None:
    result = _collect(
        _input(sanitized_result=_sanitized_result(proposal={"summary": "raw_model_output"}))
    )

    assert "safety_marker_rejected" in _violation_codes(result)


def test_raw_provider_envelope_marker_rejected() -> None:
    result = _collect(
        _input(
            sanitized_result=_sanitized_result(
                proposal={"summary": "raw_provider_envelope"}
            )
        )
    )

    assert "safety_marker_rejected" in _violation_codes(result)


def test_secret_private_marker_rejected() -> None:
    for marker in ("secret_state_refs", "private_notes", "AI_PLAYER_SECRET_MARKER"):
        result = _collect(
            _input(sanitized_result=_sanitized_result(proposal={"summary": marker}))
        )

        assert "safety_marker_rejected" in _violation_codes(result)


def test_direct_mutate_approve_marker_rejected() -> None:
    for marker in ("execute_directly", "mutate_state", "approve_action"):
        result = _collect(
            _input(sanitized_result=_sanitized_result(proposal={"summary": marker}))
        )

        assert "direct_mutation_marker_rejected" in _violation_codes(result)


def test_table_loop_autonomous_marker_rejected() -> None:
    for marker in ("table_loop", "autonomous campaign", "production AI enabled"):
        result = _collect(
            _input(sanitized_result=_sanitized_result(proposal={"summary": marker}))
        )

        assert result.status == AiSandboxLiveDryRunStatus.SAFETY_STOP


def test_no_auto_approve_wording_allowed() -> None:
    result = _collect(
        _input(
            sanitized_result=_sanitized_result(
                proposal={
                    "kind": "player_supervised_intent",
                    "summary": "no_auto_approve and no table-loop boundaries preserved",
                    "action_label": "observe",
                }
            )
        )
    )

    assert result.is_collected


def test_proposal_fingerprint_deterministic_for_same_input() -> None:
    first = _collect()
    second = _collect()

    assert first.proposal_fingerprint == second.proposal_fingerprint


def test_proposal_fingerprint_changes_when_summary_changes() -> None:
    first = _collect()
    changed = _collect(
        _input(
            sanitized_result=_sanitized_result(
                proposal={
                    "kind": "player_supervised_intent",
                    "summary": "调查员改为观察柜台后的泥脚印。",
                    "action_label": "observe_muddy_tracks",
                }
            )
        )
    )

    assert first.proposal_fingerprint != changed.proposal_fingerprint


def test_missing_optional_rationale_does_not_crash() -> None:
    result = _collect(
        _input(
            sanitized_result=_sanitized_result(
                proposal={
                    "kind": "player_supervised_intent",
                    "summary": "调查员检查公开账册。",
                    "action_label": "inspect_visible_ledger",
                }
            )
        )
    )

    assert result.is_collected
    assert result.collected_proposal is not None
    assert result.collected_proposal.rationale_summary == ""


def test_log_metadata_excludes_raw_provider_model_context_text() -> None:
    result = _collect()
    metadata = str(result.to_log_metadata())

    assert "raw_provider_envelope" not in metadata
    assert "raw_model_output" not in metadata
    assert "raw_context" not in metadata
    assert "调查员检查旅店账房" not in metadata


def test_log_metadata_excludes_secret_private_markers() -> None:
    result = _collect()
    metadata = str(result.to_log_metadata())

    assert "AI_PLAYER_SECRET_MARKER" not in metadata
    assert "private_notes" not in metadata
    assert "secret_state_refs" not in metadata


def test_player_output_with_keeper_only_marker_rejected() -> None:
    result = _collect(
        _input(
            sanitized_result=_sanitized_result(
                proposal={"summary": "keeper_operator_turn_snapshot"}
            )
        )
    )

    assert "safety_marker_rejected" in _violation_codes(result)


def test_input_can_be_built_from_dry_run_client_result() -> None:
    from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
        AiSandboxLiveDryRunClientResult,
        AiSandboxLiveDryRunClientValidationResult,
    )

    client_result = AiSandboxLiveDryRunClientResult(
        status=AiSandboxLiveDryRunStatus.COMPLETED,
        sanitized_result=_sanitized_result(),
        validation=AiSandboxLiveDryRunClientValidationResult(
            is_valid=True,
            errors=(),
            policy_decision="allow",
        ),
        state_version=2,
        context_fingerprint="context-fp",
        summary_fingerprint="summary-fp",
        synthetic_memory_fingerprint="memory-fp",
    )
    request = AiSandboxLiveCollectorInput.from_dry_run_result(
        client_result,
        session_id="session-live-collector",
        actor_id="ai-investigator-1",
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
    )

    assert _collect(request).is_collected


def test_db_count_delta_rejected_as_mutation() -> None:
    result = _collect(_input(sanitized_result=_sanitized_result(draft_count_delta=1)))

    assert "db_count_changed" in _violation_codes(result)


def test_adapter_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_collector_adapter.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_adapter_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_live_collector_adapter.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_adapter_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_live_collector_adapter.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()


def test_existing_collector_module_still_available() -> None:
    source = Path(ai_sandbox_live_collector_adapter.__file__).read_text(encoding="utf-8")

    assert "AiSandboxDryRunCollector" in source
