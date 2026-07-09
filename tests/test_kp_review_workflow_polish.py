from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_kp_review_workflow_boundary_copy,
    build_kp_review_workflow_polish_plan,
    build_kp_review_workflow_polish_plan_smoke_summary,
    build_kp_review_workflow_read_only_polish,
    build_kp_review_workflow_read_only_polish_smoke_summary,
    render_kp_review_workflow_boundary_copy_html,
    render_kp_review_workflow_polish_plan_markdown,
    render_kp_review_workflow_read_only_polish_markdown,
)

from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import _get_snapshot


def test_kp_review_workflow_polish_plan_is_safe() -> None:
    plan = build_kp_review_workflow_polish_plan()
    smoke = build_kp_review_workflow_polish_plan_smoke_summary()
    markdown = render_kp_review_workflow_polish_plan_markdown(smoke)

    assert plan["kp_review_workflow_polish_plan_present"] is True
    assert plan["plan_status"] == "ready_for_kp_review_workflow_polish"
    assert "clarify_ai_draft_vs_canonical_state" in plan["goals"]
    assert "clarify_keeper_review_required" in plan["goals"]
    assert "clarify_raw_provider_body_not_persisted" in plan["goals"]
    assert "clarify_no_auto_approve" in plan["goals"]
    assert plan["allowed_changes"] == [
        "copy",
        "layout",
        "read_only_status",
        "test_contracts",
    ]
    assert "provider_call" in plan["forbidden_changes"]
    assert "auto_approve" in plan["forbidden_changes"]
    assert plan["provider_budget"] == 0
    assert all(value is False for value in plan["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_budget=0" in markdown


def test_kp_review_workflow_read_only_polish_contract() -> None:
    copy = build_kp_review_workflow_boundary_copy()
    html = render_kp_review_workflow_boundary_copy_html()
    polish = build_kp_review_workflow_read_only_polish()
    smoke = build_kp_review_workflow_read_only_polish_smoke_summary()
    markdown = render_kp_review_workflow_read_only_polish_markdown(smoke)

    for text in (
        "AI 草稿，不是正式状态",
        "需要 Keeper 审查",
        "未自动批准",
        "raw provider body 未保存",
        "显示内容可能为 sanitized / truncated 摘要",
        "批准/拒绝必须由 Keeper 明确操作",
    ):
        assert text in copy["copy_lines"]
        assert text in html
    assert polish["kp_review_workflow_polish_present"] is True
    assert polish["polish_status"] == "closed_safe_read_only_review_copy_polish"
    assert polish["ai_draft_not_canonical_copy_present"] is True
    assert polish["keeper_review_required_copy_present"] is True
    assert polish["not_auto_approved_copy_present"] is True
    assert polish["raw_provider_body_not_persisted_copy_present"] is True
    assert polish["sanitized_or_truncated_summary_copy_present"] is True
    assert polish["explicit_keeper_decision_required_copy_present"] is True
    assert polish["provider_call_made"] is False
    assert polish["provider_startup_performed"] is False
    assert polish["auto_approve_performed"] is False
    assert polish["canonical_state_mutated"] is False
    assert polish["review_enqueued"] is False
    assert polish["table_loop_used"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "raw_provider_body_not_persisted_copy_present=true" in markdown


def test_keeper_review_page_shows_read_only_boundary_copy(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "AI 草稿审查边界" in html
    assert "AI 草稿，不是正式状态" in html
    assert "需要 Keeper 审查" in html
    assert "未自动批准" in html
    assert "raw provider body 未保存" in html
    assert "显示内容可能为 sanitized / truncated 摘要" in html
    assert "批准/拒绝必须由 Keeper 明确操作" in html
    assert "raw_provider_body" not in html
    assert "<script src=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot
