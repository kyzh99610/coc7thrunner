from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_provider_contracts import JsonObject


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only local HTML artifact renderer for AI sandbox dry-run "
            "read models. This command reads sanitized JSON files and does not call "
            "models, read/write DB state, enqueue review, approve, or run table-loop."
        )
    )
    parser.add_argument("--read-model", required=True)
    parser.add_argument("--preview-markdown")
    parser.add_argument("--output", required=True)
    parser.add_argument("--title")
    return parser


def run_ai_sandbox_report_html(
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
        read_model = _read_json_object(Path(args.read_model))
    except OSError as exc:
        _write_error(
            errors,
            code="sandbox_report_read_model_read_failed",
            message=str(exc),
            field="read_model",
        )
        return 2
    except json.JSONDecodeError:
        _write_error(
            errors,
            code="sandbox_report_read_model_invalid_json",
            message="Read model file is not valid JSON.",
            field="read_model",
        )
        return 2
    except TypeError:
        _write_error(
            errors,
            code="sandbox_report_read_model_not_object",
            message="Read model JSON must be an object.",
            field="read_model",
        )
        return 2

    preview_markdown = None
    if args.preview_markdown:
        try:
            preview_markdown = Path(args.preview_markdown).read_text(encoding="utf-8")
        except OSError as exc:
            _write_error(
                errors,
                code="sandbox_report_preview_markdown_read_failed",
                message=str(exc),
                field="preview_markdown",
            )
            return 2

    html_text = render_html_report(
        read_model,
        preview_markdown=preview_markdown,
        title=args.title,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "mode": "read_model_only",
            "output_path": str(output_path),
            "battle_report_line_count": len(_list(read_model.get("battle_report_lines"))),
            "stop_reason": _text(read_model.get("stop_reason")),
            "can_continue": bool(read_model.get("can_continue")),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_report_html(argv)


def render_html_report(
    read_model: Mapping[str, Any],
    *,
    preview_markdown: str | None = None,
    title: str | None = None,
) -> str:
    report_title = title or "AI Sandbox Preview"
    scenario = _text(read_model.get("scenario_title"))
    session_id = _text(read_model.get("session_id"))
    state_version = _text(read_model.get("state_version"))
    stop_reason = _text(read_model.get("stop_reason") or "none")
    can_continue = bool(read_model.get("can_continue"))
    scene = _scene_label(read_model)
    generated_at = _text(read_model.get("generated_at"))
    safety_flags = tuple(_text(flag) for flag in _list(read_model.get("safety_flags")))
    has_safety_flags = bool(safety_flags) or stop_reason == "safety_stop"

    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_e(report_title)}</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        '<main class="shell">',
        '<section class="hero">',
        '<p class="eyebrow">Developer-only · Dry-run artifact · Not authoritative</p>',
        f"<h1>{_e(report_title)}</h1>",
        (
            '<p class="status">'
            "dry-run 拟议，等待人工审核，未写入权威状态。"
            "</p>"
        ),
        "</section>",
        '<section class="summary-grid">',
        _summary_card("Scenario", scenario),
        _summary_card("Scene", scene),
        _summary_card("Session", session_id),
        _summary_card("State version", state_version),
        _summary_card("Stop reason", stop_reason, tone="warn" if has_safety_flags else "ok"),
        _summary_card("Can continue", str(can_continue).lower(), tone="warn" if not can_continue else "ok"),
        _summary_card("Generated at", generated_at or "unknown"),
        _summary_card("Mode", _text(read_model.get("mode") or "read_model_only")),
        "</section>",
        _safety_panel(safety_flags=safety_flags, stop_reason=stop_reason),
        '<section class="panel">',
        "<h2>Battle Report</h2>",
        '<div class="timeline">',
        *(_battle_cards(read_model)),
        "</div>",
        "</section>",
        _technical_details(read_model),
    ]
    if preview_markdown is not None:
        parts.append(_preview_markdown_details(preview_markdown))
    parts.extend(["</main>", "</body>", "</html>", ""])
    return "\n".join(parts)


def _summary_card(label: str, value: str, *, tone: str = "") -> str:
    tone_class = f" {tone}" if tone else ""
    return (
        f'<article class="summary-card{tone_class}">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value or 'unknown')}</strong>"
        "</article>"
    )


def _safety_panel(*, safety_flags: Sequence[str], stop_reason: str) -> str:
    if safety_flags or stop_reason == "safety_stop":
        flag_items = "".join(f"<li>{_e(flag)}</li>" for flag in safety_flags)
        if not flag_items:
            flag_items = "<li>safety_stop</li>"
        return (
            '<section class="panel safety danger">'
            "<h2>Safety Flags</h2>"
            "<p>安全停止或警告已触发；请人工复查，未写入权威状态。</p>"
            f"<ul>{flag_items}</ul>"
            "</section>"
        )
    return (
        '<section class="panel safety ok">'
        "<h2>Safety Scan</h2>"
        "<p>未记录 safety flags。此报告仍是 dry-run 观战 artifact，等待人工审核，未写入权威状态。</p>"
        "</section>"
    )


def _battle_cards(read_model: Mapping[str, Any]) -> list[str]:
    cards: list[str] = []
    for line in _list(read_model.get("battle_report_lines")):
        if not isinstance(line, Mapping):
            continue
        speaker = _text(line.get("speaker") or "System")
        visibility = _text(line.get("visibility") or "system")
        role_label = _role_label(speaker=speaker, visibility=visibility)
        tags = tuple(_text(tag) for tag in _list(line.get("tags")))
        tag_html = "".join(f"<span>{_e(tag)}</span>" for tag in tags)
        cards.append(
            '<article class="turn-card">'
            '<div class="turn-topline">'
            f'<span class="badge {_e(visibility)}">{_e(role_label)}</span>'
            f'<span class="round">Round {_e(_text(line.get("round_index") or "1"))}</span>'
            "</div>"
            f'<p class="speaker">{_e(speaker)}</p>'
            f'<p class="turn-text">{_e(_text(line.get("text")))}</p>'
            f'<div class="tags">{tag_html}</div>'
            "</article>"
        )
    if not cards:
        cards.append(
            '<article class="turn-card empty">'
            "<p>没有 battle report lines。</p>"
            "</article>"
        )
    return cards


def _technical_details(read_model: Mapping[str, Any]) -> str:
    rounds = _list(read_model.get("rounds"))
    artifacts = _list(read_model.get("artifacts"))
    lines = [
        '<details class="panel metadata">',
        "<summary>Technical metadata (sanitized)</summary>",
        "<h3>Rounds</h3>",
    ]
    for round_record in rounds:
        if not isinstance(round_record, Mapping):
            continue
        lines.append('<div class="metadata-block">')
        lines.append(
            " · ".join(
                (
                    f"round={_e(_text(round_record.get('round_index')))}",
                    f"status={_e(_text(round_record.get('round_status')))}",
                    f"stop={_e(_text(round_record.get('stop_reason')))}",
                    f"turns={_e(_text(round_record.get('turn_count')))}",
                )
            )
        )
        turn_items = []
        for turn in _list(round_record.get("turns")):
            if not isinstance(turn, Mapping):
                continue
            turn_items.append(
                "<li>"
                f"{_e(_text(turn.get('role')))}"
                f" / actor={_e(_text(turn.get('actor_id')))}"
                f" / proposal={_e(_text(turn.get('proposal_fingerprint')))}"
                f" / summary={_e(_text(turn.get('visible_summary_fingerprint')))}"
                f" / warnings={_e(', '.join(_text(w) for w in _list(turn.get('warnings'))))}"
                "</li>"
            )
        if turn_items:
            lines.append(f"<ul>{''.join(turn_items)}</ul>")
        lines.append("</div>")
    if artifacts:
        lines.append("<h3>Artifacts</h3>")
        artifact_items = []
        for artifact in artifacts:
            if not isinstance(artifact, Mapping):
                continue
            artifact_items.append(
                "<li>"
                f"{_e(_text(artifact.get('role')))}"
                f" / actor={_e(_text(artifact.get('actor_id')))}"
                f" / summary={_e(_text(artifact.get('summary_path')))}"
                f" / dry-run={_e(_text(artifact.get('dry_run_path')))}"
                "</li>"
            )
        lines.append(f"<ul>{''.join(artifact_items)}</ul>")
    lines.append("</details>")
    return "\n".join(lines)


def _preview_markdown_details(preview_markdown: str) -> str:
    return (
        '<details class="panel metadata">'
        "<summary>Preview markdown source (escaped text)</summary>"
        f"<pre>{_e(preview_markdown)}</pre>"
        "</details>"
    )


def _scene_label(read_model: Mapping[str, Any]) -> str:
    rounds = _list(read_model.get("rounds"))
    if not rounds or not isinstance(rounds[0], Mapping):
        return ""
    return _text(rounds[0].get("scene_label"))


def _role_label(*, speaker: str, visibility: str) -> str:
    if visibility == "keeper" or speaker.lower() == "keeper":
        return "Keeper"
    if visibility == "player" or speaker.startswith("调查员"):
        return "调查员"
    if visibility == "system":
        return "System / Safety"
    return visibility or "public"


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Read model JSON must be an object.")
    return payload


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _e(value: Any) -> str:
    return html.escape(_text(value), quote=True)


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(
    stream: TextIO,
    *,
    code: str,
    message: str,
    field: str | None = None,
) -> None:
    _write_json(
        stream,
        {
            "ok": False,
            "code": code,
            "message": message,
            "field": field,
            "mode": "read_model_only",
        },
    )


_CSS = """
:root {
  color-scheme: light;
  --paper: #f6f0e3;
  --ink: #231c17;
  --muted: #776b5f;
  --panel: rgba(255, 252, 244, 0.92);
  --line: #d5c3a3;
  --keeper: #6f3f24;
  --player: #24566f;
  --system: #7b2933;
  --ok: #2f6b45;
  --warn: #9b5d16;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at top left, rgba(176, 95, 51, 0.25), transparent 32rem),
    linear-gradient(135deg, #f8f1df 0%, #e8dcc4 48%, #d9c5a1 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell {
  width: min(1180px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 32px 0 48px;
}
.hero {
  padding: 28px;
  border: 1px solid var(--line);
  border-radius: 28px;
  background: rgba(255, 252, 244, 0.76);
  box-shadow: 0 24px 70px rgba(65, 45, 22, 0.18);
}
.eyebrow {
  margin: 0 0 10px;
  color: var(--muted);
  font: 700 0.8rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}
h1 {
  margin: 0;
  font-size: clamp(2rem, 6vw, 4.5rem);
  line-height: 0.95;
}
.status {
  max-width: 760px;
  margin: 18px 0 0;
  color: var(--muted);
  font-size: 1.05rem;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin: 18px 0;
}
.summary-card,
.panel,
.turn-card {
  border: 1px solid var(--line);
  background: var(--panel);
  border-radius: 20px;
  box-shadow: 0 10px 28px rgba(65, 45, 22, 0.1);
}
.summary-card {
  min-width: 0;
  padding: 16px;
}
.summary-card span {
  display: block;
  color: var(--muted);
  font: 700 0.75rem/1.3 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}
.summary-card strong {
  display: block;
  margin-top: 8px;
  overflow-wrap: anywhere;
  font-size: 1.05rem;
}
.summary-card.ok strong {
  color: var(--ok);
}
.summary-card.warn strong {
  color: var(--warn);
}
.panel {
  margin-top: 18px;
  padding: 22px;
}
.panel h2 {
  margin: 0 0 14px;
  font-size: 1.35rem;
}
.safety.ok {
  border-color: rgba(47, 107, 69, 0.35);
}
.safety.danger {
  border-color: rgba(123, 41, 51, 0.45);
}
.timeline {
  display: grid;
  gap: 14px;
}
.turn-card {
  padding: 18px;
}
.turn-topline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.badge {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 5px 10px;
  color: #fff;
  font: 700 0.82rem/1 "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
.badge.keeper {
  background: var(--keeper);
}
.badge.player {
  background: var(--player);
}
.badge.system {
  background: var(--system);
}
.round {
  color: var(--muted);
  font-size: 0.9rem;
}
.speaker {
  margin: 14px 0 8px;
  font-weight: 700;
}
.turn-text {
  margin: 0;
  overflow-wrap: anywhere;
  font-size: 1.04rem;
  line-height: 1.75;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}
.tags span {
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 3px 8px;
  color: var(--muted);
  font: 700 0.72rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
details summary {
  cursor: pointer;
  font-weight: 700;
}
.metadata-block,
pre {
  overflow: auto;
  max-width: 100%;
  margin-top: 12px;
  padding: 12px;
  border-radius: 14px;
  background: rgba(69, 46, 24, 0.08);
}
li {
  overflow-wrap: anywhere;
  margin: 6px 0;
}
@media (max-width: 840px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 560px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
  .hero,
  .panel,
  .turn-card {
    border-radius: 18px;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main())
