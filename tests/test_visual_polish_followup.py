from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_visual_polish_followup_audit,
    build_visual_polish_followup_audit_smoke_summary,
    build_visual_polish_followup_closure,
    build_visual_polish_followup_closure_smoke_summary,
    render_visual_polish_followup_audit_markdown,
    render_visual_polish_followup_closure_markdown,
)


def test_visual_polish_audit_records_chinese_first_sessions_issue() -> None:
    audit = build_visual_polish_followup_audit()
    smoke = build_visual_polish_followup_audit_smoke_summary()
    markdown = render_visual_polish_followup_audit_markdown(smoke)

    assert audit["visual_polish_followup_audit_id"] == (
        "visual_polish_followup_audit_v1"
    )
    assert audit["audit_status"] == "completed_read_only_visual_polish_audit"
    assert audit["source_track"] == "visual_polish_followup"
    assert {
        "first_playable",
        "manual_qa",
        "keeper_workspace",
        "investigator_workspace",
        "knowledge_clue_archive",
    }.issubset(set(audit["routes_reviewed"]))
    assert audit["safe_polish_issue_count"] == len(audit["issues"]) == 1
    issue = audit["issues"][0]
    assert issue["id"] == "visual_polish_001"
    assert issue["severity"] == "low"
    assert issue["surface"] == "sessions"
    assert issue["type"] == "hierarchy"
    assert issue["safe_to_fix_now"] is True
    assert issue["requires_user_authorization"] is False
    assert audit["recommended_polish_fixes"] == [issue["recommended_fix"]]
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


def test_sessions_page_uses_chinese_first_identity(client: TestClient) -> None:
    response = client.get("/app/sessions")

    assert response.status_code == 200
    html = response.text
    assert "<title>会话工作区</title>" in html
    assert "<h1>会话工作区</h1>" in html
    assert "集中查看当前会话与分组" in html
    assert "Session Workspace Index" not in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html


def test_visual_polish_closes_after_safe_copy_fix() -> None:
    closure = build_visual_polish_followup_closure()
    smoke = build_visual_polish_followup_closure_smoke_summary()
    markdown = render_visual_polish_followup_closure_markdown(smoke)

    assert closure["visual_polish_followup_closure_id"] == (
        "visual_polish_followup_closure_v1"
    )
    assert closure["visual_polish_followup_status"] == (
        "closed_safe_polish_fixes_applied"
    )
    assert closure["safe_polish_issue_count"] == 1
    assert closure["issues_fixed_count"] == 1
    assert closure["fixed_issue_ids"] == ["visual_polish_001"]
    assert closure["safe_to_continue_provider_demo_readiness"] is False
    assert closure["safe_to_continue_m5"] is False
    assert not any(
        value
        for key, value in closure.items()
        if key.endswith("_made")
        or key.endswith("_executed")
        or key.endswith("_used")
        or key.endswith("_running")
        or key.endswith("_touched")
        or key.endswith("_written")
        or key.endswith("_mutated")
        or key.endswith("_enqueued")
        or key.endswith("_updated")
        or key.endswith("_performed")
        or key.endswith("_added")
        or key.endswith("_rebuilt")
        or key.endswith("_now")
    )
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert (
        "visual_polish_followup_status=closed_safe_polish_fixes_applied"
        in markdown
    )
    assert "issues_fixed_count=1" in markdown
    assert "provider_call_made=false" in markdown
