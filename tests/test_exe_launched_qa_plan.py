from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_exe_launched_qa_plan,
    build_exe_launched_qa_plan_smoke_summary,
    render_exe_launched_qa_plan_markdown,
)


def test_exe_launched_qa_plan_is_read_only_and_local() -> None:
    plan = build_exe_launched_qa_plan()
    smoke = build_exe_launched_qa_plan_smoke_summary()
    markdown = render_exe_launched_qa_plan_markdown(smoke)

    assert plan["exe_launched_qa_plan_id"] == "exe_launched_qa_plan_v1"
    assert plan["plan_status"] == (
        "ready_for_exe_launched_read_only_visual_qa"
    )
    assert plan["exe_path"] == (
        "D:\\dev\\coc7thrunner\\CoCRunnerInternalLauncher.exe"
    )
    assert plan["allowed_computer_use"] is True
    assert "open_local_browser_navigation_only" in plan["allowed_clicks"]
    assert {
        "provider_call",
        "approve_reject_submit",
        "player_action_submit",
    }.issubset(set(plan["forbidden_clicks"]))
    assert {
        "launcher_window",
        "provider_readiness_section",
    }.issubset(set(plan["screenshot_targets"]))
    assert {"provider_startup", "state_write"}.issubset(
        set(plan["must_not_happen"])
    )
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
    assert "background_worker_left_running=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
