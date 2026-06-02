from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO


REQUIRED_TEXTS = (
    "AI Sandbox M0 Release Index",
    "AI 沙盒 M0 本地展示包",
    "Generated Full-Auto M0 Demo",
    "Variant Gallery",
    "Replay / Observer Viewer",
    "Telemetry diagnostic gallery",
    "Operator handoff summary",
    "Real-provider manual smoke checklist",
    "Operator-gated startup plan",
    "Mock-provider cyber-cricket demo is ready",
    "Real-provider smoke is not run",
    "Provider line is frozen until endpoint + preset + full ack",
    "Artifact-only",
    "Not authoritative",
    "No DB write",
    "No real provider",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
    "No behavior memory update",
    "Requires human review for handoff",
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
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)

MISLEADING_PHRASES = (
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "DB write completed",
    "production route enabled",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Source-level smoke for the AI sandbox M0 release index. Reads explicit "
            "release index files only and never calls providers, starts services, "
            "opens DB connections, enqueues review, mutates canonical state, or "
            "changes routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--html", required=True)
    parser.add_argument("--release-json", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    html_path: Path,
    release_json_path: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = True,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "ai-sandbox-m0-release-index-smoke.json"
    report_path = output_dir / "ai-sandbox-m0-release-index-smoke.md"
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "html_path": str(html_path),
        "release_json_path": str(release_json_path),
        "json_path": str(json_path),
        "report_path": str(report_path),
        "requested_width": width,
        "requested_height": height,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_error": "skipped" if skip_screenshot else "screenshot_not_implemented",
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
        release_payload = json.loads(release_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "release_violations": ["release_index_unreadable"],
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

    source_checks = scan_sources(
        html_source=html_source,
        release_payload=release_payload,
    )
    payload.update(source_checks)
    payload["success"] = bool(source_checks["source_success"])
    _write_outputs(json_path, report_path, payload)
    return payload


def scan_sources(
    *,
    html_source: str,
    release_payload: dict[str, Any],
) -> dict[str, object]:
    combined = "\n".join(
        (
            html_source,
            json.dumps(release_payload, ensure_ascii=False, sort_keys=True),
        )
    )
    normalized = _strip_allowed_boundary_text(combined).casefold()
    html_lower = html_source.casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in html_lower
    ]
    release_violations = _release_violations(release_payload)
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in normalized
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in normalized
    ]
    external_hits = [
        marker
        for marker in ("<script", " src=\"http", " src='http", "<img")
        if marker in normalized
    ]
    return {
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "release_violations": release_violations,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "source_success": (
            not missing_required
            and not release_violations
            and not forbidden_hits
            and not misleading_hits
            and not external_hits
        ),
    }


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_visual_smoke(
        html_path=Path(args.html),
        release_json_path=Path(args.release_json),
        output_dir=Path(args.output_dir),
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=bool(args.skip_screenshot),
    )
    out = stdout or sys.stdout
    out.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    out.write("\n")
    return 0 if payload.get("success") else 2


def main() -> int:
    return run()


def _release_violations(payload: dict[str, Any]) -> list[str]:
    required = {
        "release_index_id": "ai-sandbox-m0-release-index",
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
        "m0_demo_ready": True,
        "variant_gallery_ready": True,
        "telemetry_diagnostics_ready": True,
        "operator_handoff_ready": True,
        "real_provider_checklist_ready": True,
        "startup_plan_ready": True,
        "real_provider_ready": False,
        "real_provider_smoke_ran": False,
        "provider_line_frozen": True,
        "mock_provider": True,
        "not_authoritative": True,
        "db_written": False,
        "real_provider_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_route_changed": False,
    }
    return [
        key for key, expected in required.items() if payload.get(key) != expected
    ]


def _strip_allowed_boundary_text(value: str) -> str:
    replacements = {
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "db_written": "db-boundary-field",
        "No DB write": "db-not-written",
        "real_provider_touched": "real-provider-boundary-field",
        "No real provider": "real-provider-not-used",
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-used",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "No behavior memory update": "behavior-memory-not-updated",
        "not_authoritative": "not-authoritative-field",
        "Not authoritative": "not-authoritative-copy",
        "Requires human review for handoff": "human-review-required-for-handoff",
    }
    stripped = value
    for source, replacement in replacements.items():
        stripped = stripped.replace(source, replacement)
        stripped = stripped.replace(source.casefold(), replacement.casefold())
    return stripped


def _write_outputs(
    json_path: Path,
    report_path: Path,
    payload: dict[str, object],
) -> None:
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(_render_report(payload), encoding="utf-8")


def _render_report(payload: dict[str, object]) -> str:
    return "\n".join(
        (
            "# AI Sandbox M0 Release Index Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- release_violations: `{payload.get('release_violations')}`",
            f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
            f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
            f"- external_asset_hits: `{payload.get('external_asset_hits')}`",
            "- explicit_target_files_only: `true`",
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


if __name__ == "__main__":
    raise SystemExit(main())
