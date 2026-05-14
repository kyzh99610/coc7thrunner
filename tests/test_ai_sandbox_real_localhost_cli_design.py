from __future__ import annotations

from pathlib import Path


DOC = Path("docs/ai_sandbox_real_localhost_cli_design.md")


def test_real_localhost_cli_design_documents_manual_provider_gate() -> None:
    text = DOC.read_text(encoding="utf-8")

    for expected in (
        "AI Sandbox Real Localhost Dry-Run CLI Design",
        "copied DB only",
        "real localhost dry-run",
        "fake visible summary",
        "--copied-db-ack",
        "--allow-localhost-provider",
        "--no-process-manager",
        "--no-retry",
        "raw provider body never persisted",
        "stdout",
        "artifact-only",
        "Phase 16V",
        "real localhost CLI scaffold with mocked transport only",
    ):
        assert expected in text
