from pathlib import Path


def test_internal_shell_route_component_design_locks_design_boundary() -> None:
    doc = Path("docs/ai_sandbox_internal_shell_route_component_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Internal Shell Route and Component Implementation Design",
        "docs/design-only",
        "dev-only internal shell route",
        "hidden behind explicit internal flag",
        "build_sample_artifact_browser_view_model",
        "SafetyBoundaryCards",
        "ArtifactBrowserTable",
        "ReviewHandoffPreviewPanel",
        "No canonical mutation",
        "No review enqueue",
        "Disabled until explicit preflight",
        "not DraftAction",
        "Phase 21G",
        "component/view-model adapter contract",
    )

    for phrase in required_phrases:
        assert phrase in doc
