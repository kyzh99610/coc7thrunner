from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import (
    _render_investigator_first_turn_human_surface,
)
from coc_runner.api.web_app_layout import (
    build_investigator_workspace_first_run_ux_audit,
    build_investigator_workspace_first_run_ux_audit_smoke_summary,
    render_investigator_workspace_first_run_ux_audit_markdown,
)

from tests.helpers import make_participant
from tests.test_investigator_playtest_ui import _start_investigator_ui_session
from tests.test_session_import import _get_snapshot, _snapshot_scenario


def test_investigator_workspace_first_run_ux_audit_is_safe() -> None:
    audit = build_investigator_workspace_first_run_ux_audit()
    smoke = build_investigator_workspace_first_run_ux_audit_smoke_summary()
    markdown = render_investigator_workspace_first_run_ux_audit_markdown(smoke)

    assert audit["investigator_workspace_first_run_ux_audit_id"] == (
        "investigator_workspace_first_run_ux_audit_v1"
    )
    assert audit["current_ui_character"] == (
        "functional_investigator_panel_with_debug_weight"
    )
    assert audit["target_ui_character"] == (
        "player_facing_investigator_table_console"
    )
    assert {
        "investigator_identity_needs_clearer_header",
        "known_information_needs_player_safe_grouping",
        "next_player_action_needs_stronger_cta",
        "keeper_only_or_hidden_content_boundary_needs_clearer_copy",
    }.issubset(set(audit["primary_problems"]))
    assert {
        "investigator_identity_card",
        "current_scene_visible_to_player",
        "what_you_know",
        "next_player_action",
        "recent_visible_events",
    }.issubset(set(audit["recommended_sections"]))
    assert audit["recommended_primary_cta"] == "声明下一步行动"
    assert audit["required_safety_copy"] == [
        "这里只显示调查员当前可见信息",
        "Keeper-only 内容不会在这里公开",
        "提交行动不会自动调用 provider",
    ]
    assert audit["debug_default_collapsed"] is True
    assert audit["raw_ids_deemphasized"] is True
    assert audit["keeper_only_content_hidden"] is True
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


def test_investigator_workspace_first_turn_is_player_scoped_and_read_only(
    client: TestClient,
) -> None:
    scenario = _snapshot_scenario()
    scenario["clues"][0]["visibility_scope"] = "public"
    session_id = _start_investigator_ui_session(
        client,
        participants=[
            make_participant("investigator-1", "林舟"),
            make_participant("investigator-2", "周岚"),
        ],
        scenario=scenario,
    )
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )

    assert response.status_code == 200
    html = response.text
    assert "调查员工作区 / Investigator Workspace" in html
    assert "你当前只会看到此调查员可见的信息。" in html
    assert "Keeper-only 内容不会在这里公开。" in html
    assert 'id="investigator-identity-card"' in html
    assert "调查员姓名" in html
    assert "职业 / 身份" in html
    assert "当前地点 / 场景" in html
    assert "可见状态" in html
    assert "当前可见场景" in html
    assert "潮湿前厅里摆着旧登记簿" in html
    assert "你已知的信息" in html
    assert "潮湿纸条" not in html
    assert "纸条提到档案室里还留着只应给找到者阅读的旧日记。" not in html
    assert "等待 Keeper 开始本局" in html
    next_card = html.split('<article id="investigator-next-action"', 1)[1].split("</article>", 1)[0]
    assert "声明下一步行动" not in next_card
    assert "#investigator-action-tools" not in next_card
    assert f'/app/sessions/{session_id}/investigator/investigator-1/recap' in next_card
    assert 'href="#investigator-action-tools"' not in html
    assert "最近可见事件" in html
    assert "session_started" in html
    assert (
        "仅显示调查员可见信息 · Keeper-only 内容不会公开 · "
        "提交行动不会自动调用 provider"
    ) in html
    assert '<details class="web-shell-advanced">' in html
    assert '<details class="web-shell-advanced" open>' not in html
    assert "完整 session id" in html
    assert "viewer id" in html
    assert "visibility boundary：investigator-scoped view only" in html
    assert f"<h1>{session_id}</h1>" not in html
    assert '<section id="investigator-action-tools" class="surface">' in html
    for action in (
        "skill-check",
        "attribute-check",
    ):
        assert (
            f'method="post" action="/app/sessions/{session_id}/investigator/'
            f'investigator-1/{action}"'
        ) in html
    assert "Keeper 监督战斗" in html
    assert "不接受玩家手填数值" in html
    assert "/melee-attack\"" not in html
    assert "/ranged-attack\"" not in html
    assert 'name="attack_target_value"' not in html
    assert 'name="damage_expression"' not in html
    assert "会话尚未开始" in html
    assert "理智检定只能由 Keeper 在进行中的会话里发起" in html
    assert (
        f'method="post" action="/app/sessions/{session_id}/investigator/'
        'investigator-1/san-check"'
    ) not in html
    assert 'name="source_label"' not in html
    assert 'name="success_loss"' not in html
    assert 'name="failure_loss"' not in html
    assert '<select name="first_aid_skill_name" required>' in html
    assert '<option value="急救">急救 (30)</option>' in html
    for field_name in (
        "skill_name",
        "attribute_name",
    ):
        assert f'name="{field_name}"' in html
    for field_name in ("melee_target_actor_id", "ranged_target_actor_id"):
        assert f'name="{field_name}"' not in html
    assert "林舟 的私人笔记" in html
    assert "周岚 的私人笔记" not in html
    assert "周岚 的私有线索" not in html
    assert "KP：档案室的低语压力" not in html
    assert "残缺日记" not in html
    assert "/keeper/lifecycle" not in html
    assert "会话生命周期" not in html
    assert "实时控场" not in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_investigator_first_turn_has_honest_empty_fallbacks() -> None:
    html = _render_investigator_first_turn_human_surface(
        session_id="session-empty-investigator-view",
        viewer_id="investigator-empty",
        view={
            "participants": [],
            "scenario": {"clues": []},
            "current_scene": {},
            "visible_events": [],
            "own_character_state": {},
            "combat_context": {},
        },
    )

    assert "暂无新的公开场景描述；等待 Keeper 推进或公开信息。" in html
    assert "你还没有新的公开线索。" in html
    assert "当前没有新的可见事件。" in html
    assert "等待 Keeper 开始本局" in html
    assert "声明下一步行动" not in html
    assert '<details class="web-shell-advanced">' in html
    assert '<details class="web-shell-advanced" open>' not in html
    assert "调查员工作区" not in html
    assert "Keeper-only 内容" not in html
