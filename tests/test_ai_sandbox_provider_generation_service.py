from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedPartyPolicy,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedScenarioPolicy,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    AiSandboxProviderGenerationProviderResult,
    AiSandboxProviderGenerationRequest,
    AiSandboxProviderGenerationResult,
    AiSandboxProviderGenerationService,
)


class ScriptedGenerationPort:
    def __init__(
        self,
        *,
        scenario_status: str = "ok",
        party_status: str = "ok",
        scenario_payload: dict[str, Any] | None = None,
        party_payload: dict[str, Any] | None = None,
        scenario_raw_body: str | None = "scenario-raw-body-not-persisted",
        party_raw_body: str | None = "party-raw-body-not-persisted",
    ) -> None:
        self.scenario_status = scenario_status
        self.party_status = party_status
        self.scenario_payload = scenario_payload or {}
        self.party_payload = party_payload or {}
        self.scenario_raw_body = scenario_raw_body
        self.party_raw_body = party_raw_body
        self.calls: list[str] = []

    def generate_scenario(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("scenario")
        return AiSandboxProviderGenerationProviderResult.build(
            status=self.scenario_status,
            safe_payload=self.scenario_payload,
            raw_provider_body=self.scenario_raw_body,
        )

    def generate_party(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("party")
        return AiSandboxProviderGenerationProviderResult.build(
            status=self.party_status,
            safe_payload=self.party_payload,
            raw_provider_body=self.party_raw_body,
        )


def test_generates_scenario_and_party_for_two_players() -> None:
    result = _generate(players=2)

    assert result.validation.is_valid is True
    assert result.scenario_artifact is not None
    assert result.party_artifact is not None
    assert len(result.party_artifact.investigator_profiles) == 2


def test_generates_scenario_and_party_for_four_players() -> None:
    result = _generate(players=4)

    assert result.validation.is_valid is True
    assert result.party_artifact is not None
    assert len(result.party_artifact.investigator_profiles) == 4


def test_party_payload_player_count_cannot_override_requested_count() -> None:
    result = _generate(
        players=3,
        port=ScriptedGenerationPort(party_payload={"players": 2}),
    )

    assert result.validation.is_valid is True
    assert result.party_artifact is not None
    assert len(result.party_artifact.investigator_profiles) == 3
    assert result.party_artifact.party_id.endswith("-3pl")
    assert result.run_plan is not None
    assert [actor.actor_id for actor in result.run_plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
    ]


@pytest.mark.parametrize("players", (1, 5))
def test_rejects_invalid_player_count(players: int) -> None:
    port = ScriptedGenerationPort()
    result = _generate(players=players, port=port)

    assert result.validation.is_valid is False
    assert result.provider_called_count == 0
    assert "invalid_player_count" in _codes(result)


def test_scenario_artifact_validates_under_contract() -> None:
    result = _generate()

    assert result.scenario_artifact is not None
    assert AiSandboxGeneratedScenarioPolicy().validate_artifact(
        result.scenario_artifact
    ).is_valid


def test_party_artifact_validates_under_contract() -> None:
    result = _generate()

    assert result.party_artifact is not None
    assert AiSandboxGeneratedPartyPolicy().validate_artifact(result.party_artifact).is_valid


def test_converted_run_plan_validates_under_full_auto_contract() -> None:
    result = _generate()

    assert result.run_request is not None
    assert AiSandboxFullAutoRunPolicy().validate_request(result.run_request).is_valid
    assert result.run_plan is not None
    assert result.run_plan.can_start is True


def test_public_scenario_preview_excludes_kp_only_truth() -> None:
    result = _generate()
    text = _payload_text(result.scenario_public_preview.to_payload())

    assert "kp_only_truth" not in text
    assert "raw_kp_truth" not in text


def test_public_party_preview_excludes_player_private_profiles() -> None:
    result = _generate()
    text = _payload_text(result.party_public_preview.to_payload())

    assert "private_background_fingerprint" not in text
    assert "private_notes" not in text


def test_kp_preview_contains_fingerprints_not_raw_secret_body() -> None:
    result = _generate()
    text = _payload_text(result.scenario_kp_preview.to_payload())

    assert "kp_only_truth_fingerprint" in text
    assert "raw secret body" not in text
    assert "raw_kp_truth" not in text


def test_player_private_preview_returns_only_corresponding_actor_metadata() -> None:
    result = _generate(players=3)
    preview = result.player_private_previews["investigator-1"].to_payload()
    text = _payload_text(preview)

    assert preview["actor_id"] == "investigator-1"
    assert "investigator-2" not in text
    assert "investigator-3" not in text


def test_generated_actor_order_is_deterministic() -> None:
    result = _generate(players=3)

    assert result.run_plan is not None
    assert [actor.actor_id for actor in result.run_plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
    ]


def test_scenario_provider_error_stops_before_party_generation() -> None:
    port = ScriptedGenerationPort(scenario_status="provider_error")
    result = _generate(port=port)

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.PROVIDER_ERROR
    assert result.provider_called_count == 1
    assert port.calls == ["scenario"]


def test_scenario_invalid_output_fails_closed() -> None:
    result = _generate(port=ScriptedGenerationPort(scenario_payload={"invalid_output": True}))

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED


def test_scenario_contract_diagnostics_are_preserved_without_raw_body() -> None:
    result = _generate(
        port=ScriptedGenerationPort(
            scenario_status="json_schema_missing_required_field",
            scenario_payload={},
            scenario_raw_body="raw model body that must not persist",
        )
    )

    metadata = result.validation.to_payload()["sanitized_metadata"]
    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED
    assert metadata["contract_stage"] == "scenario"
    assert metadata["contract_error_code"] == "json_schema_missing_required_field"
    assert metadata["raw_provider_body_persisted"] is False
    assert "raw model body" not in _payload_text(result.to_payload())


def test_scenario_unsafe_marker_fails_closed() -> None:
    result = _generate(
        port=ScriptedGenerationPort(scenario_payload={"public_premise": "raw_context"})
    )

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP


def test_party_provider_error_fails_closed() -> None:
    result = _generate(port=ScriptedGenerationPort(party_status="provider_error"))

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.PROVIDER_ERROR
    assert result.provider_called_count == 2


def test_party_invalid_output_fails_closed() -> None:
    result = _generate(port=ScriptedGenerationPort(party_payload={"invalid_output": True}))

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED


def test_party_unsafe_marker_fails_closed() -> None:
    result = _generate(
        port=ScriptedGenerationPort(party_payload={"roster_prefix": "raw_context"})
    )

    assert result.validation.is_valid is False
    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP


def test_missing_clue_graph_refs_rejected() -> None:
    result = _generate(
        port=ScriptedGenerationPort(scenario_payload={"omit_clue_graph": True})
    )

    assert result.validation.is_valid is False
    assert "scenario_contract_invalid" in _codes(result)


def test_red_herring_cannot_be_core_clue() -> None:
    result = _generate(
        port=ScriptedGenerationPort(scenario_payload={"red_herring_core": True})
    )

    assert result.validation.is_valid is False
    assert "scenario_contract_invalid" in _codes(result)


def test_invalid_model_binding_rejected() -> None:
    result = _generate(
        port=ScriptedGenerationPort(party_payload={"invalid_model_binding": True})
    )

    assert result.validation.is_valid is False
    assert "party_contract_invalid" in _codes(result)


def test_duplicate_actor_ids_rejected() -> None:
    result = _generate(
        port=ScriptedGenerationPort(party_payload={"duplicate_actor_ids": True})
    )

    assert result.validation.is_valid is False
    assert "party_contract_invalid" in _codes(result)


def test_raw_provider_body_not_persisted() -> None:
    result = _generate()
    text = _payload_text(result.to_payload())

    assert result.raw_provider_body_persisted is False
    assert "scenario-raw-body-not-persisted" not in text
    assert "party-raw-body-not-persisted" not in text


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_absent_from_success_result(marker: str) -> None:
    result = _generate()

    assert marker not in _payload_text_without_allowed_boundary_fields(result)


def test_not_authoritative_true() -> None:
    assert _generate().not_authoritative is True


def test_canonical_state_mutated_false() -> None:
    assert _generate().canonical_state_mutated is False


def test_db_written_false() -> None:
    assert _generate().db_written is False


def test_review_enqueued_false() -> None:
    assert _generate().review_enqueued is False


def test_table_loop_used_false() -> None:
    assert _generate().table_loop_used is False


def test_behavior_memory_updated_false() -> None:
    assert _generate().behavior_memory_updated is False


def test_deterministic_generation_fingerprint() -> None:
    assert _generate().generation_fingerprint == _generate().generation_fingerprint


def test_changing_safe_scenario_premise_changes_fingerprint() -> None:
    first = _generate()
    second = _generate(
        port=ScriptedGenerationPort(
            scenario_payload={"public_premise": "A rain-soaked railway station hums."}
        )
    )

    assert first.generation_fingerprint != second.generation_fingerprint


def test_changing_party_roster_changes_fingerprint() -> None:
    first = _generate()
    second = _generate(port=ScriptedGenerationPort(party_payload={"roster_prefix": "Tester"}))

    assert first.generation_fingerprint != second.generation_fingerprint


def test_source_has_no_real_provider_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_provider_generation_service.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "actual_http_transport",
        "local_llm_service",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert forbidden not in import_tokens


def _generate(
    *,
    players: int = 2,
    port: ScriptedGenerationPort | None = None,
) -> AiSandboxProviderGenerationResult:
    return AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(players=players),
        port or ScriptedGenerationPort(),
    )


def _payload_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _codes(result: AiSandboxProviderGenerationResult) -> set[str]:
    return {violation.code for violation in result.validation.violations}


def _payload_text_without_allowed_boundary_fields(
    result: AiSandboxProviderGenerationResult,
) -> str:
    text = _payload_text(result.to_payload())
    replacements = {
        "raw_provider_body_persisted": "raw-body-boundary-field",
        "table_loop_used": "table-loop-boundary-field",
        "forbid_table_loop": "forbid-table-loop-boundary-field",
        "review_enqueued": "review-boundary-field",
        "canonical_state_mutated": "canonical-boundary-field",
        "behavior_memory_updated": "behavior-memory-boundary-field",
    }
    for source, replacement in replacements.items():
        text = text.replace(source, replacement)
    return text
