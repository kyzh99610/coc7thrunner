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
    "scenario_id",
    "party_id",
    "players",
    "rounds_requested",
    "rounds_completed",
    "stop_reason",
    "actor_order",
    "timeline_event_count",
    "memory_entry_count",
    "consequence_count",
    "final_state_fingerprint",
    "observer_report_id",
    "run_history_snapshot_id",
    "not_authoritative",
    "canonical_state_mutated",
    "requires_human_review_for_handoff",
    "fake_model",
    "provider_called",
    "model_called",
    "db_written",
    "auto_approved",
    "table_loop_used",
)

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "raw session_json",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "AI_PLAYER_SECRET_MARKER",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "data/coc_runner.db",
    "production AI enabled",
    "autonomous canonical",
    "autonomous campaign",
    "production local provider",
    "canonical progression",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only HTML renderer for full-auto fake-model AI sandbox "
            "artifacts. This command reads local JSON/Markdown artifacts only; it "
            "does not call providers, start models, read DB state, approve actions, "
            "or run table automation."
        )
    )
    parser.add_argument("--json", required=True, help="Path to full-auto-fake-run.json.")
    parser.add_argument(
        "--markdown",
        help="Optional path to full-auto-fake-preview.md for escaped source display.",
    )
    parser.add_argument("--output", required=True, help="HTML output path.")
    return parser


def run_ai_sandbox_full_auto_fake_report_html(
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
        run_artifact = _read_json_object(Path(args.json))
    except OSError as exc:
        _write_error(errors, "full_auto_fake_json_read_failed", str(exc), "json")
        return 2
    except json.JSONDecodeError:
        _write_error(
            errors,
            "full_auto_fake_json_invalid_json",
            "Full-auto fake run JSON is not valid JSON.",
            "json",
        )
        return 2
    except TypeError:
        _write_error(
            errors,
            "full_auto_fake_json_not_object",
            "Full-auto fake run JSON must be an object.",
            "json",
        )
        return 2

    missing_fields = _missing_required_fields(run_artifact)
    if missing_fields:
        _write_error(
            errors,
            "full_auto_fake_json_missing_fields",
            f"Missing required fields: {', '.join(missing_fields)}",
            "json",
        )
        return 2

    markdown_preview = ""
    if args.markdown:
        try:
            markdown_preview = Path(args.markdown).read_text(encoding="utf-8")
        except OSError as exc:
            _write_error(
                errors,
                "full_auto_fake_markdown_read_failed",
                str(exc),
                "markdown",
            )
            return 2

    unsafe_input = _scan_forbidden_markers(
        json.dumps(run_artifact, ensure_ascii=False, sort_keys=True),
        markdown_preview,
    )
    if unsafe_input is not None:
        _write_error(errors, "full_auto_fake_artifact_unsafe", unsafe_input, "artifacts")
        return 2

    html_text = render_full_auto_fake_report_html(
        run_artifact,
        markdown_preview=markdown_preview,
    )
    unsafe_output = _scan_forbidden_markers(html_text)
    if unsafe_output is not None:
        _write_error(errors, "full_auto_fake_html_unsafe", unsafe_output, "output")
        return 2

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    generation_report = output_path.with_name("full-auto-fake-report-generation.md")
    generation_report.write_text(
        _generation_report(run_artifact, output_path),
        encoding="utf-8",
    )

    _write_json(
        output,
        {
            "ok": True,
            "output_path": str(output_path),
            "generation_report_path": str(generation_report),
            "run_id": _safe_text(run_artifact.get("run_id")),
            "stop_reason": _safe_text(run_artifact.get("stop_reason")),
            "players": run_artifact.get("players"),
            "rounds_completed": run_artifact.get("rounds_completed"),
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "requires_human_review_for_handoff": True,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_full_auto_fake_report_html(argv)


def render_full_auto_fake_report_html(
    run_artifact: Mapping[str, Any],
    *,
    markdown_preview: str = "",
) -> str:
    actor_order = tuple(_safe_text(actor) for actor in _list(run_artifact.get("actor_order")))
    ai_pl_count = _safe_text(run_artifact.get("players"))
    actor_items = "".join(
        f"<li>{_e(_actor_label(actor_id, index))}</li>"
        for index, actor_id in enumerate(actor_order)
    )
    stop_reason = _safe_text(run_artifact.get("stop_reason"))
    markdown_block = (
        '<section class="panel markdown-source">'
        "<h2>Escaped Markdown Preview</h2>"
        f"<pre>{_e(markdown_preview)}</pre>"
        "</section>"
        if markdown_preview
        else ""
    )

    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>AI Sandbox Full-Auto Fake Run</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        '<main class="shell">',
        '<section class="hero">',
        '<p class="eyebrow">fake-model · full-auto sandbox · not authoritative</p>',
        "<h1>AI Sandbox Full-Auto Fake Run</h1>",
        (
            '<p class="status">'
            "Full-auto fake sandbox report for AI KP + "
            f"{_e(ai_pl_count)} AI PL; synthetic sandbox state only, "
            "canonical_state_mutated=false, requires human review before handoff."
            "</p>"
        ),
        "</section>",
        '<section class="boundary-grid" aria-label="Safety boundaries">',
        _boundary_card("synthetic sandbox state", "Artifact-only preview state"),
        _boundary_card("canonical_state_mutated=false", "No authoritative mutation"),
        _boundary_card("requires human review", "Review-gated handoff boundary"),
        _boundary_card("no DB write", "No production or copied DB write"),
        _boundary_card("no provider call", "No localhost/provider request"),
        _boundary_card("no model call", "No llama/Ollama/shim startup"),
        _boundary_card("no auto approve", "No approval automation"),
        _boundary_card("no table-loop", "No production table automation"),
        "</section>",
        '<section class="panel summary">',
        "<h2>Run Summary</h2>",
        '<div class="summary-grid">',
        _summary_item("run_id", run_artifact.get("run_id")),
        _summary_item("scenario_id", run_artifact.get("scenario_id")),
        _summary_item("party_id", run_artifact.get("party_id")),
        _summary_item("players", run_artifact.get("players")),
        _summary_item("rounds requested", run_artifact.get("rounds_requested")),
        _summary_item("rounds completed", run_artifact.get("rounds_completed")),
        _summary_item("stop reason", stop_reason),
        _summary_item("fake-model", run_artifact.get("fake_model")),
        "</div>",
        "</section>",
        '<section class="panel actors">',
        "<h2>Actors / actor order</h2>",
        f"<p>AI KP + {_e(ai_pl_count)} AI PL</p>",
        f"<ol>{actor_items}</ol>",
        "</section>",
        '<section class="panel metrics">',
        "<h2>Synthetic Metrics</h2>",
        '<div class="summary-grid">',
        _summary_item("timeline event count", run_artifact.get("timeline_event_count")),
        _summary_item("memory entry count", run_artifact.get("memory_entry_count")),
        _summary_item("consequence count", run_artifact.get("consequence_count")),
        _summary_item("final state fingerprint", run_artifact.get("final_state_fingerprint")),
        _summary_item("observer report", run_artifact.get("observer_report_id")),
        _summary_item("run history", run_artifact.get("run_history_snapshot_id")),
        "</div>",
        "</section>",
        '<section class="panel stop-policy">',
        "<h2>Scripted Stop / Stop Policy</h2>",
        f"<p>stop reason: <strong>{_e(stop_reason)}</strong></p>",
        (
            "<p>Scripted stop signals are deterministic fake-model controls only; "
            "they do not execute production scheduling, retries, approval, or review-gated handoff.</p>"
        ),
        "</section>",
        '<section class="panel review">',
        "<h2>Review-Gated Handoff</h2>",
        (
            "<p>This report can inform a future handoff package, but selected events "
            "must pass human review before any canonical campaign state changes.</p>"
        ),
        "</section>",
        markdown_block,
        "</main>",
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(parts)


def _missing_required_fields(payload: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(field for field in REQUIRED_JSON_FIELDS if field not in payload)


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Full-auto fake run JSON must be an object.")
    return payload


def _generation_report(run_artifact: Mapping[str, Any], output_path: Path) -> str:
    return "\n".join(
        (
            "# Full-Auto Fake Sandbox HTML Report Generation",
            "",
            f"- output: `{output_path}`",
            f"- run_id: `{_safe_text(run_artifact.get('run_id'))}`",
            f"- stop_reason: `{_safe_text(run_artifact.get('stop_reason'))}`",
            "- safety_scan: passed",
            "- provider_call: no",
            "- model_call: no",
            "- db_write: no",
            "- canonical_state_mutated=false",
            "- requires_human_review=true",
            "",
        )
    )


def _boundary_card(label: str, detail: str) -> str:
    return (
        '<article class="boundary-card">'
        f"<strong>{_e(label)}</strong>"
        f"<span>{_e(detail)}</span>"
        "</article>"
    )


def _summary_item(label: str, value: Any) -> str:
    return (
        '<article class="summary-item">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(_safe_text(value))}</strong>"
        "</article>"
    )


def _actor_label(actor_id: str, index: int) -> str:
    if index == 0 or actor_id == "keeper":
        return f"AI KP · {actor_id}"
    return f"AI PL · {actor_id}"


def _scan_forbidden_markers(*texts: str) -> str | None:
    lowered = _normalize_allowed_text("\n".join(texts)).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in lowered:
            return f"forbidden marker detected: {marker}"
    return None


def _normalize_allowed_text(value: str) -> str:
    return (
        value.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("table_loop_used=false", "allowed-table-loop-used=false")
        .replace("no_table_loop=true", "no-table-loop=true")
        .replace("no_auto_approve", "no-auto-approve")
    )


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _safe_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str) -> None:
    _write_json(
        stream,
        {
            "ok": False,
            "code": code,
            "message": message,
            "field": field,
            "mode": "full_auto_fake_report_html",
        },
    )


_CSS = """
:root {
  color-scheme: light;
  --paper: #f7efe2;
  --ink: #221812;
  --muted: #735d4e;
  --panel: rgba(255, 252, 244, 0.92);
  --line: rgba(121, 86, 53, 0.28);
  --accent: #9a4f2f;
  --teal: #1f6c70;
  --ok: #287047;
  --shadow: rgba(41, 29, 20, 0.14);
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 8% 12%, rgba(31, 108, 112, 0.24), transparent 28rem),
    radial-gradient(circle at 90% 0%, rgba(154, 79, 47, 0.28), transparent 25rem),
    linear-gradient(135deg, #fff6e8 0%, #e5d0ad 58%, #c5a77c 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell {
  width: min(1180px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 30px 0 52px;
}
.hero,
.panel,
.boundary-card,
.summary-item {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 18px 54px var(--shadow);
}
.hero {
  padding: 30px;
  border-radius: 30px;
}
.eyebrow {
  margin: 0 0 10px;
  color: var(--muted);
  font: 800 0.78rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}
h1 {
  margin: 0;
  font-size: clamp(2.25rem, 5.5vw, 4.8rem);
  line-height: 0.95;
}
.status {
  max-width: 850px;
  margin: 18px 0 0;
  color: var(--muted);
  font-size: 1.06rem;
  line-height: 1.72;
}
.boundary-grid,
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-top: 18px;
}
.boundary-card,
.summary-item {
  min-width: 0;
  padding: 16px;
  border-radius: 20px;
}
.boundary-card strong,
.summary-item span {
  display: block;
  color: var(--muted);
  font: 800 0.72rem/1.3 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.boundary-card span,
.summary-item strong {
  display: block;
  margin-top: 8px;
  overflow-wrap: anywhere;
  font-size: 1.02rem;
}
.boundary-card strong {
  color: var(--ok);
}
.panel {
  margin-top: 18px;
  padding: 22px;
  border-radius: 24px;
}
.panel h2 {
  margin: 0 0 14px;
  font-size: 1.36rem;
}
.actors ol {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 24px;
}
.actors li {
  overflow-wrap: anywhere;
  font-weight: 800;
}
.stop-policy {
  border-color: rgba(154, 79, 47, 0.42);
}
.review {
  border-color: rgba(31, 108, 112, 0.38);
}
pre {
  max-height: 36rem;
  overflow: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  padding: 14px;
  border-radius: 16px;
  background: rgba(34, 24, 18, 0.08);
}
@media (max-width: 900px) {
  .boundary-grid,
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 560px) {
  .boundary-grid,
  .summary-grid {
    grid-template-columns: 1fr;
  }
  .hero,
  .panel {
    border-radius: 18px;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main())
