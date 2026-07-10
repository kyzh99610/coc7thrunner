from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_next_track_after_sequence_review_ui_selector,
    build_next_track_after_sequence_review_ui_smoke_summary,
    render_next_track_after_sequence_review_ui_markdown,
)


def test_next_track_after_sequence_review_ui_is_strict_two_call_ab() -> None:
    selector = build_next_track_after_sequence_review_ui_selector()
    smoke = build_next_track_after_sequence_review_ui_smoke_summary()
    markdown = render_next_track_after_sequence_review_ui_markdown(smoke)

    assert selector["next_track_selector_after_sequence_review_ui_present"] is True
    assert selector["selector_id"] == "next_track_selector_after_sequence_review_ui_v1"
    assert selector["previous_track"] == "bounded_sequence_keeper_review_ui"
    assert selector["previous_track_status"] == (
        "closed_read_only_bounded_sequence_keeper_review_ui"
    )
    assert selector["auto_proceed_selected_track"] == (
        "investigator_response_boundary_prompt_ab"
    )
    assert selector["quality_issue_target"] == (
        "call_2_missing_explicit_draft_noncanonical_boundary_in_model_body"
    )
    assert selector["provider_call_budget_for_selected_track"] == 2
    assert selector["provider_calls_must_be_explicit_and_separate"] is True
    assert selector["generic_provider_loop_allowed"] is False
    assert selector["automatic_retry_allowed"] is False
    assert selector["third_provider_call_allowed"] is False
    assert selector["local_provider_only"] is True
    assert selector["already_installed_model_only"] is True
    assert selector["raw_provider_body_persistence_allowed"] is False
    assert selector["production_state_write_allowed"] is False
    assert selector["review_enqueue_allowed"] is False
    assert selector["table_loop_allowed"] is False
    assert selector["m5_executor_allowed"] is False
    assert selector["this_phase_provider_call_made"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_call_budget_for_selected_track=2" in markdown
    assert "automatic_retry_allowed=false" in markdown
    assert "third_provider_call_allowed=false" in markdown

