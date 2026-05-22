from pathlib import Path


def test_no_db_electron_static_html_smoke_readiness_checkpoint_records_limits() -> None:
    doc = Path(
        "docs/ai_sandbox_no_db_electron_static_html_smoke_readiness_checkpoint.md"
    ).read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox No-DB Electron Static HTML Smoke Readiness Checkpoint",
        "saved-static-html file mode",
        "--smoke-no-db",
        "--smoke-no-service-start",
        "no sqlite DB created",
        "FastAPI service started: no",
        "Electron default route changed: no",
        "1280x720",
        "236024",
        "visual evidence",
        "not app route integration evidence",
        "Phase 22A",
        "artifact discovery contract",
    )

    for phrase in required_phrases:
        assert phrase in doc
