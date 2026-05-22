from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TextIO
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.visual_smoke_internal_shell_static_mock import _capture_screenshot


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "No-DB saved-static-HTML smoke helper for AI Sandbox shell surfaces. "
            "It reads one explicit local HTML file, never starts FastAPI, never "
            "creates sqlite DB state, never changes Electron defaults, and never "
            "calls providers or review/canonical mutation flows."
        )
    )
    parser.add_argument("--target-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--smoke-no-db", action="store_true")
    parser.add_argument("--smoke-no-service-start", action="store_true")
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    output = stdout or sys.stdout
    errors = stderr or sys.stderr

    if not args.smoke_no_db:
        _write_error(errors, "missing_smoke_no_db", "Missing required --smoke-no-db acknowledgement.")
        return 2
    if not args.smoke_no_service_start:
        _write_error(
            errors,
            "missing_smoke_no_service_start",
            "Missing required --smoke-no-service-start acknowledgement.",
        )
        return 2

    payload = run_no_db_static_html_smoke(
        target_file=Path(args.target_file),
        target_file_label=args.target_file,
        output_dir=Path(args.output_dir),
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
    )
    output.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    return 0 if payload.get("success") else 2


def run_no_db_static_html_smoke(
    *,
    target_file: Path,
    output_dir: Path,
    target_file_label: str | None = None,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "no-db-electron-static-html-smoke.json"
    report_path = output_dir / "no-db-electron-static-html-smoke.md"
    screenshot_path = output_dir / f"no-db-electron-static-html-{width}x{height}.png"
    label = target_file_label or str(target_file)
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "target_file": label,
        "json_path": str(json_path),
        "report_path": str(report_path),
        "screenshot_path": str(screenshot_path),
        "requested_width": width,
        "requested_height": height,
        "width": 0,
        "height": 0,
        "smoke_no_db": True,
        "smoke_no_service_start": True,
        "db_created": False,
        "service_started": False,
        "electron_default_route_changed": False,
        "production_db_touched": False,
        "real_provider_touched": False,
        "shim_or_model_started": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "behavior_memory_updated": False,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_size_bytes": 0,
        "screenshot_runtime": None,
        "screenshot_error": None,
        "validation_error": None,
    }

    validation_error = validate_target_file(label, target_file)
    if validation_error is not None:
        payload["validation_error"] = validation_error
        _write_outputs(json_path, report_path, payload)
        return payload

    html_source = target_file.read_text(encoding="utf-8")
    source_checks = scan_html_source(html_source)
    payload.update(source_checks)

    if skip_screenshot:
        payload["screenshot_error"] = "skipped"
        payload["success"] = bool(source_checks["source_success"])
        _write_outputs(json_path, report_path, payload)
        return payload

    payload["screenshot_attempted"] = True
    try:
        payload.update(
            _capture_screenshot(
                html_path=target_file,
                screenshot_path=screenshot_path,
                output_dir=output_dir,
                width=width,
                height=height,
            )
        )
    except RuntimeError as exc:
        payload["screenshot_error"] = str(exc)

    payload["success"] = bool(source_checks["source_success"]) and bool(
        payload.get("screenshot_captured")
    )
    _write_outputs(json_path, report_path, payload)
    return payload


def validate_target_file(raw_target: str, target_file: Path | None = None) -> str | None:
    parsed = urlparse(raw_target)
    if parsed.scheme in {"http", "https", "file"} or "://" in raw_target:
        return "target_file_must_be_local_path"
    candidate = target_file or Path(raw_target)
    normalized = raw_target.replace("\\", "/").casefold()
    if ".." in candidate.parts or "/../" in normalized or normalized.startswith("../"):
        return "target_file_path_traversal_forbidden"
    if "data/coc_runner.db" in normalized:
        return "target_file_production_db_forbidden"
    if not candidate.exists() or not candidate.is_file():
        return "target_file_missing"
    return None


def scan_html_source(html_source: str) -> dict[str, object]:
    lowered = html_source.casefold()
    missing_required = [text for text in REQUIRED_TEXTS if text.casefold() not in lowered]
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered
    ]
    return {
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "source_success": not missing_required and not forbidden_hits and not misleading_hits,
    }


def _write_outputs(json_path: Path, report_path: Path, payload: dict[str, object]) -> None:
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(_render_report(payload), encoding="utf-8")


def _render_report(payload: dict[str, object]) -> str:
    return "\n".join(
        (
            "# No-DB Electron Static HTML Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- smoke_no_db: `{str(bool(payload.get('smoke_no_db'))).lower()}`",
            f"- smoke_no_service_start: `{str(bool(payload.get('smoke_no_service_start'))).lower()}`",
            f"- db_created: `{str(bool(payload.get('db_created'))).lower()}`",
            f"- service_started: `{str(bool(payload.get('service_started'))).lower()}`",
            f"- electron_default_route_changed: `{str(bool(payload.get('electron_default_route_changed'))).lower()}`",
            f"- screenshot_attempted: `{str(bool(payload.get('screenshot_attempted'))).lower()}`",
            f"- screenshot_captured: `{str(bool(payload.get('screenshot_captured'))).lower()}`",
            f"- screenshot_size_bytes: `{payload.get('screenshot_size_bytes')}`",
            f"- validation_error: `{payload.get('validation_error')}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
            f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
            "- production_db_touched: `false`",
            "- real_provider_touched: `false`",
            "- shim_or_model_started: `false`",
            "- review_enqueued: `false`",
            "- canonical_state_mutated: `false`",
            "- behavior_memory_updated: `false`",
            "",
        )
    )


def _write_error(stream: TextIO, code: str, message: str) -> None:
    stream.write(json.dumps({"ok": False, "error": {"code": code, "message": message}}))
    stream.write("\n")


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
