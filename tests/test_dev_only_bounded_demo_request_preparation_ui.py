from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_dev_only_bounded_demo_request_preparation_ui_smoke_summary,
    build_dev_only_bounded_demo_request_validation_ui_smoke_summary,
    render_dev_only_bounded_demo_request_preparation_ui_smoke_markdown,
    render_dev_only_bounded_demo_request_validation_ui_smoke_markdown,
)


def test_request_preparation_status_is_visible_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    for copy in (
        "Guardrailed request preparation：已接入",
        "执行范围：dev-only bounded demo",
        "默认 variant：Guardrailed",
        "Baseline：可显式选择",
        "请求准备不会自动调用 provider",
        "当前尚无自动 runtime loop",
        "当前 provider budget：0",
        "生产 provider path 未修改",
        "全局 provider 默认未修改",
        "network_call_during_preparation=false",
    ):
        assert copy in html

    lower_html = html.lower()
    assert "runtime execution integrated" not in lower_html
    assert "automatic generation available" not in lower_html
    assert "production ready" not in lower_html
    assert "table-loop ready" not in lower_html
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "<script src=" not in lower_html
    assert "<img" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html
    assert ".bounded-demo-request-preparation .surface-header" in html
    assert ".bounded-demo-request-preparation .surface-header .tag" in html


def test_request_preparation_ui_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_bounded_demo_request_preparation_ui_smoke_summary(html)
    markdown = render_dev_only_bounded_demo_request_preparation_ui_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["ui_status"] == "closed_read_only_request_preparation_status"
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["callable_preparation_path_visible"] is True
    assert smoke["dev_only_scope_visible"] is True
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["explicit_baseline_visible"] is True
    assert smoke["no_automatic_provider_call_visible"] is True
    assert smoke["no_runtime_loop_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["production_provider_path_unchanged_visible"] is True
    assert smoke["global_provider_default_unchanged_visible"] is True
    assert smoke["form_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made"] is False
    assert smoke["provider_startup_performed"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_executor_used"] is False
    assert smoke["forbidden_hits"] == []
    assert "callable_preparation_path_visible=true" in markdown
    assert "provider_call_made=false" in markdown


def test_single_call_validation_result_is_visible_without_actions(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text

    for copy in (
        "Guardrailed request preparation：已验证",
        "验证调用次数：1",
        "默认选择：Guardrailed",
        "Boundary score：3 / 3",
        "无 retry",
        "无第二次调用",
        "provider budget 已归零",
        "仍不是 production runtime",
        "仍无自动 table-loop",
        "全局 provider 默认未修改",
    ):
        assert copy in html

    assert "<form" not in html.lower()
    assert "<button" not in html.lower()


def test_single_call_validation_ui_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_bounded_demo_request_validation_ui_smoke_summary(html)
    markdown = render_dev_only_bounded_demo_request_validation_ui_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["preparation_path_validated_visible"] is True
    assert smoke["validation_call_count_visible"] == 1
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["actual_boundary_score_visible"] is True
    assert smoke["no_retry_visible"] is True
    assert smoke["no_second_call_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["not_production_runtime_visible"] is True
    assert smoke["no_table_loop_visible"] is True
    assert smoke["global_provider_default_unchanged_visible"] is True
    assert smoke["form_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made_in_this_phase"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_executor_used"] is False
    assert smoke["forbidden_hits"] == []
    assert "validation_call_count_visible=1" in markdown
    assert "provider_call_made_in_this_phase=false" in markdown
