from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.visual_smoke_internal_shell_static_mock import _capture_screenshot


REQUIRED_TEXTS = (
    "Cyber-cricket telemetry diagnostic gallery",
    "塞博斗蛐蛐可看性诊断",
    "viewer_readiness_score",
    "run_quality_label",
    "demo-ready",
    "needs-more-clues",
    "stopped-for-adjudication",
    "needs-more-player-action",
    "需要更多线索",
    "需要 Keeper 裁定",
    "需要更多玩家行动",
    "塞博斗蛐蛐可看性指标",
    "viewer_readiness_explanation",
    "quality_label_reason",
    "recommended_operator_attention",
    "可看性说明",
    "质量标签原因",
    "建议关注点",
    "时间线可回放",
    "线索推进充足",
    "需要补充线索",
    "非权威状态",
    "不写 DB",
    "不入队 review",
    "不修改 canonical state",
    "不调用 table-loop",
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

EXPECTED_CASES = (
    "demo-ready",
    "needs-more-clues",
    "stopped-for-adjudication",
    "needs-more-player-action",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Source-level smoke for the cyber-cricket telemetry diagnostic gallery. "
            "Reads explicit local files only; it does not call providers, start "
            "services, write DB state, enqueue review, mutate canonical state, or "
            "integrate routes."
        )
    )
    parser.add_argument("--index-html", required=True)
    parser.add_argument("--gallery-json", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    index_html: Path,
    gallery_json: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "cyber-cricket-telemetry-diagnostic-gallery-smoke.json"
    report_path = output_dir / "cyber-cricket-telemetry-diagnostic-gallery-smoke.md"
    screenshot_path = (
        output_dir / f"cyber-cricket-telemetry-diagnostic-gallery-{width}x{height}.png"
    )
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "index_html_path": str(index_html),
        "gallery_json_path": str(gallery_json),
        "json_path": str(json_path),
        "report_path": str(report_path),
        "screenshot_path": str(screenshot_path),
        "requested_width": width,
        "requested_height": height,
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
        index_source = index_html.read_text(encoding="utf-8")
        gallery_payload = json.loads(gallery_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "gallery_violations": list(EXPECTED_CASES),
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

    source_checks = scan_sources(
        index_source=index_source,
        gallery_payload=gallery_payload,
    )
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
                html_path=index_html,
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


def scan_sources(
    *,
    index_source: str,
    gallery_payload: dict[str, Any],
) -> dict[str, object]:
    combined = "\n".join(
        (
            index_source,
            json.dumps(gallery_payload, ensure_ascii=False, sort_keys=True),
        )
    )
    source = index_source.casefold()
    normalized = _strip_allowed_boundary_text(combined).casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in source
    ]
    gallery_violations = _gallery_violations(gallery_payload)
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in normalized
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in normalized
    ]
    external_hits = [
        marker
        for marker in ("<script", " src=\"http", " src='http", "<img src=\"http", "<img src='http")
        if marker in normalized
    ]
    return {
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "gallery_violations": gallery_violations,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "case_count": len(gallery_payload.get("cases") or ()),
        "source_success": (
            not missing_required
            and not gallery_violations
            and not forbidden_hits
            and not misleading_hits
            and not external_hits
        ),
    }


def _gallery_violations(payload: dict[str, Any]) -> list[str]:
    violations = []
    cases = payload.get("cases")
    if not isinstance(cases, list):
        return ["cases"]
    by_label = {
        str(case.get("run_quality_label")): case
        for case in cases
        if isinstance(case, dict)
    }
    for label in EXPECTED_CASES:
        if label not in by_label:
            violations.append(f"cases.{label}")
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            violations.append(f"cases.{index}")
            continue
        for field in (
            "run_quality_label",
            "run_quality_label_zh",
            "viewer_readiness_score",
            "not_authoritative",
            "canonical_state_mutated",
            "db_written",
            "review_enqueued",
            "table_loop_used",
            "behavior_memory_updated",
        ):
            if field not in case:
                violations.append(f"cases.{index}.{field}")
    for field, expected in {
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }.items():
        if payload.get(field) is not expected:
            violations.append(field)
    return violations


def _strip_allowed_boundary_text(value: str) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "不调用 table-loop": "table-loop-not-called-zh",
        "No table-loop": "table-loop-not-called",
        "review_enqueued": "review-boundary-field",
        "不入队 review": "review-not-enqueued-zh",
        "canonical_state_mutated": "canonical-boundary-field",
        "不修改 canonical state": "canonical-not-mutated-zh",
        "db_written": "db-boundary-field",
        "不写 DB": "db-not-written-zh",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "not_authoritative": "not-authoritative-field",
    }
    stripped = value
    for source, replacement in replacements.items():
        stripped = stripped.replace(source, replacement)
        stripped = stripped.replace(source.casefold(), replacement.casefold())
    return stripped


def _write_outputs(json_path: Path, report_path: Path, payload: dict[str, object]) -> None:
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(_render_report(payload), encoding="utf-8")


def _render_report(payload: dict[str, object]) -> str:
    return "\n".join(
        (
            "# Cyber-cricket Telemetry Diagnostic Gallery Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- case_count: `{payload.get('case_count')}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- gallery_violations: `{payload.get('gallery_violations')}`",
            f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
            f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
            f"- external_asset_hits: `{payload.get('external_asset_hits')}`",
            f"- screenshot_attempted: `{str(bool(payload.get('screenshot_attempted'))).lower()}`",
            f"- screenshot_captured: `{str(bool(payload.get('screenshot_captured'))).lower()}`",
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


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_visual_smoke(
        index_html=Path(args.index_html),
        gallery_json=Path(args.gallery_json),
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
