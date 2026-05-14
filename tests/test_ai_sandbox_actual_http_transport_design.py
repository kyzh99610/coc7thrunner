from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_actual_http_transport_design.md"
)


def test_actual_http_transport_design_documents_safety_boundary() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Actual HTTP Transport Design",
        "urllib",
        "raw bytes/text may exist inside transport function local scope only",
        "response object must not expose raw text body",
        "endpoint_unavailable",
        "invalid_json",
        "no retries",
        "no process manager",
        "fake local HTTP server",
        "raw body never persisted",
        "Phase 17C",
        "actual HTTP transport scaffold with fake HTTP server tests",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
