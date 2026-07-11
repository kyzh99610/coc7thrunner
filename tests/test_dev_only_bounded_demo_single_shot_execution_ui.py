from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_dev_only_single_shot_execution_status_ui_smoke_summary,
    render_dev_only_single_shot_execution_status_ui_smoke_markdown,
)


def test_single_shot_adapter_status_is_visible_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    for copy in (
        "Dev-only single-shot adapter：已接入",
        "执行范围：一次显式调用",
        "准备与执行仍为分离层",
        "必须显式 network authorization",
        "调用预算必须为 1",
        "无 retry",
        "无 loop",
        "同一授权不可复用",
        "验证调用次数：1",
        "默认 prompt：Guardrailed",
        "Boundary score：3 / 3",
        "raw provider body 未返回、未保存",
        "当前 provider budget：0",
        "不是 production runtime",
        "未接入 Web action",
        "全局 provider 默认未修改",
        "transport_injection_required=true",
    ):
        assert copy in html

    lower_html = html.lower()
    assert "automatic execution available" not in lower_html
    assert "production runtime ready" not in lower_html
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "<script src=" not in lower_html
    assert "<img" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html
    assert ".bounded-demo-single-shot-execution .surface-header" in html
    assert ".bounded-demo-single-shot-execution .surface-header .tag" in html


def test_single_shot_adapter_status_ui_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_single_shot_execution_status_ui_smoke_summary(html)
    markdown = render_dev_only_single_shot_execution_status_ui_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["single_shot_adapter_present_visible"] is True
    assert smoke["explicit_one_call_scope_visible"] is True
    assert smoke["preparation_execution_separation_visible"] is True
    assert smoke["network_authorization_required_visible"] is True
    assert smoke["budget_one_required_visible"] is True
    assert smoke["no_retry_visible"] is True
    assert smoke["no_loop_visible"] is True
    assert smoke["authorization_non_reusable_visible"] is True
    assert smoke["validation_call_count_visible"] == 1
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["actual_boundary_score_visible"] is True
    assert smoke["raw_body_not_returned_visible"] is True
    assert smoke["raw_body_not_persisted_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["not_production_runtime_visible"] is True
    assert smoke["no_web_action_visible"] is True
    assert smoke["global_provider_default_unchanged_visible"] is True
    assert smoke["form_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made_in_this_phase"] is False
    assert smoke["provider_startup_performed"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_executor_used"] is False
    assert smoke["forbidden_hits"] == []
    assert "validation_call_count_visible=1" in markdown
    assert "provider_call_made_in_this_phase=false" in markdown
