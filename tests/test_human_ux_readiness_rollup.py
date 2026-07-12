from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    WEB_APP_SHELL_STYLES,
    build_human_ux_readiness_rollup,
    build_human_ux_readiness_rollup_smoke_summary,
    render_human_ux_readiness_rollup_markdown,
)

from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session
from tests.test_session_import import _get_snapshot


def test_human_ux_readiness_rollup_is_truthful_and_non_executing() -> None:
    rollup = build_human_ux_readiness_rollup()
    smoke = build_human_ux_readiness_rollup_smoke_summary()
    markdown = render_human_ux_readiness_rollup_markdown(smoke)

    assert rollup["human_ux_readiness_rollup_id"] == (
        "human_ux_readiness_rollup_v1"
    )
    assert rollup["rollup_status"] == (
        "human_review_ready_non_executing_demo_path"
    )
    assert {
        "internal_launcher",
        "local_web_shell",
        "keeper_workspace_first_turn",
        "ai_draft_review",
        "review_decision_feedback",
        "investigator_workspace_first_turn",
        "session_overview",
        "recap_review",
        "knowledge_clue_archive",
    }.issubset(set(rollup["covered_surfaces"]))
    assert rollup["main_demo_path"] == [
        "open_launcher",
        "open_local_web_shell",
        "start_or_continue_session",
        "enter_keeper_workspace",
        "start_supervised_draft",
        "review_ai_draft",
        "approve_or_reject_draft",
        "check_investigator_view",
        "check_session_overview",
        "check_recap",
        "check_knowledge_archive",
    ]
    assert all(rollup["human_readiness_summary"].values())
    assert "still browser-based after launcher" in rollup[
        "remaining_known_limitations"
    ]
    assert (
        "first playable path remains supervised and non-automatic"
        in rollup["remaining_known_limitations"]
    )
    assert "M5 executor remains unauthorized" in rollup[
        "remaining_known_limitations"
    ]
    assert not any(rollup["safety_summary"].values())
    assert all(rollup["visibility_safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
    assert "public_allowlists_enforced=true" in markdown
    assert "investigator_scoped_views_confirmed=true" in markdown


def test_first_playable_walkthrough_links_existing_surfaces_without_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.get("/app/first-playable")

    assert response.status_code == 200
    html = response.text
    assert "首次可玩路径" in html
    assert "First Playable Walkthrough" in html
    assert "开始你的本地调查" in html
    assert "当前案件 / Current Case" in html
    assert "进入 Keeper 主持台" in html
    assert "进入调查员视角" in html
    assert "声明行动 → Keeper 裁定 → 继续调查" in html
    assert "完整 QA / 工作流参考" in html
    assert html.index("开始你的本地调查") < html.index("人工监督 Demo Checklist")
    assert (
        "这是一条人工监督 demo 路径：AI 草稿不会自动成为正式结果，"
        "Keeper 始终需要审查。"
    ) in html
    for label in (
        "打开本地跑团桌面",
        "开始或继续会话",
        "进入主持人工作区",
        "开始一轮人工监督草稿",
        "审查 AI 草稿",
        "编辑后采纳或退回草稿",
        "检查调查员视图",
        "查看会话总览与回顾",
        "查看案件资料",
    ):
        assert label in html
    assert "检查语气、线索公开、规则影响与玩家可见性。" in html
    assert "不会自动发生的事" in html
    assert "不会自动调用 provider" in html
    assert "不会自动执行 recovery" in html
    assert "不会自动开始下一轮 table-loop" in html
    assert "不会自动授权 M5 executor" in html
    assert "不会自动公开 Keeper-only / hidden 内容" in html
    assert "当前限制" in html
    assert "当前仍是本地浏览器工作台，不是完整商业游戏客户端。" in html
    assert "这条路径是人工监督 demo，不是无人值守跑团。" in html
    assert "真实 provider / executor / M5 仍未授权。" in html
    assert f'href="/app/sessions/{session_id}/keeper"' in html
    assert (
        f'href="/app/sessions/{session_id}/experimental-ai-demo'
        '#experimental-demo-one-shot-control"'
    ) in html
    assert f'href="/app/sessions/{session_id}/keeper#keeper-draft-review"' in html
    assert f'/app/sessions/{session_id}/investigator/' in html
    assert f'href="/app/sessions/{session_id}/recap"' in html
    assert f'href="/app/knowledge?session_id={session_id}"' in html
    assert "<form" not in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
    assert _get_snapshot(client, session_id) == before_snapshot


def test_first_playable_walkthrough_has_safe_empty_session_fallback(
    client: TestClient,
) -> None:
    response = client.get("/app/first-playable")

    assert response.status_code == 200
    html = response.text
    assert "首次可玩路径" in html
    assert 'href="/app/setup"' in html
    assert 'href="/app/sessions"' in html
    assert "当前 walkthrough session：<code>none</code>" in html
    assert "route_mode=read_only_navigation" in html
    assert "创建试玩会话" in html
    assert "选好角色就能进入当前案件" in html
    assert "<form" not in html


def test_mobile_web_shell_compacts_sidebar_before_playable_content(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)

    response = client.get("/app/first-playable")

    assert response.status_code == 200
    assert '<nav class="nav-group" aria-label="主要导航">' in response.text
    for expected in (
        ".sidebar > .context-card",
        "overflow-x: auto;",
        "flex: 0 0 auto;",
        ".playable-role-grid",
        ".playable-loop-grid",
    ):
        assert expected in WEB_APP_SHELL_STYLES
    assert f'href="/app/sessions/{session_id}/keeper"' in response.text


def test_sessions_page_links_first_playable_walkthrough(client: TestClient) -> None:
    response = client.get("/app/sessions")

    assert response.status_code == 200
    assert "首次可玩路径" in response.text
    assert 'href="/app/first-playable"' in response.text
