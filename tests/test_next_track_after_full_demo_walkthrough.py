from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_next_track_after_full_walkthrough,
    build_next_track_after_full_walkthrough_smoke_summary,
    render_next_track_after_full_walkthrough_markdown,
)


def test_next_track_after_full_walkthrough_selects_bounded_sequence() -> None:
    selector = build_next_track_after_full_walkthrough()
    smoke = build_next_track_after_full_walkthrough_smoke_summary()
    markdown = render_next_track_after_full_walkthrough_markdown(smoke)

    assert selector["next_track_selector_after_full_walkthrough_present"] is True
    assert selector["selector_id"] == "next_track_selector_after_full_walkthrough_v1"
    assert selector["previous_track"] == "full_demo_walkthrough_review"
    assert selector["previous_track_status"] == (
        "closed_read_only_full_demo_walkthrough"
    )
    assert selector["auto_proceed_selected_track"] == (
        "bounded_supervised_demo_sequence"
    )
    assert selector["provider_call_budget_for_selected_track"] == 3
    assert (
        selector["provider_calls_must_be_sequential_and_individually_audited"]
        is True
    )
    assert "bounded_supervised_demo_sequence" in selector["allowed_next_tracks"]
    assert "manual_demo_review_repeat" in selector["allowed_next_tracks"]
    assert "packaging_research_only" in selector["allowed_next_tracks"]
    assert "provider_single_turn_repeat" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert "unattended_runtime" in selector[
        "not_allowed_without_separate_explicit_phase"
    ]
    assert "external_model_download" in selector[
        "not_allowed_without_separate_explicit_phase"
    ]
    assert "raw_provider_body_persistence" in selector[
        "not_allowed_without_separate_explicit_phase"
    ]
    assert selector["generic_provider_loop_allowed"] is False
    assert selector["automatic_retry_allowed"] is False
    assert selector["background_provider_worker_allowed"] is False
    assert selector["raw_provider_body_persistence_allowed"] is False
    assert selector["production_state_write_allowed"] is False
    assert selector["table_loop_allowed"] is False
    assert selector["m5_executor_allowed"] is False
    assert selector["this_phase_provider_call_made"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_selected_track=bounded_supervised_demo_sequence" in markdown
    assert "provider_call_budget_for_selected_track=3" in markdown
    assert "generic_provider_loop_allowed=false" in markdown

