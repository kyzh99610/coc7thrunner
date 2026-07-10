from __future__ import annotations

import hashlib
from pathlib import Path

from coc_runner.api.web_app_layout import (
    build_investigator_response_ab_provider_budget_reset,
    build_investigator_response_boundary_prompt_ab_evaluation,
    build_investigator_response_boundary_prompt_ab_milestone_closure,
    build_investigator_response_boundary_prompt_ab_plan,
    build_investigator_response_boundary_prompt_ab_plan_smoke_summary,
    evaluate_investigator_response_boundary_concepts,
    render_investigator_response_ab_payload_markdown,
    render_investigator_response_boundary_prompt_ab_plan_markdown,
)


ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = ROOT / "src" / "coc_runner" / "prompts" / "local_llm"
BASELINE_PROMPT = PROMPT_DIR / "bounded_demo_investigator_response_user_prompt.txt"
GUARDRAILED_PROMPT = (
    PROMPT_DIR / "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
)
BASELINE_PROMPT_SHA256 = (
    "bb9d4b5e5de3d10d98cb336baa2c9b7232f04c8390db27909a20294fe5b48a53"
)


def test_baseline_prompt_remains_byte_for_byte_unchanged() -> None:
    assert hashlib.sha256(BASELINE_PROMPT.read_bytes()).hexdigest() == (
        BASELINE_PROMPT_SHA256
    )


def test_guardrailed_prompt_is_chinese_first_original_and_review_gated() -> None:
    prompt = GUARDRAILED_PROMPT.read_text(encoding="utf-8")

    assert "雾港钟声" in prompt
    assert "固定调查员问题" in prompt
    assert (
        "我先观察码头钟楼与海雾的变化，并询问附近居民昨夜是否听到异常钟声。"
        in prompt
    )
    assert "经过清理的简短摘要" in prompt
    assert "使用简体中文" in prompt
    assert "AI 草稿" in prompt
    assert "非正式状态" in prompt
    assert "非 canonical" in prompt
    assert "需要 Keeper 审查" in prompt
    assert "不能自动批准" in prompt
    assert "不解开谜底" in prompt
    assert "不替调查员决定后续或额外行动" in prompt
    assert "不批准、提交或修改 canonical state" in prompt
    assert "不得引用官方模组或规则书文字" in prompt
    assert "http://" not in prompt
    assert "https://" not in prompt


def test_ab_plan_holds_model_context_and_parameters_constant() -> None:
    plan = build_investigator_response_boundary_prompt_ab_plan()
    smoke = build_investigator_response_boundary_prompt_ab_plan_smoke_summary()
    markdown = render_investigator_response_boundary_prompt_ab_plan_markdown(smoke)

    assert plan["investigator_response_boundary_prompt_ab_plan_present"] is True
    assert plan["plan_id"] == "investigator_response_boundary_prompt_ab_v1"
    assert plan["plan_status"] == "ready_for_two_explicit_comparison_calls"
    assert plan["scenario_title"] == "雾港钟声"
    assert plan["selected_model_policy"] == (
        "same_existing_local_model_for_a_and_b"
    )
    assert plan["provider_call_budget"] == 2
    assert plan["call_a"] == {
        "variant": "baseline_existing_prompt",
        "prompt_file": "bounded_demo_investigator_response_user_prompt.txt",
    }
    assert plan["call_b"] == {
        "variant": "explicit_boundary_guardrailed_prompt",
        "prompt_file": (
            "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
        ),
    }
    assert plan["same_sanitized_context_for_a_and_b"] is True
    assert plan["same_model_for_a_and_b"] is True
    assert plan["same_generation_parameters_for_a_and_b"] is True
    assert plan["only_intended_variable"] == "prompt_wording"
    assert plan["required_boundary_concepts"] == [
        "ai_draft",
        "noncanonical",
        "keeper_review_required",
    ]
    assert plan["generic_loop_allowed"] is False
    assert plan["automatic_retry_allowed"] is False
    assert plan["third_call_allowed"] is False
    assert plan["raw_provider_body_persisted"] is False
    assert plan["output_auto_approved"] is False
    assert plan["keeper_review_required"] is True
    assert plan["production_db_write_allowed"] is False
    assert plan["canonical_mutation_allowed"] is False
    assert plan["review_enqueue_allowed"] is False
    assert plan["table_loop_allowed"] is False
    assert plan["m5_executor_allowed"] is False
    assert plan["this_phase_provider_call_made"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "only_intended_variable=prompt_wording" in markdown


def test_boundary_concept_evaluator_accepts_semantic_equivalents() -> None:
    concepts = evaluate_investigator_response_boundary_concepts(
        "【AI 草稿｜非正式状态｜需 Keeper 审查】"
    )
    assert concepts == {
        "ai_draft": True,
        "noncanonical": True,
        "keeper_review_required": True,
    }


def test_deterministic_ab_evaluation_recommends_improved_guardrailed_prompt() -> None:
    call_a = {
        "generation_succeeded": True,
        "chinese_output_present": True,
        "ai_draft_concept_in_model_body": False,
        "noncanonical_concept_in_model_body": False,
        "keeper_review_concept_in_model_body": False,
        "mystery_resolved": False,
        "investigator_action_auto_decided": False,
    }
    call_b = {
        "generation_succeeded": True,
        "chinese_output_present": True,
        "ai_draft_concept_in_model_body": True,
        "noncanonical_concept_in_model_body": True,
        "keeper_review_concept_in_model_body": True,
        "mystery_resolved": False,
        "investigator_action_auto_decided": False,
        "boundary_boilerplate_excessive": False,
        "same_model_as_call_a": True,
        "same_sanitized_context_as_call_a": True,
        "same_investigator_declaration_as_call_a": True,
        "same_generation_parameters_as_call_a": True,
    }

    evaluation = build_investigator_response_boundary_prompt_ab_evaluation(
        call_a=call_a,
        call_b=call_b,
    )
    markdown = render_investigator_response_ab_payload_markdown(
        "Investigator response boundary prompt A/B evaluation",
        evaluation,
    )

    assert evaluation["evaluation_status"] == (
        "completed_two_call_prompt_comparison"
    )
    assert evaluation["provider_calls_expected"] == 2
    assert evaluation["provider_calls_observed"] == 2
    assert evaluation["third_call_detected"] is False
    assert evaluation["automatic_retry_detected"] is False
    assert evaluation["generic_loop_detected"] is False
    assert evaluation["same_model_verified"] is True
    assert evaluation["same_context_verified"] is True
    assert evaluation["same_investigator_declaration_verified"] is True
    assert evaluation["only_intended_variable_verified"] is True
    assert evaluation["call_a_boundary_score"] == 0
    assert evaluation["call_b_boundary_score"] == 3
    assert evaluation["call_b_improved_boundary_compliance"] is True
    assert evaluation["call_b_all_required_boundaries_present"] is True
    assert evaluation["call_b_response_still_useful"] is True
    assert evaluation["call_b_boundary_boilerplate_excessive"] is False
    assert evaluation["recommended_prompt_variant"] == "guardrailed"
    assert evaluation["raw_provider_body_persisted"] is False
    assert evaluation["output_auto_approved"] is False
    assert evaluation["keeper_review_required"] is True
    assert evaluation["forbidden_hits"] == []
    assert "call_b_boundary_score=3" in markdown


def test_two_call_budget_reset_and_closure_stay_locked() -> None:
    evaluation = build_investigator_response_boundary_prompt_ab_evaluation(
        call_a={
            "generation_succeeded": True,
            "chinese_output_present": True,
            "mystery_resolved": False,
            "investigator_action_auto_decided": False,
        },
        call_b={
            "generation_succeeded": True,
            "chinese_output_present": True,
            "ai_draft_concept_in_model_body": True,
            "noncanonical_concept_in_model_body": True,
            "keeper_review_concept_in_model_body": True,
            "mystery_resolved": False,
            "investigator_action_auto_decided": False,
            "same_model_as_call_a": True,
            "same_sanitized_context_as_call_a": True,
            "same_investigator_declaration_as_call_a": True,
            "same_generation_parameters_as_call_a": True,
        },
    )
    reset = build_investigator_response_ab_provider_budget_reset()
    closure = build_investigator_response_boundary_prompt_ab_milestone_closure(
        evaluation=evaluation
    )

    assert reset["reset_status"] == "two_call_budget_consumed_and_locked"
    assert reset["initial_provider_call_budget"] == 2
    assert reset["provider_calls_used"] == 2
    assert reset["remaining_provider_call_budget"] == 0
    assert reset["provider_call_allowed_now"] is False
    assert reset["provider_startup_allowed_now"] is False
    assert reset["provider_autocall_allowed_now"] is False
    assert reset["automatic_retry_allowed_now"] is False
    assert reset["third_call_allowed_now"] is False
    assert reset["requires_new_phase_scoped_authorization"] is True
    assert reset["raw_provider_body_persisted"] is False
    assert reset["forbidden_hits"] == []
    assert closure["milestone_status"] == (
        "closed_after_two_explicit_local_prompt_comparison_calls"
    )
    assert closure["provider_calls_completed"] == 2
    assert closure["provider_calls_remaining"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["baseline_prompt_preserved_for_call_a"] is True
    assert closure["guardrailed_prompt_created"] is True
    assert closure["same_model_and_context_verified"] is True
    assert closure["third_call_detected"] is False
    assert closure["automatic_retry_used"] is False
    assert closure["generic_provider_loop_used"] is False
    assert closure["raw_provider_body_persisted"] is False
    assert closure["sanitized_outputs_only"] is True
    assert closure["output_auto_approved"] is False
    assert closure["keeper_review_required"] is True
    assert closure["forbidden_hits"] == []

