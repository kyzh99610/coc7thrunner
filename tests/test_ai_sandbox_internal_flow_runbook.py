from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_internal_flow_runbook.md")


def test_internal_flow_runbook_covers_required_commands_and_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Internal Flow Runbook",
        "Selection Preview",
        "Selection HTML",
        "Selection Visual Smoke",
        "llama-server",
        "--reasoning off",
        "dev-only shim",
        "Live Preview",
        "Battle Report HTML",
        "Battle Report Visual Smoke",
        "DB post-check equals pre-check",
        "PYTHONIOENCODING=utf-8",
        "--basetemp build-artifacts\\pytest-tmp",
        "no auto approve",
        "no table-loop",
        "no authoritative mutation",
        "do not stage artifacts",
    ]

    for phrase in required_phrases:
        assert phrase in text
