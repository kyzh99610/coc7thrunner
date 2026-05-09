from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_scenario_selection import JsonObject


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only local HTML artifact renderer for AI sandbox selection "
            "previews. This command reads sanitized selection JSON and does not "
            "read/write DB state, create canonical actors, call models, enqueue "
            "review, approve, or run table-loop automation."
        )
    )
    parser.add_argument("--selection-json", required=True)
    parser.add_argument("--selection-markdown")
    parser.add_argument("--output", required=True)
    parser.add_argument("--title")
    return parser


def run_ai_sandbox_selection_report_html(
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
        selection = _read_json_object(Path(args.selection_json))
    except OSError as exc:
        _write_error(
            errors,
            code="sandbox_selection_report_json_read_failed",
            message=str(exc),
            field="selection_json",
        )
        return 2
    except json.JSONDecodeError:
        _write_error(
            errors,
            code="sandbox_selection_report_json_invalid",
            message="Selection preview JSON is not valid JSON.",
            field="selection_json",
        )
        return 2
    except TypeError:
        _write_error(
            errors,
            code="sandbox_selection_report_json_not_object",
            message="Selection preview JSON must be an object.",
            field="selection_json",
        )
        return 2

    selection_markdown = None
    if args.selection_markdown:
        try:
            selection_markdown = Path(args.selection_markdown).read_text(encoding="utf-8")
        except OSError as exc:
            _write_error(
                errors,
                code="sandbox_selection_report_markdown_read_failed",
                message=str(exc),
                field="selection_markdown",
            )
            return 2

    html_text = render_selection_html_report(
        selection,
        selection_markdown=selection_markdown,
        title=args.title,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "mode": "artifact_only_selection_preview",
            "output_path": str(output_path),
            "scenario_id": _text(_mapping(selection.get("scenario")).get("log_metadata", {}).get("scenario_id")),
            "party_id": _text(_mapping(selection.get("party")).get("log_metadata", {}).get("party_id")),
            "investigator_count": len(_list(selection.get("investigators"))),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_selection_report_html(argv)


def render_selection_html_report(
    selection: Mapping[str, Any],
    *,
    selection_markdown: str | None = None,
    title: str | None = None,
) -> str:
    scenario = _mapping(selection.get("scenario"))
    scenario_public = _mapping(scenario.get("player_preview"))
    keeper_preview = _mapping(scenario.get("keeper_preview"))
    scenario_meta = _mapping(scenario.get("log_metadata"))
    party = _mapping(selection.get("party"))
    party_public = _mapping(party.get("public_preview"))
    party_meta = _mapping(party.get("log_metadata"))
    boundaries = _mapping(selection.get("boundaries"))
    validations = _mapping(selection.get("validation"))
    investigators = _list(selection.get("investigators"))
    runner_actor_plans = _list(party.get("runner_actor_plans"))
    model_profile = _mapping(party_public.get("model_profile"))

    report_title = title or "AI Sandbox Selection Preview"
    scenario_title = _text(scenario_public.get("title") or scenario_meta.get("title"))
    count = _text(party_public.get("count") or party_meta.get("count"))
    seed = _text(party_public.get("random_seed") or party_meta.get("random_seed"))
    profile_label = _text(model_profile.get("display_name") or model_profile.get("profile_id"))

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
        '<p class="eyebrow">Developer-only · Selection artifact · Not production UI</p>',
        f"<h1>{_e(report_title)}</h1>",
        (
            '<p class="status">'
            "Artifact-only preview. Not canonical actors. No DB write. No auto approve. No model call."
            "</p>"
        ),
        "</section>",
        '<section class="summary-grid">',
        _summary_card("Scenario", scenario_title),
        _summary_card("Investigators", count),
        _summary_card("Seed", seed or "none"),
        _summary_card("Model profile", profile_label or "none"),
        _summary_card("Artifact-only", _bool_label(boundaries.get("artifact_only")), tone="ok"),
        _summary_card("Not canonical actors", _bool_label(boundaries.get("not_canonical_actors")), tone="ok"),
        _summary_card("No DB write", _bool_label(boundaries.get("no_db_write")), tone="ok"),
        _summary_card("No auto approve", _bool_label(boundaries.get("no_auto_approve")), tone="ok"),
        "</section>",
        _validation_panel(validations),
        _scenario_public_panel(scenario_public),
        _party_panel(party_public, party_meta),
        _investigator_cards(investigators),
        _keeper_details(keeper_preview),
        _runner_actor_plan_details(runner_actor_plans),
        _technical_details(selection),
    ]
    if selection_markdown is not None:
        parts.append(_markdown_details(selection_markdown))
    parts.extend(["</main>", "</body>", "</html>", ""])
    return "\n".join(parts)


def _scenario_public_panel(public: Mapping[str, Any]) -> str:
    facts = "".join(f"<li>{_e(fact)}</li>" for fact in _list(public.get("initial_visible_facts")))
    hooks = "".join(
        f"<li>{_e(hook)}</li>" for hook in _list(public.get("available_investigator_hooks"))
    )
    return (
        '<section class="panel scenario-public">'
        "<h2>Scenario Public Preview</h2>"
        f"<p class=\"premise\">{_e(public.get('public_premise'))}</p>"
        '<div class="mini-grid">'
        f"<p><span>Tone</span>{_e(public.get('tone'))}</p>"
        f"<p><span>Era</span>{_e(public.get('era'))}</p>"
        f"<p><span>Location</span>{_e(public.get('location'))}</p>"
        "</div>"
        "<h3>Visible Facts</h3>"
        f"<ul>{facts}</ul>"
        "<h3>Investigator Hooks</h3>"
        f"<ul>{hooks}</ul>"
        "</section>"
    )


def _party_panel(public: Mapping[str, Any], metadata: Mapping[str, Any]) -> str:
    hints = "".join(f"<li>{_e(hint)}</li>" for hint in _list(public.get("coverage_hints")))
    actor_ids = "".join(f"<li>{_e(actor_id)}</li>" for actor_id in _list(metadata.get("actor_ids")))
    return (
        '<section class="panel party">'
        "<h2>Party Preview</h2>"
        f"<p>{_e(public.get('party_public_hook'))}</p>"
        '<div class="mini-grid">'
        f"<p><span>Count</span>{_e(public.get('count'))}</p>"
        f"<p><span>Seed</span>{_e(public.get('random_seed'))}</p>"
        f"<p><span>Fingerprint</span>{_e(public.get('fingerprint'))}</p>"
        "</div>"
        "<h3>Coverage Hints</h3>"
        f"<ul>{hints}</ul>"
        "<h3>Actor IDs</h3>"
        f"<ul>{actor_ids}</ul>"
        "</section>"
    )


def _investigator_cards(investigators: Sequence[Any]) -> str:
    cards: list[str] = []
    for entry in investigators:
        if not isinstance(entry, Mapping):
            continue
        preview = _mapping(entry.get("public_preview"))
        metadata = _mapping(entry.get("private_preview_metadata"))
        skill_focus = "".join(
            f"<span>{_e(skill)}</span>" for skill in _list(preview.get("skill_focus"))
        )
        relationship_hooks = "".join(
            f"<li>{_e(hook)}</li>" for hook in _list(preview.get("relationship_hooks"))
        )
        cards.append(
            '<article class="investigator-card">'
            f"<h3>{_e(preview.get('display_name'))}</h3>"
            f"<p class=\"actor-id\">{_e(preview.get('actor_id'))}</p>"
            '<div class="mini-grid">'
            f"<p><span>Archetype</span>{_e(preview.get('archetype'))}</p>"
            f"<p><span>Occupation</span>{_e(preview.get('occupation'))}</p>"
            f"<p><span>Model profile</span>{_e(preview.get('model_profile'))}</p>"
            "</div>"
            f"<p>{_e(preview.get('public_background'))}</p>"
            f"<p><strong>Motivation:</strong> {_e(preview.get('motivation'))}</p>"
            f"<p><strong>Investigation style:</strong> {_e(preview.get('investigation_style'))}</p>"
            f"<p><strong>Speaking style:</strong> {_e(preview.get('speaking_style'))}</p>"
            f'<div class="chips">{skill_focus}</div>'
            "<h4>Relationship Hooks</h4>"
            f"<ul>{relationship_hooks}</ul>"
            '<details class="private-meta">'
            "<summary>Private metadata (hidden by default)</summary>"
            f"<p>fingerprint={_e(metadata.get('fingerprint'))}</p>"
            f"<p>relationship_hook_count={_e(metadata.get('relationship_hook_count'))}</p>"
            "</details>"
            "</article>"
        )
    return (
        '<section class="panel investigators">'
        "<h2>Investigators</h2>"
        '<div class="investigator-grid">'
        + "".join(cards)
        + "</div>"
        "</section>"
    )


def _keeper_details(keeper: Mapping[str, Any]) -> str:
    hidden = "".join(f"<li>{_e(fact)}</li>" for fact in _list(keeper.get("initial_hidden_facts")))
    return (
        '<details class="panel keeper-only">'
        "<summary>Keeper-only Preview (collapsed)</summary>"
        "<p>此区块可能包含 KP-only premise / hidden facts；不得投射到玩家公开预览。</p>"
        f"<p><strong>KP-only premise:</strong> {_e(keeper.get('kp_only_premise'))}</p>"
        "<h3>Hidden Facts</h3>"
        f"<ul>{hidden}</ul>"
        "</details>"
    )


def _runner_actor_plan_details(runner_actor_plans: Sequence[Any]) -> str:
    items: list[str] = []
    for actor in runner_actor_plans:
        if not isinstance(actor, Mapping):
            continue
        items.append(
            "<li>"
            f"actor_id={_e(actor.get('actor_id'))}"
            f" · display_name={_e(actor.get('display_name'))}"
            f" · role={_e(actor.get('role'))}"
            f" · order={_e(actor.get('order'))}"
            f" · model_profile={_e(actor.get('model_profile'))}"
            "</li>"
        )
    return (
        '<details class="panel metadata">'
        "<summary>Runner Actor Plans</summary>"
        f"<ul>{''.join(items)}</ul>"
        "</details>"
    )


def _validation_panel(validations: Mapping[str, Any]) -> str:
    items: list[str] = []
    any_error = False
    for key, value in validations.items():
        validation = _mapping(value)
        errors = _list(validation.get("errors"))
        any_error = any_error or bool(errors) or validation.get("is_valid") is False
        code_text = ", ".join(_text(_mapping(error).get("code")) for error in errors) or "none"
        items.append(
            "<li>"
            f"{_e(key)}: valid={_e(validation.get('is_valid'))}, errors={_e(code_text)}"
            "</li>"
        )
    tone = "danger" if any_error else "ok"
    return (
        f'<section class="panel safety {tone}">'
        "<h2>Validation / Safety</h2>"
        "<p>此报告是 artifact-only selection preview，不创建 canonical actors，不写 DB。</p>"
        f"<ul>{''.join(items)}</ul>"
        "</section>"
    )


def _technical_details(selection: Mapping[str, Any]) -> str:
    fingerprints = _mapping(selection.get("fingerprints"))
    return (
        '<details class="panel metadata">'
        "<summary>Technical Metadata (sanitized)</summary>"
        "<ul>"
        f"<li>mode={_e(selection.get('mode'))}</li>"
        f"<li>scenario_fingerprint={_e(fingerprints.get('scenario'))}</li>"
        f"<li>party_fingerprint={_e(fingerprints.get('party'))}</li>"
        f"<li>model_profile_fingerprint={_e(fingerprints.get('model_profile'))}</li>"
        "</ul>"
        "</details>"
    )


def _markdown_details(selection_markdown: str) -> str:
    return (
        '<details class="panel metadata">'
        "<summary>Selection markdown source (escaped text)</summary>"
        f"<pre>{_e(selection_markdown)}</pre>"
        "</details>"
    )


def _summary_card(label: str, value: str, *, tone: str = "") -> str:
    tone_class = f" {tone}" if tone else ""
    return (
        f'<article class="summary-card{tone_class}">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value or 'unknown')}</strong>"
        "</article>"
    )


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Selection preview JSON must be an object.")
    return payload


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _bool_label(value: Any) -> str:
    return "true" if bool(value) else "false"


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
            "mode": "artifact_only_selection_preview",
        },
    )


_CSS = """
:root {
  color-scheme: light;
  --paper: #f5eddc;
  --ink: #211b16;
  --muted: #74675d;
  --panel: rgba(255, 252, 244, 0.92);
  --line: #d7c39f;
  --accent: #73451f;
  --blue: #24566f;
  --ok: #2f6b45;
  --danger: #8a2732;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 10% 0%, rgba(116, 69, 31, 0.24), transparent 30rem),
    radial-gradient(circle at 90% 10%, rgba(36, 86, 111, 0.16), transparent 28rem),
    linear-gradient(135deg, #f8f0dc 0%, #e9dcc3 52%, #d7c29c 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell {
  width: min(1180px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 32px 0 48px;
}
.hero,
.panel,
.summary-card,
.investigator-card {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 16px 42px rgba(64, 43, 24, 0.13);
}
.hero {
  padding: 28px;
  border-radius: 30px;
}
.eyebrow {
  margin: 0 0 10px;
  color: var(--muted);
  font: 700 0.78rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}
h1 {
  margin: 0;
  font-size: clamp(2rem, 5.6vw, 4.4rem);
  line-height: 0.95;
}
.status {
  max-width: 820px;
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
.summary-card {
  min-width: 0;
  padding: 16px;
  border-radius: 20px;
}
.summary-card span,
.mini-grid span {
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
}
.summary-card.ok strong {
  color: var(--ok);
}
.panel {
  margin-top: 18px;
  padding: 22px;
  border-radius: 24px;
}
.panel h2 {
  margin: 0 0 14px;
}
.premise {
  max-width: 850px;
  font-size: 1.08rem;
  line-height: 1.75;
}
.mini-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.mini-grid p {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  padding: 12px;
  border-radius: 16px;
  background: rgba(96, 65, 35, 0.08);
}
.investigator-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.investigator-card {
  min-width: 0;
  padding: 18px;
  border-radius: 22px;
}
.investigator-card h3 {
  margin: 0;
  font-size: 1.35rem;
}
.actor-id {
  margin: 4px 0 14px;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0;
}
.chips span {
  border-radius: 999px;
  padding: 4px 10px;
  color: white;
  background: var(--blue);
  font: 700 0.78rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
.safety.ok {
  border-color: rgba(47, 107, 69, 0.35);
}
.safety.danger {
  border-color: rgba(138, 39, 50, 0.45);
}
details summary {
  cursor: pointer;
  font-weight: 700;
}
.keeper-only {
  border-color: rgba(115, 69, 31, 0.45);
}
.metadata,
.private-meta {
  overflow-wrap: anywhere;
}
pre {
  overflow: auto;
  max-width: 100%;
  padding: 12px;
  border-radius: 14px;
  background: rgba(69, 46, 24, 0.08);
}
li,
p {
  overflow-wrap: anywhere;
}
@media (max-width: 860px) {
  .summary-grid,
  .mini-grid,
  .investigator-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 580px) {
  .summary-grid,
  .mini-grid,
  .investigator-grid {
    grid-template-columns: 1fr;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main())
