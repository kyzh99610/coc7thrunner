from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, TextIO


CHECKLIST_ID = "real-provider-manual-smoke-operator-checklist"

REQUIRED_TEXTS = (
    "Real-provider manual smoke operator checklist",
    "真实 provider 手动 smoke 检查清单",
    "not_ready_missing_endpoint",
    "Do not guess endpoint",
    "Do not auto-start model",
    "Do not use non-localhost provider",
    "Do not persist raw provider body",
    "No process manager",
    "No retry",
    "No DB write",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
    "Requires operator-provided localhost endpoint",
    "Requires provider preset",
    "Requires shim/model already running",
    "Requires operator-verified endpoint",
    "Requires raw-body-never-persisted ack",
    "openai-compatible-chat",
    "ollama-generate",
    "llama-cpp-completion",
    "http://127.0.0.1:&lt;PORT&gt;/v1/chat/completions",
    "http://127.0.0.1:&lt;PORT&gt;/api/generate",
    "http://127.0.0.1:&lt;PORT&gt;/completion",
    "--display-locale zh-CN",
    "--players 2",
    "--max-rounds 1",
    "不要猜测 endpoint",
    "不要自动启动模型",
    "只允许 localhost endpoint",
    "不保存 raw provider body",
    "第一次运行建议 players=2, max_rounds=1",
    "运行前必须由 operator 人工确认",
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
            "Source-level smoke for the real-provider manual smoke operator checklist. "
            "Reads explicit checklist files only and never calls providers, starts "
            "models, writes DB state, enqueues review, mutates canonical state, or "
            "changes routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--html", required=True)
    parser.add_argument("--checklist-json", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    html_path: Path,
    checklist_json_path: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = True,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "real-provider-manual-smoke-operator-checklist-smoke.json"
    report_path = output_dir / "real-provider-manual-smoke-operator-checklist-smoke.md"
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "html_path": str(html_path),
        "checklist_json_path": str(checklist_json_path),
        "json_path": str(json_path),
        "report_path": str(report_path),
        "requested_width": width,
        "requested_height": height,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_error": "skipped" if skip_screenshot else "screenshot_not_implemented",
        "provider_called": False,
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
        checklist_payload = json.loads(checklist_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "checklist_violations": ["checklist_unreadable"],
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

    source_checks = scan_sources(
        html_source=html_source,
        checklist_payload=checklist_payload,
    )
    payload.update(source_checks)
    payload["success"] = bool(source_checks["source_success"])
    _write_outputs(json_path, report_path, payload)
    return payload


def scan_sources(
    *,
    html_source: str,
    checklist_payload: dict[str, Any],
) -> dict[str, object]:
    combined = "\n".join(
        (
            html_source,
            json.dumps(checklist_payload, ensure_ascii=False, sort_keys=True),
        )
    )
    normalized = _strip_allowed_boundary_text(combined).casefold()
    html_lower = html_source.casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in html_lower
    ]
    checklist_violations = _checklist_violations(checklist_payload)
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
        "checklist_violations": checklist_violations,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "source_success": (
            not missing_required
            and not checklist_violations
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
        checklist_json_path=Path(args.checklist_json),
        output_dir=Path(args.output_dir),
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=bool(args.skip_screenshot),
    )
    out = stdout or __import__("sys").stdout
    out.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    out.write("\n")
    return 0 if payload.get("success") else 2


def main() -> int:
    return run()


def _checklist_violations(payload: dict[str, Any]) -> list[str]:
    required = {
        "checklist_id": CHECKLIST_ID,
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
        "real_provider_ready": False,
        "real_provider_smoke_ran": False,
        "readiness_status": "not_ready_missing_endpoint",
        "provider_called": False,
        "commands_are_copy_only": True,
        "exec_bound": False,
        "mutation_callback_bound": False,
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
    recommended = payload.get("recommended_first_run")
    if not isinstance(recommended, dict):
        violations.append("recommended_first_run")
    else:
        if recommended.get("players") != 2:
            violations.append("recommended_first_run.players")
        if recommended.get("max_rounds") != 1:
            violations.append("recommended_first_run.max_rounds")
    presets = payload.get("available_provider_presets")
    if not isinstance(presets, list) or len(presets) != 3:
        violations.append("available_provider_presets")
    return violations


def _strip_allowed_boundary_text(value: str) -> str:
    replacements = {
        "raw provider body": "provider body boundary copy",
        "raw-body-never-persisted": "provider-body-boundary-ack",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "--no-review-enqueue": "review-not-enqueued-flag",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "--no-canonical-mutation": "canonical-not-mutated-flag",
        "db_written": "db-boundary-field",
        "No DB write": "db-not-written",
        "--no-db-write": "db-not-written-flag",
        "real_provider_touched": "real-provider-boundary-field",
        "No real provider": "real-provider-not-used",
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-used",
        "--no-table-loop": "table-loop-not-used-flag",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "not_authoritative": "not-authoritative-field",
        "Not authoritative": "not-authoritative-copy",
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
            "# Real-Provider Manual Smoke Operator Checklist Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- checklist_violations: `{payload.get('checklist_violations')}`",
            f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
            f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
            f"- external_asset_hits: `{payload.get('external_asset_hits')}`",
            "- explicit_target_files_only: `true`",
            "- provider_called: `false`",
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
