from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_summary,
    render_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_markdown,
)


def test_dry_run_cli_status_is_visible_and_read_only(client: TestClient) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    for copy in (
        "Developer dry-run CLI：已接入",
        "模式：仅准备检查",
        "默认 variant：Guardrailed",
        "Baseline：可显式检查",
        "不会调用 transport",
        "不会调用 provider",
        "不会启动 Ollama",
        "不会显示或保存 rendered prompt",
        "不接受任意 context、endpoint 或 URL",
        "不包含 execute flag",
        "当前 provider budget：0",
        "不是 production runtime",
        "未接入 Web execution action",
        "python -m coc_runner.cli.ai_sandbox_bounded_demo_dry_run --json",
    ):
        assert copy in html

    lower_html = html.lower()
    dry_run_section = lower_html.split(
        'class="surface bounded-demo-dry-run-cli"',
        1,
    )[1].split("</section>", 1)[0]
    assert "--network-authorized" not in dry_run_section
    assert "--run-provider" not in dry_run_section
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "<script src=" not in lower_html
    assert "<img" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html
    assert ".bounded-demo-dry-run-cli .surface-header" in html
    assert ".bounded-demo-dry-run-cli .surface-header .tag" in html


def test_dry_run_cli_status_ui_smoke_is_public_safe(client: TestClient) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_summary(
        html
    )
    markdown = render_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["dry_run_cli_present_visible"] is True
    assert smoke["preparation_only_visible"] is True
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["explicit_baseline_visible"] is True
    assert smoke["no_transport_visible"] is True
    assert smoke["no_provider_call_visible"] is True
    assert smoke["no_ollama_start_visible"] is True
    assert smoke["no_rendered_prompt_output_visible"] is True
    assert smoke["fixed_fixture_only_visible"] is True
    assert smoke["no_execute_flag_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["not_production_runtime_visible"] is True
    assert smoke["no_web_execution_action_visible"] is True
    assert smoke["form_count"] == 0
    assert smoke["provider_button_count"] == 0
    assert smoke["executable_button_count"] == 0
    assert smoke["external_resource_count"] == 0
    assert smoke["provider_call_made"] is False
    assert smoke["provider_startup_performed"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["m5_executor_used"] is False
    assert smoke["forbidden_hits"] == []
    assert "provider_budget_zero_visible=true" in markdown
    assert "provider_call_made=false" in markdown
