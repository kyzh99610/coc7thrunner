from __future__ import annotations

import argparse
import io
import json
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import is_localhost_url
from coc_runner.application.ai_sandbox_display_locale import (
    DEFAULT_DISPLAY_LOCALE,
    SUPPORTED_DISPLAY_LOCALES,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.application.ai_sandbox_local_provider_preset import (
    local_provider_request_shape,
    local_provider_response_shape,
    validate_local_provider_preset,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    DEFAULT_GENERATED_SEED,
    DEFAULT_GENERATED_VARIANT,
    SUPPORTED_GENERATED_VARIANTS,
    is_safe_generated_seed,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    run_ai_sandbox_generated_full_auto_replay_viewer,
)
from scripts.visual_smoke_generated_provider_full_auto_report import run_visual_smoke


ACK_FLAGS = {
    "localhost_provider_ack": "--localhost-provider-ack",
    "shim_model_already_running_ack": "--shim-model-already-running-ack",
    "operator_verified_endpoint_ack": "--operator-verified-endpoint-ack",
    "raw_body_never_persisted_ack": "--raw-body-never-persisted-ack",
    "no_process_manager": "--no-process-manager",
    "no_retry": "--no-retry",
    "no_db_write": "--no-db-write",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
}

DEFAULT_PROVIDER_PRESET = "openai-compatible-chat"
ALLOWED_MANUAL_MAX_ROUNDS = (1, 2, 3, 5)
FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Optional manual generated full-auto real-provider smoke preflight. "
            "It only calls an explicit localhost provider after all operator "
            "safety acknowledgements are present; otherwise it writes a skip "
            "report. It never starts provider, shim, model, DB, review, route, "
            "or table-loop services."
        )
    )
    parser.add_argument("--base-url")
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=1)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--provider-model")
    parser.add_argument("--provider-model-source")
    parser.add_argument("--variant", default=DEFAULT_GENERATED_VARIANT)
    parser.add_argument("--seed", default=DEFAULT_GENERATED_SEED)
    parser.add_argument("--local-scenario-pack")
    parser.add_argument("--player-archetype", action="append")
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--timeout-seconds", type=int, default=30)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    parser.add_argument("--localhost-provider-ack", action="store_true")
    parser.add_argument("--shim-model-already-running-ack", action="store_true")
    parser.add_argument("--operator-verified-endpoint-ack", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--no-process-manager", action="store_true")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--test-http-server", action="store_true", help=argparse.SUPPRESS)
    return parser


def run_manual_smoke(
    *,
    base_url: str | None,
    output_dir: Path,
    players: int = 2,
    max_rounds: int = 1,
    timeout_seconds: int = 30,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
    test_http_server: bool = False,
    provider_preset: str | None = DEFAULT_PROVIDER_PRESET,
    provider_model: str | None = None,
    provider_model_source: str | None = None,
    variant: str = DEFAULT_GENERATED_VARIANT,
    seed: str = DEFAULT_GENERATED_SEED,
    local_scenario_pack_path: str | None = None,
    player_archetype_hints: Sequence[str] | None = None,
    display_locale: str = DEFAULT_DISPLAY_LOCALE,
    acknowledgements: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    try:
        locale_fields = display_locale_payload(display_locale)
    except ValueError:
        return {
            "ok": False,
            "skipped": True,
            "skip_reason": "unsupported_display_locale",
            "display_locale": str(display_locale or ""),
            "language_preference": "unsupported",
            "localized_copy_profile": "unsupported",
            "supported_display_locales": list(SUPPORTED_DISPLAY_LOCALES),
            "provider_called": False,
            "real_provider_called": False,
            "raw_provider_body_persisted": False,
            "process_manager_used": False,
            "retry_used": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
        }
    output_dir.mkdir(parents=True, exist_ok=True)
    preset_fields = _provider_preset_fields(
        provider_preset,
        provider_model=provider_model,
        provider_model_source=provider_model_source,
    )
    preflight_issue = _preflight_issue(
        base_url=base_url,
        output_dir=output_dir,
        players=players,
        max_rounds=max_rounds,
        timeout_seconds=timeout_seconds,
        provider_preset=provider_preset,
        provider_model=provider_model,
        variant=variant,
        seed=seed,
        display_locale=display_locale,
        acknowledgements=dict(acknowledgements or {}),
    )
    if preflight_issue is not None:
        return _write_skip_report(
            output_dir=output_dir,
            reason=preflight_issue,
            base_url=base_url,
            players=players,
            max_rounds=max_rounds,
            preset_fields=preset_fields,
            locale_fields=locale_fields,
        )

    cli_output_dir = output_dir / "_cli"
    smoke_dir = output_dir / "_smoke"
    final_paths = {
        "run_json": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-run.json",
        "preview_md": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-preview.md",
        "summary_md": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-run-summary.md",
        "report_html": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-report.html",
        "replay_html": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-replay-viewer.html",
        "replay_md": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-replay-viewer.md",
        "smoke_json": output_dir / f"generated-provider-full-auto-real-provider-manual-smoke-report-{width}x{height}.json",
        "smoke_md": output_dir / "generated-provider-full-auto-real-provider-manual-smoke-visual-smoke.md",
        "smoke_png": output_dir / f"generated-provider-full-auto-real-provider-manual-smoke-report-{width}x{height}.png",
    }
    public_safe_hints = _safe_hint_tuple(player_archetype_hints or ())

    cli_stdout = io.StringIO()
    cli_stderr = io.StringIO()
    cli_args = [
        "--sample",
        "generated-fog-hotel-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(cli_output_dir),
        "--display-locale",
        str(locale_fields["display_locale"]),
        "--real-provider",
        "--provider-preset",
        str(preset_fields["provider_preset"]),
        "--provider-model",
        str(preset_fields["provider_model"]),
        "--provider-model-source",
        str(preset_fields["provider_model_source"]),
        "--variant",
        str(variant),
        "--seed",
        str(seed),
        "--base-url",
        str(base_url),
        "--timeout-seconds",
        str(timeout_seconds),
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
        "--localhost-provider-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "--no-process-manager",
        "--no-retry",
    ]
    if local_scenario_pack_path:
        cli_args.extend(("--local-scenario-pack", str(local_scenario_pack_path)))
    for hint in public_safe_hints:
        cli_args.extend(("--player-archetype", hint))
    if test_http_server:
        cli_args.append("--test-http-server")
    cli_code = run_ai_sandbox_generated_provider_full_auto_preview(
        cli_args,
        stdout=cli_stdout,
        stderr=cli_stderr,
    )
    if cli_code != 0:
        return _write_failure_report(
            output_dir=output_dir,
            reason="manual_smoke_cli_failed",
            detail=cli_stderr.getvalue(),
            paths=final_paths,
            preset_fields=preset_fields,
            locale_fields=locale_fields,
        )

    shutil.copyfile(
        cli_output_dir / "generated-provider-full-auto-run.json",
        final_paths["run_json"],
    )
    shutil.copyfile(
        cli_output_dir / "generated-provider-full-auto-preview.md",
        final_paths["preview_md"],
    )
    shutil.copyfile(
        cli_output_dir / "generated-provider-full-auto-run-summary.md",
        final_paths["summary_md"],
    )
    if test_http_server:
        _normalize_fake_server_manual_run_json(final_paths["run_json"])

    report_stdout = io.StringIO()
    report_stderr = io.StringIO()
    report_code = run_ai_sandbox_generated_provider_full_auto_report_html(
        [
            "--run-json",
            str(final_paths["run_json"]),
            "--preview-md",
            str(final_paths["preview_md"]),
            "--summary-md",
            str(final_paths["summary_md"]),
            "--output",
            str(final_paths["report_html"]),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--mock-provider-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=report_stdout,
        stderr=report_stderr,
    )
    if report_code != 0:
        return _write_failure_report(
            output_dir=output_dir,
            reason="manual_smoke_report_failed",
            detail=report_stderr.getvalue(),
            paths=final_paths,
            preset_fields=preset_fields,
            locale_fields=locale_fields,
        )

    replay_stdout = io.StringIO()
    replay_stderr = io.StringIO()
    replay_code = run_ai_sandbox_generated_full_auto_replay_viewer(
        [
            "--run-json",
            str(final_paths["run_json"]),
            "--preview-md",
            str(final_paths["preview_md"]),
            "--summary-md",
            str(final_paths["summary_md"]),
            "--output-html",
            str(final_paths["replay_html"]),
            "--output-md",
            str(final_paths["replay_md"]),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=replay_stdout,
        stderr=replay_stderr,
    )
    if replay_code != 0:
        return _write_failure_report(
            output_dir=output_dir,
            reason="manual_smoke_replay_viewer_failed",
            detail=replay_stderr.getvalue(),
            paths=final_paths,
            preset_fields=preset_fields,
            locale_fields=locale_fields,
        )

    smoke_payload = run_visual_smoke(
        html_path=final_paths["report_html"],
        output_dir=smoke_dir,
        width=width,
        height=height,
        skip_screenshot=skip_screenshot,
    )
    shutil.copyfile(
        smoke_dir / f"generated-provider-full-auto-report-{width}x{height}.json",
        final_paths["smoke_json"],
    )
    shutil.copyfile(
        smoke_dir / "generated-provider-full-auto-report-visual-smoke.md",
        final_paths["smoke_md"],
    )
    smoke_png = smoke_dir / f"generated-provider-full-auto-report-{width}x{height}.png"
    if smoke_png.exists():
        shutil.copyfile(smoke_png, final_paths["smoke_png"])

    run_payload = json.loads(final_paths["run_json"].read_text(encoding="utf-8"))
    return {
        "ok": bool(smoke_payload.get("success")),
        **preset_fields,
        **locale_fields,
        "skipped": False,
        "stop_reason": run_payload.get("stop_reason"),
        "contract_stage": run_payload.get("contract_stage", ""),
        "contract_error_code": run_payload.get("contract_error_code", ""),
        "missing_fields": run_payload.get("missing_fields", []),
        "wrong_type_fields": run_payload.get("wrong_type_fields", []),
        "repair_attempted": run_payload.get("repair_attempted", False),
        "repair_success": run_payload.get("repair_success", False),
        "real_provider_success": run_payload.get("real_provider_success", False),
        "real_provider_smoke_status": run_payload.get(
            "real_provider_smoke_status",
            "",
        ),
        "provider_called": run_payload.get("provider_called", True),
        "not_mock_provider": run_payload.get("not_mock_provider", True),
        "not_fake_server": run_payload.get("not_fake_server", not test_http_server),
        "provider_base_url_host": run_payload.get("provider_base_url_host", ""),
        "max_rounds_reached": run_payload.get("max_rounds_reached", False),
        "turn_contract_stage": run_payload.get("turn_contract_stage", ""),
        "turn_contract_error_code": run_payload.get("turn_contract_error_code", ""),
        "turn_contract_missing_fields": run_payload.get(
            "turn_contract_missing_fields",
            [],
        ),
        "turn_contract_wrong_type_fields": run_payload.get(
            "turn_contract_wrong_type_fields",
            [],
        ),
        "turn_contract_invalid_enum_fields": run_payload.get(
            "turn_contract_invalid_enum_fields",
            [],
        ),
        "turn_contract_repair_actions": run_payload.get(
            "turn_contract_repair_actions",
            [],
        ),
        "turn_contract_repair_attempted": run_payload.get(
            "turn_contract_repair_attempted",
            False,
        ),
        "turn_contract_repair_success": run_payload.get(
            "turn_contract_repair_success",
            False,
        ),
        "turn_contract_actor_id": run_payload.get("turn_contract_actor_id", ""),
        "turn_contract_actor_role": run_payload.get("turn_contract_actor_role", ""),
        "variant": run_payload.get("variant", variant),
        "seed": run_payload.get("seed", seed),
        "player_archetype_hints": list(public_safe_hints),
        "generation_provider_call_count": run_payload.get("generation_provider_call_count"),
        "run_provider_call_count": run_payload.get("run_provider_call_count"),
        "total_provider_call_count": run_payload.get("total_provider_call_count"),
        "run_json_path": str(final_paths["run_json"]),
        "preview_md_path": str(final_paths["preview_md"]),
        "summary_md_path": str(final_paths["summary_md"]),
        "report_html_path": str(final_paths["report_html"]),
        "replay_html_path": str(final_paths["replay_html"]),
        "replay_md_path": str(final_paths["replay_md"]),
        "smoke_json_path": str(final_paths["smoke_json"]),
        "smoke_md_path": str(final_paths["smoke_md"]),
        "screenshot_path": str(final_paths["smoke_png"]),
        "screenshot_skipped": smoke_payload.get("screenshot_error") == "skipped",
        "test_http_server": bool(test_http_server),
        "provider_called": True,
        "real_provider_called": not test_http_server,
        "scenario_generated": run_payload.get("scenario_generated"),
        "party_generated": run_payload.get("party_generated"),
        "run_completed": run_payload.get("run_completed"),
        "raw_provider_body_persisted": run_payload.get("raw_provider_body_persisted"),
        "process_manager_used": False,
        "retry_used": run_payload.get("retry_used", False),
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_manual_smoke(
        base_url=args.base_url,
        output_dir=Path(args.output_dir),
        players=args.players,
        max_rounds=args.max_rounds,
        timeout_seconds=args.timeout_seconds,
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
        test_http_server=args.test_http_server,
        provider_preset=args.provider_preset,
        provider_model=args.provider_model,
        provider_model_source=args.provider_model_source,
        variant=args.variant,
        seed=args.seed,
        local_scenario_pack_path=args.local_scenario_pack,
        player_archetype_hints=tuple(args.player_archetype or ()),
        display_locale=args.display_locale,
        acknowledgements={key: bool(getattr(args, key)) for key in ACK_FLAGS},
    )
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def _preflight_issue(
    *,
    base_url: str | None,
    output_dir: Path,
    players: int,
    max_rounds: int,
    timeout_seconds: int,
    provider_preset: str | None,
    provider_model: str | None,
    variant: str,
    seed: str,
    display_locale: str,
    acknowledgements: Mapping[str, bool],
) -> str | None:
    output_text = str(output_dir).replace("\\", "/").casefold()
    if "data/coc_runner.db" in output_text:
        return "production_db_path_forbidden"
    if ".." in output_dir.parts:
        return "output_traversal_forbidden"
    try:
        validate_local_provider_preset(provider_preset or DEFAULT_PROVIDER_PRESET)
    except ValueError:
        return "unsupported_provider_preset"
    if provider_model and _provider_model_invalid(provider_model):
        return "invalid_provider_model"
    if str(variant) not in SUPPORTED_GENERATED_VARIANTS:
        return "unsupported_variant"
    if not is_safe_generated_seed(str(seed)):
        return "unsafe_seed"
    try:
        validate_display_locale(display_locale)
    except ValueError:
        return "unsupported_display_locale"
    if not base_url:
        return "missing_base_url"
    if not is_localhost_url(str(base_url)):
        return "non_localhost_base_url"
    if players < 2 or players > 4:
        return "players_out_of_range"
    if max_rounds not in ALLOWED_MANUAL_MAX_ROUNDS:
        return "max_rounds_out_of_manual_range"
    if timeout_seconds < 1 or timeout_seconds > 120:
        return "timeout_out_of_range"
    for key, flag in ACK_FLAGS.items():
        if not bool(acknowledgements.get(key)):
            return f"missing_ack:{flag}"
    return None


def _write_skip_report(
    *,
    output_dir: Path,
    reason: str,
    base_url: str | None,
    players: int,
    max_rounds: int,
    preset_fields: Mapping[str, str],
    locale_fields: Mapping[str, str],
) -> dict[str, Any]:
    payload = {
        "ok": True,
        **preset_fields,
        **locale_fields,
        "skipped": True,
        "stop_reason": "preflight_not_satisfied",
        "skip_reason": reason,
        "base_url_supplied": bool(base_url),
        "players": players,
        "max_rounds": max_rounds,
        "provider_called": False,
        "real_provider_called": False,
        "scenario_generated": False,
        "party_generated": False,
        "run_completed": False,
        "raw_provider_body_persisted": False,
        "process_manager_used": False,
        "retry_used": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }
    json_path = output_dir / "generated-provider-full-auto-real-provider-manual-smoke-skip.json"
    md_path = output_dir / "generated-provider-full-auto-real-provider-manual-smoke-skip.md"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_skip_report_md(payload), encoding="utf-8")
    payload["skip_json_path"] = str(json_path)
    payload["skip_md_path"] = str(md_path)
    return payload


def _write_failure_report(
    *,
    output_dir: Path,
    reason: str,
    detail: str,
    paths: Mapping[str, Path],
    preset_fields: Mapping[str, str],
    locale_fields: Mapping[str, str],
) -> dict[str, Any]:
    payload = {
        "ok": False,
        **preset_fields,
        **locale_fields,
        "skipped": False,
        "reason": reason,
        "detail": detail,
        "paths": {key: str(path) for key, path in paths.items()},
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }
    failure_path = output_dir / "generated-provider-full-auto-real-provider-manual-smoke-failure.json"
    failure_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    payload["failure_path"] = str(failure_path)
    return payload


def _normalize_fake_server_manual_run_json(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["provider_mode_raw"] = payload.get("provider_mode")
    payload["provider_mode"] = "real-provider"
    payload["real_provider_mode"] = True
    payload["actual_http_transport"] = True
    payload["test_http_server"] = True
    payload["real_network_call"] = False
    payload["fake_server_evidence_not_real_success"] = True
    payload["not_fake_server"] = False
    payload["real_provider_success"] = False
    payload["real_provider_smoke_status"] = "fake_server_evidence_not_real_success"
    payload["raw_provider_body_persisted"] = False
    payload["process_manager_used"] = False
    payload["retry_used"] = False
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


def _skip_report_md(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Generated Provider Full-Auto Real-Provider Manual Smoke Skip",
            "",
            "- stop reason: `preflight_not_satisfied`",
            f"- skip reason: `{payload.get('skip_reason')}`",
            f"- provider preset: `{payload.get('provider_preset')}`",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- provider_model_source: `{payload.get('provider_model_source')}`",
            f"- provider request shape: `{payload.get('provider_request_shape')}`",
            f"- provider response shape: `{payload.get('provider_response_shape')}`",
            f"- display_locale={payload.get('display_locale')}",
            f"- language_preference={payload.get('language_preference')}",
            f"- localized_copy_profile={payload.get('localized_copy_profile')}",
            "- provider_called=false",
            "- scenario_generated=false",
            "- party_generated=false",
            "- run_completed=false",
            "- real_provider_called=false",
            "- raw_provider_body_persisted=false",
            "- process_manager_used=false",
            "- retry_used=false",
            "- db_written=false",
            "- review_enqueued=false",
            "- canonical_state_mutated=false",
            "- table_loop_used=false",
            "- behavior_memory_updated=false",
            "",
        )
    )


def _provider_preset_fields(
    provider_preset: str | None,
    *,
    provider_model: str | None = None,
    provider_model_source: str | None = None,
) -> dict[str, str]:
    preset = str(provider_preset or DEFAULT_PROVIDER_PRESET).strip()
    model = str(provider_model or "").strip()
    model_source = str(provider_model_source or "").strip()
    if model and not model_source:
        model_source = "manual_arg"
    try:
        normalized = validate_local_provider_preset(preset) or DEFAULT_PROVIDER_PRESET
    except ValueError:
        return {
            "provider_preset": preset,
            "provider_model": model,
            "provider_model_source": model_source,
            "provider_model_not_required": False,
            "provider_request_shape": "unsupported",
            "provider_response_shape": "unsupported",
        }
    return {
        "provider_preset": normalized,
        "provider_model": model,
        "provider_model_source": model_source,
        "provider_model_not_required": normalized == "llama-cpp-completion",
        "provider_request_shape": local_provider_request_shape(normalized),
        "provider_response_shape": local_provider_response_shape(normalized),
    }


def _provider_model_invalid(value: str) -> bool:
    normalized = str(value or "").strip()
    return (
        not normalized
        or len(normalized) > 160
        or any(char in normalized for char in "\r\n\t")
    )


def _safe_hint_tuple(values: Sequence[str]) -> tuple[str, ...]:
    hints = tuple(_safe_hint(value) for value in values)
    return tuple(hint for hint in hints if hint)[:4]


def _safe_hint(value: Any) -> str:
    text = str(value or "").strip().replace("\n", " ").replace("\r", " ")
    allowed = "".join(
        char for char in text if char.isalnum() or char in " _-/·，,()（）:"
    )
    lowered = allowed.casefold()
    if any(marker in lowered for marker in FORBIDDEN_MARKERS):
        return ""
    return allowed[:96]


if __name__ == "__main__":
    raise SystemExit(main())
