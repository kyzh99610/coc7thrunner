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

from coc_runner.application.ai_sandbox_cyber_cricket_telemetry_diagnostics import (
    build_cyber_cricket_telemetry_diagnostic_run,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import stable_fingerprint
from scripts.visual_smoke_cyber_cricket_telemetry_diagnostic_gallery import (
    run_visual_smoke,
)


JsonObject = dict[str, Any]

CASE_IDS = (
    "demo-ready",
    "needs-more-clues",
    "stopped-for-adjudication",
    "needs-more-player-action",
)

CASE_EXPLANATIONS = {
    "demo-ready": (
        "正常样例：时间线可回放，线索推进充足，规则提示和观察者摘要都足够清楚。"
    ),
    "needs-more-clues": (
        "诊断样例：逐轮推进存在，但线索推进太弱，需要补充线索。"
    ),
    "stopped-for-adjudication": (
        "诊断样例：跑到需要 Keeper 裁定的位置，需要 Keeper 裁定后再交接。"
    ),
    "needs-more-player-action": (
        "诊断样例：KP 有推进，但玩家行动不足，需要更多玩家行动。"
    ),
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
            "Build an artifact-only cyber-cricket telemetry diagnostic gallery. "
            "Uses synthetic public-safe diagnostic payloads only; it does not call "
            "providers, write DB state, enqueue review, mutate canonical state, or "
            "integrate production routes."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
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
    output_dir = Path(args.output_dir)
    invalid_output = _validate_output_dir(output_dir)
    if invalid_output is not None:
        _write_json(
            err,
            {
                "ok": False,
                "error": {
                    "code": "cyber_cricket_telemetry_diagnostic_gallery_invalid_args",
                    "message": invalid_output,
                    "field": "--output-dir",
                },
            },
        )
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _gallery_paths(output_dir)
    payload = build_gallery_payload()
    html_text = render_gallery_html(payload)
    markdown_text = render_gallery_markdown(payload)
    unsafe = _scan_forbidden_text(
        html_text,
        markdown_text,
        json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    if unsafe is not None:
        _write_json(out, _failure_payload("gallery_unsafe", unsafe))
        return 2

    paths["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    paths["html"].write_text(html_text, encoding="utf-8")
    paths["markdown"].write_text(markdown_text, encoding="utf-8")
    smoke_payload = run_visual_smoke(
        index_html=paths["html"],
        gallery_json=paths["json"],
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
            "gallery_id": payload["gallery_id"],
            "html_path": str(paths["html"]),
            "markdown_path": str(paths["markdown"]),
            "json_path": str(paths["json"]),
            "smoke_json_path": str(paths["smoke_json"]),
            "smoke_md_path": str(paths["smoke_md"]),
            "case_count": len(payload["cases"]),
            "case_labels": [case["run_quality_label"] for case in payload["cases"]],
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


def build_gallery_payload() -> JsonObject:
    cases = [_case_payload(case_id) for case_id in CASE_IDS]
    return {
        "gallery_id": "cyber-cricket-telemetry-diagnostic-gallery",
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
        "cases": cases,
        "case_count": len(cases),
        "not_authoritative": True,
        "artifact_only": True,
        "sandbox_only": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "requires_human_review_for_handoff": True,
        "gallery_fingerprint": stable_fingerprint(cases),
    }


def render_gallery_html(payload: Mapping[str, Any]) -> str:
    cards = "\n".join(_case_card(case) for case in payload.get("cases") or ())
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>塞博斗蛐蛐可看性诊断 · Cyber-cricket telemetry diagnostic gallery</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="gallery">',
            '<section class="hero">',
            "<p>塞博斗蛐蛐可看性指标 · Cyber-cricket telemetry diagnostic gallery</p>",
            "<h1>塞博斗蛐蛐可看性诊断</h1>",
            "<p>用 artifact-only synthetic examples 展示不同 run_quality_label 与 viewer_readiness_score 的含义。</p>",
            '<div class="badges">',
            _badge("非权威状态"),
            _badge("不写 DB"),
            _badge("不入队 review"),
            _badge("不修改 canonical state"),
            _badge("不调用 table-loop"),
            _badge("No real provider"),
            _badge("Artifact-only"),
            "</div>",
            "</section>",
            '<section class="panel">',
            "<h2>Diagnostic cases</h2>",
            '<div class="cards">',
            cards,
            "</div>",
            "</section>",
            '<section class="panel">',
            "<h2>Guarantees</h2>",
            '<dl class="grid">',
            _row("not_authoritative", str(payload.get("not_authoritative")).lower()),
            _row("canonical_state_mutated", str(payload.get("canonical_state_mutated")).lower()),
            _row("db_written", str(payload.get("db_written")).lower()),
            _row("review_enqueued", str(payload.get("review_enqueued")).lower()),
            _row("table_loop_used", str(payload.get("table_loop_used")).lower()),
            _row("behavior_memory_updated", str(payload.get("behavior_memory_updated")).lower()),
            "</dl>",
            "</section>",
            "</main>",
            "</body>",
            "</html>",
        )
    )


def render_gallery_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# 塞博斗蛐蛐可看性诊断 · Cyber-cricket telemetry diagnostic gallery",
        "",
        "塞博斗蛐蛐可看性指标。Artifact-only synthetic examples.",
        "",
        "- 非权威状态",
        "- 不写 DB",
        "- 不入队 review",
        "- 不修改 canonical state",
        "- 不调用 table-loop",
        "",
        "## Cases",
        "",
    ]
    for case in payload.get("cases") or ():
        telemetry = case.get("cyber_cricket_telemetry") or {}
        lines.extend(
            (
                f"### {case.get('run_quality_label')}",
                f"- run_quality_label: `{case.get('run_quality_label')}`",
                f"- run_quality_label_zh: `{case.get('run_quality_label_zh')}`",
                f"- viewer_readiness_score: `{case.get('viewer_readiness_score')}`",
                f"- 可看性说明 / viewer_readiness_explanation: {case.get('viewer_readiness_explanation')}",
                f"- 质量标签原因 / quality_label_reason: {case.get('quality_label_reason')}",
                f"- 建议关注点 / recommended_operator_attention: {case.get('recommended_operator_attention')}",
                f"- round_count: `{telemetry.get('round_count')}`",
                f"- actor_turn_count: `{telemetry.get('actor_turn_count')}`",
                f"- kp_turn_count: `{telemetry.get('kp_turn_count')}`",
                f"- player_turn_count: `{telemetry.get('player_turn_count')}`",
                f"- rule_cue_count: `{telemetry.get('rule_cue_count')}`",
                f"- clue_discovered_count: `{telemetry.get('clue_discovered_count')}`",
                f"- clue_progression_present: `{str(bool(telemetry.get('clue_progression_present'))).lower()}`",
                f"- stopped_for_rule_adjudication: `{str(bool(telemetry.get('stopped_for_rule_adjudication'))).lower()}`",
                f"- explanation: {case.get('public_safe_explanation')}",
                "",
            )
        )
    return "\n".join(lines)


def _case_payload(case_id: str) -> JsonObject:
    run_payload = build_cyber_cricket_telemetry_diagnostic_run(case_id)
    telemetry = dict(run_payload["cyber_cricket_telemetry"])
    return {
        "case_id": case_id,
        "run_quality_label": telemetry["run_quality_label"],
        "run_quality_label_zh": telemetry["run_quality_label_zh"],
        "viewer_readiness_score": telemetry["viewer_readiness_score"],
        "viewer_readiness_explanation": telemetry["viewer_readiness_explanation"],
        "quality_label_reason": telemetry["quality_label_reason"],
        "recommended_operator_attention": telemetry["recommended_operator_attention"],
        "round_count": telemetry["round_count"],
        "actor_turn_count": telemetry["actor_turn_count"],
        "kp_turn_count": telemetry["kp_turn_count"],
        "player_turn_count": telemetry["player_turn_count"],
        "rule_cue_count": telemetry["rule_cue_count"],
        "clue_discovered_count": telemetry["clue_discovered_count"],
        "clue_progression_present": telemetry["clue_progression_present"],
        "stopped_for_rule_adjudication": telemetry["stopped_for_rule_adjudication"],
        "stopped_for_dice": telemetry["stopped_for_dice"],
        "stopped_for_san_or_combat": telemetry["stopped_for_san_or_combat"],
        "public_safe_explanation": CASE_EXPLANATIONS[case_id],
        "cyber_cricket_telemetry": telemetry,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _case_card(case: Mapping[str, Any]) -> str:
    telemetry = case.get("cyber_cricket_telemetry") or {}
    return "\n".join(
        (
            '<article class="card">',
            f"<h3>{_e(case.get('run_quality_label'))}</h3>",
            f"<p>{_e(case.get('run_quality_label_zh'))}</p>",
            f"<p>{_e(case.get('public_safe_explanation'))}</p>",
            '<dl class="grid">',
            _row("run_quality_label", case.get("run_quality_label")),
            _row("run_quality_label_zh", case.get("run_quality_label_zh")),
            _row("viewer_readiness_score", case.get("viewer_readiness_score")),
            _row("可看性说明 / viewer_readiness_explanation", case.get("viewer_readiness_explanation")),
            _row("质量标签原因 / quality_label_reason", case.get("quality_label_reason")),
            _row("建议关注点 / recommended_operator_attention", case.get("recommended_operator_attention")),
            _row("round_count", telemetry.get("round_count")),
            _row("actor_turn_count", telemetry.get("actor_turn_count")),
            _row("kp_turn_count", telemetry.get("kp_turn_count")),
            _row("player_turn_count", telemetry.get("player_turn_count")),
            _row("rule_cue_count", telemetry.get("rule_cue_count")),
            _row("clue_discovered_count", telemetry.get("clue_discovered_count")),
            _row("clue_progression_present", telemetry.get("clue_progression_present")),
            _row("stopped_for_rule_adjudication", telemetry.get("stopped_for_rule_adjudication")),
            _row("stopped_for_dice", telemetry.get("stopped_for_dice")),
            _row("stopped_for_san_or_combat", telemetry.get("stopped_for_san_or_combat")),
            "</dl>",
            "</article>",
        )
    )


def _gallery_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "html": output_dir / "cyber-cricket-telemetry-diagnostic-gallery.html",
        "markdown": output_dir / "cyber-cricket-telemetry-diagnostic-gallery.md",
        "json": output_dir / "cyber-cricket-telemetry-diagnostic-gallery.json",
        "smoke_json": output_dir / "cyber-cricket-telemetry-diagnostic-gallery-smoke.json",
        "smoke_md": output_dir / "cyber-cricket-telemetry-diagnostic-gallery-smoke.md",
    }


def _validate_output_dir(path: Path) -> str | None:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        return "Production DB path is forbidden."
    if ".." in path.parts:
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
    return None


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "不调用 table-loop": "table-loop-not-called-zh",
        "review_enqueued": "review-boundary-field",
        "不入队 review": "review-not-enqueued-zh",
        "canonical_state_mutated": "canonical-boundary-field",
        "不修改 canonical state": "canonical-not-mutated-zh",
        "db_written": "db-boundary-field",
        "不写 DB": "db-not-written-zh",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "not_authoritative": "not-authoritative-field",
        "非权威状态": "not-authoritative-zh",
    }
    normalized = text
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


def _css() -> str:
    return """
:root {
  color: #211917;
  background: #f7eddc;
  font-family: Georgia, Cambria, serif;
}
body {
  margin: 0;
  background:
    radial-gradient(circle at 12% 10%, rgba(154, 77, 45, 0.28), transparent 28rem),
    radial-gradient(circle at 88% 8%, rgba(28, 102, 96, 0.26), transparent 28rem),
    linear-gradient(135deg, #fff8e8 0%, #e6cfaa 56%, #9c6d4e 100%);
}
.gallery {
  max-width: 1220px;
  margin: 0 auto;
  padding: 44px 24px 82px;
}
.hero, .panel, .card {
  background: rgba(255, 250, 239, 0.93);
  border: 1px solid rgba(63, 42, 28, 0.16);
  border-radius: 28px;
  box-shadow: 0 22px 58px rgba(63, 42, 28, 0.14);
}
.hero, .panel {
  margin-bottom: 20px;
  padding: 30px;
}
h1 {
  font-size: clamp(2.5rem, 6vw, 6rem);
  line-height: 0.92;
  margin: 0 0 14px;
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
.card {
  flex: 1 1 330px;
  padding: 20px;
}
.grid {
  display: grid;
  grid-template-columns: minmax(170px, 260px) 1fr;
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
""".strip()


if __name__ == "__main__":
    raise SystemExit(main())
