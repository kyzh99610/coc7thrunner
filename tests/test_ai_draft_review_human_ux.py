from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _render_draft_cards
from coc_runner.api.web_app_layout import (
    build_ai_draft_review_ux_audit,
    build_ai_draft_review_ux_audit_smoke_summary,
    render_ai_draft_review_ux_audit_markdown,
)

from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import _get_snapshot


def test_ai_draft_review_ux_audit_is_deterministic_and_safe() -> None:
    audit = build_ai_draft_review_ux_audit()
    smoke = build_ai_draft_review_ux_audit_smoke_summary()
    markdown = render_ai_draft_review_ux_audit_markdown(smoke)

    assert audit["ai_draft_review_ux_audit_id"] == "ai_draft_review_ux_audit_v1"
    assert audit["current_ui_character"] == "review_capable_but_still_technical"
    assert audit["target_ui_character"] == "keeper_safe_draft_review_console"
    assert {
        "draft_vs_official_result_boundary_needs_clearer_labeling",
        "keeper_edit_path_needs_stronger_visual_priority",
        "ai_provenance_and_debug_should_be_collapsed_by_default",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "draft_status_header",
        "ai_draft_card",
        "keeper_edit_box",
        "review_decision_actions",
    }.issubset(set(audit["recommended_sections"]))
    assert audit["recommended_primary_actions"] == [
        "采纳为待确认文本",
        "编辑后采纳",
        "退回草稿",
        "只保存为审查备注",
    ]
    assert "AI 草稿不是正式结果" in audit["required_safety_copy"]
    assert audit["debug_default_collapsed"] is True
    assert audit["raw_provider_output_hidden"] is True
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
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
        assert audit[field] is False
        assert f"- {field}=false" in markdown


def test_ai_draft_review_page_render_is_read_only(client: TestClient) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "AI 草稿审查" in html
    assert "草稿 · 需 Keeper 审查" in html
    assert "AI 草稿不是正式结果；Keeper 审查后才可进入桌面叙事。" in html
    assert "AI 生成草稿" in html
    assert "请检查语气、线索公开、规则影响与玩家可见性。" in html
    assert all(draft["visibility_scope"] == "kp_only" for draft in before_snapshot["draft_actions"])
    assert "Keeper 最终限定可见文本" in html
    assert "仅 Keeper 可见" in html
    assert "修改这里的正文后，请用“采用修改后文本”" in html
    assert 'name="final_text" rows="6" maxlength="4000" required' in html
    assert 'name="editor_notes" rows="3"' in html
    assert 'name="decision" value="edit">采用修改后文本</button>' in html
    assert 'name="decision" value="approve">原样批准</button>' in html
    assert 'name="decision" value="reject">退回草稿</button>' in html
    assert 'name="decision" value="save-copy" formnovalidate>保存私人审稿副本</button>' in html
    assert "采纳为待确认文本 · 稍后实现" not in html
    assert "只保存为审查备注 · 稍后实现" not in html
    assert "载入已保存的私人审稿" not in html
    assert "审查后下一步" in html
    assert "确认文本后，再决定是否公开线索、推进场景或记录为回顾。" in html
    assert "高级 / Debug / Provenance" in html
    assert '<details class="web-shell-advanced ai-draft-provenance">' in html
    assert '<details class="web-shell-advanced ai-draft-provenance" open>' not in html
    assert html.index("Keeper 最终限定可见文本") < html.index("高级 / Debug / Provenance")
    assert f'action="/app/sessions/{session_id}/draft-actions/' in html
    assert "raw_provider_body" not in html
    assert "raw_model_output" not in html
    assert "<script src=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_ai_draft_review_panel_has_honest_empty_state() -> None:
    html = _render_draft_cards(
        [],
        snapshot={},
        session_id="session-empty-review",
        reviewer_id="keeper-1",
    )

    assert "暂无待审草稿" in html
    assert "Investigator 提交行动后，Keeper 可在当前页准备一条 deterministic 待审草稿。" in html
    assert "当前没有待审草稿。" in html
