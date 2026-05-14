from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_copied_db_fake_dry_run_smoke_runbook.md"
)


def test_copied_db_fake_dry_run_smoke_runbook_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Copied-DB Fake Dry-Run Smoke Runbook",
        "real read-only DB probe",
        "fake dry-run",
        "do not touch data/coc_runner.db",
        "already copied DB path",
        "no `--base-url`",
        "no model server",
        "no shim",
        "no provider",
        "canonical_state_mutated=false",
        "no table-loop",
        "session_missing",
        "db_mutation_detected",
        "Phase 16P",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
