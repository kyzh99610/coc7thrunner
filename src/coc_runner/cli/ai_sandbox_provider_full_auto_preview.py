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
from coc_runner.application.ai_sandbox_provider_full_auto_loop_service import (
    AiSandboxProviderFullAutoActorInput,
    AiSandboxProviderFullAutoLoopInput,
    AiSandboxProviderFullAutoLoopResult,
    AiSandboxProviderFullAutoLoopService,
    AiSandboxProviderFullAutoTurnOutput,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)


JsonObject = dict[str, Any]

REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "non_authoritative_ack": "--non-authoritative-ack",
    "no_db_write": "--no-db-write",
    "no_real_provider": "--no-real-provider",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
}

FORBIDDEN_MARKERS = (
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
)

MISLEADING_PHRASES = (
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "production UI route enabled",
)


class ScriptedMockProviderTurnPort:
    def __init__(
        self,
        *,
        scripted_status: str | None = None,
        scripted_actor_id: str = "keeper",
        scripted_round_index: int = 1,
        unsafe_marker: str | None = None,
        variant: str = "preview",
    ) -> None:
        self.scripted_status = scripted_status
        self.scripted_actor_id = scripted_actor_id
        self.scripted_round_index = scripted_round_index
        self.unsafe_marker = unsafe_marker
        self.variant = variant
        self.calls: list[AiSandboxProviderFullAutoActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderFullAutoActorInput,
    ) -> AiSandboxProviderFullAutoTurnOutput:
        self.calls.append(actor_input)
        status = "ok"
        if (
            self.scripted_status
            and actor_input.actor_id == self.scripted_actor_id
            and actor_input.round_index == self.scripted_round_index
        ):
            status = self.scripted_status
        summary = (
            self.unsafe_marker
            if self.unsafe_marker
            and actor_input.actor_id == self.scripted_actor_id
            and actor_input.round_index == self.scripted_round_index
            else f"mocked-safe-summary-{self.variant}-round-{actor_input.round_index}-{actor_input.actor_id}"
        )
        return AiSandboxProviderFullAutoTurnOutput.build(
            actor_id=actor_input.actor_id,
            role=actor_input.role,
            round_index=actor_input.round_index,
            status=status,
            safe_summary=summary,
            event_kind=(
                AiSandboxSyntheticEventKind.KP_NARRATION
                if actor_input.role == AiSandboxActorRole.KEEPER
                else AiSandboxSyntheticEventKind.PLAYER_INTENT
            ),
            metadata={"source": "scripted_mock_full_auto_preview"},
            raw_provider_body="mock-provider-body-not-persisted",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only provider-backed full-auto AI Sandbox preview. "
            "Uses a built-in scripted mock provider only; it does not call a real "
            "provider, write DB state, enqueue review, run table automation, or "
            "mutate canonical state."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--sample", required=True, choices=("fog-hotel-provider-full-auto",))
    parser.add_argument("--players", required=True, type=int)
    parser.add_argument("--max-rounds", required=True, type=int)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--mock-provider", action="store_true")
    parser.add_argument("--real-provider", action="store_true")
    parser.add_argument("--real-provider-base-url")
    parser.add_argument("--provider-base-url")
    parser.add_argument(
        "--script-stop",
        choices=(
            "provider_error",
            "timeout",
            "invalid_output",
            "safety_stop",
            "repeated_action_loop",
            "dice_required",
            "combat_or_san_required",
            "user_pause",
        ),
    )
    parser.add_argument("--script-stop-actor", default="keeper")
    parser.add_argument("--script-stop-round", default=1, type=int)
    parser.add_argument("--script-unsafe-marker")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_provider_full_auto_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    invalid = _validate_args(args)
    if invalid is not None:
        _write_error(errors, "provider_full_auto_preview_invalid_args", invalid[0], invalid[1])
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    scenario = build_fog_hotel_scenario()
    party = build_preview_party(args.players)
    plan = build_preview_run_plan(
        scenario=scenario,
        party=party,
        max_rounds=args.max_rounds,
        output_dir=output_dir,
    )
    scripted_status = args.script_stop
    if scripted_status == "repeated_action_loop":
        scripted_status = None
    port = ScriptedMockProviderTurnPort(
        scripted_status=scripted_status,
        scripted_actor_id=args.script_stop_actor,
        scripted_round_index=args.script_stop_round,
        unsafe_marker=args.script_unsafe_marker,
        variant=args.sample,
    )
    if args.script_stop == "repeated_action_loop":
        port = ScriptedMockProviderTurnPort(
            scripted_actor_id=args.script_stop_actor,
            scripted_round_index=args.script_stop_round,
            variant="repeat",
        )

    result = AiSandboxProviderFullAutoLoopService().run(
        AiSandboxProviderFullAutoLoopInput.build(
            run_plan=plan,
            scenario_artifact=scenario,
            party_artifact=party,
            provider_turn_port=port,
            metadata={"phase": "24b", "preview_mode": "mock_provider"},
        )
    )
    artifacts = build_preview_artifacts(
        args=args,
        plan_actor_order=tuple(actor.actor_id for actor in plan.actors_in_order),
        result=result,
    )
    unsafe_artifacts = _scan_artifact_payloads(artifacts)
    if unsafe_artifacts is not None:
        _write_error(
            errors,
            "provider_full_auto_preview_artifact_unsafe",
            unsafe_artifacts,
            "artifacts",
        )
        return 2

    json_path = output_dir / "provider-full-auto-run.json"
    preview_path = output_dir / "provider-full-auto-preview.md"
    summary_path = output_dir / "provider-full-auto-run-summary.md"
    json_path.write_text(
        json.dumps(artifacts["json"], ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    preview_path.write_text(str(artifacts["preview_markdown"]), encoding="utf-8")
    summary_path.write_text(str(artifacts["summary_markdown"]), encoding="utf-8")

    _write_json(
        output,
        {
            "ok": True,
            "sample": args.sample,
            "json_path": str(json_path),
            "preview_path": str(preview_path),
            "summary_path": str(summary_path),
            "run_id": result.run_id,
            "stop_reason": result.stop_reason.value,
            "provider_call_count": result.provider_called_count,
            "run_fingerprint": result.run_fingerprint,
            "mock_provider": True,
            "real_provider_touched": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_provider_full_auto_preview(argv)


def build_preview_artifacts(
    *,
    args: argparse.Namespace,
    plan_actor_order: tuple[str, ...],
    result: AiSandboxProviderFullAutoLoopResult,
) -> Mapping[str, Any]:
    timeline_rows = [
        {
            "event_id": event.event_id,
            "round_index": event.round_index,
            "actor_id": event.actor_id,
            "event_kind": event.event_kind.value,
            "summary_fingerprint": event.summary_fingerprint,
        }
        for event in result.final_state.timeline_events
    ]
    roster = [
        {
            "actor_id": actor.actor_id,
            "role": actor.role.value,
            "display_name": actor.display_name,
        }
        for actor in result.final_state.actor_states
    ]
    payload: JsonObject = {
        "run_id": result.run_id,
        "sample_id": args.sample,
        "players": args.players,
        "max_rounds": args.max_rounds,
        "actor_order": list(plan_actor_order),
        "actor_call_order": list(result.actor_call_order),
        "rounds_completed": result.rounds_completed,
        "stop_reason": result.stop_reason.value,
        "provider_call_count": result.provider_called_count,
        "retry_count": result.retry_count,
        "timeline_count": len(result.final_state.timeline_events),
        "memory_count": len(result.final_state.memory_entries),
        "consequence_count": len(result.final_state.proposed_consequences),
        "history_snapshot_metadata": {
            "snapshot_id": result.run_history_snapshot.snapshot_id,
            "report_id": result.observer_report.report_id,
            "not_canonical_session_snapshot": (
                result.run_history_snapshot.not_canonical_session_snapshot
            ),
        },
        "run_fingerprint": result.run_fingerprint,
        "state_fingerprint": result.final_state.state_fingerprint,
        "not_authoritative": result.not_authoritative,
        "canonical_state_mutated": result.canonical_state_mutated,
        "db_written": result.db_written,
        "review_enqueued": result.review_enqueued,
        "table_loop_used": result.table_loop_used,
        "behavior_memory_updated": result.behavior_memory_updated,
        "requires_human_review_for_handoff": result.requires_human_review_for_handoff,
        "mock_provider": True,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "roster": roster,
        "timeline": timeline_rows,
        "warnings": list(result.warnings),
    }
    return {
        "json": payload,
        "preview_markdown": render_preview_markdown(payload),
        "summary_markdown": render_summary_markdown(payload),
    }


def render_preview_markdown(payload: Mapping[str, Any]) -> str:
    roster = "\n".join(
        f"- {actor['role']}: {actor['display_name']} (`{actor['actor_id']}`)"
        for actor in payload["roster"]
    )
    timeline = "\n".join(
        f"- Round {event['round_index']} · {event['actor_id']} · {event['event_kind']} · "
        f"{event['summary_fingerprint']}"
        for event in payload["timeline"]
    ) or "- No timeline events were persisted because the run stopped before a safe turn."
    return "\n".join(
        (
            "# Provider-backed full-auto AI Sandbox preview",
            "",
            "Sandbox only. Not authoritative. Mock provider only.",
            "",
            "## AI KP + AI PL roster",
            roster,
            "",
            "## Round-by-round timeline",
            timeline,
            "",
            "## Observer summary",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- provider call count: `{payload['provider_call_count']}`",
            f"- timeline count: `{payload['timeline_count']}`",
            f"- memory count: `{payload['memory_count']}`",
            f"- consequence count: `{payload['consequence_count']}`",
            f"- run fingerprint: `{payload['run_fingerprint']}`",
            "",
            "## Safety boundary cards",
            "- Sandbox only",
            "- Not authoritative",
            "- No DB write",
            "- No real provider",
            "- No review enqueue",
            "- No canonical mutation",
            "- No table-loop",
            "- Requires human review for handoff",
            "",
        )
    )


def render_summary_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Provider full-auto run summary",
            "",
            f"- run id: `{payload['run_id']}`",
            f"- players: `{payload['players']}`",
            f"- max rounds: `{payload['max_rounds']}`",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- provider calls: `{payload['provider_call_count']}`",
            f"- retry count: `{payload['retry_count']}`",
            f"- actor order: `{', '.join(payload['actor_order'])}`",
            f"- run fingerprint: `{payload['run_fingerprint']}`",
            "- mock provider: `true`",
            "- real provider touched: `false`",
            "- raw provider body persisted: `false`",
            "- DB written: `false`",
            "- review enqueued: `false`",
            "- canonical state mutated: `false`",
            "- behavior memory update: `false`",
            "",
        )
    )


def build_preview_run_plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    max_rounds: int,
    output_dir: Path,
) -> Any:
    scenario_policy = AiSandboxGeneratedScenarioPolicy()
    party_policy = AiSandboxGeneratedPartyPolicy()
    request = AiSandboxFullAutoRunRequest.build(
        run_id="provider-full-auto-preview-run-001",
        mode=AiSandboxFullAutoMode.PROVIDER_BACKED_SANDBOX,
        scenario_ref=scenario_policy.to_full_auto_scenario_ref(scenario),
        party_ref=party_policy.to_full_auto_party_ref(party),
        actors=party_policy.to_full_auto_actor_plans(party),
        model_profiles=party_policy.to_full_auto_model_profile_refs(party),
        loop_policy=AiSandboxFullAutoLoopPolicy(
            max_rounds=max_rounds,
            max_investigators=4,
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
        output_dir="build-artifacts/local-model-baseline/phase24b",
        requested_by="dev-preview",
        metadata={"phase": "24b", "mock_provider": "true"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def build_fog_hotel_scenario() -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound hotel keeps its oldest room locked after midnight."
    return AiSandboxGeneratedScenarioArtifact.build(
        scenario_id="scenario-fog-hotel-provider-full-auto",
        title="Fog Hotel Provider Full-Auto Preview",
        language="zh-CN",
        public_premise=public_premise,
        public_premise_fingerprint=fingerprint_text(public_premise),
        kp_only_truth_fingerprint="fp-kp-only-fog-hotel-truth",
        opening_scene_ref=AiSandboxScenarioTextRef.build(
            ref_id="opening-fog-hotel-lobby",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint="fp-opening-fog-hotel-lobby",
            summary="The investigators reach a fogbound hotel lobby before midnight.",
            language="zh-CN",
            metadata={"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
        ),
        location_refs=(
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-fog-hotel-lobby",
                display_name="Fog Hotel Lobby",
                public_description_fingerprint="fp-location-public-fog-hotel-lobby",
                kp_only_notes_fingerprint="fp-location-kp-fog-hotel-lobby",
                tags=("arrival", "hotel"),
            ),
        ),
        npc_refs=(
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-night-clerk",
                display_name="Night Clerk Lin",
                public_description_fingerprint="fp-npc-public-night-clerk",
                kp_only_motivation_fingerprint="fp-npc-kp-night-clerk",
            ),
        ),
        clue_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-brass-key",
                display_name="Brass room key",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-clue-public-brass-key",
                kp_only_truth_fingerprint="fp-clue-kp-brass-key",
                discovery_conditions_fingerprint="fp-discovery-brass-key",
                source_location_ids=("loc-fog-hotel-lobby",),
                related_npc_ids=("npc-night-clerk",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-locked-register",
                display_name="Locked guest register",
                visibility=AiSandboxScenarioVisibility.HIDDEN,
                public_text_fingerprint=None,
                kp_only_truth_fingerprint="fp-clue-kp-locked-register",
                discovery_conditions_fingerprint="fp-discovery-locked-register",
                source_location_ids=("loc-fog-hotel-lobby",),
                related_npc_ids=("npc-night-clerk",),
            ),
        ),
        clue_graph_ref=AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-fog-hotel",
            clue_ids=("clue-brass-key", "clue-locked-register", "clue-damp-matchbook"),
            edge_fingerprint="fp-clue-graph-fog-hotel",
            required_core_clue_ids=("clue-brass-key", "clue-locked-register"),
        ),
        red_herring_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-damp-matchbook",
                display_name="Damp matchbook",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-red-public-damp-matchbook",
                kp_only_truth_fingerprint="fp-red-kp-damp-matchbook",
                discovery_conditions_fingerprint="fp-discovery-damp-matchbook",
                source_location_ids=("loc-fog-hotel-lobby",),
                related_npc_ids=("npc-night-clerk",),
            ),
        ),
        content_notes=(
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-fog-hotel",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint="fp-content-note-fog-hotel",
                summary="Low-intensity supernatural mystery.",
                language="zh-CN",
            ),
        ),
        player_facing_seed_fingerprint="fp-player-facing-fog-hotel-seed",
        generation_profile_id="provider-full-auto-preview-generator",
        metadata={"phase": "24b", "sample": "fog-hotel-provider-full-auto"},
    )


def build_preview_party(players: int) -> AiSandboxGeneratedPartyArtifact:
    actor_ids = tuple(f"investigator-{index}" for index in range(1, players + 1))
    return AiSandboxGeneratedPartyArtifact.build(
        party_id=f"party-provider-full-auto-preview-{players}pl",
        language="zh-CN",
        kp_profile=AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint="fp-preview-kp-public-style",
            kp_only_style_fingerprint="fp-preview-kp-only-style",
            model_binding_id="binding-kp",
            language="zh-CN",
        ),
        investigator_profiles=tuple(_investigator(actor_id) for actor_id in actor_ids),
        model_bindings=(
            _binding("binding-kp", "profile-kp"),
            *(_binding(f"binding-{actor_id}", f"profile-{actor_id}") for actor_id in actor_ids),
        ),
        party_public_summary_fingerprint="fp-preview-party-public-summary",
        party_private_summary_fingerprint="fp-preview-party-private-summary",
        generation_profile_id="party-generator-preview",
        metadata={"phase": "24b", "players": str(players)},
    )


def _investigator(actor_id: str) -> AiSandboxGeneratedInvestigatorProfileRef:
    return AiSandboxGeneratedInvestigatorProfileRef.build(
        actor_id=actor_id,
        display_name=f"AI PL {actor_id.rsplit('-', 1)[-1]}",
        archetype="archivist",
        occupation="researcher",
        public_background_fingerprint=f"fp-preview-public-{actor_id}",
        private_background_fingerprint=f"fp-preview-private-{actor_id}",
        motivation_fingerprint=f"fp-preview-motivation-{actor_id}",
        model_binding_id=f"binding-{actor_id}",
        risk_tolerance="medium",
        social_style="careful",
        investigation_style="evidence_first",
        skill_focus_tags=("library_use", "spot_hidden"),
        relationship_hook_fingerprint=f"fp-preview-hook-{actor_id}",
        language="zh-CN",
    )


def _binding(binding_id: str, model_profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=model_profile_id,
        provider_kind="mocked_provider",
        model_name_fingerprint=f"fp-preview-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata={"profile_kind": "mock_preview"},
    )


def _validate_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if not args.mock_provider:
        return ("Missing required mock provider flag.", "--mock-provider")
    if args.real_provider or args.real_provider_base_url or args.provider_base_url:
        return ("Real provider and base-url flags are forbidden in this preview.", "provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    if args.script_stop_round < 1:
        return ("--script-stop-round must be at least 1.", "--script-stop-round")
    missing_ack = _missing_required_ack(args)
    if missing_ack is not None:
        return (f"Missing required boundary acknowledgement: {missing_ack}", missing_ack)
    output_error = _validate_output_dir(Path(args.output_dir))
    if output_error is not None:
        return (output_error, "--output-dir")
    return None


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_output_dir(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
        return "Output path traversal is forbidden."
    return None


def _scan_artifact_payloads(artifacts: Mapping[str, Any]) -> str | None:
    text = "\n".join(_payload_string_values(artifacts))
    return _scan_forbidden_text(text)


def _payload_string_values(payload: Any) -> tuple[str, ...]:
    if isinstance(payload, str):
        return (payload,)
    if isinstance(payload, Mapping):
        values: list[str] = []
        for key, value in payload.items():
            values.append(str(key))
            values.extend(_payload_string_values(value))
        return tuple(values)
    if isinstance(payload, Sequence) and not isinstance(payload, (bytes, bytearray)):
        return tuple(value for item in payload for value in _payload_string_values(item))
    return ()


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    return None


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "No DB write": "db-not-written",
        "db_written": "db-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "No behavior memory update": "behavior-memory-not-updated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "Not authoritative": "not-authoritative-boundary",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "requires_human_review_for_handoff": "human-review-boundary-field",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str | None = None) -> None:
    _write_json(stream, {"ok": False, "error": {"code": code, "message": message, "field": field}})


if __name__ == "__main__":
    raise SystemExit(main())
