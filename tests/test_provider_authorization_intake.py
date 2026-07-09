from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_local_provider_remediation_plan,
    build_local_provider_remediation_plan_smoke_summary,
    build_provider_authorization_intake,
    build_provider_authorization_intake_smoke_summary,
    build_single_supervised_provider_turn_preflight,
    build_single_supervised_provider_turn_preflight_smoke_summary,
    render_local_provider_remediation_plan_markdown,
    render_provider_authorization_intake_markdown,
    render_single_supervised_provider_turn_preflight_markdown,
)


def test_provider_authorization_intake_records_one_supervised_turn() -> None:
    intake = build_provider_authorization_intake()
    smoke = build_provider_authorization_intake_smoke_summary()
    markdown = render_provider_authorization_intake_markdown(smoke)

    assert intake["provider_authorization_intake_present"] is True
    assert intake["provider_authorization_intake_id"] == (
        "provider_authorization_intake_v1"
    )
    assert intake["authorization_status"] == (
        "authorized_for_one_supervised_local_provider_turn"
    )
    assert intake["authorization_source"] == "user_message_current_session"
    assert intake["authorization_phrase_equivalent"] == (
        "Authorize one supervised local provider turn"
    )
    assert intake["provider_call_allowed_now"] is True
    assert intake["provider_startup_allowed_now"] is True
    assert intake["provider_autocall_allowed_now"] is False
    assert intake["scope"] == "single_supervised_local_provider_turn"
    assert intake["turn_limit"] == 1
    assert intake["requires_keeper_review"] is True
    assert intake["raw_provider_body_persisted"] is False
    assert intake["table_loop_allowed"] is False
    assert intake["m5_executor_allowed"] is False
    assert intake["background_worker_allowed"] is False
    assert intake["unattended_runtime_allowed"] is False
    assert intake["production_campaign_state_allowed"] is False
    assert intake["distribution_release_allowed"] is False
    assert intake["allowed_provider_types"] == ["local_provider_only"]
    assert "raw_provider_body_persistence" in intake[
        "forbidden_even_with_this_authorization"
    ]
    assert "table_loop_start" in intake["forbidden_even_with_this_authorization"]
    assert "m5_executor_implementation" in intake[
        "forbidden_even_with_this_authorization"
    ]
    assert all(value is False for value in intake["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_allowed_now=true" in markdown
    assert "provider_autocall_allowed_now=false" in markdown
    assert "raw_provider_body_persisted=false" in markdown


def test_single_supervised_provider_turn_preflight_is_safe_and_local() -> None:
    preflight = build_single_supervised_provider_turn_preflight(
        provider_health_check_performed=True,
    )
    smoke = build_single_supervised_provider_turn_preflight_smoke_summary(
        provider_health_check_performed=True,
    )
    markdown = render_single_supervised_provider_turn_preflight_markdown(smoke)

    assert preflight["single_supervised_provider_turn_preflight_present"] is True
    assert preflight["preflight_status"] == (
        "ready_for_single_supervised_local_provider_turn"
    )
    assert preflight["provider_scope"] == "local_only"
    assert preflight["turn_limit"] == 1
    assert preflight["fixture_or_demo_input_only"] is True
    assert preflight["review_gate_required"] is True
    assert preflight["raw_provider_body_persisted"] is False
    assert preflight["sanitized_output_only"] is True
    assert preflight["table_loop_allowed"] is False
    assert preflight["m5_executor_allowed"] is False
    assert preflight["background_worker_allowed"] is False
    assert preflight["production_state_write_allowed"] is False
    assert preflight["provider_health_check_performed"] is True
    assert preflight["provider_text_generation_performed"] is False
    assert preflight["preflight_blockers"] == []
    assert preflight["provider_call_made"] is False
    assert preflight["provider_startup_performed"] is False
    assert preflight["command_executed"] is False
    assert preflight["recovery_executed"] is False
    assert preflight["automatic_retry_used"] is False
    assert preflight["background_worker_left_running"] is False
    assert preflight["production_db_touched"] is False
    assert preflight["db_written"] is False
    assert preflight["canonical_state_mutated"] is False
    assert preflight["review_enqueued"] is False
    assert preflight["table_loop_used"] is False
    assert preflight["behavior_memory_updated"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "preflight_status=ready_for_single_supervised_local_provider_turn" in markdown
    assert "provider_text_generation_performed=false" in markdown


def test_single_supervised_provider_turn_preflight_can_block_safely() -> None:
    smoke = build_single_supervised_provider_turn_preflight_smoke_summary(
        preflight_blockers=("missing_local_provider",),
    )

    assert smoke["success"] is True
    assert smoke["preflight_status"] == "blocked_missing_local_provider"
    assert smoke["provider_call_made"] is False
    assert smoke["provider_text_generation_performed"] is False
    assert smoke["preflight_blockers"] == ["missing_local_provider"]


def test_local_provider_remediation_plan_is_inspection_only() -> None:
    plan = build_local_provider_remediation_plan()
    smoke = build_local_provider_remediation_plan_smoke_summary()
    markdown = render_local_provider_remediation_plan_markdown(smoke)

    assert plan["local_provider_remediation_plan_present"] is True
    assert plan["local_provider_remediation_plan_id"] == (
        "local_provider_remediation_plan_v1"
    )
    assert plan["previous_blocker"] == "blocked_missing_local_provider"
    assert plan["target_provider"] == "ollama_localhost"
    assert plan["target_url"] == "http://127.0.0.1:11434"
    assert "start_existing_ollama_if_installed" in plan["allowed_actions"]
    assert "download_model_without_user_authorization" in plan["forbidden_actions"]
    assert "provider_autocall" in plan["forbidden_actions"]
    assert "table_loop_start" in plan["forbidden_actions"]
    assert "m5_executor" in plan["forbidden_actions"]
    assert plan["provider_text_generation_performed"] is False
    assert plan["provider_call_made"] is False
    assert plan["command_executed_for_provider_text"] is False
    assert plan["recovery_executed"] is False
    assert plan["table_loop_used"] is False
    assert plan["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "target_provider=ollama_localhost" in markdown
    assert "download_model_without_user_authorization" in markdown
