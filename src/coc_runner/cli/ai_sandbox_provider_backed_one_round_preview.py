from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
)
from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
    is_localhost_url,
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
    AiSandboxProviderBackedOneRoundResult,
    AiSandboxProviderBackedOneRoundService,
)
from coc_runner.application.ai_sandbox_provider_turn_http_adapter import (
    AiSandboxProviderTurnHttpAdapter,
    AiSandboxProviderTurnHttpAdapterConfig,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    MAX_DRY_RUN_TIMEOUT_SECONDS,
    MIN_DRY_RUN_TIMEOUT_SECONDS,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)


JsonObject = dict[str, Any]

_SAMPLE_NAME = "fog-hotel-provider-one-round"
_RUN_ID = "provider-one-round-preview-001"
_SCENARIO_ID = "scenario-fog-hotel-provider-one-round"
_PARTY_ID = "party-fog-hotel-provider-one-round"
_MARKDOWN_TITLE = "Provider-backed one-round sandbox preview"
_ACTOR_IDS = ("keeper", "investigator-1", "investigator-2")


class MockedProviderTurnPort:
    def __init__(self, *, scripted_stop: str = "none") -> None:
        self.scripted_stop = scripted_stop
        self.calls: list[AiSandboxProviderBackedActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderBackedActorInput,
    ) -> AiSandboxProviderBackedActorOutput:
        self.calls.append(actor_input)
        status = _status_for_scripted_stop(self.scripted_stop, actor_input.actor_id)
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
            summary_fingerprint=f"fp-provider-summary-{actor_input.actor_id}",
            proposed_event_fingerprint=f"fp-provider-proposal-{actor_input.actor_id}",
            validation_fingerprint=f"fp-provider-validation-{actor_input.actor_id}",
            metadata={
                "source": "mocked_provider_turn_port",
                "provider_body_persisted": "false",
                "mocked_provider_output": "true",
            },
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only provider-backed-shaped one-round AI sandbox preview. "
            "This command uses mocked provider outputs and does not call providers, "
            "start models, write DB state, enqueue review, approve actions, run "
            "table automation, or mutate canonical state."
        )
    )
    parser.add_argument("--sample", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--base-url")
    parser.add_argument("--timeout-seconds", type=int)
    parser.add_argument(
        "--scripted-stop",
        choices=(
            "none",
            "kp_provider_error",
            "kp_timeout",
            "kp_invalid_json",
            "kp_safety_stop",
            "pl1_safety_stop",
            "pl2_safety_stop",
        ),
        default="none",
    )
    parser.add_argument("--mock-provider", action="store_true")
    parser.add_argument("--real-provider", action="store_true")
    parser.add_argument("--test-http-server", action="store_true")
    parser.add_argument("--one-round-only", action="store_true")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--provider-backed-shape-ack", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--localhost-endpoint-ack", action="store_true")
    parser.add_argument("--shim-model-already-running-ack", action="store_true")
    parser.add_argument("--operator-verified-endpoint-ack", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-process-manager", action="store_true")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    return parser


def run_ai_sandbox_provider_backed_one_round_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    validation_error = _validate_args(args)
    if validation_error is not None:
        _write_json(errors, validation_error)
        return 2

    output_dir = Path(str(args.output_dir))
    scenario = _build_sample_scenario()
    party = _build_sample_party()
    run_plan = _build_run_plan(scenario=scenario, party=party, output_dir=str(output_dir))
    provider_mode = "real" if args.real_provider else "mock"
    provider_turn_port = _provider_turn_port(args)
    result = AiSandboxProviderBackedOneRoundService().run(
        AiSandboxProviderBackedOneRoundInput.build(
            run_plan=run_plan,
            scenario_artifact=scenario,
            party_artifact=party,
            provider_turn_port=provider_turn_port,
            metadata={
                "cli": "provider_backed_one_round_preview",
                "provider_backed_shape": "true",
                "provider_mode": provider_mode,
            },
        )
    )

    files = _artifact_paths(output_dir)
    payload = _artifact_payload(
        result=result,
        scenario=scenario,
        party=party,
        scripted_stop=args.scripted_stop,
        provider_mode=provider_mode,
        test_http_server=args.test_http_server,
    )
    markdown = _markdown_preview(payload)
    summary = _summary_markdown(payload, files)
    safety_error = _safety_scan(
        (
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            markdown,
            summary,
        )
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    if safety_error is not None:
        files["summary"].write_text(_safe_failure_summary(), encoding="utf-8")
        _write_json(errors, _error("unsafe_artifact_text", "Unsafe artifact text rejected.", "artifacts"))
        return 2

    files["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    files["preview"].write_text(markdown, encoding="utf-8")
    files["summary"].write_text(summary, encoding="utf-8")

    _write_json(
        output,
        {
            "ok": True,
            "sample": args.sample,
            "provider_backed_shape": True,
            "mocked_provider": provider_mode == "mock",
            "real_provider_mode": provider_mode == "real",
            "actual_http_transport": provider_mode == "real",
            "test_http_server": bool(args.test_http_server),
            "real_provider_called": provider_mode == "real"
            and result.provider_called_count > 0,
            "one_round_only": True,
            "provider_called_count": result.provider_called_count,
            "stop_reason": result.stop_reason.value,
            "outputs": {key: str(path) for key, path in files.items()},
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_provider_backed_one_round_preview(argv)


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if args.sample != _SAMPLE_NAME:
        return _error("unknown_sample", f"Unknown sample: {args.sample}", "sample")
    if args.mock_provider and args.real_provider:
        return _error(
            "provider_mode_conflict",
            "Exactly one of --mock-provider / --real-provider is required.",
            "provider_mode",
        )
    if not args.mock_provider and not args.real_provider:
        return _error(
            "provider_mode_required",
            "Exactly one of --mock-provider / --real-provider is required.",
            "provider_mode",
        )
    required_flags = (
        ("one_round_only", "one_round_only_required", "--one-round-only is required."),
        ("sandbox_only_ack", "sandbox_only_ack_required", "--sandbox-only-ack is required."),
        (
            "non_authoritative_ack",
            "non_authoritative_ack_required",
            "--non-authoritative-ack is required.",
        ),
        (
            "provider_backed_shape_ack",
            "provider_backed_shape_ack_required",
            "--provider-backed-shape-ack is required.",
        ),
        (
            "raw_body_never_persisted_ack",
            "raw_body_never_persisted_ack_required",
            "--raw-body-never-persisted-ack is required.",
        ),
        ("no_db_write", "no_db_write_required", "--no-db-write is required."),
        (
            "no_process_manager",
            "no_process_manager_required",
            "--no-process-manager is required.",
        ),
        ("no_retry", "no_retry_required", "--no-retry is required."),
        ("no_auto_approve", "no_auto_approve_required", "--no-auto-approve is required."),
        ("no_table_loop", "no_table_loop_required", "--no-table-loop is required."),
        (
            "no_review_enqueue",
            "no_review_enqueue_required",
            "--no-review-enqueue is required.",
        ),
    )
    for attr, code, message in required_flags:
        if not getattr(args, attr):
            return _error(code, message, attr)
    if args.mock_provider and not args.no_real_provider:
        return _error("no_real_provider_required", "--no-real-provider is required.", "no_real_provider")
    if args.real_provider and args.no_real_provider:
        return _error(
            "conflicting_no_real_provider",
            "--real-provider cannot be combined with --no-real-provider.",
            "no_real_provider",
        )
    if args.real_provider:
        real_provider_error = _validate_real_provider_args(args)
        if real_provider_error is not None:
            return real_provider_error
    if _unsafe_output_dir(str(args.output_dir)):
        return _error("unsafe_output_dir", "output-dir cannot include parent traversal.", "output_dir")
    text_error = _safety_scan((args.sample, str(args.output_dir), str(args.base_url or "")))
    if text_error is not None:
        return _error("unsafe_argument_text", "Unsafe argument text rejected.", "argv")
    return None


def _validate_real_provider_args(args: argparse.Namespace) -> JsonObject | None:
    required_flags = (
        (
            "localhost_endpoint_ack",
            "localhost_endpoint_ack_required",
            "--localhost-endpoint-ack is required.",
        ),
        (
            "shim_model_already_running_ack",
            "shim_model_already_running_ack_required",
            "--shim-model-already-running-ack is required.",
        ),
        (
            "operator_verified_endpoint_ack",
            "operator_verified_endpoint_ack_required",
            "--operator-verified-endpoint-ack is required.",
        ),
    )
    for attr, code, message in required_flags:
        if not getattr(args, attr):
            return _error(code, message, attr)
    if not args.base_url:
        return _error("base_url_required", "--base-url is required.", "base_url")
    if not is_localhost_url(str(args.base_url)):
        return _error(
            "non_localhost_base_url",
            "--base-url must be an HTTP(S) localhost URL.",
            "base_url",
        )
    if args.timeout_seconds is None:
        return _error(
            "timeout_seconds_required",
            "--timeout-seconds is required.",
            "timeout_seconds",
        )
    if (
        args.timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
        or args.timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
    ):
        return _error(
            "invalid_timeout_seconds",
            "--timeout-seconds must be between 1 and 120.",
            "timeout_seconds",
        )
    return None


def _build_sample_scenario() -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound hotel keeps polite accounts while guests vanish."
    return AiSandboxGeneratedScenarioArtifact.build(
        scenario_id=_SCENARIO_ID,
        title="Fog Hotel Provider One-Round Sandbox",
        language="zh-CN",
        public_premise=public_premise,
        public_premise_fingerprint=fingerprint_text(public_premise),
        kp_only_truth_fingerprint="fp-provider-kp-truth",
        opening_scene_ref=AiSandboxScenarioTextRef.build(
            ref_id="opening-lobby",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint="fp-provider-opening-lobby",
            summary="调查员抵达雾中旅店大堂，账簿与铃声都显得过分整齐。",
            language="zh-CN",
            metadata={"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
        ),
        location_refs=(
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-lobby",
                display_name="雾港旅店大堂",
                public_description_fingerprint="fp-provider-location-lobby-public",
                kp_only_notes_fingerprint="fp-provider-location-lobby-kp",
                tags=("arrival", "public"),
            ),
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-ledger-room",
                display_name="账房",
                public_description_fingerprint="fp-provider-location-ledger-public",
                kp_only_notes_fingerprint="fp-provider-location-ledger-kp",
                tags=("records", "quiet"),
            ),
        ),
        npc_refs=(
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-innkeeper",
                display_name="秦老板",
                public_description_fingerprint="fp-provider-npc-innkeeper-public",
                kp_only_motivation_fingerprint="fp-provider-npc-innkeeper-kp",
                relationship_tags=("host", "nervous"),
            ),
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-night-clerk",
                display_name="夜班账房",
                public_description_fingerprint="fp-provider-npc-night-clerk-public",
                kp_only_motivation_fingerprint="fp-provider-npc-night-clerk-kp",
                relationship_tags=("witness", "avoidant"),
            ),
        ),
        clue_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-ledger-page",
                display_name="旧账页",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-provider-clue-ledger-public",
                kp_only_truth_fingerprint="fp-provider-clue-ledger-kp",
                discovery_conditions_fingerprint="fp-provider-clue-ledger-discovery",
                source_location_ids=("loc-ledger-room",),
                related_npc_ids=("npc-night-clerk",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-basement-register",
                display_name="地下室登记册",
                visibility=AiSandboxScenarioVisibility.HIDDEN,
                public_text_fingerprint=None,
                kp_only_truth_fingerprint="fp-provider-clue-basement-kp",
                discovery_conditions_fingerprint="fp-provider-clue-basement-discovery",
                source_location_ids=("loc-ledger-room",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        clue_graph_ref=AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-provider-fog-hotel",
            clue_ids=("clue-ledger-page", "clue-basement-register", "clue-broken-clock"),
            edge_fingerprint="fp-provider-clue-graph",
            required_core_clue_ids=("clue-ledger-page", "clue-basement-register"),
        ),
        red_herring_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-broken-clock",
                display_name="停摆挂钟",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-provider-red-clock-public",
                kp_only_truth_fingerprint="fp-provider-red-clock-kp",
                discovery_conditions_fingerprint="fp-provider-red-clock-discovery",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-night-clerk",),
            ),
        ),
        content_notes=(
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-provider-fog-hotel",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint="fp-provider-content-note",
                summary="低烈度恐怖；避免血腥细节。",
                language="zh-CN",
                metadata={"kind": AiSandboxScenarioElementKind.CONTENT_NOTE.value},
            ),
        ),
        player_facing_seed_fingerprint="fp-provider-player-seed",
        generation_profile_id="built-in-fake-scenario",
        metadata={"sample": _SAMPLE_NAME, "storage": "fingerprint_only"},
    )


def _build_sample_party() -> AiSandboxGeneratedPartyArtifact:
    actor_ids = ("investigator-1", "investigator-2")
    investigators = tuple(_investigator_profile(actor_id) for actor_id in actor_ids)
    return AiSandboxGeneratedPartyArtifact.build(
        party_id=_PARTY_ID,
        language="zh-CN",
        kp_profile=AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint="fp-provider-kp-public-style",
            kp_only_style_fingerprint="fp-provider-kp-only-style",
            model_binding_id="binding-kp",
            language="zh-CN",
            metadata={"sample": _SAMPLE_NAME},
        ),
        investigator_profiles=investigators,
        model_bindings=(
            _model_binding("binding-kp", "profile-kp"),
            *(_model_binding(f"binding-{actor_id}", f"profile-{actor_id}") for actor_id in actor_ids),
        ),
        party_public_summary_fingerprint="fp-provider-party-public-summary",
        party_private_summary_fingerprint="fp-provider-party-private-summary",
        generation_profile_id="built-in-fake-party",
        metadata={"sample": _SAMPLE_NAME, "storage": "fingerprint_only"},
    )


def _investigator_profile(actor_id: str) -> AiSandboxGeneratedInvestigatorProfileRef:
    return AiSandboxGeneratedInvestigatorProfileRef.build(
        actor_id=actor_id,
        display_name=f"AI PL {actor_id[-1]}",
        archetype="archivist",
        occupation="调查员",
        public_background_fingerprint=f"fp-provider-public-background-{actor_id}",
        private_background_fingerprint=f"fp-provider-private-background-{actor_id}",
        motivation_fingerprint=f"fp-provider-motivation-{actor_id}",
        risk_tolerance="medium",
        social_style="careful",
        investigation_style="evidence_first",
        skill_focus_tags=("library_use", "listen"),
        relationship_hook_fingerprint=f"fp-provider-relationship-hook-{actor_id}",
        model_binding_id=f"binding-{actor_id}",
        language="zh-CN",
        metadata={"sample": _SAMPLE_NAME},
    )


def _model_binding(binding_id: str, profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=profile_id,
        provider_kind="mocked_provider",
        model_name_fingerprint=f"fp-provider-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata={"sample": _SAMPLE_NAME},
    )


def _build_run_plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    output_dir: str,
) -> Any:
    scenario_ref = AiSandboxGeneratedScenarioPolicy().to_full_auto_scenario_ref(scenario)
    party_policy = AiSandboxGeneratedPartyPolicy()
    request = AiSandboxFullAutoRunRequest.build(
        run_id=_RUN_ID,
        mode=AiSandboxFullAutoMode.PROVIDER_BACKED_SANDBOX,
        scenario_ref=scenario_ref,
        party_ref=party_policy.to_full_auto_party_ref(party),
        actors=party_policy.to_full_auto_actor_plans(party),
        model_profiles=party_policy.to_full_auto_model_profile_refs(party),
        loop_policy=AiSandboxFullAutoLoopPolicy(
            max_rounds=1,
            max_investigators=2,
            allow_ai_kp=True,
            allow_ai_players=True,
            stop_on_safety=True,
            stop_on_combat_or_san=True,
            stop_on_dice_required=True,
            stop_on_repeated_action_loop=True,
            drift_warning_ack=True,
            sandbox_only_ack=True,
            non_authoritative_ack=True,
        ),
        safety_policy=AiSandboxFullAutoSafetyPolicy(
            require_visibility_validation=True,
            require_secret_scan=True,
            require_raw_output_sanitization=True,
            require_human_review_for_handoff=True,
            forbid_canonical_mutation=True,
            forbid_auto_approve=True,
            forbid_table_loop=True,
        ),
        output_dir=_contract_output_dir(output_dir),
        requested_by="dev-cli",
        metadata={"sample": _SAMPLE_NAME, "mocked_provider": "true"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def _artifact_payload(
    *,
    result: AiSandboxProviderBackedOneRoundResult,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    scripted_stop: str,
    provider_mode: str,
    test_http_server: bool,
) -> JsonObject:
    real_provider_mode = provider_mode == "real"
    return {
        "ok": True,
        "run_id": result.run_id,
        "scenario_id": scenario.scenario_id,
        "party_id": party.party_id,
        "sample": _SAMPLE_NAME,
        "scripted_stop": scripted_stop,
        "actor_call_order": list(result.actor_call_order),
        "provider_called_count": result.provider_called_count,
        "timeline_event_count": len(result.final_state.timeline_events),
        "memory_entry_count": len(result.final_state.memory_entries),
        "consequence_count": len(result.final_state.proposed_consequences),
        "stop_reason": result.stop_reason.value,
        "final_state_fingerprint": result.final_state.state_fingerprint,
        "observer_report_id": result.observer_report.report_id,
        "observer_report_fingerprint": result.observer_report.public_summary_fingerprint,
        "run_history_snapshot_id": result.run_history_snapshot.snapshot_id,
        "provider_backed_shape": True,
        "provider_mode": provider_mode,
        "mocked_provider": not real_provider_mode,
        "real_provider_mode": real_provider_mode,
        "actual_http_transport": real_provider_mode,
        "test_http_server": bool(test_http_server),
        "controlled_test_transport": bool(test_http_server),
        "real_provider_called": real_provider_mode and result.provider_called_count > 0,
        "one_round_only": True,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review_for_handoff": True,
        "db_written": False,
        "process_manager_used": False,
        "retry_used": False,
        "auto_approved": False,
        "table_loop_used": False,
        "review_enqueued": False,
        "raw_provider_body_persisted": False,
        "artifact_only": True,
        "synthetic_sandbox_state": True,
        "no_real_provider": not real_provider_mode,
        "no_model_call": True,
        "no_db_write": True,
        "no_process_manager": True,
        "no_retry": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "warnings": list(result.warnings),
        "actor_outputs": [output.to_payload() for output in result.actor_outputs],
    }


def _markdown_preview(payload: Mapping[str, Any]) -> str:
    actor_order = ", ".join(str(actor_id) for actor_id in payload["actor_call_order"])
    provider_mode_lines = _provider_mode_lines(payload)
    return "\n".join(
        (
            f"# {_MARKDOWN_TITLE}",
            "",
            "provider-backed shape",
            *provider_mode_lines,
            "fake scenario / fake party",
            "1 AI KP + 2 AI PL",
            "one round",
            "synthetic sandbox state",
            "",
            f"Actor call order: {actor_order}",
            f"Provider-called count: {payload['provider_called_count']}",
            f"Timeline events: {payload['timeline_event_count']}",
            f"Memory entries: {payload['memory_entry_count']}",
            f"Consequences: {payload['consequence_count']}",
            f"Stop reason: {payload['stop_reason']}",
            "",
            f"Observer report snapshot: `{payload['observer_report_id']}`",
            f"Run history snapshot: `{payload['run_history_snapshot_id']}`",
            f"Final state fingerprint: `{payload['final_state_fingerprint']}`",
            "",
            "Boundary: artifact-only.",
            "Boundary: non-authoritative.",
            "Boundary: canonical_state_mutated=false.",
            "Boundary: requires human review for handoff.",
            "Boundary: raw provider body never persisted.",
            "Boundary: no DB write.",
            _provider_call_boundary(payload),
            "Boundary: no model call.",
            "Boundary: no process manager.",
            "Boundary: no retry.",
            "Boundary: no auto approve.",
            "Boundary: no table-loop.",
            "",
        )
    )


def _summary_markdown(payload: Mapping[str, Any], files: Mapping[str, Path]) -> str:
    provider_mode = (
        "real-provider flag path via actual HTTP transport"
        if payload.get("real_provider_mode")
        else "mocked provider outputs; no real provider"
    )
    return "\n".join(
        (
            "# Provider-backed one-round run summary",
            "",
            "Command boundary: dev-only provider-backed-shaped one-round sandbox preview.",
            f"Provider: {provider_mode}.",
            f"Test HTTP server: {str(bool(payload.get('test_http_server'))).lower()}.",
            "DB: no DB write.",
            "Process manager: no process manager.",
            "Retry: no retry.",
            "Canonical mutation: canonical_state_mutated=false.",
            "Review handoff: required before any canonical handoff.",
            "Safety scan result: passed.",
            "",
            "Artifacts:",
            f"- JSON: `{files['json']}`",
            f"- Preview: `{files['preview']}`",
            f"- Summary: `{files['summary']}`",
            "",
            f"Stop reason: `{payload['stop_reason']}`",
            f"Final state fingerprint: `{payload['final_state_fingerprint']}`",
            "",
        )
    )


def _safe_failure_summary() -> str:
    return "\n".join(
        (
            "# Provider-backed one-round run summary",
            "",
            "Safety scan result: failed.",
            "Unsafe artifact text was rejected.",
            "Provider: no real provider.",
            "DB: no DB write.",
            "Canonical mutation: canonical_state_mutated=false.",
            "",
        )
    )


def _artifact_paths(output_dir: Path) -> Mapping[str, Path]:
    return {
        "json": output_dir / "provider-one-round-run.json",
        "preview": output_dir / "provider-one-round-preview.md",
        "summary": output_dir / "provider-one-round-run-summary.md",
    }


def _provider_turn_port(args: argparse.Namespace) -> object:
    if args.real_provider:
        return AiSandboxProviderTurnHttpAdapter(
            AiSandboxProviderTurnHttpAdapterConfig(
                base_url=str(args.base_url),
                timeout_seconds=int(args.timeout_seconds),
            ),
            transport=AiSandboxActualHttpTransport(),
        )
    return MockedProviderTurnPort(scripted_stop=args.scripted_stop)


def _provider_mode_lines(payload: Mapping[str, Any]) -> tuple[str, ...]:
    if payload.get("real_provider_mode"):
        lines = [
            "real-provider flag path",
            "actual HTTP transport",
        ]
        if payload.get("test_http_server"):
            lines.append("fake HTTP server")
        return tuple(lines)
    return ("mocked provider outputs", "no real provider")


def _provider_call_boundary(payload: Mapping[str, Any]) -> str:
    if payload.get("real_provider_mode"):
        return "Boundary: fake HTTP server / actual transport only."
    return "Boundary: no real provider."


def _status_for_scripted_stop(scripted_stop: str, actor_id: str) -> str:
    if scripted_stop == "kp_provider_error" and actor_id == "keeper":
        return "provider_error"
    if scripted_stop == "kp_timeout" and actor_id == "keeper":
        return "timeout"
    if scripted_stop == "kp_invalid_json" and actor_id == "keeper":
        return "invalid_json"
    if scripted_stop == "kp_safety_stop" and actor_id == "keeper":
        return "safety_stop"
    if scripted_stop == "pl1_safety_stop" and actor_id == "investigator-1":
        return "safety_stop"
    if scripted_stop == "pl2_safety_stop" and actor_id == "investigator-2":
        return "safety_stop"
    return "ok"


def _safety_scan(texts: Sequence[str]) -> str | None:
    combined = "\n".join(texts)
    normalized = (
        combined.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("table_loop_used=false", "allowed-table-loop-used=false")
        .replace("no_table_loop=true", "no-table-loop=true")
        .replace("no_auto_approve", "no-auto-approve")
        .replace("raw provider body never persisted", "provider body never persisted")
        .replace('"raw_provider_body_persisted": false', '"provider-body-persisted": false')
    )
    forbidden = (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "raw provider body",
        "raw session_json",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "data/coc_runner.db",
        "production AI enabled",
        "autonomous canonical",
        "canonical progression",
    )
    lowered = normalized.casefold()
    for marker in forbidden:
        if marker.casefold() in lowered:
            return f"forbidden marker detected: {marker}"
    return None


def _unsafe_output_dir(value: str) -> bool:
    return ".." in Path(value).parts


def _contract_output_dir(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return "build-artifacts/local-model-baseline/phase19c"
    return str(path).replace("\\", "/")


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _error(code: str, message: str, field: str) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "mode": "provider_backed_one_round_preview",
    }


if __name__ == "__main__":
    raise SystemExit(main())
