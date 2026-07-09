from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_provider_authorization_consumed_closure,
    build_provider_authorization_consumed_closure_smoke_summary,
    build_provider_waiting_gate_reset_after_single_turn,
    build_provider_waiting_gate_reset_after_single_turn_smoke_summary,
    render_provider_authorization_consumed_closure_markdown,
    render_provider_waiting_gate_reset_after_single_turn_markdown,
)


def test_provider_authorization_consumed_closure_resets_permission() -> None:
    closure = build_provider_authorization_consumed_closure()
    smoke = build_provider_authorization_consumed_closure_smoke_summary()
    markdown = render_provider_authorization_consumed_closure_markdown(smoke)

    assert closure["provider_authorization_consumed_closure_present"] is True
    assert closure["provider_authorization_consumed_closure_id"] == (
        "provider_authorization_consumed_closure_v1"
    )
    assert closure["closure_status"] == (
        "single_supervised_provider_turn_completed_authorization_consumed"
    )
    assert closure["authorization_consumed"] is True
    assert closure["authorized_turn_limit"] == 1
    assert closure["provider_call_count_used"] == 1
    assert closure["remaining_authorized_provider_calls"] == 0
    assert closure["provider_call_allowed_now"] is False
    assert closure["provider_startup_allowed_now"] is False
    assert closure["provider_autocall_allowed_now"] is False
    assert closure["requires_new_user_authorization_for_next_provider_call"] is True
    assert closure["minimum_future_authorization_phrase"] == (
        "Authorize one supervised local provider turn"
    )
    completed = closure["completed_turn_summary"]
    assert completed["selected_model"] == "qwen2.5:1.5b"
    assert completed["local_provider_only"] is True
    assert completed["raw_provider_body_persisted"] is False
    assert completed["sanitized_output_summary_present"] is True
    assert completed["output_auto_approved"] is False
    assert completed["keeper_review_gate_required"] is True
    assert completed["canonical_state_mutated"] is False
    assert completed["production_db_touched"] is False
    assert completed["table_loop_used"] is False
    assert completed["m5_or_future_executor_work_authorized_now"] is False
    assert completed["cleanup_completed"] is True
    assert "second_provider_turn" in closure[
        "not_allowed_without_new_explicit_authorization"
    ]
    assert "table_loop_start" in closure[
        "not_allowed_without_new_explicit_authorization"
    ]
    assert "m5_executor_implementation" in closure[
        "not_allowed_without_new_explicit_authorization"
    ]
    assert all(value is False for value in closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "remaining_authorized_provider_calls=0" in markdown
    assert "provider_call_allowed_now=false" in markdown


def test_provider_waiting_gate_reset_after_single_turn_is_read_only() -> None:
    gate = build_provider_waiting_gate_reset_after_single_turn()
    smoke = build_provider_waiting_gate_reset_after_single_turn_smoke_summary()
    markdown = render_provider_waiting_gate_reset_after_single_turn_markdown(smoke)

    assert gate["provider_waiting_gate_reset_present"] is True
    assert gate["provider_waiting_gate_reset_id"] == (
        "provider_waiting_gate_reset_after_single_turn_v1"
    )
    assert gate["gate_status"] == "waiting_for_new_explicit_user_authorization"
    assert gate["previous_authorization_consumed"] is True
    assert gate["previous_track_completed"] == "single_supervised_local_provider_turn"
    assert gate["previous_provider_call_count"] == 1
    assert gate["remaining_authorized_provider_calls"] == 0
    assert gate["provider_call_allowed_now"] is False
    assert gate["provider_startup_allowed_now"] is False
    assert gate["provider_autocall_allowed_now"] is False
    assert gate["minimum_future_authorization_phrase"] == (
        "Authorize one supervised local provider turn"
    )
    scope = gate["future_allowed_scope_after_new_authorization"]
    assert scope["scope"] == "single_supervised_local_provider_turn"
    assert scope["turn_limit"] == 1
    assert scope["requires_keeper_review"] is True
    assert scope["raw_provider_body_persisted"] is False
    assert scope["table_loop_allowed"] is False
    assert scope["m5_executor_allowed"] is False
    assert scope["background_worker_allowed"] is False
    assert "second_provider_turn" in gate[
        "not_allowed_without_new_explicit_authorization"
    ]
    assert all(value is False for value in gate["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["ui_forms_present"] is False
    assert smoke["provider_executable_button_present"] is False
    assert smoke["forbidden_hits"] == []
    assert "gate_status=waiting_for_new_explicit_user_authorization" in markdown
    assert "ui_forms_present=false" in markdown
