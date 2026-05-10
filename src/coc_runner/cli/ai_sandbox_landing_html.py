from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO


JsonObject = dict[str, Any]


@dataclass(frozen=True)
class LandingArtifact:
    key: str
    label: str
    path: str
    description: str
    next_action: str
    exists: bool


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only local landing artifact renderer for AI sandbox preview "
            "outputs. This command renders file/path status only and does not read "
            "DB state, create canonical actors, call runtime backends, approve, or "
            "run turn automation."
        )
    )
    parser.add_argument("--selection-html")
    parser.add_argument("--selection-smoke")
    parser.add_argument("--battle-report-html")
    parser.add_argument("--battle-report-smoke")
    parser.add_argument("--runbook")
    parser.add_argument("--output", required=True)
    parser.add_argument("--title")
    return parser


def run_ai_sandbox_landing_html(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    artifacts = build_landing_artifacts(
        selection_html=args.selection_html,
        selection_smoke=args.selection_smoke,
        battle_report_html=args.battle_report_html,
        battle_report_smoke=args.battle_report_smoke,
        runbook=args.runbook,
    )
    html_text = render_landing_html(artifacts, title=args.title)
    output_path = Path(args.output)
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html_text, encoding="utf-8")
    except OSError as exc:
        _write_json(
            errors,
            {
                "ok": False,
                "code": "sandbox_landing_html_write_failed",
                "message": str(exc),
                "field": "output",
                "mode": "artifact_only_ai_sandbox_landing",
            },
        )
        return 2

    _write_json(
        output,
        {
            "ok": True,
            "mode": "artifact_only_ai_sandbox_landing",
            "output_path": str(output_path),
            "available_count": sum(1 for artifact in artifacts if artifact.exists),
            "missing_count": sum(1 for artifact in artifacts if not artifact.exists),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_landing_html(argv)


def build_landing_artifacts(
    *,
    selection_html: str | None = None,
    selection_smoke: str | None = None,
    battle_report_html: str | None = None,
    battle_report_smoke: str | None = None,
    runbook: str | None = None,
) -> tuple[LandingArtifact, ...]:
    return (
        _artifact(
            key="selection_html",
            label="Selection HTML",
            path=selection_html,
            description="选择团本 / 生成队伍 / 预览调查员的本地 HTML artifact。",
            next_action="Open the local artifact in a browser for selection review.",
        ),
        _artifact(
            key="selection_smoke",
            label="Selection Visual Smoke",
            path=selection_smoke,
            description="Selection HTML 的 1280x720 视觉 smoke 报告。",
            next_action="Review screenshot metadata and forbidden marker checks.",
        ),
        _artifact(
            key="battle_report_html",
            label="Battle Report HTML",
            path=battle_report_html,
            description="single-round dry-run battle report / 观战页 HTML artifact。",
            next_action="Open the local artifact to inspect dry-run battle report cards.",
        ),
        _artifact(
            key="battle_report_smoke",
            label="Battle Report Visual Smoke",
            path=battle_report_smoke,
            description="Battle report HTML 的 1280x720 视觉 smoke 报告。",
            next_action="Review screenshot metadata and safety scan results.",
        ),
        _artifact(
            key="runbook",
            label="Runbook",
            path=runbook,
            description="从 selection preview 到 battle report visual smoke 的内部命令链。",
            next_action="Follow this document when reproducing the internal flow.",
        ),
    )


def render_landing_html(
    artifacts: Sequence[LandingArtifact],
    *,
    title: str | None = None,
) -> str:
    report_title = title or "AI Sandbox Landing · Internal Preview"
    selection_cards = tuple(
        artifact for artifact in artifacts if artifact.key.startswith("selection")
    )
    battle_cards = tuple(
        artifact
        for artifact in artifacts
        if artifact.key.startswith("battle_report") or artifact.key == "runbook"
    )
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
        '<p class="eyebrow">内部开发者预览 · AI Sandbox Landing · Not production UI</p>',
        f"<h1>{_e(report_title)}</h1>",
        (
            '<p class="status">'
            "本页是 artifact-only landing page，用来汇总当前 internal sandbox preview pipeline。"
            "不是 production UI，不会 auto approve，未写入权威状态。"
            "</p>"
        ),
        "</section>",
        '<section class="safety-grid" aria-label="Safety boundary cards">',
        _status_card("Internal developer mode", "内部开发者预览", "ok"),
        _status_card("Not production UI", "不是 production UI", "warn"),
        _status_card("Production agent=local disabled", "local agent remains disabled", "ok"),
        _status_card("No auto approve", "不会 auto approve", "ok"),
        _status_card("No authoritative mutation", "未写入权威状态", "ok"),
        _status_card(
            "Artifact-only actors not canonical",
            "artifact-only actors, not canonical actors",
            "ok",
        ),
        "</section>",
        '<section class="flow-grid">',
        '<div class="flow-column">',
        "<h2>Selection Preview</h2>",
        *(_artifact_cards(selection_cards)),
        "</div>",
        '<div class="flow-column">',
        "<h2>Live Preview / Battle Report</h2>",
        *(_artifact_cards(battle_cards)),
        "</div>",
        "</section>",
        _future_section(),
        _diagnostics_details(artifacts),
        "</main>",
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(parts)


def _artifact_cards(artifacts: Sequence[LandingArtifact]) -> list[str]:
    return [_artifact_card(artifact) for artifact in artifacts]


def _artifact_card(artifact: LandingArtifact) -> str:
    status_class = "available" if artifact.exists else "missing"
    status_label = "available" if artifact.exists else "not generated yet"
    path_text = artifact.path or "not configured yet"
    return (
        f'<article class="flow-card {status_class}">'
        '<div class="card-topline">'
        f"<h3>{_e(artifact.label)}</h3>"
        f'<span class="pill">{_e(status_label)}</span>'
        "</div>"
        f"<p>{_e(artifact.description)}</p>"
        f'<p class="path">{_e(path_text)}</p>'
        f'<p class="next-action">{_e(artifact.next_action)}</p>'
        "</article>"
    )


def _future_section() -> str:
    future_cards = (
        (
            "Multi-round Shadow Preview",
            "future / disabled",
            "需要后续 shadow preview contract 与硬性轮数上限；当前不启动多轮 runner。",
        ),
        (
            "Review-gated Progression",
            "future / disabled",
            "未来只允许 human review 后进入 authoritative path；当前不会 enqueue 或 approve。",
        ),
        (
            "Production Auto-run",
            "absent / forbidden now",
            "当前不渲染生产自动跑团入口，不做 authoritative campaign runner。",
        ),
    )
    cards = [
        (
            '<article class="future-card">'
            f"<h3>{_e(title)}</h3>"
            f'<span class="pill disabled">{_e(state)}</span>'
            f"<p>{_e(body)}</p>"
            "</article>"
        )
        for title, state, body in future_cards
    ]
    return (
        '<section class="panel future">'
        "<h2>Future / Disabled</h2>"
        '<div class="future-grid">'
        + "".join(cards)
        + "</div>"
        "</section>"
    )


def _diagnostics_details(artifacts: Sequence[LandingArtifact]) -> str:
    rows = "".join(
        "<li>"
        f"{_e(artifact.label)}"
        f" · exists={_e(str(artifact.exists).lower())}"
        f" · path={_e(artifact.path or 'not configured yet')}"
        "</li>"
        for artifact in artifacts
    )
    return (
        '<details class="panel diagnostics">'
        "<summary>Diagnostics / artifact paths</summary>"
        "<p>此区块只显示路径状态；不读取 DB，不启动运行时，不展示 raw JSON dump。</p>"
        f"<ul>{rows}</ul>"
        "</details>"
    )


def _status_card(label: str, value: str, tone: str) -> str:
    return (
        f'<article class="status-card {tone}">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value)}</strong>"
        "</article>"
    )


def _artifact(
    *,
    key: str,
    label: str,
    path: str | None,
    description: str,
    next_action: str,
) -> LandingArtifact:
    exists = bool(path) and Path(path).exists()
    return LandingArtifact(
        key=key,
        label=label,
        path=path or "",
        description=description,
        next_action=next_action,
        exists=exists,
    )


def _e(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


_CSS = """
:root {
  color-scheme: light;
  --ink: #1f1c18;
  --muted: #74695f;
  --paper: #f6efe2;
  --panel: rgba(255, 252, 244, 0.92);
  --line: #d5c1a1;
  --ok: #2e6b49;
  --warn: #8a5a1c;
  --danger: #8a2732;
  --blue: #254e68;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 12% 5%, rgba(138, 90, 28, 0.22), transparent 30rem),
    radial-gradient(circle at 92% 12%, rgba(37, 78, 104, 0.17), transparent 28rem),
    linear-gradient(135deg, #faf2df 0%, #eadbc0 52%, #d4bd98 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell {
  width: min(1180px, calc(100vw - 32px));
  margin: 0 auto;
  padding: 32px 0 48px;
}
.hero,
.status-card,
.flow-card,
.panel,
.future-card {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 18px 48px rgba(58, 40, 22, 0.13);
}
.hero {
  border-radius: 30px;
  padding: 30px;
}
.eyebrow {
  margin: 0 0 10px;
  color: var(--muted);
  font: 700 0.78rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.15em;
  text-transform: uppercase;
}
h1 {
  margin: 0;
  font-size: clamp(2.2rem, 5.8vw, 4.6rem);
  line-height: 0.95;
}
.status {
  max-width: 840px;
  margin: 18px 0 0;
  color: var(--muted);
  font-size: 1.06rem;
  line-height: 1.7;
}
.safety-grid,
.flow-grid,
.future-grid {
  display: grid;
  gap: 14px;
}
.safety-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 18px 0;
}
.flow-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
}
.flow-column {
  min-width: 0;
}
.flow-column h2,
.panel h2 {
  margin: 0 0 14px;
}
.status-card,
.flow-card,
.future-card,
.panel {
  min-width: 0;
  border-radius: 22px;
  padding: 18px;
}
.status-card span {
  display: block;
  color: var(--muted);
  font: 700 0.74rem/1.3 "Noto Sans SC", "Microsoft YaHei", sans-serif;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.status-card strong {
  display: block;
  margin-top: 8px;
  overflow-wrap: anywhere;
}
.status-card.ok strong {
  color: var(--ok);
}
.status-card.warn strong {
  color: var(--warn);
}
.flow-card {
  margin-bottom: 14px;
}
.flow-card.available {
  border-color: rgba(46, 107, 73, 0.42);
}
.flow-card.missing {
  border-color: rgba(138, 90, 28, 0.42);
}
.card-topline {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.card-topline h3,
.future-card h3 {
  margin: 0;
  font-size: 1.16rem;
}
.pill {
  flex: 0 0 auto;
  border-radius: 999px;
  padding: 4px 9px;
  color: white;
  background: var(--ok);
  font: 700 0.72rem/1.2 "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
.missing .pill,
.pill.disabled {
  background: var(--warn);
}
.path {
  padding: 10px;
  border-radius: 14px;
  color: var(--blue);
  background: rgba(37, 78, 104, 0.08);
  font-family: "Cascadia Mono", "Consolas", monospace;
  font-size: 0.86rem;
  overflow-wrap: anywhere;
}
.next-action {
  color: var(--muted);
}
.panel {
  margin-top: 18px;
}
.future-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.future-card {
  box-shadow: none;
}
details summary {
  cursor: pointer;
  font-weight: 700;
}
li,
p {
  overflow-wrap: anywhere;
}
@media (max-width: 860px) {
  .safety-grid,
  .flow-grid,
  .future-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 620px) {
  .safety-grid,
  .flow-grid,
  .future-grid {
    grid-template-columns: 1fr;
  }
}
"""


if __name__ == "__main__":
    raise SystemExit(main())
