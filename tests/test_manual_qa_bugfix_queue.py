from __future__ import annotations

from coc_runner.api.web_app_layout import (
    WEB_APP_SHELL_STYLES,
    build_manual_qa_bugfix_queue_audit,
    build_manual_qa_bugfix_queue_audit_smoke_summary,
    build_manual_qa_bugfix_queue_closure,
    build_manual_qa_bugfix_queue_closure_smoke_summary,
    render_manual_qa_bugfix_queue_audit_markdown,
    render_manual_qa_bugfix_queue_closure_markdown,
)


def test_manual_qa_bugfix_queue_records_real_safe_layout_issue() -> None:
    audit = build_manual_qa_bugfix_queue_audit()
    smoke = build_manual_qa_bugfix_queue_audit_smoke_summary()
    markdown = render_manual_qa_bugfix_queue_audit_markdown(smoke)

    assert audit["manual_qa_bugfix_queue_audit_id"] == (
        "manual_qa_bugfix_queue_audit_v1"
    )
    assert audit["audit_status"] == "completed_read_only_bugfix_queue_audit"
    assert audit["source_track"] == "manual_qa_bugfix_queue"
    assert {
        "first_playable",
        "manual_qa",
        "keeper_workspace",
        "investigator_workspace",
        "knowledge_clue_archive",
    }.issubset(set(audit["routes_reviewed"]))
    assert audit["issues_found_count"] == len(audit["issues"]) == 1
    issue = audit["issues"][0]
    assert issue == {
        "id": "ux_bug_001",
        "severity": "low",
        "surface": "manual_qa",
        "type": "layout",
        "description": (
            "1280x720 下，Launcher 检查卡片中的 "
            "CoCRunnerInternalLauncher.exe 与相邻文案越过卡片右边界。"
        ),
        "recommended_fix": (
            "允许 Manual QA 检查项收缩，并在卡片内换行长 token。"
        ),
        "safe_to_fix_now": True,
        "requires_user_authorization": False,
    }
    assert audit["recommended_fixes"] == [issue["recommended_fix"]]
    assert audit["safe_to_continue_provider_demo_readiness"] is False
    assert audit["safe_to_continue_m5"] is False
    for field in (
        "provider_call_made",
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
    ):
        assert audit[field] is False
        assert f"- {field}=false" in markdown
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []


def test_manual_qa_bugfix_queue_closes_after_safe_css_fix() -> None:
    closure = build_manual_qa_bugfix_queue_closure()
    smoke = build_manual_qa_bugfix_queue_closure_smoke_summary()
    markdown = render_manual_qa_bugfix_queue_closure_markdown(smoke)

    assert closure["manual_qa_bugfix_queue_closure_id"] == (
        "manual_qa_bugfix_queue_closure_v1"
    )
    assert closure["manual_qa_bugfix_queue_status"] == (
        "closed_safe_fixes_applied"
    )
    assert closure["issues_found_count"] == 1
    assert closure["issues_fixed_count"] == 1
    assert closure["fixed_issue_ids"] == ["ux_bug_001"]
    assert closure["safe_to_continue_visual_polish"] is True
    assert closure["safe_to_continue_provider_demo_readiness"] is False
    assert closure["safe_to_continue_m5"] is False
    assert ".manual-qa-list li" in WEB_APP_SHELL_STYLES
    assert "min-width: 0;" in WEB_APP_SHELL_STYLES
    assert "overflow-wrap: anywhere;" in WEB_APP_SHELL_STYLES
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "manual_qa_bugfix_queue_status=closed_safe_fixes_applied" in markdown
    assert "issues_fixed_count=1" in markdown
    assert "provider_call_made=false" in markdown
