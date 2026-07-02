from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_human_ux_beta_closure_audit,
    build_human_ux_beta_closure_audit_smoke_summary,
    render_human_ux_beta_closure_audit_markdown,
)


def test_human_ux_beta_closure_is_manual_qa_only() -> None:
    audit = build_human_ux_beta_closure_audit()
    smoke = build_human_ux_beta_closure_audit_smoke_summary()
    markdown = render_human_ux_beta_closure_audit_markdown(smoke)

    assert audit["human_ux_beta_closure_audit_id"] == (
        "human_ux_beta_closure_audit_v1"
    )
    assert audit["closure_status"] == (
        "closed_for_manual_qa_non_executing_beta"
    )
    assert audit["ready_for_manual_qa"] is True
    assert audit["ready_for_local_demo_review"] is True
    assert audit["ready_for_m5_executor"] is False
    assert audit["ready_for_unattended_play"] is False
    assert audit["ready_for_provider_autocall"] is False
    assert audit["ready_for_distribution_release"] is False
    assert "first_playable_walkthrough" in audit["human_facing_surfaces_closed"]
    assert "knowledge_clue_archive" in audit["human_facing_surfaces_closed"]
    assert "follow_first_playable_walkthrough" in audit[
        "manual_qa_required_before_claiming_playable"
    ]
    assert "verify_no_provider_or_executor_autostart" in audit[
        "manual_qa_required_before_claiming_playable"
    ]
    assert "browser_based_after_launcher" in audit["known_limitations"]
    assert "not_full_game_client" in audit["known_limitations"]
    assert "non_executing_supervised_demo_only" in audit["known_limitations"]
    assert "no_distribution_packaging_done" in audit["known_limitations"]
    assert not any(audit["safety_summary"].values())
    assert all(audit["visibility_safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "ready_for_manual_qa=true" in markdown
    assert "ready_for_m5_executor=false" in markdown
    assert "ready_for_distribution_release=false" in markdown


def test_manual_qa_checklist_is_read_only_and_complete(client: TestClient) -> None:
    response = client.get("/app/manual-qa")

    assert response.status_code == 200
    html = response.text
    assert "人工 QA 清单" in html
    assert "Manual QA Checklist" in html
    assert (
        "用于验证当前 first playable supervised demo 是否真的像人用。"
        "此页面只提供检查步骤，不执行任何动作。"
    ) in html
    for group in (
        "Launcher",
        "Local Web Shell",
        "Keeper Workspace",
        "AI Draft Review",
        "Review Feedback",
        "Investigator Workspace",
        "Overview / Recap",
        "Knowledge / Clue Archive",
        "Safety / Boundary",
    ):
        assert group in html
    assert "双击 CoCRunnerInternalLauncher.exe" in html
    assert "确认首页显示首次可玩路径" in html
    assert "确认当前跑团状态、下一步建议、人工审查说明可读" in html
    assert "确认 AI 草稿审查面板明确显示草稿不是正式结果" in html
    assert "确认 approve 显示已写入当前会话历史" in html
    assert "确认 reject 不创建 authoritative action" in html
    assert "确认 Keeper-only 和其他调查员私密信息没有泄漏" in html
    assert "确认公开回顾只包含 public/shared_clue" in html
    assert "确认受限线索只显示安全计数，不显示标题或正文" in html
    assert "确认没有自动调用 provider" in html
    assert "确认没有自动执行 recovery" in html
    assert "确认没有自动开始 table-loop" in html
    assert "确认没有 M5 executor authorization" in html
    assert "确认没有外部资源/CDN" in html
    assert (
        "通过此清单不代表完整发行版本；它只表示当前本地 supervised demo "
        "达到人工 QA 入口标准。"
    ) in html
    assert 'href="/app/first-playable"' in html
    assert 'href="/app/sessions"' in html
    assert "<form" not in html
    assert "<input" not in html
    assert "manual_qa_form_count=0" in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html


def test_first_playable_links_manual_qa_checklist(client: TestClient) -> None:
    response = client.get("/app/first-playable")

    assert response.status_code == 200
    assert "打开人工 QA 清单" in response.text
    assert 'href="/app/manual-qa"' in response.text

