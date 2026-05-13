from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_fake_shadow_loop_readiness_checkpoint.md")


def test_fake_shadow_loop_readiness_checkpoint_contains_required_guardrails() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Fake Shadow Loop Readiness Checkpoint",
        "fake-port",
        "AiSandboxShadowLoopService",
        "AiSandboxShadowLoopArtifactRenderer",
        "ai_sandbox_shadow_loop_preview",
        "visual_smoke_sandbox_shadow_loop",
        "max_rounds_reached",
        "db_unchanged=true",
        "1280x720",
        "no live provider call",
        "no real DB read",
        "dev-only live dry-run shadow loop design",
        "Phase 15T",
        "docs-only first",
    )

    for phrase in required_phrases:
        assert phrase in text
