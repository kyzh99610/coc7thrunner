from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application.ai_sandbox_gui_observer_playback import (
    build_observer_outline_navigation,
    build_observer_playback_summary,
    build_observer_replay_filter_options,
    build_observer_replay_category_counts,
    build_observer_replay_search_results,
    build_outline_group_member_preview,
    build_outline_search_context_for_group,
    build_artifact_kind_counts,
    build_observer_command_groups,
    build_observer_command_palette,
    build_observer_dashboard_smoke_summary,
    build_observer_dashboard_summary,
    build_observer_dashboard_compact_view,
    build_dashboard_compact_view_smoke_summary,
    build_observer_dashboard_html_section,
    build_observer_dashboard_html_section_smoke_summary,
    build_observer_dashboard_markdown_section,
    build_observer_artifact_index_smoke_summary,
    build_observer_artifact_landing_index,
    build_observer_artifact_toc,
    build_observer_artifact_toc_entrypoint_smoke_summary,
    build_observer_artifact_toc_entrypoint_summary,
    build_observer_artifact_toc_smoke_summary,
    build_observer_artifact_relationship_map,
    build_observer_artifact_map_entrypoint_smoke_summary,
    build_observer_artifact_map_entrypoint_summary,
    build_observer_artifact_map_smoke_summary,
    build_observer_artifact_quick_find_index,
    build_observer_artifact_quick_find_smoke_summary,
    build_observer_quick_find_entrypoint_smoke_summary,
    build_observer_quick_find_entrypoint_summary,
    build_observer_artifact_navigator_hub,
    build_observer_artifact_navigator_smoke_summary,
    build_observer_navigator_entrypoint_smoke_summary,
    build_observer_navigator_entrypoint_summary,
    build_observer_artifact_breadcrumbs,
    build_observer_artifact_breadcrumbs_smoke_summary,
    build_observer_breadcrumbs_entrypoint_smoke_summary,
    build_observer_breadcrumbs_entrypoint_summary,
    build_observer_guided_tour,
    build_observer_guided_tour_entrypoint_smoke_summary,
    build_observer_guided_tour_entrypoint_summary,
    build_observer_guided_tour_smoke_summary,
    build_observer_artifact_home_summary,
    build_observer_artifact_home_entrypoint_smoke_summary,
    build_observer_artifact_home_entrypoint_summary,
    build_observer_artifact_home_smoke_summary,
    build_observer_artifact_badges,
    build_observer_artifact_badges_smoke_summary,
    build_observer_workspace,
    build_observer_workspace_sections,
    build_observer_workspace_smoke_summary,
    build_workspace_recovery_actions_smoke_summary,
    build_workspace_recovery_plan_preview_smoke_summary,
    build_workspace_recovery_eligibility_smoke_summary,
    build_workspace_recovery_dry_run_smoke_summary,
    build_workspace_recovery_preflight_contract_smoke_summary,
    build_workspace_disabled_recovery_executor_smoke_summary,
    build_workspace_disabled_invocation_receipt_smoke_summary,
    build_workspace_recovery_chain_integrity_smoke_summary,
    build_workspace_recovery_executor_enablement_policy_smoke_summary,
    build_workspace_m3_recovery_readiness_smoke_summary,
    build_workspace_m3_recovery_acceptance_gate_smoke_summary,
    build_workspace_m3_closure_constraints_smoke_summary,
    build_workspace_m4_recovery_planning_smoke_summary,
    build_workspace_m4_activation_stubs_smoke_summary,
    build_workspace_m4_post_execution_audit_schema_smoke_summary,
    build_workspace_m4_post_execution_transition_schema_smoke_summary,
    build_workspace_m4_noop_executor_contract_smoke_summary,
    build_workspace_m4_command_envelope_schema_smoke_summary,
    build_workspace_m4_pre_execution_dry_receipt_smoke_summary,
    build_workspace_m4_command_validation_matrix_smoke_summary,
    build_workspace_m4_command_planning_acceptance_smoke_summary,
    build_workspace_m4_command_planning_closure_smoke_summary,
    build_workspace_m4_executor_implementation_blocker_smoke_summary,
    build_workspace_m4_future_executor_handoff_smoke_summary,
    build_workspace_m4_design_review_readiness_smoke_summary,
    build_workspace_m4_design_review_closure_smoke_summary,
    build_workspace_m4_executor_design_safety_milestone_closure_smoke_summary,
    build_workspace_post_m4_executor_transition_guard_smoke_summary,
    build_workspace_post_m4_allowed_work_registry_smoke_summary,
    build_workspace_post_m4_design_review_packet_index_smoke_summary,
    build_workspace_post_m4_documentation_readiness_smoke_summary,
    build_gui_observer_workspace_surface_summary,
    build_gui_observer_workspace_surface_smoke_summary,
    build_observer_run_bundle_manifest,
    build_observer_run_bundle_manifest_smoke_summary,
    build_observer_start_here_page,
    build_observer_start_here_artifact_links,
    build_observer_start_here_entrypoint_smoke_summary,
    build_observer_start_here_smoke_summary,
    build_observer_handoff_summary,
    build_observer_handoff_summary_smoke_summary,
    build_observer_readme_artifact_links,
    build_observer_readme_entrypoint_smoke_summary,
    build_observer_run_readme,
    build_observer_run_readme_smoke_summary,
    build_observer_workspace_preview,
    build_observer_workspace_presets,
    build_observer_outline_group_counts,
    build_observer_outline_groups,
    build_observer_session_outline,
    build_related_artifacts_for_outline_group,
    build_related_artifacts_for_search_result,
    build_related_artifacts_for_timeline_selection,
    build_safe_artifact_link_index,
    classify_observer_artifact_toc_groups,
    filter_observer_replay_items,
    move_observer_outline_selection,
    render_observer_outline_navigation_text,
    render_observer_command_palette_text,
    render_observer_dashboard_summary_text,
    render_observer_dashboard_compact_view_text,
    render_observer_dashboard_compact_html,
    render_observer_dashboard_compact_markdown,
    render_observer_artifact_index_html,
    render_observer_artifact_index_markdown,
    render_observer_artifact_toc_html,
    render_observer_artifact_toc_entrypoint_smoke_markdown,
    render_observer_artifact_toc_markdown,
    render_observer_artifact_map_html,
    render_observer_artifact_map_entrypoint_smoke_markdown,
    render_observer_artifact_map_markdown,
    render_observer_artifact_quick_find_html,
    render_observer_artifact_quick_find_markdown,
    render_observer_quick_find_entrypoint_smoke_markdown,
    render_observer_artifact_navigator_hub_html,
    render_observer_artifact_navigator_hub_markdown,
    render_observer_navigator_entrypoint_smoke_markdown,
    render_observer_artifact_breadcrumbs_html,
    render_observer_artifact_breadcrumbs_markdown,
    render_observer_breadcrumbs_entrypoint_smoke_markdown,
    render_observer_guided_tour_html,
    render_observer_guided_tour_entrypoint_smoke_markdown,
    render_observer_guided_tour_markdown,
    render_observer_guided_tour_smoke_markdown,
    render_observer_artifact_home_summary_html,
    render_observer_artifact_home_entrypoint_smoke_markdown,
    render_observer_artifact_home_summary_markdown,
    render_observer_artifact_home_smoke_markdown,
    render_observer_artifact_badges_html,
    render_observer_artifact_badges_markdown,
    render_observer_artifact_badges_smoke_markdown,
    render_observer_workspace_html,
    render_observer_workspace_markdown,
    render_observer_workspace_smoke_markdown,
    render_workspace_recovery_actions_smoke_markdown,
    render_workspace_recovery_plan_preview_smoke_markdown,
    render_workspace_recovery_eligibility_smoke_markdown,
    render_workspace_recovery_dry_run_smoke_markdown,
    render_workspace_recovery_preflight_contract_smoke_markdown,
    render_workspace_disabled_recovery_executor_smoke_markdown,
    render_workspace_disabled_invocation_receipt_smoke_markdown,
    render_workspace_recovery_chain_integrity_smoke_markdown,
    render_workspace_recovery_executor_enablement_policy_smoke_markdown,
    render_workspace_m3_recovery_readiness_smoke_markdown,
    render_workspace_m3_recovery_acceptance_gate_smoke_markdown,
    render_workspace_m3_closure_constraints_smoke_markdown,
    render_workspace_m4_recovery_planning_smoke_markdown,
    render_workspace_m4_activation_stubs_smoke_markdown,
    render_workspace_m4_post_execution_audit_schema_smoke_markdown,
    render_workspace_m4_post_execution_transition_schema_smoke_markdown,
    render_workspace_m4_noop_executor_contract_smoke_markdown,
    render_workspace_m4_command_envelope_schema_smoke_markdown,
    render_workspace_m4_pre_execution_dry_receipt_smoke_markdown,
    render_workspace_m4_command_validation_matrix_smoke_markdown,
    render_workspace_m4_command_planning_acceptance_smoke_markdown,
    render_workspace_m4_command_planning_closure_smoke_markdown,
    render_workspace_m4_executor_implementation_blocker_smoke_markdown,
    render_workspace_m4_future_executor_handoff_smoke_markdown,
    render_workspace_m4_design_review_readiness_smoke_markdown,
    render_workspace_m4_design_review_closure_smoke_markdown,
    render_workspace_m4_executor_design_safety_milestone_closure_smoke_markdown,
    render_workspace_post_m4_executor_transition_guard_smoke_markdown,
    render_workspace_post_m4_allowed_work_registry_smoke_markdown,
    render_workspace_post_m4_design_review_packet_index_smoke_markdown,
    render_workspace_post_m4_documentation_readiness_smoke_markdown,
    render_gui_observer_workspace_surface_html,
    render_gui_observer_workspace_surface_markdown,
    render_gui_observer_workspace_surface_smoke_markdown,
    render_observer_bundle_manifest_html,
    render_observer_bundle_manifest_markdown,
    render_observer_start_here_html,
    render_observer_start_here_markdown,
    render_observer_handoff_html,
    render_observer_handoff_markdown,
    render_observer_run_readme_html,
    render_observer_run_readme_markdown,
    select_observer_bundle_recommended_target,
    select_observer_entrypoint_artifact,
    select_recommended_observer_artifact,
    search_observer_artifact_quick_find,
    render_observer_workspace_preview_text,
    render_observer_workspace_presets_text,
    render_observer_playback_text,
    render_related_artifacts_text,
    render_observer_replay_filter_search_text,
    render_observer_replay_search_navigation_text,
    render_observer_session_outline_text,
    resolve_outline_jump_target,
    sanitize_safe_artifact_links,
    preview_observer_command_result,
    sanitize_observer_command_target,
    sanitize_workspace_preview_state,
    sanitize_workspace_preset,
    select_observer_workspace_preset,
    select_observer_command,
    resolve_outline_group_timeline_indices,
    resolve_search_result_timeline_index,
    select_observer_outline_group,
    select_observer_outline_group_for_navigation,
    select_observer_replay_search_result,
    summarize_observer_replay_search,
    ObserverDashboardCompactCard,
    ObserverDashboardCompactStatusStrip,
    ObserverDashboardCompactView,
)
from coc_runner.application.ai_sandbox_run_recovery import (
    M4RecoveryExecutorEntryGate,
    M4RecoveryExecutorPlanningManifest,
    M4DesignReviewClosureRecord,
    M4ExecutorDesignSafetyMilestoneClosure,
    PostM4ExecutorTransitionGuard,
    PostM4AllowedWorkRegistry,
    PostM4DesignReviewPacketIndex,
    PostM4DocumentationReadinessClosure,
    build_m4_recovery_executor_feature_flag_stub,
    build_m4_manual_operator_confirmation_ui_stub,
    build_m4_post_execution_audit_receipt_schema_stub,
    build_m4_post_execution_state_transition_schema_stub,
    build_m4_noop_recovery_executor_contract_stub,
    build_m4_future_executor_command_envelope_schema_stub,
    build_m4_pre_execution_dry_command_receipt_stub,
    build_m4_future_command_validation_matrix_stub,
    build_m4_command_planning_acceptance_gate,
    build_m4_command_planning_closure_record,
    build_m4_executor_implementation_blocker_rollup,
    build_m4_future_executor_design_handoff,
    build_m4_design_review_readiness_gate,
    build_recovery_action_plan,
    build_recovery_confirmation_decision,
    build_recovery_confirmation_preview,
    build_recovery_execution_eligibility,
    build_recovery_execution_request,
    build_recovery_execution_dry_run,
    build_recovery_executor_preflight_contract,
    build_disabled_recovery_executor_command,
    build_disabled_executor_invocation_receipt,
    build_recovery_chain_integrity_report,
    build_recovery_executor_enablement_policy,
    build_recovery_safety_readiness_rollup,
    build_recovery_failure_matrix,
    build_m3_recovery_readiness_report,
    build_m3_recovery_acceptance_gate,
    build_m3_recovery_handoff_summary,
    build_m3_recovery_closure_record,
    build_future_recovery_executor_design_constraints,
    build_run_recovery_state,
    build_loaded_recovery_state_panel,
    build_local_provider_run_recovery_manifest,
    build_operator_recovery_actions,
    build_recovery_failure_fixtures,
)
from coc_runner.application.ai_sandbox_gui_progress_summary import (
    GAMEPLAY_EVAL_JSON_NAME,
    GAMEPLAY_EVAL_MD_NAME,
    HTML_REPORT_NAME,
    LAUNCHER_STATUS_JSON_NAME,
    LAUNCHER_STATUS_MD_NAME,
    PREVIEW_MD_NAME,
    REPLAY_VIEWER_HTML_NAME,
    RUN_JSON_NAME,
    GuiProgressSummary,
    build_gui_progress_summary,
)


def test_playback_helper_builds_summary_from_progress_summary_fixture(
    tmp_path: Path,
) -> None:
    progress = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )

    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    assert playback.run_state == "completed"
    assert playback.public_safe is True
    assert playback.dev_only is True
    assert playback.not_authoritative is True


def test_playback_helper_includes_timeline_items(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Run started" in playback.timeline_items
    assert "Fog Hotel completed" in playback.timeline_items


def test_playback_helper_includes_selected_timeline_detail(tmp_path: Path) -> None:
    playback = _playback(tmp_path, selected_timeline_index=0)

    assert playback.selected_timeline_index == 0
    assert "Round 1 witness pressure" in playback.selected_timeline_detail


def test_playback_helper_includes_observer_narration_summary(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Investigators pressed the witness" in playback.observer_narration_summary
    assert "调查员追问证词" in playback.observer_narration_summary_zh


def test_playback_helper_includes_round_beats(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "Round 1 witness pressure" in playback.round_beats


def test_playback_helper_includes_investigator_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "journalist compared the ledger" in playback.investigator_action_highlights


def test_playback_helper_includes_npc_claim_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "librarian contradicted the guard" in playback.npc_claim_highlights


def test_playback_helper_includes_clue_graph_highlights(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "wet footprint links to archive desk" in playback.clue_graph_highlights


def test_playback_helper_includes_safe_artifact_links(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    assert "preview_md" in playback.safe_artifact_links
    assert "replay_viewer_html" in playback.safe_artifact_links
    assert "html_report" in playback.safe_artifact_links


def test_playback_helper_rejects_unsafe_paths(tmp_path: Path) -> None:
    progress = GuiProgressSummary(
        run_state="completed",
        elapsed_seconds=0,
        current_milestone="Run completed / 跑团完成",
        timeline_items=("Run started",),
        safe_to_open_paths={
            "remote": "https://example.com/report.html",
            "outside": str(tmp_path.parent / "outside.html"),
        },
    )

    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    assert playback.safe_artifact_links == {}


def test_playback_helper_does_not_include_raw_provider_body(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "raw_provider_body" not in rendered


def test_playback_helper_does_not_include_raw_model_output(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "raw_model_output" not in rendered


def test_playback_helper_does_not_include_private_notes(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "private_notes" not in rendered


def test_playback_helper_does_not_include_secret_state_refs(tmp_path: Path) -> None:
    rendered = _forbidden_rendered(tmp_path)

    assert "secret_state_refs" not in rendered


def test_playback_render_contains_required_gui_labels(tmp_path: Path) -> None:
    text = render_observer_playback_text(_playback(tmp_path))

    assert "Observer Playback / 观战回放" in text
    assert "Timeline / 时间线" in text
    assert "Selected Beat / 当前片段" in text
    assert "Investigator Highlights / 调查员高光" in text
    assert "NPC Claim Highlights / NPC 证词高光" in text
    assert "Clue Highlights / 线索高光" in text
    assert "Narration / 观战叙事" in text
    assert "Replay Filters / 回放筛选" in text
    assert "Search / 搜索" in text
    assert "Search Results / 搜索结果" in text
    assert "Jump to Match / 跳转到命中" in text
    assert "Category Counts / 分类计数" in text
    assert "Session Outline / 跑团章节目录" in text
    assert "Outline Groups / 目录分组" in text
    assert "Outline Navigation / 目录导航" in text
    assert "Jump to Group Beat / 跳转到分组节拍" in text
    assert "Matches / 命中" in text
    assert "public_safe=true" in text
    assert "not_authoritative=true" in text
    assert "spectator_prose_quality_label=" in text


def test_replay_filter_options_include_expected_categories(tmp_path: Path) -> None:
    options = build_observer_replay_filter_options(_playback(tmp_path))

    assert [option.filter_kind for option in options] == [
        "all",
        "investigator_action",
        "npc_claim",
        "clue",
        "narration",
        "artifact",
    ]
    assert "All" in options[0].label
    assert "全部" in options[0].label_zh


def test_replay_clue_filter_returns_clue_highlight_items(tmp_path: Path) -> None:
    result = filter_observer_replay_items(_playback(tmp_path), filter_kind="clue")

    assert result.match_count == 1
    assert "wet footprint links to archive desk" in result.matches[0].text


def test_replay_npc_claim_filter_returns_npc_claim_items(tmp_path: Path) -> None:
    result = filter_observer_replay_items(_playback(tmp_path), filter_kind="npc_claim")

    assert result.match_count == 1
    assert "librarian contradicted the guard" in result.matches[0].text


def test_replay_investigator_filter_returns_investigator_actions(
    tmp_path: Path,
) -> None:
    result = filter_observer_replay_items(
        _playback(tmp_path),
        filter_kind="investigator_action",
    )

    assert result.match_count == 1
    assert "journalist compared the ledger" in result.matches[0].text


def test_replay_narration_filter_returns_narration_items(tmp_path: Path) -> None:
    result = filter_observer_replay_items(_playback(tmp_path), filter_kind="narration")

    assert result.match_count >= 1
    assert any("Round 1 witness pressure" in item.text for item in result.matches)


def test_replay_artifact_filter_returns_safe_artifact_labels(tmp_path: Path) -> None:
    result = filter_observer_replay_items(_playback(tmp_path), filter_kind="artifact")

    assert result.match_count >= 1
    assert any("preview_md" in item.text for item in result.matches)


def test_replay_search_for_npc_label_returns_public_matches(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    result = summarize_observer_replay_search(playback, "夜班柜员")

    assert result.match_count >= 1
    assert any("夜班柜员" in item.text for item in result.matches)


def test_replay_search_for_clue_label_returns_public_matches(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    result = summarize_observer_replay_search(playback, "潮湿脚印")

    assert result.match_count >= 1
    assert any("潮湿脚印" in item.text for item in result.matches)


def test_replay_search_reports_no_matches_label(tmp_path: Path) -> None:
    result = summarize_observer_replay_search(_playback(tmp_path), "不存在的公开线索")
    text = render_observer_replay_filter_search_text(result)

    assert result.match_count == 0
    assert "No matches / 无命中" in text


def test_replay_search_preserves_selected_beat_after_filter(tmp_path: Path) -> None:
    playback = _playback(tmp_path, selected_timeline_index=1)
    result = filter_observer_replay_items(
        playback,
        filter_kind="clue",
        search_query="wet footprint",
    )

    assert result.selected_timeline_index == 1
    assert result.selected_timeline_detail == playback.selected_timeline_detail


def test_replay_search_filter_uses_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_provider_body 夜班柜员 raw_model_output"},
        {"summary": "private_notes secret_state_refs"},
        {"summary": "夜班柜员公开证词仍需核对。"},
    ]
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    result = summarize_observer_replay_search(playback, "夜班柜员")
    rendered = json.dumps(result.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员公开证词" in rendered
    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert result.canonical_state_mutated is False
    assert result.review_enqueued is False
    assert result.table_loop_used is False
    assert result.behavior_memory_updated is False


def test_replay_search_results_have_stable_result_ids(tmp_path: Path) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )

    assert navigation.results
    assert navigation.results[0].result_id
    assert navigation.results[0].result_id == navigation.results[0].result_id


def test_replay_search_results_include_source_and_category_labels(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )

    assert navigation.results[0].source_kind in {"npc_claim", "narration", "all"}
    assert navigation.results[0].category_label
    category_labels = {item.category_label for item in navigation.results}
    assert any(
        ("证词" in label or "观战叙事" in label or "当前片段" in label)
        for label in category_labels
    )


def test_replay_search_results_include_matched_text_excerpts(tmp_path: Path) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "潮湿脚印",
    )

    assert navigation.results
    assert "潮湿脚印" in navigation.results[0].matched_excerpt


def test_replay_search_results_include_target_timeline_index_when_available(
    tmp_path: Path,
) -> None:
    playback = _playback_with_human_labels(tmp_path)
    navigation = build_observer_replay_search_results(playback, "夜班柜员")

    assert navigation.results[0].target_timeline_index is not None
    assert resolve_search_result_timeline_index(navigation.results[0], playback) == 0


def test_replay_search_navigation_for_npc_label_is_navigable(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )
    text = render_observer_replay_search_navigation_text(navigation)

    assert navigation.total_matches >= 1
    assert navigation.selected_result is not None
    assert navigation.selected_result_target_timeline_index == 0
    assert "Selected Result / 当前命中" in text
    assert "Jump to Match / 跳转到命中" in text


def test_replay_search_navigation_for_clue_metadata_is_navigable(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "潮湿脚印",
    )

    assert navigation.total_matches >= 1
    assert navigation.selected_result is not None
    assert "潮湿脚印" in navigation.selected_result_detail
    assert navigation.category_counts["clue"] >= 1


def test_replay_category_counts_are_computed_for_mixed_results(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )
    counts = build_observer_replay_category_counts(navigation.results)

    assert counts["npc_claim"] >= 1
    assert counts["narration"] >= 1
    assert sum(counts.values()) == navigation.total_matches


def test_replay_selecting_first_result_returns_detail(tmp_path: Path) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )
    selected = select_observer_replay_search_result(navigation.results, 0)

    assert selected is not None
    assert selected.result_id in navigation.selected_result_detail
    assert "Result Source / 命中来源" in navigation.selected_result_detail


def test_replay_selected_result_preserves_public_safety_flags(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "夜班柜员",
    )

    assert navigation.public_safe is True
    assert navigation.dev_only is True
    assert navigation.not_authoritative is True
    assert navigation.canonical_state_mutated is False
    assert navigation.review_enqueued is False
    assert navigation.table_loop_used is False
    assert navigation.behavior_memory_updated is False


def test_replay_no_hit_search_returns_empty_navigation_results(
    tmp_path: Path,
) -> None:
    navigation = build_observer_replay_search_results(
        _playback_with_human_labels(tmp_path),
        "不存在的公开线索",
    )
    text = render_observer_replay_search_navigation_text(navigation)

    assert navigation.total_matches == 0
    assert navigation.results == ()
    assert navigation.selected_result is None
    assert "No matches / 无命中" in text


def test_replay_selected_timeline_index_stable_without_explicit_jump(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path, selected_timeline_index=1)
    navigation = build_observer_replay_search_results(playback, "wet footprint")

    assert playback.selected_timeline_index == 1
    assert navigation.selected_result_index == 0


def test_replay_search_navigation_uses_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_clue_graph_moments"] = [
        {"summary": "raw_provider_body 潮湿脚印 raw_model_output"},
        {"summary": "潮湿脚印公开线索仍需核对。"},
    ]
    payload["private_notes"] = "secret_state_refs"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    navigation = build_observer_replay_search_results(playback, "潮湿脚印")
    rendered = json.dumps(navigation.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "潮湿脚印公开线索" in rendered
    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert navigation.canonical_state_mutated is False
    assert navigation.review_enqueued is False
    assert navigation.table_loop_used is False
    assert navigation.behavior_memory_updated is False


def test_session_outline_exists_for_safe_playback_summary(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    assert outline.groups
    assert outline.public_safe is True
    assert outline.dev_only is True
    assert outline.not_authoritative is True


def test_session_outline_render_contains_required_label(tmp_path: Path) -> None:
    text = render_observer_session_outline_text(
        build_observer_session_outline(_playback(tmp_path))
    )

    assert "Session Outline / 跑团章节目录" in text
    assert "Outline Groups / 目录分组" in text


def test_session_outline_group_kinds_include_expected_categories(
    tmp_path: Path,
) -> None:
    groups = build_observer_outline_groups(_playback(tmp_path))

    kinds = {group.group_kind for group in groups}
    assert "scenario" in kinds
    assert "round" in kinds
    assert "investigator_action" in kinds
    assert "npc_claim" in kinds
    assert "clue" in kinds
    assert "narration" in kinds
    assert "artifact" in kinds


def test_session_outline_groups_have_stable_ids_and_counts(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    for group in outline.groups:
        assert group.group_id
        assert group.group_kind
        assert isinstance(group.count, int)


def test_session_outline_groups_have_representative_excerpts_when_data_exists(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    assert any(group.representative_excerpt for group in outline.groups)
    for group in outline.groups:
        if group.count:
            assert group.representative_excerpt


def test_session_outline_groups_have_timeline_indices_list(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    for group in outline.groups:
        assert isinstance(group.timeline_indices, tuple)


def test_session_outline_selected_group_resolves_timeline_index(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    outline = build_observer_session_outline(playback, selected_group_id="round-01")

    assert outline.selected_group is not None
    assert outline.selected_group.selected_timeline_index == 0
    assert resolve_outline_group_timeline_indices(outline.selected_group, playback) == (0,)


def test_session_outline_group_counts_are_deterministic(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    outline_a = build_observer_session_outline(playback)
    outline_b = build_observer_session_outline(playback)

    assert outline_a.group_counts == outline_b.group_counts
    assert build_observer_outline_group_counts(outline_a) == outline_a.group_counts


def test_session_outline_round_group_links_to_timeline_index(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))
    round_group = select_observer_outline_group(outline, "round-01")

    assert round_group is not None
    assert round_group.timeline_indices
    assert round_group.timeline_indices[0] == 0


def test_session_outline_npc_group_includes_human_label(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    npc_group = select_observer_outline_group(outline, "npc-claim")

    assert npc_group is not None
    assert "夜班柜员" in npc_group.representative_excerpt


def test_session_outline_clue_group_includes_human_clue_label(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    clue_group = select_observer_outline_group(outline, "clue")

    assert clue_group is not None
    assert "潮湿脚印" in clue_group.representative_excerpt


def test_session_outline_artifact_group_uses_safe_artifact_links_only(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))
    artifact_group = select_observer_outline_group(outline, "artifact")

    assert artifact_group is not None
    assert artifact_group.count >= 1
    assert "build-artifacts" in artifact_group.representative_excerpt
    assert "https://" not in artifact_group.representative_excerpt


def test_session_outline_uses_only_safe_observer_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["round_observer_beats"] = [
        {"summary": "raw_provider_body secret"},
        {"summary": "公开安全回合摘要。"},
    ]
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_model_output 夜班柜员"},
        {"summary": "夜班柜员公开证词。"},
    ]
    payload["private_notes"] = "secret_state_refs canonical_progression"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    outline = build_observer_session_outline(playback)
    rendered = json.dumps(outline.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "公开安全回合摘要" in rendered
    assert "夜班柜员公开证词" in rendered
    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered
    assert "production_db" not in rendered
    assert outline.canonical_state_mutated is False
    assert outline.review_enqueued is False
    assert outline.table_loop_used is False
    assert outline.behavior_memory_updated is False


def test_outline_navigation_exists_for_safe_session_outline(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    navigation = build_observer_outline_navigation(outline)

    assert navigation.outline_navigation_present is True
    assert navigation.public_safe is True
    assert navigation.dev_only is True
    assert navigation.not_authoritative is True


def test_outline_navigation_defaults_to_first_group(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback(tmp_path))

    navigation = build_observer_outline_navigation(outline)

    assert navigation.selected_group_id == outline.groups[0].group_id
    assert select_observer_outline_group_for_navigation(outline, None) == outline.groups[0]


def test_outline_navigation_selects_npc_claim_group(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))

    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
    )

    assert navigation.selected_group_id == "npc-claim"
    assert navigation.selected_group_kind == "npc_claim"
    assert navigation.selected_group_label == "NPC Claims / NPC 证词"


def test_outline_navigation_selected_group_has_representative_excerpt(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert navigation.selected_group_representative_excerpt
    assert "夜班柜员" in navigation.selected_group_representative_excerpt


def test_outline_navigation_selected_group_has_member_preview(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert navigation.member_preview
    assert any("夜班柜员" in item for item in navigation.member_preview)


def test_outline_navigation_selected_group_has_timeline_indices(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert navigation.selected_group_timeline_indices
    assert navigation.selected_group_timeline_indices[0] == 0


def test_outline_navigation_jump_target_resolves_for_selected_group(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    selected = select_observer_outline_group(outline, "npc-claim")
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert resolve_outline_jump_target(selected) == 0
    assert navigation.jump_target_timeline_index == 0


def test_outline_navigation_previous_group_is_deterministic(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    previous = move_observer_outline_selection(
        outline,
        "npc-claim",
        direction="previous",
    )
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert previous is not None
    assert previous.group_id == "investigator-action"
    assert navigation.previous_group_id == "investigator-action"


def test_outline_navigation_next_group_is_deterministic(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    next_group = move_observer_outline_selection(
        outline,
        "npc-claim",
        direction="next",
    )
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")

    assert next_group is not None
    assert next_group.group_id == "clue"
    assert navigation.next_group_id == "clue"


def test_outline_navigation_preserves_expanded_group_ids(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))

    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim", "clue"),
    )

    assert navigation.expanded_group_ids == ("npc-claim", "clue")


def test_outline_navigation_derives_collapsed_group_ids(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))

    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim", "clue"),
    )

    assert "scenario" in navigation.collapsed_group_ids
    assert "npc-claim" not in navigation.collapsed_group_ids
    assert "clue" not in navigation.collapsed_group_ids


def test_outline_navigation_collapsed_groups_keep_counts_and_excerpts(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim",),
    )
    collapsed = next(state for state in navigation.group_states if state.group_id == "clue")

    assert collapsed.expanded is False
    assert collapsed.count > 0
    assert collapsed.representative_excerpt
    assert collapsed.member_preview == ()


def test_outline_navigation_expanded_groups_include_member_preview(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim", "clue"),
    )
    expanded = next(
        state for state in navigation.group_states if state.group_id == "clue"
    )

    assert expanded.expanded is True
    assert expanded.member_preview
    assert any("潮湿脚印" in item for item in expanded.member_preview)


def test_outline_navigation_npc_group_includes_human_label(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")
    rendered = json.dumps(navigation.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员" in rendered


def test_outline_navigation_clue_group_includes_human_label(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="clue",
        expanded_group_ids=("clue",),
    )
    rendered = json.dumps(navigation.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "潮湿脚印" in rendered


def test_outline_navigation_group_search_context_is_public_safe(
    tmp_path: Path,
) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    group = select_observer_outline_group(outline, "npc-claim")

    context = build_outline_search_context_for_group(group)

    assert context["group_search_context_present"] is True
    assert context["filter_kind"] == "npc_claim"
    assert context["public_safe"] is True
    assert context["dev_only"] is True
    assert context["not_authoritative"] is True


def test_outline_navigation_member_preview_is_limited(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    group = select_observer_outline_group(outline, "clue")

    preview = build_outline_group_member_preview(group, max_items=1)

    assert len(preview) == 1


def test_outline_navigation_render_contains_required_labels(tmp_path: Path) -> None:
    outline = build_observer_session_outline(_playback_with_human_labels(tmp_path))
    navigation = build_observer_outline_navigation(
        outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim", "clue"),
    )
    text = render_observer_outline_navigation_text(navigation)

    assert "Outline Navigation / 目录导航" in text
    assert "Selected Group / 当前分组" in text
    assert "Jump to Group Beat / 跳转到分组节拍" in text
    assert "Previous Group / 上一分组" in text
    assert "Next Group / 下一分组" in text
    assert "Expanded Groups / 展开分组" in text
    assert "Collapsed Groups / 折叠分组" in text
    assert "Member Preview / 条目预览" in text
    assert "Group Search Context / 分组搜索上下文" in text


def test_outline_navigation_uses_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_provider_body 夜班柜员 raw_model_output"},
        {"summary": "夜班柜员公开证词。"},
    ]
    payload["private_notes"] = "secret_state_refs canonical_progression"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    outline = build_observer_session_outline(playback)

    navigation = build_observer_outline_navigation(outline, selected_group_id="npc-claim")
    rendered = json.dumps(navigation.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员公开证词" in rendered
    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered
    assert "production_db" not in rendered
    assert navigation.canonical_state_mutated is False
    assert navigation.review_enqueued is False
    assert navigation.table_loop_used is False
    assert navigation.behavior_memory_updated is False


def test_safe_artifact_link_index_exists_for_playback_summary(tmp_path: Path) -> None:
    links = build_safe_artifact_link_index(_playback(tmp_path))

    assert links
    assert all(link.safe_to_open is True for link in links)


def test_artifact_link_index_includes_replay_viewer_html(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "replay_viewer_html" in ids


def test_artifact_link_index_includes_html_report(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "html_report" in ids


def test_artifact_link_index_includes_preview_markdown(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "preview_md" in ids


def test_artifact_link_index_includes_gameplay_eval_artifacts(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "gameplay_eval_json" in ids
    assert "gameplay_eval_md" in ids


def test_artifact_link_index_includes_launcher_status_artifacts(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "launcher_status_json" in ids
    assert "launcher_status_md" in ids


def test_artifact_link_index_includes_output_folder(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "output_folder" in ids


def test_artifact_link_index_includes_variant_run_json(tmp_path: Path) -> None:
    ids = {link.artifact_id for link in build_safe_artifact_link_index(_playback(tmp_path))}

    assert "variant_run_json" in ids


def test_related_artifacts_exist_for_selected_timeline_beat(tmp_path: Path) -> None:
    playback = _playback(tmp_path)

    related = build_related_artifacts_for_timeline_selection(playback, 0)

    assert related.related_artifacts_present is True
    assert related.selected_context_kind == "timeline_beat"
    assert related.selected_context_id == "timeline-00"


def test_related_artifacts_exist_for_selected_search_result(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    navigation = build_observer_replay_search_results(playback, "夜班柜员")

    related = build_related_artifacts_for_search_result(
        playback,
        navigation.selected_result,
    )

    assert related.related_artifacts_present is True
    assert related.selected_context_kind == "search_result"
    assert related.selected_context_id


def test_related_artifacts_exist_for_selected_outline_group(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    outline = build_observer_session_outline(playback, selected_group_id="npc-claim")

    related = build_related_artifacts_for_outline_group(
        playback,
        outline.selected_group,
    )

    assert related.related_artifacts_present is True
    assert related.selected_context_kind == "outline_group"
    assert related.selected_context_id == "npc-claim"


def test_artifact_links_have_stable_ids_and_safe_labels(tmp_path: Path) -> None:
    links = build_safe_artifact_link_index(_playback(tmp_path))

    assert [link.artifact_id for link in links] == sorted(
        [link.artifact_id for link in links],
        key=(
                "replay_viewer_html",
                "html_report",
                "preview_md",
                "artifact_toc_html",
                "artifact_toc_md",
                "artifact_map_html",
                "artifact_map_md",
                "artifact_quick_find_html",
                "artifact_quick_find_md",
                "artifact_navigator_html",
                "artifact_navigator_md",
                "artifact_breadcrumbs_html",
                "artifact_breadcrumbs_md",
                "artifact_guided_tour_html",
                "artifact_guided_tour_md",
                "artifact_home_html",
                "artifact_home_md",
                "gameplay_eval_json",
            "gameplay_eval_md",
            "launcher_status_json",
            "launcher_status_md",
            "output_folder",
            "variant_run_json",
            "observer_dashboard_html",
            "observer_handoff_html",
            "observer_handoff_md",
            "observer_artifact_index_html",
            "observer_artifact_index_md",
            "observer_bundle_manifest_html",
            "observer_bundle_manifest_md",
        ).index,
    )
    assert all(" / " in link.label for link in links)


def test_artifact_links_mark_safe_only_for_known_safe_artifacts(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    unsafe = {
        **playback.safe_artifact_links,
        "unknown": str(tmp_path / "unknown.txt"),
        "preview_md": "https://example.com/preview.md",
    }

    sanitized = sanitize_safe_artifact_links(unsafe)

    assert "unknown" not in sanitized
    assert "preview_md" not in sanitized


def test_artifact_kind_counts_are_deterministic(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    links_a = build_safe_artifact_link_index(playback)
    links_b = build_safe_artifact_link_index(playback)

    assert build_artifact_kind_counts(links_a) == build_artifact_kind_counts(links_b)
    assert build_artifact_kind_counts(links_a)["html"] >= 1
    assert build_artifact_kind_counts(links_a)["json"] >= 1


def test_related_artifacts_do_not_include_arbitrary_paths(tmp_path: Path) -> None:
    unsafe = {
        "replay_viewer_html": str(tmp_path / ".." / "outside.html"),
        "html_report": "file:///tmp/report.html",
        "preview_md": "https://example.com/report.md",
    }

    assert sanitize_safe_artifact_links(unsafe) == {}


def test_related_artifacts_do_not_include_production_db_path(tmp_path: Path) -> None:
    unsafe = {
        "variant_run_json": "data/coc_runner.db",
        "launcher_status_json": str(Path("data") / "coc_runner.db"),
    }

    assert sanitize_safe_artifact_links(unsafe) == {}


def test_related_artifacts_render_contains_required_labels(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    related = build_related_artifacts_for_timeline_selection(playback, 0)
    text = render_related_artifacts_text(related)

    assert "Related Artifacts / 相关产物" in text
    assert "Open Safe Artifact / 打开安全产物" in text
    assert "Artifact Links / 产物链接" in text
    assert "Replay Viewer / 回放页面" in text
    assert "HTML Report / HTML 报告" in text
    assert "Preview Markdown / 预览 Markdown" in text
    assert "Gameplay Eval / 跑团评估" in text
    assert "Launcher Status / 启动器状态" in text
    assert "Output Folder / 输出目录" in text
    assert "Variant Run JSON / 变体运行 JSON" in text


def test_related_artifacts_use_only_safe_text(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    unsafe = {
        **playback.safe_artifact_links,
        "preview_md": "raw_provider_body.md",
        "html_report": "raw_model_output.html",
        "launcher_status_json": "private_notes.json",
    }
    sanitized = sanitize_safe_artifact_links(unsafe)
    rendered = json.dumps(sanitized, ensure_ascii=False, sort_keys=True)

    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered


def test_related_artifacts_preserve_safety_flags(tmp_path: Path) -> None:
    related = build_related_artifacts_for_timeline_selection(_playback(tmp_path), 0)

    assert related.public_safe is True
    assert related.dev_only is True
    assert related.not_authoritative is True
    assert related.canonical_state_mutated is False
    assert related.review_enqueued is False
    assert related.table_loop_used is False
    assert related.behavior_memory_updated is False


def test_command_palette_exists_for_selected_outline_group(tmp_path: Path) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))

    assert palette.command_palette_present is True
    assert palette.selected_context_kind == "outline_group"
    assert palette.selected_context_id == "npc-claim"


def test_command_palette_has_stable_command_ids(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette_a = build_observer_command_palette(playback)
    palette_b = build_observer_command_palette(playback)

    assert [item.command_id for item in palette_a.commands] == [
        item.command_id for item in palette_b.commands
    ]
    assert palette_a.commands[0].command_id == "search-npc-claim"


def test_command_palette_includes_search_command_for_npc_label(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "search-npc-claim")

    assert command is not None
    assert command.command_kind == "search"
    assert "夜班柜员" in command.target


def test_command_palette_includes_search_command_for_clue_label(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "search-clue")

    assert command is not None
    assert command.command_kind == "search"
    assert "潮湿脚印" in command.target


def test_command_palette_includes_navigation_to_selected_timeline_beat(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "jump-selected-timeline-beat")

    assert command is not None
    assert command.command_kind == "navigation"
    assert command.target == "0"


def test_command_palette_includes_outline_group_navigation_command(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "open-outline-group")

    assert command is not None
    assert command.command_kind == "navigation"
    assert command.target == "npc-claim"


def test_command_palette_includes_replay_viewer_artifact_command(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "open-related-replay-viewer")

    assert command is not None
    assert command.command_kind == "artifact"
    assert "replay-viewer.html" in command.target


def test_command_palette_includes_html_report_artifact_command(
    tmp_path: Path,
) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    command = select_observer_command(palette, "open-related-html-report")

    assert command is not None
    assert command.command_kind == "artifact"
    assert "report.html" in command.target


def test_command_palette_includes_filter_commands(tmp_path: Path) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))

    assert select_observer_command(palette, "filter-npc-claims") is not None
    assert select_observer_command(palette, "filter-clues") is not None


def test_command_palette_group_counts_are_deterministic(tmp_path: Path) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))

    assert build_observer_command_groups(palette) == palette.command_groups
    assert palette.command_groups["search"] >= 2
    assert palette.command_groups["navigation"] >= 2
    assert palette.command_groups["artifact"] >= 2
    assert palette.command_groups["filter"] >= 2


def test_selecting_command_returns_detail_and_preview(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(
        playback,
        selected_command_id="search-npc-claim",
    )

    assert palette.selected_command is not None
    assert palette.selected_command.command_id == "search-npc-claim"
    assert "Command ID / 命令 ID" in palette.selected_command_preview
    assert "No command executed / 未执行命令" in palette.selected_command_preview
    assert preview_observer_command_result(playback, palette.selected_command)


def test_command_target_is_safe_and_public(tmp_path: Path) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))

    for command in palette.commands:
        assert command.safe_to_execute is True
        assert sanitize_observer_command_target(command)
        assert command.public_safe is True
        assert command.dev_only is True
        assert command.not_authoritative is True


def test_artifact_command_target_comes_from_safe_allowlist(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    safe_paths = set(playback.safe_artifact_links.values())
    palette = build_observer_command_palette(playback)

    for command in palette.commands:
        if command.command_kind == "artifact":
            assert command.target in safe_paths


def test_command_palette_rejects_arbitrary_artifact_path(tmp_path: Path) -> None:
    command = select_observer_command(
        build_observer_command_palette(_playback_with_human_labels(tmp_path)),
        "open-related-replay-viewer",
    )
    assert command is not None
    unsafe_command = command.__class__(
        command_id="open-related-replay-viewer",
        command_kind="artifact",
        label="Open related replay viewer / 打开相关回放页面",
        target="https://example.com/replay.html",
    )

    assert sanitize_observer_command_target(unsafe_command) == ""


def test_command_palette_excludes_production_db_path(tmp_path: Path) -> None:
    command = select_observer_command(
        build_observer_command_palette(_playback_with_human_labels(tmp_path)),
        "open-related-replay-viewer",
    )
    assert command is not None
    unsafe_command = command.__class__(
        command_id="open-db",
        command_kind="artifact",
        label="Open unsafe DB",
        target="data/coc_runner.db",
    )

    assert sanitize_observer_command_target(unsafe_command) == ""


def test_command_palette_preview_does_not_execute_mutation(tmp_path: Path) -> None:
    palette = build_observer_command_palette(_playback_with_human_labels(tmp_path))
    text = render_observer_command_palette_text(palette)

    assert "No command executed / 未执行命令" in text
    assert palette.canonical_state_mutated is False
    assert palette.review_enqueued is False
    assert palette.table_loop_used is False
    assert palette.behavior_memory_updated is False


def test_command_palette_uses_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_provider_body 夜班柜员 raw_model_output"},
        {"summary": "夜班柜员公开证词。"},
    ]
    payload["private_notes"] = "secret_state_refs canonical_progression"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    palette = build_observer_command_palette(playback)
    rendered = json.dumps(palette.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员公开证词" in rendered or "夜班柜员" in rendered
    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered
    assert palette.canonical_state_mutated is False
    assert palette.review_enqueued is False
    assert palette.table_loop_used is False
    assert palette.behavior_memory_updated is False


def test_workspace_preview_exists_for_selected_command(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)

    preview = build_observer_workspace_preview(playback, palette.selected_command)

    assert preview.workspace_preview_present is True
    assert preview.selected_command_id == "search-npc-claim"


def test_workspace_preview_is_preview_only_and_not_executed(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    preview = build_observer_workspace_preview(playback, palette.selected_command)

    assert preview.preview_only is True
    assert preview.command_executed is False
    assert "No command executed / 未执行命令" in render_observer_workspace_preview_text(
        preview
    )


def test_workspace_preview_search_npc_maps_to_search_panel(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "search-npc-claim")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "search"
    assert preview.active_filter_kind == "npc_claim"
    assert preview.selected_search_query == "夜班柜员"


def test_workspace_preview_search_clue_maps_to_search_panel(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "search-clue")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "search"
    assert preview.active_filter_kind == "clue"
    assert preview.selected_search_query == "潮湿脚印"


def test_workspace_preview_jump_command_maps_to_timeline(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "jump-selected-timeline-beat")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "timeline"
    assert preview.selected_timeline_index == 0


def test_workspace_preview_outline_command_maps_to_outline(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "open-outline-group")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "outline"
    assert preview.selected_outline_group_id == "npc-claim"


def test_workspace_preview_replay_viewer_command_maps_to_artifacts(
    tmp_path: Path,
) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "open-related-replay-viewer")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "artifacts"
    assert preview.selected_artifact_id == "replay_viewer_html"


def test_workspace_preview_filter_npc_claims_maps_to_filters(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "filter-npc-claims")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "filters"
    assert preview.active_filter_kind == "npc_claim"


def test_workspace_preview_filter_clues_maps_to_filters(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "filter-clues")

    preview = build_observer_workspace_preview(playback, command)

    assert preview.active_panel == "filters"
    assert preview.active_filter_kind == "clue"


def test_workspace_preview_visible_sections_and_text_present(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    preview = build_observer_workspace_preview(playback, palette.selected_command)
    text = render_observer_workspace_preview_text(preview)

    assert preview.visible_sections
    assert preview.preview_text
    assert "Observer Workspace / 观战工作区" in text
    assert "Workspace Preview / 工作区预览" in text
    assert "Preview Only / 仅预览" in text


def test_workspace_preview_sanitize_rejects_forbidden_state(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "search-npc-claim")
    assert command is not None
    unsafe_command = command.__class__(
        command_id="search-npc-claim",
        command_kind="search",
        label="Search NPC Claims / 搜索 NPC 证词",
        target="raw_provider_body",
    )

    preview = build_observer_workspace_preview(playback, unsafe_command)
    sanitized = sanitize_workspace_preview_state(preview)

    assert sanitized.workspace_preview_present is False
    assert sanitized.command_executed is False


def test_workspace_preview_does_not_mark_arbitrary_path_safe(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "open-related-replay-viewer")
    assert command is not None
    unsafe_command = command.__class__(
        command_id="open-related-replay-viewer",
        command_kind="artifact",
        label="Open related replay viewer / 打开相关回放页面",
        target="https://example.com/replay.html",
    )

    preview = build_observer_workspace_preview(playback, unsafe_command)

    assert preview.workspace_preview_present is False
    assert preview.selected_artifact_id is None
    assert sanitize_observer_command_target(unsafe_command) == ""


def test_workspace_preview_excludes_production_db_path(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    palette = build_observer_command_palette(playback)
    command = select_observer_command(palette, "search-npc-claim")
    assert command is not None
    unsafe_command = command.__class__(
        command_id="search-npc-claim",
        command_kind="search",
        label="Search NPC Claims / 搜索 NPC 证词",
        target="data/coc_runner.db",
    )

    preview = build_observer_workspace_preview(playback, unsafe_command)

    assert preview.workspace_preview_present is False


def test_workspace_preview_uses_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_provider_body 夜班柜员 raw_model_output"},
        {"summary": "夜班柜员公开证词。"},
    ]
    payload["private_notes"] = "secret_state_refs canonical_progression"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    palette = build_observer_command_palette(playback)

    preview = build_observer_workspace_preview(playback, palette.selected_command)
    rendered = json.dumps(preview.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered
    assert preview.review_enqueued is False
    assert preview.table_loop_used is False
    assert preview.behavior_memory_updated is False


def test_workspace_presets_exist(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))

    assert summary.workspace_presets_present is True
    assert summary.preset_count == 5


def test_workspace_preset_ids_are_stable(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))

    assert [preset.preset_id for preset in summary.presets] == [
        "investigation-overview",
        "npc-pressure",
        "clue-board",
        "artifact-review",
        "narration-recap",
    ]


def test_workspace_presets_include_expected_presets(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))
    ids = {preset.preset_id for preset in summary.presets}

    assert "investigation-overview" in ids
    assert "npc-pressure" in ids
    assert "clue-board" in ids
    assert "artifact-review" in ids
    assert "narration-recap" in ids


def test_workspace_presets_have_labels_and_descriptions(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))

    for preset in summary.presets:
        assert preset.label
        assert preset.label_zh
        assert preset.active_panel
        assert preset.description
        assert preset.preview_only is True


def test_workspace_selected_preset_resolves_deterministically(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(
        _playback_with_human_labels(tmp_path),
        selected_preset_id="clue-board",
    )

    assert summary.selected_preset is not None
    assert summary.selected_preset_id == "clue-board"
    assert select_observer_workspace_preset(summary.presets, "clue-board") == (
        summary.selected_preset
    )


def test_workspace_npc_pressure_preset_uses_npc_label(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))
    preset = select_observer_workspace_preset(summary.presets, "npc-pressure")

    assert preset is not None
    assert preset.search_query == "夜班柜员"
    assert preset.filter_kind == "npc_claim"


def test_workspace_clue_board_preset_uses_clue_label(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))
    preset = select_observer_workspace_preset(summary.presets, "clue-board")

    assert preset is not None
    assert preset.search_query == "潮湿脚印"
    assert preset.filter_kind == "clue"


def test_workspace_artifact_review_uses_allowlisted_artifact_id(
    tmp_path: Path,
) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))
    preset = select_observer_workspace_preset(summary.presets, "artifact-review")

    assert preset is not None
    assert preset.selected_artifact_id == "replay_viewer_html"


def test_workspace_selected_preset_preview_maps_to_workspace_state(
    tmp_path: Path,
) -> None:
    summary = build_observer_workspace_presets(
        _playback_with_human_labels(tmp_path),
        selected_preset_id="npc-pressure",
    )

    assert summary.selected_preset_preview is not None
    assert summary.selected_preset_preview.active_panel == "search"
    assert summary.selected_preset_preview.selected_search_query == "夜班柜员"


def test_workspace_preset_preview_does_not_execute_command(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))

    assert summary.selected_preset_preview is not None
    assert summary.selected_preset_preview.preview_only is True
    assert summary.selected_preset_preview.command_executed is False
    assert summary.settings_persisted is False


def test_workspace_preset_sanitize_clears_unsafe_artifact_id() -> None:
    from coc_runner.application.ai_sandbox_gui_observer_playback import (
        ObserverWorkspacePreset,
    )

    preset = ObserverWorkspacePreset(
        preset_id="artifact-review",
        label="Artifact Review / 产物复查",
        label_zh="产物复查",
        active_panel="artifacts",
        selected_artifact_id="data/coc_runner.db",
        description="unsafe",
    )

    sanitized = sanitize_workspace_preset(preset)

    assert sanitized.selected_artifact_id is None


def test_workspace_preset_excludes_production_db_path() -> None:
    from coc_runner.application.ai_sandbox_gui_observer_playback import (
        ObserverWorkspacePreset,
    )

    preset = ObserverWorkspacePreset(
        preset_id="npc-pressure",
        label="NPC Pressure / NPC 压力线",
        label_zh="NPC 压力线",
        active_panel="search",
        search_query="data/coc_runner.db",
        description="unsafe",
    )

    sanitized = sanitize_workspace_preset(preset)

    assert sanitized.preset_id == "invalid-preset"


def test_workspace_presets_use_only_safe_text(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"]["highlighted_npc_claim_moments"] = [
        {"summary": "raw_provider_body 夜班柜员 raw_model_output"},
        {"summary": "夜班柜员公开证词。"},
    ]
    payload["private_notes"] = "secret_state_refs canonical_progression"
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    summary = build_observer_workspace_presets(playback)
    rendered = json.dumps(summary.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered
    assert summary.review_enqueued is False
    assert summary.table_loop_used is False
    assert summary.behavior_memory_updated is False


def test_workspace_presets_render_contains_required_labels(tmp_path: Path) -> None:
    summary = build_observer_workspace_presets(_playback_with_human_labels(tmp_path))
    text = render_observer_workspace_presets_text(summary)

    assert "Workspace Presets / 工作区预设" in text
    assert "Recommended Presets / 推荐预设" in text
    assert "Preset ID / 预设 ID" in text
    assert "Preset Label / 预设名称" in text
    assert "Preset Preview / 预设预览" in text
    assert "Investigation Overview / 调查总览" in text
    assert "NPC Pressure / NPC 压力线" in text
    assert "Clue Board / 线索板" in text
    assert "Artifact Review / 产物复查" in text
    assert "Narration Recap / 叙事回顾" in text
    assert "No preset applied / 未应用预设" in text


def test_observer_dashboard_summary_exists(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))

    assert dashboard.observer_dashboard_present is True
    assert dashboard.dashboard_summary_label == "Observer Dashboard / 观战仪表盘"
    assert dashboard.selected_preset_id == "npc-pressure"
    assert dashboard.selected_command_id == "search-npc-claim"
    assert dashboard.active_panel == "search"
    assert dashboard.selected_timeline_index is not None
    assert dashboard.selected_search_query == "夜班柜员"
    assert dashboard.selected_search_result_id
    assert dashboard.selected_outline_group_id == "npc-claim"
    assert dashboard.related_artifact_count > 0
    assert dashboard.available_command_count >= 8
    assert dashboard.outline_group_count >= 1
    assert dashboard.visible_sections
    assert dashboard.safety_banner == (
        "Preview Only / 仅预览; No command executed / 未执行命令"
    )


def test_observer_dashboard_is_preview_only_and_safe(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    payload = dashboard.as_payload()

    assert payload["preview_only"] is True
    assert payload["command_executed"] is False
    assert payload["settings_persisted"] is False
    assert payload["safe_dashboard_targets"] is True
    assert payload["public_safe"] is True
    assert payload["dev_only"] is True
    assert payload["not_authoritative"] is True
    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["db_written"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_observer_dashboard_clue_board_uses_clue_search(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(
        _playback_with_human_labels(tmp_path),
        selected_preset_id="clue-board",
    )

    assert dashboard.selected_preset_id == "clue-board"
    assert dashboard.selected_command_id == "search-clue"
    assert dashboard.active_panel == "search"
    assert dashboard.selected_search_query == "潮湿脚印"
    assert dashboard.selected_search_result_id


def test_observer_dashboard_artifact_review_uses_allowlisted_artifact(
    tmp_path: Path,
) -> None:
    dashboard = build_observer_dashboard_summary(
        _playback_with_human_labels(tmp_path),
        selected_preset_id="artifact-review",
    )

    assert dashboard.selected_preset_id == "artifact-review"
    assert dashboard.selected_command_id == "open-related-replay-viewer"
    assert dashboard.active_panel == "artifacts"
    assert dashboard.related_artifact_count > 0
    assert dashboard.safe_dashboard_targets is True
    assert any(
        "Replay Viewer / 回放页面" in label
        for label in dashboard.related_artifact_labels
    )


def test_observer_dashboard_render_contains_required_labels(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    text = render_observer_dashboard_summary_text(dashboard)

    assert "Observer Dashboard / 观战仪表盘" in text
    assert "Dashboard Summary / 仪表盘摘要" in text
    assert "Current Preset / 当前预设" in text
    assert "Current Command / 当前命令" in text
    assert "Active Panel / 当前面板" in text
    assert "Selected Timeline Beat / 当前时间线节拍" in text
    assert "Selected Search / 当前搜索" in text
    assert "Selected Outline Group / 当前目录分组" in text
    assert "Related Artifacts / 相关产物" in text
    assert "Available Commands / 可用命令" in text
    assert "Session Outline / 跑团章节目录" in text
    assert "Safety Banner / 安全边界提示" in text
    assert "Preview Only / 仅预览" in text
    assert "No command executed / 未执行命令" in text
    assert "夜班柜员" in text
    assert "潮湿脚印" in text
    assert "data/coc_runner.db" not in text


def test_observer_dashboard_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_observer_dashboard_smoke_summary(_playback_with_human_labels(tmp_path))

    assert smoke["success"] is True
    assert smoke["observer_dashboard_present"] is True
    assert smoke["selected_search_query_present"] is True
    assert smoke["selected_search_result_present"] is True
    assert smoke["selected_timeline_index_present"] is True
    assert smoke["selected_outline_group_present"] is True
    assert smoke["visible_sections_present"] is True
    assert smoke["safety_banner_present"] is True
    assert smoke["npc_label_hit"] is True
    assert smoke["clue_label_hit"] is True
    assert smoke["preview_only"] is True
    assert smoke["command_executed"] is False
    assert smoke["settings_persisted"] is False
    assert smoke["safe_dashboard_targets"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_dashboard_compact_view_exists(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)

    assert compact.dashboard_compact_view_present is True
    assert compact.layout_kind == "compact_observer_dashboard"
    assert compact.status_strip is not None
    assert compact.cards
    assert compact.card_count == 7
    assert compact.quick_command_count == 3
    assert compact.related_artifact_count > 0
    assert compact.outline_group_count > 0


def test_dashboard_compact_status_strip_is_preview_only(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)

    assert compact.status_strip is not None
    assert "Preview Only / 仅预览" in compact.status_strip.items
    assert "No command executed / 未执行命令" in compact.status_strip.items
    assert "public_safe=true" in compact.status_strip.items
    assert compact.preview_only is True
    assert compact.command_executed is False
    assert compact.settings_persisted is False


def test_dashboard_compact_cards_have_stable_order(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)

    assert [card.card_id for card in compact.cards] == [
        "current-preset",
        "active-panel",
        "selected-item",
        "quick-commands",
        "related-artifacts",
        "outline-minimap",
        "safety-banner",
    ]
    assert [card.label for card in compact.cards] == [
        "Preset Card / 预设卡片",
        "Active Panel Card / 当前面板卡片",
        "Selected Item Card / 当前项目卡片",
        "Quick Commands / 快捷命令",
        "Related Artifacts Card / 相关产物卡片",
        "Outline Mini-map / 目录小地图",
        "Safety Banner Card / 安全边界卡片",
    ]


def test_dashboard_compact_view_contains_public_context(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)
    rendered = json.dumps(compact.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员" in rendered
    assert "潮湿脚印" in rendered
    assert "Replay Viewer / 回放页面" in rendered
    assert "data/coc_runner.db" not in rendered


def test_dashboard_compact_view_is_safe_and_non_mutating(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)
    payload = compact.as_payload()

    assert payload["preview_only"] is True
    assert payload["command_executed"] is False
    assert payload["settings_persisted"] is False
    assert payload["safe_compact_view_targets"] is True
    assert payload["public_safe"] is True
    assert payload["dev_only"] is True
    assert payload["not_authoritative"] is True
    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["db_written"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_dashboard_compact_render_contains_required_labels(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)
    text = render_observer_dashboard_compact_view_text(compact)

    assert "Dashboard Compact View / 仪表盘紧凑视图" in text
    assert "Status Strip / 状态条" in text
    assert "Preset Card / 预设卡片" in text
    assert "Active Panel Card / 当前面板卡片" in text
    assert "Selected Item Card / 当前项目卡片" in text
    assert "Quick Commands / 快捷命令" in text
    assert "Related Artifacts Card / 相关产物卡片" in text
    assert "Outline Mini-map / 目录小地图" in text
    assert "Safety Banner Card / 安全边界卡片" in text
    assert "Preview Only / 仅预览" in text
    assert "No command executed / 未执行命令" in text
    assert "夜班柜员" in text
    assert "潮湿脚印" in text
    assert "Replay Viewer / 回放页面" in text
    assert "raw_provider_body" not in text


def test_dashboard_compact_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_dashboard_compact_view_smoke_summary(
        _playback_with_human_labels(tmp_path)
    )

    assert smoke["success"] is True
    assert smoke["dashboard_compact_view_present"] is True
    assert smoke["layout_kind"] == "compact_observer_dashboard"
    assert smoke["status_strip_present"] is True
    assert smoke["cards_present"] is True
    assert smoke["card_count"] == 7
    assert smoke["preset_card_present"] is True
    assert smoke["active_panel_card_present"] is True
    assert smoke["selected_item_card_present"] is True
    assert smoke["quick_commands_card_present"] is True
    assert smoke["related_artifacts_card_present"] is True
    assert smoke["outline_minimap_card_present"] is True
    assert smoke["safety_banner_card_present"] is True
    assert smoke["quick_command_count"] == 3
    assert smoke["related_artifact_count"] > 0
    assert smoke["outline_group_count"] > 0
    assert smoke["npc_label_hit"] is True
    assert smoke["clue_label_hit"] is True
    assert smoke["replay_viewer_present"] is True
    assert smoke["preview_only"] is True
    assert smoke["command_executed"] is False
    assert smoke["settings_persisted"] is False
    assert smoke["safe_compact_view_targets"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_dashboard_compact_markdown_section_renders(tmp_path: Path) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)
    markdown = render_observer_dashboard_compact_markdown(compact)

    assert "Observer Dashboard / 观战仪表盘" in markdown
    assert "Dashboard Compact View / 仪表盘紧凑视图" in markdown
    assert "Status Strip / 状态条" in markdown
    assert "Current Preset / 当前预设" in markdown
    assert "Active Panel / 当前面板" in markdown
    assert "Selected Item / 当前项目" in markdown
    assert "Quick Commands / 快捷命令" in markdown
    assert "Related Artifacts / 相关产物" in markdown
    assert "Outline Mini-map / 目录小地图" in markdown
    assert "Safety Banner / 安全边界提示" in markdown
    assert "Preview Only / 仅预览" in markdown
    assert "No command executed / 未执行命令" in markdown
    assert "夜班柜员" in markdown
    assert "潮湿脚印" in markdown
    assert "Replay Viewer / 回放页面" in markdown


def test_dashboard_compact_html_section_renders_and_escapes(
    tmp_path: Path,
) -> None:
    dashboard = build_observer_dashboard_summary(_playback_with_human_labels(tmp_path))
    compact = build_observer_dashboard_compact_view(dashboard)
    html = render_observer_dashboard_compact_html(compact)

    assert "Observer Dashboard / 观战仪表盘" in html
    assert "Dashboard Compact View / 仪表盘紧凑视图" in html
    assert "Status Strip / 状态条" in html
    assert "Preset Card / 预设卡片" in html
    assert "Active Panel Card / 当前面板卡片" in html
    assert "Selected Item Card / 当前项目卡片" in html
    assert "Quick Commands / 快捷命令" in html
    assert "Related Artifacts Card / 相关产物卡片" in html
    assert "Outline Mini-map / 目录小地图" in html
    assert "Safety Banner / 安全边界提示" in html
    assert "Preview Only / 仅预览" in html
    assert "No command executed / 未执行命令" in html
    assert "夜班柜员" in html
    assert "潮湿脚印" in html
    assert "Replay Viewer / 回放页面" in html
    assert "data/coc_runner.db" not in html


def test_dashboard_compact_html_escapes_unsafe_markup() -> None:
    compact = ObserverDashboardCompactView(
        dashboard_compact_view_present=True,
        status_strip=ObserverDashboardCompactStatusStrip(
            items=("Preview Only / 仅预览", "<script>alert(1)</script>")
        ),
        cards=(
            ObserverDashboardCompactCard(
                card_id="escape-probe",
                card_kind="probe",
                label="Selected Item Card / 当前项目卡片",
                title="<b>unsafe</b>",
                summary="<script>alert(1)</script>",
            ),
        ),
        card_count=1,
    )

    html = render_observer_dashboard_compact_html(compact)

    assert "<script" not in html.casefold()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;unsafe&lt;/b&gt;" in html


def test_dashboard_section_builders_use_safe_compact_view(tmp_path: Path) -> None:
    playback = _playback_with_human_labels(tmp_path)
    markdown = build_observer_dashboard_markdown_section(playback)
    html = build_observer_dashboard_html_section(playback)

    assert "Observer Dashboard / 观战仪表盘" in markdown
    assert "Observer Dashboard / 观战仪表盘" in html
    assert "raw_provider_body" not in markdown
    assert "raw_provider_body" not in html
    assert "private_notes" not in markdown
    assert "private_notes" not in html
    assert "secret_state_refs" not in markdown
    assert "secret_state_refs" not in html
    assert "canonical_progression" not in markdown
    assert "canonical_progression" not in html


def test_dashboard_html_section_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_observer_dashboard_html_section_smoke_summary(
        _playback_with_human_labels(tmp_path)
    )

    assert smoke["success"] is True
    assert smoke["dashboard_html_section_present"] is True
    assert smoke["dashboard_markdown_section_present"] is True
    assert smoke["observer_dashboard_label_present"] is True
    assert smoke["compact_view_label_present"] is True
    assert smoke["status_strip_present"] is True
    assert smoke["preset_card_present"] is True
    assert smoke["active_panel_card_present"] is True
    assert smoke["selected_item_card_present"] is True
    assert smoke["quick_commands_present"] is True
    assert smoke["related_artifacts_present"] is True
    assert smoke["outline_minimap_present"] is True
    assert smoke["safety_banner_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["npc_label_hit"] is True
    assert smoke["clue_label_hit"] is True
    assert smoke["replay_viewer_present"] is True
    assert smoke["preview_only"] is True
    assert smoke["command_executed"] is False
    assert smoke["settings_persisted"] is False
    assert smoke["safe_render_targets"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_artifact_landing_index_exists(tmp_path: Path) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))

    assert index.artifact_index_present is True
    assert index.recommended_artifact_id == "replay_viewer_html"
    assert index.recommended_label == "Replay Viewer / 回放页面"
    assert index.artifact_count > 0
    assert index.artifact_kind_counts
    assert index.public_safe is True
    assert index.dev_only is True
    assert index.not_authoritative is True


def test_observer_artifact_landing_index_entries_are_deterministic(
    tmp_path: Path,
) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))
    ids = [artifact.artifact_id for artifact in index.artifacts]

    assert ids[:3] == ["replay_viewer_html", "html_report", "preview_md"]
    assert "gameplay_eval_json" in ids
    assert "gameplay_eval_md" in ids
    assert "launcher_status_json" in ids
    assert "launcher_status_md" in ids
    assert "variant_run_json" in ids
    assert "output_folder" in ids
    assert "observer_dashboard_html" in ids
    assert "observer_handoff_html" in ids
    assert "observer_artifact_index_html" in ids
    assert "observer_bundle_manifest_html" in ids
    assert [artifact.open_priority for artifact in index.artifacts] == list(
        range(1, len(index.artifacts) + 1)
    )


def test_observer_artifact_landing_index_has_kind_counts(tmp_path: Path) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))

    assert index.artifact_kind_counts["html"] >= 2
    assert index.artifact_kind_counts["markdown"] >= 3
    assert index.artifact_kind_counts["json"] >= 3
    assert index.artifact_kind_counts["folder"] >= 1


def test_observer_artifact_landing_index_recommendation_falls_back(
    tmp_path: Path,
) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))

    assert select_recommended_observer_artifact(index) == index.artifacts[0]


def test_observer_artifact_landing_index_uses_only_safe_paths(
    tmp_path: Path,
) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))
    rendered = json.dumps(index.as_payload(), ensure_ascii=False, sort_keys=True)

    assert all(artifact.safe_to_open for artifact in index.artifacts)
    assert "data/coc_runner.db" not in rendered
    assert '"raw_provider_body":' not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered


def test_observer_artifact_index_markdown_and_html_render(
    tmp_path: Path,
) -> None:
    index = build_observer_artifact_landing_index(_playback_with_human_labels(tmp_path))
    markdown = render_observer_artifact_index_markdown(index)
    html = render_observer_artifact_index_html(index)

    for text in (markdown, html):
        assert "Observer Artifact Index / 观战产物索引" in text
        assert "Open First / 优先打开" in text
        assert "Recommended Artifact / 推荐产物" in text
        assert "Replay Viewer / 回放页面" in text
        assert "Dashboard Report / 仪表盘报告" in text
        assert "Preview Markdown / 预览 Markdown" in text
        assert "Gameplay Eval / 跑团评估" in text
        assert "Launcher Status / 启动器状态" in text
        assert "Run JSON / 运行 JSON" in text
        assert "Output Folder / 输出目录" in text
        assert "Artifact Count / 产物数量" in text
        assert "Safe Local Artifact / 安全本地产物" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_artifact_index_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_observer_artifact_index_smoke_summary(
        _playback_with_human_labels(tmp_path)
    )

    assert smoke["success"] is True
    assert smoke["artifact_index_present"] is True
    assert smoke["recommended_artifact_present"] is True
    assert smoke["recommended_artifact_id"] == "replay_viewer_html"
    assert smoke["replay_viewer_present"] is True
    assert smoke["dashboard_report_present"] is True
    assert smoke["preview_markdown_present"] is True
    assert smoke["gameplay_eval_present"] is True
    assert smoke["launcher_status_present"] is True
    assert smoke["run_json_present"] is True
    assert smoke["output_folder_present"] is True
    assert smoke["artifact_count"] > 0
    assert smoke["artifact_kind_counts"]
    assert smoke["open_priorities_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["safe_to_open_count"] == smoke["artifact_count"]
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_run_bundle_manifest_exists(tmp_path: Path) -> None:
    manifest = build_observer_run_bundle_manifest(_playback_with_human_labels(tmp_path))

    assert manifest.run_bundle_manifest_present is True
    assert manifest.bundle_id == "observer-run-bundle-fog-hotel"
    assert manifest.recommended_artifact_id == "replay_viewer_html"
    assert manifest.run_folder
    assert manifest.included_artifact_count == len(manifest.artifacts)
    assert manifest.public_safe is True
    assert manifest.dev_only is True
    assert manifest.not_authoritative is True


def test_observer_run_bundle_manifest_classifies_artifacts(
    tmp_path: Path,
) -> None:
    manifest = build_observer_run_bundle_manifest(_playback_with_human_labels(tmp_path))

    assert manifest.required_artifact_ids == (
        "replay_viewer_html",
        "html_report",
        "preview_md",
    )
    assert "gameplay_eval_json" in manifest.optional_artifact_ids
    assert "gameplay_eval_md" in manifest.optional_artifact_ids
    assert "launcher_status_json" in manifest.optional_artifact_ids
    assert "launcher_status_md" in manifest.optional_artifact_ids
    assert "variant_run_json" in manifest.optional_artifact_ids
    assert "output_folder" in manifest.optional_artifact_ids
    assert manifest.missing_artifact_ids == ()
    assert manifest.artifact_kind_counts["html"] >= 2
    assert manifest.artifact_kind_counts["markdown"] >= 3
    assert manifest.artifact_kind_counts["json"] >= 3
    assert manifest.artifact_kind_counts["folder"] >= 1


def test_observer_run_bundle_manifest_recommended_target(
    tmp_path: Path,
) -> None:
    manifest = build_observer_run_bundle_manifest(_playback_with_human_labels(tmp_path))
    target = select_observer_bundle_recommended_target(manifest)

    assert target is not None
    assert target.artifact_id == "replay_viewer_html"
    assert target.safe_to_open is True


def test_observer_run_bundle_manifest_is_safe_local_only(
    tmp_path: Path,
) -> None:
    manifest = build_observer_run_bundle_manifest(_playback_with_human_labels(tmp_path))
    rendered = json.dumps(manifest.as_payload(), ensure_ascii=False, sort_keys=True)

    assert all(artifact.safe_to_open for artifact in manifest.artifacts)
    assert manifest.files_copied is False
    assert manifest.archive_created is False
    assert manifest.upload_attempted is False
    assert manifest.settings_persisted is False
    assert "data/coc_runner.db" not in rendered
    assert '"raw_provider_body":' not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered


def test_observer_run_bundle_manifest_markdown_and_html_render(
    tmp_path: Path,
) -> None:
    manifest = build_observer_run_bundle_manifest(_playback_with_human_labels(tmp_path))
    markdown = render_observer_bundle_manifest_markdown(manifest)
    html = render_observer_bundle_manifest_html(manifest)

    for text in (markdown, html):
        assert "Observer Run Bundle / 观战运行包" in text
        assert "Bundle Manifest / 运行包清单" in text
        assert "Bundle ID / 运行包 ID" in text
        assert "Included Artifacts / 包含产物" in text
        assert "Required Artifacts / 必需产物" in text
        assert "Optional Artifacts / 可选产物" in text
        assert "Missing Artifacts / 缺失产物" in text
        assert "Recommended Open Target / 推荐打开目标" in text
        assert "Run Folder / 运行目录" in text
        assert "Safe Local Bundle / 安全本地运行包" in text
        assert "No files copied / 未复制文件" in text
        assert "No archive created / 未创建压缩包" in text
        assert "Replay Viewer / 回放页面" in text
        assert "HTML Report / HTML 报告" in text
        assert "Preview Markdown / 预览 Markdown" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_run_bundle_manifest_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_observer_run_bundle_manifest_smoke_summary(
        _playback_with_human_labels(tmp_path)
    )

    assert smoke["success"] is True
    assert smoke["run_bundle_manifest_present"] is True
    assert smoke["bundle_id_present"] is True
    assert smoke["recommended_artifact_present"] is True
    assert smoke["recommended_artifact_id"] == "replay_viewer_html"
    assert smoke["run_folder_present"] is True
    assert smoke["included_artifact_count"] > 0
    assert smoke["required_artifacts_present"] is True
    assert smoke["optional_artifacts_present"] is True
    assert smoke["missing_artifacts_present"] is True
    assert smoke["missing_artifact_ids"] == []
    assert smoke["artifact_kind_counts"]
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_start_here_page_exists(tmp_path: Path) -> None:
    page = build_observer_start_here_page(_playback_with_human_labels(tmp_path))

    assert page.observer_start_here_present is True
    assert page.recommended_artifact_id == "replay_viewer_html"
    assert page.recommended_label == "Replay Viewer / 回放页面"
    assert page.recommended_path
    assert "Open First / 优先打开" in page.start_here_sections
    assert "What This Bundle Contains / 这个运行包包含什么" in page.start_here_sections
    assert page.artifact_index_summary_present is True
    assert page.bundle_manifest_summary_present is True
    assert page.required_artifact_count == 3
    assert page.optional_artifact_count >= 1
    assert page.included_artifact_count > 0


def test_observer_start_here_page_is_preview_only_and_safe(
    tmp_path: Path,
) -> None:
    page = build_observer_start_here_page(_playback_with_human_labels(tmp_path))
    rendered = json.dumps(page.as_payload(), ensure_ascii=False, sort_keys=True)

    assert page.preview_only is True
    assert page.command_executed is False
    assert page.files_copied is False
    assert page.archive_created is False
    assert page.upload_attempted is False
    assert page.settings_persisted is False
    assert page.public_safe is True
    assert page.dev_only is True
    assert page.not_authoritative is True
    assert "data/coc_runner.db" not in rendered
    assert '"raw_provider_body":' not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered


def test_observer_start_here_markdown_and_html_render(tmp_path: Path) -> None:
    page = build_observer_start_here_page(_playback_with_human_labels(tmp_path))
    markdown = render_observer_start_here_markdown(page)
    html = render_observer_start_here_html(page)

    for text in (markdown, html):
        assert "Observer Start Here / 观战入口页" in text
        assert "Start Here / 从这里开始" in text
        assert "Open First / 优先打开" in text
        assert "Recommended First Step / 推荐第一步" in text
        assert "Replay Viewer / 回放页面" in text
        assert "What This Bundle Contains / 这个运行包包含什么" in text
        assert "Required Artifacts / 必需产物" in text
        assert "Optional Artifacts / 可选产物" in text
        assert "Safe Local Artifacts / 安全本地产物" in text
        assert "Preview Only / 仅预览" in text
        assert "No command executed / 未执行命令" in text
        assert "No files copied / 未复制文件" in text
        assert "No archive created / 未创建压缩包" in text
        assert "No upload attempted / 未尝试上传" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_start_here_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    smoke = build_observer_start_here_smoke_summary(
        _playback_with_human_labels(tmp_path)
    )

    assert smoke["success"] is True
    assert smoke["observer_start_here_present"] is True
    assert smoke["recommended_first_step_present"] is True
    assert smoke["recommended_artifact_id"] == "replay_viewer_html"
    assert smoke["artifact_index_summary_present"] is True
    assert smoke["bundle_manifest_summary_present"] is True
    assert smoke["required_artifacts_present"] is True
    assert smoke["optional_artifacts_present"] is True
    assert smoke["safe_local_artifacts_banner_present"] is True
    assert smoke["preview_only"] is True
    assert smoke["command_executed"] is False
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_start_here_artifact_links_are_known_safe_artifacts(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    links = build_observer_start_here_artifact_links(playback)

    assert "start_here_html" in links
    assert "start_here_md" in links
    assert links["start_here_html"].endswith("observer-start-here-preview.html")
    assert links["start_here_md"].endswith("observer-start-here-preview.md")
    assert "data/coc_runner.db" not in json.dumps(links, sort_keys=True)


def test_start_here_entrypoint_in_artifact_index_and_bundle(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    artifact_index = build_observer_artifact_landing_index(playback)
    bundle_manifest = build_observer_run_bundle_manifest(playback)
    entrypoint = select_observer_entrypoint_artifact(artifact_index)
    recommended = select_recommended_observer_artifact(artifact_index)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}

    assert entrypoint is not None
    assert entrypoint.artifact_id == "start_here_html"
    assert recommended is not None
    assert recommended.artifact_id == "replay_viewer_html"
    assert "start_here_html" in artifact_ids
    assert "start_here_md" in artifact_ids
    assert "start_here_html" in bundle_ids
    assert "start_here_md" in bundle_ids
    assert bundle_manifest.included_artifact_count == len(bundle_manifest.artifacts)
    assert bundle_manifest.artifact_kind_counts["html"] >= 3
    assert bundle_manifest.artifact_kind_counts["markdown"] >= 4


def test_start_here_entrypoint_in_related_artifacts(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    related = build_related_artifacts_for_timeline_selection(playback, 0)
    related_ids = {artifact.artifact_id for artifact in related.artifact_links}

    assert "start_here_html" in related_ids
    assert "start_here_md" in related_ids
    assert related.artifact_kind_counts["html"] >= 3
    assert related.artifact_kind_counts["markdown"] >= 4
    assert related.public_safe is True
    assert related.dev_only is True
    assert related.not_authoritative is True


def test_start_here_entrypoint_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_start_here_entrypoint_smoke_summary(playback)

    assert smoke["success"] is True
    assert smoke["start_here_entrypoint_present"] is True
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["start_here_html_present"] is True
    assert smoke["start_here_md_present"] is True
    assert smoke["artifact_index_includes_start_here"] is True
    assert smoke["bundle_manifest_includes_start_here"] is True
    assert smoke["related_artifacts_include_start_here"] is True
    assert smoke["safe_to_open_count"] >= 11
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_handoff_summary_exists(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    handoff = build_observer_handoff_summary(playback)

    assert handoff.observer_handoff_present is True
    assert handoff.entrypoint_artifact_id == "start_here_html"
    assert handoff.recommended_viewer_artifact_id == "replay_viewer_html"
    assert handoff.open_first_label == "Observer Start Here / 观战入口页"
    assert handoff.included_artifact_count >= 11
    assert handoff.artifact_kind_counts["html"] >= 3
    assert handoff.artifact_kind_counts["markdown"] >= 4
    assert handoff.start_here_entrypoint_present is True
    assert handoff.artifact_index_summary_present is True
    assert handoff.bundle_manifest_summary_present is True
    assert handoff.dashboard_summary_present is True
    assert "Safe Local Artifacts / 安全本地产物" in handoff.safety_summary


def test_observer_handoff_summary_is_safe_local_only(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    handoff = build_observer_handoff_summary(playback)
    rendered = json.dumps(handoff.as_payload(), ensure_ascii=False, sort_keys=True)

    assert handoff.files_copied is False
    assert handoff.archive_created is False
    assert handoff.upload_attempted is False
    assert handoff.email_sent is False
    assert handoff.command_executed is False
    assert handoff.settings_persisted is False
    assert handoff.public_safe is True
    assert handoff.dev_only is True
    assert handoff.not_authoritative is True
    assert handoff.raw_provider_body_persisted is False
    assert handoff.production_db_touched is False
    assert handoff.canonical_state_mutated is False
    assert handoff.review_enqueued is False
    assert handoff.table_loop_used is False
    assert handoff.behavior_memory_updated is False
    assert "data/coc_runner.db" not in rendered
    assert '"raw_provider_body":' not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered


def test_observer_handoff_markdown_and_html_render(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    handoff = build_observer_handoff_summary(playback)
    markdown = render_observer_handoff_markdown(handoff)
    html = render_observer_handoff_html(handoff)

    for text in (markdown, html):
        assert "Observer Handoff Summary / 观战交接摘要" in text
        assert "Open First / 优先打开" in text
        assert "Entrypoint Artifact / 入口产物" in text
        assert "Recommended Viewer / 推荐回放页面" in text
        assert "Observer Start Here / 观战入口页" in text
        assert "Replay Viewer / 回放页面" in text
        assert "Artifact Index / 产物索引" in text
        assert "Run Bundle Manifest / 运行包清单" in text
        assert "Observer Dashboard / 观战仪表盘" in text
        assert "Safe Local Artifacts / 安全本地产物" in text
        assert "No command executed / 未执行命令" in text
        assert "No files copied / 未复制文件" in text
        assert "No archive created / 未创建压缩包" in text
        assert "No upload attempted / 未尝试上传" in text
        assert "No email sent / 未发送邮件" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_handoff_summary_smoke_contains_status_fields(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_handoff_summary_smoke_summary(playback)

    assert smoke["success"] is True
    assert smoke["observer_handoff_present"] is True
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["open_first_label"] == "Observer Start Here / 观战入口页"
    assert smoke["run_summary_present"] is True
    assert smoke["included_artifact_count"] >= 11
    assert smoke["artifact_kind_counts"]["html"] >= 3
    assert smoke["artifact_kind_counts"]["markdown"] >= 4
    assert smoke["start_here_entrypoint_present"] is True
    assert smoke["artifact_index_summary_present"] is True
    assert smoke["bundle_manifest_summary_present"] is True
    assert smoke["dashboard_summary_present"] is True
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_run_readme_exists(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    readme = build_observer_run_readme(playback)

    assert readme.observer_run_readme_present is True
    assert readme.title == "Observer Run README / 观战运行说明"
    assert readme.open_first_artifact_id == "start_here_html"
    assert readme.recommended_viewer_artifact_id == "replay_viewer_html"
    assert "What this is / 这是什么" in readme.sections
    assert "Open first / 优先打开" in readme.sections
    assert "How to navigate / 如何浏览" in readme.sections
    assert "Artifact guide / 产物说明" in readme.sections
    assert "Safety notes / 安全说明" in readme.sections
    assert readme.artifact_count >= 11
    assert readme.artifact_kind_counts["html"] >= 3
    assert readme.artifact_kind_counts["markdown"] >= 4
    assert readme.artifact_guide


def test_observer_run_readme_is_local_preview_only(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    readme = build_observer_run_readme(playback)
    rendered = json.dumps(readme.as_payload(), ensure_ascii=False, sort_keys=True)

    assert readme.local_only is True
    assert readme.preview_only is True
    assert readme.files_copied is False
    assert readme.archive_created is False
    assert readme.upload_attempted is False
    assert readme.email_sent is False
    assert readme.command_executed is False
    assert readme.settings_persisted is False
    assert readme.public_safe is True
    assert readme.dev_only is True
    assert readme.not_authoritative is True
    assert readme.raw_provider_body_persisted is False
    assert readme.production_db_touched is False
    assert readme.canonical_state_mutated is False
    assert readme.review_enqueued is False
    assert readme.table_loop_used is False
    assert readme.behavior_memory_updated is False
    assert "data/coc_runner.db" not in rendered
    assert '"raw_provider_body":' not in rendered
    assert "raw_model_output" not in rendered
    assert "private_notes" not in rendered
    assert "secret_state_refs" not in rendered
    assert "canonical_progression" not in rendered


def test_observer_run_readme_markdown_and_html_render(tmp_path: Path) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    readme = build_observer_run_readme(playback)
    markdown = render_observer_run_readme_markdown(readme)
    html = render_observer_run_readme_html(readme)

    for text in (markdown, html):
        assert "Observer Run README / 观战运行说明" in text
        assert "What this is / 这是什么" in text
        assert "Open first / 优先打开" in text
        assert "How to navigate / 如何浏览" in text
        assert "Artifact guide / 产物说明" in text
        assert "Safety notes / 安全说明" in text
        assert "Observer Start Here / 观战入口页" in text
        assert "Replay Viewer / 回放页面" in text
        assert "Observer Dashboard / 观战仪表盘" in text
        assert "Bundle Manifest / 运行包清单" in text
        assert "Observer Handoff Summary / 观战交接摘要" in text
        assert "Local only / 仅本地" in text
        assert "Preview only / 仅预览" in text
        assert "No command executed / 未执行命令" in text
        assert "No files copied / 未复制文件" in text
        assert "No archive created / 未创建压缩包" in text
        assert "No upload attempted / 未尝试上传" in text
        assert "No email sent / 未发送邮件" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_run_readme_smoke_contains_status_fields(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_start_here(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_run_readme_smoke_summary(playback)

    assert smoke["success"] is True
    assert smoke["observer_run_readme_present"] is True
    assert smoke["title_present"] is True
    assert smoke["open_first_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["sections_present"] is True
    assert smoke["artifact_count"] >= 11
    assert smoke["artifact_kind_counts"]["html"] >= 3
    assert smoke["artifact_kind_counts"]["markdown"] >= 4
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["local_only"] is True
    assert smoke["preview_only"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_readme_artifact_links_are_known_safe_artifacts(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    links = build_observer_readme_artifact_links(playback)

    assert "observer_readme_html" in links
    assert "observer_readme_md" in links
    assert links["observer_readme_html"].endswith("observer-run-readme-preview.html")
    assert links["observer_readme_md"].endswith("observer-run-readme-preview.md")
    assert "data/coc_runner.db" not in json.dumps(links, sort_keys=True)


def test_readme_artifacts_are_in_artifact_index_and_bundle(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    artifact_index = build_observer_artifact_landing_index(playback)
    bundle_manifest = build_observer_run_bundle_manifest(playback)
    artifact_ids = {artifact.artifact_id for artifact in artifact_index.artifacts}
    bundle_ids = {artifact.artifact_id for artifact in bundle_manifest.artifacts}

    assert "observer_readme_html" in artifact_ids
    assert "observer_readme_md" in artifact_ids
    assert "observer_readme_html" in bundle_ids
    assert "observer_readme_md" in bundle_ids
    assert bundle_manifest.recommended_artifact_id == "replay_viewer_html"
    assert bundle_manifest.artifact_kind_counts["html"] >= 4
    assert bundle_manifest.artifact_kind_counts["markdown"] >= 5


def test_readme_artifacts_are_in_related_artifacts(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    related = build_related_artifacts_for_timeline_selection(playback, 0)
    related_ids = {artifact.artifact_id for artifact in related.artifact_links}

    assert "observer_readme_html" in related_ids
    assert "observer_readme_md" in related_ids
    assert related.artifact_kind_counts["html"] >= 4
    assert related.artifact_kind_counts["markdown"] >= 5
    assert related.public_safe is True
    assert related.dev_only is True
    assert related.not_authoritative is True


def test_handoff_and_start_here_include_readme_labels(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    handoff = build_observer_handoff_summary(playback)
    start_here = build_observer_start_here_page(playback)
    handoff_text = render_observer_handoff_markdown(handoff)
    start_here_text = render_observer_start_here_markdown(start_here)

    for text in (handoff_text, start_here_text):
        assert "Observer Run README / 观战运行说明" in text
        assert "README HTML / README HTML" in text
        assert "README Markdown / README Markdown" in text
        assert "Guide Artifact / 说明产物" in text
        assert "Observer Guide / 观战说明" in text
        assert "data/coc_runner.db" not in text


def test_readme_entrypoint_smoke_summary_contains_status_fields(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_readme_entrypoint_smoke_summary(playback)

    assert smoke["success"] is True
    assert smoke["observer_readme_entrypoint_present"] is True
    assert smoke["observer_readme_html_present"] is True
    assert smoke["observer_readme_md_present"] is True
    assert smoke["guide_artifact_id"] == "observer_readme_html"
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["artifact_index_includes_readme"] is True
    assert smoke["bundle_manifest_includes_readme"] is True
    assert smoke["related_artifacts_include_readme"] is True
    assert smoke["handoff_summary_includes_readme"] is True
    assert smoke["start_here_includes_readme"] is True
    assert smoke["safe_to_open_count"] >= 13
    assert smoke["artifact_kind_counts"]["html"] >= 4
    assert smoke["artifact_kind_counts"]["markdown"] >= 5
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False


def test_observer_artifact_toc_groups_safe_artifacts(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    artifact_index = build_observer_artifact_landing_index(playback)
    bundle_manifest = build_observer_run_bundle_manifest(playback)
    toc = build_observer_artifact_toc(playback)
    groups = {group.group_id: group for group in toc.toc_groups}
    classified = classify_observer_artifact_toc_groups(
        artifact_index,
        bundle_manifest,
    )

    assert toc.observer_artifact_toc_present is True
    assert toc.toc_group_count == 7
    assert tuple(group.group_id for group in classified) == tuple(groups)
    assert groups["entry-points"].artifact_ids == (
        "start_here_html",
        "observer_readme_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_quick_find_html",
        "artifact_quick_find_md",
        "artifact_navigator_html",
        "artifact_navigator_md",
        "artifact_breadcrumbs_html",
        "artifact_breadcrumbs_md",
        "artifact_guided_tour_html",
        "artifact_guided_tour_md",
        "artifact_home_html",
        "artifact_home_md",
    )
    assert "replay_viewer_html" in groups["viewers"].artifact_ids
    assert "html_report" in groups["viewers"].artifact_ids
    assert "observer_dashboard_html" in groups["viewers"].artifact_ids
    assert "observer_handoff_html" in groups["summaries"].artifact_ids
    assert "observer_readme_md" in groups["summaries"].artifact_ids
    assert "preview_md" in groups["summaries"].artifact_ids
    assert "observer_bundle_manifest_html" in groups["manifests"].artifact_ids
    assert "observer_artifact_index_html" in groups["manifests"].artifact_ids
    assert "artifact_toc_md" in groups["manifests"].artifact_ids
    assert "artifact_map_md" in groups["manifests"].artifact_ids
    assert "gameplay_eval_md" in groups["diagnostics"].artifact_ids
    assert "launcher_status_md" in groups["diagnostics"].artifact_ids
    assert groups["raw-safe-data"].artifact_ids == ("variant_run_json",)
    assert groups["folders"].artifact_ids == ("output_folder",)
    assert toc.recommended_first_artifact_id == "start_here_html"
    assert toc.recommended_viewer_artifact_id == "replay_viewer_html"
    assert toc.artifact_count == len(artifact_index.artifacts)
    assert toc.public_safe is True
    assert toc.dev_only is True
    assert toc.not_authoritative is True


def test_observer_artifact_toc_renders_markdown_and_html(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    toc = build_observer_artifact_toc(playback)
    markdown = render_observer_artifact_toc_markdown(toc)
    html = render_observer_artifact_toc_html(toc)

    for text in (markdown, html):
        assert "Observer Artifact TOC / 观战产物目录" in text
        assert "Table of Contents / 目录" in text
        assert "Entry Points / 入口" in text
        assert "Viewers / 查看器" in text
        assert "Summaries / 摘要" in text
        assert "Manifests / 清单" in text
        assert "Diagnostics / 诊断" in text
        assert "Raw Safe Data / 安全原始数据" in text
        assert "Folders / 文件夹" in text
        assert "Observer Start Here / 观战入口页" in text
        assert "Observer Run README / 观战运行说明" in text
        assert "Artifact TOC HTML / 产物目录 HTML" in text
        assert "Artifact TOC Markdown / 产物目录 Markdown" in text
        assert "Navigation Artifact / 导航产物" in text
        assert "Replay Viewer / 回放页面" in text
        assert "Observer Dashboard / 观战仪表盘" in text
        assert "Bundle Manifest / 运行包清单" in text
        assert "Artifact Index / 产物索引" in text
        assert "Safe Local Artifact / 安全本地产物" in text
        assert "Recommended First / 推荐优先" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()


def test_observer_artifact_toc_smoke_summary_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_artifact_toc_smoke_summary(playback)

    assert smoke["success"] is True
    assert smoke["observer_artifact_toc_present"] is True
    assert smoke["toc_group_count"] == 7
    assert smoke["toc_groups_present"] is True
    assert smoke["entry_points_group_present"] is True
    assert smoke["viewers_group_present"] is True
    assert smoke["summaries_group_present"] is True
    assert smoke["manifests_group_present"] is True
    assert smoke["diagnostics_group_present"] is True
    assert smoke["raw_safe_data_group_present"] is True
    assert smoke["folders_group_present"] is True
    assert smoke["start_here_in_toc"] is True
    assert smoke["readme_in_toc"] is True
    assert smoke["replay_viewer_in_toc"] is True
    assert smoke["dashboard_report_in_toc"] is True
    assert smoke["bundle_manifest_in_toc"] is True
    assert smoke["artifact_index_in_toc"] is True
    assert smoke["recommended_first_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["artifact_count"] >= 18
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["public_safe"] is True
    assert smoke["dev_only"] is True
    assert smoke["not_authoritative"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_artifact_toc_entrypoint_summary_integrates_navigation_artifact(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_observer_artifact_toc_entrypoint_summary(playback)

    assert summary.artifact_toc_entrypoint_present is True
    assert summary.artifact_toc_html_present is True
    assert summary.artifact_toc_md_present is True
    assert summary.navigation_artifact_id == "artifact_toc_html"
    assert summary.entrypoint_artifact_id == "start_here_html"
    assert summary.recommended_viewer_artifact_id == "replay_viewer_html"
    assert summary.guide_artifact_id == "observer_readme_html"
    assert summary.artifact_index_includes_toc is True
    assert summary.bundle_manifest_includes_toc is True
    assert summary.related_artifacts_include_toc is True
    assert summary.start_here_includes_toc is True
    assert summary.readme_includes_toc is True
    assert summary.handoff_summary_includes_toc is True
    assert summary.safe_to_open_count >= 20
    assert summary.files_copied is False
    assert summary.archive_created is False
    assert summary.upload_attempted is False
    assert summary.email_sent is False
    assert summary.command_executed is False
    assert summary.file_opened is False
    assert summary.public_safe is True
    assert summary.dev_only is True
    assert summary.not_authoritative is True
    assert summary.raw_provider_body_persisted is False
    assert summary.production_db_touched is False
    assert summary.canonical_state_mutated is False
    assert summary.review_enqueued is False
    assert summary.table_loop_used is False
    assert summary.behavior_memory_updated is False


def test_observer_artifact_toc_entrypoint_smoke_summary_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_artifact_toc_entrypoint_smoke_summary(playback)
    markdown = render_observer_artifact_toc_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["artifact_toc_entrypoint_present"] is True
    assert smoke["artifact_toc_html_present"] is True
    assert smoke["artifact_toc_md_present"] is True
    assert smoke["navigation_artifact_id"] == "artifact_toc_html"
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["guide_artifact_id"] == "observer_readme_html"
    assert smoke["artifact_index_includes_toc"] is True
    assert smoke["bundle_manifest_includes_toc"] is True
    assert smoke["related_artifacts_include_toc"] is True
    assert smoke["start_here_includes_toc"] is True
    assert smoke["readme_includes_toc"] is True
    assert smoke["handoff_summary_includes_toc"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "Observer artifact TOC entrypoint smoke" in markdown
    assert "观战产物目录入口产物 smoke" in markdown
    assert "Artifact TOC HTML / 产物目录 HTML" in markdown
    assert "Artifact TOC Markdown / 产物目录 Markdown" in markdown
    assert "Navigation Artifact / 导航产物" in markdown
    assert "No files copied / 未复制文件" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "data/coc_runner.db" not in markdown


def test_observer_artifact_relationship_map_is_deterministic(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_relationship_map(playback)
    second = build_observer_artifact_relationship_map(playback)
    nodes = {node.node_id: node for node in first.nodes}
    edges = {
        (edge.source_id, edge.target_id, edge.edge_kind)
        for edge in first.edges
    }

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_map_present is True
    assert first.node_count == len(first.nodes)
    assert first.edge_count == len(first.edges)
    assert first.node_count >= 20
    assert first.edge_count >= 20
    assert nodes["start_here_html"].node_kind == "entrypoint"
    assert nodes["observer_readme_html"].node_kind == "guide"
    assert nodes["artifact_toc_html"].node_kind == "navigation"
    assert nodes["replay_viewer_html"].node_kind == "viewer"
    assert nodes["observer_dashboard_html"].node_kind == "dashboard"
    assert nodes["observer_handoff_html"].node_kind == "summary"
    assert nodes["observer_bundle_manifest_html"].node_kind == "manifest"
    assert nodes["gameplay_eval_json"].node_kind == "diagnostic"
    assert nodes["variant_run_json"].node_kind == "raw_safe_data"
    assert nodes["output_folder"].node_kind == "folder"
    assert ("start_here_html", "replay_viewer_html", "opens_first") in edges
    assert ("start_here_html", "observer_readme_html", "links_to") in edges
    assert ("start_here_html", "artifact_toc_html", "links_to") in edges
    assert (
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "explains",
    ) in edges
    assert (
        "artifact_toc_html",
        "observer_artifact_index_html",
        "groups",
    ) in edges
    assert any(
        source == "observer_bundle_manifest_html" and edge_kind == "contains"
        for source, _target, edge_kind in edges
    )
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.guide_artifact_id == "observer_readme_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.public_safe is True
    assert first.dev_only is True
    assert first.not_authoritative is True


def test_observer_artifact_relationship_map_renders_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    relationship_map = build_observer_artifact_relationship_map(playback)
    markdown = render_observer_artifact_map_markdown(relationship_map)
    html = render_observer_artifact_map_html(relationship_map)
    smoke = build_observer_artifact_map_smoke_summary(playback)

    for text in (markdown, html):
        assert "Observer Artifact Map / 观战产物关系图" in text
        assert "Artifact Relationship Map / 产物关系图" in text
        assert "Nodes / 节点" in text
        assert "Edges / 关系" in text
        assert "Entrypoint / 入口" in text
        assert "Guide / 说明" in text
        assert "Navigation / 导航" in text
        assert "Viewer / 查看器" in text
        assert "Dashboard / 仪表盘" in text
        assert "Summary / 摘要" in text
        assert "Manifest / 清单" in text
        assert "Diagnostics / 诊断" in text
        assert "Raw Safe Data / 安全原始数据" in text
        assert "Observer Start Here / 观战入口页" in text
        assert "Observer Run README / 观战运行说明" in text
        assert "Observer Artifact TOC / 观战产物目录" in text
        assert "Replay Viewer / 回放页面" in text
        assert "Safe Local Artifact / 安全本地产物" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()
    assert smoke["success"] is True
    assert smoke["observer_artifact_map_present"] is True
    assert smoke["nodes_present"] is True
    assert smoke["edges_present"] is True
    assert smoke["start_here_node_present"] is True
    assert smoke["readme_node_present"] is True
    assert smoke["toc_node_present"] is True
    assert smoke["replay_viewer_node_present"] is True
    assert smoke["dashboard_node_present"] is True
    assert smoke["bundle_manifest_node_present"] is True
    assert smoke["artifact_index_node_present"] is True
    assert smoke["handoff_node_present"] is True
    assert smoke["diagnostics_node_present"] is True
    assert smoke["run_json_node_present"] is True
    assert smoke["output_folder_node_present"] is True
    assert smoke["start_here_to_replay_viewer_edge_present"] is True
    assert smoke["start_here_to_readme_edge_present"] is True
    assert smoke["start_here_to_toc_edge_present"] is True
    assert smoke["readme_to_bundle_edge_present"] is True
    assert smoke["toc_to_artifact_index_edge_present"] is True
    assert smoke["bundle_to_included_artifacts_edges_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_artifact_relationship_map_excludes_arbitrary_paths(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "artifact_toc_html": "https://example.com/toc.html",
        },
    )
    playback = build_observer_playback_summary(unsafe_progress, project_root=tmp_path)
    relationship_map = build_observer_artifact_relationship_map(playback)
    payload_text = json.dumps(relationship_map.as_payload(), sort_keys=True)

    assert "unknown" not in payload_text
    assert "https://example.com" not in payload_text
    assert "data/coc_runner.db" not in payload_text


def test_observer_artifact_map_entrypoint_summary_integrates_safe_map(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_observer_artifact_map_entrypoint_summary(playback)

    assert summary.artifact_map_entrypoint_present is True
    assert summary.artifact_map_html_present is True
    assert summary.artifact_map_md_present is True
    assert summary.map_artifact_id == "artifact_map_html"
    assert summary.entrypoint_artifact_id == "start_here_html"
    assert summary.recommended_viewer_artifact_id == "replay_viewer_html"
    assert summary.guide_artifact_id == "observer_readme_html"
    assert summary.navigation_artifact_id == "artifact_toc_html"
    assert summary.artifact_index_includes_map is True
    assert summary.bundle_manifest_includes_map is True
    assert summary.related_artifacts_include_map is True
    assert summary.start_here_includes_map is True
    assert summary.readme_includes_map is True
    assert summary.handoff_summary_includes_map is True
    assert summary.toc_includes_map is True
    assert summary.safe_to_open_count >= 24
    assert summary.files_copied is False
    assert summary.archive_created is False
    assert summary.upload_attempted is False
    assert summary.email_sent is False
    assert summary.command_executed is False
    assert summary.file_opened is False
    assert summary.public_safe is True
    assert summary.dev_only is True
    assert summary.not_authoritative is True
    assert summary.raw_provider_body_persisted is False
    assert summary.production_db_touched is False
    assert summary.canonical_state_mutated is False
    assert summary.review_enqueued is False
    assert summary.table_loop_used is False
    assert summary.behavior_memory_updated is False


def test_observer_artifact_map_entrypoint_smoke_summary_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_artifact_map_entrypoint_smoke_summary(playback)
    markdown = render_observer_artifact_map_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["artifact_map_entrypoint_present"] is True
    assert smoke["artifact_map_html_present"] is True
    assert smoke["artifact_map_md_present"] is True
    assert smoke["map_artifact_id"] == "artifact_map_html"
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["guide_artifact_id"] == "observer_readme_html"
    assert smoke["navigation_artifact_id"] == "artifact_toc_html"
    assert smoke["artifact_index_includes_map"] is True
    assert smoke["bundle_manifest_includes_map"] is True
    assert smoke["related_artifacts_include_map"] is True
    assert smoke["start_here_includes_map"] is True
    assert smoke["readme_includes_map"] is True
    assert smoke["handoff_summary_includes_map"] is True
    assert smoke["toc_includes_map"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "Observer artifact map entrypoint smoke" in markdown
    assert "观战产物关系图入口产物 smoke" in markdown
    assert "Observer Artifact Map / 观战产物关系图" in markdown
    assert "Artifact Map HTML / 产物关系图 HTML" in markdown
    assert "Artifact Map Markdown / 产物关系图 Markdown" in markdown
    assert "Relationship Map / 关系图" in markdown
    assert "Map Artifact / 关系图产物" in markdown
    assert "Navigation Artifact / 导航产物" in markdown
    assert "No files copied / 未复制文件" in markdown
    assert "raw_provider_body_persisted=false" in markdown
    assert "data/coc_runner.db" not in markdown


def test_observer_artifact_quick_find_index_searches_known_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_quick_find_index(playback)
    second = build_observer_artifact_quick_find_index(playback)
    entry_ids = {entry.artifact_id for entry in first.entries}

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_quick_find_present is True
    assert first.quick_find_entry_count == len(first.entries)
    assert first.quick_find_entry_count >= 24
    assert "start_here_html" in entry_ids
    assert "observer_readme_html" in entry_ids
    assert "artifact_toc_html" in entry_ids
    assert "artifact_map_html" in entry_ids
    assert "artifact_quick_find_html" in entry_ids
    assert "artifact_quick_find_md" in entry_ids
    assert "artifact_navigator_html" in entry_ids
    assert "artifact_navigator_md" in entry_ids
    assert "artifact_breadcrumbs_html" in entry_ids
    assert "artifact_breadcrumbs_md" in entry_ids
    assert "artifact_guided_tour_html" in entry_ids
    assert "artifact_guided_tour_md" in entry_ids
    assert "artifact_home_html" in entry_ids
    assert "artifact_home_md" in entry_ids
    assert "replay_viewer_html" in entry_ids
    assert "observer_dashboard_html" in entry_ids
    assert "observer_bundle_manifest_html" in entry_ids
    assert "observer_artifact_index_html" in entry_ids
    assert "observer_handoff_html" in entry_ids
    assert "gameplay_eval_json" in entry_ids
    queries = {
        "入口": "start_here_html",
        "start here": "start_here_html",
        "readme": "observer_readme_html",
        "说明": "observer_readme_html",
        "目录": "artifact_toc_html",
        "toc": "artifact_toc_html",
        "关系图": "artifact_map_html",
        "map": "artifact_map_html",
        "快速查找": "artifact_quick_find_html",
        "导航器": "artifact_navigator_html",
        "navigator": "artifact_navigator_html",
        "面包屑": "artifact_breadcrumbs_html",
        "breadcrumbs": "artifact_breadcrumbs_html",
        "引导游览": "artifact_guided_tour_html",
        "guided tour": "artifact_guided_tour_html",
        "主页": "artifact_home_html",
        "home": "artifact_home_html",
        "回放": "replay_viewer_html",
        "dashboard": "observer_dashboard_html",
        "仪表盘": "observer_dashboard_html",
        "bundle": "observer_bundle_manifest_html",
        "handoff": "observer_handoff_html",
        "eval": "gameplay_eval_json",
        "json": "variant_run_json",
    }
    for query, expected in queries.items():
        results = search_observer_artifact_quick_find(first, query)
        assert expected in {entry.artifact_id for entry in results}
    assert search_observer_artifact_quick_find(
        first,
        "不存在的安全产物查询",
    ) == ()
    assert first.filesystem_search_used is False


def test_observer_artifact_quick_find_renders_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    index = build_observer_artifact_quick_find_index(playback)
    markdown = render_observer_artifact_quick_find_markdown(index)
    html = render_observer_artifact_quick_find_html(index)
    smoke = build_observer_artifact_quick_find_smoke_summary(playback)

    for text in (markdown, html):
        assert "Observer Artifact Quick Find / 观战产物快速查找" in text
        assert "Quick Find / 快速查找" in text
        assert "Search Alias / 搜索别名" in text
        assert "Artifact Role / 产物角色" in text
        assert "Category / 分类" in text
        assert "Open Priority / 打开优先级" in text
        assert "Safe Local Artifact / 安全本地产物" in text
        assert "No command executed / 未执行命令" in text
        assert "Observer Start Here / 观战入口页" in text
        assert "Observer Run README / 观战运行说明" in text
        assert "Observer Artifact TOC / 观战产物目录" in text
        assert "Observer Artifact Map / 观战产物关系图" in text
        assert "Replay Viewer / 回放页面" in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()
    assert smoke["success"] is True
    assert smoke["observer_artifact_quick_find_present"] is True
    assert smoke["sample_queries_present"] is True
    assert smoke["entry_start_here_present"] is True
    assert smoke["entry_readme_present"] is True
    assert smoke["entry_toc_present"] is True
    assert smoke["entry_map_present"] is True
    assert smoke["entry_replay_viewer_present"] is True
    assert smoke["entry_dashboard_present"] is True
    assert smoke["entry_bundle_manifest_present"] is True
    assert smoke["entry_artifact_index_present"] is True
    assert smoke["entry_handoff_present"] is True
    assert smoke["query_入口_returns_start_here"] is True
    assert smoke["query_start_here_returns_start_here"] is True
    assert smoke["query_readme_returns_readme"] is True
    assert smoke["query_目录_returns_toc"] is True
    assert smoke["query_toc_returns_toc"] is True
    assert smoke["query_关系图_returns_map"] is True
    assert smoke["query_map_returns_map"] is True
    assert smoke["query_回放_returns_replay"] is True
    assert smoke["query_dashboard_returns_dashboard"] is True
    assert smoke["query_仪表盘_returns_dashboard"] is True
    assert smoke["query_bundle_returns_bundle"] is True
    assert smoke["query_handoff_returns_handoff"] is True
    assert smoke["query_eval_returns_eval"] is True
    assert smoke["query_json_returns_safe_json"] is True
    assert smoke["no_result_query_safe"] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_quick_find_entrypoint_integrates_safe_navigation(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_observer_quick_find_entrypoint_summary(playback)

    assert summary.quick_find_entrypoint_present is True
    assert summary.artifact_quick_find_html_present is True
    assert summary.artifact_quick_find_md_present is True
    assert summary.search_artifact_id == "artifact_quick_find_html"
    assert summary.entrypoint_artifact_id == "start_here_html"
    assert summary.recommended_viewer_artifact_id == "replay_viewer_html"
    assert summary.guide_artifact_id == "observer_readme_html"
    assert summary.navigation_artifact_id == "artifact_toc_html"
    assert summary.map_artifact_id == "artifact_map_html"
    assert summary.artifact_index_includes_quick_find is True
    assert summary.bundle_manifest_includes_quick_find is True
    assert summary.related_artifacts_include_quick_find is True
    assert summary.start_here_includes_quick_find is True
    assert summary.readme_includes_quick_find is True
    assert summary.handoff_summary_includes_quick_find is True
    assert summary.toc_includes_quick_find is True
    assert summary.artifact_map_includes_quick_find is True
    assert summary.safe_to_open_count >= 26
    assert summary.artifact_kind_counts["html"] >= 11
    assert summary.artifact_kind_counts["markdown"] >= 11
    assert summary.filesystem_search_used is False
    assert summary.public_safe is True
    assert summary.dev_only is True
    assert summary.not_authoritative is True


def test_observer_quick_find_entrypoint_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_quick_find_entrypoint_smoke_summary(playback)
    markdown = render_observer_quick_find_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["quick_find_entrypoint_present"] is True
    assert smoke["artifact_quick_find_html_present"] is True
    assert smoke["artifact_quick_find_md_present"] is True
    assert smoke["search_artifact_id"] == "artifact_quick_find_html"
    assert smoke["entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["guide_artifact_id"] == "observer_readme_html"
    assert smoke["navigation_artifact_id"] == "artifact_toc_html"
    assert smoke["map_artifact_id"] == "artifact_map_html"
    assert smoke["artifact_index_includes_quick_find"] is True
    assert smoke["bundle_manifest_includes_quick_find"] is True
    assert smoke["related_artifacts_include_quick_find"] is True
    assert smoke["start_here_includes_quick_find"] is True
    assert smoke["readme_includes_quick_find"] is True
    assert smoke["handoff_summary_includes_quick_find"] is True
    assert smoke["toc_includes_quick_find"] is True
    assert smoke["artifact_map_includes_quick_find"] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Observer quick-find entrypoint smoke",
        "观战快速查找入口产物 smoke",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Quick Find HTML / 快速查找 HTML",
        "Quick Find Markdown / 快速查找 Markdown",
        "Search Artifact / 搜索产物",
        "filesystem_search_used=false",
        "raw_provider_body_persisted=false",
    ):
        assert text in markdown
    assert "data/coc_runner.db" not in markdown


def test_observer_artifact_navigator_hub_builds_deterministic_cards(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_navigator_hub(playback)
    second = build_observer_artifact_navigator_hub(playback)
    cards = {card.card_id: card for card in first.cards}

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_navigator_present is True
    assert first.hub_card_count == 11
    assert tuple(cards) == (
        "start-here",
        "replay-viewer",
        "dashboard",
        "quick-find",
        "toc",
        "map",
        "readme",
        "bundle-manifest",
        "artifact-index",
        "handoff",
        "diagnostics",
    )
    assert cards["start-here"].artifact_id == "start_here_html"
    assert cards["start-here"].use_this_when == "Open the run / 打开运行"
    assert cards["replay-viewer"].artifact_id == "replay_viewer_html"
    assert cards["replay-viewer"].use_this_when == "Read the session / 阅读跑团"
    assert cards["dashboard"].artifact_id in {
        "observer_dashboard_html",
        "html_report",
    }
    assert cards["dashboard"].use_this_when == "Compact overview / 紧凑概览"
    assert cards["quick-find"].artifact_id == "artifact_quick_find_html"
    assert cards["quick-find"].use_this_when == (
        "Search by keyword / 按关键词查找"
    )
    assert cards["toc"].artifact_id == "artifact_toc_html"
    assert cards["toc"].use_this_when == "Browse by category / 按分类浏览"
    assert cards["map"].artifact_id == "artifact_map_html"
    assert cards["map"].use_this_when == (
        "Understand relationships / 理解关系"
    )
    assert cards["readme"].artifact_id == "observer_readme_html"
    assert cards["readme"].use_this_when == "Instructions / 使用说明"
    assert cards["bundle-manifest"].artifact_id == (
        "observer_bundle_manifest_html"
    )
    assert cards["bundle-manifest"].use_this_when == "Verify bundle / 校验运行包"
    assert cards["artifact-index"].artifact_id == "observer_artifact_index_html"
    assert cards["artifact-index"].use_this_when == (
        "Safe open targets / 安全打开目标"
    )
    assert cards["handoff"].artifact_id == "observer_handoff_html"
    assert cards["handoff"].use_this_when == "Compact handoff / 简短交接"
    assert cards["diagnostics"].artifact_id in {
        "gameplay_eval_json",
        "gameplay_eval_md",
    }
    assert cards["diagnostics"].use_this_when == "Diagnostics / 诊断"
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    assert first.filesystem_search_used is False


def test_observer_artifact_navigator_renders_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    hub = build_observer_artifact_navigator_hub(playback)
    markdown = render_observer_artifact_navigator_hub_markdown(hub)
    html = render_observer_artifact_navigator_hub_html(hub)
    smoke = build_observer_artifact_navigator_smoke_summary(playback)

    required = (
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator Hub / 导航中心",
        "Use this when / 适用场景",
        "Open the run / 打开运行",
        "Read the session / 阅读跑团",
        "Compact overview / 紧凑概览",
        "Search by keyword / 按关键词查找",
        "Browse by category / 按分类浏览",
        "Understand relationships / 理解关系",
        "Instructions / 使用说明",
        "Verify bundle / 校验运行包",
        "Safe open targets / 安全打开目标",
        "Compact handoff / 简短交接",
        "Diagnostics / 诊断",
        "Observer Artifact Quick Find / 观战产物快速查找",
    )
    for text in (markdown, html):
        for label in required:
            assert label in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()
    assert smoke["success"] is True
    assert smoke["observer_artifact_navigator_present"] is True
    assert smoke["hub_card_count"] == 11
    for key in (
        "card_start_here_present",
        "card_replay_viewer_present",
        "card_dashboard_present",
        "card_quick_find_present",
        "card_toc_present",
        "card_map_present",
        "card_readme_present",
        "card_bundle_manifest_present",
        "card_artifact_index_present",
        "card_handoff_present",
        "card_diagnostics_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_artifact_navigator_excludes_arbitrary_paths(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "artifact_quick_find_html": "https://example.com/search.html",
        },
    )
    playback = build_observer_playback_summary(
        unsafe_progress,
        project_root=tmp_path,
    )
    hub = build_observer_artifact_navigator_hub(playback)
    payload_text = json.dumps(hub.as_payload(), sort_keys=True)

    assert "unknown" not in payload_text
    assert "https://example.com" not in payload_text
    assert "data/coc_runner.db" not in payload_text
    assert hub.filesystem_search_used is False


def test_observer_navigator_entrypoint_integrates_known_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_observer_navigator_entrypoint_summary(playback)

    assert summary.navigator_entrypoint_present is True
    assert summary.artifact_navigator_html_present is True
    assert summary.artifact_navigator_md_present is True
    assert summary.navigator_artifact_id == "artifact_navigator_html"
    assert summary.entrypoint_artifact_id == "start_here_html"
    assert summary.recommended_viewer_artifact_id == "replay_viewer_html"
    assert summary.search_artifact_id == "artifact_quick_find_html"
    assert summary.navigation_artifact_id == "artifact_toc_html"
    assert summary.map_artifact_id == "artifact_map_html"
    assert summary.guide_artifact_id == "observer_readme_html"
    assert summary.artifact_index_includes_navigator is True
    assert summary.bundle_manifest_includes_navigator is True
    assert summary.related_artifacts_include_navigator is True
    assert summary.start_here_includes_navigator is True
    assert summary.readme_includes_navigator is True
    assert summary.handoff_summary_includes_navigator is True
    assert summary.toc_includes_navigator is True
    assert summary.artifact_map_includes_navigator is True
    assert summary.quick_find_includes_navigator is True
    assert summary.query_导航器_returns_navigator is True
    assert summary.query_navigator_returns_navigator is True
    assert summary.safe_to_open_count >= 28
    assert summary.filesystem_search_used is False


def test_observer_navigator_entrypoint_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_navigator_entrypoint_smoke_summary(playback)
    markdown = render_observer_navigator_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["navigator_entrypoint_present"] is True
    assert smoke["artifact_navigator_html_present"] is True
    assert smoke["artifact_navigator_md_present"] is True
    assert smoke["navigator_artifact_id"] == "artifact_navigator_html"
    assert smoke["query_导航器_returns_navigator"] is True
    assert smoke["query_navigator_returns_navigator"] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Observer navigator entrypoint smoke",
        "观战导航器入口产物 smoke",
        "Observer Artifact Navigator / 观战产物导航器",
        "Navigator HTML / 导航器 HTML",
        "Navigator Markdown / 导航器 Markdown",
        "Navigator Hub / 导航中心",
        "Hub Artifact / 导航中心产物",
        "query_导航器_returns_navigator=true",
        "query_navigator_returns_navigator=true",
        "filesystem_search_used=false",
    ):
        assert text in markdown


def test_observer_artifact_breadcrumbs_are_deterministic(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_breadcrumbs(playback)
    second = build_observer_artifact_breadcrumbs(playback)
    by_id = {item.artifact_id: item for item in first.breadcrumbs}

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_breadcrumbs_present is True
    assert first.breadcrumb_count == 14
    for artifact_id in (
        "start_here_html",
        "artifact_navigator_html",
        "artifact_guided_tour_html",
        "artifact_home_html",
        "artifact_quick_find_html",
        "artifact_toc_html",
        "artifact_map_html",
        "observer_readme_html",
        "replay_viewer_html",
        "observer_dashboard_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
        "gameplay_eval_json",
    ):
        assert artifact_id in by_id
    assert any(
        node.artifact_id == "artifact_navigator_html"
        for node in by_id["artifact_guided_tour_html"].trail
    )
    assert any(
        node.artifact_id == "start_here_html"
        for node in by_id["artifact_home_html"].trail
    )
    assert any(
        node.artifact_id == "artifact_navigator_html"
        for node in by_id["artifact_quick_find_html"].trail
    )
    assert any(
        node.artifact_id == "artifact_navigator_html"
        for node in by_id["artifact_toc_html"].trail
    )
    assert any(
        node.artifact_id == "artifact_navigator_html"
        for node in by_id["artifact_map_html"].trail
    )
    assert any(
        node.artifact_id == "start_here_html"
        for node in by_id["replay_viewer_html"].trail
    )
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"


def test_observer_artifact_breadcrumbs_render_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    breadcrumbs = build_observer_artifact_breadcrumbs(playback)
    markdown = render_observer_artifact_breadcrumbs_markdown(breadcrumbs)
    html = render_observer_artifact_breadcrumbs_html(breadcrumbs)
    smoke = build_observer_artifact_breadcrumbs_smoke_summary(playback)

    for text in (markdown, html):
        for label in (
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumb Trail / 面包屑路径",
            "Observer / 观战",
            "Navigator Hub / 导航中心",
            "Quick Find / 快速查找",
            "TOC / 目录",
            "Artifact Map / 关系图",
            "Replay Viewer / 回放",
            "Diagnostics / 诊断",
        ):
            assert label in text
        assert "data/coc_runner.db" not in text
    assert "<script" not in html.casefold()
    assert smoke["success"] is True
    assert smoke["breadcrumb_count"] == 14
    for key in (
        "breadcrumb_start_here_present",
        "breadcrumb_navigator_present",
        "breadcrumb_guided_tour_present",
        "breadcrumb_home_present",
        "breadcrumb_quick_find_present",
        "breadcrumb_toc_present",
        "breadcrumb_map_present",
        "breadcrumb_readme_present",
        "breadcrumb_replay_viewer_present",
        "breadcrumb_dashboard_present",
        "breadcrumb_bundle_manifest_present",
        "breadcrumb_artifact_index_present",
        "breadcrumb_handoff_present",
        "breadcrumb_diagnostics_present",
        "quick_find_breadcrumb_includes_navigator",
        "guided_tour_breadcrumb_includes_navigator",
        "home_breadcrumb_includes_start_here",
        "toc_breadcrumb_includes_navigator",
        "map_breadcrumb_includes_navigator",
        "replay_breadcrumb_includes_start_here",
        "dashboard_breadcrumb_includes_navigator",
        "bundle_breadcrumb_includes_navigator",
        "handoff_breadcrumb_includes_navigator",
        "html_escape_check_passed",
    ):
        assert smoke[key] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["command_executed"] is False
    assert smoke["forbidden_hits"] == []


def test_observer_breadcrumbs_entrypoint_integrates_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_breadcrumbs_entrypoint_summary(playback)
    second = build_observer_breadcrumbs_entrypoint_summary(playback)

    assert first.as_payload() == second.as_payload()
    assert first.breadcrumbs_entrypoint_present is True
    assert first.artifact_breadcrumbs_html_present is True
    assert first.artifact_breadcrumbs_md_present is True
    assert first.breadcrumbs_artifact_id == "artifact_breadcrumbs_html"
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    for field_name in (
        "artifact_index_includes_breadcrumbs",
        "bundle_manifest_includes_breadcrumbs",
        "related_artifacts_include_breadcrumbs",
        "start_here_includes_breadcrumbs",
        "readme_includes_breadcrumbs",
        "handoff_summary_includes_breadcrumbs",
        "toc_includes_breadcrumbs",
        "artifact_map_includes_breadcrumbs",
        "quick_find_includes_breadcrumbs",
        "navigator_includes_breadcrumbs",
        "query_面包屑_returns_breadcrumbs",
        "query_breadcrumbs_returns_breadcrumbs",
    ):
        assert getattr(first, field_name) is True
    assert first.safe_to_open_count == 34
    assert first.artifact_kind_counts == {
        "folder": 1,
        "html": 15,
        "json": 3,
        "markdown": 15,
    }
    assert first.filesystem_search_used is False


def test_observer_breadcrumbs_entrypoint_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_breadcrumbs_entrypoint_smoke_summary(playback)
    markdown = render_observer_breadcrumbs_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["breadcrumbs_entrypoint_present"] is True
    assert smoke["artifact_breadcrumbs_html_present"] is True
    assert smoke["artifact_breadcrumbs_md_present"] is True
    assert smoke["breadcrumbs_artifact_id"] == "artifact_breadcrumbs_html"
    assert smoke["query_面包屑_returns_breadcrumbs"] is True
    assert smoke["query_breadcrumbs_returns_breadcrumbs"] is True
    assert smoke["safe_to_open_count"] == 34
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Observer breadcrumbs entrypoint smoke",
        "观战面包屑入口产物 smoke",
        "Observer Breadcrumbs / 观战面包屑",
        "Breadcrumbs HTML / 面包屑 HTML",
        "Breadcrumbs Markdown / 面包屑 Markdown",
        "Breadcrumb Trail / 面包屑路径",
        "Breadcrumb Artifact / 面包屑产物",
        "Navigator Hub / 导航中心",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Safe Local Artifact / 安全本地产物",
        "query_面包屑_returns_breadcrumbs=true",
        "query_breadcrumbs_returns_breadcrumbs=true",
        "filesystem_search_used=false",
        "raw_provider_body_persisted=false",
    ):
        assert text in markdown


def test_observer_guided_tour_is_deterministic_and_ordered(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_guided_tour(playback)
    second = build_observer_guided_tour(playback)
    artifact_ids = tuple(step.artifact_id for step in first.steps)

    assert first.as_payload() == second.as_payload()
    assert first.observer_guided_tour_present is True
    assert first.tour_step_count == 14
    assert artifact_ids[0] == "start_here_html"
    assert artifact_ids[1] == "artifact_navigator_html"
    assert artifact_ids[2] == "artifact_home_html"
    assert "replay_viewer_html" in artifact_ids
    assert (
        "observer_dashboard_html" in artifact_ids
        or "html_report" in artifact_ids
    )
    for artifact_id in (
        "artifact_quick_find_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
        "artifact_home_html",
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
    ):
        assert artifact_id in artifact_ids
    assert any(
        artifact_id in artifact_ids
        for artifact_id in (
            "gameplay_eval_json",
            "gameplay_eval_md",
            "launcher_status_json",
        )
    )
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.breadcrumbs_artifact_id == "artifact_breadcrumbs_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    assert first.filesystem_search_used is False
    assert all(step.safe_to_open for step in first.steps)


def test_observer_guided_tour_renders_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    tour = build_observer_guided_tour(playback)
    markdown = render_observer_guided_tour_markdown(tour)
    html = render_observer_guided_tour_html(tour)
    smoke = build_observer_guided_tour_smoke_summary(playback)
    smoke_markdown = render_observer_guided_tour_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["observer_guided_tour_present"] is True
    assert smoke["tour_step_count"] == 14
    for key in (
        "step_start_here_present",
        "step_navigator_present",
        "step_replay_viewer_present",
        "step_dashboard_present",
        "step_quick_find_present",
        "step_toc_present",
        "step_map_present",
        "step_breadcrumbs_present",
        "step_readme_present",
        "step_bundle_manifest_present",
        "step_artifact_index_present",
        "step_handoff_present",
        "step_diagnostics_present",
        "step_1_is_start_here",
        "step_2_is_navigator",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
    ):
        assert smoke[key] is True
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    for text in (
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour / 引导游览",
        "Tour Step / 游览步骤",
        "Recommended Order / 推荐顺序",
        "Open the run / 打开运行",
        "Choose a tool / 选择工具",
        "Read the session / 阅读跑团",
        "Skim overview / 浏览概览",
        "Search by keyword / 按关键词查找",
        "Browse by category / 按分类浏览",
        "Understand relationships / 理解关系",
        "Check breadcrumbs / 查看面包屑",
        "Read instructions / 阅读说明",
        "Verify contents / 校验内容",
        "Inspect safe targets / 检查安全目标",
        "Review handoff / 查看交接",
        "Inspect diagnostics / 查看诊断",
        "Safe Local Artifact / 安全本地产物",
    ):
        assert text in markdown
        assert text in smoke_markdown
    assert "raw_provider_body_persisted=false" in smoke_markdown
    assert "data/coc_runner.db" not in markdown


def test_observer_guided_tour_entrypoint_integrates_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_guided_tour_entrypoint_summary(playback)
    second = build_observer_guided_tour_entrypoint_summary(playback)

    assert first.as_payload() == second.as_payload()
    assert first.guided_tour_entrypoint_present is True
    assert first.artifact_guided_tour_html_present is True
    assert first.artifact_guided_tour_md_present is True
    assert first.guided_tour_artifact_id == "artifact_guided_tour_html"
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.breadcrumbs_artifact_id == "artifact_breadcrumbs_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    for field_name in (
        "artifact_index_includes_guided_tour",
        "bundle_manifest_includes_guided_tour",
        "related_artifacts_include_guided_tour",
        "start_here_includes_guided_tour",
        "readme_includes_guided_tour",
        "handoff_summary_includes_guided_tour",
        "toc_includes_guided_tour",
        "artifact_map_includes_guided_tour",
        "quick_find_includes_guided_tour",
        "navigator_includes_guided_tour",
        "breadcrumbs_include_guided_tour",
        "query_引导游览_returns_guided_tour",
        "query_guided_tour_returns_guided_tour",
    ):
        assert getattr(first, field_name) is True
    assert first.safe_to_open_count == 34
    assert first.artifact_kind_counts == {
        "folder": 1,
        "html": 15,
        "json": 3,
        "markdown": 15,
    }
    assert first.filesystem_search_used is False


def test_observer_guided_tour_entrypoint_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_guided_tour_entrypoint_smoke_summary(playback)
    markdown = render_observer_guided_tour_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["guided_tour_entrypoint_present"] is True
    assert smoke["artifact_guided_tour_html_present"] is True
    assert smoke["artifact_guided_tour_md_present"] is True
    assert smoke["guided_tour_artifact_id"] == "artifact_guided_tour_html"
    assert smoke["query_引导游览_returns_guided_tour"] is True
    assert smoke["query_guided_tour_returns_guided_tour"] is True
    assert smoke["safe_to_open_count"] == 34
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Observer guided tour entrypoint smoke",
        "观战引导游览入口产物 smoke",
        "Observer Guided Tour / 观战引导游览",
        "Guided Tour HTML / 引导游览 HTML",
        "Guided Tour Markdown / 引导游览 Markdown",
        "Guided Tour / 引导游览",
        "Tour Artifact / 游览产物",
        "Recommended Order / 推荐顺序",
        "Navigator Hub / 导航中心",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Breadcrumbs / 观战面包屑",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Safe Local Artifact / 安全本地产物",
        "query_引导游览_returns_guided_tour=true",
        "query_guided_tour_returns_guided_tour=true",
        "filesystem_search_used=false",
        "raw_provider_body_persisted=false",
    ):
        assert text in markdown


def test_observer_artifact_home_summary_is_deterministic(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_home_summary(playback)
    second = build_observer_artifact_home_summary(playback)

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_home_present is True
    assert first.section_count == 6
    assert first.open_first_artifact_id == "start_here_html"
    assert first.recommended_path_artifact_ids == (
        "artifact_guided_tour_html",
        "replay_viewer_html",
        "observer_dashboard_html",
    )
    assert first.navigation_artifact_ids == (
        "artifact_navigator_html",
        "artifact_quick_find_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
    )
    assert first.reference_artifact_ids == (
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
    )
    assert "gameplay_eval_json" in first.diagnostic_artifact_ids
    assert first.safe_to_open_count == 34
    assert first.artifact_kind_counts == {
        "folder": 1,
        "html": 15,
        "json": 3,
        "markdown": 15,
    }
    for text in (
        "Local only / 仅本地",
        "Public safe / 公开安全",
        "Dev only / 仅开发",
        "Not authoritative / 非权威",
        "No filesystem search / 未进行文件系统搜索",
        "No command executed / 未执行命令",
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in first.safety_summary


def test_observer_artifact_home_renders_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    home = build_observer_artifact_home_summary(playback)
    markdown = render_observer_artifact_home_summary_markdown(home)
    html = render_observer_artifact_home_summary_html(home)
    smoke = build_observer_artifact_home_smoke_summary(playback)
    smoke_markdown = render_observer_artifact_home_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["observer_artifact_home_present"] is True
    assert smoke["section_count"] == 6
    assert smoke["open_first_artifact_id"] == "start_here_html"
    for key in (
        "recommended_path_present",
        "navigation_tools_present",
        "reference_artifacts_present",
        "diagnostics_present",
        "safety_section_present",
        "recommended_path_includes_guided_tour",
        "recommended_path_includes_replay_viewer",
        "recommended_path_includes_dashboard",
        "navigation_includes_navigator",
        "navigation_includes_quick_find",
        "navigation_includes_toc",
        "navigation_includes_map",
        "navigation_includes_breadcrumbs",
        "reference_includes_readme",
        "reference_includes_bundle",
        "reference_includes_artifact_index",
        "reference_includes_handoff",
        "diagnostics_include_gameplay_eval",
        "safety_includes_local_only",
        "safety_includes_no_filesystem_search",
        "safety_includes_no_command_executed",
        "safety_includes_no_copy_archive_upload_email",
        "safety_includes_no_authority_mutation",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
    ):
        assert smoke[key] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["file_opened"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    for text in (
        "Observer Artifact Home / 观战产物主页",
        "Home Summary / 主页摘要",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Reference artifacts / 参考产物",
        "Diagnostics / 诊断",
        "Safety / 安全边界",
        "Local only / 仅本地",
        "No command executed / 未执行命令",
        "No filesystem search / 未进行文件系统搜索",
        "Safe Local Artifact / 安全本地产物",
        "Observer Guided Tour / 观战引导游览",
        "Replay Viewer / 回放页面",
        "Observer Dashboard / 观战仪表盘",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact TOC / 观战产物目录",
        "Observer Artifact Map / 观战产物关系图",
        "Observer Breadcrumbs / 观战面包屑",
        "Observer Run README / 观战运行说明",
        "Bundle Manifest / 运行包清单",
        "Artifact Index / 产物索引",
        "Observer Handoff Summary / 观战交接摘要",
    ):
        assert text in markdown
        assert text in smoke_markdown
    assert "raw_provider_body_persisted=false" in smoke_markdown
    assert "data/coc_runner.db" not in markdown


def test_observer_artifact_home_entrypoint_integrates_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_home_entrypoint_summary(playback)
    second = build_observer_artifact_home_entrypoint_summary(playback)

    assert first.as_payload() == second.as_payload()
    assert first.home_entrypoint_present is True
    assert first.artifact_home_html_present is True
    assert first.artifact_home_md_present is True
    assert first.home_artifact_id == "artifact_home_html"
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.guided_tour_artifact_id == "artifact_guided_tour_html"
    assert first.breadcrumbs_artifact_id == "artifact_breadcrumbs_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    for field_name in (
        "artifact_index_includes_home",
        "bundle_manifest_includes_home",
        "related_artifacts_include_home",
        "start_here_includes_home",
        "readme_includes_home",
        "handoff_summary_includes_home",
        "toc_includes_home",
        "artifact_map_includes_home",
        "quick_find_includes_home",
        "navigator_includes_home",
        "breadcrumbs_include_home",
        "guided_tour_includes_home",
        "query_主页_returns_home",
        "query_home_returns_home",
    ):
        assert getattr(first, field_name) is True
    assert first.safe_to_open_count == 34
    assert first.artifact_kind_counts == {
        "folder": 1,
        "html": 15,
        "json": 3,
        "markdown": 15,
    }
    assert first.filesystem_search_used is False


def test_observer_artifact_home_entrypoint_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_observer_artifact_home_entrypoint_smoke_summary(playback)
    markdown = render_observer_artifact_home_entrypoint_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["home_entrypoint_present"] is True
    assert smoke["artifact_home_html_present"] is True
    assert smoke["artifact_home_md_present"] is True
    assert smoke["home_artifact_id"] == "artifact_home_html"
    assert smoke["query_主页_returns_home"] is True
    assert smoke["query_home_returns_home"] is True
    assert smoke["safe_to_open_count"] == 34
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Observer artifact home entrypoint smoke",
        "观战产物主页入口产物 smoke",
        "Observer Artifact Home / 观战产物主页",
        "Home HTML / 主页 HTML",
        "Home Markdown / 主页 Markdown",
        "Home Summary / 主页摘要",
        "Home Artifact / 主页产物",
        "Open first / 优先打开",
        "Recommended path / 推荐路径",
        "Navigation tools / 导航工具",
        "Safety / 安全边界",
        "Start Here Page / 入口页",
        "Observer Artifact Navigator / 观战产物导航器",
        "Observer Guided Tour / 观战引导游览",
        "Safe Local Artifact / 安全本地产物",
        "query_主页_returns_home=true",
        "query_home_returns_home=true",
        "filesystem_search_used=false",
        "raw_provider_body_persisted=false",
    ):
        assert text in markdown


def test_observer_artifact_badges_are_deterministic_and_cover_safe_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    first = build_observer_artifact_badges(playback)
    second = build_observer_artifact_badges(playback)

    assert first.as_payload() == second.as_payload()
    assert first.observer_artifact_badges_present is True
    assert first.badged_artifact_count == 34
    assert first.badge_count == 273
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.home_artifact_id == "artifact_home_html"
    assert first.navigator_artifact_id == "artifact_navigator_html"
    assert first.guided_tour_artifact_id == "artifact_guided_tour_html"
    assert first.breadcrumbs_artifact_id == "artifact_breadcrumbs_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.search_artifact_id == "artifact_quick_find_html"
    assert first.navigation_artifact_id == "artifact_toc_html"
    assert first.map_artifact_id == "artifact_map_html"
    assert first.guide_artifact_id == "observer_readme_html"
    by_id = {item.artifact_id: item for item in first.artifact_badges}
    expected_roles = {
        "start_here_html": "Primary Entry / 主入口",
        "artifact_home_html": "Home / 主页",
        "artifact_navigator_html": "Navigator / 导航器",
        "artifact_guided_tour_html": "Guided Tour / 引导游览",
        "artifact_breadcrumbs_html": "Breadcrumbs / 面包屑",
        "replay_viewer_html": "Viewer / 查看器",
        "artifact_quick_find_html": "Search / 搜索",
        "artifact_toc_html": "TOC / 目录",
        "artifact_map_html": "Map / 关系图",
        "observer_readme_html": "Guide / 说明",
        "observer_bundle_manifest_html": "Reference / 参考",
        "gameplay_eval_json": "Diagnostic / 诊断",
        "variant_run_json": "Raw Safe Data / 安全原始数据",
        "output_folder": "Folder / 文件夹",
    }
    for artifact_id, role_badge in expected_roles.items():
        assert role_badge in by_id[artifact_id].badges
    common_badges = {
        "Safe to Open / 可安全打开",
        "Local Only / 仅本地",
        "Preview Only / 仅预览",
        "Dev Only / 仅开发",
        "Not Authoritative / 非权威",
        "No Command / 不执行命令",
        "No Filesystem Search / 不搜索文件系统",
    }
    for artifact in first.artifact_badges:
        assert common_badges.issubset(set(artifact.badges))
        assert artifact.safe_to_open is True
        assert artifact.public_safe is True
        assert artifact.dev_only is True
        assert artifact.not_authoritative is True


def test_observer_artifact_badges_render_public_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    badges = build_observer_artifact_badges(playback)
    markdown = render_observer_artifact_badges_markdown(badges)
    html = render_observer_artifact_badges_html(badges)
    smoke = build_observer_artifact_badges_smoke_summary(playback)
    smoke_markdown = render_observer_artifact_badges_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["observer_artifact_badges_present"] is True
    assert smoke["badged_artifact_count"] == 34
    assert smoke["badge_count"] == 273
    for key in (
        "entrypoint_badges_present",
        "home_badges_present",
        "navigator_badges_present",
        "guided_tour_badges_present",
        "breadcrumbs_badges_present",
        "viewer_badges_present",
        "search_badges_present",
        "toc_badges_present",
        "map_badges_present",
        "guide_badges_present",
        "reference_badges_present",
        "diagnostic_badges_present",
        "raw_safe_data_badges_present",
        "folder_badges_present",
        "safety_badges_present",
        "local_only_badges_present",
        "no_command_badges_present",
        "no_filesystem_search_badges_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "command_executed",
        "file_opened",
        "settings_persisted",
        "raw_provider_body_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in markdown
    for text in (
        "Observer Artifact Badges / 观战产物徽标",
        "Artifact Badges / 产物徽标",
        "Status Badge / 状态徽标",
        "Role Badge / 角色徽标",
        "Safety Badge / 安全徽标",
        "Safe to Open / 可安全打开",
        "Local Only / 仅本地",
        "Preview Only / 仅预览",
        "No Command / 不执行命令",
        "No Filesystem Search / 不搜索文件系统",
        "Safe Local Artifact / 安全本地产物",
        "Primary Entry / 主入口",
        "Home / 主页",
        "Navigator / 导航器",
        "Guided Tour / 引导游览",
        "Viewer / 查看器",
        "Search / 搜索",
        "TOC / 目录",
        "Map / 关系图",
        "Breadcrumbs / 面包屑",
        "Guide / 说明",
        "Diagnostic / 诊断",
        "Raw Safe Data / 安全原始数据",
    ):
        assert text in markdown
        assert text in smoke_markdown


def test_observer_workspace_consolidates_safe_artifacts_deterministically(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)

    first = build_observer_workspace(playback)
    second = build_observer_workspace(playback)
    sections = build_observer_workspace_sections(playback)

    assert first.as_payload() == second.as_payload()
    assert sections == first.sections
    assert first.observer_workspace_present is True
    assert first.section_count == 5
    assert [section.section_id for section in first.sections] == [
        "overview",
        "replay",
        "search_outline",
        "diagnostics",
        "advanced_export",
    ]
    by_id = {section.section_id: section for section in first.sections}
    assert "artifact_home_html" in by_id["overview"].primary_artifact_ids
    assert "start_here_html" in by_id["overview"].primary_artifact_ids
    assert "replay_viewer_html" in by_id["replay"].primary_artifact_ids
    assert "artifact_quick_find_html" in by_id["search_outline"].primary_artifact_ids
    assert "session_outline" in by_id["search_outline"].primary_artifact_ids
    assert "gameplay_eval_json" in by_id["diagnostics"].primary_artifact_ids
    assert "launcher_status_json" in by_id["diagnostics"].primary_artifact_ids
    for artifact_id in (
        "artifact_navigator_html",
        "artifact_guided_tour_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
        "artifact_badges",
    ):
        assert artifact_id in by_id["advanced_export"].primary_artifact_ids
    assert first.entrypoint_artifact_id == "start_here_html"
    assert first.home_artifact_id == "artifact_home_html"
    assert first.recommended_viewer_artifact_id == "replay_viewer_html"
    assert first.safe_to_open_count == 34


def test_observer_workspace_renders_public_safe_smoke(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    workspace = build_observer_workspace(playback)
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    smoke = build_observer_workspace_smoke_summary(playback)
    smoke_markdown = render_observer_workspace_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["observer_workspace_present"] is True
    assert smoke["section_count"] == 5
    for key in (
        "overview_present",
        "replay_present",
        "search_outline_present",
        "diagnostics_present",
        "advanced_export_present",
        "overview_includes_home",
        "overview_includes_start_here",
        "replay_includes_replay_viewer",
        "search_outline_includes_quick_find",
        "search_outline_includes_session_outline",
        "diagnostics_include_gameplay_eval",
        "diagnostics_include_launcher_status",
        "advanced_export_includes_navigator",
        "advanced_export_includes_guided_tour",
        "advanced_export_includes_toc",
        "advanced_export_includes_map",
        "advanced_export_includes_breadcrumbs",
        "advanced_export_includes_readme",
        "advanced_export_includes_bundle",
        "advanced_export_includes_artifact_index",
        "advanced_export_includes_handoff",
        "advanced_export_includes_badges",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "command_executed",
        "file_opened",
        "raw_provider_body_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["safe_to_open_count"] == 34
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in (markdown + html)
    for text in (
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
        "Recommended Path / 推荐路径",
        "Observer Artifact Home / 观战产物主页",
        "Start Here Page / 入口页",
        "Replay Viewer / 回放页面",
        "Observer Artifact Quick Find / 观战产物快速查找",
        "Observer Artifact Badges / 观战产物徽标",
        "No Filesystem Search / 不搜索文件系统",
        "No Command / 不执行命令",
    ):
        assert text in markdown
        assert text in smoke_markdown


def test_observer_workspace_integrates_recovery_actions_deterministically(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    successful_actions = build_operator_recovery_actions(
        build_local_provider_run_recovery_manifest(
            {"launcher_completed": True, "completed_runs": 3}
        )
    )
    first = build_observer_workspace(playback, successful_actions)
    second = build_observer_workspace(playback, successful_actions)
    markdown = render_observer_workspace_markdown(first)
    html = render_observer_workspace_html(first)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        successful_actions,
    )

    assert first.as_payload() == second.as_payload()
    assert first.workspace_recovery_actions_integrated is True
    assert first.overview_includes_recovery_actions is True
    assert first.diagnostics_include_recovery_actions is True
    assert first.operator_recovery_actions_present is True
    assert first.recovery_action_count == 2
    assert first.recovery_default_action_id == "review_workspace"
    assert first.recovery_operator_action_required is False
    assert [action.action_id for action in first.recovery_actions] == [
        "review_workspace",
        "export_safe_bundle",
    ]
    assert "No Action Required / 无需操作" in markdown
    assert "Review Workspace / 查看工作区" in markdown
    assert "Export Safe Bundle / 导出安全包" in markdown
    assert "action_id=review_workspace" in markdown
    assert "executes_immediately=false" in markdown
    assert "Intent Only / 仅动作意图" in html
    assert surface.workspace_recovery_actions_integrated is True
    assert surface.overview_includes_recovery_actions is True
    assert surface.diagnostics_include_recovery_actions is True


def test_observer_workspace_recovery_action_smoke_covers_failure_fixture(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    failure_actions = build_operator_recovery_actions(
        build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    )
    workspace = build_observer_workspace(playback, failure_actions)
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    smoke = build_workspace_recovery_actions_smoke_summary(playback)
    smoke_markdown = render_workspace_recovery_actions_smoke_markdown(smoke)

    assert workspace.recovery_operator_action_required is True
    assert [action.action_id for action in workspace.recovery_actions] == [
        "retry_variant_2",
        "skip_variant_2",
        "continue_from_variant_1",
        "export_diagnostics",
        "abort_run",
    ]
    assert smoke["success"] is True
    assert smoke["workspace_recovery_actions_integrated"] is True
    assert smoke["overview_includes_recovery_actions"] is True
    assert smoke["diagnostics_include_recovery_actions"] is True
    assert smoke["review_workspace_action_present"] is True
    assert smoke["export_safe_bundle_action_present"] is True
    assert smoke["invalid_json_retry_action_present"] is True
    assert smoke["invalid_json_skip_action_present"] is True
    assert smoke["export_diagnostics_action_present"] is True
    assert smoke["abort_run_action_present"] is True
    assert smoke["all_failure_actions_require_confirmation"] is True
    assert smoke["actions_execute_immediately"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["provider_call_planned"] is False
    assert smoke["command_executed"] is False
    assert smoke["forbidden_hits"] == []
    assert "Action Required / 需要处理" in markdown
    assert "Retry Variant 2 / 重试变体 2" in markdown
    assert "Skip Variant 2 / 跳过变体 2" in markdown
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    for text in (
        "Workspace recovery actions smoke",
        "工作区恢复动作 smoke",
        "Recovery Actions / 恢复动作",
        "Operator Recovery Actions / 操作员恢复动作",
        "Action Panel / 动作面板",
        "Does Not Execute / 不会立即执行",
        "Intent Only / 仅动作意图",
    ):
        assert text in smoke_markdown


def test_observer_workspace_integrates_recovery_plan_preview(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(
        manifest,
        actions,
        actions.default_action_id,
    )
    workspace = build_observer_workspace(playback, actions, plan)
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        actions,
        plan,
    )

    assert workspace.workspace_recovery_plan_preview_integrated is True
    assert workspace.overview_includes_recovery_plan_preview is True
    assert workspace.diagnostics_include_recovery_action_plan is True
    assert workspace.recovery_action_plan == plan
    assert plan.selected_action_id == "review_workspace"
    assert plan.plan_status == "ready_for_confirmation"
    assert plan.provider_call_planned is False
    assert plan.provider_call_made is False
    assert plan.command_execution_planned is False
    assert plan.command_executed is False
    assert plan.executes_immediately is False
    assert plan.automatic_retry is False
    assert "Recovery Plan Preview / 恢复计划预览" in markdown
    assert "Recovery Action Plan / 恢复动作计划" in markdown
    assert "plan_review_workspace" in html
    assert surface.workspace_recovery_plan_preview_integrated is True


def test_workspace_recovery_plan_preview_smoke_covers_failure_and_unavailable(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    smoke = build_workspace_recovery_plan_preview_smoke_summary(playback)
    smoke_markdown = render_workspace_recovery_plan_preview_smoke_markdown(
        smoke
    )
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["workspace_recovery_plan_preview_integrated"] is True
    assert smoke["overview_includes_recovery_plan_preview"] is True
    assert smoke["diagnostics_include_recovery_action_plan"] is True
    assert smoke["selected_action_id"] == "review_workspace"
    assert smoke["plan_id"] == "plan_review_workspace"
    assert smoke["plan_status"] == "ready_for_confirmation"
    assert smoke["provider_call_planned"] is False
    assert smoke["provider_call_made"] is False
    assert smoke["command_execution_planned"] is False
    assert smoke["command_executed"] is False
    assert smoke["executes_immediately"] is False
    assert smoke["automatic_retry"] is False
    assert smoke["failure_fixture_plan_preview_integrated"] is True
    assert smoke["failure_fixture_selected_action_id"] == "retry_variant_2"
    assert smoke["failure_fixture_target_stage_id"] == "variant_2"
    assert smoke["failure_fixture_provider_call_planned"] is True
    assert smoke["failure_fixture_provider_call_made"] is False
    assert smoke["failure_fixture_stages_to_preserve"] == [
        "preflight",
        "scenario_pack",
        "party",
        "variant_1",
    ]
    assert smoke["failure_fixture_stages_to_retry"] == ["variant_2"]
    assert smoke["failure_fixture_safe_resume_point"] == "variant_2"
    assert smoke["unavailable_action_preview_present"] is True
    assert smoke["blocked_or_unavailable_reason_present"] is True
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    for text in (
        "Workspace recovery plan preview smoke",
        "工作区恢复计划预览 smoke",
        "Recovery Plan Preview / 恢复计划预览",
        "Selected Action / 已选动作",
        "Plan Status / 计划状态",
        "Ready for Confirmation / 等待确认",
        "Stages to Preserve / 保留阶段",
        "Stages to Retry / 重试阶段",
        "Stages to Skip / 跳过阶段",
        "Safe Resume Point / 安全恢复点",
        "Provider Call Planned / 计划调用 Provider",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "Next Confirmation / 下一步确认",
        "Public-safe Plan Summary / 公开安全计划摘要",
        "Blocked Reason / 阻止原因",
    ):
        assert text in smoke_markdown


def test_observer_workspace_shows_loaded_recovery_state(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(
        manifest,
        actions,
        actions.default_action_id,
    )
    panel = build_loaded_recovery_state_panel(
        build_run_recovery_state(
            manifest,
            actions,
            plan,
            run_id="workspace-run",
        )
    )
    workspace = build_observer_workspace(
        playback,
        actions,
        plan,
        panel,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        actions,
        plan,
        panel,
    )

    assert workspace.recovery_state_loaded_into_workspace is True
    assert workspace.overview_includes_loaded_recovery_state is True
    assert workspace.diagnostics_include_loaded_recovery_state is True
    assert workspace.loaded_recovery_state_panel == panel
    assert panel.loaded_selected_action_id == "review_workspace"
    assert "Loaded Recovery State / 已加载恢复状态" in markdown
    assert "Loaded Manifest Summary / 已加载清单摘要" in markdown
    assert "Loaded Actions Summary / 已加载动作摘要" in html
    assert surface.recovery_state_loaded_into_workspace is True
    assert surface.overview_includes_loaded_recovery_state is True
    assert surface.diagnostics_include_loaded_recovery_state is True


def test_observer_workspace_shows_recovery_confirmation_preview(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(
        manifest,
        actions,
        actions.default_action_id,
    )
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="workspace-run",
    )
    panel = build_loaded_recovery_state_panel(state)
    preview = build_recovery_confirmation_preview(state, plan)
    workspace = build_observer_workspace(
        playback,
        actions,
        plan,
        panel,
        preview,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        actions,
        plan,
        panel,
        preview,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)

    assert workspace.recovery_confirmation_preview_integrated is True
    assert workspace.overview_includes_recovery_confirmation_preview is True
    assert workspace.diagnostics_include_recovery_confirmation_preview is True
    assert workspace.recovery_confirmation_preview == preview
    assert preview.confirmation_status == "awaiting_operator_confirmation"
    assert preview.requires_operator_confirmation is True
    assert preview.provider_call_made is False
    assert preview.command_executed is False
    assert preview.automatic_retry_used is False
    assert "Recovery Confirmation Preview / 恢复确认预览" in markdown
    assert "Awaiting Operator Confirmation / 等待操作员确认" in markdown
    assert "Confirm Recovery Plan / 确认恢复计划" in html
    assert "Provider Call Made / 已调用 Provider: false" in html
    assert surface.recovery_confirmation_preview_integrated is True
    assert surface.overview_includes_recovery_confirmation_preview is True
    assert surface.diagnostics_include_recovery_confirmation_preview is True
    assert "Recovery Confirmation Preview / 恢复确认预览" in surface_markdown


def test_observer_workspace_shows_recovery_execution_eligibility(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)

    workspace = build_observer_workspace(
        playback,
        recovery_execution_eligibility=eligibility,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_execution_eligibility=eligibility,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_recovery_eligibility_smoke_summary(
        playback,
        eligibility,
    )
    smoke_markdown = render_workspace_recovery_eligibility_smoke_markdown(
        smoke
    )

    assert workspace.workspace_recovery_eligibility_integrated is True
    assert workspace.overview_includes_recovery_eligibility is True
    assert workspace.diagnostics_include_recovery_eligibility is True
    assert workspace.recovery_execution_eligibility == eligibility
    assert surface.workspace_recovery_eligibility_integrated is True
    assert surface.overview_includes_recovery_eligibility is True
    assert surface.diagnostics_include_recovery_eligibility is True
    assert smoke["success"] is True
    assert smoke["workspace_recovery_eligibility_integrated"] is True
    assert smoke["overview_includes_recovery_eligibility"] is True
    assert smoke["diagnostics_include_recovery_eligibility"] is True
    assert smoke["recovery_execution_eligibility_present"] is True
    assert smoke["eligibility_status"] == "eligible_not_executed"
    assert smoke["eligible_for_future_execution"] is True
    assert (
        smoke["selected_decision_id"]
        == "decision_confirm_plan_retry_variant_2"
    )
    assert smoke["selected_plan_id"] == "plan_retry_variant_2"
    assert smoke["selected_action_id"] == "retry_variant_2"
    assert smoke["decision_matches_plan"] is True
    assert smoke["plan_matches_loaded_state"] is True
    assert smoke["target_stage_eligible"] is True
    assert smoke["preserved_stages_valid"] is True
    assert smoke["provider_call_planned"] is True
    for key in (
        "provider_call_made",
        "command_execution_planned",
        "command_executed",
        "automatic_retry",
        "automatic_retry_used",
        "execution_started",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Execution Eligibility / 恢复执行资格",
        "Execution Eligibility / 执行资格",
        "Eligible Not Executed / 可执行但未执行",
        "Decision Matches Plan / 决定匹配计划",
        "No Provider Call / 不调用 Provider",
        "No Command / 不执行命令",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()


def test_observer_workspace_shows_recovery_execution_dry_run(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)

    workspace = build_observer_workspace(
        playback,
        recovery_execution_dry_run=dry_run,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_execution_dry_run=dry_run,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_recovery_dry_run_smoke_summary(playback, dry_run)
    smoke_markdown = render_workspace_recovery_dry_run_smoke_markdown(smoke)

    assert workspace.workspace_recovery_dry_run_integrated is True
    assert workspace.overview_includes_recovery_dry_run is True
    assert workspace.diagnostics_include_recovery_dry_run is True
    assert workspace.recovery_execution_dry_run == dry_run
    assert surface.workspace_recovery_dry_run_integrated is True
    assert surface.overview_includes_recovery_dry_run is True
    assert surface.diagnostics_include_recovery_dry_run is True
    assert smoke["success"] is True
    assert smoke["workspace_recovery_dry_run_integrated"] is True
    assert smoke["overview_includes_recovery_dry_run"] is True
    assert smoke["diagnostics_include_recovery_dry_run"] is True
    assert smoke["recovery_execution_dry_run_present"] is True
    assert smoke["dry_run_status"] == "would_execute_after_confirmation"
    assert smoke["provider_call_would_be_made"] is True
    assert smoke["actual_side_effects_all_false"] is True
    for key in (
        "execution_started",
        "provider_call_made",
        "command_would_be_executed",
        "command_executed",
        "automatic_retry",
        "automatic_retry_used",
        "actual_files_copied",
        "actual_archive_created",
        "actual_upload_attempted",
        "actual_email_sent",
        "actual_db_touched",
        "actual_canonical_state_mutated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Execution Dry Run / 恢复执行预演",
        "Would Execute After Confirmation / 确认后将执行",
        "Dry Run Only / 仅预演",
        "Would Preserve Stages / 将保留阶段",
        "Would Retry Stages / 将重试阶段",
        "Would Resume From / 将从此恢复",
        "Provider Call Would Be Made / 将调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Would Be Executed / 将执行命令",
        "Command Executed / 已执行命令",
        "Actual Side Effects / 实际副作用",
        "No Automatic Retry / 无自动重试",
        "Public-safe Dry Run Summary / 公开安全预演摘要",
        "Blocked Dry Run / 已阻止预演",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()


def test_observer_workspace_shows_recovery_preflight_contract(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )

    workspace = build_observer_workspace(
        playback,
        recovery_executor_preflight_contract=contract,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_executor_preflight_contract=contract,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_recovery_preflight_contract_smoke_summary(
        playback,
        contract,
    )
    smoke_markdown = render_workspace_recovery_preflight_contract_smoke_markdown(
        smoke
    )

    assert workspace.workspace_recovery_preflight_contract_integrated is True
    assert workspace.overview_includes_recovery_preflight_contract is True
    assert workspace.diagnostics_include_recovery_preflight_contract is True
    assert workspace.recovery_executor_preflight_contract == contract
    assert surface.workspace_recovery_preflight_contract_integrated is True
    assert surface.overview_includes_recovery_preflight_contract is True
    assert surface.diagnostics_include_recovery_preflight_contract is True
    assert smoke["success"] is True
    assert smoke["workspace_recovery_preflight_contract_integrated"] is True
    assert smoke["overview_includes_recovery_preflight_contract"] is True
    assert smoke["diagnostics_include_recovery_preflight_contract"] is True
    assert smoke["contract_status"] == "ready_for_future_executor_not_executed"
    assert smoke["execution_allowed_in_this_phase"] is False
    assert smoke["future_executor_required"] is True
    assert smoke["required_inputs_present"] is True
    assert smoke["blocked_contract_fixtures_present"] is True
    for key in (
        "provider_call_made",
        "command_execution_allowed",
        "command_executed",
        "automatic_retry_allowed",
        "automatic_retry_used",
        "background_worker_started",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Executor Preflight Contract / 恢复执行器预检契约",
        "Ready for Future Executor Not Executed / 未来执行器就绪但未执行",
        "Execution Allowed In This Phase / 本阶段允许执行",
        "Required Inputs Present / 必要输入存在",
        "Request Record Valid / 请求记录有效",
        "Dry Run Valid / 预演有效",
        "Eligibility Valid / 执行资格有效",
        "Confirmation Decision Valid / 确认决定有效",
        "Loaded State Valid / 已加载状态有效",
        "Denied Operations / 禁止操作",
        "Provider Call Now / 立即调用 Provider",
        "Command Execution Now / 立即执行命令",
        "Automatic Retry / 自动重试",
        "Background Worker / 后台任务",
        "Public-safe Contract Summary / 公开安全契约摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "workspace_recovery_preflight_contract_integrated=true" in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()


def test_observer_workspace_shows_disabled_recovery_executor_command(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)

    workspace = build_observer_workspace(
        playback,
        disabled_recovery_executor_command=command,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        disabled_recovery_executor_command=command,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_disabled_recovery_executor_smoke_summary(
        playback,
        command,
    )
    smoke_markdown = render_workspace_disabled_recovery_executor_smoke_markdown(
        smoke
    )

    assert workspace.workspace_disabled_recovery_executor_integrated is True
    assert workspace.overview_includes_disabled_recovery_executor is True
    assert workspace.diagnostics_include_disabled_recovery_executor is True
    assert workspace.disabled_recovery_executor_command == command
    assert surface.workspace_disabled_recovery_executor_integrated is True
    assert surface.overview_includes_disabled_recovery_executor is True
    assert surface.diagnostics_include_disabled_recovery_executor is True
    assert smoke["success"] is True
    assert smoke["workspace_disabled_recovery_executor_integrated"] is True
    assert smoke["overview_includes_disabled_recovery_executor"] is True
    assert smoke["diagnostics_include_disabled_recovery_executor"] is True
    assert smoke["executor_status"] == "disabled_not_executed"
    assert smoke["disabled_reason"] == "future_executor_not_implemented"
    for key in (
        "execution_enabled",
        "execution_started",
        "provider_call_allowed",
        "provider_call_made",
        "command_execution_allowed",
        "command_executed",
        "automatic_retry_allowed",
        "automatic_retry_used",
        "background_worker_allowed",
        "background_worker_started",
        "db_write_allowed",
        "production_db_touched",
        "canonical_mutation_allowed",
        "canonical_state_mutated",
        "review_enqueue_allowed",
        "review_enqueued",
        "table_loop_allowed",
        "table_loop_used",
        "behavior_memory_update_allowed",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert smoke[key] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Executor Command / 恢复执行器命令",
        "Disabled Not Executed / 已禁用且未执行",
        "Future Executor Not Implemented / 未来执行器尚未实现",
        "Execution Enabled / 执行已启用",
        "Execution Started / 执行已开始",
        "Provider Call Allowed / 允许调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Execution Allowed / 允许执行命令",
        "Command Executed / 已执行命令",
        "Automatic Retry Allowed / 允许自动重试",
        "Background Worker Allowed / 允许后台任务",
        "Background Worker Started / 后台任务已启动",
        "Public-safe Executor Summary / 公开安全执行器摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "workspace_disabled_recovery_executor_integrated=true" in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()


def test_observer_workspace_shows_disabled_invocation_receipt(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)
    receipt = build_disabled_executor_invocation_receipt(command)

    workspace = build_observer_workspace(
        playback,
        disabled_executor_invocation_receipt=receipt,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        disabled_executor_invocation_receipt=receipt,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_disabled_invocation_receipt_smoke_summary(
        playback,
        receipt,
    )
    smoke_markdown = render_workspace_disabled_invocation_receipt_smoke_markdown(
        smoke
    )

    assert workspace.workspace_disabled_invocation_receipt_integrated is True
    assert workspace.overview_includes_disabled_invocation_receipt is True
    assert workspace.diagnostics_include_disabled_invocation_receipt is True
    assert workspace.disabled_executor_invocation_receipt == receipt
    assert surface.workspace_disabled_invocation_receipt_integrated is True
    assert surface.overview_includes_disabled_invocation_receipt is True
    assert surface.diagnostics_include_disabled_invocation_receipt is True
    assert smoke["success"] is True
    assert smoke["workspace_disabled_invocation_receipt_integrated"] is True
    assert smoke["overview_includes_disabled_invocation_receipt"] is True
    assert smoke["diagnostics_include_disabled_invocation_receipt"] is True
    assert smoke["disabled_executor_invocation_receipt_present"] is True
    assert smoke["invocation_status"] == "invocation_blocked_disabled"
    assert smoke["executor_status"] == "disabled_not_executed"
    assert smoke["disabled_reason"] == "future_executor_not_implemented"
    for key in (
        "execution_enabled",
        "execution_started",
        "provider_call_attempted",
        "provider_call_made",
        "command_execution_attempted",
        "command_executed",
        "automatic_retry_attempted",
        "automatic_retry_used",
        "background_worker_started",
        "db_write_attempted",
        "production_db_touched",
        "canonical_mutation_attempted",
        "canonical_state_mutated",
        "review_enqueue_attempted",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert smoke[key] is False
    assert smoke["forbidden_hits"] == []
    for text in (
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        "Execution Enabled / 执行已启用",
        "Execution Started / 执行已开始",
        "Provider Call Attempted / 尝试调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Execution Attempted / 尝试执行命令",
        "Command Executed / 已执行命令",
        "Automatic Retry Attempted / 尝试自动重试",
        "Background Worker Started / 后台任务已启动",
        "Public-safe Invocation Summary / 公开安全调用摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "workspace_disabled_invocation_receipt_integrated=true" in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()


def test_observer_workspace_shows_recovery_chain_integrity(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)
    receipt = build_disabled_executor_invocation_receipt(command)
    report = build_recovery_chain_integrity_report(
        manifest,
        actions,
        plan,
        state,
        loaded_panel,
        preview,
        decision,
        eligibility,
        request,
        dry_run,
        contract,
        command,
        receipt,
    )

    workspace = build_observer_workspace(
        playback,
        recovery_chain_integrity_report=report,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_chain_integrity_report=report,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_recovery_chain_integrity_smoke_summary(
        playback,
        report,
    )
    smoke_markdown = render_workspace_recovery_chain_integrity_smoke_markdown(
        smoke
    )

    assert workspace.workspace_recovery_chain_integrity_integrated is True
    assert workspace.overview_includes_recovery_chain_integrity is True
    assert workspace.diagnostics_include_recovery_chain_integrity is True
    assert workspace.recovery_chain_integrity_report == report
    assert surface.workspace_recovery_chain_integrity_integrated is True
    assert surface.overview_includes_recovery_chain_integrity is True
    assert surface.diagnostics_include_recovery_chain_integrity is True
    assert smoke["success"] is True
    assert smoke["workspace_recovery_chain_integrity_integrated"] is True
    assert smoke["overview_includes_recovery_chain_integrity"] is True
    assert smoke["diagnostics_include_recovery_chain_integrity"] is True
    assert smoke["recovery_chain_integrity_present"] is True
    assert smoke["chain_integrity_status"] == "valid_not_executed"
    assert smoke["chain_object_count"] == 13
    for key in (
        "ids_consistent",
        "status_progression_valid",
        "execution_flags_clean",
        "safety_flags_clean",
        "raw_outputs_absent",
        "disabled_executor_expected",
        "disabled_invocation_expected",
        "integrity_failures_visible",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "provider_call_made",
        "command_executed",
        "execution_started",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_path_included",
    ):
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Chain Integrity / 恢复链完整性",
        "Valid Not Executed / 有效且未执行",
        "IDs Consistent / ID 一致",
        "Status Progression Valid / 状态推进有效",
        "Execution Flags Clean / 执行标记干净",
        "Safety Flags Clean / 安全标记干净",
        "Raw Outputs Absent / 无原始输出",
        "Disabled Executor Expected / 预期执行器禁用",
        "Disabled Invocation Expected / 预期调用被禁用",
        "Integrity Failures / 完整性失败项",
        "Public-safe Integrity Summary / 公开安全完整性摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "workspace_recovery_chain_integrity_integrated=true" in smoke_markdown
    assert "chain_integrity_status=valid_not_executed" in smoke_markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()
        assert "raw_provider_envelope" not in rendered
        assert '"raw_model_output":' not in rendered
        assert "raw_model_output:" not in rendered


def test_observer_workspace_shows_executor_enablement_policy(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)
    receipt = build_disabled_executor_invocation_receipt(command)
    report = build_recovery_chain_integrity_report(
        manifest,
        actions,
        plan,
        state,
        loaded_panel,
        preview,
        decision,
        eligibility,
        request,
        dry_run,
        contract,
        command,
        receipt,
    )
    policy = build_recovery_executor_enablement_policy(
        report,
        contract,
        dry_run,
        decision,
    )

    workspace = build_observer_workspace(
        playback,
        recovery_executor_enablement_policy=policy,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_executor_enablement_policy=policy,
    )
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_recovery_executor_enablement_policy_smoke_summary(
        playback,
        policy,
    )
    smoke_markdown = (
        render_workspace_recovery_executor_enablement_policy_smoke_markdown(
            smoke
        )
    )

    assert workspace.workspace_recovery_executor_enablement_policy_integrated is True
    assert workspace.overview_includes_recovery_executor_enablement_policy is True
    assert workspace.diagnostics_include_recovery_executor_enablement_policy is True
    assert workspace.recovery_executor_enablement_policy == policy
    assert surface.workspace_recovery_executor_enablement_policy_integrated is True
    assert surface.overview_includes_recovery_executor_enablement_policy is True
    assert surface.diagnostics_include_recovery_executor_enablement_policy is True
    assert smoke["success"] is True
    assert smoke["workspace_executor_enablement_policy_integrated"] is True
    assert smoke["overview_includes_executor_enablement_policy"] is True
    assert smoke["diagnostics_include_executor_enablement_policy"] is True
    assert smoke["recovery_executor_enablement_policy_present"] is True
    assert smoke["enablement_status"] == "disabled_by_policy"
    assert smoke["blocked_reason"] == "future_feature_flag_absent"
    for key in (
        "future_enablement_possible",
        "future_feature_flag_required",
        "chain_integrity_required",
        "chain_integrity_valid",
        "preflight_contract_required",
        "preflight_contract_valid",
        "dry_run_required",
        "dry_run_valid",
        "operator_confirmation_required",
        "operator_confirmation_recorded",
        "localhost_provider_only",
        "blocked_policy_fixtures_visible",
        "public_safe_enablement_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "execution_enabled",
        "future_feature_flag_present",
        "provider_call_allowed_now",
        "provider_call_made",
        "command_execution_allowed_now",
        "command_executed",
        "automatic_retry_allowed_now",
        "automatic_retry_used",
        "background_worker_allowed_now",
        "background_worker_started",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_path_included",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery Executor Enablement Policy / 恢复执行器启用策略",
        "Disabled By Policy / 因策略禁用",
        "Future Enablement Possible / 未来可启用",
        "Future Feature Flag Required / 需要未来功能开关",
        "Future Feature Flag Present / 未来功能开关存在",
        "Chain Integrity Required / 需要链完整性",
        "Preflight Contract Required / 需要预检契约",
        "Dry Run Required / 需要预演",
        "Operator Confirmation Required / 需要操作员确认",
        "Localhost Provider Only / 仅允许 localhost Provider",
        "Provider Call Allowed Now / 当前允许调用 Provider",
        "Command Execution Allowed Now / 当前允许执行命令",
        "Automatic Retry Allowed Now / 当前允许自动重试",
        "Background Worker Allowed Now / 当前允许后台任务",
        "Public-safe Enablement Summary / 公开安全启用摘要",
        "Blocked Reason / 阻止原因",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "workspace_executor_enablement_policy_integrated=true" in smoke_markdown
    assert "enablement_status=disabled_by_policy" in smoke_markdown
    assert "blocked_reason=future_feature_flag_absent" in markdown
    assert "invalid_chain_blocked_reason=chain_integrity_invalid" in markdown
    for rendered in (html, surface_html, str(smoke["html_section"])):
        assert "<script" not in rendered.casefold()
        assert "src=" not in rendered.casefold()
        assert "http://" not in rendered.casefold()
        assert "https://" not in rendered.casefold()
        assert "raw_provider_envelope" not in rendered
        assert '"raw_model_output":' not in rendered
        assert "raw_model_output:" not in rendered


def test_observer_workspace_excludes_arbitrary_paths(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "artifact_home_html": "https://example.com/home.html",
            "launcher_status_json": "data/coc_runner.db",
        },
    )
    playback = build_observer_playback_summary(unsafe_progress, project_root=tmp_path)
    workspace = build_observer_workspace(playback)
    payload_text = json.dumps(workspace.as_payload(), sort_keys=True)

    assert "unknown" not in payload_text
    assert "example.com" not in payload_text
    assert "data/coc_runner.db" not in payload_text
    assert workspace.filesystem_search_used is False
    assert workspace.command_executed is False


def test_gui_observer_workspace_is_the_default_operator_surface(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_gui_observer_workspace_surface_summary(playback)

    assert summary.gui_observer_workspace_default_present is True
    assert summary.gui_recommended_surface_id == "observer_workspace"
    assert summary.gui_landing_artifact_id == "artifact_home_html"
    assert summary.exported_entrypoint_artifact_id == "start_here_html"
    assert summary.recommended_viewer_artifact_id == "replay_viewer_html"
    assert summary.workspace_section_count == 5
    assert summary.default_section_id == "overview"
    assert summary.overview_is_default_section is True
    assert summary.legacy_artifacts_demoted_to_advanced_export is True
    assert summary.advanced_export_preserves_legacy_artifacts is True
    assert summary.safe_to_open_count == 34
    for artifact_id in (
        "artifact_navigator_html",
        "artifact_guided_tour_html",
        "artifact_toc_html",
        "artifact_map_html",
        "artifact_breadcrumbs_html",
        "observer_readme_html",
        "observer_bundle_manifest_html",
        "observer_artifact_index_html",
        "observer_handoff_html",
        "artifact_badges",
    ):
        assert artifact_id in summary.advanced_export_artifact_ids


def test_gui_observer_workspace_default_surface_renders_safe_smoke(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    summary = build_gui_observer_workspace_surface_summary(playback)
    markdown = render_gui_observer_workspace_surface_markdown(summary)
    html = render_gui_observer_workspace_surface_html(summary)
    smoke = build_gui_observer_workspace_surface_smoke_summary(playback)
    smoke_markdown = render_gui_observer_workspace_surface_smoke_markdown(smoke)

    assert smoke["success"] is True
    assert smoke["gui_observer_workspace_default_present"] is True
    assert smoke["gui_recommended_surface_id"] == "observer_workspace"
    assert smoke["gui_landing_artifact_id"] == "artifact_home_html"
    assert smoke["exported_entrypoint_artifact_id"] == "start_here_html"
    assert smoke["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert smoke["workspace_section_count"] == 5
    assert smoke["overview_is_default_section"] is True
    assert smoke["legacy_artifacts_demoted_to_advanced_export"] is True
    assert smoke["advanced_export_preserves_legacy_artifacts"] is True
    assert smoke["safe_to_open_count"] == 34
    assert smoke["filesystem_search_used"] is False
    assert smoke["command_executed"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    for text in (
        "Recommended Workspace / 推荐工作区",
        "GUI Landing / GUI 默认入口",
        "Operator Surface / 操作员界面",
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
        "Exported Start Here / 导出入口页",
        "Recommended Viewer / 推荐回放页面",
        "No command executed / 未执行命令",
    ):
        assert text in markdown
        assert text in smoke_markdown


def test_observer_artifact_badges_exclude_arbitrary_paths(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "artifact_home_html": "https://example.com/home.html",
        },
    )
    playback = build_observer_playback_summary(unsafe_progress, project_root=tmp_path)
    badges = build_observer_artifact_badges(playback)
    payload_text = json.dumps(badges.as_payload(), sort_keys=True)

    assert "unknown" not in payload_text
    assert "example.com" not in payload_text
    home = next(
        item
        for item in badges.artifact_badges
        if item.artifact_id == "artifact_home_html"
    )
    assert home.path.startswith(str(tmp_path))


def test_observer_artifact_quick_find_excludes_arbitrary_paths(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "artifact_map_html": "https://example.com/map.html",
        },
    )
    playback = build_observer_playback_summary(unsafe_progress, project_root=tmp_path)
    index = build_observer_artifact_quick_find_index(playback)
    payload_text = json.dumps(index.as_payload(), sort_keys=True)

    assert "unknown" not in payload_text
    assert "https://example.com" not in payload_text
    assert "data/coc_runner.db" not in payload_text
    assert index.filesystem_search_used is False


def test_observer_artifact_toc_rejects_unsafe_extra_paths(tmp_path: Path) -> None:
    output_dir = _completed_output_with_readme(tmp_path)
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    unsafe_progress = GuiProgressSummary(
        run_state=progress.run_state,
        elapsed_seconds=progress.elapsed_seconds,
        current_milestone=progress.current_milestone,
        timeline_items=progress.timeline_items,
        quality_summary=progress.quality_summary,
        artifact_availability=progress.artifact_availability,
        safe_to_open_paths={
            **progress.safe_to_open_paths,
            "unknown": str(tmp_path / "unknown.txt"),
            "observer_dashboard_html": "https://example.com/dashboard.html",
        },
    )
    playback = build_observer_playback_summary(unsafe_progress, project_root=tmp_path)
    toc = build_observer_artifact_toc(playback)
    markdown = render_observer_artifact_toc_markdown(toc)

    assert "unknown" not in json.dumps(toc.as_payload(), sort_keys=True)
    assert "https://example.com" not in markdown
    assert "data/coc_runner.db" not in markdown


def test_playback_render_uses_polished_observer_prose(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "observer_narration_summary_zh": (
            "行动原因：简短公开原因。线索推进，线索推进。"
        ),
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": "第 1 轮：行动原因：简短公开原因。线索推进，线索推进。",
                "key_actions": ["ask_npc", "inspect_scene"],
                "next_hook_zh": "继续追问图书管理员的证词矛盾。",
            }
        ],
        "highlighted_investigator_actions": [
            {
                "actor_id": "investigator-1",
                "action_intent": "ask_npc",
                "action_intent_zh": "询问 NPC",
                "scene_progression_tag_zh": "证词与湿脚印",
                "summary": (
                    "investigator-1 选择询问 NPC，行动原因：简短公开原因；"
                    "场景推进到线索推进。"
                ),
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "图书管理员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。线索推进，线索推进。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "challenges",
                "from_clue_id": "wet-footprint",
                "summary": "公开线索关系挑战 NPC 说法。",
            }
        ],
        "next_scene_hook": "继续追问图书管理员的证词矛盾。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)

    assert "简短公开原因" not in text
    assert "线索推进，线索推进" not in text
    assert "investigator-1" in text
    assert "询问 NPC" in text
    assert "图书管理员" in text
    assert "wet-footprint" in text
    assert "继续追问图书管理员的证词矛盾" in text
    assert "spectator_prose_quality_label=" in text
    assert "raw_provider_body" not in text
    assert "raw_model_output" not in text
    assert "private_notes" not in text
    assert "secret_state_refs" not in text


def test_playback_render_normalizes_sentence_join_punctuation(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "observer_prose_summary_zh": (
            "下一幕可继续追问：继续比对investigator 的证词"
        ),
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": (
                    "第 1 轮：KP 回应：frame_scene。行动原因：简短公开原因。。"
                ),
                "key_actions": ["ask_npc"],
                "next_hook_zh": "继续比对investigator 的证词。",
            }
        ],
        "highlighted_investigator_actions": [
            {
                "actor_id": "investigator-1",
                "action_intent_zh": "询问 NPC",
                "scene_progression_tag_zh": "线索推进",
                "summary": (
                    "investigator-1 选择询问 NPC，行动原因：简短公开原因；"
                    "场景推进到线索推进。"
                ),
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "图书管理员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "supports",
                "from_clue_id": "wet-footprint",
                "summary": "公开线索关系支持 NPC 说法。",
            }
        ],
        "next_scene_hook": "继续比对investigator 的证词。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)

    assert "，；" not in text
    assert "。。" not in text
    assert "比对investigator" not in text
    assert "。KP" not in text


def test_playback_render_prefers_human_labels_and_keeps_machine_clue_ids(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "round_observer_beats": [
            {
                "round_index": 1,
                "beat_zh": "夜班柜员 的说法和 wet-footprint 的关系需要核对。",
                "key_actions": ["ask_npc"],
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "夜班柜员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "行动原因：简短公开原因。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "challenges",
                "from_clue_id": "wet-footprint",
                "clue_label_zh": "潮湿脚印",
                "summary": "公开线索关系挑战 NPC 说法。",
            }
        ],
        "next_scene_hook": "下一轮继续核对夜班柜员的说法。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    text = render_observer_playback_text(playback)
    payload_text = json.dumps(playback.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "夜班柜员 的说法" not in text
    assert "夜班柜员的" in text
    assert "潮湿脚印" in text
    assert "wet-footprint 的" not in text
    assert "wet-footprint" in payload_text
    narration_section = text.split("Narration / 观战叙事:", 1)[1].split(
        "Replay Filters / 回放筛选:",
        1,
    )[0]
    assert narration_section.count("下一轮") == 1
    assert "下一幕" not in narration_section
    assert "\n\n" in text


def test_workspace_m3_recovery_readiness_is_visible(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    m3, _gate = _m3_recovery_workspace_inputs()
    workspace = build_observer_workspace(
        playback,
        m3_recovery_readiness_report=m3,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    smoke = build_workspace_m3_recovery_readiness_smoke_summary(playback, m3)
    smoke_markdown = render_workspace_m3_recovery_readiness_smoke_markdown(smoke)

    assert workspace.workspace_m3_recovery_readiness_integrated is True
    assert workspace.overview_includes_m3_recovery_readiness is True
    assert workspace.diagnostics_include_m3_recovery_readiness is True
    assert smoke["success"] is True
    for key in (
        "workspace_m3_recovery_readiness_integrated",
        "overview_includes_m3_recovery_readiness",
        "diagnostics_include_m3_recovery_readiness",
        "m3_recovery_readiness_report_present",
        "ready_for_operator_review",
        "execution_disabled_by_policy",
        "future_executor_required",
        "completed_recovery_capabilities_visible",
        "intentionally_disabled_visible",
        "future_required_work_visible",
        "provider_boundary_visible",
        "no_side_effects_visible",
    ):
        assert smoke[key] is True
    for key in (
        "ready_for_real_execution",
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    for text in (
        "M3 Recovery Readiness / M3 恢复就绪度",
        "Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用",
        "Ready for Operator Review / 可供操作员审查",
        "Ready for Real Execution / 可真实执行",
        "Execution Disabled By Policy / 执行因策略禁用",
        "Completed Recovery Capabilities / 已完成恢复能力",
        "Intentionally Disabled / 有意禁用",
        "Future Required Work / 未来必要工作",
        "Localhost Only Provider Boundary / 仅 localhost Provider 边界",
        "No Side Effects / 无副作用",
    ):
        assert text in markdown
        assert text in html
        assert text in smoke_markdown
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_workspace_m3_recovery_acceptance_gate_is_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    _m3, gate = _m3_recovery_workspace_inputs()
    workspace = build_observer_workspace(
        playback,
        m3_recovery_acceptance_gate=gate,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    smoke = build_workspace_m3_recovery_acceptance_gate_smoke_summary(
        playback,
        gate,
    )
    smoke_markdown = render_workspace_m3_recovery_acceptance_gate_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m3_recovery_acceptance_gate_integrated is True
    assert workspace.overview_includes_m3_recovery_acceptance_gate is True
    assert workspace.diagnostics_include_m3_recovery_acceptance_gate is True
    assert smoke["success"] is True
    for key in (
        "workspace_m3_recovery_acceptance_gate_integrated",
        "overview_includes_m3_recovery_acceptance_gate",
        "diagnostics_include_m3_recovery_acceptance_gate",
        "m3_recovery_acceptance_gate_present",
        "accepted_for_operator_review",
        "execution_remains_disabled",
        "required_reports_present",
        "required_workspace_surfaces_present",
        "failure_matrix_all_blocked",
        "chain_integrity_valid",
        "side_effects_all_false",
        "acceptance_blockers_empty",
        "future_execution_blockers_present",
    ):
        assert smoke[key] is True
    for key in (
        "accepted_for_real_execution",
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    for text in (
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门",
        "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
        "Accepted for Real Execution / 已验收可真实执行",
        "Execution Remains Disabled / 执行保持禁用",
        "Required Reports Present / 必要报告存在",
        "Required Workspace Surfaces Present / 必要工作区界面存在",
        "Failure Matrix All Blocked / 失败矩阵全部阻止",
        "Chain Integrity Valid / 链完整性有效",
        "Side Effects All False / 副作用全部为 False",
        "Acceptance Blockers / 验收阻止项",
        "Future Execution Blockers / 未来执行阻止项",
    ):
        assert text in markdown
        assert text in html
        assert text in smoke_markdown
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_workspace_m3_closure_constraints_are_visible(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    closure, constraints = _m3_recovery_closure_workspace_inputs()
    workspace = build_observer_workspace(
        playback,
        m3_recovery_closure_record=closure,
        future_recovery_executor_constraints=constraints,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    smoke = build_workspace_m3_closure_constraints_smoke_summary(
        playback,
        closure,
        constraints,
    )
    smoke_markdown = render_workspace_m3_closure_constraints_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m3_recovery_closure_integrated is True
    assert workspace.workspace_future_executor_constraints_integrated is True
    assert workspace.overview_includes_m3_recovery_closure is True
    assert workspace.overview_includes_future_executor_constraints is True
    assert workspace.diagnostics_include_m3_recovery_closure is True
    assert workspace.diagnostics_include_future_executor_constraints is True
    assert smoke["success"] is True
    for key in (
        "workspace_m3_closure_integrated",
        "workspace_future_executor_constraints_integrated",
        "overview_includes_m3_closure",
        "overview_includes_future_executor_constraints",
        "diagnostics_include_m3_closure",
        "diagnostics_include_future_executor_constraints",
        "m3_closed",
        "future_feature_flag_required_visible",
        "manual_operator_confirmation_required_visible",
        "localhost_provider_required_visible",
        "post_execution_audit_required_visible",
        "forbidden_by_default_visible",
        "allowed_future_modes_visible",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "execution_enabled_now",
        "real_execution_ready",
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert smoke[key] is False
    assert smoke["closure_status"] == "closed_for_operator_review_execution_disabled"
    assert smoke["constraints_status"] == "draft_constraints_execution_disabled"
    for text in (
        "M3 Recovery Closure / M3 恢复封口",
        "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
        "Draft Constraints Execution Disabled / 约束草案且执行禁用",
        "Future M4 Prerequisites / 未来 M4 前置条件",
        "Forbidden By Default / 默认禁止",
        "Allowed Future Modes / 未来允许模式",
        "Requires Feature Flag / 需要功能开关",
        "Requires Manual Operator Confirmation / 需要手动操作员确认",
        "Requires Localhost Provider / 需要 localhost Provider",
        "Requires Post-execution Audit / 需要执行后审计",
    ):
        assert text in markdown
        assert text in html
        assert text in smoke_markdown
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_workspace_m4_recovery_planning_is_visible(tmp_path: Path) -> None:
    playback = _playback(tmp_path)
    manifest = _m4_recovery_planning_workspace_input()
    workspace = build_observer_workspace(
        playback,
        m4_recovery_executor_planning_manifest=manifest,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_recovery_executor_planning_manifest=manifest,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_recovery_planning_smoke_summary(
        playback,
        manifest,
    )
    smoke_markdown = render_workspace_m4_recovery_planning_smoke_markdown(smoke)

    assert workspace.workspace_m4_recovery_planning_integrated is True
    assert workspace.overview_includes_m4_recovery_planning is True
    assert workspace.diagnostics_include_m4_recovery_planning is True
    assert surface.workspace_m4_recovery_planning_integrated is True
    assert smoke["success"] is True
    for key in (
        "workspace_m4_recovery_planning_integrated",
        "overview_includes_m4_recovery_planning",
        "diagnostics_include_m4_recovery_planning",
        "m4_recovery_executor_planning_manifest_present",
        "m3_closure_valid",
        "future_constraints_valid",
        "planned_scope_visible",
        "non_goals_visible",
        "required_gates_visible",
        "first_future_slices_visible",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "m4_executor_active",
        "execution_enabled_now",
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_path_included",
    ):
        assert smoke[key] is False
    for text in (
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
        "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
        "M4 Executor Active / M4 执行器已激活",
        "Execution Enabled Now / 当前执行已启用",
        "Planned Scope / 规划范围",
        "Non-goals / 非目标",
        "Required Gates / 必要闸门",
        "First Future Slices / 首批未来切片",
        "Public-safe Planning Summary / 公开安全规划摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert smoke["planning_status"] == "planned_not_active_execution_disabled"
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_workspace_m4_activation_stubs_are_visible_and_disabled(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    feature_stub = build_m4_recovery_executor_feature_flag_stub()
    ui_stub = build_m4_manual_operator_confirmation_ui_stub()
    workspace = build_observer_workspace(
        playback,
        m4_recovery_executor_feature_flag_stub=feature_stub,
        m4_manual_operator_confirmation_ui_stub=ui_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_recovery_executor_feature_flag_stub=feature_stub,
        m4_manual_operator_confirmation_ui_stub=ui_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_activation_stubs_smoke_summary(
        playback,
        feature_stub,
        ui_stub,
    )
    smoke_markdown = render_workspace_m4_activation_stubs_smoke_markdown(smoke)

    assert workspace.workspace_m4_activation_stubs_integrated is True
    assert workspace.overview_includes_m4_feature_flag_stub is True
    assert workspace.overview_includes_m4_operator_ui_stub is True
    assert workspace.diagnostics_include_m4_activation_stubs is True
    assert surface.workspace_m4_activation_stubs_integrated is True
    assert smoke["success"] is True
    for key in (
        "workspace_m4_activation_stubs_integrated",
        "overview_includes_m4_feature_flag_stub",
        "overview_includes_m4_operator_ui_stub",
        "diagnostics_include_m4_activation_stubs",
        "required_operator_actions_visible",
        "must_display_warnings_visible",
        "public_safe_activation_summary_visible",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "feature_flag_present",
        "feature_flag_enabled",
        "manual_operator_confirmation_ui_present",
        "executor_entry_allowed",
        "execution_enabled_now",
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "production_db_path_included",
    ):
        assert smoke[key] is False
    for text in (
        "M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
        "Stub Present Disabled / 桩存在但禁用",
        "Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
        "Planned Not Implemented / 已规划但未实现",
        "Feature Flag Present / 功能开关存在",
        "Feature Flag Enabled / 功能开关已启用",
        "Operator Confirmation Required / 需要操作员确认",
        "Required Operator Actions / 必要操作员动作",
        "Must Display Warnings / 必须显示警告",
        "Entry Gate Remains Blocked / 入口闸门保持阻止",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "feature_flag_status=stub_present_disabled" in markdown
    assert "ui_stub_status=planned_not_implemented" in markdown
    assert "manual_operator_confirmation_ui_present=false" in markdown
    assert "executor_entry_allowed=false" in markdown
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_workspace_m4_audit_schema_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    audit_stub = build_m4_post_execution_audit_receipt_schema_stub()
    workspace = build_observer_workspace(
        playback,
        m4_post_execution_audit_schema_stub=audit_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_post_execution_audit_schema_stub=audit_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_post_execution_audit_schema_smoke_summary(
        playback,
        audit_stub,
    )
    smoke_markdown = render_workspace_m4_post_execution_audit_schema_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_post_execution_audit_schema_integrated is True
    assert workspace.overview_includes_m4_post_execution_audit_schema is True
    assert workspace.diagnostics_include_m4_post_execution_audit_schema is True
    assert surface.workspace_m4_post_execution_audit_schema_integrated is True
    assert smoke["success"] is True
    assert smoke["schema_stub_status"] == "draft_not_emitted_by_executor"
    assert smoke["real_audit_receipt_emitted"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["future_executor_required"] is True
    assert smoke["post_execution_state_transition_required"] is True
    assert smoke["provider_policy_required"] == "localhost_only"
    assert smoke["manual_operator_confirmation_required"] is True
    assert smoke["sensitive_payload_fields_excluded"] is True
    assert smoke["public_safe_sensitive_payload_exclusion_summary_visible"] is True
    for text in (
        "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Audit Receipt Emitted / 真实审计回执已产出",
        "Required Audit Fields / 必要审计字段",
        "Sensitive Payload Fields Excluded / 敏感载荷字段已排除",
        "Post-execution State Transition Required / 需要执行后状态转换",
        "Localhost-only Provider Policy / 仅 localhost Provider 策略",
        "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        assert "private_notes" not in output
        assert "secret_state" not in output
        assert "production_db_payload" not in output
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    assert smoke["provider_call_made"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["background_worker_started"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_transition_schema_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    transition_stub = build_m4_post_execution_state_transition_schema_stub()
    workspace = build_observer_workspace(
        playback,
        m4_post_execution_transition_schema_stub=transition_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_post_execution_transition_schema_stub=transition_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_post_execution_transition_schema_smoke_summary(
        playback,
        transition_stub,
    )
    smoke_markdown = (
        render_workspace_m4_post_execution_transition_schema_smoke_markdown(smoke)
    )

    assert workspace.workspace_m4_post_execution_transition_schema_integrated is True
    assert workspace.overview_includes_m4_post_execution_transition_schema is True
    assert workspace.diagnostics_include_m4_post_execution_transition_schema is True
    assert surface.workspace_m4_post_execution_transition_schema_integrated is True
    assert smoke["success"] is True
    assert smoke["transition_schema_status"] == "draft_not_applied"
    assert smoke["real_state_transition_applied"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["future_executor_required"] is True
    assert smoke["audit_receipt_required"] is True
    assert smoke["provider_policy_required"] == "localhost_only"
    assert smoke["manual_operator_confirmation_required"] is True
    assert smoke["sensitive_transition_payload_excluded"] is True
    for text in (
        "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
        "Draft Not Applied / 草案且未应用",
        "Real State Transition Applied / 真实状态转换已应用",
        "Required Transition Fields / 必要转换字段",
        "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
        "Allowed Future Transition Statuses / 未来允许转换状态",
        "Audit Receipt Required / 需要审计回执",
        "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        assert "private_notes" not in output
        assert "secret_state" not in output
        assert "production_db_payload" not in output
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    for status in (
        "retry_completed_with_audit",
        "skip_completed_with_audit",
        "abort_completed_with_audit",
    ):
        assert status in markdown
    assert smoke["provider_call_made"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["background_worker_started"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_noop_executor_contract_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    contract_stub = build_m4_noop_recovery_executor_contract_stub()
    workspace = build_observer_workspace(
        playback,
        m4_noop_recovery_executor_contract_stub=contract_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_noop_recovery_executor_contract_stub=contract_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_noop_executor_contract_smoke_summary(
        playback,
        contract_stub,
    )
    smoke_markdown = render_workspace_m4_noop_executor_contract_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_noop_executor_contract_integrated is True
    assert workspace.overview_includes_m4_noop_executor_contract is True
    assert workspace.diagnostics_include_m4_noop_executor_contract is True
    assert surface.workspace_m4_noop_executor_contract_integrated is True
    assert smoke["success"] is True
    assert smoke["executor_contract_status"] == "noop_stub_refuses_execution"
    assert smoke["real_executor_implemented"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["entry_gate_required"] is True
    assert smoke["entry_gate_allows_execution"] is False
    assert smoke["feature_flag_required"] is True
    assert smoke["feature_flag_enabled"] is False
    assert smoke["audit_receipt_schema_required"] is True
    assert smoke["state_transition_schema_required"] is True
    assert smoke["provider_policy_required"] == "localhost_only"
    assert smoke["current_stub_result"] == "refused_noop_execution_disabled"
    for text in (
        "No-op Recovery Executor Contract Stub / No-op 恢复执行器契约桩",
        "No-op Stub Refuses Execution / No-op 桩拒绝执行",
        "Real Executor Implemented / 真实执行器已实现",
        "Accepted Future Commands / 未来接受命令",
        "Current Stub Result / 当前桩结果",
        "Entry Gate Required / 需要入口闸门",
        "Feature Flag Required / 需要功能开关",
        "Audit Receipt Schema Required / 需要审计回执 Schema",
        "State Transition Schema Required / 需要状态转换 Schema",
        "Public-safe Executor Contract Summary / 公开安全执行器契约摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for command in (
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
    ):
        assert command in markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_command_envelope_schema_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    schema_stub = build_m4_future_executor_command_envelope_schema_stub()
    workspace = build_observer_workspace(
        playback,
        m4_future_executor_command_envelope_schema_stub=schema_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_future_executor_command_envelope_schema_stub=schema_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_command_envelope_schema_smoke_summary(
        playback,
        schema_stub,
    )
    smoke_markdown = render_workspace_m4_command_envelope_schema_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_command_envelope_schema_integrated is True
    assert workspace.overview_includes_m4_command_envelope_schema is True
    assert workspace.diagnostics_include_m4_command_envelope_schema is True
    assert surface.workspace_m4_command_envelope_schema_integrated is True
    assert smoke["success"] is True
    assert smoke["command_envelope_schema_status"] == (
        "draft_not_accepted_by_executor"
    )
    assert smoke["real_command_envelope_accepted"] is False
    assert smoke["real_executor_implemented"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["entry_gate_required"] is True
    assert smoke["entry_gate_allows_execution"] is False
    assert smoke["provider_policy_required"] == "localhost_only"
    assert smoke["sensitive_command_payload_excluded"] is True
    for text in (
        "Future Executor Command Envelope Schema Stub / 未来执行器命令信封 Schema 桩",
        "Draft Not Accepted By Executor / 草案且未被执行器接受",
        "Real Command Envelope Accepted / 真实命令信封已接受",
        "Required Command Fields / 必要命令字段",
        "Allowed Future Command Types / 未来允许命令类型",
        "Sensitive Command Payload Excluded / 敏感命令载荷已排除",
        "Public-safe Command Envelope Summary / 公开安全命令信封摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for command_type in (
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
    ):
        assert command_type in markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        assert "private_notes" not in output
        assert "secret_state" not in output
        assert "production_db_payload" not in output
        assert "unreviewed_canonical_patch" not in output
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_pre_execution_dry_receipt_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    receipt_stub = build_m4_pre_execution_dry_command_receipt_stub()
    workspace = build_observer_workspace(
        playback,
        m4_pre_execution_dry_command_receipt_stub=receipt_stub,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_pre_execution_dry_command_receipt_stub=receipt_stub,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_pre_execution_dry_receipt_smoke_summary(
        playback,
        receipt_stub,
    )
    smoke_markdown = render_workspace_m4_pre_execution_dry_receipt_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_pre_execution_dry_receipt_integrated is True
    assert workspace.overview_includes_m4_pre_execution_dry_receipt is True
    assert workspace.diagnostics_include_m4_pre_execution_dry_receipt is True
    assert surface.workspace_m4_pre_execution_dry_receipt_integrated is True
    assert smoke["success"] is True
    assert smoke["dry_command_receipt_status"] == "draft_not_emitted_by_executor"
    assert smoke["real_dry_command_receipt_emitted"] is False
    assert smoke["real_command_envelope_accepted"] is False
    assert smoke["real_executor_implemented"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["entry_gate_allows_execution"] is False
    assert smoke["provider_policy_required"] == "localhost_only"
    for text in (
        "Pre-execution Dry Command Receipt Stub / 执行前干运行命令回执桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Dry Command Receipt Emitted / 真实干运行命令回执已产出",
        "Required Receipt Fields / 必要回执字段",
        "Allowed Future Validation Statuses / 未来允许校验状态",
        "Public-safe Blocked Reasons / 公开安全阻止原因",
        "Public-safe Dry Command Receipt Summary / 公开安全干运行命令回执摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    assert "blocked_feature_flag_absent" in markdown
    assert "blocked_operator_confirmation_missing" in markdown
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_command_validation_matrix_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    matrix = build_m4_future_command_validation_matrix_stub()
    workspace = build_observer_workspace(playback, m4_future_command_validation_matrix_stub=matrix)
    surface = build_gui_observer_workspace_surface_summary(playback, m4_future_command_validation_matrix_stub=matrix)
    markdown = render_observer_workspace_markdown(workspace); html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface); surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_command_validation_matrix_smoke_summary(playback, matrix)
    smoke_markdown = render_workspace_m4_command_validation_matrix_smoke_markdown(smoke)
    assert workspace.workspace_m4_command_validation_matrix_integrated is True
    assert workspace.overview_includes_m4_command_validation_matrix is True
    assert workspace.diagnostics_include_m4_command_validation_matrix is True
    assert surface.workspace_m4_command_validation_matrix_integrated is True
    assert smoke["success"] is True
    assert smoke["matrix_status"] == "all_current_paths_blocked_not_executed"
    assert smoke["validation_case_count"] == 20
    assert smoke["all_cases_blocked_now"] is True
    assert smoke["all_cases_not_executed"] is True
    assert smoke["real_command_envelope_accepted"] is False
    assert smoke["real_dry_command_receipt_emitted"] is False
    assert smoke["execution_enabled_now"] is False
    assert smoke["sensitive_command_payload_exclusion_covered"] is True
    assert smoke["unsupported_command_type_covered"] is True
    for text in ("Future Command Validation Matrix Stub / 未来命令校验矩阵桩",
        "All Current Paths Blocked Not Executed / 当前所有路径均阻止且未执行",
        "Validation Case Count / 校验用例数量", "All Cases Blocked Now / 当前所有用例均被阻止",
        "All Cases Not Executed / 所有用例均未执行",
        "Sensitive Command Payload Exclusion Covered / 敏感命令载荷排除已覆盖",
        "Public-safe Validation Matrix Summary / 公开安全校验矩阵摘要"):
        assert text in markdown and text in html and text in surface_markdown and text in surface_html and text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    for key in ("provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched", "canonical_state_mutated",
        "review_enqueued", "table_loop_used", "behavior_memory_updated"):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_command_planning_acceptance_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    gate = build_m4_command_planning_acceptance_gate(
        build_m4_future_executor_command_envelope_schema_stub(),
        build_m4_pre_execution_dry_command_receipt_stub(),
        build_m4_future_command_validation_matrix_stub(),
        build_m4_noop_recovery_executor_contract_stub(),
        M4RecoveryExecutorEntryGate(m4_recovery_executor_entry_gate_present=True),
        build_m4_recovery_executor_feature_flag_stub(),
        build_m4_manual_operator_confirmation_ui_stub(),
        build_m4_post_execution_audit_receipt_schema_stub(),
        build_m4_post_execution_state_transition_schema_stub(),
    )
    workspace = build_observer_workspace(
        playback,
        m4_command_planning_acceptance_gate=gate,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_command_planning_acceptance_gate=gate,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_command_planning_acceptance_smoke_summary(
        playback,
        gate,
    )
    smoke_markdown = render_workspace_m4_command_planning_acceptance_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_command_planning_acceptance_integrated is True
    assert workspace.overview_includes_m4_command_planning_acceptance is True
    assert workspace.diagnostics_include_m4_command_planning_acceptance is True
    assert surface.workspace_m4_command_planning_acceptance_integrated is True
    assert smoke["success"] is True
    assert smoke["acceptance_status"] == (
        "accepted_for_future_executor_design_execution_disabled"
    )
    for key in (
        "accepted_for_future_executor_design",
        "command_envelope_schema_valid",
        "dry_receipt_schema_valid",
        "validation_matrix_valid",
        "noop_executor_contract_valid",
        "entry_gate_blocks_now",
        "activation_stubs_disabled",
        "post_execution_schemas_valid",
        "side_effects_all_false",
    ):
        assert smoke[key] is True
    assert smoke["accepted_for_real_execution"] is False
    assert smoke["execution_enabled_now"] is False
    for text in (
        "M4 Command Planning Acceptance Gate / M4 命令规划验收闸门",
        "Accepted for Future Executor Design Execution Disabled / 已验收供未来执行器设计但执行禁用",
        "Command Envelope Schema Valid / 命令信封 Schema 有效",
        "Dry Receipt Schema Valid / 干运行回执 Schema 有效",
        "Validation Matrix Valid / 校验矩阵有效",
        "No-op Executor Contract Valid / No-op 执行器契约有效",
        "Current Blockers / 当前阻止项",
        "Future Required Work / 未来必要工作",
        "Public-safe Command Planning Acceptance Summary / 公开安全命令规划验收摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_command_planning_closure_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    command_envelope = build_m4_future_executor_command_envelope_schema_stub()
    dry_receipt = build_m4_pre_execution_dry_command_receipt_stub()
    validation_matrix = build_m4_future_command_validation_matrix_stub()
    noop_contract = build_m4_noop_recovery_executor_contract_stub()
    entry_gate = M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=True
    )
    feature_flag = build_m4_recovery_executor_feature_flag_stub()
    confirmation_ui = build_m4_manual_operator_confirmation_ui_stub()
    audit_schema = build_m4_post_execution_audit_receipt_schema_stub()
    transition_schema = build_m4_post_execution_state_transition_schema_stub()
    acceptance_gate = build_m4_command_planning_acceptance_gate(
        command_envelope,
        dry_receipt,
        validation_matrix,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    closure = build_m4_command_planning_closure_record(
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    workspace = build_observer_workspace(
        playback,
        m4_command_planning_closure_record=closure,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_command_planning_closure_record=closure,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_command_planning_closure_smoke_summary(
        playback,
        closure,
    )
    smoke_markdown = render_workspace_m4_command_planning_closure_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_command_planning_closure_integrated is True
    assert workspace.overview_includes_m4_command_planning_closure is True
    assert workspace.diagnostics_include_m4_command_planning_closure is True
    assert surface.workspace_m4_command_planning_closure_integrated is True
    assert smoke["success"] is True
    assert smoke["closure_status"] == (
        "closed_for_future_executor_design_execution_disabled"
    )
    assert smoke["command_planning_closed"] is True
    assert smoke["accepted_for_future_executor_design"] is True
    assert smoke["accepted_for_real_execution"] is False
    assert smoke["execution_enabled_now"] is False
    for text in (
        "M4 Command Planning Closure / M4 命令规划封口",
        "Closed for Future Executor Design Execution Disabled / 已封口供未来执行器设计但执行禁用",
        "Command Planning Closed / 命令规划已封口",
        "Accepted for Future Executor Design / 已验收供未来执行器设计",
        "Accepted for Real Execution / 已验收可真实执行",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future Required Work / 未来必要工作",
        "Public-safe Command Planning Closure Summary / 公开安全命令规划封口摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_executor_implementation_blocker_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    command_envelope = build_m4_future_executor_command_envelope_schema_stub()
    dry_receipt = build_m4_pre_execution_dry_command_receipt_stub()
    validation_matrix = build_m4_future_command_validation_matrix_stub()
    noop_contract = build_m4_noop_recovery_executor_contract_stub()
    entry_gate = M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=True
    )
    feature_flag = build_m4_recovery_executor_feature_flag_stub()
    confirmation_ui = build_m4_manual_operator_confirmation_ui_stub()
    audit_schema = build_m4_post_execution_audit_receipt_schema_stub()
    transition_schema = build_m4_post_execution_state_transition_schema_stub()
    acceptance_gate = build_m4_command_planning_acceptance_gate(
        command_envelope,
        dry_receipt,
        validation_matrix,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    closure = build_m4_command_planning_closure_record(
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    blocker = build_m4_executor_implementation_blocker_rollup(
        closure,
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        feature_flag,
        confirmation_ui,
        entry_gate,
        audit_schema,
        transition_schema,
    )
    workspace = build_observer_workspace(
        playback,
        m4_executor_implementation_blocker_rollup=blocker,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_executor_implementation_blocker_rollup=blocker,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_executor_implementation_blocker_smoke_summary(
        playback,
        blocker,
    )
    smoke_markdown = render_workspace_m4_executor_implementation_blocker_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_executor_implementation_blocker_integrated is True
    assert workspace.overview_includes_m4_executor_implementation_blocker is True
    assert workspace.diagnostics_include_m4_executor_implementation_blocker is True
    assert surface.workspace_m4_executor_implementation_blocker_integrated is True
    assert smoke["success"] is True
    assert smoke["blocker_status"] == "implementation_blocked_execution_disabled"
    assert smoke["real_executor_implementation_allowed_now"] is False
    assert smoke["real_execution_allowed_now"] is False
    assert smoke["accepted_for_future_executor_design"] is True
    assert smoke["command_planning_closed"] is True
    for text in (
        "M4 Executor Implementation Blocker Rollup / M4 执行器实现阻止汇总",
        "Implementation Blocked Execution Disabled / 实现被阻止且执行禁用",
        "Real Executor Implementation Allowed Now / 当前允许实现真实执行器",
        "Real Execution Allowed Now / 当前允许真实执行",
        "Required Before Implementation / 实现前必要项",
        "Current Blockers / 当前阻止项",
        "Strictly Forbidden Now / 当前严格禁止",
        "Public-safe Blocker Rollup Summary / 公开安全阻止汇总摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_future_executor_handoff_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    command_envelope = build_m4_future_executor_command_envelope_schema_stub()
    dry_receipt = build_m4_pre_execution_dry_command_receipt_stub()
    validation_matrix = build_m4_future_command_validation_matrix_stub()
    noop_contract = build_m4_noop_recovery_executor_contract_stub()
    entry_gate = M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=True
    )
    feature_flag = build_m4_recovery_executor_feature_flag_stub()
    confirmation_ui = build_m4_manual_operator_confirmation_ui_stub()
    audit_schema = build_m4_post_execution_audit_receipt_schema_stub()
    transition_schema = build_m4_post_execution_state_transition_schema_stub()
    acceptance_gate = build_m4_command_planning_acceptance_gate(
        command_envelope,
        dry_receipt,
        validation_matrix,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    closure = build_m4_command_planning_closure_record(
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        entry_gate,
        feature_flag,
        confirmation_ui,
        audit_schema,
        transition_schema,
    )
    blocker = build_m4_executor_implementation_blocker_rollup(
        closure,
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        feature_flag,
        confirmation_ui,
        entry_gate,
        audit_schema,
        transition_schema,
    )
    handoff = build_m4_future_executor_design_handoff(
        blocker,
        closure,
        acceptance_gate,
        validation_matrix,
        dry_receipt,
        command_envelope,
        noop_contract,
        feature_flag,
        confirmation_ui,
        entry_gate,
        audit_schema,
        transition_schema,
    )
    workspace = build_observer_workspace(
        playback,
        m4_future_executor_design_handoff=handoff,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_future_executor_design_handoff=handoff,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_future_executor_handoff_smoke_summary(
        playback,
        handoff,
    )
    smoke_markdown = render_workspace_m4_future_executor_handoff_smoke_markdown(smoke)

    assert workspace.workspace_m4_future_executor_handoff_integrated is True
    assert workspace.overview_includes_m4_future_executor_handoff is True
    assert workspace.diagnostics_include_m4_future_executor_handoff is True
    assert surface.workspace_m4_future_executor_handoff_integrated is True
    assert smoke["success"] is True
    assert smoke["handoff_status"] == (
        "ready_for_future_design_review_execution_disabled"
    )
    assert smoke["ready_for_future_design_review"] is True
    assert smoke["ready_for_executor_implementation"] is False
    assert smoke["ready_for_real_execution"] is False
    assert smoke["command_planning_closed"] is True
    assert smoke["implementation_blocked_now"] is True
    for text in (
        "M4 Future Executor Design Handoff / M4 未来执行器设计交接",
        "Ready for Future Design Review Execution Disabled / 已准备供未来设计审查但执行禁用",
        "Ready for Executor Implementation / 已准备实现执行器",
        "Ready for Real Execution / 已准备真实执行",
        "Handoff Evidence / 交接证据",
        "Future Phase Sequence Required / 未来必要阶段顺序",
        "Handoff Limitations / 交接限制",
        "Public-safe Handoff Summary / 公开安全交接摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_design_review_readiness_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    command_envelope = build_m4_future_executor_command_envelope_schema_stub()
    dry_receipt = build_m4_pre_execution_dry_command_receipt_stub()
    validation_matrix = build_m4_future_command_validation_matrix_stub()
    noop_contract = build_m4_noop_recovery_executor_contract_stub()
    entry_gate = M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=True
    )
    feature_flag = build_m4_recovery_executor_feature_flag_stub()
    confirmation_ui = build_m4_manual_operator_confirmation_ui_stub()
    audit_schema = build_m4_post_execution_audit_receipt_schema_stub()
    transition_schema = build_m4_post_execution_state_transition_schema_stub()
    acceptance = build_m4_command_planning_acceptance_gate(
        command_envelope, dry_receipt, validation_matrix, noop_contract,
        entry_gate, feature_flag, confirmation_ui, audit_schema, transition_schema,
    )
    closure = build_m4_command_planning_closure_record(
        acceptance, validation_matrix, dry_receipt, command_envelope,
        noop_contract, entry_gate, feature_flag, confirmation_ui,
        audit_schema, transition_schema,
    )
    blocker = build_m4_executor_implementation_blocker_rollup(
        closure, acceptance, validation_matrix, dry_receipt, command_envelope,
        noop_contract, feature_flag, confirmation_ui, entry_gate,
        audit_schema, transition_schema,
    )
    handoff = build_m4_future_executor_design_handoff(
        blocker, closure, acceptance, validation_matrix, dry_receipt,
        command_envelope, noop_contract, feature_flag, confirmation_ui,
        entry_gate, audit_schema, transition_schema,
    )
    gate = build_m4_design_review_readiness_gate(
        handoff, blocker, closure, acceptance, validation_matrix, dry_receipt,
        command_envelope, noop_contract, feature_flag, confirmation_ui,
        entry_gate, audit_schema, transition_schema,
    )
    workspace = build_observer_workspace(
        playback,
        m4_design_review_readiness_gate=gate,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_design_review_readiness_gate=gate,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_design_review_readiness_smoke_summary(
        playback,
        gate,
    )
    smoke_markdown = render_workspace_m4_design_review_readiness_smoke_markdown(smoke)

    assert workspace.workspace_m4_design_review_readiness_integrated is True
    assert workspace.overview_includes_m4_design_review_readiness is True
    assert workspace.diagnostics_include_m4_design_review_readiness is True
    assert surface.workspace_m4_design_review_readiness_integrated is True
    assert smoke["success"] is True
    assert smoke["readiness_status"] == "ready_for_design_review_execution_disabled"
    assert smoke["ready_for_design_review"] is True
    assert smoke["ready_for_executor_implementation"] is False
    assert smoke["ready_for_real_execution"] is False
    assert smoke["implementation_blocked_now"] is True
    assert smoke["execution_enabled_now"] is False
    for text in (
        "M4 Design Review Readiness Gate / M4 设计审查就绪闸门",
        "Ready for Design Review Execution Disabled / 已准备设计审查但执行禁用",
        "Ready for Executor Implementation / 已准备实现执行器",
        "Ready for Real Execution / 已准备真实执行",
        "Design Review Scope / 设计审查范围",
        "Explicit Non-goals / 明确非目标",
        "Public-safe Design Review Readiness Summary / 公开安全设计审查就绪摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=", "raw_model_output=", "private_notes", "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_design_review_closure_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    closure = M4DesignReviewClosureRecord(
        m4_design_review_closure_record_present=True,
        readiness_gate_valid=True,
        handoff_valid=True,
        blocker_rollup_valid=True,
        command_planning_closed=True,
        closure_evidence=(
            "m4_design_review_readiness_gate",
            "m4_future_executor_design_handoff",
        ),
        accepted_limitations=(
            "real_executor_not_implemented",
            "implementation_not_allowed_now",
        ),
        future_review_topics=(
            "feature_flag_registry_design",
            "no_side_effect_runtime_boundary",
        ),
        public_safe_design_review_closure_summary=(
            "M4 design review package is closed for future design review only. "
            "Executor implementation and real execution remain disabled."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        m4_design_review_closure_record=closure,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_design_review_closure_record=closure,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_m4_design_review_closure_smoke_summary(
        playback,
        closure,
    )
    smoke_markdown = render_workspace_m4_design_review_closure_smoke_markdown(
        smoke
    )

    assert workspace.workspace_m4_design_review_closure_integrated is True
    assert workspace.overview_includes_m4_design_review_closure is True
    assert workspace.diagnostics_include_m4_design_review_closure is True
    assert surface.workspace_m4_design_review_closure_integrated is True
    assert smoke["success"] is True
    assert smoke["closure_status"] == "closed_for_design_review_execution_disabled"
    assert smoke["design_review_package_closed"] is True
    assert smoke["ready_for_design_review"] is True
    assert smoke["ready_for_executor_implementation"] is False
    assert smoke["ready_for_real_execution"] is False
    assert smoke["implementation_blocked_now"] is True
    assert smoke["execution_enabled_now"] is False
    for text in (
        "M4 Design Review Closure / M4 设计审查封口",
        "Closed for Design Review Execution Disabled / 已封口供设计审查但执行禁用",
        "Design Review Package Closed / 设计审查包已封口",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future Review Topics / 未来审查主题",
        "Public-safe Design Review Closure Summary / 公开安全设计审查封口摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=", "raw_model_output=", "private_notes", "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_m4_executor_design_safety_milestone_is_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    closure = M4ExecutorDesignSafetyMilestoneClosure(
        m4_executor_design_safety_milestone_closure_present=True,
        required_closure_evidence=(
            "m4_design_review_closure",
            "m4_future_executor_design_handoff",
        ),
        accepted_non_goals=(
            "no_real_executor_implementation",
            "no_real_execution",
        ),
        future_review_entry_points=(
            "review_design_package",
            "review_runtime_no_side_effect_boundary",
        ),
        strictly_forbidden_now=(
            "provider_call",
            "command_execution",
        ),
        public_safe_milestone_closure_summary=(
            "M4 executor design safety milestone is closed for future review "
            "only. Executor implementation and real execution remain disabled."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        m4_executor_design_safety_milestone_closure=closure,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        m4_executor_design_safety_milestone_closure=closure,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = (
        build_workspace_m4_executor_design_safety_milestone_closure_smoke_summary(
            playback,
            closure,
        )
    )
    smoke_markdown = (
        render_workspace_m4_executor_design_safety_milestone_closure_smoke_markdown(
            smoke
        )
    )

    assert workspace.workspace_m4_executor_design_safety_milestone_closure_integrated is True
    assert workspace.overview_includes_m4_executor_design_safety_milestone_closure is True
    assert workspace.diagnostics_include_m4_executor_design_safety_milestone_closure is True
    assert surface.workspace_m4_executor_design_safety_milestone_closure_integrated is True
    assert smoke["success"] is True
    assert smoke["milestone_status"] == "closed_for_future_review_execution_disabled"
    assert smoke["m4_executor_design_safety_closed"] is True
    assert smoke["ready_for_future_design_review"] is True
    assert smoke["ready_for_executor_implementation"] is False
    assert smoke["ready_for_real_execution"] is False
    assert smoke["design_review_package_closed"] is True
    assert smoke["command_planning_closed"] is True
    assert smoke["implementation_blocked_now"] is True
    assert smoke["execution_enabled_now"] is False
    for text in (
        "M4 Executor Design Safety Milestone Closure / M4 执行器设计安全里程碑封口",
        "Closed for Future Review Execution Disabled / 已封口供未来审查但执行禁用",
        "Executor Design Safety Closed / 执行器设计安全已封口",
        "Required Closure Evidence / 必要封口证据",
        "Accepted Non-goals / 已接受非目标",
        "Future Review Entry Points / 未来审查入口",
        "Strictly Forbidden Now / 当前严格禁止",
        "Public-safe Milestone Closure Summary / 公开安全里程碑封口摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=", "raw_model_output=", "private_notes", "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_post_m4_transition_guard_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    guard = PostM4ExecutorTransitionGuard(
        post_m4_executor_transition_guard_present=True,
        guarded_boundaries=(
            "real_executor_implementation",
            "feature_flag_activation",
        ),
        allowed_next_work=(
            "observer_workspace_summary",
            "documentation_index",
        ),
        strictly_forbidden_now=(
            "provider_call",
            "command_execution",
        ),
        public_safe_transition_guard_summary=(
            "Post-M4 transition guard is active. Future implementation is "
            "blocked until explicit human design review and new phase authorization."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        post_m4_executor_transition_guard=guard,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        post_m4_executor_transition_guard=guard,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_post_m4_executor_transition_guard_smoke_summary(
        playback,
        guard,
    )
    smoke_markdown = render_workspace_post_m4_executor_transition_guard_smoke_markdown(
        smoke
    )

    assert workspace.workspace_post_m4_executor_transition_guard_integrated is True
    assert workspace.overview_includes_post_m4_executor_transition_guard is True
    assert workspace.diagnostics_include_post_m4_executor_transition_guard is True
    assert surface.workspace_post_m4_executor_transition_guard_integrated is True
    assert smoke["success"] is True
    assert smoke["transition_guard_status"] == (
        "future_implementation_blocked_pending_explicit_design_review"
    )
    assert smoke["m4_executor_design_safety_closed"] is True
    assert smoke["future_design_review_allowed"] is True
    assert smoke["executor_implementation_allowed_now"] is False
    assert smoke["real_execution_allowed_now"] is False
    assert smoke["explicit_human_design_review_required"] is True
    assert smoke["explicit_new_phase_authorization_required"] is True
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    assert smoke["implementation_permission_granted"] is False
    assert smoke["execution_permission_granted"] is False
    for text in (
        "Post-M4 Executor Transition Guard / M4 后执行器过渡保护",
        "Future Implementation Blocked Pending Explicit Design Review / 未来实现被阻止直到明确设计审查",
        "Executor Implementation Allowed Now / 当前允许实现执行器",
        "Real Execution Allowed Now / 当前允许真实执行",
        "Explicit Human Design Review Required / 需要明确人工设计审查",
        "Explicit New Phase Authorization Required / 需要明确新阶段授权",
        "Guarded Boundaries / 受保护边界",
        "Allowed Next Work / 允许的下一步工作",
        "Strictly Forbidden Now / 当前严格禁止",
        "Public-safe Transition Guard Summary / 公开安全过渡保护摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for output in (markdown, html, surface_markdown, surface_html, smoke_markdown):
        for marker in (
            "raw_provider_body=", "raw_model_output=", "private_notes", "secret_state",
        ):
            assert marker not in output
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_post_m4_allowed_work_registry_is_public_safe_and_visible(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    registry = PostM4AllowedWorkRegistry(
        post_m4_allowed_work_registry_present=True,
        allowed_work_categories=(
            "observer_workspace_summary",
            "documentation_index",
            "design_review_packet_export",
            "human_review_notes_placeholder",
            "non_executing_readiness_report",
            "public_safe_status_dashboard",
            "test_coverage_summary",
        ),
        forbidden_work_categories=(
            "real_executor_implementation",
            "feature_flag_activation",
            "manual_operator_confirmation_ui_implementation",
            "real_command_envelope_acceptance",
            "real_receipt_emission",
            "post_execution_state_transition",
            "production_state_write",
            "provider_call",
            "command_execution",
            "automatic_retry",
            "background_worker_execution",
        ),
        requires_explicit_new_phase_authorization_for=(
            "m5_executor_work",
            "feature_flag_registry_implementation",
            "manual_operator_confirmation_ui_implementation",
            "localhost_executor_dry_run",
            "real_receipt_emission",
            "post_execution_state_transition",
        ),
        public_safe_allowed_work_registry_summary=(
            "Only non-executing review and status work is allowed."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        post_m4_allowed_work_registry=registry,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        post_m4_allowed_work_registry=registry,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_post_m4_allowed_work_registry_smoke_summary(
        playback,
        registry,
    )
    smoke_markdown = render_workspace_post_m4_allowed_work_registry_smoke_markdown(
        smoke
    )

    assert workspace.workspace_post_m4_allowed_work_registry_integrated is True
    assert workspace.overview_includes_post_m4_allowed_work_registry is True
    assert workspace.diagnostics_include_post_m4_allowed_work_registry is True
    assert surface.workspace_post_m4_allowed_work_registry_integrated is True
    assert smoke["success"] is True
    assert smoke["registry_status"] == "non_executing_review_work_only"
    assert smoke["executor_implementation_allowed_now"] is False
    assert smoke["real_execution_allowed_now"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    for text in (
        "Post-M4 Allowed Work Registry / M4 后允许工作注册表",
        "Non-executing Review Work Only / 仅非执行审查工作",
        "Allowed Work Categories / 允许工作类别",
        "Forbidden Work Categories / 禁止工作类别",
        "Requires Explicit New Phase Authorization For / 需要明确新阶段授权",
        "Public-safe Allowed Work Registry Summary / 公开安全允许工作注册表摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_post_m4_design_review_packet_index_is_review_only(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    packet_index = PostM4DesignReviewPacketIndex(
        post_m4_design_review_packet_index_present=True,
        indexed_sections=(
            "post_m4_allowed_work_registry",
            "post_m4_executor_transition_guard",
        ),
        non_goals=(
            "no_file_export", "no_file_copy", "no_archive_creation",
            "no_upload", "no_email", "no_filesystem_search",
            "no_executor_implementation", "no_real_execution",
        ),
        allowed_next_review_uses=(
            "human_design_review_navigation",
            "workspace_summary_reference",
        ),
        public_safe_packet_index_summary=(
            "Public-safe non-executing design-review packet index."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        post_m4_design_review_packet_index=packet_index,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        post_m4_design_review_packet_index=packet_index,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_post_m4_design_review_packet_index_smoke_summary(
        playback,
        packet_index,
    )
    smoke_markdown = (
        render_workspace_post_m4_design_review_packet_index_smoke_markdown(smoke)
    )

    assert workspace.workspace_post_m4_design_review_packet_index_integrated is True
    assert workspace.overview_includes_post_m4_design_review_packet_index is True
    assert workspace.diagnostics_include_post_m4_design_review_packet_index is True
    assert surface.workspace_post_m4_design_review_packet_index_integrated is True
    assert smoke["success"] is True
    assert smoke["packet_index_status"] == (
        "indexed_for_non_executing_design_review"
    )
    assert smoke["packet_ready_for_human_design_review"] is True
    assert smoke["packet_ready_for_executor_implementation"] is False
    assert smoke["packet_ready_for_real_execution"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    for text in (
        "Post-M4 Design Review Packet Index / M4 后设计审查包索引",
        "Indexed for Non-executing Design Review / 已索引用于非执行设计审查",
        "Packet Ready for Human Design Review / 审查包已准备供人工设计审查",
        "Packet Ready for Executor Implementation / 审查包已准备实现执行器",
        "Packet Ready for Real Execution / 审查包已准备真实执行",
        "Indexed Sections / 已索引章节",
        "Non-goals / 非目标",
        "Allowed Next Review Uses / 允许的下一步审查用途",
        "Public-safe Packet Index Summary / 公开安全审查包索引摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated", "file_copy_performed", "archive_created",
        "upload_performed", "email_sent", "filesystem_search_performed",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def test_workspace_post_m4_documentation_readiness_is_review_only(
    tmp_path: Path,
) -> None:
    playback = _playback(tmp_path)
    closure = PostM4DocumentationReadinessClosure(
        post_m4_documentation_readiness_closure_present=True,
        closure_evidence=(
            "post_m4_design_review_packet_index",
            "post_m4_allowed_work_registry",
        ),
        accepted_non_goals=(
            "no_file_export", "no_file_copy", "no_archive_creation",
            "no_upload", "no_email", "no_filesystem_search",
            "no_executor_implementation", "no_real_execution",
            "no_m5_authorization",
        ),
        allowed_next_review_uses=(
            "human_design_review_navigation",
            "workspace_status_review",
        ),
        public_safe_documentation_readiness_summary=(
            "Documentation is closed for human review navigation only."
        ),
    )
    workspace = build_observer_workspace(
        playback,
        post_m4_documentation_readiness_closure=closure,
    )
    surface = build_gui_observer_workspace_surface_summary(
        playback,
        post_m4_documentation_readiness_closure=closure,
    )
    markdown = render_observer_workspace_markdown(workspace)
    html = render_observer_workspace_html(workspace)
    surface_markdown = render_gui_observer_workspace_surface_markdown(surface)
    surface_html = render_gui_observer_workspace_surface_html(surface)
    smoke = build_workspace_post_m4_documentation_readiness_smoke_summary(
        playback,
        closure,
    )
    smoke_markdown = render_workspace_post_m4_documentation_readiness_smoke_markdown(
        smoke
    )

    assert workspace.workspace_post_m4_documentation_readiness_integrated is True
    assert workspace.overview_includes_post_m4_documentation_readiness is True
    assert workspace.diagnostics_include_post_m4_documentation_readiness is True
    assert surface.workspace_post_m4_documentation_readiness_integrated is True
    assert smoke["success"] is True
    assert smoke["closure_status"] == "closed_for_human_review_navigation_only"
    assert smoke["documentation_packet_closed"] is True
    assert smoke["ready_for_human_review_navigation"] is True
    assert smoke["ready_for_file_export"] is False
    assert smoke["ready_for_executor_implementation"] is False
    assert smoke["ready_for_real_execution"] is False
    assert smoke["m5_or_future_executor_work_authorized_now"] is False
    for text in (
        "Post-M4 Documentation Readiness Closure / M4 后文档就绪封口",
        "Closed for Human Review Navigation Only / 已封口仅供人工审查导航",
        "Documentation Packet Closed / 文档包已封口",
        "Ready for Human Review Navigation / 已准备供人工审查导航",
        "Ready for File Export / 已准备文件导出",
        "Closure Evidence / 封口证据",
        "Accepted Non-goals / 已接受非目标",
        "Allowed Next Review Uses / 允许的下一步审查用途",
        "Public-safe Documentation Readiness Summary / 公开安全文档就绪摘要",
    ):
        assert text in markdown
        assert text in html
        assert text in surface_markdown
        assert text in surface_html
        assert text in smoke_markdown
    for key in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated", "file_export_performed",
        "file_copy_performed", "archive_created", "upload_performed",
        "email_sent", "filesystem_search_performed",
    ):
        assert smoke[key] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []


def _m3_recovery_workspace_inputs():
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)
    receipt = build_disabled_executor_invocation_receipt(command)
    report = build_recovery_chain_integrity_report(
        manifest,
        actions,
        plan,
        state,
        loaded_panel,
        preview,
        decision,
        eligibility,
        request,
        dry_run,
        contract,
        command,
        receipt,
    )
    policy = build_recovery_executor_enablement_policy(
        report,
        contract,
        dry_run,
        decision,
    )
    readiness = build_recovery_safety_readiness_rollup(
        report,
        policy,
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    matrix = build_recovery_failure_matrix()
    m3 = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    gate = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    return m3, gate


def _m3_recovery_closure_workspace_inputs():
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    command = build_disabled_recovery_executor_command(request, contract)
    receipt = build_disabled_executor_invocation_receipt(command)
    report = build_recovery_chain_integrity_report(
        manifest,
        actions,
        plan,
        state,
        loaded_panel,
        preview,
        decision,
        eligibility,
        request,
        dry_run,
        contract,
        command,
        receipt,
    )
    policy = build_recovery_executor_enablement_policy(
        report,
        contract,
        dry_run,
        decision,
    )
    readiness = build_recovery_safety_readiness_rollup(
        report,
        policy,
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    matrix = build_recovery_failure_matrix()
    m3 = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    gate = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    handoff = build_m3_recovery_handoff_summary(gate, m3, matrix, report)
    closure = build_m3_recovery_closure_record(
        handoff,
        gate,
        m3,
        matrix,
        report,
        policy,
    )
    constraints = build_future_recovery_executor_design_constraints(
        closure,
        handoff,
        policy,
        contract,
        matrix,
    )
    return closure, constraints


def _m4_recovery_planning_workspace_input() -> M4RecoveryExecutorPlanningManifest:
    return M4RecoveryExecutorPlanningManifest(
        m4_recovery_executor_planning_manifest_present=True,
        planning_status="planned_not_active_execution_disabled",
        m4_executor_active=False,
        execution_enabled_now=False,
        m3_closure_valid=True,
        future_constraints_valid=True,
        handoff_summary_valid=True,
        acceptance_gate_valid=True,
        planned_scope=("manual_operator_confirmed_localhost_retry",),
        non_goals=("automatic_retry",),
        required_gates=("explicit_executor_feature_flag",),
        first_future_slices=("manual feature flag parser",),
        public_safe_planning_summary=(
            "M4 recovery executor planning is recorded but inactive; "
            "execution remains disabled now."
        ),
    )


def _playback(
    tmp_path: Path,
    *,
    selected_timeline_index: int = 0,
):
    progress = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )
    return build_observer_playback_summary(
        progress,
        selected_timeline_index=selected_timeline_index,
        project_root=tmp_path,
    )


def _playback_with_human_labels(tmp_path: Path):
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["observer_narration"] = {
        "spectator_readability_label": "spectator-readable",
        "round_observer_beats": [
            {
                "beat_zh": "夜班柜员的说法和潮湿脚印需要继续核对。",
                "key_actions": ["ask_npc"],
            }
        ],
        "highlighted_npc_claim_moments": [
            {
                "npc_display_name": "夜班柜员",
                "claim_status_zh": "待核实",
                "related_clue": "wet-footprint",
                "summary": "夜班柜员的证词出现可追问的时间矛盾。",
            }
        ],
        "highlighted_clue_graph_moments": [
            {
                "relation_type": "challenges",
                "from_clue_id": "wet-footprint",
                "clue_label_zh": "潮湿脚印",
                "summary": "潮湿脚印挑战 NPC 说法。",
            }
        ],
        "observer_prose_summary_zh": "夜班柜员与潮湿脚印构成公开矛盾。",
    }
    run_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    return build_observer_playback_summary(progress, project_root=tmp_path)


def _forbidden_rendered(tmp_path: Path) -> str:
    output_dir = _completed_output(tmp_path)
    run_path = output_dir / "fog-hotel" / RUN_JSON_NAME
    payload = json.loads(run_path.read_text(encoding="utf-8"))
    payload["raw_provider_body"] = "secret"
    payload["raw_model_output"] = "secret"
    payload["observer_narration"]["observer_narration_summary"] = "private_notes"
    payload["highlighted_clue_graph_moments"] = ["secret_state_refs"]
    run_path.write_text(json.dumps(payload), encoding="utf-8")
    progress = build_gui_progress_summary(output_dir, project_root=tmp_path)
    playback = build_observer_playback_summary(progress, project_root=tmp_path)
    return json.dumps(playback.as_payload(), ensure_ascii=False, sort_keys=True)


def _completed_output(tmp_path: Path) -> Path:
    output_dir = tmp_path / "run"
    output_dir.mkdir()
    variant_dirs = [
        output_dir / "fog-hotel",
        output_dir / "locked-museum",
        output_dir / "midnight-train",
    ]
    for variant_dir in variant_dirs:
        variant_dir.mkdir()
    for artifact_name in (PREVIEW_MD_NAME, REPLAY_VIEWER_HTML_NAME, HTML_REPORT_NAME):
        (variant_dirs[0] / artifact_name).write_text("safe", encoding="utf-8")
    (variant_dirs[0] / RUN_JSON_NAME).write_text(
        json.dumps(
            {
                "observer_narration": {
                    "spectator_readability_label": "spectator-readable",
                    "observer_narration_summary": "Investigators pressed the witness.",
                    "observer_narration_summary_zh": "调查员追问证词，观战节奏清晰。",
                    "round_observer_beats": [
                        {"summary": "Round 1 witness pressure"},
                        {"summary": "Round 2 clue comparison"},
                    ],
                    "highlighted_investigator_actions": [
                        {"summary": "journalist compared the ledger"}
                    ],
                    "highlighted_npc_claim_moments": [
                        {"summary": "librarian contradicted the guard"}
                    ],
                    "highlighted_clue_graph_moments": [
                        {"summary": "wet footprint links to archive desk"}
                    ],
                }
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    for variant_dir in variant_dirs[1:]:
        (variant_dir / RUN_JSON_NAME).write_text("{}", encoding="utf-8")
    launcher_payload = {
        "launcher_completed": True,
        "gameplay_eval_completed": True,
        "provider_preset": "ollama-generate",
        "provider_model": "qwen2.5:1.5b",
        "players": 2,
        "max_rounds": 3,
        "completed_runs": 3,
        "success_rate": 1.0,
        "stop_reason_counts": {"max_rounds_reached": 3},
        "overall_depth_label": "good-demo-investigation",
        "continuity_depth_label": "continuity-supported",
        "npc_memory_depth_label": "npc-memory-good-demo",
        "clue_graph_depth_label": "clue-graph-good-demo",
        "artifact_paths": {
            "variant_outputs": [str(path) for path in variant_dirs],
        },
    }
    eval_payload = {
        "ok": True,
        "completed_runs": 3,
        "success_rate": 1.0,
        "variant_results": [
            {
                "variant": "fog-hotel",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "locked-museum",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "midnight-train",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
        ],
    }
    (output_dir / LAUNCHER_STATUS_JSON_NAME).write_text(
        json.dumps(launcher_payload),
        encoding="utf-8",
    )
    (output_dir / LAUNCHER_STATUS_MD_NAME).write_text("safe", encoding="utf-8")
    (output_dir / GAMEPLAY_EVAL_JSON_NAME).write_text(
        json.dumps(eval_payload),
        encoding="utf-8",
    )
    (output_dir / GAMEPLAY_EVAL_MD_NAME).write_text("safe", encoding="utf-8")
    return output_dir


def _completed_output_with_start_here(tmp_path: Path) -> Path:
    output_dir = _completed_output(tmp_path)
    (output_dir / "observer-start-here-preview.html").write_text(
        "<section>Observer Start Here / 观战入口页</section>",
        encoding="utf-8",
    )
    (output_dir / "observer-start-here-preview.md").write_text(
        "Observer Start Here / 观战入口页",
        encoding="utf-8",
    )
    return output_dir


def _completed_output_with_readme(tmp_path: Path) -> Path:
    output_dir = _completed_output_with_start_here(tmp_path)
    (output_dir / "observer-run-readme-preview.html").write_text(
        "<section>Observer Run README / 观战运行说明</section>",
        encoding="utf-8",
    )
    (output_dir / "observer-run-readme-preview.md").write_text(
        "Observer Run README / 观战运行说明",
        encoding="utf-8",
    )
    return output_dir
