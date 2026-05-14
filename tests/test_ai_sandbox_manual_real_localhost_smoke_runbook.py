from pathlib import Path


def test_manual_real_localhost_smoke_runbook_documents_safety_boundary() -> None:
    doc = Path("docs/ai_sandbox_manual_real_localhost_smoke_runbook.md").read_text(
        encoding="utf-8"
    )

    required_phrases = [
        "AI Sandbox Manual Real Localhost Smoke Runbook",
        "copied sqlite DB",
        "data/coc_runner.db",
        "shim/model manually started",
        "endpoint manually verified",
        "no process manager",
        "no retry",
        "max_rounds=1",
        "One Keeper",
        "One Player",
        "raw provider body never persisted",
        "db_mutation_detected",
        "endpoint_unavailable",
        "artifact-only",
        "Phase 16X",
    ]

    for phrase in required_phrases:
        assert phrase in doc
