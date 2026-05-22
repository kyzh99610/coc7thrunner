from pathlib import Path


def test_internal_shell_route_visual_readiness_checkpoint_locks_electron_boundary() -> None:
    doc = Path(
        "docs/ai_sandbox_internal_shell_route_visual_readiness_checkpoint.md"
    ).read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Internal Shell Route Visual Readiness Checkpoint",
        "explicit internal flag",
        "/app/internal/ai-sandbox",
        "GET-only",
        "route source visual smoke",
        "disabled default route",
        "no POST endpoint",
        "Electron smoke target URL",
        "Do not change Electron default route",
        "no review enqueue",
        "no canonical mutation",
        "Phase 21M",
    )

    for phrase in required_phrases:
        assert phrase in doc
