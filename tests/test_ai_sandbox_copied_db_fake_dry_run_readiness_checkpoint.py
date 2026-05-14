from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_copied_db_fake_dry_run_readiness_checkpoint.md"
)


def test_copied_db_fake_dry_run_readiness_checkpoint_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Copied-DB Fake Dry-Run Readiness Checkpoint",
        "real read-only DB probe",
        "fake dry-run",
        "copied sqlite DB fixture",
        "data/coc_runner.db",
        "db_mutation_detected",
        "1280x720",
        "291858",
        "real localhost dry-run design",
        "docs-only first",
        "no process manager",
        "no retry",
        "raw provider body never persisted",
        "artifact-only",
        "Phase 16R",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
