from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_full_auto_fake_loop_service import (
    AiSandboxFullAutoFakeLoopInput,
    AiSandboxFullAutoFakeLoopResult,
    AiSandboxFullAutoFakeLoopService,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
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


JsonObject = dict[str, Any]

_SAMPLE_NAME = "fog-hotel-full-auto"
_RUN_ID = "full-auto-fake-run-001"
_SCENARIO_ID = "scenario-fog-hotel-full-auto"
_PARTY_ID = "party-fog-hotel-full-auto"
_MARKDOWN_TITLE = "Full-auto fake sandbox preview"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only full-auto fake-model AI sandbox preview. This command "
            "does not call providers, start models, write DB state, enqueue review, "
            "approve actions, run table automation, or mutate canonical state."
        )
    )
    parser.add_argument("--sample", required=True)
    parser.add_argument("--players", type=int, required=True)
    parser.add_argument("--rounds", type=int, required=True)
    parser.add_argument(
        "--scripted-stop",
        choices=(
            "none",
            "max_rounds",
            "repeated_action_loop",
            "combat_or_san_required",
            "dice_required",
            "user_pause",
            "safety_stop",
        ),
        default="none",
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    parser.add_argument("--fake-model-only", action="store_true")
    parser.add_argument("--no-provider", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_full_auto_fake_preview(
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
    party = _build_sample_party(args.players)
    run_plan = _build_run_plan(
        scenario=scenario,
        party=party,
        players=args.players,
        rounds=args.rounds,
        output_dir=str(output_dir),
    )
    result = AiSandboxFullAutoFakeLoopService().run(
        AiSandboxFullAutoFakeLoopInput.build(
            run_plan=run_plan,
            scenario_artifact=scenario,
            party_artifact=party,
            scripted_seed=_scripted_seed(args.scripted_stop, args.rounds),
            metadata={"cli": "full_auto_fake_preview", "sample": args.sample},
        )
    )
    artifact_payload = _artifact_payload(
        result=result,
        run_plan=run_plan,
        scenario=scenario,
        party=party,
        players=args.players,
        rounds_requested=args.rounds,
    )
    files = _artifact_paths(output_dir)
    markdown = _markdown_preview(artifact_payload)
    summary = _summary_markdown(artifact_payload, files)
    safety_error = _safety_scan(
        (
            json.dumps(artifact_payload, ensure_ascii=False, sort_keys=True),
            markdown,
            summary,
        )
    )
    if safety_error is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        files["summary"].write_text(_safe_failure_summary(safety_error), encoding="utf-8")
        _write_json(errors, _error("unsafe_artifact_text", safety_error, "artifacts"))
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    files["json"].write_text(
        json.dumps(artifact_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    files["preview"].write_text(markdown, encoding="utf-8")
    files["summary"].write_text(summary, encoding="utf-8")

    stdout_payload = {
        "ok": True,
        "sample": args.sample,
        "players": args.players,
        "rounds_requested": args.rounds,
        "rounds_completed": result.rounds_completed,
        "stop_reason": result.stop_reason.value,
        "fake_model": True,
        "provider_called": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review_for_handoff": True,
        "outputs": {key: str(path) for key, path in files.items()},
    }
    _write_json(output, stdout_payload)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_full_auto_fake_preview(argv)


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if args.sample != _SAMPLE_NAME:
        return _error("unknown_sample", f"Unknown sample: {args.sample}", "sample")
    if args.players < 2:
        return _error("invalid_players", "players must be 2..4.", "players")
    if args.players > 4:
        return _error("invalid_players", "players must be 2..4.", "players")
    if args.rounds <= 0:
        return _error("invalid_rounds", "rounds must be 1..5.", "rounds")
    if args.rounds > 5:
        return _error("invalid_rounds", "rounds must be 1..5.", "rounds")
    required_flags = (
        ("sandbox_only_ack", "sandbox_only_ack_required", "--sandbox-only-ack is required."),
        (
            "non_authoritative_ack",
            "non_authoritative_ack_required",
            "--non-authoritative-ack is required.",
        ),
        ("drift_warning_ack", "drift_warning_ack_required", "--drift-warning-ack is required."),
        ("fake_model_only", "fake_model_only_required", "--fake-model-only is required."),
        ("no_provider", "no_provider_required", "--no-provider is required."),
        ("no_db_write", "no_db_write_required", "--no-db-write is required."),
        ("no_auto_approve", "no_auto_approve_required", "--no-auto-approve is required."),
        ("no_table_loop", "no_table_loop_required", "--no-table-loop is required."),
    )
    for attr, code, message in required_flags:
        if not getattr(args, attr):
            return _error(code, message, attr)
    if _unsafe_output_dir(str(args.output_dir)):
        return _error("unsafe_output_dir", "output-dir cannot include parent traversal.", "output_dir")
    text_error = _safety_scan((args.sample, str(args.output_dir)))
    if text_error is not None:
        return _error("unsafe_argument_text", text_error, "argv")
    return None


def _build_sample_scenario() -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound hotel keeps polite accounts while guests vanish."
    return AiSandboxGeneratedScenarioArtifact.build(
        scenario_id=_SCENARIO_ID,
        title="Fog Hotel Full-Auto Sandbox",
        language="zh-CN",
        public_premise=public_premise,
        public_premise_fingerprint=fingerprint_text(public_premise),
        kp_only_truth_fingerprint="fp-fog-hotel-kp-truth",
        opening_scene_ref=AiSandboxScenarioTextRef.build(
            ref_id="opening-lobby",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint="fp-opening-lobby",
            summary="调查员抵达雾中旅店大堂，账簿与铃声都显得过分整齐。",
            language="zh-CN",
            metadata={"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
        ),
        location_refs=(
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-lobby",
                display_name="雾港旅店大堂",
                public_description_fingerprint="fp-location-lobby-public",
                kp_only_notes_fingerprint="fp-location-lobby-kp",
                tags=("arrival", "public"),
            ),
            AiSandboxGeneratedLocationRef.build(
                location_id="loc-ledger-room",
                display_name="账房",
                public_description_fingerprint="fp-location-ledger-room-public",
                kp_only_notes_fingerprint="fp-location-ledger-room-kp",
                tags=("records", "quiet"),
            ),
        ),
        npc_refs=(
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-innkeeper",
                display_name="秦老板",
                public_description_fingerprint="fp-npc-innkeeper-public",
                kp_only_motivation_fingerprint="fp-npc-innkeeper-kp",
                relationship_tags=("host", "nervous"),
            ),
            AiSandboxGeneratedNpcRef.build(
                npc_id="npc-night-clerk",
                display_name="夜班账房",
                public_description_fingerprint="fp-npc-night-clerk-public",
                kp_only_motivation_fingerprint="fp-npc-night-clerk-kp",
                relationship_tags=("witness", "avoidant"),
            ),
        ),
        clue_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-ledger-page",
                display_name="旧账页",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-clue-ledger-page-public",
                kp_only_truth_fingerprint="fp-clue-ledger-page-kp",
                discovery_conditions_fingerprint="fp-clue-ledger-page-discovery",
                source_location_ids=("loc-ledger-room",),
                related_npc_ids=("npc-night-clerk",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-bell-pattern",
                display_name="柜台铃声规律",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-clue-bell-pattern-public",
                kp_only_truth_fingerprint="fp-clue-bell-pattern-kp",
                discovery_conditions_fingerprint="fp-clue-bell-pattern-discovery",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-innkeeper",),
            ),
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-basement-register",
                display_name="地下室登记册",
                visibility=AiSandboxScenarioVisibility.HIDDEN,
                public_text_fingerprint=None,
                kp_only_truth_fingerprint="fp-clue-basement-register-kp",
                discovery_conditions_fingerprint="fp-clue-basement-register-discovery",
                source_location_ids=("loc-ledger-room",),
                related_npc_ids=("npc-innkeeper",),
            ),
        ),
        clue_graph_ref=AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-fog-hotel",
            clue_ids=(
                "clue-ledger-page",
                "clue-bell-pattern",
                "clue-basement-register",
                "clue-broken-clock",
            ),
            edge_fingerprint="fp-fog-hotel-clue-graph",
            required_core_clue_ids=("clue-ledger-page", "clue-basement-register"),
        ),
        red_herring_refs=(
            AiSandboxGeneratedClueRef.build(
                clue_id="clue-broken-clock",
                display_name="停摆挂钟",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                public_text_fingerprint="fp-red-broken-clock-public",
                kp_only_truth_fingerprint="fp-red-broken-clock-kp",
                discovery_conditions_fingerprint="fp-red-broken-clock-discovery",
                source_location_ids=("loc-lobby",),
                related_npc_ids=("npc-night-clerk",),
            ),
        ),
        content_notes=(
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-fog-hotel",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint="fp-content-note-fog-hotel",
                summary="低烈度恐怖；避免血腥细节。",
                language="zh-CN",
                metadata={"kind": AiSandboxScenarioElementKind.CONTENT_NOTE.value},
            ),
        ),
        player_facing_seed_fingerprint="fp-fog-hotel-player-seed",
        generation_profile_id="built-in-fake-scenario",
        metadata={"sample": _SAMPLE_NAME, "storage": "fingerprint_only"},
    )


def _build_sample_party(players: int) -> AiSandboxGeneratedPartyArtifact:
    actor_ids = tuple(f"investigator-{index}" for index in range(1, players + 1))
    investigators = tuple(_investigator_profile(actor_id) for actor_id in actor_ids)
    return AiSandboxGeneratedPartyArtifact.build(
        party_id=_PARTY_ID,
        language="zh-CN",
        kp_profile=AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint="fp-kp-public-style",
            kp_only_style_fingerprint="fp-kp-only-style",
            model_binding_id="binding-kp",
            language="zh-CN",
            metadata={"sample": _SAMPLE_NAME},
        ),
        investigator_profiles=investigators,
        model_bindings=(
            _model_binding("binding-kp", "profile-kp"),
            *(_model_binding(f"binding-{actor_id}", f"profile-{actor_id}") for actor_id in actor_ids),
        ),
        party_public_summary_fingerprint="fp-party-public-summary",
        party_private_summary_fingerprint="fp-party-private-summary",
        generation_profile_id="built-in-fake-party",
        metadata={"sample": _SAMPLE_NAME, "storage": "fingerprint_only"},
    )


def _investigator_profile(actor_id: str) -> AiSandboxGeneratedInvestigatorProfileRef:
    return AiSandboxGeneratedInvestigatorProfileRef.build(
        actor_id=actor_id,
        display_name=f"AI PL {actor_id[-1]}",
        archetype="archivist",
        occupation="调查员",
        public_background_fingerprint=f"fp-public-background-{actor_id}",
        private_background_fingerprint=f"fp-private-background-{actor_id}",
        motivation_fingerprint=f"fp-motivation-{actor_id}",
        risk_tolerance="medium",
        social_style="careful",
        investigation_style="evidence_first",
        skill_focus_tags=("library_use", "listen"),
        relationship_hook_fingerprint=f"fp-relationship-hook-{actor_id}",
        model_binding_id=f"binding-{actor_id}",
        language="zh-CN",
        metadata={"sample": _SAMPLE_NAME},
    )


def _model_binding(binding_id: str, profile_id: str) -> AiSandboxGeneratedModelBindingRef:
    return AiSandboxGeneratedModelBindingRef.build(
        binding_id=binding_id,
        model_profile_id=profile_id,
        provider_kind="fake_model",
        model_name_fingerprint=f"fp-model-{binding_id}",
        temperature_profile="balanced",
        max_output_tokens=700,
        metadata={"sample": _SAMPLE_NAME},
    )


def _build_run_plan(
    *,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    players: int,
    rounds: int,
    output_dir: str,
) -> Any:
    scenario_ref = AiSandboxGeneratedScenarioPolicy().to_full_auto_scenario_ref(scenario)
    party_policy = AiSandboxGeneratedPartyPolicy()
    party_ref = party_policy.to_full_auto_party_ref(party)
    request = AiSandboxFullAutoRunRequest.build(
        run_id=_RUN_ID,
        mode=AiSandboxFullAutoMode.FAKE_MODEL,
        scenario_ref=scenario_ref,
        party_ref=party_ref,
        actors=party_policy.to_full_auto_actor_plans(party),
        model_profiles=party_policy.to_full_auto_model_profile_refs(party),
        loop_policy=AiSandboxFullAutoLoopPolicy(
            max_rounds=rounds,
            max_investigators=players,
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
        metadata={"sample": _SAMPLE_NAME, "fake_model": "true"},
    )
    return AiSandboxFullAutoRunPolicy().build_plan(request)


def _scripted_seed(scripted_stop: str, rounds: int) -> Mapping[str, str]:
    stop_round = str(1 if rounds <= 1 else 2)
    if scripted_stop in {"none", "max_rounds"}:
        return {}
    if scripted_stop == "repeated_action_loop":
        return {"repeated_action_loop_round": stop_round}
    if scripted_stop == "combat_or_san_required":
        return {"combat_or_san_required_round": stop_round}
    if scripted_stop == "dice_required":
        return {"dice_required_round": stop_round}
    if scripted_stop == "user_pause":
        return {"user_pause_round": stop_round}
    if scripted_stop == "safety_stop":
        return {"safety_stop_actor_id": "investigator-1", "safety_stop_round": "1"}
    return {}


def _artifact_payload(
    *,
    result: AiSandboxFullAutoFakeLoopResult,
    run_plan: Any,
    scenario: AiSandboxGeneratedScenarioArtifact,
    party: AiSandboxGeneratedPartyArtifact,
    players: int,
    rounds_requested: int,
) -> JsonObject:
    actor_order = [actor.actor_id for actor in run_plan.actors_in_order]
    return {
        "ok": True,
        "run_id": result.run_id,
        "scenario_id": scenario.scenario_id,
        "party_id": party.party_id,
        "sample": _SAMPLE_NAME,
        "players": players,
        "rounds_requested": rounds_requested,
        "rounds_completed": result.rounds_completed,
        "stop_reason": result.stop_reason.value,
        "actor_order": actor_order,
        "timeline_event_count": len(result.final_state.timeline_events),
        "memory_entry_count": len(result.final_state.memory_entries),
        "consequence_count": len(result.final_state.proposed_consequences),
        "final_state_fingerprint": result.final_state.state_fingerprint,
        "observer_report_id": result.observer_report.report_id,
        "observer_report_fingerprint": result.observer_report.public_summary_fingerprint,
        "run_history_snapshot_id": result.run_history_snapshot.snapshot_id,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review_for_handoff": True,
        "fake_model": True,
        "full_auto_sandbox": True,
        "synthetic_sandbox_state": True,
        "provider_called": False,
        "model_called": False,
        "db_written": False,
        "auto_approved": False,
        "table_loop_used": False,
        "no_db_write": True,
        "no_provider": True,
        "no_model_call": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "actor_outputs": [output.to_payload() for output in result.actor_outputs],
        "warnings": list(result.warnings),
    }


def _markdown_preview(payload: Mapping[str, Any]) -> str:
    actor_order = ", ".join(str(actor_id) for actor_id in payload["actor_order"])
    return "\n".join(
        (
            f"# {_MARKDOWN_TITLE}",
            "",
            f"Sample: `{payload['sample']}`",
            f"Run: `{payload['run_id']}`",
            f"Scenario: `{payload['scenario_id']}`",
            f"Party: `{payload['party_id']}`",
            "",
            f"AI KP + {payload['players']} AI PL",
            "fake-model only",
            "full-auto sandbox",
            "synthetic sandbox state",
            "",
            f"Actor order: {actor_order}",
            f"Rounds requested: {payload['rounds_requested']}",
            f"Rounds completed: {payload['rounds_completed']}",
            f"Timeline events: {payload['timeline_event_count']}",
            f"Memory entries: {payload['memory_entry_count']}",
            f"Consequences: {payload['consequence_count']}",
            f"Stop reason: {payload['stop_reason']}",
            "",
            f"Observer report fingerprint: `{payload['observer_report_fingerprint']}`",
            f"Run history snapshot id: `{payload['run_history_snapshot_id']}`",
            f"Final state fingerprint: `{payload['final_state_fingerprint']}`",
            "",
            "Boundary: not authoritative.",
            "Boundary: canonical_state_mutated=false.",
            "Boundary: requires human review for handoff.",
            "Boundary: no DB write.",
            "Boundary: no provider.",
            "Boundary: no model call.",
            "Boundary: no auto approve.",
            "Boundary: no table-loop.",
            "",
        )
    )


def _summary_markdown(payload: Mapping[str, Any], files: Mapping[str, Path]) -> str:
    return "\n".join(
        (
            "# Full-auto fake sandbox run summary",
            "",
            "Command boundary: dev-only fake-model full-auto sandbox preview.",
            "Safety scan result: passed.",
            "Provider: no provider.",
            "DB: no DB write.",
            "Canonical mutation: canonical_state_mutated=false.",
            "Review handoff: required before canonical progression.",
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


def _safe_failure_summary(reason: str) -> str:
    return "\n".join(
        (
            "# Full-auto fake sandbox run summary",
            "",
            "Safety scan result: failed.",
            f"Reason: `{reason}`",
            "Provider: no provider.",
            "DB: no DB write.",
            "Canonical mutation: canonical_state_mutated=false.",
            "",
        )
    )


def _artifact_paths(output_dir: Path) -> Mapping[str, Path]:
    return {
        "json": output_dir / "full-auto-fake-run.json",
        "preview": output_dir / "full-auto-fake-preview.md",
        "summary": output_dir / "full-auto-fake-run-summary.md",
    }


def _safety_scan(texts: Sequence[str]) -> str | None:
    combined = "\n".join(texts)
    normalized = (
        combined.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("table_loop_used=false", "allowed-table-loop-used=false")
        .replace("no_table_loop=true", "no-table-loop=true")
        .replace("no_auto_approve", "no-auto-approve")
    )
    forbidden = (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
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
    )
    lowered = normalized.lower()
    for marker in forbidden:
        if marker.lower() in lowered:
            return f"forbidden marker detected: {marker}"
    return None


def _unsafe_output_dir(value: str) -> bool:
    return ".." in Path(value).parts


def _contract_output_dir(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return "build-artifacts/local-model-baseline/phase18g"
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
        "mode": "full_auto_fake_model_preview",
    }


if __name__ == "__main__":
    raise SystemExit(main())
