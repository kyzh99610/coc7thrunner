from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from scripts.evaluate_ai_sandbox_5round_mystery_coherence import (
    REPORT_JSON_NAME,
    REPORT_MD_NAME,
    ModelCoherenceInput,
    coherence_label,
    evaluate_5round_mystery_coherence,
    run,
)


def test_coherence_evaluator_loads_one_launcher_output(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    payload = _evaluate(run_dir, quality_dir)

    assert payload["model_results"][0]["completed_runs"] == 3


def test_coherence_evaluator_loads_one_quality_eval_output(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    payload = _evaluate(run_dir, quality_dir)

    assert payload["model_results"][0]["overall_investigation_quality_score"] == 94


def test_coherence_evaluator_aggregates_model_name(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    payload = _evaluate(run_dir, quality_dir)

    assert payload["model_results"][0]["model_name"] == "qwen2.5:1.5b"


def test_coherence_evaluator_records_rounds_requested(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    payload = _evaluate(run_dir, quality_dir)

    assert payload["model_results"][0]["rounds_requested"] == 5


def test_coherence_evaluator_computes_success_rate(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    payload = _evaluate(run_dir, quality_dir)

    assert payload["model_results"][0]["success_rate"] == 1.0


def test_coherence_evaluator_records_depth_labels(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    row = _evaluate(run_dir, quality_dir)["model_results"][0]

    assert row["continuity_depth_label"] == "continuity-supported"
    assert row["npc_memory_depth_label"] == "npc-memory-good-demo"
    assert row["clue_graph_depth_label"] == "clue-graph-good-demo"


def test_coherence_evaluator_records_quality_metrics(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    row = _evaluate(run_dir, quality_dir)["model_results"][0]

    assert row["overall_investigation_quality_score"] == 94
    assert row["repetition_count_total"] == 0
    assert row["clue_node_count_total"] == 13
    assert row["clue_edge_count_total"] == 17


def test_coherence_evaluator_preserves_raw_body_boundary(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    row = _evaluate(run_dir, quality_dir)["model_results"][0]

    assert row["raw_provider_body_persisted"] is False


def test_coherence_evaluator_labels_good_demo_for_strong_metrics(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")

    row = _evaluate(run_dir, quality_dir)["model_results"][0]

    assert row["coherence_label"] == "5round-coherence-good-demo"


def test_coherence_evaluator_labels_fragile_when_metrics_are_weak() -> None:
    assert (
        coherence_label(
            {
                "rounds_requested": 5,
                "completed_runs": 3,
                "success_rate": 1.0,
                "overall_depth_label": "basic-investigation",
                "overall_investigation_quality_score": 60,
                "overall_investigation_quality_label": "basic-continuity",
                "continuity_depth_label": "continuity-basic",
                "npc_memory_depth_label": "npc-memory-basic",
                "clue_graph_depth_label": "clue-graph-basic",
                "clue_node_count_total": 1,
                "clue_edge_count_total": 1,
                "repetition_count_total": 3,
                "forbidden_marker_hit_count": 0,
                "raw_provider_body_persisted": False,
            }
        )
        == "5round-coherence-fragile"
    )


def test_cli_writes_json_and_markdown(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")
    output_dir = tmp_path / "coherence"

    assert _run_cli(output_dir, run_dir, quality_dir) == 0

    assert (output_dir / REPORT_JSON_NAME).exists()
    assert (output_dir / REPORT_MD_NAME).exists()


def test_markdown_contains_required_review_text(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")
    output_dir = tmp_path / "coherence"

    _run_cli(output_dir, run_dir, quality_dir)
    markdown = (output_dir / REPORT_MD_NAME).read_text(encoding="utf-8")

    assert "AI Sandbox 5-round Mystery Coherence" in markdown
    assert "5轮谜团连贯性评估" in markdown
    assert "跑团失忆" in markdown
    assert "NPC claim follow-up" in markdown
    assert "clue graph support/challenge" in markdown


def test_artifacts_avoid_forbidden_markers(tmp_path: Path) -> None:
    run_dir, quality_dir = _write_model_artifacts(tmp_path, "qwen2.5:1.5b")
    output_dir = tmp_path / "coherence"

    _run_cli(output_dir, run_dir, quality_dir)
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (output_dir / REPORT_JSON_NAME, output_dir / REPORT_MD_NAME)
    )

    for marker in (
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
    ):
        assert marker not in combined


def test_source_has_no_production_db_service_imports() -> None:
    source = Path("scripts/evaluate_ai_sandbox_5round_mystery_coherence.py").read_text(
        encoding="utf-8"
    )
    import_lines = _import_lines(source)

    assert "database" not in import_lines
    assert "SessionLocal" not in import_lines


def test_source_has_no_review_approve_or_table_loop_imports() -> None:
    source = Path("scripts/evaluate_ai_sandbox_5round_mystery_coherence.py").read_text(
        encoding="utf-8"
    )
    import_lines = _import_lines(source)

    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines


def _evaluate(run_dir: Path, quality_dir: Path) -> dict[str, Any]:
    return evaluate_5round_mystery_coherence(
        (
            ModelCoherenceInput(
                run_dir=run_dir,
                quality_eval_dir=quality_dir,
                model_name="qwen2.5:1.5b",
                runtime_seconds=120.0,
            ),
        )
    )


def _run_cli(output_dir: Path, run_dir: Path, quality_dir: Path) -> int:
    return run(
        [
            "--output-dir",
            str(output_dir),
            "--run-dir",
            str(run_dir),
            "--quality-eval-dir",
            str(quality_dir),
            "--model-name",
            "qwen2.5:1.5b",
            "--runtime-seconds",
            "120",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--read-only-ack",
            "--no-provider-call",
            "--no-db-write",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
            "--no-behavior-memory",
        ],
        stdout=io.StringIO(),
    )


def _write_model_artifacts(tmp_path: Path, model_name: str) -> tuple[Path, Path]:
    run_dir = tmp_path / "run"
    quality_dir = tmp_path / "quality"
    run_dir.mkdir()
    quality_dir.mkdir()
    (run_dir / "ai-sandbox-real-provider-cyber-cricket-launcher-status.json").write_text(
        json.dumps(_launcher_status(model_name), ensure_ascii=False),
        encoding="utf-8",
    )
    (quality_dir / "ai-sandbox-investigation-quality-eval.json").write_text(
        json.dumps(_quality_eval(), ensure_ascii=False),
        encoding="utf-8",
    )
    for variant in ("fog-hotel", "locked-museum", "midnight-train"):
        variant_dir = run_dir / variant
        variant_dir.mkdir()
        (variant_dir / "generated-provider-full-auto-real-provider-manual-smoke-run.json").write_text(
            json.dumps(_run_payload(variant), ensure_ascii=False),
            encoding="utf-8",
        )
        (variant_dir / "generated-provider-full-auto-run-summary.md").write_text(
            (
                "# Public summary\n\n"
                "- clue continuity carries the ticket clue into later rounds.\n"
                "- NPC claim follow-up checks the witness statement.\n"
                "- clue graph support/challenge links the claim to public evidence.\n"
            ),
            encoding="utf-8",
        )
    return run_dir, quality_dir


def _launcher_status(model_name: str) -> dict[str, Any]:
    return {
        "provider_model": model_name,
        "max_rounds": 5,
        "completed_runs": 3,
        "success_rate": 1.0,
        "stop_reason_counts": {"max_rounds_reached": 3},
        "overall_depth_label": "good-demo-investigation",
        "continuity_depth_label": "continuity-supported",
        "npc_memory_depth_label": "npc-memory-good-demo",
        "clue_graph_depth_label": "clue-graph-good-demo",
        "repetition_count_total": 0,
        "open_question_count_total": 3,
        "clue_thread_count_total": 7,
        "possible_contradiction_count_total": 3,
        "named_npc_count_total": 9,
        "npc_claim_count_total": 7,
        "clue_node_count_total": 13,
        "clue_edge_count_total": 17,
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _quality_eval() -> dict[str, Any]:
    return {
        "overall_investigation_quality_score": 94,
        "overall_investigation_quality_label": "good-demo-continuity",
        "metrics_summary": {
            "clue_graph_coherence_score_avg": 100,
            "npc_claim_attribution_score_avg": 97,
            "npc_claim_followup_score_avg": 88,
            "npc_contradiction_linkage_score_avg": 70,
            "clue_dependency_score_avg": 99,
            "orphan_clue_penalty_avg": 94,
        },
    }


def _run_payload(variant: str) -> dict[str, Any]:
    return {
        "variant": variant,
        "total_provider_call_count": 12,
        "retry_count": 0,
        "raw_provider_body_persisted": False,
    }


def _import_lines(source: str) -> str:
    return "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )
