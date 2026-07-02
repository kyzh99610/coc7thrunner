from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_computer_use_manual_qa_plan,
    build_computer_use_manual_qa_plan_smoke_summary,
    render_computer_use_manual_qa_plan_markdown,
)


def test_computer_use_manual_qa_plan_is_local_and_non_executing() -> None:
    plan = build_computer_use_manual_qa_plan()
    smoke = build_computer_use_manual_qa_plan_smoke_summary()
    markdown = render_computer_use_manual_qa_plan_markdown(smoke)

    assert plan["computer_use_manual_qa_plan_id"] == (
        "computer_use_manual_qa_plan_v1"
    )
    assert plan["plan_status"] == "ready_for_local_browser_visual_walkthrough"
    assert {
        "browser_automation_if_available",
        "screenshot_capture_if_available",
        "computer_use_click_navigation_if_available",
    }.issubset(set(plan["allowed_tools"]))
    assert plan["local_only_scope"] is True
    assert "/app/first-playable" in plan["routes_to_visit"]
    assert "/app/manual-qa" in plan["routes_to_visit"]
    assert "debug_sections_default_collapsed" in plan["visual_checks"]
    assert "knowledge_archive_public_allowlist" in plan["visual_checks"]
    assert "first_playable" in plan["screenshot_targets"]
    assert "knowledge_archive" in plan["screenshot_targets"]
    assert {
        "provider_call",
        "recovery_execution",
        "table_loop_start",
        "m5_authorization",
    }.issubset(set(plan["must_not_happen"]))
    for field in (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    ):
        assert plan[field] is False
        assert f"- {field}=false" in markdown
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []

