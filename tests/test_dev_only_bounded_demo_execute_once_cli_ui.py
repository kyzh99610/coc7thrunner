from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_dev_only_explicit_single_shot_cli_status_ui_smoke_summary,
    render_dev_only_explicit_single_shot_cli_status_ui_smoke_markdown,
)


def test_explicit_single_shot_cli_status_is_visible_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    for copy in (
        "Dev-only explicit single-shot CLI：已接入",
        "与 dry-run CLI 分离",
        "Dry-run CLI 仍不能执行 provider",
        "必须显式 --execute-once",
        "必须显式 network authorization",
        "budget 必须为 1",
        "必须输入确认 token",
        "仅允许 original-demo",
        "默认 prompt：Guardrailed",
        "无 retry",
        "无 loop",
        "无第二次调用",
        "不会显示或保存 raw body",
        "不会显示或保存 rendered prompt",
        "不是 production runtime",
        "未接入 Web execution action",
        "全局 provider 默认未修改",
        (
            "python -m coc_runner.cli.ai_sandbox_bounded_demo_execute_once "
            "--execute-once --network-authorized --budget 1 "
            "--confirm DEV_ONLY_SINGLE_SHOT --json"
        ),
    ):
        assert copy in html

    lower_html = html.lower()
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "<script src=" not in lower_html
    assert "<img" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html
    assert ".bounded-demo-explicit-single-shot-cli .surface-header" in html
    assert (
        ".bounded-demo-explicit-single-shot-cli .surface-header .tag" in html
    )


def test_explicit_single_shot_cli_status_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_dev_only_explicit_single_shot_cli_status_ui_smoke_summary(
        html
    )
    markdown = render_dev_only_explicit_single_shot_cli_status_ui_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["explicit_execution_cli_visible"] is True
    assert smoke["separate_from_dry_run_cli_visible"] is True
    assert smoke["dry_run_remains_nonexecuting_visible"] is True
    assert smoke["execute_flag_requirement_visible"] is True
    assert smoke["network_authorization_requirement_visible"] is True
    assert smoke["budget_one_requirement_visible"] is True
    assert smoke["confirmation_requirement_visible"] is True
    assert smoke["fixed_fixture_visible"] is True
    assert smoke["default_guardrailed_visible"] is True
    assert smoke["no_retry_visible"] is True
    assert smoke["no_loop_visible"] is True
    assert smoke["no_second_call_visible"] is True
    assert smoke["raw_body_boundary_visible"] is True
    assert smoke["rendered_prompt_boundary_visible"] is True
    assert smoke["not_production_runtime_visible"] is True
    assert smoke["no_web_execution_action_visible"] is True
    assert smoke["global_provider_default_unchanged_visible"] is True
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
    assert "provider_call_made=false" in markdown
    assert "executable_button_count=0" in markdown
