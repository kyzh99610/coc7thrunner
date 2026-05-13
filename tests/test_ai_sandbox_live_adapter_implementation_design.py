from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_live_adapter_implementation_design.md")


def test_live_adapter_implementation_design_contains_required_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Live Adapter Implementation Design",
        "read-only DB probe adapter",
        "visible summary export adapter",
        "localhost dry-run client adapter",
        "collector adapter",
        "artifact adapter",
        "max_rounds=1",
        "no process manager",
        "no auto approve",
        "no table-loop",
        "no review enqueue",
        "DB pre/post mandatory",
        "player secret boundary",
        "Phase 16A",
        "read-only DB probe adapter implementation design/test scaffold",
    )

    for phrase in required_phrases:
        assert phrase in text
