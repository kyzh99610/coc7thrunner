from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
    is_localhost_url,
)
from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)
from coc_runner.application.ai_sandbox_display_locale import (
    DEFAULT_DISPLAY_LOCALE,
    SUPPORTED_DISPLAY_LOCALES,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
)
from coc_runner.application.ai_sandbox_clue_graph_consistency import (
    build_clue_graph_consistency,
)
from coc_runner.application.ai_sandbox_investigation_continuity_ledger import (
    build_investigation_continuity_ledger,
    build_ledger_updates_by_round,
    ledger_item_counts,
)
from coc_runner.application.ai_sandbox_npc_claim_memory import build_npc_claim_memory
from coc_runner.application.ai_sandbox_observer_narration import (
    build_observer_narration,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    MAX_DRY_RUN_TIMEOUT_SECONDS,
    MIN_DRY_RUN_TIMEOUT_SECONDS,
    AiSandboxLiveDryRunTransportError,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_local_provider_preset import (
    SUPPORTED_LOCAL_PROVIDER_PRESETS,
    build_local_provider_request,
    extract_local_provider_json,
    local_provider_request_shape,
    local_provider_response_shape,
    validate_local_provider_preset,
)
from coc_runner.application.ai_sandbox_local_scenario_pack import (
    compact_scenario_pack_context,
    load_local_scenario_pack,
    scenario_pack_context_json,
    scenario_pack_metadata,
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
    DEFAULT_GENERATED_SEED,
    DEFAULT_GENERATED_VARIANT,
    SUPPORTED_GENERATED_VARIANTS,
    generated_variant_fingerprint,
    is_safe_generated_seed,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxSyntheticEventKind,
)
from coc_runner.application.ai_sandbox_replay_battle_log import (
    annotate_timeline_with_turn_summaries,
    build_replay_battle_log,
)
from coc_runner.application.ai_sandbox_replay_highlights import (
    build_operator_replay_highlights,
)
from coc_runner.application.ai_sandbox_turn_action_semantics import (
    summarize_action_semantics,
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

REAL_PROVIDER_ACK_FLAGS = {
    "localhost_provider_ack": "--localhost-provider-ack",
    "shim_model_already_running_ack": "--shim-model-already-running-ack",
    "operator_verified_endpoint_ack": "--operator-verified-endpoint-ack",
    "raw_body_never_persisted_ack": "--raw-body-never-persisted-ack",
    "no_process_manager": "--no-process-manager",
    "no_retry": "--no-retry",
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
        variant: str = DEFAULT_GENERATED_VARIANT,
        seed: str = DEFAULT_GENERATED_SEED,
        scenario_invalid_output: bool = False,
        party_invalid_output: bool = False,
        scenario_unsafe_marker: str | None = None,
        party_unsafe_marker: str | None = None,
    ) -> None:
        self.players = players
        self.variant = variant
        self.seed = seed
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
        safe_payload: JsonObject = {"invalid_output": self.scenario_invalid_output}
        if self.scenario_unsafe_marker:
            safe_payload["public_premise"] = self.scenario_unsafe_marker
        return AiSandboxProviderGenerationProviderResult.build(
            status=self.scenario_status,
            safe_payload=safe_payload,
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
                **({"roster_prefix": self.party_unsafe_marker} if self.party_unsafe_marker else {}),
            },
            raw_provider_body="generated-party-raw-body-not-persisted",
        )


class ScriptedGeneratedLoopTurnPort:
    def __init__(
        self,
        *,
        variant: str = DEFAULT_GENERATED_VARIANT,
        scripted_status: str | None = None,
        scripted_actor_id: str = "keeper",
        scripted_round_index: int = 1,
        unsafe_marker: str | None = None,
    ) -> None:
        self.variant = variant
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
            metadata={
                "source": "scripted_generated_provider_full_auto_preview",
                **_scripted_rule_cue_metadata(actor_input, variant=self.variant),
            },
            raw_provider_body="generated-loop-raw-body-not-persisted",
        )


class RealProviderShapedGeneratedHttpPort(AiSandboxProviderGenerationPort):
    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: int,
        test_http_server: bool,
        provider_preset: str | None = None,
        provider_model: str | None = None,
        transport: AiSandboxActualHttpTransport | None = None,
    ) -> None:
        self._base_url = base_url
        self._timeout_seconds = timeout_seconds
        self._test_http_server = test_http_server
        self._provider_preset = validate_local_provider_preset(provider_preset)
        self._provider_model = str(provider_model or "").strip()
        self._transport = transport or AiSandboxActualHttpTransport()
        self.calls: list[str] = []

    def generate_scenario(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("scenario")
        return self._post_generation("scenario", request_context)

    def generate_party(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        self.calls.append("party")
        return self._post_generation("party", request_context)

    def _post_generation(
        self,
        request_type: str,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        provider_payload = {
            "request_type": request_type,
            "request_context": dict(request_context),
            "request_metadata": {
                "adapter": "generated_full_auto_real_provider_flag_http_transport",
                "provider_body_persisted": False,
                "raw_body_never_persisted": True,
                "not_authoritative": True,
                "test_http_server": self._test_http_server,
                "provider_preset": self._provider_preset or "project-safe-json",
                "provider_request_shape": local_provider_request_shape(
                    self._provider_preset
                ),
                "provider_response_shape": local_provider_response_shape(
                    self._provider_preset
                ),
                "provider_model": self._provider_model,
                "provider_model_not_required": (
                    self._provider_preset == "llama-cpp-completion"
                ),
            },
        }
        if self._provider_preset is not None:
            provider_payload = build_local_provider_request(
                preset=self._provider_preset,
                request_type=request_type,
                request_payload=provider_payload,
                provider_model=self._provider_model or None,
            )
        try:
            response = self._transport.post_json(
                self._base_url,
                provider_payload,
                self._timeout_seconds,
            )
        except AiSandboxLiveDryRunTransportTimeout:
            return _safe_generation_failure("timeout")
        except AiSandboxLiveDryRunTransportError as exc:
            return _safe_generation_failure(_safe_provider_status(exc.code))
        except (OSError, TimeoutError):
            return _safe_generation_failure("endpoint_unavailable")

        if response.status_code < 200 or response.status_code >= 300:
            return _safe_generation_failure(
                _safe_provider_status(response.error_code or "provider_error")
            )
        if response.json_body is None:
            return _safe_generation_failure(
                _safe_provider_status(response.error_code or "invalid_output")
            )
        if _scan_forbidden_text(
            json.dumps(response.json_body, ensure_ascii=False, sort_keys=True)
        ):
            return _safe_generation_failure("safety_stop")

        if self._provider_preset is not None:
            extracted = extract_local_provider_json(
                preset=self._provider_preset,
                response_json=response.json_body,
                request_type=request_type,
            )
            if not extracted.ok or extracted.payload is None:
                return _safe_generation_failure(
                    _safe_provider_status(extracted.error_code or "invalid_output"),
                    diagnostics=extracted.diagnostics,
                )
            response_payload = extracted.payload
            diagnostics = extracted.diagnostics
        else:
            response_payload = response.json_body
            diagnostics = None

        status = _safe_provider_status(response_payload.get("status") or "ok")
        if status != "ok":
            return _safe_generation_failure(status, diagnostics=diagnostics)
        safe_payload = response_payload.get("safe_payload")
        if not isinstance(safe_payload, Mapping):
            return _safe_generation_failure("invalid_output", diagnostics=diagnostics)
        return AiSandboxProviderGenerationProviderResult.build(
            status="ok",
            safe_payload=safe_payload,
            raw_provider_body=None,
            diagnostics=diagnostics,
        )


class RealProviderShapedGeneratedLoopHttpTurnPort:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: int,
        test_http_server: bool,
        provider_preset: str | None = None,
        provider_model: str | None = None,
        transport: AiSandboxActualHttpTransport | None = None,
    ) -> None:
        self._base_url = base_url
        self._timeout_seconds = timeout_seconds
        self._test_http_server = test_http_server
        self._provider_preset = validate_local_provider_preset(provider_preset)
        self._provider_model = str(provider_model or "").strip()
        self._transport = transport or AiSandboxActualHttpTransport()
        self.calls: list[AiSandboxProviderFullAutoActorInput] = []

    def run_actor_turn(
        self,
        actor_input: AiSandboxProviderFullAutoActorInput,
    ) -> AiSandboxProviderFullAutoTurnOutput:
        self.calls.append(actor_input)
        provider_payload = _http_turn_payload(
            actor_input,
            test_http_server=self._test_http_server,
            provider_preset=self._provider_preset,
            provider_model=self._provider_model,
        )
        if self._provider_preset is not None:
            provider_payload = build_local_provider_request(
                preset=self._provider_preset,
                request_type="loop_turn",
                request_payload=provider_payload,
                provider_model=self._provider_model or None,
            )
        try:
            response = self._transport.post_json(
                self._base_url,
                provider_payload,
                self._timeout_seconds,
            )
        except AiSandboxLiveDryRunTransportTimeout:
            return _safe_http_turn_failure(actor_input, "timeout")
        except AiSandboxLiveDryRunTransportError as exc:
            return _safe_http_turn_failure(actor_input, _safe_provider_status(exc.code))
        except (OSError, TimeoutError):
            return _safe_http_turn_failure(actor_input, "endpoint_unavailable")

        if response.status_code < 200 or response.status_code >= 300:
            return _safe_http_turn_failure(
                actor_input,
                _safe_provider_status(response.error_code or "provider_error"),
            )
        if response.json_body is None:
            return _safe_http_turn_failure(
                actor_input,
                _safe_provider_status(response.error_code or "invalid_output"),
            )
        if _scan_forbidden_text(
            json.dumps(response.json_body, ensure_ascii=False, sort_keys=True)
        ):
            return _safe_http_turn_failure(actor_input, "safety_stop")

        if self._provider_preset is not None:
            extracted = extract_local_provider_json(
                preset=self._provider_preset,
                response_json=response.json_body,
                request_type="loop_turn",
                actor_id=actor_input.actor_id,
                actor_role=actor_input.role.value,
            )
            if not extracted.ok or extracted.payload is None:
                return _safe_http_turn_failure(
                    actor_input,
                    _safe_provider_status(extracted.error_code or "invalid_output"),
                    diagnostics=extracted.diagnostics,
                )
            response_payload = extracted.payload
            diagnostics = extracted.diagnostics
        else:
            response_payload = response.json_body
            diagnostics = None

        status = _safe_provider_status(response_payload.get("status") or "ok")
        summary = str(response_payload.get("safe_summary") or "").strip()
        if status == "ok" and not summary:
            return _safe_http_turn_failure(
                actor_input,
                "invalid_output",
                diagnostics=diagnostics,
            )
        if status != "ok":
            return _safe_http_turn_failure(
                actor_input,
                status,
                diagnostics=diagnostics,
            )
        response_metadata = (
            dict(response_payload.get("metadata") or {})
            if isinstance(response_payload.get("metadata"), Mapping)
            else {}
        )

        return AiSandboxProviderFullAutoTurnOutput.build(
            actor_id=actor_input.actor_id,
            role=actor_input.role,
            round_index=actor_input.round_index,
            status="ok",
            safe_summary=summary,
            event_kind=_event_kind(response_payload.get("event_kind"), actor_input.role),
            metadata={
                "source": "generated_full_auto_real_provider_flag_http_turn_port",
                **response_metadata,
                "actual_http_transport": "true",
                "test_http_server": str(self._test_http_server).lower(),
                "provider_body_persisted": "false",
                "provider_preset": self._provider_preset or "project-safe-json",
                "provider_request_shape": local_provider_request_shape(
                    self._provider_preset
                ),
                "provider_response_shape": local_provider_response_shape(
                    self._provider_preset
                ),
                "provider_model": self._provider_model,
                "provider_model_not_required": str(
                    self._provider_preset == "llama-cpp-completion"
                ).lower(),
            },
            raw_provider_body=None,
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
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--variant", default=DEFAULT_GENERATED_VARIANT)
    parser.add_argument("--seed", default=DEFAULT_GENERATED_SEED)
    parser.add_argument("--players", required=True, type=int)
    parser.add_argument("--max-rounds", required=True, type=int)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--local-scenario-pack")
    parser.add_argument("--mock-provider", action="store_true")
    parser.add_argument("--real-provider", action="store_true")
    parser.add_argument("--provider-preset")
    parser.add_argument("--provider-model")
    parser.add_argument("--provider-model-source")
    parser.add_argument("--base-url")
    parser.add_argument("--timeout-seconds", type=int)
    parser.add_argument("--localhost-provider-ack", action="store_true")
    parser.add_argument("--shim-model-already-running-ack", action="store_true")
    parser.add_argument("--operator-verified-endpoint-ack", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-process-manager", action="store_true")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--test-http-server", action="store_true")
    parser.add_argument("--real-provider-base-url")
    parser.add_argument("--provider-base-url")
    parser.add_argument("--script-scenario-stop", choices=("provider_error", "invalid_output", "safety_stop"))
    parser.add_argument("--script-party-stop", choices=("provider_error", "invalid_output", "safety_stop"))
    parser.add_argument("--player-archetype", action="append")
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

    try:
        scenario_pack_payload = (
            load_local_scenario_pack(Path(args.local_scenario_pack))
            if args.local_scenario_pack
            else {}
        )
    except ValueError as exc:
        _write_error(
            errors,
            "generated_provider_full_auto_preview_invalid_scenario_pack",
            str(exc),
            "--local-scenario-pack",
        )
        return 2
    scenario_pack_context = (
        compact_scenario_pack_context(scenario_pack_payload)
        if scenario_pack_payload
        else {}
    )
    setattr(args, "scenario_pack_payload", scenario_pack_payload)
    setattr(args, "scenario_pack_context", scenario_pack_context)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generation_port = _generation_port(args)
    generation_result = AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(
            request_id="generated-provider-full-auto-preview-001",
            players=args.players,
            max_rounds=args.max_rounds,
            sample_id=args.sample,
            variant=args.variant,
            seed=args.seed,
            output_dir="build-artifacts/local-model-baseline/phase25b",
            metadata={
                "phase": "25d" if args.real_provider else "25b",
                "provider_mode": _provider_mode(args),
                "test_http_server": str(bool(args.test_http_server)).lower(),
                "player_archetype_hints": "|".join(
                    _safe_hint_tuple(args.player_archetype or ())
                ),
                "local_scenario_pack_context": (
                    scenario_pack_context_json(scenario_pack_payload)
                    if scenario_pack_payload
                    else ""
                ),
            },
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
                    "phase": "25d" if args.real_provider else "25b",
                    "generated_scenario": "true",
                    "generated_party": "true",
                    "provider_mode": _provider_mode(args),
                    "test_http_server": str(bool(args.test_http_server)).lower(),
                    "variant": str(args.variant),
                    "seed": str(args.seed),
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
            "variant": payload["variant"],
            "seed": payload["seed"],
            "variant_fingerprint": payload["variant_fingerprint"],
            "display_locale": payload["display_locale"],
            "language_preference": payload["language_preference"],
            "localized_copy_profile": payload["localized_copy_profile"],
            "provider_preset": payload["provider_preset"],
            "provider_model": payload.get("provider_model", ""),
            "provider_model_source": payload.get("provider_model_source", ""),
            "provider_base_url_host": payload.get("provider_base_url_host", ""),
            "real_provider_success": payload.get("real_provider_success", False),
            "real_provider_smoke_status": payload.get("real_provider_smoke_status", ""),
            "provider_called": payload.get("provider_called", False),
            "not_mock_provider": payload.get("not_mock_provider", False),
            "not_fake_server": payload.get("not_fake_server", False),
            "max_rounds_reached": payload.get("max_rounds_reached", False),
            "json_path": str(json_path),
            "preview_path": str(preview_path),
            "summary_path": str(summary_path),
            "generation_id": payload["generation_id"],
            "run_id": payload["run_id"],
            "stop_reason": payload["stop_reason"],
            "contract_stage": payload.get("contract_stage", ""),
            "contract_error_code": payload.get("contract_error_code", ""),
            "missing_fields": payload.get("missing_fields", []),
            "wrong_type_fields": payload.get("wrong_type_fields", []),
            "repair_attempted": payload.get("repair_attempted", False),
            "repair_success": payload.get("repair_success", False),
            "generation_provider_call_count": payload["generation_provider_call_count"],
            "run_provider_call_count": payload["run_provider_call_count"],
            "total_provider_call_count": payload["total_provider_call_count"],
            "integrated_fingerprint": payload["integrated_fingerprint"],
            "mock_provider": bool(args.mock_provider),
            "real_provider_mode": bool(args.real_provider),
            "actual_http_transport": bool(args.real_provider),
            "test_http_server": bool(args.test_http_server),
            "real_network_call": bool(args.real_provider and not args.test_http_server),
            "fake_server_evidence_not_real_success": bool(args.real_provider and args.test_http_server),
            "real_provider_touched": payload.get("real_provider_touched", False),
            "raw_provider_body_persisted": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "local_scenario_pack_used": payload.get("local_scenario_pack_used", False),
            "scenario_pack_id": payload.get("scenario_pack_id", ""),
            "scenario_pack_title": payload.get("scenario_pack_title", ""),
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
    variant_behavior_summary = _variant_behavior_payload(scenario, party)
    timeline_rows = _timeline_rows(loop_result)
    rule_cue_summary = _rule_cue_summary(loop_result)
    battle_log = build_replay_battle_log(
        timeline_rows,
        variant=args.variant,
        clue_progression_labels=variant_behavior_summary.get(
            "clue_progression_labels",
            (),
        ),
        rule_cue_labels=rule_cue_summary.get("cue_types", ()),
    )
    timeline_rows = annotate_timeline_with_turn_summaries(timeline_rows, battle_log)
    continuity_ledger = build_investigation_continuity_ledger(
        timeline_rows,
        variant=str(args.variant),
    )
    ledger_updates = build_ledger_updates_by_round(
        timeline_rows,
        variant=str(args.variant),
    )
    ledger_counts = ledger_item_counts(continuity_ledger)
    npc_claim_memory = build_npc_claim_memory(
        timeline_rows,
        continuity_ledger=continuity_ledger,
        variant=str(args.variant),
        scenario_npcs=scenario.npc_refs if scenario is not None else (),
    )
    clue_graph = build_clue_graph_consistency(
        timeline_rows,
        continuity_ledger=continuity_ledger,
        npc_claim_memory=npc_claim_memory,
        variant=str(args.variant),
    )
    action_semantics_summary = summarize_action_semantics(timeline_rows)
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
    contract_diagnostics = _contract_diagnostics_payload(generation_result)
    turn_contract_diagnostics = _turn_contract_diagnostics_payload(loop_result)
    provider_called = bool(
        args.real_provider
        and (
            generation_result.provider_called_count
            + (loop_result.provider_called_count if loop_result else 0)
        )
    )
    max_rounds_reached = stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
    real_provider_success = _real_provider_success(
        real_provider_mode=bool(args.real_provider),
        provider_called=provider_called,
        test_http_server=bool(args.test_http_server),
        stop_reason=stop_reason,
        raw_provider_body_persisted=False,
        db_written=False,
        review_enqueued=False,
        canonical_state_mutated=False,
        table_loop_used=False,
        behavior_memory_updated=False,
    )
    player_archetype_hints = _safe_hint_tuple(args.player_archetype or ())
    scenario_pack_payload = getattr(args, "scenario_pack_payload", {}) or {}
    scenario_pack_fields = (
        scenario_pack_metadata(scenario_pack_payload) if scenario_pack_payload else {}
    )
    payload: JsonObject = {
        "generation_id": generation_result.request_id,
        **display_locale_payload(str(args.display_locale)),
        "sample_id": args.sample,
        "variant": args.variant,
        "seed": args.seed,
        "variant_fingerprint": generated_variant_fingerprint(args.variant, args.seed),
        "variant_behavior_summary": variant_behavior_summary,
        "round_strategy_hint": _round_strategy_hint_for_preview(
            str(args.variant),
            int(args.max_rounds),
        ),
        "anti_repetition_hint_applied": True,
        "previous_action_context_included": True,
        "next_hook_context_included": True,
        "phase_aware_action_options": True,
        "provider_preset": args.provider_preset or "project-safe-json",
        "provider_request_shape": local_provider_request_shape(args.provider_preset),
        "provider_response_shape": local_provider_response_shape(args.provider_preset),
        "provider_model": str(args.provider_model or "").strip(),
        "provider_model_source": str(args.provider_model_source or "").strip(),
        "provider_model_not_required": args.provider_preset == "llama-cpp-completion",
        "provider_base_url_host": _provider_base_url_host(args),
        "scenario_artifact_ref": scenario_payload["scenario_id"],
        "scenario_artifact_fingerprint": scenario_payload["scenario_artifact_fingerprint"],
        "party_artifact_ref": party_payload["party_id"],
        "party_artifact_fingerprint": party_payload["party_artifact_fingerprint"],
        "generated_scenario_public_premise": scenario_payload["public_premise"],
        "generated_scenario_public_premise_fingerprint": scenario_payload[
            "public_premise_fingerprint"
        ],
        "scenario_quality_summary": scenario_payload["quality_summary"],
        "kp_only_truth_fingerprint": scenario_payload["kp_only_truth_fingerprint"],
        "party_roster": party_payload["roster"],
        "party_quality_summary": party_payload["quality_summary"],
        "player_private_preview_actor_ids": party_payload["player_private_preview_actor_ids"],
        "run_id": loop_result.run_id if loop_result is not None else _run_id(generation_result),
        "players": args.players,
        "max_rounds": args.max_rounds,
        "player_archetype_hints": list(player_archetype_hints),
        "local_scenario_pack_used": bool(scenario_pack_fields),
        "scenario_pack_id": scenario_pack_fields.get("scenario_pack_id", ""),
        "scenario_pack_title": scenario_pack_fields.get("scenario_pack_title", ""),
        "scenario_pack_title_zh": scenario_pack_fields.get("scenario_pack_title_zh", ""),
        "scenario_pack_summary": scenario_pack_fields.get("scenario_pack_summary", ""),
        "scenario_pack_summary_zh": scenario_pack_fields.get("scenario_pack_summary_zh", ""),
        "scenario_pack_public_safe": scenario_pack_fields.get("scenario_pack_public_safe", False),
        "scenario_pack_not_authoritative": scenario_pack_fields.get("scenario_pack_not_authoritative", False),
        "scenario_pack_location_count": scenario_pack_fields.get("scenario_pack_location_count", 0),
        "scenario_pack_npc_count": scenario_pack_fields.get("scenario_pack_npc_count", 0),
        "scenario_pack_clue_seed_count": scenario_pack_fields.get("scenario_pack_clue_seed_count", 0),
        "scenario_pack_location_labels": scenario_pack_fields.get("scenario_pack_location_labels", ""),
        "scenario_pack_location_labels_zh": scenario_pack_fields.get("scenario_pack_location_labels_zh", ""),
        "scenario_pack_npc_labels": scenario_pack_fields.get("scenario_pack_npc_labels", ""),
        "scenario_pack_npc_labels_zh": scenario_pack_fields.get("scenario_pack_npc_labels_zh", ""),
        "scenario_pack_clue_seed_labels": scenario_pack_fields.get("scenario_pack_clue_seed_labels", ""),
        "scenario_pack_clue_seed_labels_zh": scenario_pack_fields.get("scenario_pack_clue_seed_labels_zh", ""),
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
        "rule_cue_summary": rule_cue_summary,
        "battle_log_summary": battle_log.to_payload(),
        "round_battle_logs": [row.to_payload() for row in battle_log.rounds],
        "battle_log_turns": [row.to_payload() for row in battle_log.turns],
        "battle_log_summary_present": battle_log.battle_log_summary_present,
        "round_next_hook_present": battle_log.round_next_hook_present,
        "investigation_continuity_ledger": continuity_ledger,
        "ledger_updates_by_round": ledger_updates,
        "ledger_context_included": bool(timeline_rows),
        "ledger_public_safe": True,
        "ledger_item_counts": ledger_counts,
        "open_question_count": ledger_counts["open_question"],
        "possible_contradiction_count": ledger_counts["possible_contradiction"],
        "clue_thread_count": ledger_counts["clue_thread"],
        "npc_claim_memory": npc_claim_memory,
        "npc_claim_memory_version": npc_claim_memory["npc_claim_memory_version"],
        "named_npcs": npc_claim_memory["named_npcs"],
        "npc_claim_threads": npc_claim_memory["npc_claim_threads"],
        "npc_claim_updates_by_round": npc_claim_memory["npc_claim_updates_by_round"],
        "npc_claim_context_included": npc_claim_memory["npc_claim_context_included"],
        "npc_claim_memory_public_safe": True,
        "named_npc_count": npc_claim_memory["named_npc_count"],
        "npc_claim_count_total": npc_claim_memory["npc_claim_count_total"],
        "npc_claim_followup_count": npc_claim_memory["npc_claim_followup_count"],
        "npc_claim_possible_contradiction_count": npc_claim_memory[
            "npc_claim_possible_contradiction_count"
        ],
        "clue_graph_consistency": clue_graph,
        "clue_graph_version": clue_graph["clue_graph_version"],
        "clue_nodes": clue_graph["clue_nodes"],
        "clue_edges": clue_graph["clue_edges"],
        "clue_graph_updates_by_round": clue_graph["clue_graph_updates_by_round"],
        "clue_graph_context_included": clue_graph["clue_graph_context_included"],
        "clue_graph_public_safe": True,
        "clue_node_count": clue_graph["clue_node_count"],
        "clue_edge_count": clue_graph["clue_edge_count"],
        "npc_claim_support_edge_count": clue_graph["npc_claim_support_edge_count"],
        "npc_claim_challenge_edge_count": clue_graph[
            "npc_claim_challenge_edge_count"
        ],
        "open_question_clue_link_count": clue_graph[
            "open_question_clue_link_count"
        ],
        "orphan_clue_count": clue_graph["orphan_clue_count"],
        "action_semantics_summary": action_semantics_summary,
        "action_intent_distribution": action_semantics_summary[
            "action_intent_distribution"
        ],
        "keeper_response_distribution": action_semantics_summary[
            "keeper_response_distribution"
        ],
        "scene_progression_distribution": action_semantics_summary[
            "scene_progression_distribution"
        ],
        "player_action_diversity_count": action_semantics_summary[
            "player_action_diversity_count"
        ],
        "scene_progression_count": action_semantics_summary[
            "scene_progression_count"
        ],
        "action_repetition_count": action_semantics_summary[
            "action_repetition_count"
        ],
        "action_diversity_score": action_semantics_summary[
            "action_diversity_score"
        ],
        "action_coherence_score": action_semantics_summary[
            "action_coherence_score"
        ],
        "variant_action_profile_match": action_semantics_summary[
            "variant_action_profile_match"
        ],
        "previous_turn_link_present": action_semantics_summary[
            "previous_turn_link_present"
        ],
        "has_action_semantics": action_semantics_summary["has_action_semantics"],
        "run_fingerprint": run_fingerprint,
        "generation_fingerprint": generation_result.generation_fingerprint,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "requires_human_review_for_handoff": True,
        "provider_mode": _provider_mode(args),
        "mock_provider": bool(args.mock_provider),
        "real_provider_mode": bool(args.real_provider),
        "actual_http_transport": bool(args.real_provider),
        "test_http_server": bool(args.test_http_server),
        "real_network_call": bool(args.real_provider and not args.test_http_server),
        "fake_server_evidence_not_real_success": bool(args.real_provider and args.test_http_server),
        "not_mock_provider": bool(args.real_provider),
        "not_fake_server": bool(args.real_provider and not args.test_http_server),
        "provider_called": provider_called,
        "real_provider_success": real_provider_success,
        "real_provider_smoke_status": _real_provider_smoke_status(
            real_provider_mode=bool(args.real_provider),
            test_http_server=bool(args.test_http_server),
            real_provider_success=real_provider_success,
        ),
        "scenario_generated": scenario is not None,
        "party_generated": party is not None,
        "run_completed": (
            loop_result is not None
            and loop_result.stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED
        ),
        "max_rounds_reached": max_rounds_reached,
        "real_provider_touched": bool(args.real_provider and not args.test_http_server and provider_called),
        "raw_provider_body_persisted": False,
        "generation_valid": generation_result.validation.is_valid,
        "contract_diagnostics": contract_diagnostics,
        "contract_error_code": contract_diagnostics.get("contract_error_code", ""),
        "contract_stage": contract_diagnostics.get("contract_stage", ""),
        "missing_fields": contract_diagnostics.get("missing_fields", []),
        "wrong_type_fields": contract_diagnostics.get("wrong_type_fields", []),
        "repair_attempted": contract_diagnostics.get("repair_attempted", False),
        "repair_success": contract_diagnostics.get("repair_success", False),
        "scenario_contract_error": (
            contract_diagnostics if contract_diagnostics.get("contract_stage") == "scenario" else {}
        ),
        "party_contract_error": (
            contract_diagnostics if contract_diagnostics.get("contract_stage") == "party" else {}
        ),
        "turn_contract_diagnostics": turn_contract_diagnostics,
        "turn_contract_stage": turn_contract_diagnostics.get("turn_contract_stage", ""),
        "turn_contract_error_code": turn_contract_diagnostics.get(
            "turn_contract_error_code",
            "",
        ),
        "turn_contract_missing_fields": turn_contract_diagnostics.get(
            "turn_contract_missing_fields",
            [],
        ),
        "turn_contract_wrong_type_fields": turn_contract_diagnostics.get(
            "turn_contract_wrong_type_fields",
            [],
        ),
        "turn_contract_invalid_enum_fields": turn_contract_diagnostics.get(
            "turn_contract_invalid_enum_fields",
            [],
        ),
        "turn_contract_repair_attempted": turn_contract_diagnostics.get(
            "turn_contract_repair_attempted",
            False,
        ),
        "turn_contract_repair_actions": turn_contract_diagnostics.get(
            "turn_contract_repair_actions",
            [],
        ),
        "turn_contract_repair_success": turn_contract_diagnostics.get(
            "turn_contract_repair_success",
            False,
        ),
        "turn_contract_actor_id": turn_contract_diagnostics.get(
            "turn_contract_actor_id",
            "",
        ),
        "turn_contract_actor_role": turn_contract_diagnostics.get(
            "turn_contract_actor_role",
            "",
        ),
        "loop_ran": loop_result is not None,
        "timeline": timeline_rows,
        "observer_summary": _observer_summary(loop_result, stop_reason),
        "generation_validation": generation_result.validation.to_payload(),
        "warnings": list(loop_result.warnings) if loop_result else [],
    }
    payload["cyber_cricket_telemetry"] = build_cyber_cricket_telemetry(payload)
    operator_highlights = build_operator_replay_highlights(
        variant=args.variant,
        timeline=timeline_rows,
        battle_log_summary=payload["battle_log_summary"],
        round_battle_logs=payload["round_battle_logs"],
        telemetry=payload["cyber_cricket_telemetry"],
    )
    payload.update(operator_highlights.to_payload())
    observer_narration = build_observer_narration(payload)
    payload["observer_narration"] = observer_narration
    payload.update(observer_narration)
    payload["cyber_cricket_telemetry"] = build_cyber_cricket_telemetry(payload)
    payload["integrated_fingerprint"] = stable_fingerprint(
        {
            "generation_fingerprint": payload["generation_fingerprint"],
            "run_fingerprint": payload["run_fingerprint"],
            "scenario": payload["scenario_artifact_fingerprint"],
            "party": payload["party_artifact_fingerprint"],
            "variant": payload["variant"],
            "seed": payload["seed"],
            "variant_fingerprint": payload["variant_fingerprint"],
            "display_locale": payload["display_locale"],
            "language_preference": payload["language_preference"],
            "localized_copy_profile": payload["localized_copy_profile"],
            "variant_behavior_summary": payload["variant_behavior_summary"],
            "round_strategy_hint": payload["round_strategy_hint"],
            "anti_repetition_hint_applied": payload["anti_repetition_hint_applied"],
            "previous_action_context_included": payload[
                "previous_action_context_included"
            ],
            "next_hook_context_included": payload["next_hook_context_included"],
            "phase_aware_action_options": payload["phase_aware_action_options"],
            "action_semantics_summary": payload["action_semantics_summary"],
            "cyber_cricket_telemetry": payload["cyber_cricket_telemetry"],
            "battle_log_summary": payload["battle_log_summary"],
            "npc_claim_memory": payload["npc_claim_memory"],
            "clue_graph_consistency": payload["clue_graph_consistency"],
            "operator_replay_highlights": payload["operator_replay_highlights"],
            "observer_narration": payload["observer_narration"],
            "stop_reason": payload["stop_reason"],
        }
    )
    return {
        "json": payload,
        "preview_markdown": render_preview_markdown(payload),
        "summary_markdown": render_summary_markdown(payload),
    }


def render_preview_markdown(payload: Mapping[str, Any]) -> str:
    provider_copy = _provider_preview_copy(payload)
    provider_card = _provider_preview_card(payload)
    roster = "\n".join(
        f"- {actor['role']}: {actor['display_name']} (`{actor['actor_id']}`)"
        for actor in payload["party_roster"]
    ) or "- No generated party was available."
    scenario_quality = payload.get("scenario_quality_summary") or {}
    party_quality = payload.get("party_quality_summary") or {}
    variant_behavior = payload.get("variant_behavior_summary") or {}
    rule_cue_summary = payload.get("rule_cue_summary") or {}
    clue_progression = rule_cue_summary.get("clue_progression") or {}
    battle_log = payload.get("battle_log_summary") or {}
    round_battle_logs = payload.get("round_battle_logs") or ()
    operator_highlights = payload.get("operator_replay_highlights") or ()
    handoff_notes_zh = payload.get("operator_handoff_notes_zh") or ()
    attention_items_zh = payload.get("operator_attention_items_zh") or ()
    action_semantics = payload.get("action_semantics_summary") or {}
    telemetry = payload.get("cyber_cricket_telemetry") or {}
    ledger = payload.get("investigation_continuity_ledger") or {}
    ledger_counts = payload.get("ledger_item_counts") or {}
    npc_claim_memory = payload.get("npc_claim_memory") or {}
    clue_graph = payload.get("clue_graph_consistency") or {}
    observer_narration = payload.get("observer_narration") or build_observer_narration(
        payload
    )
    investigator_summaries = party_quality.get("investigator_public_summaries") or ()
    investigator_quality = "\n".join(
        (
            f"- {entry.get('display_name')}: {entry.get('archetype')} / "
            f"{entry.get('occupation')} · motivation: {entry.get('motivation')} · "
            f"skills: {', '.join(str(skill) for skill in entry.get('investigation_skills', ()))}"
        )
        for entry in investigator_summaries
    ) or "- No public investigator quality summaries were available."
    timeline = "\n".join(
        f"- Round {event['round_index']} · {event['actor_id']} · {event['event_kind']} · "
        f"{_timeline_semantic_label(event)} · {event['scene_progression_tag']} "
        f"({event['scene_progression_tag_zh']}) · {_timeline_reason_label(event)} · "
        f"{event['summary_fingerprint']}"
        for event in payload["timeline"]
    ) or "- No timeline events were persisted because generation or loop stopped safely."
    battle_log_lines = "\n".join(
        (
            f"- Round {row.get('round_index')} · 本轮发生了什么: "
            f"{row.get('round_battle_log_summary_zh')} · "
            f"关键行动: {', '.join(str(item) for item in row.get('round_key_actions', ())) } · "
            f"线索 / 压力变化: {row.get('round_clue_or_pressure_shift')} · "
            f"下一轮钩子: {row.get('round_next_hook_zh')}"
        )
        for row in round_battle_logs
    ) or "- No public-safe battle-log summary was available."
    highlight_lines = "\n".join(
        (
            f"- {item.get('highlight_type')} / {item.get('highlight_type_zh')} · "
            f"Round {item.get('source_round')} · {item.get('summary_zh')} · "
            f"public_safe={str(bool(item.get('public_safe'))).lower()} · "
            f"not_authoritative={str(bool(item.get('not_authoritative'))).lower()}"
        )
        for item in operator_highlights
        if isinstance(item, Mapping)
    ) or "- No operator replay highlights were available."
    handoff_lines = "\n".join(
        f"- {note}" for note in handoff_notes_zh
    ) or "- No handoff notes were available."
    attention_lines = "\n".join(
        f"- {item}" for item in attention_items_zh
    ) or "- No operator attention items were available."
    ledger_lines = _ledger_markdown_lines(ledger)
    npc_claim_memory_lines = _npc_claim_memory_markdown_lines(npc_claim_memory)
    clue_graph_lines = _clue_graph_markdown_lines(clue_graph)
    return "\n".join(
        (
            "# Generated provider-backed full-auto AI Sandbox preview",
            "",
            f"Sandbox only. Generated scenario. Generated party. {provider_copy}",
            "",
            f"- display_locale={payload.get('display_locale')}",
            f"- language_preference={payload.get('language_preference')}",
            f"- localized_copy_profile={payload.get('localized_copy_profile')}",
            "",
            "## Variant preset",
            f"- variant: `{payload.get('variant')}`",
            f"- seed: `{payload.get('seed')}`",
            f"- variant fingerprint: `{payload.get('variant_fingerprint')}`",
            f"- provider preset: `{payload.get('provider_preset')}`",
            f"- provider request shape: `{payload.get('provider_request_shape')}`",
            f"- provider response shape: `{payload.get('provider_response_shape')}`",
            f"- provider_model: `{payload.get('provider_model', '')}`",
            f"- provider_model_source: `{payload.get('provider_model_source', '')}`",
            f"- provider_model_not_required: `{str(bool(payload.get('provider_model_not_required'))).lower()}`",
            f"- provider_base_url_host: `{payload.get('provider_base_url_host', '')}`",
            f"- real_provider_success: `{str(bool(payload.get('real_provider_success'))).lower()}`",
            f"- real_provider_smoke_status: `{payload.get('real_provider_smoke_status', '')}`",
            f"- provider_called: `{str(bool(payload.get('provider_called'))).lower()}`",
            f"- not_mock_provider: `{str(bool(payload.get('not_mock_provider'))).lower()}`",
            f"- not_fake_server: `{str(bool(payload.get('not_fake_server'))).lower()}`",
            f"- max_rounds_reached: `{str(bool(payload.get('max_rounds_reached'))).lower()}`",
            f"- Player archetype hints: `{', '.join(str(item) for item in payload.get('player_archetype_hints', ()))}`",
            "",
            "## Local scenario pack / 本地团本 JSON",
            f"- local_scenario_pack_used: `{str(bool(payload.get('local_scenario_pack_used'))).lower()}`",
            f"- scenario_pack_id: `{payload.get('scenario_pack_id', '')}`",
            f"- scenario_pack_title: {payload.get('scenario_pack_title', '')}",
            f"- scenario_pack_title_zh: {payload.get('scenario_pack_title_zh', '')}",
            f"- scenario_pack_summary: {payload.get('scenario_pack_summary', '')}",
            f"- scenario_pack_summary_zh: {payload.get('scenario_pack_summary_zh', '')}",
            f"- scenario_pack_public_safe: `{str(bool(payload.get('scenario_pack_public_safe'))).lower()}`",
            f"- scenario_pack_not_authoritative: `{str(bool(payload.get('scenario_pack_not_authoritative'))).lower()}`",
            f"- Locations: `{payload.get('scenario_pack_location_count', 0)}`",
            f"- Location labels: {payload.get('scenario_pack_location_labels', '')}",
            f"- Location labels zh-CN: {payload.get('scenario_pack_location_labels_zh', '')}",
            f"- NPCs: `{payload.get('scenario_pack_npc_count', 0)}`",
            f"- NPC labels: {payload.get('scenario_pack_npc_labels', '')}",
            f"- NPC labels zh-CN: {payload.get('scenario_pack_npc_labels_zh', '')}",
            f"- Clue seeds: `{payload.get('scenario_pack_clue_seed_count', 0)}`",
            f"- Clue seed labels: {payload.get('scenario_pack_clue_seed_labels', '')}",
            f"- Clue seed labels zh-CN: {payload.get('scenario_pack_clue_seed_labels_zh', '')}",
            "",
            "## Provider JSON contract diagnostics",
            f"- contract_stage: `{payload.get('contract_stage', '')}`",
            f"- contract_error_code: `{payload.get('contract_error_code', '')}`",
            f"- missing_fields: `{', '.join(str(item) for item in payload.get('missing_fields', ()))}`",
            f"- wrong_type_fields: `{', '.join(str(item) for item in payload.get('wrong_type_fields', ()))}`",
            f"- repair_attempted: `{str(bool(payload.get('repair_attempted'))).lower()}`",
            f"- repair_success: `{str(bool(payload.get('repair_success'))).lower()}`",
            "- raw_provider_body_persisted=false",
            "",
            "## Turn JSON contract diagnostics",
            f"- turn_contract_stage: `{payload.get('turn_contract_stage', '')}`",
            f"- turn_contract_error_code: `{payload.get('turn_contract_error_code', '')}`",
            f"- turn_contract_missing_fields: `{', '.join(str(item) for item in payload.get('turn_contract_missing_fields', ()))}`",
            f"- turn_contract_wrong_type_fields: `{', '.join(str(item) for item in payload.get('turn_contract_wrong_type_fields', ()))}`",
            f"- turn_contract_invalid_enum_fields: `{', '.join(str(item) for item in payload.get('turn_contract_invalid_enum_fields', ()))}`",
            f"- turn_contract_repair_actions: `{', '.join(str(item) for item in payload.get('turn_contract_repair_actions', ()))}`",
            f"- turn_contract_repair_attempted: `{str(bool(payload.get('turn_contract_repair_attempted'))).lower()}`",
            f"- turn_contract_repair_success: `{str(bool(payload.get('turn_contract_repair_success'))).lower()}`",
            f"- turn_contract_actor_id: `{payload.get('turn_contract_actor_id', '')}`",
            f"- turn_contract_actor_role: `{payload.get('turn_contract_actor_role', '')}`",
            "- raw_provider_body_persisted=false",
            "",
            "## Variant behavior summary",
            f"- behavior label: {variant_behavior.get('behavior_label', '')}",
            f"- summary: {variant_behavior.get('summary', '')}",
            f"- KP pacing: {variant_behavior.get('kp_pacing_label', '')}",
            f"- Pressure type: {variant_behavior.get('pressure_type', '')}",
            f"- Scenario focus: `{', '.join(str(item) for item in variant_behavior.get('scenario_focus_labels', ()))}`",
            f"- Party archetypes: `{', '.join(str(item) for item in variant_behavior.get('party_archetype_labels', ()))}`",
            f"- Rule cue profile: `{', '.join(str(item) for item in variant_behavior.get('rule_cue_profile', ()))}`",
            f"- Clue progression labels: `{', '.join(str(item) for item in variant_behavior.get('clue_progression_labels', ()))}`",
            f"- Variant behavior fingerprint: `{variant_behavior.get('variant_behavior_fingerprint', '')}`",
            "",
            "## Round strategy / prompt hardening",
            f"- round_strategy_hint: `{payload.get('round_strategy_hint', '')}`",
            f"- anti_repetition_hint_applied: `{str(bool(payload.get('anti_repetition_hint_applied'))).lower()}`",
            f"- previous_action_context_included: `{str(bool(payload.get('previous_action_context_included'))).lower()}`",
            f"- next_hook_context_included: `{str(bool(payload.get('next_hook_context_included'))).lower()}`",
            f"- phase_aware_action_options: `{str(bool(payload.get('phase_aware_action_options'))).lower()}`",
            "",
            "## Generated scenario premise",
            str(payload["generated_scenario_public_premise"] or "Unavailable after safe stop."),
            "",
            "## Scenario quality summary",
            f"- opening scene: {scenario_quality.get('opening_scene_summary', '')}",
            f"- location count: `{scenario_quality.get('location_count', 0)}`",
            f"- NPC count: `{scenario_quality.get('npc_count', 0)}`",
            f"- clue count: `{scenario_quality.get('clue_count', 0)}`",
            f"- core clue count: `{scenario_quality.get('core_clue_count', 0)}`",
            f"- red herring count: `{scenario_quality.get('red_herring_count', 0)}`",
            f"- clue graph path: `{scenario_quality.get('clue_graph_path', '')}`",
            "",
            "## AI KP + AI PL roster",
            roster,
            "",
            "## Party quality summary",
            f"- KP style: {party_quality.get('kp_style', '')}",
            f"- KP pacing: {party_quality.get('kp_pacing', '')}",
            f"- KP safety boundary: {party_quality.get('kp_safety_boundary', '')}",
            investigator_quality,
            "",
            "## Round-by-round timeline",
            timeline,
            "",
            "## Operator replay highlights / 回放高亮",
            f"- operator_highlights_present: `{str(bool(payload.get('operator_highlights_present'))).lower()}`",
            f"- handoff_notes_present: `{str(bool(payload.get('handoff_notes_present'))).lower()}`",
            f"- operator_attention_item_count: `{payload.get('operator_attention_item_count', 0)}`",
            highlight_lines,
            "",
            "## Operator handoff notes / 交接注意点",
            handoff_lines,
            "",
            "## Operator attention items / operator 注意项",
            attention_lines,
            "",
            "## Observer narration / 观战叙事",
            f"- spectator_readability_label: `{observer_narration.get('spectator_readability_label', '')}`",
            f"- observer_narration_summary: {observer_narration.get('observer_narration_summary', '')}",
            f"- observer_narration_summary_zh: {observer_narration.get('observer_narration_summary_zh', '')}",
            f"- next_scene_hook: {observer_narration.get('next_scene_hook', '')}",
            f"- round_observer_beats: `{len(observer_narration.get('round_observer_beats') or [])}`",
            f"- highlighted_investigator_actions: `{len(observer_narration.get('highlighted_investigator_actions') or [])}`",
            f"- highlighted_npc_claim_moments: `{len(observer_narration.get('highlighted_npc_claim_moments') or [])}`",
            f"- highlighted_clue_graph_moments: `{len(observer_narration.get('highlighted_clue_graph_moments') or [])}`",
            "",
            "## Battle-log summary / 逐轮战报",
            f"- battle_log_summary_present: `{str(bool(battle_log.get('battle_log_summary_present'))).lower()}`",
            f"- round_next_hook_present: `{str(bool(battle_log.get('round_next_hook_present'))).lower()}`",
            f"- battle-log profile: {battle_log.get('battle_log_profile', '')}",
            f"- 可读回放摘要: {battle_log.get('battle_log_profile_zh', '')}",
            battle_log_lines,
            "",
            "## Investigation continuity ledger / 调查连续性账本",
            f"- ledger_context_included: `{str(bool(payload.get('ledger_context_included'))).lower()}`",
            f"- ledger_public_safe: `{str(bool(payload.get('ledger_public_safe'))).lower()}`",
            f"- public facts / 公开事实: `{ledger_counts.get('public_fact', 0)}`",
            f"- NPC 说法: `{ledger_counts.get('npc_claim', 0)}`",
            f"- 线索线: `{ledger_counts.get('clue_thread', 0)}`",
            f"- 未解问题: `{ledger_counts.get('open_question', 0)}`",
            f"- 可能矛盾: `{ledger_counts.get('possible_contradiction', 0)}`",
            f"- 地点线: `{ledger_counts.get('location_thread', 0)}`",
            f"- 压力线: `{ledger_counts.get('pressure_thread', 0)}`",
            f"- 下一调查优先级: `{ledger_counts.get('next_priority', 0)}`",
            ledger_lines,
            "",
            "## NPC claim memory / NPC 说法记忆",
            f"- npc_claim_memory_version: `{npc_claim_memory.get('npc_claim_memory_version', '')}`",
            f"- npc_claim_context_included: `{str(bool(payload.get('npc_claim_context_included'))).lower()}`",
            f"- npc_claim_memory_public_safe: `{str(bool(payload.get('npc_claim_memory_public_safe'))).lower()}`",
            f"- Named NPCs / 具名 NPC: `{payload.get('named_npc_count', 0)}`",
            f"- NPC claims / NPC 说法: `{payload.get('npc_claim_count_total', 0)}`",
            f"- NPC follow-up / NPC 追问: `{payload.get('npc_claim_followup_count', 0)}`",
            f"- Possible NPC contradictions / NPC 可能矛盾: `{payload.get('npc_claim_possible_contradiction_count', 0)}`",
            npc_claim_memory_lines,
            "",
            "## Clue graph consistency / 线索图一致性",
            f"- clue_graph_version: `{clue_graph.get('clue_graph_version', '')}`",
            f"- clue_graph_context_included: `{str(bool(payload.get('clue_graph_context_included'))).lower()}`",
            f"- clue_graph_public_safe: `{str(bool(payload.get('clue_graph_public_safe'))).lower()}`",
            f"- Clue nodes / 线索节点: `{payload.get('clue_node_count', 0)}`",
            f"- Clue dependencies / 线索依赖: `{payload.get('clue_edge_count', 0)}`",
            f"- Supports / challenges NPC claims / 支持 / 挑战 NPC 说法: `{payload.get('npc_claim_support_edge_count', 0)}` / `{payload.get('npc_claim_challenge_edge_count', 0)}`",
            f"- Unresolved clue links / 未解线索关联: `{payload.get('open_question_clue_link_count', 0)}`",
            f"- orphan_clue_count: `{payload.get('orphan_clue_count', 0)}`",
            clue_graph_lines,
            "",
            "## Action semantics / 行动语义",
            f"- has_action_semantics: `{str(bool(action_semantics.get('has_action_semantics'))).lower()}`",
            f"- AI PL action intents: `{_distribution_label(action_semantics.get('action_intent_distribution'))}`",
            f"- AI KP response types: `{_distribution_label(action_semantics.get('keeper_response_distribution'))}`",
            f"- Scene progression tags: `{_distribution_label(action_semantics.get('scene_progression_distribution'))}`",
            f"- player_action_diversity_count: `{action_semantics.get('player_action_diversity_count', 0)}`",
            f"- scene_progression_count: `{action_semantics.get('scene_progression_count', 0)}`",
            f"- Action choice reason / 行动选择原因: `{_timeline_reason_label((payload.get('timeline') or [{}])[0])}`",
            f"- Action coherence / 行动连贯性: `{action_semantics.get('action_coherence_score', 0)}`",
            f"- action_repetition_count: `{action_semantics.get('action_repetition_count', 0)}`",
            f"- action_diversity_score: `{action_semantics.get('action_diversity_score', 0)}`",
            f"- action_coherence_score: `{action_semantics.get('action_coherence_score', 0)}`",
            f"- variant_action_profile_match: `{str(bool(action_semantics.get('variant_action_profile_match'))).lower()}`",
            f"- previous_turn_link_present: `{str(bool(action_semantics.get('previous_turn_link_present'))).lower()}`",
            "",
            "## Rule cue summary",
            f"- cue count: `{rule_cue_summary.get('cue_count', 0)}`",
            f"- cue types: `{', '.join(str(item) for item in rule_cue_summary.get('cue_types', ()))}`",
            f"- stop reason from cues: `{rule_cue_summary.get('stop_reason') or ''}`",
            "",
            "## 塞博斗蛐蛐可看性指标 / Cyber-cricket telemetry",
            f"- viewer_readiness_score: `{telemetry.get('viewer_readiness_score', 0)}`",
            f"- run_quality_label: `{telemetry.get('run_quality_label', '')}`",
            f"- diagnostic label zh-CN: `{telemetry.get('run_quality_label_zh', '')}`",
            f"- 逐轮推进 / round count: `{telemetry.get('round_count', 0)}`",
            f"- actor turn count: `{telemetry.get('actor_turn_count', 0)}`",
            f"- KP turn count: `{telemetry.get('kp_turn_count', 0)}`",
            f"- player turn count: `{telemetry.get('player_turn_count', 0)}`",
            f"- player_action_diversity_count: `{telemetry.get('player_action_diversity_count', 0)}`",
            f"- scene_progression_count: `{telemetry.get('scene_progression_count', 0)}`",
            f"- has_action_semantics: `{str(bool(telemetry.get('has_action_semantics'))).lower()}`",
            f"- action_repetition_count: `{telemetry.get('action_repetition_count', 0)}`",
            f"- action_diversity_score: `{telemetry.get('action_diversity_score', 0)}`",
            f"- action_coherence_score: `{telemetry.get('action_coherence_score', 0)}`",
            f"- variant_action_profile_match: `{str(bool(telemetry.get('variant_action_profile_match'))).lower()}`",
            f"- previous_turn_link_present: `{str(bool(telemetry.get('previous_turn_link_present'))).lower()}`",
            f"- operator_highlights_present: `{str(bool(telemetry.get('operator_highlights_present'))).lower()}`",
            f"- handoff_notes_present: `{str(bool(telemetry.get('handoff_notes_present'))).lower()}`",
            f"- operator_attention_item_count: `{telemetry.get('operator_attention_item_count', 0)}`",
            f"- provider call count: `{telemetry.get('provider_call_count', 0)}`",
            f"- 规则提示 / rule cue count: `{telemetry.get('rule_cue_count', 0)}`",
            f"- 线索推进 / clue discovered count: `{telemetry.get('clue_discovered_count', 0)}`",
            f"- uncertain clue count: `{telemetry.get('uncertain_clue_count', 0)}`",
            f"- npc reaction shift count: `{telemetry.get('npc_reaction_shift_count', 0)}`",
            f"- 观察者可读性 / observer summary present: `{str(bool(telemetry.get('observer_summary_present'))).lower()}`",
            "",
            "## Clue progression",
            f"- discovered clue refs: `{', '.join(str(item) for item in clue_progression.get('discovered_clue_refs', ()))}`",
            f"- uncertain clue refs: `{', '.join(str(item) for item in clue_progression.get('uncertain_clue_refs', ()))}`",
            f"- remaining core clue count: `{clue_progression.get('remaining_core_clue_count', '')}`",
            "",
            "## Observer summary",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- real_provider_success: `{str(bool(payload.get('real_provider_success'))).lower()}`",
            f"- generation provider call count: `{payload['generation_provider_call_count']}`",
            f"- run provider call count: `{payload['run_provider_call_count']}`",
            f"- total provider call count: `{payload['total_provider_call_count']}`",
            f"- timeline count: `{payload['timeline_count']}`",
            f"- memory count: `{payload['memory_count']}`",
            f"- consequence count: `{payload['consequence_count']}`",
            f"- player action diversity count: `{payload.get('player_action_diversity_count', 0)}`",
            f"- scene progression count: `{payload.get('scene_progression_count', 0)}`",
            f"- generation fingerprint: `{payload['generation_fingerprint']}`",
            f"- run fingerprint: `{payload['run_fingerprint']}`",
            f"- integrated fingerprint: `{payload['integrated_fingerprint']}`",
            "",
            "## Safety boundary cards",
            "- Sandbox only",
            "- Generated scenario",
            "- Generated party",
            provider_card,
            "- Not authoritative",
            "- No DB write",
            "- No real provider",
            "- No review enqueue",
            "- No canonical mutation",
            "- No table-loop",
            "- Requires human review for handoff",
            "- DB/review/canonical/table-loop untouched",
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
            f"- variant: `{payload.get('variant')}`",
            f"- seed: `{payload.get('seed')}`",
            f"- players: `{payload['players']}`",
            f"- max rounds: `{payload['max_rounds']}`",
            f"- stop reason: `{payload['stop_reason']}`",
            f"- generation provider calls: `{payload['generation_provider_call_count']}`",
            f"- run provider calls: `{payload['run_provider_call_count']}`",
            f"- total provider calls: `{payload['total_provider_call_count']}`",
            f"- retry count: `{payload['retry_count']}`",
            f"- viewer readiness score: `{(payload.get('cyber_cricket_telemetry') or {}).get('viewer_readiness_score', 0)}`",
            f"- run quality label: `{(payload.get('cyber_cricket_telemetry') or {}).get('run_quality_label', '')}`",
            f"- battle_log_summary_present: `{str(bool(payload.get('battle_log_summary_present'))).lower()}`",
            f"- round_next_hook_present: `{str(bool(payload.get('round_next_hook_present'))).lower()}`",
            f"- operator_highlights_present: `{str(bool(payload.get('operator_highlights_present'))).lower()}`",
            f"- handoff_notes_present: `{str(bool(payload.get('handoff_notes_present'))).lower()}`",
            f"- operator_attention_item_count: `{payload.get('operator_attention_item_count', 0)}`",
            f"- actor order: `{', '.join(payload['actor_order'])}`",
            f"- mock provider: `{str(bool(payload['mock_provider'])).lower()}`",
            f"- provider mode: `{payload['provider_mode']}`",
            f"- provider preset: `{payload.get('provider_preset')}`",
            f"- provider_model: `{payload.get('provider_model', '')}`",
            f"- provider_model_source: `{payload.get('provider_model_source', '')}`",
            f"- provider_model_not_required: `{str(bool(payload.get('provider_model_not_required'))).lower()}`",
            f"- provider_base_url_host: `{payload.get('provider_base_url_host', '')}`",
            f"- real provider success: `{str(bool(payload.get('real_provider_success'))).lower()}`",
            f"- real provider smoke status: `{payload.get('real_provider_smoke_status', '')}`",
            f"- provider called: `{str(bool(payload.get('provider_called'))).lower()}`",
            f"- not mock provider: `{str(bool(payload.get('not_mock_provider'))).lower()}`",
            f"- not fake server: `{str(bool(payload.get('not_fake_server'))).lower()}`",
            f"- max rounds reached: `{str(bool(payload.get('max_rounds_reached'))).lower()}`",
            f"- real provider mode: `{str(bool(payload['real_provider_mode'])).lower()}`",
            f"- actual HTTP transport: `{str(bool(payload['actual_http_transport'])).lower()}`",
            f"- test HTTP server: `{str(bool(payload['test_http_server'])).lower()}`",
            f"- fake server evidence, not real success: `{str(bool(payload['fake_server_evidence_not_real_success'])).lower()}`",
            f"- real provider touched: `{str(bool(payload.get('real_provider_touched'))).lower()}`",
            "- raw provider body persisted: `false`",
            "- DB written: `false`",
            "- review enqueued: `false`",
            "- canonical state mutated: `false`",
            "- table-loop used: `false`",
            "- behavior memory update: `false`",
            "",
        )
    )


def _provider_preview_copy(payload: Mapping[str, Any]) -> str:
    if payload.get("real_provider_success") is True:
        return (
            "Real provider success. 真实 provider 已跑通. "
            f"provider_preset={payload.get('provider_preset')}. "
            f"provider_model={payload.get('provider_model', '')}. "
            f"stop_reason={payload.get('stop_reason')}. "
            "raw_provider_body_persisted=false. "
            "DB/review/canonical/table-loop untouched."
        )
    if payload.get("real_provider_mode"):
        return (
            "real-provider mode. actual HTTP transport. test HTTP server. "
            "fake-server evidence, not real provider success. real_network_call=false."
        )
    return "Mock provider only."


def _ledger_markdown_lines(ledger: Mapping[str, Any]) -> str:
    if not ledger:
        return "- No investigation continuity ledger was available."
    rows: list[str] = []
    sections = (
        ("npc_claims", "NPC 说法"),
        ("clue_threads", "线索线"),
        ("open_questions", "未解问题"),
        ("suspected_contradictions", "可能矛盾"),
        ("next_investigation_priorities", "下一调查优先级"),
    )
    for key, label in sections:
        for item in (ledger.get(key) or [])[:2]:
            if not isinstance(item, Mapping):
                continue
            rows.append(
                f"- {label}: {item.get('summary_zh') or item.get('summary')} "
                f"(round={item.get('source_round')}, "
                f"public_safe={str(bool(item.get('public_safe'))).lower()}, "
                f"not_authoritative={str(bool(item.get('not_authoritative'))).lower()})"
            )
    return "\n".join(rows) or "- Ledger exists, but no compact public-safe rows were available."


def _npc_claim_memory_markdown_lines(memory: Mapping[str, Any]) -> str:
    if not memory:
        return "- No NPC claim memory was available."
    rows: list[str] = []
    for npc in (memory.get("named_npcs") or [])[:3]:
        if not isinstance(npc, Mapping):
            continue
        rows.append(
            f"- Named NPCs / 具名 NPC: {npc.get('npc_display_name')} "
            f"(`{npc.get('npc_id')}`) · claims={npc.get('claim_count')} · "
            f"possible_contradictions={npc.get('possible_contradiction_count')} · "
            f"public_safe={str(bool(npc.get('public_safe'))).lower()} · "
            f"not_authoritative={str(bool(npc.get('not_authoritative'))).lower()}"
        )
    for claim in (memory.get("npc_claim_threads") or [])[:3]:
        if not isinstance(claim, Mapping):
            continue
        rows.append(
            f"- NPC claims / NPC 说法: {claim.get('npc_display_name')} · "
            f"{claim.get('claim_summary_zh') or claim.get('claim_summary')} · "
            f"status={claim.get('claim_status')} / {claim.get('claim_status_zh')} · "
            f"round={claim.get('source_round')}"
        )
    for contradiction in (memory.get("possible_npc_contradictions") or [])[:2]:
        if not isinstance(contradiction, Mapping):
            continue
        rows.append(
            f"- Possible NPC contradictions / NPC 可能矛盾: "
            f"{contradiction.get('npc_display_name')} · "
            f"{contradiction.get('contradiction_summary_zh') or contradiction.get('contradiction_summary')}"
        )
    return "\n".join(rows) or "- NPC claim memory exists, but no compact rows were available."


def _clue_graph_markdown_lines(graph: Mapping[str, Any]) -> str:
    if not graph:
        return "- No clue graph consistency data was available."
    rows: list[str] = []
    for node in (graph.get("clue_nodes") or [])[:3]:
        if not isinstance(node, Mapping):
            continue
        rows.append(
            f"- Clue nodes / 线索节点: {node.get('clue_label')} · "
            f"type={node.get('clue_type')} · round={node.get('source_round')} · "
            f"not_authoritative={str(bool(node.get('not_authoritative'))).lower()}"
        )
    for edge in (graph.get("clue_edges") or [])[:3]:
        if not isinstance(edge, Mapping):
            continue
        rows.append(
            f"- Clue dependencies / 线索依赖: {edge.get('relation_type')} · "
            f"{edge.get('relation_summary')}"
        )
    return "\n".join(rows) or "- Clue graph exists, but no compact rows were available."


def _provider_preview_card(payload: Mapping[str, Any]) -> str:
    if payload.get("real_provider_success") is True:
        return "\n".join(
            (
                "- Real provider success",
                "- 真实 provider 已跑通",
                "- Localhost Ollama",
                f"- provider_preset={payload.get('provider_preset')}",
                f"- provider_model={payload.get('provider_model', '')}",
                f"- provider_base_url_host={payload.get('provider_base_url_host', '')}",
                f"- stop_reason={payload.get('stop_reason')}",
                "- raw_provider_body_persisted=false",
                "- DB/review/canonical/table-loop untouched",
            )
        )
    if payload.get("real_provider_mode"):
        return "\n".join(
            (
                "- real-provider mode",
                "- actual HTTP transport",
                "- test HTTP server",
                "- fake-server evidence, not real provider success",
                "- real_network_call=false",
            )
        )
    return "- Mock provider only"


def _validate_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if args.mock_provider and args.real_provider:
        return ("Exactly one provider mode is required.", "provider")
    if not args.mock_provider and not args.real_provider:
        return ("Exactly one provider mode is required.", "provider")
    if args.real_provider_base_url or args.provider_base_url:
        return ("Legacy provider base-url flags are forbidden; use --base-url.", "provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    variant_error = _validate_variant_seed(args)
    if variant_error is not None:
        return variant_error
    provider_preset_error = _validate_provider_preset(args)
    if provider_preset_error is not None:
        return provider_preset_error
    display_locale_error = _validate_display_locale_arg(args)
    if display_locale_error is not None:
        return display_locale_error
    if args.script_loop_stop_round < 1:
        return ("--script-loop-stop-round must be at least 1.", "--script-loop-stop-round")
    missing_ack = _missing_required_ack(args)
    if missing_ack is not None:
        return (f"Missing required boundary acknowledgement: {missing_ack}", missing_ack)
    output_error = _validate_output_dir(Path(args.output_dir))
    if output_error is not None:
        return (output_error, "--output-dir")
    provider_error = _validate_provider_mode_args(args)
    if provider_error is not None:
        return provider_error
    return None


def _validate_variant_seed(args: argparse.Namespace) -> tuple[str, str] | None:
    if str(args.variant) not in SUPPORTED_GENERATED_VARIANTS:
        return ("--variant must be one of the supported generated presets.", "--variant")
    if not is_safe_generated_seed(str(args.seed)):
        return ("--seed must be a safe short token.", "--seed")
    return None


def _validate_provider_preset(args: argparse.Namespace) -> tuple[str, str] | None:
    if not args.provider_preset:
        return None
    try:
        validate_local_provider_preset(str(args.provider_preset))
    except ValueError:
        supported = ", ".join(SUPPORTED_LOCAL_PROVIDER_PRESETS)
        return (
            f"--provider-preset must be one of: {supported}.",
            "--provider-preset",
        )
    return None


def _validate_display_locale_arg(args: argparse.Namespace) -> tuple[str, str] | None:
    try:
        validate_display_locale(str(args.display_locale))
    except ValueError:
        supported = ", ".join(SUPPORTED_DISPLAY_LOCALES)
        return (
            f"--display-locale must be one of: {supported}.",
            "--display-locale",
        )
    return None


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if attr == "no_real_provider" and args.real_provider:
            continue
        if not bool(getattr(args, attr)):
            return flag
    if args.mock_provider and not args.no_real_provider:
        return "--no-real-provider"
    if args.real_provider:
        for attr, flag in REAL_PROVIDER_ACK_FLAGS.items():
            if not bool(getattr(args, attr)):
                return flag
    return None


def _validate_provider_mode_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if args.mock_provider:
        if args.base_url:
            return ("--base-url is only accepted with --real-provider.", "--base-url")
        return None
    if args.no_real_provider:
        return ("--real-provider cannot be combined with --no-real-provider.", "--no-real-provider")
    if not args.base_url:
        return ("--base-url is required for --real-provider.", "--base-url")
    if not is_localhost_url(str(args.base_url)):
        return ("--base-url must be a localhost HTTP(S) URL.", "--base-url")
    if args.timeout_seconds is None:
        return ("--timeout-seconds is required for --real-provider.", "--timeout-seconds")
    if (
        args.timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
        or args.timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
    ):
        return ("--timeout-seconds must be between 1 and 120.", "--timeout-seconds")
    return None


def _validate_output_dir(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
        return "Output path traversal is forbidden."
    return None


def _generation_port(args: argparse.Namespace) -> AiSandboxProviderGenerationPort:
    if args.real_provider:
        return RealProviderShapedGeneratedHttpPort(
            base_url=str(args.base_url),
            timeout_seconds=int(args.timeout_seconds),
            test_http_server=bool(args.test_http_server),
            provider_preset=args.provider_preset,
            provider_model=args.provider_model,
        )
    scenario_status = _scripted_generation_status(args.script_scenario_stop)
    party_status = _scripted_generation_status(args.script_party_stop)
    unsafe_marker = str(args.script_unsafe_marker) if args.script_unsafe_marker else None
    return ScriptedGeneratedProviderPort(
        players=args.players,
        variant=str(args.variant),
        seed=str(args.seed),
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


def _loop_turn_port(args: argparse.Namespace) -> object:
    if args.real_provider:
        return RealProviderShapedGeneratedLoopHttpTurnPort(
            base_url=str(args.base_url),
            timeout_seconds=int(args.timeout_seconds),
            test_http_server=bool(args.test_http_server),
            provider_preset=args.provider_preset,
            provider_model=args.provider_model,
        )
    scripted_status = None if args.script_loop_stop == "repeated_action_loop" else args.script_loop_stop
    unsafe_marker = (
        str(args.script_unsafe_marker)
        if args.script_unsafe_marker and args.script_loop_stop == "safety_stop"
        else None
    )
    if args.script_loop_stop == "repeated_action_loop":
        return ScriptedGeneratedLoopTurnPort(
            variant=str(args.variant),
            scripted_actor_id=args.script_loop_stop_actor,
            scripted_round_index=args.script_loop_stop_round,
        )
    return ScriptedGeneratedLoopTurnPort(
        variant=str(args.variant),
        scripted_status=scripted_status,
        scripted_actor_id=args.script_loop_stop_actor,
        scripted_round_index=args.script_loop_stop_round,
        unsafe_marker=unsafe_marker,
    )


def _provider_mode(args: argparse.Namespace) -> str:
    if args.real_provider and args.test_http_server:
        return "real_provider_flag_fake_server"
    if args.real_provider:
        return "real_provider_flag"
    return "mock_provider"


def _provider_base_url_host(args: argparse.Namespace) -> str:
    if not args.real_provider or not args.base_url:
        return ""
    return str(urlparse(str(args.base_url)).hostname or "")


def _round_strategy_hint_for_preview(variant: str, max_rounds: int) -> str:
    normalized = str(variant or DEFAULT_GENERATED_VARIANT).strip().casefold()
    rounds = max(1, int(max_rounds or 1))
    profiles = {
        "fog-hotel": (
            "slow-burn witness setup",
            "testimony and room evidence cross-check",
            "missing guest contradiction handoff",
        ),
        "locked-museum": (
            "exhibit object and archive setup",
            "security log and mechanism cross-check",
            "evidence-chain hypothesis handoff",
        ),
        "midnight-train": (
            "carriage movement and ticket setup",
            "passenger pressure and risky movement",
            "timetable danger handoff",
        ),
    }
    selected = profiles.get(normalized, profiles["fog-hotel"])[: min(rounds, 3)]
    return " -> ".join(selected)


def _real_provider_success(
    *,
    real_provider_mode: bool,
    provider_called: bool,
    test_http_server: bool,
    stop_reason: str,
    raw_provider_body_persisted: bool,
    db_written: bool,
    review_enqueued: bool,
    canonical_state_mutated: bool,
    table_loop_used: bool,
    behavior_memory_updated: bool,
) -> bool:
    return (
        real_provider_mode
        and provider_called
        and not test_http_server
        and stop_reason == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
        and not raw_provider_body_persisted
        and not db_written
        and not review_enqueued
        and not canonical_state_mutated
        and not table_loop_used
        and not behavior_memory_updated
    )


def _real_provider_smoke_status(
    *,
    real_provider_mode: bool,
    test_http_server: bool,
    real_provider_success: bool,
) -> str:
    if real_provider_success:
        return "completed"
    if real_provider_mode and test_http_server:
        return "fake_server_evidence_not_real_success"
    if real_provider_mode:
        return "failed_safe"
    return "mock_provider_only"


def _safe_generation_failure(
    status: str,
    *,
    diagnostics: Mapping[str, Any] | None = None,
) -> AiSandboxProviderGenerationProviderResult:
    return AiSandboxProviderGenerationProviderResult.build(
        status=_safe_provider_status(status),
        safe_payload={},
        raw_provider_body=None,
        diagnostics=diagnostics,
    )


def _http_turn_payload(
    actor_input: AiSandboxProviderFullAutoActorInput,
    *,
    test_http_server: bool,
    provider_preset: str | None = None,
    provider_model: str | None = None,
) -> JsonObject:
    payload = actor_input.to_payload()
    payload["request_type"] = "loop_turn"
    payload["request_metadata"] = {
        "adapter": "generated_full_auto_real_provider_flag_http_transport",
        "provider_body_persisted": False,
        "raw_body_never_persisted": True,
        "not_authoritative": True,
        "test_http_server": bool(test_http_server),
        "provider_preset": provider_preset or "project-safe-json",
        "provider_request_shape": local_provider_request_shape(provider_preset),
        "provider_response_shape": local_provider_response_shape(provider_preset),
        "provider_model": str(provider_model or "").strip(),
        "provider_model_not_required": provider_preset == "llama-cpp-completion",
    }
    return payload


def _safe_http_turn_failure(
    actor_input: AiSandboxProviderFullAutoActorInput,
    status: str,
    *,
    diagnostics: Mapping[str, Any] | None = None,
) -> AiSandboxProviderFullAutoTurnOutput:
    safe_status = _safe_provider_status(status)
    contract_metadata = _turn_contract_metadata(
        diagnostics,
        actor_input=actor_input,
        fallback_error_code=safe_status,
    )
    return AiSandboxProviderFullAutoTurnOutput.build(
        actor_id=actor_input.actor_id,
        role=actor_input.role,
        round_index=actor_input.round_index,
        status=safe_status,
        safe_summary=f"safe-http-{safe_status}-{actor_input.actor_id}",
        event_kind=(
            AiSandboxSyntheticEventKind.KP_NARRATION
            if actor_input.role == AiSandboxActorRole.KEEPER
            else AiSandboxSyntheticEventKind.PLAYER_INTENT
        ),
        metadata={
            "source": "generated_full_auto_http_safe_failure",
            "provider_body_persisted": "false",
            **contract_metadata,
        },
    )


def _scripted_rule_cue_metadata(
    actor_input: AiSandboxProviderFullAutoActorInput,
    *,
    variant: str,
) -> Mapping[str, str]:
    normalized_variant = str(variant or DEFAULT_GENERATED_VARIANT).strip().casefold()
    if normalized_variant == "locked-museum":
        if actor_input.round_index == 1 and actor_input.role == AiSandboxActorRole.KEEPER:
            return {
                "rule_cues": "clue_discovered,clue_missed_or_uncertain",
                "discovered_clue_refs": "clue-brass-key",
                "uncertain_clue_refs": "clue-locked-register",
            }
        if actor_input.round_index == 1 and actor_input.actor_id == "investigator-1":
            return {
                "rule_cue": "npc_reaction_shift",
                "npc_ref": "npc-night-clerk",
            }
    if normalized_variant == "midnight-train":
        if actor_input.round_index == 1 and actor_input.role == AiSandboxActorRole.KEEPER:
            return {
                "rule_cues": "npc_reaction_shift,clue_missed_or_uncertain",
                "uncertain_clue_refs": "clue-locked-register",
                "npc_ref": "npc-night-clerk",
            }
        if actor_input.round_index == 1 and actor_input.actor_id == "investigator-1":
            return {
                "rule_cue": "clue_discovered",
                "discovered_clue_refs": "clue-brass-key",
            }
    if actor_input.round_index == 1 and actor_input.role == AiSandboxActorRole.KEEPER:
        return {
            "rule_cues": "clue_discovered,npc_reaction_shift",
            "discovered_clue_refs": "clue-brass-key",
            "npc_ref": "npc-night-clerk",
        }
    if actor_input.round_index == 1 and actor_input.actor_id == "investigator-1":
        return {
            "rule_cue": "clue_missed_or_uncertain",
            "uncertain_clue_refs": "clue-locked-register",
        }
    return {}


def _safe_provider_status(value: Any) -> str:
    text = str(value or "").strip().casefold()
    allowed = {
        "ok",
        "provider_error",
        "endpoint_unavailable",
        "timeout",
        "invalid_json",
        "invalid_output",
        "collector_mismatch",
        "safety_stop",
        "missing_response_field",
        "unsupported_preset",
        "json_parse_failed",
        "json_schema_missing_required_field",
        "json_schema_wrong_type",
        "json_schema_unsafe_marker",
        "unsupported_contract_stage",
        "turn_json_parse_failed",
        "turn_json_empty_output",
        "turn_json_missing_required_field",
        "turn_json_wrong_type",
        "turn_json_invalid_enum",
        "turn_json_unsafe_marker",
        "turn_json_repair_failed",
        "secret_boundary_violation",
        "visibility_violation",
        "repeated_action_loop",
        "combat_or_san_required",
        "dice_required",
        "user_pause",
    }
    if text in {"missing_response_field", "unsupported_preset"}:
        return "invalid_output"
    if text in {"json_parse_failed"}:
        return "invalid_json"
    if text == "response_too_large":
        return "provider_error"
    return text if text in allowed else "safety_stop"


def _turn_contract_metadata(
    diagnostics: Mapping[str, Any] | None,
    *,
    actor_input: AiSandboxProviderFullAutoActorInput,
    fallback_error_code: str,
) -> Mapping[str, str]:
    metadata: dict[str, str] = {
        "turn_contract_stage": "loop_turn",
        "turn_contract_error_code": str(fallback_error_code or "invalid_output"),
        "turn_contract_missing_fields": "",
        "turn_contract_wrong_type_fields": "",
        "turn_contract_invalid_enum_fields": "",
        "turn_contract_repair_actions": "",
        "turn_contract_repair_attempted": "false",
        "turn_contract_repair_success": "false",
        "turn_contract_actor_id": actor_input.actor_id,
        "turn_contract_actor_role": actor_input.role.value,
        "raw_provider_body_persisted": "false",
    }
    if not isinstance(diagnostics, Mapping):
        return metadata
    metadata.update(
        {
            "turn_contract_stage": str(
                diagnostics.get("contract_stage") or "loop_turn"
            ),
            "turn_contract_error_code": str(
                diagnostics.get("contract_error_code") or fallback_error_code
            ),
            "turn_contract_missing_fields": ",".join(
                str(item) for item in _list_metadata(diagnostics.get("missing_fields"))
            ),
            "turn_contract_wrong_type_fields": ",".join(
                str(item) for item in _list_metadata(diagnostics.get("wrong_type_fields"))
            ),
            "turn_contract_invalid_enum_fields": ",".join(
                str(item) for item in _list_metadata(diagnostics.get("invalid_enum_fields"))
            ),
            "turn_contract_repair_actions": ",".join(
                str(item) for item in _list_metadata(diagnostics.get("repair_actions"))
            ),
            "turn_contract_repair_attempted": str(
                bool(diagnostics.get("repair_attempted"))
            ).lower(),
            "turn_contract_repair_success": str(
                bool(diagnostics.get("repair_success"))
            ).lower(),
            "turn_contract_actor_id": str(
                diagnostics.get("actor_id") or actor_input.actor_id
            ),
            "turn_contract_actor_role": str(
                diagnostics.get("actor_role") or actor_input.role.value
            ),
            "raw_provider_body_persisted": "false",
        }
    )
    return metadata


def _event_kind(value: Any, role: AiSandboxActorRole) -> AiSandboxSyntheticEventKind:
    text = str(value or "").strip()
    if text:
        by_name = AiSandboxSyntheticEventKind.__members__.get(text.upper())
        if by_name is not None:
            return by_name
        try:
            return AiSandboxSyntheticEventKind(text.casefold())
        except ValueError:
            pass
    return (
        AiSandboxSyntheticEventKind.KP_NARRATION
        if role == AiSandboxActorRole.KEEPER
        else AiSandboxSyntheticEventKind.PLAYER_INTENT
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
            "quality_summary": {
                "opening_scene_summary": "",
                "location_count": 0,
                "npc_count": 0,
                "clue_count": 0,
                "core_clue_count": 0,
                "red_herring_count": 0,
                "clue_graph_path": "",
            },
        }
    clue_graph_metadata = dict(scenario.clue_graph_ref.metadata or {}) if scenario.clue_graph_ref else {}
    return {
        "scenario_id": scenario.scenario_id,
        "scenario_artifact_fingerprint": stable_fingerprint(scenario.to_payload()),
        "public_premise": scenario.public_premise,
        "public_premise_fingerprint": scenario.public_premise_fingerprint,
        "kp_only_truth_fingerprint": scenario.kp_only_truth_fingerprint,
        "quality_summary": {
            "opening_scene_summary": (
                scenario.opening_scene_ref.summary if scenario.opening_scene_ref else ""
            ),
            "location_count": len(scenario.location_refs),
            "npc_count": len(scenario.npc_refs),
            "clue_count": len(scenario.clue_refs) + len(scenario.red_herring_refs),
            "core_clue_count": (
                len(scenario.clue_graph_ref.required_core_clue_ids)
                if scenario.clue_graph_ref
                else 0
            ),
            "red_herring_count": len(scenario.red_herring_refs),
            "clue_graph_path": clue_graph_metadata.get("path", ""),
            "final_reveal_ref": clue_graph_metadata.get("final_reveal_ref", ""),
        },
    }


def _party_payload(party: Any) -> JsonObject:
    if party is None:
        return {
            "party_id": None,
            "party_artifact_fingerprint": "",
            "roster": [],
            "quality_summary": {
                "kp_style": "",
                "kp_pacing": "",
                "kp_safety_boundary": "",
                "investigator_public_summaries": [],
            },
            "player_private_preview_actor_ids": [],
        }
    roster = []
    if party.kp_profile is not None:
        kp_metadata = dict(party.kp_profile.metadata or {})
        roster.append(
            {
                "actor_id": party.kp_profile.actor_id,
                "role": "keeper",
                "display_name": party.kp_profile.display_name,
                "keeper_style": kp_metadata.get("keeper_style", ""),
                "pacing": kp_metadata.get("pacing", ""),
            }
        )
    investigator_public_summaries = []
    for profile in party.investigator_profiles:
        metadata = dict(profile.metadata or {})
        investigator_public_summaries.append(
            {
                "actor_id": profile.actor_id,
                "display_name": profile.display_name,
                "archetype": profile.archetype,
                "occupation": profile.occupation,
                "motivation": metadata.get("motivation", ""),
                "flaw_or_fear": metadata.get("flaw_or_fear", ""),
                "personal_hook": metadata.get("personal_hook", ""),
                "public_summary": metadata.get("public_summary", ""),
                "investigation_skills": list(profile.skill_focus_tags),
            }
        )
    roster.extend(
        {
            "actor_id": profile.actor_id,
            "role": "player",
            "display_name": profile.display_name,
            "archetype": profile.archetype,
            "occupation": profile.occupation,
        }
        for profile in party.investigator_profiles
    )
    kp_metadata = dict(party.kp_profile.metadata or {}) if party.kp_profile else {}
    return {
        "party_id": party.party_id,
        "party_artifact_fingerprint": stable_fingerprint(party.to_payload()),
        "roster": roster,
        "quality_summary": {
            "kp_style": kp_metadata.get("keeper_style", ""),
            "kp_pacing": kp_metadata.get("pacing", ""),
            "kp_safety_boundary": kp_metadata.get("safety_boundary", ""),
            "investigator_public_summaries": investigator_public_summaries,
        },
        "player_private_preview_actor_ids": [
            profile.actor_id for profile in party.investigator_profiles
        ],
    }


def _variant_behavior_payload(scenario: Any, party: Any) -> JsonObject:
    scenario_metadata = dict(getattr(scenario, "metadata", {}) or {})
    party_metadata = dict(getattr(party, "metadata", {}) or {})
    return {
        "variant": scenario_metadata.get("variant", party_metadata.get("variant", "")),
        "seed": scenario_metadata.get("seed", party_metadata.get("seed", "")),
        "behavior_label": scenario_metadata.get("variant_behavior_label", ""),
        "summary": scenario_metadata.get("variant_behavior_summary", ""),
        "scenario_focus_labels": list(
            _pipe_metadata(scenario_metadata.get("scenario_focus_labels"))
        ),
        "party_archetype_labels": list(
            _pipe_metadata(party_metadata.get("party_archetype_profile"))
        ),
        "kp_pacing_label": scenario_metadata.get("kp_pacing_label", ""),
        "rule_cue_profile": list(
            _csv_metadata(
                party_metadata.get("rule_cue_profile")
                or scenario_metadata.get("rule_cue_profile")
            )
        ),
        "clue_progression_labels": list(
            _pipe_metadata(
                party_metadata.get("clue_progression_labels")
                or scenario_metadata.get("clue_progression_labels")
            )
        ),
        "pressure_type": scenario_metadata.get("pressure_type", ""),
        "variant_behavior_fingerprint": scenario_metadata.get(
            "variant_behavior_fingerprint",
            party_metadata.get("variant_behavior_fingerprint", ""),
        ),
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
            "actor_role": (event.metadata or {}).get("actor_role", ""),
            "action_intent": (event.metadata or {}).get("action_intent", ""),
            "action_intent_zh": (event.metadata or {}).get("action_intent_zh", ""),
            "public_action_summary": (event.metadata or {}).get(
                "public_action_summary",
                "",
            ),
            "action_choice_reason": (event.metadata or {}).get(
                "action_choice_reason",
                "",
            ),
            "action_choice_reason_zh": (event.metadata or {}).get(
                "action_choice_reason_zh",
                "",
            ),
            "keeper_response_type": (event.metadata or {}).get(
                "keeper_response_type",
                "",
            ),
            "keeper_response_type_zh": (event.metadata or {}).get(
                "keeper_response_type_zh",
                "",
            ),
            "public_response_summary": (event.metadata or {}).get(
                "public_response_summary",
                "",
            ),
            "keeper_response_reason": (event.metadata or {}).get(
                "keeper_response_reason",
                "",
            ),
            "keeper_response_reason_zh": (event.metadata or {}).get(
                "keeper_response_reason_zh",
                "",
            ),
            "variant_action_profile_match": _bool_metadata(
                (event.metadata or {}).get("variant_action_profile_match")
            ),
            "previous_turn_link_present": _bool_metadata(
                (event.metadata or {}).get("previous_turn_link_present")
            ),
            "scene_progression_tag": (event.metadata or {}).get(
                "scene_progression_tag",
                "",
            ),
            "scene_progression_tag_zh": (event.metadata or {}).get(
                "scene_progression_tag_zh",
                "",
            ),
            "turn_contract_stage": (event.metadata or {}).get(
                "turn_contract_stage",
                "",
            ),
            "turn_contract_error_code": (event.metadata or {}).get(
                "turn_contract_error_code",
                "",
            ),
            "turn_contract_repair_attempted": _bool_metadata(
                (event.metadata or {}).get("turn_contract_repair_attempted")
            ),
            "turn_contract_repair_success": _bool_metadata(
                (event.metadata or {}).get("turn_contract_repair_success")
            ),
            "not_authoritative": event.not_authoritative,
            "rule_cue_types": _csv_metadata((event.metadata or {}).get("rule_cue_types")),
            "discovered_clue_refs": _csv_metadata(
                (event.metadata or {}).get("discovered_clue_refs")
            ),
            "uncertain_clue_refs": _csv_metadata(
                (event.metadata or {}).get("uncertain_clue_refs")
            ),
        }
        for event in loop_result.final_state.timeline_events
    ]


def _bool_metadata(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() == "true"


def _timeline_semantic_label(event: Mapping[str, Any]) -> str:
    if event.get("action_intent"):
        return f"{event.get('action_intent')} ({event.get('action_intent_zh')})"
    if event.get("keeper_response_type"):
        return (
            f"{event.get('keeper_response_type')} "
            f"({event.get('keeper_response_type_zh')})"
        )
    return "unclassified"


def _timeline_reason_label(event: Mapping[str, Any]) -> str:
    if event.get("action_choice_reason"):
        return (
            f"{event.get('action_choice_reason')} / "
            f"{event.get('action_choice_reason_zh')}"
        )
    if event.get("keeper_response_reason"):
        return (
            f"{event.get('keeper_response_reason')} / "
            f"{event.get('keeper_response_reason_zh')}"
        )
    return "no_action_choice_reason"


def _distribution_label(value: Any) -> str:
    if not isinstance(value, Mapping):
        return ""
    return ", ".join(f"{key}={count}" for key, count in sorted(value.items()))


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


def _contract_diagnostics_payload(
    generation_result: AiSandboxProviderGenerationResult,
) -> JsonObject:
    metadata = dict(generation_result.validation.sanitized_metadata or {})
    if not metadata:
        return {
            "contract_stage": "",
            "contract_error_code": "",
            "missing_fields": [],
            "wrong_type_fields": [],
            "repair_attempted": False,
            "repair_success": False,
            "sanitized_output_shape": {},
            "raw_provider_body_persisted": False,
        }
    return {
        "contract_stage": str(metadata.get("contract_stage") or ""),
        "contract_error_code": str(metadata.get("contract_error_code") or ""),
        "missing_fields": list(_list_metadata(metadata.get("missing_fields"))),
        "wrong_type_fields": list(_list_metadata(metadata.get("wrong_type_fields"))),
        "repair_attempted": _bool_metadata(metadata.get("repair_attempted")),
        "repair_success": _bool_metadata(metadata.get("repair_success")),
        "sanitized_output_shape": (
            dict(metadata.get("sanitized_output_shape") or {})
            if isinstance(metadata.get("sanitized_output_shape"), Mapping)
            else {}
        ),
        "raw_provider_body_persisted": False,
    }


def _turn_contract_diagnostics_payload(
    loop_result: AiSandboxProviderFullAutoLoopResult | None,
) -> JsonObject:
    if loop_result is None:
        return {
            "turn_contract_stage": "",
            "turn_contract_error_code": "",
            "turn_contract_missing_fields": [],
            "turn_contract_wrong_type_fields": [],
            "turn_contract_invalid_enum_fields": [],
            "turn_contract_repair_actions": [],
            "turn_contract_repair_attempted": False,
            "turn_contract_repair_success": False,
            "turn_contract_actor_id": "",
            "turn_contract_actor_role": "",
            "raw_provider_body_persisted": False,
        }
    metadata = dict(loop_result.final_state.metadata or {})
    return {
        "turn_contract_stage": str(metadata.get("turn_contract_stage") or ""),
        "turn_contract_error_code": str(metadata.get("turn_contract_error_code") or ""),
        "turn_contract_missing_fields": list(
            _csv_metadata(metadata.get("turn_contract_missing_fields"))
        ),
        "turn_contract_wrong_type_fields": list(
            _csv_metadata(metadata.get("turn_contract_wrong_type_fields"))
        ),
        "turn_contract_invalid_enum_fields": list(
            _csv_metadata(metadata.get("turn_contract_invalid_enum_fields"))
        ),
        "turn_contract_repair_actions": list(
            _csv_metadata(metadata.get("turn_contract_repair_actions"))
        ),
        "turn_contract_repair_attempted": _bool_metadata(
            metadata.get("turn_contract_repair_attempted")
        ),
        "turn_contract_repair_success": _bool_metadata(
            metadata.get("turn_contract_repair_success")
        ),
        "turn_contract_actor_id": str(metadata.get("turn_contract_actor_id") or ""),
        "turn_contract_actor_role": str(
            metadata.get("turn_contract_actor_role") or ""
        ),
        "raw_provider_body_persisted": False,
    }


def _rule_cue_summary(
    loop_result: AiSandboxProviderFullAutoLoopResult | None,
) -> JsonObject:
    if loop_result is None:
        return {
            "cue_count": 0,
            "cue_types": [],
            "stop_reason": None,
            "rule_cue_fingerprint": "",
            "clue_progression": {
                "discovered_clue_refs": [],
                "uncertain_clue_refs": [],
                "remaining_core_clue_count": "",
            },
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "db_written": False,
            "review_enqueued": False,
        }
    metadata = dict(loop_result.final_state.metadata or {})
    return {
        "cue_count": int(metadata.get("rule_cue_count", "0") or 0),
        "cue_types": list(_csv_metadata(metadata.get("rule_cue_types"))),
        "stop_reason": metadata.get("stop_reason_from_rule_cue") or None,
        "rule_cue_fingerprint": metadata.get("latest_rule_cue_fingerprint", ""),
        "clue_progression": {
            "discovered_clue_refs": list(_csv_metadata(metadata.get("discovered_clue_refs"))),
            "uncertain_clue_refs": list(_csv_metadata(metadata.get("uncertain_clue_refs"))),
            "remaining_core_clue_count": metadata.get("remaining_core_clue_count", ""),
        },
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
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


def _csv_metadata(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(dict.fromkeys(part.strip() for part in parts if part and part.strip()))


def _list_metadata(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,) if value else ()
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return tuple(str(item) for item in value if str(item).strip())
    return (str(value),)


def _pipe_metadata(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split("|")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        parts = [str(item) for item in value]
    else:
        parts = [str(value)]
    return tuple(dict.fromkeys(part.strip() for part in parts if part and part.strip()))


def _safe_hint_tuple(values: Sequence[str]) -> tuple[str, ...]:
    hints = tuple(_safe_hint(value) for value in values)
    return tuple(hint for hint in hints if hint)[:4]


def _safe_hint(value: Any) -> str:
    text = str(value or "").strip().replace("\n", " ").replace("\r", " ")
    allowed = "".join(
        char for char in text if char.isalnum() or char in " _-/·，,()（）:"
    )
    if _scan_forbidden_text(allowed) is not None:
        return ""
    return allowed[:96]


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
