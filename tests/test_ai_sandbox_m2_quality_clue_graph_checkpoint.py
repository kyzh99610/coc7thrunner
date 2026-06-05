from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_m2_quality_clue_graph_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "M2-quality clue graph checkpoint",
        "M2-quality 线索图一致性检查点",
        "194e5a93",
        "clue-graph-good-demo",
        "clue_node_count_total=13",
        "clue_edge_count_total=17",
        "npc_claim_support_edge_count_total=1",
        "npc_claim_challenge_edge_count_total=6",
        "open_question_clue_link_count_total=3",
        "overall_investigation_quality_score=94",
        "good-demo-continuity",
        "continuity-supported",
        "npc-memory-good-demo",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "What this milestone means",
        "What this milestone does NOT mean",
        "Stop doing for now",
        "Next options",
    ]

    for phrase in required_phrases:
        assert phrase in text


def test_checkpoint_doc_avoids_forbidden_markers() -> None:
    text = _doc_text()

    forbidden_markers = [
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "canonical_progression",
    ]

    for marker in forbidden_markers:
        assert marker not in text


def _doc_text() -> str:
    return DOC_PATH.read_text(encoding="utf-8")
