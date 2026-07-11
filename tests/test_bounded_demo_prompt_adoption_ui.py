from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    build_bounded_demo_prompt_adoption_ui_smoke_summary,
    build_guardrailed_investigator_prompt_adoption_closure_smoke_summary,
    build_guardrailed_investigator_prompt_adoption_milestone_closure,
    render_bounded_demo_prompt_adoption_ui_smoke_markdown,
    render_guardrailed_investigator_prompt_adoption_closure_markdown,
)


def test_bounded_demo_prompt_adoption_status_is_visible_and_read_only(
    client: TestClient,
) -> None:
    response = client.get("/app/bounded-sequence-review")

    assert response.status_code == 200
    html = response.text
    required_copy = (
        "Investigator 回应 prompt 对照",
        "Baseline：1 / 3",
        "Guardrailed：3 / 3",
        "推荐方案：Guardrailed",
        "未来 bounded demo 默认：Guardrailed",
        "Baseline 仍保留用于回归与 A/B",
        "未修改全局 provider 默认",
        "当前 provider budget：0",
        "本页面不会触发 provider call",
        "bounded-demo selector 已接入",
        "推荐默认已记录到 dev-only selector",
        "callable request preparation 已接入；execution path 仍未包含",
        "selector_runtime_scope=selector_only_no_callable_runtime",
        (
            "preferred_prompt_file="
            "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
        ),
    )
    for copy in required_copy:
        assert copy in html

    assert "runtime integrated" not in html
    assert "尚无可调用的 bounded-demo runtime path" not in html
    assert "未来 Investigator-response draft 默认使用 Guardrailed" not in html
    assert "<form" not in html.lower()
    assert "<button" not in html.lower()
    assert "<script src=" not in html.lower()
    assert "<img" not in html.lower()
    assert "http://" not in html.lower()
    assert "https://" not in html.lower()
    assert ".bounded-demo-prompt-adoption .surface-header" in html
    assert ".bounded-demo-prompt-adoption .surface-header .tag" in html


def test_bounded_demo_prompt_adoption_ui_smoke_is_public_safe(
    client: TestClient,
) -> None:
    html = client.get("/app/bounded-sequence-review").text
    smoke = build_bounded_demo_prompt_adoption_ui_smoke_summary(html)
    markdown = render_bounded_demo_prompt_adoption_ui_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["ui_status"] == "closed_read_only_prompt_adoption_status"
    assert smoke["route"] == "/app/bounded-sequence-review"
    assert smoke["ab_comparison_section_present"] is True
    assert smoke["baseline_score_visible"] is True
    assert smoke["guardrailed_score_visible"] is True
    assert smoke["recommended_variant_visible"] is True
    assert smoke["future_default_variant_visible"] is True
    assert smoke["baseline_retained_copy_visible"] is True
    assert smoke["global_provider_default_unchanged_copy_visible"] is True
    assert smoke["provider_budget_zero_visible"] is True
    assert smoke["no_provider_call_copy_visible"] is True
    assert smoke["runtime_integration_status_visible"] is True
    assert smoke["selector_integrated_visible"] is True
    assert smoke["runtime_call_path_present"] is False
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
    assert smoke["behavior_memory_updated"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["forbidden_hits"] == []
    assert "baseline_score_visible=true" in markdown
    assert "guardrailed_score_visible=true" in markdown
    assert "provider_call_made=false" in markdown


def test_guardrailed_prompt_adoption_closure_is_selector_only() -> None:
    closure = build_guardrailed_investigator_prompt_adoption_milestone_closure(
        visual_qa_completed=True
    )
    smoke = build_guardrailed_investigator_prompt_adoption_closure_smoke_summary(
        visual_qa_completed=True
    )
    markdown = render_guardrailed_investigator_prompt_adoption_closure_markdown(
        smoke
    )

    assert closure["milestone_status"] == (
        "closed_guardrailed_prompt_adopted_for_future_bounded_demo"
    )
    assert closure["baseline_prompt_retained"] is True
    assert closure["baseline_prompt_unchanged"] is True
    assert closure["baseline_boundary_score"] == 1
    assert closure["guardrailed_boundary_score"] == 3
    assert closure["recommended_variant"] == "guardrailed"
    assert closure["preferred_future_bounded_demo_variant"] == "guardrailed"
    assert closure["selector_integrated"] is True
    assert closure["runtime_call_path_present"] is False
    assert closure["runtime_scope"] == "selector_only_no_callable_runtime"
    assert closure["global_provider_default_changed"] is False
    assert closure["production_provider_path_changed"] is False
    assert closure["unknown_variant_rejected"] is True
    assert closure["missing_prompt_fails_closed"] is True
    assert closure["silent_fallback_allowed"] is False
    assert closure["visual_qa_completed"] is True
    assert closure["provider_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["provider_call_made"] is False
    assert closure["provider_startup_performed"] is False
    assert closure["raw_provider_body_persisted"] is False
    assert closure["production_db_touched"] is False
    assert closure["canonical_state_mutated"] is False
    assert closure["review_enqueued"] is False
    assert closure["table_loop_used"] is False
    assert closure["behavior_memory_updated"] is False
    assert closure["command_executed"] is False
    assert closure["recovery_executed"] is False
    assert closure["m5_executor_used"] is False
    assert closure["exe_rebuilt"] is False
    assert closure["external_resources_added"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "runtime_call_path_present=false" in markdown
    assert "selector_integrated=true" in markdown
