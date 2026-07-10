from __future__ import annotations

from pathlib import Path

from coc_runner.api.web_app_layout import (
    build_bounded_demo_provider_budget_reset,
    build_bounded_demo_provider_budget_reset_smoke_summary,
    build_bounded_supervised_demo_milestone_closure,
    build_bounded_supervised_demo_milestone_closure_smoke_summary,
    build_bounded_supervised_demo_sequence_evaluation,
    build_bounded_supervised_demo_sequence_evaluation_smoke_summary,
    build_bounded_supervised_demo_sequence_plan,
    build_bounded_supervised_demo_sequence_plan_smoke_summary,
    render_bounded_demo_provider_budget_reset_markdown,
    render_bounded_supervised_demo_milestone_closure_markdown,
    render_bounded_supervised_demo_sequence_evaluation_markdown,
    render_bounded_supervised_demo_sequence_plan_markdown,
)


ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = ROOT / "src" / "coc_runner" / "prompts" / "local_llm"


def test_bounded_sequence_plan_has_three_explicit_calls_and_no_executor() -> None:
    plan = build_bounded_supervised_demo_sequence_plan()
    smoke = build_bounded_supervised_demo_sequence_plan_smoke_summary()
    markdown = render_bounded_supervised_demo_sequence_plan_markdown(smoke)

    assert plan["bounded_supervised_demo_sequence_plan_present"] is True
    assert plan["plan_id"] == "bounded_supervised_demo_sequence_v1"
    assert plan["plan_status"] == "ready_for_three_explicit_local_provider_calls"
    assert plan["scenario_title"] == "雾港钟声"
    assert plan["provider_call_budget"] == 3
    assert plan["provider_call_budget_type"] == "finite_phase_scoped"
    assert plan["calls"] == [
        {
            "call_index": 1,
            "purpose": "opening_atmosphere_draft",
            "prior_context": "fixed_original_demo_fixture_only",
        },
        {
            "call_index": 2,
            "purpose": "investigator_facing_response_draft",
            "prior_context": "sanitized_summary_from_call_1_only",
            "prompt_variant": "guardrailed",
            "prompt_file": (
                "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
            ),
        },
        {
            "call_index": 3,
            "purpose": "keeper_revision_and_continuity_draft",
            "prior_context": "sanitized_summaries_from_call_1_and_call_2_only",
        },
    ]
    assert plan["investigator_prompt_selector_integrated"] is True
    assert plan["investigator_prompt_runtime_call_path_present"] is False
    assert plan["investigator_prompt_runtime_scope"] == (
        "selector_only_no_callable_runtime"
    )
    assert plan["investigator_prompt_default_variant"] == "guardrailed"
    assert plan["generic_loop_allowed"] is False
    assert plan["automatic_retry_allowed"] is False
    assert plan["background_worker_allowed"] is False
    assert plan["local_provider_only"] is True
    assert plan["already_installed_model_only"] is True
    assert plan["raw_provider_body_persisted"] is False
    assert plan["sanitized_summary_only"] is True
    assert plan["output_auto_approved"] is False
    assert plan["keeper_review_required"] is True
    assert plan["production_db_write_allowed"] is False
    assert plan["canonical_mutation_allowed"] is False
    assert plan["review_enqueue_allowed"] is False
    assert plan["table_loop_allowed"] is False
    assert plan["m5_executor_allowed"] is False
    assert plan["external_resources_allowed"] is False
    assert plan["this_phase_provider_call_made"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_budget=3" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "keeper_review_required=true" in markdown


def test_bounded_sequence_prompts_are_distinct_and_safely_scoped() -> None:
    opening = (
        PROMPT_DIR / "bounded_demo_opening_atmosphere_user_prompt.txt"
    ).read_text(encoding="utf-8")
    investigator = (
        PROMPT_DIR / "bounded_demo_investigator_response_user_prompt.txt"
    ).read_text(encoding="utf-8")
    revision = (
        PROMPT_DIR / "bounded_demo_keeper_revision_user_prompt.txt"
    ).read_text(encoding="utf-8")

    assert len({opening, investigator, revision}) == 3
    assert "雾港钟声" in opening
    assert "港口" in opening
    assert "异常钟声" in opening
    assert "海雾" in opening
    assert "失踪事件" in opening
    assert "不得决定调查员行动" in opening
    assert "固定调查员问题" in investigator
    assert "经过清理的简短摘要" in investigator
    assert "不替调查员决定后续行动" in investigator
    assert "AI 草稿、非 canonical 内容" in investigator
    assert "经过清理的简短摘要" in revision
    assert "连续性要点" in revision
    assert "Keeper 人工审查" in revision
    assert "不得批准或提交任何内容" in revision
    for prompt in (opening, investigator, revision):
        assert "简体中文" in prompt
        assert "不得引用官方模组或规则书文字" in prompt
        assert "http://" not in prompt
        assert "https://" not in prompt


def test_bounded_sequence_evaluation_is_sanitized_and_review_gated() -> None:
    evaluation = build_bounded_supervised_demo_sequence_evaluation(
        minimal_continuity_supported=True,
        constraint_warnings=["opening_excerpt_over_suggested_length"],
    )
    smoke = build_bounded_supervised_demo_sequence_evaluation_smoke_summary(
        minimal_continuity_supported=True,
        constraint_warnings=["opening_excerpt_over_suggested_length"],
    )
    markdown = render_bounded_supervised_demo_sequence_evaluation_markdown(smoke)

    assert evaluation["bounded_supervised_demo_sequence_evaluation_present"] is True
    assert evaluation["evaluation_status"] == (
        "completed_three_call_sequence_evaluation"
    )
    assert evaluation["provider_calls_expected"] == 3
    assert evaluation["provider_calls_observed"] == 3
    assert evaluation["fourth_call_detected"] is False
    assert evaluation["automatic_retry_detected"] is False
    assert evaluation["generic_loop_detected"] is False
    assert evaluation["background_provider_loop_detected"] is False
    assert evaluation["scenario_identity_preserved"] is True
    assert evaluation["chinese_output_present"] is True
    assert evaluation["opening_role_distinguishable"] is True
    assert evaluation["investigator_response_role_distinguishable"] is True
    assert evaluation["keeper_revision_role_distinguishable"] is True
    assert evaluation["sanitized_context_handoff_verified"] is True
    assert evaluation["raw_context_handoff_detected"] is False
    assert evaluation["copyrighted_content_detected"] is False
    assert evaluation["investigator_action_auto_decided"] is False
    assert evaluation["output_auto_approved"] is False
    assert evaluation["keeper_review_required"] is True
    assert evaluation["minimal_continuity_supported"] is True
    assert evaluation["constraint_warnings"] == [
        "opening_excerpt_over_suggested_length"
    ]
    assert evaluation["raw_provider_body_persisted"] is False
    assert evaluation["production_db_touched"] is False
    assert evaluation["canonical_state_mutated"] is False
    assert evaluation["review_enqueued"] is False
    assert evaluation["table_loop_used"] is False
    assert evaluation["m5_executor_used"] is False
    assert evaluation["forbidden_hits"] == []
    assert smoke["success"] is True
    assert "provider_calls_observed=3" in markdown
    assert "minimal_continuity_supported=true" in markdown


def test_bounded_sequence_budget_is_consumed_and_locked() -> None:
    reset = build_bounded_demo_provider_budget_reset()
    smoke = build_bounded_demo_provider_budget_reset_smoke_summary()
    markdown = render_bounded_demo_provider_budget_reset_markdown(smoke)

    assert reset["bounded_demo_provider_budget_reset_present"] is True
    assert reset["reset_status"] == "three_call_budget_consumed_and_locked"
    assert reset["initial_provider_call_budget"] == 3
    assert reset["provider_calls_used"] == 3
    assert reset["remaining_provider_call_budget"] == 0
    assert reset["provider_call_allowed_now"] is False
    assert reset["provider_startup_allowed_now"] is False
    assert reset["provider_autocall_allowed_now"] is False
    assert reset["automatic_retry_allowed_now"] is False
    assert reset["requires_new_phase_scoped_authorization"] is True
    assert reset["raw_provider_body_persisted"] is False
    assert reset["output_auto_approved"] is False
    assert reset["production_db_touched"] is False
    assert reset["canonical_state_mutated"] is False
    assert reset["review_enqueued"] is False
    assert reset["table_loop_used"] is False
    assert reset["m5_executor_used"] is False
    assert reset["cleanup_required"] is True
    assert reset["forbidden_hits"] == []
    assert smoke["success"] is True
    assert "remaining_provider_call_budget=0" in markdown
    assert "provider_call_allowed_now=false" in markdown


def test_bounded_sequence_closure_preserves_manual_review_boundary() -> None:
    closure = build_bounded_supervised_demo_milestone_closure()
    smoke = build_bounded_supervised_demo_milestone_closure_smoke_summary()
    markdown = render_bounded_supervised_demo_milestone_closure_markdown(smoke)

    assert closure["bounded_supervised_demo_milestone_closure_present"] is True
    assert closure["milestone_id"] == (
        "bounded_supervised_demo_milestone_closure_v1"
    )
    assert closure["milestone_status"] == (
        "closed_after_three_explicit_supervised_local_provider_calls"
    )
    assert closure["scenario_title"] == "雾港钟声"
    assert closure["provider_calls_completed"] == 3
    assert closure["provider_calls_remaining"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["generic_provider_loop_used"] is False
    assert closure["automatic_retry_used"] is False
    assert closure["background_provider_loop_used"] is False
    assert closure["raw_provider_body_persisted"] is False
    assert closure["sanitized_summary_only"] is True
    assert closure["opening_draft_completed"] is True
    assert closure["investigator_response_draft_completed"] is True
    assert closure["keeper_revision_draft_completed"] is True
    assert closure["sanitized_context_handoff_verified"] is True
    assert closure["minimal_continuity_supported"] is True
    assert closure["output_auto_approved"] is False
    assert closure["keeper_review_required"] is True
    assert closure["production_db_touched"] is False
    assert closure["canonical_state_mutated"] is False
    assert closure["review_enqueued"] is False
    assert closure["table_loop_used"] is False
    assert closure["m5_executor_used"] is False
    assert "manual_review_of_sanitized_sequence" in closure["ready_for"]
    assert "production_campaign_state" in closure["not_ready_for"]
    assert "unattended_runtime" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_calls_remaining=0" in markdown
    assert "keeper_review_required=true" in markdown
