from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_generated_full_auto_system_audit.md")


def test_doc_contains_required_audit_markers() -> None:
    text = _doc_text()

    for marker in (
        "AI Sandbox Generated Full-Auto System Audit",
        "M0 mock-provider cyber-cricket demo",
        "Real-provider full chain",
        "fake-server proven",
        "actual real provider smoke: not yet run",
        "Internal shell",
        "click-to-run launcher",
        "Remaining Work Toward Short-Term Cyber-Cricket",
        "Recommended Next 5 Phases",
        "Do not promote to production UI",
        "Do not auto-start model",
        "Do not persist raw provider body",
        "What should we stop doing",
    ):
        assert marker in text


def _doc_text() -> str:
    return DOC_PATH.read_text(encoding="utf-8")
