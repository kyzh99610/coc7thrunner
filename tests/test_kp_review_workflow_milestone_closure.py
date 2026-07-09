from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_kp_review_workflow_milestone_closure,
    build_kp_review_workflow_milestone_closure_smoke_summary,
    render_kp_review_workflow_milestone_closure_markdown,
)


def test_kp_review_workflow_milestone_closure_is_safe_and_closed() -> None:
    closure = build_kp_review_workflow_milestone_closure()
    smoke = build_kp_review_workflow_milestone_closure_smoke_summary()
    markdown = render_kp_review_workflow_milestone_closure_markdown(smoke)

    assert closure["kp_review_workflow_milestone_closure_present"] is True
    assert closure["milestone_status"] == (
        "closed_after_read_only_polish_and_visual_verification"
    )
    assert closure["kp_review_polish_completed"] is True
    assert closure["visual_verification_completed"] is True
    assert closure["ai_draft_not_canonical_copy_visible"] is True
    assert closure["keeper_review_required_copy_visible"] is True
    assert closure["raw_provider_body_not_persisted_copy_visible"] is True
    assert closure["sanitized_or_truncated_summary_copy_visible"] is True
    assert closure["explicit_keeper_decision_required_copy_visible"] is True
    assert closure["layout_issues_remaining"] == 0
    assert closure["console_warnings_errors"] == 0
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["output_auto_approved"] is False
    assert closure["canonical_state_mutated"] is False
    assert closure["review_enqueued"] is False
    assert "scenario_content_scaffold" in closure["ready_for"]
    assert "unattended_runtime" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_after_read_only_polish_and_visual_verification" in markdown
    assert "provider_budget=0" in markdown
    assert "provider_call_allowed_now=false" in markdown
