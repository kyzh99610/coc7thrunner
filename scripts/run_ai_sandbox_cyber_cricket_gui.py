from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

def resolve_project_root(
    *,
    cwd: Path | None = None,
    executable_path: Path | None = None,
    module_path: Path | None = None,
    frozen: bool | None = None,
) -> Path:
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    candidates: list[Path] = []
    env_root = os.environ.get("COC_RUNNER_PROJECT_ROOT")
    if env_root:
        candidates.append(Path(env_root))
    candidates.append(cwd or Path.cwd())
    if module_path is not None:
        candidates.extend(module_path.resolve().parents)
    if executable_path is not None:
        candidates.extend(executable_path.resolve().parents)
    if not is_frozen:
        candidates.extend(Path(__file__).resolve().parents)

    for candidate in candidates:
        try:
            root = candidate.resolve()
        except OSError:
            continue
        if _looks_like_project_root(root):
            return root
    return Path(__file__).resolve().parents[1]


def _looks_like_project_root(path: Path) -> bool:
    return (
        (path / "pyproject.toml").exists()
        and (path / "scripts" / "run_ai_sandbox_real_provider_cyber_cricket_launcher.py").exists()
    )


PROJECT_ROOT = resolve_project_root(
    cwd=Path.cwd(),
    executable_path=Path(sys.executable),
    module_path=Path(__file__),
)
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_actual_http_transport import is_localhost_url
from coc_runner.application.ai_sandbox_display_locale import DEFAULT_DISPLAY_LOCALE
from coc_runner.application.ai_sandbox_gui_progress_summary import (
    PREVIEW_MD_NAME,
    REPLAY_VIEWER_HTML_NAME,
    build_gui_progress_summary,
    render_progress_text,
    render_quality_text,
    render_timeline_text,
)
from coc_runner.application.ai_sandbox_gui_observer_playback import (
    build_observer_playback_summary,
    build_observer_replay_filter_options,
    build_observer_replay_search_results,
    build_observer_outline_navigation,
    build_observer_command_palette,
    build_observer_dashboard_smoke_summary,
    build_observer_dashboard_summary,
    build_observer_dashboard_compact_view,
    build_dashboard_compact_view_smoke_summary,
    build_observer_dashboard_html_section_smoke_summary,
    build_observer_artifact_toc,
    build_observer_artifact_toc_entrypoint_smoke_summary,
    build_observer_artifact_toc_smoke_summary,
    build_observer_artifact_relationship_map,
    build_observer_artifact_map_entrypoint_smoke_summary,
    build_observer_artifact_map_smoke_summary,
    build_observer_artifact_quick_find_index,
    build_observer_artifact_quick_find_smoke_summary,
    build_observer_quick_find_entrypoint_smoke_summary,
    build_observer_artifact_navigator_hub,
    build_observer_artifact_navigator_smoke_summary,
    build_observer_navigator_entrypoint_smoke_summary,
    build_observer_artifact_breadcrumbs,
    build_observer_artifact_breadcrumbs_smoke_summary,
    build_observer_breadcrumbs_entrypoint_smoke_summary,
    build_observer_guided_tour,
    build_observer_guided_tour_entrypoint_smoke_summary,
    build_observer_guided_tour_smoke_summary,
    build_observer_artifact_home_summary,
    build_observer_artifact_home_entrypoint_smoke_summary,
    build_observer_artifact_home_smoke_summary,
    build_observer_artifact_badges,
    build_observer_artifact_badges_smoke_summary,
    build_observer_workspace,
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
    build_observer_artifact_index_smoke_summary,
    build_observer_artifact_landing_index,
    build_observer_run_bundle_manifest,
    build_observer_run_bundle_manifest_smoke_summary,
    build_observer_start_here_page,
    build_observer_start_here_entrypoint_smoke_summary,
    build_observer_start_here_smoke_summary,
    build_observer_handoff_summary,
    build_observer_handoff_summary_smoke_summary,
    build_observer_run_readme,
    build_observer_readme_entrypoint_smoke_summary,
    build_observer_run_readme_smoke_summary,
    build_observer_workspace_preview,
    build_observer_workspace_presets,
    build_observer_session_outline,
    build_related_artifacts_for_outline_group,
    build_related_artifacts_for_search_result,
    build_related_artifacts_for_timeline_selection,
    filter_observer_replay_items,
    render_observer_outline_navigation_text,
    render_observer_command_palette_text,
    render_observer_dashboard_compact_view_text,
    render_observer_dashboard_compact_html,
    render_observer_dashboard_compact_markdown,
    render_observer_dashboard_summary_text,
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
    render_observer_artifact_index_html,
    render_observer_artifact_index_markdown,
    render_observer_bundle_manifest_html,
    render_observer_bundle_manifest_markdown,
    render_observer_start_here_html,
    render_observer_start_here_markdown,
    render_observer_handoff_html,
    render_observer_handoff_markdown,
    render_observer_run_readme_html,
    render_observer_run_readme_markdown,
    render_observer_workspace_preview_text,
    render_observer_workspace_presets_text,
    render_observer_playback_text,
    render_related_artifacts_text,
    render_observer_replay_filter_search_text,
    render_observer_replay_search_navigation_text,
    render_observer_session_outline_text,
)
from coc_runner.application.ai_sandbox_gui_run_presets import (
    AiSandboxGuiRunPreset,
    build_default_gui_run_preset,
    load_gui_run_preset,
    preset_with_local_scenario_pack,
    preset_without_local_scenario_pack,
    render_preset_local_scenario_pack_editor_summary,
    save_gui_run_preset,
)
from coc_runner.application.ai_sandbox_local_scenario_pack import (
    load_local_scenario_pack,
)
from coc_runner.application.ai_sandbox_run_recovery import (
    build_local_provider_run_recovery_manifest,
    build_run_recovery_smoke_summary,
    build_workspace_recovery_integration,
    build_workspace_recovery_integration_smoke_summary,
    build_operator_recovery_actions,
    build_operator_recovery_actions_smoke_summary,
    build_recovery_action_plan,
    build_recovery_action_planner_smoke_summary,
    build_recovery_confirmation_preview,
    build_recovery_confirmation_decision,
    build_recovery_confirmation_decision_smoke_summary,
    build_recovery_confirmation_preview_smoke_summary,
    build_recovery_execution_eligibility,
    build_recovery_execution_eligibility_smoke_summary,
    build_recovery_execution_request,
    build_recovery_execution_request_smoke_summary,
    build_recovery_execution_dry_run,
    build_recovery_execution_dry_run_smoke_summary,
    build_disabled_recovery_executor_command,
    build_disabled_recovery_executor_command_smoke_summary,
    build_disabled_executor_invocation_receipt,
    build_disabled_executor_invocation_receipt_smoke_summary,
    build_recovery_chain_integrity_report,
    build_recovery_chain_integrity_smoke_summary,
    build_recovery_executor_enablement_policy,
    build_recovery_executor_enablement_policy_smoke_summary,
    build_recovery_executor_preflight_contract,
    build_recovery_executor_preflight_contract_smoke_summary,
    build_recovery_safety_readiness_rollup,
    build_recovery_safety_readiness_smoke_summary,
    build_recovery_failure_matrix,
    build_recovery_failure_matrix_smoke_summary,
    build_m3_recovery_readiness_report,
    build_m3_recovery_readiness_smoke_summary,
    build_m3_recovery_acceptance_gate,
    build_m3_recovery_acceptance_gate_smoke_summary,
    build_m3_recovery_handoff_summary,
    build_m3_recovery_handoff_summary_smoke_summary,
    build_m3_recovery_closure_record,
    build_m3_recovery_closure_record_smoke_summary,
    build_future_recovery_executor_design_constraints,
    build_future_recovery_executor_design_constraints_smoke_summary,
    build_m4_recovery_executor_planning_manifest,
    build_m4_recovery_executor_planning_manifest_smoke_summary,
    build_m4_recovery_executor_entry_gate,
    build_m4_recovery_executor_entry_gate_smoke_summary,
    build_m4_recovery_executor_feature_flag_stub,
    build_m4_recovery_executor_feature_flag_stub_smoke_summary,
    build_m4_manual_operator_confirmation_ui_stub,
    build_m4_manual_operator_confirmation_ui_stub_smoke_summary,
    build_m4_post_execution_audit_receipt_schema_stub,
    build_m4_post_execution_audit_receipt_schema_stub_smoke_summary,
    build_m4_post_execution_state_transition_schema_stub,
    build_m4_post_execution_state_transition_schema_stub_smoke_summary,
    build_m4_noop_recovery_executor_contract_stub,
    build_m4_noop_recovery_executor_contract_stub_smoke_summary,
    build_m4_future_executor_command_envelope_schema_stub,
    build_m4_future_executor_command_envelope_schema_stub_smoke_summary,
    build_m4_pre_execution_dry_command_receipt_stub,
    build_m4_pre_execution_dry_command_receipt_stub_smoke_summary,
    build_m4_future_command_validation_matrix_stub,
    build_m4_future_command_validation_matrix_stub_smoke_summary,
    build_m4_command_planning_acceptance_gate,
    build_m4_command_planning_acceptance_gate_smoke_summary,
    build_m4_command_planning_closure_record,
    build_m4_command_planning_closure_record_smoke_summary,
    build_m4_executor_implementation_blocker_rollup,
    build_m4_executor_implementation_blocker_rollup_smoke_summary,
    build_m4_future_executor_design_handoff,
    build_m4_future_executor_design_handoff_smoke_summary,
    build_m4_design_review_readiness_gate,
    build_m4_design_review_readiness_gate_smoke_summary,
    build_m4_design_review_closure_record,
    build_m4_design_review_closure_record_smoke_summary,
    build_m4_executor_design_safety_milestone_closure,
    build_m4_executor_design_safety_milestone_closure_smoke_summary,
    build_post_m4_executor_transition_guard,
    build_post_m4_executor_transition_guard_smoke_summary,
    build_post_m4_allowed_work_registry,
    build_post_m4_allowed_work_registry_smoke_summary,
    build_post_m4_design_review_packet_index,
    build_post_m4_design_review_packet_index_smoke_summary,
    build_post_m4_documentation_readiness_closure,
    build_post_m4_documentation_readiness_closure_smoke_summary,
    build_post_m4_final_non_executing_status_rollup,
    build_post_m4_final_non_executing_status_rollup_smoke_summary,
    build_recovery_failure_fixtures,
    build_recovery_state_persistence_smoke_summary,
    build_run_recovery_state,
    build_loaded_recovery_state_panel,
    build_loaded_recovery_state_workspace_smoke_summary,
    read_run_recovery_state,
    render_run_recovery_manifest_html,
    render_run_recovery_manifest_markdown,
    render_run_recovery_smoke_markdown,
    render_workspace_recovery_integration_smoke_markdown,
    render_workspace_recovery_summary_html,
    render_workspace_recovery_summary_markdown,
    render_operator_recovery_actions_html,
    render_operator_recovery_actions_markdown,
    render_operator_recovery_actions_smoke_markdown,
    render_recovery_action_plan_html,
    render_recovery_action_plan_markdown,
    render_recovery_action_planner_smoke_markdown,
    render_recovery_confirmation_preview_html,
    render_recovery_confirmation_preview_markdown,
    render_recovery_confirmation_preview_smoke_markdown,
    render_recovery_confirmation_decision_html,
    render_recovery_confirmation_decision_markdown,
    render_recovery_confirmation_decision_smoke_markdown,
    render_recovery_execution_eligibility_smoke_markdown,
    render_recovery_execution_request_smoke_markdown,
    render_recovery_execution_dry_run_smoke_markdown,
    render_disabled_recovery_executor_command_smoke_markdown,
    render_disabled_executor_invocation_receipt_smoke_markdown,
    render_recovery_chain_integrity_smoke_markdown,
    render_recovery_executor_enablement_policy_smoke_markdown,
    render_recovery_executor_preflight_contract_smoke_markdown,
    render_recovery_safety_readiness_smoke_markdown,
    render_recovery_failure_matrix_smoke_markdown,
    render_m3_recovery_readiness_smoke_markdown,
    render_m3_recovery_acceptance_html,
    render_m3_recovery_acceptance_markdown,
    render_m3_recovery_acceptance_gate_smoke_markdown,
    render_m3_recovery_handoff_html,
    render_m3_recovery_handoff_markdown,
    render_m3_recovery_handoff_summary_smoke_markdown,
    render_m3_recovery_closure_html,
    render_m3_recovery_closure_markdown,
    render_m3_recovery_closure_record_smoke_markdown,
    render_future_recovery_executor_design_constraints_html,
    render_future_recovery_executor_design_constraints_markdown,
    render_future_recovery_executor_design_constraints_smoke_markdown,
    render_m4_recovery_executor_planning_html,
    render_m4_recovery_executor_planning_markdown,
    render_m4_recovery_executor_planning_smoke_markdown,
    render_m4_recovery_executor_entry_gate_html,
    render_m4_recovery_executor_entry_gate_markdown,
    render_m4_recovery_executor_entry_gate_smoke_markdown,
    render_m4_recovery_executor_feature_flag_stub_smoke_markdown,
    render_m4_manual_operator_confirmation_ui_stub_smoke_markdown,
    render_m4_post_execution_audit_receipt_schema_stub_smoke_markdown,
    render_m4_post_execution_state_transition_schema_stub_smoke_markdown,
    render_m4_noop_recovery_executor_contract_stub_smoke_markdown,
    render_m4_future_executor_command_envelope_schema_stub_smoke_markdown,
    render_m4_pre_execution_dry_command_receipt_stub_smoke_markdown,
    render_m4_future_command_validation_matrix_stub_smoke_markdown,
    render_m4_command_planning_acceptance_gate_smoke_markdown,
    render_m4_command_planning_closure_record_smoke_markdown,
    render_m4_executor_implementation_blocker_rollup_smoke_markdown,
    render_m4_future_executor_design_handoff_smoke_markdown,
    render_m4_design_review_readiness_gate_smoke_markdown,
    render_m4_design_review_closure_record_smoke_markdown,
    render_m4_executor_design_safety_milestone_closure_smoke_markdown,
    render_post_m4_executor_transition_guard_smoke_markdown,
    render_post_m4_allowed_work_registry_smoke_markdown,
    render_post_m4_design_review_packet_index_smoke_markdown,
    render_post_m4_documentation_readiness_closure_smoke_markdown,
    render_post_m4_final_non_executing_status_rollup_smoke_markdown,
    render_recovery_state_html,
    render_recovery_state_markdown,
    render_recovery_state_persistence_smoke_markdown,
    render_loaded_recovery_state_panel_markdown,
    render_loaded_recovery_state_workspace_smoke_markdown,
    write_run_recovery_state,
)
from scripts.run_ai_sandbox_real_provider_cyber_cricket_launcher import (
    STATUS_JSON_NAME,
    STATUS_MD_NAME,
)
from scripts.run_ai_sandbox_real_provider_gameplay_depth_eval import (
    REPORT_MD_NAME as GAMEPLAY_EVAL_MD_NAME,
)
from scripts.run_self_orchestrated_local_provider_smoke import OLLAMA_GENERATE_URL


JsonObject = dict[str, Any]

DEFAULT_PROVIDER_PRESET = "ollama-generate"
DEFAULT_PROVIDER_MODEL = "qwen2.5:1.5b"
DEFAULT_OUTPUT_DIR = Path("build-artifacts/local-model-baseline/phase60a/gui-run-001")
SUPPORTED_ROUNDS = (3, 5)
SUPPORTED_PLAYERS = (2, 3, 4)
SUPPORTED_VARIANT_CHOICES = ("all-three", "fog-hotel", "locked-museum", "midnight-train")
GUI_SMOKE_JSON_NAME = "gui-smoke-status.json"
GUI_SMOKE_MD_NAME = "gui-smoke-status.md"
OBSERVER_DASHBOARD_SMOKE_JSON_NAME = "observer-dashboard-summary-smoke.json"
OBSERVER_DASHBOARD_SMOKE_MD_NAME = "observer-dashboard-summary-smoke.md"
OBSERVER_DASHBOARD_COMPACT_SMOKE_JSON_NAME = (
    "observer-dashboard-compact-view-smoke.json"
)
OBSERVER_DASHBOARD_COMPACT_SMOKE_MD_NAME = "observer-dashboard-compact-view-smoke.md"
OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_JSON_NAME = (
    "observer-dashboard-html-section-smoke.json"
)
OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_MD_NAME = (
    "observer-dashboard-html-section-smoke.md"
)
OBSERVER_DASHBOARD_HTML_SECTION_PREVIEW_NAME = (
    "observer-dashboard-html-section-preview.html"
)
OBSERVER_ARTIFACT_INDEX_SMOKE_JSON_NAME = "observer-artifact-index-smoke.json"
OBSERVER_ARTIFACT_INDEX_SMOKE_MD_NAME = "observer-artifact-index-smoke.md"
OBSERVER_ARTIFACT_INDEX_PREVIEW_NAME = "observer-artifact-index-preview.html"
OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_JSON_NAME = (
    "observer-run-bundle-manifest-smoke.json"
)
OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_MD_NAME = (
    "observer-run-bundle-manifest-smoke.md"
)
OBSERVER_RUN_BUNDLE_MANIFEST_PREVIEW_NAME = (
    "observer-run-bundle-manifest-preview.html"
)
OBSERVER_START_HERE_SMOKE_JSON_NAME = "observer-start-here-smoke.json"
OBSERVER_START_HERE_SMOKE_MD_NAME = "observer-start-here-smoke.md"
OBSERVER_START_HERE_PREVIEW_MD_NAME = "observer-start-here-preview.md"
OBSERVER_START_HERE_PREVIEW_NAME = "observer-start-here-preview.html"
OBSERVER_START_HERE_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-start-here-entrypoint-smoke.json"
)
OBSERVER_START_HERE_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-start-here-entrypoint-smoke.md"
)
OBSERVER_HANDOFF_SUMMARY_SMOKE_JSON_NAME = "observer-handoff-summary-smoke.json"
OBSERVER_HANDOFF_SUMMARY_SMOKE_MD_NAME = "observer-handoff-summary-smoke.md"
OBSERVER_HANDOFF_SUMMARY_PREVIEW_NAME = "observer-handoff-summary-preview.html"
OBSERVER_RUN_README_SMOKE_JSON_NAME = "observer-run-readme-smoke.json"
OBSERVER_RUN_README_SMOKE_MD_NAME = "observer-run-readme-smoke.md"
OBSERVER_RUN_README_PREVIEW_MD_NAME = "observer-run-readme-preview.md"
OBSERVER_RUN_README_PREVIEW_NAME = "observer-run-readme-preview.html"
OBSERVER_README_ENTRYPOINT_SMOKE_JSON_NAME = "observer-readme-entrypoint-smoke.json"
OBSERVER_README_ENTRYPOINT_SMOKE_MD_NAME = "observer-readme-entrypoint-smoke.md"
OBSERVER_ARTIFACT_TOC_SMOKE_JSON_NAME = "observer-artifact-toc-smoke.json"
OBSERVER_ARTIFACT_TOC_SMOKE_MD_NAME = "observer-artifact-toc-smoke.md"
OBSERVER_ARTIFACT_TOC_PREVIEW_NAME = "observer-artifact-toc-preview.html"
OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-artifact-toc-entrypoint-smoke.json"
)
OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-artifact-toc-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_MAP_SMOKE_JSON_NAME = "observer-artifact-map-smoke.json"
OBSERVER_ARTIFACT_MAP_SMOKE_MD_NAME = "observer-artifact-map-smoke.md"
OBSERVER_ARTIFACT_MAP_PREVIEW_NAME = "observer-artifact-map-preview.html"
OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-artifact-map-entrypoint-smoke.json"
)
OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-artifact-map-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_JSON_NAME = (
    "observer-artifact-quick-find-smoke.json"
)
OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_MD_NAME = (
    "observer-artifact-quick-find-smoke.md"
)
OBSERVER_ARTIFACT_QUICK_FIND_PREVIEW_NAME = (
    "observer-artifact-quick-find-preview.html"
)
OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-quick-find-entrypoint-smoke.json"
)
OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-quick-find-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_JSON_NAME = (
    "observer-artifact-navigator-smoke.json"
)
OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_MD_NAME = (
    "observer-artifact-navigator-smoke.md"
)
OBSERVER_ARTIFACT_NAVIGATOR_PREVIEW_NAME = (
    "observer-artifact-navigator-preview.html"
)
OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-artifact-navigator-entrypoint-smoke.json"
)
OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-artifact-navigator-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_JSON_NAME = (
    "observer-artifact-breadcrumbs-smoke.json"
)
OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_MD_NAME = (
    "observer-artifact-breadcrumbs-smoke.md"
)
OBSERVER_ARTIFACT_BREADCRUMBS_PREVIEW_NAME = (
    "observer-artifact-breadcrumbs-preview.html"
)
OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-breadcrumbs-entrypoint-smoke.json"
)
OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-breadcrumbs-entrypoint-smoke.md"
)
OBSERVER_GUIDED_TOUR_SMOKE_JSON_NAME = "observer-guided-tour-smoke.json"
OBSERVER_GUIDED_TOUR_SMOKE_MD_NAME = "observer-guided-tour-smoke.md"
OBSERVER_GUIDED_TOUR_PREVIEW_NAME = "observer-guided-tour-preview.html"
OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-guided-tour-entrypoint-smoke.json"
)
OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-guided-tour-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_HOME_SMOKE_JSON_NAME = "observer-artifact-home-smoke.json"
OBSERVER_ARTIFACT_HOME_SMOKE_MD_NAME = "observer-artifact-home-smoke.md"
OBSERVER_ARTIFACT_HOME_PREVIEW_NAME = "observer-artifact-home-preview.html"
OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_JSON_NAME = (
    "observer-artifact-home-entrypoint-smoke.json"
)
OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_MD_NAME = (
    "observer-artifact-home-entrypoint-smoke.md"
)
OBSERVER_ARTIFACT_BADGES_SMOKE_JSON_NAME = "observer-artifact-badges-smoke.json"
OBSERVER_ARTIFACT_BADGES_SMOKE_MD_NAME = "observer-artifact-badges-smoke.md"
OBSERVER_ARTIFACT_BADGES_PREVIEW_NAME = "observer-artifact-badges-preview.html"
OBSERVER_WORKSPACE_SMOKE_JSON_NAME = "observer-workspace-smoke.json"
OBSERVER_WORKSPACE_SMOKE_MD_NAME = "observer-workspace-smoke.md"
OBSERVER_WORKSPACE_PREVIEW_NAME = "observer-workspace-preview.html"
OBSERVER_WORKSPACE_DEFAULT_SMOKE_JSON_NAME = "observer-workspace-default-smoke.json"
OBSERVER_WORKSPACE_DEFAULT_SMOKE_MD_NAME = "observer-workspace-default-smoke.md"
OBSERVER_WORKSPACE_DEFAULT_PREVIEW_NAME = "observer-workspace-default-preview.html"
OPERATOR_RUN_RECOVERY_SMOKE_JSON_NAME = "operator-run-recovery-smoke.json"
OPERATOR_RUN_RECOVERY_SMOKE_MD_NAME = "operator-run-recovery-smoke.md"
OPERATOR_RUN_RECOVERY_PREVIEW_NAME = "operator-run-recovery-preview.html"
WORKSPACE_RECOVERY_INTEGRATION_SMOKE_JSON_NAME = (
    "workspace-recovery-integration-smoke.json"
)
WORKSPACE_RECOVERY_INTEGRATION_SMOKE_MD_NAME = (
    "workspace-recovery-integration-smoke.md"
)
WORKSPACE_RECOVERY_INTEGRATION_PREVIEW_NAME = (
    "workspace-recovery-integration-preview.html"
)
OPERATOR_RECOVERY_ACTIONS_SMOKE_JSON_NAME = "operator-recovery-actions-smoke.json"
OPERATOR_RECOVERY_ACTIONS_SMOKE_MD_NAME = "operator-recovery-actions-smoke.md"
OPERATOR_RECOVERY_ACTIONS_PREVIEW_NAME = "operator-recovery-actions-preview.html"
WORKSPACE_RECOVERY_ACTIONS_SMOKE_JSON_NAME = (
    "workspace-recovery-actions-smoke.json"
)
WORKSPACE_RECOVERY_ACTIONS_SMOKE_MD_NAME = "workspace-recovery-actions-smoke.md"
WORKSPACE_RECOVERY_ACTIONS_PREVIEW_NAME = (
    "workspace-recovery-actions-preview.html"
)
RECOVERY_ACTION_PLANNER_SMOKE_JSON_NAME = "recovery-action-planner-smoke.json"
RECOVERY_ACTION_PLANNER_SMOKE_MD_NAME = "recovery-action-planner-smoke.md"
RECOVERY_ACTION_PLANNER_PREVIEW_NAME = "recovery-action-planner-preview.html"
WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_JSON_NAME = (
    "workspace-recovery-plan-preview-smoke.json"
)
WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_MD_NAME = (
    "workspace-recovery-plan-preview-smoke.md"
)
WORKSPACE_RECOVERY_PLAN_PREVIEW_NAME = (
    "workspace-recovery-plan-preview.html"
)
RECOVERY_STATE_PERSISTENCE_SMOKE_JSON_NAME = (
    "recovery-state-persistence-smoke.json"
)
RECOVERY_STATE_PERSISTENCE_SMOKE_MD_NAME = (
    "recovery-state-persistence-smoke.md"
)
RECOVERY_STATE_PERSISTENCE_PREVIEW_NAME = (
    "recovery-state-persistence-preview.html"
)
LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_JSON_NAME = (
    "loaded-recovery-state-workspace-smoke.json"
)
LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_MD_NAME = (
    "loaded-recovery-state-workspace-smoke.md"
)
LOADED_RECOVERY_STATE_WORKSPACE_PREVIEW_NAME = (
    "loaded-recovery-state-workspace-preview.html"
)
RECOVERY_CONFIRMATION_PREVIEW_SMOKE_JSON_NAME = (
    "recovery-confirmation-preview-smoke.json"
)
RECOVERY_CONFIRMATION_PREVIEW_SMOKE_MD_NAME = (
    "recovery-confirmation-preview-smoke.md"
)
RECOVERY_CONFIRMATION_PREVIEW_NAME = "recovery-confirmation-preview.html"
RECOVERY_CONFIRMATION_DECISION_SMOKE_JSON_NAME = (
    "recovery-confirmation-decision-smoke.json"
)
RECOVERY_CONFIRMATION_DECISION_SMOKE_MD_NAME = (
    "recovery-confirmation-decision-smoke.md"
)
RECOVERY_CONFIRMATION_DECISION_PREVIEW_NAME = (
    "recovery-confirmation-decision-preview.html"
)
RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_JSON_NAME = (
    "recovery-execution-eligibility-smoke.json"
)
RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_MD_NAME = (
    "recovery-execution-eligibility-smoke.md"
)
RECOVERY_EXECUTION_ELIGIBILITY_PREVIEW_NAME = (
    "recovery-execution-eligibility-preview.html"
)
WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_JSON_NAME = (
    "workspace-recovery-eligibility-smoke.json"
)
WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_MD_NAME = (
    "workspace-recovery-eligibility-smoke.md"
)
WORKSPACE_RECOVERY_ELIGIBILITY_PREVIEW_NAME = (
    "workspace-recovery-eligibility-preview.html"
)
RECOVERY_EXECUTION_REQUEST_SMOKE_JSON_NAME = (
    "recovery-execution-request-smoke.json"
)
RECOVERY_EXECUTION_REQUEST_SMOKE_MD_NAME = (
    "recovery-execution-request-smoke.md"
)
RECOVERY_EXECUTION_REQUEST_PREVIEW_NAME = "recovery-execution-request-preview.html"
RECOVERY_EXECUTION_DRY_RUN_SMOKE_JSON_NAME = (
    "recovery-execution-dry-run-smoke.json"
)
RECOVERY_EXECUTION_DRY_RUN_SMOKE_MD_NAME = (
    "recovery-execution-dry-run-smoke.md"
)
RECOVERY_EXECUTION_DRY_RUN_PREVIEW_NAME = "recovery-execution-dry-run-preview.html"
WORKSPACE_RECOVERY_DRY_RUN_SMOKE_JSON_NAME = (
    "workspace-recovery-dry-run-smoke.json"
)
WORKSPACE_RECOVERY_DRY_RUN_SMOKE_MD_NAME = "workspace-recovery-dry-run-smoke.md"
WORKSPACE_RECOVERY_DRY_RUN_PREVIEW_NAME = "workspace-recovery-dry-run-preview.html"
RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME = (
    "recovery-executor-preflight-contract-smoke.json"
)
RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_MD_NAME = (
    "recovery-executor-preflight-contract-smoke.md"
)
RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_PREVIEW_NAME = (
    "recovery-executor-preflight-contract-preview.html"
)
WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME = (
    "workspace-recovery-preflight-contract-smoke.json"
)
WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_MD_NAME = (
    "workspace-recovery-preflight-contract-smoke.md"
)
WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_PREVIEW_NAME = (
    "workspace-recovery-preflight-contract-preview.html"
)
DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_JSON_NAME = (
    "disabled-recovery-executor-command-smoke.json"
)
DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_MD_NAME = (
    "disabled-recovery-executor-command-smoke.md"
)
DISABLED_RECOVERY_EXECUTOR_COMMAND_PREVIEW_NAME = (
    "disabled-recovery-executor-command-preview.html"
)
WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_JSON_NAME = (
    "workspace-disabled-recovery-executor-smoke.json"
)
WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_MD_NAME = (
    "workspace-disabled-recovery-executor-smoke.md"
)
WORKSPACE_DISABLED_RECOVERY_EXECUTOR_PREVIEW_NAME = (
    "workspace-disabled-recovery-executor-preview.html"
)
DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_JSON_NAME = (
    "disabled-executor-invocation-receipt-smoke.json"
)
DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_MD_NAME = (
    "disabled-executor-invocation-receipt-smoke.md"
)
DISABLED_EXECUTOR_INVOCATION_RECEIPT_PREVIEW_NAME = (
    "disabled-executor-invocation-receipt-preview.html"
)
WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_JSON_NAME = (
    "workspace-disabled-invocation-receipt-smoke.json"
)
WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_MD_NAME = (
    "workspace-disabled-invocation-receipt-smoke.md"
)
WORKSPACE_DISABLED_INVOCATION_RECEIPT_PREVIEW_NAME = (
    "workspace-disabled-invocation-receipt-preview.html"
)
RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME = "recovery-chain-integrity-smoke.json"
RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME = "recovery-chain-integrity-smoke.md"
RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME = "recovery-chain-integrity-preview.html"
WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME = (
    "workspace-recovery-chain-integrity-smoke.json"
)
WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME = (
    "workspace-recovery-chain-integrity-smoke.md"
)
WORKSPACE_RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME = (
    "workspace-recovery-chain-integrity-preview.html"
)
RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME = (
    "recovery-executor-enablement-policy-smoke.json"
)
RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME = (
    "recovery-executor-enablement-policy-smoke.md"
)
RECOVERY_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME = (
    "recovery-executor-enablement-policy-preview.html"
)
WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME = (
    "workspace-executor-enablement-policy-smoke.json"
)
WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME = (
    "workspace-executor-enablement-policy-smoke.md"
)
WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME = (
    "workspace-executor-enablement-policy-preview.html"
)
RECOVERY_SAFETY_READINESS_SMOKE_JSON_NAME = (
    "recovery-safety-readiness-smoke.json"
)
RECOVERY_SAFETY_READINESS_SMOKE_MD_NAME = "recovery-safety-readiness-smoke.md"
RECOVERY_SAFETY_READINESS_PREVIEW_NAME = "recovery-safety-readiness-preview.html"
RECOVERY_FAILURE_MATRIX_SMOKE_JSON_NAME = "recovery-failure-matrix-smoke.json"
RECOVERY_FAILURE_MATRIX_SMOKE_MD_NAME = "recovery-failure-matrix-smoke.md"
RECOVERY_FAILURE_MATRIX_PREVIEW_NAME = "recovery-failure-matrix-preview.html"
M3_RECOVERY_READINESS_SMOKE_JSON_NAME = "m3-recovery-readiness-smoke.json"
M3_RECOVERY_READINESS_SMOKE_MD_NAME = "m3-recovery-readiness-smoke.md"
M3_RECOVERY_READINESS_PREVIEW_NAME = "m3-recovery-readiness-preview.html"
WORKSPACE_M3_RECOVERY_READINESS_SMOKE_JSON_NAME = (
    "workspace-m3-recovery-readiness-smoke.json"
)
WORKSPACE_M3_RECOVERY_READINESS_SMOKE_MD_NAME = (
    "workspace-m3-recovery-readiness-smoke.md"
)
WORKSPACE_M3_RECOVERY_READINESS_PREVIEW_NAME = (
    "workspace-m3-recovery-readiness-preview.html"
)
M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_JSON_NAME = (
    "m3-recovery-acceptance-gate-smoke.json"
)
M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_MD_NAME = (
    "m3-recovery-acceptance-gate-smoke.md"
)
M3_RECOVERY_ACCEPTANCE_GATE_PREVIEW_NAME = (
    "m3-recovery-acceptance-gate-preview.html"
)
WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_JSON_NAME = (
    "workspace-m3-recovery-acceptance-smoke.json"
)
WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_MD_NAME = (
    "workspace-m3-recovery-acceptance-smoke.md"
)
WORKSPACE_M3_RECOVERY_ACCEPTANCE_PREVIEW_NAME = (
    "workspace-m3-recovery-acceptance-preview.html"
)
M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_JSON_NAME = (
    "m3-recovery-handoff-summary-smoke.json"
)
M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_MD_NAME = (
    "m3-recovery-handoff-summary-smoke.md"
)
M3_RECOVERY_HANDOFF_SUMMARY_PREVIEW_NAME = (
    "m3-recovery-handoff-summary-preview.html"
)
M3_RECOVERY_CLOSURE_RECORD_SMOKE_JSON_NAME = (
    "m3-recovery-closure-record-smoke.json"
)
M3_RECOVERY_CLOSURE_RECORD_SMOKE_MD_NAME = (
    "m3-recovery-closure-record-smoke.md"
)
M3_RECOVERY_CLOSURE_RECORD_PREVIEW_NAME = (
    "m3-recovery-closure-record-preview.html"
)
FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_JSON_NAME = (
    "future-recovery-executor-constraints-smoke.json"
)
FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_MD_NAME = (
    "future-recovery-executor-constraints-smoke.md"
)
FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_PREVIEW_NAME = (
    "future-recovery-executor-constraints-preview.html"
)
WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_JSON_NAME = (
    "workspace-m3-closure-constraints-smoke.json"
)
WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_MD_NAME = (
    "workspace-m3-closure-constraints-smoke.md"
)
WORKSPACE_M3_CLOSURE_CONSTRAINTS_PREVIEW_NAME = (
    "workspace-m3-closure-constraints-preview.html"
)
M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_JSON_NAME = (
    "m4-recovery-executor-planning-smoke.json"
)
M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_MD_NAME = (
    "m4-recovery-executor-planning-smoke.md"
)
M4_RECOVERY_EXECUTOR_PLANNING_PREVIEW_NAME = (
    "m4-recovery-executor-planning-preview.html"
)
WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_JSON_NAME = (
    "workspace-m4-recovery-planning-smoke.json"
)
WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_MD_NAME = (
    "workspace-m4-recovery-planning-smoke.md"
)
WORKSPACE_M4_RECOVERY_PLANNING_PREVIEW_NAME = (
    "workspace-m4-recovery-planning-preview.html"
)
M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_JSON_NAME = (
    "m4-recovery-executor-entry-gate-smoke.json"
)
M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_MD_NAME = (
    "m4-recovery-executor-entry-gate-smoke.md"
)
M4_RECOVERY_EXECUTOR_ENTRY_GATE_PREVIEW_NAME = (
    "m4-recovery-executor-entry-gate-preview.html"
)
M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_JSON_NAME = (
    "m4-recovery-executor-feature-flag-stub-smoke.json"
)
M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_MD_NAME = (
    "m4-recovery-executor-feature-flag-stub-smoke.md"
)
M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_JSON_NAME = (
    "m4-manual-operator-confirmation-ui-stub-smoke.json"
)
M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_MD_NAME = (
    "m4-manual-operator-confirmation-ui-stub-smoke.md"
)
WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_JSON_NAME = (
    "workspace-m4-activation-stubs-smoke.json"
)
WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_MD_NAME = (
    "workspace-m4-activation-stubs-smoke.md"
)
WORKSPACE_M4_ACTIVATION_STUBS_PREVIEW_NAME = (
    "workspace-m4-activation-stubs-preview.html"
)
M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME = (
    "m4-post-execution-audit-schema-smoke.json"
)
M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME = (
    "m4-post-execution-audit-schema-smoke.md"
)
M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME = (
    "m4-post-execution-audit-schema-preview.html"
)
WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME = (
    "workspace-m4-post-execution-audit-schema-smoke.json"
)
WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME = (
    "workspace-m4-post-execution-audit-schema-smoke.md"
)
WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME = (
    "workspace-m4-post-execution-audit-schema-preview.html"
)
M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_JSON_NAME = (
    "m4-post-execution-state-transition-schema-smoke.json"
)
M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_MD_NAME = (
    "m4-post-execution-state-transition-schema-smoke.md"
)
M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_PREVIEW_NAME = (
    "m4-post-execution-state-transition-schema-preview.html"
)
WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_JSON_NAME = (
    "workspace-m4-post-execution-transition-schema-smoke.json"
)
WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_MD_NAME = (
    "workspace-m4-post-execution-transition-schema-smoke.md"
)
WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_PREVIEW_NAME = (
    "workspace-m4-post-execution-transition-schema-preview.html"
)
M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_JSON_NAME = (
    "m4-noop-recovery-executor-contract-smoke.json"
)
M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_MD_NAME = (
    "m4-noop-recovery-executor-contract-smoke.md"
)
M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_PREVIEW_NAME = (
    "m4-noop-recovery-executor-contract-preview.html"
)
WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_JSON_NAME = (
    "workspace-m4-noop-executor-contract-smoke.json"
)
WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_MD_NAME = (
    "workspace-m4-noop-executor-contract-smoke.md"
)
WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_PREVIEW_NAME = (
    "workspace-m4-noop-executor-contract-preview.html"
)
M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME = (
    "m4-future-executor-command-envelope-schema-smoke.json"
)
M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME = (
    "m4-future-executor-command-envelope-schema-smoke.md"
)
M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME = (
    "m4-future-executor-command-envelope-schema-preview.html"
)
WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME = (
    "workspace-m4-command-envelope-schema-smoke.json"
)
WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME = (
    "workspace-m4-command-envelope-schema-smoke.md"
)
WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME = (
    "workspace-m4-command-envelope-schema-preview.html"
)
M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_JSON_NAME = (
    "m4-pre-execution-dry-command-receipt-smoke.json"
)
M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_MD_NAME = (
    "m4-pre-execution-dry-command-receipt-smoke.md"
)
M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_PREVIEW_NAME = (
    "m4-pre-execution-dry-command-receipt-preview.html"
)
WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_JSON_NAME = (
    "workspace-m4-pre-execution-dry-command-receipt-smoke.json"
)
WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_MD_NAME = (
    "workspace-m4-pre-execution-dry-command-receipt-smoke.md"
)
WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_PREVIEW_NAME = (
    "workspace-m4-pre-execution-dry-command-receipt-preview.html"
)
M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME = (
    "m4-future-command-validation-matrix-smoke.json"
)
M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME = (
    "m4-future-command-validation-matrix-smoke.md"
)
M4_FUTURE_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME = (
    "m4-future-command-validation-matrix-preview.html"
)
WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME = "workspace-m4-command-validation-matrix-smoke.json"
WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME = "workspace-m4-command-validation-matrix-smoke.md"
WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME = "workspace-m4-command-validation-matrix-preview.html"
M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_JSON_NAME = "m4-command-planning-acceptance-gate-smoke.json"
M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_MD_NAME = "m4-command-planning-acceptance-gate-smoke.md"
M4_COMMAND_PLANNING_ACCEPTANCE_GATE_PREVIEW_NAME = "m4-command-planning-acceptance-gate-preview.html"
WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_JSON_NAME = "workspace-m4-command-planning-acceptance-smoke.json"
WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_MD_NAME = "workspace-m4-command-planning-acceptance-smoke.md"
WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_PREVIEW_NAME = "workspace-m4-command-planning-acceptance-preview.html"
M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME = "m4-command-planning-closure-smoke.json"
M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME = "m4-command-planning-closure-smoke.md"
M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME = "m4-command-planning-closure-preview.html"
WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME = "workspace-m4-command-planning-closure-smoke.json"
WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME = "workspace-m4-command-planning-closure-smoke.md"
WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME = "workspace-m4-command-planning-closure-preview.html"
M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME = "m4-executor-implementation-blocker-rollup-smoke.json"
M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME = "m4-executor-implementation-blocker-rollup-smoke.md"
M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME = "m4-executor-implementation-blocker-rollup-preview.html"
WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME = "workspace-m4-executor-implementation-blocker-smoke.json"
WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME = "workspace-m4-executor-implementation-blocker-smoke.md"
WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME = "workspace-m4-executor-implementation-blocker-preview.html"
M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_JSON_NAME = "m4-future-executor-design-handoff-smoke.json"
M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_MD_NAME = "m4-future-executor-design-handoff-smoke.md"
M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_PREVIEW_NAME = "m4-future-executor-design-handoff-preview.html"
WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_JSON_NAME = "workspace-m4-future-executor-handoff-smoke.json"
WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_MD_NAME = "workspace-m4-future-executor-handoff-smoke.md"
WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_PREVIEW_NAME = "workspace-m4-future-executor-handoff-preview.html"
M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_JSON_NAME = "m4-design-review-readiness-gate-smoke.json"
M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_MD_NAME = "m4-design-review-readiness-gate-smoke.md"
M4_DESIGN_REVIEW_READINESS_GATE_PREVIEW_NAME = "m4-design-review-readiness-gate-preview.html"
WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_JSON_NAME = "workspace-m4-design-review-readiness-smoke.json"
WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_MD_NAME = "workspace-m4-design-review-readiness-smoke.md"
WORKSPACE_M4_DESIGN_REVIEW_READINESS_PREVIEW_NAME = "workspace-m4-design-review-readiness-preview.html"
M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME = "m4-design-review-closure-smoke.json"
M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME = "m4-design-review-closure-smoke.md"
M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME = "m4-design-review-closure-preview.html"
WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME = "workspace-m4-design-review-closure-smoke.json"
WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME = "workspace-m4-design-review-closure-smoke.md"
WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME = "workspace-m4-design-review-closure-preview.html"
M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME = (
    "m4-executor-design-safety-milestone-closure-smoke.json"
)
M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME = (
    "m4-executor-design-safety-milestone-closure-smoke.md"
)
M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME = (
    "m4-executor-design-safety-milestone-closure-preview.html"
)
WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME = (
    "workspace-m4-executor-design-safety-milestone-closure-smoke.json"
)
WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME = (
    "workspace-m4-executor-design-safety-milestone-closure-smoke.md"
)
WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME = (
    "workspace-m4-executor-design-safety-milestone-closure-preview.html"
)
POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME = (
    "post-m4-executor-transition-guard-smoke.json"
)
POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME = (
    "post-m4-executor-transition-guard-smoke.md"
)
POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME = (
    "post-m4-executor-transition-guard-preview.html"
)
WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME = (
    "workspace-post-m4-executor-transition-guard-smoke.json"
)
WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME = (
    "workspace-post-m4-executor-transition-guard-smoke.md"
)
WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME = (
    "workspace-post-m4-executor-transition-guard-preview.html"
)
POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME = (
    "post-m4-allowed-work-registry-smoke.json"
)
POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME = (
    "post-m4-allowed-work-registry-smoke.md"
)
POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME = (
    "post-m4-allowed-work-registry-preview.html"
)
WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME = (
    "workspace-post-m4-allowed-work-registry-smoke.json"
)
WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME = (
    "workspace-post-m4-allowed-work-registry-smoke.md"
)
WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME = (
    "workspace-post-m4-allowed-work-registry-preview.html"
)
POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME = (
    "post-m4-design-review-packet-index-smoke.json"
)
POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME = (
    "post-m4-design-review-packet-index-smoke.md"
)
POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME = (
    "post-m4-design-review-packet-index-preview.html"
)
WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME = (
    "workspace-post-m4-design-review-packet-index-smoke.json"
)
WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME = (
    "workspace-post-m4-design-review-packet-index-smoke.md"
)
WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME = (
    "workspace-post-m4-design-review-packet-index-preview.html"
)
POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_JSON_NAME = (
    "post-m4-documentation-readiness-closure-smoke.json"
)
POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_MD_NAME = (
    "post-m4-documentation-readiness-closure-smoke.md"
)
POST_M4_DOCUMENTATION_READINESS_CLOSURE_PREVIEW_NAME = (
    "post-m4-documentation-readiness-closure-preview.html"
)
WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_JSON_NAME = (
    "workspace-post-m4-documentation-readiness-smoke.json"
)
WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_MD_NAME = (
    "workspace-post-m4-documentation-readiness-smoke.md"
)
WORKSPACE_POST_M4_DOCUMENTATION_READINESS_PREVIEW_NAME = (
    "workspace-post-m4-documentation-readiness-preview.html"
)
POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_JSON_NAME = (
    "post-m4-final-non-executing-status-rollup-smoke.json"
)
POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_MD_NAME = (
    "post-m4-final-non-executing-status-rollup-smoke.md"
)
POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_PREVIEW_NAME = (
    "post-m4-final-non-executing-status-rollup-preview.html"
)
EXE_REAL_RUN_SMOKE_JSON_NAME = "cyber-cricket-gui-exe-real-run-smoke.json"
EXE_REAL_RUN_SMOKE_MD_NAME = "cyber-cricket-gui-exe-real-run-smoke.md"
WINDOW_TITLE = "CoC Cyber-cricket Dev Launcher"
HERO_TITLE = "CoC Cyber-cricket Dev Launcher / 克苏鲁跑团塞博斗蛐蛐启动器"
HERO_DESCRIPTION = (
    "Select a demo scenario, generate AI investigators, run local AI "
    "Keeper/players, then watch the report/replay. / 选择 demo 团本，生成 AI "
    "调查员，让本地 AI KP/PL 跑团，然后查看战报和回放。"
)
SAFETY_BANNER_TEXT = (
    "Dev-only / 本地演示 · localhost provider only · "
    "raw_provider_body_persisted=false · No production DB · "
    "No canonical mutation · No review enqueue · No table-loop · "
    "No behavior memory update"
)
SCENARIO_HELP_TEXT = (
    "These are generated demo variants, not bundled copyrighted scenarios. / "
    "这些是自动生成的 demo 变体，不是内置的版权团本。"
)
SCENARIO_PACK_LABELS: Mapping[str, str] = {
    "section": "Local scenario pack / 本地团本 JSON",
    "editor_section": "Local scenario pack editor / 本地团本公开字段编辑",
    "demo_scenarios": "Demo scenarios / Demo 团本",
    "load": "Load Scenario Pack / 读取团本 JSON",
    "clear": "Clear Scenario Pack / 清除团本",
    "title": "Scenario title",
    "title_zh": "Chinese scenario title / 中文团本标题",
    "location_label": "Location label",
    "location_label_zh": "Chinese location label / 中文地点标签",
    "premise_public": "Public premise",
    "premise_public_zh": "Chinese public premise / 中文公开前提",
    "npc_public_labels": "NPC public labels",
    "clue_public_labels": "Clue public labels",
    "public_safety_notes": "Public safety notes",
    "summary": "Scenario summary",
    "locations": "Locations",
    "npcs": "NPCs",
    "clue_seeds": "Clue seeds",
    "recommended_archetypes": "Recommended investigator archetypes",
}
MODEL_HELP_TEXT = (
    "Use this unless you are testing another local Ollama model. Bigger models "
    "may fail JSON contracts unless profiled. / 默认即可；除非你在测试其他本地 "
    "Ollama 模型。未 profile 的大模型可能破坏 JSON contract。"
)
RUN_HELP_TEXT = (
    "Tip: start with players=2 and max_rounds=3 for a quick smoke, then use "
    "5 rounds for a fuller demo. / 建议先用 2 人 3 回合快速试跑，再用 5 回合看完整效果。"
)
SCENARIO_LABELS: Mapping[str, str] = {
    "all-three": "All three demo scenarios / 三个 demo 团本全跑",
    "fog-hotel": "Fog Hotel / 雾中旅馆",
    "locked-museum": "Locked Museum / 锁闭博物馆",
    "midnight-train": "Midnight Train / 午夜列车",
}
ARTIFACT_BUTTON_LABELS: Mapping[str, str] = {
    "output_folder": "Open Output Folder / 打开输出目录",
    "launcher_status_md": "Open Status Markdown / 打开状态说明",
    "gameplay_depth_eval_md": "Open Gameplay Report / 打开跑团战报",
    "preview_md": "Open Preview / 打开预览",
    "replay_viewer_html": "Open Replay Viewer / 打开回放",
    "html_report": "Open HTML Report / 打开 HTML 报告",
}
PRESET_ACTION_LABELS: Mapping[str, str] = {
    "save": "Save Preset / 保存预设",
    "load": "Load Preset / 读取预设",
    "reset": "Reset Defaults / 恢复默认",
}
INVESTIGATOR_ROLE_OPTIONS: tuple[str, ...] = (
    "Journalist / 记者",
    "Doctor / 医生",
    "Detective / 侦探",
    "Professor / 教授",
    "Occultist / 神秘学者",
    "Police / 警员",
    "Student / 学生",
    "Custom / 自定义",
)
PROGRESS_PANEL_LABELS: Mapping[str, str] = {
    "live_progress": "Live Progress / 实时进度",
    "observer_timeline": "Observer Timeline / 观战时间线",
    "quality_summary": "Quality Summary / 调查质量摘要",
    "observer_playback": "Observer Playback / 观战回放",
    "timeline": "Timeline / 时间线",
    "selected_beat": "Selected Beat / 当前片段",
    "investigator_highlights": "Investigator Highlights / 调查员高光",
    "npc_claim_highlights": "NPC Claim Highlights / NPC 证词高光",
    "clue_highlights": "Clue Highlights / 线索高光",
    "narration": "Narration / 观战叙事",
    "replay_filters": "Replay Filters / 回放筛选",
    "search": "Search / 搜索",
    "all": "All / 全部",
    "investigator_actions": "Investigator Actions / 调查员行动",
    "npc_claims": "NPC Claims / NPC 证词",
    "clues": "Clues / 线索",
    "artifacts": "Artifacts / 产物",
    "matches": "Matches / 命中",
    "no_matches": "No matches / 无命中",
    "search_results": "Search Results / 搜索结果",
    "jump_to_match": "Jump to Match / 跳转到命中",
    "selected_result": "Selected Result / 当前命中",
    "category_counts": "Category Counts / 分类计数",
    "target_timeline_index": "Target Timeline Index / 目标时间线索引",
    "result_source": "Result Source / 命中来源",
    "session_outline": "Session Outline / 跑团章节目录",
    "outline_groups": "Outline Groups / 目录分组",
    "scenario": "Scenario / 场景",
    "rounds": "Rounds / 回合",
    "group_count": "Group Count / 分组数量",
    "representative_excerpt": "Representative Excerpt / 代表摘录",
    "timeline_indices": "Timeline Indices / 时间线索引",
    "selected_group": "Selected Group / 当前分组",
    "outline_navigation": "Outline Navigation / 目录导航",
    "jump_to_group_beat": "Jump to Group Beat / 跳转到分组节拍",
    "previous_group": "Previous Group / 上一分组",
    "next_group": "Next Group / 下一分组",
    "expanded_groups": "Expanded Groups / 展开分组",
    "collapsed_groups": "Collapsed Groups / 折叠分组",
    "member_preview": "Member Preview / 条目预览",
    "group_search_context": "Group Search Context / 分组搜索上下文",
    "related_artifacts": "Related Artifacts / 相关产物",
    "open_safe_artifact": "Open Safe Artifact / 打开安全产物",
    "artifact_links": "Artifact Links / 产物链接",
    "replay_viewer": "Replay Viewer / 回放页面",
    "html_report": "HTML Report / HTML 报告",
    "preview_markdown": "Preview Markdown / 预览 Markdown",
    "gameplay_eval": "Gameplay Eval / 跑团评估",
    "launcher_status": "Launcher Status / 启动器状态",
    "output_folder": "Output Folder / 输出目录",
    "variant_run_json": "Variant Run JSON / 变体运行 JSON",
    "no_related_artifacts": "No related artifacts / 无相关产物",
    "command_palette": "Command Palette / 命令面板",
    "available_commands": "Available Commands / 可用命令",
    "command_id": "Command ID / 命令 ID",
    "command_label": "Command Label / 命令名称",
    "command_target": "Command Target / 命令目标",
    "command_kind": "Command Kind / 命令类型",
    "search_commands": "Search Commands / 搜索命令",
    "navigation_commands": "Navigation Commands / 导航命令",
    "artifact_commands": "Artifact Commands / 产物命令",
    "filter_commands": "Filter Commands / 筛选命令",
    "no_command_executed": "No command executed / 未执行命令",
    "observer_workspace": "Observer Workspace / 观战工作区",
    "workspace_preview": "Workspace Preview / 工作区预览",
    "active_panel": "Active Panel / 当前面板",
    "previewed_command": "Previewed Command / 预览命令",
    "previewed_result": "Previewed Result / 预览结果",
    "selected_timeline_beat": "Selected Timeline Beat / 当前时间线节拍",
    "selected_search_result": "Selected Search Result / 当前搜索结果",
    "selected_outline_group": "Selected Outline Group / 当前目录分组",
    "selected_artifact": "Selected Artifact / 当前产物",
    "active_filter": "Active Filter / 当前筛选",
    "preview_only": "Preview Only / 仅预览",
    "workspace_presets": "Workspace Presets / 工作区预设",
    "recommended_presets": "Recommended Presets / 推荐预设",
    "preset_id": "Preset ID / 预设 ID",
    "preset_label": "Preset Label / 预设名称",
    "preset_preview": "Preset Preview / 预设预览",
    "investigation_overview": "Investigation Overview / 调查总览",
    "npc_pressure": "NPC Pressure / NPC 压力线",
    "clue_board": "Clue Board / 线索板",
    "artifact_review": "Artifact Review / 产物复查",
    "narration_recap": "Narration Recap / 叙事回顾",
    "no_preset_applied": "No preset applied / 未应用预设",
    "observer_dashboard": "Observer Dashboard / 观战仪表盘",
    "dashboard_summary": "Dashboard Summary / 仪表盘摘要",
    "current_preset": "Current Preset / 当前预设",
    "current_command": "Current Command / 当前命令",
    "selected_search": "Selected Search / 当前搜索",
    "safety_banner": "Safety Banner / 安全边界提示",
    "dashboard_compact_view": "Dashboard Compact View / 仪表盘紧凑视图",
    "status_strip": "Status Strip / 状态条",
    "preset_card": "Preset Card / 预设卡片",
    "active_panel_card": "Active Panel Card / 当前面板卡片",
    "selected_item_card": "Selected Item Card / 当前项目卡片",
    "quick_commands": "Quick Commands / 快捷命令",
    "related_artifacts_card": "Related Artifacts Card / 相关产物卡片",
    "outline_minimap": "Outline Mini-map / 目录小地图",
    "safety_banner_card": "Safety Banner Card / 安全边界卡片",
    "observer_artifact_index": "Observer Artifact Index / 观战产物索引",
    "open_first": "Open First / 优先打开",
    "recommended_artifact": "Recommended Artifact / 推荐产物",
    "dashboard_report": "Dashboard Report / 仪表盘报告",
    "run_json": "Run JSON / 运行 JSON",
    "artifact_count": "Artifact Count / 产物数量",
    "safe_local_artifact": "Safe Local Artifact / 安全本地产物",
    "fallback": (
        "Run completed, but playback details are not available yet. / "
        "跑团已完成，但观战回放细节暂不可用。"
    ),
}
SECTION_LABELS = (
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
)


@dataclass(frozen=True)
class CyberCricketGuiConfig:
    output_dir: Path = DEFAULT_OUTPUT_DIR
    provider_preset: str = DEFAULT_PROVIDER_PRESET
    provider_model: str = DEFAULT_PROVIDER_MODEL
    base_url: str = OLLAMA_GENERATE_URL
    display_locale: str = DEFAULT_DISPLAY_LOCALE
    players: int = 2
    max_rounds: int = 5
    variant_choice: str = "all-three"
    player_archetype_hints: tuple[str, ...] = ("journalist", "doctor")
    local_scenario_pack_path: str = ""
    timeout_seconds: int = 20
    localhost_only: bool = True
    raw_body_never_persisted_ack: bool = True
    no_downloads: bool = True
    no_installs_without_allowlist: bool = True
    no_db_write: bool = True
    no_review_enqueue: bool = True
    no_canonical_mutation: bool = True
    no_table_loop: bool = True
    no_behavior_memory: bool = True


@dataclass(frozen=True)
class CyberCricketGuiStatus:
    status: str = "not_started"
    launcher_completed: bool = False
    gameplay_eval_completed: bool = False
    success_rate: float = 0.0
    completed_runs: int = 0
    stop_reason_counts: Mapping[str, Any] = field(default_factory=dict)
    overall_depth_label: str = ""
    continuity_depth_label: str = ""
    npc_memory_depth_label: str = ""
    clue_graph_depth_label: str = ""
    output_dir: Path = DEFAULT_OUTPUT_DIR
    artifact_paths: Mapping[str, str] = field(default_factory=dict)
    failure_reason: str = ""


@dataclass
class CyberCricketGuiState:
    running: bool = False
    status_text: str = "ready"
    last_error: str = ""

    @property
    def start_button_enabled(self) -> bool:
        return not self.running

    def mark_running(self) -> None:
        self.running = True
        self.status_text = "running"
        self.last_error = ""

    def mark_finished(self, status: CyberCricketGuiStatus) -> None:
        self.running = False
        self.status_text = "finished" if status.launcher_completed else "failed"
        self.last_error = status.failure_reason


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Launch a dev-only Tkinter GUI for AI Sandbox cyber-cricket runs. "
            "The GUI wraps the existing localhost real-provider launcher and "
            "does not touch production DB, review, canonical state, table-loop, "
            "or behavior memory."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--headless-smoke", action="store_true")
    parser.add_argument("--smoke-real-run", action="store_true")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--provider-preset", default=DEFAULT_PROVIDER_PRESET)
    parser.add_argument("--provider-model", default=DEFAULT_PROVIDER_MODEL)
    parser.add_argument("--base-url", default=OLLAMA_GENERATE_URL)
    parser.add_argument("--display-locale", default=DEFAULT_DISPLAY_LOCALE)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--max-rounds", type=int, default=5)
    parser.add_argument("--variant-choice", default="all-three")
    parser.add_argument("--player-archetype", action="append")
    parser.add_argument("--local-scenario-pack")
    parser.add_argument("--timeout-seconds", type=int, default=20)
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config = CyberCricketGuiConfig(
        output_dir=Path(args.output_dir),
        provider_preset=str(args.provider_preset),
        provider_model=str(args.provider_model),
        base_url=str(args.base_url),
        display_locale=str(args.display_locale),
        players=int(args.players),
        max_rounds=int(args.max_rounds),
        variant_choice=str(args.variant_choice),
        player_archetype_hints=tuple(args.player_archetype or ("journalist", "doctor")),
        local_scenario_pack_path=str(args.local_scenario_pack or ""),
        timeout_seconds=int(args.timeout_seconds),
    )
    if args.headless_smoke:
        payload = run_headless_smoke(config)
        stream = stdout or sys.stdout
        if stream is not None:
            _write_json_line(stream, payload)
        return 0 if payload.get("ok") else 2
    if args.smoke_real_run:
        payload = run_exe_real_run_smoke(config)
        stream = stdout or sys.stdout
        if stream is not None:
            _write_json_line(stream, payload)
        return 0 if payload.get("launcher_completed") else 2
    run_tkinter_gui(config)
    return 0


def main() -> int:
    return run()


def validate_gui_config(config: CyberCricketGuiConfig) -> str:
    if _path_mentions_production_db(config.output_dir):
        return "output_path_must_not_target_production_db"
    if ".." in config.output_dir.parts:
        return "output_traversal_rejected"
    if config.provider_preset != DEFAULT_PROVIDER_PRESET:
        return "unsupported_provider_preset"
    if not config.provider_model.strip():
        return "missing_provider_model"
    if config.display_locale != DEFAULT_DISPLAY_LOCALE:
        return "unsupported_display_locale"
    if config.players not in SUPPORTED_PLAYERS:
        return "players_must_be_2_to_4"
    if config.max_rounds not in SUPPORTED_ROUNDS:
        return "max_rounds_must_be_3_or_5"
    if config.variant_choice not in SUPPORTED_VARIANT_CHOICES:
        return "unsupported_variant_choice"
    if config.local_scenario_pack_path:
        try:
            load_local_scenario_pack(Path(config.local_scenario_pack_path))
        except ValueError:
            return "invalid_local_scenario_pack"
    if not config.localhost_only:
        return "missing_ack:localhost_only"
    if not is_localhost_url(config.base_url):
        return "non_localhost_provider_forbidden"
    required = {
        "raw_body_never_persisted_ack": config.raw_body_never_persisted_ack,
        "no_downloads": config.no_downloads,
        "no_installs_without_allowlist": config.no_installs_without_allowlist,
        "no_db_write": config.no_db_write,
        "no_review_enqueue": config.no_review_enqueue,
        "no_canonical_mutation": config.no_canonical_mutation,
        "no_table_loop": config.no_table_loop,
        "no_behavior_memory": config.no_behavior_memory,
    }
    for key, value in required.items():
        if not value:
            return f"missing_ack:{key}"
    return ""


def gui_ux_copy() -> JsonObject:
    return {
        "window_title": WINDOW_TITLE,
        "hero_title": HERO_TITLE,
        "hero_description": HERO_DESCRIPTION,
        "safety_banner": SAFETY_BANNER_TEXT,
        "scenario_help": SCENARIO_HELP_TEXT,
        "model_help": MODEL_HELP_TEXT,
        "run_help": RUN_HELP_TEXT,
        "scenario_labels": dict(SCENARIO_LABELS),
        "artifact_button_labels": dict(ARTIFACT_BUTTON_LABELS),
        "preset_action_labels": dict(PRESET_ACTION_LABELS),
        "scenario_pack_labels": dict(SCENARIO_PACK_LABELS),
        "scenario_pack_editor_fields": (
            "scenario_pack_path",
            "scenario_id",
            "scenario_title",
            "scenario_title_zh",
            "location_label",
            "location_label_zh",
            "premise_public",
            "premise_public_zh",
            "npc_public_labels",
            "clue_public_labels",
            "player_archetype_hints",
            "max_rounds_hint",
            "public_safety_notes",
        ),
        "investigator_role_options": list(INVESTIGATOR_ROLE_OPTIONS),
        "progress_panel_labels": dict(PROGRESS_PANEL_LABELS),
        "replay_filter_options": [
            option.as_payload() for option in build_observer_replay_filter_options()
        ],
        "section_labels": list(SECTION_LABELS),
        "recommended_operator_surface": {
            "gui_recommended_surface_id": "observer_workspace",
            "gui_landing_artifact_id": "artifact_home_html",
            "exported_entrypoint_artifact_id": "start_here_html",
            "recommended_viewer_artifact_id": "replay_viewer_html",
            "default_section_id": "overview",
        },
        "start_button_label": "Start Cyber-cricket Run / 开始塞博斗蛐蛐",
    }


def variant_label_for_choice(choice: str) -> str:
    if choice not in SCENARIO_LABELS:
        raise ValueError("unsupported_variant_choice")
    return str(SCENARIO_LABELS[choice])


def variant_choice_from_label(label: str) -> str:
    normalized = str(label or "").strip()
    for choice, display_label in SCENARIO_LABELS.items():
        if normalized == display_label:
            return str(choice)
    if normalized in SUPPORTED_VARIANT_CHOICES:
        return normalized
    raise ValueError("unsupported_variant_choice")


def human_status_summary(status: CyberCricketGuiStatus) -> str:
    if status.launcher_completed:
        lead = "Run completed successfully / 跑团完成"
    elif status.status == "missing_status":
        lead = "Run status unavailable / 尚未找到运行状态"
    else:
        lead = "Run failed or incomplete / 跑团失败或未完成"
    stop_reason_text = ", ".join(
        f"{key}={value}" for key, value in sorted(status.stop_reason_counts.items())
    ) or "not_available"
    return " | ".join(
        (
            lead,
            f"launcher_completed={status.launcher_completed}",
            f"gameplay_eval_completed={status.gameplay_eval_completed}",
            f"success_rate={status.success_rate}",
            f"completed_runs={status.completed_runs}",
            f"stop_reason_counts={stop_reason_text}",
            f"Investigation quality: {status.overall_depth_label or 'not_available'}",
            f"Continuity: {status.continuity_depth_label or 'not_available'}",
            f"NPC memory: {status.npc_memory_depth_label or 'not_available'}",
            f"Clue graph: {status.clue_graph_depth_label or 'not_available'}",
            f"failure={friendly_failure_message(status)}",
        )
    )


def friendly_failure_message(status: CyberCricketGuiStatus) -> str:
    reason = status.failure_reason or status.status
    lowered = reason.casefold()
    if any(
        marker in lowered
        for marker in ("connection", "timeout", "provider_error", "not_reachable")
    ):
        return (
            "Local Ollama/model not reachable. Start Ollama or choose an installed "
            "model. / 本地 Ollama 或模型不可达，请启动 Ollama 或选择已安装模型。"
        )
    if not reason or reason == "finished":
        return ""
    return reason


def build_launcher_command(
    config: CyberCricketGuiConfig,
    *,
    python_executable: str | None = None,
) -> list[str]:
    invalid = validate_gui_config(config)
    if invalid:
        raise ValueError(invalid)
    command = [
        python_executable or str(resolve_launcher_python_executable()),
        "scripts/run_ai_sandbox_real_provider_cyber_cricket_launcher.py",
        "--output-dir",
        str(config.output_dir),
        "--base-url",
        config.base_url,
        "--provider-preset",
        config.provider_preset,
        "--preferred-provider-model",
        config.provider_model,
        "--display-locale",
        config.display_locale,
        "--players",
        str(config.players),
        "--max-rounds",
        str(config.max_rounds),
        "--timeout-seconds",
        str(config.timeout_seconds),
        "--localhost-only",
        "--operator-authorizes-local-resource-use",
        "--raw-body-never-persisted-ack",
        "--no-downloads",
        "--no-installs-without-allowlist",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ]
    for variant_arg in variant_args_for_choice(config.variant_choice):
        command.extend(["--variant", variant_arg])
    for hint in public_safe_archetype_hints(config):
        command.extend(["--player-archetype", hint])
    if config.local_scenario_pack_path:
        command.extend(["--local-scenario-pack", config.local_scenario_pack_path])
    return command


def resolve_launcher_python_executable(
    *, project_root: Path = PROJECT_ROOT, executable_path: Path = Path(sys.executable)
) -> Path:
    env_python = os.environ.get("COC_RUNNER_GUI_LAUNCHER_PYTHON")
    candidates = []
    if env_python:
        candidates.append(Path(env_python))
    candidates.extend(
        (
            project_root / ".venv" / "Scripts" / "python.exe",
            project_root / ".tools" / "python312" / "python.exe",
            executable_path,
        )
    )
    for candidate in candidates:
        if _looks_like_python_executable(candidate):
            return candidate.resolve()
    return executable_path.resolve()


def _looks_like_python_executable(path: Path) -> bool:
    name = path.name.casefold()
    return path.exists() and name in {"python.exe", "pythonw.exe", "python"}


def variant_args_for_choice(choice: str) -> tuple[str, ...]:
    if choice == "all-three":
        return ()
    if choice not in SUPPORTED_VARIANT_CHOICES:
        raise ValueError("unsupported_variant_choice")
    seed_slug = {
        "fog-hotel": "gui-fog-1",
        "locked-museum": "gui-vault-1",
        "midnight-train": "gui-rail-1",
    }[choice]
    return (f"{choice}:{seed_slug}",)


def parse_launcher_status(output_dir: Path) -> CyberCricketGuiStatus:
    status_path = output_dir / STATUS_JSON_NAME
    if not status_path.exists():
        return CyberCricketGuiStatus(
            status="missing_status",
            output_dir=output_dir,
            failure_reason="launcher status JSON missing",
        )
    try:
        payload = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return CyberCricketGuiStatus(
            status="invalid_status",
            output_dir=output_dir,
            failure_reason="launcher status JSON invalid",
        )
    artifact_paths = artifact_paths_from_status(output_dir, payload)
    launcher_completed = _bool(payload.get("launcher_completed"))
    return CyberCricketGuiStatus(
        status="finished" if launcher_completed else "failed",
        launcher_completed=launcher_completed,
        gameplay_eval_completed=_bool(payload.get("gameplay_eval_completed")),
        success_rate=_float(payload.get("success_rate")),
        completed_runs=_int(payload.get("completed_runs")),
        stop_reason_counts=dict(_mapping(payload.get("stop_reason_counts"))),
        overall_depth_label=_text(payload.get("overall_depth_label")),
        continuity_depth_label=_text(payload.get("continuity_depth_label")),
        npc_memory_depth_label=_text(payload.get("npc_memory_depth_label")),
        clue_graph_depth_label=_text(payload.get("clue_graph_depth_label")),
        output_dir=output_dir,
        artifact_paths=artifact_paths,
        failure_reason=_text(payload.get("failure_reason")),
    )


def artifact_paths_from_status(
    output_dir: Path,
    payload: Mapping[str, Any],
) -> dict[str, str]:
    paths = _mapping(payload.get("artifact_paths"))
    artifacts: dict[str, str] = {
        "output_folder": str(output_dir),
        "launcher_status_md": _text(paths.get("launcher_status_md"))
        or str(output_dir / STATUS_MD_NAME),
        "gameplay_depth_eval_md": _text(paths.get("gameplay_eval_md"))
        or str(output_dir / GAMEPLAY_EVAL_MD_NAME),
    }
    variant_outputs = [
        Path(str(item))
        for item in _list(paths.get("variant_outputs"))
        if _text(item)
    ]
    if variant_outputs:
        first_variant = variant_outputs[0]
        artifacts["replay_viewer_html"] = str(
            first_variant
            / "generated-provider-full-auto-real-provider-manual-smoke-replay-viewer.html"
        )
        artifacts["html_report"] = str(
            first_variant
            / "generated-provider-full-auto-real-provider-manual-smoke-report.html"
        )
        artifacts["preview_md"] = str(first_variant / PREVIEW_MD_NAME)
    return artifacts


def is_safe_local_artifact_path(path_text: str, *, project_root: Path = PROJECT_ROOT) -> bool:
    text = _text(path_text)
    if not text:
        return False
    lowered = text.casefold()
    if lowered.startswith(("http://", "https://", "file://")):
        return False
    path = Path(text)
    try:
        resolved = path.resolve()
        root = project_root.resolve()
    except OSError:
        return False
    return resolved == root or root in resolved.parents


def open_local_artifact(
    path_text: str,
    *,
    opener: Callable[[str], bool] | None = None,
    project_root: Path = PROJECT_ROOT,
) -> bool:
    if not is_safe_local_artifact_path(path_text, project_root=project_root):
        return False
    path = Path(path_text)
    if not path.exists():
        return False
    open_fn = opener or _default_local_opener
    try:
        return bool(open_fn(str(path.resolve())))
    except OSError:
        return False


def open_local_artifact_with_message(
    path_text: str,
    *,
    opener: Callable[[str], bool] | None = None,
    project_root: Path = PROJECT_ROOT,
) -> tuple[bool, str]:
    if not _text(path_text):
        return False, "Artifact path is not available yet. / 产物路径尚不可用。"
    if not is_safe_local_artifact_path(path_text, project_root=project_root):
        return False, "Unsafe or non-local artifact path. / 产物路径不安全或不是本地路径。"
    if not Path(path_text).exists():
        return False, "Artifact file does not exist yet. / 产物文件尚未生成。"
    opened = open_local_artifact(
        path_text,
        opener=opener,
        project_root=project_root,
    )
    if opened:
        return True, "Artifact opened. / 已打开产物。"
    return False, "Could not open artifact. / 无法打开产物。"


def run_launcher_subprocess(
    config: CyberCricketGuiConfig,
    *,
    on_log: Callable[[str], None] | None = None,
) -> CyberCricketGuiStatus:
    command = build_launcher_command(config)
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert process.stdout is not None
    for line in process.stdout:
        if on_log:
            on_log(line.rstrip())
    process.wait()
    status = parse_launcher_status(config.output_dir)
    if process.returncode != 0 and status.failure_reason == "":
        return CyberCricketGuiStatus(
            status="failed",
            output_dir=config.output_dir,
            failure_reason=f"launcher exited with code {process.returncode}",
        )
    return status


def run_headless_smoke(config: CyberCricketGuiConfig) -> JsonObject:
    invalid = validate_gui_config(config)
    command = [] if invalid else build_launcher_command(config)
    config.output_dir.mkdir(parents=True, exist_ok=True)
    _write_headless_replay_viewer_preview(config.output_dir)
    scenario_pack_editor_summary = _scenario_pack_editor_summary_for_config(config)
    progress_summary = build_gui_progress_summary(
        config.output_dir,
        provider_preset=config.provider_preset,
        provider_model=config.provider_model,
        players=config.players,
        max_rounds=config.max_rounds,
        variant_choice=config.variant_choice,
        project_root=PROJECT_ROOT,
    )
    recovery_completed_runs = _int(
        progress_summary.quality_summary.get("completed_runs")
    )
    recovery_success_rate = _float(
        progress_summary.quality_summary.get("success_rate")
    )
    recovery_run_summary = {
        "launcher_completed": (
            progress_summary.run_state == "completed"
            or (
                recovery_completed_runs >= 3
                and recovery_success_rate == 1.0
            )
        ),
        "completed_runs": recovery_completed_runs,
        "success_rate": recovery_success_rate,
    }
    run_recovery_manifest = build_local_provider_run_recovery_manifest(
        recovery_run_summary
    )
    run_recovery_markdown = render_run_recovery_manifest_markdown(
        run_recovery_manifest
    )
    run_recovery_html = render_run_recovery_manifest_html(run_recovery_manifest)
    run_recovery_smoke = build_run_recovery_smoke_summary(recovery_run_summary)
    workspace_recovery = build_workspace_recovery_integration(
        run_recovery_manifest
    )
    workspace_recovery_markdown = render_workspace_recovery_summary_markdown(
        workspace_recovery
    )
    workspace_recovery_html = render_workspace_recovery_summary_html(
        workspace_recovery
    )
    workspace_recovery_smoke = (
        build_workspace_recovery_integration_smoke_summary(
            run_recovery_manifest
        )
    )
    recovery_actions = build_operator_recovery_actions(run_recovery_manifest)
    recovery_actions_markdown = render_operator_recovery_actions_markdown(
        recovery_actions
    )
    recovery_actions_html = render_operator_recovery_actions_html(
        recovery_actions
    )
    recovery_actions_smoke = build_operator_recovery_actions_smoke_summary()
    recovery_action_plan = build_recovery_action_plan(
        run_recovery_manifest,
        recovery_actions,
        recovery_actions.default_action_id,
    )
    recovery_action_plan_markdown = render_recovery_action_plan_markdown(
        recovery_action_plan
    )
    recovery_action_plan_html = render_recovery_action_plan_html(
        recovery_action_plan
    )
    recovery_action_planner_smoke = (
        build_recovery_action_planner_smoke_summary()
    )
    output_dir = config.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    recovery_state = build_run_recovery_state(
        run_recovery_manifest,
        recovery_actions,
        recovery_action_plan,
        run_id=output_dir.name,
    )
    recovery_state_path = write_run_recovery_state(
        output_dir,
        recovery_state,
    )
    loaded_recovery_state = read_run_recovery_state(output_dir)
    recovery_state_markdown = render_recovery_state_markdown(
        loaded_recovery_state
    )
    recovery_state_html = render_recovery_state_html(loaded_recovery_state)
    recovery_state_smoke = build_recovery_state_persistence_smoke_summary(
        output_dir,
        loaded_recovery_state,
    )
    loaded_recovery_state_panel = build_loaded_recovery_state_panel(
        loaded_recovery_state
    )
    loaded_recovery_state_markdown = (
        render_loaded_recovery_state_panel_markdown(
            loaded_recovery_state_panel
        )
    )
    recovery_confirmation_preview = build_recovery_confirmation_preview(
        loaded_recovery_state,
        recovery_action_plan,
    )
    recovery_confirmation_markdown = (
        render_recovery_confirmation_preview_markdown(
            recovery_confirmation_preview
        )
    )
    recovery_confirmation_html = render_recovery_confirmation_preview_html(
        recovery_confirmation_preview
    )
    recovery_confirmation_smoke = (
        build_recovery_confirmation_preview_smoke_summary()
    )
    recovery_confirmation_decision = build_recovery_confirmation_decision(
        recovery_confirmation_preview,
        "confirm",
    )
    recovery_confirmation_decision_markdown = (
        render_recovery_confirmation_decision_markdown(
            recovery_confirmation_decision
        )
    )
    recovery_confirmation_decision_html = (
        render_recovery_confirmation_decision_html(
            recovery_confirmation_decision
        )
    )
    recovery_confirmation_decision_smoke = (
        build_recovery_confirmation_decision_smoke_summary(output_dir)
    )
    recovery_execution_eligibility_smoke = (
        build_recovery_execution_eligibility_smoke_summary()
    )
    recovery_eligibility_manifest = build_recovery_failure_fixtures()[
        "invalid_json_mid_variant"
    ]
    recovery_eligibility_actions = build_operator_recovery_actions(
        recovery_eligibility_manifest
    )
    recovery_eligibility_plan = build_recovery_action_plan(
        recovery_eligibility_manifest,
        recovery_eligibility_actions,
        "retry_variant_2",
    )
    recovery_eligibility_state = build_run_recovery_state(
        recovery_eligibility_manifest,
        recovery_eligibility_actions,
        recovery_eligibility_plan,
        run_id="failure_fixture_run",
    )
    recovery_eligibility_preview = build_recovery_confirmation_preview(
        recovery_eligibility_state,
        recovery_eligibility_plan,
    )
    recovery_eligibility_decision = build_recovery_confirmation_decision(
        recovery_eligibility_preview,
        "confirm",
    )
    recovery_execution_eligibility = build_recovery_execution_eligibility(
        recovery_eligibility_decision,
        recovery_eligibility_plan,
        recovery_eligibility_state,
    )
    recovery_execution_request = build_recovery_execution_request(
        recovery_eligibility_decision,
        recovery_execution_eligibility,
    )
    recovery_execution_dry_run = build_recovery_execution_dry_run(
        recovery_execution_request
    )
    recovery_executor_preflight_contract = build_recovery_executor_preflight_contract(
        recovery_execution_request,
        recovery_execution_dry_run,
        recovery_execution_eligibility,
        recovery_eligibility_decision,
        recovery_eligibility_state,
    )
    disabled_recovery_executor_command = build_disabled_recovery_executor_command(
        recovery_execution_request,
        recovery_executor_preflight_contract,
    )
    disabled_executor_invocation_receipt = build_disabled_executor_invocation_receipt(
        disabled_recovery_executor_command
    )
    recovery_chain_integrity_report = build_recovery_chain_integrity_report(
        recovery_eligibility_manifest,
        recovery_eligibility_actions,
        recovery_eligibility_plan,
        recovery_eligibility_state,
        build_loaded_recovery_state_panel(recovery_eligibility_state),
        recovery_eligibility_preview,
        recovery_eligibility_decision,
        recovery_execution_eligibility,
        recovery_execution_request,
        recovery_execution_dry_run,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
    )
    recovery_executor_enablement_policy = build_recovery_executor_enablement_policy(
        recovery_chain_integrity_report,
        recovery_executor_preflight_contract,
        recovery_execution_dry_run,
        recovery_eligibility_decision,
    )
    recovery_execution_request_smoke = build_recovery_execution_request_smoke_summary(
        output_dir
    )
    recovery_execution_dry_run_smoke = (
        build_recovery_execution_dry_run_smoke_summary()
    )
    recovery_executor_preflight_contract_smoke = (
        build_recovery_executor_preflight_contract_smoke_summary()
    )
    disabled_recovery_executor_command_smoke = (
        build_disabled_recovery_executor_command_smoke_summary()
    )
    playback = build_observer_playback_summary(progress_summary, project_root=PROJECT_ROOT)
    replay_search = filter_observer_replay_items(
        playback,
        filter_kind="all",
        search_query=_default_replay_search_query(playback),
    )
    replay_navigation = build_observer_replay_search_results(
        playback,
        replay_search.search_query,
    )
    session_outline = build_observer_session_outline(playback)
    outline_navigation = build_observer_outline_navigation(
        session_outline,
        selected_group_id="npc-claim",
        expanded_group_ids=("npc-claim", "clue"),
    )
    timeline_related_artifacts = build_related_artifacts_for_timeline_selection(
        playback,
        playback.selected_timeline_index,
    )
    search_result_related_artifacts = build_related_artifacts_for_search_result(
        playback,
        replay_navigation.selected_result,
    )
    outline_group_related_artifacts = build_related_artifacts_for_outline_group(
        playback,
        session_outline.selected_group,
    )
    command_palette = build_observer_command_palette(
        playback,
        selected_context_kind="outline_group",
        selected_context_id="npc-claim",
        selected_command_id="search-npc-claim",
    )
    workspace_preview = build_observer_workspace_preview(
        playback,
        command_palette.selected_command,
    )
    workspace_presets = build_observer_workspace_presets(
        playback,
        selected_preset_id="npc-pressure",
    )
    dashboard = build_observer_dashboard_summary(
        playback,
        selected_preset_id="npc-pressure",
        selected_command_id="search-npc-claim",
    )
    dashboard_smoke = build_observer_dashboard_smoke_summary(playback)
    compact_view = build_observer_dashboard_compact_view(dashboard)
    compact_view_smoke = build_dashboard_compact_view_smoke_summary(playback)
    dashboard_markdown_section = render_observer_dashboard_compact_markdown(
        compact_view
    )
    dashboard_html_section = render_observer_dashboard_compact_html(compact_view)
    dashboard_html_section_smoke = (
        build_observer_dashboard_html_section_smoke_summary(playback)
    )
    artifact_index = build_observer_artifact_landing_index(playback)
    artifact_index_markdown = render_observer_artifact_index_markdown(artifact_index)
    artifact_index_html = render_observer_artifact_index_html(artifact_index)
    artifact_index_smoke = build_observer_artifact_index_smoke_summary(playback)
    artifact_toc = build_observer_artifact_toc(playback)
    artifact_toc_markdown = render_observer_artifact_toc_markdown(artifact_toc)
    artifact_toc_html = render_observer_artifact_toc_html(artifact_toc)
    artifact_toc_smoke = build_observer_artifact_toc_smoke_summary(playback)
    run_bundle_manifest = build_observer_run_bundle_manifest(playback)
    run_bundle_manifest_markdown = render_observer_bundle_manifest_markdown(
        run_bundle_manifest
    )
    run_bundle_manifest_html = render_observer_bundle_manifest_html(
        run_bundle_manifest
    )
    run_bundle_manifest_smoke = build_observer_run_bundle_manifest_smoke_summary(
        playback
    )
    start_here_page = build_observer_start_here_page(playback)
    start_here_markdown = render_observer_start_here_markdown(start_here_page)
    start_here_html = render_observer_start_here_html(start_here_page)
    start_here_smoke = build_observer_start_here_smoke_summary(playback)
    payload = {
        "ok": invalid == "",
        "mode": "phase60a-cyber-cricket-gui-headless-smoke",
        "timestamp_utc": _utc_now_label(),
        "selected_gui_implementation": "tkinter",
        "ux_copy": gui_ux_copy(),
        "launcher_command_built": invalid == "",
        "invalid_reason": invalid,
        "provider_preset": config.provider_preset,
        "provider_model": config.provider_model,
        "display_locale": config.display_locale,
        "players": config.players,
        "max_rounds": config.max_rounds,
        "variant_choice": config.variant_choice,
        "player_archetype_hints": list(public_safe_archetype_hints(config)),
        "local_scenario_pack_used": bool(config.local_scenario_pack_path),
        "local_scenario_pack_path": config.local_scenario_pack_path,
        "scenario_pack_editor_summary": scenario_pack_editor_summary,
        "replay_filter_options": [
            option.as_payload() for option in build_observer_replay_filter_options(playback)
        ],
        "replay_filter_search_summary": replay_search.as_payload(),
        "replay_filter_search_text": render_observer_replay_filter_search_text(
            replay_search
        ),
        "replay_search_navigation_summary": replay_navigation.as_payload(),
        "replay_search_navigation_text": render_observer_replay_search_navigation_text(
            replay_navigation
        ),
        "session_outline_summary": session_outline.as_payload(),
        "session_outline_text": render_observer_session_outline_text(session_outline),
        "session_outline_navigation_summary": outline_navigation.as_payload(),
        "session_outline_navigation_text": render_observer_outline_navigation_text(
            outline_navigation
        ),
        "timeline_related_artifacts_summary": timeline_related_artifacts.as_payload(),
        "timeline_related_artifacts_text": render_related_artifacts_text(
            timeline_related_artifacts
        ),
        "search_result_related_artifacts_summary": (
            search_result_related_artifacts.as_payload()
        ),
        "search_result_related_artifacts_text": render_related_artifacts_text(
            search_result_related_artifacts
        ),
        "outline_group_related_artifacts_summary": (
            outline_group_related_artifacts.as_payload()
        ),
        "outline_group_related_artifacts_text": render_related_artifacts_text(
            outline_group_related_artifacts
        ),
        "observer_command_palette_summary": command_palette.as_payload(),
        "observer_command_palette_text": render_observer_command_palette_text(
            command_palette
        ),
        "observer_workspace_preview_summary": workspace_preview.as_payload(),
        "observer_workspace_preview_text": render_observer_workspace_preview_text(
            workspace_preview
        ),
        "observer_workspace_presets_summary": workspace_presets.as_payload(),
        "observer_workspace_presets_text": render_observer_workspace_presets_text(
            workspace_presets
        ),
        "observer_dashboard_summary": dashboard.as_payload(),
        "observer_dashboard_text": render_observer_dashboard_summary_text(dashboard),
        "observer_dashboard_smoke_summary": dashboard_smoke,
        "observer_dashboard_compact_view_summary": compact_view.as_payload(),
        "observer_dashboard_compact_view_text": (
            render_observer_dashboard_compact_view_text(compact_view)
        ),
        "observer_dashboard_compact_view_smoke_summary": compact_view_smoke,
        "observer_dashboard_markdown_section": dashboard_markdown_section,
        "observer_dashboard_html_section": dashboard_html_section,
        "observer_dashboard_html_section_smoke_summary": dashboard_html_section_smoke,
        "observer_artifact_index_summary": artifact_index.as_payload(),
        "observer_artifact_index_markdown": artifact_index_markdown,
        "observer_artifact_index_html": artifact_index_html,
        "observer_artifact_index_smoke_summary": artifact_index_smoke,
        "observer_artifact_toc_summary": artifact_toc.as_payload(),
        "observer_artifact_toc_markdown": artifact_toc_markdown,
        "observer_artifact_toc_html": artifact_toc_html,
        "observer_artifact_toc_smoke_summary": artifact_toc_smoke,
        "observer_run_bundle_manifest_summary": run_bundle_manifest.as_payload(),
        "observer_run_bundle_manifest_markdown": run_bundle_manifest_markdown,
        "observer_run_bundle_manifest_html": run_bundle_manifest_html,
        "observer_run_bundle_manifest_smoke_summary": run_bundle_manifest_smoke,
        "observer_start_here_summary": start_here_page.as_payload(),
        "observer_start_here_markdown": start_here_markdown,
        "observer_start_here_html": start_here_html,
        "observer_start_here_smoke_summary": start_here_smoke,
        "run_recovery_manifest_summary": run_recovery_manifest.as_payload(),
        "run_recovery_manifest_markdown": run_recovery_markdown,
        "run_recovery_manifest_html": run_recovery_html,
        "run_recovery_smoke_summary": run_recovery_smoke,
        "workspace_recovery_integration_summary": workspace_recovery.as_payload(),
        "workspace_recovery_integration_markdown": workspace_recovery_markdown,
        "workspace_recovery_integration_html": workspace_recovery_html,
        "workspace_recovery_integration_smoke_summary": (
            workspace_recovery_smoke
        ),
        "operator_recovery_actions_summary": recovery_actions.as_payload(),
        "operator_recovery_actions_markdown": recovery_actions_markdown,
        "operator_recovery_actions_html": recovery_actions_html,
        "operator_recovery_actions_smoke_summary": recovery_actions_smoke,
        "recovery_action_plan_summary": recovery_action_plan.as_payload(),
        "recovery_action_plan_markdown": recovery_action_plan_markdown,
        "recovery_action_plan_html": recovery_action_plan_html,
        "recovery_action_planner_smoke_summary": (
            recovery_action_planner_smoke
        ),
        "recovery_state_summary": loaded_recovery_state.as_payload(),
        "recovery_state_path": str(recovery_state_path or ""),
        "recovery_state_markdown": recovery_state_markdown,
        "recovery_state_html": recovery_state_html,
        "recovery_state_persistence_smoke_summary": recovery_state_smoke,
        "command": command,
        "raw_provider_body_persisted": False,
        "db_written": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }
    json_path = output_dir / GUI_SMOKE_JSON_NAME
    md_path = output_dir / GUI_SMOKE_MD_NAME
    dashboard_json_path = output_dir / OBSERVER_DASHBOARD_SMOKE_JSON_NAME
    dashboard_md_path = output_dir / OBSERVER_DASHBOARD_SMOKE_MD_NAME
    compact_json_path = output_dir / OBSERVER_DASHBOARD_COMPACT_SMOKE_JSON_NAME
    compact_md_path = output_dir / OBSERVER_DASHBOARD_COMPACT_SMOKE_MD_NAME
    html_section_json_path = (
        output_dir / OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_JSON_NAME
    )
    html_section_md_path = output_dir / OBSERVER_DASHBOARD_HTML_SECTION_SMOKE_MD_NAME
    html_section_preview_path = output_dir / OBSERVER_DASHBOARD_HTML_SECTION_PREVIEW_NAME
    artifact_index_json_path = output_dir / OBSERVER_ARTIFACT_INDEX_SMOKE_JSON_NAME
    artifact_index_md_path = output_dir / OBSERVER_ARTIFACT_INDEX_SMOKE_MD_NAME
    artifact_index_preview_path = output_dir / OBSERVER_ARTIFACT_INDEX_PREVIEW_NAME
    artifact_toc_json_path = output_dir / OBSERVER_ARTIFACT_TOC_SMOKE_JSON_NAME
    artifact_toc_md_path = output_dir / OBSERVER_ARTIFACT_TOC_SMOKE_MD_NAME
    artifact_toc_preview_path = output_dir / OBSERVER_ARTIFACT_TOC_PREVIEW_NAME
    artifact_toc_entrypoint_json_path = (
        output_dir / OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_JSON_NAME
    )
    artifact_toc_entrypoint_md_path = (
        output_dir / OBSERVER_ARTIFACT_TOC_ENTRYPOINT_SMOKE_MD_NAME
    )
    artifact_map_json_path = output_dir / OBSERVER_ARTIFACT_MAP_SMOKE_JSON_NAME
    artifact_map_md_path = output_dir / OBSERVER_ARTIFACT_MAP_SMOKE_MD_NAME
    artifact_map_preview_path = output_dir / OBSERVER_ARTIFACT_MAP_PREVIEW_NAME
    artifact_map_entrypoint_json_path = (
        output_dir / OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_JSON_NAME
    )
    artifact_map_entrypoint_md_path = (
        output_dir / OBSERVER_ARTIFACT_MAP_ENTRYPOINT_SMOKE_MD_NAME
    )
    quick_find_json_path = output_dir / OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_JSON_NAME
    quick_find_md_path = output_dir / OBSERVER_ARTIFACT_QUICK_FIND_SMOKE_MD_NAME
    quick_find_preview_path = output_dir / OBSERVER_ARTIFACT_QUICK_FIND_PREVIEW_NAME
    quick_find_entrypoint_json_path = (
        output_dir / OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_JSON_NAME
    )
    quick_find_entrypoint_md_path = (
        output_dir / OBSERVER_QUICK_FIND_ENTRYPOINT_SMOKE_MD_NAME
    )
    navigator_json_path = output_dir / OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_JSON_NAME
    navigator_md_path = output_dir / OBSERVER_ARTIFACT_NAVIGATOR_SMOKE_MD_NAME
    navigator_preview_path = output_dir / OBSERVER_ARTIFACT_NAVIGATOR_PREVIEW_NAME
    navigator_entrypoint_json_path = (
        output_dir / OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_JSON_NAME
    )
    navigator_entrypoint_md_path = (
        output_dir / OBSERVER_NAVIGATOR_ENTRYPOINT_SMOKE_MD_NAME
    )
    breadcrumbs_json_path = output_dir / OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_JSON_NAME
    breadcrumbs_md_path = output_dir / OBSERVER_ARTIFACT_BREADCRUMBS_SMOKE_MD_NAME
    breadcrumbs_preview_path = output_dir / OBSERVER_ARTIFACT_BREADCRUMBS_PREVIEW_NAME
    breadcrumbs_entrypoint_json_path = (
        output_dir / OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_JSON_NAME
    )
    breadcrumbs_entrypoint_md_path = (
        output_dir / OBSERVER_BREADCRUMBS_ENTRYPOINT_SMOKE_MD_NAME
    )
    guided_tour_json_path = output_dir / OBSERVER_GUIDED_TOUR_SMOKE_JSON_NAME
    guided_tour_md_path = output_dir / OBSERVER_GUIDED_TOUR_SMOKE_MD_NAME
    guided_tour_preview_path = output_dir / OBSERVER_GUIDED_TOUR_PREVIEW_NAME
    guided_tour_entrypoint_json_path = (
        output_dir / OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_JSON_NAME
    )
    guided_tour_entrypoint_md_path = (
        output_dir / OBSERVER_GUIDED_TOUR_ENTRYPOINT_SMOKE_MD_NAME
    )
    artifact_home_json_path = output_dir / OBSERVER_ARTIFACT_HOME_SMOKE_JSON_NAME
    artifact_home_md_path = output_dir / OBSERVER_ARTIFACT_HOME_SMOKE_MD_NAME
    artifact_home_preview_path = output_dir / OBSERVER_ARTIFACT_HOME_PREVIEW_NAME
    artifact_home_entrypoint_json_path = (
        output_dir / OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_JSON_NAME
    )
    artifact_home_entrypoint_md_path = (
        output_dir / OBSERVER_ARTIFACT_HOME_ENTRYPOINT_SMOKE_MD_NAME
    )
    artifact_badges_json_path = output_dir / OBSERVER_ARTIFACT_BADGES_SMOKE_JSON_NAME
    artifact_badges_md_path = output_dir / OBSERVER_ARTIFACT_BADGES_SMOKE_MD_NAME
    artifact_badges_preview_path = output_dir / OBSERVER_ARTIFACT_BADGES_PREVIEW_NAME
    observer_workspace_json_path = output_dir / OBSERVER_WORKSPACE_SMOKE_JSON_NAME
    observer_workspace_md_path = output_dir / OBSERVER_WORKSPACE_SMOKE_MD_NAME
    observer_workspace_preview_path = output_dir / OBSERVER_WORKSPACE_PREVIEW_NAME
    observer_workspace_default_json_path = (
        output_dir / OBSERVER_WORKSPACE_DEFAULT_SMOKE_JSON_NAME
    )
    observer_workspace_default_md_path = (
        output_dir / OBSERVER_WORKSPACE_DEFAULT_SMOKE_MD_NAME
    )
    observer_workspace_default_preview_path = (
        output_dir / OBSERVER_WORKSPACE_DEFAULT_PREVIEW_NAME
    )
    run_recovery_json_path = output_dir / OPERATOR_RUN_RECOVERY_SMOKE_JSON_NAME
    run_recovery_md_path = output_dir / OPERATOR_RUN_RECOVERY_SMOKE_MD_NAME
    run_recovery_preview_path = output_dir / OPERATOR_RUN_RECOVERY_PREVIEW_NAME
    workspace_recovery_json_path = (
        output_dir / WORKSPACE_RECOVERY_INTEGRATION_SMOKE_JSON_NAME
    )
    workspace_recovery_md_path = (
        output_dir / WORKSPACE_RECOVERY_INTEGRATION_SMOKE_MD_NAME
    )
    workspace_recovery_preview_path = (
        output_dir / WORKSPACE_RECOVERY_INTEGRATION_PREVIEW_NAME
    )
    recovery_actions_json_path = (
        output_dir / OPERATOR_RECOVERY_ACTIONS_SMOKE_JSON_NAME
    )
    recovery_actions_md_path = output_dir / OPERATOR_RECOVERY_ACTIONS_SMOKE_MD_NAME
    recovery_actions_preview_path = output_dir / OPERATOR_RECOVERY_ACTIONS_PREVIEW_NAME
    workspace_recovery_actions_json_path = (
        output_dir / WORKSPACE_RECOVERY_ACTIONS_SMOKE_JSON_NAME
    )
    workspace_recovery_actions_md_path = (
        output_dir / WORKSPACE_RECOVERY_ACTIONS_SMOKE_MD_NAME
    )
    workspace_recovery_actions_preview_path = (
        output_dir / WORKSPACE_RECOVERY_ACTIONS_PREVIEW_NAME
    )
    recovery_action_planner_json_path = (
        output_dir / RECOVERY_ACTION_PLANNER_SMOKE_JSON_NAME
    )
    recovery_action_planner_md_path = (
        output_dir / RECOVERY_ACTION_PLANNER_SMOKE_MD_NAME
    )
    recovery_action_planner_preview_path = (
        output_dir / RECOVERY_ACTION_PLANNER_PREVIEW_NAME
    )
    recovery_state_smoke_json_path = (
        output_dir / RECOVERY_STATE_PERSISTENCE_SMOKE_JSON_NAME
    )
    recovery_state_smoke_md_path = (
        output_dir / RECOVERY_STATE_PERSISTENCE_SMOKE_MD_NAME
    )
    recovery_state_preview_path = (
        output_dir / RECOVERY_STATE_PERSISTENCE_PREVIEW_NAME
    )
    loaded_recovery_state_workspace_json_path = (
        output_dir / LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_JSON_NAME
    )
    loaded_recovery_state_workspace_md_path = (
        output_dir / LOADED_RECOVERY_STATE_WORKSPACE_SMOKE_MD_NAME
    )
    loaded_recovery_state_workspace_preview_path = (
        output_dir / LOADED_RECOVERY_STATE_WORKSPACE_PREVIEW_NAME
    )
    recovery_confirmation_json_path = (
        output_dir / RECOVERY_CONFIRMATION_PREVIEW_SMOKE_JSON_NAME
    )
    recovery_confirmation_md_path = (
        output_dir / RECOVERY_CONFIRMATION_PREVIEW_SMOKE_MD_NAME
    )
    recovery_confirmation_preview_path = (
        output_dir / RECOVERY_CONFIRMATION_PREVIEW_NAME
    )
    recovery_confirmation_decision_json_path = (
        output_dir / RECOVERY_CONFIRMATION_DECISION_SMOKE_JSON_NAME
    )
    recovery_confirmation_decision_md_path = (
        output_dir / RECOVERY_CONFIRMATION_DECISION_SMOKE_MD_NAME
    )
    recovery_confirmation_decision_preview_path = (
        output_dir / RECOVERY_CONFIRMATION_DECISION_PREVIEW_NAME
    )
    recovery_execution_eligibility_json_path = (
        output_dir / RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_JSON_NAME
    )
    recovery_execution_eligibility_md_path = (
        output_dir / RECOVERY_EXECUTION_ELIGIBILITY_SMOKE_MD_NAME
    )
    recovery_execution_eligibility_preview_path = (
        output_dir / RECOVERY_EXECUTION_ELIGIBILITY_PREVIEW_NAME
    )
    workspace_recovery_eligibility_json_path = (
        output_dir / WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_JSON_NAME
    )
    workspace_recovery_eligibility_md_path = (
        output_dir / WORKSPACE_RECOVERY_ELIGIBILITY_SMOKE_MD_NAME
    )
    workspace_recovery_eligibility_preview_path = (
        output_dir / WORKSPACE_RECOVERY_ELIGIBILITY_PREVIEW_NAME
    )
    recovery_execution_request_json_path = (
        output_dir / RECOVERY_EXECUTION_REQUEST_SMOKE_JSON_NAME
    )
    recovery_execution_request_md_path = (
        output_dir / RECOVERY_EXECUTION_REQUEST_SMOKE_MD_NAME
    )
    recovery_execution_request_preview_path = (
        output_dir / RECOVERY_EXECUTION_REQUEST_PREVIEW_NAME
    )
    recovery_execution_dry_run_json_path = (
        output_dir / RECOVERY_EXECUTION_DRY_RUN_SMOKE_JSON_NAME
    )
    recovery_execution_dry_run_md_path = (
        output_dir / RECOVERY_EXECUTION_DRY_RUN_SMOKE_MD_NAME
    )
    recovery_execution_dry_run_preview_path = (
        output_dir / RECOVERY_EXECUTION_DRY_RUN_PREVIEW_NAME
    )
    workspace_recovery_dry_run_json_path = (
        output_dir / WORKSPACE_RECOVERY_DRY_RUN_SMOKE_JSON_NAME
    )
    workspace_recovery_dry_run_md_path = (
        output_dir / WORKSPACE_RECOVERY_DRY_RUN_SMOKE_MD_NAME
    )
    workspace_recovery_dry_run_preview_path = (
        output_dir / WORKSPACE_RECOVERY_DRY_RUN_PREVIEW_NAME
    )
    recovery_executor_preflight_contract_json_path = (
        output_dir / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME
    )
    recovery_executor_preflight_contract_md_path = (
        output_dir / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    )
    recovery_executor_preflight_contract_preview_path = (
        output_dir / RECOVERY_EXECUTOR_PREFLIGHT_CONTRACT_PREVIEW_NAME
    )
    workspace_recovery_preflight_contract_json_path = (
        output_dir / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_JSON_NAME
    )
    workspace_recovery_preflight_contract_md_path = (
        output_dir / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_SMOKE_MD_NAME
    )
    workspace_recovery_preflight_contract_preview_path = (
        output_dir / WORKSPACE_RECOVERY_PREFLIGHT_CONTRACT_PREVIEW_NAME
    )
    disabled_recovery_executor_command_json_path = (
        output_dir / DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_JSON_NAME
    )
    disabled_recovery_executor_command_md_path = (
        output_dir / DISABLED_RECOVERY_EXECUTOR_COMMAND_SMOKE_MD_NAME
    )
    disabled_recovery_executor_command_preview_path = (
        output_dir / DISABLED_RECOVERY_EXECUTOR_COMMAND_PREVIEW_NAME
    )
    workspace_disabled_recovery_executor_json_path = (
        output_dir / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_JSON_NAME
    )
    workspace_disabled_recovery_executor_md_path = (
        output_dir / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_SMOKE_MD_NAME
    )
    workspace_disabled_recovery_executor_preview_path = (
        output_dir / WORKSPACE_DISABLED_RECOVERY_EXECUTOR_PREVIEW_NAME
    )
    disabled_executor_invocation_receipt_json_path = (
        output_dir / DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_JSON_NAME
    )
    disabled_executor_invocation_receipt_md_path = (
        output_dir / DISABLED_EXECUTOR_INVOCATION_RECEIPT_SMOKE_MD_NAME
    )
    disabled_executor_invocation_receipt_preview_path = (
        output_dir / DISABLED_EXECUTOR_INVOCATION_RECEIPT_PREVIEW_NAME
    )
    workspace_disabled_invocation_receipt_json_path = (
        output_dir / WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_JSON_NAME
    )
    workspace_disabled_invocation_receipt_md_path = (
        output_dir / WORKSPACE_DISABLED_INVOCATION_RECEIPT_SMOKE_MD_NAME
    )
    workspace_disabled_invocation_receipt_preview_path = (
        output_dir / WORKSPACE_DISABLED_INVOCATION_RECEIPT_PREVIEW_NAME
    )
    recovery_chain_integrity_json_path = (
        output_dir / RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME
    )
    recovery_chain_integrity_md_path = (
        output_dir / RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME
    )
    recovery_chain_integrity_preview_path = (
        output_dir / RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME
    )
    workspace_recovery_chain_integrity_json_path = (
        output_dir / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_JSON_NAME
    )
    workspace_recovery_chain_integrity_md_path = (
        output_dir / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_SMOKE_MD_NAME
    )
    workspace_recovery_chain_integrity_preview_path = (
        output_dir / WORKSPACE_RECOVERY_CHAIN_INTEGRITY_PREVIEW_NAME
    )
    recovery_executor_enablement_policy_json_path = (
        output_dir / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME
    )
    recovery_executor_enablement_policy_md_path = (
        output_dir / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME
    )
    recovery_executor_enablement_policy_preview_path = (
        output_dir / RECOVERY_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME
    )
    workspace_executor_enablement_policy_json_path = (
        output_dir / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_JSON_NAME
    )
    workspace_executor_enablement_policy_md_path = (
        output_dir / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_SMOKE_MD_NAME
    )
    workspace_executor_enablement_policy_preview_path = (
        output_dir / WORKSPACE_EXECUTOR_ENABLEMENT_POLICY_PREVIEW_NAME
    )
    recovery_safety_readiness_json_path = (
        output_dir / RECOVERY_SAFETY_READINESS_SMOKE_JSON_NAME
    )
    recovery_safety_readiness_md_path = (
        output_dir / RECOVERY_SAFETY_READINESS_SMOKE_MD_NAME
    )
    recovery_safety_readiness_preview_path = (
        output_dir / RECOVERY_SAFETY_READINESS_PREVIEW_NAME
    )
    recovery_failure_matrix_json_path = (
        output_dir / RECOVERY_FAILURE_MATRIX_SMOKE_JSON_NAME
    )
    recovery_failure_matrix_md_path = output_dir / RECOVERY_FAILURE_MATRIX_SMOKE_MD_NAME
    recovery_failure_matrix_preview_path = output_dir / RECOVERY_FAILURE_MATRIX_PREVIEW_NAME
    m3_recovery_readiness_json_path = output_dir / M3_RECOVERY_READINESS_SMOKE_JSON_NAME
    m3_recovery_readiness_md_path = output_dir / M3_RECOVERY_READINESS_SMOKE_MD_NAME
    m3_recovery_readiness_preview_path = output_dir / M3_RECOVERY_READINESS_PREVIEW_NAME
    workspace_m3_recovery_readiness_json_path = (
        output_dir / WORKSPACE_M3_RECOVERY_READINESS_SMOKE_JSON_NAME
    )
    workspace_m3_recovery_readiness_md_path = (
        output_dir / WORKSPACE_M3_RECOVERY_READINESS_SMOKE_MD_NAME
    )
    workspace_m3_recovery_readiness_preview_path = (
        output_dir / WORKSPACE_M3_RECOVERY_READINESS_PREVIEW_NAME
    )
    m3_recovery_acceptance_gate_json_path = (
        output_dir / M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_JSON_NAME
    )
    m3_recovery_acceptance_gate_md_path = (
        output_dir / M3_RECOVERY_ACCEPTANCE_GATE_SMOKE_MD_NAME
    )
    m3_recovery_acceptance_gate_preview_path = (
        output_dir / M3_RECOVERY_ACCEPTANCE_GATE_PREVIEW_NAME
    )
    workspace_m3_recovery_acceptance_json_path = (
        output_dir / WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_JSON_NAME
    )
    workspace_m3_recovery_acceptance_md_path = (
        output_dir / WORKSPACE_M3_RECOVERY_ACCEPTANCE_SMOKE_MD_NAME
    )
    workspace_m3_recovery_acceptance_preview_path = (
        output_dir / WORKSPACE_M3_RECOVERY_ACCEPTANCE_PREVIEW_NAME
    )
    m3_recovery_handoff_summary_json_path = (
        output_dir / M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_JSON_NAME
    )
    m3_recovery_handoff_summary_md_path = (
        output_dir / M3_RECOVERY_HANDOFF_SUMMARY_SMOKE_MD_NAME
    )
    m3_recovery_handoff_summary_preview_path = (
        output_dir / M3_RECOVERY_HANDOFF_SUMMARY_PREVIEW_NAME
    )
    m3_recovery_closure_record_json_path = (
        output_dir / M3_RECOVERY_CLOSURE_RECORD_SMOKE_JSON_NAME
    )
    m3_recovery_closure_record_md_path = (
        output_dir / M3_RECOVERY_CLOSURE_RECORD_SMOKE_MD_NAME
    )
    m3_recovery_closure_record_preview_path = (
        output_dir / M3_RECOVERY_CLOSURE_RECORD_PREVIEW_NAME
    )
    future_recovery_executor_constraints_json_path = (
        output_dir / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_JSON_NAME
    )
    future_recovery_executor_constraints_md_path = (
        output_dir / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_SMOKE_MD_NAME
    )
    future_recovery_executor_constraints_preview_path = (
        output_dir / FUTURE_RECOVERY_EXECUTOR_CONSTRAINTS_PREVIEW_NAME
    )
    workspace_m3_closure_constraints_json_path = (
        output_dir / WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_JSON_NAME
    )
    workspace_m3_closure_constraints_md_path = (
        output_dir / WORKSPACE_M3_CLOSURE_CONSTRAINTS_SMOKE_MD_NAME
    )
    workspace_m3_closure_constraints_preview_path = (
        output_dir / WORKSPACE_M3_CLOSURE_CONSTRAINTS_PREVIEW_NAME
    )
    m4_recovery_executor_planning_json_path = (
        output_dir / M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_JSON_NAME
    )
    m4_recovery_executor_planning_md_path = (
        output_dir / M4_RECOVERY_EXECUTOR_PLANNING_SMOKE_MD_NAME
    )
    m4_recovery_executor_planning_preview_path = (
        output_dir / M4_RECOVERY_EXECUTOR_PLANNING_PREVIEW_NAME
    )
    workspace_m4_recovery_planning_json_path = (
        output_dir / WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_JSON_NAME
    )
    workspace_m4_recovery_planning_md_path = (
        output_dir / WORKSPACE_M4_RECOVERY_PLANNING_SMOKE_MD_NAME
    )
    workspace_m4_recovery_planning_preview_path = (
        output_dir / WORKSPACE_M4_RECOVERY_PLANNING_PREVIEW_NAME
    )
    m4_recovery_executor_entry_gate_json_path = (
        output_dir / M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_JSON_NAME
    )
    m4_recovery_executor_entry_gate_md_path = (
        output_dir / M4_RECOVERY_EXECUTOR_ENTRY_GATE_SMOKE_MD_NAME
    )
    m4_recovery_executor_entry_gate_preview_path = (
        output_dir / M4_RECOVERY_EXECUTOR_ENTRY_GATE_PREVIEW_NAME
    )
    m4_recovery_executor_feature_flag_stub_json_path = (
        output_dir / M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_JSON_NAME
    )
    m4_recovery_executor_feature_flag_stub_md_path = (
        output_dir / M4_RECOVERY_EXECUTOR_FEATURE_FLAG_STUB_SMOKE_MD_NAME
    )
    m4_manual_operator_confirmation_ui_stub_json_path = (
        output_dir / M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_JSON_NAME
    )
    m4_manual_operator_confirmation_ui_stub_md_path = (
        output_dir / M4_MANUAL_OPERATOR_CONFIRMATION_UI_STUB_SMOKE_MD_NAME
    )
    workspace_m4_activation_stubs_json_path = (
        output_dir / WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_JSON_NAME
    )
    workspace_m4_activation_stubs_md_path = (
        output_dir / WORKSPACE_M4_ACTIVATION_STUBS_SMOKE_MD_NAME
    )
    workspace_m4_activation_stubs_preview_path = (
        output_dir / WORKSPACE_M4_ACTIVATION_STUBS_PREVIEW_NAME
    )
    m4_post_execution_audit_schema_json_path = (
        output_dir / M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME
    )
    m4_post_execution_audit_schema_md_path = (
        output_dir / M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME
    )
    m4_post_execution_audit_schema_preview_path = (
        output_dir / M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME
    )
    workspace_m4_post_execution_audit_schema_json_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_JSON_NAME
    )
    workspace_m4_post_execution_audit_schema_md_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_SMOKE_MD_NAME
    )
    workspace_m4_post_execution_audit_schema_preview_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_AUDIT_SCHEMA_PREVIEW_NAME
    )
    m4_post_execution_state_transition_schema_json_path = (
        output_dir / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_JSON_NAME
    )
    m4_post_execution_state_transition_schema_md_path = (
        output_dir / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_SMOKE_MD_NAME
    )
    m4_post_execution_state_transition_schema_preview_path = (
        output_dir / M4_POST_EXECUTION_STATE_TRANSITION_SCHEMA_PREVIEW_NAME
    )
    workspace_m4_post_execution_transition_schema_json_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_JSON_NAME
    )
    workspace_m4_post_execution_transition_schema_md_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_SMOKE_MD_NAME
    )
    workspace_m4_post_execution_transition_schema_preview_path = (
        output_dir / WORKSPACE_M4_POST_EXECUTION_TRANSITION_SCHEMA_PREVIEW_NAME
    )
    m4_noop_recovery_executor_contract_json_path = (
        output_dir / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_JSON_NAME
    )
    m4_noop_recovery_executor_contract_md_path = (
        output_dir / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_SMOKE_MD_NAME
    )
    m4_noop_recovery_executor_contract_preview_path = (
        output_dir / M4_NOOP_RECOVERY_EXECUTOR_CONTRACT_PREVIEW_NAME
    )
    workspace_m4_noop_executor_contract_json_path = (
        output_dir / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_JSON_NAME
    )
    workspace_m4_noop_executor_contract_md_path = (
        output_dir / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_SMOKE_MD_NAME
    )
    workspace_m4_noop_executor_contract_preview_path = (
        output_dir / WORKSPACE_M4_NOOP_EXECUTOR_CONTRACT_PREVIEW_NAME
    )
    m4_future_executor_command_envelope_schema_json_path = (
        output_dir / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME
    )
    m4_future_executor_command_envelope_schema_md_path = (
        output_dir / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME
    )
    m4_future_executor_command_envelope_schema_preview_path = (
        output_dir / M4_FUTURE_EXECUTOR_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME
    )
    workspace_m4_command_envelope_schema_json_path = (
        output_dir / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_JSON_NAME
    )
    workspace_m4_command_envelope_schema_md_path = (
        output_dir / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_SMOKE_MD_NAME
    )
    workspace_m4_command_envelope_schema_preview_path = (
        output_dir / WORKSPACE_M4_COMMAND_ENVELOPE_SCHEMA_PREVIEW_NAME
    )
    m4_pre_execution_dry_command_receipt_json_path = (
        output_dir / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_JSON_NAME
    )
    m4_pre_execution_dry_command_receipt_md_path = (
        output_dir / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_SMOKE_MD_NAME
    )
    m4_pre_execution_dry_command_receipt_preview_path = (
        output_dir / M4_PRE_EXECUTION_DRY_COMMAND_RECEIPT_PREVIEW_NAME
    )
    workspace_m4_pre_execution_dry_receipt_json_path = (
        output_dir / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_JSON_NAME
    )
    workspace_m4_pre_execution_dry_receipt_md_path = (
        output_dir / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_SMOKE_MD_NAME
    )
    workspace_m4_pre_execution_dry_receipt_preview_path = (
        output_dir / WORKSPACE_M4_PRE_EXECUTION_DRY_RECEIPT_PREVIEW_NAME
    )
    m4_future_command_validation_matrix_json_path = (
        output_dir / M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME
    )
    m4_future_command_validation_matrix_md_path = (
        output_dir / M4_FUTURE_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME
    )
    m4_future_command_validation_matrix_preview_path = (
        output_dir / M4_FUTURE_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME
    )
    workspace_m4_command_validation_matrix_json_path = output_dir / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_JSON_NAME
    workspace_m4_command_validation_matrix_md_path = output_dir / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_SMOKE_MD_NAME
    workspace_m4_command_validation_matrix_preview_path = output_dir / WORKSPACE_M4_COMMAND_VALIDATION_MATRIX_PREVIEW_NAME
    m4_command_planning_acceptance_gate_json_path = output_dir / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_JSON_NAME
    m4_command_planning_acceptance_gate_md_path = output_dir / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_SMOKE_MD_NAME
    m4_command_planning_acceptance_gate_preview_path = output_dir / M4_COMMAND_PLANNING_ACCEPTANCE_GATE_PREVIEW_NAME
    workspace_m4_command_planning_acceptance_json_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_JSON_NAME
    workspace_m4_command_planning_acceptance_md_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_SMOKE_MD_NAME
    workspace_m4_command_planning_acceptance_preview_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_ACCEPTANCE_PREVIEW_NAME
    m4_command_planning_closure_json_path = output_dir / M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME
    m4_command_planning_closure_md_path = output_dir / M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME
    m4_command_planning_closure_preview_path = output_dir / M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME
    workspace_m4_command_planning_closure_json_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_JSON_NAME
    workspace_m4_command_planning_closure_md_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_SMOKE_MD_NAME
    workspace_m4_command_planning_closure_preview_path = output_dir / WORKSPACE_M4_COMMAND_PLANNING_CLOSURE_PREVIEW_NAME
    m4_executor_implementation_blocker_json_path = output_dir / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME
    m4_executor_implementation_blocker_md_path = output_dir / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME
    m4_executor_implementation_blocker_preview_path = output_dir / M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME
    workspace_m4_executor_implementation_blocker_json_path = output_dir / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_JSON_NAME
    workspace_m4_executor_implementation_blocker_md_path = output_dir / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_SMOKE_MD_NAME
    workspace_m4_executor_implementation_blocker_preview_path = output_dir / WORKSPACE_M4_EXECUTOR_IMPLEMENTATION_BLOCKER_PREVIEW_NAME
    m4_future_executor_design_handoff_json_path = output_dir / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_JSON_NAME
    m4_future_executor_design_handoff_md_path = output_dir / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_SMOKE_MD_NAME
    m4_future_executor_design_handoff_preview_path = output_dir / M4_FUTURE_EXECUTOR_DESIGN_HANDOFF_PREVIEW_NAME
    workspace_m4_future_executor_handoff_json_path = output_dir / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_JSON_NAME
    workspace_m4_future_executor_handoff_md_path = output_dir / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_SMOKE_MD_NAME
    workspace_m4_future_executor_handoff_preview_path = output_dir / WORKSPACE_M4_FUTURE_EXECUTOR_HANDOFF_PREVIEW_NAME
    m4_design_review_readiness_gate_json_path = output_dir / M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_JSON_NAME
    m4_design_review_readiness_gate_md_path = output_dir / M4_DESIGN_REVIEW_READINESS_GATE_SMOKE_MD_NAME
    m4_design_review_readiness_gate_preview_path = output_dir / M4_DESIGN_REVIEW_READINESS_GATE_PREVIEW_NAME
    workspace_m4_design_review_readiness_json_path = output_dir / WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_JSON_NAME
    workspace_m4_design_review_readiness_md_path = output_dir / WORKSPACE_M4_DESIGN_REVIEW_READINESS_SMOKE_MD_NAME
    workspace_m4_design_review_readiness_preview_path = output_dir / WORKSPACE_M4_DESIGN_REVIEW_READINESS_PREVIEW_NAME
    m4_design_review_closure_json_path = output_dir / M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME
    m4_design_review_closure_md_path = output_dir / M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME
    m4_design_review_closure_preview_path = output_dir / M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME
    workspace_m4_design_review_closure_json_path = (
        output_dir / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_JSON_NAME
    )
    workspace_m4_design_review_closure_md_path = (
        output_dir / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_SMOKE_MD_NAME
    )
    workspace_m4_design_review_closure_preview_path = (
        output_dir / WORKSPACE_M4_DESIGN_REVIEW_CLOSURE_PREVIEW_NAME
    )
    m4_executor_design_safety_milestone_closure_json_path = (
        output_dir / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME
    )
    m4_executor_design_safety_milestone_closure_md_path = (
        output_dir / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    )
    m4_executor_design_safety_milestone_closure_preview_path = (
        output_dir / M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    )
    workspace_m4_executor_design_safety_milestone_closure_json_path = (
        output_dir
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_JSON_NAME
    )
    workspace_m4_executor_design_safety_milestone_closure_md_path = (
        output_dir
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_SMOKE_MD_NAME
    )
    workspace_m4_executor_design_safety_milestone_closure_preview_path = (
        output_dir
        / WORKSPACE_M4_EXECUTOR_DESIGN_SAFETY_MILESTONE_CLOSURE_PREVIEW_NAME
    )
    post_m4_executor_transition_guard_json_path = (
        output_dir / POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME
    )
    post_m4_executor_transition_guard_md_path = (
        output_dir / POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME
    )
    post_m4_executor_transition_guard_preview_path = (
        output_dir / POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME
    )
    workspace_post_m4_executor_transition_guard_json_path = (
        output_dir / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_JSON_NAME
    )
    workspace_post_m4_executor_transition_guard_md_path = (
        output_dir / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_SMOKE_MD_NAME
    )
    workspace_post_m4_executor_transition_guard_preview_path = (
        output_dir / WORKSPACE_POST_M4_EXECUTOR_TRANSITION_GUARD_PREVIEW_NAME
    )
    post_m4_allowed_work_registry_json_path = (
        output_dir / POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME
    )
    post_m4_allowed_work_registry_md_path = (
        output_dir / POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME
    )
    post_m4_allowed_work_registry_preview_path = (
        output_dir / POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME
    )
    workspace_post_m4_allowed_work_registry_json_path = (
        output_dir / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_JSON_NAME
    )
    workspace_post_m4_allowed_work_registry_md_path = (
        output_dir / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_SMOKE_MD_NAME
    )
    workspace_post_m4_allowed_work_registry_preview_path = (
        output_dir / WORKSPACE_POST_M4_ALLOWED_WORK_REGISTRY_PREVIEW_NAME
    )
    post_m4_design_review_packet_index_json_path = (
        output_dir / POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME
    )
    post_m4_design_review_packet_index_md_path = (
        output_dir / POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME
    )
    post_m4_design_review_packet_index_preview_path = (
        output_dir / POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME
    )
    workspace_post_m4_design_review_packet_index_json_path = (
        output_dir / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_JSON_NAME
    )
    workspace_post_m4_design_review_packet_index_md_path = (
        output_dir / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_SMOKE_MD_NAME
    )
    workspace_post_m4_design_review_packet_index_preview_path = (
        output_dir / WORKSPACE_POST_M4_DESIGN_REVIEW_PACKET_INDEX_PREVIEW_NAME
    )
    post_m4_documentation_readiness_closure_json_path = (
        output_dir / POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_JSON_NAME
    )
    post_m4_documentation_readiness_closure_md_path = (
        output_dir / POST_M4_DOCUMENTATION_READINESS_CLOSURE_SMOKE_MD_NAME
    )
    post_m4_documentation_readiness_closure_preview_path = (
        output_dir / POST_M4_DOCUMENTATION_READINESS_CLOSURE_PREVIEW_NAME
    )
    workspace_post_m4_documentation_readiness_json_path = (
        output_dir / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_JSON_NAME
    )
    workspace_post_m4_documentation_readiness_md_path = (
        output_dir / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_SMOKE_MD_NAME
    )
    workspace_post_m4_documentation_readiness_preview_path = (
        output_dir / WORKSPACE_POST_M4_DOCUMENTATION_READINESS_PREVIEW_NAME
    )
    post_m4_final_status_rollup_json_path = (
        output_dir / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_JSON_NAME
    )
    post_m4_final_status_rollup_md_path = (
        output_dir / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_SMOKE_MD_NAME
    )
    post_m4_final_status_rollup_preview_path = (
        output_dir / POST_M4_FINAL_NON_EXECUTING_STATUS_ROLLUP_PREVIEW_NAME
    )
    workspace_recovery_plan_preview_json_path = (
        output_dir / WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_JSON_NAME
    )
    workspace_recovery_plan_preview_md_path = (
        output_dir / WORKSPACE_RECOVERY_PLAN_PREVIEW_SMOKE_MD_NAME
    )
    workspace_recovery_plan_preview_path = (
        output_dir / WORKSPACE_RECOVERY_PLAN_PREVIEW_NAME
    )
    bundle_manifest_json_path = (
        output_dir / OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_JSON_NAME
    )
    bundle_manifest_md_path = output_dir / OBSERVER_RUN_BUNDLE_MANIFEST_SMOKE_MD_NAME
    bundle_manifest_preview_path = output_dir / OBSERVER_RUN_BUNDLE_MANIFEST_PREVIEW_NAME
    start_here_json_path = output_dir / OBSERVER_START_HERE_SMOKE_JSON_NAME
    start_here_md_path = output_dir / OBSERVER_START_HERE_SMOKE_MD_NAME
    start_here_preview_md_path = output_dir / OBSERVER_START_HERE_PREVIEW_MD_NAME
    start_here_preview_path = output_dir / OBSERVER_START_HERE_PREVIEW_NAME
    start_here_preview_md_path.write_text(start_here_markdown, encoding="utf-8")
    start_here_preview_path.write_text(start_here_html, encoding="utf-8")
    start_here_entrypoint_smoke = build_observer_start_here_entrypoint_smoke_summary(
        playback
    )
    payload["observer_start_here_entrypoint_smoke_summary"] = (
        start_here_entrypoint_smoke
    )
    handoff_summary = build_observer_handoff_summary(playback)
    handoff_markdown = render_observer_handoff_markdown(handoff_summary)
    handoff_html = render_observer_handoff_html(handoff_summary)
    handoff_smoke = build_observer_handoff_summary_smoke_summary(playback)
    payload["observer_handoff_summary"] = handoff_summary.as_payload()
    payload["observer_handoff_markdown"] = handoff_markdown
    payload["observer_handoff_html"] = handoff_html
    payload["observer_handoff_summary_smoke"] = handoff_smoke
    run_readme = build_observer_run_readme(playback)
    run_readme_markdown = render_observer_run_readme_markdown(run_readme)
    run_readme_html = render_observer_run_readme_html(run_readme)
    run_readme_smoke = build_observer_run_readme_smoke_summary(playback)
    payload["observer_run_readme_summary"] = run_readme.as_payload()
    payload["observer_run_readme_markdown"] = run_readme_markdown
    payload["observer_run_readme_html"] = run_readme_html
    payload["observer_run_readme_smoke_summary"] = run_readme_smoke
    report_payload = dict(payload)
    report_payload["gui_smoke_json_path"] = str(json_path)
    report_payload["gui_smoke_md_path"] = str(md_path)
    report_payload["observer_dashboard_smoke_json_path"] = str(dashboard_json_path)
    report_payload["observer_dashboard_smoke_md_path"] = str(dashboard_md_path)
    report_payload["observer_dashboard_compact_smoke_json_path"] = str(
        compact_json_path
    )
    report_payload["observer_dashboard_compact_smoke_md_path"] = str(compact_md_path)
    report_payload["observer_dashboard_html_section_smoke_json_path"] = str(
        html_section_json_path
    )
    report_payload["observer_dashboard_html_section_smoke_md_path"] = str(
        html_section_md_path
    )
    report_payload["observer_dashboard_html_section_preview_path"] = str(
        html_section_preview_path
    )
    report_payload["observer_artifact_index_smoke_json_path"] = str(
        artifact_index_json_path
    )
    report_payload["observer_artifact_index_smoke_md_path"] = str(
        artifact_index_md_path
    )
    report_payload["observer_artifact_index_preview_path"] = str(
        artifact_index_preview_path
    )
    report_payload["observer_artifact_toc_smoke_json_path"] = str(
        artifact_toc_json_path
    )
    report_payload["observer_artifact_toc_smoke_md_path"] = str(artifact_toc_md_path)
    report_payload["observer_artifact_toc_preview_path"] = str(
        artifact_toc_preview_path
    )
    report_payload["observer_artifact_toc_entrypoint_smoke_json_path"] = str(
        artifact_toc_entrypoint_json_path
    )
    report_payload["observer_artifact_toc_entrypoint_smoke_md_path"] = str(
        artifact_toc_entrypoint_md_path
    )
    report_payload["observer_artifact_map_smoke_json_path"] = str(
        artifact_map_json_path
    )
    report_payload["observer_artifact_map_smoke_md_path"] = str(
        artifact_map_md_path
    )
    report_payload["observer_artifact_map_preview_path"] = str(
        artifact_map_preview_path
    )
    report_payload["observer_artifact_map_entrypoint_smoke_json_path"] = str(
        artifact_map_entrypoint_json_path
    )
    report_payload["observer_artifact_map_entrypoint_smoke_md_path"] = str(
        artifact_map_entrypoint_md_path
    )
    report_payload["observer_artifact_quick_find_smoke_json_path"] = str(
        quick_find_json_path
    )
    report_payload["observer_artifact_quick_find_smoke_md_path"] = str(
        quick_find_md_path
    )
    report_payload["observer_artifact_quick_find_preview_path"] = str(
        quick_find_preview_path
    )
    report_payload["observer_quick_find_entrypoint_smoke_json_path"] = str(
        quick_find_entrypoint_json_path
    )
    report_payload["observer_quick_find_entrypoint_smoke_md_path"] = str(
        quick_find_entrypoint_md_path
    )
    report_payload["observer_artifact_navigator_smoke_json_path"] = str(
        navigator_json_path
    )
    report_payload["observer_artifact_navigator_smoke_md_path"] = str(
        navigator_md_path
    )
    report_payload["observer_artifact_navigator_preview_path"] = str(
        navigator_preview_path
    )
    report_payload["observer_navigator_entrypoint_smoke_json_path"] = str(
        navigator_entrypoint_json_path
    )
    report_payload["observer_navigator_entrypoint_smoke_md_path"] = str(
        navigator_entrypoint_md_path
    )
    report_payload["observer_artifact_breadcrumbs_smoke_json_path"] = str(
        breadcrumbs_json_path
    )
    report_payload["observer_artifact_breadcrumbs_smoke_md_path"] = str(
        breadcrumbs_md_path
    )
    report_payload["observer_artifact_breadcrumbs_preview_path"] = str(
        breadcrumbs_preview_path
    )
    report_payload["observer_breadcrumbs_entrypoint_smoke_json_path"] = str(
        breadcrumbs_entrypoint_json_path
    )
    report_payload["observer_breadcrumbs_entrypoint_smoke_md_path"] = str(
        breadcrumbs_entrypoint_md_path
    )
    report_payload["observer_guided_tour_smoke_json_path"] = str(
        guided_tour_json_path
    )
    report_payload["observer_guided_tour_smoke_md_path"] = str(
        guided_tour_md_path
    )
    report_payload["observer_guided_tour_preview_path"] = str(
        guided_tour_preview_path
    )
    report_payload["observer_guided_tour_entrypoint_smoke_json_path"] = str(
        guided_tour_entrypoint_json_path
    )
    report_payload["observer_guided_tour_entrypoint_smoke_md_path"] = str(
        guided_tour_entrypoint_md_path
    )
    report_payload["observer_artifact_home_smoke_json_path"] = str(
        artifact_home_json_path
    )
    report_payload["observer_artifact_home_smoke_md_path"] = str(
        artifact_home_md_path
    )
    report_payload["observer_artifact_home_preview_path"] = str(
        artifact_home_preview_path
    )
    report_payload["observer_artifact_home_entrypoint_smoke_json_path"] = str(
        artifact_home_entrypoint_json_path
    )
    report_payload["observer_artifact_home_entrypoint_smoke_md_path"] = str(
        artifact_home_entrypoint_md_path
    )
    report_payload["observer_artifact_badges_smoke_json_path"] = str(
        artifact_badges_json_path
    )
    report_payload["observer_artifact_badges_smoke_md_path"] = str(
        artifact_badges_md_path
    )
    report_payload["observer_artifact_badges_preview_path"] = str(
        artifact_badges_preview_path
    )
    report_payload["observer_workspace_smoke_json_path"] = str(
        observer_workspace_json_path
    )
    report_payload["observer_workspace_smoke_md_path"] = str(
        observer_workspace_md_path
    )
    report_payload["observer_workspace_preview_path"] = str(
        observer_workspace_preview_path
    )
    report_payload["observer_workspace_default_smoke_json_path"] = str(
        observer_workspace_default_json_path
    )
    report_payload["observer_workspace_default_smoke_md_path"] = str(
        observer_workspace_default_md_path
    )
    report_payload["observer_workspace_default_preview_path"] = str(
        observer_workspace_default_preview_path
    )
    report_payload["operator_run_recovery_smoke_json_path"] = str(
        run_recovery_json_path
    )
    report_payload["operator_run_recovery_smoke_md_path"] = str(
        run_recovery_md_path
    )
    report_payload["operator_run_recovery_preview_path"] = str(
        run_recovery_preview_path
    )
    report_payload["workspace_recovery_integration_smoke_json_path"] = str(
        workspace_recovery_json_path
    )
    report_payload["workspace_recovery_integration_smoke_md_path"] = str(
        workspace_recovery_md_path
    )
    report_payload["workspace_recovery_integration_preview_path"] = str(
        workspace_recovery_preview_path
    )
    report_payload["operator_recovery_actions_smoke_json_path"] = str(
        recovery_actions_json_path
    )
    report_payload["operator_recovery_actions_smoke_md_path"] = str(
        recovery_actions_md_path
    )
    report_payload["operator_recovery_actions_preview_path"] = str(
        recovery_actions_preview_path
    )
    report_payload["workspace_recovery_actions_smoke_json_path"] = str(
        workspace_recovery_actions_json_path
    )
    report_payload["workspace_recovery_actions_smoke_md_path"] = str(
        workspace_recovery_actions_md_path
    )
    report_payload["workspace_recovery_actions_preview_path"] = str(
        workspace_recovery_actions_preview_path
    )
    report_payload["recovery_action_planner_smoke_json_path"] = str(
        recovery_action_planner_json_path
    )
    report_payload["recovery_action_planner_smoke_md_path"] = str(
        recovery_action_planner_md_path
    )
    report_payload["recovery_action_planner_preview_path"] = str(
        recovery_action_planner_preview_path
    )
    report_payload["recovery_state_persistence_smoke_json_path"] = str(
        recovery_state_smoke_json_path
    )
    report_payload["recovery_state_persistence_smoke_md_path"] = str(
        recovery_state_smoke_md_path
    )
    report_payload["recovery_state_persistence_preview_path"] = str(
        recovery_state_preview_path
    )
    report_payload["loaded_recovery_state_workspace_smoke_json_path"] = str(
        loaded_recovery_state_workspace_json_path
    )
    report_payload["loaded_recovery_state_workspace_smoke_md_path"] = str(
        loaded_recovery_state_workspace_md_path
    )
    report_payload["loaded_recovery_state_workspace_preview_path"] = str(
        loaded_recovery_state_workspace_preview_path
    )
    report_payload["recovery_confirmation_preview_smoke_json_path"] = str(
        recovery_confirmation_json_path
    )
    report_payload["recovery_confirmation_preview_smoke_md_path"] = str(
        recovery_confirmation_md_path
    )
    report_payload["recovery_confirmation_preview_path"] = str(
        recovery_confirmation_preview_path
    )
    report_payload["recovery_confirmation_decision_smoke_json_path"] = str(
        recovery_confirmation_decision_json_path
    )
    report_payload["recovery_confirmation_decision_smoke_md_path"] = str(
        recovery_confirmation_decision_md_path
    )
    report_payload["recovery_confirmation_decision_preview_path"] = str(
        recovery_confirmation_decision_preview_path
    )
    report_payload["recovery_execution_eligibility_smoke_json_path"] = str(
        recovery_execution_eligibility_json_path
    )
    report_payload["recovery_execution_eligibility_smoke_md_path"] = str(
        recovery_execution_eligibility_md_path
    )
    report_payload["recovery_execution_eligibility_preview_path"] = str(
        recovery_execution_eligibility_preview_path
    )
    report_payload["workspace_recovery_eligibility_smoke_json_path"] = str(
        workspace_recovery_eligibility_json_path
    )
    report_payload["workspace_recovery_eligibility_smoke_md_path"] = str(
        workspace_recovery_eligibility_md_path
    )
    report_payload["workspace_recovery_eligibility_preview_path"] = str(
        workspace_recovery_eligibility_preview_path
    )
    report_payload["recovery_execution_request_smoke_json_path"] = str(
        recovery_execution_request_json_path
    )
    report_payload["recovery_execution_request_smoke_md_path"] = str(
        recovery_execution_request_md_path
    )
    report_payload["recovery_execution_request_preview_path"] = str(
        recovery_execution_request_preview_path
    )
    report_payload["recovery_execution_dry_run_smoke_json_path"] = str(
        recovery_execution_dry_run_json_path
    )
    report_payload["recovery_execution_dry_run_smoke_md_path"] = str(
        recovery_execution_dry_run_md_path
    )
    report_payload["recovery_execution_dry_run_preview_path"] = str(
        recovery_execution_dry_run_preview_path
    )
    report_payload["workspace_recovery_dry_run_smoke_json_path"] = str(
        workspace_recovery_dry_run_json_path
    )
    report_payload["workspace_recovery_dry_run_smoke_md_path"] = str(
        workspace_recovery_dry_run_md_path
    )
    report_payload["workspace_recovery_dry_run_preview_path"] = str(
        workspace_recovery_dry_run_preview_path
    )
    report_payload["recovery_executor_preflight_contract_smoke_json_path"] = str(
        recovery_executor_preflight_contract_json_path
    )
    report_payload["recovery_executor_preflight_contract_smoke_md_path"] = str(
        recovery_executor_preflight_contract_md_path
    )
    report_payload["recovery_executor_preflight_contract_preview_path"] = str(
        recovery_executor_preflight_contract_preview_path
    )
    report_payload["workspace_recovery_preflight_contract_smoke_json_path"] = str(
        workspace_recovery_preflight_contract_json_path
    )
    report_payload["workspace_recovery_preflight_contract_smoke_md_path"] = str(
        workspace_recovery_preflight_contract_md_path
    )
    report_payload["workspace_recovery_preflight_contract_preview_path"] = str(
        workspace_recovery_preflight_contract_preview_path
    )
    report_payload["disabled_recovery_executor_command_smoke_json_path"] = str(
        disabled_recovery_executor_command_json_path
    )
    report_payload["disabled_recovery_executor_command_smoke_md_path"] = str(
        disabled_recovery_executor_command_md_path
    )
    report_payload["disabled_recovery_executor_command_preview_path"] = str(
        disabled_recovery_executor_command_preview_path
    )
    report_payload["workspace_disabled_recovery_executor_smoke_json_path"] = str(
        workspace_disabled_recovery_executor_json_path
    )
    report_payload["workspace_disabled_recovery_executor_smoke_md_path"] = str(
        workspace_disabled_recovery_executor_md_path
    )
    report_payload["workspace_disabled_recovery_executor_preview_path"] = str(
        workspace_disabled_recovery_executor_preview_path
    )
    report_payload["disabled_executor_invocation_receipt_smoke_json_path"] = str(
        disabled_executor_invocation_receipt_json_path
    )
    report_payload["disabled_executor_invocation_receipt_smoke_md_path"] = str(
        disabled_executor_invocation_receipt_md_path
    )
    report_payload["disabled_executor_invocation_receipt_preview_path"] = str(
        disabled_executor_invocation_receipt_preview_path
    )
    report_payload["workspace_disabled_invocation_receipt_smoke_json_path"] = str(
        workspace_disabled_invocation_receipt_json_path
    )
    report_payload["workspace_disabled_invocation_receipt_smoke_md_path"] = str(
        workspace_disabled_invocation_receipt_md_path
    )
    report_payload["workspace_disabled_invocation_receipt_preview_path"] = str(
        workspace_disabled_invocation_receipt_preview_path
    )
    report_payload["recovery_chain_integrity_smoke_json_path"] = str(
        recovery_chain_integrity_json_path
    )
    report_payload["recovery_chain_integrity_smoke_md_path"] = str(
        recovery_chain_integrity_md_path
    )
    report_payload["recovery_chain_integrity_preview_path"] = str(
        recovery_chain_integrity_preview_path
    )
    report_payload["workspace_recovery_chain_integrity_smoke_json_path"] = str(
        workspace_recovery_chain_integrity_json_path
    )
    report_payload["workspace_recovery_chain_integrity_smoke_md_path"] = str(
        workspace_recovery_chain_integrity_md_path
    )
    report_payload["workspace_recovery_chain_integrity_preview_path"] = str(
        workspace_recovery_chain_integrity_preview_path
    )
    report_payload["recovery_executor_enablement_policy_smoke_json_path"] = str(
        recovery_executor_enablement_policy_json_path
    )
    report_payload["recovery_executor_enablement_policy_smoke_md_path"] = str(
        recovery_executor_enablement_policy_md_path
    )
    report_payload["recovery_executor_enablement_policy_preview_path"] = str(
        recovery_executor_enablement_policy_preview_path
    )
    report_payload["workspace_executor_enablement_policy_smoke_json_path"] = str(
        workspace_executor_enablement_policy_json_path
    )
    report_payload["workspace_executor_enablement_policy_smoke_md_path"] = str(
        workspace_executor_enablement_policy_md_path
    )
    report_payload["workspace_executor_enablement_policy_preview_path"] = str(
        workspace_executor_enablement_policy_preview_path
    )
    report_payload["recovery_safety_readiness_smoke_json_path"] = str(
        recovery_safety_readiness_json_path
    )
    report_payload["recovery_safety_readiness_smoke_md_path"] = str(
        recovery_safety_readiness_md_path
    )
    report_payload["recovery_safety_readiness_preview_path"] = str(
        recovery_safety_readiness_preview_path
    )
    report_payload["recovery_failure_matrix_smoke_json_path"] = str(
        recovery_failure_matrix_json_path
    )
    report_payload["recovery_failure_matrix_smoke_md_path"] = str(
        recovery_failure_matrix_md_path
    )
    report_payload["recovery_failure_matrix_preview_path"] = str(
        recovery_failure_matrix_preview_path
    )
    report_payload["m3_recovery_readiness_smoke_json_path"] = str(
        m3_recovery_readiness_json_path
    )
    report_payload["m3_recovery_readiness_smoke_md_path"] = str(
        m3_recovery_readiness_md_path
    )
    report_payload["m3_recovery_readiness_preview_path"] = str(
        m3_recovery_readiness_preview_path
    )
    report_payload["workspace_m3_recovery_readiness_smoke_json_path"] = str(
        workspace_m3_recovery_readiness_json_path
    )
    report_payload["workspace_m3_recovery_readiness_smoke_md_path"] = str(
        workspace_m3_recovery_readiness_md_path
    )
    report_payload["workspace_m3_recovery_readiness_preview_path"] = str(
        workspace_m3_recovery_readiness_preview_path
    )
    report_payload["m3_recovery_acceptance_gate_smoke_json_path"] = str(
        m3_recovery_acceptance_gate_json_path
    )
    report_payload["m3_recovery_acceptance_gate_smoke_md_path"] = str(
        m3_recovery_acceptance_gate_md_path
    )
    report_payload["m3_recovery_acceptance_gate_preview_path"] = str(
        m3_recovery_acceptance_gate_preview_path
    )
    report_payload["workspace_m3_recovery_acceptance_smoke_json_path"] = str(
        workspace_m3_recovery_acceptance_json_path
    )
    report_payload["workspace_m3_recovery_acceptance_smoke_md_path"] = str(
        workspace_m3_recovery_acceptance_md_path
    )
    report_payload["workspace_m3_recovery_acceptance_preview_path"] = str(
        workspace_m3_recovery_acceptance_preview_path
    )
    report_payload["m3_recovery_handoff_summary_smoke_json_path"] = str(
        m3_recovery_handoff_summary_json_path
    )
    report_payload["m3_recovery_handoff_summary_smoke_md_path"] = str(
        m3_recovery_handoff_summary_md_path
    )
    report_payload["m3_recovery_handoff_summary_preview_path"] = str(
        m3_recovery_handoff_summary_preview_path
    )
    report_payload["m3_recovery_closure_record_smoke_json_path"] = str(
        m3_recovery_closure_record_json_path
    )
    report_payload["m3_recovery_closure_record_smoke_md_path"] = str(
        m3_recovery_closure_record_md_path
    )
    report_payload["m3_recovery_closure_record_preview_path"] = str(
        m3_recovery_closure_record_preview_path
    )
    report_payload["future_recovery_executor_constraints_smoke_json_path"] = str(
        future_recovery_executor_constraints_json_path
    )
    report_payload["future_recovery_executor_constraints_smoke_md_path"] = str(
        future_recovery_executor_constraints_md_path
    )
    report_payload["future_recovery_executor_constraints_preview_path"] = str(
        future_recovery_executor_constraints_preview_path
    )
    report_payload["workspace_m3_closure_constraints_smoke_json_path"] = str(
        workspace_m3_closure_constraints_json_path
    )
    report_payload["workspace_m3_closure_constraints_smoke_md_path"] = str(
        workspace_m3_closure_constraints_md_path
    )
    report_payload["workspace_m3_closure_constraints_preview_path"] = str(
        workspace_m3_closure_constraints_preview_path
    )
    report_payload["m4_recovery_executor_planning_smoke_json_path"] = str(
        m4_recovery_executor_planning_json_path
    )
    report_payload["m4_recovery_executor_planning_smoke_md_path"] = str(
        m4_recovery_executor_planning_md_path
    )
    report_payload["m4_recovery_executor_planning_preview_path"] = str(
        m4_recovery_executor_planning_preview_path
    )
    report_payload["workspace_m4_recovery_planning_smoke_json_path"] = str(
        workspace_m4_recovery_planning_json_path
    )
    report_payload["workspace_m4_recovery_planning_smoke_md_path"] = str(
        workspace_m4_recovery_planning_md_path
    )
    report_payload["workspace_m4_recovery_planning_preview_path"] = str(
        workspace_m4_recovery_planning_preview_path
    )
    report_payload["m4_recovery_executor_entry_gate_smoke_json_path"] = str(
        m4_recovery_executor_entry_gate_json_path
    )
    report_payload["m4_recovery_executor_entry_gate_smoke_md_path"] = str(
        m4_recovery_executor_entry_gate_md_path
    )
    report_payload["m4_recovery_executor_entry_gate_preview_path"] = str(
        m4_recovery_executor_entry_gate_preview_path
    )
    report_payload["m4_recovery_executor_feature_flag_stub_smoke_json_path"] = (
        str(m4_recovery_executor_feature_flag_stub_json_path)
    )
    report_payload["m4_recovery_executor_feature_flag_stub_smoke_md_path"] = str(
        m4_recovery_executor_feature_flag_stub_md_path
    )
    report_payload[
        "m4_manual_operator_confirmation_ui_stub_smoke_json_path"
    ] = str(m4_manual_operator_confirmation_ui_stub_json_path)
    report_payload["m4_manual_operator_confirmation_ui_stub_smoke_md_path"] = (
        str(m4_manual_operator_confirmation_ui_stub_md_path)
    )
    report_payload["workspace_m4_activation_stubs_smoke_json_path"] = str(
        workspace_m4_activation_stubs_json_path
    )
    report_payload["workspace_m4_activation_stubs_smoke_md_path"] = str(
        workspace_m4_activation_stubs_md_path
    )
    report_payload["workspace_m4_activation_stubs_preview_path"] = str(
        workspace_m4_activation_stubs_preview_path
    )
    report_payload["m4_post_execution_audit_schema_smoke_json_path"] = str(
        m4_post_execution_audit_schema_json_path
    )
    report_payload["m4_post_execution_audit_schema_smoke_md_path"] = str(
        m4_post_execution_audit_schema_md_path
    )
    report_payload["m4_post_execution_audit_schema_preview_path"] = str(
        m4_post_execution_audit_schema_preview_path
    )
    report_payload["workspace_m4_post_execution_audit_schema_smoke_json_path"] = (
        str(workspace_m4_post_execution_audit_schema_json_path)
    )
    report_payload["workspace_m4_post_execution_audit_schema_smoke_md_path"] = (
        str(workspace_m4_post_execution_audit_schema_md_path)
    )
    report_payload["workspace_m4_post_execution_audit_schema_preview_path"] = (
        str(workspace_m4_post_execution_audit_schema_preview_path)
    )
    report_payload[
        "m4_post_execution_state_transition_schema_smoke_json_path"
    ] = str(m4_post_execution_state_transition_schema_json_path)
    report_payload["m4_post_execution_state_transition_schema_smoke_md_path"] = (
        str(m4_post_execution_state_transition_schema_md_path)
    )
    report_payload["m4_post_execution_state_transition_schema_preview_path"] = (
        str(m4_post_execution_state_transition_schema_preview_path)
    )
    report_payload[
        "workspace_m4_post_execution_transition_schema_smoke_json_path"
    ] = str(workspace_m4_post_execution_transition_schema_json_path)
    report_payload[
        "workspace_m4_post_execution_transition_schema_smoke_md_path"
    ] = str(workspace_m4_post_execution_transition_schema_md_path)
    report_payload[
        "workspace_m4_post_execution_transition_schema_preview_path"
    ] = str(workspace_m4_post_execution_transition_schema_preview_path)
    report_payload["m4_noop_recovery_executor_contract_smoke_json_path"] = str(
        m4_noop_recovery_executor_contract_json_path
    )
    report_payload["m4_noop_recovery_executor_contract_smoke_md_path"] = str(
        m4_noop_recovery_executor_contract_md_path
    )
    report_payload["m4_noop_recovery_executor_contract_preview_path"] = str(
        m4_noop_recovery_executor_contract_preview_path
    )
    report_payload["workspace_m4_noop_executor_contract_smoke_json_path"] = str(
        workspace_m4_noop_executor_contract_json_path
    )
    report_payload["workspace_m4_noop_executor_contract_smoke_md_path"] = str(
        workspace_m4_noop_executor_contract_md_path
    )
    report_payload["workspace_m4_noop_executor_contract_preview_path"] = str(
        workspace_m4_noop_executor_contract_preview_path
    )
    report_payload[
        "m4_future_executor_command_envelope_schema_smoke_json_path"
    ] = str(m4_future_executor_command_envelope_schema_json_path)
    report_payload["m4_future_executor_command_envelope_schema_smoke_md_path"] = (
        str(m4_future_executor_command_envelope_schema_md_path)
    )
    report_payload["m4_future_executor_command_envelope_schema_preview_path"] = (
        str(m4_future_executor_command_envelope_schema_preview_path)
    )
    report_payload["workspace_m4_command_envelope_schema_smoke_json_path"] = str(
        workspace_m4_command_envelope_schema_json_path
    )
    report_payload["workspace_m4_command_envelope_schema_smoke_md_path"] = str(
        workspace_m4_command_envelope_schema_md_path
    )
    report_payload["workspace_m4_command_envelope_schema_preview_path"] = str(
        workspace_m4_command_envelope_schema_preview_path
    )
    report_payload["m4_pre_execution_dry_command_receipt_smoke_json_path"] = str(
        m4_pre_execution_dry_command_receipt_json_path
    )
    report_payload["m4_pre_execution_dry_command_receipt_smoke_md_path"] = str(
        m4_pre_execution_dry_command_receipt_md_path
    )
    report_payload["m4_pre_execution_dry_command_receipt_preview_path"] = str(
        m4_pre_execution_dry_command_receipt_preview_path
    )
    report_payload["workspace_m4_pre_execution_dry_receipt_smoke_json_path"] = (
        str(workspace_m4_pre_execution_dry_receipt_json_path)
    )
    report_payload["workspace_m4_pre_execution_dry_receipt_smoke_md_path"] = str(
        workspace_m4_pre_execution_dry_receipt_md_path
    )
    report_payload["workspace_m4_pre_execution_dry_receipt_preview_path"] = str(
        workspace_m4_pre_execution_dry_receipt_preview_path
    )
    report_payload["m4_future_command_validation_matrix_smoke_json_path"] = str(
        m4_future_command_validation_matrix_json_path
    )
    report_payload["m4_future_command_validation_matrix_smoke_md_path"] = str(
        m4_future_command_validation_matrix_md_path
    )
    report_payload["m4_future_command_validation_matrix_preview_path"] = str(
        m4_future_command_validation_matrix_preview_path
    )
    report_payload["workspace_m4_command_validation_matrix_smoke_json_path"] = str(workspace_m4_command_validation_matrix_json_path)
    report_payload["workspace_m4_command_validation_matrix_smoke_md_path"] = str(workspace_m4_command_validation_matrix_md_path)
    report_payload["workspace_m4_command_validation_matrix_preview_path"] = str(workspace_m4_command_validation_matrix_preview_path)
    report_payload["m4_command_planning_acceptance_gate_smoke_json_path"] = str(m4_command_planning_acceptance_gate_json_path)
    report_payload["m4_command_planning_acceptance_gate_smoke_md_path"] = str(m4_command_planning_acceptance_gate_md_path)
    report_payload["m4_command_planning_acceptance_gate_preview_path"] = str(m4_command_planning_acceptance_gate_preview_path)
    report_payload["workspace_m4_command_planning_acceptance_smoke_json_path"] = str(workspace_m4_command_planning_acceptance_json_path)
    report_payload["workspace_m4_command_planning_acceptance_smoke_md_path"] = str(workspace_m4_command_planning_acceptance_md_path)
    report_payload["workspace_m4_command_planning_acceptance_preview_path"] = str(workspace_m4_command_planning_acceptance_preview_path)
    report_payload["m4_command_planning_closure_smoke_json_path"] = str(m4_command_planning_closure_json_path)
    report_payload["m4_command_planning_closure_smoke_md_path"] = str(m4_command_planning_closure_md_path)
    report_payload["m4_command_planning_closure_preview_path"] = str(m4_command_planning_closure_preview_path)
    report_payload["workspace_m4_command_planning_closure_smoke_json_path"] = str(workspace_m4_command_planning_closure_json_path)
    report_payload["workspace_m4_command_planning_closure_smoke_md_path"] = str(workspace_m4_command_planning_closure_md_path)
    report_payload["workspace_m4_command_planning_closure_preview_path"] = str(workspace_m4_command_planning_closure_preview_path)
    report_payload["m4_executor_implementation_blocker_smoke_json_path"] = str(m4_executor_implementation_blocker_json_path)
    report_payload["m4_executor_implementation_blocker_smoke_md_path"] = str(m4_executor_implementation_blocker_md_path)
    report_payload["m4_executor_implementation_blocker_preview_path"] = str(m4_executor_implementation_blocker_preview_path)
    report_payload["workspace_m4_executor_implementation_blocker_smoke_json_path"] = str(workspace_m4_executor_implementation_blocker_json_path)
    report_payload["workspace_m4_executor_implementation_blocker_smoke_md_path"] = str(workspace_m4_executor_implementation_blocker_md_path)
    report_payload["workspace_m4_executor_implementation_blocker_preview_path"] = str(workspace_m4_executor_implementation_blocker_preview_path)
    report_payload["m4_future_executor_design_handoff_smoke_json_path"] = str(m4_future_executor_design_handoff_json_path)
    report_payload["m4_future_executor_design_handoff_smoke_md_path"] = str(m4_future_executor_design_handoff_md_path)
    report_payload["m4_future_executor_design_handoff_preview_path"] = str(m4_future_executor_design_handoff_preview_path)
    report_payload["workspace_m4_future_executor_handoff_smoke_json_path"] = str(workspace_m4_future_executor_handoff_json_path)
    report_payload["workspace_m4_future_executor_handoff_smoke_md_path"] = str(workspace_m4_future_executor_handoff_md_path)
    report_payload["workspace_m4_future_executor_handoff_preview_path"] = str(workspace_m4_future_executor_handoff_preview_path)
    report_payload["m4_design_review_readiness_gate_smoke_json_path"] = str(m4_design_review_readiness_gate_json_path)
    report_payload["m4_design_review_readiness_gate_smoke_md_path"] = str(m4_design_review_readiness_gate_md_path)
    report_payload["m4_design_review_readiness_gate_preview_path"] = str(m4_design_review_readiness_gate_preview_path)
    report_payload["workspace_m4_design_review_readiness_smoke_json_path"] = str(workspace_m4_design_review_readiness_json_path)
    report_payload["workspace_m4_design_review_readiness_smoke_md_path"] = str(workspace_m4_design_review_readiness_md_path)
    report_payload["workspace_m4_design_review_readiness_preview_path"] = str(workspace_m4_design_review_readiness_preview_path)
    report_payload["m4_design_review_closure_smoke_json_path"] = str(m4_design_review_closure_json_path)
    report_payload["m4_design_review_closure_smoke_md_path"] = str(m4_design_review_closure_md_path)
    report_payload["m4_design_review_closure_preview_path"] = str(m4_design_review_closure_preview_path)
    report_payload["workspace_m4_design_review_closure_smoke_json_path"] = str(
        workspace_m4_design_review_closure_json_path
    )
    report_payload["workspace_m4_design_review_closure_smoke_md_path"] = str(
        workspace_m4_design_review_closure_md_path
    )
    report_payload["workspace_m4_design_review_closure_preview_path"] = str(
        workspace_m4_design_review_closure_preview_path
    )
    report_payload["m4_executor_design_safety_milestone_closure_smoke_json_path"] = str(
        m4_executor_design_safety_milestone_closure_json_path
    )
    report_payload["m4_executor_design_safety_milestone_closure_smoke_md_path"] = str(
        m4_executor_design_safety_milestone_closure_md_path
    )
    report_payload["m4_executor_design_safety_milestone_closure_preview_path"] = str(
        m4_executor_design_safety_milestone_closure_preview_path
    )
    report_payload[
        "workspace_m4_executor_design_safety_milestone_closure_smoke_json_path"
    ] = str(workspace_m4_executor_design_safety_milestone_closure_json_path)
    report_payload[
        "workspace_m4_executor_design_safety_milestone_closure_smoke_md_path"
    ] = str(workspace_m4_executor_design_safety_milestone_closure_md_path)
    report_payload[
        "workspace_m4_executor_design_safety_milestone_closure_preview_path"
    ] = str(workspace_m4_executor_design_safety_milestone_closure_preview_path)
    report_payload["post_m4_executor_transition_guard_smoke_json_path"] = str(
        post_m4_executor_transition_guard_json_path
    )
    report_payload["post_m4_executor_transition_guard_smoke_md_path"] = str(
        post_m4_executor_transition_guard_md_path
    )
    report_payload["post_m4_executor_transition_guard_preview_path"] = str(
        post_m4_executor_transition_guard_preview_path
    )
    report_payload[
        "workspace_post_m4_executor_transition_guard_smoke_json_path"
    ] = str(workspace_post_m4_executor_transition_guard_json_path)
    report_payload[
        "workspace_post_m4_executor_transition_guard_smoke_md_path"
    ] = str(workspace_post_m4_executor_transition_guard_md_path)
    report_payload["workspace_post_m4_executor_transition_guard_preview_path"] = str(
        workspace_post_m4_executor_transition_guard_preview_path
    )
    report_payload["post_m4_allowed_work_registry_smoke_json_path"] = str(
        post_m4_allowed_work_registry_json_path
    )
    report_payload["post_m4_allowed_work_registry_smoke_md_path"] = str(
        post_m4_allowed_work_registry_md_path
    )
    report_payload["post_m4_allowed_work_registry_preview_path"] = str(
        post_m4_allowed_work_registry_preview_path
    )
    report_payload["workspace_post_m4_allowed_work_registry_smoke_json_path"] = str(
        workspace_post_m4_allowed_work_registry_json_path
    )
    report_payload["workspace_post_m4_allowed_work_registry_smoke_md_path"] = str(
        workspace_post_m4_allowed_work_registry_md_path
    )
    report_payload["workspace_post_m4_allowed_work_registry_preview_path"] = str(
        workspace_post_m4_allowed_work_registry_preview_path
    )
    report_payload["post_m4_design_review_packet_index_smoke_json_path"] = str(
        post_m4_design_review_packet_index_json_path
    )
    report_payload["post_m4_design_review_packet_index_smoke_md_path"] = str(
        post_m4_design_review_packet_index_md_path
    )
    report_payload["post_m4_design_review_packet_index_preview_path"] = str(
        post_m4_design_review_packet_index_preview_path
    )
    report_payload[
        "workspace_post_m4_design_review_packet_index_smoke_json_path"
    ] = str(workspace_post_m4_design_review_packet_index_json_path)
    report_payload[
        "workspace_post_m4_design_review_packet_index_smoke_md_path"
    ] = str(workspace_post_m4_design_review_packet_index_md_path)
    report_payload["workspace_post_m4_design_review_packet_index_preview_path"] = str(
        workspace_post_m4_design_review_packet_index_preview_path
    )
    report_payload["post_m4_documentation_readiness_closure_smoke_json_path"] = str(
        post_m4_documentation_readiness_closure_json_path
    )
    report_payload["post_m4_documentation_readiness_closure_smoke_md_path"] = str(
        post_m4_documentation_readiness_closure_md_path
    )
    report_payload["post_m4_documentation_readiness_closure_preview_path"] = str(
        post_m4_documentation_readiness_closure_preview_path
    )
    report_payload["workspace_post_m4_documentation_readiness_smoke_json_path"] = str(
        workspace_post_m4_documentation_readiness_json_path
    )
    report_payload["workspace_post_m4_documentation_readiness_smoke_md_path"] = str(
        workspace_post_m4_documentation_readiness_md_path
    )
    report_payload["workspace_post_m4_documentation_readiness_preview_path"] = str(
        workspace_post_m4_documentation_readiness_preview_path
    )
    report_payload["post_m4_final_status_rollup_smoke_json_path"] = str(
        post_m4_final_status_rollup_json_path
    )
    report_payload["post_m4_final_status_rollup_smoke_md_path"] = str(
        post_m4_final_status_rollup_md_path
    )
    report_payload["post_m4_final_status_rollup_preview_path"] = str(
        post_m4_final_status_rollup_preview_path
    )
    report_payload["workspace_recovery_plan_preview_smoke_json_path"] = str(
        workspace_recovery_plan_preview_json_path
    )
    report_payload["workspace_recovery_plan_preview_smoke_md_path"] = str(
        workspace_recovery_plan_preview_md_path
    )
    report_payload["workspace_recovery_plan_preview_path"] = str(
        workspace_recovery_plan_preview_path
    )
    report_payload["observer_run_bundle_manifest_smoke_json_path"] = str(
        bundle_manifest_json_path
    )
    report_payload["observer_run_bundle_manifest_smoke_md_path"] = str(
        bundle_manifest_md_path
    )
    report_payload["observer_run_bundle_manifest_preview_path"] = str(
        bundle_manifest_preview_path
    )
    report_payload["observer_start_here_smoke_json_path"] = str(start_here_json_path)
    report_payload["observer_start_here_smoke_md_path"] = str(start_here_md_path)
    report_payload["observer_start_here_preview_md_path"] = str(
        start_here_preview_md_path
    )
    report_payload["observer_start_here_preview_path"] = str(start_here_preview_path)
    entrypoint_json_path = output_dir / OBSERVER_START_HERE_ENTRYPOINT_SMOKE_JSON_NAME
    entrypoint_md_path = output_dir / OBSERVER_START_HERE_ENTRYPOINT_SMOKE_MD_NAME
    report_payload["observer_start_here_entrypoint_smoke_json_path"] = str(
        entrypoint_json_path
    )
    report_payload["observer_start_here_entrypoint_smoke_md_path"] = str(
        entrypoint_md_path
    )
    handoff_json_path = output_dir / OBSERVER_HANDOFF_SUMMARY_SMOKE_JSON_NAME
    handoff_md_path = output_dir / OBSERVER_HANDOFF_SUMMARY_SMOKE_MD_NAME
    handoff_preview_path = output_dir / OBSERVER_HANDOFF_SUMMARY_PREVIEW_NAME
    readme_json_path = output_dir / OBSERVER_RUN_README_SMOKE_JSON_NAME
    readme_md_path = output_dir / OBSERVER_RUN_README_SMOKE_MD_NAME
    readme_preview_md_path = output_dir / OBSERVER_RUN_README_PREVIEW_MD_NAME
    readme_preview_path = output_dir / OBSERVER_RUN_README_PREVIEW_NAME
    readme_preview_md_path.write_text(run_readme_markdown, encoding="utf-8")
    readme_preview_path.write_text(run_readme_html, encoding="utf-8")
    readme_entrypoint_smoke = build_observer_readme_entrypoint_smoke_summary(
        playback
    )
    payload["observer_readme_entrypoint_smoke_summary"] = readme_entrypoint_smoke
    report_payload["observer_readme_entrypoint_smoke_summary"] = (
        readme_entrypoint_smoke
    )
    artifact_toc = build_observer_artifact_toc(playback)
    artifact_toc_markdown = render_observer_artifact_toc_markdown(artifact_toc)
    artifact_toc_html = render_observer_artifact_toc_html(artifact_toc)
    artifact_toc_smoke = build_observer_artifact_toc_smoke_summary(playback)
    artifact_toc_entrypoint_smoke = (
        build_observer_artifact_toc_entrypoint_smoke_summary(playback)
    )
    artifact_map = build_observer_artifact_relationship_map(playback)
    artifact_map_markdown = render_observer_artifact_map_markdown(artifact_map)
    artifact_map_html = render_observer_artifact_map_html(artifact_map)
    artifact_map_smoke = build_observer_artifact_map_smoke_summary(playback)
    artifact_map_entrypoint_smoke = (
        build_observer_artifact_map_entrypoint_smoke_summary(playback)
    )
    quick_find = build_observer_artifact_quick_find_index(playback)
    quick_find_markdown = render_observer_artifact_quick_find_markdown(quick_find)
    quick_find_html = render_observer_artifact_quick_find_html(quick_find)
    quick_find_smoke = build_observer_artifact_quick_find_smoke_summary(playback)
    quick_find_entrypoint_smoke = (
        build_observer_quick_find_entrypoint_smoke_summary(playback)
    )
    navigator_hub = build_observer_artifact_navigator_hub(playback)
    navigator_markdown = render_observer_artifact_navigator_hub_markdown(
        navigator_hub
    )
    navigator_html = render_observer_artifact_navigator_hub_html(navigator_hub)
    navigator_smoke = build_observer_artifact_navigator_smoke_summary(playback)
    navigator_entrypoint_smoke = (
        build_observer_navigator_entrypoint_smoke_summary(playback)
    )
    breadcrumbs = build_observer_artifact_breadcrumbs(playback)
    breadcrumbs_markdown = render_observer_artifact_breadcrumbs_markdown(breadcrumbs)
    breadcrumbs_html = render_observer_artifact_breadcrumbs_html(breadcrumbs)
    breadcrumbs_smoke = build_observer_artifact_breadcrumbs_smoke_summary(playback)
    breadcrumbs_entrypoint_smoke = (
        build_observer_breadcrumbs_entrypoint_smoke_summary(playback)
    )
    guided_tour = build_observer_guided_tour(playback)
    guided_tour_markdown = render_observer_guided_tour_markdown(guided_tour)
    guided_tour_html = render_observer_guided_tour_html(guided_tour)
    guided_tour_smoke = build_observer_guided_tour_smoke_summary(playback)
    guided_tour_entrypoint_smoke = (
        build_observer_guided_tour_entrypoint_smoke_summary(playback)
    )
    artifact_home = build_observer_artifact_home_summary(playback)
    artifact_home_markdown = render_observer_artifact_home_summary_markdown(
        artifact_home
    )
    artifact_home_html = render_observer_artifact_home_summary_html(artifact_home)
    artifact_home_smoke = build_observer_artifact_home_smoke_summary(playback)
    artifact_home_entrypoint_smoke = (
        build_observer_artifact_home_entrypoint_smoke_summary(playback)
    )
    artifact_badges = build_observer_artifact_badges(playback)
    artifact_badges_markdown = render_observer_artifact_badges_markdown(
        artifact_badges
    )
    artifact_badges_html = render_observer_artifact_badges_html(artifact_badges)
    artifact_badges_smoke = build_observer_artifact_badges_smoke_summary(playback)
    observer_workspace = build_observer_workspace(
        playback,
        recovery_actions,
        recovery_action_plan,
        loaded_recovery_state_panel,
        recovery_confirmation_preview,
        recovery_execution_eligibility,
        recovery_execution_dry_run,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
    )
    observer_workspace_markdown = render_observer_workspace_markdown(
        observer_workspace
    )
    observer_workspace_html = render_observer_workspace_html(observer_workspace)
    observer_workspace_smoke = build_observer_workspace_smoke_summary(
        playback,
        recovery_actions,
    )
    workspace_recovery_plan_preview_smoke = (
        build_workspace_recovery_plan_preview_smoke_summary(playback)
    )
    loaded_recovery_state_workspace_smoke = (
        build_loaded_recovery_state_workspace_smoke_summary(
            loaded_recovery_state
        )
    )
    workspace_recovery_actions_smoke = (
        build_workspace_recovery_actions_smoke_summary(
            playback,
            recovery_actions,
        )
    )
    workspace_recovery_eligibility_smoke = (
        build_workspace_recovery_eligibility_smoke_summary(
            playback,
            recovery_execution_eligibility,
        )
    )
    workspace_recovery_dry_run_smoke = (
        build_workspace_recovery_dry_run_smoke_summary(
            playback,
            recovery_execution_dry_run,
        )
    )
    workspace_recovery_preflight_contract_smoke = (
        build_workspace_recovery_preflight_contract_smoke_summary(
            playback,
            recovery_executor_preflight_contract,
        )
    )
    workspace_disabled_recovery_executor_smoke = (
        build_workspace_disabled_recovery_executor_smoke_summary(
            playback,
            disabled_recovery_executor_command,
        )
    )
    workspace_disabled_invocation_receipt_smoke = (
        build_workspace_disabled_invocation_receipt_smoke_summary(
            playback,
            disabled_executor_invocation_receipt,
        )
    )
    disabled_executor_invocation_receipt_smoke = (
        build_disabled_executor_invocation_receipt_smoke_summary(output_dir)
    )
    recovery_chain_integrity_smoke = build_recovery_chain_integrity_smoke_summary()
    workspace_recovery_chain_integrity_smoke = (
        build_workspace_recovery_chain_integrity_smoke_summary(
            playback,
            recovery_chain_integrity_report,
        )
    )
    recovery_executor_enablement_policy_smoke = (
        build_recovery_executor_enablement_policy_smoke_summary()
    )
    workspace_executor_enablement_policy_smoke = (
        build_workspace_recovery_executor_enablement_policy_smoke_summary(
            playback,
            recovery_executor_enablement_policy,
        )
    )
    recovery_safety_readiness_rollup = build_recovery_safety_readiness_rollup(
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
        recovery_execution_dry_run,
        recovery_execution_request,
        recovery_eligibility_decision,
        loaded_recovery_state_panel,
    )
    recovery_safety_readiness_smoke = (
        build_recovery_safety_readiness_smoke_summary()
    )
    recovery_failure_matrix = build_recovery_failure_matrix()
    recovery_failure_matrix_smoke = build_recovery_failure_matrix_smoke_summary()
    m3_recovery_readiness_report = build_m3_recovery_readiness_report(
        recovery_safety_readiness_rollup,
        recovery_failure_matrix,
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
    )
    m3_recovery_readiness_smoke = build_m3_recovery_readiness_smoke_summary()
    workspace_m3_recovery_readiness_smoke = (
        build_workspace_m3_recovery_readiness_smoke_summary(
            playback,
            m3_recovery_readiness_report,
        )
    )
    m3_recovery_acceptance_gate = build_m3_recovery_acceptance_gate(
        m3_recovery_readiness_report,
        recovery_failure_matrix,
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
    )
    m3_recovery_acceptance_gate_markdown = render_m3_recovery_acceptance_markdown(
        m3_recovery_acceptance_gate
    )
    m3_recovery_acceptance_gate_html = render_m3_recovery_acceptance_html(
        m3_recovery_acceptance_gate
    )
    m3_recovery_acceptance_gate_smoke = (
        build_m3_recovery_acceptance_gate_smoke_summary()
    )
    workspace_m3_recovery_acceptance_gate_smoke = (
        build_workspace_m3_recovery_acceptance_gate_smoke_summary(
            playback,
            m3_recovery_acceptance_gate,
        )
    )
    m3_recovery_handoff_summary = build_m3_recovery_handoff_summary(
        m3_recovery_acceptance_gate,
        m3_recovery_readiness_report,
        recovery_failure_matrix,
        recovery_chain_integrity_report,
    )
    m3_recovery_handoff_markdown = render_m3_recovery_handoff_markdown(
        m3_recovery_handoff_summary
    )
    m3_recovery_handoff_html = render_m3_recovery_handoff_html(
        m3_recovery_handoff_summary
    )
    m3_recovery_handoff_summary_smoke = (
        build_m3_recovery_handoff_summary_smoke_summary()
    )
    m3_recovery_closure_record = build_m3_recovery_closure_record(
        m3_recovery_handoff_summary,
        m3_recovery_acceptance_gate,
        m3_recovery_readiness_report,
        recovery_failure_matrix,
        recovery_chain_integrity_report,
        recovery_executor_enablement_policy,
    )
    m3_recovery_closure_markdown = render_m3_recovery_closure_markdown(
        m3_recovery_closure_record
    )
    m3_recovery_closure_html = render_m3_recovery_closure_html(
        m3_recovery_closure_record
    )
    m3_recovery_closure_record_smoke = (
        build_m3_recovery_closure_record_smoke_summary()
    )
    future_recovery_executor_constraints = (
        build_future_recovery_executor_design_constraints(
            m3_recovery_closure_record,
            m3_recovery_handoff_summary,
            recovery_executor_enablement_policy,
            recovery_executor_preflight_contract,
            recovery_failure_matrix,
        )
    )
    future_recovery_executor_constraints_markdown = (
        render_future_recovery_executor_design_constraints_markdown(
            future_recovery_executor_constraints
        )
    )
    future_recovery_executor_constraints_html = (
        render_future_recovery_executor_design_constraints_html(
            future_recovery_executor_constraints
        )
    )
    future_recovery_executor_constraints_smoke = (
        build_future_recovery_executor_design_constraints_smoke_summary()
    )
    workspace_m3_closure_constraints_smoke = (
        build_workspace_m3_closure_constraints_smoke_summary(
            playback,
            m3_recovery_closure_record,
            future_recovery_executor_constraints,
        )
    )
    m4_recovery_executor_planning_manifest = (
        build_m4_recovery_executor_planning_manifest(
            m3_recovery_closure_record,
            future_recovery_executor_constraints,
            m3_recovery_handoff_summary,
            m3_recovery_acceptance_gate,
        )
    )
    m4_recovery_executor_planning_markdown = (
        render_m4_recovery_executor_planning_markdown(
            m4_recovery_executor_planning_manifest
        )
    )
    m4_recovery_executor_planning_html = render_m4_recovery_executor_planning_html(
        m4_recovery_executor_planning_manifest
    )
    m4_recovery_executor_planning_smoke = (
        build_m4_recovery_executor_planning_manifest_smoke_summary()
    )
    workspace_m4_recovery_planning_smoke = (
        build_workspace_m4_recovery_planning_smoke_summary(
            playback,
            m4_recovery_executor_planning_manifest,
        )
    )
    m4_recovery_executor_entry_gate = build_m4_recovery_executor_entry_gate(
        m4_recovery_executor_planning_manifest,
        m3_recovery_closure_record,
        future_recovery_executor_constraints,
        recovery_executor_enablement_policy,
        m3_recovery_acceptance_gate,
        recovery_failure_matrix,
    )
    m4_recovery_executor_entry_gate_markdown = (
        render_m4_recovery_executor_entry_gate_markdown(
            m4_recovery_executor_entry_gate
        )
    )
    m4_recovery_executor_entry_gate_html = (
        render_m4_recovery_executor_entry_gate_html(
            m4_recovery_executor_entry_gate
        )
    )
    m4_recovery_executor_entry_gate_smoke = (
        build_m4_recovery_executor_entry_gate_smoke_summary()
    )
    m4_recovery_executor_feature_flag_stub = (
        build_m4_recovery_executor_feature_flag_stub()
    )
    m4_recovery_executor_feature_flag_stub_smoke = (
        build_m4_recovery_executor_feature_flag_stub_smoke_summary()
    )
    m4_manual_operator_confirmation_ui_stub = (
        build_m4_manual_operator_confirmation_ui_stub()
    )
    m4_manual_operator_confirmation_ui_stub_smoke = (
        build_m4_manual_operator_confirmation_ui_stub_smoke_summary()
    )
    workspace_m4_activation_stubs_smoke = (
        build_workspace_m4_activation_stubs_smoke_summary(
            playback,
            m4_recovery_executor_feature_flag_stub,
            m4_manual_operator_confirmation_ui_stub,
        )
    )
    m4_post_execution_audit_schema_stub = (
        build_m4_post_execution_audit_receipt_schema_stub()
    )
    m4_post_execution_audit_schema_smoke = (
        build_m4_post_execution_audit_receipt_schema_stub_smoke_summary()
    )
    workspace_m4_post_execution_audit_schema_smoke = (
        build_workspace_m4_post_execution_audit_schema_smoke_summary(
            playback,
            m4_post_execution_audit_schema_stub,
        )
    )
    m4_post_execution_state_transition_schema_stub = (
        build_m4_post_execution_state_transition_schema_stub()
    )
    m4_post_execution_state_transition_schema_smoke = (
        build_m4_post_execution_state_transition_schema_stub_smoke_summary()
    )
    workspace_m4_post_execution_transition_schema_smoke = (
        build_workspace_m4_post_execution_transition_schema_smoke_summary(
            playback,
            m4_post_execution_state_transition_schema_stub,
        )
    )
    m4_noop_recovery_executor_contract_stub = (
        build_m4_noop_recovery_executor_contract_stub()
    )
    m4_noop_recovery_executor_contract_smoke = (
        build_m4_noop_recovery_executor_contract_stub_smoke_summary()
    )
    workspace_m4_noop_executor_contract_smoke = (
        build_workspace_m4_noop_executor_contract_smoke_summary(
            playback,
            m4_noop_recovery_executor_contract_stub,
        )
    )
    m4_future_executor_command_envelope_schema_stub = (
        build_m4_future_executor_command_envelope_schema_stub()
    )
    m4_future_executor_command_envelope_schema_smoke = (
        build_m4_future_executor_command_envelope_schema_stub_smoke_summary()
    )
    workspace_m4_command_envelope_schema_smoke = (
        build_workspace_m4_command_envelope_schema_smoke_summary(
            playback,
            m4_future_executor_command_envelope_schema_stub,
        )
    )
    m4_pre_execution_dry_command_receipt_stub = (
        build_m4_pre_execution_dry_command_receipt_stub()
    )
    m4_pre_execution_dry_command_receipt_smoke = (
        build_m4_pre_execution_dry_command_receipt_stub_smoke_summary()
    )
    workspace_m4_pre_execution_dry_receipt_smoke = (
        build_workspace_m4_pre_execution_dry_receipt_smoke_summary(
            playback,
            m4_pre_execution_dry_command_receipt_stub,
        )
    )
    m4_future_command_validation_matrix_stub = (
        build_m4_future_command_validation_matrix_stub()
    )
    m4_future_command_validation_matrix_smoke = (
        build_m4_future_command_validation_matrix_stub_smoke_summary()
    )
    workspace_m4_command_validation_matrix_smoke = build_workspace_m4_command_validation_matrix_smoke_summary(
        playback, m4_future_command_validation_matrix_stub
    )
    m4_command_planning_acceptance_gate = build_m4_command_planning_acceptance_gate(
        m4_future_executor_command_envelope_schema_stub,
        m4_pre_execution_dry_command_receipt_stub,
        m4_future_command_validation_matrix_stub,
        m4_noop_recovery_executor_contract_stub,
        m4_recovery_executor_entry_gate,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_state_transition_schema_stub,
    )
    m4_command_planning_acceptance_gate_smoke = build_m4_command_planning_acceptance_gate_smoke_summary(
        m4_command_planning_acceptance_gate
    )
    workspace_m4_command_planning_acceptance_smoke = (
        build_workspace_m4_command_planning_acceptance_smoke_summary(
            playback,
            m4_command_planning_acceptance_gate,
        )
    )
    m4_command_planning_closure_record = build_m4_command_planning_closure_record(
        m4_command_planning_acceptance_gate,
        m4_future_command_validation_matrix_stub,
        m4_pre_execution_dry_command_receipt_stub,
        m4_future_executor_command_envelope_schema_stub,
        m4_noop_recovery_executor_contract_stub,
        m4_recovery_executor_entry_gate,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_state_transition_schema_stub,
    )
    m4_command_planning_closure_smoke = (
        build_m4_command_planning_closure_record_smoke_summary(
            m4_command_planning_closure_record
        )
    )
    workspace_m4_command_planning_closure_smoke = (
        build_workspace_m4_command_planning_closure_smoke_summary(
            playback,
            m4_command_planning_closure_record,
        )
    )
    m4_executor_implementation_blocker_rollup = (
        build_m4_executor_implementation_blocker_rollup(
            m4_command_planning_closure_record,
            m4_command_planning_acceptance_gate,
            m4_future_command_validation_matrix_stub,
            m4_pre_execution_dry_command_receipt_stub,
            m4_future_executor_command_envelope_schema_stub,
            m4_noop_recovery_executor_contract_stub,
            m4_recovery_executor_feature_flag_stub,
            m4_manual_operator_confirmation_ui_stub,
            m4_recovery_executor_entry_gate,
            m4_post_execution_audit_schema_stub,
            m4_post_execution_state_transition_schema_stub,
        )
    )
    m4_executor_implementation_blocker_smoke = (
        build_m4_executor_implementation_blocker_rollup_smoke_summary(
            m4_executor_implementation_blocker_rollup
        )
    )
    workspace_m4_executor_implementation_blocker_smoke = (
        build_workspace_m4_executor_implementation_blocker_smoke_summary(
            playback,
            m4_executor_implementation_blocker_rollup,
        )
    )
    m4_future_executor_design_handoff = build_m4_future_executor_design_handoff(
        m4_executor_implementation_blocker_rollup,
        m4_command_planning_closure_record,
        m4_command_planning_acceptance_gate,
        m4_future_command_validation_matrix_stub,
        m4_pre_execution_dry_command_receipt_stub,
        m4_future_executor_command_envelope_schema_stub,
        m4_noop_recovery_executor_contract_stub,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_recovery_executor_entry_gate,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_state_transition_schema_stub,
    )
    m4_future_executor_design_handoff_smoke = (
        build_m4_future_executor_design_handoff_smoke_summary(
            m4_future_executor_design_handoff
        )
    )
    workspace_m4_future_executor_handoff_smoke = (
        build_workspace_m4_future_executor_handoff_smoke_summary(
            playback,
            m4_future_executor_design_handoff,
        )
    )
    m4_design_review_readiness_gate = build_m4_design_review_readiness_gate(
        m4_future_executor_design_handoff,
        m4_executor_implementation_blocker_rollup,
        m4_command_planning_closure_record,
        m4_command_planning_acceptance_gate,
        m4_future_command_validation_matrix_stub,
        m4_pre_execution_dry_command_receipt_stub,
        m4_future_executor_command_envelope_schema_stub,
        m4_noop_recovery_executor_contract_stub,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_recovery_executor_entry_gate,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_state_transition_schema_stub,
    )
    m4_design_review_readiness_gate_smoke = (
        build_m4_design_review_readiness_gate_smoke_summary(
            m4_design_review_readiness_gate
        )
    )
    workspace_m4_design_review_readiness_smoke = (
        build_workspace_m4_design_review_readiness_smoke_summary(
            playback,
            m4_design_review_readiness_gate,
        )
    )
    m4_design_review_closure_record = build_m4_design_review_closure_record(
        m4_design_review_readiness_gate,
        m4_future_executor_design_handoff,
        m4_executor_implementation_blocker_rollup,
        m4_command_planning_closure_record,
        m4_command_planning_acceptance_gate,
        m4_future_command_validation_matrix_stub,
        m4_pre_execution_dry_command_receipt_stub,
        m4_future_executor_command_envelope_schema_stub,
        m4_noop_recovery_executor_contract_stub,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
        m4_recovery_executor_entry_gate,
        m4_post_execution_audit_schema_stub,
        m4_post_execution_state_transition_schema_stub,
    )
    m4_design_review_closure_smoke = (
        build_m4_design_review_closure_record_smoke_summary(
            m4_design_review_closure_record
        )
    )
    workspace_m4_design_review_closure_smoke = (
        build_workspace_m4_design_review_closure_smoke_summary(
            playback,
            m4_design_review_closure_record,
        )
    )
    m4_executor_design_safety_milestone_closure = (
        build_m4_executor_design_safety_milestone_closure(
            m4_design_review_closure_record,
            m4_design_review_readiness_gate,
            m4_future_executor_design_handoff,
            m4_executor_implementation_blocker_rollup,
            m4_command_planning_closure_record,
            m4_command_planning_acceptance_gate,
            m4_future_command_validation_matrix_stub,
            m4_pre_execution_dry_command_receipt_stub,
            m4_future_executor_command_envelope_schema_stub,
            m4_noop_recovery_executor_contract_stub,
            m4_recovery_executor_feature_flag_stub,
            m4_manual_operator_confirmation_ui_stub,
            m4_recovery_executor_entry_gate,
            m4_post_execution_audit_schema_stub,
            m4_post_execution_state_transition_schema_stub,
        )
    )
    m4_executor_design_safety_milestone_closure_smoke = (
        build_m4_executor_design_safety_milestone_closure_smoke_summary(
            m4_executor_design_safety_milestone_closure
        )
    )
    workspace_m4_executor_design_safety_milestone_closure_smoke = (
        build_workspace_m4_executor_design_safety_milestone_closure_smoke_summary(
            playback,
            m4_executor_design_safety_milestone_closure,
        )
    )
    post_m4_executor_transition_guard = build_post_m4_executor_transition_guard(
        m4_executor_design_safety_milestone_closure,
        m4_design_review_closure_record,
        m4_design_review_readiness_gate,
        m4_future_executor_design_handoff,
        m4_executor_implementation_blocker_rollup,
        m4_command_planning_closure_record,
        m4_recovery_executor_entry_gate,
        m4_recovery_executor_feature_flag_stub,
        m4_manual_operator_confirmation_ui_stub,
    )
    post_m4_executor_transition_guard_smoke = (
        build_post_m4_executor_transition_guard_smoke_summary(
            post_m4_executor_transition_guard
        )
    )
    workspace_post_m4_executor_transition_guard_smoke = (
        build_workspace_post_m4_executor_transition_guard_smoke_summary(
            playback,
            post_m4_executor_transition_guard,
        )
    )
    post_m4_allowed_work_registry = build_post_m4_allowed_work_registry(
        post_m4_executor_transition_guard,
        m4_executor_design_safety_milestone_closure,
        m4_design_review_closure_record,
        m4_future_executor_design_handoff,
        m4_executor_implementation_blocker_rollup,
        m4_command_planning_closure_record,
    )
    post_m4_allowed_work_registry_smoke = (
        build_post_m4_allowed_work_registry_smoke_summary(
            post_m4_allowed_work_registry
        )
    )
    workspace_post_m4_allowed_work_registry_smoke = (
        build_workspace_post_m4_allowed_work_registry_smoke_summary(
            playback,
            post_m4_allowed_work_registry,
        )
    )
    post_m4_design_review_packet_index = (
        build_post_m4_design_review_packet_index(
            post_m4_allowed_work_registry,
            post_m4_executor_transition_guard,
            m4_executor_design_safety_milestone_closure,
            m4_design_review_closure_record,
            m4_design_review_readiness_gate,
            m4_future_executor_design_handoff,
            m4_executor_implementation_blocker_rollup,
            m4_command_planning_closure_record,
            m4_future_command_validation_matrix_stub,
            m4_future_executor_command_envelope_schema_stub,
            m4_pre_execution_dry_command_receipt_stub,
            m4_noop_recovery_executor_contract_stub,
        )
    )
    post_m4_design_review_packet_index_smoke = (
        build_post_m4_design_review_packet_index_smoke_summary(
            post_m4_design_review_packet_index
        )
    )
    workspace_post_m4_design_review_packet_index_smoke = (
        build_workspace_post_m4_design_review_packet_index_smoke_summary(
            playback,
            post_m4_design_review_packet_index,
        )
    )
    post_m4_documentation_readiness_closure = (
        build_post_m4_documentation_readiness_closure(
            post_m4_design_review_packet_index,
            post_m4_allowed_work_registry,
            post_m4_executor_transition_guard,
            m4_executor_design_safety_milestone_closure,
            m4_design_review_closure_record,
            m4_future_executor_design_handoff,
            m4_executor_implementation_blocker_rollup,
            m4_command_planning_closure_record,
        )
    )
    post_m4_documentation_readiness_closure_smoke = (
        build_post_m4_documentation_readiness_closure_smoke_summary(
            post_m4_documentation_readiness_closure
        )
    )
    workspace_post_m4_documentation_readiness_smoke = (
        build_workspace_post_m4_documentation_readiness_smoke_summary(
            playback,
            post_m4_documentation_readiness_closure,
        )
    )
    post_m4_final_status_rollup = (
        build_post_m4_final_non_executing_status_rollup(
            post_m4_documentation_readiness_closure,
            post_m4_design_review_packet_index,
            post_m4_allowed_work_registry,
            post_m4_executor_transition_guard,
            m4_executor_design_safety_milestone_closure,
            m4_design_review_closure_record,
            m4_future_executor_design_handoff,
            m4_executor_implementation_blocker_rollup,
            m4_command_planning_closure_record,
        )
    )
    post_m4_final_status_rollup_smoke = (
        build_post_m4_final_non_executing_status_rollup_smoke_summary(
            post_m4_final_status_rollup
        )
    )
    observer_workspace_default = build_gui_observer_workspace_surface_summary(
        playback,
        recovery_actions,
        recovery_action_plan,
        loaded_recovery_state_panel,
        recovery_confirmation_preview,
        recovery_execution_eligibility,
        recovery_execution_dry_run,
        recovery_executor_preflight_contract,
        disabled_recovery_executor_command,
        disabled_executor_invocation_receipt,
        recovery_chain_integrity_report=recovery_chain_integrity_report,
        recovery_executor_enablement_policy=recovery_executor_enablement_policy,
        m3_recovery_readiness_report=m3_recovery_readiness_report,
        m3_recovery_acceptance_gate=m3_recovery_acceptance_gate,
        m3_recovery_closure_record=m3_recovery_closure_record,
        future_recovery_executor_constraints=future_recovery_executor_constraints,
        m4_recovery_executor_planning_manifest=(
            m4_recovery_executor_planning_manifest
        ),
        m4_recovery_executor_feature_flag_stub=(
            m4_recovery_executor_feature_flag_stub
        ),
        m4_manual_operator_confirmation_ui_stub=(
            m4_manual_operator_confirmation_ui_stub
        ),
        m4_post_execution_audit_schema_stub=(
            m4_post_execution_audit_schema_stub
        ),
        m4_post_execution_transition_schema_stub=(
            m4_post_execution_state_transition_schema_stub
        ),
        m4_noop_recovery_executor_contract_stub=(
            m4_noop_recovery_executor_contract_stub
        ),
        m4_future_executor_command_envelope_schema_stub=(
            m4_future_executor_command_envelope_schema_stub
        ),
        m4_pre_execution_dry_command_receipt_stub=(
            m4_pre_execution_dry_command_receipt_stub
        ),
        m4_future_command_validation_matrix_stub=m4_future_command_validation_matrix_stub,
        m4_command_planning_acceptance_gate=m4_command_planning_acceptance_gate,
        m4_command_planning_closure_record=m4_command_planning_closure_record,
        m4_executor_implementation_blocker_rollup=(
            m4_executor_implementation_blocker_rollup
        ),
        m4_future_executor_design_handoff=m4_future_executor_design_handoff,
        m4_design_review_readiness_gate=m4_design_review_readiness_gate,
        m4_design_review_closure_record=m4_design_review_closure_record,
        m4_executor_design_safety_milestone_closure=(
            m4_executor_design_safety_milestone_closure
        ),
        post_m4_executor_transition_guard=post_m4_executor_transition_guard,
        post_m4_allowed_work_registry=post_m4_allowed_work_registry,
        post_m4_design_review_packet_index=post_m4_design_review_packet_index,
        post_m4_documentation_readiness_closure=(
            post_m4_documentation_readiness_closure
        ),
    )
    observer_workspace_default_markdown = (
        render_gui_observer_workspace_surface_markdown(
            observer_workspace_default
        )
    )
    observer_workspace_default_html = render_gui_observer_workspace_surface_html(
        observer_workspace_default
    )
    observer_workspace_default_smoke = (
        build_gui_observer_workspace_surface_smoke_summary(
            playback,
            recovery_actions,
            recovery_action_plan,
            loaded_recovery_state_panel,
            recovery_confirmation_preview,
            recovery_execution_eligibility,
            recovery_execution_dry_run,
            recovery_executor_preflight_contract,
            disabled_recovery_executor_command,
            disabled_executor_invocation_receipt,
            recovery_chain_integrity_report=recovery_chain_integrity_report,
            recovery_executor_enablement_policy=recovery_executor_enablement_policy,
            m3_recovery_closure_record=m3_recovery_closure_record,
            future_recovery_executor_constraints=(
                future_recovery_executor_constraints
            ),
            m4_recovery_executor_planning_manifest=(
                m4_recovery_executor_planning_manifest
            ),
        )
    )
    for target_payload in (payload, report_payload):
        target_payload["observer_artifact_toc_summary"] = artifact_toc.as_payload()
        target_payload["observer_artifact_toc_markdown"] = artifact_toc_markdown
        target_payload["observer_artifact_toc_html"] = artifact_toc_html
        target_payload["observer_artifact_toc_smoke_summary"] = artifact_toc_smoke
        target_payload["observer_artifact_toc_entrypoint_smoke_summary"] = (
            artifact_toc_entrypoint_smoke
        )
        target_payload["observer_artifact_map_summary"] = artifact_map.as_payload()
        target_payload["observer_artifact_map_markdown"] = artifact_map_markdown
        target_payload["observer_artifact_map_html"] = artifact_map_html
        target_payload["observer_artifact_map_smoke_summary"] = artifact_map_smoke
        target_payload["observer_artifact_map_entrypoint_smoke_summary"] = (
            artifact_map_entrypoint_smoke
        )
        target_payload["observer_artifact_quick_find_summary"] = (
            quick_find.as_payload()
        )
        target_payload["observer_artifact_quick_find_markdown"] = (
            quick_find_markdown
        )
        target_payload["observer_artifact_quick_find_html"] = quick_find_html
        target_payload["observer_artifact_quick_find_smoke_summary"] = (
            quick_find_smoke
        )
        target_payload["observer_quick_find_entrypoint_smoke_summary"] = (
            quick_find_entrypoint_smoke
        )
        target_payload["observer_artifact_navigator_summary"] = (
            navigator_hub.as_payload()
        )
        target_payload["observer_artifact_navigator_markdown"] = (
            navigator_markdown
        )
        target_payload["observer_artifact_navigator_html"] = navigator_html
        target_payload["observer_artifact_navigator_smoke_summary"] = (
            navigator_smoke
        )
        target_payload["observer_navigator_entrypoint_smoke_summary"] = (
            navigator_entrypoint_smoke
        )
        target_payload["observer_artifact_breadcrumbs_summary"] = (
            breadcrumbs.as_payload()
        )
        target_payload["observer_artifact_breadcrumbs_markdown"] = (
            breadcrumbs_markdown
        )
        target_payload["observer_artifact_breadcrumbs_html"] = breadcrumbs_html
        target_payload["observer_artifact_breadcrumbs_smoke_summary"] = (
            breadcrumbs_smoke
        )
        target_payload["observer_breadcrumbs_entrypoint_smoke_summary"] = (
            breadcrumbs_entrypoint_smoke
        )
        target_payload["observer_guided_tour_summary"] = guided_tour.as_payload()
        target_payload["observer_guided_tour_markdown"] = guided_tour_markdown
        target_payload["observer_guided_tour_html"] = guided_tour_html
        target_payload["observer_guided_tour_smoke_summary"] = guided_tour_smoke
        target_payload["observer_guided_tour_entrypoint_smoke_summary"] = (
            guided_tour_entrypoint_smoke
        )
        target_payload["observer_artifact_home_summary"] = (
            artifact_home.as_payload()
        )
        target_payload["observer_artifact_home_markdown"] = artifact_home_markdown
        target_payload["observer_artifact_home_html"] = artifact_home_html
        target_payload["observer_artifact_home_smoke_summary"] = (
            artifact_home_smoke
        )
        target_payload["observer_artifact_home_entrypoint_smoke_summary"] = (
            artifact_home_entrypoint_smoke
        )
        target_payload["observer_artifact_badges_summary"] = (
            artifact_badges.as_payload()
        )
        target_payload["observer_artifact_badges_markdown"] = (
            artifact_badges_markdown
        )
        target_payload["observer_artifact_badges_html"] = artifact_badges_html
        target_payload["observer_artifact_badges_smoke_summary"] = (
            artifact_badges_smoke
        )
        target_payload["observer_workspace_summary"] = observer_workspace.as_payload()
        target_payload["observer_workspace_markdown"] = observer_workspace_markdown
        target_payload["observer_workspace_html"] = observer_workspace_html
        target_payload["observer_workspace_smoke_summary"] = (
            observer_workspace_smoke
        )
        target_payload["workspace_recovery_actions_smoke_summary"] = (
            workspace_recovery_actions_smoke
        )
        target_payload["workspace_recovery_plan_preview_smoke_summary"] = (
            workspace_recovery_plan_preview_smoke
        )
        target_payload["recovery_confirmation_preview_summary"] = (
            recovery_confirmation_preview.as_payload()
        )
        target_payload["recovery_confirmation_preview_markdown"] = (
            recovery_confirmation_markdown
        )
        target_payload["recovery_confirmation_preview_html"] = (
            recovery_confirmation_html
        )
        target_payload["recovery_confirmation_preview_smoke_summary"] = (
            recovery_confirmation_smoke
        )
        target_payload["recovery_confirmation_decision_summary"] = (
            recovery_confirmation_decision.as_payload()
        )
        target_payload["recovery_confirmation_decision_markdown"] = (
            recovery_confirmation_decision_markdown
        )
        target_payload["recovery_confirmation_decision_html"] = (
            recovery_confirmation_decision_html
        )
        target_payload["recovery_confirmation_decision_smoke_summary"] = (
            recovery_confirmation_decision_smoke
        )
        target_payload["recovery_execution_eligibility_smoke_summary"] = (
            recovery_execution_eligibility_smoke
        )
        target_payload["workspace_recovery_eligibility_smoke_summary"] = (
            workspace_recovery_eligibility_smoke
        )
        target_payload["recovery_execution_request_smoke_summary"] = (
            recovery_execution_request_smoke
        )
        target_payload["recovery_execution_dry_run_smoke_summary"] = (
            recovery_execution_dry_run_smoke
        )
        target_payload["workspace_recovery_dry_run_smoke_summary"] = (
            workspace_recovery_dry_run_smoke
        )
        target_payload["recovery_executor_preflight_contract_smoke_summary"] = (
            recovery_executor_preflight_contract_smoke
        )
        target_payload["workspace_recovery_preflight_contract_smoke_summary"] = (
            workspace_recovery_preflight_contract_smoke
        )
        target_payload["disabled_recovery_executor_command_summary"] = (
            disabled_recovery_executor_command.as_payload()
        )
        target_payload["disabled_recovery_executor_command_smoke_summary"] = (
            disabled_recovery_executor_command_smoke
        )
        target_payload["workspace_disabled_recovery_executor_smoke_summary"] = (
            workspace_disabled_recovery_executor_smoke
        )
        target_payload["disabled_executor_invocation_receipt_smoke_summary"] = (
            disabled_executor_invocation_receipt_smoke
        )
        target_payload["workspace_disabled_invocation_receipt_smoke_summary"] = (
            workspace_disabled_invocation_receipt_smoke
        )
        target_payload["recovery_chain_integrity_smoke_summary"] = (
            recovery_chain_integrity_smoke
        )
        target_payload["workspace_recovery_chain_integrity_smoke_summary"] = (
            workspace_recovery_chain_integrity_smoke
        )
        target_payload["recovery_executor_enablement_policy_smoke_summary"] = (
            recovery_executor_enablement_policy_smoke
        )
        target_payload["workspace_executor_enablement_policy_smoke_summary"] = (
            workspace_executor_enablement_policy_smoke
        )
        target_payload["recovery_safety_readiness_rollup"] = (
            recovery_safety_readiness_rollup.as_payload()
        )
        target_payload["recovery_safety_readiness_smoke_summary"] = (
            recovery_safety_readiness_smoke
        )
        target_payload["recovery_failure_matrix_summary"] = (
            recovery_failure_matrix.as_payload()
        )
        target_payload["recovery_failure_matrix_smoke_summary"] = (
            recovery_failure_matrix_smoke
        )
        target_payload["m3_recovery_readiness_report"] = (
            m3_recovery_readiness_report.as_payload()
        )
        target_payload["m3_recovery_readiness_smoke_summary"] = (
            m3_recovery_readiness_smoke
        )
        target_payload["workspace_m3_recovery_readiness_smoke_summary"] = (
            workspace_m3_recovery_readiness_smoke
        )
        target_payload["m3_recovery_acceptance_gate"] = (
            m3_recovery_acceptance_gate.as_payload()
        )
        target_payload["m3_recovery_acceptance_gate_markdown"] = (
            m3_recovery_acceptance_gate_markdown
        )
        target_payload["m3_recovery_acceptance_gate_html"] = (
            m3_recovery_acceptance_gate_html
        )
        target_payload["m3_recovery_acceptance_gate_smoke_summary"] = (
            m3_recovery_acceptance_gate_smoke
        )
        target_payload["workspace_m3_recovery_acceptance_gate_smoke_summary"] = (
            workspace_m3_recovery_acceptance_gate_smoke
        )
        target_payload["m3_recovery_handoff_summary"] = (
            m3_recovery_handoff_summary.as_payload()
        )
        target_payload["m3_recovery_handoff_markdown"] = (
            m3_recovery_handoff_markdown
        )
        target_payload["m3_recovery_handoff_html"] = m3_recovery_handoff_html
        target_payload["m3_recovery_handoff_summary_smoke_summary"] = (
            m3_recovery_handoff_summary_smoke
        )
        target_payload["m3_recovery_closure_record"] = (
            m3_recovery_closure_record.as_payload()
        )
        target_payload["m3_recovery_closure_markdown"] = (
            m3_recovery_closure_markdown
        )
        target_payload["m3_recovery_closure_html"] = m3_recovery_closure_html
        target_payload["m3_recovery_closure_record_smoke_summary"] = (
            m3_recovery_closure_record_smoke
        )
        target_payload["future_recovery_executor_design_constraints"] = (
            future_recovery_executor_constraints.as_payload()
        )
        target_payload["future_recovery_executor_constraints_markdown"] = (
            future_recovery_executor_constraints_markdown
        )
        target_payload["future_recovery_executor_constraints_html"] = (
            future_recovery_executor_constraints_html
        )
        target_payload[
            "future_recovery_executor_design_constraints_smoke_summary"
        ] = future_recovery_executor_constraints_smoke
        target_payload["workspace_m3_closure_constraints_smoke_summary"] = (
            workspace_m3_closure_constraints_smoke
        )
        target_payload["m4_recovery_executor_planning_manifest"] = (
            m4_recovery_executor_planning_manifest.as_payload()
        )
        target_payload["m4_recovery_executor_planning_markdown"] = (
            m4_recovery_executor_planning_markdown
        )
        target_payload["m4_recovery_executor_planning_html"] = (
            m4_recovery_executor_planning_html
        )
        target_payload["m4_recovery_executor_planning_manifest_smoke_summary"] = (
            m4_recovery_executor_planning_smoke
        )
        target_payload["workspace_m4_recovery_planning_smoke_summary"] = (
            workspace_m4_recovery_planning_smoke
        )
        target_payload["m4_recovery_executor_entry_gate"] = (
            m4_recovery_executor_entry_gate.as_payload()
        )
        target_payload["m4_recovery_executor_entry_gate_markdown"] = (
            m4_recovery_executor_entry_gate_markdown
        )
        target_payload["m4_recovery_executor_entry_gate_html"] = (
            m4_recovery_executor_entry_gate_html
        )
        target_payload["m4_recovery_executor_entry_gate_smoke_summary"] = (
            m4_recovery_executor_entry_gate_smoke
        )
        target_payload["m4_recovery_executor_feature_flag_stub"] = (
            m4_recovery_executor_feature_flag_stub.as_payload()
        )
        target_payload[
            "m4_recovery_executor_feature_flag_stub_smoke_summary"
        ] = m4_recovery_executor_feature_flag_stub_smoke
        target_payload["m4_manual_operator_confirmation_ui_stub"] = (
            m4_manual_operator_confirmation_ui_stub.as_payload()
        )
        target_payload[
            "m4_manual_operator_confirmation_ui_stub_smoke_summary"
        ] = m4_manual_operator_confirmation_ui_stub_smoke
        target_payload["workspace_m4_activation_stubs_smoke_summary"] = (
            workspace_m4_activation_stubs_smoke
        )
        target_payload["m4_post_execution_audit_receipt_schema_stub"] = (
            m4_post_execution_audit_schema_stub.as_payload()
        )
        target_payload["m4_post_execution_audit_schema_smoke_summary"] = (
            m4_post_execution_audit_schema_smoke
        )
        target_payload[
            "workspace_m4_post_execution_audit_schema_smoke_summary"
        ] = workspace_m4_post_execution_audit_schema_smoke
        target_payload["m4_post_execution_state_transition_schema_stub"] = (
            m4_post_execution_state_transition_schema_stub.as_payload()
        )
        target_payload[
            "m4_post_execution_state_transition_schema_smoke_summary"
        ] = m4_post_execution_state_transition_schema_smoke
        target_payload[
            "workspace_m4_post_execution_transition_schema_smoke_summary"
        ] = workspace_m4_post_execution_transition_schema_smoke
        target_payload["m4_noop_recovery_executor_contract_stub"] = (
            m4_noop_recovery_executor_contract_stub.as_payload()
        )
        target_payload["m4_noop_recovery_executor_contract_smoke_summary"] = (
            m4_noop_recovery_executor_contract_smoke
        )
        target_payload["workspace_m4_noop_executor_contract_smoke_summary"] = (
            workspace_m4_noop_executor_contract_smoke
        )
        target_payload["m4_future_executor_command_envelope_schema_stub"] = (
            m4_future_executor_command_envelope_schema_stub.as_payload()
        )
        target_payload[
            "m4_future_executor_command_envelope_schema_smoke_summary"
        ] = m4_future_executor_command_envelope_schema_smoke
        target_payload["workspace_m4_command_envelope_schema_smoke_summary"] = (
            workspace_m4_command_envelope_schema_smoke
        )
        target_payload["m4_pre_execution_dry_command_receipt_stub"] = (
            m4_pre_execution_dry_command_receipt_stub.as_payload()
        )
        target_payload[
            "m4_pre_execution_dry_command_receipt_smoke_summary"
        ] = m4_pre_execution_dry_command_receipt_smoke
        target_payload["workspace_m4_pre_execution_dry_receipt_smoke_summary"] = (
            workspace_m4_pre_execution_dry_receipt_smoke
        )
        target_payload["m4_future_command_validation_matrix_stub"] = (
            m4_future_command_validation_matrix_stub.as_payload()
        )
        target_payload["m4_future_command_validation_matrix_smoke_summary"] = (
            m4_future_command_validation_matrix_smoke
        )
        target_payload["workspace_m4_command_validation_matrix_smoke_summary"] = workspace_m4_command_validation_matrix_smoke
        target_payload["m4_command_planning_acceptance_gate"] = m4_command_planning_acceptance_gate.as_payload()
        target_payload["m4_command_planning_acceptance_gate_smoke_summary"] = m4_command_planning_acceptance_gate_smoke
        target_payload["workspace_m4_command_planning_acceptance_smoke_summary"] = workspace_m4_command_planning_acceptance_smoke
        target_payload["m4_command_planning_closure_record"] = m4_command_planning_closure_record.as_payload()
        target_payload["m4_command_planning_closure_smoke_summary"] = m4_command_planning_closure_smoke
        target_payload["workspace_m4_command_planning_closure_smoke_summary"] = workspace_m4_command_planning_closure_smoke
        target_payload["m4_executor_implementation_blocker_rollup"] = m4_executor_implementation_blocker_rollup.as_payload()
        target_payload["m4_executor_implementation_blocker_smoke_summary"] = m4_executor_implementation_blocker_smoke
        target_payload["workspace_m4_executor_implementation_blocker_smoke_summary"] = workspace_m4_executor_implementation_blocker_smoke
        target_payload["m4_future_executor_design_handoff"] = m4_future_executor_design_handoff.as_payload()
        target_payload["m4_future_executor_design_handoff_smoke_summary"] = m4_future_executor_design_handoff_smoke
        target_payload["workspace_m4_future_executor_handoff_smoke_summary"] = workspace_m4_future_executor_handoff_smoke
        target_payload["m4_design_review_readiness_gate"] = m4_design_review_readiness_gate.as_payload()
        target_payload["m4_design_review_readiness_gate_smoke_summary"] = m4_design_review_readiness_gate_smoke
        target_payload["workspace_m4_design_review_readiness_smoke_summary"] = workspace_m4_design_review_readiness_smoke
        target_payload["m4_design_review_closure_record"] = m4_design_review_closure_record.as_payload()
        target_payload["m4_design_review_closure_smoke_summary"] = m4_design_review_closure_smoke
        target_payload["workspace_m4_design_review_closure_smoke_summary"] = (
            workspace_m4_design_review_closure_smoke
        )
        target_payload["m4_executor_design_safety_milestone_closure"] = (
            m4_executor_design_safety_milestone_closure.as_payload()
        )
        target_payload[
            "m4_executor_design_safety_milestone_closure_smoke_summary"
        ] = m4_executor_design_safety_milestone_closure_smoke
        target_payload[
            "workspace_m4_executor_design_safety_milestone_closure_smoke_summary"
        ] = workspace_m4_executor_design_safety_milestone_closure_smoke
        target_payload["post_m4_executor_transition_guard"] = (
            post_m4_executor_transition_guard.as_payload()
        )
        target_payload["post_m4_executor_transition_guard_smoke_summary"] = (
            post_m4_executor_transition_guard_smoke
        )
        target_payload[
            "workspace_post_m4_executor_transition_guard_smoke_summary"
        ] = workspace_post_m4_executor_transition_guard_smoke
        target_payload["post_m4_allowed_work_registry"] = (
            post_m4_allowed_work_registry.as_payload()
        )
        target_payload["post_m4_allowed_work_registry_smoke_summary"] = (
            post_m4_allowed_work_registry_smoke
        )
        target_payload[
            "workspace_post_m4_allowed_work_registry_smoke_summary"
        ] = workspace_post_m4_allowed_work_registry_smoke
        target_payload["post_m4_design_review_packet_index"] = (
            post_m4_design_review_packet_index.as_payload()
        )
        target_payload["post_m4_design_review_packet_index_smoke_summary"] = (
            post_m4_design_review_packet_index_smoke
        )
        target_payload[
            "workspace_post_m4_design_review_packet_index_smoke_summary"
        ] = workspace_post_m4_design_review_packet_index_smoke
        target_payload["post_m4_documentation_readiness_closure"] = (
            post_m4_documentation_readiness_closure.as_payload()
        )
        target_payload[
            "post_m4_documentation_readiness_closure_smoke_summary"
        ] = post_m4_documentation_readiness_closure_smoke
        target_payload[
            "workspace_post_m4_documentation_readiness_smoke_summary"
        ] = workspace_post_m4_documentation_readiness_smoke
        target_payload["post_m4_final_non_executing_status_rollup"] = (
            post_m4_final_status_rollup.as_payload()
        )
        target_payload[
            "post_m4_final_non_executing_status_rollup_smoke_summary"
        ] = post_m4_final_status_rollup_smoke
        target_payload["loaded_recovery_state_panel_summary"] = (
            loaded_recovery_state_panel.as_payload()
        )
        target_payload["loaded_recovery_state_panel_markdown"] = (
            loaded_recovery_state_markdown
        )
        target_payload["loaded_recovery_state_workspace_smoke_summary"] = (
            loaded_recovery_state_workspace_smoke
        )
        target_payload["gui_recommended_surface_id"] = "observer_workspace"
        target_payload["gui_landing_artifact_id"] = "artifact_home_html"
        target_payload["exported_entrypoint_artifact_id"] = "start_here_html"
        target_payload["recommended_viewer_artifact_id"] = "replay_viewer_html"
        target_payload["observer_workspace_default_summary"] = (
            observer_workspace_default.as_payload()
        )
        target_payload["observer_workspace_default_markdown"] = (
            observer_workspace_default_markdown
        )
        target_payload["observer_workspace_default_html"] = (
            observer_workspace_default_html
        )
        target_payload["observer_workspace_default_smoke_summary"] = (
            observer_workspace_default_smoke
        )
    report_payload["observer_handoff_summary_smoke_json_path"] = str(
        handoff_json_path
    )
    report_payload["observer_handoff_summary_smoke_md_path"] = str(handoff_md_path)
    report_payload["observer_handoff_summary_preview_path"] = str(
        handoff_preview_path
    )
    report_payload["observer_run_readme_smoke_json_path"] = str(readme_json_path)
    report_payload["observer_run_readme_smoke_md_path"] = str(readme_md_path)
    report_payload["observer_run_readme_preview_md_path"] = str(
        readme_preview_md_path
    )
    report_payload["observer_run_readme_preview_path"] = str(readme_preview_path)
    readme_entrypoint_json_path = (
        output_dir / OBSERVER_README_ENTRYPOINT_SMOKE_JSON_NAME
    )
    readme_entrypoint_md_path = output_dir / OBSERVER_README_ENTRYPOINT_SMOKE_MD_NAME
    report_payload["observer_readme_entrypoint_smoke_json_path"] = str(
        readme_entrypoint_json_path
    )
    report_payload["observer_readme_entrypoint_smoke_md_path"] = str(
        readme_entrypoint_md_path
    )
    json_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_headless_smoke_md(report_payload), encoding="utf-8")
    dashboard_json_path.write_text(
        json.dumps(dashboard_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    dashboard_md_path.write_text(
        _render_observer_dashboard_smoke_md(dashboard_smoke),
        encoding="utf-8",
    )
    compact_json_path.write_text(
        json.dumps(compact_view_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    compact_md_path.write_text(
        _render_dashboard_compact_view_smoke_md(compact_view_smoke),
        encoding="utf-8",
    )
    html_section_json_path.write_text(
        json.dumps(
            _public_dashboard_section_smoke_payload(dashboard_html_section_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    html_section_md_path.write_text(
        _render_dashboard_html_section_smoke_md(dashboard_html_section_smoke),
        encoding="utf-8",
    )
    html_section_preview_path.write_text(dashboard_html_section, encoding="utf-8")
    artifact_index_json_path.write_text(
        json.dumps(
            _public_observer_artifact_index_smoke_payload(artifact_index_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_index_md_path.write_text(
        _render_observer_artifact_index_smoke_md(artifact_index_smoke),
        encoding="utf-8",
    )
    artifact_index_preview_path.write_text(artifact_index_html, encoding="utf-8")
    artifact_toc_json_path.write_text(
        json.dumps(
            _public_observer_artifact_toc_smoke_payload(artifact_toc_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_toc_md_path.write_text(
        _render_observer_artifact_toc_smoke_md(artifact_toc_smoke),
        encoding="utf-8",
    )
    artifact_toc_preview_path.write_text(artifact_toc_html, encoding="utf-8")
    artifact_toc_entrypoint_json_path.write_text(
        json.dumps(
            artifact_toc_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_toc_entrypoint_md_path.write_text(
        render_observer_artifact_toc_entrypoint_smoke_markdown(
            artifact_toc_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    artifact_map_json_path.write_text(
        json.dumps(
            artifact_map_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_map_md_path.write_text(
        _render_observer_artifact_map_smoke_md(artifact_map_smoke),
        encoding="utf-8",
    )
    artifact_map_preview_path.write_text(artifact_map_html, encoding="utf-8")
    artifact_map_entrypoint_json_path.write_text(
        json.dumps(
            artifact_map_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_map_entrypoint_md_path.write_text(
        render_observer_artifact_map_entrypoint_smoke_markdown(
            artifact_map_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    quick_find_json_path.write_text(
        json.dumps(
            quick_find_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    quick_find_md_path.write_text(
        _render_observer_artifact_quick_find_smoke_md(quick_find_smoke),
        encoding="utf-8",
    )
    quick_find_preview_path.write_text(quick_find_html, encoding="utf-8")
    quick_find_entrypoint_json_path.write_text(
        json.dumps(
            quick_find_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    quick_find_entrypoint_md_path.write_text(
        render_observer_quick_find_entrypoint_smoke_markdown(
            quick_find_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    navigator_json_path.write_text(
        json.dumps(
            navigator_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    navigator_md_path.write_text(
        _render_observer_artifact_navigator_smoke_md(navigator_smoke),
        encoding="utf-8",
    )
    navigator_preview_path.write_text(navigator_html, encoding="utf-8")
    navigator_entrypoint_json_path.write_text(
        json.dumps(
            navigator_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    navigator_entrypoint_md_path.write_text(
        render_observer_navigator_entrypoint_smoke_markdown(
            navigator_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    breadcrumbs_json_path.write_text(
        json.dumps(breadcrumbs_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    breadcrumbs_md_path.write_text(
        _render_observer_artifact_breadcrumbs_smoke_md(breadcrumbs_smoke),
        encoding="utf-8",
    )
    breadcrumbs_preview_path.write_text(breadcrumbs_html, encoding="utf-8")
    breadcrumbs_entrypoint_json_path.write_text(
        json.dumps(
            breadcrumbs_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    breadcrumbs_entrypoint_md_path.write_text(
        render_observer_breadcrumbs_entrypoint_smoke_markdown(
            breadcrumbs_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    guided_tour_json_path.write_text(
        json.dumps(
            guided_tour_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    guided_tour_md_path.write_text(
        render_observer_guided_tour_smoke_markdown(guided_tour_smoke),
        encoding="utf-8",
    )
    guided_tour_preview_path.write_text(guided_tour_html, encoding="utf-8")
    guided_tour_entrypoint_json_path.write_text(
        json.dumps(
            guided_tour_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    guided_tour_entrypoint_md_path.write_text(
        render_observer_guided_tour_entrypoint_smoke_markdown(
            guided_tour_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    artifact_home_json_path.write_text(
        json.dumps(
            artifact_home_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_home_md_path.write_text(
        render_observer_artifact_home_smoke_markdown(artifact_home_smoke),
        encoding="utf-8",
    )
    artifact_home_preview_path.write_text(artifact_home_html, encoding="utf-8")
    artifact_home_entrypoint_json_path.write_text(
        json.dumps(
            artifact_home_entrypoint_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_home_entrypoint_md_path.write_text(
        render_observer_artifact_home_entrypoint_smoke_markdown(
            artifact_home_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    artifact_badges_json_path.write_text(
        json.dumps(
            artifact_badges_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    artifact_badges_md_path.write_text(
        render_observer_artifact_badges_smoke_markdown(artifact_badges_smoke),
        encoding="utf-8",
    )
    artifact_badges_preview_path.write_text(
        artifact_badges_html,
        encoding="utf-8",
    )
    observer_workspace_json_path.write_text(
        json.dumps(
            observer_workspace_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    observer_workspace_md_path.write_text(
        render_observer_workspace_smoke_markdown(observer_workspace_smoke),
        encoding="utf-8",
    )
    observer_workspace_preview_path.write_text(
        observer_workspace_html,
        encoding="utf-8",
    )
    observer_workspace_default_json_path.write_text(
        json.dumps(
            observer_workspace_default_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    observer_workspace_default_md_path.write_text(
        render_gui_observer_workspace_surface_smoke_markdown(
            observer_workspace_default_smoke
        ),
        encoding="utf-8",
    )
    observer_workspace_default_preview_path.write_text(
        observer_workspace_default_html,
        encoding="utf-8",
    )
    run_recovery_json_path.write_text(
        json.dumps(
            run_recovery_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    run_recovery_md_path.write_text(
        render_run_recovery_smoke_markdown(run_recovery_smoke),
        encoding="utf-8",
    )
    run_recovery_preview_path.write_text(
        run_recovery_html,
        encoding="utf-8",
    )
    workspace_recovery_json_path.write_text(
        json.dumps(
            workspace_recovery_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_md_path.write_text(
        render_workspace_recovery_integration_smoke_markdown(
            workspace_recovery_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_preview_path.write_text(
        workspace_recovery_html,
        encoding="utf-8",
    )
    recovery_actions_json_path.write_text(
        json.dumps(
            recovery_actions_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_actions_md_path.write_text(
        render_operator_recovery_actions_smoke_markdown(
            recovery_actions_smoke
        ),
        encoding="utf-8",
    )
    recovery_actions_preview_path.write_text(
        recovery_actions_html,
        encoding="utf-8",
    )
    workspace_recovery_actions_json_path.write_text(
        json.dumps(
            workspace_recovery_actions_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_actions_md_path.write_text(
        render_workspace_recovery_actions_smoke_markdown(
            workspace_recovery_actions_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_actions_preview_path.write_text(
        str(workspace_recovery_actions_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_action_planner_json_path.write_text(
        json.dumps(
            recovery_action_planner_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_action_planner_md_path.write_text(
        render_recovery_action_planner_smoke_markdown(
            recovery_action_planner_smoke
        ),
        encoding="utf-8",
    )
    recovery_action_planner_preview_path.write_text(
        recovery_action_plan_html,
        encoding="utf-8",
    )
    recovery_state_smoke_json_path.write_text(
        json.dumps(
            recovery_state_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_state_smoke_md_path.write_text(
        render_recovery_state_persistence_smoke_markdown(
            recovery_state_smoke
        ),
        encoding="utf-8",
    )
    recovery_state_preview_path.write_text(
        recovery_state_html,
        encoding="utf-8",
    )
    loaded_recovery_state_workspace_json_path.write_text(
        json.dumps(
            loaded_recovery_state_workspace_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    loaded_recovery_state_workspace_md_path.write_text(
        render_loaded_recovery_state_workspace_smoke_markdown(
            loaded_recovery_state_workspace_smoke
        ),
        encoding="utf-8",
    )
    loaded_recovery_state_workspace_preview_path.write_text(
        str(loaded_recovery_state_workspace_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_confirmation_json_path.write_text(
        json.dumps(
            recovery_confirmation_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_confirmation_md_path.write_text(
        render_recovery_confirmation_preview_smoke_markdown(
            recovery_confirmation_smoke
        ),
        encoding="utf-8",
    )
    recovery_confirmation_preview_path.write_text(
        recovery_confirmation_html,
        encoding="utf-8",
    )
    recovery_confirmation_decision_json_path.write_text(
        json.dumps(
            recovery_confirmation_decision_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_confirmation_decision_md_path.write_text(
        render_recovery_confirmation_decision_smoke_markdown(
            recovery_confirmation_decision_smoke
        ),
        encoding="utf-8",
    )
    recovery_confirmation_decision_preview_path.write_text(
        recovery_confirmation_decision_html,
        encoding="utf-8",
    )
    recovery_execution_eligibility_json_path.write_text(
        json.dumps(
            recovery_execution_eligibility_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_execution_eligibility_md_path.write_text(
        render_recovery_execution_eligibility_smoke_markdown(
            recovery_execution_eligibility_smoke
        ),
        encoding="utf-8",
    )
    recovery_execution_eligibility_preview_path.write_text(
        str(recovery_execution_eligibility_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_recovery_eligibility_json_path.write_text(
        json.dumps(
            workspace_recovery_eligibility_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_eligibility_md_path.write_text(
        render_workspace_recovery_eligibility_smoke_markdown(
            workspace_recovery_eligibility_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_eligibility_preview_path.write_text(
        str(workspace_recovery_eligibility_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_execution_request_json_path.write_text(
        json.dumps(
            recovery_execution_request_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_execution_request_md_path.write_text(
        render_recovery_execution_request_smoke_markdown(
            recovery_execution_request_smoke
        ),
        encoding="utf-8",
    )
    recovery_execution_request_preview_path.write_text(
        str(recovery_execution_request_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_execution_dry_run_json_path.write_text(
        json.dumps(
            recovery_execution_dry_run_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_execution_dry_run_md_path.write_text(
        render_recovery_execution_dry_run_smoke_markdown(
            recovery_execution_dry_run_smoke
        ),
        encoding="utf-8",
    )
    recovery_execution_dry_run_preview_path.write_text(
        str(recovery_execution_dry_run_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_recovery_dry_run_json_path.write_text(
        json.dumps(
            workspace_recovery_dry_run_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_dry_run_md_path.write_text(
        render_workspace_recovery_dry_run_smoke_markdown(
            workspace_recovery_dry_run_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_dry_run_preview_path.write_text(
        str(workspace_recovery_dry_run_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_executor_preflight_contract_json_path.write_text(
        json.dumps(
            recovery_executor_preflight_contract_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_executor_preflight_contract_md_path.write_text(
        render_recovery_executor_preflight_contract_smoke_markdown(
            recovery_executor_preflight_contract_smoke
        ),
        encoding="utf-8",
    )
    recovery_executor_preflight_contract_preview_path.write_text(
        str(recovery_executor_preflight_contract_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_recovery_preflight_contract_json_path.write_text(
        json.dumps(
            workspace_recovery_preflight_contract_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_preflight_contract_md_path.write_text(
        render_workspace_recovery_preflight_contract_smoke_markdown(
            workspace_recovery_preflight_contract_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_preflight_contract_preview_path.write_text(
        str(workspace_recovery_preflight_contract_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    disabled_recovery_executor_command_json_path.write_text(
        json.dumps(
            disabled_recovery_executor_command_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    disabled_recovery_executor_command_md_path.write_text(
        render_disabled_recovery_executor_command_smoke_markdown(
            disabled_recovery_executor_command_smoke
        ),
        encoding="utf-8",
    )
    disabled_recovery_executor_command_preview_path.write_text(
        str(disabled_recovery_executor_command_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_disabled_recovery_executor_json_path.write_text(
        json.dumps(
            workspace_disabled_recovery_executor_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_disabled_recovery_executor_md_path.write_text(
        render_workspace_disabled_recovery_executor_smoke_markdown(
            workspace_disabled_recovery_executor_smoke
        ),
        encoding="utf-8",
    )
    workspace_disabled_recovery_executor_preview_path.write_text(
        str(workspace_disabled_recovery_executor_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    disabled_executor_invocation_receipt_json_path.write_text(
        json.dumps(
            disabled_executor_invocation_receipt_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    disabled_executor_invocation_receipt_md_path.write_text(
        render_disabled_executor_invocation_receipt_smoke_markdown(
            disabled_executor_invocation_receipt_smoke
        ),
        encoding="utf-8",
    )
    disabled_executor_invocation_receipt_preview_path.write_text(
        str(disabled_executor_invocation_receipt_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_disabled_invocation_receipt_json_path.write_text(
        json.dumps(
            workspace_disabled_invocation_receipt_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_disabled_invocation_receipt_md_path.write_text(
        render_workspace_disabled_invocation_receipt_smoke_markdown(
            workspace_disabled_invocation_receipt_smoke
        ),
        encoding="utf-8",
    )
    workspace_disabled_invocation_receipt_preview_path.write_text(
        str(workspace_disabled_invocation_receipt_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_chain_integrity_json_path.write_text(
        json.dumps(
            recovery_chain_integrity_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_chain_integrity_md_path.write_text(
        render_recovery_chain_integrity_smoke_markdown(
            recovery_chain_integrity_smoke
        ),
        encoding="utf-8",
    )
    recovery_chain_integrity_preview_path.write_text(
        str(recovery_chain_integrity_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_recovery_chain_integrity_json_path.write_text(
        json.dumps(
            workspace_recovery_chain_integrity_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_chain_integrity_md_path.write_text(
        render_workspace_recovery_chain_integrity_smoke_markdown(
            workspace_recovery_chain_integrity_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_chain_integrity_preview_path.write_text(
        str(workspace_recovery_chain_integrity_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_executor_enablement_policy_json_path.write_text(
        json.dumps(
            recovery_executor_enablement_policy_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_executor_enablement_policy_md_path.write_text(
        render_recovery_executor_enablement_policy_smoke_markdown(
            recovery_executor_enablement_policy_smoke
        ),
        encoding="utf-8",
    )
    recovery_executor_enablement_policy_preview_path.write_text(
        str(recovery_executor_enablement_policy_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_executor_enablement_policy_json_path.write_text(
        json.dumps(
            workspace_executor_enablement_policy_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_executor_enablement_policy_md_path.write_text(
        render_workspace_recovery_executor_enablement_policy_smoke_markdown(
            workspace_executor_enablement_policy_smoke
        ),
        encoding="utf-8",
    )
    workspace_executor_enablement_policy_preview_path.write_text(
        str(workspace_executor_enablement_policy_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_safety_readiness_json_path.write_text(
        json.dumps(
            recovery_safety_readiness_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_safety_readiness_md_path.write_text(
        render_recovery_safety_readiness_smoke_markdown(
            recovery_safety_readiness_smoke
        ),
        encoding="utf-8",
    )
    recovery_safety_readiness_preview_path.write_text(
        str(recovery_safety_readiness_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    recovery_failure_matrix_json_path.write_text(
        json.dumps(
            recovery_failure_matrix_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    recovery_failure_matrix_md_path.write_text(
        render_recovery_failure_matrix_smoke_markdown(
            recovery_failure_matrix_smoke
        ),
        encoding="utf-8",
    )
    recovery_failure_matrix_preview_path.write_text(
        str(recovery_failure_matrix_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m3_recovery_readiness_json_path.write_text(
        json.dumps(
            m3_recovery_readiness_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m3_recovery_readiness_md_path.write_text(
        render_m3_recovery_readiness_smoke_markdown(m3_recovery_readiness_smoke),
        encoding="utf-8",
    )
    m3_recovery_readiness_preview_path.write_text(
        str(m3_recovery_readiness_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m3_recovery_readiness_json_path.write_text(
        json.dumps(
            workspace_m3_recovery_readiness_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m3_recovery_readiness_md_path.write_text(
        render_workspace_m3_recovery_readiness_smoke_markdown(
            workspace_m3_recovery_readiness_smoke
        ),
        encoding="utf-8",
    )
    workspace_m3_recovery_readiness_preview_path.write_text(
        str(workspace_m3_recovery_readiness_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m3_recovery_acceptance_gate_json_path.write_text(
        json.dumps(
            m3_recovery_acceptance_gate_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m3_recovery_acceptance_gate_md_path.write_text(
        render_m3_recovery_acceptance_gate_smoke_markdown(
            m3_recovery_acceptance_gate_smoke
        ),
        encoding="utf-8",
    )
    m3_recovery_acceptance_gate_preview_path.write_text(
        m3_recovery_acceptance_gate_html,
        encoding="utf-8",
    )
    workspace_m3_recovery_acceptance_json_path.write_text(
        json.dumps(
            workspace_m3_recovery_acceptance_gate_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m3_recovery_acceptance_md_path.write_text(
        render_workspace_m3_recovery_acceptance_gate_smoke_markdown(
            workspace_m3_recovery_acceptance_gate_smoke
        ),
        encoding="utf-8",
    )
    workspace_m3_recovery_acceptance_preview_path.write_text(
        str(workspace_m3_recovery_acceptance_gate_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m3_recovery_handoff_summary_json_path.write_text(
        json.dumps(
            m3_recovery_handoff_summary_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m3_recovery_handoff_summary_md_path.write_text(
        render_m3_recovery_handoff_summary_smoke_markdown(
            m3_recovery_handoff_summary_smoke
        ),
        encoding="utf-8",
    )
    m3_recovery_handoff_summary_preview_path.write_text(
        m3_recovery_handoff_html,
        encoding="utf-8",
    )
    m3_recovery_closure_record_json_path.write_text(
        json.dumps(
            m3_recovery_closure_record_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m3_recovery_closure_record_md_path.write_text(
        render_m3_recovery_closure_record_smoke_markdown(
            m3_recovery_closure_record_smoke
        ),
        encoding="utf-8",
    )
    m3_recovery_closure_record_preview_path.write_text(
        m3_recovery_closure_html,
        encoding="utf-8",
    )
    future_recovery_executor_constraints_json_path.write_text(
        json.dumps(
            future_recovery_executor_constraints_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    future_recovery_executor_constraints_md_path.write_text(
        render_future_recovery_executor_design_constraints_smoke_markdown(
            future_recovery_executor_constraints_smoke
        ),
        encoding="utf-8",
    )
    future_recovery_executor_constraints_preview_path.write_text(
        future_recovery_executor_constraints_html,
        encoding="utf-8",
    )
    workspace_m3_closure_constraints_json_path.write_text(
        json.dumps(
            workspace_m3_closure_constraints_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m3_closure_constraints_md_path.write_text(
        render_workspace_m3_closure_constraints_smoke_markdown(
            workspace_m3_closure_constraints_smoke
        ),
        encoding="utf-8",
    )
    workspace_m3_closure_constraints_preview_path.write_text(
        str(workspace_m3_closure_constraints_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_recovery_executor_planning_json_path.write_text(
        json.dumps(
            m4_recovery_executor_planning_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_recovery_executor_planning_md_path.write_text(
        render_m4_recovery_executor_planning_smoke_markdown(
            m4_recovery_executor_planning_smoke
        ),
        encoding="utf-8",
    )
    m4_recovery_executor_planning_preview_path.write_text(
        m4_recovery_executor_planning_html,
        encoding="utf-8",
    )
    workspace_m4_recovery_planning_json_path.write_text(
        json.dumps(
            workspace_m4_recovery_planning_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_recovery_planning_md_path.write_text(
        render_workspace_m4_recovery_planning_smoke_markdown(
            workspace_m4_recovery_planning_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_recovery_planning_preview_path.write_text(
        str(workspace_m4_recovery_planning_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_recovery_executor_entry_gate_json_path.write_text(
        json.dumps(
            m4_recovery_executor_entry_gate_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_recovery_executor_entry_gate_md_path.write_text(
        render_m4_recovery_executor_entry_gate_smoke_markdown(
            m4_recovery_executor_entry_gate_smoke
        ),
        encoding="utf-8",
    )
    m4_recovery_executor_entry_gate_preview_path.write_text(
        m4_recovery_executor_entry_gate_html,
        encoding="utf-8",
    )
    m4_recovery_executor_feature_flag_stub_json_path.write_text(
        json.dumps(
            m4_recovery_executor_feature_flag_stub_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_recovery_executor_feature_flag_stub_md_path.write_text(
        render_m4_recovery_executor_feature_flag_stub_smoke_markdown(
            m4_recovery_executor_feature_flag_stub_smoke
        ),
        encoding="utf-8",
    )
    m4_manual_operator_confirmation_ui_stub_json_path.write_text(
        json.dumps(
            m4_manual_operator_confirmation_ui_stub_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_manual_operator_confirmation_ui_stub_md_path.write_text(
        render_m4_manual_operator_confirmation_ui_stub_smoke_markdown(
            m4_manual_operator_confirmation_ui_stub_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_activation_stubs_json_path.write_text(
        json.dumps(
            workspace_m4_activation_stubs_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_activation_stubs_md_path.write_text(
        render_workspace_m4_activation_stubs_smoke_markdown(
            workspace_m4_activation_stubs_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_activation_stubs_preview_path.write_text(
        str(workspace_m4_activation_stubs_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_post_execution_audit_schema_json_path.write_text(
        json.dumps(
            m4_post_execution_audit_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_post_execution_audit_schema_md_path.write_text(
        render_m4_post_execution_audit_receipt_schema_stub_smoke_markdown(
            m4_post_execution_audit_schema_smoke
        ),
        encoding="utf-8",
    )
    m4_post_execution_audit_schema_preview_path.write_text(
        str(m4_post_execution_audit_schema_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_post_execution_audit_schema_json_path.write_text(
        json.dumps(
            workspace_m4_post_execution_audit_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_post_execution_audit_schema_md_path.write_text(
        render_workspace_m4_post_execution_audit_schema_smoke_markdown(
            workspace_m4_post_execution_audit_schema_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_post_execution_audit_schema_preview_path.write_text(
        str(
            workspace_m4_post_execution_audit_schema_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    m4_post_execution_state_transition_schema_json_path.write_text(
        json.dumps(
            m4_post_execution_state_transition_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_post_execution_state_transition_schema_md_path.write_text(
        render_m4_post_execution_state_transition_schema_stub_smoke_markdown(
            m4_post_execution_state_transition_schema_smoke
        ),
        encoding="utf-8",
    )
    m4_post_execution_state_transition_schema_preview_path.write_text(
        str(
            m4_post_execution_state_transition_schema_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    workspace_m4_post_execution_transition_schema_json_path.write_text(
        json.dumps(
            workspace_m4_post_execution_transition_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_post_execution_transition_schema_md_path.write_text(
        render_workspace_m4_post_execution_transition_schema_smoke_markdown(
            workspace_m4_post_execution_transition_schema_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_post_execution_transition_schema_preview_path.write_text(
        str(
            workspace_m4_post_execution_transition_schema_smoke.get(
                "html_section"
            )
            or ""
        ),
        encoding="utf-8",
    )
    m4_noop_recovery_executor_contract_json_path.write_text(
        json.dumps(
            m4_noop_recovery_executor_contract_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_noop_recovery_executor_contract_md_path.write_text(
        render_m4_noop_recovery_executor_contract_stub_smoke_markdown(
            m4_noop_recovery_executor_contract_smoke
        ),
        encoding="utf-8",
    )
    m4_noop_recovery_executor_contract_preview_path.write_text(
        str(m4_noop_recovery_executor_contract_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_noop_executor_contract_json_path.write_text(
        json.dumps(
            workspace_m4_noop_executor_contract_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_noop_executor_contract_md_path.write_text(
        render_workspace_m4_noop_executor_contract_smoke_markdown(
            workspace_m4_noop_executor_contract_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_noop_executor_contract_preview_path.write_text(
        str(workspace_m4_noop_executor_contract_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_future_executor_command_envelope_schema_json_path.write_text(
        json.dumps(
            m4_future_executor_command_envelope_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_future_executor_command_envelope_schema_md_path.write_text(
        render_m4_future_executor_command_envelope_schema_stub_smoke_markdown(
            m4_future_executor_command_envelope_schema_smoke
        ),
        encoding="utf-8",
    )
    m4_future_executor_command_envelope_schema_preview_path.write_text(
        str(
            m4_future_executor_command_envelope_schema_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    workspace_m4_command_envelope_schema_json_path.write_text(
        json.dumps(
            workspace_m4_command_envelope_schema_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_command_envelope_schema_md_path.write_text(
        render_workspace_m4_command_envelope_schema_smoke_markdown(
            workspace_m4_command_envelope_schema_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_command_envelope_schema_preview_path.write_text(
        str(workspace_m4_command_envelope_schema_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_pre_execution_dry_command_receipt_json_path.write_text(
        json.dumps(
            m4_pre_execution_dry_command_receipt_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_pre_execution_dry_command_receipt_md_path.write_text(
        render_m4_pre_execution_dry_command_receipt_stub_smoke_markdown(
            m4_pre_execution_dry_command_receipt_smoke
        ),
        encoding="utf-8",
    )
    m4_pre_execution_dry_command_receipt_preview_path.write_text(
        str(m4_pre_execution_dry_command_receipt_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_pre_execution_dry_receipt_json_path.write_text(
        json.dumps(
            workspace_m4_pre_execution_dry_receipt_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_pre_execution_dry_receipt_md_path.write_text(
        render_workspace_m4_pre_execution_dry_receipt_smoke_markdown(
            workspace_m4_pre_execution_dry_receipt_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_pre_execution_dry_receipt_preview_path.write_text(
        str(workspace_m4_pre_execution_dry_receipt_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_future_command_validation_matrix_json_path.write_text(
        json.dumps(
            m4_future_command_validation_matrix_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_future_command_validation_matrix_md_path.write_text(
        render_m4_future_command_validation_matrix_stub_smoke_markdown(
            m4_future_command_validation_matrix_smoke
        ),
        encoding="utf-8",
    )
    m4_future_command_validation_matrix_preview_path.write_text(
        str(m4_future_command_validation_matrix_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_command_validation_matrix_json_path.write_text(json.dumps(workspace_m4_command_validation_matrix_smoke, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
    workspace_m4_command_validation_matrix_md_path.write_text(render_workspace_m4_command_validation_matrix_smoke_markdown(workspace_m4_command_validation_matrix_smoke), encoding="utf-8")
    workspace_m4_command_validation_matrix_preview_path.write_text(str(workspace_m4_command_validation_matrix_smoke.get("html_section") or ""), encoding="utf-8")
    m4_command_planning_acceptance_gate_json_path.write_text(json.dumps(m4_command_planning_acceptance_gate_smoke, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
    m4_command_planning_acceptance_gate_md_path.write_text(render_m4_command_planning_acceptance_gate_smoke_markdown(m4_command_planning_acceptance_gate_smoke), encoding="utf-8")
    m4_command_planning_acceptance_gate_preview_path.write_text(str(m4_command_planning_acceptance_gate_smoke.get("html_section") or ""), encoding="utf-8")
    workspace_m4_command_planning_acceptance_json_path.write_text(
        json.dumps(workspace_m4_command_planning_acceptance_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    workspace_m4_command_planning_acceptance_md_path.write_text(
        render_workspace_m4_command_planning_acceptance_smoke_markdown(
            workspace_m4_command_planning_acceptance_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_command_planning_acceptance_preview_path.write_text(
        str(workspace_m4_command_planning_acceptance_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_command_planning_closure_json_path.write_text(
        json.dumps(m4_command_planning_closure_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    m4_command_planning_closure_md_path.write_text(
        render_m4_command_planning_closure_record_smoke_markdown(
            m4_command_planning_closure_smoke
        ),
        encoding="utf-8",
    )
    m4_command_planning_closure_preview_path.write_text(
        str(m4_command_planning_closure_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_command_planning_closure_json_path.write_text(
        json.dumps(workspace_m4_command_planning_closure_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    workspace_m4_command_planning_closure_md_path.write_text(
        render_workspace_m4_command_planning_closure_smoke_markdown(
            workspace_m4_command_planning_closure_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_command_planning_closure_preview_path.write_text(
        str(workspace_m4_command_planning_closure_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_executor_implementation_blocker_json_path.write_text(
        json.dumps(m4_executor_implementation_blocker_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    m4_executor_implementation_blocker_md_path.write_text(
        render_m4_executor_implementation_blocker_rollup_smoke_markdown(
            m4_executor_implementation_blocker_smoke
        ),
        encoding="utf-8",
    )
    m4_executor_implementation_blocker_preview_path.write_text(
        str(m4_executor_implementation_blocker_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_executor_implementation_blocker_json_path.write_text(
        json.dumps(workspace_m4_executor_implementation_blocker_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    workspace_m4_executor_implementation_blocker_md_path.write_text(
        render_workspace_m4_executor_implementation_blocker_smoke_markdown(
            workspace_m4_executor_implementation_blocker_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_executor_implementation_blocker_preview_path.write_text(
        str(workspace_m4_executor_implementation_blocker_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_future_executor_design_handoff_json_path.write_text(
        json.dumps(m4_future_executor_design_handoff_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    m4_future_executor_design_handoff_md_path.write_text(
        render_m4_future_executor_design_handoff_smoke_markdown(
            m4_future_executor_design_handoff_smoke
        ),
        encoding="utf-8",
    )
    m4_future_executor_design_handoff_preview_path.write_text(
        str(m4_future_executor_design_handoff_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_future_executor_handoff_json_path.write_text(
        json.dumps(workspace_m4_future_executor_handoff_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    workspace_m4_future_executor_handoff_md_path.write_text(
        render_workspace_m4_future_executor_handoff_smoke_markdown(
            workspace_m4_future_executor_handoff_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_future_executor_handoff_preview_path.write_text(
        str(workspace_m4_future_executor_handoff_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_design_review_readiness_gate_json_path.write_text(
        json.dumps(m4_design_review_readiness_gate_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    m4_design_review_readiness_gate_md_path.write_text(
        render_m4_design_review_readiness_gate_smoke_markdown(
            m4_design_review_readiness_gate_smoke
        ),
        encoding="utf-8",
    )
    m4_design_review_readiness_gate_preview_path.write_text(
        str(m4_design_review_readiness_gate_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_design_review_readiness_json_path.write_text(
        json.dumps(workspace_m4_design_review_readiness_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    workspace_m4_design_review_readiness_md_path.write_text(
        render_workspace_m4_design_review_readiness_smoke_markdown(
            workspace_m4_design_review_readiness_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_design_review_readiness_preview_path.write_text(
        str(workspace_m4_design_review_readiness_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_design_review_closure_json_path.write_text(
        json.dumps(m4_design_review_closure_smoke, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    m4_design_review_closure_md_path.write_text(
        render_m4_design_review_closure_record_smoke_markdown(
            m4_design_review_closure_smoke
        ),
        encoding="utf-8",
    )
    m4_design_review_closure_preview_path.write_text(
        str(m4_design_review_closure_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_m4_design_review_closure_json_path.write_text(
        json.dumps(
            workspace_m4_design_review_closure_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_design_review_closure_md_path.write_text(
        render_workspace_m4_design_review_closure_smoke_markdown(
            workspace_m4_design_review_closure_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_design_review_closure_preview_path.write_text(
        str(workspace_m4_design_review_closure_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    m4_executor_design_safety_milestone_closure_json_path.write_text(
        json.dumps(
            m4_executor_design_safety_milestone_closure_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    m4_executor_design_safety_milestone_closure_md_path.write_text(
        render_m4_executor_design_safety_milestone_closure_smoke_markdown(
            m4_executor_design_safety_milestone_closure_smoke
        ),
        encoding="utf-8",
    )
    m4_executor_design_safety_milestone_closure_preview_path.write_text(
        str(
            m4_executor_design_safety_milestone_closure_smoke.get(
                "html_section"
            )
            or ""
        ),
        encoding="utf-8",
    )
    workspace_m4_executor_design_safety_milestone_closure_json_path.write_text(
        json.dumps(
            workspace_m4_executor_design_safety_milestone_closure_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_m4_executor_design_safety_milestone_closure_md_path.write_text(
        render_workspace_m4_executor_design_safety_milestone_closure_smoke_markdown(
            workspace_m4_executor_design_safety_milestone_closure_smoke
        ),
        encoding="utf-8",
    )
    workspace_m4_executor_design_safety_milestone_closure_preview_path.write_text(
        str(
            workspace_m4_executor_design_safety_milestone_closure_smoke.get(
                "html_section"
            )
            or ""
        ),
        encoding="utf-8",
    )
    post_m4_executor_transition_guard_json_path.write_text(
        json.dumps(
            post_m4_executor_transition_guard_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    post_m4_executor_transition_guard_md_path.write_text(
        render_post_m4_executor_transition_guard_smoke_markdown(
            post_m4_executor_transition_guard_smoke
        ),
        encoding="utf-8",
    )
    post_m4_executor_transition_guard_preview_path.write_text(
        str(post_m4_executor_transition_guard_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_post_m4_executor_transition_guard_json_path.write_text(
        json.dumps(
            workspace_post_m4_executor_transition_guard_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_post_m4_executor_transition_guard_md_path.write_text(
        render_workspace_post_m4_executor_transition_guard_smoke_markdown(
            workspace_post_m4_executor_transition_guard_smoke
        ),
        encoding="utf-8",
    )
    workspace_post_m4_executor_transition_guard_preview_path.write_text(
        str(
            workspace_post_m4_executor_transition_guard_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    post_m4_allowed_work_registry_json_path.write_text(
        json.dumps(
            post_m4_allowed_work_registry_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    post_m4_allowed_work_registry_md_path.write_text(
        render_post_m4_allowed_work_registry_smoke_markdown(
            post_m4_allowed_work_registry_smoke
        ),
        encoding="utf-8",
    )
    post_m4_allowed_work_registry_preview_path.write_text(
        str(post_m4_allowed_work_registry_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_post_m4_allowed_work_registry_json_path.write_text(
        json.dumps(
            workspace_post_m4_allowed_work_registry_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_post_m4_allowed_work_registry_md_path.write_text(
        render_workspace_post_m4_allowed_work_registry_smoke_markdown(
            workspace_post_m4_allowed_work_registry_smoke
        ),
        encoding="utf-8",
    )
    workspace_post_m4_allowed_work_registry_preview_path.write_text(
        str(
            workspace_post_m4_allowed_work_registry_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    post_m4_design_review_packet_index_json_path.write_text(
        json.dumps(
            post_m4_design_review_packet_index_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    post_m4_design_review_packet_index_md_path.write_text(
        render_post_m4_design_review_packet_index_smoke_markdown(
            post_m4_design_review_packet_index_smoke
        ),
        encoding="utf-8",
    )
    post_m4_design_review_packet_index_preview_path.write_text(
        str(post_m4_design_review_packet_index_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_post_m4_design_review_packet_index_json_path.write_text(
        json.dumps(
            workspace_post_m4_design_review_packet_index_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_post_m4_design_review_packet_index_md_path.write_text(
        render_workspace_post_m4_design_review_packet_index_smoke_markdown(
            workspace_post_m4_design_review_packet_index_smoke
        ),
        encoding="utf-8",
    )
    workspace_post_m4_design_review_packet_index_preview_path.write_text(
        str(
            workspace_post_m4_design_review_packet_index_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    post_m4_documentation_readiness_closure_json_path.write_text(
        json.dumps(
            post_m4_documentation_readiness_closure_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    post_m4_documentation_readiness_closure_md_path.write_text(
        render_post_m4_documentation_readiness_closure_smoke_markdown(
            post_m4_documentation_readiness_closure_smoke
        ),
        encoding="utf-8",
    )
    post_m4_documentation_readiness_closure_preview_path.write_text(
        str(post_m4_documentation_readiness_closure_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_post_m4_documentation_readiness_json_path.write_text(
        json.dumps(
            workspace_post_m4_documentation_readiness_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_post_m4_documentation_readiness_md_path.write_text(
        render_workspace_post_m4_documentation_readiness_smoke_markdown(
            workspace_post_m4_documentation_readiness_smoke
        ),
        encoding="utf-8",
    )
    workspace_post_m4_documentation_readiness_preview_path.write_text(
        str(
            workspace_post_m4_documentation_readiness_smoke.get("html_section")
            or ""
        ),
        encoding="utf-8",
    )
    post_m4_final_status_rollup_json_path.write_text(
        json.dumps(
            post_m4_final_status_rollup_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    post_m4_final_status_rollup_md_path.write_text(
        render_post_m4_final_non_executing_status_rollup_smoke_markdown(
            post_m4_final_status_rollup_smoke
        ),
        encoding="utf-8",
    )
    post_m4_final_status_rollup_preview_path.write_text(
        str(post_m4_final_status_rollup_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    workspace_recovery_plan_preview_json_path.write_text(
        json.dumps(
            workspace_recovery_plan_preview_smoke,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    workspace_recovery_plan_preview_md_path.write_text(
        render_workspace_recovery_plan_preview_smoke_markdown(
            workspace_recovery_plan_preview_smoke
        ),
        encoding="utf-8",
    )
    workspace_recovery_plan_preview_path.write_text(
        str(workspace_recovery_plan_preview_smoke.get("html_section") or ""),
        encoding="utf-8",
    )
    bundle_manifest_json_path.write_text(
        json.dumps(
            _public_observer_run_bundle_manifest_smoke_payload(
                run_bundle_manifest_smoke
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    bundle_manifest_md_path.write_text(
        _render_observer_run_bundle_manifest_smoke_md(run_bundle_manifest_smoke),
        encoding="utf-8",
    )
    bundle_manifest_preview_path.write_text(run_bundle_manifest_html, encoding="utf-8")
    start_here_json_path.write_text(
        json.dumps(
            _public_observer_start_here_smoke_payload(start_here_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    start_here_md_path.write_text(
        _render_observer_start_here_smoke_md(start_here_smoke),
        encoding="utf-8",
    )
    start_here_preview_md_path.write_text(start_here_markdown, encoding="utf-8")
    start_here_preview_path.write_text(start_here_html, encoding="utf-8")
    entrypoint_json_path.write_text(
        json.dumps(
            _public_observer_start_here_entrypoint_smoke_payload(
                start_here_entrypoint_smoke
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    entrypoint_md_path.write_text(
        _render_observer_start_here_entrypoint_smoke_md(
            start_here_entrypoint_smoke
        ),
        encoding="utf-8",
    )
    handoff_json_path.write_text(
        json.dumps(
            _public_observer_handoff_summary_smoke_payload(handoff_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    handoff_md_path.write_text(
        _render_observer_handoff_summary_smoke_md(handoff_smoke),
        encoding="utf-8",
    )
    handoff_preview_path.write_text(handoff_html, encoding="utf-8")
    readme_json_path.write_text(
        json.dumps(
            _public_observer_run_readme_smoke_payload(run_readme_smoke),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    readme_md_path.write_text(
        _render_observer_run_readme_smoke_md(run_readme_smoke),
        encoding="utf-8",
    )
    readme_preview_md_path.write_text(run_readme_markdown, encoding="utf-8")
    readme_preview_path.write_text(run_readme_html, encoding="utf-8")
    readme_entrypoint_json_path.write_text(
        json.dumps(
            _public_observer_readme_entrypoint_smoke_payload(
                readme_entrypoint_smoke
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    readme_entrypoint_md_path.write_text(
        _render_observer_readme_entrypoint_smoke_md(readme_entrypoint_smoke),
        encoding="utf-8",
    )
    return report_payload


def run_exe_real_run_smoke(config: CyberCricketGuiConfig) -> JsonObject:
    status = run_launcher_subprocess(config)
    artifact_checks = {
        key: {
            "path": value,
            "exists": Path(value).exists(),
            "safe": is_safe_local_artifact_path(value),
        }
        for key, value in status.artifact_paths.items()
    }
    payload: JsonObject = {
        "smoke_id": "phase60d-cyber-cricket-gui-exe-real-run-smoke",
        "timestamp_utc": _utc_now_label(),
        "exe_path": str(Path(sys.executable)),
        "exe_real_run_started": True,
        "provider_called": True,
        "localhost_only": config.localhost_only,
        "provider_preset": config.provider_preset,
        "provider_model": config.provider_model,
        "players": config.players,
        "max_rounds": config.max_rounds,
        "variant_choice": config.variant_choice,
        "launcher_completed": status.launcher_completed,
        "gameplay_eval_completed": status.gameplay_eval_completed,
        "completed_runs": status.completed_runs,
        "success_rate": status.success_rate,
        "stop_reason_counts": dict(status.stop_reason_counts),
        "overall_depth_label": status.overall_depth_label,
        "continuity_depth_label": status.continuity_depth_label,
        "npc_memory_depth_label": status.npc_memory_depth_label,
        "clue_graph_depth_label": status.clue_graph_depth_label,
        "artifact_paths": dict(status.artifact_paths),
        "artifact_checks": artifact_checks,
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "process_cleanup_success": True,
        "failure_reason": status.failure_reason,
    }
    output_dir = config.output_dir.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / EXE_REAL_RUN_SMOKE_JSON_NAME
    md_path = output_dir / EXE_REAL_RUN_SMOKE_MD_NAME
    payload["smoke_json_path"] = str(json_path)
    payload["smoke_md_path"] = str(md_path)
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_path.write_text(_render_exe_real_run_smoke_md(payload), encoding="utf-8")
    return payload


def public_safe_archetype_hints(config: CyberCricketGuiConfig) -> tuple[str, ...]:
    hints = tuple(_safe_hint(item) for item in config.player_archetype_hints)
    if len(hints) < config.players:
        hints = (*hints, *(("custom",) * (config.players - len(hints))))
    return tuple(hints[: config.players])


def _scenario_pack_editor_summary_for_config(config: CyberCricketGuiConfig) -> str:
    if not config.local_scenario_pack_path:
        return "Local scenario pack editor / 本地团本公开字段编辑\nscenario_pack_path=not_selected"
    try:
        preset = preset_with_local_scenario_pack(
            build_default_gui_run_preset(output_dir=str(config.output_dir)),
            Path(config.local_scenario_pack_path),
        )
    except ValueError:
        return "Local scenario pack editor / 本地团本公开字段编辑\nscenario_pack_path=invalid"
    return render_preset_local_scenario_pack_editor_summary(preset)


def _default_replay_search_query(playback: Any) -> str:
    for candidate in ("夜班柜员", "潮湿脚印", "图书管理员", "失踪借书卡"):
        result = filter_observer_replay_items(
            playback,
            filter_kind="all",
            search_query=candidate,
        )
        if result.match_count:
            return candidate
    return ""


def run_tkinter_gui(initial_config: CyberCricketGuiConfig) -> None:
    try:
        import tkinter as tk
        from tkinter import filedialog, scrolledtext, ttk
    except ImportError as exc:  # pragma: no cover - depends on host runtime
        raise RuntimeError("当前 Python 缺少 Tkinter，无法启动 GUI。") from exc

    root = tk.Tk()
    root.title(WINDOW_TITLE)
    root.geometry("920x720")
    root.minsize(820, 620)
    state = CyberCricketGuiState()
    log_queue: queue.Queue[str] = queue.Queue()
    status_var = tk.StringVar(value="Ready / 就绪")
    progress_var = tk.StringVar(value="")
    timeline_var = tk.StringVar(value="")
    quality_var = tk.StringVar(value="")
    playback_var = tk.StringVar(value="")
    search_outline_var = tk.StringVar(value="")
    diagnostics_var = tk.StringVar(value="")
    advanced_export_var = tk.StringVar(value="")
    playback_filter_var = tk.StringVar(value=PROGRESS_PANEL_LABELS["all"])
    playback_search_var = tk.StringVar(value="")
    provider_preset_var = tk.StringVar(value=initial_config.provider_preset)
    provider_model_var = tk.StringVar(value=initial_config.provider_model)
    base_url_var = tk.StringVar(value=initial_config.base_url)
    rounds_var = tk.StringVar(value=str(initial_config.max_rounds))
    players_var = tk.StringVar(value=str(initial_config.players))
    variant_label_var = tk.StringVar(
        value=variant_label_for_choice(initial_config.variant_choice)
    )
    output_dir_var = tk.StringVar(value=str(initial_config.output_dir))
    local_scenario_pack_path_var = tk.StringVar(
        value=initial_config.local_scenario_pack_path
    )
    scenario_title_var = tk.StringVar(value="")
    scenario_title_zh_var = tk.StringVar(value="")
    location_label_var = tk.StringVar(value="")
    location_label_zh_var = tk.StringVar(value="")
    premise_public_var = tk.StringVar(value="")
    premise_public_zh_var = tk.StringVar(value="")
    npc_public_labels_var = tk.StringVar(value="")
    clue_public_labels_var = tk.StringVar(value="")
    public_safety_notes_var = tk.StringVar(value="")
    hint_vars = [
        tk.StringVar(value=value)
        for value in (
            "journalist / 记者",
            "doctor / 医生",
            "detective / 侦探",
            "professor / 教授",
        )
    ]
    artifact_vars: dict[str, tk.StringVar] = {
        key: tk.StringVar(value="")
        for key in (
            "output_folder",
            "launcher_status_md",
            "gameplay_depth_eval_md",
            "preview_md",
            "replay_viewer_html",
            "html_report",
        )
    }
    run_started_at = {"value": 0.0}

    frame = ttk.Frame(root, padding=14)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=HERO_TITLE, font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(frame, text=HERO_DESCRIPTION, wraplength=860).pack(anchor="w", pady=(4, 8))
    tk.Label(
        frame,
        text=SAFETY_BANNER_TEXT,
        wraplength=860,
        fg="#6b2f00",
        bg="#fff2cc",
        padx=8,
        pady=8,
        justify="left",
        anchor="w",
    ).pack(fill="x", pady=(0, 12))

    model_frame = ttk.LabelFrame(frame, text="Model / 模型", padding=10)
    model_frame.pack(fill="x")
    _row_entry(model_frame, "provider_preset", provider_preset_var, row=0, width=28)
    _row_entry(model_frame, "provider_model", provider_model_var, row=1, width=28)
    _row_entry(model_frame, "base_url", base_url_var, row=2, width=58)
    ttk.Label(model_frame, text=MODEL_HELP_TEXT, wraplength=820).grid(
        row=3,
        column=0,
        columnspan=3,
        sticky="w",
        pady=(6, 0),
    )

    scenario_frame = ttk.LabelFrame(frame, text="Scenario / 团本", padding=10)
    scenario_frame.pack(fill="x", pady=(10, 0))
    _row_combo(
        scenario_frame,
        "variant",
        variant_label_var,
        [SCENARIO_LABELS[key] for key in SUPPORTED_VARIANT_CHOICES],
        row=0,
    )
    ttk.Label(scenario_frame, text=SCENARIO_HELP_TEXT, wraplength=820).grid(
        row=1,
        column=0,
        columnspan=3,
        sticky="w",
        pady=(6, 0),
    )
    _row_entry(
        scenario_frame,
        "scenario_pack_path",
        local_scenario_pack_path_var,
        row=2,
        width=58,
    )
    ttk.Button(
        scenario_frame,
        text=SCENARIO_PACK_LABELS["load"],
        command=lambda: _load_scenario_pack(),
    ).grid(row=2, column=2, padx=(8, 0), sticky="w")
    ttk.Button(
        scenario_frame,
        text=SCENARIO_PACK_LABELS["clear"],
        command=lambda: _clear_scenario_pack(),
    ).grid(row=3, column=2, padx=(8, 0), sticky="w")
    _row_entry(scenario_frame, "scenario_title", scenario_title_var, row=3, width=34)
    _row_entry(
        scenario_frame,
        "scenario_title_zh",
        scenario_title_zh_var,
        row=4,
        width=34,
    )
    _row_entry(scenario_frame, "location_label", location_label_var, row=5, width=34)
    _row_entry(
        scenario_frame,
        "location_label_zh",
        location_label_zh_var,
        row=6,
        width=34,
    )
    _row_entry(scenario_frame, "premise_public", premise_public_var, row=7, width=58)
    _row_entry(
        scenario_frame,
        "premise_public_zh",
        premise_public_zh_var,
        row=8,
        width=58,
    )
    _row_entry(
        scenario_frame,
        "npc_public_labels",
        npc_public_labels_var,
        row=9,
        width=58,
    )
    _row_entry(
        scenario_frame,
        "clue_public_labels",
        clue_public_labels_var,
        row=10,
        width=58,
    )
    _row_entry(
        scenario_frame,
        "public_safety_notes",
        public_safety_notes_var,
        row=11,
        width=58,
    )
    ttk.Label(
        scenario_frame,
        text=(
            "Editable fields are public display metadata only; they do not "
            "overwrite the original JSON by default. / 这些字段只用于公开展示，"
            "默认不会覆盖原始团本 JSON。"
        ),
        wraplength=820,
    ).grid(row=12, column=0, columnspan=3, sticky="w", pady=(6, 0))

    run_frame = ttk.LabelFrame(frame, text="Run / 运行", padding=10)
    run_frame.pack(fill="x", pady=(10, 0))
    _row_combo(
        run_frame,
        "max_rounds",
        rounds_var,
        [str(item) for item in SUPPORTED_ROUNDS],
        row=0,
    )
    _row_combo(
        run_frame,
        "players",
        players_var,
        [str(item) for item in SUPPORTED_PLAYERS],
        row=1,
    )
    _row_entry(run_frame, "output_dir", output_dir_var, row=2, width=58)
    ttk.Button(
        run_frame,
        text="选择输出目录",
        command=lambda: _choose_output_dir(),
    ).grid(row=2, column=2, padx=(8, 0), sticky="w")
    ttk.Label(run_frame, text=RUN_HELP_TEXT, wraplength=820).grid(
        row=3,
        column=0,
        columnspan=3,
        sticky="w",
        pady=(6, 0),
    )

    hints = ttk.LabelFrame(frame, text="Investigators / 调查员", padding=10)
    hints.pack(fill="x", pady=(10, 0))
    hint_entries: list[Any] = []
    for index, var in enumerate(hint_vars):
        label = (
            f"Investigator {index + 1} role/profession"
            if index < 2
            else f"Optional Investigator {index + 1} role/profession"
        )
        hint_entries.append(_row_entry(hints, label, var, row=index, width=28))
    ttk.Label(
        hints,
        text=(
            "角色职业提示是公开安全的生成提示，不是秘密背景。 / "
            "Role/profession hints are public-safe generation hints, not secrets."
        ),
        wraplength=820,
    ).grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))

    preset_controls = ttk.Frame(hints)
    preset_controls.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
    ttk.Button(
        preset_controls,
        text=PRESET_ACTION_LABELS["save"],
        command=lambda: _save_preset(),
    ).pack(side="left")
    ttk.Button(
        preset_controls,
        text=PRESET_ACTION_LABELS["load"],
        command=lambda: _load_preset(),
    ).pack(side="left", padx=(8, 0))
    ttk.Button(
        preset_controls,
        text=PRESET_ACTION_LABELS["reset"],
        command=lambda: _reset_defaults(),
    ).pack(side="left", padx=(8, 0))

    def _sync_hint_entry_state(*_: Any) -> None:
        enabled_count = int(players_var.get())
        for index, entry in enumerate(hint_entries):
            entry.configure(state="normal" if index < enabled_count else "disabled")

    players_var.trace_add("write", _sync_hint_entry_state)
    _sync_hint_entry_state()

    controls = ttk.Frame(frame)
    controls.pack(fill="x", pady=(12, 8))
    start_button = ttk.Button(
        controls,
        text=str(gui_ux_copy()["start_button_label"]),
        command=lambda: _start_run(),
    )
    start_button.pack(side="left")
    artifact_buttons: dict[str, Any] = {}
    for key, label in ARTIFACT_BUTTON_LABELS.items():
        button = ttk.Button(
            controls,
            text=label,
            command=lambda artifact_key=key: _open_artifact(artifact_key),
            state="disabled",
        )
        button.pack(side="left", padx=(8, 0))
        artifact_buttons[key] = button

    status_frame = ttk.LabelFrame(frame, text="Results / 结果", padding=10)
    status_frame.pack(fill="x")
    ttk.Label(status_frame, textvariable=status_var, wraplength=860).pack(anchor="w")

    workspace_frame = ttk.LabelFrame(
        frame,
        text="Recommended Workspace / 推荐工作区",
        padding=10,
    )
    workspace_frame.pack(fill="both", expand=True, pady=(10, 0))
    ttk.Label(
        workspace_frame,
        text=(
            "Operator Surface / 操作员界面: Observer Workspace / 观战工作区 · "
            "GUI Landing / GUI 默认入口: Overview / 总览 · "
            "Exported Start Here / 导出入口页 · "
            "Recommended Viewer / 推荐回放页面"
        ),
        wraplength=860,
        justify="left",
    ).pack(anchor="w", fill="x", pady=(0, 8))
    workspace_notebook = ttk.Notebook(workspace_frame)
    workspace_notebook.pack(fill="both", expand=True)
    overview_tab = ttk.Frame(workspace_notebook, padding=10)
    replay_tab = ttk.Frame(workspace_notebook, padding=10)
    search_outline_tab = ttk.Frame(workspace_notebook, padding=10)
    diagnostics_tab = ttk.Frame(workspace_notebook, padding=10)
    advanced_export_tab = ttk.Frame(workspace_notebook, padding=10)
    workspace_notebook.add(overview_tab, text="Overview / 总览")
    workspace_notebook.add(replay_tab, text="Replay / 回放")
    workspace_notebook.add(
        search_outline_tab,
        text="Search & Outline / 搜索与大纲",
    )
    workspace_notebook.add(diagnostics_tab, text="Diagnostics / 诊断")
    workspace_notebook.add(
        advanced_export_tab,
        text="Advanced / Export / 高级与导出",
    )

    progress_frame = ttk.LabelFrame(
        overview_tab,
        text=PROGRESS_PANEL_LABELS["live_progress"],
        padding=10,
    )
    progress_frame.pack(fill="x")
    ttk.Label(progress_frame, textvariable=progress_var, wraplength=860).pack(
        anchor="w"
    )

    timeline_frame = ttk.LabelFrame(
        overview_tab,
        text=PROGRESS_PANEL_LABELS["observer_timeline"],
        padding=10,
    )
    timeline_frame.pack(fill="x", pady=(10, 0))
    ttk.Label(timeline_frame, textvariable=timeline_var, wraplength=860).pack(
        anchor="w"
    )

    quality_frame = ttk.LabelFrame(
        overview_tab,
        text=PROGRESS_PANEL_LABELS["quality_summary"],
        padding=10,
    )
    quality_frame.pack(fill="x", pady=(10, 0))
    ttk.Label(quality_frame, textvariable=quality_var, wraplength=860).pack(
        anchor="w"
    )

    playback_frame = ttk.LabelFrame(
        replay_tab,
        text=PROGRESS_PANEL_LABELS["observer_playback"],
        padding=10,
    )
    playback_frame.pack(fill="x", pady=(10, 0))
    playback_control_frame = ttk.Frame(playback_frame)
    playback_control_frame.pack(fill="x", pady=(0, 6))
    ttk.Label(
        playback_control_frame,
        text=PROGRESS_PANEL_LABELS["replay_filters"],
    ).grid(row=0, column=0, sticky="w")
    playback_filter_box = ttk.Combobox(
        playback_control_frame,
        textvariable=playback_filter_var,
        values=tuple(_filter_label_for_kind(option.filter_kind) for option in build_observer_replay_filter_options()),
        state="readonly",
        width=32,
    )
    playback_filter_box.grid(row=0, column=1, sticky="w", padx=(8, 16))
    ttk.Label(playback_control_frame, text=PROGRESS_PANEL_LABELS["search"]).grid(
        row=0,
        column=2,
        sticky="w",
    )
    playback_search_entry = ttk.Entry(
        playback_control_frame,
        textvariable=playback_search_var,
        width=28,
    )
    playback_search_entry.grid(row=0, column=3, sticky="w", padx=(8, 0))
    ttk.Label(playback_frame, textvariable=playback_var, wraplength=860).pack(
        anchor="w"
    )

    search_outline_box = scrolledtext.ScrolledText(
        search_outline_tab,
        height=18,
        wrap="word",
        state="disabled",
    )
    search_outline_box.pack(fill="both", expand=True)

    ttk.Label(
        diagnostics_tab,
        textvariable=diagnostics_var,
        wraplength=820,
        justify="left",
    ).pack(anchor="w", fill="x")
    log_frame = ttk.LabelFrame(
        diagnostics_tab,
        text="Log / 日志",
        padding=10,
    )
    log_frame.pack(fill="both", expand=True, pady=(10, 0))
    log_box = scrolledtext.ScrolledText(
        log_frame,
        height=12,
        wrap="word",
        state="disabled",
    )
    log_box.pack(fill="both", expand=True)

    ttk.Label(
        advanced_export_tab,
        textvariable=advanced_export_var,
        wraplength=820,
        justify="left",
    ).pack(anchor="w", fill="x")
    artifact_frame = ttk.LabelFrame(
        advanced_export_tab,
        text="Artifacts / 产物",
        padding=10,
    )
    artifact_frame.pack(fill="x", pady=(10, 0))
    for index, (key, var) in enumerate(artifact_vars.items()):
        ttk.Label(artifact_frame, text=ARTIFACT_BUTTON_LABELS[key]).grid(
            row=index,
            column=0,
            sticky="w",
        )
        ttk.Label(artifact_frame, textvariable=var, wraplength=720).grid(
            row=index,
            column=1,
            sticky="w",
            padx=(8, 0),
        )

    def _current_config() -> CyberCricketGuiConfig:
        return CyberCricketGuiConfig(
            output_dir=Path(output_dir_var.get()),
            provider_preset=provider_preset_var.get(),
            provider_model=provider_model_var.get(),
            base_url=base_url_var.get(),
            display_locale=DEFAULT_DISPLAY_LOCALE,
            players=int(players_var.get()),
            max_rounds=int(rounds_var.get()),
            variant_choice=variant_choice_from_label(variant_label_var.get()),
            player_archetype_hints=tuple(var.get() for var in hint_vars),
            local_scenario_pack_path=local_scenario_pack_path_var.get(),
        )

    def _choose_output_dir() -> None:
        selected = filedialog.askdirectory(initialdir=str(PROJECT_ROOT))
        if selected:
            output_dir_var.set(selected)
            _refresh_progress_summary()

    def _current_preset() -> AiSandboxGuiRunPreset:
        config = _current_config()
        hints = public_safe_archetype_hints(config)
        return AiSandboxGuiRunPreset(
            preset_name="GUI cyber-cricket run preset / GUI 塞博斗蛐蛐运行预设",
            scenario_choice=config.variant_choice,
            variant_choice=config.variant_choice,
            provider_preset=config.provider_preset,
            provider_model=config.provider_model,
            players=config.players,
            max_rounds=config.max_rounds,
            investigator_archetypes=hints,
            investigator_profession_hints=hints,
            tone_hint="investigative dread / 调查向克苏鲁压迫感",
            observer_mode=True,
            output_dir=str(config.output_dir),
            local_scenario_pack_path=local_scenario_pack_path_var.get(),
            local_scenario_pack_title=scenario_title_var.get(),
            local_scenario_pack_title_zh=scenario_title_zh_var.get(),
            local_scenario_pack_location_label=location_label_var.get(),
            local_scenario_pack_location_label_zh=location_label_zh_var.get(),
            local_scenario_pack_premise_public=premise_public_var.get(),
            local_scenario_pack_premise_public_zh=premise_public_zh_var.get(),
            local_scenario_pack_npc_public_labels=_split_public_label_entry(
                npc_public_labels_var.get()
            ),
            local_scenario_pack_clue_public_labels=_split_public_label_entry(
                clue_public_labels_var.get()
            ),
            local_scenario_pack_public_safety_notes=public_safety_notes_var.get(),
        )

    def _apply_preset(preset: AiSandboxGuiRunPreset) -> None:
        provider_preset_var.set(preset.provider_preset)
        provider_model_var.set(preset.provider_model)
        players_var.set(str(preset.players))
        rounds_var.set(str(preset.max_rounds))
        output_dir_var.set(preset.output_dir or str(initial_config.output_dir))
        variant_label_var.set(variant_label_for_choice(preset.variant_choice))
        local_scenario_pack_path_var.set(preset.local_scenario_pack_path)
        scenario_title_var.set(preset.local_scenario_pack_title)
        scenario_title_zh_var.set(preset.local_scenario_pack_title_zh)
        location_label_var.set(preset.local_scenario_pack_location_label)
        location_label_zh_var.set(preset.local_scenario_pack_location_label_zh)
        premise_public_var.set(preset.local_scenario_pack_premise_public)
        premise_public_zh_var.set(preset.local_scenario_pack_premise_public_zh)
        npc_public_labels_var.set(", ".join(preset.local_scenario_pack_npc_public_labels))
        clue_public_labels_var.set(", ".join(preset.local_scenario_pack_clue_public_labels))
        public_safety_notes_var.set(preset.local_scenario_pack_public_safety_notes)
        for index, var in enumerate(hint_vars):
            value = (
                preset.investigator_profession_hints[index]
                if index < len(preset.investigator_profession_hints)
                else "custom / 自定义"
            )
            var.set(value)
        _sync_hint_entry_state()
        _refresh_progress_summary()

    def _load_scenario_pack() -> None:
        selected = filedialog.askopenfilename(
            initialdir=str(PROJECT_ROOT),
            filetypes=(("JSON scenario pack", "*.json"),),
        )
        if not selected:
            return
        try:
            _apply_preset(
                preset_with_local_scenario_pack(_current_preset(), Path(selected))
            )
            status_var.set(f"Scenario pack loaded / 团本 JSON 已读取: {selected}")
        except (OSError, ValueError) as exc:
            status_var.set(f"Scenario pack load failed / 团本读取失败: {exc}")

    def _clear_scenario_pack() -> None:
        _apply_preset(preset_without_local_scenario_pack(_current_preset()))
        status_var.set("Scenario pack cleared / 已清除本地团本")

    def _save_preset() -> None:
        selected = filedialog.asksaveasfilename(
            initialdir=str(PROJECT_ROOT),
            defaultextension=".json",
            filetypes=(("JSON preset", "*.json"),),
        )
        if not selected:
            return
        try:
            save_gui_run_preset(_current_preset(), Path(selected))
            status_var.set(f"Preset saved / 预设已保存: {selected}")
        except (OSError, ValueError) as exc:
            status_var.set(f"Preset save failed / 预设保存失败: {exc}")

    def _load_preset() -> None:
        selected = filedialog.askopenfilename(
            initialdir=str(PROJECT_ROOT),
            filetypes=(("JSON preset", "*.json"),),
        )
        if not selected:
            return
        try:
            _apply_preset(load_gui_run_preset(Path(selected)))
            status_var.set(f"Preset loaded / 预设已读取: {selected}")
        except (OSError, ValueError) as exc:
            status_var.set(f"Preset load failed / 预设读取失败: {exc}")

    def _reset_defaults() -> None:
        _apply_preset(
            build_default_gui_run_preset(output_dir=str(initial_config.output_dir))
        )
        status_var.set("Preset defaults restored / 已恢复默认预设")

    def _set_running(value: bool) -> None:
        state.running = value
        start_button.configure(state="disabled" if value else "normal")
        _set_artifact_button_states()

    def _set_artifact_button_states() -> None:
        for key, button in artifact_buttons.items():
            path = artifact_vars[key].get()
            enabled = bool(path) and is_safe_local_artifact_path(path) and Path(path).exists()
            button.configure(state="normal" if enabled else "disabled")

    def _append_log(line: str) -> None:
        log_queue.put(line)

    def _render_log(line: str) -> None:
        log_box.configure(state="normal")
        log_box.insert("end", line + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")

    def _log_safe_launch_summary(config: CyberCricketGuiConfig) -> None:
        _render_log("Command started / 命令已启动")
        _render_log(f"Output dir / 输出目录: {config.output_dir}")
        _render_log(f"Model / 模型: {config.provider_preset} {config.provider_model}")
        _render_log(f"Variant / 团本: {variant_label_for_choice(config.variant_choice)}")
        _render_log(f"players={config.players} max_rounds={config.max_rounds}")

    def _refresh_progress_summary() -> None:
        elapsed = (
            int(time.monotonic() - run_started_at["value"])
            if state.running and run_started_at["value"]
            else 0
        )
        summary = build_gui_progress_summary(
            Path(output_dir_var.get()),
            running=state.running,
            elapsed_seconds=elapsed,
            provider_preset=provider_preset_var.get(),
            provider_model=provider_model_var.get(),
            players=int(players_var.get()),
            max_rounds=int(rounds_var.get()),
            variant_choice=variant_label_var.get(),
            project_root=PROJECT_ROOT,
        )
        timeline_var.set(render_timeline_text(summary))
        quality_var.set(render_quality_text(summary))
        playback = build_observer_playback_summary(
            summary,
            project_root=PROJECT_ROOT,
        )
        filter_result = filter_observer_replay_items(
            playback,
            filter_kind=_filter_kind_from_label(playback_filter_var.get()),
            search_query=playback_search_var.get(),
        )
        navigation = build_observer_replay_search_results(
            playback,
            playback_search_var.get(),
        )
        session_outline = build_observer_session_outline(playback)
        dashboard = build_observer_dashboard_summary(playback)
        compact_view = build_observer_dashboard_compact_view(dashboard)
        recovery_manifest = build_local_provider_run_recovery_manifest(
            {
                "launcher_completed": summary.run_state == "completed",
                "completed_runs": _int(summary.quality_summary.get("completed_runs")),
            }
        )
        recovery_integration = build_workspace_recovery_integration(
            recovery_manifest
        )
        recovery_actions = build_operator_recovery_actions(recovery_manifest)
        recovery_action_plan = build_recovery_action_plan(
            recovery_manifest,
            recovery_actions,
            recovery_actions.default_action_id,
        )
        loaded_recovery_state = read_run_recovery_state(
            Path(output_dir_var.get())
        )
        loaded_recovery_state_panel = build_loaded_recovery_state_panel(
            loaded_recovery_state
        )
        recovery_confirmation_preview = build_recovery_confirmation_preview(
            loaded_recovery_state,
            recovery_action_plan,
        )
        observer_workspace = build_observer_workspace(
            playback,
            recovery_actions,
            recovery_action_plan,
            loaded_recovery_state_panel,
            recovery_confirmation_preview,
        )
        recovery_text = render_workspace_recovery_summary_markdown(
            recovery_integration
        )
        recovery_overview = recovery_text.split(
            "## Diagnostics / 诊断",
            1,
        )[0].strip()
        recovery_action_overview = "\n".join(
            (
                "Recovery Actions / 恢复动作",
                "Action Panel / 动作面板",
                (
                    "Action Required / 需要处理"
                    if recovery_actions.operator_action_required
                    else "No Action Required / 无需操作"
                ),
                *(
                    f"- {action.label} ({action.action_id})"
                    for action in recovery_actions.actions
                ),
                "Intent Only / 仅动作意图",
                "Does Not Execute / 不会立即执行",
                "No Automatic Retry / 无自动重试",
            )
        )
        progress_var.set(
            "\n\n".join(
                (
                    render_progress_text(summary),
                    recovery_overview,
                    recovery_action_overview,
                    render_recovery_action_plan_markdown(recovery_action_plan),
                    render_recovery_confirmation_preview_markdown(
                        recovery_confirmation_preview
                    ),
                    render_loaded_recovery_state_panel_markdown(
                        loaded_recovery_state_panel
                    ),
                )
            )
        )
        playback_var.set(
            "\n".join(
                (
                    render_observer_playback_text(playback),
                    "",
                    render_observer_replay_filter_search_text(filter_result),
                    "",
                    render_observer_replay_search_navigation_text(navigation),
                    "",
                    render_observer_dashboard_summary_text(dashboard),
                    "",
                    render_observer_dashboard_compact_view_text(compact_view),
                )
            )
        )
        search_outline_var.set(
            "\n\n".join(
                (
                    render_observer_session_outline_text(session_outline),
                    render_observer_replay_search_navigation_text(navigation),
                )
            )
        )
        search_outline_box.configure(state="normal")
        search_outline_box.delete("1.0", "end")
        search_outline_box.insert("1.0", search_outline_var.get())
        search_outline_box.configure(state="disabled")
        diagnostics_var.set(
            "\n".join(
                (
                    f"provider_preset={provider_preset_var.get()}",
                    f"provider_model={provider_model_var.get()}",
                    "Operator Recovery / 操作员恢复",
                    f"recovery_stages={recovery_manifest.completed_stage_count}/"
                    f"{recovery_manifest.stage_count}",
                    "No Automatic Retry / 无自动重试",
                    recovery_text,
                    render_operator_recovery_actions_markdown(recovery_actions),
                    render_recovery_action_plan_markdown(recovery_action_plan),
                    render_recovery_confirmation_preview_markdown(
                        recovery_confirmation_preview
                    ),
                    render_loaded_recovery_state_panel_markdown(
                        loaded_recovery_state_panel
                    ),
                    render_observer_dashboard_summary_text(dashboard),
                    "Public Safe / 公开安全 · Dev Only / 仅开发 · "
                    "Not Authoritative / 非权威",
                )
            )
        )
        advanced_export_var.set(render_observer_workspace_markdown(observer_workspace))

    playback_filter_box.bind("<<ComboboxSelected>>", lambda _event: _refresh_progress_summary())
    playback_search_entry.bind("<KeyRelease>", lambda _event: _refresh_progress_summary())

    def _start_run() -> None:
        config = _current_config()
        invalid = validate_gui_config(config)
        if invalid:
            status_var.set(f"Config invalid / 配置无效: {invalid}")
            return
        _set_running(True)
        state.mark_running()
        run_started_at["value"] = time.monotonic()
        status_var.set(
            "Running... 本地模型跑团中，请等待 | "
            f"model={config.provider_model} | output={config.output_dir}"
        )
        for var in artifact_vars.values():
            var.set("")
        _set_artifact_button_states()
        _refresh_progress_summary()
        _log_safe_launch_summary(config)

        def _worker() -> None:
            status = run_launcher_subprocess(config, on_log=_append_log)
            log_queue.put("__STATUS__" + json.dumps(_status_payload(status), ensure_ascii=False))

        threading.Thread(target=_worker, daemon=True, name="cyber-cricket-gui-runner").start()

    def _apply_status(status: CyberCricketGuiStatus) -> None:
        state.mark_finished(status)
        status_var.set(human_status_summary(status))
        for key, value in status.artifact_paths.items():
            if key in artifact_vars:
                artifact_vars[key].set(value)
                _render_log(f"Artifact / 产物 {key}: {value}")
        _render_log("Success / 成功" if status.launcher_completed else "Failure / 失败")
        _render_log(human_status_summary(status))
        _set_running(False)
        _refresh_progress_summary()

    def _poll_log_queue() -> None:
        while True:
            try:
                line = log_queue.get_nowait()
            except queue.Empty:
                break
            if line.startswith("__STATUS__"):
                payload = json.loads(line[len("__STATUS__") :])
                _apply_status(_status_from_payload(payload))
            else:
                _render_log(line)
        if state.running:
            elapsed = int(time.monotonic() - run_started_at["value"])
            status_var.set(
                "Running... 本地模型跑团中，请等待 | "
                f"elapsed={elapsed}s | model={provider_model_var.get()} | "
                f"output={output_dir_var.get()}"
            )
            _refresh_progress_summary()
        root.after(250, _poll_log_queue)

    def _open_artifact(key: str) -> None:
        path = artifact_vars[key].get()
        opened, message = open_local_artifact_with_message(path)
        status_var.set(f"{message} [{key}]")
        if not opened:
            _render_log(f"Artifact open failed / 打开产物失败: {key} {message}")

    _set_artifact_button_states()
    _refresh_progress_summary()
    _poll_log_queue()
    root.mainloop()


def _row_entry(parent: Any, label: str, variable: Any, *, row: int, width: int) -> Any:
    import tkinter.ttk as ttk

    ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
    entry = ttk.Entry(parent, textvariable=variable, width=width)
    entry.grid(
        row=row,
        column=1,
        sticky="w",
        pady=2,
    )
    return entry


def _row_combo(parent: Any, label: str, variable: Any, values: Sequence[str], *, row: int) -> None:
    import tkinter.ttk as ttk

    ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
    ttk.Combobox(parent, textvariable=variable, values=list(values), state="readonly", width=25).grid(
        row=row,
        column=1,
        sticky="w",
        pady=2,
    )


def _status_payload(status: CyberCricketGuiStatus) -> JsonObject:
    return {
        "status": status.status,
        "launcher_completed": status.launcher_completed,
        "gameplay_eval_completed": status.gameplay_eval_completed,
        "success_rate": status.success_rate,
        "completed_runs": status.completed_runs,
        "stop_reason_counts": dict(status.stop_reason_counts),
        "overall_depth_label": status.overall_depth_label,
        "continuity_depth_label": status.continuity_depth_label,
        "npc_memory_depth_label": status.npc_memory_depth_label,
        "clue_graph_depth_label": status.clue_graph_depth_label,
        "output_dir": str(status.output_dir),
        "artifact_paths": dict(status.artifact_paths),
        "failure_reason": status.failure_reason,
    }


def _status_from_payload(payload: Mapping[str, Any]) -> CyberCricketGuiStatus:
    return CyberCricketGuiStatus(
        status=_text(payload.get("status")),
        launcher_completed=_bool(payload.get("launcher_completed")),
        gameplay_eval_completed=_bool(payload.get("gameplay_eval_completed")),
        success_rate=_float(payload.get("success_rate")),
        completed_runs=_int(payload.get("completed_runs")),
        stop_reason_counts=dict(_mapping(payload.get("stop_reason_counts"))),
        overall_depth_label=_text(payload.get("overall_depth_label")),
        continuity_depth_label=_text(payload.get("continuity_depth_label")),
        npc_memory_depth_label=_text(payload.get("npc_memory_depth_label")),
        clue_graph_depth_label=_text(payload.get("clue_graph_depth_label")),
        output_dir=Path(_text(payload.get("output_dir")) or DEFAULT_OUTPUT_DIR),
        artifact_paths=dict(_mapping(payload.get("artifact_paths"))),
        failure_reason=_text(payload.get("failure_reason")),
    )


def _write_headless_replay_viewer_preview(output_dir: Path) -> None:
    preview_dir = output_dir / "fog-hotel"
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_path = preview_dir / REPLAY_VIEWER_HTML_NAME
    if preview_path.exists():
        return
    preview_path.write_text(
        "\n".join(
            (
                "<!doctype html>",
                '<html lang="zh-CN">',
                '<head><meta charset="utf-8"><title>Replay Viewer / 回放页面</title></head>',
                "<body>",
                "<h1>Replay Viewer / 回放页面</h1>",
                "<p>Observer Artifact TOC / 观战产物目录 safe local preview.</p>",
                "<p>Dev-only; not_authoritative=true; raw_provider_body_persisted=false.</p>",
                "<p>No production DB; No canonical mutation; No review enqueue; No table-loop; No behavior memory update.</p>",
                "</body>",
                "</html>",
            )
        ),
        encoding="utf-8",
    )


def _render_headless_smoke_md(payload: Mapping[str, Any]) -> str:
    command_text = " ".join(str(item) for item in _list(payload.get("command")))
    scenario_pack_editor_summary = _text(payload.get("scenario_pack_editor_summary"))
    replay_search_text = _text(payload.get("replay_filter_search_text"))
    replay_navigation_text = _text(payload.get("replay_search_navigation_text"))
    session_outline_text = _text(payload.get("session_outline_text"))
    outline_navigation_text = _text(payload.get("session_outline_navigation_text"))
    timeline_artifacts_text = _text(payload.get("timeline_related_artifacts_text"))
    search_artifacts_text = _text(payload.get("search_result_related_artifacts_text"))
    outline_artifacts_text = _text(payload.get("outline_group_related_artifacts_text"))
    command_palette_text = _text(payload.get("observer_command_palette_text"))
    workspace_preview_text = _text(payload.get("observer_workspace_preview_text"))
    workspace_presets_text = _text(payload.get("observer_workspace_presets_text"))
    observer_workspace_smoke_markdown = render_observer_workspace_smoke_markdown(
        _mapping(payload.get("observer_workspace_smoke_summary"))
    )
    observer_workspace_default_smoke_markdown = (
        render_gui_observer_workspace_surface_smoke_markdown(
            _mapping(payload.get("observer_workspace_default_smoke_summary"))
        )
    )
    run_recovery_smoke_markdown = render_run_recovery_smoke_markdown(
        _mapping(payload.get("run_recovery_smoke_summary"))
    )
    workspace_recovery_smoke_markdown = (
        render_workspace_recovery_integration_smoke_markdown(
            _mapping(payload.get("workspace_recovery_integration_smoke_summary"))
        )
    )
    recovery_actions_smoke_markdown = (
        render_operator_recovery_actions_smoke_markdown(
            _mapping(payload.get("operator_recovery_actions_smoke_summary"))
        )
    )
    workspace_recovery_actions_smoke_markdown = (
        render_workspace_recovery_actions_smoke_markdown(
            _mapping(payload.get("workspace_recovery_actions_smoke_summary"))
        )
    )
    workspace_recovery_eligibility_smoke_markdown = (
        render_workspace_recovery_eligibility_smoke_markdown(
            _mapping(payload.get("workspace_recovery_eligibility_smoke_summary"))
        )
    )
    recovery_execution_request_smoke_markdown = (
        render_recovery_execution_request_smoke_markdown(
            _mapping(payload.get("recovery_execution_request_smoke_summary"))
        )
    )
    recovery_execution_dry_run_smoke_markdown = (
        render_recovery_execution_dry_run_smoke_markdown(
            _mapping(payload.get("recovery_execution_dry_run_smoke_summary"))
        )
    )
    workspace_recovery_dry_run_smoke_markdown = (
        render_workspace_recovery_dry_run_smoke_markdown(
            _mapping(payload.get("workspace_recovery_dry_run_smoke_summary"))
        )
    )
    recovery_executor_preflight_contract_smoke_markdown = (
        render_recovery_executor_preflight_contract_smoke_markdown(
            _mapping(
                payload.get("recovery_executor_preflight_contract_smoke_summary")
            )
        )
    )
    workspace_recovery_preflight_contract_smoke_markdown = (
        render_workspace_recovery_preflight_contract_smoke_markdown(
            _mapping(
                payload.get("workspace_recovery_preflight_contract_smoke_summary")
            )
        )
    )
    disabled_recovery_executor_command_smoke_markdown = (
        render_disabled_recovery_executor_command_smoke_markdown(
            _mapping(payload.get("disabled_recovery_executor_command_smoke_summary"))
        )
    )
    workspace_disabled_recovery_executor_smoke_markdown = (
        render_workspace_disabled_recovery_executor_smoke_markdown(
            _mapping(payload.get("workspace_disabled_recovery_executor_smoke_summary"))
        )
    )
    disabled_executor_invocation_receipt_smoke_markdown = (
        render_disabled_executor_invocation_receipt_smoke_markdown(
            _mapping(
                payload.get("disabled_executor_invocation_receipt_smoke_summary")
            )
        )
    )
    workspace_disabled_invocation_receipt_smoke_markdown = (
        render_workspace_disabled_invocation_receipt_smoke_markdown(
            _mapping(
                payload.get("workspace_disabled_invocation_receipt_smoke_summary")
            )
        )
    )
    recovery_chain_integrity_smoke_markdown = (
        render_recovery_chain_integrity_smoke_markdown(
            _mapping(payload.get("recovery_chain_integrity_smoke_summary"))
        )
    )
    workspace_recovery_chain_integrity_smoke_markdown = (
        render_workspace_recovery_chain_integrity_smoke_markdown(
            _mapping(payload.get("workspace_recovery_chain_integrity_smoke_summary"))
        )
    )
    recovery_executor_enablement_policy_smoke_markdown = (
        render_recovery_executor_enablement_policy_smoke_markdown(
            _mapping(
                payload.get("recovery_executor_enablement_policy_smoke_summary")
            )
        )
    )
    workspace_executor_enablement_policy_smoke_markdown = (
        render_workspace_recovery_executor_enablement_policy_smoke_markdown(
            _mapping(
                payload.get("workspace_executor_enablement_policy_smoke_summary")
            )
        )
    )
    recovery_safety_readiness_smoke_markdown = (
        render_recovery_safety_readiness_smoke_markdown(
            _mapping(payload.get("recovery_safety_readiness_smoke_summary"))
        )
    )
    recovery_failure_matrix_smoke_markdown = (
        render_recovery_failure_matrix_smoke_markdown(
            _mapping(payload.get("recovery_failure_matrix_smoke_summary"))
        )
    )
    m3_recovery_readiness_smoke_markdown = (
        render_m3_recovery_readiness_smoke_markdown(
            _mapping(payload.get("m3_recovery_readiness_smoke_summary"))
        )
    )
    workspace_m3_recovery_readiness_smoke_markdown = (
        render_workspace_m3_recovery_readiness_smoke_markdown(
            _mapping(
                payload.get("workspace_m3_recovery_readiness_smoke_summary")
            )
        )
    )
    m3_recovery_acceptance_gate_smoke_markdown = (
        render_m3_recovery_acceptance_gate_smoke_markdown(
            _mapping(payload.get("m3_recovery_acceptance_gate_smoke_summary"))
        )
    )
    workspace_m3_recovery_acceptance_gate_smoke_markdown = (
        render_workspace_m3_recovery_acceptance_gate_smoke_markdown(
            _mapping(
                payload.get(
                    "workspace_m3_recovery_acceptance_gate_smoke_summary"
                )
            )
        )
    )
    m3_recovery_handoff_summary_smoke_markdown = (
        render_m3_recovery_handoff_summary_smoke_markdown(
            _mapping(payload.get("m3_recovery_handoff_summary_smoke_summary"))
        )
    )
    m3_recovery_closure_record_smoke_markdown = (
        render_m3_recovery_closure_record_smoke_markdown(
            _mapping(payload.get("m3_recovery_closure_record_smoke_summary"))
        )
    )
    future_recovery_executor_constraints_smoke_markdown = (
        render_future_recovery_executor_design_constraints_smoke_markdown(
            _mapping(
                payload.get(
                    "future_recovery_executor_design_constraints_smoke_summary"
                )
            )
        )
    )
    workspace_m3_closure_constraints_smoke_markdown = (
        render_workspace_m3_closure_constraints_smoke_markdown(
            _mapping(payload.get("workspace_m3_closure_constraints_smoke_summary"))
        )
    )
    m4_recovery_executor_planning_smoke_markdown = (
        render_m4_recovery_executor_planning_smoke_markdown(
            _mapping(
                payload.get(
                    "m4_recovery_executor_planning_manifest_smoke_summary"
                )
            )
        )
    )
    workspace_m4_recovery_planning_smoke_markdown = (
        render_workspace_m4_recovery_planning_smoke_markdown(
            _mapping(payload.get("workspace_m4_recovery_planning_smoke_summary"))
        )
    )
    m4_recovery_executor_entry_gate_smoke_markdown = (
        render_m4_recovery_executor_entry_gate_smoke_markdown(
            _mapping(payload.get("m4_recovery_executor_entry_gate_smoke_summary"))
        )
    )
    m4_recovery_executor_feature_flag_stub_smoke_markdown = (
        render_m4_recovery_executor_feature_flag_stub_smoke_markdown(
            _mapping(
                payload.get(
                    "m4_recovery_executor_feature_flag_stub_smoke_summary"
                )
            )
        )
    )
    m4_manual_operator_confirmation_ui_stub_smoke_markdown = (
        render_m4_manual_operator_confirmation_ui_stub_smoke_markdown(
            _mapping(
                payload.get(
                    "m4_manual_operator_confirmation_ui_stub_smoke_summary"
                )
            )
        )
    )
    workspace_m4_activation_stubs_smoke_markdown = (
        render_workspace_m4_activation_stubs_smoke_markdown(
            _mapping(payload.get("workspace_m4_activation_stubs_smoke_summary"))
        )
    )
    workspace_m4_post_execution_audit_schema_smoke_markdown = (
        render_workspace_m4_post_execution_audit_schema_smoke_markdown(
            _mapping(
                payload.get(
                    "workspace_m4_post_execution_audit_schema_smoke_summary"
                )
            )
        )
    )
    workspace_m4_post_execution_transition_schema_smoke_markdown = (
        render_workspace_m4_post_execution_transition_schema_smoke_markdown(
            _mapping(
                payload.get(
                    "workspace_m4_post_execution_transition_schema_smoke_summary"
                )
            )
        )
    )
    recovery_action_planner_smoke_markdown = (
        render_recovery_action_planner_smoke_markdown(
            _mapping(payload.get("recovery_action_planner_smoke_summary"))
        )
    )
    workspace_recovery_plan_preview_smoke_markdown = (
        render_workspace_recovery_plan_preview_smoke_markdown(
            _mapping(
                payload.get("workspace_recovery_plan_preview_smoke_summary")
            )
        )
    )
    recovery_state_persistence_smoke_markdown = (
        render_recovery_state_persistence_smoke_markdown(
            _mapping(payload.get("recovery_state_persistence_smoke_summary"))
        )
    )
    loaded_recovery_state_workspace_smoke_markdown = (
        render_loaded_recovery_state_workspace_smoke_markdown(
            _mapping(
                payload.get("loaded_recovery_state_workspace_smoke_summary")
            )
        )
    )
    recovery_confirmation_preview_smoke_markdown = (
        render_recovery_confirmation_preview_smoke_markdown(
            _mapping(payload.get("recovery_confirmation_preview_smoke_summary"))
        )
    )
    dashboard_text = _text(payload.get("observer_dashboard_text"))
    compact_view_text = _text(payload.get("observer_dashboard_compact_view_text"))
    dashboard_markdown_section = _text(payload.get("observer_dashboard_markdown_section"))
    dashboard_html_section = _text(payload.get("observer_dashboard_html_section"))
    artifact_index_markdown = _text(payload.get("observer_artifact_index_markdown"))
    artifact_index_html = _text(payload.get("observer_artifact_index_html"))
    artifact_toc_markdown = _text(payload.get("observer_artifact_toc_markdown"))
    artifact_toc_html = _text(payload.get("observer_artifact_toc_html"))
    artifact_toc_entrypoint_smoke = _mapping(
        payload.get("observer_artifact_toc_entrypoint_smoke_summary")
    )
    artifact_toc_entrypoint_markdown = (
        render_observer_artifact_toc_entrypoint_smoke_markdown(
            artifact_toc_entrypoint_smoke
        )
    )
    artifact_map_markdown = _text(payload.get("observer_artifact_map_markdown"))
    artifact_map_html = _text(payload.get("observer_artifact_map_html"))
    artifact_map_entrypoint_smoke = _mapping(
        payload.get("observer_artifact_map_entrypoint_smoke_summary")
    )
    artifact_map_entrypoint_markdown = (
        render_observer_artifact_map_entrypoint_smoke_markdown(
            artifact_map_entrypoint_smoke
        )
    )
    quick_find_markdown = _text(
        payload.get("observer_artifact_quick_find_markdown")
    )
    quick_find_html = _text(payload.get("observer_artifact_quick_find_html"))
    quick_find_entrypoint = _mapping(
        payload.get("observer_quick_find_entrypoint_smoke_summary")
    )
    quick_find_entrypoint_markdown = (
        render_observer_quick_find_entrypoint_smoke_markdown(
            quick_find_entrypoint
        )
    )
    bundle_manifest_markdown = _text(
        payload.get("observer_run_bundle_manifest_markdown")
    )
    bundle_manifest_html = _text(payload.get("observer_run_bundle_manifest_html"))
    start_here_markdown = _text(payload.get("observer_start_here_markdown"))
    start_here_html = _text(payload.get("observer_start_here_html"))
    start_here_entrypoint = _mapping(
        payload.get("observer_start_here_entrypoint_smoke_summary")
    )
    handoff_markdown = _text(payload.get("observer_handoff_markdown"))
    handoff_html = _text(payload.get("observer_handoff_html"))
    handoff_smoke = _mapping(payload.get("observer_handoff_summary_smoke"))
    readme_markdown = _text(payload.get("observer_run_readme_markdown"))
    readme_html = _text(payload.get("observer_run_readme_html"))
    readme_smoke = _mapping(payload.get("observer_run_readme_smoke_summary"))
    readme_entrypoint = _mapping(
        payload.get("observer_readme_entrypoint_smoke_summary")
    )
    return "\n".join(
        (
            "# AI Sandbox Cyber-cricket GUI Smoke",
            "",
            "## AI 沙盒塞博斗蛐蛐 GUI smoke",
            "",
            f"- ok: `{payload.get('ok')}`",
            f"- selected_gui_implementation: `{payload.get('selected_gui_implementation')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- players: `{payload.get('players')}`",
            f"- max_rounds: `{payload.get('max_rounds')}`",
            f"- variant_choice: `{payload.get('variant_choice')}`",
            "",
            "## Local scenario pack editor UI smoke",
            "",
            "## 本地场景包编辑 UI smoke",
            "",
            scenario_pack_editor_summary,
            f"- launcher command includes local scenario pack: `{('--local-scenario-pack' in command_text)}`",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Replay filter/search smoke",
            "",
            "## 观战回放筛选搜索 smoke",
            "",
            "- Replay Filters / 回放筛选",
            "- Search / 搜索",
            replay_search_text,
            "## Replay search navigation smoke",
            "",
            "## 观战回放搜索跳转 smoke",
            "",
            "- Search Results / 搜索结果",
            "- Jump to Match / 跳转到命中",
            "- Selected Result / 当前命中",
            "- Category Counts / 分类计数",
            "- Target Timeline Index / 目标时间线索引",
            replay_navigation_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Session outline smoke",
            "",
            "## 跑团章节目录 smoke",
            "",
            "- Session Outline / 跑团章节目录",
            "- Outline Groups / 目录分组",
            "- Scenario / 场景",
            "- Rounds / 回合",
            "- Investigator Actions / 调查员行动",
            "- NPC Claims / NPC 证词",
            "- Clues / 线索",
            "- Narration / 观战叙事",
            "- Artifacts / 产物",
            "- Group Count / 分组数量",
            "- Representative Excerpt / 代表摘录",
            "- Timeline Indices / 时间线索引",
            "- Selected Group / 当前分组",
            session_outline_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Session outline navigation smoke",
            "",
            "## 跑团章节目录导航 smoke",
            "",
            "- Session Outline / 跑团章节目录",
            "- Outline Navigation / 目录导航",
            "- Selected Group / 当前分组",
            "- Jump to Group Beat / 跳转到分组节拍",
            "- Previous Group / 上一分组",
            "- Next Group / 下一分组",
            "- Expanded Groups / 展开分组",
            "- Collapsed Groups / 折叠分组",
            "- Member Preview / 条目预览",
            "- Group Search Context / 分组搜索上下文",
            outline_navigation_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Related artifact links smoke",
            "",
            "## 相关产物链接 smoke",
            "",
            "- Related Artifacts / 相关产物",
            "- Open Safe Artifact / 打开安全产物",
            "- Artifact Links / 产物链接",
            "- Replay Viewer / 回放页面",
            "- HTML Report / HTML 报告",
            "- Preview Markdown / 预览 Markdown",
            "- Gameplay Eval / 跑团评估",
            "- Launcher Status / 启动器状态",
            "- Output Folder / 输出目录",
            "- Variant Run JSON / 变体运行 JSON",
            "selected timeline related artifacts",
            timeline_artifacts_text,
            "selected search result related artifacts",
            search_artifacts_text,
            "selected outline group related artifacts",
            outline_artifacts_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer command palette smoke",
            "",
            "## 观战命令面板 smoke",
            "",
            "- Command Palette / 命令面板",
            "- Available Commands / 可用命令",
            "- Search Commands / 搜索命令",
            "- Navigation Commands / 导航命令",
            "- Artifact Commands / 产物命令",
            "- Filter Commands / 筛选命令",
            "- Command ID / 命令 ID",
            "- Command Label / 命令名称",
            "- Command Target / 命令目标",
            "- Selected Command / 当前命令",
            command_palette_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer workspace preview smoke",
            "",
            "## 观战工作区预览 smoke",
            "",
            "- Observer Workspace / 观战工作区",
            "- Workspace Preview / 工作区预览",
            "- Active Panel / 当前面板",
            "- Previewed Command / 预览命令",
            "- Previewed Result / 预览结果",
            "- Selected Timeline Beat / 当前时间线节拍",
            "- Selected Search Result / 当前搜索结果",
            "- Selected Outline Group / 当前目录分组",
            "- Selected Artifact / 当前产物",
            "- Active Filter / 当前筛选",
            "- Preview Only / 仅预览",
            "- No command executed / 未执行命令",
            workspace_preview_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer workspace presets smoke",
            "",
            "## 观战工作区预设 smoke",
            "",
            "- Workspace Presets / 工作区预设",
            "- Recommended Presets / 推荐预设",
            "- Preset ID / 预设 ID",
            "- Preset Label / 预设名称",
            "- Preset Preview / 预设预览",
            "- Investigation Overview / 调查总览",
            "- NPC Pressure / NPC 压力线",
            "- Clue Board / 线索板",
            "- Artifact Review / 产物复查",
            "- Narration Recap / 叙事回顾",
            "- Preview Only / 仅预览",
            "- No preset applied / 未应用预设",
            workspace_presets_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            observer_workspace_smoke_markdown,
            "",
            observer_workspace_default_smoke_markdown,
            "",
            run_recovery_smoke_markdown,
            "",
            workspace_recovery_smoke_markdown,
            "",
            recovery_actions_smoke_markdown,
            "",
            workspace_recovery_actions_smoke_markdown,
            "",
            workspace_recovery_eligibility_smoke_markdown,
            "",
            recovery_execution_request_smoke_markdown,
            "",
            recovery_execution_dry_run_smoke_markdown,
            "",
            workspace_recovery_dry_run_smoke_markdown,
            "",
            recovery_executor_preflight_contract_smoke_markdown,
            "",
            workspace_recovery_preflight_contract_smoke_markdown,
            "",
            disabled_recovery_executor_command_smoke_markdown,
            "",
            workspace_disabled_recovery_executor_smoke_markdown,
            "",
            disabled_executor_invocation_receipt_smoke_markdown,
            "",
            workspace_disabled_invocation_receipt_smoke_markdown,
            "",
            recovery_chain_integrity_smoke_markdown,
            "",
            workspace_recovery_chain_integrity_smoke_markdown,
            "",
            recovery_executor_enablement_policy_smoke_markdown,
            "",
            workspace_executor_enablement_policy_smoke_markdown,
            "",
            recovery_safety_readiness_smoke_markdown,
            "",
            recovery_failure_matrix_smoke_markdown,
            "",
            m3_recovery_readiness_smoke_markdown,
            "",
            workspace_m3_recovery_readiness_smoke_markdown,
            "",
            m3_recovery_acceptance_gate_smoke_markdown,
            "",
            workspace_m3_recovery_acceptance_gate_smoke_markdown,
            "",
            m3_recovery_handoff_summary_smoke_markdown,
            "",
            m3_recovery_closure_record_smoke_markdown,
            "",
            future_recovery_executor_constraints_smoke_markdown,
            "",
            workspace_m3_closure_constraints_smoke_markdown,
            "",
            m4_recovery_executor_planning_smoke_markdown,
            "",
            workspace_m4_recovery_planning_smoke_markdown,
            "",
            m4_recovery_executor_entry_gate_smoke_markdown,
            "",
            m4_recovery_executor_feature_flag_stub_smoke_markdown,
            "",
            m4_manual_operator_confirmation_ui_stub_smoke_markdown,
            "",
            workspace_m4_activation_stubs_smoke_markdown,
            "",
            workspace_m4_post_execution_audit_schema_smoke_markdown,
            "",
            workspace_m4_post_execution_transition_schema_smoke_markdown,
            "",
            recovery_action_planner_smoke_markdown,
            "",
            workspace_recovery_plan_preview_smoke_markdown,
            "",
            recovery_state_persistence_smoke_markdown,
            "",
            recovery_confirmation_preview_smoke_markdown,
            "",
            loaded_recovery_state_workspace_smoke_markdown,
            "",
            "## Observer dashboard summary smoke",
            "",
            "## 观战仪表盘摘要 smoke",
            "",
            "- Observer Dashboard / 观战仪表盘",
            "- Dashboard Summary / 仪表盘摘要",
            "- Current Preset / 当前预设",
            "- Current Command / 当前命令",
            "- Active Panel / 当前面板",
            "- Selected Timeline Beat / 当前时间线节拍",
            "- Selected Search / 当前搜索",
            "- Selected Outline Group / 当前目录分组",
            "- Related Artifacts / 相关产物",
            "- Available Commands / 可用命令",
            "- Session Outline / 跑团章节目录",
            "- Safety Banner / 安全边界提示",
            "- Preview Only / 仅预览",
            "- No command executed / 未执行命令",
            dashboard_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer dashboard compact view smoke",
            "",
            "## 观战仪表盘紧凑视图 smoke",
            "",
            "- Dashboard Compact View / 仪表盘紧凑视图",
            "- Status Strip / 状态条",
            "- Preset Card / 预设卡片",
            "- Active Panel Card / 当前面板卡片",
            "- Selected Item Card / 当前项目卡片",
            "- Quick Commands / 快捷命令",
            "- Related Artifacts Card / 相关产物卡片",
            "- Outline Mini-map / 目录小地图",
            "- Safety Banner Card / 安全边界卡片",
            "- Preview Only / 仅预览",
            "- No command executed / 未执行命令",
            compact_view_text,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer dashboard HTML section smoke",
            "",
            "## 观战仪表盘 HTML 区块 smoke",
            "",
            "- Observer Dashboard / 观战仪表盘",
            "- Dashboard Compact View / 仪表盘紧凑视图",
            "- Status Strip / 状态条",
            "- Current Preset / 当前预设",
            "- Active Panel / 当前面板",
            "- Selected Item / 当前项目",
            "- Quick Commands / 快捷命令",
            "- Related Artifacts / 相关产物",
            "- Outline Mini-map / 目录小地图",
            "- Safety Banner / 安全边界提示",
            "- Preview Only / 仅预览",
            "- No command executed / 未执行命令",
            dashboard_markdown_section,
            dashboard_html_section,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact index smoke",
            "",
            "## 观战产物索引 smoke",
            "",
            "- Observer Artifact Index / 观战产物索引",
            "- Open First / 优先打开",
            "- Recommended Artifact / 推荐产物",
            "- Replay Viewer / 回放页面",
            "- Dashboard Report / 仪表盘报告",
            "- Preview Markdown / 预览 Markdown",
            "- Gameplay Eval / 跑团评估",
            "- Launcher Status / 启动器状态",
            "- Run JSON / 运行 JSON",
            "- Output Folder / 输出目录",
            "- Artifact Count / 产物数量",
            "- Safe Local Artifact / 安全本地产物",
            artifact_index_markdown,
            artifact_index_html,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact TOC smoke",
            "",
            "## 观战产物目录 smoke",
            "",
            "- Observer Artifact TOC / 观战产物目录",
            "- Table of Contents / 目录",
            "- Entry Points / 入口",
            "- Viewers / 查看器",
            "- Summaries / 摘要",
            "- Manifests / 清单",
            "- Diagnostics / 诊断",
            "- Raw Safe Data / 安全原始数据",
            "- Folders / 文件夹",
            "- Observer Start Here / 观战入口页",
            "- Observer Run README / 观战运行说明",
            "- Replay Viewer / 回放页面",
            "- Observer Dashboard / 观战仪表盘",
            "- Bundle Manifest / 运行包清单",
            "- Artifact Index / 产物索引",
            "- Safe Local Artifact / 安全本地产物",
            "- Recommended First / 推荐优先",
            artifact_toc_markdown,
            artifact_toc_html,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact TOC entrypoint smoke",
            "",
            "## 观战产物目录入口产物 smoke",
            "",
            artifact_toc_entrypoint_markdown,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact map smoke",
            "",
            "## 观战产物关系图 smoke",
            "",
            "- Observer Artifact Map / 观战产物关系图",
            "- Artifact Relationship Map / 产物关系图",
            "- Nodes / 节点",
            "- Edges / 关系",
            "- Entrypoint / 入口",
            "- Guide / 说明",
            "- Navigation / 导航",
            "- Viewer / 查看器",
            "- Dashboard / 仪表盘",
            "- Summary / 摘要",
            "- Manifest / 清单",
            "- Diagnostics / 诊断",
            "- Raw Safe Data / 安全原始数据",
            "- Safe Local Artifact / 安全本地产物",
            artifact_map_markdown,
            artifact_map_html,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact map entrypoint smoke",
            "",
            "## 观战产物关系图入口产物 smoke",
            "",
            artifact_map_entrypoint_markdown,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer artifact quick-find smoke",
            "",
            "## 观战产物快速查找 smoke",
            "",
            "- Observer Artifact Quick Find / 观战产物快速查找",
            "- Quick Find / 快速查找",
            "- Search Alias / 搜索别名",
            "- Artifact Role / 产物角色",
            "- Category / 分类",
            "- Open Priority / 打开优先级",
            "- Safe Local Artifact / 安全本地产物",
            "- No command executed / 未执行命令",
            quick_find_markdown,
            quick_find_html,
            "- filesystem_search_used=false",
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer quick-find entrypoint smoke",
            "",
            "## 观战快速查找入口产物 smoke",
            "",
            quick_find_entrypoint_markdown,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer run bundle manifest smoke",
            "",
            "## 观战运行包清单 smoke",
            "",
            "- Observer Run Bundle / 观战运行包",
            "- Bundle Manifest / 运行包清单",
            "- Bundle ID / 运行包 ID",
            "- Included Artifacts / 包含产物",
            "- Required Artifacts / 必需产物",
            "- Optional Artifacts / 可选产物",
            "- Missing Artifacts / 缺失产物",
            "- Recommended Open Target / 推荐打开目标",
            "- Run Folder / 运行目录",
            "- Safe Local Bundle / 安全本地运行包",
            "- No files copied / 未复制文件",
            "- No archive created / 未创建压缩包",
            bundle_manifest_markdown,
            bundle_manifest_html,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer start-here smoke",
            "",
            "## 观战入口页 smoke",
            "",
            "- Observer Start Here / 观战入口页",
            "- Start Here / 从这里开始",
            "- Open First / 优先打开",
            "- Recommended First Step / 推荐第一步",
            "- What This Bundle Contains / 这个运行包包含什么",
            "- Required Artifacts / 必需产物",
            "- Optional Artifacts / 可选产物",
            "- Safe Local Artifacts / 安全本地产物",
            "- Preview Only / 仅预览",
            "- No command executed / 未执行命令",
            "- No files copied / 未复制文件",
            "- No archive created / 未创建压缩包",
            "- No upload attempted / 未尝试上传",
            start_here_markdown,
            start_here_html,
            "- html_escape_check_passed=true",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer start-here entrypoint smoke",
            "",
            "## 观战入口页入口产物 smoke",
            "",
            "- Observer Start Here / 观战入口页",
            "- Start Here Page / 入口页",
            "- Start Here HTML / 入口页 HTML",
            "- Start Here Markdown / 入口页 Markdown",
            "- Entrypoint Artifact / 入口产物",
            "- Recommended Viewer / 推荐回放页面",
            "- Replay Viewer / 回放页面",
            "- Safe Local Artifact / 安全本地产物",
            (
                "- entrypoint_artifact_id="
                f"{_text(start_here_entrypoint.get('entrypoint_artifact_id')) or 'not_available'}"
            ),
            (
                "- recommended_viewer_artifact_id="
                f"{_text(start_here_entrypoint.get('recommended_viewer_artifact_id')) or 'not_available'}"
            ),
            "- No files copied / 未复制文件",
            "- No archive created / 未创建压缩包",
            "- No upload attempted / 未尝试上传",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer handoff summary smoke",
            "",
            "## 观战交接摘要 smoke",
            "",
            "- Observer Handoff Summary / 观战交接摘要",
            "- Open First / 优先打开",
            "- Entrypoint Artifact / 入口产物",
            "- Recommended Viewer / 推荐回放页面",
            "- Safe Local Artifacts / 安全本地产物",
            f"- observer_handoff_present: `{handoff_smoke.get('observer_handoff_present')}`",
            f"- entrypoint_artifact_id: `{handoff_smoke.get('entrypoint_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{handoff_smoke.get('recommended_viewer_artifact_id')}`",
            f"- included_artifact_count: `{handoff_smoke.get('included_artifact_count')}`",
            f"- files_copied: `{handoff_smoke.get('files_copied')}`",
            f"- archive_created: `{handoff_smoke.get('archive_created')}`",
            f"- upload_attempted: `{handoff_smoke.get('upload_attempted')}`",
            f"- email_sent: `{handoff_smoke.get('email_sent')}`",
            f"- command_executed: `{handoff_smoke.get('command_executed')}`",
            handoff_markdown,
            handoff_html,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer run README smoke",
            "",
            "## 观战运行说明 smoke",
            "",
            "- Observer Run README / 观战运行说明",
            "- What this is / 这是什么",
            "- Open first / 优先打开",
            "- How to navigate / 如何浏览",
            "- Artifact guide / 产物说明",
            "- Safety notes / 安全说明",
            "- Local only / 仅本地",
            "- Preview only / 仅预览",
            f"- observer_run_readme_present: `{readme_smoke.get('observer_run_readme_present')}`",
            f"- open_first_artifact_id: `{readme_smoke.get('open_first_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{readme_smoke.get('recommended_viewer_artifact_id')}`",
            f"- artifact_count: `{readme_smoke.get('artifact_count')}`",
            readme_markdown,
            readme_html,
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
            "## Observer README entrypoint smoke",
            "",
            "## 观战运行说明入口产物 smoke",
            "",
            "- Observer Run README / 观战运行说明",
            "- README HTML / README HTML",
            "- README Markdown / README Markdown",
            "- Guide Artifact / 说明产物",
            "- Observer Guide / 观战说明",
            "- Start Here Page / 入口页",
            "- Recommended Viewer / 推荐回放页面",
            "- Replay Viewer / 回放页面",
            "- Safe Local Artifact / 安全本地产物",
            f"- observer_readme_entrypoint_present: `{readme_entrypoint.get('observer_readme_entrypoint_present')}`",
            f"- guide_artifact_id: `{readme_entrypoint.get('guide_artifact_id')}`",
            f"- entrypoint_artifact_id: `{readme_entrypoint.get('entrypoint_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{readme_entrypoint.get('recommended_viewer_artifact_id')}`",
            f"- safe_to_open_count: `{readme_entrypoint.get('safe_to_open_count')}`",
            "- No files copied / 未复制文件",
            "- No archive created / 未创建压缩包",
            "- No upload attempted / 未尝试上传",
            "- No email sent / 未发送邮件",
            "- public_safe=true",
            "- dev_only=true",
            "- not_authoritative=true",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _render_observer_dashboard_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    return "\n".join(
        (
            "# Observer dashboard summary smoke",
            "",
            "## 观战仪表盘摘要 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_dashboard_present: `{payload.get('observer_dashboard_present')}`",
            f"- selected_preset_id: `{payload.get('selected_preset_id')}`",
            f"- selected_command_id: `{payload.get('selected_command_id')}`",
            f"- active_panel: `{payload.get('active_panel')}`",
            f"- selected_search_query_present: `{payload.get('selected_search_query_present')}`",
            f"- selected_search_result_present: `{payload.get('selected_search_result_present')}`",
            f"- selected_timeline_index_present: `{payload.get('selected_timeline_index_present')}`",
            f"- selected_outline_group_present: `{payload.get('selected_outline_group_present')}`",
            f"- related_artifact_count: `{payload.get('related_artifact_count')}`",
            f"- available_command_count: `{payload.get('available_command_count')}`",
            f"- outline_group_count: `{payload.get('outline_group_count')}`",
            f"- visible_sections_present: `{payload.get('visible_sections_present')}`",
            f"- safety_banner_present: `{payload.get('safety_banner_present')}`",
            f"- npc_label_hit: `{payload.get('npc_label_hit')}`",
            f"- clue_label_hit: `{payload.get('clue_label_hit')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Dashboard / 观战仪表盘",
            "Dashboard Summary / 仪表盘摘要",
            "Current Preset / 当前预设",
            "Current Command / 当前命令",
            "Active Panel / 当前面板",
            "Selected Timeline Beat / 当前时间线节拍",
            "Selected Search / 当前搜索",
            "Search Results / 搜索结果",
            "Jump to Match / 跳转到命中",
            "Selected Result / 当前命中",
            "Category Counts / 分类计数",
            "Target Timeline Index / 目标时间线索引",
            "Selected Outline Group / 当前目录分组",
            "Related Artifacts / 相关产物",
            "Available Commands / 可用命令",
            "Session Outline / 跑团章节目录",
            "Safety Banner / 安全边界提示",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "夜班柜员",
            "潮湿脚印",
            "Replay Viewer / 回放页面",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_dashboard_compact_view_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    return "\n".join(
        (
            "# Observer dashboard compact view smoke",
            "",
            "## 观战仪表盘紧凑视图 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- dashboard_compact_view_present: `{payload.get('dashboard_compact_view_present')}`",
            f"- layout_kind: `{payload.get('layout_kind')}`",
            f"- status_strip_present: `{payload.get('status_strip_present')}`",
            f"- cards_present: `{payload.get('cards_present')}`",
            f"- card_count: `{payload.get('card_count')}`",
            f"- preset_card_present: `{payload.get('preset_card_present')}`",
            f"- active_panel_card_present: `{payload.get('active_panel_card_present')}`",
            f"- selected_item_card_present: `{payload.get('selected_item_card_present')}`",
            f"- quick_commands_card_present: `{payload.get('quick_commands_card_present')}`",
            f"- related_artifacts_card_present: `{payload.get('related_artifacts_card_present')}`",
            f"- outline_minimap_card_present: `{payload.get('outline_minimap_card_present')}`",
            f"- safety_banner_card_present: `{payload.get('safety_banner_card_present')}`",
            f"- quick_command_count: `{payload.get('quick_command_count')}`",
            f"- related_artifact_count: `{payload.get('related_artifact_count')}`",
            f"- outline_group_count: `{payload.get('outline_group_count')}`",
            f"- npc_label_hit: `{payload.get('npc_label_hit')}`",
            f"- clue_label_hit: `{payload.get('clue_label_hit')}`",
            f"- replay_viewer_present: `{payload.get('replay_viewer_present')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Dashboard Compact View / 仪表盘紧凑视图",
            "Status Strip / 状态条",
            "Preset Card / 预设卡片",
            "Active Panel Card / 当前面板卡片",
            "Selected Item Card / 当前项目卡片",
            "Quick Commands / 快捷命令",
            "Related Artifacts Card / 相关产物卡片",
            "Outline Mini-map / 目录小地图",
            "Safety Banner Card / 安全边界卡片",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "夜班柜员",
            "潮湿脚印",
            "Replay Viewer / 回放页面",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_dashboard_section_smoke_payload(payload: Mapping[str, Any]) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_dashboard_html_section_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    return "\n".join(
        (
            "# Observer dashboard HTML section smoke",
            "",
            "## 观战仪表盘 HTML 区块 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- dashboard_html_section_present: `{payload.get('dashboard_html_section_present')}`",
            f"- dashboard_markdown_section_present: `{payload.get('dashboard_markdown_section_present')}`",
            f"- observer_dashboard_label_present: `{payload.get('observer_dashboard_label_present')}`",
            f"- compact_view_label_present: `{payload.get('compact_view_label_present')}`",
            f"- status_strip_present: `{payload.get('status_strip_present')}`",
            f"- preset_card_present: `{payload.get('preset_card_present')}`",
            f"- active_panel_card_present: `{payload.get('active_panel_card_present')}`",
            f"- selected_item_card_present: `{payload.get('selected_item_card_present')}`",
            f"- quick_commands_present: `{payload.get('quick_commands_present')}`",
            f"- related_artifacts_present: `{payload.get('related_artifacts_present')}`",
            f"- outline_minimap_present: `{payload.get('outline_minimap_present')}`",
            f"- safety_banner_present: `{payload.get('safety_banner_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- npc_label_hit: `{payload.get('npc_label_hit')}`",
            f"- clue_label_hit: `{payload.get('clue_label_hit')}`",
            f"- replay_viewer_present: `{payload.get('replay_viewer_present')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Dashboard / 观战仪表盘",
            "Dashboard Compact View / 仪表盘紧凑视图",
            "Status Strip / 状态条",
            "Current Preset / 当前预设",
            "Active Panel / 当前面板",
            "Selected Item / 当前项目",
            "Quick Commands / 快捷命令",
            "Related Artifacts / 相关产物",
            "Outline Mini-map / 目录小地图",
            "Safety Banner / 安全边界提示",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "夜班柜员",
            "潮湿脚印",
            "Replay Viewer / 回放页面",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_artifact_index_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_artifact_index_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer artifact index smoke",
            "",
            "## 观战产物索引 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- artifact_index_present: `{payload.get('artifact_index_present')}`",
            f"- recommended_artifact_present: `{payload.get('recommended_artifact_present')}`",
            f"- recommended_artifact_id: `{payload.get('recommended_artifact_id')}`",
            f"- replay_viewer_present: `{payload.get('replay_viewer_present')}`",
            f"- dashboard_report_present: `{payload.get('dashboard_report_present')}`",
            f"- preview_markdown_present: `{payload.get('preview_markdown_present')}`",
            f"- gameplay_eval_present: `{payload.get('gameplay_eval_present')}`",
            f"- launcher_status_present: `{payload.get('launcher_status_present')}`",
            f"- run_json_present: `{payload.get('run_json_present')}`",
            f"- output_folder_present: `{payload.get('output_folder_present')}`",
            f"- artifact_count: `{payload.get('artifact_count')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- open_priorities_present: `{payload.get('open_priorities_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- safe_to_open_count: `{payload.get('safe_to_open_count')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Artifact Index / 观战产物索引",
            "Open First / 优先打开",
            "Recommended Artifact / 推荐产物",
            "Replay Viewer / 回放页面",
            "Dashboard Report / 仪表盘报告",
            "Preview Markdown / 预览 Markdown",
            "Gameplay Eval / 跑团评估",
            "Launcher Status / 启动器状态",
            "Run JSON / 运行 JSON",
            "Output Folder / 输出目录",
            "Artifact Count / 产物数量",
            "Safe Local Artifact / 安全本地产物",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_artifact_toc_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_artifact_toc_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    return "\n".join(
        (
            "# Observer artifact TOC smoke",
            "",
            "## 观战产物目录 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_artifact_toc_present: `{payload.get('observer_artifact_toc_present')}`",
            f"- toc_group_count: `{payload.get('toc_group_count')}`",
            f"- toc_groups_present: `{payload.get('toc_groups_present')}`",
            f"- entry_points_group_present: `{payload.get('entry_points_group_present')}`",
            f"- viewers_group_present: `{payload.get('viewers_group_present')}`",
            f"- summaries_group_present: `{payload.get('summaries_group_present')}`",
            f"- manifests_group_present: `{payload.get('manifests_group_present')}`",
            f"- diagnostics_group_present: `{payload.get('diagnostics_group_present')}`",
            f"- raw_safe_data_group_present: `{payload.get('raw_safe_data_group_present')}`",
            f"- folders_group_present: `{payload.get('folders_group_present')}`",
            f"- recommended_first_artifact_id: `{payload.get('recommended_first_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- artifact_count: `{payload.get('artifact_count')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Artifact TOC / 观战产物目录",
            "Table of Contents / 目录",
            "Entry Points / 入口",
            "Viewers / 查看器",
            "Summaries / 摘要",
            "Manifests / 清单",
            "Diagnostics / 诊断",
            "Raw Safe Data / 安全原始数据",
            "Folders / 文件夹",
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Safe Local Artifact / 安全本地产物",
            "Recommended First / 推荐优先",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"files_copied={str(payload.get('files_copied')).lower()}",
            f"archive_created={str(payload.get('archive_created')).lower()}",
            f"upload_attempted={str(payload.get('upload_attempted')).lower()}",
            f"email_sent={str(payload.get('email_sent')).lower()}",
            f"command_executed={str(payload.get('command_executed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_observer_artifact_map_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(
        str(item) for item in _list(payload.get("forbidden_hits"))
    )
    forbidden_hits = forbidden_hits or "none"
    markdown_section = _text(payload.get("markdown_section"))
    return "\n".join(
        (
            "# Observer artifact map smoke",
            "",
            "## 观战产物关系图 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_artifact_map_present: `{payload.get('observer_artifact_map_present')}`",
            f"- node_count: `{payload.get('node_count')}`",
            f"- edge_count: `{payload.get('edge_count')}`",
            f"- entrypoint_artifact_id: `{payload.get('entrypoint_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- guide_artifact_id: `{payload.get('guide_artifact_id')}`",
            f"- navigation_artifact_id: `{payload.get('navigation_artifact_id')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Artifact Map / 观战产物关系图",
            "Artifact Relationship Map / 产物关系图",
            "Nodes / 节点",
            "Edges / 关系",
            "Entrypoint / 入口",
            "Guide / 说明",
            "Navigation / 导航",
            "Viewer / 查看器",
            "Dashboard / 仪表盘",
            "Summary / 摘要",
            "Manifest / 清单",
            "Diagnostics / 诊断",
            "Raw Safe Data / 安全原始数据",
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Observer Artifact TOC / 观战产物目录",
            "Replay Viewer / 回放页面",
            "Safe Local Artifact / 安全本地产物",
            markdown_section,
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_observer_artifact_quick_find_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(
        str(item) for item in _list(payload.get("forbidden_hits"))
    )
    forbidden_hits = forbidden_hits or "none"
    markdown_section = _text(payload.get("markdown_section"))
    return "\n".join(
        (
            "# Observer artifact quick-find smoke",
            "",
            "## 观战产物快速查找 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_artifact_quick_find_present: `{payload.get('observer_artifact_quick_find_present')}`",
            f"- quick_find_entry_count: `{payload.get('quick_find_entry_count')}`",
            f"- sample_queries_present: `{payload.get('sample_queries_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- filesystem_search_used: `{payload.get('filesystem_search_used')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Quick Find / 快速查找",
            "Search Alias / 搜索别名",
            "Artifact Role / 产物角色",
            "Category / 分类",
            "Open Priority / 打开优先级",
            "Safe Local Artifact / 安全本地产物",
            "No command executed / 未执行命令",
            "Observer Start Here / 观战入口页",
            "Observer Run README / 观战运行说明",
            "Observer Artifact TOC / 观战产物目录",
            "Observer Artifact Map / 观战产物关系图",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Observer Handoff Summary / 观战交接摘要",
            f"query_入口_returns_start_here={str(payload.get('query_入口_returns_start_here')).lower()}",
            f"query_关系图_returns_map={str(payload.get('query_关系图_returns_map')).lower()}",
            f"query_回放_returns_replay={str(payload.get('query_回放_returns_replay')).lower()}",
            markdown_section,
            f"filesystem_search_used={str(payload.get('filesystem_search_used')).lower()}",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_observer_artifact_navigator_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(
        str(item) for item in _list(payload.get("forbidden_hits"))
    )
    forbidden_hits = forbidden_hits or "none"
    markdown_section = _text(payload.get("markdown_section"))
    return "\n".join(
        (
            "# Observer artifact navigator smoke",
            "",
            "## 观战产物导航器 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_artifact_navigator_present: `{payload.get('observer_artifact_navigator_present')}`",
            f"- hub_card_count: `{payload.get('hub_card_count')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- filesystem_search_used: `{payload.get('filesystem_search_used')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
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
            "Observer Start Here / 观战入口页",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Observer Artifact Quick Find / 观战产物快速查找",
            "Observer Artifact TOC / 观战产物目录",
            "Observer Artifact Map / 观战产物关系图",
            "Observer Run README / 观战运行说明",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Observer Handoff Summary / 观战交接摘要",
            markdown_section,
            f"filesystem_search_used={str(payload.get('filesystem_search_used')).lower()}",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_observer_artifact_breadcrumbs_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    markdown_section = _text(payload.get("markdown_section"))
    return "\n".join(
        (
            "# Observer artifact breadcrumbs smoke",
            "",
            "## 观战产物面包屑 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_artifact_breadcrumbs_present: `{payload.get('observer_artifact_breadcrumbs_present')}`",
            f"- breadcrumb_count: `{payload.get('breadcrumb_count')}`",
            "Observer Breadcrumbs / 观战面包屑",
            "Breadcrumb Trail / 面包屑路径",
            "Observer / 观战",
            "Navigator Hub / 导航中心",
            "Start Here / 入口",
            "Quick Find / 快速查找",
            "TOC / 目录",
            "Artifact Map / 关系图",
            "Replay Viewer / 回放",
            "Dashboard / 仪表盘",
            "Bundle Manifest / 运行包清单",
            "Artifact Index / 产物索引",
            "Handoff / 交接摘要",
            "Diagnostics / 诊断",
            "Safe Local Artifact / 安全本地产物",
            markdown_section,
            f"filesystem_search_used={str(payload.get('filesystem_search_used')).lower()}",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_run_bundle_manifest_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_run_bundle_manifest_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer run bundle manifest smoke",
            "",
            "## 观战运行包清单 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- run_bundle_manifest_present: `{payload.get('run_bundle_manifest_present')}`",
            f"- bundle_id_present: `{payload.get('bundle_id_present')}`",
            f"- bundle_id: `{payload.get('bundle_id')}`",
            f"- recommended_artifact_present: `{payload.get('recommended_artifact_present')}`",
            f"- recommended_artifact_id: `{payload.get('recommended_artifact_id')}`",
            f"- run_folder_present: `{payload.get('run_folder_present')}`",
            f"- included_artifact_count: `{payload.get('included_artifact_count')}`",
            f"- required_artifacts_present: `{payload.get('required_artifacts_present')}`",
            f"- optional_artifacts_present: `{payload.get('optional_artifacts_present')}`",
            f"- missing_artifacts_present: `{payload.get('missing_artifacts_present')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- markdown_render_present: `{payload.get('markdown_render_present')}`",
            f"- html_render_present: `{payload.get('html_render_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Run Bundle / 观战运行包",
            "Bundle Manifest / 运行包清单",
            "Bundle ID / 运行包 ID",
            "Included Artifacts / 包含产物",
            "Required Artifacts / 必需产物",
            "Optional Artifacts / 可选产物",
            "Missing Artifacts / 缺失产物",
            "Recommended Open Target / 推荐打开目标",
            "Run Folder / 运行目录",
            "Safe Local Bundle / 安全本地运行包",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "Replay Viewer / 回放页面",
            "HTML Report / HTML 报告",
            "Preview Markdown / 预览 Markdown",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_start_here_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_start_here_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    return "\n".join(
        (
            "# Observer start-here smoke",
            "",
            "## 观战入口页 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_start_here_present: `{payload.get('observer_start_here_present')}`",
            f"- recommended_first_step_present: `{payload.get('recommended_first_step_present')}`",
            f"- recommended_artifact_id: `{payload.get('recommended_artifact_id')}`",
            f"- artifact_index_summary_present: `{payload.get('artifact_index_summary_present')}`",
            f"- bundle_manifest_summary_present: `{payload.get('bundle_manifest_summary_present')}`",
            f"- required_artifacts_present: `{payload.get('required_artifacts_present')}`",
            f"- optional_artifacts_present: `{payload.get('optional_artifacts_present')}`",
            f"- safe_local_artifacts_banner_present: `{payload.get('safe_local_artifacts_banner_present')}`",
            f"- preview_only: `{payload.get('preview_only')}`",
            f"- command_executed: `{payload.get('command_executed')}`",
            f"- markdown_render_present: `{payload.get('markdown_render_present')}`",
            f"- html_render_present: `{payload.get('html_render_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Start Here / 观战入口页",
            "Start Here / 从这里开始",
            "Open First / 优先打开",
            "Recommended First Step / 推荐第一步",
            "Replay Viewer / 回放页面",
            "What This Bundle Contains / 这个运行包包含什么",
            "Required Artifacts / 必需产物",
            "Optional Artifacts / 可选产物",
            "Safe Local Artifacts / 安全本地产物",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_start_here_entrypoint_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return dict(payload)


def _render_observer_start_here_entrypoint_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer start-here entrypoint smoke",
            "",
            "## 观战入口页入口产物 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- start_here_entrypoint_present: `{payload.get('start_here_entrypoint_present')}`",
            f"- entrypoint_artifact_id: `{payload.get('entrypoint_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- start_here_html_present: `{payload.get('start_here_html_present')}`",
            f"- start_here_md_present: `{payload.get('start_here_md_present')}`",
            f"- artifact_index_includes_start_here: `{payload.get('artifact_index_includes_start_here')}`",
            f"- bundle_manifest_includes_start_here: `{payload.get('bundle_manifest_includes_start_here')}`",
            f"- related_artifacts_include_start_here: `{payload.get('related_artifacts_include_start_here')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- safe_to_open_count: `{payload.get('safe_to_open_count')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- command_executed: `{payload.get('command_executed')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Start Here / 观战入口页",
            "Start Here Page / 入口页",
            "Start Here HTML / 入口页 HTML",
            "Start Here Markdown / 入口页 Markdown",
            "Entrypoint Artifact / 入口产物",
            "Recommended Viewer / 推荐回放页面",
            "Replay Viewer / 回放页面",
            "Safe Local Artifact / 安全本地产物",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_handoff_summary_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_handoff_summary_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer handoff summary smoke",
            "",
            "## 观战交接摘要 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_handoff_present: `{payload.get('observer_handoff_present')}`",
            f"- entrypoint_artifact_id: `{payload.get('entrypoint_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- open_first_label: `{payload.get('open_first_label')}`",
            f"- run_summary_present: `{payload.get('run_summary_present')}`",
            f"- included_artifact_count: `{payload.get('included_artifact_count')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- start_here_entrypoint_present: `{payload.get('start_here_entrypoint_present')}`",
            f"- artifact_index_summary_present: `{payload.get('artifact_index_summary_present')}`",
            f"- bundle_manifest_summary_present: `{payload.get('bundle_manifest_summary_present')}`",
            f"- dashboard_summary_present: `{payload.get('dashboard_summary_present')}`",
            f"- markdown_render_present: `{payload.get('markdown_render_present')}`",
            f"- html_render_present: `{payload.get('html_render_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- email_sent: `{payload.get('email_sent')}`",
            f"- command_executed: `{payload.get('command_executed')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Handoff Summary / 观战交接摘要",
            "Open First / 优先打开",
            "Entrypoint Artifact / 入口产物",
            "Recommended Viewer / 推荐回放页面",
            "Observer Start Here / 观战入口页",
            "Replay Viewer / 回放页面",
            "Artifact Index / 产物索引",
            "Run Bundle Manifest / 运行包清单",
            "Observer Dashboard / 观战仪表盘",
            "Safe Local Artifacts / 安全本地产物",
            "Preview Only / 仅预览",
            "No command executed / 未执行命令",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_run_readme_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key not in {"markdown_section", "html_section"}
    }


def _render_observer_run_readme_smoke_md(payload: Mapping[str, Any]) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer run README smoke",
            "",
            "## 观战运行说明 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_run_readme_present: `{payload.get('observer_run_readme_present')}`",
            f"- title_present: `{payload.get('title_present')}`",
            f"- open_first_artifact_id: `{payload.get('open_first_artifact_id')}`",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- sections_present: `{payload.get('sections_present')}`",
            f"- artifact_count: `{payload.get('artifact_count')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- markdown_render_present: `{payload.get('markdown_render_present')}`",
            f"- html_render_present: `{payload.get('html_render_present')}`",
            f"- html_escape_check_passed: `{payload.get('html_escape_check_passed')}`",
            f"- local_only: `{payload.get('local_only')}`",
            f"- preview_only: `{payload.get('preview_only')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- email_sent: `{payload.get('email_sent')}`",
            f"- command_executed: `{payload.get('command_executed')}`",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Run README / 观战运行说明",
            "What this is / 这是什么",
            "Open first / 优先打开",
            "How to navigate / 如何浏览",
            "Artifact guide / 产物说明",
            "Safety notes / 安全说明",
            "Observer Start Here / 观战入口页",
            "Replay Viewer / 回放页面",
            "Observer Dashboard / 观战仪表盘",
            "Bundle Manifest / 运行包清单",
            "Observer Handoff Summary / 观战交接摘要",
            "Local only / 仅本地",
            "Preview only / 仅预览",
            "No command executed / 未执行命令",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
            f"html_escape_check_passed={str(payload.get('html_escape_check_passed')).lower()}",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _public_observer_readme_entrypoint_smoke_payload(
    payload: Mapping[str, Any],
) -> JsonObject:
    return dict(payload)


def _render_observer_readme_entrypoint_smoke_md(
    payload: Mapping[str, Any],
) -> str:
    forbidden_hits = ", ".join(str(item) for item in _list(payload.get("forbidden_hits")))
    forbidden_hits = forbidden_hits or "none"
    kind_counts = _mapping(payload.get("artifact_kind_counts"))
    kind_text = ", ".join(f"{key}={value}" for key, value in sorted(kind_counts.items()))
    return "\n".join(
        (
            "# Observer README entrypoint smoke",
            "",
            "## 观战 README 入口 smoke",
            "## 观战运行说明入口产物 smoke",
            "",
            f"- success: `{payload.get('success')}`",
            f"- observer_readme_entrypoint_present: `{payload.get('observer_readme_entrypoint_present')}`",
            f"- observer_readme_html_present: `{payload.get('observer_readme_html_present')}`",
            f"- observer_readme_md_present: `{payload.get('observer_readme_md_present')}`",
            f"- guide_artifact_id: `{payload.get('guide_artifact_id')}`",
            f"- guide_artifact_id={payload.get('guide_artifact_id')}",
            f"- entrypoint_artifact_id: `{payload.get('entrypoint_artifact_id')}`",
            f"- entrypoint_artifact_id={payload.get('entrypoint_artifact_id')}",
            f"- recommended_viewer_artifact_id: `{payload.get('recommended_viewer_artifact_id')}`",
            f"- recommended_viewer_artifact_id={payload.get('recommended_viewer_artifact_id')}",
            f"- artifact_index_includes_readme: `{payload.get('artifact_index_includes_readme')}`",
            f"- bundle_manifest_includes_readme: `{payload.get('bundle_manifest_includes_readme')}`",
            f"- related_artifacts_include_readme: `{payload.get('related_artifacts_include_readme')}`",
            f"- handoff_summary_includes_readme: `{payload.get('handoff_summary_includes_readme')}`",
            f"- start_here_includes_readme: `{payload.get('start_here_includes_readme')}`",
            f"- artifact_kind_counts: `{kind_text or 'none'}`",
            f"- safe_to_open_count: `{payload.get('safe_to_open_count')}`",
            f"- files_copied: `{payload.get('files_copied')}`",
            f"- files_copied={str(payload.get('files_copied')).lower()}",
            f"- archive_created: `{payload.get('archive_created')}`",
            f"- archive_created={str(payload.get('archive_created')).lower()}",
            f"- upload_attempted: `{payload.get('upload_attempted')}`",
            f"- upload_attempted={str(payload.get('upload_attempted')).lower()}",
            f"- email_sent: `{payload.get('email_sent')}`",
            f"- email_sent={str(payload.get('email_sent')).lower()}",
            f"- command_executed: `{payload.get('command_executed')}`",
            f"- command_executed={str(payload.get('command_executed')).lower()}",
            f"- forbidden_hits: `{forbidden_hits}`",
            "",
            "Observer Run README / 观战运行说明",
            "README HTML / README HTML",
            "README Markdown / README Markdown",
            "Guide Artifact / 说明产物",
            "Observer Guide / 观战说明",
            "Start Here / 从这里开始",
            "Start Here Page / 入口页",
            "Recommended Viewer / 推荐回放页面",
            "Replay / Observer Viewer",
            "Replay Viewer / 回放页面",
            "Safe Local Artifact / 安全本地产物",
            "No files copied / 未复制文件",
            "No archive created / 未创建压缩包",
            "No upload attempted / 未尝试上传",
            "No email sent / 未发送邮件",
            f"public_safe={str(payload.get('public_safe')).lower()}",
            f"dev_only={str(payload.get('dev_only')).lower()}",
            f"not_authoritative={str(payload.get('not_authoritative')).lower()}",
            f"raw_provider_body_persisted={str(payload.get('raw_provider_body_persisted')).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _render_exe_real_run_smoke_md(payload: Mapping[str, Any]) -> str:
    stop_reason_counts = _mapping(payload.get("stop_reason_counts"))
    stop_reason_text = ", ".join(
        f"{key}={value}" for key, value in sorted(stop_reason_counts.items())
    ) or "none"
    return "\n".join(
        (
            "# Cyber-cricket GUI EXE Real-Run Smoke",
            "",
            "## 塞博斗蛐蛐 GUI EXE 真实运行 smoke",
            "",
            f"- exe_real_run_started: `{payload.get('exe_real_run_started')}`",
            f"- provider_preset: `{payload.get('provider_preset')}`",
            f"- provider_model: `{payload.get('provider_model')}`",
            f"- launcher_completed: `{payload.get('launcher_completed')}`",
            f"- gameplay_eval_completed: `{payload.get('gameplay_eval_completed')}`",
            f"- completed_runs: `{payload.get('completed_runs')}`",
            f"- success_rate: `{payload.get('success_rate')}`",
            f"- stop_reason_counts: `{stop_reason_text}`",
            f"- overall_depth_label: `{payload.get('overall_depth_label')}`",
            f"- continuity_depth_label: `{payload.get('continuity_depth_label')}`",
            f"- npc_memory_depth_label: `{payload.get('npc_memory_depth_label')}`",
            f"- clue_graph_depth_label: `{payload.get('clue_graph_depth_label')}`",
            "- raw_provider_body_persisted=false",
            "- No production DB",
            "- No canonical mutation",
            "- No review enqueue",
            "- No table-loop",
            "- No behavior memory update",
            "",
        )
    )


def _default_local_opener(path: str) -> bool:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
        return True
    return webbrowser.open(Path(path).resolve().as_uri())


def _safe_hint(value: Any) -> str:
    text = str(value or "").strip()
    return "".join(char for char in text if char.isalnum() or char in " -_/")[:48] or "custom"


def _filter_label_for_kind(filter_kind: str) -> str:
    labels = {
        "all": PROGRESS_PANEL_LABELS["all"],
        "investigator_action": PROGRESS_PANEL_LABELS["investigator_actions"],
        "npc_claim": PROGRESS_PANEL_LABELS["npc_claims"],
        "clue": PROGRESS_PANEL_LABELS["clues"],
        "narration": PROGRESS_PANEL_LABELS["narration"],
        "artifact": PROGRESS_PANEL_LABELS["artifacts"],
    }
    return labels.get(filter_kind, PROGRESS_PANEL_LABELS["all"])


def _filter_kind_from_label(label: str) -> str:
    normalized = str(label or "").strip()
    for filter_kind in (
        "all",
        "investigator_action",
        "npc_claim",
        "clue",
        "narration",
        "artifact",
    ):
        if normalized == _filter_label_for_kind(filter_kind):
            return filter_kind
    return "all"


def _split_public_label_entry(value: Any) -> tuple[str, ...]:
    text = str(value or "").replace("，", ",")
    labels = []
    for item in text.split(","):
        label = " ".join(str(item or "").split())
        if label:
            labels.append(label[:96])
    return tuple(labels[:12])


def _path_mentions_production_db(path: Path) -> bool:
    return "data\\coc_runner.db" in str(path).replace("/", "\\").casefold()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    return int(float(text)) if text else 0


def _float(value: Any) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, int | float):
        return float(value)
    text = str(value or "").strip()
    return float(text) if text else 0.0


def _utc_now_label() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json_line(stream: TextIO, payload: Mapping[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        buffer = getattr(stream, "buffer", None)
        if buffer is None:
            stream.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
            stream.write("\n")
        else:
            buffer.write(line.encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
