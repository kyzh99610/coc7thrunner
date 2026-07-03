from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_human_ux_beta_qa_closure,
    build_human_ux_beta_qa_closure_smoke_summary,
    render_human_ux_beta_qa_closure_markdown,
)


def test_human_ux_beta_qa_closure_is_read_only_and_local() -> None:
    closure = build_human_ux_beta_qa_closure()
    smoke = build_human_ux_beta_qa_closure_smoke_summary()
    markdown = render_human_ux_beta_qa_closure_markdown(smoke)

    assert closure["human_ux_beta_qa_closure_id"] == (
        "human_ux_beta_qa_closure_v1"
    )
    assert closure["closure_status"] == (
        "closed_after_read_only_computer_use_visual_qa"
    )
    assert closure["qa_status"] == "completed_read_only_local_visual_pass"
    assert closure["human_ux_beta_status"] == "manual_qa_entry_standard_met"
    assert len(closure["pages_checked"]) == 9
    assert closure["visual_qa_result"]["screenshots_captured"] == 9
    assert closure["visual_qa_result"]["console_warnings_errors"] == 0
    assert closure["visual_qa_result"][
        "debug_sections_default_collapsed"
    ] is True
    assert closure["visibility_result"][
        "investigator_keeper_only_leakage"
    ] is False
    assert closure["visibility_result"][
        "public_recap_restricted_leakage"
    ] is False
    assert closure["visibility_result"][
        "public_knowledge_restricted_leakage"
    ] is False
    assert closure["visibility_result"][
        "keeper_only_visible_only_in_keeper_workspace"
    ] is True
    assert "browser_based_after_launcher" in closure["known_limitations"]
    assert "non_executing_supervised_demo_only" in closure["known_limitations"]
    assert "m5_executor" in closure["not_authorized_next_steps"]
    assert "provider_autocall" in closure["not_authorized_next_steps"]
    assert "manual_qa_review" in closure["ready_for"]
    assert "public_release" in closure["not_ready_for"]
    assert not any(closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "closure_status=closed_after_read_only_computer_use_visual_qa" in markdown
    assert "screenshots_captured=9" in markdown
    assert "provider_call_made=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown


def test_manual_qa_page_exposes_beta_status_without_actions(
    client: TestClient,
) -> None:
    response = client.get("/app/manual-qa")

    assert response.status_code == 200
    html = response.text
    assert "当前 Beta 状态" in html
    assert "已达到人工 QA 入口标准" in html
    assert "可以用于" in html
    assert "人工 QA" in html
    assert "本地 demo review" in html
    assert "视觉 polish follow-up" in html
    assert "尚未准备好" in html
    assert "公开发行" in html
    assert "无人值守跑团" in html
    assert "生产 campaign state" in html
    assert "M5 executor" in html
    assert "最近一次只读 browser QA 检查了 9 个本地页面" in html
    assert "未发现 console warning/error 或可见性泄漏" in html
    assert "此状态页不会自动执行任何动作。" in html
    assert "screenshots_captured=9" in html
    assert "console_warnings_errors=0" in html
    assert "<form" not in html
    assert "<input" not in html
    assert "manual_qa_form_count=0" in html
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
