from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_provider_constraint_warning_closure,
    build_provider_constraint_warning_closure_smoke_summary,
    render_provider_constraint_warning_closure_markdown,
)


def test_provider_constraint_warning_closure_is_safe_and_deterministic() -> None:
    closure = build_provider_constraint_warning_closure()
    smoke = build_provider_constraint_warning_closure_smoke_summary()
    markdown = render_provider_constraint_warning_closure_markdown(smoke)

    assert closure["provider_constraint_warning_closure_present"] is True
    assert closure["closure_status"] == (
        "closed_as_expected_small_model_constraint_warning"
    )
    assert closure["constraint_warning_present"] is True
    assert closure["constraint_warning_type"] == "provider_output_length_exceeded"
    assert closure["requested_constraint"] == "not_more_than_120_chinese_chars"
    assert closure["model_obeyed_constraint"] is False
    assert closure["selected_model"] == "qwen2.5:1.5b"
    assert closure["retry_performed"] is False
    assert closure["why_no_retry"] == "single_provider_call_budget_consumed"
    assert closure["raw_provider_body_persisted"] is False
    assert closure["sanitized_summary_only"] is True
    assert closure["output_auto_approved"] is False
    assert closure["keeper_review_required"] is True
    assert closure["canonical_state_mutated"] is False
    assert closure["production_db_touched"] is False
    assert closure["remaining_provider_call_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    recommendation = str(closure["guardrail_recommendation"])
    assert "review_warning" in recommendation
    assert "truncate_display_copy" in recommendation
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "constraint_warning_present=true" in markdown
    assert "provider_call_allowed_now=false" in markdown
