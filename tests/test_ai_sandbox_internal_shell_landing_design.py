from pathlib import Path


def test_internal_shell_landing_design_locks_artifact_only_boundary() -> None:
    doc = Path("docs/ai_sandbox_internal_shell_landing_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Internal Shell Landing Page Design",
        "artifact-only",
        "non-authoritative",
        "no canonical mutation",
        "Safety Boundary Cards",
        "Available Sandbox Modes",
        "Artifact Browser",
        "Run Launcher",
        "Run History",
        "Observer Report Viewer",
        "Review Handoff Viewer",
        "not DraftAction",
        "no review enqueue",
        "Phase 21B",
        "internal shell artifact browser contract",
    )

    for phrase in required_phrases:
        assert phrase in doc
