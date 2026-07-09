from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_next_track_after_thunder_provider_milestone,
    build_next_track_after_thunder_provider_milestone_smoke_summary,
    render_next_track_after_thunder_provider_milestone_markdown,
)


def test_next_track_selector_prefers_kp_review_workflow_polish() -> None:
    selector = build_next_track_after_thunder_provider_milestone()
    smoke = build_next_track_after_thunder_provider_milestone_smoke_summary()
    markdown = render_next_track_after_thunder_provider_milestone_markdown(smoke)

    assert selector[
        "next_track_selector_after_thunder_provider_milestone_present"
    ] is True
    assert selector["previous_track_completed"] == "thunder_provider_milestone"
    assert selector["default_recommended_track"] == "kp_review_workflow_polish"
    assert "scenario_content_scaffold" in selector["allowed_next_tracks"]
    assert "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
    assert "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
    assert "unattended_runtime" in selector[
        "not_allowed_without_separate_explicit_phase"
    ]
    assert "raw_provider_body_persistence" in selector[
        "not_allowed_without_separate_explicit_phase"
    ]
    assert selector["auto_proceed_selected_track"] == "kp_review_workflow_polish"
    assert selector["provider_budget_for_selected_track"] == 0
    assert selector["provider_call_allowed_now"] is False
    assert selector["m5_or_future_executor_work_authorized_now"] is False
    assert all(value is False for value in selector["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "default_recommended_track=kp_review_workflow_polish" in markdown
    assert "provider_budget_for_selected_track=0" in markdown
