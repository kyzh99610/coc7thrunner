from pathlib import Path


def test_internal_shell_routing_architecture_audit_locks_boundary() -> None:
    doc = Path(
        "docs/ai_sandbox_internal_shell_routing_architecture_audit.md"
    ).read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Internal Shell Routing Architecture Audit",
        "audit/design-only",
        "Search Method",
        "Existing Architecture Findings",
        "Route Isolation Assessment",
        "Safe Route Scaffold Requirements",
        "hidden behind explicit internal flag",
        "build_sample_artifact_browser_view_model",
        "AiSandboxInternalShellViewModelAdapter",
        "no file reads",
        "no review enqueue",
        "no canonical mutation",
        "Go / No-Go",
        "Recommended Next Step",
    )

    for phrase in required_phrases:
        assert phrase in doc
