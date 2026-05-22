from pathlib import Path


def test_internal_shell_route_readiness_checkpoint_locks_route_boundary() -> None:
    doc = Path("docs/ai_sandbox_internal_shell_route_readiness_checkpoint.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Internal Shell Route Readiness Checkpoint",
        "landing page design",
        "artifact browser design/contract",
        "static HTML mock",
        "static mock visual smoke",
        "component/view-model adapter",
        "Phase 21I",
        "dev-only internal shell route scaffold implementation",
        "hidden behind explicit internal flag",
        "no file reads",
        "no review enqueue",
        "no canonical mutation",
        "disabled actions inert",
    )

    for phrase in required_phrases:
        assert phrase in doc
