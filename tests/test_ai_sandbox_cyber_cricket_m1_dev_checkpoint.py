from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_cyber_cricket_m1_dev_checkpoint.md")


def test_checkpoint_doc_exists() -> None:
    assert DOC_PATH.exists()


def test_checkpoint_doc_contains_required_milestone_text() -> None:
    text = _doc_text()

    required_phrases = [
        "Cyber-cricket M1-dev checkpoint",
        "塞博斗蛐蛐 M1-dev 检查点",
        "fdfeca2d feat: add real-provider cyber-cricket dev launcher",
        "launcher_completed=true",
        "success_rate=1.0",
        "max_rounds_reached",
        "basic-investigation",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
        "What M1-dev means",
        "What M1-dev does NOT mean",
        "Stop doing for now",
        "Next milestone options",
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
