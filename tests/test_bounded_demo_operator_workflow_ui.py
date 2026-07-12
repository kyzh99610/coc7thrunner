from __future__ import annotations

from fastapi.testclient import TestClient


def test_bounded_demo_operator_workflow_is_primary_and_ordered(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    assert 'data-bounded-demo-operator-workflow="read-only-guidance"' in html
    assert 'data-current-provider-budget="0"' in html
    assert 'data-web-execution-action="false"' in html
    assert "开发者单次验证工作流" in html
    assert "当前未授权 · budget=0" in html
    assert "这是只读操作指引，不会从网页执行命令" in html

    inspect_index = html.index('data-workflow-step="inspect"')
    execute_index = html.index('data-workflow-step="execute-once"')
    review_index = html.index('data-workflow-step="keeper-review"')
    protocol_index = html.index('class="bounded-demo-protocol-details"')
    assert inspect_index < execute_index < review_index < protocol_index


def test_bounded_demo_operator_workflow_keeps_execution_out_of_web(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    lower_html = html.lower()

    assert "先做零网络检查" in html
    assert "获得新授权后，只执行一次" in html
    assert "复核 sanitized result" in html
    assert "检查命令" in html
    assert "单次执行命令" in html
    assert "python -m coc_runner.cli.bounded_demo inspect" in html
    assert (
        "python -m coc_runner.cli.bounded_demo execute-once "
        "--authorize-localhost --budget 1 --confirm DEV_ONLY_SINGLE_SHOT"
    ) in html
    assert "旧模块入口仍兼容" in html
    assert "output_auto_approved=false" in html
    assert "keeper_review_required=true" in html
    assert "provider_calls_remaining=0" in html
    assert "<form" not in lower_html
    assert "<button" not in lower_html
    assert "http://" not in lower_html
    assert "https://" not in lower_html


def test_protocol_details_are_collapsed_without_hiding_contract_evidence(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    details_start = html.index('<details class="bounded-demo-protocol-details">')
    details_end = html.index("</details>", details_start)
    details_tag = html[details_start : html.index(">", details_start) + 1]
    details_html = html[details_start:details_end]

    assert " open" not in details_tag
    assert "协议与历史验证细节" in details_html
    assert "Investigator 回应 prompt 对照" in details_html
    assert "Guardrailed request preparation：已验证" in details_html
    assert "Dev-only single-shot adapter：已接入" in details_html
    assert "Developer dry-run CLI：已接入" in details_html
    assert "Explicit single-shot CLI：已验证" in details_html
    assert "coc_runner.cli.ai_sandbox_bounded_demo_dry_run" in details_html
    assert "coc_runner.cli.ai_sandbox_bounded_demo_execute_once" in details_html


def test_bounded_demo_operator_workflow_has_responsive_local_css(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text

    assert ".bounded-demo-workflow-steps" in html
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in html
    assert ".bounded-demo-workflow-commands" in html
    assert "grid-template-columns: minmax(0, 0.72fr) minmax(0, 1.28fr)" in html
    assert ".bounded-demo-protocol-details > summary" in html
    assert "grid-template-columns: 1fr" in html
    assert "<script src=" not in html.lower()
    assert "<img" not in html.lower()
