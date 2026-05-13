from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_fake_live_shadow_loop_readiness_checkpoint.md")


def test_fake_live_shadow_loop_readiness_checkpoint_contains_required_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required = (
        "AI Sandbox Fake Live Shadow Loop Readiness Checkpoint",
        "fake-adapter",
        "AiSandboxLiveShadowLoopService",
        "ai_sandbox_live_shadow_loop_preview",
        "visual_smoke_sandbox_live_shadow_loop",
        "allow_localhost_provider",
        "localhost base-url",
        "live-adapter-fake",
        "1280x720",
        "no real DB read",
        "no real localhost shim/provider call",
        "real adapter implementation design",
        "max_rounds=1",
        "docs-only first",
    )
    for phrase in required:
        assert phrase in text
