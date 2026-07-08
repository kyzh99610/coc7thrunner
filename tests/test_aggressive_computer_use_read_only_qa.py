from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_aggressive_computer_use_read_only_qa_plan,
    build_aggressive_computer_use_read_only_qa_plan_smoke_summary,
    build_aggressive_computer_use_qa_closure,
    build_aggressive_computer_use_qa_closure_smoke_summary,
    render_aggressive_computer_use_read_only_qa_plan_markdown,
    render_aggressive_computer_use_qa_closure_markdown,
    WEB_APP_SHELL_STYLES,
)


def test_aggressive_computer_use_plan_is_read_only() -> None:
    plan = build_aggressive_computer_use_read_only_qa_plan()
    smoke = build_aggressive_computer_use_read_only_qa_plan_smoke_summary()
    markdown = render_aggressive_computer_use_read_only_qa_plan_markdown(smoke)

    assert plan["aggressive_computer_use_read_only_qa_plan_id"] == (
        "aggressive_computer_use_read_only_qa_plan_v1"
    )
    assert plan["plan_status"] == "ready_for_aggressive_local_read_only_qa"
    assert plan["computer_use_allowed"] is True
    assert plan["exe_launch_allowed"] is True
    assert {
        "launcher_window",
        "manual_qa",
        "provider_readiness",
        "investigator_workspace",
        "knowledge_archive",
    }.issubset(set(plan["qa_routes"]))
    assert {"desktop_1280x720", "narrow_390x844"}.issubset(
        set(plan["viewport_matrix"])
    )
    assert {"keyboard_navigation", "provider_not_authorized_copy"}.issubset(
        set(plan["checks"])
    )
    assert {
        "provider_call",
        "approve_reject_submit",
        "player_action_submit",
        "m5_executor_control",
    }.issubset(set(plan["forbidden_actions"]))
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    assert all(plan[field] is False for field in side_effect_fields)
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_made=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown


def test_aggressive_computer_use_qa_closure_records_safe_visual_fixes() -> None:
    closure = build_aggressive_computer_use_qa_closure()
    smoke = build_aggressive_computer_use_qa_closure_smoke_summary()
    markdown = render_aggressive_computer_use_qa_closure_markdown(smoke)

    assert closure["aggressive_qa_closure_present"] is True
    assert closure["aggressive_qa_status"] == (
        "closed_safe_visual_fixes_applied"
    )
    assert closure["product_issues_found_count"] == 2
    assert closure["safe_visual_issues_fixed_count"] == 2
    assert closure["visibility_boundary_issues_found"] == 0
    assert closure["provider_authorization_boundary_verified"] is True
    assert closure["keyboard_focusable_controls_discovered"] == 21
    assert closure["console_warnings_errors"] == 0
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "closed_safe_visual_fixes_applied" in markdown
    assert "provider_call_made=false" in markdown
    assert "background_worker_left_running=false" in markdown


def test_long_technical_metadata_wraps_without_layout_overflow() -> None:
    assert ".helper {" in WEB_APP_SHELL_STYLES
    assert ".metric span {" in WEB_APP_SHELL_STYLES
    assert WEB_APP_SHELL_STYLES.count("overflow-wrap: anywhere;") >= 2
    assert WEB_APP_SHELL_STYLES.count("word-break: break-word;") >= 2
