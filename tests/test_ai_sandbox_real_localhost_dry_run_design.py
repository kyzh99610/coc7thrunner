from __future__ import annotations

from pathlib import Path


DOC = Path("docs/ai_sandbox_real_localhost_dry_run_design.md")


def test_real_localhost_dry_run_design_documents_next_boundary() -> None:
    text = DOC.read_text(encoding="utf-8")

    for expected in (
        "AI Sandbox Real Localhost Dry-Run Design",
        "copied DB only",
        "real read-only DB probe",
        "real localhost dry-run client adapter",
        "fake visible summary",
        "mocked transport tests first",
        "shim/model already running",
        "no process manager",
        "no retry",
        "timeout hard cap",
        "raw provider body never persisted",
        "DB pre/post mandatory",
        "artifact-only",
        "provider_error",
        "timeout",
        "invalid_json",
        "collector_mismatch",
        "Phase 16S",
        "mocked real-localhost response contract tests",
    ):
        assert expected in text
