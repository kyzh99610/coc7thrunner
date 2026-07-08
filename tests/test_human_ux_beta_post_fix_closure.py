from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_human_ux_beta_post_fix_closure,
    build_human_ux_beta_post_fix_closure_smoke_summary,
    build_next_track_waiting_state_refresh,
    build_next_track_waiting_state_refresh_smoke_summary,
    render_human_ux_beta_post_fix_closure_markdown,
    render_next_track_waiting_state_refresh_markdown,
)


def test_human_ux_beta_post_fix_closure_remains_non_release() -> None:
    closure = build_human_ux_beta_post_fix_closure()
    smoke = build_human_ux_beta_post_fix_closure_smoke_summary()
    markdown = render_human_ux_beta_post_fix_closure_markdown(smoke)

    assert closure["human_ux_beta_post_fix_closure_id"] == (
        "human_ux_beta_post_fix_closure_v1"
    )
    assert closure["post_fix_status"] == "closed_after_safe_manual_qa_fix"
    assert closure["human_ux_beta_milestone_closed"] is True
    assert closure["manual_qa_bugfix_queue_closed"] is True
    assert closure["issues_found_count"] == 1
    assert closure["issues_fixed_count"] == 1
    assert closure["remaining_blocking_issues_count"] == 0
    assert closure["fixed_issue_ids"] == ["ux_bug_001"]
    assert "卡片内换行" in closure["fixed_issue_summary"]
    assert closure["safe_to_continue_visual_polish"] is True
    assert closure["safe_to_continue_provider_demo_readiness"] is False
    assert closure["safe_to_continue_m5"] is False
    assert "manual_qa_review" in closure["ready_for"]
    assert "public_release" not in closure["ready_for"]
    assert "public_release" in closure["not_ready_for"]
    assert "m5_executor_work" in closure["not_ready_for"]
    assert not any(closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "post_fix_status=closed_after_safe_manual_qa_fix" in markdown
    assert "remaining_blocking_issues_count=0" in markdown
    assert "provider_call_made=false" in markdown


def test_next_track_refresh_waits_for_user_direction() -> None:
    refresh = build_next_track_waiting_state_refresh()
    smoke = build_next_track_waiting_state_refresh_smoke_summary()
    markdown = render_next_track_waiting_state_refresh_markdown(smoke)

    assert refresh["next_track_waiting_state_refresh_id"] == (
        "next_track_waiting_state_refresh_v1"
    )
    assert refresh["gate_status"] == "waiting_for_user_direction"
    assert refresh["previous_track_completed"] == "manual_qa_bugfix_queue"
    assert refresh["previous_track_status"] == "closed_safe_fixes_applied"
    assert refresh["human_ux_beta_closed"] is True
    assert refresh["remaining_blocking_issues_count"] == 0
    assert refresh["default_recommended_track"] == "visual_polish_followup"
    assert {
        "visual_polish_followup",
        "supervised_provider_demo_readiness",
        "m5_pre_authorization_design_review",
        "packaging_distribution_research_only",
    }.issubset(set(refresh["allowed_next_tracks"]))
    not_allowed = set(
        refresh["not_allowed_without_explicit_user_authorization"]
    )
    assert "provider_autocall" in not_allowed
    assert "m5_executor_implementation" in not_allowed
    assert not any(refresh["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "gate_status=waiting_for_user_direction" in markdown
    assert "default_recommended_track=visual_polish_followup" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
