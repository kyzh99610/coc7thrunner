from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_generated_full_auto_m0_demo.md")


def test_doc_contains_exact_bundle_command() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert ".\\.venv\\Scripts\\python.exe scripts\\build_generated_full_auto_m0_demo_bundle.py" in text
    assert "--output-dir build-artifacts\\local-model-baseline\\phase26a" in text
    assert "--mock-provider" in text
    assert "--generated-scenario-ack" in text
    assert "--generated-party-ack" in text


def test_doc_contains_exact_visual_smoke_command() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert ".\\.venv\\Scripts\\python.exe scripts\\visual_smoke_generated_full_auto_m0_demo_bundle.py" in text
    assert "--index-html build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-index.html" in text
    assert "--manifest-json build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-manifest.json" in text
    assert "--report-html build-artifacts\\local-model-baseline\\phase26a\\generated-provider-full-auto-report.html" in text


def test_doc_says_artifact_only_and_non_authoritative() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "artifact-only / non-authoritative" in text
    assert "Requires human review for handoff" in text


def test_doc_says_not_production_route() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "not production route evidence" in text
    assert "production route integration" in text


def test_doc_says_not_real_provider_proof() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "not real provider proof" in text
    assert "real provider quality" in text
