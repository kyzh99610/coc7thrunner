from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_web_shell_ux_audit,
    build_web_shell_ux_audit_smoke_summary,
    render_web_shell_ux_audit_smoke_markdown,
)

from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import _get_snapshot


def test_web_shell_ux_audit_is_json_first_and_non_executing() -> None:
    audit = build_web_shell_ux_audit()
    smoke = build_web_shell_ux_audit_smoke_summary()
    markdown = render_web_shell_ux_audit_smoke_markdown(smoke)

    assert audit["web_shell_ux_audit_id"] == "web_shell_ux_audit_v1"
    assert audit["current_ui_character"] == "experimental_demo_harness"
    assert audit["target_ui_character"] == "local_coc_table_and_keeper_workspace"
    assert {
        "title_reads_as_ai_experiment",
        "demo_control_surface_is_too_technical",
        "session_id_too_prominent",
        "workflow_terms_are_engineering_facing",
    }.issubset(set(audit["primary_problems"]))
    assert audit["recommended_identity"] == {
        "title_zh": "本地克苏鲁跑团桌面",
        "title_en": "Local CoC Table",
        "subtitle_zh": (
            "本地 / internal 使用：继续会话、推进一轮人工监督草稿、审查 AI 草稿。"
            "所有内容仍需人工审查。"
        ),
    }
    assert audit["recommended_primary_actions"] == [
        "继续当前会话",
        "开始一轮人工监督草稿",
        "打开人工审查工作区",
    ]
    assert audit["recommended_nav_labels"] == [
        "会话",
        "主持人",
        "调查员",
        "资料",
        "回顾 / 审查",
        "高级",
    ]
    assert audit["advanced_info_default_collapsed"] is True
    assert audit["raw_session_ids_deemphasized"] is True
    assert audit["debug_terms_default_collapsed"] is True
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    for field in (
        "provider_call_made",
        "command_executed",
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


def test_experimental_web_shell_is_human_facing_without_mutating_session(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo")

    assert response.status_code == 200
    html = response.text
    assert "<h1>本地克苏鲁跑团桌面</h1>" in html
    assert "Local CoC Table" in html
    assert "<h1>AI KP + AI Investigator Demo Harness</h1>" not in html
    assert "本地跑团工作台" in html
    assert "Local CoC Workspace" in html
    assert "开始 / 继续" in html
    assert "主持人工作区" in html
    assert "会话总览" in html
    assert "开始本地会话" in html
    assert "继续当前会话" in html
    assert "开始一轮人工监督草稿" in html
    assert "查看会话总览" in html
    assert "仅本地 · AI 草稿需人工审查 · 不自动执行 recovery · 不自动写入生产状态" in html
    assert "会话" in html
    assert "调查员" in html
    assert "资料" in html
    assert "回顾 / 审查" in html
    assert '<details class="web-shell-advanced">' in html
    assert '<details class="web-shell-advanced" open>' not in html
    assert f"<h1>{session_id}</h1>" not in html
    assert f"<strong>session {session_id}</strong>" not in html
    assert "AI KP + AI Investigator Demo Harness" in html
    assert html.index("AI KP + AI Investigator Demo Harness") > html.index(
        "<summary>高级 / Debug</summary>"
    )
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot
