from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserGroup,
    AiSandboxArtifactBrowserItem,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserViewModel,
)
from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.application.ai_sandbox_display_locale import display_locale_payload
from coc_runner.application.ai_sandbox_m0_demo_command_manifest import (
    AiSandboxM0DemoCommandEntry,
    build_generated_full_auto_m0_demo_command_manifest,
)


JsonObject = dict[str, Any]

REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "non_authoritative_ack": "--non-authoritative-ack",
    "no_db_write": "--no-db-write",
    "no_provider": "--no-provider",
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
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "production UI route enabled",
    "real provider started",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only static HTML mock renderer for the AI sandbox internal shell. "
            "This command uses in-memory static fixtures only; it does not implement routes, "
            "read artifact directories, write DB state, call providers, enqueue review, run "
            "table automation, update behavior memory, or mutate canonical state."
        )
    )
    parser.add_argument("--sample", required=True, choices=("artifact-browser",))
    parser.add_argument("--output", required=True, help="Static HTML output path.")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_internal_shell_static_mock(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    missing_ack = _missing_required_ack(args)
    if missing_ack:
        _write_error(
            errors,
            "internal_shell_static_mock_missing_ack",
            f"Missing required boundary acknowledgement: {missing_ack}",
            missing_ack,
        )
        return 2

    output_path = Path(args.output)
    unsafe_output_path = _validate_output_path(output_path)
    if unsafe_output_path is not None:
        _write_error(errors, "internal_shell_static_mock_invalid_output", unsafe_output_path, "output")
        return 2

    view = build_sample_artifact_browser_view_model()
    validation = AiSandboxArtifactBrowserPolicy().validate_view_model(view)
    if not validation.is_valid:
        _write_error(
            errors,
            "internal_shell_static_mock_fixture_invalid",
            "Static artifact browser fixture view model failed validation.",
            "view_model",
        )
        return 2

    unsafe_fixture = _scan_view_model(view)
    if unsafe_fixture is not None:
        _write_error(errors, "internal_shell_static_mock_fixture_unsafe", unsafe_fixture, "view_model")
        return 2

    html_text = render_internal_shell_static_mock_html(view)
    unsafe_html = _scan_forbidden_text(html_text)
    if unsafe_html is not None:
        _write_error(errors, "internal_shell_static_mock_html_unsafe", unsafe_html, "html")
        return 2

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "output_path": str(output_path),
            "sample": args.sample,
            "item_count": len(view.items),
            "group_count": len(view.groups),
            "view_fingerprint": view.view_fingerprint,
            "artifact_only": True,
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "db_written": False,
            "review_enqueued": False,
            "behavior_memory_updated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_internal_shell_static_mock(argv)


def render_internal_shell_static_mock_html(view: AiSandboxArtifactBrowserViewModel) -> str:
    groups_by_id = {group.group_id: group for group in view.groups}
    rendered_groups = "\n".join(_render_group(group, view.items) for group in groups_by_id.values())
    artifact_kind_labels = ", ".join(
        sorted({item.artifact_kind.value for item in view.items if item.artifact_kind})
    )
    source_mode_labels = ", ".join(
        sorted({item.source_mode.value for item in view.items if item.source_mode})
    )
    diagnostics = {
        "forbidden marker count": sum(item.forbidden_marker_count for item in view.items),
        "misleading wording count": sum(item.misleading_wording_count for item in view.items),
        "source visual smoke result": "source check only",
        "screenshot status": "not generated in Phase 21D",
        "artifact fingerprint": view.view_fingerprint,
    }
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>AI 沙盒 / AI Sandbox Internal Shell Mock</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        '<main class="shell">',
        '<section class="hero">',
        '<p class="eyebrow">Internal shell mock · AI 沙盒 · Sandbox only · Artifacts only</p>',
        "<h1>AI 沙盒 / AI Sandbox</h1>",
        "<p class=\"hero-copy\">Internal shell mock for artifact-driven sandbox surfaces. "
        "Not authoritative. No canonical mutation.</p>",
        "<p class=\"hero-copy\">这是一个本地开发用预览，不会写入正式跑团状态。"
        "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。</p>",
        '<div class="badge-row">',
        _badge("沙盒限定"),
        _badge("仅 artifact 输出"),
        _badge("非权威状态"),
        _badge("Sandbox only"),
        _badge("Artifacts only"),
        _badge("Not authoritative"),
        _badge("No canonical mutation"),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Safety Boundary Cards</h2>",
        '<div class="cards">',
        _card("No DB write", "Static mock only"),
        _card("No provider required", "Uses static fixture data"),
        _card("No review enqueue", "Preview surface only"),
        _card("No auto approve", "Requires operator review"),
        _card("No table-loop", "No autonomous loop"),
        _card("No behavior memory update", "Evidence does not condition future behavior"),
        _card("Requires human review", "Handoff remains evidence/ref only"),
        "</div>",
        "</section>",
        '<section class="panel">',
        "<h2>Available Sandbox Modes</h2>",
        "<ul>",
        _li("Fake full-auto sandbox"),
        _li("Provider-backed one-round mocked"),
        _li("Provider real-mode fake-server evidence"),
        _li("Manual provider smoke optional/skipped"),
        _li("Review handoff preview"),
        _li("Replay/export package"),
        _li("Visual smoke reports"),
        "</ul>",
        "</section>",
        _render_m0_demo_card(),
        '<section class="panel">',
        "<h2>Artifact Browser</h2>",
        f"<p>source modes: {_e(source_mode_labels)}</p>",
        f"<p>artifact kind names: {_e(artifact_kind_labels)}</p>",
        rendered_groups,
        "</section>",
        '<section class="panel placeholder">',
        "<h2>Run Launcher Placeholder</h2>",
        "<p>fake full-auto sample launcher placeholder; players 2-4; rounds 1-5; "
        "scripted stops; provider-backed launcher disabled until explicit preflight.</p>",
        "</section>",
        '<section class="panel placeholder">',
        "<h2>Run History / Replay Placeholder</h2>",
        "<p>run history entries, pause/resume checkpoints, replay/export refs, "
        "no canonical session snapshot.</p>",
        "</section>",
        '<section class="panel placeholder">',
        "<h2>Observer Report Viewer Placeholder</h2>",
        "<p>timeline events, memory entries, proposed consequences, observer summary.</p>",
        "</section>",
        '<section class="panel placeholder">',
        "<h2>Review Handoff Viewer Placeholder</h2>",
        "<p>review-ready evidence/ref only; not DraftAction; not ReviewedAction; "
        "not authoritative; no review enqueue; explicit future user action required.</p>",
        "</section>",
        '<section class="panel diagnostics">',
        "<h2>Diagnostics / Safety Scan Panel</h2>",
        '<dl class="summary-list">',
        *(_row(label, value) for label, value in diagnostics.items()),
        "</dl>",
        "</section>",
        "</main>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts)


def _render_m0_demo_card() -> str:
    command_manifest = build_generated_full_auto_m0_demo_command_manifest()
    locale_metadata = display_locale_payload()
    return "\n".join(
        (
            '<section class="panel m0-demo-card">',
            "<h2>全自动 M0 塞博斗蛐蛐 Demo / Generated Full-Auto M0 Demo</h2>",
            "<p>塞博斗蛐蛐预览 / Mock-provider cyber-cricket preview</p>",
            '<p class="group-badge">Ready</p>',
            '<div class="cards">',
            _card("Sandbox only", "Static demo card; no production route."),
            _card("Mock provider only", "No real provider call is made."),
            _card("Artifact-only", "Index and manifest are path labels only."),
            _card("Not authoritative", "Requires human review for handoff."),
            "</div>",
            "<ul>",
            _li("AI 沙盒"),
            _li("自动生成剧本"),
            _li("Generated scenario: yes"),
            _li("自动生成调查员队伍"),
            _li("Generated party: yes"),
            _li("AI KP + AI PL multi-round run: yes"),
            _li("逐轮时间线"),
            _li("观察者摘要"),
            _li("HTML report: yes"),
            _li("Visual smoke: yes"),
            _li("Index / manifest: yes"),
            _li("全自动 M0 塞博斗蛐蛐 Demo"),
            _li("塞博斗蛐蛐预览"),
            _li("Replay / Observer Viewer: yes"),
            _li("回放 / 观察者视图"),
            _li("CoC rule cue summary: yes"),
            _li("CoC 规则提示"),
            _li("Clue progression: yes"),
            _li("线索推进"),
            _li("Variant Gallery: yes"),
            _li("变体画廊"),
            _li("Seeded variant gallery: yes"),
            _li("fog-hotel"),
            _li("locked-museum"),
            _li("midnight-train"),
            _li("Cyber-cricket variant gallery"),
            _li("Scenario premise comparison"),
            _li("Replay viewer links"),
            _li("Telemetry diagnostic gallery"),
            _li("塞博斗蛐蛐可看性诊断"),
            _li("Cyber-cricket telemetry diagnostic gallery"),
            _li("viewer_readiness_score"),
            _li("run_quality_label"),
            _li("demo-ready"),
            _li("needs-more-clues"),
            _li("stopped-for-adjudication"),
            _li("needs-more-player-action"),
            _li("需要更多线索"),
            _li("需要 Keeper 裁定"),
            _li("需要更多玩家行动"),
            _li("Real-provider manual smoke templates"),
            _li("手动 smoke 命令模板"),
            _li("Locale-aware command templates"),
            _li("--display-locale zh-CN"),
            _li("Real-provider readiness"),
            _li("真实 provider 就绪状态"),
            _li(command_manifest.real_provider_readiness.readiness_status),
            _li("OpenAI-compatible"),
            _li("Ollama generate"),
            _li("llama.cpp completion"),
            _li("Requires operator-verified endpoint"),
            _li("Raw provider body never persisted"),
            _li("沙盒限定"),
            _li("仅 artifact 输出"),
            _li("非权威状态"),
            _li("不写 DB"),
            _li("不调用真实 provider"),
            _li("不入队 review"),
            _li("不修改 canonical state"),
            _li("不调用 table-loop"),
            _li("交接前需要人工审阅"),
            _li("真实 provider smoke 只有在 operator 明确提供 localhost endpoint 和全部 ack 后才允许执行。"),
            _li(f"display_locale={locale_metadata['display_locale']}"),
            _li(f"language_preference={locale_metadata['language_preference']}"),
            _li(f"localized_copy_profile={locale_metadata['localized_copy_profile']}"),
            _li("mock_provider"),
            _li("not_authoritative"),
            _li("canonical_state_mutated=false"),
            _li("provider_preset"),
            _li("variant_fingerprint"),
            "</ul>",
            "<h3>Paths</h3>",
            "<ul>",
            _li(r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html"),
            _li(r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-manifest.json"),
            _li(r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.html"),
            _li(r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.md"),
            _li(r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer-smoke.json"),
            _li(
                r"Variant gallery index: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-index.html"
            ),
            _li(
                r"Variant gallery manifest: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-manifest.json"
            ),
            _li(
                r"Variant gallery visual smoke: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-smoke.json"
            ),
            _li(
                r"Telemetry diagnostic gallery: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.html"
            ),
            _li(
                r"Telemetry diagnostic gallery JSON: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.json"
            ),
            _li(
                r"Telemetry diagnostic gallery smoke: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery-smoke.json"
            ),
            "</ul>",
            "<h3>Commands</h3>",
            "<ul>",
            _li(r"coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher"),
            _li(r"scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py"),
            _li(r"scripts\build_generated_full_auto_variant_gallery.py"),
            _li(r"scripts\visual_smoke_generated_full_auto_variant_gallery.py"),
            _li(r"scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py"),
            _li(r"--display-locale zh-CN"),
            _li(r"http://127.0.0.1:<PORT>/<ENDPOINT>"),
            _li("Open telemetry diagnostic gallery path"),
            _li("Copy OpenAI-compatible manual smoke command"),
            _li("Copy Ollama generate manual smoke command"),
            _li("Copy llama.cpp completion manual smoke command"),
            "</ul>",
            "<h3>真实 provider 就绪状态 / Real-provider readiness</h3>",
            _render_real_provider_readiness(command_manifest.real_provider_readiness.to_payload()),
            "<h3>Command-copy actions</h3>",
            "<ul>",
            *(_command_copy_li(entry) for entry in command_manifest.entries),
            "</ul>",
            "<h3>Disabled actions</h3>",
            "<ul>",
            _li("Open local file: Open generated-full-auto-m0-demo-index.html disabled / future-gated"),
            _li("Run real provider: disabled / requires explicit endpoint"),
            _li("Enqueue review: disabled"),
            _li("Apply canonical mutation: disabled"),
            "</ul>",
            "<h3>Boundary</h3>",
            "<ul>",
            _li("No DB write"),
            _li("No real provider"),
            _li("No review enqueue"),
            _li("No canonical mutation"),
            _li("No table-loop"),
            _li("Requires human review for handoff"),
            "</ul>",
            "</section>",
        )
    )


def _render_real_provider_readiness(readiness: Mapping[str, Any]) -> str:
    missing = tuple(str(item) for item in readiness.get("missing_requirements", ()))
    presets = tuple(str(item) for item in readiness.get("available_provider_presets", ()))
    no_go = tuple(str(item) for item in readiness.get("no_go", ()))
    return "\n".join(
        (
            "<ul>",
            _li(f"status: {readiness.get('readiness_status', '')}"),
            _li(f"ready_to_run={str(readiness.get('ready_to_run', False)).lower()}"),
            _li(f"provider_called={str(readiness.get('provider_called', False)).lower()}"),
            _li(f"exec_bound={str(readiness.get('exec_bound', False)).lower()}"),
            _li(
                "mutation_callback_bound="
                f"{str(readiness.get('mutation_callback_bound', False)).lower()}"
            ),
            *(_li(item) for item in missing),
            *(_li(item) for item in presets),
            _li(f"players={readiness.get('suggested_players', '')}"),
            _li(f"max_rounds={readiness.get('suggested_max_rounds', '')}"),
            *(_li(item) for item in no_go),
            "</ul>",
        )
    )


def _command_copy_li(entry: AiSandboxM0DemoCommandEntry) -> str:
    flags = "; ".join(
        (
            "copy_only=true",
            "exec_bound=false",
            "mutation_callback_bound=false",
            "Requires operator action",
            "No process manager",
            "No auto-start model",
            "No retry",
            "Raw provider body never persisted",
            "No DB write",
            "No review enqueue",
            "No canonical mutation",
            "No table-loop",
        )
    )
    return (
        f"<li><strong>{_e(entry.label)}</strong>: {_e(entry.description)} "
        f"<span>{_e(flags)}</span> <code>{_e(entry.command_text)}</code></li>"
    )


def _render_group(
    group: AiSandboxArtifactBrowserGroup,
    items: Sequence[AiSandboxArtifactBrowserItem],
) -> str:
    group_items = [item for item in items if item.item_id in set(group.item_ids)]
    rows = "\n".join(_render_item_row(item) for item in group_items)
    return "\n".join(
        (
            '<section class="artifact-group">',
            f"<h3>{_e(group.label)}</h3>",
            f'<p class="group-badge">{_e(group.badge_copy)}</p>',
            '<div class="table-wrap">',
            "<table>",
            "<thead>",
            "<tr>",
            "<th>display name</th>",
            "<th>source mode</th>",
            "<th>artifact kind</th>",
            "<th>safety status</th>",
            "<th>run id</th>",
            "<th>path fingerprint</th>",
            "<th>content fingerprint</th>",
            "<th>boundary flags</th>",
            "</tr>",
            "</thead>",
            "<tbody>",
            rows,
            "</tbody>",
            "</table>",
            "</div>",
            "</section>",
        )
    )


def _render_item_row(item: AiSandboxArtifactBrowserItem) -> str:
    boundary_flags = "; ".join(
        (
            "not authoritative",
            "no canonical mutation",
            "no DB write",
            "no review enqueue",
            "no table-loop",
            "no behavior memory update",
        )
    )
    return "\n".join(
        (
            "<tr>",
            f"<td>{_e(item.display_name)}</td>",
            f"<td>{_e(item.source_mode.value if item.source_mode else '')}</td>",
            f"<td>{_e(item.artifact_kind.value if item.artifact_kind else '')}</td>",
            f"<td>{_e(item.safety_status.value if item.safety_status else '')}</td>",
            f"<td>{_e(item.run_id or '')}</td>",
            f"<td>{_e(item.path_fingerprint)}</td>",
            f"<td>{_e(item.content_fingerprint or '')}</td>",
            f"<td>{_e(boundary_flags)}</td>",
            "</tr>",
        )
    )


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_output_path(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
        return "Output path traversal is forbidden."
    if _scan_forbidden_text(str(path)) is not None:
        return "Output path contains forbidden sandbox marker text."
    return None


def _scan_view_model(view: AiSandboxArtifactBrowserViewModel) -> str | None:
    text_parts: list[str] = [
        view.view_id,
        view.view_fingerprint,
        " ".join(view.boundary_copy),
        _metadata_text(view.metadata or {}),
        _metadata_text(view.filters.metadata or {}),
    ]
    for group in view.groups:
        text_parts.extend(
            (
                group.group_id,
                group.label,
                group.badge_copy,
                _metadata_text(group.metadata or {}),
            )
        )
    for item in view.items:
        text_parts.extend(
            (
                item.item_id,
                item.artifact_id,
                item.display_name,
                item.path_label,
                item.path_fingerprint,
                item.content_fingerprint or "",
                item.run_id or "",
                item.scenario_id or "",
                item.party_id or "",
                item.source_manifest_id or "",
                item.related_report_id or "",
                item.related_replay_package_id or "",
                item.related_handoff_package_id or "",
                _metadata_text(item.metadata or {}),
            )
        )
    return _scan_forbidden_text("\n".join(text_parts))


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
        "Not authoritative": "negative authoritative",
        "No canonical mutation": "canonical not mutated",
        "No review enqueue": "negative review flow",
        "No table-loop": "negative table automation",
        "No behavior memory update": "behavior-memory-not-updated",
        "not DraftAction": "negative draft action",
        "not ReviewedAction": "negative reviewed action",
        "disabled until explicit preflight": "future gated preflight",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _metadata_text(metadata: Mapping[str, Any]) -> str:
    return " ".join(f"{key} {value}" for key, value in metadata.items())


def _css() -> str:
    return """
:root {
  color: #20211d;
  background: #f5efe0;
  font-family: Cambria, Georgia, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 14% 12%, rgba(215, 142, 80, 0.28), transparent 28rem),
    radial-gradient(circle at 82% 4%, rgba(64, 104, 92, 0.20), transparent 24rem),
    linear-gradient(135deg, #fbf3df 0%, #eadbc2 52%, #cfb38c 100%);
}
.shell {
  max-width: 1240px;
  margin: 0 auto;
  padding: 42px 24px 72px;
}
.hero, .panel {
  background: rgba(255, 251, 241, 0.88);
  border: 1px solid rgba(66, 45, 31, 0.18);
  border-radius: 28px;
  box-shadow: 0 20px 56px rgba(56, 39, 27, 0.14);
}
.hero {
  padding: 38px;
  margin-bottom: 22px;
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.16em;
  color: #8d4b2e;
  font-size: 0.78rem;
}
h1, h2, h3 {
  color: #2a251f;
  margin: 0 0 12px;
}
h1 {
  font-size: clamp(2.7rem, 8vw, 6.6rem);
  line-height: 0.88;
}
.hero-copy {
  max-width: 760px;
  font-size: 1.1rem;
}
.badge-row, .cards {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.badge, .group-badge {
  display: inline-flex;
  border: 1px solid rgba(133, 70, 42, 0.28);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 244, 222, 0.72);
  color: #713f27;
  font-weight: 700;
}
.panel {
  padding: 24px;
  margin: 18px 0;
}
.cards article {
  flex: 1 1 190px;
  border: 1px solid rgba(66, 45, 31, 0.15);
  border-radius: 20px;
  padding: 16px;
  background: rgba(251, 246, 235, 0.9);
}
.artifact-group {
  margin-top: 24px;
  padding-top: 18px;
  border-top: 1px solid rgba(66, 45, 31, 0.16);
}
.table-wrap {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 12px;
  font-size: 0.88rem;
}
th, td {
  border-bottom: 1px solid rgba(66, 45, 31, 0.13);
  padding: 10px 8px;
  text-align: left;
  vertical-align: top;
}
th {
  color: #673b25;
  background: rgba(241, 225, 198, 0.62);
}
td {
  overflow-wrap: anywhere;
}
.summary-list {
  display: grid;
  grid-template-columns: minmax(180px, 280px) 1fr;
  gap: 8px 18px;
}
dt {
  font-weight: 700;
  color: #673b25;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
""".strip()


def _card(title: str, body: str) -> str:
    return f"<article><h3>{_e(title)}</h3><p>{_e(body)}</p></article>"


def _badge(text: str) -> str:
    return f'<span class="badge">{_e(text)}</span>'


def _li(text: str) -> str:
    return f"<li>{_e(text)}</li>"


def _row(label: str, value: Any) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _e(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _write_error(stream: TextIO, code: str, message: str, field: str | None = None) -> None:
    _write_json(stream, {"ok": False, "error": {"code": code, "message": message, "field": field}})


if __name__ == "__main__":
    raise SystemExit(main())
