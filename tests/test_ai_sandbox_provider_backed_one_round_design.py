from __future__ import annotations

from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_provider_backed_one_round_design.md"
)


def test_provider_backed_one_round_design_documents_required_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Provider-Backed One-Round Design",
        "one round",
        "1 AI KP + 2 AI PL",
        "fake generated scenario",
        "fake generated party",
        "actual HTTP transport",
        "dry-run adapter",
        "raw provider body never persisted",
        "PL must not receive KP-only truth",
        "Stop on first unsafe event",
        "no DraftAction",
        "no ReviewedAction",
        "no authoritative action",
        "artifact-only",
        "Phase 19B",
        "provider-backed one-round scaffold with mocked transport tests",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
