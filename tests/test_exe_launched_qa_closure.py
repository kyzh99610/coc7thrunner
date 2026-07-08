from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_exe_launched_qa_closure,
    build_exe_launched_qa_closure_smoke_summary,
    build_provider_demo_waiting_authorization_gate,
    build_provider_demo_waiting_authorization_gate_smoke_summary,
    render_exe_launched_qa_closure_markdown,
    render_provider_demo_waiting_authorization_gate_markdown,
)


def test_exe_launched_qa_closure_preserves_provider_gate() -> None:
    closure = build_exe_launched_qa_closure()
    smoke = build_exe_launched_qa_closure_smoke_summary()
    markdown = render_exe_launched_qa_closure_markdown(smoke)

    assert closure["exe_launched_qa_closure_id"] == (
        "exe_launched_qa_closure_v1"
    )
    assert closure["closure_status"] == (
        "closed_after_exe_launched_read_only_visual_qa"
    )
    assert closure["exe_entrypoint_verified"] is True
    assert closure["browser_handoff_verified"] is True
    assert closure["localhost_only_verified"] is True
    assert closure["screenshots_captured"] == 7
    assert closure["console_warnings_errors"] == 0
    assert closure["issues_found_count"] == 0
    assert closure["provider_readiness_visible"] is True
    assert closure["provider_call_not_authorized_visible"] is True
    assert closure["manual_qa_zero_forms"] is True
    assert closure["manual_qa_zero_executable_buttons"] is True
    assert closure["investigator_visibility_boundary_verified"] is True
    assert closure["launcher_process_left_running"] is False
    assert closure["localhost_port_8000_left_listening"] is False
    assert "supervised_provider_demo_pre_authorization_review" in closure[
        "ready_for"
    ]
    assert "provider_autocall" not in closure["ready_for"]
    assert "provider_autocall" in closure["not_ready_for"]
    assert "m5_executor_work" in closure["not_ready_for"]
    assert not any(closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_made=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown


def test_provider_demo_gate_waits_for_explicit_authorization() -> None:
    gate = build_provider_demo_waiting_authorization_gate()
    smoke = build_provider_demo_waiting_authorization_gate_smoke_summary()
    markdown = render_provider_demo_waiting_authorization_gate_markdown(smoke)

    assert gate["provider_demo_waiting_authorization_gate_id"] == (
        "provider_demo_waiting_authorization_gate_v1"
    )
    assert gate["gate_status"] == "waiting_for_explicit_user_authorization"
    assert gate["previous_track_completed"] == "exe_launched_visual_qa"
    assert gate["provider_call_allowed_now"] is False
    assert gate["provider_startup_allowed_now"] is False
    assert gate["provider_autocall_allowed_now"] is False
    assert gate[
        "explicit_user_authorization_required_before_provider_call"
    ] is True
    assert gate["minimum_future_authorization_phrase"] == (
        "Authorize one supervised local provider turn"
    )
    scope = gate["future_allowed_scope_after_authorization"]
    assert scope["scope"] == "single_supervised_local_provider_turn"
    assert scope["turn_limit"] == 1
    assert scope["requires_keeper_review"] is True
    assert scope["raw_provider_body_persisted"] is False
    assert scope["table_loop_allowed"] is False
    assert scope["m5_executor_allowed"] is False
    assert scope["background_worker_allowed"] is False
    assert {
        "provider_call",
        "provider_autocall",
        "table_loop_start",
    }.issubset(
        set(gate["not_allowed_without_explicit_user_authorization"])
    )
    assert not any(gate["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_allowed_now=false" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
