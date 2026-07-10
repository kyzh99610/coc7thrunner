from __future__ import annotations

import argparse
import hashlib
import html
import io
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

from coc_runner.application.ai_sandbox_provider_generation_service import (
    SUPPORTED_GENERATED_VARIANTS,
    generated_variant_fingerprint,
    is_safe_generated_seed,
)
from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)
from coc_runner.application.ai_sandbox_display_locale import (
    DEFAULT_DISPLAY_LOCALE,
    SUPPORTED_DISPLAY_LOCALES,
    display_locale_payload,
    validate_display_locale,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher import (
    run_ai_sandbox_generated_full_auto_m0_launcher,
)
from coc_runner.application.ai_sandbox_turn_action_semantics import (
    top_distribution_labels,
)
from scripts.visual_smoke_generated_full_auto_variant_gallery import (
    run_visual_smoke as run_gallery_visual_smoke,
)
from scripts.visual_smoke_generated_full_auto_replay_viewer import (
    strip_explicit_negative_safety_fields,
)


JsonObject = dict[str, Any]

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
    "KP-only truth raw",
    "player-private raw",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build a dev-only generated full-auto variant gallery using mock-provider "
            "M0 launcher runs. It writes explicit local artifacts only and does not "
            "call real providers, write DB state, enqueue review, mutate canonical "
            "state, start services, scan artifact directories, or change routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--variant", action="append", required=True)
    parser.add_argument("--players", type=int, required=True)
    parser.add_argument("--max-rounds", type=int, required=True)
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
                    "code": "generated_full_auto_variant_gallery_invalid_args",
                    "message": invalid[0],
                    "field": invalid[1],
                },
            },
        )
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _gallery_paths(output_dir)
    variant_specs = [_parse_variant_spec(spec) for spec in args.variant]

    entries: list[JsonObject] = []
    for spec in variant_specs:
        bundle_result = _run_variant_bundle(args, output_dir, spec)
        if bundle_result.get("code") != 0:
            _write_json(out, _failure_payload("variant_bundle_failed", str(bundle_result)))
            return 2
        entries.append(
            _variant_entry(
                gallery_dir=output_dir,
                variant_dir=Path(str(bundle_result["variant_dir"])),
                variant=str(spec["variant"]),
                seed=str(spec["seed"]),
            )
        )

    manifest = build_gallery_manifest(entries, display_locale=str(args.display_locale))
    index_html = render_gallery_index_html(manifest)
    index_md = render_gallery_index_markdown(manifest)
    paths["index_html"].write_text(index_html, encoding="utf-8")
    paths["index_md"].write_text(index_md, encoding="utf-8")
    paths["manifest"].write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )

    unsafe = _scan_forbidden_text(
        index_html,
        index_md,
        json.dumps(manifest, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("gallery_unsafe", unsafe))
        return 2

    smoke_payload = run_gallery_visual_smoke(
        index_html=paths["index_html"],
        manifest_json=paths["manifest"],
        output_dir=output_dir,
        width=int(args.width),
        height=int(args.height),
        skip_screenshot=bool(args.skip_screenshot),
    )
    if not smoke_payload.get("success"):
        _write_json(out, _failure_payload("gallery_smoke_failed", json.dumps(smoke_payload, ensure_ascii=False)))
        return 2

    _write_json(
        out,
        {
            "ok": True,
            "gallery_id": manifest["gallery_id"],
            "display_locale": manifest["display_locale"],
            "language_preference": manifest["language_preference"],
            "localized_copy_profile": manifest["localized_copy_profile"],
            "index_html_path": str(paths["index_html"]),
            "index_md_path": str(paths["index_md"]),
            "manifest_path": str(paths["manifest"]),
            "smoke_json_path": str(paths["smoke_json"]),
            "smoke_md_path": str(paths["smoke_md"]),
            "variant_count": len(entries),
            "variants": [
                {"variant": entry["variant"], "seed": entry["seed"]}
                for entry in entries
            ],
            "mock_provider": True,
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
        return ("Real-provider flags are forbidden for this variant gallery.", "provider")
    if not args.mock_provider:
        return ("Missing required boundary acknowledgement: --mock-provider", "--mock-provider")
    if args.players < 2 or args.players > 4:
        return ("--players must be between 2 and 4.", "--players")
    if args.max_rounds < 1 or args.max_rounds > 10:
        return ("--max-rounds must be between 1 and 10.", "--max-rounds")
    display_locale_error = _validate_display_locale_arg(args)
    if display_locale_error is not None:
        return display_locale_error
    missing_ack = _missing_required_ack(args)
    if missing_ack is not None:
        return (f"Missing required boundary acknowledgement: {missing_ack}", missing_ack)
    output_error = _validate_output_dir(Path(args.output_dir))
    if output_error is not None:
        return (output_error, "--output-dir")
    for spec in args.variant:
        parsed = _parse_variant_spec(spec)
        if parsed.get("error"):
            return (str(parsed["error"]), "--variant")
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


def _parse_variant_spec(spec: str) -> JsonObject:
    if ":" not in spec:
        return {"error": "Variant spec must use variant:seed."}
    variant, seed = (part.strip() for part in spec.split(":", 1))
    if variant not in SUPPORTED_GENERATED_VARIANTS:
        return {"error": f"Unsupported variant: {variant}"}
    if not is_safe_generated_seed(seed):
        return {"error": "Seed must be a safe short token."}
    return {"variant": variant, "seed": seed, "label": _variant_label(variant, seed)}


def _variant_label(variant: str, seed: str) -> str:
    return f"{variant}_{seed}"


def _gallery_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "index_html": output_dir / "generated-full-auto-variant-gallery-index.html",
        "index_md": output_dir / "generated-full-auto-variant-gallery-index.md",
        "manifest": output_dir / "generated-full-auto-variant-gallery-manifest.json",
        "smoke_json": output_dir / "generated-full-auto-variant-gallery-smoke.json",
        "smoke_md": output_dir / "generated-full-auto-variant-gallery-smoke.md",
    }


def _run_variant_bundle(
    args: argparse.Namespace,
    output_dir: Path,
    spec: Mapping[str, Any],
) -> JsonObject:
    variant_dir = output_dir / str(spec["label"])
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_m0_launcher(
        [
            "--output-dir",
            str(variant_dir),
            "--display-locale",
            str(args.display_locale),
            "--players",
            str(args.players),
            "--max-rounds",
            str(args.max_rounds),
            "--variant",
            str(spec["variant"]),
            "--seed",
            str(spec["seed"]),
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
            *(["--skip-screenshot"] if args.skip_screenshot else []),
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "variant_dir": str(variant_dir),
    }


def _variant_entry(
    *,
    gallery_dir: Path,
    variant_dir: Path,
    variant: str,
    seed: str,
) -> JsonObject:
    run_payload = json.loads(
        (variant_dir / "generated-provider-full-auto-run.json").read_text(encoding="utf-8")
    )
    status = json.loads(
        (variant_dir / "generated-full-auto-m0-launcher-status.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (variant_dir / "generated-full-auto-m0-demo-manifest.json").read_text(encoding="utf-8")
    )
    roster = run_payload.get("party_roster") or []
    behavior_summary = run_payload.get("variant_behavior_summary") or {}
    battle_log = run_payload.get("battle_log_summary") or {}
    operator_highlights = run_payload.get("operator_replay_highlights") or ()
    first_operator_highlight = (
        operator_highlights[0]
        if isinstance(operator_highlights, list | tuple) and operator_highlights
        else {}
    )
    round_battle_logs = run_payload.get("round_battle_logs") or ()
    first_round_battle_log = (
        round_battle_logs[0]
        if isinstance(round_battle_logs, list | tuple) and round_battle_logs
        else {}
    )
    action_semantics = run_payload.get("action_semantics_summary") or {}
    telemetry = manifest.get("cyber_cricket_telemetry") or build_cyber_cricket_telemetry(
        run_payload,
        replay_viewer_generated=True,
    )
    top_action_intents = top_distribution_labels(
        _mapping_value(action_semantics.get("action_intent_distribution"))
    )
    top_scene_progression_tags = top_distribution_labels(
        _mapping_value(action_semantics.get("scene_progression_distribution"))
    )
    return {
        "variant": variant,
        "seed": seed,
        "variant_fingerprint": run_payload.get("variant_fingerprint")
        or generated_variant_fingerprint(variant, seed),
        "scenario_premise_label": run_payload.get("generated_scenario_public_premise"),
        "variant_behavior_label": behavior_summary.get("behavior_label"),
        "kp_pacing_label": behavior_summary.get("kp_pacing_label"),
        "rule_cue_profile_label": ", ".join(
            str(item) for item in behavior_summary.get("rule_cue_profile", ())
        ),
        "clue_progression_label": ", ".join(
            str(item) for item in behavior_summary.get("clue_progression_labels", ())
        ),
        "battle_log_profile_label": battle_log.get("battle_log_profile"),
        "battle_log_profile_label_zh": battle_log.get("battle_log_profile_zh"),
        "battle_log_summary_present": battle_log.get("battle_log_summary_present") is True,
        "round_next_hook_present": battle_log.get("round_next_hook_present") is True,
        "round_battle_log_summary_label": first_round_battle_log.get(
            "round_battle_log_summary"
        ),
        "round_battle_log_summary_label_zh": first_round_battle_log.get(
            "round_battle_log_summary_zh"
        ),
        "round_next_hook_label": first_round_battle_log.get("round_next_hook"),
        "round_next_hook_label_zh": first_round_battle_log.get("round_next_hook_zh"),
        "operator_highlight_summary_label": first_operator_highlight.get("summary"),
        "operator_highlight_summary_label_zh": first_operator_highlight.get("summary_zh"),
        "operator_highlight_type": first_operator_highlight.get("highlight_type"),
        "operator_highlight_type_zh": first_operator_highlight.get("highlight_type_zh"),
        "operator_highlights_present": run_payload.get("operator_highlights_present") is True,
        "handoff_notes_present": run_payload.get("handoff_notes_present") is True,
        "operator_attention_item_count": _int_value(
            run_payload.get("operator_attention_item_count")
        ),
        "party_roster_label": _roster_label(roster),
        "actor_count": len(roster),
        "run_fingerprint": run_payload.get("run_fingerprint"),
        "generation_fingerprint": run_payload.get("generation_fingerprint"),
        "integrated_fingerprint": run_payload.get("integrated_fingerprint"),
        "report_path_label": _relative_label(
            gallery_dir,
            variant_dir / "generated-provider-full-auto-report.html",
        ),
        "replay_viewer_path_label": _relative_label(
            gallery_dir,
            variant_dir / "generated-full-auto-replay-viewer.html",
        ),
        "bundle_index_path_label": _relative_label(
            gallery_dir,
            variant_dir / "generated-full-auto-m0-demo-index.html",
        ),
        "visual_smoke_success": manifest.get("visual_smoke_success") is True,
        "replay_viewer_visual_smoke_success": (
            manifest.get("replay_viewer_visual_smoke_success") is True
        ),
        "rule_cues_present": manifest.get("rule_cues_present") is True,
        "clue_progression_present": manifest.get("clue_progression_present") is True,
        "has_action_semantics": action_semantics.get("has_action_semantics") is True,
        "top_action_intents": list(top_action_intents),
        "top_scene_progression_tags": list(top_scene_progression_tags),
        "player_action_diversity_count": _int_value(
            action_semantics.get("player_action_diversity_count")
        ),
        "scene_progression_count": _int_value(
            action_semantics.get("scene_progression_count")
        ),
        "action_repetition_count": _int_value(
            action_semantics.get("action_repetition_count")
        ),
        "action_diversity_score": _int_value(
            action_semantics.get("action_diversity_score")
        ),
        "action_coherence_score": _int_value(
            action_semantics.get("action_coherence_score")
        ),
        "variant_action_profile_match": (
            action_semantics.get("variant_action_profile_match") is True
        ),
        "previous_turn_link_present": (
            action_semantics.get("previous_turn_link_present") is True
        ),
        "action_choice_reason_label": _first_action_reason_label(
            run_payload.get("timeline") or ()
        ),
        "cyber_cricket_telemetry": telemetry,
        "viewer_readiness_score": telemetry.get("viewer_readiness_score"),
        "run_quality_label": telemetry.get("run_quality_label"),
        "run_quality_label_zh": telemetry.get("run_quality_label_zh"),
        "viewer_readiness_explanation": telemetry.get("viewer_readiness_explanation"),
        "quality_label_reason": telemetry.get("quality_label_reason"),
        "recommended_operator_attention": telemetry.get("recommended_operator_attention"),
        "status_path_label": _relative_label(
            gallery_dir,
            variant_dir / "generated-full-auto-m0-launcher-status.json",
        ),
        "bundle_manifest_path_label": _relative_label(
            gallery_dir,
            variant_dir / "generated-full-auto-m0-demo-manifest.json",
        ),
        "status_fingerprint": _file_fingerprint(
            variant_dir / "generated-full-auto-m0-launcher-status.json"
        ),
        "bundle_manifest_fingerprint": _file_fingerprint(
            variant_dir / "generated-full-auto-m0-demo-manifest.json"
        ),
        "run_completed": status.get("run_completed") is True,
    }


def build_gallery_manifest(
    entries: list[JsonObject],
    *,
    display_locale: str = DEFAULT_DISPLAY_LOCALE,
) -> JsonObject:
    return {
        "gallery_id": "generated-full-auto-variant-gallery",
        **display_locale_payload(display_locale),
        "variants": entries,
        "variant_count": len(entries),
        "mock_provider": True,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "not_authoritative": True,
        "artifact_only": True,
        "sandbox_only": True,
        "requires_human_review_for_handoff": True,
        "gallery_fingerprint": stable_gallery_fingerprint(entries),
    }


def render_gallery_index_html(manifest: Mapping[str, Any]) -> str:
    cards = "\n".join(_variant_card(entry) for entry in manifest.get("variants") or [])
    locale_metadata = _locale_metadata(manifest)
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>变体画廊 · Generated Full-Auto Variant Gallery</title>",
            "<style>",
            _gallery_css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="gallery">',
            '<section class="hero">',
            "<p>塞博斗蛐蛐预览 · Cyber-cricket variant gallery</p>",
            "<h1>变体画廊 · Generated Full-Auto Variant Gallery</h1>",
            "<p>Three seeded mock-provider M0 cyber-cricket variants using the same generated full-auto pipeline.</p>",
            "<p>这是一个本地开发用预览，不会写入正式跑团状态。"
            "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。</p>",
            '<div class="badges">',
            _badge("变体画廊"),
            _badge("塞博斗蛐蛐预览"),
            _badge("自动生成剧本"),
            _badge("自动生成调查员队伍"),
            _badge("回放 / 观察者视图"),
            _badge("沙盒限定"),
            _badge("仅 artifact 输出"),
            _badge("非权威状态"),
            _badge("不写 DB"),
            _badge("不调用真实 provider"),
            _badge("不入队 review"),
            _badge("不修改 canonical state"),
            _badge("不调用 table-loop"),
            _badge("交接前需要人工审阅"),
            _badge("Sandbox only"),
            _badge("Mock provider only"),
            _badge("Artifact-only"),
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
            "<h2>Variant runs</h2>",
            '<div class="cards">',
            cards,
            "</div>",
            "</section>",
            '<section class="panel">',
            "<h2>Gallery guarantees</h2>",
            '<dl class="grid">',
            _row("mock provider", "true"),
            _row("real provider touched", "false"),
            _row("raw provider body persisted", "false"),
            _row("DB written", "false"),
            _row("review enqueued", "false"),
            _row("canonical state mutated", "false"),
            _row("table-loop used", "false"),
            _row("behavior memory updated", "false"),
            _row("display_locale", locale_metadata["display_locale"]),
            _row("language_preference", locale_metadata["language_preference"]),
            _row("localized_copy_profile", locale_metadata["localized_copy_profile"]),
            _row(
                "塞博斗蛐蛐可看性指标 / Cyber-cricket telemetry",
                "per-variant summary",
            ),
            _row("gallery fingerprint", manifest.get("gallery_fingerprint")),
            "</dl>",
            "</section>",
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_gallery_index_markdown(manifest: Mapping[str, Any]) -> str:
    locale_metadata = _locale_metadata(manifest)
    lines = [
        "# 变体画廊 · Generated Full-Auto Variant Gallery",
        "",
        "塞博斗蛐蛐预览。Cyber-cricket variant gallery.",
        "",
        "这是一个本地开发用预览，不会写入正式跑团状态。"
        "所有结果都是 artifact-only，需要人工审阅后才能用于正式交接。",
        "",
        "Technical flags: `mock_provider`, `not_authoritative`, `canonical_state_mutated=false`, `provider_preset`, `variant_fingerprint`.",
        f"`display_locale={locale_metadata['display_locale']}`. "
        f"`language_preference={locale_metadata['language_preference']}`. "
        f"`localized_copy_profile={locale_metadata['localized_copy_profile']}`.",
        "",
        "Sandbox only. Mock provider only. Artifact-only. Not authoritative. "
        "No DB write. No real provider. No review enqueue. No canonical mutation. "
        "No table-loop. Requires human review for handoff.",
        "",
        "## Variant runs",
        "",
    ]
    for entry in manifest.get("variants") or []:
        lines.extend(
            (
                f"### {entry.get('variant')}",
                f"- Seed: `{entry.get('seed')}`",
                f"- Variant fingerprint: `{entry.get('variant_fingerprint')}`",
                f"- Scenario premise: {entry.get('scenario_premise_label')}",
                f"- Variant behavior summary: {entry.get('variant_behavior_label')}",
                f"- KP pacing: {entry.get('kp_pacing_label')}",
                f"- Rule cue profile: {entry.get('rule_cue_profile_label')}",
                f"- Clue progression labels: {entry.get('clue_progression_label')}",
                f"- Battle-log summary / 逐轮战报: {entry.get('round_battle_log_summary_label_zh')}",
                f"- Battle-log profile: {entry.get('battle_log_profile_label')}",
                f"- 可读回放摘要: {entry.get('battle_log_profile_label_zh')}",
                f"- 本轮发生了什么: {entry.get('round_battle_log_summary_label_zh')}",
                f"- 下一轮钩子: {entry.get('round_next_hook_label_zh')}",
                f"- battle_log_summary_present: `{entry.get('battle_log_summary_present')}`",
                f"- round_next_hook_present: `{entry.get('round_next_hook_present')}`",
                f"- Operator replay highlights / 回放高亮: {entry.get('operator_highlight_summary_label_zh')}",
                f"- 交接注意点: `{entry.get('handoff_notes_present')}`",
                f"- operator_highlights_present: `{entry.get('operator_highlights_present')}`",
                f"- operator_attention_item_count: `{entry.get('operator_attention_item_count')}`",
                f"- Action semantics: {entry.get('has_action_semantics')}",
                f"- AI PL action intents: {_list_label(entry.get('top_action_intents'))}",
                f"- Scene progression tags: {_list_label(entry.get('top_scene_progression_tags'))}",
                f"- Action choice reason / 行动选择原因: {entry.get('action_choice_reason_label')}",
                f"- Action coherence / 行动连贯性: `{entry.get('action_coherence_score')}`",
                f"- player_action_diversity_count: `{entry.get('player_action_diversity_count')}`",
                f"- scene_progression_count: `{entry.get('scene_progression_count')}`",
                f"- action_repetition_count: `{entry.get('action_repetition_count')}`",
                f"- action_diversity_score: `{entry.get('action_diversity_score')}`",
                f"- action_coherence_score: `{entry.get('action_coherence_score')}`",
                f"- action coherence score: `{entry.get('action_coherence_score')}`",
                f"- variant_action_profile_match: `{entry.get('variant_action_profile_match')}`",
                f"- previous_turn_link_present: `{entry.get('previous_turn_link_present')}`",
                f"- viewer_readiness_score: `{entry.get('viewer_readiness_score')}`",
                f"- run_quality_label: `{entry.get('run_quality_label')}`",
                f"- run_quality_label_zh: `{entry.get('run_quality_label_zh')}`",
                f"- 可看性说明 / viewer_readiness_explanation: {entry.get('viewer_readiness_explanation')}",
                f"- 质量标签原因 / quality_label_reason: {entry.get('quality_label_reason')}",
                f"- 建议关注点 / recommended_operator_attention: {entry.get('recommended_operator_attention')}",
                f"- AI KP + AI PL roster: {entry.get('party_roster_label')}",
                f"- Open report: `{entry.get('report_path_label')}`",
                f"- Open replay viewer: `{entry.get('replay_viewer_path_label')}`",
                f"- Open bundle index: `{entry.get('bundle_index_path_label')}`",
                "- CoC rule cue summary",
                "- Clue progression",
                "",
            )
        )
    return "\n".join(lines)


def _variant_card(entry: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            '<article class="variant-card">',
            f"<h3>{_e(entry.get('variant'))}</h3>",
            '<dl class="grid">',
            _row("Seed", entry.get("seed")),
            _row("Variant fingerprint", entry.get("variant_fingerprint")),
            _row("Scenario premise", entry.get("scenario_premise_label")),
            _row("Variant behavior summary", entry.get("variant_behavior_label")),
            _row("KP pacing", entry.get("kp_pacing_label")),
            _row("Rule cue profile", entry.get("rule_cue_profile_label")),
            _row("Clue progression labels", entry.get("clue_progression_label")),
            _row("逐轮战报 / Battle-log summary", entry.get("round_battle_log_summary_label_zh")),
            _row("Battle-log profile", entry.get("battle_log_profile_label")),
            _row("可读回放摘要", entry.get("battle_log_profile_label_zh")),
            _row("本轮发生了什么", entry.get("round_battle_log_summary_label_zh")),
            _row("下一轮钩子", entry.get("round_next_hook_label_zh")),
            _row("battle_log_summary_present", _bool_label(entry.get("battle_log_summary_present"))),
            _row("round_next_hook_present", _bool_label(entry.get("round_next_hook_present"))),
            _row("Operator replay highlights / 回放高亮", entry.get("operator_highlight_summary_label_zh")),
            _row("Highlight type", entry.get("operator_highlight_type_zh")),
            _row("交接注意点 / handoff notes", _bool_label(entry.get("handoff_notes_present"))),
            _row("operator_highlights_present", _bool_label(entry.get("operator_highlights_present"))),
            _row("handoff_notes_present", _bool_label(entry.get("handoff_notes_present"))),
            _row("operator_attention_item_count", entry.get("operator_attention_item_count")),
            _row("行动语义 / Action semantics", _bool_label(entry.get("has_action_semantics"))),
            _row("AI PL action intents", _list_label(entry.get("top_action_intents"))),
            _row(
                "Scene progression tags",
                _list_label(entry.get("top_scene_progression_tags")),
            ),
            _row("Action choice reason / 行动选择原因", entry.get("action_choice_reason_label")),
            _row("Action coherence / 行动连贯性", entry.get("action_coherence_score")),
            _row("player_action_diversity_count", entry.get("player_action_diversity_count")),
            _row("scene_progression_count", entry.get("scene_progression_count")),
            _row("action_repetition_count", entry.get("action_repetition_count")),
            _row("action_diversity_score", entry.get("action_diversity_score")),
            _row("action_coherence_score", entry.get("action_coherence_score")),
            _row("action coherence score", entry.get("action_coherence_score")),
            _row("variant_action_profile_match", _bool_label(entry.get("variant_action_profile_match"))),
            _row("previous_turn_link_present", _bool_label(entry.get("previous_turn_link_present"))),
            _row("viewer_readiness_score", entry.get("viewer_readiness_score")),
            _row("run_quality_label", entry.get("run_quality_label")),
            _row("run_quality_label_zh", entry.get("run_quality_label_zh")),
            _row("可看性说明 / viewer_readiness_explanation", entry.get("viewer_readiness_explanation")),
            _row("质量标签原因 / quality_label_reason", entry.get("quality_label_reason")),
            _row("建议关注点 / recommended_operator_attention", entry.get("recommended_operator_attention")),
            _row("塞博斗蛐蛐可看性指标 / Cyber-cricket telemetry", "present"),
            _row("AI KP + AI PL roster", entry.get("party_roster_label")),
            _row("run fingerprint", entry.get("run_fingerprint")),
            _row("generation fingerprint", entry.get("generation_fingerprint")),
            _row("integrated fingerprint", entry.get("integrated_fingerprint")),
            _row("CoC 规则提示 / CoC rule cue summary", "present"),
            _row("线索推进 / Clue progression", "present"),
            "</dl>",
            "<ul>",
            f'<li><a href="{_e(entry.get("report_path_label"))}">Open report</a></li>',
            f'<li><a href="{_e(entry.get("replay_viewer_path_label"))}">Open replay viewer</a></li>',
            f'<li><a href="{_e(entry.get("bundle_index_path_label"))}">Open bundle index</a></li>',
            "</ul>",
            "</article>",
        )
    )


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


def _roster_label(roster: list[Any]) -> str:
    names = [
        str(actor.get("display_name"))
        for actor in roster
        if isinstance(actor, dict) and actor.get("display_name")
    ]
    return ", ".join(names)


def _mapping_value(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _list_label(value: Any) -> str:
    if not isinstance(value, list | tuple):
        return ""
    return ", ".join(str(item) for item in value if item)


def _bool_label(value: Any) -> str:
    return "true" if value is True else "false"


def _first_action_reason_label(timeline: Any) -> str:
    if not isinstance(timeline, list | tuple):
        return ""
    for event in timeline:
        if not isinstance(event, Mapping):
            continue
        reason = str(
            event.get("action_choice_reason")
            or event.get("keeper_response_reason")
            or ""
        )
        reason_zh = str(
            event.get("action_choice_reason_zh")
            or event.get("keeper_response_reason_zh")
            or ""
        )
        if reason or reason_zh:
            return f"{reason} / {reason_zh}".strip(" /")
    return "public-safe deterministic fallback / 公开安全的确定性回退"


def _relative_label(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def stable_gallery_fingerprint(entries: list[JsonObject]) -> str:
    return hashlib.sha256(
        json.dumps(entries, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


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
    return None


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "table-loop used": "table-loop-boundary-copy",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "review enqueued": "review-boundary-copy",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "canonical state mutated": "canonical-boundary-copy",
        "No DB write": "db-not-written",
        "db_written": "db-boundary-field",
        "DB written": "db-boundary-copy",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "real provider touched": "real-provider-boundary-copy",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw provider body persisted": "raw-provider-body-boundary-copy",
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


def _failure_payload(reason: str, detail: str) -> JsonObject:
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


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _gallery_css() -> str:
    return """
:root {
  color: #221b16;
  background: #f5ead8;
  font-family: Georgia, Cambria, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 9% 12%, rgba(150, 67, 46, 0.24), transparent 26rem),
    radial-gradient(circle at 88% 9%, rgba(35, 100, 97, 0.24), transparent 28rem),
    linear-gradient(135deg, #fff7e6 0%, #dec69c 55%, #8d6044 100%);
}
.gallery {
  max-width: 1240px;
  margin: 0 auto;
  padding: 44px 24px 80px;
}
.hero, .panel, .variant-card {
  background: rgba(255, 250, 239, 0.92);
  border: 1px solid rgba(57, 38, 24, 0.17);
  border-radius: 28px;
  box-shadow: 0 22px 60px rgba(57, 38, 24, 0.14);
}
.hero, .panel {
  padding: 30px;
  margin-bottom: 20px;
}
h1 {
  font-size: clamp(2.5rem, 6vw, 6.2rem);
  line-height: 0.92;
  margin: 0 0 14px;
}
h2, h3 {
  margin-top: 0;
}
.badges, .cards {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}
.badge {
  border: 1px solid rgba(98, 57, 35, 0.28);
  border-radius: 999px;
  padding: 8px 12px;
  background: rgba(255, 240, 214, 0.8);
  color: #623923;
  font-weight: 700;
}
.variant-card {
  flex: 1 1 320px;
  padding: 20px;
}
.grid {
  display: grid;
  grid-template-columns: minmax(150px, 220px) 1fr;
  gap: 8px 14px;
}
dt {
  color: #71432d;
  font-weight: 700;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
a {
  color: #7b4028;
  font-weight: 700;
}
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
