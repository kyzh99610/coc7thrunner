from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Mapping, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint
from scripts.visual_smoke_ai_sandbox_operator_handoff_summary import (
    run_visual_smoke,
)


JsonObject = dict[str, Any]

REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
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
            "Build an artifact-only AI sandbox operator handoff summary. "
            "The summary uses explicit path labels and static readiness metadata; "
            "it does not scan artifact directories, call providers, write DB state, "
            "enqueue review, mutate canonical state, or change routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--m0-index", required=True)
    parser.add_argument("--variant-gallery-index", required=True)
    parser.add_argument("--telemetry-diagnostic-gallery", required=True)
    parser.add_argument("--internal-shell-static", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    for flag in REQUIRED_ACK_FLAGS.values():
        parser.add_argument(flag, action="store_true")
    return parser


def run(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    invalid = _validate_args(args)
    if invalid is not None:
        _write_json(err, _failure_payload("invalid_args", invalid))
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _summary_paths(output_dir)
    payload = build_handoff_payload(
        m0_index_label=str(args.m0_index),
        variant_gallery_index_label=str(args.variant_gallery_index),
        telemetry_diagnostic_gallery_label=str(args.telemetry_diagnostic_gallery),
        internal_shell_static_label=str(args.internal_shell_static),
    )
    html_text = render_handoff_html(payload)
    markdown_text = render_handoff_markdown(payload)
    unsafe = _scan_forbidden_text(
        html_text,
        markdown_text,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("handoff_summary_unsafe", unsafe))
        return 2

    paths["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["html"].write_text(html_text, encoding="utf-8")
    paths["markdown"].write_text(markdown_text, encoding="utf-8")
    smoke_payload = run_visual_smoke(
        html_path=paths["html"],
        summary_json_path=paths["json"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=True,
    )
    if not smoke_payload.get("success"):
        _write_json(
            out,
            _failure_payload(
                "handoff_summary_smoke_failed",
                json.dumps(smoke_payload, ensure_ascii=False, sort_keys=True),
            ),
        )
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "handoff_summary_id": payload["handoff_summary_id"],
            "html_path": str(paths["html"]),
            "markdown_path": str(paths["markdown"]),
            "json_path": str(paths["json"]),
            "smoke_json_path": str(paths["smoke_json"]),
            "smoke_md_path": str(paths["smoke_md"]),
            "m0_demo_ready": True,
            "variant_gallery_ready": True,
            "telemetry_diagnostics_ready": True,
            "real_provider_ready": False,
            "real_provider_touched": False,
            "db_written": False,
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
        },
    )
    return 0


def main() -> int:
    return run()


def build_handoff_payload(
    *,
    m0_index_label: str,
    variant_gallery_index_label: str,
    telemetry_diagnostic_gallery_label: str,
    internal_shell_static_label: str,
) -> JsonObject:
    locale = display_locale_payload("zh-CN")
    path_labels = {
        "m0_index_path_label": m0_index_label,
        "variant_gallery_index_path_label": variant_gallery_index_label,
        "telemetry_diagnostic_gallery_path_label": telemetry_diagnostic_gallery_label,
        "internal_shell_static_mock_path_label": internal_shell_static_label,
    }
    recommended_operator_next_step = (
        "Review mock-provider artifacts; provide localhost endpoint + provider preset "
        "+ full ack before real-provider smoke"
    )
    payload: JsonObject = {
        "handoff_summary_id": "ai-sandbox-operator-handoff-summary",
        **locale,
        **path_labels,
        "recommended_reading_order": [
            "M0 demo index",
            "Replay / Observer Viewer",
            "Variant Gallery",
            "Telemetry diagnostic gallery",
            "Real-provider manual smoke checklist",
            "Operator-gated startup plan",
        ],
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
        "artifact_only": True,
        "sandbox_only": True,
        "db_written": False,
        "real_provider_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_route_changed": False,
        "not_production_reason": (
            "Mock-provider artifacts are public-safe previews only; they are "
            "artifact-only, not authoritative, and require human review before any "
            "production/canonical handoff."
        ),
        "recommended_operator_next_step": recommended_operator_next_step,
        "recommended_next_action": (
            "provide localhost endpoint + provider preset + full ack, then run manual smoke"
        ),
        "capability_summary": [
            "Generated scenario",
            "Generated party",
            "AI KP + AI PL",
            "Multi-round mock run",
            "Replay / Observer Viewer",
            "Variant Gallery",
            "Telemetry diagnostic gallery",
            "zh-CN display locale",
            "provider preset templates",
            "manual smoke preflight gate",
            "operator replay highlights",
            "handoff notes",
            "attention items",
        ],
        "telemetry_summary": {
            "viewer_readiness_score": "available",
            "run_quality_label": "available",
            "labels": [
                "demo-ready",
                "needs-more-clues",
                "stopped-for-adjudication",
                "needs-more-player-action",
            ],
            "zh_labels": [
                "塞博斗蛐蛐可看性指标",
                "可看性说明",
                "质量标签原因",
                "建议关注点",
            ],
        },
        "provider_readiness": {
            "current_readiness": "not_ready_missing_endpoint",
            "available_presets": [
                "openai-compatible-chat",
                "ollama-generate",
                "llama-cpp-completion",
            ],
            "required_manual_smoke_inputs": [
                "localhost endpoint",
                "provider preset",
                "shim/model already running ack",
                "operator verified endpoint ack",
                "raw body never persisted ack",
                "no process manager",
                "no retry",
                "no DB write",
                "no review enqueue",
                "no canonical mutation",
                "no table-loop",
            ],
        },
        "manual_smoke_command_template_label": (
            "scripts\\run_generated_provider_full_auto_real_provider_manual_smoke.py "
            "--base-url http://127.0.0.1:<PORT>/<ENDPOINT> "
            "--provider-preset <openai-compatible-chat|ollama-generate|llama-cpp-completion> "
            "--players 2 --max-rounds 1 --localhost-provider-ack "
            "--shim-model-already-running-ack --operator-verified-endpoint-ack "
            "--raw-body-never-persisted-ack --no-process-manager --no-retry "
            "--no-db-write --no-review-enqueue --no-canonical-mutation --no-table-loop"
        ),
    }
    payload["handoff_fingerprint"] = stable_fingerprint(payload)
    return payload


def render_handoff_html(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>AI 沙盒交接总览 · AI Sandbox Operator Handoff Summary</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="summary">',
            '<section class="hero">',
            "<p>AI Sandbox Operator Handoff Summary</p>",
            "<h1>AI 沙盒交接总览</h1>",
            "<p>Mock-provider cyber-cricket demo is ready. Real-provider smoke is not run.</p>",
            "<p>Requires localhost endpoint and full operator ack. Not production-ready.</p>",
            '<div class="badges">',
            _badge("Artifact-only"),
            _badge("Not authoritative"),
            _badge("No DB write"),
            _badge("No real provider"),
            _badge("No review enqueue"),
            _badge("No canonical mutation"),
            _badge("No table-loop"),
            _badge("No behavior memory update"),
            _badge("Requires human review for handoff"),
            _badge("Provider line is frozen until endpoint + preset + full ack"),
            "</div>",
            "</section>",
            _reading_order_panel(payload),
            _demo_ready_panel(payload),
            _operator_highlights_panel(payload),
            _not_production_panel(payload),
            _status_panel("M0 demo status", "ready", payload.get("m0_index_path_label")),
            _status_panel(
                "Variant gallery status",
                "ready",
                payload.get("variant_gallery_index_path_label"),
            ),
            _status_panel(
                "Telemetry diagnostics status",
                "ready",
                payload.get("telemetry_diagnostic_gallery_path_label"),
            ),
            _provider_readiness_panel(payload),
            _capability_panel(payload),
            _telemetry_panel(payload),
            _path_panel(payload),
            _safety_panel(payload),
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_handoff_markdown(payload: Mapping[str, Any]) -> str:
    provider = payload.get("provider_readiness") or {}
    telemetry = payload.get("telemetry_summary") or {}
    reading_order = payload.get("recommended_reading_order") or ()
    lines = [
        "# AI 沙盒交接总览 · AI Sandbox Operator Handoff Summary",
        "",
        "Mock-provider cyber-cricket demo is ready.",
        "Real-provider smoke is not run.",
        "Requires localhost endpoint and full operator ack.",
        "Not production-ready.",
        "",
        "## Recommended reading order / 建议查看顺序",
        *[f"- {item}" for item in reading_order],
        "",
        "## What is demo-ready / 当前可展示内容",
        f"- replay_viewer_ready: `{str(bool(payload.get('replay_viewer_ready'))).lower()}`",
        f"- battle_log_ready: `{str(bool(payload.get('battle_log_ready'))).lower()}`",
        f"- action_semantics_ready: `{str(bool(payload.get('action_semantics_ready'))).lower()}`",
        f"- readable_summary_ready: `{str(bool(payload.get('readable_summary_ready'))).lower()}`",
        "",
        "## Operator replay highlights available / 回放高亮已可用",
        f"- operator_highlights_ready: `{str(bool(payload.get('operator_highlights_ready'))).lower()}`",
        f"- attention_items_ready: `{str(bool(payload.get('attention_items_ready'))).lower()}`",
        "",
        "## Handoff notes available / 交接注意点已可用",
        f"- handoff_notes_ready: `{str(bool(payload.get('handoff_notes_ready'))).lower()}`",
        "- Requires human review for handoff",
        "",
        "## Why this is not production/canonical / 为什么还不能进入 production/canonical",
        f"- not_production_reason: {payload.get('not_production_reason')}",
        "- Provider line is frozen until endpoint + preset + full ack",
        "",
        "## M0 demo status",
        f"- path: `{payload.get('m0_index_path_label')}`",
        "",
        "## Variant gallery status",
        f"- path: `{payload.get('variant_gallery_index_path_label')}`",
        "",
        "## Telemetry diagnostics status",
        f"- path: `{payload.get('telemetry_diagnostic_gallery_path_label')}`",
        "",
        "## Real-provider prerequisites / 真实 provider 前提条件",
        "- Real-provider readiness",
        f"- current: `{payload.get('real_provider_readiness_status')}`",
        f"- available presets: `{', '.join(provider.get('available_presets') or [])}`",
        f"- required inputs: `{', '.join(provider.get('required_manual_smoke_inputs') or [])}`",
        "",
        "## Telemetry summary",
        f"- viewer_readiness_score: `{telemetry.get('viewer_readiness_score')}`",
        f"- run_quality_label: `{telemetry.get('run_quality_label')}`",
        f"- labels: `{', '.join(telemetry.get('labels') or [])}`",
        f"- zh labels: `{', '.join(telemetry.get('zh_labels') or [])}`",
        "",
        "## Safety boundary",
        "- Artifact-only",
        "- Not authoritative",
        "- No DB write",
        "- No real provider",
        "- No review enqueue",
        "- No canonical mutation",
        "- No table-loop",
        "- No behavior memory update",
        "- Requires human review for handoff",
        "",
        "## Recommended next action",
        f"- recommended next action: {payload.get('recommended_next_action')}",
        f"- recommended_operator_next_step: {payload.get('recommended_operator_next_step')}",
        "",
    ]
    return "\n".join(lines)


def _status_panel(title: str, status: str, path_label: object) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            f"<h2>{_e(title)}</h2>",
            '<dl class="grid">',
            _row("status", status),
            _row("path label", path_label),
            "</dl>",
            "</section>",
        )
    )


def _provider_readiness_panel(payload: Mapping[str, Any]) -> str:
    provider = payload.get("provider_readiness") or {}
    presets = provider.get("available_presets") or ()
    inputs = provider.get("required_manual_smoke_inputs") or ()
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Real-provider prerequisites / 真实 provider 前提条件</h2>",
            "<p>Real-provider readiness</p>",
            '<dl class="grid">',
            _row("current readiness", payload.get("real_provider_readiness_status")),
            _row("real_provider_smoke_ran", payload.get("real_provider_smoke_ran")),
            _row("real_provider_ready", payload.get("real_provider_ready")),
            _row("available presets", ", ".join(str(item) for item in presets)),
            _row("required manual smoke inputs", ", ".join(str(item) for item in inputs)),
            _row("manual smoke command template label", payload.get("manual_smoke_command_template_label")),
            "</dl>",
            "</section>",
        )
    )


def _reading_order_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Recommended reading order / 建议查看顺序</h2>",
            "<ol>",
            *(_li(item) for item in payload.get("recommended_reading_order") or ()),
            "</ol>",
            "</section>",
        )
    )


def _demo_ready_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>What is demo-ready / 当前可展示内容</h2>",
            '<dl class="grid">',
            _row("replay_viewer_ready", payload.get("replay_viewer_ready")),
            _row("battle_log_ready", payload.get("battle_log_ready")),
            _row("action_semantics_ready", payload.get("action_semantics_ready")),
            _row("readable_summary_ready", payload.get("readable_summary_ready")),
            "</dl>",
            "</section>",
        )
    )


def _operator_highlights_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Operator replay highlights available / 回放高亮已可用</h2>",
            '<dl class="grid">',
            _row("operator_highlights_ready", payload.get("operator_highlights_ready")),
            _row("attention_items_ready", payload.get("attention_items_ready")),
            "</dl>",
            "<h2>Handoff notes available / 交接注意点已可用</h2>",
            '<dl class="grid">',
            _row("handoff_notes_ready", payload.get("handoff_notes_ready")),
            _row("Requires human review for handoff", True),
            "</dl>",
            "</section>",
        )
    )


def _not_production_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Why this is not production/canonical / 为什么还不能进入 production/canonical</h2>",
            "<p>Provider line is frozen until endpoint + preset + full ack.</p>",
            '<dl class="grid">',
            _row("not_production_reason", payload.get("not_production_reason")),
            _row("recommended_operator_next_step", payload.get("recommended_operator_next_step")),
            "</dl>",
            "</section>",
        )
    )


def _capability_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Current capability summary</h2>",
            "<ul>",
            *(_li(item) for item in payload.get("capability_summary") or ()),
            "</ul>",
            "</section>",
        )
    )


def _telemetry_panel(payload: Mapping[str, Any]) -> str:
    telemetry = payload.get("telemetry_summary") or {}
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Telemetry summary</h2>",
            '<dl class="grid">',
            _row("viewer_readiness_score", telemetry.get("viewer_readiness_score")),
            _row("run_quality_label", telemetry.get("run_quality_label")),
            _row("diagnostic labels", ", ".join(str(item) for item in telemetry.get("labels", ()))),
            _row("zh-CN labels", ", ".join(str(item) for item in telemetry.get("zh_labels", ()))),
            "</dl>",
            "</section>",
        )
    )


def _path_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Artifact entry path labels</h2>",
            '<dl class="grid">',
            _row("M0 index path label", payload.get("m0_index_path_label")),
            _row("variant gallery index path label", payload.get("variant_gallery_index_path_label")),
            _row("telemetry diagnostic gallery path label", payload.get("telemetry_diagnostic_gallery_path_label")),
            _row("internal shell static mock path label", payload.get("internal_shell_static_mock_path_label")),
            "</dl>",
            "</section>",
        )
    )


def _safety_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Display locale</h2>",
            '<dl class="grid">',
            _row("display_locale", payload.get("display_locale")),
            _row("language_preference", payload.get("language_preference")),
            _row("localized_copy_profile", payload.get("localized_copy_profile")),
            "</dl>",
            "<h2>Safety boundary</h2>",
            '<dl class="grid">',
            _row("mock_provider", payload.get("mock_provider")),
            _row("not_authoritative", payload.get("not_authoritative")),
            _row("db_written", payload.get("db_written")),
            _row("real_provider_touched", payload.get("real_provider_touched")),
            _row("review_enqueued", payload.get("review_enqueued")),
            _row("canonical_state_mutated", payload.get("canonical_state_mutated")),
            _row("table_loop_used", payload.get("table_loop_used")),
            _row("behavior_memory_updated", payload.get("behavior_memory_updated")),
            _row("production_route_changed", payload.get("production_route_changed")),
            "</dl>",
            "</section>",
        )
    )


def _summary_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "html": output_dir / "ai-sandbox-operator-handoff-summary.html",
        "markdown": output_dir / "ai-sandbox-operator-handoff-summary.md",
        "json": output_dir / "ai-sandbox-operator-handoff-summary.json",
        "smoke_json": output_dir / "ai-sandbox-operator-handoff-summary-smoke.json",
        "smoke_md": output_dir / "ai-sandbox-operator-handoff-summary-smoke.md",
    }


def _validate_args(args: argparse.Namespace) -> str | None:
    missing = [
        flag for attr, flag in REQUIRED_ACK_FLAGS.items() if not bool(getattr(args, attr))
    ]
    if missing:
        return f"Missing required boundary acknowledgement: {missing[0]}"
    labels = (
        str(args.output_dir),
        str(args.m0_index),
        str(args.variant_gallery_index),
        str(args.telemetry_diagnostic_gallery),
        str(args.internal_shell_static),
    )
    for label in labels:
        normalized = label.replace("\\", "/").casefold()
        if "data/coc_runner.db" in normalized:
            return "Production DB path is forbidden."
    if ".." in Path(args.output_dir).parts:
        return "Output path traversal is forbidden."
    return None


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    if "<script" in normalized or 'src="http' in normalized or "src='http" in normalized:
        return "external script or remote asset found"
    if "<img" in normalized:
        return "remote image or image tag found"
    return None


def _strip_allowed_boundary_text(value: str) -> str:
    replacements = {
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
        "--no-real-provider": "real-provider-not-used-flag",
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-used",
        "--no-table-loop": "table-loop-not-used-flag",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "No behavior memory update": "behavior-memory-not-updated",
        "not_authoritative": "not-authoritative-field",
        "Not authoritative": "not-authoritative-copy",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "raw body never persisted ack": "provider-body-boundary-ack",
        "--raw-body-never-persisted-ack": "provider-body-boundary-ack-flag",
    }
    stripped = value
    for source, replacement in replacements.items():
        stripped = stripped.replace(source, replacement)
        stripped = stripped.replace(source.casefold(), replacement.casefold())
    return stripped


def _failure_payload(code: str, message: str) -> JsonObject:
    return {
        "ok": False,
        "error": {
            "code": f"ai_sandbox_operator_handoff_summary_{code}",
            "message": message,
        },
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


def _row(label: str, value: object) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _li(value: object) -> str:
    return f"<li>{_e(value)}</li>"


def _badge(value: object) -> str:
    return f'<span class="badge">{_e(value)}</span>'


def _e(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _css() -> str:
    return """
:root {
  color: #22150f;
  background: #f5ead7;
  font-family: Georgia, "Noto Serif SC", serif;
}
body {
  margin: 0;
}
.summary {
  max-width: 1120px;
  margin: 0 auto;
  padding: 32px;
}
.hero, .panel {
  background: #fff8ea;
  border: 1px solid #d8c19c;
  border-radius: 18px;
  margin: 18px 0;
  padding: 24px;
  box-shadow: 0 12px 32px rgba(74, 43, 24, 0.12);
}
.hero {
  background: linear-gradient(135deg, #fff3cf, #e9f0df);
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.badge {
  border: 1px solid #b98f55;
  border-radius: 999px;
  padding: 6px 10px;
  background: #fffdf6;
}
.grid {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) 1.4fr;
  gap: 8px 16px;
}
dt {
  font-weight: 700;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
