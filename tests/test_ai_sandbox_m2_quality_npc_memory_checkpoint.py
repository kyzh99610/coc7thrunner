from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_m2_quality_npc_memory_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "M2-quality NPC memory checkpoint",
        "M2-quality NPC 说法记忆检查点",
        "9989b991",
        "npc-memory-good-demo",
        "named_npc_count_total=9",
        "npc_claim_count_total=7",
        "npc_claim_followup_count_total=6",
        "npc_claim_possible_contradiction_count_total=3",
        "overall_investigation_quality_score=94",
        "npc_claim_attribution_score_avg=97",
        "npc_claim_followup_score_avg=88",
        "npc_contradiction_linkage_score_avg=70",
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
