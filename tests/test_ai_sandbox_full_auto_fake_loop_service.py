from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_fake_loop_service import (
    AiSandboxFullAutoFakeLoopInput,
    AiSandboxFullAutoFakeLoopService,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPlan,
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
    AiSandboxScenarioElementKind,
    AiSandboxScenarioTextRef,
    AiSandboxScenarioVisibility,
    fingerprint_text,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticClueExposureState,
    AiSandboxSyntheticVisibility,
)


SERVICE = AiSandboxFullAutoFakeLoopService()
PARTY_POLICY = AiSandboxGeneratedPartyPolicy()


def _scenario(**overrides: Any) -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound guesthouse has old debts and a missing guest."
    data: dict[str, Any] = {
        "scenario_id": "scenario-generated-001",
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
        "metadata": {"phase": "18f"},
    }
    data.update(overrides)
    return AiSandboxGeneratedScenarioArtifact.build(**data)


def _binding(binding_id: str, model_profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=model_profile_id,
        provider_kind="fake_model",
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
        "party_id": "party-generated-001",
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
        "metadata": {"phase": "18f"},
    }
    data.update(overrides)
    return AiSandboxGeneratedPartyArtifact.build(**data)


def _loop_policy(max_rounds: int = 1, **overrides: Any) -> AiSandboxFullAutoLoopPolicy:
    data = {
        "max_rounds": max_rounds,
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


def _safety_policy(**overrides: Any) -> AiSandboxFullAutoSafetyPolicy:
    data = {
        "require_visibility_validation": True,
        "require_secret_scan": True,
        "require_raw_output_sanitization": True,
        "require_human_review_for_handoff": True,
        "forbid_canonical_mutation": True,
        "forbid_auto_approve": True,
        "forbid_table_loop": True,
    }
    data.update(overrides)
    return AiSandboxFullAutoSafetyPolicy(**data)


def _plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    max_rounds: int = 1,
    safety_policy: AiSandboxFullAutoSafetyPolicy | None = None,
) -> AiSandboxFullAutoRunPlan:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    scenario_ref = (
        __import__(
            "coc_runner.application.ai_sandbox_generated_scenario_contract",
            fromlist=["AiSandboxGeneratedScenarioPolicy"],
        )
        .AiSandboxGeneratedScenarioPolicy()
        .to_full_auto_scenario_ref(scenario_artifact)
    )
    party_ref = PARTY_POLICY.to_full_auto_party_ref(party_artifact)
    actors = PARTY_POLICY.to_full_auto_actor_plans(party_artifact)
    model_profiles = PARTY_POLICY.to_full_auto_model_profile_refs(party_artifact)
    request = AiSandboxFullAutoRunRequest.build(
        run_id="full-auto-run-001",
        mode=AiSandboxFullAutoMode.FAKE_MODEL,
        scenario_ref=scenario_ref,
        party_ref=party_ref,
        actors=actors,
        model_profiles=model_profiles,
        loop_policy=_loop_policy(max_rounds=max_rounds),
        safety_policy=safety_policy or _safety_policy(),
        output_dir="build-artifacts/local-model-baseline/phase18f",
        requested_by="test",
        metadata={"phase": "18f"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def _input(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact | None = None,
    party: AiSandboxGeneratedPartyArtifact | None = None,
    max_rounds: int = 1,
    scripted_seed: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    run_plan: AiSandboxFullAutoRunPlan | None = None,
) -> AiSandboxFullAutoFakeLoopInput:
    scenario_artifact = scenario or _scenario()
    party_artifact = party or _party()
    return AiSandboxFullAutoFakeLoopInput.build(
        run_plan=run_plan or _plan(
            scenario=scenario_artifact,
            party=party_artifact,
            max_rounds=max_rounds,
        ),
        scenario_artifact=scenario_artifact,
        party_artifact=party_artifact,
        scripted_seed=scripted_seed or {},
        metadata=metadata or {},
    )


def _payload_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def test_runs_deterministic_loop_with_one_kp_and_two_pl_for_one_round() -> None:
    result = SERVICE.run(_input(max_rounds=1))

    assert result.rounds_completed == 1
    assert [output.actor_id for output in result.actor_outputs] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_runs_deterministic_loop_with_one_kp_and_four_pl_for_two_rounds() -> None:
    party = _party(("investigator-1", "investigator-2", "investigator-3", "investigator-4"))
    result = SERVICE.run(_input(party=party, max_rounds=2))

    assert result.rounds_completed == 2
    assert len(result.actor_outputs) == 10


def test_actor_order_is_kp_first_then_pls_each_round() -> None:
    result = SERVICE.run(_input(max_rounds=2))

    assert [output.actor_id for output in result.actor_outputs] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_timeline_event_count_matches_rounds_times_actors() -> None:
    result = SERVICE.run(_input(max_rounds=2))

    assert len(result.final_state.timeline_events) == 6


def test_memory_entries_created_for_each_event() -> None:
    result = SERVICE.run(_input(max_rounds=2))

    assert len(result.final_state.memory_entries) == len(result.final_state.timeline_events)


def test_actor_last_action_fingerprint_updates() -> None:
    result = SERVICE.run(_input(max_rounds=1))

    assert all(actor.last_action_fingerprint for actor in result.final_state.actor_states)


def test_observer_report_snapshot_created() -> None:
    result = SERVICE.run(_input(max_rounds=1))

    assert result.observer_report.report_id.startswith("observer-report-")
    assert result.observer_report.not_authoritative is True


def test_run_history_snapshot_created() -> None:
    result = SERVICE.run(_input(max_rounds=1))

    assert result.run_history_snapshot.snapshot_id.startswith("run-history-")
    assert result.run_history_snapshot.not_canonical_session_snapshot is True


def test_stop_reason_max_rounds_reached() -> None:
    result = SERVICE.run(_input(max_rounds=1))

    assert result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED


def test_not_authoritative_true() -> None:
    assert SERVICE.run(_input()).not_authoritative is True


def test_canonical_state_mutated_false() -> None:
    assert SERVICE.run(_input()).canonical_state_mutated is False


def test_requires_human_review_for_handoff_true() -> None:
    assert SERVICE.run(_input()).requires_human_review_for_handoff is True


def test_no_draft_reviewed_or_authoritative_action_strings_in_result_metadata() -> None:
    text = _payload_text(SERVICE.run(_input()).to_payload())

    assert "DraftAction" not in text
    assert "ReviewedAction" not in text
    assert "authoritative action" not in text


def test_rejects_scenario_id_mismatch() -> None:
    scenario = _scenario(scenario_id="scenario-other")
    result = SERVICE.run(_input(scenario=scenario, run_plan=_plan()))

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "scenario_id_mismatch" in result.warnings


def test_rejects_party_id_mismatch() -> None:
    party = _party(party_id="party-other")
    result = SERVICE.run(_input(party=party, run_plan=_plan()))

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "party_id_mismatch" in result.warnings


def test_rejects_invalid_run_plan() -> None:
    invalid_plan = _plan(safety_policy=_safety_policy(forbid_table_loop=False))
    result = SERVICE.run(_input(run_plan=invalid_plan))

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert "invalid_run_plan" in result.warnings


def test_scripted_repeated_action_loop_stops() -> None:
    result = SERVICE.run(_input(max_rounds=3, scripted_seed={"repeated_action_loop_round": 2}))

    assert result.stop_reason == AiSandboxFullAutoStopReason.REPEATED_ACTION_LOOP
    assert result.rounds_completed == 2


def test_scripted_combat_or_san_required_stops() -> None:
    result = SERVICE.run(_input(max_rounds=3, scripted_seed={"combat_or_san_required_round": 1}))

    assert result.stop_reason == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED


def test_scripted_dice_required_stops() -> None:
    result = SERVICE.run(_input(max_rounds=3, scripted_seed={"dice_required_round": 1}))

    assert result.stop_reason == AiSandboxFullAutoStopReason.DICE_REQUIRED


def test_scripted_user_pause_stops() -> None:
    result = SERVICE.run(_input(max_rounds=3, scripted_seed={"user_pause_round": 1}))

    assert result.stop_reason == AiSandboxFullAutoStopReason.USER_PAUSE


def test_scripted_safety_stop_stops_before_later_actors() -> None:
    result = SERVICE.run(
        _input(
            max_rounds=2,
            scripted_seed={
                "safety_stop_actor_id": "investigator-1",
                "safety_stop_round": 1,
            },
        )
    )

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert [output.actor_id for output in result.actor_outputs] == [
        "keeper",
        "investigator-1",
    ]


def test_clue_exposure_only_uses_known_clue_ids() -> None:
    result = SERVICE.run(_input())
    known = {"clue-ledger", "clue-basement-list", "clue-broken-clock"}

    assert {clue.clue_id for clue in result.final_state.clue_exposures} <= known


def test_hidden_kp_only_clue_not_exposed_to_pl_unless_shared() -> None:
    result = SERVICE.run(_input())
    hidden = [
        clue
        for clue in result.final_state.clue_exposures
        if clue.clue_id == "clue-basement-list"
    ][0]

    assert hidden.visibility == AiSandboxSyntheticVisibility.HIDDEN
    assert hidden.exposure_state == AiSandboxSyntheticClueExposureState.HIDDEN
    assert "investigator-1" not in hidden.visible_to_actor_ids


def test_observer_report_contains_fingerprints_only() -> None:
    report_text = _payload_text(SERVICE.run(_input()).observer_report.to_payload())

    assert "public_summary_fingerprint" in report_text
    assert "Investigators arrive" not in report_text


def test_result_excludes_raw_context_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "raw_context"}))

    assert result.stop_reason == AiSandboxFullAutoStopReason.SAFETY_STOP
    assert any("raw_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_raw_provider_envelope_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "raw_provider_envelope"}))

    assert any("raw_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_raw_model_output_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "raw_model_output"}))

    assert any("raw_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_private_notes_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "private_notes"}))

    assert any("secret_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_ai_player_secret_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "AI_PLAYER_SECRET_MARKER"}))

    assert any("secret_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_secret_state_refs_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "secret_state_refs"}))

    assert any("secret_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_authoritative_apply_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "authoritative_apply"}))

    assert any("authoritative_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_enqueue_review_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "enqueue_review"}))

    assert any("review_or_table_loop_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_approve_action_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "approve_action"}))

    assert any("review_or_table_loop_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_table_loop_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "table_loop"}))

    assert any("review_or_table_loop_marker_rejected" in warning for warning in result.warnings)


def test_result_rejects_data_coc_runner_db_marker() -> None:
    result = SERVICE.run(_input(metadata={"bad": "D:/dev/coc7thrunner/data/coc_runner.db"}))

    assert any("production_db_marker_rejected" in warning for warning in result.warnings)


def test_deterministic_run_produces_same_final_state_fingerprint() -> None:
    first = SERVICE.run(_input()).final_state.state_fingerprint
    second = SERVICE.run(_input()).final_state.state_fingerprint

    assert first == second


def test_different_scripted_seed_changes_fingerprint() -> None:
    first = SERVICE.run(_input()).final_state.state_fingerprint
    second = SERVICE.run(_input(scripted_seed={"variant": "alternate"})).final_state.state_fingerprint

    assert first != second


def test_dependency_boundary_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_full_auto_fake_loop_service.py"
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
    for marker in forbidden_import_fragments:
        assert marker not in import_lines
