from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_product_ui_design.md")


def test_product_ui_design_covers_required_flow_and_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Product UI Design",
        "human-readable first",
        "artifact-only vs canonical state",
        "Scenario Selection",
        "AI Investigator / Party Setup",
        "Model / Runtime Check",
        "Single-Round Sandbox Preview",
        "Battle Report / Observer View",
        "no auto approve",
        "Production agent=local remains disabled",
        "artifact-only preview, not canonical actors",
        "Phase 15D",
        "Dev-only AI Sandbox landing page artifact",
    ]

    for phrase in required_phrases:
        assert phrase in text
