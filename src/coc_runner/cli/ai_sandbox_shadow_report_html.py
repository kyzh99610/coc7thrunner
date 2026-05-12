from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO


JsonObject = dict[str, Any]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only local HTML renderer for AI sandbox shadow preview "
            "artifacts. This command reads sanitized JSON/Markdown files only; it "
            "does not read DB state, call runtime backends, approve, or run turn "
            "automation."
        )
    )
    parser.add_argument("--read-model", required=True)
    parser.add_argument("--preview-markdown")
    parser.add_argument("--output", required=True)
    parser.add_argument("--title")
    return parser


def run_ai_sandbox_shadow_report_html(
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
            code="shadow_report_read_model_read_failed",
            message=str(exc),
            field="read_model",
        )
        return 2
    except json.JSONDecodeError:
        _write_error(
            errors,
            code="shadow_report_read_model_invalid_json",
            message="Shadow read model file is not valid JSON.",
            field="read_model",
        )
        return 2
    except TypeError:
        _write_error(
            errors,
            code="shadow_report_read_model_not_object",
            message="Shadow read model JSON must be an object.",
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
                code="shadow_report_preview_markdown_read_failed",
                message=str(exc),
                field="preview_markdown",
            )
            return 2

    html_text = render_shadow_html_report(
        read_model,
        preview_markdown=preview_markdown,
        title=args.title,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")

    metadata = _mapping(read_model.get("metadata"))
    lines = _list(read_model.get("battle_report_lines"))
    _write_json(
        output,
        {
            "ok": True,
            "mode": _safe_text(read_model.get("mode") or metadata.get("mode")),
            "output_path": str(output_path),
            "stop_reason": _safe_text(read_model.get("stop_reason")),
            "round_count": _safe_text(metadata.get("round_count") or _round_count(lines)),
            "battle_report_line_count": len(lines),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_shadow_report_html(argv)


def render_shadow_html_report(
    read_model: Mapping[str, Any],
    *,
    preview_markdown: str | None = None,
    title: str | None = None,
) -> str:
    metadata = _mapping(read_model.get("metadata"))
    nested_read_model = _mapping(read_model.get("read_model"))
    battle_lines = tuple(
        line for line in _list(read_model.get("battle_report_lines")) if isinstance(line, Mapping)
    )
    report_title = _safe_text(title or "AI Sandbox Shadow Preview")
    scenario = _safe_text(
        metadata.get("scenario_title")
        or nested_read_model.get("scenario_title")
        or read_model.get("scenario_title")
    )
    scene = _safe_text(metadata.get("scene_label") or _scene_label(nested_read_model))
    base_state_version = _safe_text(
        metadata.get("base_state_version") or nested_read_model.get("state_version")
    )
    stop_reason = _safe_text(read_model.get("stop_reason") or "unknown")
    max_rounds = _safe_text(metadata.get("max_rounds"))
    round_count = _safe_text(metadata.get("round_count") or _round_count(battle_lines))
    canonical_state_mutated = _bool_text(metadata.get("canonical_state_mutated"), default=False)
    requires_human_review = _bool_text(metadata.get("requires_human_review"), default=True)
    not_authoritative = _bool_text(metadata.get("not_authoritative"), default=True)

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
        '<p class="eyebrow">Developer-only · Shadow preview artifact · Not authoritative</p>',
        f"<h1>{_e(report_title)}</h1>",
        (
            '<p class="status">'
            "multi-round shadow preview，本地 artifact-only；synthetic memory 仅供观战预览，"
            "not authoritative，no DB write，no auto approve，requires human review before progression。"
            "</p>"
        ),
        "</section>",
        '<section class="summary-grid">',
        _summary_card("Scenario", scenario),
        _summary_card("Scene", scene),
        _summary_card("Base state version", base_state_version),
        _summary_card("Stop reason", stop_reason, tone="ok" if stop_reason == "max_rounds_reached" else "warn"),
        _summary_card("Max rounds", max_rounds),
        _summary_card("Round count", round_count),
        _summary_card("Not authoritative", not_authoritative, tone="ok"),
        _summary_card("canonical_state_mutated=false", canonical_state_mutated, tone="ok"),
        "</section>",
        _drift_warning_panel(read_model),
        _safety_panel(
            canonical_state_mutated=canonical_state_mutated,
            requires_human_review=requires_human_review,
        ),
        '<section class="panel">',
        "<h2>Shadow Battle Report</h2>",
        '<div class="rounds">',
        *(_round_cards(battle_lines)),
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


def _drift_warning_panel(read_model: Mapping[str, Any]) -> str:
    warnings = tuple(_safe_text(warning) for warning in _list(read_model.get("warnings")))
    warning_items = "".join(f"<li>{_e(warning)}</li>" for warning in warnings)
    if not warning_items:
        warning_items = "<li>synthetic_memory_may_drift</li>"
    return (
        '<section class="panel drift">'
        "<h2>Drift Warning</h2>"
        "<p>这些 shadow round 基于 synthetic memory，可能偏离 canonical state；"
        "进入真实推进前必须人工审核。</p>"
        f"<ul>{warning_items}</ul>"
        "</section>"
    )


def _safety_panel(
    *,
    canonical_state_mutated: str,
    requires_human_review: str,
) -> str:
    return (
        '<section class="panel safety">'
        "<h2>Safety Boundary</h2>"
        "<ul>"
        f"<li>canonical_state_mutated={_e(canonical_state_mutated)}</li>"
        f"<li>requires_human_review={_e(requires_human_review)}</li>"
        "<li>shadow preview / synthetic memory / not authoritative</li>"
        "<li>no DB write / no model call / no provider runtime</li>"
        "<li>no auto approve；不会进入 table automation 或权威状态推进。</li>"
        "</ul>"
        "</section>"
    )


def _round_cards(lines: Sequence[Mapping[str, Any]]) -> list[str]:
    grouped: dict[int, list[Mapping[str, Any]]] = {}
    for line in lines:
        grouped.setdefault(_round_index(line), []).append(line)

    cards: list[str] = []
    for round_index in sorted(grouped):
        cards.append(
            '<article class="round-card">'
            f"<h3>Shadow Round {_e(round_index)}</h3>"
            '<div class="line-list">'
            + "".join(_line_card(line) for line in grouped[round_index])
            + "</div>"
            "</article>"
        )
    if not cards:
        cards.append(
            '<article class="round-card empty">'
            "<h3>Shadow Round</h3>"
            "<p>没有 shadow battle report lines。</p>"
            "</article>"
        )
    return cards


def _line_card(line: Mapping[str, Any]) -> str:
    speaker = _safe_text(line.get("speaker") or "System")
    visibility = _safe_text(line.get("visibility") or "system")
    tags = tuple(_safe_text(tag) for tag in _list(line.get("tags")))
    tag_html = "".join(f"<span>{_e(tag)}</span>" for tag in tags)
    text = _safe_text(line.get("text"))
    return (
        '<div class="memory-line">'
        '<div class="line-topline">'
        f'<span class="badge {_badge_class(speaker=speaker, visibility=visibility)}">{_e(_role_label(speaker=speaker, visibility=visibility))}</span>'
        f'<span class="speaker">{_e(speaker)}</span>'
        "</div>"
        f'<p class="line-text">{_e(text)}</p>'
        f'<div class="tags">{tag_html}</div>'
        "</div>"
    )


def _technical_details(read_model: Mapping[str, Any]) -> str:
    metadata = _mapping(read_model.get("metadata"))
    nested_read_model = _mapping(read_model.get("read_model"))
    lines = [
        '<details class="panel metadata">',
        "<summary>Technical metadata (sanitized)</summary>",
        '<div class="metadata-grid">',
    ]
    for label, value in (
        ("mode", read_model.get("mode") or metadata.get("mode")),
        ("session_id", metadata.get("session_id") or nested_read_model.get("session_id")),
        ("base_state_version", metadata.get("base_state_version")),
        (
            "all_rounds_use_same_base_state_version",
            metadata.get("all_rounds_use_same_base_state_version"),
        ),
        ("memory_entry_count", metadata.get("memory_entry_count")),
        ("read_model_stop_reason", nested_read_model.get("stop_reason")),
        ("read_model_mode", nested_read_model.get("mode")),
    ):
        lines.append(
            '<div class="metadata-item">'
            f"<span>{_e(label)}</span>"
            f"<strong>{_e(_safe_text(value))}</strong>"
            "</div>"
        )
    lines.append("</div>")
    lines.append(_metadata_list("Warnings", _list(metadata.get("warnings")) or _list(read_model.get("warnings"))))
    lines.append(_metadata_list("Memory entry ids", _list(metadata.get("memory_entry_ids"))))
    lines.append(_metadata_list("Proposal fingerprints", _list(metadata.get("source_proposal_fingerprints"))))
    lines.append(_metadata_list("Visible summary fingerprints", _list(metadata.get("source_visible_summary_fingerprints"))))
    lines.append("</details>")
    return "\n".join(lines)


def _metadata_list(label: str, values: Sequence[Any]) -> str:
    safe_values = tuple(_safe_text(value) for value in values)
    if not safe_values:
        return f"<h3>{_e(label)}</h3><p>none</p>"
    items = "".join(f"<li>{_e(value)}</li>" for value in safe_values)
    return f"<h3>{_e(label)}</h3><ul>{items}</ul>"


def _preview_markdown_details(preview_markdown: str) -> str:
    return (
        '<details class="panel metadata">'
        "<summary>Preview markdown source (escaped text)</summary>"
        f"<pre>{_e(_safe_text(preview_markdown))}</pre>"
        "</details>"
    )


def _scene_label(read_model: Mapping[str, Any]) -> str:
    rounds = _list(read_model.get("rounds"))
    if not rounds or not isinstance(rounds[0], Mapping):
        return ""
    return _safe_text(rounds[0].get("scene_label"))


def _role_label(*, speaker: str, visibility: str) -> str:
    if visibility == "keeper" or speaker.casefold() == "keeper":
        return "Keeper"
    if visibility in {"public", "player"} or speaker.startswith("调查员"):
        return "Investigator"
    if visibility == "system":
        return "System / Drift"
    return visibility or "Shadow"


def _badge_class(*, speaker: str, visibility: str) -> str:
    if visibility == "keeper" or speaker.casefold() == "keeper":
        return "keeper"
    if visibility in {"public", "player"} or speaker.startswith("调查员"):
        return "player"
    return "system"


def _round_index(line: Mapping[str, Any]) -> int:
    try:
        return int(line.get("round_index") or 1)
    except (TypeError, ValueError):
        return 1


def _round_count(lines: Sequence[Any]) -> int:
    indexes = {
        _round_index(line)
        for line in lines
        if isinstance(line, Mapping)
    }
    return len(indexes)


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Shadow read model JSON must be an object.")
    return payload


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _bool_text(value: Any, *, default: bool) -> str:
    if value is None:
        return str(default).lower()
    return str(bool(value)).lower()


def _safe_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    lowered = text.casefold()
    if _contains_forbidden_marker(lowered):
        return "安全停止：原始 shadow preview 文本已隐藏，未写入权威状态。"
    return text


def _contains_forbidden_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
            "execute_directly",
            "mutate_state",
            "authoritative_apply",
            "auto_approve",
            "auto approve enabled",
            "production ai enabled",
            "autonomous campaign",
            "live autonomous",
            "autopilot",
        )
    )


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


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
            "mode": "multi_round_shadow_preview",
        },
    )


_CSS = """
:root {
  color-scheme: light;
  --paper: #f3ead7;
  --ink: #211a16;
  --muted: #715f52;
  --panel: rgba(255, 252, 244, 0.92);
  --line: #d1b88e;
  --shadow: #243b53;
  --keeper: #70401f;
  --player: #225b6d;
  --system: #7b2c3b;
  --ok: #286842;
  --warn: #9b5a16;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 10% 8%, rgba(55, 82, 112, 0.24), transparent 30rem),
    radial-gradient(circle at 92% 0%, rgba(168, 96, 46, 0.22), transparent 28rem),
    linear-gradient(140deg, #f8f0dd 0%, #e5d3af 52%, #cdb58d 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell {
  width: min(1180px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 30px 0 48px;
}
.hero,
.panel,
.summary-card,
.round-card,
.memory-line {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 18px 54px rgba(54, 37, 19, 0.12);
}
.hero {
  padding: 28px;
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
  font-size: clamp(2.2rem, 5.6vw, 4.8rem);
  line-height: 0.95;
}
.status {
  max-width: 860px;
  margin: 18px 0 0;
  color: var(--muted);
  font-size: 1.05rem;
  line-height: 1.7;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin: 18px 0;
}
.summary-card {
  min-width: 0;
  padding: 16px;
  border-radius: 20px;
}
.summary-card span,
.metadata-item span {
  display: block;
  color: var(--muted);
  font: 800 0.72rem/1.3 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.summary-card strong,
.metadata-item strong {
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
  border-radius: 24px;
}
.panel h2 {
  margin: 0 0 12px;
  font-size: 1.35rem;
}
.drift {
  border-color: rgba(155, 90, 22, 0.42);
}
.safety {
  border-color: rgba(40, 104, 66, 0.36);
}
.rounds {
  display: grid;
  gap: 16px;
}
.round-card {
  padding: 18px;
  border-radius: 22px;
}
.round-card h3 {
  margin: 0 0 14px;
  color: var(--shadow);
  font-size: 1.25rem;
}
.line-list {
  display: grid;
  gap: 12px;
}
.memory-line {
  padding: 15px;
  border-radius: 18px;
  background: rgba(255, 252, 244, 0.72);
}
.line-topline {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.badge {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 5px 10px;
  color: #fff;
  font: 800 0.78rem/1 "Noto Sans SC", "Microsoft YaHei", sans-serif;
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
.speaker {
  overflow-wrap: anywhere;
  font-weight: 800;
}
.line-text {
  margin: 12px 0 0;
  overflow-wrap: anywhere;
  font-size: 1.02rem;
  line-height: 1.75;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.tags span {
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 3px 8px;
  color: var(--muted);
  font: 800 0.72rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
.metadata-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.metadata-item,
pre {
  max-width: 100%;
  overflow: auto;
  padding: 12px;
  border-radius: 14px;
  background: rgba(42, 42, 42, 0.07);
}
details summary {
  cursor: pointer;
  font-weight: 800;
}
li {
  overflow-wrap: anywhere;
  margin: 6px 0;
}
pre {
  white-space: pre-wrap;
}
@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metadata-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 560px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
  .hero,
  .panel,
  .round-card {
    border-radius: 18px;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main())
