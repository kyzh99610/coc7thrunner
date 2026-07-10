from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from coc_runner.application import ai_sandbox_bounded_demo_prompt_selection
from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256,
    DEFAULT_BOUNDED_DEMO_INVESTIGATOR_PROMPT_VARIANT,
    build_bounded_demo_investigator_prompt_adoption_contract,
    get_bounded_demo_investigator_prompt_variant,
    load_bounded_demo_investigator_prompt,
)


ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = ROOT / "src" / "coc_runner" / "prompts" / "local_llm"
BASELINE_PROMPT = PROMPT_DIR / "bounded_demo_investigator_response_user_prompt.txt"
GUARDRAILED_PROMPT = (
    PROMPT_DIR / "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
)


def test_default_bounded_demo_investigator_prompt_is_guardrailed() -> None:
    selection = get_bounded_demo_investigator_prompt_variant()
    loaded = load_bounded_demo_investigator_prompt()

    assert DEFAULT_BOUNDED_DEMO_INVESTIGATOR_PROMPT_VARIANT == "guardrailed"
    assert selection.selected_variant == "guardrailed"
    assert selection.prompt_path == GUARDRAILED_PROMPT
    assert selection.prompt_file == (
        "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
    )
    assert selection.explicit_boundary_required is True
    assert selection.ai_draft_required is True
    assert selection.noncanonical_required is True
    assert selection.keeper_review_required is True
    assert loaded.selection == selection
    assert "AI 草稿" in loaded.content
    assert "非 canonical" in loaded.content
    assert "需要 Keeper 审查" in loaded.content
    assert "简体中文" in loaded.content


def test_explicit_baseline_selection_remains_available_and_unchanged() -> None:
    selection = get_bounded_demo_investigator_prompt_variant("baseline")
    loaded = load_bounded_demo_investigator_prompt("baseline")

    assert selection.selected_variant == "baseline"
    assert selection.prompt_path == BASELINE_PROMPT
    assert selection.prompt_file == (
        "bounded_demo_investigator_response_user_prompt.txt"
    )
    assert selection.explicit_boundary_required is False
    assert selection.ai_draft_required is False
    assert selection.noncanonical_required is False
    assert selection.keeper_review_required is False
    assert loaded.selection == selection
    assert "固定调查员问题" in loaded.content
    assert hashlib.sha256(BASELINE_PROMPT.read_bytes()).hexdigest() == (
        BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
    )


@pytest.mark.parametrize("variant", ["", "unknown", "production", "BASELINE"])
def test_unknown_bounded_demo_prompt_variant_is_rejected(variant: str) -> None:
    with pytest.raises(ValueError, match="Unsupported bounded-demo"):
        get_bounded_demo_investigator_prompt_variant(variant)


def test_missing_guardrailed_prompt_fails_closed_without_baseline_fallback(
    tmp_path: Path,
) -> None:
    (tmp_path / BASELINE_PROMPT.name).write_text(
        "baseline remains available",
        encoding="utf-8",
    )

    with pytest.raises(FileNotFoundError, match="no fallback is allowed"):
        load_bounded_demo_investigator_prompt(prompt_dir=tmp_path)


def test_utf8_prompt_loading_preserves_chinese_copy(tmp_path: Path) -> None:
    expected = "AI 草稿；非 canonical；需要 Keeper 审查。"
    (tmp_path / GUARDRAILED_PROMPT.name).write_text(expected, encoding="utf-8")

    loaded = load_bounded_demo_investigator_prompt(
        "guardrailed",
        prompt_dir=tmp_path,
    )

    assert loaded.content == expected


def test_prompt_adoption_contract_is_selector_only_and_side_effect_free() -> None:
    contract = build_bounded_demo_investigator_prompt_adoption_contract()

    assert contract["contract_id"] == "bounded_demo_investigator_prompt_adoption_v1"
    assert contract["preferred_variant"] == "guardrailed"
    assert contract["default_variant_for_future_bounded_demo"] == "guardrailed"
    assert contract["baseline_variant_retained"] is True
    assert contract["baseline_prompt_unchanged"] is True
    assert contract["baseline_variant_explicitly_selectable"] is True
    assert contract["guardrailed_variant_explicitly_selectable"] is True
    assert contract["selector_integrated"] is True
    assert contract["runtime_call_path_present"] is False
    assert contract["runtime_scope"] == "selector_only_no_callable_runtime"
    assert contract["global_provider_default_changed"] is False
    assert contract["production_provider_path_changed"] is False
    assert contract["bounded_demo_scope_only"] is True
    assert contract["selection_fail_closed"] is True
    assert contract["unknown_variant_rejected"] is True
    assert contract["silent_fallback_allowed"] is False
    assert contract["provider_budget"] == 0
    assert contract["provider_call_allowed_now"] is False
    assert all(
        value is False
        for value in contract["this_phase_side_effects"].values()
    )


def test_unrelated_bounded_demo_prompts_remain_byte_for_byte_unchanged() -> None:
    expected_hashes = {
        "bounded_demo_opening_atmosphere_user_prompt.txt": (
            "f97b68c946e387b4f4a809fac1a4f28ff16b0f7ba7836aa37e1fe4155279f577"
        ),
        "bounded_demo_keeper_revision_user_prompt.txt": (
            "6c6a21eb5a98b59c171cdbfa21c610e0c717451f524ddcfae1a91a221ba16fed"
        ),
    }

    for filename, expected_hash in expected_hashes.items():
        assert hashlib.sha256((PROMPT_DIR / filename).read_bytes()).hexdigest() == (
            expected_hash
        )


def test_selector_source_has_no_provider_transport_or_runtime_side_effects() -> None:
    source = Path(ai_sandbox_bounded_demo_prompt_selection.__file__).read_text(
        encoding="utf-8"
    )

    forbidden_source_markers = (
        "import httpx",
        "import requests",
        "urllib.request",
        "import subprocess",
        "Popen",
        "Ollama",
        "from coc_runner.application.session_service",
        "ReviewRepository",
        "table_loop_service",
    )
    assert all(marker not in source for marker in forbidden_source_markers)
