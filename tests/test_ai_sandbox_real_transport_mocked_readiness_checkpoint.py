from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_real_transport_mocked_readiness_checkpoint.md"
)


def test_real_transport_mocked_readiness_checkpoint_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Real-Transport Mocked Readiness Checkpoint",
        "mocked HTTP transport",
        "real_network_call=false",
        "real_transport=true",
        "actual HTTP transport implementation design",
        "raw body never persisted",
        "no process manager",
        "no retry",
        "1280x720",
        "304540",
        "do not run manual provider smoke yet",
        "Phase 17B",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
