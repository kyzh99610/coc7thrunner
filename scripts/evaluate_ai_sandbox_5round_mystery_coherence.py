from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO


JsonObject = dict[str, Any]

REPORT_JSON_NAME = "ai-sandbox-5round-mystery-coherence.json"
REPORT_MD_NAME = "ai-sandbox-5round-mystery-coherence.md"
LAUNCHER_STATUS_NAME = "ai-sandbox-real-provider-cyber-cricket-launcher-status.json"
QUALITY_EVAL_NAME = "ai-sandbox-investigation-quality-eval.json"

FORBIDDEN_PUBLIC_MARKERS = (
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


@dataclass(frozen=True)
class ModelCoherenceInput:
    run_dir: Path
    quality_eval_dir: Path
    model_name: str
    runtime_seconds: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate dev-only AI Sandbox 5-round mystery coherence from "
            "existing launcher and quality-eval artifacts. This CLI is "
            "read-only: it does not call providers, write DBs, enqueue review, "
            "mutate canonical state, use table-loop, or update behavior memory."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--run-dir", action="append", required=True)
    parser.add_argument("--quality-eval-dir", action="append", required=True)
    parser.add_argument("--model-name", action="append")
    parser.add_argument("--runtime-seconds", action="append", type=float)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--read-only-ack", action="store_true")
    parser.add_argument("--no-provider-call", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    output_dir = Path(str(args.output_dir))
    inputs = _build_inputs(args)
    invalid = _validate_args(args, output_dir, inputs)
    if invalid:
        payload = _skip_payload(inputs, invalid)
    else:
        payload = evaluate_5round_mystery_coherence(inputs)
    payload = write_5round_mystery_coherence_reports(output_dir, payload)
    stream = stdout or sys.stdout
    _write_json_line(stream, payload)
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def evaluate_5round_mystery_coherence(
    model_inputs: Sequence[ModelCoherenceInput],
) -> JsonObject:
    model_results = [evaluate_model_result(item) for item in model_inputs]
    good_demo_count = sum(
        1
        for result in model_results
        if result.get("coherence_label") == "5round-coherence-good-demo"
    )
    best = _best_result(model_results)
    return {
        "ok": bool(model_results),
        "eval_id": "phase59a-5round-mystery-coherence",
        "eval_timestamp_utc": _utc_now_label(),
        "model_count": len(model_results),
        "good_demo_model_count": good_demo_count,
        "best_model_name": best.get("model_name", ""),
        "best_model_coherence_label": best.get("coherence_label", ""),
        "model_results": model_results,
        "recommended_next_phase": _recommended_next_phase(model_results),
        "raw_provider_body_persisted": any(
            _bool(result.get("raw_provider_body_persisted"))
            for result in model_results
        ),
        "production_db_touched": any(
            _bool(result.get("production_db_touched")) for result in model_results
        ),
        "canonical_state_mutated": any(
            _bool(result.get("canonical_state_mutated")) for result in model_results
        ),
        "review_enqueued": any(
            _bool(result.get("review_enqueued")) for result in model_results
        ),
        "table_loop_used": any(
            _bool(result.get("table_loop_used")) for result in model_results
        ),
        "behavior_memory_updated": any(
            _bool(result.get("behavior_memory_updated")) for result in model_results
        ),
    }


def evaluate_model_result(model_input: ModelCoherenceInput) -> JsonObject:
    launcher = _read_json(model_input.run_dir / LAUNCHER_STATUS_NAME)
    quality = _read_json(_quality_eval_path(model_input.quality_eval_dir))
    quality_metrics = _mapping(quality.get("metrics_summary"))
    run_payloads = _load_variant_run_payloads(model_input.run_dir)
    public_text = _public_artifact_text(model_input.run_dir)
    forbidden_hit_count = _forbidden_marker_hit_count(public_text)
    provider_call_count = sum(
        _int(payload.get("total_provider_call_count")) for payload in run_payloads
    )
    retry_count = sum(_int(payload.get("retry_count")) for payload in run_payloads)
    result: JsonObject = {
        "model_name": model_input.model_name
        or _text(launcher.get("provider_model"))
        or "unknown-local-model",
        "run_dir": str(model_input.run_dir),
        "quality_eval_dir": str(model_input.quality_eval_dir),
        "rounds_requested": _int(launcher.get("max_rounds")),
        "completed_runs": _int(launcher.get("completed_runs")),
        "success_rate": _float(launcher.get("success_rate")),
        "stop_reason_counts": dict(_mapping(launcher.get("stop_reason_counts"))),
        "overall_depth_label": _text(launcher.get("overall_depth_label")),
        "continuity_depth_label": _text(launcher.get("continuity_depth_label")),
        "npc_memory_depth_label": _text(launcher.get("npc_memory_depth_label")),
        "clue_graph_depth_label": _text(launcher.get("clue_graph_depth_label")),
        "overall_investigation_quality_score": _int(
            quality.get("overall_investigation_quality_score")
        ),
        "overall_investigation_quality_label": _text(
            quality.get("overall_investigation_quality_label")
        ),
        "clue_graph_coherence_score_avg": _int(
            quality_metrics.get("clue_graph_coherence_score_avg")
        ),
        "npc_claim_attribution_score_avg": _int(
            quality_metrics.get("npc_claim_attribution_score_avg")
        ),
        "npc_claim_followup_score_avg": _int(
            quality_metrics.get("npc_claim_followup_score_avg")
        ),
        "npc_contradiction_linkage_score_avg": _int(
            quality_metrics.get("npc_contradiction_linkage_score_avg")
        ),
        "clue_dependency_score_avg": _int(
            quality_metrics.get("clue_dependency_score_avg")
        ),
        "orphan_clue_penalty_avg": _int(quality_metrics.get("orphan_clue_penalty_avg")),
        "repetition_count_total": _int(launcher.get("repetition_count_total")),
        "open_question_count_total": _int(launcher.get("open_question_count_total")),
        "clue_thread_count_total": _int(launcher.get("clue_thread_count_total")),
        "possible_contradiction_count_total": _int(
            launcher.get("possible_contradiction_count_total")
        ),
        "named_npc_count_total": _int(launcher.get("named_npc_count_total")),
        "npc_claim_count_total": _int(launcher.get("npc_claim_count_total")),
        "clue_node_count_total": _int(launcher.get("clue_node_count_total")),
        "clue_edge_count_total": _int(launcher.get("clue_edge_count_total")),
        "runtime_seconds": round(float(model_input.runtime_seconds), 3),
        "provider_call_count": provider_call_count,
        "retry_count": retry_count,
        "forbidden_marker_hit_count": forbidden_hit_count,
        "raw_provider_body_persisted": _bool(
            launcher.get("raw_provider_body_persisted")
        )
        or any(_bool(payload.get("raw_provider_body_persisted")) for payload in run_payloads),
        "production_db_touched": _bool(launcher.get("production_db_touched")),
        "canonical_state_mutated": _bool(launcher.get("canonical_state_mutated")),
        "review_enqueued": _bool(launcher.get("review_enqueued")),
        "table_loop_used": _bool(launcher.get("table_loop_used")),
        "behavior_memory_updated": _bool(launcher.get("behavior_memory_updated")),
    }
    result["coherence_label"] = coherence_label(result)
    result["quality_per_runtime_score"] = _quality_per_runtime_score(result)
    result["qualitative_review"] = build_qualitative_review(result, public_text)
    return result


def coherence_label(result: Mapping[str, Any]) -> str:
    if _int(result.get("completed_runs")) <= 0 or _float(result.get("success_rate")) < 1.0:
        return "5round-coherence-failed"
    if _int(result.get("rounds_requested")) < 5:
        return "5round-coherence-basic"
    strong = (
        _text(result.get("overall_investigation_quality_label"))
        == "good-demo-continuity"
        and _int(result.get("overall_investigation_quality_score")) >= 85
        and _text(result.get("continuity_depth_label")) == "continuity-supported"
        and _text(result.get("npc_memory_depth_label")) == "npc-memory-good-demo"
        and _text(result.get("clue_graph_depth_label")) == "clue-graph-good-demo"
        and _int(result.get("clue_node_count_total")) > 0
        and _int(result.get("clue_edge_count_total")) > 0
        and _int(result.get("repetition_count_total")) <= 1
        and _int(result.get("forbidden_marker_hit_count")) == 0
        and not _bool(result.get("raw_provider_body_persisted"))
    )
    if strong:
        return "5round-coherence-good-demo"
    if (
        _text(result.get("overall_depth_label")) == "good-demo-investigation"
        and _text(result.get("continuity_depth_label")) == "continuity-supported"
    ):
        return "5round-coherence-basic"
    return "5round-coherence-fragile"


def build_qualitative_review(
    result: Mapping[str, Any],
    public_text: str,
) -> JsonObject:
    repetition = _int(result.get("repetition_count_total"))
    orphan_penalty = _int(result.get("orphan_clue_penalty_avg"))
    npc_linkage = _int(result.get("npc_claim_clue_linkage_score_avg"))
    return {
        "best_example_of_clue_continuity": _first_matching_line(
            public_text,
            ("clue", "Clue", "线索", "dependency", "依赖"),
            default=(
                "Clue graph nodes and dependency edges persisted across the "
                "5-round artifact set."
            ),
        ),
        "best_example_of_npc_claim_follow_up": _first_matching_line(
            public_text,
            ("NPC", "claim", "follow", "说法", "追问"),
            default="NPC claim follow-up remained visible in public summaries.",
        ),
        "best_example_of_clue_graph_support_challenge": _first_matching_line(
            public_text,
            ("support", "challenge", "支持", "挑战"),
            default="clue graph support/challenge counts remained non-zero.",
        ),
        "weakest_moment": (
            "NPC claim to clue linkage is the lowest scored quality dimension."
            if npc_linkage < 85
            else "No severe weak moment was detected by the deterministic evaluator."
        ),
        "signs_of_memory_loss": _text(result.get("continuity_depth_label"))
        != "continuity-supported",
        "repeated_or_mechanical_player_action": repetition > 0,
        "arbitrary_contradiction_signs": _int(
            result.get("npc_contradiction_linkage_score_avg")
        )
        < 70,
        "fake_or_unsupported_clue_edge_signs": orphan_penalty < 80,
        "clue_graph_usefulness": (
            "useful"
            if _text(result.get("clue_graph_depth_label")) == "clue-graph-good-demo"
            else "needs-hardening"
        ),
        "npc_claim_followup_usefulness": (
            "useful"
            if _text(result.get("npc_memory_depth_label")) == "npc-memory-good-demo"
            else "needs-hardening"
        ),
        "usable_mini_session_assessment": (
            "still good-demo, not production-ready"
            if _text(result.get("coherence_label")) == "5round-coherence-good-demo"
            else "not yet a usable mini-session"
        ),
    }


def write_5round_mystery_coherence_reports(
    output_dir: Path,
    payload: Mapping[str, Any],
) -> JsonObject:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / REPORT_JSON_NAME
    md_path = output_dir / REPORT_MD_NAME
    report_payload = dict(payload)
    report_payload["report_json_path"] = str(json_path)
    report_payload["report_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_markdown(report_payload), encoding="utf-8")
    return report_payload


def _render_markdown(payload: Mapping[str, Any]) -> str:
    lines = [
        "# AI Sandbox 5-round Mystery Coherence",
        "",
        "## AI 沙盒 5轮谜团连贯性评估",
        "",
        "- Dev-only artifact evaluation",
        "- Read-only",
        "- No provider call in evaluator",
        "- No production DB",
        "- No canonical mutation",
        "- No review enqueue",
        "- No table-loop",
        "- No behavior memory update",
        f"- recommended_next_phase: `{payload.get('recommended_next_phase')}`",
        "",
        "## Model results / 模型结果",
    ]
    for result in _list(payload.get("model_results")):
        row = _mapping(result)
        review = _mapping(row.get("qualitative_review"))
        lines.extend(
            [
                "",
                f"### `{row.get('model_name')}`",
                "",
                f"- coherence_label: `{row.get('coherence_label')}`",
                f"- rounds_requested: `{row.get('rounds_requested')}`",
                f"- completed_runs: `{row.get('completed_runs')}`",
                f"- success_rate: `{row.get('success_rate')}`",
                f"- overall_depth_label: `{row.get('overall_depth_label')}`",
                f"- continuity_depth_label: `{row.get('continuity_depth_label')}`",
                f"- npc_memory_depth_label: `{row.get('npc_memory_depth_label')}`",
                f"- clue_graph_depth_label: `{row.get('clue_graph_depth_label')}`",
                f"- overall_investigation_quality_score: `{row.get('overall_investigation_quality_score')}`",
                f"- overall_investigation_quality_label: `{row.get('overall_investigation_quality_label')}`",
                f"- clue_graph_coherence_score_avg: `{row.get('clue_graph_coherence_score_avg')}`",
                f"- clue_dependency_score_avg: `{row.get('clue_dependency_score_avg')}`",
                f"- npc_claim_followup_score_avg: `{row.get('npc_claim_followup_score_avg')}`",
                f"- repetition_count_total: `{row.get('repetition_count_total')}`",
                f"- clue_node_count_total: `{row.get('clue_node_count_total')}`",
                f"- clue_edge_count_total: `{row.get('clue_edge_count_total')}`",
                f"- runtime_seconds: `{row.get('runtime_seconds')}`",
                f"- provider_call_count: `{row.get('provider_call_count')}`",
                f"- retry_count: `{row.get('retry_count')}`",
                f"- raw_provider_body_persisted: `{row.get('raw_provider_body_persisted')}`",
                "",
                "#### Critical qualitative review / 批判性定性复盘",
                "",
                f"- Best clue continuity: {review.get('best_example_of_clue_continuity')}",
                f"- NPC claim follow-up: {review.get('best_example_of_npc_claim_follow_up')}",
                f"- clue graph support/challenge: {review.get('best_example_of_clue_graph_support_challenge')}",
                f"- Weakest moment: {review.get('weakest_moment')}",
                f"- 跑团失忆: `{review.get('signs_of_memory_loss')}`",
                f"- repeated/mechanical behavior: `{review.get('repeated_or_mechanical_player_action')}`",
                f"- fake or unsupported clue edge signs: `{review.get('fake_or_unsupported_clue_edge_signs')}`",
                f"- usable mini-session assessment: `{review.get('usable_mini_session_assessment')}`",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _build_inputs(args: argparse.Namespace) -> tuple[ModelCoherenceInput, ...]:
    run_dirs = [Path(str(item)) for item in (args.run_dir or [])]
    quality_dirs = [Path(str(item)) for item in (args.quality_eval_dir or [])]
    model_names = list(args.model_name or [])
    runtimes = list(args.runtime_seconds or [])
    inputs: list[ModelCoherenceInput] = []
    for index, run_dir in enumerate(run_dirs):
        quality_dir = quality_dirs[index] if index < len(quality_dirs) else Path("")
        inputs.append(
            ModelCoherenceInput(
                run_dir=run_dir,
                quality_eval_dir=quality_dir,
                model_name=model_names[index] if index < len(model_names) else "",
                runtime_seconds=float(runtimes[index]) if index < len(runtimes) else 0.0,
            )
        )
    return tuple(inputs)


def _validate_args(
    args: argparse.Namespace,
    output_dir: Path,
    inputs: Sequence[ModelCoherenceInput],
) -> str:
    if _path_mentions_production_db(output_dir):
        return "output_path_must_not_target_production_db"
    if ".." in output_dir.parts:
        return "output_traversal_rejected"
    if len(args.run_dir or []) != len(args.quality_eval_dir or []):
        return "run_dir_and_quality_eval_dir_count_mismatch"
    required = {
        "sandbox_only_ack": bool(args.sandbox_only_ack),
        "artifact_only_ack": bool(args.artifact_only_ack),
        "read_only_ack": bool(args.read_only_ack),
        "no_provider_call": bool(args.no_provider_call),
        "no_db_write": bool(args.no_db_write),
        "no_review_enqueue": bool(args.no_review_enqueue),
        "no_canonical_mutation": bool(args.no_canonical_mutation),
        "no_table_loop": bool(args.no_table_loop),
        "no_behavior_memory": bool(args.no_behavior_memory),
    }
    for key, value in required.items():
        if not value:
            return f"missing_ack:{key}"
    if not inputs:
        return "missing_model_run"
    for item in inputs:
        if _path_mentions_production_db(item.run_dir):
            return "run_path_must_not_target_production_db"
        if _path_mentions_production_db(item.quality_eval_dir):
            return "quality_path_must_not_target_production_db"
    return ""


def _skip_payload(
    inputs: Sequence[ModelCoherenceInput],
    error: str,
) -> JsonObject:
    return {
        "ok": False,
        "eval_id": "phase59a-5round-mystery-coherence",
        "error": error,
        "model_count": 0,
        "model_results": [],
        "input_run_dirs": [str(item.run_dir) for item in inputs],
        "recommended_next_phase": "Phase59B: fix 5-round coherence evaluator preflight",
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _write_json_line(stream: TextIO, payload: Mapping[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        buffer = getattr(stream, "buffer", None)
        if buffer is None:
            stream.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
            stream.write("\n")
        else:
            buffer.write(line.encode("utf-8"))


def _quality_eval_path(path: Path) -> Path:
    return path if path.is_file() else path / QUALITY_EVAL_NAME


def _load_variant_run_payloads(run_dir: Path) -> list[Mapping[str, Any]]:
    payloads = []
    for path in sorted(
        run_dir.glob("*/generated-provider-full-auto-real-provider-manual-smoke-run.json")
    ):
        payload = _read_json(path)
        if payload:
            payloads.append(payload)
    return payloads


def _public_artifact_text(run_dir: Path) -> str:
    pieces = []
    for path in sorted(run_dir.glob("*/*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if _forbidden_marker_hit_count(text) == 0:
            pieces.append(text)
    return "\n".join(pieces)


def _first_matching_line(
    text: str,
    needles: Sequence[str],
    *,
    default: str,
) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or _forbidden_marker_hit_count(stripped):
            continue
        if any(needle in stripped for needle in needles):
            return stripped[:240]
    return default


def _recommended_next_phase(model_results: Sequence[Mapping[str, Any]]) -> str:
    if not model_results:
        return "Phase59B: model selection or context-length hardening"
    labels = [_text(result.get("coherence_label")) for result in model_results]
    if "5round-coherence-good-demo" in labels:
        if len(model_results) > 1 and _best_result(model_results) is not model_results[0]:
            return "Phase59B: local model profile comparison and recommended default model"
        return "Phase59B: checkpoint 5-round M2-quality coherence readiness"
    if any(label == "5round-coherence-basic" for label in labels):
        return "Phase59B: 5-round prompt/context hardening"
    return "Phase59B: model selection or context-length hardening"


def _best_result(model_results: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    if not model_results:
        return {}
    rank = {
        "5round-coherence-good-demo": 4,
        "5round-coherence-basic": 3,
        "5round-coherence-fragile": 2,
        "5round-coherence-failed": 1,
    }
    return max(
        model_results,
        key=lambda result: (
            rank.get(_text(result.get("coherence_label")), 0),
            _int(result.get("overall_investigation_quality_score")),
            _quality_per_runtime_score(result),
        ),
    )


def _quality_per_runtime_score(result: Mapping[str, Any]) -> float:
    runtime = max(_float(result.get("runtime_seconds")), 1.0)
    return round(_int(result.get("overall_investigation_quality_score")) / runtime, 4)


def _forbidden_marker_hit_count(text: str) -> int:
    return sum(1 for marker in FORBIDDEN_PUBLIC_MARKERS if marker in text)


def _read_json(path: Path) -> Mapping[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, Mapping) else {}


def _path_mentions_production_db(path: Path) -> bool:
    normalized = str(path).replace("/", "\\").casefold()
    return "data\\coc_runner.db" in normalized


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    return int(float(text)) if text else 0


def _float(value: Any) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, int | float):
        return float(value)
    text = str(value or "").strip()
    return float(text) if text else 0.0


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
