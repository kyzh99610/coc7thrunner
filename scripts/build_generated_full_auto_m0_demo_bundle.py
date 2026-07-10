from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import sys
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    DEFAULT_GENERATED_SEED,
    DEFAULT_GENERATED_VARIANT,
    SUPPORTED_GENERATED_VARIANTS,
    generated_variant_fingerprint,
    is_safe_generated_seed,
)
from coc_runner.application.ai_sandbox_display_locale import (
    DEFAULT_DISPLAY_LOCALE,
    SUPPORTED_DISPLAY_LOCALES,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    run_ai_sandbox_generated_full_auto_replay_viewer,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
)
from scripts.visual_smoke_generated_full_auto_replay_viewer import (
    run_visual_smoke as run_replay_viewer_visual_smoke,
    strip_explicit_negative_safety_fields,
)
from scripts.visual_smoke_generated_provider_full_auto_report import (
    run_visual_smoke as run_report_visual_smoke,
)


REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "artifact_only_ack": "--artifact-only-ack",
    "generated_scenario_ack": "--generated-scenario-ack",
    "generated_party_ack": "--generated-party-ack",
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
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build a dev-only generated full-auto M0 demo bundle using mocked "
            "providers. It creates explicit local artifacts only and does not "
            "call real providers, write DB state, enqueue review, mutate "
            "canonical state, start services, or change routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, required=True)
    parser.add_argument("--max-rounds", type=int, required=True)
    parser.add_argument("--variant", default=DEFAULT_GENERATED_VARIANT)
    parser.add_argument("--seed", default=DEFAULT_GENERATED_SEED)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--mock-provider", action="store_true")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--generated-scenario-ack", action="store_true")
    parser.add_argument("--generated-party-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-real-provider", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--skip-screenshot", action="store_true")
    parser.add_argument("--real-provider", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--base-url", help=argparse.SUPPRESS)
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
        _write_json(
            err,
            {
                "ok": False,
                "error": {
                    "code": "generated_full_auto_m0_demo_bundle_invalid_args",
                    "message": invalid[0],
                    "field": invalid[1],
                },
            },
        )
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _bundle_paths(output_dir, int(args.width), int(args.height))

    preview_stdout = io.StringIO()
    preview_stderr = io.StringIO()
    preview_code = run_ai_sandbox_generated_provider_full_auto_preview(
        [
            "--sample",
            "generated-fog-hotel-full-auto",
            "--display-locale",
            str(args.display_locale),
            "--players",
            str(args.players),
            "--max-rounds",
            str(args.max_rounds),
            "--variant",
            str(args.variant),
            "--seed",
            str(args.seed),
            "--output-dir",
            str(output_dir),
            "--mock-provider",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=preview_stdout,
        stderr=preview_stderr,
    )
    if preview_code != 0:
        _write_json(out, _failure_payload("preview_failed", preview_stderr.getvalue()))
        return 2

    report_stdout = io.StringIO()
    report_stderr = io.StringIO()
    report_code = run_ai_sandbox_generated_provider_full_auto_report_html(
        [
            "--run-json",
            str(paths["run_json"]),
            "--preview-md",
            str(paths["preview_md"]),
            "--summary-md",
            str(paths["summary_md"]),
            "--output",
            str(paths["report_html"]),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--mock-provider-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=report_stdout,
        stderr=report_stderr,
    )
    if report_code != 0:
        _write_json(out, _failure_payload("report_failed", report_stderr.getvalue()))
        return 2

    smoke_payload = run_report_visual_smoke(
        html_path=paths["report_html"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=bool(args.skip_screenshot),
    )

    replay_stdout = io.StringIO()
    replay_stderr = io.StringIO()
    replay_code = run_ai_sandbox_generated_full_auto_replay_viewer(
        [
            "--run-json",
            str(paths["run_json"]),
            "--preview-md",
            str(paths["preview_md"]),
            "--summary-md",
            str(paths["summary_md"]),
            "--output-html",
            str(paths["replay_html"]),
            "--output-md",
            str(paths["replay_md"]),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=replay_stdout,
        stderr=replay_stderr,
    )
    if replay_code != 0:
        _write_json(out, _failure_payload("replay_viewer_failed", replay_stderr.getvalue()))
        return 2

    replay_smoke_payload = run_replay_viewer_visual_smoke(
        html_path=paths["replay_html"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=bool(args.skip_screenshot),
    )

    run_payload = json.loads(paths["run_json"].read_text(encoding="utf-8"))
    index_html = render_index_html(run_payload=run_payload, paths=paths)
    paths["index_html"].write_text(index_html, encoding="utf-8")
    paths["index_md"].write_text(render_index_markdown(run_payload=run_payload, paths=paths), encoding="utf-8")

    unsafe_index = _scan_forbidden_text(index_html)
    if unsafe_index is not None:
        _write_json(out, _failure_payload("index_unsafe", unsafe_index))
        return 2

    manifest = build_manifest(
        output_dir=output_dir,
        paths=paths,
        run_payload=run_payload,
        smoke_payload=smoke_payload,
        replay_smoke_payload=replay_smoke_payload,
        screenshot_skipped=bool(args.skip_screenshot),
    )
    paths["manifest"].write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )

    unsafe_bundle = _scan_generated_text_artifacts(paths)
    if unsafe_bundle is not None:
        _write_json(out, _failure_payload("bundle_unsafe", unsafe_bundle))
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "demo_id": manifest["demo_id"],
            "display_locale": manifest["display_locale"],
            "language_preference": manifest["language_preference"],
            "localized_copy_profile": manifest["localized_copy_profile"],
            "variant": manifest["variant"],
            "seed": manifest["seed"],
            "variant_fingerprint": manifest["variant_fingerprint"],
            "manifest_path": str(paths["manifest"]),
            "index_html_path": str(paths["index_html"]),
            "index_md_path": str(paths["index_md"]),
            "run_json_path": str(paths["run_json"]),
            "report_html_path": str(paths["report_html"]),
            "replay_viewer_html_path": str(paths["replay_html"]),
            "replay_viewer_markdown_path": str(paths["replay_md"]),
            "visual_smoke_success": manifest["visual_smoke_success"],
            "replay_viewer_generated": manifest["replay_viewer_generated"],
            "replay_viewer_visual_smoke_success": manifest[
                "replay_viewer_visual_smoke_success"
            ],
            "screenshot_skipped": manifest["screenshot_skipped"],
            "screenshot_captured": manifest["screenshot_captured"],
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


def _validate_args(args: argparse.Namespace) -> tuple[str, str] | None:
    if args.real_provider or args.base_url:
        return ("Real-provider flags are forbidden for this M0 demo bundle.", "provider")
    if not args.mock_provider:
        return ("Missing required boundary acknowledgement: --mock-provider", "--mock-provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    if str(args.variant) not in SUPPORTED_GENERATED_VARIANTS:
        return ("--variant must be one of the supported generated presets.", "--variant")
    if not is_safe_generated_seed(str(args.seed)):
        return ("--seed must be a safe short token.", "--seed")
    display_locale_error = _validate_display_locale_arg(args)
    if display_locale_error is not None:
        return display_locale_error
    missing_ack = _missing_required_ack(args)
    if missing_ack is not None:
        return (f"Missing required boundary acknowledgement: {missing_ack}", missing_ack)
    output_error = _validate_output_dir(Path(args.output_dir))
    if output_error is not None:
        return (output_error, "--output-dir")
    return None


def _validate_display_locale_arg(args: argparse.Namespace) -> tuple[str, str] | None:
    try:
        validate_display_locale(str(args.display_locale))
    except ValueError:
        supported = ", ".join(SUPPORTED_DISPLAY_LOCALES)
        return (
            f"--display-locale must be one of: {supported}.",
            "--display-locale",
        )
    return None


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_output_dir(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
        return "Output path traversal is forbidden."
    return None


def _bundle_paths(output_dir: Path, width: int, height: int) -> dict[str, Path]:
    return {
        "run_json": output_dir / "generated-provider-full-auto-run.json",
        "preview_md": output_dir / "generated-provider-full-auto-preview.md",
        "summary_md": output_dir / "generated-provider-full-auto-run-summary.md",
        "report_html": output_dir / "generated-provider-full-auto-report.html",
        "smoke_json": output_dir / f"generated-provider-full-auto-report-{width}x{height}.json",
        "smoke_md": output_dir / "generated-provider-full-auto-report-visual-smoke.md",
        "smoke_png": output_dir / f"generated-provider-full-auto-report-{width}x{height}.png",
        "replay_html": output_dir / "generated-full-auto-replay-viewer.html",
        "replay_md": output_dir / "generated-full-auto-replay-viewer.md",
        "replay_smoke_json": output_dir / "generated-full-auto-replay-viewer-smoke.json",
        "replay_smoke_md": output_dir / "generated-full-auto-replay-viewer-smoke.md",
        "replay_smoke_png": output_dir / f"generated-full-auto-replay-viewer-{width}x{height}.png",
        "index_html": output_dir / "generated-full-auto-m0-demo-index.html",
        "index_md": output_dir / "generated-full-auto-m0-demo-index.md",
        "manifest": output_dir / "generated-full-auto-m0-demo-manifest.json",
    }


def render_index_html(*, run_payload: dict[str, Any], paths: dict[str, Path]) -> str:
    links = (
        ("Open HTML report", paths["report_html"].name),
        ("Run JSON", paths["run_json"].name),
        ("Preview Markdown", paths["preview_md"].name),
        ("Run summary", paths["summary_md"].name),
        ("Visual smoke report", paths["smoke_md"].name),
        ("Open replay viewer", paths["replay_html"].name),
        ("Replay viewer HTML", paths["replay_html"].name),
        ("Replay viewer Markdown", paths["replay_md"].name),
        ("Replay viewer visual smoke", paths["replay_smoke_md"].name),
        ("Manifest", paths["manifest"].name),
    )
    link_items = "\n".join(
        f'<li><a href="{_e(href)}">{_e(label)}</a></li>' for label, href in links
    )
    locale_metadata = _locale_metadata(run_payload)
    telemetry = build_cyber_cricket_telemetry(
        run_payload,
        replay_viewer_generated=paths["replay_html"].exists(),
    )
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>全自动 M0 塞博斗蛐蛐 Demo · Generated Full-Auto AI Sandbox M0 Demo</title>",
            "<style>",
            _index_css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="demo">',
            '<section class="hero">',
            "<p>塞博斗蛐蛐预览 · Cyber-cricket preview</p>",
            "<h1>全自动 M0 塞博斗蛐蛐 Demo · Generated Full-Auto AI Sandbox M0 Demo</h1>",
            "<p>Generated scenario + Generated party + AI KP + AI PL full-auto mock-provider run.</p>",
            "<p>这是一个本地开发用预览，不会写入正式跑团状态。"
            "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。</p>",
            '<div class="badges">',
            _badge("自动生成剧本"),
            _badge("自动生成调查员队伍"),
            _badge("AI KP + AI PL"),
            _badge("逐轮时间线"),
            _badge("观察者摘要"),
            _badge("CoC 规则提示"),
            _badge("线索推进"),
            _badge("沙盒限定"),
            _badge("仅 artifact 输出"),
            _badge("非权威状态"),
            _badge("不写 DB"),
            _badge("不调用真实 provider"),
            _badge("不入队 review"),
            _badge("不修改 canonical state"),
            _badge("不调用 table-loop"),
            _badge("交接前需要人工审阅"),
            _badge("Generated scenario"),
            _badge("Generated party"),
            _badge("AI KP + AI PL"),
            _badge("Round-by-round timeline"),
            _badge("Observer summary"),
            _badge("Sandbox only"),
            _badge("Mock provider only"),
            _badge("Not authoritative"),
            _badge("No DB write"),
            _badge("No real provider"),
            _badge("No review enqueue"),
            _badge("No canonical mutation"),
            _badge("No table-loop"),
            _badge("Requires human review for handoff"),
            "</div>",
            "<p>display_locale="
            f"{_e(locale_metadata['display_locale'])} · language_preference="
            f"{_e(locale_metadata['language_preference'])} · localized_copy_profile="
            f"{_e(locale_metadata['localized_copy_profile'])} · mock_provider · not_authoritative · "
            "canonical_state_mutated=false · provider_preset · variant_fingerprint</p>",
            "</section>",
            '<section class="panel">',
            "<h2>Demo artifacts</h2>",
            f"<ul>{link_items}</ul>",
            "</section>",
            '<section class="panel">',
            "<h2>回放 / 观察者视图 · Replay / Observer Viewer</h2>",
            "<p>Open replay viewer for the Cyber-cricket observer view.</p>",
            "<ul>",
            f'<li><a href="{_e(paths["replay_html"].name)}">Open replay viewer</a></li>',
            f"<li>Replay viewer HTML: <code>{_e(paths['replay_html'].name)}</code></li>",
            f"<li>Replay viewer Markdown: <code>{_e(paths['replay_md'].name)}</code></li>",
            f"<li>Replay viewer visual smoke: <code>{_e(paths['replay_smoke_md'].name)}</code></li>",
            "</ul>",
            "<p>CoC rule cue summary · Clue progression · Round-by-round timeline · Observer summary</p>",
            "</section>",
            '<section class="panel">',
            "<h2>Run summary</h2>",
            '<dl class="grid">',
            _row("players", run_payload.get("players")),
            _row("max rounds", run_payload.get("max_rounds")),
            _row("variant", run_payload.get("variant")),
            _row("seed", run_payload.get("seed")),
            _row("display_locale", locale_metadata["display_locale"]),
            _row("language_preference", locale_metadata["language_preference"]),
            _row("localized_copy_profile", locale_metadata["localized_copy_profile"]),
            _row("stop reason", run_payload.get("stop_reason")),
            _row("generation provider call count", run_payload.get("generation_provider_call_count")),
            _row("run provider call count", run_payload.get("run_provider_call_count")),
            _row("total provider call count", run_payload.get("total_provider_call_count")),
            _row("run fingerprint", run_payload.get("run_fingerprint")),
            _row("generation fingerprint", run_payload.get("generation_fingerprint")),
            _row("integrated fingerprint", run_payload.get("integrated_fingerprint")),
            "</dl>",
            "</section>",
            '<section class="panel">',
            "<h2>塞博斗蛐蛐可看性指标 · Cyber-cricket telemetry</h2>",
            '<dl class="grid">',
            _row("viewer_readiness_score", telemetry.get("viewer_readiness_score")),
            _row("run_quality_label", telemetry.get("run_quality_label")),
            _row("逐轮推进", telemetry.get("round_count")),
            _row("规则提示", telemetry.get("rule_cue_count")),
            _row("线索推进", telemetry.get("clue_discovered_count")),
            _row("观察者可读性", telemetry.get("observer_summary_present")),
            "</dl>",
            "</section>",
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_index_markdown(*, run_payload: dict[str, Any], paths: dict[str, Path]) -> str:
    telemetry = build_cyber_cricket_telemetry(
        run_payload,
        replay_viewer_generated=paths["replay_html"].exists(),
    )
    return "\n".join(
        (
            "# 全自动 M0 塞博斗蛐蛐 Demo · Generated Full-Auto AI Sandbox M0 Demo",
            "",
            "塞博斗蛐蛐预览。Cyber-cricket preview for a mock-provider generated scenario, generated party, and full-auto run.",
            "",
            "这是一个本地开发用预览，不会写入正式跑团状态。所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。",
            "",
            "Technical flags: `mock_provider`, `not_authoritative`, `canonical_state_mutated=false`, `provider_preset`, `variant_fingerprint`.",
            f"`display_locale={_locale_metadata(run_payload)['display_locale']}`. "
            f"`language_preference={_locale_metadata(run_payload)['language_preference']}`. "
            f"`localized_copy_profile={_locale_metadata(run_payload)['localized_copy_profile']}`.",
            "",
            "## Artifacts",
            f"- Open HTML report: `{paths['report_html'].name}`",
            f"- Run JSON: `{paths['run_json'].name}`",
            f"- Preview Markdown: `{paths['preview_md'].name}`",
            f"- Run summary: `{paths['summary_md'].name}`",
            f"- Visual smoke report: `{paths['smoke_md'].name}`",
            f"- Open replay viewer: `{paths['replay_html'].name}`",
            f"- Replay viewer HTML: `{paths['replay_html'].name}`",
            f"- Replay viewer Markdown: `{paths['replay_md'].name}`",
            f"- Replay viewer visual smoke: `{paths['replay_smoke_md'].name}`",
            f"- Manifest: `{paths['manifest'].name}`",
            "",
            "## 回放 / 观察者视图 · Replay / Observer Viewer",
            "",
            "- Open replay viewer",
            "- Replay viewer HTML",
            "- Replay viewer Markdown",
            "- Replay viewer visual smoke",
            "- CoC rule cue summary",
            "- Clue progression",
            "- Round-by-round timeline",
            "- Observer summary",
            "",
            "## 塞博斗蛐蛐可看性指标 · Cyber-cricket telemetry",
            f"- viewer_readiness_score: `{telemetry.get('viewer_readiness_score')}`",
            f"- run_quality_label: `{telemetry.get('run_quality_label')}`",
            f"- 逐轮推进: `{telemetry.get('round_count')}`",
            f"- 规则提示: `{telemetry.get('rule_cue_count')}`",
            f"- 线索推进: `{telemetry.get('clue_discovered_count')}`",
            f"- 观察者可读性: `{str(bool(telemetry.get('observer_summary_present'))).lower()}`",
            "",
            "## Safety",
            "- 沙盒限定",
            "- 仅 artifact 输出",
            "- 非权威状态",
            "- 不写 DB",
            "- 不调用真实 provider",
            "- 不入队 review",
            "- 不修改 canonical state",
            "- 不调用 table-loop",
            "- 交接前需要人工审阅",
            "- Sandbox only",
            "- Generated scenario",
            "- Generated party",
            "- Mock provider only",
            "- Not authoritative",
            "- No DB write",
            "- No real provider",
            "- No review enqueue",
            "- No canonical mutation",
            "- No table-loop",
            "- Requires human review for handoff",
            "",
            "## Fingerprints",
            f"- run fingerprint: `{run_payload.get('run_fingerprint')}`",
            f"- generation fingerprint: `{run_payload.get('generation_fingerprint')}`",
            f"- integrated fingerprint: `{run_payload.get('integrated_fingerprint')}`",
            f"- variant: `{run_payload.get('variant')}`",
            f"- seed: `{run_payload.get('seed')}`",
            "",
        )
    )


def build_manifest(
    *,
    output_dir: Path,
    paths: dict[str, Path],
    run_payload: dict[str, Any],
    smoke_payload: dict[str, object],
    replay_smoke_payload: dict[str, object],
    screenshot_skipped: bool,
) -> dict[str, Any]:
    artifact_kinds = {
        "run_json": "RUN_JSON",
        "preview_md": "MARKDOWN_PREVIEW",
        "summary_md": "RUN_SUMMARY",
        "report_html": "HTML_REPORT",
        "smoke_json": "VISUAL_SMOKE_JSON",
        "smoke_md": "VISUAL_SMOKE_MD",
        "smoke_png": "VISUAL_SMOKE_PNG",
        "replay_html": "REPLAY_VIEWER_HTML",
        "replay_md": "REPLAY_VIEWER_MD",
        "replay_smoke_json": "REPLAY_VIEWER_VISUAL_SMOKE_JSON",
        "replay_smoke_md": "REPLAY_VIEWER_VISUAL_SMOKE_MD",
        "replay_smoke_png": "REPLAY_VIEWER_VISUAL_SMOKE_PNG",
        "index_html": "DEMO_INDEX_HTML",
        "index_md": "DEMO_INDEX_MD",
    }
    artifact_entries = [
        _artifact_entry(output_dir, paths[key], artifact_kinds[key])
        for key in artifact_kinds
        if paths[key].exists()
    ]
    return {
        "demo_id": "generated-full-auto-m0-demo",
        **_locale_metadata(run_payload),
        "sample_id": run_payload.get("sample_id"),
        "variant": run_payload.get("variant") or DEFAULT_GENERATED_VARIANT,
        "seed": run_payload.get("seed") or DEFAULT_GENERATED_SEED,
        "variant_fingerprint": run_payload.get("variant_fingerprint")
        or generated_variant_fingerprint(
            str(run_payload.get("variant") or DEFAULT_GENERATED_VARIANT),
            str(run_payload.get("seed") or DEFAULT_GENERATED_SEED),
        ),
        "players": run_payload.get("players"),
        "max_rounds": run_payload.get("max_rounds"),
        "generated_scenario": run_payload.get("scenario_generated") is True,
        "generated_party": run_payload.get("party_generated") is True,
        "run_completed": run_payload.get("run_completed") is True,
        "mock_provider": run_payload.get("mock_provider") is True,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "replay_viewer_generated": paths["replay_html"].exists()
        and paths["replay_md"].exists(),
        "replay_viewer_visual_smoke_success": bool(replay_smoke_payload.get("success")),
        "rule_cues_present": _rule_cues_present(run_payload),
        "clue_progression_present": _clue_progression_present(run_payload),
        "cyber_cricket_telemetry": build_cyber_cricket_telemetry(
            run_payload,
            replay_viewer_generated=paths["replay_html"].exists()
            and paths["replay_md"].exists(),
        ),
        "artifact_entries": artifact_entries,
        "run_fingerprint": run_payload.get("run_fingerprint"),
        "generation_fingerprint": run_payload.get("generation_fingerprint"),
        "integrated_fingerprint": run_payload.get("integrated_fingerprint"),
        "visual_smoke_success": bool(smoke_payload.get("success")),
        "screenshot_skipped": screenshot_skipped,
        "screenshot_captured": bool(smoke_payload.get("screenshot_captured")),
    }


def _artifact_entry(output_dir: Path, path: Path, kind: str) -> dict[str, Any]:
    return {
        "path_label": path.relative_to(output_dir).as_posix(),
        "kind": kind,
        "size_bytes": path.stat().st_size,
        "fingerprint": _file_fingerprint(path),
    }


def _locale_metadata(payload: Mapping[str, Any]) -> Mapping[str, str]:
    defaults = display_locale_payload()
    return {
        "display_locale": str(payload.get("display_locale") or defaults["display_locale"]),
        "language_preference": str(
            payload.get("language_preference") or defaults["language_preference"]
        ),
        "localized_copy_profile": str(
            payload.get("localized_copy_profile") or defaults["localized_copy_profile"]
        ),
    }


def _file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _scan_generated_text_artifacts(paths: dict[str, Path]) -> str | None:
    text_parts = []
    for key in (
        "run_json",
        "preview_md",
        "summary_md",
        "report_html",
        "smoke_json",
        "smoke_md",
        "replay_html",
        "replay_md",
        "replay_smoke_json",
        "replay_smoke_md",
        "index_html",
        "index_md",
        "manifest",
    ):
        path = paths[key]
        if path.exists():
            text_parts.append(path.read_text(encoding="utf-8"))
    return _scan_forbidden_text("\n".join(text_parts))


def _scan_forbidden_text(text: str) -> str | None:
    normalized = _strip_allowed_boundary_text(text).casefold()
    for marker in FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return f"forbidden marker found: {marker}"
    for phrase in MISLEADING_PHRASES:
        if phrase.casefold() in normalized:
            return f"misleading phrase found: {phrase}"
    if "<script" in normalized or 'src="http' in normalized or "src='http" in normalized:
        return "external script or remote asset found"
    return None


def _rule_cues_present(run_payload: dict[str, Any]) -> bool:
    summary = run_payload.get("rule_cue_summary") or {}
    return int(summary.get("cue_count") or 0) > 0 or bool(summary.get("cue_types"))


def _clue_progression_present(run_payload: dict[str, Any]) -> bool:
    progression = (run_payload.get("rule_cue_summary") or {}).get("clue_progression") or {}
    return bool(
        progression.get("discovered_clue_refs")
        or progression.get("uncertain_clue_refs")
        or str(progression.get("remaining_core_clue_count") or "")
    )


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "No DB write": "db-not-written",
        "db_written": "db-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "Mock provider only": "mock-provider-only-boundary",
        "No behavior memory update": "behavior-memory-not-updated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "Not authoritative": "not-authoritative-boundary",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "requires_human_review_for_handoff": "human-review-boundary-field",
        "KP-only truth fingerprint only": "kp-truth-fingerprint-only",
        "player-private profiles": "player-private-profiles-boundary",
    }
    normalized = strip_explicit_negative_safety_fields(text)
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _failure_payload(reason: str, detail: str) -> dict[str, Any]:
    return {
        "ok": False,
        "reason": reason,
        "detail": detail,
        "real_provider_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _badge(text: str) -> str:
    return f'<span class="badge">{_e(text)}</span>'


def _row(label: str, value: Any) -> str:
    return f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>"


def _e(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _write_json(stream: TextIO, payload: dict[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _index_css() -> str:
    return """
:root {
  color: #241b15;
  background: #f7edd8;
  font-family: Georgia, Cambria, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 12% 10%, rgba(199, 100, 53, 0.22), transparent 28rem),
    radial-gradient(circle at 88% 16%, rgba(32, 98, 103, 0.2), transparent 26rem),
    linear-gradient(135deg, #fff7e3 0%, #ead4a9 58%, #b98355 100%);
}
.demo {
  max-width: 1120px;
  margin: 0 auto;
  padding: 44px 24px 72px;
}
.hero, .panel {
  background: rgba(255, 250, 239, 0.92);
  border: 1px solid rgba(61, 42, 28, 0.17);
  border-radius: 28px;
  box-shadow: 0 24px 70px rgba(66, 45, 29, 0.15);
  margin-bottom: 20px;
  padding: 30px;
}
h1 {
  font-size: clamp(2.4rem, 6.5vw, 5.6rem);
  line-height: 0.92;
  margin: 0 0 14px;
}
h2 {
  margin-top: 0;
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.badge {
  border: 1px solid rgba(99, 57, 33, 0.25);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 239, 211, 0.78);
  font-weight: 700;
}
a {
  color: #784025;
  font-weight: 700;
}
.grid {
  display: grid;
  grid-template-columns: minmax(180px, 280px) 1fr;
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
