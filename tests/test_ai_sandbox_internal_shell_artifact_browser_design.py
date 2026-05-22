from pathlib import Path


def test_internal_shell_artifact_browser_design_locks_browser_boundary() -> None:
    doc = Path("docs/ai_sandbox_internal_shell_artifact_browser_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox Internal Shell Artifact Browser Design",
        "artifact browser",
        "source mode",
        "safety badges",
        "run JSON",
        "HTML report",
        "review handoff package",
        "no review enqueue",
        "no canonical mutation",
        "Phase 21C",
        "artifact browser item contract",
    )

    for phrase in required_phrases:
        assert phrase in doc
