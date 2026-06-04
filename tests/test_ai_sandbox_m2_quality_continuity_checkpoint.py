from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_m2_quality_continuity_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "M2-quality continuity checkpoint",
        "M2-quality 调查连续性检查点",
        "e98da36d",
        "good-demo-investigation",
        "continuity-supported",
        "good-demo-continuity",
        "overall score=95",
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
