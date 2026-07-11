from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from coc_runner.application import ai_sandbox_bounded_demo_request_preparation
from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION,
    BoundedDemoGenerationSettings,
    build_dev_only_bounded_demo_request_preparation_contract,
    prepare_bounded_demo_investigator_request,
)


ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = ROOT / "src" / "coc_runner" / "prompts" / "local_llm"
BASELINE_PROMPT = PROMPT_DIR / "bounded_demo_investigator_response_user_prompt.txt"
SANITIZED_PRIOR_CONTEXT = (
    "公开安全 AI 草稿摘要（需 Keeper 审查）：港口的晨曦被海雾轻笼，钟声异常悠扬，"
    "却在午夜时分戛然而止。失踪事件频发，线索模糊不清，一切迹象都指向一个谜团笼罩的港湾。"
)


def _prepare(**overrides: object):
    arguments: dict[str, object] = {
        "sanitized_prior_context": SANITIZED_PRIOR_CONTEXT,
        "selected_model": "qwen2.5:1.5b",
    }
    arguments.update(overrides)
    return prepare_bounded_demo_investigator_request(**arguments)


def test_default_preparation_selects_guardrailed_prompt() -> None:
    prepared = _prepare()

    assert prepared.selected_variant == "guardrailed"
    assert prepared.prompt_file == (
        "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
    )
    assert prepared.dev_only is True
    assert prepared.network_call_performed is False
    assert prepared.db_write_performed is False


def test_explicit_baseline_preparation_remains_available_and_unchanged() -> None:
    prepared = _prepare(variant="baseline")

    assert prepared.selected_variant == "baseline"
    assert prepared.prompt_file == "bounded_demo_investigator_response_user_prompt.txt"
    assert prepared.template_prompt_sha256 == (
        BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
    )
    assert hashlib.sha256(BASELINE_PROMPT.read_bytes()).hexdigest() == (
        BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
    )


def test_unknown_variant_fails_closed() -> None:
    with pytest.raises(ValueError, match="Unsupported bounded-demo"):
        _prepare(variant="unknown")


def test_missing_prompt_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no fallback is allowed"):
        _prepare(prompt_dir=tmp_path)


def test_malformed_utf8_prompt_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
    path.write_bytes(b"\xff\xfe")

    with pytest.raises(UnicodeDecodeError):
        _prepare(prompt_dir=tmp_path)


@pytest.mark.parametrize("context", ["", "  ", "\n"])
def test_empty_sanitized_context_is_rejected(context: str) -> None:
    with pytest.raises(ValueError, match="sanitized_prior_context is required"):
        _prepare(sanitized_prior_context=context)


@pytest.mark.parametrize(
    "context",
    [
        "raw_context=secret",
        "RAW CONTEXT must not pass",
        "raw-provider note raw_provider_envelope",
        "raw_model_output present",
        "private_notes present",
    ],
)
def test_raw_or_private_context_marker_is_rejected(context: str) -> None:
    with pytest.raises(ValueError, match="raw or private marker"):
        _prepare(sanitized_prior_context=context)


def test_rendered_prompt_contains_fixed_public_safe_fixture() -> None:
    prepared = _prepare()

    assert "雾港钟声" in prepared.rendered_prompt
    assert DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION in prepared.rendered_prompt
    assert SANITIZED_PRIOR_CONTEXT in prepared.rendered_prompt
    assert "本次公开安全输入" in prepared.rendered_prompt


def test_guardrailed_rendered_prompt_contains_all_boundary_concepts() -> None:
    prompt = _prepare().rendered_prompt

    assert "AI 草稿" in prompt
    assert "非 canonical" in prompt
    assert "需要 Keeper 审查" in prompt
    assert "不能自动批准" in prompt


def test_ollama_payload_is_deterministic_non_streaming_and_model_scoped() -> None:
    first = _prepare()
    second = _prepare()

    assert first.prompt_sha256 == second.prompt_sha256
    assert dict(first.payload) == dict(second.payload)
    assert first.payload["model"] == "qwen2.5:1.5b"
    assert first.payload["prompt"] == first.rendered_prompt
    assert first.payload["stream"] is False
    assert first.payload["keep_alive"] == 0
    assert dict(first.payload["options"]) == {
        "num_predict": 256,
        "seed": 28501,
        "temperature": 0.2,
        "top_p": 0.9,
    }
    assert "session_id" not in first.payload
    assert "campaign_id" not in first.payload
    assert json.loads(json.dumps(first.payload, ensure_ascii=False)) == first.payload


def test_custom_deterministic_generation_settings_are_validated() -> None:
    settings = BoundedDemoGenerationSettings(
        temperature=0.1,
        top_p=0.8,
        seed=7,
        num_predict=128,
    )
    prepared = _prepare(generation_settings=settings)

    assert dict(prepared.payload["options"]) == {
        "num_predict": 128,
        "seed": 7,
        "temperature": 0.1,
        "top_p": 0.8,
    }


def test_preparation_metadata_excludes_rendered_prompt_and_payload() -> None:
    metadata = _prepare().as_metadata()

    assert metadata["selected_variant"] == "guardrailed"
    assert metadata["raw_provider_body_persisted"] is False
    assert metadata["output_auto_approved"] is False
    assert metadata["keeper_review_required"] is True
    assert "rendered_prompt" not in metadata
    assert "payload" not in metadata


def test_request_preparation_contract_is_dev_only_and_network_free() -> None:
    contract = build_dev_only_bounded_demo_request_preparation_contract()

    assert contract["contract_id"] == "dev_only_bounded_demo_request_preparation_v1"
    assert contract["callable_preparation_path_required"] is True
    assert contract["execution_path_included"] is False
    assert contract["default_variant"] == "guardrailed"
    assert contract["explicit_baseline_supported"] is True
    assert contract["unknown_variant_rejected"] is True
    assert contract["missing_prompt_rejected"] is True
    assert contract["silent_fallback_allowed"] is False
    assert contract["sanitized_prior_context_only"] is True
    assert contract["raw_prior_output_allowed"] is False
    assert contract["network_call_during_preparation"] is False
    assert contract["provider_call_allowed_during_preparation"] is False
    assert contract["global_provider_default_changed"] is False
    assert contract["production_provider_path_changed"] is False
    assert contract["provider_budget"] == 0


def test_preparation_source_has_no_transport_db_or_runtime_execution() -> None:
    source = Path(
        ai_sandbox_bounded_demo_request_preparation.__file__
    ).read_text(encoding="utf-8")
    forbidden_source_markers = (
        "urllib.request",
        "import httpx",
        "import requests",
        "AiSandboxActualHttpTransport",
        "import subprocess",
        "Popen",
        "SessionService",
        "ReviewRepository",
        "table_loop_service",
        "data/coc_runner.db",
    )

    assert all(marker not in source for marker in forbidden_source_markers)
