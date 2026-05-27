from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_generated_full_auto_m0_status_and_real_provider_handoff.md")


def test_doc_contains_m0_status() -> None:
    text = _doc_text()

    assert "M0 Status" in text
    assert "generated scenario works with mock provider" in text
    assert "generated party works with mock provider" in text
    assert "full-auto AI KP + 2-4 AI PL multi-round run works with mock provider" in text
    assert "JSON/MD/HTML report works" in text
    assert "visual smoke works" in text
    assert "demo index/manifest works" in text


def test_doc_contains_exact_rebuild_command() -> None:
    text = _doc_text()

    assert ".\\.venv\\Scripts\\python.exe scripts\\build_generated_full_auto_m0_demo_bundle.py" in text
    assert "--output-dir build-artifacts\\local-model-baseline\\phase26a" in text
    assert "--mock-provider" in text


def test_doc_contains_exact_visual_smoke_command() -> None:
    text = _doc_text()

    assert ".\\.venv\\Scripts\\python.exe scripts\\visual_smoke_generated_full_auto_m0_demo_bundle.py" in text
    assert "--index-html build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-index.html" in text
    assert "--manifest-json build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-manifest.json" in text


def test_doc_contains_exact_index_path() -> None:
    assert (
        "build-artifacts\\local-model-baseline\\phase26a\\generated-full-auto-m0-demo-index.html"
        in _doc_text()
    )


def test_doc_contains_current_boundaries() -> None:
    text = _doc_text()

    assert "sandbox only" in text
    assert "mock provider only" in text
    assert "artifact-only" in text
    assert "non-authoritative" in text
    assert "no DB write" in text
    assert "no review enqueue" in text
    assert "no canonical mutation" in text


def test_doc_contains_real_provider_handoff_checklist() -> None:
    text = _doc_text()

    assert "Real-Provider Handoff Checklist" in text
    assert "start shim/model manually" in text
    assert "verify endpoint manually" in text
    assert "provide localhost base URL" in text
    assert "raw body never persisted" in text
    assert "no process manager" in text
    assert "no retry" in text


def test_doc_contains_manual_smoke_helper_and_placeholder_url() -> None:
    text = _doc_text()

    assert "run_generated_provider_full_auto_real_provider_manual_smoke.py" in text
    assert "http://127.0.0.1:<PORT>/<ENDPOINT>" in text


def test_doc_says_do_not_guess_endpoint() -> None:
    assert "do not guess endpoint" in _doc_text()


def test_doc_says_do_not_start_model_from_tool() -> None:
    assert "do not start model from tool" in _doc_text()


def test_doc_says_max_one_to_two_rounds_first() -> None:
    assert "run max 1-2 rounds first" in _doc_text()


def _doc_text() -> str:
    return DOC_PATH.read_text(encoding="utf-8")
