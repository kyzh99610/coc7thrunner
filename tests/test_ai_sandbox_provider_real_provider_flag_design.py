from __future__ import annotations

from pathlib import Path


def test_provider_real_provider_flag_design_captures_gate_boundaries() -> None:
    text = Path("docs/ai_sandbox_provider_real_provider_flag_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Provider Real-Provider Flag Design",
        "--mock-provider",
        "--real-provider",
        "Exactly one",
        "--localhost-endpoint-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "Raw body must never be persisted",
        "Stop on first unsafe event",
        "KP failure skips PLs",
        "PL1 failure skips PL2",
        "Phase 19F-impl",
        "real-provider flag scaffold with fake HTTP server tests",
    )
    for phrase in required_phrases:
        assert phrase in text
