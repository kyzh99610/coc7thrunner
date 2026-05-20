from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_non_provider_product_roadmap.md")


def test_ai_sandbox_non_provider_product_roadmap_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Non-Provider Product Roadmap",
        "manual provider smoke is optional evidence",
        "not blocker",
        "run artifact manifest",
        "run history",
        "pause/resume",
        "replay",
        "review handoff package",
        "no canonical mutation without review",
        "Phase 20B",
        "sandbox run artifact manifest and run history contract",
    )
    for phrase in required_phrases:
        assert phrase in text
