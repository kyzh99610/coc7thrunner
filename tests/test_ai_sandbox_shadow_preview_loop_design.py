from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_shadow_preview_loop_design.md")


def test_shadow_preview_loop_design_covers_required_boundaries() -> None:
    doc = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Shadow Preview Loop Prototype Design",
        "docs-only",
        "dev-only shadow preview loop prototype",
        "synthetic memory",
        "DB pre/post",
        "no canonical mutation",
        "no auto approve",
        "no table-loop",
        "localhost base_url",
        "max_rounds",
        "repeated_action_loop",
        "combat_or_san_required",
        "visible_summary_stale",
        "db_mutation_detected",
        "Phase 15N",
        "shadow loop prototype contract and ports",
    ]

    for phrase in required_phrases:
        assert phrase in doc
