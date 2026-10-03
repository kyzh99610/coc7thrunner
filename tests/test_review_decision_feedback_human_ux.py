from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_review_decision_feedback_ux_audit,
    build_review_decision_feedback_ux_audit_smoke_summary,
    render_review_decision_feedback_ux_audit_markdown,
)

from tests.test_keeper_dashboard_ui import (
    KEEPER_ID,
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)


def test_review_decision_feedback_ux_audit_is_truthful_and_safe() -> None:
    audit = build_review_decision_feedback_ux_audit()
    smoke = build_review_decision_feedback_ux_audit_smoke_summary()
    markdown = render_review_decision_feedback_ux_audit_markdown(smoke)

    assert audit["review_decision_feedback_ux_audit_id"] == (
        "review_decision_feedback_ux_audit_v1"
    )
    assert audit["current_ui_character"] == (
        "review_actions_exist_but_feedback_needs_clarity"
    )
    assert audit["target_ui_character"] == "keeper_review_decision_feedback_loop"
    assert {
        "approve_reject_result_needs_clearer_human_summary",
        "official_vs_pending_state_boundary_needs_clearer_copy",
        "post_review_next_step_needs_stronger_cta",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "decision_result_banner",
        "what_changed_summary",
        "what_did_not_change_safety_summary",
        "next_keeper_step",
    }.issubset(set(audit["recommended_feedback_sections"]))
    assert audit["approve_semantics"] == (
        "creates_reviewed_and_authoritative_action"
    )
    assert audit["reject_semantics"] == (
        "records_rejection_without_authoritative_action"
    )
    assert audit["debug_default_collapsed"] is True
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    for field in (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "new_production_db_write_added",
        "new_canonical_mutation_added",
        "new_review_enqueue_added",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    ):
        assert audit[field] is False
        assert f"- {field}=false" in markdown


def _submit_review(
    client: TestClient,
    *,
    decision: str,
    editor_notes: str,
) -> str:
    session_id = _start_keeper_dashboard_session(client)
    _, draft_id = _advance_keeper_dashboard_session(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/draft-actions/{draft_id}/review",
        data={
            "reviewer_id": KEEPER_ID,
            "decision": decision,
            "editor_notes": editor_notes,
        },
    )
    assert response.status_code == 200
    return response.text


def test_approve_feedback_reports_existing_authoritative_semantics(
    client: TestClient,
) -> None:
    html = _submit_review(
        client,
        decision="approve",
        editor_notes="采用修改后的证词版本。",
    )

    assert "已采纳并写入当前会话历史" in html
    assert "已批准草稿行动并写入权威历史" in html
    assert "创建 ReviewedAction 与 AuthoritativeAction" in html
    assert "不再只是待确认草稿" in html
    assert "这次操作改变了什么" in html
    assert "没有额外自动发生的事" in html
    assert "没有额外调用 provider" in html
    assert "玩家 / 调查员可见性" in html
    assert "取决于已批准动作的 visibility scope" in html
    assert "审查后下一步" in html
    assert "回到主持人工作区" in html
    assert "查看会话总览" in html
    assert "进入下一轮" in html
    assert '<details class="web-shell-advanced">' in html
    assert '<details class="web-shell-advanced" open>' not in html
    assert "decision：<code>approve</code>" in html


def test_reject_feedback_reports_no_authoritative_action(client: TestClient) -> None:
    html = _submit_review(
        client,
        decision="reject",
        editor_notes="线索公开过早，退回重写。",
    )

    assert "草稿已退回" in html
    assert "已拒绝草稿行动，未写入权威历史" in html
    assert "本次拒绝没有创建 authoritative action" in html
    assert "仅记录了草稿拒绝状态与本次审查审计" in html
    assert "没有自动公开给玩家" in html
    assert "没有自动推进场景" in html
    assert "没有创建 authoritative action" in html
    assert "authoritative action id：<code>none</code>" in html
    assert "decision：<code>reject</code>" in html


def test_no_action_feedback_waits_for_keeper_review(client: TestClient) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "等待 Keeper 审查" in html
    assert "请先检查 AI 草稿，再决定编辑后采纳或退回。" in html
    assert "当前没有提交新的审查动作，桌面状态保持原样。" in html
    assert "没有自动写入正式状态" in html
    assert "没有自动调用 provider" in html
    assert "decision：<code>none</code>" in html
    assert "raw_provider_body" not in html
    assert "<script src=" not in html
    assert "https://" not in html


def test_new_session_without_draft_does_not_show_false_pending_review(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert 'id="review-decision-feedback"' not in html
    assert "等待 Keeper 审查" not in html
    assert "当前没有待审 AI 草稿" in html
    assert "当前跑团状态" in html
    assert "本局尚未开始" in html
    assert 'href="#keeper-live-controls"' in html
    next_action = html.split('<article id="keeper-demo-turn"', 1)[1].split("</article>", 1)[0]
    assert "前往开始本局" in next_action
    assert "开始一轮人工监督草稿" not in next_action
