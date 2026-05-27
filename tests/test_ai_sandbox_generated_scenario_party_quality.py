import json
import re
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoRunPolicy,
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


class QualityGenerationPort:
    def __init__(
        self,
        *,
        scenario_payload: dict[str, Any] | None = None,
        party_payload: dict[str, Any] | None = None,
    ) -> None:
        self.scenario_payload = scenario_payload or {}
        self.party_payload = party_payload or {}

    def generate_scenario(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload=self.scenario_payload,
            raw_provider_body="quality-scenario-body-not-persisted",
        )

    def generate_party(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload=self.party_payload,
            raw_provider_body="quality-party-body-not-persisted",
        )


def test_scenario_has_specific_public_premise() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert "Hotel Eon" in scenario.public_premise
    assert "wet footprints" in scenario.public_premise


def test_scenario_has_opening_scene_with_investigation_hook() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert scenario.opening_scene_ref is not None
    assert "service stair" in scenario.opening_scene_ref.summary
    assert "find the Room 313 guest" in scenario.opening_scene_ref.summary


def test_scenario_has_at_least_three_locations() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert len(scenario.location_refs) >= 3


def test_scenario_has_at_least_three_npcs() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert len(scenario.npc_refs) >= 3


def test_scenario_has_at_least_four_clues() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert len(scenario.clue_refs) >= 4


def test_scenario_has_at_least_two_core_clues() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert scenario.clue_graph_ref is not None
    assert len(scenario.clue_graph_ref.required_core_clue_ids) >= 2


def test_scenario_has_red_herring() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert len(scenario.red_herring_refs) >= 1


def test_red_herring_is_not_core_clue() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert scenario.clue_graph_ref is not None
    red_herring_ids = {clue.clue_id for clue in scenario.red_herring_refs}
    core_ids = set(scenario.clue_graph_ref.required_core_clue_ids)

    assert red_herring_ids.isdisjoint(core_ids)


def test_clue_graph_connects_opening_to_multiple_locations() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert scenario.clue_graph_ref is not None
    metadata = dict(scenario.clue_graph_ref.metadata or {})
    path = metadata["path"]

    assert metadata["opening_scene_ref"] == "opening-fog-hotel-lobby"
    assert "loc-fog-hotel-lobby" in path
    assert "loc-service-stair" in path
    assert "loc-roof-water-tank" in path
    assert metadata["final_reveal_ref"] == "final-reveal-room-313"


def test_scenario_artifact_validates() -> None:
    scenario = _generate().scenario_artifact

    assert scenario is not None
    assert AiSandboxGeneratedScenarioPolicy().validate_artifact(scenario).is_valid


def test_public_preview_excludes_raw_kp_only_truth() -> None:
    result = _generate()
    text = _payload_text(result.scenario_public_preview.to_payload())

    assert "kp_only_truth" not in text
    assert "quality-scenario-body-not-persisted" not in text


def test_kp_preview_metadata_is_fingerprint_only() -> None:
    result = _generate()
    text = _payload_text(result.scenario_kp_preview.to_payload())

    assert "kp_only_truth_fingerprint" in text
    assert "quality-scenario-body-not-persisted" not in text


def test_party_has_one_kp() -> None:
    party = _generate().party_artifact

    assert party is not None
    assert party.kp_profile is not None
    assert party.kp_profile.actor_id == "keeper"


def test_party_supports_two_pl() -> None:
    party = _generate(players=2).party_artifact

    assert party is not None
    assert len(party.investigator_profiles) == 2


def test_party_supports_four_pl() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    assert len(party.investigator_profiles) == 4


def test_each_pl_has_distinct_archetype() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    archetypes = [profile.archetype for profile in party.investigator_profiles]
    assert len(archetypes) == len(set(archetypes))


def test_each_pl_has_distinct_motivation() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    motivations = [
        str((profile.metadata or {}).get("motivation", ""))
        for profile in party.investigator_profiles
    ]
    assert len(motivations) == len(set(motivations))
    assert all(motivations)


def test_each_pl_has_flaw_or_fear() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    assert all((profile.metadata or {}).get("flaw_or_fear") for profile in party.investigator_profiles)


def test_each_pl_has_at_least_two_investigation_skills() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    assert all(len(profile.skill_focus_tags) >= 2 for profile in party.investigator_profiles)


def test_each_pl_has_scenario_tied_hook() -> None:
    party = _generate(players=4).party_artifact

    assert party is not None
    hooks = [str((profile.metadata or {}).get("personal_hook", "")) for profile in party.investigator_profiles]

    assert all("Hotel Eon" in hook or "Room 313" in hook or "service stair" in hook for hook in hooks)


def test_party_public_preview_excludes_profile_body() -> None:
    result = _generate(players=4)
    text = _payload_text(result.party_public_preview.to_payload())

    assert "quality-party-body-not-persisted" not in text
    assert "private_background_fingerprint" not in text


def test_player_private_preview_only_returns_matching_actor_metadata() -> None:
    result = _generate(players=4)
    preview = result.player_private_previews["investigator-2"].to_payload()
    text = _payload_text(preview)

    assert preview["actor_id"] == "investigator-2"
    assert "investigator-1" not in text
    assert "investigator-3" not in text
    assert "investigator-4" not in text


def test_actor_order_is_deterministic() -> None:
    result = _generate(players=4)

    assert result.run_plan is not None
    assert [actor.actor_id for actor in result.run_plan.actors_in_order] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


def test_converted_run_plan_validates() -> None:
    result = _generate(players=3)

    assert result.run_request is not None
    assert AiSandboxFullAutoRunPolicy().validate_request(result.run_request).is_valid
    assert result.run_plan is not None
    assert result.run_plan.can_start is True


def test_non_authoritative_guarantees_remain_false_for_mutations() -> None:
    result = _generate()

    assert result.not_authoritative is True
    assert result.canonical_state_mutated is False
    assert result.db_written is False
    assert result.review_enqueued is False
    assert result.table_loop_used is False
    assert result.behavior_memory_updated is False


def test_forbidden_markers_absent_from_public_success_payload() -> None:
    result = _generate(players=4)
    text = _payload_text_without_allowed_boundary_fields(
        {
            "scenario_public_preview": result.scenario_public_preview.to_payload(),
            "party_public_preview": result.party_public_preview.to_payload(),
            "scenario_kp_preview": result.scenario_kp_preview.to_payload(),
            "party_kp_preview": result.party_kp_preview.to_payload(),
        }
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in text


def test_deterministic_fingerprint_changes_when_safe_premise_changes() -> None:
    first = _generate()
    second = _generate(
        port=QualityGenerationPort(
            scenario_payload={"public_premise": "A storm-locked pier chapel rings once."}
        )
    )

    assert first.generation_fingerprint != second.generation_fingerprint


def test_deterministic_fingerprint_changes_when_roster_changes() -> None:
    first = _generate()
    second = _generate(port=QualityGenerationPort(party_payload={"roster_prefix": "Quality PL"}))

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
    port: QualityGenerationPort | None = None,
) -> AiSandboxProviderGenerationResult:
    return AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(players=players),
        port or QualityGenerationPort(),
    )


def _payload_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _payload_text_without_allowed_boundary_fields(payload: object) -> str:
    text = _payload_text(payload)
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "review_enqueued": "review-boundary-field",
        "canonical_state_mutated": "canonical-boundary-field",
        "behavior_memory_updated": "behavior-memory-boundary-field",
    }
    for source, replacement in replacements.items():
        text = text.replace(source, replacement)
    return text
