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
from scripts.visual_smoke_generated_full_auto_replay_viewer import (
    strip_explicit_negative_safety_fields,
)


REQUIRED_TEXTS = (
    "Generated Full-Auto Variant Gallery",
    "Cyber-cricket variant gallery",
    "fog-hotel",
    "locked-museum",
    "midnight-train",
    "Seed",
    "Variant fingerprint",
    "Scenario premise",
    "AI KP + AI PL roster",
    "Open report",
    "Open replay viewer",
    "Open bundle index",
    "CoC rule cue summary",
    "Clue progression",
    "Sandbox only",
    "Mock provider only",
    "Artifact-only",
    "Not authoritative",
    "No DB write",
    "No real provider",
    "No review enqueue",
    "No canonical mutation",
    "No table-loop",
    "Requires human review for handoff",
)

MANIFEST_EXPECTED = {
    "mock_provider": True,
    "real_provider_touched": False,
    "raw_provider_body_persisted": False,
    "db_written": False,
    "review_enqueued": False,
    "canonical_state_mutated": False,
    "table_loop_used": False,
    "behavior_memory_updated": False,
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

MISLEADING_PHRASES = (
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
    "No behavior memory update",
    "Not authoritative",
    "Requires human review for handoff",
    "table_loop_used",
    "review_enqueued",
    "canonical_state_mutated",
    "db_written",
    "real_provider_touched",
    "raw_provider_body_persisted",
    "behavior_memory_updated",
    "not_authoritative",
    "requires_human_review_for_handoff",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Source-level visual smoke for the generated full-auto variant gallery. "
            "Reads explicit gallery index and manifest files only; it does not call "
            "providers, start services, write DB state, enqueue review, mutate "
            "canonical state, or integrate routes."
        )
    )
    parser.add_argument("--index-html", required=True)
    parser.add_argument("--manifest-json", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    index_html: Path,
    manifest_json: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "generated-full-auto-variant-gallery-smoke.json"
    report_path = output_dir / "generated-full-auto-variant-gallery-smoke.md"
    screenshot_path = output_dir / f"generated-full-auto-variant-gallery-{width}x{height}.png"
    payload: dict[str, object] = {
        "success": False,
        "source_success": False,
        "index_html_path": str(index_html),
        "manifest_json_path": str(manifest_json),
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
        index_source = index_html.read_text(encoding="utf-8")
        manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload.update(
            {
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXTS),
                "manifest_violations": list(MANIFEST_EXPECTED),
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "external_asset_hits": [],
            }
        )
        _write_outputs(json_path, report_path, payload)
        return payload

    source_checks = scan_sources(index_source=index_source, manifest=manifest)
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


def scan_sources(*, index_source: str, manifest: dict[str, Any]) -> dict[str, object]:
    combined = "\n".join(
        (
            index_source,
            json.dumps(manifest, ensure_ascii=False, sort_keys=True),
        )
    )
    required_source = index_source.casefold()
    lowered_scan = _strip_allowed_boundary_phrases(combined).casefold()
    missing_required = [
        text for text in REQUIRED_TEXTS if text.casefold() not in required_source
    ]
    manifest_violations = _manifest_violations(manifest)
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered_scan
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered_scan
    ]
    external_hits = [
        marker
        for marker in ("<script", " src=\"http", " src='http", "<img src=\"http", "<img src='http")
        if marker in lowered_scan
    ]
    return {
        "required_text": list(REQUIRED_TEXTS),
        "missing_required_text": missing_required,
        "manifest_violations": manifest_violations,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "external_asset_hits": external_hits,
        "variant_count": len(manifest.get("variants") or []),
        "source_success": (
            not missing_required
            and not manifest_violations
            and not forbidden_hits
            and not misleading_hits
            and not external_hits
        ),
    }


def _manifest_violations(manifest: dict[str, Any]) -> list[str]:
    violations = [
        field
        for field, expected in MANIFEST_EXPECTED.items()
        if manifest.get(field) is not expected
    ]
    variants = manifest.get("variants")
    if not isinstance(variants, list) or not variants:
        violations.append("variants")
        return violations
    for index, entry in enumerate(variants):
        if not isinstance(entry, dict):
            violations.append(f"variants.{index}")
            continue
        for field in (
            "variant",
            "seed",
            "variant_fingerprint",
            "scenario_premise_label",
            "run_fingerprint",
            "generation_fingerprint",
            "integrated_fingerprint",
            "report_path_label",
            "replay_viewer_path_label",
            "bundle_index_path_label",
        ):
            if not entry.get(field):
                violations.append(f"variants.{index}.{field}")
        for field in (
            "visual_smoke_success",
            "replay_viewer_visual_smoke_success",
            "rule_cues_present",
            "clue_progression_present",
        ):
            if entry.get(field) is not True:
                violations.append(f"variants.{index}.{field}")
    return violations


def _strip_allowed_boundary_phrases(value: str) -> str:
    stripped = strip_explicit_negative_safety_fields(value)
    for phrase in ALLOWED_BOUNDARY_PHRASES:
        stripped = stripped.replace(phrase, "")
        stripped = stripped.replace(phrase.casefold(), "")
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
            "# Generated Full-Auto Variant Gallery Visual Smoke",
            "",
            f"- success: `{str(bool(payload.get('success'))).lower()}`",
            f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
            f"- variant_count: `{payload.get('variant_count')}`",
            f"- screenshot_attempted: `{str(bool(payload.get('screenshot_attempted'))).lower()}`",
            f"- screenshot_captured: `{str(bool(payload.get('screenshot_captured'))).lower()}`",
            f"- screenshot_runtime: `{payload.get('screenshot_runtime')}`",
            f"- screenshot_size_bytes: `{payload.get('screenshot_size_bytes')}`",
            f"- missing_required_text: `{payload.get('missing_required_text')}`",
            f"- manifest_violations: `{payload.get('manifest_violations')}`",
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


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    payload = run_visual_smoke(
        index_html=Path(args.index_html),
        manifest_json=Path(args.manifest_json),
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
