import argparse
import html
import io
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from scripts.build_generated_full_auto_m0_demo_bundle import run as run_m0_bundle_builder
from coc_runner.application.ai_sandbox_display_locale import (
    DEFAULT_DISPLAY_LOCALE,
    SUPPORTED_DISPLAY_LOCALES,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    DEFAULT_GENERATED_SEED,
    DEFAULT_GENERATED_VARIANT,
    SUPPORTED_GENERATED_VARIANTS,
    is_safe_generated_seed,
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
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only launcher scaffold for the generated full-auto M0 demo. "
            "It invokes the existing mock-provider bundle builder in-process and "
            "writes launcher status artifacts; it does not call real providers, "
            "write DB state, enqueue review, mutate canonical state, or bind route callbacks."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", required=True, type=int)
    parser.add_argument("--max-rounds", required=True, type=int)
    parser.add_argument("--variant", default=DEFAULT_GENERATED_VARIANT)
    parser.add_argument("--seed", default=DEFAULT_GENERATED_SEED)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--mock-provider", action="store_true")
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
    parser.add_argument("--skip-screenshot", action="store_true")
    parser.add_argument("--real-provider", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--base-url", help=argparse.SUPPRESS)
    return parser


def run_ai_sandbox_generated_full_auto_m0_launcher(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    out = stdout or sys.stdout
    err = stderr or sys.stderr

    invalid = _validate_args(args)
    if invalid is not None:
        _write_json(
            err,
            {
                "ok": False,
                "error": {
                    "code": "generated_full_auto_m0_launcher_invalid_args",
                    "message": invalid[0],
                    "field": invalid[1],
                },
            },
        )
        return 2

    output_dir = Path(args.output_dir)
    bundle_stdout = io.StringIO()
    bundle_stderr = io.StringIO()
    bundle_code = run_m0_bundle_builder(
        _bundle_builder_args(args),
        stdout=bundle_stdout,
        stderr=bundle_stderr,
    )
    if bundle_code != 0:
        _write_json(
            out,
            _failure_payload("bundle_builder_failed", bundle_stderr.getvalue()),
        )
        return 2

    try:
        bundle_payload = json.loads(bundle_stdout.getvalue())
        status = _build_status_payload(
            output_dir=output_dir,
            players=args.players,
            max_rounds=args.max_rounds,
            variant=str(args.variant),
            seed=str(args.seed),
            bundle_payload=bundle_payload,
        )
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        _write_json(out, _failure_payload("launcher_status_build_failed", str(exc)))
        return 2

    status_paths = _status_paths(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    status_paths["json"].write_text(
        json.dumps(status, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    status_paths["markdown"].write_text(
        _render_status_markdown(status),
        encoding="utf-8",
    )

    unsafe = _scan_forbidden_text(
        status_paths["json"].read_text(encoding="utf-8"),
        status_paths["markdown"].read_text(encoding="utf-8"),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("launcher_status_unsafe", unsafe))
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "launcher_id": status["launcher_id"],
            "display_locale": status["display_locale"],
            "language_preference": status["language_preference"],
            "localized_copy_profile": status["localized_copy_profile"],
            "variant": status["variant"],
            "seed": status["seed"],
            "variant_fingerprint": status["variant_fingerprint"],
            "status_json_path": str(status_paths["json"]),
            "status_markdown_path": str(status_paths["markdown"]),
            "manifest_path": status["manifest_path"],
            "index_html_path": status["index_html_path"],
            "visual_smoke_success": status["visual_smoke_success"],
            "mock_provider": True,
            "real_provider_touched": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_generated_full_auto_m0_launcher(argv)


def _validate_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if args.real_provider or args.base_url:
        return ("Real-provider flags are forbidden for the M0 launcher.", "provider")
    if not args.mock_provider:
        return ("Missing required boundary acknowledgement: --mock-provider", "--mock-provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    if str(args.variant) not in SUPPORTED_GENERATED_VARIANTS:
        return ("--variant must be one of the supported generated presets.", "--variant")
    if not is_safe_generated_seed(str(args.seed)):
        return ("--seed must be a safe short token.", "--seed")
    display_locale_error = _validate_display_locale_arg(args)
    if display_locale_error is not None:
        return display_locale_error
    missing_ack = _missing_required_ack(args)
    if missing_ack is not None:
        return (f"Missing required boundary acknowledgement: {missing_ack}", missing_ack)
    output_error = _validate_output_dir(Path(args.output_dir))
    if output_error is not None:
        return (output_error, "--output-dir")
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


def _bundle_builder_args(args: argparse.Namespace) -> list[str]:
    builder_args = [
        "--output-dir",
        str(args.output_dir),
        "--display-locale",
        str(args.display_locale),
        "--players",
        str(args.players),
        "--max-rounds",
        str(args.max_rounds),
        "--variant",
        str(args.variant),
        "--seed",
        str(args.seed),
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--mock-provider",
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-real-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ]
    if args.skip_screenshot:
        builder_args.append("--skip-screenshot")
    return builder_args


def _build_status_payload(
    *,
    output_dir: Path,
    players: int,
    max_rounds: int,
    variant: str,
    seed: str,
    bundle_payload: Mapping[str, Any],
) -> JsonObject:
    manifest_path = Path(str(bundle_payload["manifest_path"]))
    run_json_path = output_dir / "generated-provider-full-auto-run.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    run_payload = json.loads(run_json_path.read_text(encoding="utf-8"))
    artifact_paths = _artifact_paths(output_dir, manifest)
    locale_payload = display_locale_payload(
        str(manifest.get("display_locale") or DEFAULT_DISPLAY_LOCALE)
    )
    replay_paths = _artifact_paths_by_kind(
        output_dir,
        manifest,
        {
            "REPLAY_VIEWER_HTML",
            "REPLAY_VIEWER_MD",
            "REPLAY_VIEWER_VISUAL_SMOKE_JSON",
            "REPLAY_VIEWER_VISUAL_SMOKE_MD",
        },
    )
    replay_fingerprints = _artifact_fingerprints_by_kind(
        manifest,
        {
            "REPLAY_VIEWER_HTML",
            "REPLAY_VIEWER_MD",
            "REPLAY_VIEWER_VISUAL_SMOKE_JSON",
            "REPLAY_VIEWER_VISUAL_SMOKE_MD",
        },
    )
    return {
        "launcher_id": "generated-full-auto-m0-launcher",
        **locale_payload,
        "output_dir": str(output_dir),
        "players": players,
        "max_rounds": max_rounds,
        "variant": manifest.get("variant") or variant,
        "seed": manifest.get("seed") or seed,
        "variant_fingerprint": manifest.get("variant_fingerprint"),
        "mock_provider": True,
        "generated_scenario": manifest.get("generated_scenario") is True,
        "generated_party": manifest.get("generated_party") is True,
        "run_completed": run_payload.get("run_completed") is True,
        "visual_smoke_success": manifest.get("visual_smoke_success") is True,
        "replay_viewer_generated": manifest.get("replay_viewer_generated") is True,
        "replay_viewer_visual_smoke_success": (
            manifest.get("replay_viewer_visual_smoke_success") is True
        ),
        "replay_viewer_artifact_paths": replay_paths,
        "replay_viewer_artifact_fingerprints": replay_fingerprints,
        "rule_cues_present": manifest.get("rule_cues_present") is True,
        "clue_progression_present": manifest.get("clue_progression_present") is True,
        "cyber_cricket_telemetry": dict(manifest.get("cyber_cricket_telemetry") or {}),
        "screenshot_skipped": manifest.get("screenshot_skipped") is True,
        "screenshot_captured": manifest.get("screenshot_captured") is True,
        "artifact_paths": artifact_paths,
        "artifact_count": len(artifact_paths),
        "manifest_path": str(manifest_path),
        "index_html_path": str(bundle_payload.get("index_html_path")),
        "index_markdown_path": str(bundle_payload.get("index_md_path", output_dir / "generated-full-auto-m0-demo-index.md")),
        "run_json_path": str(run_json_path),
        "run_fingerprint": run_payload.get("run_fingerprint") or manifest.get("run_fingerprint"),
        "generation_fingerprint": run_payload.get("generation_fingerprint")
        or manifest.get("generation_fingerprint"),
        "integrated_fingerprint": run_payload.get("integrated_fingerprint")
        or manifest.get("integrated_fingerprint"),
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _artifact_paths(output_dir: Path, manifest: Mapping[str, Any]) -> list[str]:
    paths = [
        str(output_dir / str(entry["path_label"]))
        for entry in manifest.get("artifact_entries", ())
    ]
    status_paths = _status_paths(output_dir)
    return [*paths, str(status_paths["json"]), str(status_paths["markdown"])]


def _artifact_paths_by_kind(
    output_dir: Path,
    manifest: Mapping[str, Any],
    kinds: set[str],
) -> list[str]:
    return [
        str(output_dir / str(entry["path_label"]))
        for entry in manifest.get("artifact_entries", ())
        if entry.get("kind") in kinds
    ]


def _artifact_fingerprints_by_kind(
    manifest: Mapping[str, Any],
    kinds: set[str],
) -> dict[str, str]:
    return {
        str(entry["kind"]): str(entry["fingerprint"])
        for entry in manifest.get("artifact_entries", ())
        if entry.get("kind") in kinds
    }


def _status_paths(output_dir: Path) -> Mapping[str, Path]:
    return {
        "json": output_dir / "generated-full-auto-m0-launcher-status.json",
        "markdown": output_dir / "generated-full-auto-m0-launcher-status.md",
    }


def _render_status_markdown(status: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Generated Full-Auto M0 Launcher",
            "",
            "Cyber-cricket preview launcher status for the mock-provider generated full-auto M0 demo.",
            "",
            "## Demo capability",
            "- Generated scenario",
            "- Generated party",
            "- AI KP + AI PL multi-round run",
            "- HTML report",
            "- Visual smoke",
            "- Replay / Observer Viewer",
            "- CoC rule cue summary",
            "- Clue progression",
            f"- Index path: `{status['index_html_path']}`",
            f"- Manifest path: `{status['manifest_path']}`",
            "",
            "## Safety boundary",
            "- Sandbox only",
            "- Mock provider only",
            "- Artifact-only",
            "- Not authoritative",
            "- No DB write",
            "- No real provider",
            "- No review enqueue",
            "- No canonical mutation",
            "- No table-loop",
            "- Requires human review for handoff",
            "",
            "## Status",
            f"- display_locale={status['display_locale']}",
            f"- language_preference={status['language_preference']}",
            f"- localized_copy_profile={status['localized_copy_profile']}",
            f"- players: `{status['players']}`",
            f"- max rounds: `{status['max_rounds']}`",
            f"- variant: `{status['variant']}`",
            f"- seed: `{status['seed']}`",
            f"- variant fingerprint: `{status['variant_fingerprint']}`",
            f"- generated scenario: `{str(bool(status['generated_scenario'])).lower()}`",
            f"- generated party: `{str(bool(status['generated_party'])).lower()}`",
            f"- run completed: `{str(bool(status['run_completed'])).lower()}`",
            f"- visual smoke success: `{str(bool(status['visual_smoke_success'])).lower()}`",
            f"- replay viewer generated: `{str(bool(status['replay_viewer_generated'])).lower()}`",
            f"- replay viewer visual smoke success: `{str(bool(status['replay_viewer_visual_smoke_success'])).lower()}`",
            f"- rule cues present: `{str(bool(status['rule_cues_present'])).lower()}`",
            f"- clue progression present: `{str(bool(status['clue_progression_present'])).lower()}`",
            f"- viewer_readiness_score: `{(status.get('cyber_cricket_telemetry') or {}).get('viewer_readiness_score', 0)}`",
            f"- run_quality_label: `{(status.get('cyber_cricket_telemetry') or {}).get('run_quality_label', '')}`",
            f"- 塞博斗蛐蛐可看性指标: `{(status.get('cyber_cricket_telemetry') or {}).get('run_quality_label', '')}`",
            f"- screenshot skipped: `{str(bool(status['screenshot_skipped'])).lower()}`",
            f"- screenshot captured: `{str(bool(status['screenshot_captured'])).lower()}`",
            f"- artifact count: `{status['artifact_count']}`",
            f"- run fingerprint: `{status['run_fingerprint']}`",
            f"- generation fingerprint: `{status['generation_fingerprint']}`",
            f"- integrated fingerprint: `{status['integrated_fingerprint']}`",
            "",
        )
    )


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    if "<script" in normalized or 'src="http' in normalized or "src='http" in normalized:
        return "external script or remote asset found"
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
        "Mock provider only": "mock-provider-only-boundary",
        "Not authoritative": "not-authoritative-boundary",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "behavior_memory_updated": "behavior-memory-boundary-field",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _failure_payload(reason: str, detail: str) -> JsonObject:
    return {
        "ok": False,
        "reason": reason,
        "detail": detail,
        "mock_provider": True,
        "real_provider_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _e(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


if __name__ == "__main__":
    raise SystemExit(main())
