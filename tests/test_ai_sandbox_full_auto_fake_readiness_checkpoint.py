from __future__ import annotations

from pathlib import Path


def test_full_auto_fake_readiness_checkpoint_records_required_boundaries() -> None:
    doc = Path("docs/ai_sandbox_full_auto_fake_readiness_checkpoint.md").read_text(
        encoding="utf-8"
    )

    required = (
        "AI Sandbox Full-Auto Fake Readiness Checkpoint",
        "full-auto run contract",
        "generated scenario contract",
        "generated party contract",
        "synthetic sandbox state",
        "deterministic fake-model full-auto loop service",
        "fake-model full-auto CLI preview",
        "HTML report renderer",
        "visual smoke",
        "1 AI KP",
        "2–4 AI PL",
        "non-authoritative",
        "review-gated handoff",
        "Phase 19A",
        "local provider-backed one-round autonomous sandbox design",
    )
    for phrase in required:
        assert phrase in doc
