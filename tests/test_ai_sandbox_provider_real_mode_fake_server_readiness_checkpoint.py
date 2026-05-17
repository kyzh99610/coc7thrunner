from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_provider_real_mode_fake_server_readiness_checkpoint.md")


def test_provider_real_mode_fake_server_readiness_checkpoint_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Provider Real-Mode Fake-Server Readiness Checkpoint",
        "real-provider flag scaffold",
        "actual HTTP transport",
        "controlled fake HTTP server",
        "test HTTP server",
        "not real provider success",
        "Fake server call count = 3",
        "raw_provider_body_persisted=false",
        "no process manager",
        "no retry",
        "Phase 19I",
        "optional manual local provider one-round smoke",
        "If any preflight missing, skip",
    )
    for phrase in required_phrases:
        assert phrase in text
