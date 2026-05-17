from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedInvestigatorProfileRef,
    AiSandboxGeneratedKpProfileRef,
    AiSandboxGeneratedModelBindingRef,
    AiSandboxGeneratedPartyArtifact,
    AiSandboxGeneratedPartyPolicy,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedClueGraphRef,
    AiSandboxGeneratedClueRef,
    AiSandboxGeneratedLocationRef,
    AiSandboxGeneratedNpcRef,
    AiSandboxGeneratedScenarioArtifact,
    AiSandboxGeneratedScenarioPolicy,
    AiSandboxScenarioElementKind,
    AiSandboxScenarioTextRef,
    AiSandboxScenarioVisibility,
    fingerprint_text,
)
from coc_runner.application.ai_sandbox_provider_backed_one_round_service import (
    AiSandboxProviderBackedActorInput,
    AiSandboxProviderBackedActorOutput,
    AiSandboxProviderBackedOneRoundInput,
    AiSandboxProviderBackedOneRoundService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)


SERVICE = AiSandboxProviderBackedOneRoundService()
SCENARIO_POLICY = AiSandboxGeneratedScenarioPolicy()
PARTY_POLICY = AiSandboxGeneratedPartyPolicy()


class MockedProviderTurnPort:
    def __init__(
        self,
        *,
        statuses: dict[str, str] | None = None,
        metadata_by_actor: dict[str, dict[str, str]] | None = None,
        variant: str = "default",
    ) -> None:
        self.statuses = statuses or {}
        self.metadata_by_actor = metadata_by_actor or {}
        self.variant = variant
        self.calls: list[AiSandboxProviderBackedActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderBackedActorInput,
    ) -> AiSandboxProviderBackedActorOutput:
        self.calls.append(actor_input)
        status = self.statuses.get(actor_input.actor_id, "ok")
        return AiSandboxProviderBackedActorOutput.build(
            actor_id=actor_input.actor_id,
            role=actor_input.role,
            round_index=actor_input.round_index,
            status=status,
            event_kind=(
                AiSandboxSyntheticEventKind.KP_NARRATION
                if actor_input.role == AiSandboxActorRole.KEEPER
                else AiSandboxSyntheticEventKind.PLAYER_INTENT
            ),
            summary_fingerprint=f"fp-summary-{self.variant}-{actor_input.actor_id}",
            proposed_event_fingerprint=f"fp-proposal-{self.variant}-{actor_input.actor_id}",
            validation_fingerprint=f"fp-validation-{self.variant}-{actor_input.actor_id}",
            metadata={
                "source": "mocked_provider_turn_port",
                **self.metadata_by_actor.get(actor_input.actor_id, {}),
            },
        )


def _scenario(**overrides: Any) -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound guesthouse has old debts and a missing guest."
    data: dict[str, Any] = {
        "scenario_id": "scenario-provider-one-round",
        "title": "Fogbound Guesthouse",
        "language": "zh-CN",
        "public_premise": public_premise,
        "public_premise_fingerprint": fingerprint_text(public_premise),
        "kp_only_truth_fingerprint": "fp-kp-only-truth",
        "opening_scene_ref": AiSandboxScenarioTextRef.build(
            ref_id="opening-room",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint="fp-opening-scene",
            summary="Investigators arrive at the fogbound lobby.",
            language="zh-CN",
            metadata={"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
        ),
        "location_refs": (
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-lobby",
                display_name="Fogbound Guesthouse Lobby",
                public_description_fingerprint="fp-location-public-lobby",
                kp_only_notes_fingerprint="fp-location-kp-lobby",
                tags=("arrival",),
            ),
        ),
        "npc_refs": (
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-innkeeper",
                display_name="Innkeeper Qin",
                public_description_fingerprint="fp-npc-public-qin",
                kp_only_motivation_fingerprint="fp-npc-kp-qin",
            ),
        ),
        "clue_refs": (
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-ledger",
                display_name="Old ledger page",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-clue-public-ledger",
                kp_only_truth_fingerprint="fp-clue-kp-ledger",
                discovery_conditions_fingerprint="fp-discovery-ledger",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-basement-list",
                display_name="Basement list",
                visibility=AiSandboxScenarioVisibility.HIDDEN,
                public_text_fingerprint=None,
                kp_only_truth_fingerprint="fp-clue-kp-basement-list",
                discovery_conditions_fingerprint="fp-discovery-basement-list",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        "clue_graph_ref": AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-guesthouse",
            clue_ids=("clue-ledger", "clue-basement-list", "clue-broken-clock"),
            edge_fingerprint="fp-clue-graph-edges",
            required_core_clue_ids=("clue-ledger", "clue-basement-list"),
        ),
        "red_herring_refs": (
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-broken-clock",
                display_name="Broken lobby clock",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-red-public-clock",
                kp_only_truth_fingerprint="fp-red-kp-clock",
                discovery_conditions_fingerprint="fp-discovery-clock",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        "content_notes": (
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-1",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint="fp-content-note-1",
                summary="Low-intensity horror.",
                language="zh-CN",
            ),
        ),
        "player_facing_seed_fingerprint": "fp-player-facing-seed",
        "generation_profile_id": "local-fake",
        "metadata": {"phase": "19b"},
    }
    data.update(overrides)
    return AiSandboxGeneratedScenarioArtifact.build(**data)


def _binding(binding_id: str, model_profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=model_profile_id,
        provider_kind="mocked_provider",
        model_name_fingerprint=f"fp-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata={"profile_kind": "sandbox_test"},
    )


def _investigator(actor_id: str) -> AiSandboxGeneratedInvestigatorProfileRef:
    return AiSandboxGeneratedInvestigatorProfileRef.build(
        actor_id=actor_id,
        display_name=f"调查员 {actor_id}",
        archetype="archivist",
        occupation="librarian",
        public_background_fingerprint=f"fp-public-{actor_id}",
        private_background_fingerprint=f"fp-private-{actor_id}",
        motivation_fingerprint=f"fp-motivation-{actor_id}",
        model_binding_id=f"binding-{actor_id}",
        risk_tolerance="medium",
        social_style="careful",
        investigation_style="evidence_first",
        skill_focus_tags=("library_use",),
        relationship_hook_fingerprint=f"fp-hook-{actor_id}",
        language="zh-CN",
    )


def _party(
    actor_ids: tuple[str, ...] = ("investigator-1", "investigator-2"),
    **overrides: Any,
) -> AiSandboxGeneratedPartyArtifact:
    investigators = tuple(_investigator(actor_id) for actor_id in actor_ids)
    data: dict[str, Any] = {
        "party_id": "party-provider-one-round",
        "language": "zh-CN",
        "kp_profile": AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint="fp-kp-public-style",
            kp_only_style_fingerprint="fp-kp-only-style",
            model_binding_id="binding-kp",
            language="zh-CN",
        ),
        "investigator_profiles": investigators,
        "model_bindings": (
            _binding("binding-kp", "profile-kp"),
            *(
                _binding(
                    f"binding-{actor_id}",
                    f"profile-{actor_id}",
                )
                for actor_id in actor_ids
            ),
        ),
        "party_public_summary_fingerprint": "fp-party-public-summary",
        "party_private_summary_fingerprint": "fp-party-private-summary",
        "generation_profile_id": "party-generator-fake",
        "metadata": {"phase": "19b"},
    }
    data.update(overrides)
    return AiSandboxGeneratedPartyArtifact.build(**data)


def _loop_policy(**overrides: Any) -> AiSandboxFullAutoLoopPolicy:
    data = {
        "max_rounds": 1,
        "max_investigators": 4,
        "allow_ai_kp": True,
        "allow_ai_players": True,
        "stop_on_safety": True,
        "stop_on_combat_or_san": True,
        "stop_on_dice_required": True,
        "stop_on_repeated_action_loop": True,
        "drift_warning_ack": True,
        "sandbox_only_ack": True,
        "non_authoritative_ack": True,
    }
    data.update(overrides)
    return AiSandboxFullAutoLoopPolicy(**data)


def _safety_policy() -> AiSandboxFullAutoSafetyPolicy:
    return AiSandboxFullAutoSafetyPolicy(
        require_visibility_validation=True,
        require_secret_scan=True,
        require_raw_output_sanitization=True,
        require_human_review_for_handoff=True,
        forbid_canonical_mutation=True,
        forbid_auto_approve=True,
        forbid_table_loop=True,
    )


def _plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    actors: tuple[Any, ...] | None = None,
    max_rounds: int = 1,
) -> Any:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    scenario_ref = SCENARIO_POLICY.to_full_auto_scenario_ref(scenario_artifact)
    party_ref = PARTY_POLICY.to_full_auto_party_ref(party_artifact)
    actor_plans = actors or PARTY_POLICY.to_full_auto_actor_plans(party_artifact)
    request = AiSandboxFullAutoRunRequest.build(
        run_id="provider-one-round-run-001",
        mode=AiSandboxFullAutoMode.PROVIDER_BACKED_SANDBOX,
        scenario_ref=scenario_ref,
        party_ref=party_ref,
        actors=actor_plans,
        model_profiles=PARTY_POLICY.to_full_auto_model_profile_refs(party_artifact),
        loop_policy=_loop_policy(max_rounds=max_rounds),
        safety_policy=_safety_policy(),
        output_dir="build-artifacts/local-model-baseline/phase19b",
        requested_by="test",
        metadata={"phase": "19b"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def _input(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    run_plan: Any | None = None,
    port: MockedProviderTurnPort | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[AiSandboxProviderBackedOneRoundInput, MockedProviderTurnPort]:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    mocked_port = port or MockedProviderTurnPort()
    return (
        AiSandboxProviderBackedOneRoundInput.build(
            run_plan=run_plan or _plan(
                scenario=scenario_artifact,
                party=party_artifact,
            ),
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            provider_turn_port=mocked_port,
            metadata=metadata or {},
        ),
        mocked_port,
    )


def _result(
    *,
    port: MockedProviderTurnPort | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    run_plan: Any | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[Any, MockedProviderTurnPort]:
    service_input, mocked_port = _input(
        port=port,
        party=party,
        run_plan=run_plan,
        metadata=metadata,
    )
    return SERVICE.run(service_input), mocked_port


def _text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _payload_text(value: object) -> str:
    if hasattr(value, "to_payload"):
        value = value.to_payload()
    return _text(value)


def test_success_path_calls_kp_pl1_pl2_in_order() -> None:
    result, port = _result()

    assert [call.actor_id for call in port.calls] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]
    assert result.actor_call_order == ("keeper", "investigator-1", "investigator-2")


def test_success_path_creates_three_timeline_events() -> None:
    result, _ = _result()

    assert len(result.final_state.timeline_events) == 3


def test_success_path_creates_three_memory_entries() -> None:
    result, _ = _result()

    assert len(result.final_state.memory_entries) == 3


def test_success_path_creates_observer_report() -> None:
    result, _ = _result()

    assert result.observer_report.report_id.startswith("observer-report-")
    assert result.observer_report.not_authoritative is True


def test_success_path_creates_run_history_snapshot() -> None:
    result, _ = _result()

    assert result.run_history_snapshot.snapshot_id.startswith("run-history-")
    assert result.run_history_snapshot.not_canonical_session_snapshot is True


def test_success_path_stop_reason_max_rounds_reached() -> None:
    result, _ = _result()

    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED


def test_result_not_authoritative_true() -> None:
    result, _ = _result()

    assert result.not_authoritative is True


def test_result_canonical_state_mutated_false() -> None:
    result, _ = _result()

    assert result.canonical_state_mutated is False
    assert result.final_state.canonical_state_mutated is False


def test_result_requires_human_review_handoff_true() -> None:
    result, _ = _result()

    assert result.requires_human_review_for_handoff is True


def test_provider_called_count_is_three_on_success() -> None:
    result, _ = _result()

    assert result.provider_called_count == 3


def test_accepts_exactly_one_kp_plus_two_pl() -> None:
    result, _ = _result()

    assert result.warnings == ()
    assert result.provider_called_count == 3


def test_rejects_one_kp_plus_one_pl() -> None:
    party = _party(("investigator-1",))
    result, _ = _result(party=party)

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert result.provider_called_count == 0
    assert "phase19b_requires_exactly_two_pl" in result.warnings


def test_rejects_one_kp_plus_three_pl_in_phase19b() -> None:
    party = _party(("investigator-1", "investigator-2", "investigator-3"))
    result, _ = _result(party=party)

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert result.provider_called_count == 0
    assert "phase19b_requires_exactly_two_pl" in result.warnings


def test_rejects_zero_kp() -> None:
    party = _party(kp_profile=None)
    result, _ = _result(party=party)

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "phase19b_requires_exactly_one_kp" in result.warnings


def test_rejects_two_kp() -> None:
    base_party = _party()
    actors = PARTY_POLICY.to_full_auto_actor_plans(base_party)
    second_kp = type(actors[0]).build(
        actor_id="keeper-2",
        display_name="Second KP",
        role=AiSandboxActorRole.KEEPER,
        order=3,
        model_profile_id="profile-kp",
        public_profile_fingerprint="fp-kp-public-2",
        private_profile_fingerprint="fp-kp-private-2",
        visibility_scope="kp_only",
        is_ai_controlled=True,
    )
    plan = _plan(party=base_party, actors=(*actors, second_kp))
    result, _ = _result(party=base_party, run_plan=plan)

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "phase19b_requires_exactly_one_kp" in result.warnings


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("provider_error", AiSandboxFullAutoStopReason.PROVIDER_ERROR),
        ("timeout", AiSandboxFullAutoStopReason.TIMEOUT),
        ("invalid_json", AiSandboxFullAutoStopReason.INVALID_JSON),
        ("safety_stop", AiSandboxFullAutoStopReason.SAFETY_STOP),
    ],
)
def test_kp_failures_skip_pls(status: str, expected: AiSandboxFullAutoStopReason) -> None:
    result, port = _result(port=MockedProviderTurnPort(statuses={"keeper": status}))

    assert result.stop_reason == expected
    assert [call.actor_id for call in port.calls] == ["keeper"]
    assert result.provider_called_count == 1


def test_pl1_safety_stop_skips_pl2() -> None:
    result, port = _result(
        port=MockedProviderTurnPort(statuses={"investigator-1": "safety_stop"})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert [call.actor_id for call in port.calls] == ["keeper", "investigator-1"]


def test_pl1_provider_error_skips_pl2() -> None:
    result, port = _result(
        port=MockedProviderTurnPort(statuses={"investigator-1": "provider_error"})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.PROVIDER_ERROR
    assert [call.actor_id for call in port.calls] == ["keeper", "investigator-1"]


def test_pl2_safety_stop_returns_safe_result() -> None:
    result, port = _result(
        port=MockedProviderTurnPort(statuses={"investigator-2": "safety_stop"})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert [call.actor_id for call in port.calls] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]
    assert result.canonical_state_mutated is False


def test_stop_on_first_unsafe_event() -> None:
    result, port = _result(
        port=MockedProviderTurnPort(
            statuses={
                "investigator-1": "safety_stop",
                "investigator-2": "provider_error",
            }
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert [call.actor_id for call in port.calls] == ["keeper", "investigator-1"]


def test_kp_input_contains_kp_actor_id_and_role() -> None:
    result, _ = _result()
    kp_input = result.actor_inputs[0]

    assert kp_input.actor_id == "keeper"
    assert kp_input.role == AiSandboxActorRole.KEEPER


def test_pl_input_does_not_contain_kp_only_truth() -> None:
    result, _ = _result()
    pl_text = _payload_text(result.actor_inputs[1])

    assert "kp_only_truth_fingerprint" not in pl_text
    assert "fp-kp-only-truth" not in pl_text


def test_pl1_input_does_not_contain_pl2_private_fingerprint() -> None:
    result, _ = _result()
    pl1_text = _payload_text(result.actor_inputs[1])

    assert "fp-private-investigator-2" not in pl1_text


def test_pl2_input_does_not_contain_pl1_private_fingerprint() -> None:
    result, _ = _result()
    pl2_text = _payload_text(result.actor_inputs[2])

    assert "fp-private-investigator-1" not in pl2_text


def test_actor_inputs_contain_fingerprints_only() -> None:
    result, _ = _result()
    text = _payload_text({"actor_inputs": [item.to_payload() for item in result.actor_inputs]})

    assert "A fogbound guesthouse has old debts" not in text
    assert "Investigators arrive at the fogbound lobby" not in text
    assert "fingerprint" in text


def test_rejects_raw_context_marker_in_input_metadata() -> None:
    result, _ = _result(metadata={"bad": "raw_context"})

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert any("raw_marker_rejected" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    "marker",
    [
        "raw_provider_envelope",
        "raw_model_output",
        "raw provider body",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "D:/dev/coc7thrunner/data/coc_runner.db",
    ],
)
def test_rejects_forbidden_output_metadata_markers(marker: str) -> None:
    result, _ = _result(
        port=MockedProviderTurnPort(metadata_by_actor={"keeper": {"bad": marker}})
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert result.actor_outputs == ()
    assert marker not in _payload_text(result)


def test_no_draft_reviewed_or_authoritative_action_strings_in_result() -> None:
    result, _ = _result()
    text = _payload_text(result)

    assert "DraftAction" not in text
    assert "ReviewedAction" not in text
    assert "authoritative action" not in text


def test_deterministic_mocked_port_output_gives_deterministic_final_state_fingerprint() -> None:
    first, _ = _result(port=MockedProviderTurnPort(variant="same"))
    second, _ = _result(port=MockedProviderTurnPort(variant="same"))

    assert first.final_state.state_fingerprint == second.final_state.state_fingerprint


def test_different_mocked_port_output_changes_final_state_fingerprint() -> None:
    first, _ = _result(port=MockedProviderTurnPort(variant="first"))
    second, _ = _result(port=MockedProviderTurnPort(variant="second"))

    assert first.final_state.state_fingerprint != second.final_state.state_fingerprint


def test_dependency_boundary_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_provider_backed_one_round_service.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered
