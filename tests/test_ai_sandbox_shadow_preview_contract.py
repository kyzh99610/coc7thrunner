from __future__ import annotations

from dataclasses import fields
from pathlib import Path

from coc_runner.application import ai_sandbox_shadow_preview_contract
from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    MAX_SHADOW_PREVIEW_ROUNDS,
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
    AiSandboxShadowPreviewPolicy,
    AiSandboxShadowPreviewRequest,
    AiSandboxShadowPreviewStopReason,
    AiSandboxShadowPreviewWarning,
)


def _keeper(**overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": "keeper",
        "display_name": "Keeper",
        "role": AiSandboxActorRole.KEEPER,
        "order": 1,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _player(actor_id: str = "investigator-1", **overrides: object) -> AiSandboxActorPlan:
    payload = {
        "actor_id": actor_id,
        "display_name": actor_id,
        "role": AiSandboxActorRole.PLAYER,
        "order": 2,
        "model_profile": "local-qwen36",
    }
    payload.update(overrides)
    return AiSandboxActorPlan.build(**payload)


def _request(**overrides: object) -> AiSandboxShadowPreviewRequest:
    payload = {
        "session_id": "session-shadow",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "actors": (_keeper(order=1), _player("investigator-1", order=2)),
        "max_rounds": 3,
        "round_memory_budget": 24,
        "drift_warning_acknowledged": True,
        "model_profile": "local-qwen36",
        "base_url": "http://127.0.0.1:11500",
        "output_artifact_dir": "build-artifacts/local-model-baseline/phase15g",
        "created_by": "developer",
    }
    payload.update(overrides)
    return AiSandboxShadowPreviewRequest.build(**payload)


def _memory(**overrides: object) -> AiSandboxShadowMemoryEntry:
    payload = {
        "entry_id": "shadow-memory-1",
        "round_index": 1,
        "actor_id": "investigator-1",
        "role": AiSandboxActorRole.PLAYER,
        "summary": "The investigator studies the old ledger in shadow memory.",
        "action_label": "inspect ledger",
        "visibility": AiSandboxShadowMemoryVisibility.PUBLIC,
        "source_proposal_fingerprint": "proposal-fp",
        "source_visible_summary_fingerprint": "summary-fp",
        "not_authoritative": True,
        "metadata": {"kind": "shadow_memory"},
    }
    payload.update(overrides)
    return AiSandboxShadowMemoryEntry.build(**payload)


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def test_valid_shadow_preview_request_validates() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(_request())

    assert result.is_valid is True
    assert result.policy_decision == "allow_contract"


def test_missing_session_id_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(_request(session_id=""))

    assert "missing_session_id" in _codes(result)


def test_negative_base_state_version_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(_request(base_state_version=-1))

    assert "invalid_base_state_version" in _codes(result)


def test_max_rounds_zero_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(_request(max_rounds=0))

    assert "invalid_max_rounds" in _codes(result)


def test_max_rounds_above_hard_cap_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(max_rounds=MAX_SHADOW_PREVIEW_ROUNDS + 1)
    )

    assert "max_rounds_exceeds_cap" in _codes(result)


def test_missing_drift_warning_acknowledgement_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(drift_warning_acknowledged=False)
    )

    assert "drift_warning_not_acknowledged" in _codes(result)


def test_missing_keeper_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(actors=(_player("investigator-1"),))
    )

    assert "missing_keeper" in _codes(result)


def test_no_players_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(actors=(_keeper(),))
    )

    assert "actor_missing" in _codes(result)


def test_too_many_players_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-2", order=3),
                _player("investigator-3", order=4),
                _player("investigator-4", order=5),
                _player("investigator-5", order=6),
            )
        )
    )

    assert "too_many_players" in _codes(result)


def test_duplicate_actor_ids_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(
            actors=(
                _keeper(order=1),
                _player("investigator-1", order=2),
                _player("investigator-1", order=3),
            )
        )
    )

    assert "duplicate_actor_id" in _codes(result)


def test_non_localhost_base_url_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(base_url="https://example.com/generate")
    )

    assert "invalid_base_url" in _codes(result)


def test_public_cloud_url_rejected() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_request(
        _request(base_url="https://api.openai.example/v1/chat/completions")
    )

    assert "invalid_base_url" in _codes(result)


def test_plan_has_exactly_max_rounds_rounds() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request(max_rounds=4))

    assert plan.can_start is True
    assert len(plan.rounds) == 4


def test_all_rounds_use_same_base_state_version() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request(base_state_version=7))

    assert {round_plan.base_state_version for round_plan in plan.rounds} == {7}


def test_plan_marks_not_authoritative_true() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request())

    assert plan.not_authoritative is True
    assert all(round_plan.not_authoritative for round_plan in plan.rounds)


def test_plan_marks_requires_human_review_true() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request())

    assert plan.requires_human_review is True
    assert all(round_plan.requires_human_review for round_plan in plan.rounds)


def test_plan_includes_synthetic_drift_warning() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request())

    assert "synthetic memory may drift" in plan.drift_warning_text
    assert AiSandboxShadowPreviewWarning.SYNTHETIC_MEMORY_MAY_DRIFT in plan.warnings


def test_normal_final_stop_reason_is_max_rounds_reached() -> None:
    plan = AiSandboxShadowPreviewPolicy().build_plan(_request(max_rounds=2))

    assert plan.rounds[-1].expected_stop_reason == (
        AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED
    )
    assert AiSandboxShadowPreviewStopReason.MAX_ROUNDS_REACHED in plan.stop_policy


def test_shadow_memory_entry_validates() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_memory_entry(_memory())

    assert result.is_valid is True


def test_memory_entry_rejects_not_authoritative_false() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_memory_entry(
        _memory(not_authoritative=False)
    )

    assert "authoritative_memory_forbidden" in _codes(result)


def test_public_memory_rejects_kp_only_marker() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_memory_entry(
        _memory(summary="KP_ONLY_HIDDEN_LEDGER_TRUTH")
    )

    assert "secret_marker_rejected" in _codes(result)


def test_memory_rejects_raw_context_model_and_provider_markers() -> None:
    result = AiSandboxShadowPreviewPolicy().validate_memory_entry(
        _memory(summary="raw_context raw_model_output raw_provider_envelope")
    )

    assert "raw_marker_rejected" in _codes(result)


def test_memory_entry_has_no_canonical_event_id_field() -> None:
    field_names = {field.name for field in fields(AiSandboxShadowMemoryEntry)}
    payload = _memory().to_payload()

    assert "canonical_event_id" not in field_names
    assert "canonical_event_id" not in payload


def test_repeated_action_loop_stop_reason_exists() -> None:
    values = {reason.value for reason in AiSandboxShadowPreviewStopReason}

    assert "repeated_action_loop" in values


def test_combat_or_san_required_stop_reason_exists() -> None:
    values = {reason.value for reason in AiSandboxShadowPreviewStopReason}

    assert "combat_or_san_required" in values


def test_shadow_memory_budget_exhausted_stop_reason_exists() -> None:
    values = {reason.value for reason in AiSandboxShadowPreviewStopReason}

    assert "shadow_memory_budget_exhausted" in values


def test_warning_vocabulary_contains_synthetic_memory_may_drift() -> None:
    values = {warning.value for warning in AiSandboxShadowPreviewWarning}

    assert "synthetic_memory_may_drift" in values


def test_validation_result_is_structured_and_deterministic() -> None:
    request = _request(session_id="", base_url="https://example.com")

    first = AiSandboxShadowPreviewPolicy().validate_request(request).to_payload()
    second = AiSandboxShadowPreviewPolicy().validate_request(request).to_payload()

    assert first == second
    assert first["is_valid"] is False
    assert first["policy_decision"] == "reject"
    assert first["errors"][0]["code"] == "missing_session_id"
    assert first["errors"][0]["severity"] == "error"


def test_contract_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_preview_contract.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_contract_module_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_shadow_preview_contract.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_contract_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_preview_contract.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
