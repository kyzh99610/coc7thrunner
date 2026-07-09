from __future__ import annotations

from coc_runner.api.web_app_layout import (
    build_auto_proceed_readiness_probe,
    build_auto_proceed_readiness_probe_smoke_summary,
    build_full_access_auto_proceed_charter,
    build_full_access_auto_proceed_charter_smoke_summary,
    render_auto_proceed_readiness_probe_markdown,
    render_full_access_auto_proceed_charter_markdown,
)


def test_full_access_auto_proceed_charter_has_hard_boundaries() -> None:
    charter = build_full_access_auto_proceed_charter()
    smoke = build_full_access_auto_proceed_charter_smoke_summary()
    markdown = render_full_access_auto_proceed_charter_markdown(smoke)

    assert charter["full_access_auto_proceed_charter_present"] is True
    assert charter["charter_id"] == "coc7thrunner_full_access_auto_proceed_v1"
    assert charter["charter_status"] == "active_project_local_auto_proceed"
    assert charter["auto_proceed_allowed"] is True
    assert "computer_use" in charter["allowed_tools"]
    assert "exe_launch" in charter["allowed_tools"]
    assert "ollama_local_provider_if_available" in charter["allowed_tools"]
    assert "external_download_required" in charter["ask_before_proceeding_only_when"]
    assert "m5_executor_implementation" in charter[
        "ask_before_proceeding_only_when"
    ]
    assert "distribution_release_or_installer_publish" in charter[
        "ask_before_proceeding_only_when"
    ]
    provider_policy = charter["standing_provider_policy"]
    assert provider_policy["provider_calls_may_be_used_when_phase_scoped"] is True
    assert provider_policy["provider_autocall_loops_allowed"] is False
    assert provider_policy["default_turn_limit"] == 1
    assert provider_policy["local_provider_only_by_default"] is True
    assert provider_policy["raw_provider_body_persisted"] is False
    assert provider_policy["keeper_review_required"] is True
    assert provider_policy["table_loop_allowed"] is False
    assert provider_policy["m5_executor_allowed"] is False
    assert "raw_provider_body_persistence" in charter[
        "hard_forbidden_without_separate_explicit_phase"
    ]
    assert "external_provider_call" in charter[
        "hard_forbidden_without_separate_explicit_phase"
    ]
    assert "provider_call_count" in charter["reporting_requirements"]
    assert all(value is False for value in charter["this_phase_side_effects"].values())
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "auto_proceed_allowed=true" in markdown
    assert "provider_autocall_loops_allowed=false" in markdown


def test_auto_proceed_readiness_probe_is_read_only_without_provider_generation(
) -> None:
    probe = build_auto_proceed_readiness_probe(
        git_status_checked=True,
        git_diff_check_passed=True,
        focused_tests_passed=True,
        provider_availability_checked=True,
        ollama_installed=True,
        port_11434_listening_before=False,
        local_models_listed=False,
    )
    smoke = build_auto_proceed_readiness_probe_smoke_summary(
        git_status_checked=True,
        git_diff_check_passed=True,
        focused_tests_passed=True,
        provider_availability_checked=True,
        ollama_installed=True,
        port_11434_listening_before=False,
        local_models_listed=False,
    )
    markdown = render_auto_proceed_readiness_probe_markdown(smoke)

    assert probe["auto_proceed_readiness_probe_present"] is True
    assert probe["probe_status"] == "completed_project_local_readiness_probe"
    assert probe["charter_active"] is True
    assert probe["git_status_checked"] is True
    assert probe["git_diff_check_passed"] is True
    assert probe["focused_tests_passed"] is True
    assert probe["provider_availability_checked"] is True
    assert probe["provider_generation_call_made"] is False
    assert probe["provider_startup_performed"] is False
    assert probe["production_db_touched"] is False
    assert probe["db_written"] is False
    assert probe["canonical_state_mutated"] is False
    assert probe["review_enqueued"] is False
    assert probe["table_loop_used"] is False
    assert probe["m5_or_future_executor_work_authorized_now"] is False
    assert probe["background_worker_left_running"] is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert "provider_generation_call_made=false" in markdown
    assert "m5_or_future_executor_work_authorized_now=false" in markdown
