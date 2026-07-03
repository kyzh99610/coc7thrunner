from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_human_ux_beta_milestone_closure,
    build_human_ux_beta_milestone_closure_smoke_summary,
    build_post_human_ux_beta_next_phase_gate,
    build_post_human_ux_beta_next_phase_gate_smoke_summary,
    render_human_ux_beta_milestone_closure_markdown,
    render_post_human_ux_beta_next_phase_gate_markdown,
)


def test_human_ux_beta_milestone_closure_is_not_release_readiness() -> None:
    closure = build_human_ux_beta_milestone_closure()
    smoke = build_human_ux_beta_milestone_closure_smoke_summary()
    markdown = render_human_ux_beta_milestone_closure_markdown(smoke)

    assert closure["human_ux_beta_milestone_closure_id"] == (
        "human_ux_beta_milestone_closure_v1"
    )
    assert closure["milestone_status"] == "closed_manual_qa_entry_ready"
    assert closure["closed_after_commit"] == (
        "feat: add human ux beta qa status"
    )
    assert closure["manual_qa_entry_standard_met"] is True
    assert closure["local_demo_review_ready"] is True
    assert closure["visual_qa_completed"] is True
    assert closure["computer_use_visual_qa_completed"] is True
    assert closure["pages_checked_count"] == 9
    assert closure["screenshots_captured"] == 9
    assert closure["console_warnings_errors"] == 0
    assert "beta_status" in closure["surfaces_closed"]
    visibility = closure["visibility_boundaries_verified"]
    assert visibility["investigator_keeper_only_leakage"] is False
    assert visibility["public_recap_restricted_leakage"] is False
    assert visibility["public_knowledge_restricted_leakage"] is False
    assert visibility["keeper_only_visible_only_in_keeper_workspace"] is True
    assert visibility["public_allowlists_enforced"] is True
    assert "manual_qa_review" in closure["ready_for"]
    assert "public_release" not in closure["ready_for"]
    assert "public_release" in closure["not_ready_for"]
    assert "m5_executor_work" in closure["not_ready_for"]
    assert "distribution_release" in closure["not_ready_for"]
    assert "supervised_provider_demo_readiness" in closure[
        "next_phase_options"
    ]
    assert not any(closure["safety_summary"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "milestone_status=closed_manual_qa_entry_ready" in markdown
    assert "public_release" in markdown
    assert "provider_call_made=false" in markdown


def test_next_phase_gate_waits_for_explicit_user_direction() -> None:
    gate = build_post_human_ux_beta_next_phase_gate()
    smoke = build_post_human_ux_beta_next_phase_gate_smoke_summary()
    markdown = render_post_human_ux_beta_next_phase_gate_markdown(smoke)

    assert gate["next_phase_decision_gate_id"] == (
        "post_human_ux_beta_next_phase_gate_v1"
    )
    assert gate["gate_status"] == "waiting_for_user_direction"
    assert gate["human_ux_beta_closed"] is True
    assert gate["default_recommended_track"] == "manual_qa_bugfix_queue"
    tracks = {item["id"]: item for item in gate["allowed_next_tracks"]}
    for track_id in (
        "visual_polish_followup",
        "supervised_provider_demo_readiness",
        "m5_pre_authorization_design_review",
        "packaging_distribution_research_only",
        "manual_qa_bugfix_queue",
    ):
        assert tracks[track_id]["allowed_now"] is True
    assert tracks["supervised_provider_demo_readiness"][
        "requires_new_authorization"
    ] is True
    assert tracks["m5_pre_authorization_design_review"][
        "requires_new_authorization"
    ] is True
    not_allowed = set(gate["not_allowed_without_explicit_user_authorization"])
    assert {
        "provider_autocall",
        "unattended_runtime",
        "m5_executor_implementation",
        "distribution_release",
    }.issubset(not_allowed)
    assert not any(gate["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "gate_status=waiting_for_user_direction" in markdown
    assert "default_recommended_track=manual_qa_bugfix_queue" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
