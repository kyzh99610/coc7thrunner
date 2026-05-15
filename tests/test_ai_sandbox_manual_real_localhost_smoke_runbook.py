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
        "Phase 17D wired actual HTTP transport into CLI",
        "fake HTTP server / monkeypatched stdlib",
        "manual real provider smoke has not been performed yet",
        "--real-transport",
        "--localhost-endpoint-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "Do not include --mock-transport",
        "Do not include --test-http-server",
        "Never use data/coc_runner.db",
        "invalid_json",
        "Phase 17F",
    ]

    for phrase in required_phrases:
        assert phrase in doc
