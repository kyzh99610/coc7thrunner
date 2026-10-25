from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _render_keeper_first_turn_human_surface
from coc_runner.api.web_app_layout import (
    build_keeper_workspace_first_run_ux_audit,
    build_keeper_workspace_first_run_ux_audit_smoke_summary,
    render_keeper_workspace_first_run_ux_audit_markdown,
)

from tests.test_keeper_dashboard_ui import (
    KEEPER_ID,
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import _get_snapshot


def test_keeper_workspace_first_run_ux_audit_is_deterministic_and_safe() -> None:
    audit = build_keeper_workspace_first_run_ux_audit()
    smoke = build_keeper_workspace_first_run_ux_audit_smoke_summary()
    markdown = render_keeper_workspace_first_run_ux_audit_markdown(smoke)

    assert audit["keeper_workspace_first_run_ux_audit_id"] == (
        "keeper_workspace_first_run_ux_audit_v1"
    )
    assert audit["current_ui_character"] == "partly_polished_demo_workspace"
    assert audit["target_ui_character"] == "human_guided_keeper_turn_console"
    assert {
        "next_action_not_obvious_enough",
        "ai_draft_review_path_not_prominent_enough",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "current_table_status",
        "next_keeper_action",
        "supervised_ai_draft_review",
        "recent_table_events",
    }.issubset(set(audit["recommended_sections"]))
    assert audit["recommended_primary_cta"] == "开始一轮人工监督草稿"
    assert audit["debug_terms_default_collapsed"] is True
    assert audit["raw_ids_deemphasized"] is True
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


def test_keeper_workspace_human_first_turn_surface_is_read_only(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": KEEPER_ID,
            "target_status": "active",
            "expected_state_version": _get_snapshot(client, session_id)["state_version"],
        },
    )
    assert started.status_code == 200
    assert _get_snapshot(client, session_id)["status"] == "active"
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "当前跑团状态" in html
    assert "当前阶段" in html
    assert "当前角色 / 调查员" in html
    assert "当前主持人任务" in html
    assert "审查状态" in html
    assert "下一步建议" in html
    assert "开始一轮人工监督草稿" in html
    assert "人工审查说明" in html
    assert "AI 只生成草稿" in html
    assert "正式叙事、线索公开、状态推进都需要 Keeper 审查。" in html
    assert "最近桌面事件" in html
    assert "仅本地 · AI 草稿需人工审查 · 不自动写入正式状态 · 不自动调用 provider" in html
    assert f"<h1>{session_id}</h1>" not in html
    assert "完整 session id" in html
    assert "one-shot-control / bounded / rerun / fresh" in html
    assert '<details class="web-shell-advanced">' in html
    assert '<details class="web-shell-advanced" open>' not in html
    assert 'id="keeper-draft-review"' in html
    assert (
        f'href="/app/sessions/{session_id}/experimental-ai-demo#experimental-demo-one-shot-control"'
        in html
    )
    assert f'action="/app/sessions/{session_id}/keeper/lifecycle"' in html
    assert f'action="/app/sessions/{session_id}/keeper/prompts/' in html
    assert f'action="/app/sessions/{session_id}/draft-actions/' in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_keeper_first_turn_surface_has_honest_empty_event_fallback() -> None:
    html = _render_keeper_first_turn_human_surface(
        session_id="session-keeper-first-turn-empty-events",
        snapshot={
            "session_id": "session-keeper-first-turn-empty-events",
            "status": "active",
            "keeper_id": "keeper-1",
            "keeper_name": "KP",
            "scenario": {"title": "测试场景"},
            "participants": [],
            "current_scene": {"title": "会话准备"},
            "progress_state": {},
        },
        keeper_view={
            "keeper_workflow": {"active_prompts": []},
            "visible_draft_actions": [],
            "visible_events": [],
        },
    )

    assert "最近桌面事件" in html
    assert "暂无可显示事件；开始本局或保存人工裁定后，可在这里回看桌面记录。" in html
    assert "当前没有待审 AI 草稿" in html
    assert "查看桌面状态并决定下一步" in html
