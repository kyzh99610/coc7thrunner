from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_product_readiness_checkpoint.md")


def test_product_readiness_checkpoint_covers_required_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "Selection Preview Chain",
        "Live Preview / Battle Report Chain",
        "no direct canonical mutation",
        "no auto approve",
        "no production agent=local",
        "artifact-only actors not canonical",
        "multi-round shadow preview",
        "review-gated progression",
        "not production AI sandbox",
        "Phase 15B",
        "Internal sandbox flow runbook",
    ]

    for phrase in required_phrases:
        assert phrase in text
