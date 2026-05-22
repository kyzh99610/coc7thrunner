from pathlib import Path


def test_internal_shell_route_scaffold_design_locks_minimal_safe_plan() -> None:
    doc = Path("docs/ai_sandbox_internal_shell_route_scaffold_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Internal Shell Route Scaffold Design",
        "docs/design-only",
        "enable_internal_ai_sandbox_shell",
        "default false",
        "GET-only render route",
        "/app/internal/ai-sandbox",
        "build_sample_artifact_browser_view_model",
        "AiSandboxInternalShellViewModelAdapter",
        "No POST routes",
        "no file reads",
        "no review enqueue",
        "no canonical mutation",
        "disabled by default",
        "Phase 21J",
        "dev-only AI Sandbox internal shell GET route scaffold",
    )

    for phrase in required_phrases:
        assert phrase in doc
