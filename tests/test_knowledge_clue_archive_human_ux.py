from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _render_knowledge_clue_archive_surface
from coc_runner.api.web_app_layout import (
    build_knowledge_clue_archive_ux_audit,
    build_knowledge_clue_archive_ux_audit_smoke_summary,
    render_knowledge_clue_archive_ux_audit_markdown,
)

from tests.helpers import make_participant, make_scenario
from tests.test_investigator_playtest_ui import _start_investigator_ui_session
from tests.test_session_import import _get_snapshot


def test_knowledge_clue_archive_ux_audit_is_deterministic_and_safe() -> None:
    audit = build_knowledge_clue_archive_ux_audit()
    smoke = build_knowledge_clue_archive_ux_audit_smoke_summary()
    markdown = render_knowledge_clue_archive_ux_audit_markdown(smoke)

    assert audit["knowledge_clue_archive_ux_audit_id"] == (
        "knowledge_clue_archive_ux_audit_v1"
    )
    assert audit["current_ui_character"] == "functional_knowledge_data_view"
    assert audit["target_ui_character"] == (
        "human_readable_case_file_and_clue_archive"
    )
    assert {
        "clues_need_case_file_grouping",
        "visibility_scope_needs_stronger_labels",
        "keeper_only_and_hidden_clues_need_default_separation",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "case_file_header",
        "public_and_shared_clues",
        "keeper_private_notes",
        "hidden_or_unrevealed_clues",
        "open_threads",
    }.issubset(set(audit["recommended_sections"]))
    assert audit["required_safety_copy"] == [
        "玩家可见区域只显示 public/shared_clue",
        "Keeper-only 和 hidden clue 默认不公开",
        "资料页不会自动推进场景",
    ]
    assert audit["public_clue_scope_allowlist"] == ["public", "shared_clue"]
    assert audit["keeper_only_content_default_collapsed"] is True
    assert audit["hidden_clue_content_default_collapsed"] is True
    assert audit["debug_default_collapsed"] is True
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


def _case_file_scenario() -> dict:
    return make_scenario(
        start_scene_id="scene.foyer",
        scenes=[
            {
                "scene_id": "scene.foyer",
                "title": "公开前厅",
                "summary": "调查员正在前厅整理证词。",
                "revealed": True,
                "visibility_scope": "public",
                "linked_clue_ids": ["clue-public", "clue-shared"],
            },
            {
                "scene_id": "scene.hidden-room",
                "title": "隐藏房间",
                "summary": "尚未公开的幕后房间。",
                "revealed": False,
                "visibility_scope": "kp_only",
                "linked_clue_ids": ["clue-hidden"],
            },
        ],
        clues=[
            {
                "clue_id": "clue-public",
                "title": "公开门牌",
                "text": "所有调查员都看见门牌上的新划痕。",
                "visibility_scope": "public",
                "status": "partially_understood",
            },
            {
                "clue_id": "clue-shared",
                "title": "共享证词",
                "text": "队伍已经共享夜班柜员的公开证词。",
                "visibility_scope": "shared_clue",
                "status": "shared_with_party",
            },
            {
                "clue_id": "clue-kp",
                "title": "Keeper 幕后答案",
                "text": "不可复制进玩家区域的 Keeper-only 真相。",
                "visibility_scope": "kp_only",
            },
            {
                "clue_id": "clue-hidden",
                "title": "未公开暗门",
                "text": "不可复制进玩家区域的 hidden clue 正文。",
                "visibility_scope": "hidden_clue",
            },
        ],
    )


def test_knowledge_clue_archive_is_player_safe_and_read_only(
    client: TestClient,
) -> None:
    session_id = _start_investigator_ui_session(
        client,
        participants=[make_participant("investigator-1", "林舟")],
        scenario=_case_file_scenario(),
    )
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(f"/app/knowledge?session_id={session_id}")

    assert response.status_code == 200
    html = response.text
    assert "案件资料" in html
    assert "这里整理当前会话的线索、公开信息、Keeper 备注与未解事项。" in html
    assert (
        "玩家可见区域只显示 public / shared_clue；Keeper-only 与 hidden clue "
        "默认不公开。资料页不会自动推进场景。"
    ) in html
    assert "玩家可见线索" in html
    assert "公开门牌" in html
    assert "所有调查员都看见门牌上的新划痕。" in html
    assert "共享证词" in html
    assert "队伍已经共享夜班柜员的公开证词。" in html
    assert "公开前厅" in html
    assert "Keeper 幕后答案" not in html
    assert "不可复制进玩家区域的 Keeper-only 真相。" not in html
    assert "未公开暗门" not in html
    assert "不可复制进玩家区域的 hidden clue 正文。" not in html
    assert "Keeper 私密备注" in html
    assert "不要直接公开给玩家。" in html
    assert 'id="knowledge-keeper-private-notes"' in html
    assert 'id="knowledge-hidden-clues"' in html
    assert '<details id="knowledge-keeper-private-notes" class="surface collapsible-surface" open>' not in html
    assert '<details id="knowledge-hidden-clues" class="surface collapsible-surface" open>' not in html
    assert "这些线索尚未公开；不要放入玩家可见区域。" in html
    assert "未解事项" in html
    assert "资料审查状态" in html
    assert "玩家可见" in html
    assert "下一步" in html
    assert "回到主持人工作区" in html
    assert "查看回顾 / 审查" in html
    assert "进入调查员视图" in html
    assert "查看会话总览" in html
    assert "高级 / Debug / Provenance" in html
    assert '<details class="surface collapsible-surface" open>' not in html
    assert f'href="/app/sessions/{session_id}/keeper"' in html
    assert f'href="/app/sessions/{session_id}/recap"' in html
    assert f'href="/app/sessions/{session_id}"' in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_knowledge_clue_archive_has_honest_unbound_fallback() -> None:
    html = _render_knowledge_clue_archive_surface(
        session_id=None,
        session_snapshot=None,
    )

    assert "案件资料" in html
    assert "未绑定会话" in html
    assert "当前没有新的玩家可见线索。" in html
    assert "当前没有登记的未解事项。" in html
    assert "0 条 Keeper-only / system-internal 线索已隔离。" in html
    assert "0 条 hidden / private / shared-subset 线索仍保持隔离。" in html
    assert 'href="/app/sessions"' in html
    assert 'href="/playtest/knowledge"' in html

