from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _render_public_recap_human_surface,
    _render_session_overview_human_surface,
)
from coc_runner.api.web_app_layout import (
    build_session_overview_recap_ux_audit,
    build_session_overview_recap_ux_audit_smoke_summary,
    render_session_overview_recap_ux_audit_markdown,
)

from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import _get_snapshot


def test_session_overview_recap_ux_audit_is_deterministic_and_safe() -> None:
    audit = build_session_overview_recap_ux_audit()
    smoke = build_session_overview_recap_ux_audit_smoke_summary()
    markdown = render_session_overview_recap_ux_audit_markdown(smoke)

    assert audit["session_overview_recap_ux_audit_id"] == (
        "session_overview_recap_ux_audit_v1"
    )
    assert audit["current_ui_character"] == "functional_session_data_view"
    assert audit["target_ui_character"] == (
        "human_readable_table_status_and_recap"
    )
    assert {
        "story_status_needs_clearer_top_summary",
        "clues_and_events_need_visibility_grouping",
        "recap_should_distinguish_public_vs_keeper_only",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "current_story_status",
        "visible_clues_and_threads",
        "recent_events",
    }.issubset(set(audit["recommended_overview_sections"]))
    assert {
        "public_recap",
        "keeper_private_notes",
        "unresolved_threads",
    }.issubset(set(audit["recommended_recap_sections"]))
    assert audit["required_safety_copy"] == [
        "公开回顾只包含玩家可见信息",
        "Keeper-only 内容默认不会公开",
        "回顾页面不会自动推进场景",
    ]
    assert audit["debug_default_collapsed"] is True
    assert audit["raw_ids_deemphasized"] is True
    assert audit["keeper_only_content_separated"] is True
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


def test_session_overview_is_human_facing_and_read_only(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}")

    assert response.status_code == 200
    html = response.text
    assert "会话总览 / Session Overview" in html
    assert "当前故事状态" in html
    assert "当前场景" in html
    assert "当前阶段 / Beat" in html
    assert "主持人" in html
    assert "审查状态" in html
    assert "桌面成员" in html
    assert "线索与未解事项" in html
    assert "可见性需 Keeper 确认" in html
    assert "最近发生" in html
    assert "下一步" in html
    assert "进入主持人工作区" in html
    assert "进入调查员工作区" in html
    assert "查看回顾 / 审查" in html
    assert "查看资料" in html
    assert '<details class="surface collapsible-surface">' in html
    assert '<details class="surface collapsible-surface" open>' not in html
    assert "完整 session id" in html
    assert f"<h1>{session_id}</h1>" not in html
    assert f'href="/app/sessions/{session_id}/keeper"' in html
    assert f'href="/app/sessions/{session_id}/recap"' in html
    assert f'/app/sessions/{session_id}/investigator/' in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_session_recap_separates_public_and_keeper_content(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/recap")

    assert response.status_code == 200
    html = response.text
    assert "回顾 / 审查 · Recap / Review" in html
    assert "公开回顾" in html
    assert "这里应只包含玩家已知或可公开的信息。" in html
    assert (
        "公开回顾只包含玩家可见信息；Keeper-only 内容默认不会公开。"
        in html
    )
    assert "回顾页面不会自动推进场景。" in html
    assert "未解事项" in html
    assert "审查决定" in html
    assert "已审查动作" in html
    assert "退回草稿" in html
    assert "会话历史动作" in html
    assert 'id="session-keeper-private-notes"' in html
    assert "Keeper 私密备注" in html
    assert "不要直接公开给玩家。" in html
    assert '<details id="session-keeper-private-notes" class="surface collapsible-surface">' in html
    assert '<details id="session-keeper-private-notes" class="surface collapsible-surface" open>' not in html
    assert "Keeper Recap 工具与内部记录" in html
    assert "Keeper Context Pack" in html
    assert "Compact Recap / 压缩工作摘要" in html
    assert "最近时间线" in html
    assert "Audit / Review" in html
    assert "Closeout 摘要" in html
    assert f'href="/app/sessions/{session_id}"' in html
    assert f'href="/app/sessions/{session_id}/keeper"' in html
    assert f'/playtest/sessions/{session_id}/recap' in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_public_overview_and_recap_filter_restricted_content() -> None:
    snapshot = {
        "session_id": "session-visibility-boundary",
        "keeper_id": "keeper-1",
        "keeper_name": "KP",
        "status": "active",
        "state_version": 3,
        "scenario": {
            "title": "边界测试",
            "clues": [
                {
                    "clue_id": "clue-public",
                    "title": "公开线索",
                    "text": "玩家已经看到的门牌号码。",
                    "visibility_scope": "public",
                    "status": "partially_understood",
                },
                {
                    "clue_id": "clue-kp",
                    "title": "Keeper 隐藏真相",
                    "text": "不可进入公开回顾的幕后答案。",
                    "visibility_scope": "kp_only",
                    "status": "undiscovered",
                },
            ],
        },
        "current_scene": {
            "scene_id": "scene-public",
            "title": "公开大厅",
            "summary": "调查员正在检查公开区域。",
            "phase": "investigation",
        },
        "participants": [],
        "character_states": {},
        "timeline": [
            {
                "event_type": "manual_action",
                "text": "玩家看到大厅门锁有新划痕。",
                "visibility_scope": "public",
            },
            {
                "event_type": "manual_action",
                "text": "Keeper 隐藏事件：幕后人物已经逃离。",
                "visibility_scope": "kp_only",
            },
        ],
        "draft_actions": [],
        "reviewed_actions": [],
        "authoritative_actions": [],
        "audit_log": [],
        "progress_state": {},
        "combat_context": {},
    }

    overview_html = _render_session_overview_human_surface(
        session_id="session-visibility-boundary",
        snapshot=snapshot,
    )
    recap_html = _render_public_recap_human_surface(snapshot=snapshot)
    public_html = overview_html + recap_html

    assert "公开线索" in public_html
    assert "玩家已经看到的门牌号码。" in public_html
    assert "玩家看到大厅门锁有新划痕。" in public_html
    assert "当前还没有可显示的调查员。" in overview_html
    assert "可见性需 Keeper 确认：1 条未进入公开摘要。" in overview_html
    assert "Keeper 隐藏真相" not in public_html
    assert "不可进入公开回顾的幕后答案。" not in public_html
    assert "Keeper 隐藏事件：幕后人物已经逃离。" not in public_html
