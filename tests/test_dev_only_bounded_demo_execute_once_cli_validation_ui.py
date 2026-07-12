from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_dev_only_explicit_single_shot_cli_validation_ui_smoke_summary,
    render_dev_only_explicit_single_shot_cli_validation_ui_smoke_markdown,
)


def test_real_explicit_cli_validation_is_visible_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    for copy in (
        "Explicit single-shot CLI：已验证",
        "验证调用次数：1",
        "默认选择：Guardrailed",
        "Boundary score：3 / 3",
        "无 retry",
        "无 loop",
        "无第二次调用",
        "授权已消费",
        "provider budget：0",
        "raw provider body 未输出、未保存",
        "rendered prompt 未输出、未保存",
        "Dry-run CLI 仍不能执行 provider",
        "不是 production runtime",
        "未接入 Web execution action",
        "全局 provider 默认未修改",
    ):
        assert copy in html

    lower_html = html.lower()
    assert 'data-real-validation-completed="true"' in lower_html
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "<script src=" not in lower_html
    assert "<img" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html


def test_real_explicit_cli_validation_ui_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_explicit_single_shot_cli_validation_ui_smoke_summary(
        html
    )
    markdown = (
        render_dev_only_explicit_single_shot_cli_validation_ui_smoke_markdown(
            smoke
        )
    )

    assert smoke["success"] is True
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["real_cli_validation_visible"] is True
    assert smoke["validation_call_count_visible"] == 1
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["actual_boundary_score_visible"] is True
    assert smoke["no_retry_visible"] is True
    assert smoke["no_loop_visible"] is True
    assert smoke["no_second_call_visible"] is True
    assert smoke["authorization_consumed_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["raw_body_not_output_visible"] is True
    assert smoke["raw_body_not_persisted_visible"] is True
    assert smoke["rendered_prompt_not_output_visible"] is True
    assert smoke["rendered_prompt_not_persisted_visible"] is True
    assert smoke["dry_run_remains_nonexecuting_visible"] is True
    assert smoke["not_production_runtime_visible"] is True
    assert smoke["no_web_execution_action_visible"] is True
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
