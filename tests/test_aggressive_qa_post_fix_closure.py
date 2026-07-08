from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_aggressive_qa_post_fix_closure,
    build_aggressive_qa_post_fix_closure_smoke_summary,
    build_provider_authorization_waiting_gate_after_aggressive_qa,
    build_provider_authorization_waiting_gate_after_aggressive_qa_smoke_summary,
    render_aggressive_qa_post_fix_closure_markdown,
    render_provider_authorization_waiting_gate_after_aggressive_qa_markdown,
)


def test_aggressive_qa_post_fix_closure_is_complete_and_safe() -> None:
    closure = build_aggressive_qa_post_fix_closure()
    smoke = build_aggressive_qa_post_fix_closure_smoke_summary()
    markdown = render_aggressive_qa_post_fix_closure_markdown(smoke)

    assert closure["aggressive_qa_post_fix_closure_present"] is True
    assert closure["aggressive_qa_post_fix_closure_id"] == (
        "aggressive_qa_post_fix_closure_v1"
    )
    assert closure["post_fix_status"] == (
        "closed_after_aggressive_read_only_qa_safe_visual_fixes"
    )
    assert closure["aggressive_qa_closed"] is True
    assert closure["exe_entrypoint_verified"] is True
    assert closure["browser_handoff_verified"] is True
    assert closure["desktop_and_narrow_viewports_checked"] is True
    assert closure["keyboard_checks_completed"] is True
    assert closure["screenshots_captured"] == 17
    assert closure["routes_checked"] == 13
    assert closure["console_warnings_errors"] == 0
    assert closure["product_issues_found_count"] == 2
    assert closure["safe_visual_issues_fixed_count"] == 2
    assert closure["remaining_product_issues_count"] == 0
    assert closure["visibility_boundary_issues_found"] == 0
    assert {
        "aggressive_qa_001_ai_draft_metric_overflow",
        "aggressive_qa_002_provider_readiness_metadata_overflow",
    }.issubset(set(closure["fixed_issue_ids"]))
    assert closure["provider_authorization_boundary_verified"] is True
    assert "provider_call" in closure["not_ready_for"]
    assert "m5_executor_work" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "remaining_product_issues_count=0" in markdown
    assert "provider_call_made=false" in markdown


def test_provider_authorization_gate_still_waits_after_aggressive_qa() -> None:
    gate = build_provider_authorization_waiting_gate_after_aggressive_qa()
    smoke = (
        build_provider_authorization_waiting_gate_after_aggressive_qa_smoke_summary()
    )
    markdown = (
        render_provider_authorization_waiting_gate_after_aggressive_qa_markdown(
            smoke
        )
    )

    assert gate["provider_authorization_waiting_gate_refresh_present"] is True
    assert gate["gate_status"] == "waiting_for_explicit_user_authorization"
    assert gate["previous_track_completed"] == (
        "aggressive_exe_browser_read_only_qa"
    )
    assert gate["aggressive_qa_closed"] is True
    assert gate["remaining_product_issues_count"] == 0
    assert gate["visibility_boundary_issues_found"] == 0
    assert gate["provider_call_allowed_now"] is False
    assert gate["provider_startup_allowed_now"] is False
    assert gate["provider_autocall_allowed_now"] is False
    assert gate["explicit_user_authorization_required_before_provider_call"] is True
    assert gate["minimum_future_authorization_phrase"] == (
        "Authorize one supervised local provider turn"
    )
    scope = gate["future_allowed_scope_after_authorization"]
    assert scope["scope"] == "single_supervised_local_provider_turn"
    assert scope["turn_limit"] == 1
    assert scope["requires_keeper_review"] is True
    assert scope["raw_provider_body_persisted"] is False
    assert scope["table_loop_allowed"] is False
    assert scope["m5_executor_allowed"] is False
    assert scope["background_worker_allowed"] is False
    assert all(value is False for value in gate["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_allowed_now=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
