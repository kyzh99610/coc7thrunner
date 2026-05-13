from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_live_shadow_loop_design.md")


def test_live_shadow_loop_design_contains_required_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Dev-Only Live Shadow Loop Design",
        "docs-only",
        "localhost base URL",
        "allow_localhost_provider",
        "DB pre-check",
        "DB post-check",
        "no canonical mutation",
        "no auto approve",
        "no table-loop",
        "synthetic memory digest",
        "visible_summary_stale",
        "db_mutation_detected",
        "combat_or_san_required",
        "repeated_action_loop",
        "no process manager",
        "Phase 15U",
        "live shadow loop adapter contract",
    )

    for phrase in required_phrases:
        assert phrase in text
