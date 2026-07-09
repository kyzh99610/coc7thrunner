from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_provider_output_length_guardrail,
    build_provider_output_length_guardrail_smoke_summary,
    render_provider_output_length_guardrail_markdown,
)


def test_provider_output_length_guardrail_is_review_only() -> None:
    guardrail = build_provider_output_length_guardrail()
    smoke = build_provider_output_length_guardrail_smoke_summary()
    markdown = render_provider_output_length_guardrail_markdown(smoke)

    assert guardrail["provider_output_guardrail_hardening_present"] is True
    assert guardrail["guardrail_status"] == "active_for_future_provider_drafts"
    assert guardrail["handles_length_exceeded"] is True
    assert guardrail["warning_metadata_key"] == "provider_output_length_exceeded"
    assert guardrail["display_truncation_allowed"] is True
    assert guardrail["raw_provider_body_persisted"] is False
    assert guardrail["sanitized_excerpt_only"] is True
    assert guardrail["keeper_review_required"] is True
    assert guardrail["output_auto_approved"] is False
    assert guardrail["automatic_retry_allowed"] is False
    assert guardrail["second_provider_call_allowed"] is False
    assert guardrail["canonical_state_mutated"] is False
    assert guardrail["production_state_write_allowed"] is False
    assert guardrail["table_loop_allowed"] is False
    assert guardrail["m5_executor_allowed"] is False
    assert "AI 草稿" in guardrail["ui_copy_required"]
    assert "需要 Keeper 审查" in guardrail["ui_copy_required"]
    assert "输出超过请求长度" in guardrail["ui_copy_required"]
    assert "未自动批准" in guardrail["ui_copy_required"]
    assert all(value is False for value in guardrail["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "warning_metadata_key=provider_output_length_exceeded" in markdown
    assert "second_provider_call_allowed=false" in markdown
