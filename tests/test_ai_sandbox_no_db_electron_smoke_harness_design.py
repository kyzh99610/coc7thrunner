from pathlib import Path


def test_no_db_electron_smoke_harness_design_locks_safe_scaffold() -> None:
    doc = Path("docs/ai_sandbox_no_db_electron_smoke_harness_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = (
        "AI Sandbox No-DB Electron Smoke Harness Design",
        "docs/design-only",
        "smoke sqlite DB",
        "no DB write",
        "attach-to-existing-server mode",
        "saved-static-html file mode",
        "no-DB ephemeral test server mode",
        "--smoke-no-db",
        "--smoke-no-service-start",
        "--smoke-target-file",
        "No Electron default route change",
        "Phase 21P",
        "no-DB Electron smoke harness scaffold",
    )

    for phrase in required_phrases:
        assert phrase in doc
