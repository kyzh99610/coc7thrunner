from pathlib import Path


def test_non_provider_artifact_readiness_checkpoint_locks_phase_21_boundary() -> None:
    doc = Path("docs/ai_sandbox_non_provider_artifact_readiness_checkpoint.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Non-Provider Artifact Readiness Checkpoint",
        "run artifact manifest contract",
        "pause/resume checkpoint contract",
        "replay/export package contract",
        "review handoff package contract",
        "review handoff preview CLI",
        "review handoff HTML renderer",
        "visual smoke",
        "no DraftAction",
        "no review enqueue",
        "behavior memory update",
        "Phase 21A",
        "internal shell AI Sandbox landing page design",
    )

    for phrase in required_phrases:
        assert phrase in doc
