from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_next_track_after_demo_content_iteration,
    build_next_track_after_demo_content_iteration_smoke_summary,
    render_next_track_after_demo_content_iteration_markdown,
)


def test_next_track_after_demo_content_iteration_selects_walkthrough() -> None:
    selector = build_next_track_after_demo_content_iteration()
    smoke = build_next_track_after_demo_content_iteration_smoke_summary()
    markdown = render_next_track_after_demo_content_iteration_markdown(smoke)

    assert selector["next_track_selector_after_demo_content_iteration_present"] is True
    assert selector["selector_status"] == "waiting_for_auto_proceed_next_track"
    assert selector["previous_track_completed"] == "demo_content_iteration"
    assert selector["previous_track_status"] == "closed_original_demo_content_iteration"
    assert selector["default_recommended_track"] == "manual_demo_review_repeat"
    assert selector["auto_proceed_selected_track"] == "full_demo_walkthrough_review"
    assert "full_demo_walkthrough_review" in selector["allowed_next_tracks"]
    assert "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert (
        "production_campaign_state"
        in selector["not_allowed_without_separate_explicit_phase"]
    )
    assert (
        "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
    )
    assert selector["provider_budget_for_selected_track"] == 0
    assert selector["provider_call_allowed_now"] is False
    assert selector["m5_or_future_executor_work_authorized_now"] is False
    assert all(value is False for value in selector["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_selected_track=full_demo_walkthrough_review" in markdown

