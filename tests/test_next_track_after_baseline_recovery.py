from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_next_track_after_baseline_recovery_selector,
    build_next_track_after_baseline_recovery_smoke_summary,
    render_next_track_after_baseline_recovery_markdown,
)


def test_next_track_selector_chooses_read_only_keeper_review_ui() -> None:
    selector = build_next_track_after_baseline_recovery_selector()
    smoke = build_next_track_after_baseline_recovery_smoke_summary()
    markdown = render_next_track_after_baseline_recovery_markdown(smoke)

    assert selector["next_track_selector_after_baseline_recovery_present"] is True
    assert selector["selector_id"] == "next_track_selector_after_baseline_recovery_v1"
    assert selector["previous_track"] == "full_baseline_recovery"
    assert selector["previous_track_status"] == "closed_full_baseline_green"
    assert selector["auto_proceed_selected_track"] == (
        "bounded_sequence_keeper_review_ui"
    )
    assert "bounded_sequence_keeper_review_ui" in selector["allowed_next_tracks"]
    assert "manual_review_of_sanitized_sequence" in selector["allowed_next_tracks"]
    assert "provider_quality_comparison_with_new_budget" in selector[
        "allowed_next_tracks"
    ]
    assert "packaging_research_only" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert "new_provider_call" in selector["requires_separate_explicit_phase"]
    assert "raw_provider_body_persistence" in selector[
        "requires_separate_explicit_phase"
    ]
    assert selector["provider_budget_for_selected_track"] == 0
    assert selector["provider_call_allowed_now"] is False
    assert selector["provider_startup_allowed_now"] is False
    assert selector["production_state_write_allowed"] is False
    assert selector["review_enqueue_allowed"] is False
    assert selector["table_loop_allowed"] is False
    assert selector["m5_executor_allowed"] is False
    assert selector["raw_provider_body_persistence_allowed"] is False
    assert selector["this_phase_provider_call_made"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_selected_track=bounded_sequence_keeper_review_ui" in markdown
    assert "provider_budget_for_selected_track=0" in markdown
    assert "provider_call_allowed_now=false" in markdown

