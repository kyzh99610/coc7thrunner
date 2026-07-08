from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_supervised_provider_demo_readiness_audit,
    build_supervised_provider_demo_readiness_audit_smoke_summary,
    render_supervised_provider_demo_readiness_audit_markdown,
)


def test_supervised_provider_demo_readiness_requires_new_authorization() -> None:
    audit = build_supervised_provider_demo_readiness_audit()
    smoke = build_supervised_provider_demo_readiness_audit_smoke_summary()
    markdown = render_supervised_provider_demo_readiness_audit_markdown(smoke)

    assert audit["supervised_provider_demo_readiness_audit_id"] == (
        "supervised_provider_demo_readiness_audit_v1"
    )
    assert audit["audit_status"] == (
        "provider_demo_not_authorized_readiness_only"
    )
    assert audit["source_track"] == "supervised_provider_demo_readiness"
    assert audit["provider_call_allowed_now"] is False
    assert audit["provider_autocall_allowed_now"] is False
    assert audit[
        "explicit_user_authorization_required_before_provider_call"
    ] is True
    assert {
        "human_ux_beta_closed",
        "review_gate_required",
        "raw_provider_body_not_persisted",
    }.issubset(set(audit["required_preconditions"]))
    scope = audit["demo_scope_recommendation"]
    assert scope["allowed_future_scope"] == (
        "single_supervised_local_provider_turn"
    )
    assert scope["default_turn_limit"] == 1
    assert scope["requires_keeper_review"] is True
    assert scope[
        "requires_user_confirmation_immediately_before_call"
    ] is True
    assert {
        "provider_autocall",
        "table_loop_start",
        "m5_authorization",
    }.issubset(set(audit["must_not_happen"]))
    assert audit["readiness_result"] == (
        "needs_explicit_user_authorization_before_any_provider_call"
    )
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    assert all(audit[field] is False for field in side_effect_fields)
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_allowed_now=false" in markdown
    assert "default_turn_limit=1" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown


def test_provider_demo_readiness_section_is_read_only(client: TestClient) -> None:
    response = client.get("/app/manual-qa")

    assert response.status_code == 200
    html = response.text
    section = html.split(
        '<section class="surface" id="provider-demo-readiness">', 1
    )[1].split("</section>", 1)[0]
    assert "Provider Demo 准备状态" in section
    assert "尚未授权 provider 调用" in section
    assert "任何真实 provider 调用都需要用户再次明确授权" in section
    assert "单轮、本地、人工监督、Keeper 审查" in section
    assert "自动调用 provider" in section
    assert "无人值守运行" in section
    assert "自动 table-loop" in section
    assert "M5 executor" in section
    assert "未经审查写入正式状态" in section
    assert "保存 raw provider body" in section
    assert "Human UX beta 已关闭" in section
    assert "已达到人工 QA 入口标准" in section
    assert "Visual polish follow-up 已关闭" in section
    assert "必须经过 Keeper review gate" in section
    assert "provider 调用前必须再次取得用户确认" in section
    assert "<form" not in section
    assert "<button" not in section
    assert "<script" not in section
    assert "https://" not in section
    assert "http://" not in section
    assert html.count("<form") == 0
    assert html.count("<button") == 0
    assert "<script src=" not in html
    assert "<link rel=" not in html
    assert "https://" not in html
