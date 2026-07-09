from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.visual_smoke_internal_shell_static_mock import _capture_screenshot


REQUIRED_TEXTS = (
    "Generated provider-backed full-auto AI Sandbox",
    "Cyber-cricket preview",
    "Generated scenario",
    "Generated party",
    "Sandbox only",
    "Not authoritative",
    "No DB write",
    "No real provider",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
    "Requires human review for handoff",
    "generated scenario premise",
    "Variant behavior summary",
    "scenario artifact fingerprint",
    "party artifact fingerprint",
    "AI KP + AI PL roster",
    "round-by-round timeline",
    "observer summary",
    "stop reason",
    "generation provider call count",
    "run provider call count",
    "total provider call count",
    "retry count",
    "run fingerprint",
    "generation fingerprint",
    "integrated fingerprint",
    "safety boundary cards",
    "non-authoritative guarantees",
)

MODE_TEXT_GROUPS = (
    ("Mock provider only",),
    (
        "real-provider mode",
        "actual HTTP transport",
        "test HTTP server",
        "fake-server evidence, not real provider success",
        "real_network_call=false",
        "raw_provider_body_persisted=false",
    ),
    (
        "Real provider success",
        "真实 provider 已跑通",
        "Localhost Ollama",
        "raw_provider_body_persisted=false",
        "max_rounds_reached",
    ),
)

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

MISLEADING_PHRASES = (
    "real provider success",
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "DB write completed",
    "production route enabled",
    "KP-only truth raw",
    "player-private raw",
)

ALLOWED_BOUNDARY_PHRASES = (
    "No table-loop",
    "No review enqueue",
    "No canonical mutation",
    "No DB write",
    "No real provider",
    "No real provider call during rendering",
    "No behavior memory update",
    "Real provider success",
    "真实 provider 已跑通",
    "Localhost Ollama",
    "max_rounds_reached",
    "real provider success: `true`",
    "real provider success: true",
    "real provider success: `false`",
    "real provider success: false",
    "Not authoritative",
    "Requires human review for handoff",
    "table_loop_used",
    "review_enqueued",
    "canonical_state_mutated",
    "db_written",
    "real_provider_touched",
    "real_provider_mode",
    "actual_http_transport",
    "actual HTTP transport",
    "test_http_server",
    "test HTTP server",
    "fake_server_evidence_not_real_success",
    "fake-server evidence, not real provider success",
    "real_network_call",
    "real_network_call=false",
    "raw_provider_body_persisted",
    "raw_provider_body_persisted=false",
    "behavior_memory_updated",
    "not_authoritative",
    "requires_human_review_for_handoff",
    "KP-only truth fingerprint only",
    "player-private profiles",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Source-level visual smoke for the generated-provider full-auto AI "
            "Sandbox HTML report. Reads one explicit HTML file and optionally "
            "captures a browser screenshot without providers, DB, routes, review, "
            "table-loop, or canonical mutation."
        )
    )
    parser.add_argument("--html", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    html_path: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"generated-provider-full-auto-report-{width}x{height}.json"
    report_path = output_dir / "generated-provider-full-auto-report-visual-smoke.md"
    screenshot_path = output_dir / f"generated-provider-full-auto-report-{width}x{height}.png"
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "html_path": str(html_path),
        "json_path": str(json_path),
        "report_path": str(report_path),
        "screenshot_path": str(screenshot_path),
        "requested_width": width,
        "requested_height": height,
        "width": 0,
        "height": 0,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_size_bytes": 0,
        "screenshot_runtime": None,
        "screenshot_error": None,
        "real_provider_touched": False,
        "sqlite_db_created": False,
        "fastapi_service_started": False,
        "route_or_ui_changed": False,
        "table_loop_used": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "behavior_memory_updated": False,
    }

    try:
        html_source = html_path.read_text(encoding="utf-8")
    except OSError as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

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
                html_path=html_path,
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


def scan_html_source(html_source: str) -> dict[str, object]:
    required_source = html_source.casefold()
    lowered_scan = _strip_allowed_boundary_phrases(html_source).casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in required_source
    ]
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered_scan
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered_scan
    ]
    missing_mode_text = _missing_mode_text(required_source)
    external_hits = [
        marker
        for marker in ("<script", " src=\"http", " src='http", "<img src=\"http", "<img src='http")
        if marker in lowered_scan
    ]
    return {
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "missing_mode_text": missing_mode_text,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "source_success": (
            not missing_required
            and not missing_mode_text
            and not forbidden_hits
            and not misleading_hits
            and not external_hits
        ),
    }


def _strip_allowed_boundary_phrases(value: str) -> str:
    stripped = value
    for phrase in ALLOWED_BOUNDARY_PHRASES:
        stripped = stripped.replace(phrase, "")
    return stripped


def _missing_mode_text(required_source: str) -> list[str]:
    for group in MODE_TEXT_GROUPS:
        missing = [text for text in group if text.casefold() not in required_source]
        if not missing:
            return []
    return [" or ".join(group[0] for group in MODE_TEXT_GROUPS)]


def _write_outputs(json_path: Path, report_path: Path, payload: dict[str, object]) -> None:
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(_render_report(payload), encoding="utf-8")


def _render_report(payload: dict[str, object]) -> str:
    return "\n".join(
        (
            "# Generated Provider Full-Auto Report Visual Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- screenshot_attempted: `{str(bool(payload.get('screenshot_attempted'))).lower()}`",
            f"- screenshot_captured: `{str(bool(payload.get('screenshot_captured'))).lower()}`",
            f"- screenshot_runtime: `{payload.get('screenshot_runtime')}`",
            f"- width: `{payload.get('width')}`",
            f"- height: `{payload.get('height')}`",
            f"- screenshot_size_bytes: `{payload.get('screenshot_size_bytes')}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- missing_mode_text: `{payload.get('missing_mode_text')}`",
            f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
            f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
            f"- external_asset_hits: `{payload.get('external_asset_hits')}`",
            "- explicit_target_html_only: `true`",
            "- real_provider_touched: `false`",
            "- sqlite_db_created: `false`",
            "- fastapi_service_started: `false`",
            "- route_or_ui_changed: `false`",
            "- table_loop_used: `false`",
            "- review_enqueued: `false`",
            "- canonical_state_mutated: `false`",
            "- behavior_memory_updated: `false`",
            "",
        )
    )


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_visual_smoke(
        html_path=Path(args.html),
        output_dir=Path(args.output_dir),
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
    )
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("success") else 2


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
