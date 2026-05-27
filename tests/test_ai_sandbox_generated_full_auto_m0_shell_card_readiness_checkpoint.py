from __future__ import annotations

from pathlib import Path


DOC_PATH = Path(
    "docs/ai_sandbox_generated_full_auto_m0_shell_card_readiness_checkpoint.md"
)


def test_doc_contains_shell_card_identity() -> None:
    text = _doc_text()

    assert "Generated Full-Auto M0 Demo" in text
    assert "Ready" in text
    assert "Mock-provider cyber-cricket preview" in text


def test_doc_contains_bundle_and_smoke_commands() -> None:
    text = _doc_text()

    assert "build_generated_full_auto_m0_demo_bundle.py" in text
    assert "visual_smoke_generated_full_auto_m0_demo_bundle.py" in text
    assert "generated-full-auto-m0-demo-index.html" in text


def test_doc_contains_shell_static_route_coverage() -> None:
    text = _doc_text()

    assert "view-model adapter" in text
    assert "static mock" in text
    assert "dev-only route source smoke" in text


def test_doc_contains_safety_boundaries() -> None:
    text = _doc_text()

    assert "sandbox only" in text
    assert "mock provider only" in text
    assert "artifact-only" in text
    assert "non-authoritative" in text
    assert "no DB write" in text
    assert "no real provider" in text
    assert "no review enqueue" in text
    assert "no canonical mutation" in text
    assert "no table-loop" in text
    assert "requires human review for handoff" in text


def test_doc_contains_real_provider_handoff_summary() -> None:
    text = _doc_text()

    assert "operator-provided localhost endpoint" in text
    assert "operator-verified endpoint" in text
    assert "shim/model manually started" in text
    assert "max 1–2 rounds first" in text
    assert "no process manager" in text
    assert "no retry" in text
    assert "raw body never persisted" in text


def test_doc_contains_next_decision_options() -> None:
    text = _doc_text()

    assert "manual real-provider smoke" in text
    assert "internal shell dev-only navigation" in text
    assert "scenario/party quality" in text


def _doc_text() -> str:
    return DOC_PATH.read_text(encoding="utf-8")
