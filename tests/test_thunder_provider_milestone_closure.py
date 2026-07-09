from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_thunder_provider_milestone_closure,
    build_thunder_provider_milestone_closure_smoke_summary,
    render_thunder_provider_milestone_closure_markdown,
)


def test_thunder_provider_milestone_closure_is_closed_and_safe() -> None:
    closure = build_thunder_provider_milestone_closure()
    smoke = build_thunder_provider_milestone_closure_smoke_summary()
    markdown = render_thunder_provider_milestone_closure_markdown(smoke)

    assert closure["thunder_provider_milestone_closure_present"] is True
    assert closure["milestone_status"] == (
        "closed_after_scoped_local_provider_turn_and_guardrails"
    )
    assert "thunder_e2e_local_qa" in closure["covered_tracks"]
    assert "single_scoped_local_provider_turn" in closure["covered_tracks"]
    assert "provider_output_guardrail_hardening" in closure["covered_tracks"]
    assert closure["routes_checked"] == 14
    assert closure["screenshots_captured"] == 28
    assert closure["provider_call_count_total_for_milestone"] == 1
    assert closure["selected_model"] == "qwen2.5:1.5b"
    assert closure["raw_provider_body_persisted"] is False
    assert closure["provider_output_guardrails_active"] is True
    assert closure["remaining_provider_call_budget"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["output_auto_approved"] is False
    assert closure["canonical_state_mutated"] is False
    assert "unattended_runtime" in closure["not_ready_for"]
    assert "m5_executor_implementation" in closure["not_ready_for"]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_after_scoped_local_provider_turn_and_guardrails" in markdown
    assert "provider_call_allowed_now=false" in markdown
