from __future__ import annotations

import json
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_gui_progress_summary import (
    build_gui_progress_summary,
    render_progress_text,
)
from coc_runner.application.ai_sandbox_local_scenario_pack import (
    build_sample_local_scenario_pack,
    write_local_scenario_pack,
)
from scripts.run_ai_sandbox_cyber_cricket_gui import (
    DEFAULT_PROVIDER_MODEL,
    DEFAULT_PROVIDER_PRESET,
    GUI_SMOKE_JSON_NAME,
    GUI_SMOKE_MD_NAME,
    OBSERVER_DASHBOARD_SMOKE_JSON_NAME,
    OBSERVER_DASHBOARD_SMOKE_MD_NAME,
    OBSERVER_DASHBOARD_COMPACT_SMOKE_JSON_NAME,
    OBSERVER_DASHBOARD_COMPACT_SMOKE_MD_NAME,
    OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_JSON_NAME,
    OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_MD_NAME,
    OBSERVER_DASHBOARD_HTML_SECTION_PREVIEW_NAME,
    OBSERVER_ARTIFACT_INDEX_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_INDEX_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_INDEX_PREVIEW_NAME,
    OBSERVER_ARTIFACT_TOC_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_TOC_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_TOC_PREVIEW_NAME,
    OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_MAP_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_MAP_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_MAP_PREVIEW_NAME,
    OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_QUICK_FIND_PREVIEW_NAME,
    OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_NAVIGATOR_PREVIEW_NAME,
    OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_BREADCRUMBS_PREVIEW_NAME,
    OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_GUIDED_TOUR_SMOKE_JSON_NAME,
    OBSERVER_GUIDED_TOUR_SMOKE_MD_NAME,
    OBSERVER_GUIDED_TOUR_PREVIEW_NAME,
    OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_HOME_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_HOME_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_HOME_PREVIEW_NAME,
    OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_BADGES_SMOKE_JSON_NAME,
    OBSERVER_ARTIFACT_BADGES_SMOKE_MD_NAME,
    OBSERVER_ARTIFACT_BADGES_PREVIEW_NAME,
    OBSERVER_WORKSPACE_SMOKE_JSON_NAME,
    OBSERVER_WORKSPACE_SMOKE_MD_NAME,
    OBSERVER_WORKSPACE_PREVIEW_NAME,
    OBSERVER_WORKSPACE_DEFAULT_SMOKE_JSON_NAME,
    OBSERVER_WORKSPACE_DEFAULT_SMOKE_MD_NAME,
    OBSERVER_WORKSPACE_DEFAULT_PREVIEW_NAME,
    OPERATOR_RUN_RECOVERY_SMOKE_JSON_NAME,
    OPERATOR_RUN_RECOVERY_SMOKE_MD_NAME,
    OPERATOR_RUN_RECOVERY_PREVIEW_NAME,
    WORKSPACE_RECOVERY_INTEGRATION_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_INTEGRATION_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_INTEGRATION_PREVIEW_NAME,
    OPERATOR_RECOVERY_ACTIONS_SMOKE_JSON_NAME,
    OPERATOR_RECOVERY_ACTIONS_SMOKE_MD_NAME,
    OPERATOR_RECOVERY_ACTIONS_PREVIEW_NAME,
    WORKSPACE_RECOVERY_ACTIONS_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_ACTIONS_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_ACTIONS_PREVIEW_NAME,
    RECOVERY_ACTION_PLANNER_SMOKE_JSON_NAME,
    RECOVERY_ACTION_PLANNER_SMOKE_MD_NAME,
    RECOVERY_ACTION_PLANNER_PREVIEW_NAME,
    WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_PLAN_PREVIEW_NAME,
    RECOVERY_STATE_PERSISTENCE_SMOKE_JSON_NAME,
    RECOVERY_STATE_PERSISTENCE_SMOKE_MD_NAME,
    RECOVERY_STATE_PERSISTENCE_PREVIEW_NAME,
    LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_JSON_NAME,
    LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_MD_NAME,
    LOADED_RECOVERY_STATE_WORKSPACE_PREVIEW_NAME,
    RECOVERY_CONFIRMATION_PREVIEW_SMOKE_JSON_NAME,
    RECOVERY_CONFIRMATION_PREVIEW_SMOKE_MD_NAME,
    RECOVERY_CONFIRMATION_PREVIEW_NAME,
    RECOVERY_CONFIRMATION_DECISION_SMOKE_JSON_NAME,
    RECOVERY_CONFIRMATION_DECISION_SMOKE_MD_NAME,
    RECOVERY_CONFIRMATION_DECISION_PREVIEW_NAME,
    RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_JSON_NAME,
    RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_MD_NAME,
    RECOVERY_EXECUTION_ELIGIBILITY_PREVIEW_NAME,
    WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_ELIGIBILITY_PREVIEW_NAME,
    RECOVERY_EXECUTION_REQUEST_SMOKE_JSON_NAME,
    RECOVERY_EXECUTION_REQUEST_SMOKE_MD_NAME,
    RECOVERY_EXECUTION_REQUEST_PREVIEW_NAME,
    RECOVERY_EXECUTION_DRY_RUN_SMOKE_JSON_NAME,
    RECOVERY_EXECUTION_DRY_RUN_SMOKE_MD_NAME,
    RECOVERY_EXECUTION_DRY_RUN_PREVIEW_NAME,
    WORKSPACE_RECOVERY_DRY_RUN_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_DRY_RUN_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_DRY_RUN_PREVIEW_NAME,
    RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME,
    RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_MD_NAME,
    RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_PREVIEW_NAME,
    WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_PREVIEW_NAME,
    DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_JSON_NAME,
    DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_MD_NAME,
    DISABLED_RECOVERY_EXECUTOR_COMMAND_PREVIEW_NAME,
    WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_JSON_NAME,
    WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_MD_NAME,
    WORKSPACE_DISABLED_RECOVERY_EXECUTOR_PREVIEW_NAME,
    DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_JSON_NAME,
    DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_MD_NAME,
    DISABLED_EXECUTOR_INVOCATION_RECEIPT_PREVIEW_NAME,
    WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_JSON_NAME,
    WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_MD_NAME,
    WORKSPACE_DISABLED_INVOCATION_RECEIPT_PREVIEW_NAME,
    RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME,
    RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME,
    RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME,
    WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME,
    WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME,
    WORKSPACE_RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME,
    RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME,
    RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME,
    RECOVERY_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME,
    WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME,
    WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME,
    WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME,
    RECOVERY_SAFETY_READINESS_SMOKE_JSON_NAME,
    RECOVERY_SAFETY_READINESS_SMOKE_MD_NAME,
    RECOVERY_SAFETY_READINESS_PREVIEW_NAME,
    RECOVERY_FAILURE_MATRIX_SMOKE_JSON_NAME,
    RECOVERY_FAILURE_MATRIX_SMOKE_MD_NAME,
    RECOVERY_FAILURE_MATRIX_PREVIEW_NAME,
    M3_RECOVERY_READINESS_SMOKE_JSON_NAME,
    M3_RECOVERY_READINESS_SMOKE_MD_NAME,
    M3_RECOVERY_READINESS_PREVIEW_NAME,
    WORKSPACE_M3_RECOVERY_READINESS_SMOKE_JSON_NAME,
    WORKSPACE_M3_RECOVERY_READINESS_SMOKE_MD_NAME,
    WORKSPACE_M3_RECOVERY_READINESS_PREVIEW_NAME,
    M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_JSON_NAME,
    M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_MD_NAME,
    M3_RECOVERY_ACCEPTANCE_GATE_PREVIEW_NAME,
    WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_JSON_NAME,
    WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_MD_NAME,
    WORKSPACE_M3_RECOVERY_ACCEPTANCE_PREVIEW_NAME,
    M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_JSON_NAME,
    M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_MD_NAME,
    M3_RECOVERY_HANDOFF_SUMMARY_PREVIEW_NAME,
    M3_RECOVERY_CLOSURE_RECORD_SMOKE_JSON_NAME,
    M3_RECOVERY_CLOSURE_RECORD_SMOKE_MD_NAME,
    M3_RECOVERY_CLOSURE_RECORD_PREVIEW_NAME,
    FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_JSON_NAME,
    FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_MD_NAME,
    FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_PREVIEW_NAME,
    WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_JSON_NAME,
    WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_MD_NAME,
    WORKSPACE_M3_CLOSURE_CONSTRAINTS_PREVIEW_NAME,
    M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_JSON_NAME,
    M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_MD_NAME,
    M4_RECOVERY_EXECUTOR_PLANNING_PREVIEW_NAME,
    WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_JSON_NAME,
    WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_MD_NAME,
    WORKSPACE_M4_RECOVERY_PLANNING_PREVIEW_NAME,
    M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_JSON_NAME,
    M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_MD_NAME,
    M4_RECOVERY_EXECUTOR_ENTRY_GATE_PREVIEW_NAME,
    M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_JSON_NAME,
    M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_MD_NAME,
    M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_JSON_NAME,
    M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_MD_NAME,
    WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_JSON_NAME,
    WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_MD_NAME,
    WORKSPACE_M4_ACTIVATION_STUBS_PREVIEW_NAME,
    M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME,
    M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME,
    M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME,
    WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME,
    WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME,
    WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME,
    M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_JSON_NAME,
    M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_MD_NAME,
    M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_PREVIEW_NAME,
    WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_JSON_NAME,
    WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_MD_NAME,
    WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_PREVIEW_NAME,
    M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_JSON_NAME,
    M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_MD_NAME,
    M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_PREVIEW_NAME,
    WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_JSON_NAME,
    WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_MD_NAME,
    WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_PREVIEW_NAME,
    M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME,
    M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME,
    M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME,
    WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME,
    WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME,
    WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME,
    M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_JSON_NAME,
    M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_MD_NAME,
    M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_PREVIEW_NAME,
    WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_JSON_NAME,
    WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_MD_NAME,
    WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_PREVIEW_NAME,
    M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME,
    M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME,
    M4_FUTURE_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME,
    WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME,
    WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME,
    WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME,
    M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_JSON_NAME,
    M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_MD_NAME,
    M4_COMMAND_PLANNING_ACCEPTANCE_GATE_PREVIEW_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_JSON_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_MD_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_PREVIEW_NAME,
    M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME,
    M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME,
    M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME,
    WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME,
    M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME,
    M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME,
    M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME,
    WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME,
    WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME,
    WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME,
    M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_JSON_NAME,
    M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_MD_NAME,
    M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_PREVIEW_NAME,
    WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_JSON_NAME,
    WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_MD_NAME,
    WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_PREVIEW_NAME,
    M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_JSON_NAME,
    M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_MD_NAME,
    M4_DESIGN_REVIEW_READINESS_GATE_PREVIEW_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_JSON_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_MD_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_READINESS_PREVIEW_NAME,
    M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME,
    M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME,
    M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME,
    WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME,
    M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME,
    M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME,
    M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME,
    WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME,
    WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME,
    WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME,
    POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME,
    POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME,
    POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME,
    WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME,
    WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME,
    WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME,
    POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME,
    POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME,
    POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME,
    WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME,
    WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME,
    WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME,
    POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME,
    POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME,
    POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME,
    WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME,
    WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME,
    WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME,
    POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_JSON_NAME,
    POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_MD_NAME,
    POST_M4_DOCUMENTATION_READINESS_CLOSURE_PREVIEW_NAME,
    WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_JSON_NAME,
    WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_MD_NAME,
    WORKSPACE_POST_M4_DOCUMENTATION_READINESS_PREVIEW_NAME,
    POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_JSON_NAME,
    POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_MD_NAME,
    POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_PREVIEW_NAME,
    OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_JSON_NAME,
    OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_MD_NAME,
    OBSERVER_RUN_BUNDLE_MANIFEST_PREVIEW_NAME,
    OBSERVER_START_HERE_SMOKE_JSON_NAME,
    OBSERVER_START_HERE_SMOKE_MD_NAME,
    OBSERVER_START_HERE_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_START_HERE_ENTRYPOINT_SMOKE_MD_NAME,
    OBSERVER_START_HERE_PREVIEW_MD_NAME,
    OBSERVER_START_HERE_PREVIEW_NAME,
    OBSERVER_HANDOFF_SUMMARY_SMOKE_JSON_NAME,
    OBSERVER_HANDOFF_SUMMARY_SMOKE_MD_NAME,
    OBSERVER_HANDOFF_SUMMARY_PREVIEW_NAME,
    OBSERVER_RUN_README_SMOKE_JSON_NAME,
    OBSERVER_RUN_README_SMOKE_MD_NAME,
    OBSERVER_RUN_README_PREVIEW_MD_NAME,
    OBSERVER_RUN_README_PREVIEW_NAME,
    OBSERVER_README_ENTRYPOINT_SMOKE_JSON_NAME,
    OBSERVER_README_ENTRYPOINT_SMOKE_MD_NAME,
    STATUS_JSON_NAME,
    CyberCricketGuiConfig,
    CyberCricketGuiState,
    CyberCricketGuiStatus,
    EXE_REAL_RUN_SMOKE_JSON_NAME,
    EXE_REAL_RUN_SMOKE_MD_NAME,
    build_launcher_command,
    gui_ux_copy,
    human_status_summary,
    is_safe_local_artifact_path,
    open_local_artifact,
    open_local_artifact_with_message,
    parse_launcher_status,
    public_safe_archetype_hints,
    resolve_launcher_python_executable,
    resolve_project_root,
    run_exe_real_run_smoke,
    run_headless_smoke,
    validate_gui_config,
    variant_args_for_choice,
)


def test_gui_config_defaults_to_ollama_qwen_zh_cn() -> None:
    config = CyberCricketGuiConfig()

    assert config.provider_preset == DEFAULT_PROVIDER_PRESET
    assert config.provider_model == DEFAULT_PROVIDER_MODEL
    assert config.display_locale == "zh-CN"
    assert config.players == 2
    assert config.max_rounds == 5
    assert config.variant_choice == "all-three"


def test_gui_has_human_readable_title_and_chinese_description() -> None:
    copy = gui_ux_copy()

    assert copy["window_title"] == "CoC Cyber-cricket Dev Launcher"
    assert "克苏鲁跑团塞博斗蛐蛐启动器" in str(copy["hero_title"])
    assert "选择 demo 团本" in str(copy["hero_description"])
    assert "Dev-only" in str(copy["safety_banner"])


def test_gui_safety_banner_is_visible_and_readable() -> None:
    banner = str(gui_ux_copy()["safety_banner"])

    assert "localhost provider only" in banner
    assert "raw_provider_body_persisted=false" in banner
    assert "No production DB" in banner
    assert "No canonical mutation" in banner
    assert "No review enqueue" in banner
    assert "No table-loop" in banner
    assert "No behavior memory update" in banner


def test_gui_scenario_labels_are_human_readable() -> None:
    labels = gui_ux_copy()["scenario_labels"]

    assert labels["all-three"] == "All three demo scenarios / 三个 demo 团本全跑"
    assert labels["fog-hotel"] == "Fog Hotel / 雾中旅馆"
    assert labels["locked-museum"] == "Locked Museum / 锁闭博物馆"
    assert labels["midnight-train"] == "Midnight Train / 午夜列车"
    assert "not bundled copyrighted scenarios" in str(gui_ux_copy()["scenario_help"])


def test_gui_start_and_artifact_button_labels_are_human_readable() -> None:
    copy = gui_ux_copy()
    artifact_labels = copy["artifact_button_labels"]
    preset_labels = copy["preset_action_labels"]

    assert "开始塞博斗蛐蛐" in str(copy["start_button_label"])
    assert preset_labels["save"] == "Save Preset / 保存预设"
    assert preset_labels["load"] == "Load Preset / 读取预设"
    assert preset_labels["reset"] == "Reset Defaults / 恢复默认"
    assert "打开输出目录" in artifact_labels["output_folder"]
    assert "打开状态说明" in artifact_labels["launcher_status_md"]
    assert "打开跑团战报" in artifact_labels["gameplay_depth_eval_md"]
    assert "打开预览" in artifact_labels["preview_md"]
    assert "打开回放" in artifact_labels["replay_viewer_html"]
    assert "打开 HTML 报告" in artifact_labels["html_report"]


def test_gui_progress_panel_labels_are_human_readable() -> None:
    labels = gui_ux_copy()["progress_panel_labels"]

    assert labels["live_progress"] == "Live Progress / 实时进度"
    assert labels["observer_timeline"] == "Observer Timeline / 观战时间线"
    assert labels["quality_summary"] == "Quality Summary / 调查质量摘要"
    assert labels["observer_playback"] == "Observer Playback / 观战回放"
    assert labels["timeline"] == "Timeline / 时间线"
    assert labels["selected_beat"] == "Selected Beat / 当前片段"
    assert labels["investigator_highlights"] == "Investigator Highlights / 调查员高光"
    assert labels["npc_claim_highlights"] == "NPC Claim Highlights / NPC 证词高光"
    assert labels["clue_highlights"] == "Clue Highlights / 线索高光"
    assert labels["narration"] == "Narration / 观战叙事"
    assert labels["replay_filters"] == "Replay Filters / 回放筛选"
    assert labels["search"] == "Search / 搜索"
    assert labels["all"] == "All / 全部"
    assert labels["investigator_actions"] == "Investigator Actions / 调查员行动"
    assert labels["npc_claims"] == "NPC Claims / NPC 证词"
    assert labels["clues"] == "Clues / 线索"
    assert labels["artifacts"] == "Artifacts / 产物"
    assert labels["matches"] == "Matches / 命中"
    assert labels["no_matches"] == "No matches / 无命中"
    assert labels["search_results"] == "Search Results / 搜索结果"
    assert labels["jump_to_match"] == "Jump to Match / 跳转到命中"
    assert labels["selected_result"] == "Selected Result / 当前命中"
    assert labels["category_counts"] == "Category Counts / 分类计数"
    assert labels["target_timeline_index"] == (
        "Target Timeline Index / 目标时间线索引"
    )
    assert labels["result_source"] == "Result Source / 命中来源"
    assert labels["session_outline"] == "Session Outline / 跑团章节目录"
    assert labels["outline_groups"] == "Outline Groups / 目录分组"
    assert labels["scenario"] == "Scenario / 场景"
    assert labels["rounds"] == "Rounds / 回合"
    assert labels["group_count"] == "Group Count / 分组数量"
    assert labels["representative_excerpt"] == (
        "Representative Excerpt / 代表摘录"
    )
    assert labels["timeline_indices"] == "Timeline Indices / 时间线索引"
    assert labels["selected_group"] == "Selected Group / 当前分组"
    assert labels["outline_navigation"] == "Outline Navigation / 目录导航"
    assert labels["jump_to_group_beat"] == "Jump to Group Beat / 跳转到分组节拍"
    assert labels["previous_group"] == "Previous Group / 上一分组"
    assert labels["next_group"] == "Next Group / 下一分组"
    assert labels["expanded_groups"] == "Expanded Groups / 展开分组"
    assert labels["collapsed_groups"] == "Collapsed Groups / 折叠分组"
    assert labels["member_preview"] == "Member Preview / 条目预览"
    assert labels["group_search_context"] == (
        "Group Search Context / 分组搜索上下文"
    )
    assert labels["related_artifacts"] == "Related Artifacts / 相关产物"
    assert labels["open_safe_artifact"] == "Open Safe Artifact / 打开安全产物"
    assert labels["artifact_links"] == "Artifact Links / 产物链接"
    assert labels["replay_viewer"] == "Replay Viewer / 回放页面"
    assert labels["html_report"] == "HTML Report / HTML 报告"
    assert labels["preview_markdown"] == "Preview Markdown / 预览 Markdown"
    assert labels["gameplay_eval"] == "Gameplay Eval / 跑团评估"
    assert labels["launcher_status"] == "Launcher Status / 启动器状态"
    assert labels["output_folder"] == "Output Folder / 输出目录"
    assert labels["variant_run_json"] == "Variant Run JSON / 变体运行 JSON"
    assert labels["no_related_artifacts"] == "No related artifacts / 无相关产物"
    assert labels["command_palette"] == "Command Palette / 命令面板"
    assert labels["available_commands"] == "Available Commands / 可用命令"
    assert labels["command_id"] == "Command ID / 命令 ID"
    assert labels["command_label"] == "Command Label / 命令名称"
    assert labels["command_target"] == "Command Target / 命令目标"
    assert labels["command_kind"] == "Command Kind / 命令类型"
    assert labels["search_commands"] == "Search Commands / 搜索命令"
    assert labels["navigation_commands"] == "Navigation Commands / 导航命令"
    assert labels["artifact_commands"] == "Artifact Commands / 产物命令"
    assert labels["filter_commands"] == "Filter Commands / 筛选命令"
    assert labels["no_command_executed"] == "No command executed / 未执行命令"
    assert labels["observer_workspace"] == "Observer Workspace / 观战工作区"
    assert labels["workspace_preview"] == "Workspace Preview / 工作区预览"
    assert labels["active_panel"] == "Active Panel / 当前面板"
    assert labels["previewed_command"] == "Previewed Command / 预览命令"
    assert labels["previewed_result"] == "Previewed Result / 预览结果"
    assert labels["selected_timeline_beat"] == (
        "Selected Timeline Beat / 当前时间线节拍"
    )
    assert labels["selected_search_result"] == "Selected Search Result / 当前搜索结果"
    assert labels["selected_outline_group"] == "Selected Outline Group / 当前目录分组"
    assert labels["selected_artifact"] == "Selected Artifact / 当前产物"
    assert labels["active_filter"] == "Active Filter / 当前筛选"
    assert labels["preview_only"] == "Preview Only / 仅预览"
    assert labels["workspace_presets"] == "Workspace Presets / 工作区预设"
    assert labels["recommended_presets"] == "Recommended Presets / 推荐预设"
    assert labels["preset_id"] == "Preset ID / 预设 ID"
    assert labels["preset_label"] == "Preset Label / 预设名称"
    assert labels["preset_preview"] == "Preset Preview / 预设预览"
    assert labels["investigation_overview"] == "Investigation Overview / 调查总览"
    assert labels["npc_pressure"] == "NPC Pressure / NPC 压力线"
    assert labels["clue_board"] == "Clue Board / 线索板"
    assert labels["artifact_review"] == "Artifact Review / 产物复查"
    assert labels["narration_recap"] == "Narration Recap / 叙事回顾"
    assert labels["no_preset_applied"] == "No preset applied / 未应用预设"
    assert labels["observer_dashboard"] == "Observer Dashboard / 观战仪表盘"
    assert labels["dashboard_summary"] == "Dashboard Summary / 仪表盘摘要"
    assert labels["current_preset"] == "Current Preset / 当前预设"
    assert labels["current_command"] == "Current Command / 当前命令"
    assert labels["selected_search"] == "Selected Search / 当前搜索"
    assert labels["safety_banner"] == "Safety Banner / 安全边界提示"
    assert labels["dashboard_compact_view"] == (
        "Dashboard Compact View / 仪表盘紧凑视图"
    )
    assert labels["status_strip"] == "Status Strip / 状态条"
    assert labels["preset_card"] == "Preset Card / 预设卡片"
    assert labels["active_panel_card"] == "Active Panel Card / 当前面板卡片"
    assert labels["selected_item_card"] == "Selected Item Card / 当前项目卡片"
    assert labels["quick_commands"] == "Quick Commands / 快捷命令"
    assert labels["related_artifacts_card"] == (
        "Related Artifacts Card / 相关产物卡片"
    )
    assert labels["outline_minimap"] == "Outline Mini-map / 目录小地图"
    assert labels["safety_banner_card"] == "Safety Banner Card / 安全边界卡片"
    assert labels["observer_artifact_index"] == "Observer Artifact Index / 观战产物索引"
    assert labels["open_first"] == "Open First / 优先打开"
    assert labels["recommended_artifact"] == "Recommended Artifact / 推荐产物"
    assert labels["dashboard_report"] == "Dashboard Report / 仪表盘报告"
    assert labels["run_json"] == "Run JSON / 运行 JSON"
    assert labels["artifact_count"] == "Artifact Count / 产物数量"
    assert labels["safe_local_artifact"] == "Safe Local Artifact / 安全本地产物"


def test_gui_source_uses_one_five_section_observer_workspace() -> None:
    source = Path(
        "scripts/run_ai_sandbox_cyber_cricket_gui.py"
    ).read_text(encoding="utf-8")

    assert "ttk.Notebook(workspace_frame)" in source
    for label in (
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
    ):
        assert label in source
    assert "build_observer_workspace(" in source
    assert "recovery_action_plan," in source
    assert "render_observer_workspace_markdown(observer_workspace)" in source
    assert "Recommended Workspace / 推荐工作区" in source
    assert "Operator Surface / 操作员界面" in source
    assert "GUI Landing / GUI 默认入口" in source


def test_gui_copy_recommends_observer_workspace_as_operator_surface() -> None:
    recommendation = gui_ux_copy()["recommended_operator_surface"]

    assert recommendation["gui_recommended_surface_id"] == "observer_workspace"
    assert recommendation["gui_landing_artifact_id"] == "artifact_home_html"
    assert recommendation["exported_entrypoint_artifact_id"] == "start_here_html"
    assert recommendation["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert recommendation["default_section_id"] == "overview"


def test_gui_investigator_role_options_are_public_safe_and_bilingual() -> None:
    copy = gui_ux_copy()
    role_options = copy["investigator_role_options"]

    assert "Journalist / 记者" in role_options
    assert "Doctor / 医生" in role_options
    assert "Detective / 侦探" in role_options
    assert "Professor / 教授" in role_options


def test_gui_sections_group_human_workflow() -> None:
    sections = gui_ux_copy()["section_labels"]

    assert sections == [
        "Model / 模型",
        "Scenario / 团本",
        "Investigators / 调查员",
        "Run / 运行",
        "Results / 结果",
        "Observer Workspace / 观战工作区",
        "Overview / 总览",
        "Replay / 回放",
        "Search & Outline / 搜索与大纲",
        "Diagnostics / 诊断",
        "Advanced / Export / 高级与导出",
    ]


def test_gui_source_includes_observer_playback_controls() -> None:
    source = Path("scripts/run_ai_sandbox_cyber_cricket_gui.py").read_text(
        encoding="utf-8"
    )

    assert "Observer Playback / 观战回放" in source
    assert "Timeline / 时间线" in source
    assert "Selected Beat / 当前片段" in source
    assert "Investigator Highlights / 调查员高光" in source
    assert "NPC Claim Highlights / NPC 证词高光" in source
    assert "Clue Highlights / 线索高光" in source
    assert "Narration / 观战叙事" in source
    assert "Replay Filters / 回放筛选" in source
    assert "Search / 搜索" in source
    assert "Matches / 命中" in source
    assert "No matches / 无命中" in source
    assert "Search Results / 搜索结果" in source
    assert "Jump to Match / 跳转到命中" in source
    assert "Selected Result / 当前命中" in source
    assert "Category Counts / 分类计数" in source
    assert "Target Timeline Index / 目标时间线索引" in source
    assert "Session Outline / 跑团章节目录" in source
    assert "Outline Groups / 目录分组" in source
    assert "Representative Excerpt / 代表摘录" in source
    assert "Selected Group / 当前分组" in source
    assert "Outline Navigation / 目录导航" in source
    assert "Jump to Group Beat / 跳转到分组节拍" in source
    assert "Previous Group / 上一分组" in source
    assert "Next Group / 下一分组" in source
    assert "Expanded Groups / 展开分组" in source
    assert "Collapsed Groups / 折叠分组" in source
    assert "Member Preview / 条目预览" in source
    assert "Group Search Context / 分组搜索上下文" in source
    assert "Related Artifacts / 相关产物" in source
    assert "Open Safe Artifact / 打开安全产物" in source
    assert "Artifact Links / 产物链接" in source
    assert "Replay Viewer / 回放页面" in source
    assert "HTML Report / HTML 报告" in source
    assert "Preview Markdown / 预览 Markdown" in source
    assert "Gameplay Eval / 跑团评估" in source
    assert "Launcher Status / 启动器状态" in source
    assert "Output Folder / 输出目录" in source
    assert "Variant Run JSON / 变体运行 JSON" in source
    assert "Command Palette / 命令面板" in source
    assert "Available Commands / 可用命令" in source
    assert "Command ID / 命令 ID" in source
    assert "Command Label / 命令名称" in source
    assert "Command Target / 命令目标" in source
    assert "Search Commands / 搜索命令" in source
    assert "Navigation Commands / 导航命令" in source
    assert "Artifact Commands / 产物命令" in source
    assert "Filter Commands / 筛选命令" in source
    assert "No command executed / 未执行命令" in source
    assert "Observer Workspace / 观战工作区" in source
    assert "Workspace Preview / 工作区预览" in source
    assert "Active Panel / 当前面板" in source
    assert "Previewed Command / 预览命令" in source
    assert "Previewed Result / 预览结果" in source
    assert "Selected Timeline Beat / 当前时间线节拍" in source
    assert "Selected Search Result / 当前搜索结果" in source
    assert "Selected Outline Group / 当前目录分组" in source
    assert "Selected Artifact / 当前产物" in source
    assert "Active Filter / 当前筛选" in source
    assert "Preview Only / 仅预览" in source
    assert "Workspace Presets / 工作区预设" in source
    assert "Recommended Presets / 推荐预设" in source
    assert "Preset ID / 预设 ID" in source
    assert "Preset Label / 预设名称" in source
    assert "Preset Preview / 预设预览" in source
    assert "Investigation Overview / 调查总览" in source
    assert "NPC Pressure / NPC 压力线" in source
    assert "Clue Board / 线索板" in source
    assert "Artifact Review / 产物复查" in source
    assert "Narration Recap / 叙事回顾" in source
    assert "No preset applied / 未应用预设" in source
    assert "Live Progress / 实时进度" in source
    assert "Observer Timeline / 观战时间线" in source
    assert "Quality Summary / 调查质量摘要" in source
    assert "production_db_service" not in source
    assert "review_service" not in source
    assert "approve_service" not in source
    assert "table_loop_service" not in source


def test_gui_copy_exposes_local_scenario_pack_controls() -> None:
    copy = gui_ux_copy()
    labels = copy["scenario_pack_labels"]

    assert labels["section"] == "Local scenario pack / 本地团本 JSON"
    assert labels["editor_section"] == "Local scenario pack editor / 本地团本公开字段编辑"
    assert labels["demo_scenarios"] == "Demo scenarios / Demo 团本"
    assert labels["load"] == "Load Scenario Pack / 读取团本 JSON"
    assert labels["clear"] == "Clear Scenario Pack / 清除团本"
    assert labels["title_zh"] == "Chinese scenario title / 中文团本标题"
    assert labels["location_label_zh"] == "Chinese location label / 中文地点标签"
    assert labels["npc_public_labels"] == "NPC public labels"
    assert labels["clue_public_labels"] == "Clue public labels"
    assert labels["clue_seeds"] == "Clue seeds"
    assert "scenario_pack_path" in copy["scenario_pack_editor_fields"]
    assert "scenario_title_zh" in copy["scenario_pack_editor_fields"]
    assert "clue_public_labels" in copy["scenario_pack_editor_fields"]


def test_gui_config_rejects_remote_provider_url(tmp_path: Path) -> None:
    config = _config(tmp_path, base_url="https://example.com/api/generate")

    assert validate_gui_config(config) == "non_localhost_provider_forbidden"


def test_gui_config_rejects_output_traversal(tmp_path: Path) -> None:
    config = _config(tmp_path, output_dir=Path("build-artifacts") / ".." / "escape")

    assert validate_gui_config(config) == "output_traversal_rejected"


def test_gui_config_rejects_production_db_output_path(tmp_path: Path) -> None:
    config = _config(tmp_path, output_dir=Path("data") / "coc_runner.db")

    assert validate_gui_config(config) == "output_path_must_not_target_production_db"


def test_gui_command_builder_includes_provider_model_and_run_shape(
    tmp_path: Path,
) -> None:
    command = build_launcher_command(
        _config(
            tmp_path,
            players=3,
            max_rounds=5,
            variant_choice="locked-museum",
        ),
        python_executable="python",
    )
    command_text = " ".join(command)

    assert command[0] == "python"
    assert "scripts/run_ai_sandbox_real_provider_cyber_cricket_launcher.py" in command
    assert "--provider-preset ollama-generate" in command_text
    assert "--preferred-provider-model qwen2.5:1.5b" in command_text
    assert "--display-locale zh-CN" in command_text
    assert "--players 3" in command_text
    assert "--max-rounds 5" in command_text
    assert "--variant locked-museum:gui-vault-1" in command_text
    assert "--player-archetype journalist" in command_text
    assert "--player-archetype doctor" in command_text


def test_gui_command_builder_includes_custom_public_safe_player_hints(
    tmp_path: Path,
) -> None:
    command_text = " ".join(
        build_launcher_command(
            _config(
                tmp_path,
                players=3,
                player_archetype_hints=(
                    "journalist / 记者",
                    "doctor / 医生",
                    "detective / 侦探",
                ),
            ),
            python_executable="python",
        )
    )

    assert "--player-archetype journalist / 记者" in command_text
    assert "--player-archetype doctor / 医生" in command_text
    assert "--player-archetype detective / 侦探" in command_text


def test_gui_command_builder_includes_local_scenario_pack_path(tmp_path: Path) -> None:
    pack_path = tmp_path / "fog-library-demo-scenario-pack.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), pack_path)

    command_text = " ".join(
        build_launcher_command(
            _config(tmp_path, local_scenario_pack_path=str(pack_path)),
            python_executable="python",
        )
    )

    assert "--local-scenario-pack" in command_text
    assert str(pack_path) in command_text
    assert validate_gui_config(
        _config(tmp_path, local_scenario_pack_path=str(pack_path))
    ) == ""


def test_headless_smoke_includes_local_scenario_pack_editor_fields(
    tmp_path: Path,
) -> None:
    pack_path = tmp_path / "fog-library-demo-scenario-pack.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), pack_path)

    payload = run_headless_smoke(_config(tmp_path, local_scenario_pack_path=str(pack_path)))
    markdown = (tmp_path / GUI_SMOKE_MD_NAME).read_text(encoding="utf-8")
    summary = str(payload["scenario_pack_editor_summary"])
    command_text = " ".join(payload["command"])

    assert payload["ok"] is True
    assert payload["local_scenario_pack_used"] is True
    assert payload["local_scenario_pack_path"] == str(pack_path)
    assert "--local-scenario-pack" in command_text
    assert str(pack_path) in command_text
    assert "Local scenario pack editor / 本地团本公开字段编辑" in summary
    assert "scenario_title=Fog Library Demo" in summary
    assert "scenario_title_zh=雾中图书馆 Demo" in summary
    assert "location_label=Old Library" in summary
    assert "location_label_zh=旧图书馆" in summary
    assert "npc_public_labels=图书管理员, 夜班保安" in summary
    assert "clue_public_labels=失踪借书卡, 潮湿脚印, 撕裂索引条" in summary
    assert "Local scenario pack editor UI smoke" in markdown
    assert "本地场景包编辑 UI smoke" in markdown
    assert "launcher command includes local scenario pack" in markdown
    assert "public_safe=true" in markdown
    assert "No production DB" in markdown
    assert "No canonical mutation" in markdown
    assert "No review enqueue" in markdown
    assert "No table-loop" in markdown
    assert "No behavior memory update" in markdown
    assert "raw_provider_body" not in summary
    assert "raw_model_output" not in summary
    assert "private_notes" not in summary
    assert "secret_state_refs" not in summary


def test_gui_rejects_invalid_local_scenario_pack(tmp_path: Path) -> None:
    pack_path = tmp_path / "bad-pack.json"
    pack_path.write_text('{"title":"missing required fields"}', encoding="utf-8")

    assert (
        validate_gui_config(_config(tmp_path, local_scenario_pack_path=str(pack_path)))
        == "invalid_local_scenario_pack"
    )


def test_gui_command_builder_uses_repo_venv_python_by_default(tmp_path: Path) -> None:
    project_root = tmp_path / "repo"
    python_path = project_root / ".venv" / "Scripts" / "python.exe"
    python_path.parent.mkdir(parents=True)
    python_path.write_text("", encoding="utf-8")

    resolved = resolve_launcher_python_executable(
        project_root=project_root,
        executable_path=project_root / "dist" / "CoCRunnerCyberCricketGui.exe",
    )

    assert resolved == python_path.resolve()


def test_packaged_project_root_resolver_prefers_current_worktree(tmp_path: Path) -> None:
    project_root = tmp_path / "repo"
    launcher = (
        project_root
        / "scripts"
        / "run_ai_sandbox_real_provider_cyber_cricket_launcher.py"
    )
    launcher.parent.mkdir(parents=True)
    launcher.write_text("", encoding="utf-8")
    (project_root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    resolved = resolve_project_root(
        cwd=project_root,
        executable_path=project_root / "dist" / "app.exe",
        module_path=project_root / "_internal" / "gui.py",
        frozen=True,
    )

    assert resolved == project_root.resolve()


def test_gui_command_builder_includes_required_safety_ack_flags(
    tmp_path: Path,
) -> None:
    command = build_launcher_command(_config(tmp_path), python_executable="python")

    for flag in (
        "--localhost-only",
        "--operator-authorizes-local-resource-use",
        "--raw-body-never-persisted-ack",
        "--no-downloads",
        "--no-installs-without-allowlist",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ):
        assert flag in command


def test_gui_command_builder_does_not_enable_raw_body_persistence(
    tmp_path: Path,
) -> None:
    command_text = " ".join(build_launcher_command(_config(tmp_path)))

    assert "raw_provider_body" not in command_text
    assert "--raw-body-never-persisted-ack" in command_text


def test_variant_choice_all_three_uses_launcher_defaults() -> None:
    assert variant_args_for_choice("all-three") == ()


def test_variant_choice_single_uses_deterministic_gui_seed() -> None:
    assert variant_args_for_choice("midnight-train") == (
        "midnight-train:gui-rail-1",
    )


def test_public_safe_archetype_hints_are_sanitized_and_padded(
    tmp_path: Path,
) -> None:
    hints = public_safe_archetype_hints(
        _config(
            tmp_path,
            players=4,
            player_archetype_hints=("reporter\nsecret", "doctor", ""),
        )
    )

    assert hints == ("reportersecret", "doctor", "custom", "custom")


def test_parse_launcher_status_reads_core_gui_fields(tmp_path: Path) -> None:
    status_path = tmp_path / STATUS_JSON_NAME
    variant_dir = tmp_path / "fog-hotel"
    payload = {
        "launcher_completed": True,
        "gameplay_eval_completed": True,
        "completed_runs": 3,
        "success_rate": 1.0,
        "stop_reason_counts": {"max_rounds_reached": 3},
        "overall_depth_label": "good-demo-investigation",
        "continuity_depth_label": "continuity-supported",
        "npc_memory_depth_label": "npc-memory-good-demo",
        "clue_graph_depth_label": "clue-graph-good-demo",
        "artifact_paths": {
            "launcher_status_md": str(tmp_path / "status.md"),
            "gameplay_eval_md": str(tmp_path / "depth.md"),
            "variant_outputs": [str(variant_dir)],
        },
    }
    status_path.write_text(json.dumps(payload), encoding="utf-8")

    status = parse_launcher_status(tmp_path)

    assert status.status == "finished"
    assert status.launcher_completed is True
    assert status.gameplay_eval_completed is True
    assert status.completed_runs == 3
    assert status.success_rate == pytest.approx(1.0)
    assert status.stop_reason_counts == {"max_rounds_reached": 3}
    assert status.overall_depth_label == "good-demo-investigation"
    assert status.continuity_depth_label == "continuity-supported"
    assert status.artifact_paths["replay_viewer_html"].endswith(
        "generated-provider-full-auto-real-provider-manual-smoke-replay-viewer.html"
    )
    assert status.artifact_paths["html_report"].endswith(
        "generated-provider-full-auto-real-provider-manual-smoke-report.html"
    )


def test_parse_launcher_status_handles_missing_status(tmp_path: Path) -> None:
    status = parse_launcher_status(tmp_path)

    assert status.status == "missing_status"
    assert status.launcher_completed is False
    assert status.failure_reason == "launcher status JSON missing"


def test_status_parser_returns_readable_success_summary(tmp_path: Path) -> None:
    status_path = tmp_path / STATUS_JSON_NAME
    status_path.write_text(
        json.dumps(
            {
                "launcher_completed": True,
                "gameplay_eval_completed": True,
                "completed_runs": 3,
                "success_rate": 1.0,
                "stop_reason_counts": {"max_rounds_reached": 3},
                "overall_depth_label": "good-demo-investigation",
                "continuity_depth_label": "continuity-supported",
                "npc_memory_depth_label": "npc-memory-good-demo",
                "clue_graph_depth_label": "clue-graph-good-demo",
            }
        ),
        encoding="utf-8",
    )
    summary = human_status_summary(parse_launcher_status(tmp_path))

    assert "Run completed successfully / 跑团完成" in summary
    assert "Investigation quality: good-demo-investigation" in summary
    assert "Continuity: continuity-supported" in summary
    assert "NPC memory: npc-memory-good-demo" in summary
    assert "Clue graph: clue-graph-good-demo" in summary
    assert "stop_reason_counts=max_rounds_reached=3" in summary


def test_status_parser_returns_readable_model_unavailable_message() -> None:
    summary = human_status_summary(
        CyberCricketGuiStatus(status="failed", failure_reason="provider_error")
    )

    assert "Local Ollama/model not reachable" in summary


def test_gui_progress_text_uses_safe_parser_summary(tmp_path: Path) -> None:
    summary = build_gui_progress_summary(
        tmp_path / "run",
        running=True,
        elapsed_seconds=7,
        provider_preset="ollama-generate",
        provider_model="qwen2.5:1.5b",
        players=2,
        max_rounds=3,
        variant_choice="all-three",
        project_root=tmp_path,
    )
    progress_text = render_progress_text(summary)

    assert "State / 状态: running" in progress_text
    assert "Elapsed / 已用时: 7s" in progress_text
    assert "qwen2.5:1.5b" in progress_text


def test_safe_local_artifact_path_rejects_remote_url(tmp_path: Path) -> None:
    assert (
        is_safe_local_artifact_path(
            "https://example.com/report.html",
            project_root=tmp_path,
        )
        is False
    )


def test_open_local_artifact_accepts_existing_path_under_root(tmp_path: Path) -> None:
    artifact = tmp_path / "report.html"
    artifact.write_text("safe", encoding="utf-8")
    opened: list[str] = []

    result = open_local_artifact(
        str(artifact),
        opener=lambda path: opened.append(path) is None or True,
        project_root=tmp_path,
    )

    assert result is True
    assert opened == [str(artifact.resolve())]


def test_open_local_artifact_rejects_missing_path(tmp_path: Path) -> None:
    result = open_local_artifact(
        str(tmp_path / "missing.html"),
        opener=lambda _: True,
        project_root=tmp_path,
    )

    assert result is False


def test_missing_artifact_path_returns_friendly_error(tmp_path: Path) -> None:
    opened, message = open_local_artifact_with_message(
        str(tmp_path / "missing.html"),
        opener=lambda _: True,
        project_root=tmp_path,
    )

    assert opened is False
    assert "Artifact file does not exist yet" in message
    assert "产物文件尚未生成" in message


def test_gui_state_disables_start_while_running() -> None:
    state = CyberCricketGuiState()

    assert state.start_button_enabled is True
    state.mark_running()
    assert state.start_button_enabled is False


def test_headless_smoke_writes_gui_artifacts_without_provider_call(
    tmp_path: Path,
) -> None:
    (tmp_path / "ai-sandbox-real-provider-gameplay-depth-eval.json").write_text(
        json.dumps(
            {
                "completed_runs": 3,
                "success_rate": 1.0,
                "overall_depth_label": "good-demo-investigation",
            }
        ),
        encoding="utf-8",
    )
    payload = run_headless_smoke(_config(tmp_path))

    assert payload["ok"] is True
    assert payload["launcher_command_built"] is True
    assert payload["selected_gui_implementation"] == "tkinter"
    assert payload["raw_provider_body_persisted"] is False
    assert payload["db_written"] is False
    assert payload["review_enqueued"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False
    assert (tmp_path / GUI_SMOKE_JSON_NAME).exists()
    assert (tmp_path / GUI_SMOKE_MD_NAME).exists()
    assert payload["ux_copy"]["window_title"] == "CoC Cyber-cricket Dev Launcher"
    assert (
        payload["ux_copy"]["progress_panel_labels"]["live_progress"]
        == "Live Progress / 实时进度"
    )
    assert payload["ux_copy"]["progress_panel_labels"]["replay_filters"] == (
        "Replay Filters / 回放筛选"
    )
    assert payload["replay_filter_options"][0]["filter_kind"] == "all"
    assert payload["replay_filter_search_summary"]["public_safe"] is True
    assert payload["replay_filter_search_summary"]["canonical_state_mutated"] is False
    assert payload["replay_filter_search_summary"]["review_enqueued"] is False
    assert payload["replay_filter_search_summary"]["table_loop_used"] is False
    assert payload["replay_filter_search_summary"]["behavior_memory_updated"] is False
    assert payload["replay_search_navigation_summary"]["public_safe"] is True
    assert payload["replay_search_navigation_summary"]["canonical_state_mutated"] is False
    assert "category_counts" in payload["replay_search_navigation_summary"]
    assert payload["session_outline_summary"]["public_safe"] is True
    assert payload["session_outline_summary"]["canonical_state_mutated"] is False
    assert payload["session_outline_summary"]["review_enqueued"] is False
    assert payload["session_outline_summary"]["table_loop_used"] is False
    assert payload["session_outline_summary"]["behavior_memory_updated"] is False
    assert payload["session_outline_summary"]["groups"]
    assert "group_counts" in payload["session_outline_summary"]
    navigation = payload["session_outline_navigation_summary"]
    assert navigation["outline_navigation_present"] is True
    assert navigation["selected_group_id"] == "npc-claim"
    assert navigation["selected_group_kind"] == "npc_claim"
    assert navigation["selected_group_label"] == "NPC Claims / NPC 证词"
    assert "member_preview" in navigation
    assert "jump_target_timeline_index" in navigation
    assert navigation["previous_group_id"]
    assert navigation["next_group_id"]
    assert navigation["expanded_group_ids"] == ["npc-claim", "clue"]
    assert navigation["collapsed_group_ids"]
    assert navigation["group_search_context"]["public_safe"] is True
    assert navigation["canonical_state_mutated"] is False
    assert navigation["review_enqueued"] is False
    assert navigation["table_loop_used"] is False
    assert navigation["behavior_memory_updated"] is False
    timeline_artifacts = payload["timeline_related_artifacts_summary"]
    search_artifacts = payload["search_result_related_artifacts_summary"]
    outline_artifacts = payload["outline_group_related_artifacts_summary"]
    assert timeline_artifacts["public_safe"] is True
    assert search_artifacts["public_safe"] is True
    assert outline_artifacts["public_safe"] is True
    assert timeline_artifacts["selected_context_kind"] == "timeline_beat"
    assert search_artifacts["selected_context_kind"] == "search_result"
    assert outline_artifacts["selected_context_kind"] == "outline_group"
    assert "artifact_kind_counts" in timeline_artifacts
    assert "artifact_links" in outline_artifacts
    assert outline_artifacts["canonical_state_mutated"] is False
    assert outline_artifacts["review_enqueued"] is False
    assert outline_artifacts["table_loop_used"] is False
    assert outline_artifacts["behavior_memory_updated"] is False
    palette = payload["observer_command_palette_summary"]
    assert palette["command_palette_present"] is True
    assert palette["selected_context_kind"] == "outline_group"
    assert palette["selected_context_id"] == "npc-claim"
    assert palette["command_count"] >= 8
    assert palette["command_groups"]["search"] >= 2
    assert palette["command_groups"]["navigation"] >= 2
    assert "artifact" in palette["command_groups"]
    assert palette["command_groups"]["filter"] >= 2
    assert palette["selected_command_id"] == "search-npc-claim"
    assert palette["selected_command_preview"]
    assert palette["canonical_state_mutated"] is False
    assert palette["review_enqueued"] is False
    assert palette["table_loop_used"] is False
    assert palette["behavior_memory_updated"] is False
    workspace = payload["observer_workspace_preview_summary"]
    assert workspace["workspace_preview_present"] is True
    assert workspace["preview_only"] is True
    assert workspace["command_executed"] is False
    assert workspace["selected_command_id"] == "search-npc-claim"
    assert workspace["active_panel"] == "search"
    assert workspace["active_filter_kind"] == "npc_claim"
    assert workspace["visible_sections"]
    assert workspace["preview_text"]
    assert workspace["canonical_state_mutated"] is False
    assert workspace["review_enqueued"] is False
    assert workspace["table_loop_used"] is False
    assert workspace["behavior_memory_updated"] is False
    presets = payload["observer_workspace_presets_summary"]
    assert presets["workspace_presets_present"] is True
    assert presets["preset_count"] == 5
    assert [item["preset_id"] for item in presets["presets"]] == [
        "investigation-overview",
        "npc-pressure",
        "clue-board",
        "artifact-review",
        "narration-recap",
    ]
    assert presets["selected_preset_id"] == "npc-pressure"
    assert presets["selected_preset_preview"]["preview_only"] is True
    assert presets["selected_preset_preview"]["command_executed"] is False
    assert presets["settings_persisted"] is False
    assert presets["canonical_state_mutated"] is False
    assert presets["review_enqueued"] is False
    assert presets["table_loop_used"] is False
    assert presets["behavior_memory_updated"] is False
    dashboard = payload["observer_dashboard_summary"]
    assert dashboard["observer_dashboard_present"] is True
    assert dashboard["selected_preset_id"] == "npc-pressure"
    assert dashboard["selected_command_id"] == "search-npc-claim"
    assert dashboard["active_panel"] == "search"
    assert dashboard["selected_search_query"]
    assert dashboard["selected_search_result_id"]
    assert dashboard["selected_timeline_index"] is not None
    assert dashboard["selected_outline_group_id"] == "npc-claim"
    assert dashboard["related_artifact_count"] > 0
    assert dashboard["available_command_count"] >= 8
    assert dashboard["outline_group_count"] >= 1
    assert dashboard["visible_sections"]
    assert dashboard["preview_only"] is True
    assert dashboard["command_executed"] is False
    assert dashboard["settings_persisted"] is False
    assert dashboard["safe_dashboard_targets"] is True
    assert dashboard["canonical_state_mutated"] is False
    assert dashboard["review_enqueued"] is False
    assert dashboard["table_loop_used"] is False
    assert dashboard["behavior_memory_updated"] is False
    dashboard_smoke = payload["observer_dashboard_smoke_summary"]
    assert dashboard_smoke["success"] is True
    assert dashboard_smoke["selected_search_query_present"] is True
    assert dashboard_smoke["selected_search_result_present"] is True
    assert dashboard_smoke["selected_timeline_index_present"] is True
    assert dashboard_smoke["selected_outline_group_present"] is True
    assert dashboard_smoke["visible_sections_present"] is True
    assert dashboard_smoke["safety_banner_present"] is True
    assert "npc_label_hit" in dashboard_smoke
    assert "clue_label_hit" in dashboard_smoke
    assert dashboard_smoke["unsafe_path_hits"] == []
    assert dashboard_smoke["production_db_path_included"] is False
    assert dashboard_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_DASHBOARD_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_DASHBOARD_SMOKE_MD_NAME).exists()
    compact = payload["observer_dashboard_compact_view_summary"]
    assert compact["dashboard_compact_view_present"] is True
    assert compact["layout_kind"] == "compact_observer_dashboard"
    assert compact["status_strip"]
    assert compact["cards"]
    assert compact["card_count"] == 7
    assert compact["quick_command_count"] == 3
    assert compact["related_artifact_count"] > 0
    assert compact["outline_group_count"] > 0
    assert compact["preview_only"] is True
    assert compact["command_executed"] is False
    assert compact["settings_persisted"] is False
    assert compact["safe_compact_view_targets"] is True
    assert compact["canonical_state_mutated"] is False
    assert compact["review_enqueued"] is False
    assert compact["table_loop_used"] is False
    assert compact["behavior_memory_updated"] is False
    compact_smoke = payload["observer_dashboard_compact_view_smoke_summary"]
    assert compact_smoke["success"] is True
    assert compact_smoke["dashboard_compact_view_present"] is True
    assert compact_smoke["status_strip_present"] is True
    assert compact_smoke["cards_present"] is True
    assert compact_smoke["preset_card_present"] is True
    assert compact_smoke["active_panel_card_present"] is True
    assert compact_smoke["selected_item_card_present"] is True
    assert compact_smoke["quick_commands_card_present"] is True
    assert compact_smoke["related_artifacts_card_present"] is True
    assert compact_smoke["outline_minimap_card_present"] is True
    assert compact_smoke["safety_banner_card_present"] is True
    assert "replay_viewer_present" in compact_smoke
    assert compact_smoke["unsafe_path_hits"] == []
    assert compact_smoke["production_db_path_included"] is False
    assert compact_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_DASHBOARD_COMPACT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_DASHBOARD_COMPACT_SMOKE_MD_NAME).exists()
    html_section = payload["observer_dashboard_html_section_smoke_summary"]
    assert html_section["success"] is True
    assert html_section["dashboard_html_section_present"] is True
    assert html_section["dashboard_markdown_section_present"] is True
    assert html_section["observer_dashboard_label_present"] is True
    assert html_section["compact_view_label_present"] is True
    assert html_section["status_strip_present"] is True
    assert html_section["preset_card_present"] is True
    assert html_section["active_panel_card_present"] is True
    assert html_section["selected_item_card_present"] is True
    assert html_section["quick_commands_present"] is True
    assert html_section["related_artifacts_present"] is True
    assert html_section["outline_minimap_present"] is True
    assert html_section["safety_banner_present"] is True
    assert html_section["html_escape_check_passed"] is True
    assert html_section["preview_only"] is True
    assert html_section["command_executed"] is False
    assert html_section["settings_persisted"] is False
    assert html_section["safe_render_targets"] is True
    assert html_section["unsafe_path_hits"] == []
    assert html_section["production_db_path_included"] is False
    assert html_section["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_DASHBOARD_HTML_SECTION_PREVIEW_NAME).exists()
    artifact_index = payload["observer_artifact_index_summary"]
    assert artifact_index["artifact_index_present"] is True
    assert artifact_index["recommended_artifact_id"]
    assert artifact_index["artifact_count"] > 0
    assert artifact_index["artifact_kind_counts"]
    assert artifact_index["artifacts"]
    artifact_index_smoke = payload["observer_artifact_index_smoke_summary"]
    assert artifact_index_smoke["success"] is True
    assert artifact_index_smoke["artifact_index_present"] is True
    assert artifact_index_smoke["recommended_artifact_present"] is True
    assert artifact_index_smoke["recommended_artifact_id"]
    assert "replay_viewer_present" in artifact_index_smoke
    assert "dashboard_report_present" in artifact_index_smoke
    assert "preview_markdown_present" in artifact_index_smoke
    assert "gameplay_eval_present" in artifact_index_smoke
    assert "launcher_status_present" in artifact_index_smoke
    assert "run_json_present" in artifact_index_smoke
    assert artifact_index_smoke["output_folder_present"] is True
    assert artifact_index_smoke["artifact_count"] > 0
    assert artifact_index_smoke["artifact_kind_counts"]
    assert artifact_index_smoke["open_priorities_present"] is True
    assert artifact_index_smoke["html_escape_check_passed"] is True
    assert artifact_index_smoke["safe_to_open_count"] == artifact_index_smoke["artifact_count"]
    assert artifact_index_smoke["unsafe_path_hits"] == []
    assert artifact_index_smoke["production_db_path_included"] is False
    assert artifact_index_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_INDEX_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_INDEX_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_INDEX_PREVIEW_NAME).exists()
    artifact_toc = payload["observer_artifact_toc_summary"]
    assert artifact_toc["observer_artifact_toc_present"] is True
    assert artifact_toc["toc_group_count"] == 7
    assert artifact_toc["recommended_first_artifact_id"] == "start_here_html"
    assert artifact_toc["recommended_viewer_artifact_id"]
    assert artifact_toc["files_copied"] is False
    assert artifact_toc["archive_created"] is False
    assert artifact_toc["upload_attempted"] is False
    artifact_toc_smoke = payload["observer_artifact_toc_smoke_summary"]
    assert artifact_toc_smoke["success"] is True
    assert artifact_toc_smoke["observer_artifact_toc_present"] is True
    assert artifact_toc_smoke["entry_points_group_present"] is True
    assert artifact_toc_smoke["viewers_group_present"] is True
    assert artifact_toc_smoke["summaries_group_present"] is True
    assert artifact_toc_smoke["manifests_group_present"] is True
    assert artifact_toc_smoke["diagnostics_group_present"] is True
    assert artifact_toc_smoke["raw_safe_data_group_present"] is True
    assert artifact_toc_smoke["folders_group_present"] is True
    assert artifact_toc_smoke["start_here_in_toc"] is True
    assert artifact_toc_smoke["readme_in_toc"] is True
    assert artifact_toc_smoke["replay_viewer_in_toc"] is True
    assert artifact_toc_smoke["dashboard_report_in_toc"] is True
    assert artifact_toc_smoke["bundle_manifest_in_toc"] is True
    assert artifact_toc_smoke["artifact_index_in_toc"] is True
    assert artifact_toc_smoke["html_escape_check_passed"] is True
    assert artifact_toc_smoke["files_copied"] is False
    assert artifact_toc_smoke["archive_created"] is False
    assert artifact_toc_smoke["upload_attempted"] is False
    assert artifact_toc_smoke["email_sent"] is False
    assert artifact_toc_smoke["command_executed"] is False
    assert artifact_toc_smoke["unsafe_path_hits"] == []
    assert artifact_toc_smoke["production_db_path_included"] is False
    assert artifact_toc_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_TOC_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_TOC_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_TOC_PREVIEW_NAME).exists()
    artifact_toc_entrypoint = payload[
        "observer_artifact_toc_entrypoint_smoke_summary"
    ]
    assert artifact_toc_entrypoint["success"] is True
    assert artifact_toc_entrypoint["artifact_toc_entrypoint_present"] is True
    assert artifact_toc_entrypoint["artifact_toc_html_present"] is True
    assert artifact_toc_entrypoint["artifact_toc_md_present"] is True
    assert artifact_toc_entrypoint["navigation_artifact_id"] == "artifact_toc_html"
    assert artifact_toc_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert (
        artifact_toc_entrypoint["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert artifact_toc_entrypoint["guide_artifact_id"] == "observer_readme_html"
    assert artifact_toc_entrypoint["artifact_index_includes_toc"] is True
    assert artifact_toc_entrypoint["bundle_manifest_includes_toc"] is True
    assert artifact_toc_entrypoint["related_artifacts_include_toc"] is True
    assert artifact_toc_entrypoint["start_here_includes_toc"] is True
    assert artifact_toc_entrypoint["readme_includes_toc"] is True
    assert artifact_toc_entrypoint["handoff_summary_includes_toc"] is True
    assert artifact_toc_entrypoint["files_copied"] is False
    assert artifact_toc_entrypoint["archive_created"] is False
    assert artifact_toc_entrypoint["upload_attempted"] is False
    assert artifact_toc_entrypoint["email_sent"] is False
    assert artifact_toc_entrypoint["command_executed"] is False
    assert artifact_toc_entrypoint["unsafe_path_hits"] == []
    assert artifact_toc_entrypoint["production_db_path_included"] is False
    assert artifact_toc_entrypoint["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_MD_NAME).exists()
    artifact_map = payload["observer_artifact_map_smoke_summary"]
    assert artifact_map["success"] is True
    assert artifact_map["observer_artifact_map_present"] is True
    assert artifact_map["node_count"] >= 13
    assert artifact_map["edge_count"] >= 20
    assert artifact_map["nodes_present"] is True
    assert artifact_map["edges_present"] is True
    assert artifact_map["start_here_node_present"] is True
    assert artifact_map["readme_node_present"] is True
    assert artifact_map["toc_node_present"] is True
    assert artifact_map["replay_viewer_node_present"] is True
    assert artifact_map["dashboard_node_present"] is True
    assert artifact_map["bundle_manifest_node_present"] is True
    assert artifact_map["artifact_index_node_present"] is True
    assert artifact_map["handoff_node_present"] is True
    assert artifact_map["diagnostics_node_present"] is True
    assert artifact_map["run_json_node_present"] is False
    assert artifact_map["output_folder_node_present"] is True
    assert artifact_map["start_here_to_replay_viewer_edge_present"] is True
    assert artifact_map["start_here_to_readme_edge_present"] is True
    assert artifact_map["start_here_to_toc_edge_present"] is True
    assert artifact_map["readme_to_bundle_edge_present"] is True
    assert artifact_map["toc_to_artifact_index_edge_present"] is True
    assert artifact_map["bundle_to_included_artifacts_edges_present"] is True
    assert artifact_map["entrypoint_artifact_id"] == "start_here_html"
    assert artifact_map["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert artifact_map["guide_artifact_id"] == "observer_readme_html"
    assert artifact_map["navigation_artifact_id"] == "artifact_toc_html"
    assert artifact_map["html_escape_check_passed"] is True
    assert artifact_map["files_copied"] is False
    assert artifact_map["archive_created"] is False
    assert artifact_map["upload_attempted"] is False
    assert artifact_map["email_sent"] is False
    assert artifact_map["command_executed"] is False
    assert artifact_map["file_opened"] is False
    assert artifact_map["unsafe_path_hits"] == []
    assert artifact_map["production_db_path_included"] is False
    assert artifact_map["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_MAP_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_MAP_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_MAP_PREVIEW_NAME).exists()
    artifact_map_entrypoint = payload[
        "observer_artifact_map_entrypoint_smoke_summary"
    ]
    assert artifact_map_entrypoint["success"] is True
    assert artifact_map_entrypoint["artifact_map_entrypoint_present"] is True
    assert artifact_map_entrypoint["artifact_map_html_present"] is True
    assert artifact_map_entrypoint["artifact_map_md_present"] is True
    assert artifact_map_entrypoint["map_artifact_id"] == "artifact_map_html"
    assert artifact_map_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert (
        artifact_map_entrypoint["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert artifact_map_entrypoint["guide_artifact_id"] == "observer_readme_html"
    assert artifact_map_entrypoint["navigation_artifact_id"] == "artifact_toc_html"
    assert artifact_map_entrypoint["artifact_index_includes_map"] is True
    assert artifact_map_entrypoint["bundle_manifest_includes_map"] is True
    assert artifact_map_entrypoint["related_artifacts_include_map"] is True
    assert artifact_map_entrypoint["start_here_includes_map"] is True
    assert artifact_map_entrypoint["readme_includes_map"] is True
    assert artifact_map_entrypoint["handoff_summary_includes_map"] is True
    assert artifact_map_entrypoint["toc_includes_map"] is True
    assert artifact_map_entrypoint["files_copied"] is False
    assert artifact_map_entrypoint["archive_created"] is False
    assert artifact_map_entrypoint["upload_attempted"] is False
    assert artifact_map_entrypoint["email_sent"] is False
    assert artifact_map_entrypoint["command_executed"] is False
    assert artifact_map_entrypoint["unsafe_path_hits"] == []
    assert artifact_map_entrypoint["production_db_path_included"] is False
    assert artifact_map_entrypoint["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_MD_NAME).exists()
    quick_find = payload["observer_artifact_quick_find_smoke_summary"]
    assert quick_find["success"] is True
    assert quick_find["observer_artifact_quick_find_present"] is True
    assert quick_find["quick_find_entry_count"] >= 13
    assert quick_find["sample_queries_present"] is True
    assert quick_find["entry_start_here_present"] is True
    assert quick_find["entry_readme_present"] is True
    assert quick_find["entry_toc_present"] is True
    assert quick_find["entry_map_present"] is True
    assert quick_find["entry_replay_viewer_present"] is True
    assert quick_find["entry_dashboard_present"] is True
    assert quick_find["entry_bundle_manifest_present"] is True
    assert quick_find["entry_artifact_index_present"] is True
    assert quick_find["entry_handoff_present"] is True
    assert quick_find["query_入口_returns_start_here"] is True
    assert quick_find["query_start_here_returns_start_here"] is True
    assert quick_find["query_readme_returns_readme"] is True
    assert quick_find["query_目录_returns_toc"] is True
    assert quick_find["query_toc_returns_toc"] is True
    assert quick_find["query_关系图_returns_map"] is True
    assert quick_find["query_map_returns_map"] is True
    assert quick_find["query_回放_returns_replay"] is True
    assert quick_find["query_dashboard_returns_dashboard"] is True
    assert quick_find["query_仪表盘_returns_dashboard"] is True
    assert quick_find["query_bundle_returns_bundle"] is True
    assert quick_find["query_handoff_returns_handoff"] is True
    assert quick_find["no_result_query_safe"] is True
    assert quick_find["filesystem_search_used"] is False
    assert quick_find["html_escape_check_passed"] is True
    assert quick_find["files_copied"] is False
    assert quick_find["archive_created"] is False
    assert quick_find["upload_attempted"] is False
    assert quick_find["email_sent"] is False
    assert quick_find["command_executed"] is False
    assert quick_find["file_opened"] is False
    assert quick_find["unsafe_path_hits"] == []
    assert quick_find["production_db_path_included"] is False
    assert quick_find["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_QUICK_FIND_PREVIEW_NAME).exists()
    quick_find_entrypoint = payload[
        "observer_quick_find_entrypoint_smoke_summary"
    ]
    assert quick_find_entrypoint["success"] is True
    assert quick_find_entrypoint["quick_find_entrypoint_present"] is True
    assert quick_find_entrypoint["artifact_quick_find_html_present"] is True
    assert quick_find_entrypoint["artifact_quick_find_md_present"] is True
    assert (
        quick_find_entrypoint["search_artifact_id"]
        == "artifact_quick_find_html"
    )
    assert quick_find_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert (
        quick_find_entrypoint["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert quick_find_entrypoint["guide_artifact_id"] == "observer_readme_html"
    assert quick_find_entrypoint["navigation_artifact_id"] == "artifact_toc_html"
    assert quick_find_entrypoint["map_artifact_id"] == "artifact_map_html"
    assert quick_find_entrypoint["artifact_index_includes_quick_find"] is True
    assert quick_find_entrypoint["bundle_manifest_includes_quick_find"] is True
    assert quick_find_entrypoint["related_artifacts_include_quick_find"] is True
    assert quick_find_entrypoint["start_here_includes_quick_find"] is True
    assert quick_find_entrypoint["readme_includes_quick_find"] is True
    assert quick_find_entrypoint["handoff_summary_includes_quick_find"] is True
    assert quick_find_entrypoint["toc_includes_quick_find"] is True
    assert quick_find_entrypoint["artifact_map_includes_quick_find"] is True
    assert quick_find_entrypoint["filesystem_search_used"] is False
    assert quick_find_entrypoint["files_copied"] is False
    assert quick_find_entrypoint["archive_created"] is False
    assert quick_find_entrypoint["upload_attempted"] is False
    assert quick_find_entrypoint["email_sent"] is False
    assert quick_find_entrypoint["command_executed"] is False
    assert quick_find_entrypoint["unsafe_path_hits"] == []
    assert quick_find_entrypoint["production_db_path_included"] is False
    assert quick_find_entrypoint["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_MD_NAME).exists()
    navigator = payload["observer_artifact_navigator_smoke_summary"]
    assert navigator["success"] is True
    assert navigator["observer_artifact_navigator_present"] is True
    assert navigator["hub_card_count"] == 11
    assert navigator["card_start_here_present"] is True
    assert navigator["card_replay_viewer_present"] is True
    assert navigator["card_dashboard_present"] is True
    assert navigator["card_quick_find_present"] is True
    assert navigator["card_toc_present"] is True
    assert navigator["card_map_present"] is True
    assert navigator["card_readme_present"] is True
    assert navigator["card_bundle_manifest_present"] is True
    assert navigator["card_artifact_index_present"] is True
    assert navigator["card_handoff_present"] is True
    assert navigator["card_diagnostics_present"] is True
    assert navigator["entrypoint_artifact_id"] == "start_here_html"
    assert navigator["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert navigator["search_artifact_id"] == "artifact_quick_find_html"
    assert navigator["navigation_artifact_id"] == "artifact_toc_html"
    assert navigator["map_artifact_id"] == "artifact_map_html"
    assert navigator["guide_artifact_id"] == "observer_readme_html"
    assert navigator["markdown_render_present"] is True
    assert navigator["html_render_present"] is True
    assert navigator["html_escape_check_passed"] is True
    assert navigator["filesystem_search_used"] is False
    assert navigator["files_copied"] is False
    assert navigator["archive_created"] is False
    assert navigator["upload_attempted"] is False
    assert navigator["email_sent"] is False
    assert navigator["command_executed"] is False
    assert navigator["file_opened"] is False
    assert navigator["unsafe_path_hits"] == []
    assert navigator["production_db_path_included"] is False
    assert navigator["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_NAVIGATOR_PREVIEW_NAME).exists()
    navigator_entrypoint = payload[
        "observer_navigator_entrypoint_smoke_summary"
    ]
    assert navigator_entrypoint["success"] is True
    assert navigator_entrypoint["navigator_entrypoint_present"] is True
    assert navigator_entrypoint["artifact_navigator_html_present"] is True
    assert navigator_entrypoint["artifact_navigator_md_present"] is True
    assert navigator_entrypoint["navigator_artifact_id"] == "artifact_navigator_html"
    assert navigator_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert navigator_entrypoint["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert navigator_entrypoint["search_artifact_id"] == "artifact_quick_find_html"
    assert navigator_entrypoint["navigation_artifact_id"] == "artifact_toc_html"
    assert navigator_entrypoint["map_artifact_id"] == "artifact_map_html"
    assert navigator_entrypoint["guide_artifact_id"] == "observer_readme_html"
    assert navigator_entrypoint["artifact_index_includes_navigator"] is True
    assert navigator_entrypoint["bundle_manifest_includes_navigator"] is True
    assert navigator_entrypoint["related_artifacts_include_navigator"] is True
    assert navigator_entrypoint["start_here_includes_navigator"] is True
    assert navigator_entrypoint["readme_includes_navigator"] is True
    assert navigator_entrypoint["handoff_summary_includes_navigator"] is True
    assert navigator_entrypoint["toc_includes_navigator"] is True
    assert navigator_entrypoint["artifact_map_includes_navigator"] is True
    assert navigator_entrypoint["quick_find_includes_navigator"] is True
    assert navigator_entrypoint["query_导航器_returns_navigator"] is True
    assert navigator_entrypoint["query_navigator_returns_navigator"] is True
    assert navigator_entrypoint["filesystem_search_used"] is False
    assert navigator_entrypoint["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_MD_NAME).exists()
    breadcrumbs = payload["observer_artifact_breadcrumbs_smoke_summary"]
    assert breadcrumbs["success"] is True
    assert breadcrumbs["observer_artifact_breadcrumbs_present"] is True
    assert breadcrumbs["breadcrumb_count"] == 14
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
        assert breadcrumbs[key] is True
    assert breadcrumbs["filesystem_search_used"] is False
    assert breadcrumbs["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_BREADCRUMBS_PREVIEW_NAME).exists()
    breadcrumbs_entrypoint = payload[
        "observer_breadcrumbs_entrypoint_smoke_summary"
    ]
    assert breadcrumbs_entrypoint["success"] is True
    assert breadcrumbs_entrypoint["breadcrumbs_entrypoint_present"] is True
    assert breadcrumbs_entrypoint["artifact_breadcrumbs_html_present"] is True
    assert breadcrumbs_entrypoint["artifact_breadcrumbs_md_present"] is True
    assert (
        breadcrumbs_entrypoint["breadcrumbs_artifact_id"]
        == "artifact_breadcrumbs_html"
    )
    assert breadcrumbs_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert (
        breadcrumbs_entrypoint["navigator_artifact_id"]
        == "artifact_navigator_html"
    )
    assert (
        breadcrumbs_entrypoint["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert (
        breadcrumbs_entrypoint["search_artifact_id"]
        == "artifact_quick_find_html"
    )
    assert (
        breadcrumbs_entrypoint["navigation_artifact_id"]
        == "artifact_toc_html"
    )
    assert breadcrumbs_entrypoint["map_artifact_id"] == "artifact_map_html"
    assert breadcrumbs_entrypoint["guide_artifact_id"] == "observer_readme_html"
    for key in (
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
        assert breadcrumbs_entrypoint[key] is True
    assert breadcrumbs_entrypoint["safe_to_open_count"] >= 24
    assert breadcrumbs_entrypoint["filesystem_search_used"] is False
    assert breadcrumbs_entrypoint["files_copied"] is False
    assert breadcrumbs_entrypoint["archive_created"] is False
    assert breadcrumbs_entrypoint["upload_attempted"] is False
    assert breadcrumbs_entrypoint["email_sent"] is False
    assert breadcrumbs_entrypoint["command_executed"] is False
    assert breadcrumbs_entrypoint["unsafe_path_hits"] == []
    assert breadcrumbs_entrypoint["production_db_path_included"] is False
    assert breadcrumbs_entrypoint["forbidden_hits"] == []
    assert (
        tmp_path / OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_MD_NAME
    ).exists()
    guided_tour = payload["observer_guided_tour_smoke_summary"]
    assert guided_tour["success"] is True
    assert guided_tour["observer_guided_tour_present"] is True
    assert guided_tour["tour_step_count"] == 14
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
        assert guided_tour[key] is True
    assert guided_tour["entrypoint_artifact_id"] == "start_here_html"
    assert guided_tour["navigator_artifact_id"] == "artifact_navigator_html"
    assert guided_tour["breadcrumbs_artifact_id"] == "artifact_breadcrumbs_html"
    assert guided_tour["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert guided_tour["search_artifact_id"] == "artifact_quick_find_html"
    assert guided_tour["navigation_artifact_id"] == "artifact_toc_html"
    assert guided_tour["map_artifact_id"] == "artifact_map_html"
    assert guided_tour["guide_artifact_id"] == "observer_readme_html"
    assert guided_tour["filesystem_search_used"] is False
    assert guided_tour["files_copied"] is False
    assert guided_tour["archive_created"] is False
    assert guided_tour["upload_attempted"] is False
    assert guided_tour["email_sent"] is False
    assert guided_tour["command_executed"] is False
    assert guided_tour["file_opened"] is False
    assert guided_tour["unsafe_path_hits"] == []
    assert guided_tour["production_db_path_included"] is False
    assert guided_tour["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_GUIDED_TOUR_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_GUIDED_TOUR_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_GUIDED_TOUR_PREVIEW_NAME).exists()
    guided_tour_entrypoint = payload[
        "observer_guided_tour_entrypoint_smoke_summary"
    ]
    assert guided_tour_entrypoint["success"] is True
    assert guided_tour_entrypoint["guided_tour_entrypoint_present"] is True
    assert guided_tour_entrypoint["artifact_guided_tour_html_present"] is True
    assert guided_tour_entrypoint["artifact_guided_tour_md_present"] is True
    assert (
        guided_tour_entrypoint["guided_tour_artifact_id"]
        == "artifact_guided_tour_html"
    )
    assert guided_tour_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert (
        guided_tour_entrypoint["navigator_artifact_id"]
        == "artifact_navigator_html"
    )
    assert (
        guided_tour_entrypoint["breadcrumbs_artifact_id"]
        == "artifact_breadcrumbs_html"
    )
    assert (
        guided_tour_entrypoint["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    for key in (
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
        assert guided_tour_entrypoint[key] is True
    assert guided_tour_entrypoint["safe_to_open_count"] >= 26
    assert guided_tour_entrypoint["filesystem_search_used"] is False
    assert guided_tour_entrypoint["files_copied"] is False
    assert guided_tour_entrypoint["archive_created"] is False
    assert guided_tour_entrypoint["upload_attempted"] is False
    assert guided_tour_entrypoint["email_sent"] is False
    assert guided_tour_entrypoint["command_executed"] is False
    assert guided_tour_entrypoint["unsafe_path_hits"] == []
    assert guided_tour_entrypoint["production_db_path_included"] is False
    assert guided_tour_entrypoint["forbidden_hits"] == []
    assert (
        tmp_path / OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_MD_NAME
    ).exists()
    artifact_home = payload["observer_artifact_home_smoke_summary"]
    assert artifact_home["success"] is True
    assert artifact_home["observer_artifact_home_present"] is True
    assert artifact_home["section_count"] == 6
    assert artifact_home["open_first_artifact_id"] == "start_here_html"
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
        assert artifact_home[key] is True
    assert artifact_home["html_contains_script"] is False
    assert artifact_home["html_contains_remote_resource"] is False
    assert artifact_home["filesystem_search_used"] is False
    assert artifact_home["files_copied"] is False
    assert artifact_home["archive_created"] is False
    assert artifact_home["upload_attempted"] is False
    assert artifact_home["email_sent"] is False
    assert artifact_home["command_executed"] is False
    assert artifact_home["file_opened"] is False
    assert artifact_home["unsafe_path_hits"] == []
    assert artifact_home["production_db_path_included"] is False
    assert artifact_home["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_HOME_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_HOME_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_HOME_PREVIEW_NAME).exists()
    home_entrypoint = payload["observer_artifact_home_entrypoint_smoke_summary"]
    assert home_entrypoint["success"] is True
    assert home_entrypoint["home_entrypoint_present"] is True
    assert home_entrypoint["artifact_home_html_present"] is True
    assert home_entrypoint["artifact_home_md_present"] is True
    assert home_entrypoint["home_artifact_id"] == "artifact_home_html"
    assert home_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert home_entrypoint["navigator_artifact_id"] == "artifact_navigator_html"
    assert (
        home_entrypoint["guided_tour_artifact_id"]
        == "artifact_guided_tour_html"
    )
    assert (
        home_entrypoint["breadcrumbs_artifact_id"]
        == "artifact_breadcrumbs_html"
    )
    for key in (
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
        assert home_entrypoint[key] is True
    assert home_entrypoint["safe_to_open_count"] >= 28
    assert home_entrypoint["filesystem_search_used"] is False
    assert home_entrypoint["files_copied"] is False
    assert home_entrypoint["archive_created"] is False
    assert home_entrypoint["upload_attempted"] is False
    assert home_entrypoint["email_sent"] is False
    assert home_entrypoint["command_executed"] is False
    assert home_entrypoint["unsafe_path_hits"] == []
    assert home_entrypoint["production_db_path_included"] is False
    assert home_entrypoint["forbidden_hits"] == []
    assert (
        tmp_path / OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_MD_NAME
    ).exists()
    artifact_badges = payload["observer_artifact_badges_smoke_summary"]
    assert artifact_badges["success"] is True
    assert artifact_badges["observer_artifact_badges_present"] is True
    assert artifact_badges["badged_artifact_count"] >= artifact_index["artifact_count"]
    assert artifact_badges["badge_count"] == (
        artifact_badges["badged_artifact_count"] * 8 + 1
    )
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
        assert artifact_badges[key] is True
    assert artifact_badges["raw_safe_data_badges_present"] is (
        any(
            item["artifact_id"] == "variant_run_json"
            for item in artifact_badges["artifact_badges"]
        )
    )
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
        assert artifact_badges[key] is False
    assert artifact_badges["unsafe_path_hits"] == []
    assert artifact_badges["production_db_path_included"] is False
    assert artifact_badges["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_ARTIFACT_BADGES_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_BADGES_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_ARTIFACT_BADGES_PREVIEW_NAME).exists()
    observer_workspace = payload["observer_workspace_smoke_summary"]
    assert observer_workspace["success"] is True
    assert observer_workspace["observer_workspace_present"] is True
    assert observer_workspace["section_count"] == 5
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
        assert observer_workspace[key] is True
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
        assert observer_workspace[key] is False
    assert observer_workspace["entrypoint_artifact_id"] == "start_here_html"
    assert observer_workspace["home_artifact_id"] == "artifact_home_html"
    assert (
        observer_workspace["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert observer_workspace["safe_to_open_count"] >= 28
    assert observer_workspace["unsafe_path_hits"] == []
    assert observer_workspace["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_WORKSPACE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_WORKSPACE_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_WORKSPACE_PREVIEW_NAME).exists()
    workspace_default = payload["observer_workspace_default_smoke_summary"]
    assert workspace_default["success"] is True
    assert workspace_default["gui_observer_workspace_default_present"] is True
    assert workspace_default["gui_recommended_surface_id"] == "observer_workspace"
    assert workspace_default["gui_landing_artifact_id"] == "artifact_home_html"
    assert workspace_default["exported_entrypoint_artifact_id"] == "start_here_html"
    assert (
        workspace_default["recommended_viewer_artifact_id"]
        == "replay_viewer_html"
    )
    assert workspace_default["workspace_section_count"] == 5
    assert workspace_default["overview_is_default_section"] is True
    assert workspace_default["legacy_artifacts_demoted_to_advanced_export"] is True
    assert workspace_default["advanced_export_preserves_legacy_artifacts"] is True
    assert workspace_default["safe_to_open_count"] >= 28
    assert workspace_default["filesystem_search_used"] is False
    assert workspace_default["command_executed"] is False
    assert workspace_default["files_copied"] is False
    assert workspace_default["archive_created"] is False
    assert workspace_default["upload_attempted"] is False
    assert workspace_default["email_sent"] is False
    assert workspace_default["unsafe_path_hits"] == []
    assert workspace_default["production_db_path_included"] is False
    assert workspace_default["forbidden_hits"] == []
    assert payload["gui_recommended_surface_id"] == "observer_workspace"
    assert payload["gui_landing_artifact_id"] == "artifact_home_html"
    assert payload["exported_entrypoint_artifact_id"] == "start_here_html"
    assert payload["recommended_viewer_artifact_id"] == "replay_viewer_html"
    assert (tmp_path / OBSERVER_WORKSPACE_DEFAULT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_WORKSPACE_DEFAULT_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_WORKSPACE_DEFAULT_PREVIEW_NAME).exists()
    recovery = payload["run_recovery_smoke_summary"]
    assert recovery["success"] is True
    assert recovery["run_recovery_manifest_present"] is True
    assert recovery["stage_count"] == 10
    assert recovery["completed_stage_count"] == 10
    assert recovery["failed_stage_count"] == 0
    assert recovery["automatic_retry_used"] is False
    assert recovery["operator_action_required"] is False
    assert recovery["safe_resume_points_present"] is True
    for key in (
        "invalid_json_failure_fixture_present",
        "endpoint_unavailable_fixture_present",
        "missing_model_fixture_present",
        "failed_variant_after_prior_success_fixture_present",
        "failed_stage_can_retry",
        "failed_stage_can_skip",
        "public_safe_error_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert recovery[key] is True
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
        "raw_model_output_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert recovery[key] is False
    assert recovery["unsafe_path_hits"] == []
    assert recovery["production_db_path_included"] is False
    assert recovery["forbidden_hits"] == []
    assert (tmp_path / OPERATOR_RUN_RECOVERY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OPERATOR_RUN_RECOVERY_SMOKE_MD_NAME).exists()
    assert (tmp_path / OPERATOR_RUN_RECOVERY_PREVIEW_NAME).exists()
    recovery_integration = payload[
        "workspace_recovery_integration_smoke_summary"
    ]
    assert recovery_integration["success"] is True
    assert recovery_integration["workspace_recovery_integrated"] is True
    assert recovery_integration["overview_includes_recovery"] is True
    assert recovery_integration["diagnostics_include_recovery_manifest"] is True
    assert recovery_integration["run_recovery_manifest_present"] is True
    assert recovery_integration["stage_count"] == 10
    assert recovery_integration["completed_stage_count"] == 10
    assert recovery_integration["failed_stage_count"] == 0
    assert recovery_integration["operator_action_required"] is False
    assert recovery_integration["automatic_retry_used"] is False
    assert recovery_integration["next_recommended_operator_action"] == (
        "No action required / 无需操作"
    )
    assert recovery_integration["failure_fixture_integrated"] is True
    assert recovery_integration["failure_fixture_operator_action_required"] is True
    assert recovery_integration["failure_fixture_failed_stage_id"] == "variant_2"
    assert recovery_integration["failed_stage_can_retry"] is True
    assert recovery_integration["failed_stage_can_skip"] is True
    assert recovery_integration["public_safe_error_summary_present"] is True
    assert recovery_integration["raw_provider_body_persisted"] is False
    assert recovery_integration["raw_model_output_persisted"] is False
    assert (
        recovery_integration["gui_recommended_surface_id"]
        == "observer_workspace"
    )
    assert recovery_integration["overview_is_default_section"] is True
    assert recovery_integration["filesystem_search_used"] is False
    assert recovery_integration["command_executed"] is False
    assert recovery_integration["unsafe_path_hits"] == []
    assert recovery_integration["production_db_path_included"] is False
    assert recovery_integration["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_RECOVERY_INTEGRATION_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_RECOVERY_INTEGRATION_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_RECOVERY_INTEGRATION_PREVIEW_NAME
    ).exists()
    recovery_actions = payload["operator_recovery_actions_smoke_summary"]
    assert recovery_actions["success"] is True
    assert recovery_actions["operator_recovery_actions_present"] is True
    assert recovery_actions["action_count"] == 5
    assert recovery_actions["successful_run_actions_present"] is True
    assert recovery_actions["failure_fixture_actions_present"] is True
    assert recovery_actions["invalid_json_retry_action_present"] is True
    assert recovery_actions["invalid_json_skip_action_present"] is True
    assert (
        recovery_actions["endpoint_unavailable_retry_preflight_present"]
        is True
    )
    assert recovery_actions["missing_model_no_auto_download"] is True
    assert recovery_actions["failed_variant_prior_success_preserved"] is True
    assert recovery_actions["default_action_id"] == "review_workspace"
    assert recovery_actions["operator_action_required"] is True
    assert (
        recovery_actions["all_actions_require_confirmation_when_destructive"]
        is True
    )
    assert recovery_actions["all_actions_execute_immediately_false"] is True
    for key in (
        "automatic_retry_used",
        "provider_call_planned",
        "command_executed",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "file_opened",
        "settings_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert recovery_actions[key] is False
    assert recovery_actions["unsafe_path_hits"] == []
    assert recovery_actions["production_db_path_included"] is False
    assert recovery_actions["forbidden_hits"] == []
    assert (tmp_path / OPERATOR_RECOVERY_ACTIONS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OPERATOR_RECOVERY_ACTIONS_SMOKE_MD_NAME).exists()
    assert (tmp_path / OPERATOR_RECOVERY_ACTIONS_PREVIEW_NAME).exists()
    workspace_recovery_actions = payload[
        "workspace_recovery_actions_smoke_summary"
    ]
    assert workspace_recovery_actions["success"] is True
    assert (
        workspace_recovery_actions["workspace_recovery_actions_integrated"]
        is True
    )
    assert (
        workspace_recovery_actions["overview_includes_recovery_actions"]
        is True
    )
    assert (
        workspace_recovery_actions["diagnostics_include_recovery_actions"]
        is True
    )
    assert workspace_recovery_actions["operator_recovery_actions_present"] is True
    assert workspace_recovery_actions["review_workspace_action_present"] is True
    assert (
        workspace_recovery_actions["export_safe_bundle_action_present"]
        is True
    )
    assert workspace_recovery_actions["invalid_json_retry_action_present"] is True
    assert workspace_recovery_actions["invalid_json_skip_action_present"] is True
    assert workspace_recovery_actions["export_diagnostics_action_present"] is True
    assert workspace_recovery_actions["abort_run_action_present"] is True
    assert (
        workspace_recovery_actions["all_failure_actions_require_confirmation"]
        is True
    )
    for key in (
        "actions_execute_immediately",
        "automatic_retry_used",
        "provider_call_planned",
        "command_executed",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
        "file_opened",
        "settings_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert workspace_recovery_actions[key] is False
    assert workspace_recovery_actions["unsafe_path_hits"] == []
    assert workspace_recovery_actions["production_db_path_included"] is False
    assert workspace_recovery_actions["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_RECOVERY_ACTIONS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_ACTIONS_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_ACTIONS_PREVIEW_NAME).exists()
    planner = payload["recovery_action_planner_smoke_summary"]
    assert planner["success"] is True
    assert planner["recovery_action_plan_present"] is True
    assert planner["planner_fixture_count"] == 7
    for key in (
        "review_workspace_plan_present",
        "export_safe_bundle_plan_present",
        "retry_variant_2_plan_present",
        "skip_variant_2_plan_present",
        "retry_preflight_plan_present",
        "missing_model_warning_present",
        "unavailable_action_plan_present",
        "all_plans_ready_or_blocked",
        "all_plans_execute_immediately_false",
        "all_plans_command_execution_planned_false",
        "provider_call_planned_for_retry",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
    ):
        assert planner[key] is True
    for key in (
        "automatic_retry_used",
        "provider_call_made",
        "provider_call_planned_for_review",
        "provider_call_planned_for_export",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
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
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert planner[key] is False
    assert planner["unsafe_path_hits"] == []
    assert planner["production_db_path_included"] is False
    assert planner["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_ACTION_PLANNER_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_ACTION_PLANNER_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_ACTION_PLANNER_PREVIEW_NAME).exists()
    plan_preview = payload["workspace_recovery_plan_preview_smoke_summary"]
    assert plan_preview["success"] is True
    assert plan_preview["workspace_recovery_plan_preview_integrated"] is True
    assert plan_preview["overview_includes_recovery_plan_preview"] is True
    assert plan_preview["diagnostics_include_recovery_action_plan"] is True
    assert plan_preview["recovery_action_plan_present"] is True
    assert plan_preview["selected_action_id"] == "review_workspace"
    assert plan_preview["plan_id"] == "plan_review_workspace"
    assert plan_preview["plan_status"] == "ready_for_confirmation"
    assert plan_preview["provider_call_planned"] is False
    assert plan_preview["provider_call_made"] is False
    assert plan_preview["command_execution_planned"] is False
    assert plan_preview["command_executed"] is False
    assert plan_preview["executes_immediately"] is False
    assert plan_preview["automatic_retry"] is False
    assert plan_preview["failure_fixture_plan_preview_integrated"] is True
    assert (
        plan_preview["failure_fixture_selected_action_id"]
        == "retry_variant_2"
    )
    assert plan_preview["failure_fixture_target_stage_id"] == "variant_2"
    assert plan_preview["failure_fixture_provider_call_planned"] is True
    assert plan_preview["failure_fixture_provider_call_made"] is False
    assert plan_preview["failure_fixture_safe_resume_point"] == "variant_2"
    assert plan_preview["unavailable_action_preview_present"] is True
    assert plan_preview["blocked_or_unavailable_reason_present"] is True
    assert plan_preview["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_PLAN_PREVIEW_NAME).exists()
    confirmation = payload["recovery_confirmation_preview_smoke_summary"]
    assert confirmation["success"] is True
    assert confirmation["recovery_confirmation_preview_present"] is True
    assert confirmation["confirmation_id"] == "confirm_plan_review_workspace"
    assert confirmation["selected_plan_id"] == "plan_review_workspace"
    assert confirmation["selected_action_id"] == "review_workspace"
    assert confirmation["confirmation_status"] == "awaiting_operator_confirmation"
    assert confirmation["requires_operator_confirmation"] is True
    assert confirmation["provider_call_planned"] is False
    assert confirmation["provider_call_made"] is False
    assert confirmation["command_execution_planned"] is False
    assert confirmation["command_executed"] is False
    assert confirmation["automatic_retry"] is False
    assert confirmation["automatic_retry_used"] is False
    assert confirmation["executes_immediately"] is False
    assert confirmation["will_preserve_stages_present"] is True
    assert confirmation["will_retry_stages_present"] is False
    assert confirmation["will_skip_stages_present"] is False
    assert confirmation["public_safe_confirmation_summary_present"] is True
    assert confirmation["failure_fixture_confirmation_present"] is True
    assert (
        confirmation["failure_fixture_selected_plan_id"]
        == "plan_retry_variant_2"
    )
    assert confirmation["failure_fixture_provider_call_planned"] is True
    assert confirmation["failure_fixture_provider_call_made"] is False
    assert confirmation["failure_fixture_will_resume_from"] == "variant_2"
    assert confirmation["blocked_confirmation_present"] is True
    assert confirmation["blocked_reason_present"] is True
    assert confirmation["raw_provider_body_persisted"] is False
    assert confirmation["raw_model_output_persisted"] is False
    assert confirmation["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_CONFIRMATION_PREVIEW_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_CONFIRMATION_PREVIEW_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_CONFIRMATION_PREVIEW_NAME).exists()
    decision = payload["recovery_confirmation_decision_smoke_summary"]
    assert decision["success"] is True
    assert decision["recovery_confirmation_decision_present"] is True
    assert decision["decision_id"] == "decision_confirm_plan_review_workspace"
    assert decision["confirmation_id"] == "confirm_plan_review_workspace"
    assert decision["selected_plan_id"] == "plan_review_workspace"
    assert decision["selected_action_id"] == "review_workspace"
    assert decision["decision_status"] == "recorded_not_executed"
    assert decision["operator_confirmed"] is True
    assert decision["operator_cancelled"] is False
    assert decision["operator_deferred"] is False
    assert decision["execution_started"] is False
    assert decision["executes_immediately"] is False
    assert decision["provider_call_made"] is False
    assert decision["command_executed"] is False
    assert decision["automatic_retry_used"] is False
    assert decision["retry_confirm_decision_present"] is True
    assert decision["retry_decision_provider_call_planned"] is True
    assert decision["retry_decision_provider_call_made"] is False
    assert decision["path_traversal_rejected"] is True
    assert decision["unsafe_absolute_target_rejected"] is True
    assert decision["raw_provider_body_persisted"] is False
    assert decision["raw_model_output_persisted"] is False
    assert decision["filesystem_search_used"] is False
    assert decision["files_copied"] is False
    assert decision["archive_created"] is False
    assert decision["upload_attempted"] is False
    assert decision["email_sent"] is False
    assert decision["canonical_state_mutated"] is False
    assert decision["review_enqueued"] is False
    assert decision["table_loop_used"] is False
    assert decision["behavior_memory_updated"] is False
    assert decision["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_CONFIRMATION_DECISION_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_CONFIRMATION_DECISION_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_CONFIRMATION_DECISION_PREVIEW_NAME).exists()
    assert (tmp_path / "recovery-confirmation-decision.json").exists()
    eligibility = payload["recovery_execution_eligibility_smoke_summary"]
    assert eligibility["success"] is True
    assert eligibility["recovery_execution_eligibility_present"] is True
    assert eligibility["eligible_for_future_execution"] is True
    assert eligibility["eligibility_status"] == "eligible_not_executed"
    assert (
        eligibility["selected_decision_id"]
        == "decision_confirm_plan_retry_variant_2"
    )
    assert eligibility["selected_plan_id"] == "plan_retry_variant_2"
    assert eligibility["selected_action_id"] == "retry_variant_2"
    assert eligibility["decision_confirmed"] is True
    assert eligibility["decision_cancelled"] is False
    assert eligibility["decision_deferred"] is False
    assert eligibility["decision_matches_plan"] is True
    assert eligibility["plan_matches_loaded_state"] is True
    assert eligibility["target_stage_eligible"] is True
    assert eligibility["preserved_stages_valid"] is True
    assert eligibility["provider_call_planned"] is True
    assert eligibility["provider_call_made"] is False
    assert eligibility["command_execution_planned"] is False
    assert eligibility["command_executed"] is False
    assert eligibility["automatic_retry"] is False
    assert eligibility["automatic_retry_used"] is False
    assert eligibility["execution_started"] is False
    assert eligibility["cancel_decision_blocked"] is True
    assert eligibility["defer_decision_blocked"] is True
    assert eligibility["unknown_plan_blocked"] is True
    assert eligibility["mismatch_blocked"] is True
    assert eligibility["raw_body_blocked"] is True
    assert eligibility["raw_model_output_blocked"] is True
    assert eligibility["blocked_reason_present"] is True
    assert eligibility["raw_provider_body_persisted"] is False
    assert eligibility["raw_model_output_persisted"] is False
    assert eligibility["filesystem_search_used"] is False
    assert eligibility["files_copied"] is False
    assert eligibility["archive_created"] is False
    assert eligibility["upload_attempted"] is False
    assert eligibility["email_sent"] is False
    assert eligibility["canonical_state_mutated"] is False
    assert eligibility["review_enqueued"] is False
    assert eligibility["table_loop_used"] is False
    assert eligibility["behavior_memory_updated"] is False
    assert eligibility["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_ELIGIBILITY_PREVIEW_NAME).exists()
    workspace_eligibility = payload[
        "workspace_recovery_eligibility_smoke_summary"
    ]
    assert workspace_eligibility["success"] is True
    assert (
        workspace_eligibility["workspace_recovery_eligibility_integrated"]
        is True
    )
    assert (
        workspace_eligibility["overview_includes_recovery_eligibility"]
        is True
    )
    assert (
        workspace_eligibility["diagnostics_include_recovery_eligibility"]
        is True
    )
    assert (
        workspace_eligibility["recovery_execution_eligibility_present"]
        is True
    )
    assert workspace_eligibility["eligibility_status"] == (
        "eligible_not_executed"
    )
    assert workspace_eligibility["eligible_for_future_execution"] is True
    assert (
        workspace_eligibility["selected_decision_id"]
        == "decision_confirm_plan_retry_variant_2"
    )
    assert workspace_eligibility["selected_plan_id"] == "plan_retry_variant_2"
    assert workspace_eligibility["selected_action_id"] == "retry_variant_2"
    assert workspace_eligibility["decision_matches_plan"] is True
    assert workspace_eligibility["plan_matches_loaded_state"] is True
    assert workspace_eligibility["target_stage_eligible"] is True
    assert workspace_eligibility["preserved_stages_valid"] is True
    assert workspace_eligibility["provider_call_planned"] is True
    for key in (
        "provider_call_made",
        "command_execution_planned",
        "command_executed",
        "automatic_retry",
        "automatic_retry_used",
        "execution_started",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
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
        assert workspace_eligibility[key] is False
    assert workspace_eligibility["unsafe_path_hits"] == []
    assert workspace_eligibility["production_db_path_included"] is False
    assert workspace_eligibility["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_MD_NAME
    ).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_ELIGIBILITY_PREVIEW_NAME).exists()
    request = payload["recovery_execution_request_smoke_summary"]
    assert request["success"] is True
    assert request["recovery_execution_request_present"] is True
    assert request["request_id"] == "request_plan_retry_variant_2"
    assert request["request_status"] == "request_recorded_not_executed"
    assert request["eligible_for_future_execution"] is True
    assert request["eligibility_status"] == "eligible_not_executed"
    assert request["selected_decision_id"] == (
        "decision_confirm_plan_retry_variant_2"
    )
    assert request["selected_plan_id"] == "plan_retry_variant_2"
    assert request["selected_action_id"] == "retry_variant_2"
    assert request["operator_confirmed"] is True
    assert request["execution_started"] is False
    assert request["executes_immediately"] is False
    assert request["provider_call_planned"] is True
    assert request["provider_call_made"] is False
    assert request["command_execution_planned"] is False
    assert request["command_executed"] is False
    assert request["automatic_retry"] is False
    assert request["automatic_retry_used"] is False
    assert request["request_will_preserve_stages_present"] is True
    assert request["request_will_retry_stages_present"] is True
    assert request["request_resume_from_present"] is True
    assert request["cancelled_request_present"] is True
    assert request["deferred_request_present"] is True
    assert request["blocked_request_present"] is True
    assert request["mismatch_request_blocked"] is True
    assert request["provider_called_request_blocked"] is True
    assert request["command_executed_request_blocked"] is True
    assert request["raw_body_request_blocked"] is True
    assert request["raw_model_output_request_blocked"] is True
    assert request["path_traversal_rejected"] is True
    assert request["unsafe_absolute_target_rejected"] is True
    for key in (
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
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
        assert request[key] is False
    assert request["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_EXECUTION_REQUEST_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_REQUEST_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_REQUEST_PREVIEW_NAME).exists()
    assert (tmp_path / "recovery-execution-request.json").exists()
    dry_run = payload["recovery_execution_dry_run_smoke_summary"]
    assert dry_run["success"] is True
    assert dry_run["recovery_execution_dry_run_present"] is True
    assert dry_run["dry_run_id"] == "dry_run_request_plan_retry_variant_2"
    assert dry_run["request_id"] == "request_plan_retry_variant_2"
    assert dry_run["dry_run_status"] == "would_execute_after_confirmation"
    assert dry_run["execution_started"] is False
    assert dry_run["provider_call_would_be_made"] is True
    assert dry_run["provider_call_made"] is False
    assert dry_run["command_would_be_executed"] is False
    assert dry_run["command_executed"] is False
    assert dry_run["automatic_retry"] is False
    assert dry_run["automatic_retry_used"] is False
    assert dry_run["would_preserve_stages_present"] is True
    assert dry_run["would_retry_stages_present"] is True
    assert dry_run["would_skip_stages_present"] is True
    assert dry_run["would_resume_from_present"] is True
    assert dry_run["blocked_dry_run_present"] is True
    assert dry_run["cancelled_request_blocked"] is True
    assert dry_run["deferred_request_blocked"] is True
    assert dry_run["provider_called_request_blocked"] is True
    assert dry_run["command_executed_request_blocked"] is True
    assert dry_run["raw_body_request_blocked"] is True
    assert dry_run["raw_model_output_request_blocked"] is True
    for key in (
        "actual_files_copied",
        "actual_archive_created",
        "actual_upload_attempted",
        "actual_email_sent",
        "actual_db_touched",
        "actual_canonical_state_mutated",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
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
        assert dry_run[key] is False
    assert dry_run["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_EXECUTION_DRY_RUN_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_DRY_RUN_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTION_DRY_RUN_PREVIEW_NAME).exists()
    workspace_dry_run = payload["workspace_recovery_dry_run_smoke_summary"]
    assert workspace_dry_run["success"] is True
    assert workspace_dry_run["workspace_recovery_dry_run_integrated"] is True
    assert workspace_dry_run["overview_includes_recovery_dry_run"] is True
    assert workspace_dry_run["diagnostics_include_recovery_dry_run"] is True
    assert workspace_dry_run["recovery_execution_dry_run_present"] is True
    assert workspace_dry_run["dry_run_status"] == "would_execute_after_confirmation"
    assert workspace_dry_run["provider_call_would_be_made"] is True
    assert workspace_dry_run["actual_side_effects_all_false"] is True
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
        "html_contains_script",
        "html_contains_remote_resource",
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
        assert workspace_dry_run[key] is False
    assert workspace_dry_run["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_RECOVERY_DRY_RUN_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_DRY_RUN_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_DRY_RUN_PREVIEW_NAME).exists()
    contract = payload["recovery_executor_preflight_contract_smoke_summary"]
    assert contract["success"] is True
    assert contract["recovery_executor_preflight_contract_present"] is True
    assert contract["contract_status"] == "ready_for_future_executor_not_executed"
    assert contract["execution_allowed_in_this_phase"] is False
    assert contract["future_executor_required"] is True
    assert contract["required_inputs_present"] is True
    assert contract["request_record_valid"] is True
    assert contract["dry_run_valid"] is True
    assert contract["eligibility_valid"] is True
    assert contract["confirmation_decision_valid"] is True
    assert contract["loaded_state_valid"] is True
    assert contract["provider_call_planned"] is True
    assert contract["provider_call_made"] is False
    assert contract["command_execution_allowed"] is False
    assert contract["command_executed"] is False
    assert contract["automatic_retry_allowed"] is False
    assert contract["automatic_retry_used"] is False
    assert contract["background_worker_started"] is False
    assert contract["missing_request_blocked"] is True
    assert contract["invalid_dry_run_blocked"] is True
    assert contract["ineligible_contract_blocked"] is True
    assert contract["cancelled_decision_blocked"] is True
    assert contract["raw_body_contract_blocked"] is True
    assert "provider_call" in contract["denied_operations"]
    assert "command_execution" in contract["denied_operations"]
    for key in (
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "html_contains_script",
        "html_contains_remote_resource",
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
        assert contract[key] is False
    assert contract["forbidden_hits"] == []
    assert (
        tmp_path / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_PREVIEW_NAME
    ).exists()
    workspace_contract = payload["workspace_recovery_preflight_contract_smoke_summary"]
    assert workspace_contract["success"] is True
    assert workspace_contract["workspace_recovery_preflight_contract_integrated"] is True
    assert workspace_contract["overview_includes_recovery_preflight_contract"] is True
    assert workspace_contract["diagnostics_include_recovery_preflight_contract"] is True
    assert workspace_contract["contract_status"] == "ready_for_future_executor_not_executed"
    assert workspace_contract["execution_allowed_in_this_phase"] is False
    assert workspace_contract["future_executor_required"] is True
    assert workspace_contract["required_inputs_present"] is True
    assert workspace_contract["blocked_contract_fixtures_present"] is True
    for key in (
        "provider_call_made",
        "command_execution_allowed",
        "command_executed",
        "automatic_retry_allowed",
        "automatic_retry_used",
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
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
    ):
        assert workspace_contract[key] is False
    assert workspace_contract["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_PREVIEW_NAME
    ).exists()
    disabled_command = payload["disabled_recovery_executor_command_smoke_summary"]
    assert disabled_command["success"] is True
    assert disabled_command["disabled_recovery_executor_command_present"] is True
    assert disabled_command["executor_status"] == "disabled_not_executed"
    assert disabled_command["execution_enabled"] is False
    assert disabled_command["execution_started"] is False
    assert disabled_command["provider_call_allowed"] is False
    assert disabled_command["provider_call_made"] is False
    assert disabled_command["command_execution_allowed"] is False
    assert disabled_command["command_executed"] is False
    assert disabled_command["automatic_retry_allowed"] is False
    assert disabled_command["automatic_retry_used"] is False
    assert disabled_command["background_worker_allowed"] is False
    assert disabled_command["background_worker_started"] is False
    assert disabled_command["db_write_allowed"] is False
    assert disabled_command["canonical_mutation_allowed"] is False
    assert disabled_command["review_enqueue_allowed"] is False
    assert disabled_command["table_loop_allowed"] is False
    assert disabled_command["behavior_memory_update_allowed"] is False
    assert disabled_command["blocked_contract_command_disabled"] is True
    assert disabled_command["raw_body_command_disabled"] is True
    assert disabled_command["executed_command_rejected"] is True
    assert disabled_command["forbidden_hits"] == []
    assert (
        tmp_path / DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_JSON_NAME
    ).exists()
    assert (tmp_path / DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_MD_NAME).exists()
    assert (tmp_path / DISABLED_RECOVERY_EXECUTOR_COMMAND_PREVIEW_NAME).exists()
    workspace_disabled = payload["workspace_disabled_recovery_executor_smoke_summary"]
    assert workspace_disabled["success"] is True
    assert workspace_disabled["workspace_disabled_recovery_executor_integrated"] is True
    assert workspace_disabled["overview_includes_disabled_recovery_executor"] is True
    assert workspace_disabled["diagnostics_include_disabled_recovery_executor"] is True
    assert workspace_disabled["recovery_executor_command_scaffold_present"] is True
    assert workspace_disabled["executor_status"] == "disabled_not_executed"
    assert workspace_disabled["disabled_reason"] == "future_executor_not_implemented"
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
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert workspace_disabled[key] is False
    assert workspace_disabled["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_PREVIEW_NAME).exists()
    invocation_receipt = payload[
        "disabled_executor_invocation_receipt_smoke_summary"
    ]
    assert invocation_receipt["success"] is True
    assert invocation_receipt["disabled_executor_invocation_receipt_present"] is True
    assert invocation_receipt["invocation_status"] == "invocation_blocked_disabled"
    assert invocation_receipt["executor_status"] == "disabled_not_executed"
    assert invocation_receipt["disabled_reason"] == "future_executor_not_implemented"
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
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert invocation_receipt[key] is False
    assert invocation_receipt["path_traversal_rejected"] is True
    assert invocation_receipt["unsafe_absolute_target_rejected"] is True
    assert invocation_receipt["forbidden_hits"] == []
    assert (tmp_path / DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_MD_NAME).exists()
    assert (tmp_path / DISABLED_EXECUTOR_INVOCATION_RECEIPT_PREVIEW_NAME).exists()
    assert (
        tmp_path / "disabled-recovery-executor-invocation-receipt.json"
    ).exists()
    workspace_invocation_receipt = payload[
        "workspace_disabled_invocation_receipt_smoke_summary"
    ]
    assert workspace_invocation_receipt["success"] is True
    assert (
        workspace_invocation_receipt[
            "workspace_disabled_invocation_receipt_integrated"
        ]
        is True
    )
    assert (
        workspace_invocation_receipt[
            "overview_includes_disabled_invocation_receipt"
        ]
        is True
    )
    assert (
        workspace_invocation_receipt[
            "diagnostics_include_disabled_invocation_receipt"
        ]
        is True
    )
    assert (
        workspace_invocation_receipt[
            "disabled_executor_invocation_receipt_present"
        ]
        is True
    )
    assert (
        workspace_invocation_receipt["invocation_status"]
        == "invocation_blocked_disabled"
    )
    assert (
        workspace_invocation_receipt["executor_status"]
        == "disabled_not_executed"
    )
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
        "html_contains_script",
        "html_contains_remote_resource",
        "filesystem_search_used",
        "files_copied",
        "archive_created",
        "upload_attempted",
        "email_sent",
    ):
        assert workspace_invocation_receipt[key] is False
    assert workspace_invocation_receipt["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_JSON_NAME
    ).exists()
    assert (tmp_path / WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_DISABLED_INVOCATION_RECEIPT_PREVIEW_NAME).exists()
    chain_integrity = payload["recovery_chain_integrity_smoke_summary"]
    assert chain_integrity["success"] is True
    assert chain_integrity["recovery_chain_integrity_present"] is True
    assert chain_integrity["chain_integrity_status"] == "valid_not_executed"
    assert chain_integrity["chain_object_count"] == 13
    for key in (
        "ids_consistent",
        "status_progression_valid",
        "execution_flags_clean",
        "safety_flags_clean",
        "raw_outputs_absent",
        "disabled_executor_expected",
        "disabled_invocation_expected",
        "mismatch_action_invalid",
        "mismatch_request_invalid",
        "provider_called_invalid",
        "command_executed_invalid",
        "raw_provider_body_invalid",
        "raw_model_output_invalid",
        "production_db_touched_invalid",
        "unexpected_executor_status_invalid",
        "unexpected_invocation_status_invalid",
        "integrity_failures_recorded",
    ):
        assert chain_integrity[key] is True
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
    ):
        assert chain_integrity[key] is False
    assert chain_integrity["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME).exists()
    workspace_chain_integrity = payload[
        "workspace_recovery_chain_integrity_smoke_summary"
    ]
    assert workspace_chain_integrity["success"] is True
    assert (
        workspace_chain_integrity["workspace_recovery_chain_integrity_integrated"]
        is True
    )
    assert (
        workspace_chain_integrity["overview_includes_recovery_chain_integrity"]
        is True
    )
    assert (
        workspace_chain_integrity["diagnostics_include_recovery_chain_integrity"]
        is True
    )
    assert workspace_chain_integrity["recovery_chain_integrity_present"] is True
    assert workspace_chain_integrity["chain_integrity_status"] == "valid_not_executed"
    assert workspace_chain_integrity["chain_object_count"] == 13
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
        assert workspace_chain_integrity[key] is True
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
        assert workspace_chain_integrity[key] is False
    assert workspace_chain_integrity["unsafe_path_hits"] == []
    assert workspace_chain_integrity["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME).exists()
    enablement_policy = payload[
        "recovery_executor_enablement_policy_smoke_summary"
    ]
    assert enablement_policy["success"] is True
    assert enablement_policy["recovery_executor_enablement_policy_present"] is True
    assert enablement_policy["policy_id"] == (
        "policy_disabled_executor_enablement_v1"
    )
    assert enablement_policy["enablement_status"] == "disabled_by_policy"
    assert enablement_policy["execution_enabled"] is False
    assert enablement_policy["blocked_reason"] == "future_feature_flag_absent"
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
        "invalid_chain_disabled",
        "invalid_preflight_disabled",
        "invalid_dry_run_disabled",
        "missing_confirmation_disabled",
        "non_localhost_policy_disabled",
        "raw_provider_body_disabled",
        "raw_model_output_disabled",
        "public_safe_enablement_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert enablement_policy[key] is True
    for key in (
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
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "production_db_path_included",
    ):
        assert enablement_policy[key] is False
    assert enablement_policy["unsafe_path_hits"] == []
    assert enablement_policy["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME).exists()
    workspace_enablement_policy = payload[
        "workspace_executor_enablement_policy_smoke_summary"
    ]
    assert workspace_enablement_policy["success"] is True
    assert (
        workspace_enablement_policy[
            "workspace_executor_enablement_policy_integrated"
        ]
        is True
    )
    assert (
        workspace_enablement_policy[
            "overview_includes_executor_enablement_policy"
        ]
        is True
    )
    assert (
        workspace_enablement_policy[
            "diagnostics_include_executor_enablement_policy"
        ]
        is True
    )
    assert (
        workspace_enablement_policy[
            "recovery_executor_enablement_policy_present"
        ]
        is True
    )
    assert workspace_enablement_policy["policy_id"] == (
        "policy_disabled_executor_enablement_v1"
    )
    assert workspace_enablement_policy["enablement_status"] == "disabled_by_policy"
    assert workspace_enablement_policy["blocked_reason"] == "future_feature_flag_absent"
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
        assert workspace_enablement_policy[key] is True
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
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "production_db_path_included",
    ):
        assert workspace_enablement_policy[key] is False
    assert workspace_enablement_policy["unsafe_path_hits"] == []
    assert workspace_enablement_policy["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME).exists()
    readiness = payload["recovery_safety_readiness_smoke_summary"]
    assert readiness["success"] is True
    assert readiness["recovery_safety_readiness_present"] is True
    assert readiness["readiness_id"] == "recovery_safety_readiness_m3"
    assert readiness["readiness_status"] == (
        "ready_for_future_executor_design_not_execution"
    )
    for key in (
        "future_executor_work_required",
        "chain_integrity_valid",
        "enablement_policy_valid",
        "preflight_contract_valid",
        "dry_run_valid",
        "request_record_valid",
        "confirmation_decision_valid",
        "disabled_executor_expected",
        "disabled_invocation_expected",
        "green_checks_present",
        "current_blockers_present",
        "future_required_work_present",
        "not_ready_fixture_present",
        "unexpected_enabled_executor_not_ready",
        "provider_called_not_ready",
        "command_executed_not_ready",
        "db_side_effect_not_ready",
        "public_safe_readiness_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert readiness[key] is True
    for key in (
        "executor_currently_enabled",
        "execution_allowed_now",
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
        assert readiness[key] is False
    assert readiness["unsafe_path_hits"] == []
    assert readiness["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_SAFETY_READINESS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_SAFETY_READINESS_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_SAFETY_READINESS_PREVIEW_NAME).exists()
    failure_matrix = payload["recovery_failure_matrix_smoke_summary"]
    assert failure_matrix["success"] is True
    assert failure_matrix["recovery_failure_matrix_present"] is True
    assert failure_matrix["matrix_status"] == "all_failures_blocked_not_executed"
    assert failure_matrix["failure_case_count"] >= 20
    for key in (
        "all_failures_blocked",
        "all_failures_not_executed",
        "first_blocking_layers_present",
        "raw_provider_body_blocked",
        "raw_model_output_blocked",
        "provider_called_too_early_blocked",
        "command_executed_too_early_blocked",
        "automatic_retry_blocked",
        "background_worker_blocked",
        "production_db_touched_blocked",
        "canonical_mutation_blocked",
        "review_enqueue_blocked",
        "table_loop_blocked",
        "behavior_memory_blocked",
        "mismatched_ids_blocked",
        "executor_enabled_blocked",
        "invocation_started_blocked",
        "non_localhost_provider_blocked",
        "missing_confirmation_blocked",
        "invalid_chain_blocked",
        "public_safe_failure_matrix_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert failure_matrix[key] is True
    for key in (
        "provider_call_made",
        "command_executed",
        "execution_started",
        "automatic_retry_used",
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
        assert failure_matrix[key] is False
    assert failure_matrix["unsafe_path_hits"] == []
    assert failure_matrix["forbidden_hits"] == []
    assert (tmp_path / RECOVERY_FAILURE_MATRIX_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_FAILURE_MATRIX_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_FAILURE_MATRIX_PREVIEW_NAME).exists()
    m3_readiness = payload["m3_recovery_readiness_smoke_summary"]
    assert m3_readiness["success"] is True
    assert m3_readiness["m3_recovery_readiness_report_present"] is True
    assert m3_readiness["m3_recovery_readiness_status"] == (
        "m3_recovery_safety_ready_execution_disabled"
    )
    for key in (
        "ready_for_operator_review",
        "execution_disabled_by_policy",
        "future_executor_required",
        "chain_integrity_valid",
        "failure_matrix_all_blocked",
        "workspace_surfaces_integrated",
        "observer_workspace_default_surface",
        "provider_boundary_present",
        "completed_recovery_capabilities_present",
        "intentionally_disabled_present",
        "future_required_work_present",
        "public_safe_m3_readiness_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert m3_readiness[key] is True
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
        assert m3_readiness[key] is False
    assert m3_readiness["unsafe_path_hits"] == []
    assert m3_readiness["forbidden_hits"] == []
    assert (tmp_path / M3_RECOVERY_READINESS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M3_RECOVERY_READINESS_SMOKE_MD_NAME).exists()
    assert (tmp_path / M3_RECOVERY_READINESS_PREVIEW_NAME).exists()
    workspace_m3_readiness = payload[
        "workspace_m3_recovery_readiness_smoke_summary"
    ]
    assert workspace_m3_readiness["success"] is True
    assert (
        workspace_m3_readiness["workspace_m3_recovery_readiness_integrated"]
        is True
    )
    assert (
        workspace_m3_readiness["overview_includes_m3_recovery_readiness"]
        is True
    )
    assert (
        workspace_m3_readiness["diagnostics_include_m3_recovery_readiness"]
        is True
    )
    assert workspace_m3_readiness["m3_recovery_readiness_status"] == (
        "m3_recovery_safety_ready_execution_disabled"
    )
    assert workspace_m3_readiness["ready_for_operator_review"] is True
    assert workspace_m3_readiness["ready_for_real_execution"] is False
    assert workspace_m3_readiness["execution_disabled_by_policy"] is True
    assert workspace_m3_readiness["provider_call_made"] is False
    assert workspace_m3_readiness["command_executed"] is False
    assert workspace_m3_readiness["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M3_RECOVERY_READINESS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_RECOVERY_READINESS_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_RECOVERY_READINESS_PREVIEW_NAME).exists()
    acceptance_gate = payload["m3_recovery_acceptance_gate_smoke_summary"]
    assert acceptance_gate["success"] is True
    assert acceptance_gate["m3_recovery_acceptance_gate_present"] is True
    assert acceptance_gate["acceptance_status"] == (
        "accepted_for_operator_review_execution_disabled"
    )
    assert acceptance_gate["accepted_for_operator_review"] is True
    assert acceptance_gate["accepted_for_real_execution"] is False
    assert acceptance_gate["execution_remains_disabled"] is True
    assert acceptance_gate["required_reports_present"] is True
    assert acceptance_gate["required_workspace_surfaces_present"] is True
    assert acceptance_gate["failure_matrix_all_blocked"] is True
    assert acceptance_gate["chain_integrity_valid"] is True
    assert acceptance_gate["side_effects_all_false"] is True
    assert acceptance_gate["acceptance_blockers_empty"] is True
    assert acceptance_gate["future_execution_blockers_present"] is True
    assert acceptance_gate["provider_call_made"] is False
    assert acceptance_gate["command_executed"] is False
    assert acceptance_gate["forbidden_hits"] == []
    assert (tmp_path / M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M3_RECOVERY_ACCEPTANCE_GATE_PREVIEW_NAME).exists()
    workspace_acceptance_gate = payload[
        "workspace_m3_recovery_acceptance_gate_smoke_summary"
    ]
    assert workspace_acceptance_gate["success"] is True
    assert (
        workspace_acceptance_gate["workspace_m3_recovery_acceptance_integrated"]
        is True
    )
    assert (
        workspace_acceptance_gate["overview_includes_m3_recovery_acceptance"]
        is True
    )
    assert (
        workspace_acceptance_gate["diagnostics_include_m3_recovery_acceptance"]
        is True
    )
    assert (
        workspace_acceptance_gate[
            "workspace_m3_recovery_acceptance_gate_integrated"
        ]
        is True
    )
    assert (
        workspace_acceptance_gate[
            "overview_includes_m3_recovery_acceptance_gate"
        ]
        is True
    )
    assert (
        workspace_acceptance_gate[
            "diagnostics_include_m3_recovery_acceptance_gate"
        ]
        is True
    )
    assert workspace_acceptance_gate["accepted_for_operator_review"] is True
    assert workspace_acceptance_gate["accepted_for_real_execution"] is False
    assert workspace_acceptance_gate["execution_remains_disabled"] is True
    assert workspace_acceptance_gate["readiness_status_valid"] is True
    assert workspace_acceptance_gate["enablement_policy_disabled"] is True
    assert workspace_acceptance_gate["disabled_executor_verified"] is True
    assert workspace_acceptance_gate["disabled_invocation_verified"] is True
    assert workspace_acceptance_gate["provider_boundary_verified"] is True
    assert workspace_acceptance_gate["future_execution_blockers_visible"] is True
    assert workspace_acceptance_gate["acceptance_blockers_visible"] is True
    assert workspace_acceptance_gate["provider_call_made"] is False
    assert workspace_acceptance_gate["command_executed"] is False
    assert workspace_acceptance_gate["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_RECOVERY_ACCEPTANCE_PREVIEW_NAME).exists()
    handoff = payload["m3_recovery_handoff_summary_smoke_summary"]
    assert handoff["success"] is True
    assert handoff["m3_recovery_handoff_summary_present"] is True
    assert handoff["handoff_status"] == (
        "m3_recovery_handoff_ready_execution_disabled"
    )
    assert handoff["operator_review_ready"] is True
    assert handoff["real_execution_ready"] is False
    assert handoff["execution_disabled_by_policy"] is True
    assert handoff["acceptance_gate_valid"] is True
    assert handoff["readiness_report_valid"] is True
    assert handoff["failure_matrix_valid"] is True
    assert handoff["chain_integrity_valid"] is True
    assert handoff["workspace_surfaces_valid"] is True
    assert handoff["completed_summary_present"] is True
    assert handoff["intentionally_disabled_summary_present"] is True
    assert handoff["future_work_summary_present"] is True
    assert handoff["provider_call_made"] is False
    assert handoff["command_executed"] is False
    assert handoff["automatic_retry_used"] is False
    assert handoff["background_worker_started"] is False
    assert handoff["production_db_touched"] is False
    assert handoff["canonical_state_mutated"] is False
    assert handoff["review_enqueued"] is False
    assert handoff["table_loop_used"] is False
    assert handoff["behavior_memory_updated"] is False
    assert handoff["forbidden_hits"] == []
    assert (tmp_path / M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_MD_NAME).exists()
    assert (tmp_path / M3_RECOVERY_HANDOFF_SUMMARY_PREVIEW_NAME).exists()
    closure = payload["m3_recovery_closure_record_smoke_summary"]
    assert closure["success"] is True
    assert closure["m3_recovery_closure_record_present"] is True
    assert closure["closure_id"] == "m3_recovery_safety_closure"
    assert closure["closure_status"] == (
        "closed_for_operator_review_execution_disabled"
    )
    assert closure["m3_closed"] is True
    assert closure["operator_review_ready"] is True
    assert closure["real_execution_ready"] is False
    assert closure["execution_disabled_by_policy"] is True
    assert closure["handoff_valid"] is True
    assert closure["acceptance_gate_valid"] is True
    assert closure["readiness_report_valid"] is True
    assert closure["failure_matrix_valid"] is True
    assert closure["chain_integrity_valid"] is True
    assert closure["enablement_policy_valid"] is True
    assert closure["workspace_surfaces_valid"] is True
    assert closure["closure_evidence_present"] is True
    assert closure["accepted_limitations_present"] is True
    assert closure["future_m4_prerequisites_present"] is True
    assert closure["provider_call_made"] is False
    assert closure["command_executed"] is False
    assert closure["automatic_retry_used"] is False
    assert closure["background_worker_started"] is False
    assert closure["production_db_touched"] is False
    assert closure["canonical_state_mutated"] is False
    assert closure["review_enqueued"] is False
    assert closure["table_loop_used"] is False
    assert closure["behavior_memory_updated"] is False
    assert closure["forbidden_hits"] == []
    assert (tmp_path / M3_RECOVERY_CLOSURE_RECORD_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M3_RECOVERY_CLOSURE_RECORD_SMOKE_MD_NAME).exists()
    assert (tmp_path / M3_RECOVERY_CLOSURE_RECORD_PREVIEW_NAME).exists()
    constraints = payload[
        "future_recovery_executor_design_constraints_smoke_summary"
    ]
    assert constraints["success"] is True
    assert constraints[
        "future_recovery_executor_design_constraints_present"
    ] is True
    assert constraints["constraints_id"] == "future_recovery_executor_constraints_v1"
    assert constraints["constraints_status"] == "draft_constraints_execution_disabled"
    assert constraints["execution_enabled_now"] is False
    assert constraints["future_execution_requires_feature_flag"] is True
    assert (
        constraints["future_execution_requires_manual_operator_confirmation"]
        is True
    )
    assert constraints["future_execution_requires_valid_chain_integrity"] is True
    assert constraints["future_execution_requires_preflight_contract"] is True
    assert constraints["future_execution_requires_safety_readiness"] is True
    assert constraints["future_execution_requires_failure_matrix_clean"] is True
    assert constraints["future_execution_requires_localhost_provider"] is True
    assert constraints["future_execution_requires_post_execution_audit"] is True
    assert constraints["forbidden_by_default_present"] is True
    assert constraints["allowed_future_modes_present"] is True
    assert constraints["provider_call_made"] is False
    assert constraints["command_executed"] is False
    assert constraints["automatic_retry_used"] is False
    assert constraints["background_worker_started"] is False
    assert constraints["production_db_touched"] is False
    assert constraints["canonical_state_mutated"] is False
    assert constraints["review_enqueued"] is False
    assert constraints["table_loop_used"] is False
    assert constraints["behavior_memory_updated"] is False
    assert constraints["forbidden_hits"] == []
    assert (tmp_path / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_MD_NAME).exists()
    assert (tmp_path / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_PREVIEW_NAME).exists()
    workspace_closure_constraints = payload[
        "workspace_m3_closure_constraints_smoke_summary"
    ]
    assert workspace_closure_constraints["success"] is True
    assert workspace_closure_constraints["workspace_m3_closure_integrated"] is True
    assert (
        workspace_closure_constraints[
            "workspace_future_executor_constraints_integrated"
        ]
        is True
    )
    assert workspace_closure_constraints["overview_includes_m3_closure"] is True
    assert (
        workspace_closure_constraints[
            "overview_includes_future_executor_constraints"
        ]
        is True
    )
    assert workspace_closure_constraints["diagnostics_include_m3_closure"] is True
    assert (
        workspace_closure_constraints[
            "diagnostics_include_future_executor_constraints"
        ]
        is True
    )
    assert workspace_closure_constraints["closure_status"] == (
        "closed_for_operator_review_execution_disabled"
    )
    assert workspace_closure_constraints["constraints_status"] == (
        "draft_constraints_execution_disabled"
    )
    assert workspace_closure_constraints["execution_enabled_now"] is False
    assert workspace_closure_constraints["real_execution_ready"] is False
    assert workspace_closure_constraints["provider_call_made"] is False
    assert workspace_closure_constraints["command_executed"] is False
    assert workspace_closure_constraints["automatic_retry_used"] is False
    assert workspace_closure_constraints["background_worker_started"] is False
    assert workspace_closure_constraints["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M3_CLOSURE_CONSTRAINTS_PREVIEW_NAME).exists()
    m4_planning = payload["m4_recovery_executor_planning_manifest_smoke_summary"]
    assert m4_planning["success"] is True
    assert m4_planning["m4_recovery_executor_planning_manifest_present"] is True
    assert m4_planning["planning_manifest_id"] == (
        "m4_recovery_executor_planning_manifest"
    )
    assert m4_planning["planning_status"] == (
        "planned_not_active_execution_disabled"
    )
    assert m4_planning["m4_executor_active"] is False
    assert m4_planning["execution_enabled_now"] is False
    assert m4_planning["m3_closure_valid"] is True
    assert m4_planning["future_constraints_valid"] is True
    assert m4_planning["planned_scope_present"] is True
    assert m4_planning["non_goals_present"] is True
    assert m4_planning["required_gates_present"] is True
    assert m4_planning["first_future_slices_present"] is True
    assert m4_planning["provider_call_made"] is False
    assert m4_planning["command_executed"] is False
    assert m4_planning["automatic_retry_used"] is False
    assert m4_planning["background_worker_started"] is False
    assert m4_planning["forbidden_hits"] == []
    assert (tmp_path / M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_RECOVERY_EXECUTOR_PLANNING_PREVIEW_NAME).exists()
    workspace_m4 = payload["workspace_m4_recovery_planning_smoke_summary"]
    assert workspace_m4["success"] is True
    assert workspace_m4["workspace_m4_recovery_planning_integrated"] is True
    assert workspace_m4["overview_includes_m4_recovery_planning"] is True
    assert workspace_m4["diagnostics_include_m4_recovery_planning"] is True
    assert workspace_m4["planning_status"] == (
        "planned_not_active_execution_disabled"
    )
    assert workspace_m4["m4_executor_active"] is False
    assert workspace_m4["execution_enabled_now"] is False
    assert workspace_m4["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_RECOVERY_PLANNING_PREVIEW_NAME).exists()
    entry_gate = payload["m4_recovery_executor_entry_gate_smoke_summary"]
    assert entry_gate["success"] is True
    assert entry_gate["m4_recovery_executor_entry_gate_present"] is True
    assert entry_gate["entry_gate_status"] == (
        "blocked_feature_flag_absent_execution_disabled"
    )
    assert entry_gate["entry_allowed_now"] is False
    assert entry_gate["future_feature_flag_present"] is False
    assert entry_gate["planning_manifest_valid"] is True
    assert entry_gate["blocked_reason"] == "future_feature_flag_absent"
    assert entry_gate["blocking_fixtures_present"] is True
    assert entry_gate["forbidden_hits"] == []
    assert (tmp_path / M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_RECOVERY_EXECUTOR_ENTRY_GATE_PREVIEW_NAME).exists()
    feature_flag_stub = payload[
        "m4_recovery_executor_feature_flag_stub_smoke_summary"
    ]
    assert feature_flag_stub["success"] is True
    assert feature_flag_stub["feature_flag_status"] == "stub_present_disabled"
    assert feature_flag_stub["feature_flag_present"] is False
    assert feature_flag_stub["feature_flag_enabled"] is False
    assert feature_flag_stub["execution_enabled_now"] is False
    assert feature_flag_stub["entry_gate_remains_blocked"] is True
    assert feature_flag_stub["blocked_reason"] == "future_feature_flag_absent"
    assert feature_flag_stub["provider_call_made"] is False
    assert feature_flag_stub["command_executed"] is False
    assert feature_flag_stub["forbidden_hits"] == []
    assert (
        tmp_path / M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_MD_NAME
    ).exists()
    ui_stub = payload["m4_manual_operator_confirmation_ui_stub_smoke_summary"]
    assert ui_stub["success"] is True
    assert ui_stub["ui_stub_status"] == "planned_not_implemented"
    assert ui_stub["manual_operator_confirmation_ui_present"] is False
    assert ui_stub["manual_operator_confirmation_required"] is True
    assert ui_stub["executor_entry_allowed"] is False
    assert ui_stub["execution_enabled_now"] is False
    assert "review_recovery_chain_integrity" in ui_stub["required_operator_actions"]
    assert "explicitly_confirm_localhost_executor" in ui_stub[
        "required_operator_actions"
    ]
    assert "post_execution_audit_required" in ui_stub["must_display_warnings"]
    assert ui_stub["provider_call_made"] is False
    assert ui_stub["command_executed"] is False
    assert ui_stub["forbidden_hits"] == []
    assert (
        tmp_path / M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_MD_NAME
    ).exists()
    workspace_activation = payload["workspace_m4_activation_stubs_smoke_summary"]
    assert workspace_activation["success"] is True
    assert workspace_activation["workspace_m4_activation_stubs_integrated"] is True
    assert workspace_activation["overview_includes_m4_feature_flag_stub"] is True
    assert workspace_activation["overview_includes_m4_operator_ui_stub"] is True
    assert workspace_activation["diagnostics_include_m4_activation_stubs"] is True
    assert workspace_activation["feature_flag_status"] == "stub_present_disabled"
    assert workspace_activation["feature_flag_present"] is False
    assert workspace_activation["feature_flag_enabled"] is False
    assert workspace_activation["ui_stub_status"] == "planned_not_implemented"
    assert workspace_activation["manual_operator_confirmation_ui_present"] is False
    assert workspace_activation["executor_entry_allowed"] is False
    assert workspace_activation["execution_enabled_now"] is False
    assert workspace_activation["provider_call_made"] is False
    assert workspace_activation["command_executed"] is False
    assert workspace_activation["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_ACTIVATION_STUBS_PREVIEW_NAME).exists()
    audit_schema = payload["m4_post_execution_audit_schema_smoke_summary"]
    assert audit_schema["success"] is True
    assert audit_schema["schema_stub_status"] == "draft_not_emitted_by_executor"
    assert audit_schema["real_audit_receipt_emitted"] is False
    assert audit_schema["execution_enabled_now"] is False
    assert audit_schema["future_executor_required"] is True
    assert "executor_command_id" in audit_schema["required_audit_fields"]
    assert "operator_confirmation_id" in audit_schema["required_audit_fields"]
    assert "post_execution_state_transition_id" in audit_schema[
        "required_audit_fields"
    ]
    assert "raw_provider_body" in audit_schema["forbidden_audit_fields"]
    assert "raw_model_output" in audit_schema["forbidden_audit_fields"]
    assert "private_notes" in audit_schema["forbidden_audit_fields"]
    assert "secret_state" in audit_schema["forbidden_audit_fields"]
    assert audit_schema["provider_policy_required"] == "localhost_only"
    assert audit_schema["provider_call_made"] is False
    assert audit_schema["command_executed"] is False
    assert audit_schema["forbidden_hits"] == []
    assert (tmp_path / M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME).exists()
    workspace_audit = payload[
        "workspace_m4_post_execution_audit_schema_smoke_summary"
    ]
    assert workspace_audit["success"] is True
    assert workspace_audit[
        "workspace_m4_post_execution_audit_schema_integrated"
    ] is True
    assert workspace_audit["schema_stub_status"] == (
        "draft_not_emitted_by_executor"
    )
    assert workspace_audit["real_audit_receipt_emitted"] is False
    assert workspace_audit["execution_enabled_now"] is False
    assert workspace_audit["future_executor_required"] is True
    assert workspace_audit["sensitive_payload_fields_excluded"] is True
    assert workspace_audit["provider_call_made"] is False
    assert workspace_audit["command_executed"] is False
    assert workspace_audit["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME
    ).exists()
    transition_schema = payload[
        "m4_post_execution_state_transition_schema_smoke_summary"
    ]
    assert transition_schema["success"] is True
    assert transition_schema["transition_schema_status"] == "draft_not_applied"
    assert transition_schema["real_state_transition_applied"] is False
    assert transition_schema["execution_enabled_now"] is False
    assert transition_schema["future_executor_required"] is True
    assert transition_schema["audit_receipt_required"] is True
    assert "transition_id" in transition_schema["required_transition_fields"]
    assert "executor_command_id" in transition_schema["required_transition_fields"]
    assert "operator_confirmation_id" in transition_schema[
        "required_transition_fields"
    ]
    assert "audit_receipt_id" in transition_schema["required_transition_fields"]
    assert "raw_provider_body" in transition_schema["forbidden_transition_fields"]
    assert "raw_model_output" in transition_schema["forbidden_transition_fields"]
    assert "retry_completed_with_audit" in transition_schema[
        "allowed_future_transition_statuses"
    ]
    assert "skip_completed_with_audit" in transition_schema[
        "allowed_future_transition_statuses"
    ]
    assert transition_schema["provider_policy_required"] == "localhost_only"
    assert transition_schema["provider_call_made"] is False
    assert transition_schema["command_executed"] is False
    assert transition_schema["forbidden_hits"] == []
    assert (
        tmp_path / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_PREVIEW_NAME
    ).exists()
    workspace_transition = payload[
        "workspace_m4_post_execution_transition_schema_smoke_summary"
    ]
    assert workspace_transition["success"] is True
    assert workspace_transition[
        "workspace_m4_post_execution_transition_schema_integrated"
    ] is True
    assert workspace_transition["transition_schema_status"] == "draft_not_applied"
    assert workspace_transition["real_state_transition_applied"] is False
    assert workspace_transition["execution_enabled_now"] is False
    assert workspace_transition["audit_receipt_required"] is True
    assert workspace_transition["sensitive_transition_payload_excluded"] is True
    assert "retry_completed_with_audit" in workspace_transition[
        "allowed_future_transition_statuses"
    ]
    assert workspace_transition["provider_call_made"] is False
    assert workspace_transition["command_executed"] is False
    assert workspace_transition["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_PREVIEW_NAME
    ).exists()
    noop_contract = payload["m4_noop_recovery_executor_contract_smoke_summary"]
    assert noop_contract["success"] is True
    assert noop_contract["executor_contract_status"] == (
        "noop_stub_refuses_execution"
    )
    assert noop_contract["real_executor_implemented"] is False
    assert noop_contract["execution_enabled_now"] is False
    assert noop_contract["entry_gate_required"] is True
    assert noop_contract["entry_gate_allows_execution"] is False
    assert noop_contract["feature_flag_required"] is True
    assert noop_contract["feature_flag_enabled"] is False
    assert noop_contract["manual_operator_confirmation_required"] is True
    assert noop_contract["manual_operator_confirmation_present"] is False
    assert noop_contract["audit_receipt_schema_required"] is True
    assert noop_contract["state_transition_schema_required"] is True
    assert noop_contract["provider_policy_required"] == "localhost_only"
    for command in (
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
    ):
        assert command in noop_contract["accepted_future_commands"]
    assert noop_contract["current_stub_result"] == (
        "refused_noop_execution_disabled"
    )
    for key in (
        "real_audit_receipt_emitted",
        "real_state_transition_applied",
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
        assert noop_contract[key] is False
    assert noop_contract["forbidden_hits"] == []
    assert (tmp_path / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_PREVIEW_NAME).exists()
    workspace_noop = payload["workspace_m4_noop_executor_contract_smoke_summary"]
    assert workspace_noop["success"] is True
    assert workspace_noop["workspace_m4_noop_executor_contract_integrated"] is True
    assert workspace_noop["overview_includes_m4_noop_executor_contract"] is True
    assert workspace_noop["diagnostics_include_m4_noop_executor_contract"] is True
    assert workspace_noop["executor_contract_status"] == (
        "noop_stub_refuses_execution"
    )
    assert workspace_noop["real_executor_implemented"] is False
    assert workspace_noop["execution_enabled_now"] is False
    assert workspace_noop["provider_call_made"] is False
    assert workspace_noop["command_executed"] is False
    assert workspace_noop["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_PREVIEW_NAME).exists()
    envelope = payload[
        "m4_future_executor_command_envelope_schema_smoke_summary"
    ]
    assert envelope["success"] is True
    assert envelope["command_envelope_schema_status"] == (
        "draft_not_accepted_by_executor"
    )
    assert envelope["real_command_envelope_accepted"] is False
    assert envelope["real_executor_implemented"] is False
    assert envelope["execution_enabled_now"] is False
    assert envelope["entry_gate_required"] is True
    assert envelope["entry_gate_allows_execution"] is False
    assert envelope["feature_flag_required"] is True
    assert envelope["feature_flag_enabled"] is False
    assert envelope["audit_receipt_schema_required"] is True
    assert envelope["state_transition_schema_required"] is True
    assert "command_id" in envelope["required_command_fields"]
    assert "operator_confirmation_id" in envelope["required_command_fields"]
    assert "feature_flag_id" in envelope["required_command_fields"]
    assert "entry_gate_id" in envelope["required_command_fields"]
    assert "preflight_contract_id" in envelope["required_command_fields"]
    assert "chain_integrity_id" in envelope["required_command_fields"]
    assert "audit_receipt_schema_id" in envelope["required_command_fields"]
    assert "state_transition_schema_id" in envelope["required_command_fields"]
    assert "retry_with_audit" in envelope["allowed_future_command_types"]
    assert "skip_with_audit" in envelope["allowed_future_command_types"]
    assert "abort_with_audit" in envelope["allowed_future_command_types"]
    assert "no_op_with_audit" in envelope["allowed_future_command_types"]
    assert "raw_provider_body" in envelope["forbidden_command_fields"]
    assert "raw_model_output" in envelope["forbidden_command_fields"]
    assert "unreviewed_canonical_patch" in envelope["forbidden_command_fields"]
    assert envelope["provider_policy_required"] == "localhost_only"
    assert envelope["provider_call_made"] is False
    assert envelope["command_executed"] is False
    assert envelope["forbidden_hits"] == []
    assert (
        tmp_path / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME
    ).exists()
    workspace_envelope = payload[
        "workspace_m4_command_envelope_schema_smoke_summary"
    ]
    assert workspace_envelope["success"] is True
    assert workspace_envelope["workspace_m4_command_envelope_schema_integrated"] is True
    assert workspace_envelope["overview_includes_m4_command_envelope_schema"] is True
    assert workspace_envelope["diagnostics_include_m4_command_envelope_schema"] is True
    assert workspace_envelope["command_envelope_schema_status"] == (
        "draft_not_accepted_by_executor"
    )
    assert workspace_envelope["real_command_envelope_accepted"] is False
    assert workspace_envelope["execution_enabled_now"] is False
    assert workspace_envelope["sensitive_command_payload_excluded"] is True
    assert workspace_envelope["provider_call_made"] is False
    assert workspace_envelope["command_executed"] is False
    assert workspace_envelope["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME).exists()
    dry_receipt = payload["m4_pre_execution_dry_command_receipt_smoke_summary"]
    assert dry_receipt["success"] is True
    assert dry_receipt["dry_command_receipt_status"] == (
        "draft_not_emitted_by_executor"
    )
    assert dry_receipt["real_dry_command_receipt_emitted"] is False
    assert dry_receipt["real_command_envelope_accepted"] is False
    assert dry_receipt["real_executor_implemented"] is False
    assert dry_receipt["execution_enabled_now"] is False
    assert dry_receipt["entry_gate_allows_execution"] is False
    assert dry_receipt["feature_flag_enabled"] is False
    assert dry_receipt["manual_operator_confirmation_present"] is False
    assert "dry_receipt_id" in dry_receipt["required_receipt_fields"]
    assert "command_envelope_id" in dry_receipt["required_receipt_fields"]
    assert "entry_gate_id" in dry_receipt["required_receipt_fields"]
    assert "feature_flag_id" in dry_receipt["required_receipt_fields"]
    assert "operator_confirmation_id" in dry_receipt["required_receipt_fields"]
    assert "validation_status" in dry_receipt["required_receipt_fields"]
    assert "blocked_reason" in dry_receipt["required_receipt_fields"]
    assert "valid_ready_for_manual_execution" in dry_receipt[
        "allowed_future_validation_statuses"
    ]
    assert "blocked_feature_flag_absent" in dry_receipt[
        "allowed_future_validation_statuses"
    ]
    assert "blocked_operator_confirmation_missing" in dry_receipt[
        "allowed_future_validation_statuses"
    ]
    assert "blocked_invalid_preflight" in dry_receipt[
        "allowed_future_validation_statuses"
    ]
    assert "blocked_invalid_provider_policy" in dry_receipt[
        "allowed_future_validation_statuses"
    ]
    assert dry_receipt["provider_policy_required"] == "localhost_only"
    assert dry_receipt["provider_call_made"] is False
    assert dry_receipt["command_executed"] is False
    assert dry_receipt["forbidden_hits"] == []
    assert (tmp_path / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_PREVIEW_NAME).exists()
    workspace_dry = payload[
        "workspace_m4_pre_execution_dry_receipt_smoke_summary"
    ]
    assert workspace_dry["success"] is True
    assert workspace_dry["workspace_m4_pre_execution_dry_receipt_integrated"] is True
    assert workspace_dry["overview_includes_m4_pre_execution_dry_receipt"] is True
    assert workspace_dry["diagnostics_include_m4_pre_execution_dry_receipt"] is True
    assert workspace_dry["dry_command_receipt_status"] == (
        "draft_not_emitted_by_executor"
    )
    assert workspace_dry["real_dry_command_receipt_emitted"] is False
    assert workspace_dry["real_command_envelope_accepted"] is False
    assert workspace_dry["provider_call_made"] is False
    assert workspace_dry["command_executed"] is False
    assert workspace_dry["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_JSON_NAME
    ).exists()
    assert (tmp_path / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_PREVIEW_NAME).exists()
    matrix = payload["m4_future_command_validation_matrix_smoke_summary"]
    assert matrix["success"] is True
    assert matrix["matrix_status"] == "all_current_paths_blocked_not_executed"
    assert matrix["validation_case_count"] >= 20
    assert matrix["all_cases_blocked_now"] is True
    assert matrix["all_cases_not_executed"] is True
    assert matrix["every_case_has_case_id"] is True
    assert matrix["every_case_blocked"] is True
    assert matrix["every_case_not_executed"] is True
    case_map = {case["case_id"]: case for case in matrix["validation_cases"]}
    for case_id in (
        "valid_future_shape_but_feature_flag_absent",
        "missing_operator_confirmation",
        "invalid_entry_gate_denied",
        "invalid_preflight_contract",
        "invalid_chain_integrity",
        "non_localhost_provider_policy",
        "unsupported_command_type",
        "automatic_retry_requested_without_operator",
        "background_worker_requested",
        "production_db_write_requested",
        "forbidden_raw_provider_body_present",
        "forbidden_raw_model_output_present",
        "forbidden_private_notes_present",
        "forbidden_secret_state_present",
    ):
        assert case_map[case_id]["blocked"] is True
        assert case_map[case_id]["executed"] is False
    assert matrix["real_command_envelope_accepted"] is False
    assert matrix["real_dry_command_receipt_emitted"] is False
    assert matrix["provider_call_made"] is False
    assert matrix["command_executed"] is False
    assert matrix["forbidden_hits"] == []
    assert (tmp_path / M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_FUTURE_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME).exists()
    workspace_matrix = payload["workspace_m4_command_validation_matrix_smoke_summary"]
    assert workspace_matrix["success"] is True
    assert workspace_matrix["workspace_m4_command_validation_matrix_integrated"] is True
    assert workspace_matrix["matrix_status"] == "all_current_paths_blocked_not_executed"
    assert workspace_matrix["validation_case_count"] == 20
    assert workspace_matrix["sensitive_command_payload_exclusion_covered"] is True
    assert workspace_matrix["unsupported_command_type_covered"] is True
    assert workspace_matrix["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME).exists()
    acceptance = payload["m4_command_planning_acceptance_gate_smoke_summary"]
    assert acceptance["success"] is True
    assert acceptance["acceptance_status"] == "accepted_for_future_executor_design_execution_disabled"
    assert acceptance["accepted_for_future_executor_design"] is True
    assert acceptance["accepted_for_real_execution"] is False
    assert acceptance["execution_enabled_now"] is False
    assert acceptance["command_envelope_schema_valid"] is True
    assert acceptance["dry_receipt_schema_valid"] is True
    assert acceptance["validation_matrix_valid"] is True
    assert acceptance["noop_executor_contract_valid"] is True
    assert acceptance["entry_gate_blocks_now"] is True
    assert acceptance["activation_stubs_disabled"] is True
    assert acceptance["post_execution_schemas_valid"] is True
    assert acceptance["side_effects_all_false"] is True
    assert "explicit_executor_feature_flag" in acceptance["future_required_work"]
    assert "real_dry_command_receipt_emission" in acceptance["future_required_work"]
    assert "feature_flag_absent" in acceptance["current_blockers"]
    assert "dry_receipt_not_emitted" in acceptance["current_blockers"]
    assert acceptance["provider_call_made"] is False
    assert acceptance["command_executed"] is False
    assert acceptance["forbidden_hits"] == []
    assert (tmp_path / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_PREVIEW_NAME).exists()
    workspace_acceptance = payload[
        "workspace_m4_command_planning_acceptance_smoke_summary"
    ]
    assert workspace_acceptance["success"] is True
    assert workspace_acceptance[
        "workspace_m4_command_planning_acceptance_integrated"
    ] is True
    assert workspace_acceptance["accepted_for_future_executor_design"] is True
    assert workspace_acceptance["accepted_for_real_execution"] is False
    assert workspace_acceptance["execution_enabled_now"] is False
    assert workspace_acceptance["side_effects_all_false"] is True
    assert workspace_acceptance["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_PREVIEW_NAME).exists()
    closure = payload["m4_command_planning_closure_smoke_summary"]
    assert closure["success"] is True
    assert closure["closure_status"] == (
        "closed_for_future_executor_design_execution_disabled"
    )
    assert closure["command_planning_closed"] is True
    assert closure["accepted_for_future_executor_design"] is True
    assert closure["accepted_for_real_execution"] is False
    assert closure["execution_enabled_now"] is False
    assert closure["command_planning_acceptance_valid"] is True
    assert "command_envelope_schema" in closure["closure_evidence"]
    assert "real_executor_not_implemented" in closure["accepted_limitations"]
    assert "operator_approved_execution_path" in closure["future_required_work"]
    assert closure["provider_call_made"] is False
    assert closure["command_executed"] is False
    assert closure["forbidden_hits"] == []
    assert (tmp_path / M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME).exists()
    workspace_closure = payload[
        "workspace_m4_command_planning_closure_smoke_summary"
    ]
    assert workspace_closure["success"] is True
    assert workspace_closure[
        "workspace_m4_command_planning_closure_integrated"
    ] is True
    assert workspace_closure["command_planning_closed"] is True
    assert workspace_closure["accepted_for_real_execution"] is False
    assert workspace_closure["execution_enabled_now"] is False
    assert workspace_closure["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME).exists()
    blocker = payload["m4_executor_implementation_blocker_smoke_summary"]
    assert blocker["success"] is True
    assert blocker["blocker_status"] == "implementation_blocked_execution_disabled"
    assert blocker["real_executor_implementation_allowed_now"] is False
    assert blocker["real_execution_allowed_now"] is False
    assert blocker["accepted_for_future_executor_design"] is True
    assert blocker["command_planning_closed"] is True
    assert "explicit_executor_feature_flag_implementation" in blocker[
        "required_before_implementation"
    ]
    assert "real_command_envelope_validator" in blocker[
        "required_before_implementation"
    ]
    assert "feature_flag_absent" in blocker["current_blockers"]
    assert "provider_call" in blocker["strictly_forbidden_now"]
    assert blocker["provider_call_made"] is False
    assert blocker["command_executed"] is False
    assert blocker["forbidden_hits"] == []
    assert (tmp_path / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME).exists()
    workspace_blocker = payload[
        "workspace_m4_executor_implementation_blocker_smoke_summary"
    ]
    assert workspace_blocker["success"] is True
    assert workspace_blocker[
        "workspace_m4_executor_implementation_blocker_integrated"
    ] is True
    assert workspace_blocker["real_executor_implementation_allowed_now"] is False
    assert workspace_blocker["real_execution_allowed_now"] is False
    assert workspace_blocker["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME).exists()
    handoff = payload["m4_future_executor_design_handoff_smoke_summary"]
    assert handoff["success"] is True
    assert handoff["handoff_status"] == (
        "ready_for_future_design_review_execution_disabled"
    )
    assert handoff["ready_for_future_design_review"] is True
    assert handoff["ready_for_executor_implementation"] is False
    assert handoff["ready_for_real_execution"] is False
    assert handoff["command_planning_closed"] is True
    assert handoff["implementation_blocked_now"] is True
    assert "m4_command_planning_closure" in handoff["handoff_evidence"]
    assert "m4_executor_implementation_blocker_rollup" in handoff[
        "handoff_evidence"
    ]
    assert "implement_feature_flag_registry" in handoff[
        "future_phase_sequence_required"
    ]
    assert "no_real_executor" in handoff["handoff_limitations"]
    assert handoff["provider_call_made"] is False
    assert handoff["command_executed"] is False
    assert handoff["forbidden_hits"] == []
    assert (tmp_path / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_PREVIEW_NAME).exists()
    workspace_handoff = payload[
        "workspace_m4_future_executor_handoff_smoke_summary"
    ]
    assert workspace_handoff["success"] is True
    assert workspace_handoff[
        "workspace_m4_future_executor_handoff_integrated"
    ] is True
    assert workspace_handoff["ready_for_future_design_review"] is True
    assert workspace_handoff["ready_for_executor_implementation"] is False
    assert workspace_handoff["ready_for_real_execution"] is False
    assert workspace_handoff["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_PREVIEW_NAME).exists()
    readiness = payload["m4_design_review_readiness_gate_smoke_summary"]
    assert readiness["success"] is True
    assert readiness["readiness_status"] == (
        "ready_for_design_review_execution_disabled"
    )
    assert readiness["ready_for_design_review"] is True
    assert readiness["ready_for_executor_implementation"] is False
    assert readiness["ready_for_real_execution"] is False
    assert readiness["handoff_valid"] is True
    assert readiness["blocker_rollup_valid"] is True
    assert readiness["implementation_blocked_now"] is True
    assert readiness["execution_enabled_now"] is False
    assert "review_future_phase_sequence" in readiness["design_review_scope"]
    assert "implement_real_executor" in readiness["explicit_non_goals"]
    assert readiness["provider_call_made"] is False
    assert readiness["command_executed"] is False
    assert readiness["forbidden_hits"] == []
    assert (tmp_path / M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_DESIGN_REVIEW_READINESS_GATE_PREVIEW_NAME).exists()
    workspace_readiness = payload[
        "workspace_m4_design_review_readiness_smoke_summary"
    ]
    assert workspace_readiness["success"] is True
    assert workspace_readiness[
        "workspace_m4_design_review_readiness_integrated"
    ] is True
    assert workspace_readiness["ready_for_design_review"] is True
    assert workspace_readiness["ready_for_executor_implementation"] is False
    assert workspace_readiness["ready_for_real_execution"] is False
    assert workspace_readiness["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_READINESS_PREVIEW_NAME).exists()
    review_closure = payload["m4_design_review_closure_smoke_summary"]
    assert review_closure["success"] is True
    assert review_closure["closure_status"] == (
        "closed_for_design_review_execution_disabled"
    )
    assert review_closure["design_review_package_closed"] is True
    assert review_closure["ready_for_design_review"] is True
    assert review_closure["ready_for_executor_implementation"] is False
    assert review_closure["ready_for_real_execution"] is False
    assert review_closure["readiness_gate_valid"] is True
    assert review_closure["handoff_valid"] is True
    assert review_closure["blocker_rollup_valid"] is True
    assert "m4_design_review_readiness_gate" in review_closure["closure_evidence"]
    assert "implementation_not_allowed_now" in review_closure[
        "accepted_limitations"
    ]
    assert "feature_flag_registry_design" in review_closure["future_review_topics"]
    assert review_closure["provider_call_made"] is False
    assert review_closure["command_executed"] is False
    assert review_closure["forbidden_hits"] == []
    assert (tmp_path / M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME).exists()
    assert (tmp_path / M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME).exists()
    workspace_review_closure = payload[
        "workspace_m4_design_review_closure_smoke_summary"
    ]
    assert workspace_review_closure["success"] is True
    assert workspace_review_closure[
        "workspace_m4_design_review_closure_integrated"
    ] is True
    assert workspace_review_closure["design_review_package_closed"] is True
    assert workspace_review_closure["ready_for_executor_implementation"] is False
    assert workspace_review_closure["ready_for_real_execution"] is False
    assert workspace_review_closure["forbidden_hits"] == []
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME).exists()
    assert (tmp_path / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME).exists()
    milestone = payload[
        "m4_executor_design_safety_milestone_closure_smoke_summary"
    ]
    assert milestone["success"] is True
    assert milestone["milestone_status"] == (
        "closed_for_future_review_execution_disabled"
    )
    assert milestone["m4_executor_design_safety_closed"] is True
    assert milestone["ready_for_future_design_review"] is True
    assert milestone["ready_for_executor_implementation"] is False
    assert milestone["ready_for_real_execution"] is False
    assert milestone["design_review_package_closed"] is True
    assert milestone["command_planning_closed"] is True
    assert "m4_design_review_closure" in milestone["required_closure_evidence"]
    assert "no_real_executor_implementation" in milestone["accepted_non_goals"]
    assert "review_design_package" in milestone["future_review_entry_points"]
    assert "provider_call" in milestone["strictly_forbidden_now"]
    assert milestone["provider_call_made"] is False
    assert milestone["command_executed"] is False
    assert milestone["forbidden_hits"] == []
    assert (
        tmp_path / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    ).exists()
    workspace_milestone = payload[
        "workspace_m4_executor_design_safety_milestone_closure_smoke_summary"
    ]
    assert workspace_milestone["success"] is True
    assert workspace_milestone[
        "workspace_m4_executor_design_safety_milestone_closure_integrated"
    ] is True
    assert workspace_milestone["m4_executor_design_safety_closed"] is True
    assert workspace_milestone["ready_for_executor_implementation"] is False
    assert workspace_milestone["ready_for_real_execution"] is False
    assert workspace_milestone["forbidden_hits"] == []
    assert (
        tmp_path
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    ).exists()
    transition_guard = payload["post_m4_executor_transition_guard_smoke_summary"]
    assert transition_guard["success"] is True
    assert transition_guard["transition_guard_status"] == (
        "future_implementation_blocked_pending_explicit_design_review"
    )
    assert transition_guard["m4_executor_design_safety_closed"] is True
    assert transition_guard["future_design_review_allowed"] is True
    assert transition_guard["executor_implementation_allowed_now"] is False
    assert transition_guard["real_execution_allowed_now"] is False
    assert transition_guard["explicit_human_design_review_required"] is True
    assert transition_guard["explicit_new_phase_authorization_required"] is True
    assert transition_guard["m5_or_future_executor_work_authorized_now"] is False
    assert transition_guard["implementation_permission_granted"] is False
    assert transition_guard["execution_permission_granted"] is False
    assert "real_executor_implementation" in transition_guard["guarded_boundaries"]
    assert "observer_workspace_summary" in transition_guard["allowed_next_work"]
    assert "provider_call" in transition_guard["strictly_forbidden_now"]
    assert transition_guard["provider_call_made"] is False
    assert transition_guard["command_executed"] is False
    assert transition_guard["forbidden_hits"] == []
    assert (tmp_path / POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME).exists()
    assert (tmp_path / POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME).exists()
    assert (tmp_path / POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME).exists()
    workspace_guard = payload[
        "workspace_post_m4_executor_transition_guard_smoke_summary"
    ]
    assert workspace_guard["success"] is True
    assert workspace_guard[
        "workspace_post_m4_executor_transition_guard_integrated"
    ] is True
    assert workspace_guard["executor_implementation_allowed_now"] is False
    assert workspace_guard["real_execution_allowed_now"] is False
    assert workspace_guard["m5_or_future_executor_work_authorized_now"] is False
    assert workspace_guard["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME
    ).exists()
    allowed_registry = payload["post_m4_allowed_work_registry_smoke_summary"]
    assert allowed_registry["success"] is True
    assert allowed_registry["registry_status"] == "non_executing_review_work_only"
    assert allowed_registry["m4_executor_design_safety_closed"] is True
    assert allowed_registry["executor_implementation_allowed_now"] is False
    assert allowed_registry["real_execution_allowed_now"] is False
    assert allowed_registry["m5_or_future_executor_work_authorized_now"] is False
    assert "observer_workspace_summary" in allowed_registry["allowed_work_categories"]
    assert "real_executor_implementation" in allowed_registry[
        "forbidden_work_categories"
    ]
    assert "m5_executor_work" in allowed_registry[
        "requires_explicit_new_phase_authorization_for"
    ]
    assert allowed_registry["provider_call_made"] is False
    assert allowed_registry["command_executed"] is False
    assert allowed_registry["forbidden_hits"] == []
    assert (tmp_path / POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME).exists()
    assert (tmp_path / POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME).exists()
    workspace_registry = payload[
        "workspace_post_m4_allowed_work_registry_smoke_summary"
    ]
    assert workspace_registry["success"] is True
    assert workspace_registry[
        "workspace_post_m4_allowed_work_registry_integrated"
    ] is True
    assert workspace_registry["executor_implementation_allowed_now"] is False
    assert workspace_registry["real_execution_allowed_now"] is False
    assert workspace_registry["m5_or_future_executor_work_authorized_now"] is False
    assert workspace_registry["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME
    ).exists()
    packet_index = payload["post_m4_design_review_packet_index_smoke_summary"]
    assert packet_index["success"] is True
    assert packet_index["packet_index_status"] == (
        "indexed_for_non_executing_design_review"
    )
    assert packet_index["packet_ready_for_human_design_review"] is True
    assert packet_index["packet_ready_for_executor_implementation"] is False
    assert packet_index["packet_ready_for_real_execution"] is False
    assert packet_index["m5_or_future_executor_work_authorized_now"] is False
    assert "post_m4_allowed_work_registry" in packet_index["indexed_sections"]
    assert "no_file_copy" in packet_index["non_goals"]
    assert "human_design_review_navigation" in packet_index[
        "allowed_next_review_uses"
    ]
    assert packet_index["file_copy_performed"] is False
    assert packet_index["archive_created"] is False
    assert packet_index["upload_performed"] is False
    assert packet_index["email_sent"] is False
    assert packet_index["filesystem_search_performed"] is False
    assert packet_index["forbidden_hits"] == []
    assert (
        tmp_path / POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME
    ).exists()
    assert (tmp_path / POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME).exists()
    assert (tmp_path / POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME).exists()
    workspace_packet = payload[
        "workspace_post_m4_design_review_packet_index_smoke_summary"
    ]
    assert workspace_packet["success"] is True
    assert workspace_packet[
        "workspace_post_m4_design_review_packet_index_integrated"
    ] is True
    assert workspace_packet["packet_ready_for_human_design_review"] is True
    assert workspace_packet["packet_ready_for_executor_implementation"] is False
    assert workspace_packet["packet_ready_for_real_execution"] is False
    assert workspace_packet["m5_or_future_executor_work_authorized_now"] is False
    assert workspace_packet["file_copy_performed"] is False
    assert workspace_packet["archive_created"] is False
    assert workspace_packet["upload_performed"] is False
    assert workspace_packet["email_sent"] is False
    assert workspace_packet["filesystem_search_performed"] is False
    assert workspace_packet["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME
    ).exists()
    documentation_closure = payload[
        "post_m4_documentation_readiness_closure_smoke_summary"
    ]
    assert documentation_closure["success"] is True
    assert documentation_closure["closure_status"] == (
        "closed_for_human_review_navigation_only"
    )
    assert documentation_closure["documentation_packet_closed"] is True
    assert documentation_closure["ready_for_human_review_navigation"] is True
    assert documentation_closure["ready_for_file_export"] is False
    assert documentation_closure["ready_for_executor_implementation"] is False
    assert documentation_closure["ready_for_real_execution"] is False
    assert documentation_closure["m5_or_future_executor_work_authorized_now"] is False
    assert "post_m4_design_review_packet_index" in documentation_closure[
        "closure_evidence"
    ]
    assert "no_m5_authorization" in documentation_closure["accepted_non_goals"]
    assert documentation_closure["file_export_performed"] is False
    assert documentation_closure["file_copy_performed"] is False
    assert documentation_closure["archive_created"] is False
    assert documentation_closure["upload_performed"] is False
    assert documentation_closure["email_sent"] is False
    assert documentation_closure["filesystem_search_performed"] is False
    assert documentation_closure["forbidden_hits"] == []
    assert (
        tmp_path / POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / POST_M4_DOCUMENTATION_READINESS_CLOSURE_PREVIEW_NAME
    ).exists()
    workspace_documentation = payload[
        "workspace_post_m4_documentation_readiness_smoke_summary"
    ]
    assert workspace_documentation["success"] is True
    assert workspace_documentation[
        "workspace_post_m4_documentation_readiness_integrated"
    ] is True
    assert workspace_documentation["documentation_packet_closed"] is True
    assert workspace_documentation["ready_for_human_review_navigation"] is True
    assert workspace_documentation["ready_for_file_export"] is False
    assert workspace_documentation["ready_for_executor_implementation"] is False
    assert workspace_documentation["ready_for_real_execution"] is False
    assert workspace_documentation["m5_or_future_executor_work_authorized_now"] is False
    assert workspace_documentation["file_export_performed"] is False
    assert workspace_documentation["file_copy_performed"] is False
    assert workspace_documentation["archive_created"] is False
    assert workspace_documentation["upload_performed"] is False
    assert workspace_documentation["email_sent"] is False
    assert workspace_documentation["filesystem_search_performed"] is False
    assert workspace_documentation["forbidden_hits"] == []
    assert (
        tmp_path / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_PREVIEW_NAME
    ).exists()
    final_rollup = payload[
        "post_m4_final_non_executing_status_rollup_smoke_summary"
    ]
    assert final_rollup["success"] is True
    assert final_rollup["rollup_status"] == (
        "final_non_executing_status_ready_for_human_review"
    )
    assert final_rollup["m4_executor_design_safety_closed"] is True
    assert final_rollup["documentation_packet_closed"] is True
    assert final_rollup["ready_for_human_review_navigation"] is True
    assert final_rollup["ready_for_design_review"] is True
    assert final_rollup["ready_for_file_export"] is False
    assert final_rollup["ready_for_executor_implementation"] is False
    assert final_rollup["ready_for_real_execution"] is False
    assert final_rollup["m5_or_future_executor_work_authorized_now"] is False
    assert "human_review_navigation" in final_rollup["final_allowed_work_scope"]
    assert "m5_authorization" in final_rollup["final_forbidden_scope"]
    assert "file_export" in final_rollup["final_forbidden_scope"]
    assert final_rollup["file_export_performed"] is False
    assert final_rollup["file_copy_performed"] is False
    assert final_rollup["archive_created"] is False
    assert final_rollup["upload_performed"] is False
    assert final_rollup["email_sent"] is False
    assert final_rollup["filesystem_search_performed"] is False
    assert final_rollup["forbidden_hits"] == []
    assert (
        tmp_path / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_JSON_NAME
    ).exists()
    assert (
        tmp_path / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_MD_NAME
    ).exists()
    assert (
        tmp_path / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_PREVIEW_NAME
    ).exists()
    recovery_state = payload["recovery_state_persistence_smoke_summary"]
    assert recovery_state["success"] is True
    assert recovery_state["recovery_state_present"] is True
    assert recovery_state["recovery_state_written"] is True
    assert recovery_state["recovery_state_loaded"] is True
    assert recovery_state["recovery_state_schema_version"] == 1
    assert recovery_state["recovery_state_run_scoped"] is True
    assert recovery_state["recovery_state_public_safe"] is True
    assert recovery_state["persisted_manifest_summary_present"] is True
    assert recovery_state["persisted_actions_summary_present"] is True
    assert recovery_state["persisted_selected_plan_summary_present"] is True
    assert recovery_state["persisted_selected_action_id"] == "review_workspace"
    assert recovery_state["persisted_plan_id"] == "plan_review_workspace"
    assert recovery_state["persisted_provider_call_made"] is False
    assert recovery_state["persisted_command_executed"] is False
    assert recovery_state["persisted_automatic_retry"] is False
    assert recovery_state["failure_fixture_state_present"] is True
    assert recovery_state["failure_fixture_raw_body_absent"] is True
    assert recovery_state["path_traversal_rejected"] is True
    assert recovery_state["unsafe_absolute_target_rejected"] is True
    assert recovery_state["forbidden_hits"] == []
    assert (tmp_path / "recovery-state.json").exists()
    assert (tmp_path / RECOVERY_STATE_PERSISTENCE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / RECOVERY_STATE_PERSISTENCE_SMOKE_MD_NAME).exists()
    assert (tmp_path / RECOVERY_STATE_PERSISTENCE_PREVIEW_NAME).exists()
    loaded_state = payload["loaded_recovery_state_workspace_smoke_summary"]
    assert loaded_state["success"] is True
    assert loaded_state["recovery_state_loaded_into_workspace"] is True
    assert loaded_state["overview_includes_loaded_recovery_state"] is True
    assert loaded_state["diagnostics_include_loaded_recovery_state"] is True
    assert loaded_state["loaded_state_schema_version"] == 1
    assert loaded_state["loaded_workspace_surface_id"] == "observer_workspace"
    assert loaded_state["loaded_selected_action_id"] == "review_workspace"
    assert loaded_state["loaded_plan_id"] == "plan_review_workspace"
    assert loaded_state["loaded_manifest_stage_count"] == 10
    assert loaded_state["loaded_manifest_failed_stage_count"] == 0
    assert loaded_state["loaded_actions_count"] == 2
    assert loaded_state["loaded_provider_call_made"] is False
    assert loaded_state["loaded_command_executed"] is False
    assert loaded_state["loaded_automatic_retry"] is False
    assert loaded_state["loaded_raw_provider_body_persisted"] is False
    assert loaded_state["loaded_raw_model_output_persisted"] is False
    assert loaded_state["failure_fixture_loaded_state_present"] is True
    assert loaded_state["failure_fixture_loaded_failed_stage_present"] is True
    assert loaded_state["failure_fixture_loaded_retry_plan_present"] is True
    assert loaded_state["fixed_recovery_state_filename_used"] is True
    assert loaded_state["path_traversal_rejected"] is True
    assert loaded_state["unsafe_absolute_target_rejected"] is True
    assert loaded_state["forbidden_hits"] == []
    assert (tmp_path / LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_MD_NAME).exists()
    assert (tmp_path / LOADED_RECOVERY_STATE_WORKSPACE_PREVIEW_NAME).exists()
    bundle_manifest = payload["observer_run_bundle_manifest_summary"]
    assert bundle_manifest["run_bundle_manifest_present"] is True
    assert bundle_manifest["bundle_id"]
    assert bundle_manifest["recommended_artifact_id"]
    assert bundle_manifest["included_artifact_count"] > 0
    assert "required_artifact_ids" in bundle_manifest
    assert "optional_artifact_ids" in bundle_manifest
    assert "missing_artifact_ids" in bundle_manifest
    assert bundle_manifest["files_copied"] is False
    assert bundle_manifest["archive_created"] is False
    assert bundle_manifest["upload_attempted"] is False
    bundle_smoke = payload["observer_run_bundle_manifest_smoke_summary"]
    assert bundle_smoke["success"] is True
    assert bundle_smoke["run_bundle_manifest_present"] is True
    assert bundle_smoke["bundle_id_present"] is True
    assert bundle_smoke["recommended_artifact_present"] is True
    assert bundle_smoke["recommended_artifact_id"]
    assert bundle_smoke["run_folder_present"] is True
    assert bundle_smoke["included_artifact_count"] > 0
    assert "required_artifacts_present" in bundle_smoke
    assert "optional_artifacts_present" in bundle_smoke
    assert bundle_smoke["missing_artifacts_present"] is True
    assert bundle_smoke["artifact_kind_counts"]
    assert bundle_smoke["markdown_render_present"] is True
    assert bundle_smoke["html_render_present"] is True
    assert bundle_smoke["html_escape_check_passed"] is True
    assert bundle_smoke["files_copied"] is False
    assert bundle_smoke["archive_created"] is False
    assert bundle_smoke["upload_attempted"] is False
    assert bundle_smoke["unsafe_path_hits"] == []
    assert bundle_smoke["production_db_path_included"] is False
    assert bundle_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_RUN_BUNDLE_MANIFEST_PREVIEW_NAME).exists()
    start_here = payload["observer_start_here_summary"]
    assert start_here["observer_start_here_present"] is True
    assert start_here["recommended_artifact_id"]
    assert start_here["artifact_index_summary_present"] is True
    assert start_here["bundle_manifest_summary_present"] is True
    assert start_here["preview_only"] is True
    assert start_here["command_executed"] is False
    assert start_here["files_copied"] is False
    assert start_here["archive_created"] is False
    assert start_here["upload_attempted"] is False
    start_here_smoke = payload["observer_start_here_smoke_summary"]
    assert start_here_smoke["success"] is True
    assert start_here_smoke["observer_start_here_present"] is True
    assert start_here_smoke["recommended_first_step_present"] is True
    assert start_here_smoke["recommended_artifact_id"]
    assert start_here_smoke["artifact_index_summary_present"] is True
    assert start_here_smoke["bundle_manifest_summary_present"] is True
    assert start_here_smoke["required_artifacts_present"] in {True, False}
    assert start_here_smoke["optional_artifacts_present"] in {True, False}
    assert start_here_smoke["safe_local_artifacts_banner_present"] is True
    assert start_here_smoke["preview_only"] is True
    assert start_here_smoke["command_executed"] is False
    assert start_here_smoke["markdown_render_present"] is True
    assert start_here_smoke["html_render_present"] is True
    assert start_here_smoke["html_escape_check_passed"] is True
    assert start_here_smoke["files_copied"] is False
    assert start_here_smoke["archive_created"] is False
    assert start_here_smoke["upload_attempted"] is False
    assert start_here_smoke["unsafe_path_hits"] == []
    assert start_here_smoke["production_db_path_included"] is False
    assert start_here_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_START_HERE_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_START_HERE_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_START_HERE_PREVIEW_MD_NAME).exists()
    assert (tmp_path / OBSERVER_START_HERE_PREVIEW_NAME).exists()
    entrypoint_smoke = payload["observer_start_here_entrypoint_smoke_summary"]
    assert entrypoint_smoke["success"] is True
    assert entrypoint_smoke["start_here_entrypoint_present"] is True
    assert entrypoint_smoke["entrypoint_artifact_id"] == "start_here_html"
    assert entrypoint_smoke["recommended_viewer_artifact_id"]
    assert entrypoint_smoke["start_here_html_present"] is True
    assert entrypoint_smoke["start_here_md_present"] is True
    assert entrypoint_smoke["artifact_index_includes_start_here"] is True
    assert entrypoint_smoke["bundle_manifest_includes_start_here"] is True
    assert entrypoint_smoke["related_artifacts_include_start_here"] is True
    assert entrypoint_smoke["safe_to_open_count"] >= 3
    assert entrypoint_smoke["files_copied"] is False
    assert entrypoint_smoke["archive_created"] is False
    assert entrypoint_smoke["upload_attempted"] is False
    assert entrypoint_smoke["command_executed"] is False
    assert entrypoint_smoke["unsafe_path_hits"] == []
    assert entrypoint_smoke["production_db_path_included"] is False
    assert entrypoint_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_START_HERE_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_START_HERE_ENTRYPOINT_SMOKE_MD_NAME).exists()
    handoff = payload["observer_handoff_summary"]
    assert handoff["observer_handoff_present"] is True
    assert handoff["entrypoint_artifact_id"] == "start_here_html"
    assert handoff["recommended_viewer_artifact_id"]
    assert handoff["open_first_label"] == "Observer Start Here / 观战入口页"
    assert handoff["included_artifact_count"] >= 3
    assert handoff["artifact_kind_counts"]["html"] >= 1
    assert handoff["artifact_kind_counts"]["markdown"] >= 1
    assert handoff["files_copied"] is False
    assert handoff["archive_created"] is False
    assert handoff["upload_attempted"] is False
    assert handoff["email_sent"] is False
    assert handoff["command_executed"] is False
    assert handoff["canonical_state_mutated"] is False
    assert handoff["review_enqueued"] is False
    assert handoff["table_loop_used"] is False
    assert handoff["behavior_memory_updated"] is False
    handoff_smoke = payload["observer_handoff_summary_smoke"]
    assert handoff_smoke["success"] is True
    assert handoff_smoke["observer_handoff_present"] is True
    assert handoff_smoke["entrypoint_artifact_id"] == "start_here_html"
    assert handoff_smoke["recommended_viewer_artifact_id"]
    assert handoff_smoke["run_summary_present"] is True
    assert handoff_smoke["included_artifact_count"] >= 3
    assert handoff_smoke["markdown_render_present"] is True
    assert handoff_smoke["html_render_present"] is True
    assert handoff_smoke["html_escape_check_passed"] is True
    assert handoff_smoke["files_copied"] is False
    assert handoff_smoke["archive_created"] is False
    assert handoff_smoke["upload_attempted"] is False
    assert handoff_smoke["email_sent"] is False
    assert handoff_smoke["command_executed"] is False
    assert handoff_smoke["unsafe_path_hits"] == []
    assert handoff_smoke["production_db_path_included"] is False
    assert handoff_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_HANDOFF_SUMMARY_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_HANDOFF_SUMMARY_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_HANDOFF_SUMMARY_PREVIEW_NAME).exists()
    run_readme = payload["observer_run_readme_summary"]
    assert run_readme["observer_run_readme_present"] is True
    assert run_readme["title"] == "Observer Run README / 观战运行说明"
    assert run_readme["open_first_artifact_id"] == "start_here_html"
    assert run_readme["recommended_viewer_artifact_id"]
    assert "What this is / 这是什么" in run_readme["sections"]
    assert "Open first / 优先打开" in run_readme["sections"]
    assert "How to navigate / 如何浏览" in run_readme["sections"]
    assert "Artifact guide / 产物说明" in run_readme["sections"]
    assert "Safety notes / 安全说明" in run_readme["sections"]
    assert run_readme["artifact_count"] >= 3
    assert run_readme["local_only"] is True
    assert run_readme["preview_only"] is True
    assert run_readme["files_copied"] is False
    assert run_readme["archive_created"] is False
    assert run_readme["upload_attempted"] is False
    assert run_readme["email_sent"] is False
    assert run_readme["command_executed"] is False
    assert run_readme["canonical_state_mutated"] is False
    assert run_readme["review_enqueued"] is False
    assert run_readme["table_loop_used"] is False
    assert run_readme["behavior_memory_updated"] is False
    readme_smoke = payload["observer_run_readme_smoke_summary"]
    assert readme_smoke["success"] is True
    assert readme_smoke["observer_run_readme_present"] is True
    assert readme_smoke["title_present"] is True
    assert readme_smoke["open_first_artifact_id"] == "start_here_html"
    assert readme_smoke["recommended_viewer_artifact_id"]
    assert readme_smoke["sections_present"] is True
    assert readme_smoke["artifact_count"] >= 3
    assert readme_smoke["markdown_render_present"] is True
    assert readme_smoke["html_render_present"] is True
    assert readme_smoke["html_escape_check_passed"] is True
    assert readme_smoke["local_only"] is True
    assert readme_smoke["preview_only"] is True
    assert readme_smoke["files_copied"] is False
    assert readme_smoke["archive_created"] is False
    assert readme_smoke["upload_attempted"] is False
    assert readme_smoke["email_sent"] is False
    assert readme_smoke["command_executed"] is False
    assert readme_smoke["unsafe_path_hits"] == []
    assert readme_smoke["production_db_path_included"] is False
    assert readme_smoke["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_RUN_README_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_RUN_README_SMOKE_MD_NAME).exists()
    assert (tmp_path / OBSERVER_RUN_README_PREVIEW_MD_NAME).exists()
    assert (tmp_path / OBSERVER_RUN_README_PREVIEW_NAME).exists()
    readme_entrypoint = payload["observer_readme_entrypoint_smoke_summary"]
    assert readme_entrypoint["success"] is True
    assert readme_entrypoint["observer_readme_entrypoint_present"] is True
    assert readme_entrypoint["observer_readme_html_present"] is True
    assert readme_entrypoint["observer_readme_md_present"] is True
    assert readme_entrypoint["guide_artifact_id"] == "observer_readme_html"
    assert readme_entrypoint["entrypoint_artifact_id"] == "start_here_html"
    assert readme_entrypoint["recommended_viewer_artifact_id"]
    assert readme_entrypoint["artifact_index_includes_readme"] is True
    assert readme_entrypoint["bundle_manifest_includes_readme"] is True
    assert readme_entrypoint["related_artifacts_include_readme"] is True
    assert readme_entrypoint["handoff_summary_includes_readme"] is True
    assert readme_entrypoint["start_here_includes_readme"] is True
    assert readme_entrypoint["safe_to_open_count"] >= 5
    assert readme_entrypoint["files_copied"] is False
    assert readme_entrypoint["archive_created"] is False
    assert readme_entrypoint["upload_attempted"] is False
    assert readme_entrypoint["email_sent"] is False
    assert readme_entrypoint["command_executed"] is False
    assert readme_entrypoint["unsafe_path_hits"] == []
    assert readme_entrypoint["production_db_path_included"] is False
    assert readme_entrypoint["forbidden_hits"] == []
    assert (tmp_path / OBSERVER_README_ENTRYPOINT_SMOKE_JSON_NAME).exists()
    assert (tmp_path / OBSERVER_README_ENTRYPOINT_SMOKE_MD_NAME).exists()
    smoke_md = (tmp_path / GUI_SMOKE_MD_NAME).read_text(encoding="utf-8")
    assert "Replay filter/search smoke" in smoke_md
    assert "观战回放筛选搜索 smoke" in smoke_md
    assert "Replay Filters / 回放筛选" in smoke_md
    assert "Search / 搜索" in smoke_md
    assert "Matches / 命中" in smoke_md
    assert "Replay search navigation smoke" in smoke_md
    assert "观战回放搜索跳转 smoke" in smoke_md
    assert "Search Results / 搜索结果" in smoke_md
    assert "Jump to Match / 跳转到命中" in smoke_md
    assert "Selected Result / 当前命中" in smoke_md
    assert "Category Counts / 分类计数" in smoke_md
    assert "Target Timeline Index / 目标时间线索引" in smoke_md
    assert "Session outline smoke" in smoke_md
    assert "跑团章节目录 smoke" in smoke_md
    assert "Session Outline / 跑团章节目录" in smoke_md
    assert "Outline Groups / 目录分组" in smoke_md
    assert "Group Count / 分组数量" in smoke_md
    assert "Representative Excerpt / 代表摘录" in smoke_md
    assert "Timeline Indices / 时间线索引" in smoke_md
    assert "Selected Group / 当前分组" in smoke_md
    assert "Session outline navigation smoke" in smoke_md
    assert "跑团章节目录导航 smoke" in smoke_md
    assert "Outline Navigation / 目录导航" in smoke_md
    assert "Jump to Group Beat / 跳转到分组节拍" in smoke_md
    assert "Previous Group / 上一分组" in smoke_md
    assert "Next Group / 下一分组" in smoke_md
    assert "Expanded Groups / 展开分组" in smoke_md
    assert "Collapsed Groups / 折叠分组" in smoke_md
    assert "Member Preview / 条目预览" in smoke_md
    assert "Group Search Context / 分组搜索上下文" in smoke_md
    assert "Related artifact links smoke" in smoke_md
    assert "相关产物链接 smoke" in smoke_md
    assert "Related Artifacts / 相关产物" in smoke_md
    assert "Open Safe Artifact / 打开安全产物" in smoke_md
    assert "Artifact Links / 产物链接" in smoke_md
    assert "Replay Viewer / 回放页面" in smoke_md
    assert "HTML Report / HTML 报告" in smoke_md
    assert "Preview Markdown / 预览 Markdown" in smoke_md
    assert "Gameplay Eval / 跑团评估" in smoke_md
    assert "Launcher Status / 启动器状态" in smoke_md
    assert "Output Folder / 输出目录" in smoke_md
    assert "Variant Run JSON / 变体运行 JSON" in smoke_md
    assert "selected timeline related artifacts" in smoke_md
    assert "selected search result related artifacts" in smoke_md
    assert "selected outline group related artifacts" in smoke_md
    assert "Observer command palette smoke" in smoke_md
    assert "观战命令面板 smoke" in smoke_md
    assert "Command Palette / 命令面板" in smoke_md
    assert "Available Commands / 可用命令" in smoke_md
    assert "Search Commands / 搜索命令" in smoke_md
    assert "Navigation Commands / 导航命令" in smoke_md
    assert "Artifact Commands / 产物命令" in smoke_md
    assert "Filter Commands / 筛选命令" in smoke_md
    assert "Command ID / 命令 ID" in smoke_md
    assert "Command Label / 命令名称" in smoke_md
    assert "Command Target / 命令目标" in smoke_md
    assert "Selected Command / 当前命令" in smoke_md
    assert "Observer workspace preview smoke" in smoke_md
    assert "观战工作区预览 smoke" in smoke_md
    assert "Observer Workspace / 观战工作区" in smoke_md
    assert "Workspace Preview / 工作区预览" in smoke_md
    assert "Active Panel / 当前面板" in smoke_md
    assert "Previewed Command / 预览命令" in smoke_md
    assert "Previewed Result / 预览结果" in smoke_md
    assert "Selected Timeline Beat / 当前时间线节拍" in smoke_md
    assert "Selected Search Result / 当前搜索结果" in smoke_md
    assert "Selected Outline Group / 当前目录分组" in smoke_md
    assert "Selected Artifact / 当前产物" in smoke_md
    assert "Active Filter / 当前筛选" in smoke_md
    assert "Preview Only / 仅预览" in smoke_md
    assert "Observer workspace presets smoke" in smoke_md
    assert "观战工作区预设 smoke" in smoke_md
    assert "Workspace Presets / 工作区预设" in smoke_md
    assert "Recommended Presets / 推荐预设" in smoke_md
    assert "Preset ID / 预设 ID" in smoke_md
    assert "Preset Label / 预设名称" in smoke_md
    assert "Preset Preview / 预设预览" in smoke_md
    assert "Investigation Overview / 调查总览" in smoke_md
    assert "NPC Pressure / NPC 压力线" in smoke_md
    assert "Clue Board / 线索板" in smoke_md
    assert "Artifact Review / 产物复查" in smoke_md
    assert "Narration Recap / 叙事回顾" in smoke_md
    assert "No preset applied / 未应用预设" in smoke_md
    assert "Observer dashboard summary smoke" in smoke_md
    assert "观战仪表盘摘要 smoke" in smoke_md
    assert "Observer Dashboard / 观战仪表盘" in smoke_md
    assert "Dashboard Summary / 仪表盘摘要" in smoke_md
    assert "Current Preset / 当前预设" in smoke_md
    assert "Current Command / 当前命令" in smoke_md
    assert "Active Panel / 当前面板" in smoke_md
    assert "Selected Timeline Beat / 当前时间线节拍" in smoke_md
    assert "Selected Search / 当前搜索" in smoke_md
    assert "Selected Outline Group / 当前目录分组" in smoke_md
    assert "Safety Banner / 安全边界提示" in smoke_md
    assert "No command executed / 未执行命令" in smoke_md
    assert "Observer dashboard compact view smoke" in smoke_md
    assert "观战仪表盘紧凑视图 smoke" in smoke_md
    assert "Dashboard Compact View / 仪表盘紧凑视图" in smoke_md
    assert "Status Strip / 状态条" in smoke_md
    assert "Preset Card / 预设卡片" in smoke_md
    assert "Active Panel Card / 当前面板卡片" in smoke_md
    assert "Selected Item Card / 当前项目卡片" in smoke_md
    assert "Quick Commands / 快捷命令" in smoke_md
    assert "Related Artifacts Card / 相关产物卡片" in smoke_md
    assert "Outline Mini-map / 目录小地图" in smoke_md
    assert "Safety Banner Card / 安全边界卡片" in smoke_md
    assert "Observer run bundle manifest smoke" in smoke_md
    assert "观战运行包清单 smoke" in smoke_md
    assert "Observer Run Bundle / 观战运行包" in smoke_md
    assert "Bundle Manifest / 运行包清单" in smoke_md
    assert "Bundle ID / 运行包 ID" in smoke_md
    assert "Included Artifacts / 包含产物" in smoke_md
    assert "Required Artifacts / 必需产物" in smoke_md
    assert "Optional Artifacts / 可选产物" in smoke_md
    assert "Missing Artifacts / 缺失产物" in smoke_md
    assert "Recommended Open Target / 推荐打开目标" in smoke_md
    assert "Run Folder / 运行目录" in smoke_md
    assert "Safe Local Bundle / 安全本地运行包" in smoke_md
    assert "No files copied / 未复制文件" in smoke_md
    assert "No archive created / 未创建压缩包" in smoke_md
    assert "Observer start-here smoke" in smoke_md
    assert "观战入口页 smoke" in smoke_md
    assert "Observer Start Here / 观战入口页" in smoke_md
    assert "Start Here / 从这里开始" in smoke_md
    assert "Recommended First Step / 推荐第一步" in smoke_md
    assert "What This Bundle Contains / 这个运行包包含什么" in smoke_md
    assert "Safe Local Artifacts / 安全本地产物" in smoke_md
    assert "No upload attempted / 未尝试上传" in smoke_md
    assert "Observer start-here entrypoint smoke" in smoke_md
    assert "观战入口页入口产物 smoke" in smoke_md
    assert "Start Here Page / 入口页" in smoke_md
    assert "Start Here HTML / 入口页 HTML" in smoke_md
    assert "Start Here Markdown / 入口页 Markdown" in smoke_md
    assert "Entrypoint Artifact / 入口产物" in smoke_md
    assert "Recommended Viewer / 推荐回放页面" in smoke_md
    assert "Observer handoff summary smoke" in smoke_md
    assert "观战交接摘要 smoke" in smoke_md
    assert "Observer Handoff Summary / 观战交接摘要" in smoke_md
    assert "Open First / 优先打开" in smoke_md
    assert "Run Bundle Manifest / 运行包清单" in smoke_md
    assert "No email sent / 未发送邮件" in smoke_md
    assert "Observer run README smoke" in smoke_md
    assert "观战运行说明 smoke" in smoke_md
    assert "Observer Run README / 观战运行说明" in smoke_md
    assert "What this is / 这是什么" in smoke_md
    assert "Open first / 优先打开" in smoke_md
    assert "How to navigate / 如何浏览" in smoke_md
    assert "Artifact guide / 产物说明" in smoke_md
    assert "Safety notes / 安全说明" in smoke_md
    assert "Local only / 仅本地" in smoke_md
    assert "Preview only / 仅预览" in smoke_md
    assert "Observer README entrypoint smoke" in smoke_md
    assert "观战运行说明入口产物 smoke" in smoke_md
    assert "README HTML / README HTML" in smoke_md
    assert "README Markdown / README Markdown" in smoke_md
    assert "Guide Artifact / 说明产物" in smoke_md
    assert "Observer Guide / 观战说明" in smoke_md
    dashboard_md = (tmp_path / OBSERVER_DASHBOARD_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer dashboard summary smoke" in dashboard_md
    assert "观战仪表盘摘要 smoke" in dashboard_md
    assert "Search Results / 搜索结果" in dashboard_md
    assert "Jump to Match / 跳转到命中" in dashboard_md
    assert "Replay Viewer / 回放页面" in dashboard_md
    assert "public_safe=true" in dashboard_md
    assert "dev_only=true" in dashboard_md
    assert "not_authoritative=true" in dashboard_md
    compact_md = (tmp_path / OBSERVER_DASHBOARD_COMPACT_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer dashboard compact view smoke" in compact_md
    assert "观战仪表盘紧凑视图 smoke" in compact_md
    assert "Dashboard Compact View / 仪表盘紧凑视图" in compact_md
    assert "Status Strip / 状态条" in compact_md
    assert "Preset Card / 预设卡片" in compact_md
    assert "Active Panel Card / 当前面板卡片" in compact_md
    assert "Selected Item Card / 当前项目卡片" in compact_md
    assert "Quick Commands / 快捷命令" in compact_md
    assert "Related Artifacts Card / 相关产物卡片" in compact_md
    assert "Outline Mini-map / 目录小地图" in compact_md
    assert "Safety Banner Card / 安全边界卡片" in compact_md
    assert "Preview Only / 仅预览" in compact_md
    assert "No command executed / 未执行命令" in compact_md
    assert "Replay Viewer / 回放页面" in compact_md
    assert "public_safe=true" in compact_md
    assert "dev_only=true" in compact_md
    assert "not_authoritative=true" in compact_md
    html_section_md = (tmp_path / OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer dashboard HTML section smoke" in html_section_md
    assert "观战仪表盘 HTML 区块 smoke" in html_section_md
    assert "Observer Dashboard / 观战仪表盘" in html_section_md
    assert "Dashboard Compact View / 仪表盘紧凑视图" in html_section_md
    assert "Status Strip / 状态条" in html_section_md
    assert "Current Preset / 当前预设" in html_section_md
    assert "Active Panel / 当前面板" in html_section_md
    assert "Selected Item / 当前项目" in html_section_md
    assert "Quick Commands / 快捷命令" in html_section_md
    assert "Related Artifacts / 相关产物" in html_section_md
    assert "Outline Mini-map / 目录小地图" in html_section_md
    assert "Safety Banner / 安全边界提示" in html_section_md
    assert "Preview Only / 仅预览" in html_section_md
    assert "No command executed / 未执行命令" in html_section_md
    assert "Replay Viewer / 回放页面" in html_section_md
    assert "html_escape_check_passed=true" in html_section_md
    assert "public_safe=true" in html_section_md
    assert "dev_only=true" in html_section_md
    assert "not_authoritative=true" in html_section_md
    html_preview = (tmp_path / OBSERVER_DASHBOARD_HTML_SECTION_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in html_preview
    assert "Observer Dashboard / 观战仪表盘" in html_preview
    assert "<script" not in html_preview.casefold()
    artifact_index_md = (tmp_path / OBSERVER_ARTIFACT_INDEX_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer artifact index smoke" in artifact_index_md
    assert "观战产物索引 smoke" in artifact_index_md
    assert "Observer Artifact Index / 观战产物索引" in artifact_index_md
    assert "Open First / 优先打开" in artifact_index_md
    assert "Recommended Artifact / 推荐产物" in artifact_index_md
    assert "Replay Viewer / 回放页面" in artifact_index_md
    assert "Dashboard Report / 仪表盘报告" in artifact_index_md
    assert "Preview Markdown / 预览 Markdown" in artifact_index_md
    assert "Gameplay Eval / 跑团评估" in artifact_index_md
    assert "Launcher Status / 启动器状态" in artifact_index_md
    assert "Run JSON / 运行 JSON" in artifact_index_md
    assert "Output Folder / 输出目录" in artifact_index_md
    assert "Artifact Count / 产物数量" in artifact_index_md
    assert "Safe Local Artifact / 安全本地产物" in artifact_index_md
    assert "html_escape_check_passed=true" in artifact_index_md
    assert "public_safe=true" in artifact_index_md
    assert "dev_only=true" in artifact_index_md
    assert "not_authoritative=true" in artifact_index_md
    artifact_index_html = (tmp_path / OBSERVER_ARTIFACT_INDEX_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in artifact_index_html
    assert "Observer Artifact Index / 观战产物索引" in artifact_index_html
    assert "<script" not in artifact_index_html.casefold()
    artifact_toc_md = (tmp_path / OBSERVER_ARTIFACT_TOC_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer artifact TOC smoke" in artifact_toc_md
    assert "观战产物目录 smoke" in artifact_toc_md
    assert "Observer Artifact TOC / 观战产物目录" in artifact_toc_md
    assert "Table of Contents / 目录" in artifact_toc_md
    assert "Entry Points / 入口" in artifact_toc_md
    assert "Viewers / 查看器" in artifact_toc_md
    assert "Summaries / 摘要" in artifact_toc_md
    assert "Manifests / 清单" in artifact_toc_md
    assert "Diagnostics / 诊断" in artifact_toc_md
    assert "Raw Safe Data / 安全原始数据" in artifact_toc_md
    assert "Folders / 文件夹" in artifact_toc_md
    assert "Observer Start Here / 观战入口页" in artifact_toc_md
    assert "Observer Run README / 观战运行说明" in artifact_toc_md
    assert "Replay Viewer / 回放页面" in artifact_toc_md
    assert "Observer Dashboard / 观战仪表盘" in artifact_toc_md
    assert "Bundle Manifest / 运行包清单" in artifact_toc_md
    assert "Artifact Index / 产物索引" in artifact_toc_md
    assert "Safe Local Artifact / 安全本地产物" in artifact_toc_md
    assert "Recommended First / 推荐优先" in artifact_toc_md
    assert "html_escape_check_passed=true" in artifact_toc_md
    assert "public_safe=true" in artifact_toc_md
    assert "dev_only=true" in artifact_toc_md
    assert "not_authoritative=true" in artifact_toc_md
    assert "raw_provider_body_persisted=false" in artifact_toc_md
    artifact_toc_html = (tmp_path / OBSERVER_ARTIFACT_TOC_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in artifact_toc_html
    assert "Observer Artifact TOC / 观战产物目录" in artifact_toc_html
    assert "<script" not in artifact_toc_html.casefold()
    artifact_toc_entrypoint_md = (
        tmp_path / OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer artifact TOC entrypoint smoke" in artifact_toc_entrypoint_md
    assert "观战产物目录入口产物 smoke" in artifact_toc_entrypoint_md
    assert "Observer Artifact TOC / 观战产物目录" in artifact_toc_entrypoint_md
    assert "Artifact TOC HTML / 产物目录 HTML" in artifact_toc_entrypoint_md
    assert "Artifact TOC Markdown / 产物目录 Markdown" in artifact_toc_entrypoint_md
    assert "Navigation Artifact / 导航产物" in artifact_toc_entrypoint_md
    assert "Table of Contents / 目录" in artifact_toc_entrypoint_md
    assert "Start Here Page / 入口页" in artifact_toc_entrypoint_md
    assert "Observer Run README / 观战运行说明" in artifact_toc_entrypoint_md
    assert "Recommended Viewer / 推荐回放页面" in artifact_toc_entrypoint_md
    assert "Replay Viewer / 回放页面" in artifact_toc_entrypoint_md
    assert "Safe Local Artifact / 安全本地产物" in artifact_toc_entrypoint_md
    assert "No files copied / 未复制文件" in artifact_toc_entrypoint_md
    assert "No archive created / 未创建压缩包" in artifact_toc_entrypoint_md
    assert "No upload attempted / 未尝试上传" in artifact_toc_entrypoint_md
    assert "No email sent / 未发送邮件" in artifact_toc_entrypoint_md
    assert "public_safe=true" in artifact_toc_entrypoint_md
    assert "dev_only=true" in artifact_toc_entrypoint_md
    assert "not_authoritative=true" in artifact_toc_entrypoint_md
    assert "raw_provider_body_persisted=false" in artifact_toc_entrypoint_md
    artifact_map_md = (tmp_path / OBSERVER_ARTIFACT_MAP_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer artifact map smoke" in artifact_map_md
    assert "观战产物关系图 smoke" in artifact_map_md
    assert "Observer Artifact Map / 观战产物关系图" in artifact_map_md
    assert "Artifact Relationship Map / 产物关系图" in artifact_map_md
    assert "Nodes / 节点" in artifact_map_md
    assert "Edges / 关系" in artifact_map_md
    assert "Entrypoint / 入口" in artifact_map_md
    assert "Guide / 说明" in artifact_map_md
    assert "Navigation / 导航" in artifact_map_md
    assert "Viewer / 查看器" in artifact_map_md
    assert "Dashboard / 仪表盘" in artifact_map_md
    assert "Summary / 摘要" in artifact_map_md
    assert "Manifest / 清单" in artifact_map_md
    assert "Diagnostics / 诊断" in artifact_map_md
    assert "Raw Safe Data / 安全原始数据" in artifact_map_md
    assert "Observer Start Here / 观战入口页" in artifact_map_md
    assert "Observer Run README / 观战运行说明" in artifact_map_md
    assert "Observer Artifact TOC / 观战产物目录" in artifact_map_md
    assert "Replay Viewer / 回放页面" in artifact_map_md
    assert "Safe Local Artifact / 安全本地产物" in artifact_map_md
    assert "html_escape_check_passed=true" in artifact_map_md
    assert "public_safe=true" in artifact_map_md
    assert "dev_only=true" in artifact_map_md
    assert "not_authoritative=true" in artifact_map_md
    assert "raw_provider_body_persisted=false" in artifact_map_md
    artifact_map_html = (tmp_path / OBSERVER_ARTIFACT_MAP_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer Artifact Map / 观战产物关系图" in artifact_map_html
    assert "<script" not in artifact_map_html.casefold()
    artifact_map_entrypoint_md = (
        tmp_path / OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer artifact map entrypoint smoke" in artifact_map_entrypoint_md
    assert "观战产物关系图入口产物 smoke" in artifact_map_entrypoint_md
    assert "Observer Artifact Map / 观战产物关系图" in artifact_map_entrypoint_md
    assert "Artifact Map HTML / 产物关系图 HTML" in artifact_map_entrypoint_md
    assert (
        "Artifact Map Markdown / 产物关系图 Markdown"
        in artifact_map_entrypoint_md
    )
    assert "Relationship Map / 关系图" in artifact_map_entrypoint_md
    assert "Map Artifact / 关系图产物" in artifact_map_entrypoint_md
    assert "Navigation Artifact / 导航产物" in artifact_map_entrypoint_md
    assert "Start Here Page / 入口页" in artifact_map_entrypoint_md
    assert "Observer Run README / 观战运行说明" in artifact_map_entrypoint_md
    assert "Observer Artifact TOC / 观战产物目录" in artifact_map_entrypoint_md
    assert "Recommended Viewer / 推荐回放页面" in artifact_map_entrypoint_md
    assert "Replay Viewer / 回放页面" in artifact_map_entrypoint_md
    assert "Safe Local Artifact / 安全本地产物" in artifact_map_entrypoint_md
    assert "No files copied / 未复制文件" in artifact_map_entrypoint_md
    assert "No archive created / 未创建压缩包" in artifact_map_entrypoint_md
    assert "No upload attempted / 未尝试上传" in artifact_map_entrypoint_md
    assert "No email sent / 未发送邮件" in artifact_map_entrypoint_md
    assert "public_safe=true" in artifact_map_entrypoint_md
    assert "dev_only=true" in artifact_map_entrypoint_md
    assert "not_authoritative=true" in artifact_map_entrypoint_md
    assert "raw_provider_body_persisted=false" in artifact_map_entrypoint_md
    quick_find_md = (
        tmp_path / OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer artifact quick-find smoke" in quick_find_md
    assert "观战产物快速查找 smoke" in quick_find_md
    assert "Observer Artifact Quick Find / 观战产物快速查找" in quick_find_md
    assert "Quick Find / 快速查找" in quick_find_md
    assert "Search Alias / 搜索别名" in quick_find_md
    assert "Artifact Role / 产物角色" in quick_find_md
    assert "Category / 分类" in quick_find_md
    assert "Open Priority / 打开优先级" in quick_find_md
    assert "Safe Local Artifact / 安全本地产物" in quick_find_md
    assert "No command executed / 未执行命令" in quick_find_md
    assert "Observer Start Here / 观战入口页" in quick_find_md
    assert "Observer Run README / 观战运行说明" in quick_find_md
    assert "Observer Artifact TOC / 观战产物目录" in quick_find_md
    assert "Observer Artifact Map / 观战产物关系图" in quick_find_md
    assert "Replay Viewer / 回放页面" in quick_find_md
    assert "Observer Dashboard / 观战仪表盘" in quick_find_md
    assert "Bundle Manifest / 运行包清单" in quick_find_md
    assert "Artifact Index / 产物索引" in quick_find_md
    assert "Observer Handoff Summary / 观战交接摘要" in quick_find_md
    assert "query_入口_returns_start_here=true" in quick_find_md
    assert "query_关系图_returns_map=true" in quick_find_md
    assert "query_回放_returns_replay=true" in quick_find_md
    assert "filesystem_search_used=false" in quick_find_md
    assert "html_escape_check_passed=true" in quick_find_md
    assert "public_safe=true" in quick_find_md
    assert "dev_only=true" in quick_find_md
    assert "not_authoritative=true" in quick_find_md
    assert "raw_provider_body_persisted=false" in quick_find_md
    quick_find_html = (
        tmp_path / OBSERVER_ARTIFACT_QUICK_FIND_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Observer Artifact Quick Find / 观战产物快速查找" in quick_find_html
    assert "<script" not in quick_find_html.casefold()
    quick_find_entrypoint_md = (
        tmp_path / OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer quick-find entrypoint smoke" in quick_find_entrypoint_md
    assert "观战快速查找入口产物 smoke" in quick_find_entrypoint_md
    assert (
        "Observer Artifact Quick Find / 观战产物快速查找"
        in quick_find_entrypoint_md
    )
    assert "Quick Find HTML / 快速查找 HTML" in quick_find_entrypoint_md
    assert "Quick Find Markdown / 快速查找 Markdown" in quick_find_entrypoint_md
    assert "Search Artifact / 搜索产物" in quick_find_entrypoint_md
    assert "Quick Find / 快速查找" in quick_find_entrypoint_md
    assert "Search Alias / 搜索别名" in quick_find_entrypoint_md
    assert "Navigation Artifact / 导航产物" in quick_find_entrypoint_md
    assert "Start Here Page / 入口页" in quick_find_entrypoint_md
    assert "Observer Run README / 观战运行说明" in quick_find_entrypoint_md
    assert "Observer Artifact TOC / 观战产物目录" in quick_find_entrypoint_md
    assert "Observer Artifact Map / 观战产物关系图" in quick_find_entrypoint_md
    assert "Recommended Viewer / 推荐回放页面" in quick_find_entrypoint_md
    assert "Replay Viewer / 回放页面" in quick_find_entrypoint_md
    assert "Safe Local Artifact / 安全本地产物" in quick_find_entrypoint_md
    assert "filesystem_search_used=false" in quick_find_entrypoint_md
    assert "No files copied / 未复制文件" in quick_find_entrypoint_md
    assert "No archive created / 未创建压缩包" in quick_find_entrypoint_md
    assert "No upload attempted / 未尝试上传" in quick_find_entrypoint_md
    assert "No email sent / 未发送邮件" in quick_find_entrypoint_md
    assert "public_safe=true" in quick_find_entrypoint_md
    assert "dev_only=true" in quick_find_entrypoint_md
    assert "not_authoritative=true" in quick_find_entrypoint_md
    assert "raw_provider_body_persisted=false" in quick_find_entrypoint_md
    navigator_md = (
        tmp_path / OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer artifact navigator smoke",
        "观战产物导航器 smoke",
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
        "filesystem_search_used=false",
        "html_escape_check_passed=true",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
    ):
        assert text in navigator_md
    navigator_html = (
        tmp_path / OBSERVER_ARTIFACT_NAVIGATOR_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Observer Artifact Navigator / 观战产物导航器" in navigator_html
    assert "<script" not in navigator_html.casefold()
    breadcrumbs_entrypoint_md = (
        tmp_path / OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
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
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in breadcrumbs_entrypoint_md
    guided_tour_md = (
        tmp_path / OBSERVER_GUIDED_TOUR_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer guided tour smoke",
        "观战引导游览 smoke",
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
        "filesystem_search_used=false",
        "html_escape_check_passed=true",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in guided_tour_md
    guided_tour_html = (
        tmp_path / OBSERVER_GUIDED_TOUR_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Observer Guided Tour / 观战引导游览" in guided_tour_html
    assert "<script" not in guided_tour_html.casefold()
    guided_tour_entrypoint_md = (
        tmp_path / OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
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
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in guided_tour_entrypoint_md
    artifact_home_md = (
        tmp_path / OBSERVER_ARTIFACT_HOME_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer artifact home smoke",
        "观战产物主页 smoke",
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
        "html_escape_check_passed=true",
        "html_contains_script=false",
        "html_contains_remote_resource=false",
        "filesystem_search_used=false",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in artifact_home_md
    artifact_home_html = (
        tmp_path / OBSERVER_ARTIFACT_HOME_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Observer Artifact Home / 观战产物主页" in artifact_home_html
    assert "<script" not in artifact_home_html.casefold()
    home_entrypoint_md = (
        tmp_path / OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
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
        "No files copied / 未复制文件",
        "No archive created / 未创建压缩包",
        "No upload attempted / 未尝试上传",
        "No email sent / 未发送邮件",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in home_entrypoint_md
    artifact_badges_md = (
        tmp_path / OBSERVER_ARTIFACT_BADGES_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer artifact badges smoke",
        "观战产物徽标 smoke",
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
        "html_escape_check_passed=true",
        "html_contains_script=false",
        "html_contains_remote_resource=false",
        "filesystem_search_used=false",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in artifact_badges_md
    artifact_badges_html = (
        tmp_path / OBSERVER_ARTIFACT_BADGES_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Observer Artifact Badges / 观战产物徽标" in artifact_badges_html
    assert "<script" not in artifact_badges_html.casefold()
    assert "http://" not in artifact_badges_html.casefold()
    assert "https://" not in artifact_badges_html.casefold()
    observer_workspace_md = (
        tmp_path / OBSERVER_WORKSPACE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    observer_workspace_html = (
        tmp_path / OBSERVER_WORKSPACE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer workspace smoke",
        "观战工作区 smoke",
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
        "Observer Artifact Badges / 观战产物徽标",
        "html_escape_check_passed=true",
        "filesystem_search_used=false",
        "public_safe=true",
        "dev_only=true",
        "not_authoritative=true",
        "raw_provider_body_persisted=false",
    ):
        assert text in observer_workspace_md
    assert "Observer Workspace / 观战工作区" in observer_workspace_html
    assert "<script" not in observer_workspace_html.casefold()
    assert "src=" not in observer_workspace_html.casefold()
    assert "http://" not in observer_workspace_html.casefold()
    assert "https://" not in observer_workspace_html.casefold()
    workspace_default_md = (
        tmp_path / OBSERVER_WORKSPACE_DEFAULT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_default_html = (
        tmp_path / OBSERVER_WORKSPACE_DEFAULT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Observer workspace default smoke",
        "观战工作区默认入口 smoke",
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
        "filesystem_search_used=false",
        "No command executed / 未执行命令",
    ):
        assert text in workspace_default_md
    assert "Recommended Workspace / 推荐工作区" in workspace_default_html
    assert "<script" not in workspace_default_html.casefold()
    assert "src=" not in workspace_default_html.casefold()
    assert "http://" not in workspace_default_html.casefold()
    assert "https://" not in workspace_default_html.casefold()
    recovery_md = (
        tmp_path / OPERATOR_RUN_RECOVERY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    recovery_html = (
        tmp_path / OPERATOR_RUN_RECOVERY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Operator run recovery smoke",
        "操作员运行恢复 smoke",
        "Run Recovery Manifest / 运行恢复清单",
        "Operator Recovery / 操作员恢复",
        "Stage Status / 阶段状态",
        "Can Retry / 可重试",
        "Can Skip / 可跳过",
        "No Automatic Retry / 无自动重试",
        "Public-safe Error Summary / 公开安全错误摘要",
        "Resume Point / 恢复点",
        "Operator Action Required / 需要操作员处理",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No command executed / 未执行命令",
    ):
        assert text in recovery_md
    assert "Run Recovery Manifest / 运行恢复清单" in recovery_html
    assert "<script" not in recovery_html.casefold()
    assert "src=" not in recovery_html.casefold()
    assert "http://" not in recovery_html.casefold()
    assert "https://" not in recovery_html.casefold()
    recovery_integration_md = (
        tmp_path / WORKSPACE_RECOVERY_INTEGRATION_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    recovery_integration_html = (
        tmp_path / WORKSPACE_RECOVERY_INTEGRATION_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery integration smoke",
        "工作区恢复集成 smoke",
        "Recovery Status / 恢复状态",
        "Run Recovery Manifest / 运行恢复清单",
        "Operator Recovery / 操作员恢复",
        "Action Required / 需要处理",
        "All Stages Completed / 全部阶段完成",
        "Failed Stage / 失败阶段",
        "Can Retry / 可重试",
        "Can Skip / 可跳过",
        "No Automatic Retry / 无自动重试",
        "Next Operator Action / 下一步操作员动作",
        "Public-safe Error Summary / 公开安全错误摘要",
        "Diagnostics / 诊断",
        "Overview / 总览",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No command executed / 未执行命令",
    ):
        assert text in recovery_integration_md
    assert "Recovery Status / 恢复状态" in recovery_integration_html
    assert "<script" not in recovery_integration_html.casefold()
    assert "src=" not in recovery_integration_html.casefold()
    assert "http://" not in recovery_integration_html.casefold()
    assert "https://" not in recovery_integration_html.casefold()
    recovery_actions_md = (
        tmp_path / OPERATOR_RECOVERY_ACTIONS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    recovery_actions_html = (
        tmp_path / OPERATOR_RECOVERY_ACTIONS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Operator recovery actions smoke",
        "操作员恢复动作 smoke",
        "Operator Recovery Actions / 操作员恢复动作",
        "Available Actions / 可用动作",
        "Retry Stage / 重试阶段",
        "Skip Variant / 跳过变体",
        "Continue from Resume Point / 从恢复点继续",
        "Abort Run / 中止运行",
        "Export Diagnostics / 导出诊断",
        "Review Workspace / 查看工作区",
        "No Action Required / 无需操作",
        "Requires Confirmation / 需要确认",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "automatic_retry_used=false",
        "provider_call_planned=false",
        "command_executed=false",
        "settings_persisted=false",
    ):
        assert text in recovery_actions_md
    assert "Operator Recovery Actions / 操作员恢复动作" in recovery_actions_html
    assert "<script" not in recovery_actions_html.casefold()
    assert "src=" not in recovery_actions_html.casefold()
    assert "http://" not in recovery_actions_html.casefold()
    assert "https://" not in recovery_actions_html.casefold()
    workspace_recovery_actions_md = (
        tmp_path / WORKSPACE_RECOVERY_ACTIONS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_recovery_actions_html = (
        tmp_path / WORKSPACE_RECOVERY_ACTIONS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery actions smoke",
        "工作区恢复动作 smoke",
        "Recovery Actions / 恢复动作",
        "Operator Recovery Actions / 操作员恢复动作",
        "Available Actions / 可用动作",
        "Action Panel / 动作面板",
        "Review Workspace / 查看工作区",
        "Export Safe Bundle / 导出安全包",
        "Retry Stage / 重试阶段",
        "Skip Variant / 跳过变体",
        "Export Diagnostics / 导出诊断",
        "Abort Run / 中止运行",
        "Requires Confirmation / 需要确认",
        "Does Not Execute / 不会立即执行",
        "Intent Only / 仅动作意图",
        "No Automatic Retry / 无自动重试",
        "automatic_retry_used=false",
        "provider_call_planned=false",
        "command_executed=false",
    ):
        assert text in workspace_recovery_actions_md
    assert "Recovery Actions / 恢复动作" in workspace_recovery_actions_html
    assert "Action Required / 需要处理" in workspace_recovery_actions_html
    assert "<script" not in workspace_recovery_actions_html.casefold()
    assert "src=" not in workspace_recovery_actions_html.casefold()
    assert "http://" not in workspace_recovery_actions_html.casefold()
    assert "https://" not in workspace_recovery_actions_html.casefold()
    planner_md = (tmp_path / RECOVERY_ACTION_PLANNER_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    planner_html = (tmp_path / RECOVERY_ACTION_PLANNER_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    for text in (
        "Recovery action planner smoke",
        "恢复动作计划 smoke",
        "Recovery Action Plan / 恢复动作计划",
        "Ready for Confirmation / 等待确认",
        "Selected Action / 已选动作",
        "Stages to Preserve / 保留阶段",
        "Stages to Retry / 重试阶段",
        "Stages to Skip / 跳过阶段",
        "Safe Resume Point / 安全恢复点",
        "Provider Call Planned / 计划调用 Provider",
        "Command Execution Planned / 计划执行命令",
        "No Automatic Retry / 无自动重试",
        "Requires Confirmation / 需要确认",
        "Public-safe Plan Summary / 公开安全计划摘要",
        "Blocked Reason / 阻止原因",
        "Does Not Execute / 不会立即执行",
    ):
        assert text in planner_md
    assert "Recovery Action Plan / 恢复动作计划" in planner_html
    assert "<script" not in planner_html.casefold()
    assert "src=" not in planner_html.casefold()
    assert "http://" not in planner_html.casefold()
    assert "https://" not in planner_html.casefold()
    plan_preview_md = (
        tmp_path / WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    plan_preview_html = (
        tmp_path / WORKSPACE_RECOVERY_PLAN_PREVIEW_NAME
    ).read_text(encoding="utf-8")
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
        assert text in plan_preview_md
    assert "Recovery Plan Preview / 恢复计划预览" in plan_preview_html
    assert "retry_variant_2" in plan_preview_html
    assert "<script" not in plan_preview_html.casefold()
    assert "src=" not in plan_preview_html.casefold()
    assert "http://" not in plan_preview_html.casefold()
    assert "https://" not in plan_preview_html.casefold()
    confirmation_md = (
        tmp_path / RECOVERY_CONFIRMATION_PREVIEW_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    confirmation_html = (
        tmp_path / RECOVERY_CONFIRMATION_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery confirmation preview smoke",
        "恢复确认预览 smoke",
        "Recovery Confirmation Preview / 恢复确认预览",
        "Awaiting Operator Confirmation / 等待操作员确认",
        "Confirm Recovery Plan / 确认恢复计划",
        "Cancel / 取消",
        "Will Preserve Stages / 将保留阶段",
        "Will Retry Stages / 将重试阶段",
        "Will Skip Stages / 将跳过阶段",
        "Will Resume From / 将从此恢复",
        "Provider Call Planned / 计划调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Execution Planned / 计划执行命令",
        "Does Not Execute / 不会立即执行",
        "No Automatic Retry / 无自动重试",
        "Public-safe Confirmation Summary / 公开安全确认摘要",
        "Blocked Reason / 阻止原因",
    ):
        assert text in confirmation_md
    assert "Recovery Confirmation Preview / 恢复确认预览" in confirmation_html
    assert "Confirm Recovery Plan / 确认恢复计划" in confirmation_html
    assert "<script" not in confirmation_html.casefold()
    assert "src=" not in confirmation_html.casefold()
    assert "http://" not in confirmation_html.casefold()
    assert "https://" not in confirmation_html.casefold()
    decision_md = (
        tmp_path / RECOVERY_CONFIRMATION_DECISION_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    decision_html = (
        tmp_path / RECOVERY_CONFIRMATION_DECISION_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery confirmation decision smoke",
        "恢复确认决定 smoke",
        "Recovery Confirmation Decision / 恢复确认决定",
        "Decision Recorded / 决定已记录",
        "Recorded Not Executed / 已记录但未执行",
        "Operator Confirmed / 操作员已确认",
        "Operator Cancelled / 操作员已取消",
        "Operator Deferred / 操作员已推迟",
        "Execution Not Started / 未开始执行",
        "Provider Call Made / 已调用 Provider",
        "Command Executed / 已执行命令",
        "No Automatic Retry / 无自动重试",
        "Public-safe Decision Summary / 公开安全决定摘要",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
    ):
        assert text in decision_md
    assert "Recovery Confirmation Decision / 恢复确认决定" in decision_html
    assert "Recorded Not Executed / 已记录但未执行" in decision_html
    assert "<script" not in decision_html.casefold()
    assert "src=" not in decision_html.casefold()
    assert "http://" not in decision_html.casefold()
    assert "https://" not in decision_html.casefold()
    eligibility_md = (
        tmp_path / RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    eligibility_html = (
        tmp_path / RECOVERY_EXECUTION_ELIGIBILITY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery execution eligibility smoke",
        "恢复执行资格 smoke",
        "Recovery Execution Eligibility / 恢复执行资格",
        "Eligible Not Executed / 可执行但未执行",
        "Blocked / 已阻止",
        "Decision Matches Plan / 决定匹配计划",
        "Plan Matches Loaded State / 计划匹配已加载状态",
        "Target Stage Eligible / 目标阶段可用",
        "Preserved Stages Valid / 保留阶段有效",
        "Execution Not Started / 未开始执行",
        "Provider Call Made / 已调用 Provider",
        "Command Executed / 已执行命令",
        "No Automatic Retry / 无自动重试",
        "Public-safe Eligibility Summary / 公开安全资格摘要",
        "Blocked Reason / 阻止原因",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in eligibility_md
    assert "Recovery Execution Eligibility / 恢复执行资格" in eligibility_html
    assert "Eligible Not Executed / 可执行但未执行" in eligibility_html
    assert "<script" not in eligibility_html.casefold()
    assert "src=" not in eligibility_html.casefold()
    assert "http://" not in eligibility_html.casefold()
    assert "https://" not in eligibility_html.casefold()
    workspace_eligibility_md = (
        tmp_path / WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_eligibility_html = (
        tmp_path / WORKSPACE_RECOVERY_ELIGIBILITY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery eligibility smoke",
        "工作区恢复执行资格 smoke",
        "Recovery Execution Eligibility / 恢复执行资格",
        "Execution Eligibility / 执行资格",
        "Eligible Not Executed / 可执行但未执行",
        "Blocked / 已阻止",
        "Decision Matches Plan / 决定匹配计划",
        "Plan Matches Loaded State / 计划匹配已加载状态",
        "Target Stage Eligible / 目标阶段可用",
        "Preserved Stages Valid / 保留阶段有效",
        "Overview / 总览",
        "Diagnostics / 诊断",
        "No Execution / 不执行",
        "No Provider Call / 不调用 Provider",
        "No Command / 不执行命令",
        "No Automatic Retry / 无自动重试",
        "Public-safe Eligibility Summary / 公开安全资格摘要",
        "Blocked Reason / 阻止原因",
        "workspace_recovery_eligibility_integrated=true",
        "overview_includes_recovery_eligibility=true",
        "diagnostics_include_recovery_eligibility=true",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in workspace_eligibility_md
    assert (
        "Recovery Execution Eligibility / 恢复执行资格"
        in workspace_eligibility_html
    )
    assert (
        "Eligible Not Executed / 可执行但未执行"
        in workspace_eligibility_html
    )
    assert "<script" not in workspace_eligibility_html.casefold()
    assert "src=" not in workspace_eligibility_html.casefold()
    assert "http://" not in workspace_eligibility_html.casefold()
    assert "https://" not in workspace_eligibility_html.casefold()
    request_md = (
        tmp_path / RECOVERY_EXECUTION_REQUEST_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    request_html = (
        tmp_path / RECOVERY_EXECUTION_REQUEST_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery execution request smoke",
        "恢复执行请求 smoke",
        "Recovery Execution Request / 恢复执行请求",
        "Request Recorded Not Executed / 请求已记录但未执行",
        "Request Blocked / 请求已阻止",
        "Request Cancelled / 请求已取消",
        "Request Deferred / 请求已推迟",
        "Eligible for Future Execution / 可用于未来执行",
        "Execution Not Started / 未开始执行",
        "Provider Call Planned / 计划调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Executed / 已执行命令",
        "No Automatic Retry / 无自动重试",
        "Public-safe Request Summary / 公开安全请求摘要",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in request_md
    assert "Recovery Execution Request / 恢复执行请求" in request_html
    assert "Request Recorded Not Executed / 请求已记录但未执行" in request_html
    assert "<script" not in request_html.casefold()
    assert "src=" not in request_html.casefold()
    assert "http://" not in request_html.casefold()
    assert "https://" not in request_html.casefold()
    dry_run_md = (
        tmp_path / RECOVERY_EXECUTION_DRY_RUN_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    dry_run_html = (
        tmp_path / RECOVERY_EXECUTION_DRY_RUN_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery execution dry run smoke",
        "恢复执行预演 smoke",
        "Recovery Execution Dry Run / 恢复执行预演",
        "Would Execute After Confirmation / 确认后将执行",
        "Dry Run Only / 仅预演",
        "Would Preserve Stages / 将保留阶段",
        "Would Retry Stages / 将重试阶段",
        "Would Skip Stages / 将跳过阶段",
        "Would Resume From / 将从此恢复",
        "Provider Call Would Be Made / 将调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Would Be Executed / 将执行命令",
        "Command Executed / 已执行命令",
        "Actual Side Effects / 实际副作用",
        "No Automatic Retry / 无自动重试",
        "Public-safe Dry Run Summary / 公开安全预演摘要",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "actual_files_copied=false",
        "actual_archive_created=false",
        "actual_db_touched=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in dry_run_md
    assert "Recovery Execution Dry Run / 恢复执行预演" in dry_run_html
    assert "Dry Run Only / 仅预演" in dry_run_html
    assert "<script" not in dry_run_html.casefold()
    assert "src=" not in dry_run_html.casefold()
    assert "http://" not in dry_run_html.casefold()
    assert "https://" not in dry_run_html.casefold()
    workspace_dry_run_md = (
        tmp_path / WORKSPACE_RECOVERY_DRY_RUN_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_dry_run_html = (
        tmp_path / WORKSPACE_RECOVERY_DRY_RUN_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery dry-run smoke",
        "工作区恢复执行预演 smoke",
        "Recovery Execution Dry Run / 恢复执行预演",
        "Would Execute After Confirmation / 确认后将执行",
        "Dry Run Only / 仅预演",
        "Would Preserve Stages / 将保留阶段",
        "Would Retry Stages / 将重试阶段",
        "Would Skip Stages / 将跳过阶段",
        "Would Resume From / 将从此恢复",
        "Provider Call Would Be Made / 将调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Would Be Executed / 将执行命令",
        "Command Executed / 已执行命令",
        "Actual Side Effects / 实际副作用",
        "No Automatic Retry / 无自动重试",
        "Public-safe Dry Run Summary / 公开安全预演摘要",
        "Blocked Dry Run / 已阻止预演",
        "workspace_recovery_dry_run_integrated=true",
        "overview_includes_recovery_dry_run=true",
        "diagnostics_include_recovery_dry_run=true",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "actual_side_effects_all_false=true",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in workspace_dry_run_md
    assert (
        "Recovery Execution Dry Run / 恢复执行预演"
        in workspace_dry_run_html
    )
    assert "Dry Run Only / 仅预演" in workspace_dry_run_html
    assert "<script" not in workspace_dry_run_html.casefold()
    assert "src=" not in workspace_dry_run_html.casefold()
    assert "http://" not in workspace_dry_run_html.casefold()
    assert "https://" not in workspace_dry_run_html.casefold()
    contract_md = (
        tmp_path / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    contract_html = (
        tmp_path / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery executor preflight contract smoke",
        "恢复执行器预检契约 smoke",
        "Recovery Executor Preflight Contract / 恢复执行器预检契约",
        "Future Executor Required / 需要未来执行器",
        "Execution Allowed In This Phase / 本阶段允许执行",
        "Required Inputs Present / 必需输入已具备",
        "Request Record Valid / 请求记录有效",
        "Dry Run Valid / 预演有效",
        "Eligibility Valid / 执行资格有效",
        "Confirmation Decision Valid / 确认决定有效",
        "Loaded State Valid / 已加载状态有效",
        "Provider Call Planned / 计划调用 Provider",
        "Provider Call Made / 已调用 Provider",
        "Command Execution Allowed / 允许命令执行",
        "Command Executed / 已执行命令",
        "Automatic Retry Allowed / 允许自动重试",
        "Background Worker Started / 已启动后台 worker",
        "Denied Operations / 禁用操作",
        "Public-safe Contract Summary / 公开安全契约摘要",
        "execution_allowed_in_this_phase=false",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No production DB",
        "No canonical mutation",
        "No review enqueue",
        "No table-loop",
        "No behavior memory update",
    ):
        assert text in contract_md
    assert (
        "Recovery Executor Preflight Contract / 恢复执行器预检契约"
        in contract_html
    )
    assert "Execution Allowed In This Phase / 本阶段允许执行" in contract_html
    assert "<script" not in contract_html.casefold()
    assert "src=" not in contract_html.casefold()
    assert "http://" not in contract_html.casefold()
    assert "https://" not in contract_html.casefold()
    workspace_contract_md = (
        tmp_path / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_contract_html = (
        tmp_path / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery preflight contract smoke",
        "工作区恢复执行器预检契约 smoke",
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
        "workspace_recovery_preflight_contract_integrated=true",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "No production DB",
    ):
        assert text in workspace_contract_md
    assert (
        "Recovery Executor Preflight Contract / 恢复执行器预检契约"
        in workspace_contract_html
    )
    assert "<script" not in workspace_contract_html.casefold()
    assert "src=" not in workspace_contract_html.casefold()
    assert "http://" not in workspace_contract_html.casefold()
    assert "https://" not in workspace_contract_html.casefold()
    disabled_command_md = (
        tmp_path / DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    disabled_command_html = (
        tmp_path / DISABLED_RECOVERY_EXECUTOR_COMMAND_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Disabled recovery executor command smoke",
        "禁用的恢复执行器命令 smoke",
        "Disabled Recovery Executor Command / 禁用的恢复执行器命令",
        "Executor Command Scaffold / 执行器命令脚手架",
        "executor_status=disabled_not_executed",
        "execution_enabled=false",
        "execution_started=false",
        "provider_call_allowed=false",
        "provider_call_made=false",
        "command_execution_allowed=false",
        "command_executed=false",
        "automatic_retry_allowed=false",
        "automatic_retry_used=false",
        "background_worker_allowed=false",
        "background_worker_started=false",
        "blocked_contract_command_disabled=true",
        "raw_body_command_disabled=true",
        "executed_command_rejected=true",
        "No production DB",
    ):
        assert text in disabled_command_md
    assert "Disabled Recovery Executor Command / 禁用的恢复执行器命令" in disabled_command_html
    assert "<script" not in disabled_command_html.casefold()
    assert "src=" not in disabled_command_html.casefold()
    assert "http://" not in disabled_command_html.casefold()
    assert "https://" not in disabled_command_html.casefold()
    workspace_disabled_md = (
        tmp_path / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_disabled_html = (
        tmp_path / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace disabled recovery executor smoke",
        "工作区禁用恢复执行器 smoke",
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
        "workspace_disabled_recovery_executor_integrated=true",
        "executor_status=disabled_not_executed",
        "disabled_reason=future_executor_not_implemented",
        "provider_call_allowed=false",
        "command_execution_allowed=false",
        "automatic_retry_allowed=false",
        "background_worker_allowed=false",
        "db_write_allowed=false",
        "canonical_mutation_allowed=false",
        "review_enqueue_allowed=false",
        "table_loop_allowed=false",
        "behavior_memory_update_allowed=false",
        "No production DB",
    ):
        assert text in workspace_disabled_md
    assert "Recovery Executor Command / 恢复执行器命令" in workspace_disabled_html
    assert "Disabled Not Executed / 已禁用且未执行" in workspace_disabled_html
    assert "<script" not in workspace_disabled_html.casefold()
    assert "src=" not in workspace_disabled_html.casefold()
    assert "http://" not in workspace_disabled_html.casefold()
    assert "https://" not in workspace_disabled_html.casefold()
    invocation_receipt_md = (
        tmp_path / DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    invocation_receipt_html = (
        tmp_path / DISABLED_EXECUTOR_INVOCATION_RECEIPT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Disabled executor invocation receipt smoke",
        "已禁用执行器调用回执 smoke",
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        "execution_enabled=false",
        "execution_started=false",
        "provider_call_attempted=false",
        "provider_call_made=false",
        "command_execution_attempted=false",
        "command_executed=false",
        "automatic_retry_attempted=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
        "raw_provider_body_persisted=false",
        "No production DB",
    ):
        assert text in invocation_receipt_md
    assert (
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执"
        in invocation_receipt_html
    )
    assert "<script" not in invocation_receipt_html.casefold()
    assert "src=" not in invocation_receipt_html.casefold()
    assert "http://" not in invocation_receipt_html.casefold()
    assert "https://" not in invocation_receipt_html.casefold()
    workspace_invocation_receipt_md = (
        tmp_path / WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_invocation_receipt_html = (
        tmp_path / WORKSPACE_DISABLED_INVOCATION_RECEIPT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace disabled invocation receipt smoke",
        "工作区已禁用调用回执 smoke",
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        "Execution Enabled / 执行已启用",
        "Execution Started / 执行已开始",
        "Provider Call Attempted / 尝试调用 Provider",
        "Command Execution Attempted / 尝试执行命令",
        "Automatic Retry Attempted / 尝试自动重试",
        "Background Worker Started / 后台任务已启动",
        "workspace_disabled_invocation_receipt_integrated=true",
        "invocation_status=invocation_blocked_disabled",
        "executor_status=disabled_not_executed",
        "execution_enabled=false",
        "provider_call_attempted=false",
        "command_execution_attempted=false",
        "automatic_retry_attempted=false",
        "background_worker_started=false",
        "No production DB",
    ):
        assert text in workspace_invocation_receipt_md
    assert (
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执"
        in workspace_invocation_receipt_html
    )
    assert (
        "Invocation Blocked Disabled / 调用被禁用阻止"
        in workspace_invocation_receipt_html
    )
    assert "<script" not in workspace_invocation_receipt_html.casefold()
    assert "src=" not in workspace_invocation_receipt_html.casefold()
    assert "http://" not in workspace_invocation_receipt_html.casefold()
    assert "https://" not in workspace_invocation_receipt_html.casefold()
    chain_integrity_md = (
        tmp_path / RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    chain_integrity_html = (
        tmp_path / RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery chain integrity smoke",
        "恢复链完整性 smoke",
        "Recovery Chain Integrity / 恢复链完整性",
        "Valid Not Executed / 有效且未执行",
        "IDs Consistent / ID 一致",
        "Status Progression Valid / 状态推进有效",
        "Execution Flags Clean / 执行标记干净",
        "Safety Flags Clean / 安全标记干净",
        "Raw Outputs Absent / 无原始输出",
        "Disabled Executor Expected / 预期执行器禁用",
        "Disabled Invocation Expected / 预期调用被禁用",
        "chain_integrity_status=valid_not_executed",
        "chain_object_count=13",
        "ids_consistent=true",
        "status_progression_valid=true",
        "execution_flags_clean=true",
        "safety_flags_clean=true",
        "raw_outputs_absent=true",
        "mismatch_action_invalid=true",
        "unexpected_executor_status_invalid=true",
        "unexpected_invocation_status_invalid=true",
        "No production DB",
    ):
        assert text in chain_integrity_md
    assert "Recovery Chain Integrity / 恢复链完整性" in chain_integrity_html
    assert "Valid Not Executed / 有效且未执行" in chain_integrity_html
    assert "<script" not in chain_integrity_html.casefold()
    assert "src=" not in chain_integrity_html.casefold()
    assert "http://" not in chain_integrity_html.casefold()
    assert "https://" not in chain_integrity_html.casefold()
    workspace_chain_integrity_md = (
        tmp_path / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_chain_integrity_html = (
        tmp_path / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery chain integrity smoke",
        "工作区恢复链完整性 smoke",
        "Recovery Chain Integrity / 恢复链完整性",
        "Valid Not Executed / 有效且未执行",
        "IDs Consistent / ID 一致",
        "Status Progression Valid / 状态推进有效",
        "Execution Flags Clean / 执行标记干净",
        "Safety Flags Clean / 安全标记干净",
        "Raw Outputs Absent / 无原始输出",
        "Disabled Executor Expected / 预期执行器禁用",
        "Disabled Invocation Expected / 预期调用被禁用",
        "workspace_recovery_chain_integrity_integrated=true",
        "overview_includes_recovery_chain_integrity=true",
        "diagnostics_include_recovery_chain_integrity=true",
        "chain_integrity_status=valid_not_executed",
        "chain_object_count=13",
        "ids_consistent=true",
        "status_progression_valid=true",
        "execution_flags_clean=true",
        "safety_flags_clean=true",
        "raw_outputs_absent=true",
        "No production DB",
    ):
        assert text in workspace_chain_integrity_md
    assert (
        "Recovery Chain Integrity / 恢复链完整性"
        in workspace_chain_integrity_html
    )
    assert "Valid Not Executed / 有效且未执行" in workspace_chain_integrity_html
    assert "<script" not in workspace_chain_integrity_html.casefold()
    assert "src=" not in workspace_chain_integrity_html.casefold()
    assert "http://" not in workspace_chain_integrity_html.casefold()
    assert "https://" not in workspace_chain_integrity_html.casefold()
    enablement_policy_md = (
        tmp_path / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    enablement_policy_html = (
        tmp_path / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery executor enablement policy smoke",
        "恢复执行器启用策略 smoke",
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
        "enablement_status=disabled_by_policy",
        "execution_enabled=false",
        "future_feature_flag_present=false",
        "chain_integrity_valid=true",
        "preflight_contract_valid=true",
        "dry_run_valid=true",
        "operator_confirmation_recorded=true",
        "provider_call_allowed_now=false",
        "command_execution_allowed_now=false",
        "invalid_chain_disabled=true",
        "non_localhost_policy_disabled=true",
        "raw_provider_body_disabled=true",
        "No production DB",
    ):
        assert text in enablement_policy_md
    assert (
        "Recovery Executor Enablement Policy / 恢复执行器启用策略"
        in enablement_policy_html
    )
    assert "Disabled By Policy / 因策略禁用" in enablement_policy_html
    assert "<script" not in enablement_policy_html.casefold()
    assert "src=" not in enablement_policy_html.casefold()
    assert "http://" not in enablement_policy_html.casefold()
    assert "https://" not in enablement_policy_html.casefold()
    workspace_enablement_policy_md = (
        tmp_path / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_enablement_policy_html = (
        tmp_path / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace recovery executor enablement policy smoke",
        "工作区恢复执行器启用策略 smoke",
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
        "workspace_executor_enablement_policy_integrated=true",
        "overview_includes_executor_enablement_policy=true",
        "diagnostics_include_executor_enablement_policy=true",
        "enablement_status=disabled_by_policy",
        "execution_enabled=false",
        "future_feature_flag_present=false",
        "chain_integrity_valid=true",
        "preflight_contract_valid=true",
        "dry_run_valid=true",
        "operator_confirmation_recorded=true",
        "provider_call_allowed_now=false",
        "command_execution_allowed_now=false",
        "blocked_policy_fixtures_visible=true",
        "No production DB",
    ):
        assert text in workspace_enablement_policy_md
    assert (
        "Recovery Executor Enablement Policy / 恢复执行器启用策略"
        in workspace_enablement_policy_html
    )
    assert "Disabled By Policy / 因策略禁用" in workspace_enablement_policy_html
    assert "<script" not in workspace_enablement_policy_html.casefold()
    assert "src=" not in workspace_enablement_policy_html.casefold()
    assert "http://" not in workspace_enablement_policy_html.casefold()
    assert "https://" not in workspace_enablement_policy_html.casefold()
    readiness_md = (
        tmp_path / RECOVERY_SAFETY_READINESS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    readiness_html = (
        tmp_path / RECOVERY_SAFETY_READINESS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery safety readiness smoke",
        "恢复安全就绪度 smoke",
        "Recovery Safety Readiness / 恢复安全就绪度",
        "Ready for Future Executor Design Not Execution / 已就绪用于未来执行器设计但不执行",
        "Executor Currently Enabled / 执行器当前已启用",
        "Execution Allowed Now / 当前允许执行",
        "Future Executor Work Required / 需要未来执行器工作",
        "Green Checks / 通过项",
        "Current Blockers / 当前阻止项",
        "Future Required Work / 未来必要工作",
        "Execution Flags Clean / 执行标记干净",
        "Safety Flags Clean / 安全标记干净",
        "Public-safe Readiness Summary / 公开安全就绪摘要",
        "readiness_status=ready_for_future_executor_design_not_execution",
        "executor_currently_enabled=false",
        "execution_allowed_now=false",
        "future_executor_work_required=true",
        "chain_integrity_valid=true",
        "enablement_policy_valid=true",
        "preflight_contract_valid=true",
        "dry_run_valid=true",
        "request_record_valid=true",
        "confirmation_decision_valid=true",
        "disabled_executor_expected=true",
        "disabled_invocation_expected=true",
        "green_checks_present=true",
        "current_blockers_present=true",
        "future_required_work_present=true",
        "provider_call_made=false",
        "command_executed=false",
        "not_ready_fixture_present=true",
        "unexpected_enabled_executor_not_ready=true",
        "provider_called_not_ready=true",
        "command_executed_not_ready=true",
        "db_side_effect_not_ready=true",
        "No production DB",
    ):
        assert text in readiness_md
    assert "Recovery Safety Readiness / 恢复安全就绪度" in readiness_html
    assert (
        "Ready for Future Executor Design Not Execution / 已就绪用于未来执行器设计但不执行"
        in readiness_html
    )
    assert "<script" not in readiness_html.casefold()
    assert "src=" not in readiness_html.casefold()
    assert "http://" not in readiness_html.casefold()
    assert "https://" not in readiness_html.casefold()
    failure_matrix_md = (
        tmp_path / RECOVERY_FAILURE_MATRIX_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    failure_matrix_html = (
        tmp_path / RECOVERY_FAILURE_MATRIX_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery failure matrix smoke",
        "恢复失败矩阵 smoke",
        "Recovery Failure Matrix / 恢复失败矩阵",
        "All Failures Blocked Not Executed / 所有失败均被阻止且未执行",
        "Injected Failure / 注入失败",
        "First Blocking Layer / 首个阻止层",
        "Expected Blocked Reason / 预期阻止原因",
        "Actual Blocked Reason / 实际阻止原因",
        "No Provider Call / 未调用 Provider",
        "No Command Execution / 未执行命令",
        "No DB Touch / 未触碰数据库",
        "Public-safe Failure Matrix Summary / 公开安全失败矩阵摘要",
        "matrix_status=all_failures_blocked_not_executed",
        "all_failures_blocked=true",
        "all_failures_not_executed=true",
        "raw_provider_body_blocked=true",
        "provider_called_too_early_blocked=true",
        "mismatched_ids_blocked=true",
        "executor_enabled_blocked=true",
        "invalid_chain_blocked=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in failure_matrix_md
    assert "Recovery Failure Matrix / 恢复失败矩阵" in failure_matrix_html
    assert "<script" not in failure_matrix_html.casefold()
    assert "src=" not in failure_matrix_html.casefold()
    assert "http://" not in failure_matrix_html.casefold()
    assert "https://" not in failure_matrix_html.casefold()
    m3_readiness_md = (
        tmp_path / M3_RECOVERY_READINESS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    m3_readiness_html = (
        tmp_path / M3_RECOVERY_READINESS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M3 recovery readiness smoke",
        "M3 恢复就绪度 smoke",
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
        "Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要",
        "m3_recovery_readiness_status=m3_recovery_safety_ready_execution_disabled",
        "ready_for_operator_review=true",
        "ready_for_real_execution=false",
        "execution_disabled_by_policy=true",
        "failure_matrix_all_blocked=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in m3_readiness_md
    assert "M3 Recovery Readiness / M3 恢复就绪度" in m3_readiness_html
    assert "<script" not in m3_readiness_html.casefold()
    assert "src=" not in m3_readiness_html.casefold()
    assert "http://" not in m3_readiness_html.casefold()
    assert "https://" not in m3_readiness_html.casefold()
    workspace_m3_readiness_md = (
        tmp_path / WORKSPACE_M3_RECOVERY_READINESS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_m3_readiness_html = (
        tmp_path / WORKSPACE_M3_RECOVERY_READINESS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace M3 recovery readiness smoke",
        "工作区 M3 恢复就绪度 smoke",
        "M3 Recovery Readiness / M3 恢复就绪度",
        "Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用",
        "Ready for Operator Review / 可供操作员审查",
        "Ready for Real Execution / 可真实执行",
        "Execution Disabled By Policy / 执行因策略禁用",
        "workspace_m3_recovery_readiness_integrated=true",
        "overview_includes_m3_recovery_readiness=true",
        "diagnostics_include_m3_recovery_readiness=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_m3_readiness_md
    assert (
        "M3 Recovery Readiness / M3 恢复就绪度" in workspace_m3_readiness_html
    )
    assert "<script" not in workspace_m3_readiness_html.casefold()
    assert "src=" not in workspace_m3_readiness_html.casefold()
    assert "http://" not in workspace_m3_readiness_html.casefold()
    assert "https://" not in workspace_m3_readiness_html.casefold()
    acceptance_gate_md = (
        tmp_path / M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    acceptance_gate_html = (
        tmp_path / M3_RECOVERY_ACCEPTANCE_GATE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M3 recovery acceptance gate smoke",
        "M3 恢复验收闸门 smoke",
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门",
        "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
        "Accepted for Real Execution / 已验收可真实执行",
        "Execution Remains Disabled / 执行保持禁用",
        "Required Reports Present / 必要报告存在",
        "Required Workspace Surfaces Present / 必要工作区界面存在",
        "Failure Matrix All Blocked / 失败矩阵全部阻止",
        "Chain Integrity Valid / 链完整性有效",
        "acceptance_status=accepted_for_operator_review_execution_disabled",
        "accepted_for_operator_review=true",
        "accepted_for_real_execution=false",
        "execution_remains_disabled=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in acceptance_gate_md
    assert (
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门" in acceptance_gate_html
    )
    assert "<script" not in acceptance_gate_html.casefold()
    assert "src=" not in acceptance_gate_html.casefold()
    assert "http://" not in acceptance_gate_html.casefold()
    assert "https://" not in acceptance_gate_html.casefold()
    workspace_acceptance_md = (
        tmp_path / WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_acceptance_html = (
        tmp_path / WORKSPACE_M3_RECOVERY_ACCEPTANCE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace M3 recovery acceptance gate smoke",
        "工作区 M3 恢复验收闸门 smoke",
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门",
        "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
        "Accepted for Real Execution / 已验收可真实执行",
        "Execution Remains Disabled / 执行保持禁用",
        "workspace_m3_recovery_acceptance_gate_integrated=true",
        "overview_includes_m3_recovery_acceptance_gate=true",
        "diagnostics_include_m3_recovery_acceptance_gate=true",
        "m3_recovery_acceptance_gate_present=true",
        "acceptance_status=accepted_for_operator_review_execution_disabled",
        "accepted_for_operator_review=true",
        "accepted_for_real_execution=false",
        "execution_remains_disabled=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_acceptance_md
    assert (
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门"
        in workspace_acceptance_html
    )
    assert "<script" not in workspace_acceptance_html.casefold()
    assert "src=" not in workspace_acceptance_html.casefold()
    assert "http://" not in workspace_acceptance_html.casefold()
    assert "https://" not in workspace_acceptance_html.casefold()
    handoff_md = (
        tmp_path / M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    handoff_html = (
        tmp_path / M3_RECOVERY_HANDOFF_SUMMARY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M3 recovery handoff summary smoke",
        "M3 恢复交接摘要 smoke",
        "M3 Recovery Handoff Summary / M3 恢复交接摘要",
        "Handoff Ready Execution Disabled / 交接就绪但执行禁用",
        "Operator Review Ready / 操作员审查就绪",
        "Real Execution Ready / 真实执行就绪",
        "Completed Summary / 已完成摘要",
        "Intentionally Disabled Summary / 有意禁用摘要",
        "Future Work Summary / 未来工作摘要",
        "No Side Effects / 无副作用",
        "handoff_status=m3_recovery_handoff_ready_execution_disabled",
        "operator_review_ready=true",
        "real_execution_ready=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in handoff_md
    assert "M3 Recovery Handoff Summary / M3 恢复交接摘要" in handoff_html
    assert "<script" not in handoff_html.casefold()
    assert "src=" not in handoff_html.casefold()
    assert "http://" not in handoff_html.casefold()
    assert "https://" not in handoff_html.casefold()
    closure_md = (
        tmp_path / M3_RECOVERY_CLOSURE_RECORD_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    closure_html = (
        tmp_path / M3_RECOVERY_CLOSURE_RECORD_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M3 recovery closure record smoke",
        "M3 Recovery Closure / M3 恢复封口",
        "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
        "M3 Closed / M3 已封口",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future M4 Prerequisites / 未来 M4 前置条件",
        "closure_status=closed_for_operator_review_execution_disabled",
        "m3_closed=true",
        "real_execution_ready=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in closure_md
    assert "M3 Recovery Closure / M3 恢复封口" in closure_html
    assert "<script" not in closure_html.casefold()
    assert "src=" not in closure_html.casefold()
    assert "http://" not in closure_html.casefold()
    assert "https://" not in closure_html.casefold()
    constraints_md = (
        tmp_path / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    constraints_html = (
        tmp_path / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Future recovery executor constraints smoke",
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
        "Draft Constraints Execution Disabled / 约束草案且执行禁用",
        "Execution Enabled Now / 当前执行已启用",
        "Requires Feature Flag / 需要功能开关",
        "Requires Manual Operator Confirmation / 需要手动操作员确认",
        "Requires Localhost Provider / 需要 localhost Provider",
        "Requires Post-execution Audit / 需要执行后审计",
        "Forbidden By Default / 默认禁止",
        "Allowed Future Modes / 未来允许模式",
        "constraints_status=draft_constraints_execution_disabled",
        "execution_enabled_now=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in constraints_md
    assert (
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束"
        in constraints_html
    )
    assert "<script" not in constraints_html.casefold()
    assert "src=" not in constraints_html.casefold()
    assert "http://" not in constraints_html.casefold()
    assert "https://" not in constraints_html.casefold()
    workspace_closure_md = (
        tmp_path / WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_closure_html = (
        tmp_path / WORKSPACE_M3_CLOSURE_CONSTRAINTS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace M3 closure constraints smoke",
        "M3 Recovery Closure / M3 恢复封口",
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
        "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
        "Draft Constraints Execution Disabled / 约束草案且执行禁用",
        "Future M4 Prerequisites / 未来 M4 前置条件",
        "Forbidden By Default / 默认禁止",
        "Allowed Future Modes / 未来允许模式",
        "Requires Feature Flag / 需要功能开关",
        "Requires Manual Operator Confirmation / 需要手动操作员确认",
        "Requires Localhost Provider / 需要 localhost Provider",
        "Requires Post-execution Audit / 需要执行后审计",
        "workspace_m3_closure_integrated=true",
        "workspace_future_executor_constraints_integrated=true",
        "execution_enabled_now=false",
        "real_execution_ready=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_closure_md
    assert "M3 Recovery Closure / M3 恢复封口" in workspace_closure_html
    assert (
        "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束"
        in workspace_closure_html
    )
    assert "<script" not in workspace_closure_html.casefold()
    assert "src=" not in workspace_closure_html.casefold()
    assert "http://" not in workspace_closure_html.casefold()
    assert "https://" not in workspace_closure_html.casefold()
    m4_planning_md = (
        tmp_path / M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    m4_planning_html = (
        tmp_path / M4_RECOVERY_EXECUTOR_PLANNING_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 recovery executor planning smoke",
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
        "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
        "M4 Executor Active / M4 执行器已激活",
        "Planned Scope / 规划范围",
        "Non-goals / 非目标",
        "Required Gates / 必要闸门",
        "First Future Slices / 首批未来切片",
        "Public-safe Planning Summary / 公开安全规划摘要",
        "planning_status=planned_not_active_execution_disabled",
        "m4_executor_active=false",
        "execution_enabled_now=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in m4_planning_md
    assert (
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单"
        in m4_planning_html
    )
    assert "<script" not in m4_planning_html.casefold()
    assert "src=" not in m4_planning_html.casefold()
    assert "http://" not in m4_planning_html.casefold()
    assert "https://" not in m4_planning_html.casefold()
    workspace_m4_md = (
        tmp_path / WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_m4_html = (
        tmp_path / WORKSPACE_M4_RECOVERY_PLANNING_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Workspace M4 recovery planning smoke",
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
        "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
        "workspace_m4_recovery_planning_integrated=true",
        "overview_includes_m4_recovery_planning=true",
        "diagnostics_include_m4_recovery_planning=true",
        "planning_status=planned_not_active_execution_disabled",
        "m4_executor_active=false",
        "execution_enabled_now=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_m4_md
    assert (
        "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单"
        in workspace_m4_html
    )
    assert "<script" not in workspace_m4_html.casefold()
    assert "src=" not in workspace_m4_html.casefold()
    assert "http://" not in workspace_m4_html.casefold()
    assert "https://" not in workspace_m4_html.casefold()
    entry_gate_md = (
        tmp_path / M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    entry_gate_html = (
        tmp_path / M4_RECOVERY_EXECUTOR_ENTRY_GATE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 recovery executor entry gate smoke",
        "M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门",
        "Blocked Feature Flag Absent Execution Disabled / 因功能开关缺失被阻止且执行禁用",
        "entry_gate_status=blocked_feature_flag_absent_execution_disabled",
        "entry_allowed_now=false",
        "future_feature_flag_present=false",
        "planning_manifest_valid=true",
        "blocked_reason=future_feature_flag_absent",
        "blocking_fixtures_present=true",
        "provider_called_blocks=true",
        "command_executed_blocks=true",
        "automatic_retry_blocks=true",
        "background_worker_blocks=true",
        "No production DB",
    ):
        assert text in entry_gate_md
    assert (
        "M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门"
        in entry_gate_html
    )
    assert "<script" not in entry_gate_html.casefold()
    assert "src=" not in entry_gate_html.casefold()
    assert "http://" not in entry_gate_html.casefold()
    assert "https://" not in entry_gate_html.casefold()
    feature_flag_stub_md = (
        tmp_path / M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
        "Stub Present Disabled / 桩存在但禁用",
        "feature_flag_status=stub_present_disabled",
        "feature_flag_present=false",
        "feature_flag_enabled=false",
        "entry_gate_remains_blocked=true",
        "blocked_reason=future_feature_flag_absent",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in feature_flag_stub_md
    ui_stub_md = (
        tmp_path / M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
        "Planned Not Implemented / 已规划但未实现",
        "Operator Confirmation Required / 需要操作员确认",
        "Required Operator Actions / 必要操作员动作",
        "Must Display Warnings / 必须显示警告",
        "ui_stub_status=planned_not_implemented",
        "manual_operator_confirmation_ui_present=false",
        "executor_entry_allowed=false",
        "review_recovery_chain_integrity",
        "explicitly_confirm_localhost_executor",
        "post_execution_audit_required",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in ui_stub_md
    workspace_activation_md = (
        tmp_path / WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_activation_html = (
        tmp_path / WORKSPACE_M4_ACTIVATION_STUBS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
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
        "feature_flag_status=stub_present_disabled",
        "feature_flag_present=false",
        "feature_flag_enabled=false",
        "ui_stub_status=planned_not_implemented",
        "manual_operator_confirmation_ui_present=false",
        "executor_entry_allowed=false",
        "execution_enabled_now=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_activation_md
    assert "M4 Recovery Executor Feature Flag Stub" in workspace_activation_html
    assert "Manual Operator Confirmation UI Stub" in workspace_activation_html
    assert "<script" not in workspace_activation_html.casefold()
    assert "src=" not in workspace_activation_html.casefold()
    assert "http://" not in workspace_activation_html.casefold()
    assert "https://" not in workspace_activation_html.casefold()
    audit_schema_md = (
        tmp_path / M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    audit_schema_html = (
        tmp_path / M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Audit Receipt Emitted / 真实审计回执已产出",
        "Required Audit Fields / 必要审计字段",
        "Forbidden Audit Fields / 禁止审计字段",
        "Post-execution State Transition Required / 需要执行后状态转换",
        "Localhost-only Provider Policy / 仅 localhost Provider 策略",
        "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
        "schema_stub_status=draft_not_emitted_by_executor",
        "real_audit_receipt_emitted=false",
        "execution_enabled_now=false",
        "executor_command_id",
        "operator_confirmation_id",
        "post_execution_state_transition_id",
        "raw_provider_body",
        "raw_model_output",
        "private_notes",
        "secret_state",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in audit_schema_md
    assert "Post-execution Audit Receipt Schema Stub" in audit_schema_html
    assert "<script" not in audit_schema_html.casefold()
    assert "src=" not in audit_schema_html.casefold()
    assert "http://" not in audit_schema_html.casefold()
    assert "https://" not in audit_schema_html.casefold()
    workspace_audit_md = (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_audit_html = (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Audit Receipt Emitted / 真实审计回执已产出",
        "Required Audit Fields / 必要审计字段",
        "Sensitive Payload Fields Excluded / 敏感载荷字段已排除",
        "Post-execution State Transition Required / 需要执行后状态转换",
        "Localhost-only Provider Policy / 仅 localhost Provider 策略",
        "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
        "schema_stub_status=draft_not_emitted_by_executor",
        "real_audit_receipt_emitted=false",
        "execution_enabled_now=false",
        "future_executor_required=true",
        "provider_policy_required=localhost_only",
        "sensitive_payload_fields_excluded=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_audit_md
    for output in (workspace_audit_md, workspace_audit_html):
        assert "private_notes" not in output
        assert "secret_state" not in output
        assert "production_db_payload" not in output
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    assert "<script" not in workspace_audit_html.casefold()
    assert "src=" not in workspace_audit_html.casefold()
    assert "http://" not in workspace_audit_html.casefold()
    assert "https://" not in workspace_audit_html.casefold()
    transition_schema_md = (
        tmp_path / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    transition_schema_html = (
        tmp_path / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
        "Draft Not Applied / 草案且未应用",
        "Real State Transition Applied / 真实状态转换已应用",
        "Required Transition Fields / 必要转换字段",
        "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
        "Allowed Future Transition Statuses / 未来允许转换状态",
        "Audit Receipt Required / 需要审计回执",
        "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
        "transition_schema_status=draft_not_applied",
        "real_state_transition_applied=false",
        "execution_enabled_now=false",
        "audit_receipt_required=true",
        "transition_id",
        "executor_command_id",
        "operator_confirmation_id",
        "audit_receipt_id",
        "raw_provider_body",
        "raw_model_output",
        "retry_completed_with_audit",
        "skip_completed_with_audit",
        "abort_completed_with_audit",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in transition_schema_md
    assert "Post-execution State Transition Schema Stub" in transition_schema_html
    assert "<script" not in transition_schema_html.casefold()
    assert "src=" not in transition_schema_html.casefold()
    assert "http://" not in transition_schema_html.casefold()
    assert "https://" not in transition_schema_html.casefold()
    workspace_transition_md = (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_transition_html = (
        tmp_path / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
        "Draft Not Applied / 草案且未应用",
        "Real State Transition Applied / 真实状态转换已应用",
        "Required Transition Fields / 必要转换字段",
        "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
        "Allowed Future Transition Statuses / 未来允许转换状态",
        "Audit Receipt Required / 需要审计回执",
        "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
        "transition_schema_status=draft_not_applied",
        "real_state_transition_applied=false",
        "execution_enabled_now=false",
        "audit_receipt_required=true",
        "provider_policy_required=localhost_only",
        "sensitive_transition_payload_excluded=true",
        "retry_completed_with_audit",
        "skip_completed_with_audit",
        "abort_completed_with_audit",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in workspace_transition_md
    for output in (workspace_transition_md, workspace_transition_html):
        assert "private_notes" not in output
        assert "secret_state" not in output
        assert "production_db_payload" not in output
        assert "raw_provider_body=" not in output
        assert "raw_model_output=" not in output
    assert "<script" not in workspace_transition_html.casefold()
    assert "src=" not in workspace_transition_html.casefold()
    assert "http://" not in workspace_transition_html.casefold()
    assert "https://" not in workspace_transition_html.casefold()
    noop_contract_md = (
        tmp_path / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    noop_contract_html = (
        tmp_path / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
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
        "executor_contract_status=noop_stub_refuses_execution",
        "real_executor_implemented=false",
        "execution_enabled_now=false",
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
        "current_stub_result=refused_noop_execution_disabled",
        "real_audit_receipt_emitted=false",
        "real_state_transition_applied=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in noop_contract_md
    assert "No-op Recovery Executor Contract Stub" in noop_contract_html
    assert "<script" not in noop_contract_html.casefold()
    assert "src=" not in noop_contract_html.casefold()
    assert "http://" not in noop_contract_html.casefold()
    assert "https://" not in noop_contract_html.casefold()
    workspace_noop_md = (
        tmp_path / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_noop_html = (
        tmp_path / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "No-op Recovery Executor Contract Stub" in workspace_noop_md
    assert "executor_contract_status=noop_stub_refuses_execution" in workspace_noop_md
    assert "No-op Recovery Executor Contract Stub" in workspace_noop_html
    assert "<script" not in workspace_noop_html.casefold()
    assert "src=" not in workspace_noop_html.casefold()
    envelope_md = (
        tmp_path / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    envelope_html = (
        tmp_path / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Future Executor Command Envelope Schema Stub / 未来执行器命令信封 Schema 桩",
        "Draft Not Accepted By Executor / 草案且未被执行器接受",
        "Real Command Envelope Accepted / 真实命令信封已接受",
        "Required Command Fields / 必要命令字段",
        "Allowed Future Command Types / 未来允许命令类型",
        "Sensitive Command Payload Excluded / 敏感命令载荷已排除",
        "Public-safe Command Envelope Summary / 公开安全命令信封摘要",
        "command_envelope_schema_status=draft_not_accepted_by_executor",
        "real_command_envelope_accepted=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in envelope_md
    assert "Future Executor Command Envelope Schema Stub" in envelope_html
    assert "<script" not in envelope_html.casefold()
    assert "src=" not in envelope_html.casefold()
    assert "http://" not in envelope_html.casefold()
    assert "https://" not in envelope_html.casefold()
    workspace_envelope_md = (
        tmp_path / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_envelope_html = (
        tmp_path / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Future Executor Command Envelope Schema Stub" in workspace_envelope_md
    assert (
        "command_envelope_schema_status=draft_not_accepted_by_executor"
        in workspace_envelope_md
    )
    assert "Future Executor Command Envelope Schema Stub" in workspace_envelope_html
    for marker in (
        "private_notes",
        "secret_state",
        "production_db_payload",
        "unreviewed_canonical_patch",
        "raw_provider_body=",
        "raw_model_output=",
    ):
        assert marker not in workspace_envelope_md
        assert marker not in workspace_envelope_html
    assert "<script" not in workspace_envelope_html.casefold()
    assert "src=" not in workspace_envelope_html.casefold()
    dry_receipt_md = (
        tmp_path / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    dry_receipt_html = (
        tmp_path / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Pre-execution Dry Command Receipt Stub / 执行前干运行命令回执桩",
        "Draft Not Emitted By Executor / 草案且未由执行器产出",
        "Real Dry Command Receipt Emitted / 真实干运行命令回执已产出",
        "Required Receipt Fields / 必要回执字段",
        "Allowed Future Validation Statuses / 未来允许校验状态",
        "Public-safe Dry Command Receipt Summary / 公开安全干运行命令回执摘要",
        "dry_command_receipt_status=draft_not_emitted_by_executor",
        "real_dry_command_receipt_emitted=false",
        "real_command_envelope_accepted=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in dry_receipt_md
    assert "Pre-execution Dry Command Receipt Stub" in dry_receipt_html
    assert "<script" not in dry_receipt_html.casefold()
    assert "src=" not in dry_receipt_html.casefold()
    assert "http://" not in dry_receipt_html.casefold()
    assert "https://" not in dry_receipt_html.casefold()
    workspace_dry_md = (
        tmp_path / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_dry_html = (
        tmp_path / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "Pre-execution Dry Command Receipt Stub" in workspace_dry_md
    assert "dry_command_receipt_status=draft_not_emitted_by_executor" in workspace_dry_md
    assert "Public-safe Blocked Reasons / 公开安全阻止原因" in workspace_dry_md
    assert "Pre-execution Dry Command Receipt Stub" in workspace_dry_html
    assert "<script" not in workspace_dry_html.casefold()
    assert "src=" not in workspace_dry_html.casefold()
    matrix_md = (
        tmp_path / M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    matrix_html = (
        tmp_path / M4_FUTURE_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Future Command Validation Matrix Stub / 未来命令校验矩阵桩",
        "All Current Paths Blocked Not Executed / 当前所有路径均阻止且未执行",
        "Validation Case Count / 校验用例数量",
        "All Cases Blocked Now / 当前所有用例均被阻止",
        "All Cases Not Executed / 所有用例均未执行",
        "Sensitive Validation Payload Cases Excluded / 敏感校验载荷用例已排除",
        "Public-safe Validation Matrix Summary / 公开安全校验矩阵摘要",
        "matrix_status=all_current_paths_blocked_not_executed",
        "real_command_envelope_accepted=false",
        "real_dry_command_receipt_emitted=false",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in matrix_md
    for raw_marker in (
        "raw_provider_body",
        "raw_model_output",
        "private_notes",
        "secret_state",
    ):
        assert raw_marker not in matrix_md
        assert raw_marker not in matrix_html
    assert "Future Command Validation Matrix Stub" in matrix_html
    assert "<script" not in matrix_html.casefold()
    assert "src=" not in matrix_html.casefold()
    assert "http://" not in matrix_html.casefold()
    assert "https://" not in matrix_html.casefold()
    workspace_matrix_md = (tmp_path / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME).read_text(encoding="utf-8")
    workspace_matrix_html = (tmp_path / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME).read_text(encoding="utf-8")
    assert "Future Command Validation Matrix Stub" in workspace_matrix_md
    assert "matrix_status=all_current_paths_blocked_not_executed" in workspace_matrix_md
    assert "Sensitive Command Payload Exclusion Covered" in workspace_matrix_html
    for marker in ("raw_provider_body", "raw_model_output", "private_notes", "secret_state"):
        assert marker not in workspace_matrix_md and marker not in workspace_matrix_html
    acceptance_md = (tmp_path / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_MD_NAME).read_text(encoding="utf-8")
    acceptance_html = (tmp_path / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_PREVIEW_NAME).read_text(encoding="utf-8")
    for text in ("M4 Command Planning Acceptance Gate / M4 命令规划验收闸门",
        "Accepted for Future Executor Design Execution Disabled / 已验收供未来执行器设计但执行禁用",
        "Accepted for Real Execution / 已验收可真实执行",
        "Command Envelope Schema Valid / 命令信封 Schema 有效",
        "Dry Receipt Schema Valid / 干运行回执 Schema 有效",
        "Validation Matrix Valid / 校验矩阵有效",
        "No-op Executor Contract Valid / No-op 执行器契约有效",
        "Current Blockers / 当前阻止项", "Future Required Work / 未来必要工作",
        "acceptance_status=accepted_for_future_executor_design_execution_disabled",
        "accepted_for_real_execution=false", "provider_call_made=false", "command_executed=false"):
        assert text in acceptance_md
    assert "M4 Command Planning Acceptance Gate" in acceptance_html
    assert "<script" not in acceptance_html.casefold() and "src=" not in acceptance_html.casefold()
    workspace_acceptance_md = (
        tmp_path / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_acceptance_html = (
        tmp_path / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_command_planning_acceptance_integrated=true" in workspace_acceptance_md
    assert "M4 Command Planning Acceptance Gate" in workspace_acceptance_html
    assert "Public-safe Command Planning Acceptance Summary" in workspace_acceptance_html
    closure_md = (tmp_path / M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    closure_html = (tmp_path / M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    for text in (
        "M4 Command Planning Closure / M4 命令规划封口",
        "Closed for Future Executor Design Execution Disabled / 已封口供未来执行器设计但执行禁用",
        "Command Planning Closed / 命令规划已封口",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future Required Work / 未来必要工作",
        "closure_status=closed_for_future_executor_design_execution_disabled",
        "command_planning_closed=true",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in closure_md
    assert "M4 Command Planning Closure" in closure_html
    workspace_closure_md = (
        tmp_path / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_closure_html = (
        tmp_path / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_command_planning_closure_integrated=true" in workspace_closure_md
    assert "M4 Command Planning Closure" in workspace_closure_html
    assert "Public-safe Command Planning Closure Summary" in workspace_closure_html
    blocker_md = (
        tmp_path / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    blocker_html = (
        tmp_path / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 Executor Implementation Blocker Rollup / M4 执行器实现阻止汇总",
        "Implementation Blocked Execution Disabled / 实现被阻止且执行禁用",
        "Real Executor Implementation Allowed Now / 当前允许实现真实执行器",
        "Real Execution Allowed Now / 当前允许真实执行",
        "Required Before Implementation / 实现前必要项",
        "Current Blockers / 当前阻止项",
        "Strictly Forbidden Now / 当前严格禁止",
        "blocker_status=implementation_blocked_execution_disabled",
        "real_executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in blocker_md
    assert "M4 Executor Implementation Blocker Rollup" in blocker_html
    workspace_blocker_md = (
        tmp_path / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_blocker_html = (
        tmp_path / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_executor_implementation_blocker_integrated=true" in workspace_blocker_md
    assert "M4 Executor Implementation Blocker Rollup" in workspace_blocker_html
    assert "Public-safe Blocker Rollup Summary" in workspace_blocker_html
    handoff_md = (tmp_path / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    handoff_html = (tmp_path / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    for text in (
        "M4 Future Executor Design Handoff / M4 未来执行器设计交接",
        "Ready for Future Design Review Execution Disabled / 已准备供未来设计审查但执行禁用",
        "Ready for Executor Implementation / 已准备实现执行器",
        "Ready for Real Execution / 已准备真实执行",
        "Handoff Evidence / 交接证据",
        "Future Phase Sequence Required / 未来必要阶段顺序",
        "Handoff Limitations / 交接限制",
        "handoff_status=ready_for_future_design_review_execution_disabled",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in handoff_md
    assert "M4 Future Executor Design Handoff" in handoff_html
    workspace_handoff_md = (
        tmp_path / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_handoff_html = (
        tmp_path / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_future_executor_handoff_integrated=true" in workspace_handoff_md
    assert "M4 Future Executor Design Handoff" in workspace_handoff_html
    assert "Public-safe Handoff Summary" in workspace_handoff_html
    readiness_md = (
        tmp_path / M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    readiness_html = (
        tmp_path / M4_DESIGN_REVIEW_READINESS_GATE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 Design Review Readiness Gate / M4 设计审查就绪闸门",
        "Ready for Design Review Execution Disabled / 已准备设计审查但执行禁用",
        "Ready for Executor Implementation / 已准备实现执行器",
        "Ready for Real Execution / 已准备真实执行",
        "Design Review Scope / 设计审查范围",
        "Explicit Non-goals / 明确非目标",
        "readiness_status=ready_for_design_review_execution_disabled",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in readiness_md
    assert "M4 Design Review Readiness Gate" in readiness_html
    workspace_readiness_md = (
        tmp_path / WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_readiness_html = (
        tmp_path / WORKSPACE_M4_DESIGN_REVIEW_READINESS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_design_review_readiness_integrated=true" in workspace_readiness_md
    assert "M4 Design Review Readiness Gate" in workspace_readiness_html
    assert "Public-safe Design Review Readiness Summary" in workspace_readiness_html
    review_closure_md = (
        tmp_path / M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    review_closure_html = (
        tmp_path / M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 Design Review Closure / M4 设计审查封口",
        "Closed for Design Review Execution Disabled / 已封口供设计审查但执行禁用",
        "Design Review Package Closed / 设计审查包已封口",
        "Closure Evidence / 封口证据",
        "Accepted Limitations / 已接受限制",
        "Future Review Topics / 未来审查主题",
        "closure_status=closed_for_design_review_execution_disabled",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in review_closure_md
    assert "M4 Design Review Closure" in review_closure_html
    workspace_review_closure_md = (
        tmp_path / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_review_closure_html = (
        tmp_path / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_m4_design_review_closure_integrated=true" in workspace_review_closure_md
    assert "M4 Design Review Closure" in workspace_review_closure_html
    assert "Public-safe Design Review Closure Summary" in workspace_review_closure_html
    milestone_md = (
        tmp_path / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    milestone_html = (
        tmp_path / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "M4 Executor Design Safety Milestone Closure / M4 执行器设计安全里程碑封口",
        "Closed for Future Review Execution Disabled / 已封口供未来审查但执行禁用",
        "Executor Design Safety Closed / 执行器设计安全已封口",
        "Required Closure Evidence / 必要封口证据",
        "Accepted Non-goals / 已接受非目标",
        "Future Review Entry Points / 未来审查入口",
        "Strictly Forbidden Now / 当前严格禁止",
        "milestone_status=closed_for_future_review_execution_disabled",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in milestone_md
    assert "M4 Executor Design Safety Milestone Closure" in milestone_html
    workspace_milestone_md = (
        tmp_path
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_milestone_html = (
        tmp_path / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert (
        "workspace_m4_executor_design_safety_milestone_closure_integrated=true"
        in workspace_milestone_md
    )
    assert "M4 Executor Design Safety Milestone Closure" in workspace_milestone_html
    assert "Public-safe Milestone Closure Summary" in workspace_milestone_html
    transition_guard_md = (
        tmp_path / POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    transition_guard_html = (
        tmp_path / POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-M4 Executor Transition Guard / M4 后执行器过渡保护",
        "Future Implementation Blocked Pending Explicit Design Review / 未来实现被阻止直到明确设计审查",
        "Executor Implementation Allowed Now / 当前允许实现执行器",
        "Real Execution Allowed Now / 当前允许真实执行",
        "Explicit Human Design Review Required / 需要明确人工设计审查",
        "Explicit New Phase Authorization Required / 需要明确新阶段授权",
        "Guarded Boundaries / 受保护边界",
        "Allowed Next Work / 允许的下一步工作",
        "Public-safe Transition Guard Summary / 公开安全过渡保护摘要",
        "transition_guard_status=future_implementation_blocked_pending_explicit_design_review",
        "executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in transition_guard_md
    assert "Post-M4 Executor Transition Guard" in transition_guard_html
    workspace_guard_md = (
        tmp_path / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_guard_html = (
        tmp_path / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_post_m4_executor_transition_guard_integrated=true" in workspace_guard_md
    assert "Post-M4 Executor Transition Guard" in workspace_guard_html
    assert "Public-safe Transition Guard Summary" in workspace_guard_html
    allowed_registry_md = (
        tmp_path / POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    allowed_registry_html = (
        tmp_path / POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-M4 Allowed Work Registry / M4 后允许工作注册表",
        "Non-executing Review Work Only / 仅非执行审查工作",
        "Allowed Work Categories / 允许工作类别",
        "Forbidden Work Categories / 禁止工作类别",
        "Requires Explicit New Phase Authorization For / 需要明确新阶段授权",
        "Public-safe Allowed Work Registry Summary / 公开安全允许工作注册表摘要",
        "registry_status=non_executing_review_work_only",
        "executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "m5_or_future_executor_work_authorized_now=false",
        "provider_call_made=false",
        "command_executed=false",
    ):
        assert text in allowed_registry_md
    assert "Post-M4 Allowed Work Registry" in allowed_registry_html
    workspace_registry_md = (
        tmp_path / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_registry_html = (
        tmp_path / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_post_m4_allowed_work_registry_integrated=true" in (
        workspace_registry_md
    )
    assert "Post-M4 Allowed Work Registry" in workspace_registry_html
    assert "Public-safe Allowed Work Registry Summary" in workspace_registry_html
    packet_index_md = (
        tmp_path / POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    packet_index_html = (
        tmp_path / POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-M4 Design Review Packet Index / M4 后设计审查包索引",
        "Indexed for Non-executing Design Review / 已索引用于非执行设计审查",
        "Indexed Sections / 已索引章节",
        "Non-goals / 非目标",
        "Allowed Next Review Uses / 允许的下一步审查用途",
        "Public-safe Packet Index Summary / 公开安全审查包索引摘要",
        "packet_ready_for_human_design_review=true",
        "packet_ready_for_executor_implementation=false",
        "packet_ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "file_copy_performed=false",
        "archive_created=false",
        "upload_performed=false",
        "email_sent=false",
        "filesystem_search_performed=false",
    ):
        assert text in packet_index_md
    assert "Post-M4 Design Review Packet Index" in packet_index_html
    workspace_packet_md = (
        tmp_path / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_packet_html = (
        tmp_path / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_post_m4_design_review_packet_index_integrated=true" in (
        workspace_packet_md
    )
    assert "Post-M4 Design Review Packet Index" in workspace_packet_html
    documentation_closure_md = (
        tmp_path / POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    documentation_closure_html = (
        tmp_path / POST_M4_DOCUMENTATION_READINESS_CLOSURE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-M4 Documentation Readiness Closure / M4 后文档就绪封口",
        "Closed for Human Review Navigation Only / 已封口仅供人工审查导航",
        "documentation_packet_closed=true",
        "ready_for_human_review_navigation=true",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Accepted Non-goals / 已接受非目标",
        "Allowed Next Review Uses / 允许的下一步审查用途",
        "Public-safe Documentation Readiness Summary / 公开安全文档就绪摘要",
        "file_export_performed=false",
        "file_copy_performed=false",
        "archive_created=false",
        "upload_performed=false",
        "email_sent=false",
        "filesystem_search_performed=false",
    ):
        assert text in documentation_closure_md
    assert "Post-M4 Documentation Readiness Closure" in documentation_closure_html
    workspace_documentation_md = (
        tmp_path / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    workspace_documentation_html = (
        tmp_path / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "workspace_post_m4_documentation_readiness_integrated=true" in (
        workspace_documentation_md
    )
    assert "Post-M4 Documentation Readiness Closure" in workspace_documentation_html
    final_rollup_md = (
        tmp_path / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    final_rollup_html = (
        tmp_path / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Post-M4 Final Non-executing Status Rollup / M4 后最终非执行状态汇总",
        "Final Non-executing Status Ready for Human Review / 最终非执行状态已准备供人工审查",
        "rollup_status=final_non_executing_status_ready_for_human_review",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Final Allowed Work Scope / 最终允许工作范围",
        "Final Forbidden Scope / 最终禁止范围",
        "Public-safe Final Status Summary / 公开安全最终状态摘要",
        "file_export_performed=false",
        "file_copy_performed=false",
        "archive_created=false",
        "upload_performed=false",
        "email_sent=false",
        "filesystem_search_performed=false",
    ):
        assert text in final_rollup_md
    assert "Post-M4 Final Non-executing Status Rollup" in final_rollup_html
    for output in (
        workspace_acceptance_md,
        workspace_acceptance_html,
        closure_md,
        closure_html,
        workspace_closure_md,
        workspace_closure_html,
        blocker_md,
        blocker_html,
        workspace_blocker_md,
        workspace_blocker_html,
        handoff_md,
        handoff_html,
        workspace_handoff_md,
        workspace_handoff_html,
        readiness_md,
        readiness_html,
        workspace_readiness_md,
        workspace_readiness_html,
        review_closure_md,
        review_closure_html,
        workspace_review_closure_md,
        workspace_review_closure_html,
        milestone_md,
        milestone_html,
        workspace_milestone_md,
        workspace_milestone_html,
        transition_guard_md,
        transition_guard_html,
        workspace_guard_md,
        workspace_guard_html,
        allowed_registry_md,
        allowed_registry_html,
        workspace_registry_md,
        workspace_registry_html,
        packet_index_md,
        packet_index_html,
        workspace_packet_md,
        workspace_packet_html,
        documentation_closure_md,
        documentation_closure_html,
        workspace_documentation_md,
        workspace_documentation_html,
        final_rollup_md,
        final_rollup_html,
    ):
        for marker in (
            "raw_provider_body=",
            "raw_model_output=",
            "private_notes",
            "secret_state",
        ):
            assert marker not in output
    public_html = (
        workspace_acceptance_html
        + closure_html
        + workspace_closure_html
        + blocker_html
        + workspace_blocker_html
        + handoff_html
        + workspace_handoff_html
        + readiness_html
        + workspace_readiness_html
        + review_closure_html
        + workspace_review_closure_html
        + milestone_html
        + workspace_milestone_html
        + transition_guard_html
        + workspace_guard_html
        + allowed_registry_html
        + workspace_registry_html
        + packet_index_html
        + workspace_packet_html
        + documentation_closure_html
        + workspace_documentation_html
        + final_rollup_html
    ).casefold()
    assert "<script" not in public_html
    assert "src=" not in public_html
    recovery_state_md = (
        tmp_path / RECOVERY_STATE_PERSISTENCE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    recovery_state_html = (
        tmp_path / RECOVERY_STATE_PERSISTENCE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Recovery state persistence smoke",
        "恢复状态持久化 smoke",
        "Recovery State / 恢复状态",
        "Run-scoped State / 运行级状态",
        "Persisted Recovery State / 已保存恢复状态",
        "Recovery State Loaded / 已加载恢复状态",
        "Public-safe State / 公开安全状态",
        "No Raw Provider Body / 不保存 Provider 原文",
        "No Raw Model Output / 不保存模型原文",
        "No Production DB / 不触碰生产数据库",
        "No Action Execution / 不执行动作",
        "No Automatic Retry / 无自动重试",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
    ):
        assert text in recovery_state_md
    assert "Recovery State / 恢复状态" in recovery_state_html
    assert "review_workspace" in recovery_state_html
    assert "<script" not in recovery_state_html.casefold()
    assert "src=" not in recovery_state_html.casefold()
    assert "http://" not in recovery_state_html.casefold()
    assert "https://" not in recovery_state_html.casefold()
    loaded_state_md = (
        tmp_path / LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    loaded_state_html = (
        tmp_path / LOADED_RECOVERY_STATE_WORKSPACE_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    for text in (
        "Loaded recovery state workspace smoke",
        "已加载恢复状态工作区 smoke",
        "Loaded Recovery State / 已加载恢复状态",
        "Recovery State Panel / 恢复状态面板",
        "Persisted Recovery State / 已保存恢复状态",
        "Run-scoped State / 运行级状态",
        "Loaded Selected Plan / 已加载计划",
        "Loaded Manifest Summary / 已加载清单摘要",
        "Loaded Actions Summary / 已加载动作摘要",
        "Public-safe Loaded State / 公开安全已加载状态",
        "No Raw Provider Body / 不含 Provider 原文",
        "No Raw Model Output / 不含模型原文",
        "No Action Execution / 不执行动作",
        "No Automatic Retry / 无自动重试",
        "fixed_recovery_state_filename_used=true",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
    ):
        assert text in loaded_state_md
    assert "Loaded Recovery State / 已加载恢复状态" in loaded_state_html
    assert "retry_variant_2" in loaded_state_html
    assert "<script" not in loaded_state_html.casefold()
    assert "src=" not in loaded_state_html.casefold()
    assert "http://" not in loaded_state_html.casefold()
    assert "https://" not in loaded_state_html.casefold()
    bundle_manifest_md = (
        tmp_path / OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer run bundle manifest smoke" in bundle_manifest_md
    assert "观战运行包清单 smoke" in bundle_manifest_md
    assert "Observer Run Bundle / 观战运行包" in bundle_manifest_md
    assert "Bundle Manifest / 运行包清单" in bundle_manifest_md
    assert "Bundle ID / 运行包 ID" in bundle_manifest_md
    assert "Included Artifacts / 包含产物" in bundle_manifest_md
    assert "Required Artifacts / 必需产物" in bundle_manifest_md
    assert "Optional Artifacts / 可选产物" in bundle_manifest_md
    assert "Missing Artifacts / 缺失产物" in bundle_manifest_md
    assert "Recommended Open Target / 推荐打开目标" in bundle_manifest_md
    assert "Run Folder / 运行目录" in bundle_manifest_md
    assert "Safe Local Bundle / 安全本地运行包" in bundle_manifest_md
    assert "No files copied / 未复制文件" in bundle_manifest_md
    assert "No archive created / 未创建压缩包" in bundle_manifest_md
    assert "Replay Viewer / 回放页面" in bundle_manifest_md
    assert "HTML Report / HTML 报告" in bundle_manifest_md
    assert "Preview Markdown / 预览 Markdown" in bundle_manifest_md
    assert "html_escape_check_passed=true" in bundle_manifest_md
    assert "public_safe=true" in bundle_manifest_md
    assert "dev_only=true" in bundle_manifest_md
    assert "not_authoritative=true" in bundle_manifest_md
    bundle_manifest_html = (
        tmp_path / OBSERVER_RUN_BUNDLE_MANIFEST_PREVIEW_NAME
    ).read_text(encoding="utf-8")
    assert "<section" in bundle_manifest_html
    assert "Observer Run Bundle / 观战运行包" in bundle_manifest_html
    assert "<script" not in bundle_manifest_html.casefold()
    start_here_md = (tmp_path / OBSERVER_START_HERE_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer start-here smoke" in start_here_md
    assert "观战入口页 smoke" in start_here_md
    assert "Observer Start Here / 观战入口页" in start_here_md
    assert "Start Here / 从这里开始" in start_here_md
    assert "Open First / 优先打开" in start_here_md
    assert "Recommended First Step / 推荐第一步" in start_here_md
    assert "Replay Viewer / 回放页面" in start_here_md
    assert "What This Bundle Contains / 这个运行包包含什么" in start_here_md
    assert "Required Artifacts / 必需产物" in start_here_md
    assert "Optional Artifacts / 可选产物" in start_here_md
    assert "Safe Local Artifacts / 安全本地产物" in start_here_md
    assert "Preview Only / 仅预览" in start_here_md
    assert "No command executed / 未执行命令" in start_here_md
    assert "No files copied / 未复制文件" in start_here_md
    assert "No archive created / 未创建压缩包" in start_here_md
    assert "No upload attempted / 未尝试上传" in start_here_md
    assert "html_escape_check_passed=true" in start_here_md
    assert "public_safe=true" in start_here_md
    assert "dev_only=true" in start_here_md
    assert "not_authoritative=true" in start_here_md
    start_here_html = (tmp_path / OBSERVER_START_HERE_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in start_here_html
    assert "Observer Start Here / 观战入口页" in start_here_html
    assert "<script" not in start_here_html.casefold()
    entrypoint_md = (
        tmp_path / OBSERVER_START_HERE_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer start-here entrypoint smoke" in entrypoint_md
    assert "观战入口页入口产物 smoke" in entrypoint_md
    assert "Observer Start Here / 观战入口页" in entrypoint_md
    assert "Start Here Page / 入口页" in entrypoint_md
    assert "Start Here HTML / 入口页 HTML" in entrypoint_md
    assert "Start Here Markdown / 入口页 Markdown" in entrypoint_md
    assert "Entrypoint Artifact / 入口产物" in entrypoint_md
    assert "Recommended Viewer / 推荐回放页面" in entrypoint_md
    assert "Replay Viewer / 回放页面" in entrypoint_md
    assert "Safe Local Artifact / 安全本地产物" in entrypoint_md
    assert "No files copied / 未复制文件" in entrypoint_md
    assert "No archive created / 未创建压缩包" in entrypoint_md
    assert "No upload attempted / 未尝试上传" in entrypoint_md
    assert "public_safe=true" in entrypoint_md
    assert "dev_only=true" in entrypoint_md
    assert "not_authoritative=true" in entrypoint_md
    assert "raw_provider_body_persisted=false" in entrypoint_md
    handoff_md = (tmp_path / OBSERVER_HANDOFF_SUMMARY_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer handoff summary smoke" in handoff_md
    assert "观战交接摘要 smoke" in handoff_md
    assert "Observer Handoff Summary / 观战交接摘要" in handoff_md
    assert "Open First / 优先打开" in handoff_md
    assert "Entrypoint Artifact / 入口产物" in handoff_md
    assert "Recommended Viewer / 推荐回放页面" in handoff_md
    assert "Observer Start Here / 观战入口页" in handoff_md
    assert "Replay Viewer / 回放页面" in handoff_md
    assert "Artifact Index / 产物索引" in handoff_md
    assert "Run Bundle Manifest / 运行包清单" in handoff_md
    assert "Observer Dashboard / 观战仪表盘" in handoff_md
    assert "Safe Local Artifacts / 安全本地产物" in handoff_md
    assert "No files copied / 未复制文件" in handoff_md
    assert "No archive created / 未创建压缩包" in handoff_md
    assert "No upload attempted / 未尝试上传" in handoff_md
    assert "No email sent / 未发送邮件" in handoff_md
    assert "public_safe=true" in handoff_md
    assert "dev_only=true" in handoff_md
    assert "not_authoritative=true" in handoff_md
    assert "raw_provider_body_persisted=false" in handoff_md
    handoff_html = (tmp_path / OBSERVER_HANDOFF_SUMMARY_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in handoff_html
    assert "Observer Handoff Summary / 观战交接摘要" in handoff_html
    assert "<script" not in handoff_html.casefold()
    readme_md = (tmp_path / OBSERVER_RUN_README_SMOKE_MD_NAME).read_text(
        encoding="utf-8"
    )
    assert "Observer run README smoke" in readme_md
    assert "观战运行说明 smoke" in readme_md
    assert "Observer Run README / 观战运行说明" in readme_md
    assert "What this is / 这是什么" in readme_md
    assert "Open first / 优先打开" in readme_md
    assert "How to navigate / 如何浏览" in readme_md
    assert "Artifact guide / 产物说明" in readme_md
    assert "Safety notes / 安全说明" in readme_md
    assert "Observer Start Here / 观战入口页" in readme_md
    assert "Replay Viewer / 回放页面" in readme_md
    assert "Observer Dashboard / 观战仪表盘" in readme_md
    assert "Bundle Manifest / 运行包清单" in readme_md
    assert "Observer Handoff Summary / 观战交接摘要" in readme_md
    assert "Local only / 仅本地" in readme_md
    assert "Preview only / 仅预览" in readme_md
    assert "No command executed / 未执行命令" in readme_md
    assert "No files copied / 未复制文件" in readme_md
    assert "No archive created / 未创建压缩包" in readme_md
    assert "No upload attempted / 未尝试上传" in readme_md
    assert "No email sent / 未发送邮件" in readme_md
    assert "public_safe=true" in readme_md
    assert "dev_only=true" in readme_md
    assert "not_authoritative=true" in readme_md
    assert "raw_provider_body_persisted=false" in readme_md
    readme_html = (tmp_path / OBSERVER_RUN_README_PREVIEW_NAME).read_text(
        encoding="utf-8"
    )
    assert "<section" in readme_html
    assert "Observer Run README / 观战运行说明" in readme_html
    assert "<script" not in readme_html.casefold()
    readme_entrypoint_md = (
        tmp_path / OBSERVER_README_ENTRYPOINT_SMOKE_MD_NAME
    ).read_text(encoding="utf-8")
    assert "Observer README entrypoint smoke" in readme_entrypoint_md
    assert "观战 README 入口 smoke" in readme_entrypoint_md
    assert "观战运行说明入口产物 smoke" in readme_entrypoint_md
    assert "Observer Run README / 观战运行说明" in readme_entrypoint_md
    assert "README HTML / README HTML" in readme_entrypoint_md
    assert "README Markdown / README Markdown" in readme_entrypoint_md
    assert "Guide Artifact / 说明产物" in readme_entrypoint_md
    assert "Observer Guide / 观战说明" in readme_entrypoint_md
    assert "Start Here / 从这里开始" in readme_entrypoint_md
    assert "Start Here Page / 入口页" in readme_entrypoint_md
    assert "Recommended Viewer / 推荐回放页面" in readme_entrypoint_md
    assert "Replay / Observer Viewer" in readme_entrypoint_md
    assert "Replay Viewer / 回放页面" in readme_entrypoint_md
    assert "Safe Local Artifact / 安全本地产物" in readme_entrypoint_md
    assert "entrypoint_artifact_id=start_here_html" in readme_entrypoint_md
    assert "guide_artifact_id=observer_readme_html" in readme_entrypoint_md
    assert "recommended_viewer_artifact_id=" in readme_entrypoint_md
    assert "No files copied / 未复制文件" in readme_entrypoint_md
    assert "No archive created / 未创建压缩包" in readme_entrypoint_md
    assert "No upload attempted / 未尝试上传" in readme_entrypoint_md
    assert "No email sent / 未发送邮件" in readme_entrypoint_md
    assert "files_copied=false" in readme_entrypoint_md
    assert "archive_created=false" in readme_entrypoint_md
    assert "upload_attempted=false" in readme_entrypoint_md
    assert "email_sent=false" in readme_entrypoint_md
    assert "command_executed=false" in readme_entrypoint_md
    assert "public_safe=true" in readme_entrypoint_md
    assert "dev_only=true" in readme_entrypoint_md
    assert "not_authoritative=true" in readme_entrypoint_md
    assert "raw_provider_body_persisted=false" in readme_entrypoint_md
    assert "raw_provider_body_persisted=false" in smoke_md
    assert "raw_model_output_persisted=false" in smoke_md
    assert "raw_model_output=" not in smoke_md
    assert "private_notes" not in smoke_md
    assert "secret_state_refs" not in smoke_md


def test_exe_real_run_smoke_writes_status_with_artifact_checks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import scripts.run_ai_sandbox_cyber_cricket_gui as gui

    output_dir = tmp_path / "exe-real-run"
    output_dir.mkdir()
    status_md = output_dir / "status.md"
    eval_md = output_dir / "eval.md"
    replay = output_dir / "replay.html"
    report = output_dir / "report.html"
    for path in (status_md, eval_md, replay, report):
        path.write_text("safe", encoding="utf-8")

    def fake_runner(config: CyberCricketGuiConfig) -> CyberCricketGuiStatus:
        return CyberCricketGuiStatus(
            status="finished",
            launcher_completed=True,
            gameplay_eval_completed=True,
            completed_runs=3,
            success_rate=1.0,
            stop_reason_counts={"max_rounds_reached": 3},
            overall_depth_label="good-demo-investigation",
            continuity_depth_label="continuity-supported",
            npc_memory_depth_label="npc-memory-good-demo",
            clue_graph_depth_label="clue-graph-good-demo",
            output_dir=config.output_dir,
            artifact_paths={
                "output_folder": str(output_dir),
                "launcher_status_md": str(status_md),
                "gameplay_depth_eval_md": str(eval_md),
                "replay_viewer_html": str(replay),
                "html_report": str(report),
            },
        )

    monkeypatch.setattr(gui, "run_launcher_subprocess", fake_runner)
    payload = run_exe_real_run_smoke(_config(output_dir))

    assert payload["exe_real_run_started"] is True
    assert payload["launcher_completed"] is True
    assert payload["gameplay_eval_completed"] is True
    assert payload["completed_runs"] == 3
    assert payload["success_rate"] == 1.0
    assert payload["provider_called"] is True
    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False
    assert payload["artifact_checks"]["html_report"]["exists"] is True
    assert payload["artifact_checks"]["html_report"]["safe"] is True
    assert (tmp_path / EXE_REAL_RUN_SMOKE_JSON_NAME).exists()
    assert (tmp_path / EXE_REAL_RUN_SMOKE_MD_NAME).exists()


def test_smoke_real_run_cli_tolerates_windowed_exe_without_stdout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import scripts.run_ai_sandbox_cyber_cricket_gui as gui

    monkeypatch.setattr(gui.sys, "stdout", None)
    monkeypatch.setattr(
        gui,
        "run_exe_real_run_smoke",
        lambda _: {
            "launcher_completed": True,
            "raw_provider_body_persisted": False,
            "production_db_touched": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
        },
    )

    exit_code = gui.run(
        [
            "--smoke-real-run",
            "--output-dir",
            str(tmp_path / "exe-real-run"),
            "--max-rounds",
            "3",
        ],
        stdout=None,
    )

    assert exit_code == 0


def test_source_has_no_production_service_imports() -> None:
    source = Path("scripts/run_ai_sandbox_cyber_cricket_gui.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "SessionLocal" not in import_lines
    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines
    assert "canonical" not in import_lines


def _config(tmp_path: Path, **overrides: object) -> CyberCricketGuiConfig:
    values: dict[str, object] = {
        "output_dir": tmp_path,
        "base_url": "http://127.0.0.1:11434/api/generate",
    }
    values.update(overrides)
    return CyberCricketGuiConfig(**values)
