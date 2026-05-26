from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
)
from coc_runner.application.ai_sandbox_provider_full_auto_loop_service import (
    AiSandboxProviderFullAutoActorInput,
    AiSandboxProviderFullAutoLoopInput,
    AiSandboxProviderFullAutoLoopResult,
    AiSandboxProviderFullAutoLoopService,
    AiSandboxProviderFullAutoTurnOutput,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    AiSandboxProviderGenerationPort,
    AiSandboxProviderGenerationProviderResult,
    AiSandboxProviderGenerationRequest,
    AiSandboxProviderGenerationResult,
    AiSandboxProviderGenerationService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)


JsonObject = dict[str, Any]

REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "generated_scenario_ack": "--generated-scenario-ack",
    "generated_party_ack": "--generated-party-ack",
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


class ScriptedGeneratedProviderPort(AiSandboxProviderGenerationPort):
    def __init__(
        self,
        *,
        players: int,
        scenario_status: str = "ok",
        party_status: str = "ok",
        scenario_invalid_output: bool = False,
        party_invalid_output: bool = False,
        scenario_unsafe_marker: str | None = None,
        party_unsafe_marker: str | None = None,
    ) -> None:
        self.players = players
        self.scenario_status = scenario_status
        self.party_status = party_status
        self.scenario_invalid_output = scenario_invalid_output
        self.party_invalid_output = party_invalid_output
        self.scenario_unsafe_marker = scenario_unsafe_marker
        self.party_unsafe_marker = party_unsafe_marker
        self.calls: list[str] = []

    def generate_scenario(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("scenario")
        premise = (
            self.scenario_unsafe_marker
            or "A fog-hotel corridor keeps changing room numbers after midnight."
        )
        return AiSandboxProviderGenerationProviderResult.build(
            status=self.scenario_status,
            safe_payload={
                "invalid_output": self.scenario_invalid_output,
                "scenario_id": "scenario-generated-fog-hotel-full-auto",
                "title": "Generated Fog Hotel Full-Auto Scenario",
                "public_premise": premise,
                "opening_scene": (
                    "The generated investigators meet under the buzzing hotel sign."
                ),
                "location_name": "Generated Fog Hotel Lobby",
                "npc_name": "Generated Night Clerk",
                "public_clue": "Numbered brass key",
            },
            raw_provider_body="generated-scenario-raw-body-not-persisted",
        )

    def generate_party(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("party")
        return AiSandboxProviderGenerationProviderResult.build(
            status=self.party_status,
            safe_payload={
                "invalid_output": self.party_invalid_output,
                "players": self.players,
                "roster_prefix": self.party_unsafe_marker or "Generated AI PL",
            },
            raw_provider_body="generated-party-raw-body-not-persisted",
        )


class ScriptedGeneratedLoopTurnPort:
    def __init__(
        self,
        *,
        scripted_status: str | None = None,
        scripted_actor_id: str = "keeper",
        scripted_round_index: int = 1,
        unsafe_marker: str | None = None,
    ) -> None:
        self.scripted_status = scripted_status
        self.scripted_actor_id = scripted_actor_id
        self.scripted_round_index = scripted_round_index
        self.unsafe_marker = unsafe_marker
        self.calls: list[AiSandboxProviderFullAutoActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderFullAutoActorInput,
    ) -> AiSandboxProviderFullAutoTurnOutput:
        self.calls.append(actor_input)
        is_scripted_turn = (
            actor_input.actor_id == self.scripted_actor_id
            and actor_input.round_index == self.scripted_round_index
        )
        status = self.scripted_status if is_scripted_turn and self.scripted_status else "ok"
        summary = (
            self.unsafe_marker
            if is_scripted_turn and self.unsafe_marker
            else (
                "generated-loop-safe-summary-"
                f"round-{actor_input.round_index}-{actor_input.actor_id}"
            )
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
            metadata={"source": "scripted_generated_provider_full_auto_preview"},
            raw_provider_body="generated-loop-raw-body-not-persisted",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only generated provider full-auto AI Sandbox preview. "
            "Uses built-in mocked generation and turn providers only."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--sample", required=True, choices=("generated-fog-hotel-full-auto",))
    parser.add_argument("--players", required=True, type=int)
    parser.add_argument("--max-rounds", required=True, type=int)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--mock-provider", action="store_true")
    parser.add_argument("--real-provider", action="store_true")
    parser.add_argument("--base-url")
    parser.add_argument("--real-provider-base-url")
    parser.add_argument("--provider-base-url")
    parser.add_argument("--script-scenario-stop", choices=("provider_error", "invalid_output", "safety_stop"))
    parser.add_argument("--script-party-stop", choices=("provider_error", "invalid_output", "safety_stop"))
    parser.add_argument(
        "--script-loop-stop",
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
    parser.add_argument("--script-loop-stop-actor", default="keeper")
    parser.add_argument("--script-loop-stop-round", default=1, type=int)
    parser.add_argument("--script-unsafe-marker")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--generated-scenario-ack", action="store_true")
    parser.add_argument("--generated-party-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_generated_provider_full_auto_preview(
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
        _write_error(errors, "generated_provider_full_auto_preview_invalid_args", invalid[0], invalid[1])
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generation_port = _generation_port(args)
    generation_result = AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(
            request_id="generated-provider-full-auto-preview-001",
            players=args.players,
            max_rounds=args.max_rounds,
            sample_id=args.sample,
            output_dir="build-artifacts/local-model-baseline/phase25b",
            metadata={"phase": "25b", "mock_provider": "true"},
        ),
        generation_port,
    )

    loop_result: AiSandboxProviderFullAutoLoopResult | None = None
    if _can_run_loop(generation_result):
        loop_result = AiSandboxProviderFullAutoLoopService().run(
            AiSandboxProviderFullAutoLoopInput.build(
                run_plan=generation_result.run_plan,
                scenario_artifact=generation_result.scenario_artifact,
                party_artifact=generation_result.party_artifact,
                provider_turn_port=_loop_turn_port(args),
                metadata={
                    "phase": "25b",
                    "generated_scenario": "true",
                    "generated_party": "true",
                },
            )
        )

    artifacts = build_integrated_artifacts(
        args=args,
        generation_result=generation_result,
        loop_result=loop_result,
    )
    unsafe_artifacts = _scan_artifact_payloads(artifacts)
    if unsafe_artifacts is not None:
        _write_error(
            errors,
            "generated_provider_full_auto_preview_artifact_unsafe",
            unsafe_artifacts,
            "artifacts",
        )
        return 2

    json_path = output_dir / "generated-provider-full-auto-run.json"
    preview_path = output_dir / "generated-provider-full-auto-preview.md"
    summary_path = output_dir / "generated-provider-full-auto-run-summary.md"
    json_path.write_text(
        json.dumps(artifacts["json"], ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    preview_path.write_text(str(artifacts["preview_markdown"]), encoding="utf-8")
    summary_path.write_text(str(artifacts["summary_markdown"]), encoding="utf-8")

    payload = artifacts["json"]
    _write_json(
        output,
        {
            "ok": True,
            "sample": args.sample,
            "json_path": str(json_path),
            "preview_path": str(preview_path),
            "summary_path": str(summary_path),
            "generation_id": payload["generation_id"],
            "run_id": payload["run_id"],
            "stop_reason": payload["stop_reason"],
            "generation_provider_call_count": payload["generation_provider_call_count"],
            "run_provider_call_count": payload["run_provider_call_count"],
            "total_provider_call_count": payload["total_provider_call_count"],
            "integrated_fingerprint": payload["integrated_fingerprint"],
            "mock_provider": True,
            "real_provider_touched": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_generated_provider_full_auto_preview(argv)


def build_integrated_artifacts(
    *,
    args: argparse.Namespace,
    generation_result: AiSandboxProviderGenerationResult,
    loop_result: AiSandboxProviderFullAutoLoopResult | None,
) -> Mapping[str, Any]:
    scenario = generation_result.scenario_artifact
    party = generation_result.party_artifact
    run_plan = generation_result.run_plan
    scenario_payload = _scenario_payload(scenario)
    party_payload = _party_payload(party)
    timeline_rows = _timeline_rows(loop_result)
    actor_order = (
        [actor.actor_id for actor in run_plan.actors_in_order]
        if run_plan is not None
        else []
    )
    stop_reason = (
        loop_result.stop_reason.value
        if loop_result is not None
        else (
            generation_result.stop_reason.value
            if generation_result.stop_reason is not None
            else AiSandboxFullAutoStopReason.SAFETY_STOP.value
        )
    )
    run_fingerprint = loop_result.run_fingerprint if loop_result is not None else ""
    payload: JsonObject = {
        "generation_id": generation_result.request_id,
        "sample_id": args.sample,
        "scenario_artifact_ref": scenario_payload["scenario_id"],
        "scenario_artifact_fingerprint": scenario_payload["scenario_artifact_fingerprint"],
        "party_artifact_ref": party_payload["party_id"],
        "party_artifact_fingerprint": party_payload["party_artifact_fingerprint"],
        "generated_scenario_public_premise": scenario_payload["public_premise"],
        "generated_scenario_public_premise_fingerprint": scenario_payload[
            "public_premise_fingerprint"
        ],
        "kp_only_truth_fingerprint": scenario_payload["kp_only_truth_fingerprint"],
        "party_roster": party_payload["roster"],
        "player_private_preview_actor_ids": party_payload["player_private_preview_actor_ids"],
        "run_id": loop_result.run_id if loop_result is not None else _run_id(generation_result),
        "players": args.players,
        "max_rounds": args.max_rounds,
        "actor_order": actor_order,
        "actor_call_order": list(loop_result.actor_call_order) if loop_result else [],
        "stop_reason": stop_reason,
        "generation_provider_call_count": generation_result.provider_called_count,
        "run_provider_call_count": loop_result.provider_called_count if loop_result else 0,
        "total_provider_call_count": (
            generation_result.provider_called_count
            + (loop_result.provider_called_count if loop_result else 0)
        ),
        "retry_count": loop_result.retry_count if loop_result else 0,
        "timeline_count": len(timeline_rows),
        "memory_count": len(loop_result.final_state.memory_entries) if loop_result else 0,
        "consequence_count": (
            len(loop_result.final_state.proposed_consequences) if loop_result else 0
        ),
        "run_fingerprint": run_fingerprint,
        "generation_fingerprint": generation_result.generation_fingerprint,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "requires_human_review_for_handoff": True,
        "mock_provider": True,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "generation_valid": generation_result.validation.is_valid,
        "loop_ran": loop_result is not None,
        "timeline": timeline_rows,
        "observer_summary": _observer_summary(loop_result, stop_reason),
        "generation_validation": generation_result.validation.to_payload(),
        "warnings": list(loop_result.warnings) if loop_result else [],
    }
    payload["integrated_fingerprint"] = stable_fingerprint(
        {
            "generation_fingerprint": payload["generation_fingerprint"],
            "run_fingerprint": payload["run_fingerprint"],
            "scenario": payload["scenario_artifact_fingerprint"],
            "party": payload["party_artifact_fingerprint"],
            "stop_reason": payload["stop_reason"],
        }
    )
    return {
        "json": payload,
        "preview_markdown": render_preview_markdown(payload),
        "summary_markdown": render_summary_markdown(payload),
    }


def render_preview_markdown(payload: Mapping[str, Any]) -> str:
    roster = "\n".join(
        f"- {actor['role']}: {actor['display_name']} (`{actor['actor_id']}`)"
        for actor in payload["party_roster"]
    ) or "- No generated party was available."
    timeline = "\n".join(
        f"- Round {event['round_index']} · {event['actor_id']} · {event['event_kind']} · "
        f"{event['summary_fingerprint']}"
        for event in payload["timeline"]
    ) or "- No timeline events were persisted because generation or loop stopped safely."
    return "\n".join(
        (
            "# Generated provider-backed full-auto AI Sandbox preview",
            "",
            "Sandbox only. Generated scenario. Generated party. Mock provider only.",
            "",
            "## Generated scenario premise",
            str(payload["generated_scenario_public_premise"] or "Unavailable after safe stop."),
            "",
            "## AI KP + AI PL roster",
            roster,
            "",
            "## Round-by-round timeline",
            timeline,
            "",
            "## Observer summary",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- generation provider call count: `{payload['generation_provider_call_count']}`",
            f"- run provider call count: `{payload['run_provider_call_count']}`",
            f"- total provider call count: `{payload['total_provider_call_count']}`",
            f"- timeline count: `{payload['timeline_count']}`",
            f"- memory count: `{payload['memory_count']}`",
            f"- consequence count: `{payload['consequence_count']}`",
            f"- generation fingerprint: `{payload['generation_fingerprint']}`",
            f"- run fingerprint: `{payload['run_fingerprint']}`",
            f"- integrated fingerprint: `{payload['integrated_fingerprint']}`",
            "",
            "## Safety boundary cards",
            "- Sandbox only",
            "- Generated scenario",
            "- Generated party",
            "- Mock provider only",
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
            "# Generated provider full-auto run summary",
            "",
            f"- generation id: `{payload['generation_id']}`",
            f"- run id: `{payload['run_id']}`",
            f"- players: `{payload['players']}`",
            f"- max rounds: `{payload['max_rounds']}`",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- generation provider calls: `{payload['generation_provider_call_count']}`",
            f"- run provider calls: `{payload['run_provider_call_count']}`",
            f"- total provider calls: `{payload['total_provider_call_count']}`",
            f"- retry count: `{payload['retry_count']}`",
            f"- actor order: `{', '.join(payload['actor_order'])}`",
            f"- mock provider: `{str(bool(payload['mock_provider'])).lower()}`",
            "- real provider touched: `false`",
            "- raw provider body persisted: `false`",
            "- DB written: `false`",
            "- review enqueued: `false`",
            "- canonical state mutated: `false`",
            "- behavior memory update: `false`",
            "",
        )
    )


def _validate_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if not args.mock_provider:
        return ("--mock-provider is required for this preview.", "--mock-provider")
    if args.real_provider or args.base_url or args.real_provider_base_url or args.provider_base_url:
        return ("Real-provider/base-url flags are forbidden in this preview.", "provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    if args.script_loop_stop_round < 1:
        return ("--script-loop-stop-round must be at least 1.", "--script-loop-stop-round")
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


def _generation_port(args: argparse.Namespace) -> ScriptedGeneratedProviderPort:
    scenario_status = _scripted_generation_status(args.script_scenario_stop)
    party_status = _scripted_generation_status(args.script_party_stop)
    unsafe_marker = str(args.script_unsafe_marker) if args.script_unsafe_marker else None
    return ScriptedGeneratedProviderPort(
        players=args.players,
        scenario_status=scenario_status,
        party_status=party_status,
        scenario_invalid_output=args.script_scenario_stop == "invalid_output",
        party_invalid_output=args.script_party_stop == "invalid_output",
        scenario_unsafe_marker=(
            unsafe_marker or "raw_context"
            if args.script_scenario_stop == "safety_stop"
            else None
        ),
        party_unsafe_marker=(
            unsafe_marker or "raw_context"
            if args.script_party_stop == "safety_stop"
            else None
        ),
    )


def _scripted_generation_status(value: str | None) -> str:
    if value in {None, "invalid_output", "safety_stop"}:
        return "ok"
    return str(value)


def _loop_turn_port(args: argparse.Namespace) -> ScriptedGeneratedLoopTurnPort:
    scripted_status = None if args.script_loop_stop == "repeated_action_loop" else args.script_loop_stop
    unsafe_marker = (
        str(args.script_unsafe_marker)
        if args.script_unsafe_marker and args.script_loop_stop == "safety_stop"
        else None
    )
    return ScriptedGeneratedLoopTurnPort(
        scripted_status=scripted_status,
        scripted_actor_id=args.script_loop_stop_actor,
        scripted_round_index=args.script_loop_stop_round,
        unsafe_marker=unsafe_marker,
    )


def _can_run_loop(result: AiSandboxProviderGenerationResult) -> bool:
    return (
        result.validation.is_valid
        and result.scenario_artifact is not None
        and result.party_artifact is not None
        and result.run_plan is not None
        and result.run_plan.can_start
    )


def _scenario_payload(scenario: Any) -> JsonObject:
    if scenario is None:
        return {
            "scenario_id": None,
            "scenario_artifact_fingerprint": "",
            "public_premise": "",
            "public_premise_fingerprint": "",
            "kp_only_truth_fingerprint": "",
        }
    return {
        "scenario_id": scenario.scenario_id,
        "scenario_artifact_fingerprint": stable_fingerprint(scenario.to_payload()),
        "public_premise": scenario.public_premise,
        "public_premise_fingerprint": scenario.public_premise_fingerprint,
        "kp_only_truth_fingerprint": scenario.kp_only_truth_fingerprint,
    }


def _party_payload(party: Any) -> JsonObject:
    if party is None:
        return {
            "party_id": None,
            "party_artifact_fingerprint": "",
            "roster": [],
            "player_private_preview_actor_ids": [],
        }
    roster = []
    if party.kp_profile is not None:
        roster.append(
            {
                "actor_id": party.kp_profile.actor_id,
                "role": "keeper",
                "display_name": party.kp_profile.display_name,
            }
        )
    roster.extend(
        {
            "actor_id": profile.actor_id,
            "role": "player",
            "display_name": profile.display_name,
        }
        for profile in party.investigator_profiles
    )
    return {
        "party_id": party.party_id,
        "party_artifact_fingerprint": stable_fingerprint(party.to_payload()),
        "roster": roster,
        "player_private_preview_actor_ids": [
            profile.actor_id for profile in party.investigator_profiles
        ],
    }


def _timeline_rows(loop_result: AiSandboxProviderFullAutoLoopResult | None) -> list[JsonObject]:
    if loop_result is None:
        return []
    return [
        {
            "event_id": event.event_id,
            "round_index": event.round_index,
            "actor_id": event.actor_id,
            "event_kind": event.event_kind.value,
            "summary_fingerprint": event.summary_fingerprint,
        }
        for event in loop_result.final_state.timeline_events
    ]


def _observer_summary(
    loop_result: AiSandboxProviderFullAutoLoopResult | None,
    stop_reason: str,
) -> JsonObject:
    if loop_result is None:
        return {"status": "loop_not_run", "stop_reason": stop_reason}
    return {
        "report_id": loop_result.observer_report.report_id,
        "stop_reason": stop_reason,
        "not_authoritative": loop_result.observer_report.not_authoritative,
    }


def _run_id(generation_result: AiSandboxProviderGenerationResult) -> str | None:
    if generation_result.run_request is None:
        return None
    return generation_result.run_request.run_id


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
