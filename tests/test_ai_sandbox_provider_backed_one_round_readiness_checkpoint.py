from __future__ import annotations

from pathlib import Path


def test_provider_backed_one_round_readiness_checkpoint_captures_boundaries() -> None:
    text = Path(
        "docs/ai_sandbox_provider_backed_one_round_readiness_checkpoint.md"
    ).read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Provider-Backed One-Round Readiness Checkpoint",
        "mocked provider outputs",
        "1 AI KP + 2 AI PL",
        "raw provider body never persisted",
        "no DB write",
        "no process manager",
        "no retry",
        "artifact-only",
        "non-authoritative",
        "Phase 19F",
        "optional manual local provider one-round smoke",
        "If any preflight missing, skip",
    )
    for phrase in required_phrases:
        assert phrase in text
