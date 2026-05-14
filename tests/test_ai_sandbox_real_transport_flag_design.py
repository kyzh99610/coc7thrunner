from pathlib import Path


def test_real_transport_flag_design_documents_gate_before_provider_use() -> None:
    doc = Path("docs/ai_sandbox_real_transport_flag_design.md").read_text(
        encoding="utf-8"
    )

    required_phrases = [
        "AI Sandbox Real Transport Flag Design",
        "--mock-transport",
        "--real-transport",
        "exactly one",
        "--localhost-endpoint-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "raw body must never be written to artifact",
        "endpoint_unavailable",
        "no retry",
        "Phase 16Y",
        "real transport flag implementation with mocked HTTP transport tests",
    ]

    for phrase in required_phrases:
        assert phrase in doc
