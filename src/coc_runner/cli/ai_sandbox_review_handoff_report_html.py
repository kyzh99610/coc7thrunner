from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO


JsonObject = dict[str, Any]

REQUIRED_JSON_FIELDS = (
    "run_id",
    "package_id",
    "source_manifest_id",
    "source_replay_package_id",
    "source_export_package_id",
    "candidate_count",
    "candidate_ids",
    "timeline_candidate_count",
    "consequence_candidate_count",
    "artifact_ref_count",
    "replay_ref_count",
    "handoff_fingerprint",
    "ready_for_review",
    "review_ready_artifact_only",
    "requires_human_review",
    "creates_draft_action",
    "creates_reviewed_action",
    "creates_authoritative_action",
    "review_enqueued",
    "canonical_state_mutated",
    "db_written",
    "auto_approved",
    "table_loop_used",
    "behavior_memory_updated",
    "not_authoritative",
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
    "created DraftAction",
    "created ReviewedAction",
    "created authoritative action",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only HTML renderer for AI sandbox review handoff preview "
            "artifacts. This command reads local artifact files only; it does not "
            "enqueue review, create actions, write DB state, call providers, start "
            "models, run table automation, update behavior memory, or mutate "
            "canonical state."
        )
    )
    parser.add_argument("--json", required=True, help="Path to review-handoff-package.json.")
    parser.add_argument("--markdown", help="Optional path to review-handoff-preview.md.")
    parser.add_argument("--summary", help="Optional path to review-handoff-run-summary.md.")
    parser.add_argument("--output", required=True, help="HTML output path.")
    return parser


def run_ai_sandbox_review_handoff_report_html(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        package = _read_json_object(Path(args.json))
    except OSError as exc:
        _write_error(errors, "review_handoff_json_read_failed", str(exc), "json")
        return 2
    except json.JSONDecodeError:
        _write_error(
            errors,
            "review_handoff_json_invalid_json",
            "Review handoff package JSON is not valid JSON.",
            "json",
        )
        return 2
    except TypeError:
        _write_error(
            errors,
            "review_handoff_json_not_object",
            "Review handoff package JSON must be an object.",
            "json",
        )
        return 2

    missing_fields = _missing_required_fields(package)
    if missing_fields:
        _write_error(
            errors,
            "review_handoff_json_missing_fields",
            f"Missing required fields: {', '.join(missing_fields)}",
            "json",
        )
        return 2

    markdown_preview = ""
    if args.markdown:
        try:
            markdown_preview = Path(args.markdown).read_text(encoding="utf-8")
        except OSError as exc:
            _write_error(errors, "review_handoff_markdown_read_failed", str(exc), "markdown")
            return 2
    run_summary = ""
    if args.summary:
        try:
            run_summary = Path(args.summary).read_text(encoding="utf-8")
        except OSError as exc:
            _write_error(errors, "review_handoff_summary_read_failed", str(exc), "summary")
            return 2

    unsafe_input = _scan_forbidden_text(
        json.dumps(package, ensure_ascii=False, sort_keys=True),
        markdown_preview,
        run_summary,
    )
    if unsafe_input is not None:
        _write_error(errors, "review_handoff_artifact_unsafe", unsafe_input, "artifacts")
        return 2

    html_text = render_review_handoff_report_html(
        package,
        markdown_preview=markdown_preview,
        run_summary=run_summary,
    )
    unsafe_output = _scan_forbidden_text(html_text)
    if unsafe_output is not None:
        _write_error(errors, "review_handoff_html_unsafe", unsafe_output, "output")
        return 2

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    generation_report = output_path.with_name("review-handoff-report-generation.md")
    generation_report.write_text(
        _generation_report(package, output_path),
        encoding="utf-8",
    )
    _write_json(
        output,
        {
            "ok": True,
            "output_path": str(output_path),
            "generation_report_path": str(generation_report),
            "run_id": _safe_text(package.get("run_id")),
            "package_id": _safe_text(package.get("package_id")),
            "candidate_count": package.get("candidate_count"),
            "review_enqueued": False,
            "canonical_state_mutated": False,
            "behavior_memory_updated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_review_handoff_report_html(argv)


def render_review_handoff_report_html(
    package: Mapping[str, Any],
    *,
    markdown_preview: str = "",
    run_summary: str = "",
) -> str:
    candidate_ids = tuple(_safe_text(candidate) for candidate in _list(package.get("candidate_ids")))
    candidate_items = "".join(f"<li>{_e(candidate_id)}</li>" for candidate_id in candidate_ids)
    markdown_block = (
        '<section class="panel source-block">'
        "<h2>Escaped Markdown Preview</h2>"
        f"<pre>{_e(markdown_preview)}</pre>"
        "</section>"
        if markdown_preview
        else ""
    )
    summary_block = (
        '<section class="panel source-block">'
        "<h2>Escaped Run Summary</h2>"
        f"<pre>{_e(run_summary)}</pre>"
        "</section>"
        if run_summary
        else ""
    )
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>AI Sandbox Review Handoff Preview</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        '<main class="shell">',
        '<section class="hero">',
        '<p class="eyebrow">review-ready artifact only · not authoritative</p>',
        "<h1>AI Sandbox Review Handoff Preview</h1>",
        "<p>This standalone report renders review handoff evidence refs only. "
        "Future review flow must be explicitly started by user; canonical state "
        "mutates only after human review.</p>",
        "</section>",
        '<section class="grid boundary-grid">',
        _card("requires human review", str(bool(package.get("requires_human_review"))).lower()),
        _card("not a DraftAction", "creates_draft_action=false"),
        _card("not a ReviewedAction", "creates_reviewed_action=false"),
        _card("not authoritative", "creates_authoritative_action=false"),
        _card("review_enqueued=false", "no review enqueue"),
        _card("canonical_state_mutated=false", "no canonical mutation"),
        _card("db_written=false", "no DB write"),
        _card("auto_approved=false", "no auto approve"),
        _card("table_loop_used=false", "no table-loop"),
        _card("behavior_memory_updated=false", "ignored outputs do not affect behavior memory"),
        "</section>",
        '<section class="panel">',
        "<h2>Package Summary</h2>",
        '<dl class="summary-list">',
        _row("run_id", package.get("run_id")),
        _row("package_id", package.get("package_id")),
        _row("source_manifest_id", package.get("source_manifest_id")),
        _row("source_replay_package_id", package.get("source_replay_package_id")),
        _row("source_export_package_id", package.get("source_export_package_id")),
        _row("candidate_count", package.get("candidate_count")),
        _row("timeline_candidate_count", package.get("timeline_candidate_count")),
        _row("consequence_candidate_count", package.get("consequence_candidate_count")),
        _row("artifact_ref_count", package.get("artifact_ref_count")),
        _row("replay_ref_count", package.get("replay_ref_count")),
        _row("handoff_fingerprint", package.get("handoff_fingerprint")),
        "</dl>",
        "</section>",
        '<section class="panel">',
        "<h2>Candidate Section</h2>",
        "<p>candidate ids</p>",
        f"<ul>{candidate_items}</ul>",
        "<p>timeline candidates and consequence candidates remain evidence until human review.</p>",
        "</section>",
        '<section class="panel">',
        "<h2>Artifact / Replay Refs</h2>",
        f"<pre>{_e(json.dumps(_refs_payload(package), ensure_ascii=False, sort_keys=True, indent=2))}</pre>",
        "</section>",
        '<section class="panel review-note">',
        "<h2>Review-Gated Handoff Note</h2>",
        "<p>package is evidence/ref only. Future review flow must be explicitly started by user. "
        "canonical state mutates only after human review.</p>",
        "</section>",
        markdown_block,
        summary_block,
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts)


def _refs_payload(package: Mapping[str, Any]) -> JsonObject:
    return {
        "artifact_refs": _list(package.get("artifact_refs")),
        "timeline_refs": _list(package.get("timeline_refs")),
        "consequence_refs": _list(package.get("consequence_refs")),
        "replay_export_refs": _list(package.get("replay_export_refs")),
    }


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("JSON root must be an object.")
    return payload


def _missing_required_fields(package: Mapping[str, Any]) -> list[str]:
    return [field for field in REQUIRED_JSON_FIELDS if field not in package]


def _scan_forbidden_text(*texts: str) -> str | None:
    normalized = _strip_allowed_boundary_phrases("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    return None


def _strip_allowed_boundary_phrases(text: str) -> str:
    replacements = {
        "not a DraftAction": "negative draft action",
        "not a ReviewedAction": "negative reviewed action",
        "not authoritative": "negative authoritative",
        "no review enqueue": "negative review enqueue",
        "no table-loop": "negative table loop",
        "canonical_state_mutated=false": "canonical state not mutated",
        "creates_draft_action=false": "creates draft action false",
        "creates_reviewed_action=false": "creates reviewed action false",
        "creates_authoritative_action=false": "creates authoritative action false",
        "review_enqueued=false": "review enqueued false",
        "behavior_memory_updated=false": "behavior-memory-not-updated",
        "table_loop_used=false": "table loop used false",
        '"creates_draft_action": false': '"creates draft action": false',
        '"creates_reviewed_action": false': '"creates reviewed action": false',
        '"creates_authoritative_action": false': '"creates authoritative action": false',
        '"review_enqueued": false': '"review enqueued": false',
        '"behavior_memory_updated": false': '"behavior-memory-not-updated": false',
        '"table_loop_used": false': '"table loop used": false',
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
    return normalized


def _generation_report(package: Mapping[str, Any], output_path: Path) -> str:
    return "\n".join(
        (
            "# Review Handoff HTML Report Generation",
            "",
            f"- output: {output_path.name}",
            f"- run_id: {_safe_text(package.get('run_id'))}",
            f"- package_id: {_safe_text(package.get('package_id'))}",
            f"- candidate_count: {package.get('candidate_count')}",
            "- review_enqueued: false",
            "- canonical_state_mutated: false",
            "- behavior_memory_updated: false",
        )
    )


def _css() -> str:
    return """
:root {
  color: #1d2228;
  background: #f7efe1;
  font-family: Cambria, Georgia, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 12% 18%, rgba(165, 93, 42, 0.20), transparent 30rem),
    linear-gradient(135deg, #f7efe1 0%, #ebdcc3 55%, #d8c0a0 100%);
}
.shell {
  max-width: 1180px;
  margin: 0 auto;
  padding: 42px 24px 64px;
}
.hero, .panel, .grid > article {
  background: rgba(255, 251, 242, 0.88);
  border: 1px solid rgba(69, 47, 31, 0.18);
  border-radius: 24px;
  box-shadow: 0 18px 50px rgba(61, 41, 25, 0.14);
}
.hero {
  padding: 34px;
  margin-bottom: 22px;
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: #8f4b2b;
  font-size: 0.82rem;
}
h1, h2 {
  margin: 0 0 12px;
  color: #2d241e;
}
h1 {
  font-size: clamp(2.2rem, 6vw, 4.8rem);
  line-height: 0.96;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 14px;
  margin-bottom: 22px;
}
.grid article, .panel {
  padding: 20px;
}
.grid h3 {
  margin: 0 0 8px;
  color: #713d25;
}
.summary-list {
  display: grid;
  grid-template-columns: minmax(180px, 270px) 1fr;
  gap: 8px 18px;
}
dt {
  font-weight: 700;
  color: #6b3b23;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
pre {
  overflow: auto;
  white-space: pre-wrap;
  background: #1f252b;
  color: #f7efe1;
  padding: 18px;
  border-radius: 16px;
}
.review-note {
  border-color: rgba(111, 64, 34, 0.34);
}
""".strip()


def _card(title: str, body: str) -> str:
    return f"<article><h3>{_e(title)}</h3><p>{_e(body)}</p></article>"


def _row(label: str, value: Any) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(_safe_text(value))}</dd>"


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def _safe_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _e(value: Any) -> str:
    return html.escape(_safe_text(value), quote=True)


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str | None = None) -> None:
    _write_json(stream, {"ok": False, "error": {"code": code, "message": message, "field": field}})


if __name__ == "__main__":
    raise SystemExit(main())
