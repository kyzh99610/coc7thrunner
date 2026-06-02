from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO


REQUIRED_TEXTS = (
    "AI Sandbox Operator Handoff Summary",
    "AI 沙盒交接总览",
    "M0 demo status",
    "Variant gallery status",
    "Telemetry diagnostics status",
    "Real-provider readiness",
    "Display locale",
    "Safety boundary",
    "Recommended reading order",
    "建议查看顺序",
    "What is demo-ready",
    "当前可展示内容",
    "Operator replay highlights available",
    "回放高亮已可用",
    "Handoff notes available",
    "交接注意点已可用",
    "Why this is not production/canonical",
    "为什么还不能进入 production/canonical",
    "Real-provider prerequisites",
    "真实 provider 前提条件",
    "Provider line is frozen until endpoint + preset + full ack",
    "Mock-provider cyber-cricket demo is ready",
    "Real-provider smoke is not run",
    "Requires localhost endpoint and full operator ack",
    "Not production-ready",
    "Artifact-only",
    "Not authoritative",
    "No DB write",
    "No real provider",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
    "No behavior memory update",
    "Requires human review for handoff",
    "M0 demo index",
    "Replay / Observer Viewer",
    "Variant Gallery",
    "Telemetry diagnostic gallery",
    "Real-provider manual smoke checklist",
    "Operator-gated startup plan",
    "viewer_readiness_score",
    "run_quality_label",
    "not_ready_missing_endpoint",
    "openai-compatible-chat",
    "ollama-generate",
    "llama-cpp-completion",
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
            "Source-level smoke for the AI sandbox operator handoff summary. "
            "Reads explicit local summary files only and never starts providers, "
            "services, DB connections, review flows, canonical mutation, or routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--html", required=True)
    parser.add_argument("--summary-json", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    html_path: Path,
    summary_json_path: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = True,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "ai-sandbox-operator-handoff-summary-smoke.json"
    report_path = output_dir / "ai-sandbox-operator-handoff-summary-smoke.md"
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "html_path": str(html_path),
        "summary_json_path": str(summary_json_path),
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
        summary_payload = json.loads(summary_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "summary_violations": ["summary_unreadable"],
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

    source_checks = scan_sources(html_source=html_source, summary_payload=summary_payload)
    payload.update(source_checks)
    payload["success"] = bool(source_checks["source_success"])
    _write_outputs(json_path, report_path, payload)
    return payload


def scan_sources(
    *,
    html_source: str,
    summary_payload: dict[str, Any],
) -> dict[str, object]:
    combined = "\n".join(
        (
            html_source,
            json.dumps(summary_payload, ensure_ascii=False, sort_keys=True),
        )
    )
    normalized = _strip_allowed_boundary_text(combined).casefold()
    html_lower = html_source.casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in html_lower
    ]
    summary_violations = _summary_violations(summary_payload)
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
        "summary_violations": summary_violations,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "source_success": (
            not missing_required
            and not summary_violations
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
        summary_json_path=Path(args.summary_json),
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


def _summary_violations(payload: dict[str, Any]) -> list[str]:
    required = {
        "handoff_summary_id": "ai-sandbox-operator-handoff-summary",
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
        "operator_highlights_ready": True,
        "handoff_notes_ready": True,
        "attention_items_ready": True,
        "replay_viewer_ready": True,
        "battle_log_ready": True,
        "action_semantics_ready": True,
        "readable_summary_ready": True,
        "m0_demo_ready": True,
        "variant_gallery_ready": True,
        "telemetry_diagnostics_ready": True,
        "real_provider_smoke_ran": False,
        "real_provider_ready": False,
        "real_provider_readiness_status": "not_ready_missing_endpoint",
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
    violations = [
        key for key, expected in required.items() if payload.get(key) != expected
    ]
    reading_order = payload.get("recommended_reading_order")
    if not isinstance(reading_order, list):
        violations.append("recommended_reading_order")
    else:
        for item in (
            "M0 demo index",
            "Replay / Observer Viewer",
            "Variant Gallery",
            "Telemetry diagnostic gallery",
            "Real-provider manual smoke checklist",
            "Operator-gated startup plan",
        ):
            if item not in reading_order:
                violations.append(f"recommended_reading_order:{item}")
    for key in ("not_production_reason", "recommended_operator_next_step"):
        if not isinstance(payload.get(key), str) or not str(payload.get(key)).strip():
            violations.append(key)
    return violations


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
        "raw body never persisted ack": "provider-body-boundary-ack",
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
            "# AI Sandbox Operator Handoff Summary Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- summary_violations: `{payload.get('summary_violations')}`",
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
