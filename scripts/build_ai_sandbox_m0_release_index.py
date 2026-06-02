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
from scripts.visual_smoke_ai_sandbox_m0_release_index import run_visual_smoke


JsonObject = dict[str, Any]

RELEASE_INDEX_ID = "ai-sandbox-m0-release-index"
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
            "Build an artifact-only AI Sandbox M0 release index using explicit path "
            "labels. It does not scan artifact directories, call providers, write DB "
            "state, enqueue review, mutate canonical state, or change routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--m0-index", required=True)
    parser.add_argument("--variant-gallery-index", required=True)
    parser.add_argument("--telemetry-diagnostic-gallery", required=True)
    parser.add_argument("--operator-handoff-summary", required=True)
    parser.add_argument("--real-provider-checklist", required=True)
    parser.add_argument("--startup-plan", required=True)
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
    paths = _release_paths(output_dir)
    payload = build_release_index_payload(
        m0_index_label=str(args.m0_index),
        variant_gallery_index_label=str(args.variant_gallery_index),
        telemetry_diagnostic_gallery_label=str(args.telemetry_diagnostic_gallery),
        operator_handoff_summary_label=str(args.operator_handoff_summary),
        real_provider_checklist_label=str(args.real_provider_checklist),
        startup_plan_label=str(args.startup_plan),
    )
    html_text = render_release_index_html(payload)
    markdown_text = render_release_index_markdown(payload)
    unsafe = _scan_forbidden_text(
        html_text,
        markdown_text,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("release_index_unsafe", unsafe))
        return 2

    paths["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["html"].write_text(html_text, encoding="utf-8")
    paths["markdown"].write_text(markdown_text, encoding="utf-8")
    smoke_payload = run_visual_smoke(
        html_path=paths["html"],
        release_json_path=paths["json"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=True,
    )
    if not smoke_payload.get("success"):
        _write_json(
            out,
            _failure_payload(
                "release_index_smoke_failed",
                json.dumps(smoke_payload, ensure_ascii=False, sort_keys=True),
            ),
        )
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "release_index_id": payload["release_index_id"],
            "html_path": str(paths["html"]),
            "markdown_path": str(paths["markdown"]),
            "json_path": str(paths["json"]),
            "smoke_json_path": str(paths["smoke_json"]),
            "smoke_md_path": str(paths["smoke_md"]),
            "m0_demo_ready": True,
            "variant_gallery_ready": True,
            "telemetry_diagnostics_ready": True,
            "operator_handoff_ready": True,
            "real_provider_checklist_ready": True,
            "startup_plan_ready": True,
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


def build_release_index_payload(
    *,
    m0_index_label: str,
    variant_gallery_index_label: str,
    telemetry_diagnostic_gallery_label: str,
    operator_handoff_summary_label: str,
    real_provider_checklist_label: str,
    startup_plan_label: str,
) -> JsonObject:
    payload: JsonObject = {
        "release_index_id": RELEASE_INDEX_ID,
        **display_locale_payload("zh-CN"),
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
        "artifact_only": True,
        "sandbox_only": True,
        "db_written": False,
        "real_provider_touched": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_route_changed": False,
        "release_entries": [
            _entry(
                "m0_demo",
                "Generated Full-Auto M0 Demo",
                "Mock-provider cyber-cricket demo is ready",
                m0_index_label,
            ),
            _entry(
                "variant_gallery",
                "Variant Gallery",
                "Seeded variant gallery with report and replay links",
                variant_gallery_index_label,
            ),
            _entry(
                "telemetry_diagnostics",
                "Telemetry diagnostic gallery",
                "Telemetry explanations and viewer readiness labels",
                telemetry_diagnostic_gallery_label,
            ),
            _entry(
                "operator_handoff",
                "Operator handoff summary",
                "Current operator handoff summary",
                operator_handoff_summary_label,
            ),
            _entry(
                "real_provider_checklist",
                "Real-provider manual smoke checklist",
                "Real-provider smoke is not run",
                real_provider_checklist_label,
            ),
            _entry(
                "startup_plan",
                "Operator-gated startup plan",
                "Provider line is frozen until endpoint + preset + full ack",
                startup_plan_label,
            ),
        ],
        "capability_summary": [
            "Generated Full-Auto M0 Demo",
            "Variant Gallery",
            "Replay / Observer Viewer",
            "Telemetry diagnostic gallery",
            "Operator handoff summary",
            "Real-provider manual smoke checklist",
            "Operator-gated startup plan",
        ],
        "provider_boundary_summary": [
            "Real-provider smoke is not run",
            "Provider line is frozen until endpoint + preset + full ack",
            "No real provider",
        ],
    }
    payload["release_fingerprint"] = stable_fingerprint(payload)
    return payload


def render_release_index_html(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>AI 沙盒 M0 本地展示包</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="release">',
            '<section class="hero">',
            "<p>AI Sandbox M0 Release Index</p>",
            "<h1>AI 沙盒 M0 本地展示包</h1>",
            "<p>Mock-provider cyber-cricket demo is ready.</p>",
            "<p>Real-provider smoke is not run.</p>",
            "<p>Provider line is frozen until endpoint + preset + full ack.</p>",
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
            "</div>",
            "</section>",
            _capability_panel(payload),
            _entry_panel(payload),
            _status_panel(payload),
            _safety_panel(payload),
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_release_index_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# AI Sandbox M0 Release Index",
        "",
        "## AI 沙盒 M0 本地展示包",
        "",
        "Mock-provider cyber-cricket demo is ready.",
        "Real-provider smoke is not run.",
        "Provider line is frozen until endpoint + preset + full ack.",
        "",
        "## Entries",
    ]
    for entry in payload.get("release_entries") or ():
        lines.extend(
            (
                f"- {entry.get('title')}: `{entry.get('path_label')}`",
                f"  status: {entry.get('status_label')}",
            )
        )
    lines.extend(
        (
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
        )
    )
    return "\n".join(lines)


def _capability_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Capability summary</h2>",
            "<ul>",
            *(_li(item) for item in payload.get("capability_summary") or ()),
            "</ul>",
            "</section>",
        )
    )


def _entry_panel(payload: Mapping[str, Any]) -> str:
    cards = []
    for entry in payload.get("release_entries") or ():
        cards.append(
            "\n".join(
                (
                    '<article class="entry">',
                    f"<h3>{_e(entry.get('title'))}</h3>",
                    '<dl class="grid">',
                    _row("entry_id", entry.get("entry_id")),
                    _row("status", entry.get("status_label")),
                    _row("path label", entry.get("path_label")),
                    "</dl>",
                    "</article>",
                )
            )
        )
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Release entries</h2>",
            *cards,
            "</section>",
        )
    )


def _status_panel(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<section class="panel">',
            "<h2>Status summary</h2>",
            '<dl class="grid">',
            _row("m0_demo_ready", payload.get("m0_demo_ready")),
            _row("variant_gallery_ready", payload.get("variant_gallery_ready")),
            _row("telemetry_diagnostics_ready", payload.get("telemetry_diagnostics_ready")),
            _row("operator_handoff_ready", payload.get("operator_handoff_ready")),
            _row("real_provider_checklist_ready", payload.get("real_provider_checklist_ready")),
            _row("startup_plan_ready", payload.get("startup_plan_ready")),
            _row("real_provider_ready", payload.get("real_provider_ready")),
            _row("real_provider_smoke_ran", payload.get("real_provider_smoke_ran")),
            _row("provider_line_frozen", payload.get("provider_line_frozen")),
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


def _entry(
    entry_id: str,
    title: str,
    status_label: str,
    path_label: str,
) -> JsonObject:
    return {
        "entry_id": entry_id,
        "title": title,
        "status_label": status_label,
        "path_label": path_label,
    }


def _release_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "html": output_dir / "ai-sandbox-m0-release-index.html",
        "markdown": output_dir / "ai-sandbox-m0-release-index.md",
        "json": output_dir / "ai-sandbox-m0-release-index.json",
        "smoke_json": output_dir / "ai-sandbox-m0-release-index-smoke.json",
        "smoke_md": output_dir / "ai-sandbox-m0-release-index-smoke.md",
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
        str(args.operator_handoff_summary),
        str(args.real_provider_checklist),
        str(args.startup_plan),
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


def _failure_payload(code: str, message: str) -> JsonObject:
    return {
        "ok": False,
        "error": {
            "code": f"ai_sandbox_m0_release_index_{code}",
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
  background: #f6ead7;
  font-family: Georgia, "Noto Serif SC", serif;
}
body {
  margin: 0;
}
.release {
  max-width: 1120px;
  margin: 0 auto;
  padding: 32px;
}
.hero, .panel {
  background: #fff8ec;
  border: 1px solid #d8bf96;
  border-radius: 18px;
  margin: 18px 0;
  padding: 24px;
  box-shadow: 0 12px 32px rgba(74, 43, 24, 0.12);
}
.hero {
  background: linear-gradient(135deg, #fff2c8, #e6f2df);
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.badge {
  border: 1px solid #b88d55;
  border-radius: 999px;
  padding: 6px 10px;
  background: #fffdf6;
}
.entry {
  border-top: 1px solid #dec8a7;
  padding-top: 16px;
  margin-top: 16px;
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
