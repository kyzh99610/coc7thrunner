from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ELECTRON_MAIN = PROJECT_ROOT / "desktop" / "electron" / "main.cjs"
ELECTRON_PACKAGE = PROJECT_ROOT / "desktop" / "electron" / "package.json"
ROUTE_PATH = "/app/internal/ai-sandbox"
DEFAULT_SKIP_REASON = "preflight_not_satisfied"

REQUIRED_TEXTS = (
    "AI Sandbox",
    "Sandbox only",
    "Artifacts only",
    "Not authoritative",
    "No canonical mutation",
    "No DB write",
    "No provider required",
    "No review enqueue",
    "No behavior memory update",
    "Requires human review",
    "Artifact Browser",
    "Run Launcher Placeholder",
    "Run History / Replay Placeholder",
    "Observer Report Viewer Placeholder",
    "Review Handoff Viewer Placeholder",
    "Diagnostics / Safety Scan Panel",
    "Disabled until explicit preflight",
    "not DraftAction",
    "not ReviewedAction",
)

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
    "production UI route enabled",
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
)


@dataclass(frozen=True)
class ElectronRouteSmokePreflight:
    ready: bool
    skipped: bool
    reason: str
    supports_explicit_target_url: bool
    target_url: str
    notes: tuple[str, ...]

    def to_payload(self) -> dict[str, object]:
        return {
            "ready": self.ready,
            "skipped": self.skipped,
            "reason": self.reason,
            "supports_explicit_target_url": self.supports_explicit_target_url,
            "target_url": self.target_url,
            "notes": list(self.notes),
            "electron_default_route_changed": False,
            "production_db_touched": False,
            "real_provider_touched": False,
            "shim_or_model_started": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "behavior_memory_updated": False,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Preflight/source helper for the dev-only AI Sandbox internal shell route "
            "Electron smoke. It never changes Electron defaults, starts providers, "
            "reads artifact directories, enqueues review, or mutates canonical state."
        )
    )
    parser.add_argument("--target-url", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--allow-db-backed-service",
        action="store_true",
        help="Allow a future Electron smoke run that starts the app service. Default false.",
    )
    return parser


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    output_dir = Path(args.output_dir)
    preflight = evaluate_preflight(
        target_url=args.target_url,
        allow_db_backed_service=args.allow_db_backed_service,
    )
    if preflight.skipped:
        write_skip_report(output_dir, preflight)
    output.write(json.dumps(preflight.to_payload(), ensure_ascii=False, sort_keys=True) + "\n")
    if not preflight.ready:
        errors.write(preflight.reason + "\n")
    return 0 if preflight.ready else 2


def evaluate_preflight(
    *,
    target_url: str,
    allow_db_backed_service: bool = False,
    electron_main_path: Path = ELECTRON_MAIN,
) -> ElectronRouteSmokePreflight:
    target_error = validate_target_url(target_url)
    supports_target = _supports_explicit_target_url(electron_main_path)
    if target_error:
        return ElectronRouteSmokePreflight(
            ready=False,
            skipped=True,
            reason=target_error,
            supports_explicit_target_url=supports_target,
            target_url=target_url,
            notes=("explicit local target URL is required",),
        )
    if not supports_target:
        return ElectronRouteSmokePreflight(
            ready=False,
            skipped=True,
            reason="explicit_target_url_not_supported",
            supports_explicit_target_url=False,
            target_url=target_url,
            notes=("Electron harness does not expose --smoke-target-url.",),
        )
    if not allow_db_backed_service:
        return ElectronRouteSmokePreflight(
            ready=False,
            skipped=True,
            reason="preflight_not_satisfied",
            supports_explicit_target_url=True,
            target_url=target_url,
            notes=(
                "Electron harness can target the route explicitly.",
                "Existing harness starts the FastAPI service and creates a smoke sqlite DB.",
                "Phase 21M requires no DB write, so Electron execution is skipped.",
            ),
        )
    return ElectronRouteSmokePreflight(
        ready=True,
        skipped=False,
        reason="ready",
        supports_explicit_target_url=True,
        target_url=target_url,
        notes=("Preflight ready for a future explicit target URL smoke.",),
    )


def validate_target_url(target_url: str) -> str | None:
    if not target_url:
        return "missing_explicit_target_url"
    parsed = urlparse(target_url)
    if parsed.scheme != "http":
        return "target_url_must_be_local_http"
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return "target_url_must_be_localhost"
    if parsed.path != ROUTE_PATH:
        return "target_url_must_point_to_ai_sandbox_route"
    return None


def scan_route_html_source(html_source: str) -> dict[str, object]:
    missing_required = [text for text in REQUIRED_TEXTS if text not in html_source]
    lowered = html_source.casefold()
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered
    ]
    return {
        "source_success": not missing_required and not forbidden_hits and not misleading_hits,
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
    }


def write_skip_report(output_dir: Path, preflight: ElectronRouteSmokePreflight) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "ai-sandbox-route-electron-smoke-skip.md"
    json_path = output_dir / "ai-sandbox-route-electron-smoke-skip.json"
    payload = preflight.to_payload()
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path.write_text(
        "\n".join(
            (
                "# AI Sandbox Route Electron Smoke Skip",
                "",
                f"reason: {preflight.reason}",
                f"target_url: {preflight.target_url}",
                "electron_default_route_changed: false",
                "production_db_touched: false",
                "real_provider_touched: false",
                "shim_or_model_started: false",
                "review_enqueued: false",
                "canonical_state_mutated: false",
                "behavior_memory_updated: false",
                "",
                "notes:",
                *[f"- {note}" for note in preflight.notes],
                "",
            )
        ),
        encoding="utf-8",
    )
    return report_path


def _supports_explicit_target_url(electron_main_path: Path) -> bool:
    try:
        source = electron_main_path.read_text(encoding="utf-8")
    except OSError:
        return False
    return "--smoke-target-url" in source and "buildSmokeTargetUrl" in source


def build_smoke_command(
    *,
    target_url: str,
    smoke_json: Path,
    screenshot_file: Path,
    ready_text: str = "AI Sandbox",
) -> tuple[str, ...]:
    return (
        "npm",
        "--prefix",
        "desktop/electron",
        "run",
        "smoke",
        "--",
        "--smoke-target-url",
        target_url,
        "--smoke-ready-text",
        ready_text,
        "--smoke-json",
        str(smoke_json),
        "--smoke-screenshot-file",
        str(screenshot_file),
    )


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
