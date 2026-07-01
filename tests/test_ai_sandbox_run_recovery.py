from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

from coc_runner.application.ai_sandbox_run_recovery import (
    DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME,
    M4RecoveryExecutorEntryGate,
    build_local_provider_run_recovery_manifest,
    build_recovery_failure_fixtures,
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
    build_recovery_state_persistence_smoke_summary,
    build_run_recovery_state,
    build_loaded_recovery_state_panel,
    build_loaded_recovery_state_workspace_smoke_summary,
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
    render_recovery_execution_eligibility_html,
    render_recovery_execution_eligibility_markdown,
    render_recovery_execution_eligibility_smoke_markdown,
    render_recovery_execution_request_html,
    render_recovery_execution_request_markdown,
    render_recovery_execution_request_smoke_markdown,
    render_recovery_execution_dry_run_html,
    render_recovery_execution_dry_run_markdown,
    render_recovery_execution_dry_run_smoke_markdown,
    render_disabled_recovery_executor_command_html,
    render_disabled_recovery_executor_command_markdown,
    render_disabled_recovery_executor_command_smoke_markdown,
    render_disabled_executor_invocation_receipt_html,
    render_disabled_executor_invocation_receipt_markdown,
    render_disabled_executor_invocation_receipt_smoke_markdown,
    render_recovery_chain_integrity_html,
    render_recovery_chain_integrity_markdown,
    render_recovery_chain_integrity_smoke_markdown,
    render_recovery_executor_enablement_policy_html,
    render_recovery_executor_enablement_policy_markdown,
    render_recovery_executor_enablement_policy_smoke_markdown,
    render_recovery_safety_readiness_html,
    render_recovery_safety_readiness_markdown,
    render_recovery_safety_readiness_smoke_markdown,
    render_recovery_failure_matrix_html,
    render_recovery_failure_matrix_markdown,
    render_recovery_failure_matrix_smoke_markdown,
    render_m3_recovery_readiness_html,
    render_m3_recovery_readiness_markdown,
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
    render_m4_recovery_executor_entry_gate_smoke_markdown,
    render_m4_recovery_executor_feature_flag_stub_html,
    render_m4_recovery_executor_feature_flag_stub_markdown,
    render_m4_recovery_executor_feature_flag_stub_smoke_markdown,
    render_m4_manual_operator_confirmation_ui_stub_html,
    render_m4_manual_operator_confirmation_ui_stub_markdown,
    render_m4_manual_operator_confirmation_ui_stub_smoke_markdown,
    render_m4_post_execution_audit_receipt_schema_stub_html,
    render_m4_post_execution_audit_receipt_schema_stub_markdown,
    render_m4_post_execution_audit_receipt_schema_stub_smoke_markdown,
    render_m4_post_execution_state_transition_schema_stub_html,
    render_m4_post_execution_state_transition_schema_stub_markdown,
    render_m4_post_execution_state_transition_schema_stub_smoke_markdown,
    render_m4_noop_recovery_executor_contract_stub_html,
    render_m4_noop_recovery_executor_contract_stub_markdown,
    render_m4_noop_recovery_executor_contract_stub_smoke_markdown,
    render_m4_future_executor_command_envelope_schema_stub_html,
    render_m4_future_executor_command_envelope_schema_stub_markdown,
    render_m4_future_executor_command_envelope_schema_stub_smoke_markdown,
    render_m4_pre_execution_dry_command_receipt_stub_html,
    render_m4_pre_execution_dry_command_receipt_stub_markdown,
    render_m4_pre_execution_dry_command_receipt_stub_smoke_markdown,
    render_m4_future_command_validation_matrix_stub_html,
    render_m4_future_command_validation_matrix_stub_markdown,
    render_m4_future_command_validation_matrix_stub_smoke_markdown,
    render_m4_command_planning_acceptance_gate_html,
    render_m4_command_planning_acceptance_gate_markdown,
    render_m4_command_planning_acceptance_gate_smoke_markdown,
    render_m4_command_planning_closure_record_html,
    render_m4_command_planning_closure_record_markdown,
    render_m4_command_planning_closure_record_smoke_markdown,
    render_m4_executor_implementation_blocker_rollup_html,
    render_m4_executor_implementation_blocker_rollup_markdown,
    render_m4_executor_implementation_blocker_rollup_smoke_markdown,
    render_m4_future_executor_design_handoff_html,
    render_m4_future_executor_design_handoff_markdown,
    render_m4_future_executor_design_handoff_smoke_markdown,
    render_m4_design_review_readiness_gate_html,
    render_m4_design_review_readiness_gate_markdown,
    render_m4_design_review_readiness_gate_smoke_markdown,
    render_m4_design_review_closure_record_html,
    render_m4_design_review_closure_record_markdown,
    render_m4_design_review_closure_record_smoke_markdown,
    render_m4_executor_design_safety_milestone_closure_html,
    render_m4_executor_design_safety_milestone_closure_markdown,
    render_m4_executor_design_safety_milestone_closure_smoke_markdown,
    render_post_m4_executor_transition_guard_html,
    render_post_m4_executor_transition_guard_markdown,
    render_post_m4_executor_transition_guard_smoke_markdown,
    render_post_m4_allowed_work_registry_html,
    render_post_m4_allowed_work_registry_markdown,
    render_post_m4_allowed_work_registry_smoke_markdown,
    render_post_m4_design_review_packet_index_html,
    render_post_m4_design_review_packet_index_markdown,
    render_post_m4_design_review_packet_index_smoke_markdown,
    render_post_m4_documentation_readiness_closure_html,
    render_post_m4_documentation_readiness_closure_markdown,
    render_post_m4_documentation_readiness_closure_smoke_markdown,
    render_post_m4_final_non_executing_status_rollup_html,
    render_post_m4_final_non_executing_status_rollup_markdown,
    render_post_m4_final_non_executing_status_rollup_smoke_markdown,
    render_recovery_executor_preflight_contract_html,
    render_recovery_executor_preflight_contract_markdown,
    render_recovery_executor_preflight_contract_smoke_markdown,
    render_recovery_state_html,
    render_recovery_state_markdown,
    render_recovery_state_persistence_smoke_markdown,
    render_loaded_recovery_state_panel_html,
    render_loaded_recovery_state_panel_markdown,
    render_loaded_recovery_state_workspace_smoke_markdown,
    read_recovery_confirmation_decision,
    read_recovery_execution_request,
    read_disabled_executor_invocation_receipt,
    read_run_recovery_state,
    write_recovery_confirmation_decision,
    write_recovery_execution_request,
    write_disabled_executor_invocation_receipt,
    write_run_recovery_state,
)


SUCCESSFUL_RUN = {
    "launcher_completed": True,
    "completed_runs": 3,
    "success_rate": 1.0,
}


def _retry_execution_context():
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure-run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    decision = build_recovery_confirmation_decision(preview, "confirm")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    return manifest, actions, plan, state, preview, decision, eligibility


def test_successful_run_recovery_manifest_is_deterministic() -> None:
    first = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    second = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)

    assert first.as_payload() == second.as_payload()
    assert first.run_recovery_manifest_present is True
    assert first.stage_count == 10
    assert first.completed_stage_count == first.stage_count
    assert first.failed_stage_count == 0
    assert first.skipped_stage_count == 0
    assert first.blocked_stage_count == 0
    assert first.automatic_retry_used is False
    assert first.operator_action_required is False
    assert first.safe_resume_points_present is True
    assert [stage.stage_id for stage in first.stages] == [
        "preflight",
        "scenario_pack",
        "party",
        "variant_1",
        "variant_2",
        "variant_3",
        "artifact_generation",
        "workspace_generation",
        "diagnostics",
        "cleanup",
    ]
    assert all(stage.retry_count == 0 for stage in first.stages)
    provider_stage_ids = {
        stage.stage_id for stage in first.stages if stage.provider_touched
    }
    assert provider_stage_ids == {
        "preflight",
        "party",
        "variant_1",
        "variant_2",
        "variant_3",
    }


def test_failure_fixtures_are_operator_driven_and_preserve_prior_success() -> None:
    fixtures = build_recovery_failure_fixtures()

    assert set(fixtures) == {
        "endpoint_unavailable_preflight",
        "failed_variant_after_prior_success",
        "invalid_json_mid_variant",
        "missing_model_preflight",
    }
    for fixture_id in (
        "endpoint_unavailable_preflight",
        "missing_model_preflight",
    ):
        manifest = fixtures[fixture_id]
        assert manifest.stages[0].status == "failed"
        assert manifest.stages[0].can_retry is True
        assert manifest.stages[0].can_skip is False
        assert manifest.operator_action_required is True
        assert manifest.automatic_retry_used is False

    for fixture_id in (
        "invalid_json_mid_variant",
        "failed_variant_after_prior_success",
    ):
        manifest = fixtures[fixture_id]
        by_id = {stage.stage_id: stage for stage in manifest.stages}
        assert by_id["variant_1"].status == "completed"
        assert by_id["variant_2"].status == "failed"
        assert by_id["variant_2"].can_retry is True
        assert by_id["variant_2"].can_skip is True
        assert by_id["variant_2"].retry_count == 0
        assert by_id["variant_2"].public_safe_error_summary
        assert by_id["variant_3"].status == "blocked"
        assert manifest.operator_action_required is True
        assert manifest.automatic_retry_used is False


def test_recovery_renderers_and_smoke_are_public_safe() -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    markdown = render_run_recovery_manifest_markdown(manifest)
    html = render_run_recovery_manifest_html(manifest)
    smoke = build_run_recovery_smoke_summary(SUCCESSFUL_RUN)
    smoke_markdown = render_run_recovery_smoke_markdown(smoke)
    combined = json.dumps(smoke, ensure_ascii=False) + markdown + html

    assert smoke["success"] is True
    assert smoke["run_recovery_manifest_present"] is True
    assert smoke["stage_count"] == 10
    assert smoke["completed_stage_count"] == 10
    assert smoke["failed_stage_count"] == 0
    assert smoke["skipped_stage_count"] == 0
    assert smoke["blocked_stage_count"] == 0
    assert smoke["automatic_retry_used"] is False
    assert smoke["operator_action_required"] is False
    assert smoke["safe_resume_points_present"] is True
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
        "raw_model_output_persisted",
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
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in combined.casefold()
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
        "Safe Local Artifact / 安全本地产物",
        "automatic_retry_used=false",
        "raw_provider_body_persisted=false",
        "raw_model_output_persisted=false",
        "filesystem_search_used=false",
        "No command executed / 未执行命令",
    ):
        assert text in smoke_markdown


def test_unsupported_failure_fixture_fails_closed() -> None:
    manifest = build_local_provider_run_recovery_manifest(
        SUCCESSFUL_RUN,
        failure_fixture="unknown-fixture",
    )

    assert manifest.run_recovery_manifest_present is False


def test_workspace_recovery_integrates_success_and_failure_states() -> None:
    successful_manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    success = build_workspace_recovery_integration(successful_manifest)

    assert success.workspace_recovery_integrated is True
    assert success.overview_includes_recovery is True
    assert success.diagnostics_include_recovery_manifest is True
    assert success.run_recovery_manifest_present is True
    assert success.stage_count == 10
    assert success.completed_stage_count == 10
    assert success.failed_stage_count == 0
    assert success.operator_action_required is False
    assert success.automatic_retry_used is False
    assert success.next_recommended_operator_action == "No action required / 无需操作"
    assert success.gui_recommended_surface_id == "observer_workspace"
    assert success.overview_is_default_section is True

    failure_manifest = build_local_provider_run_recovery_manifest(
        SUCCESSFUL_RUN,
        failure_fixture="invalid_json_mid_variant",
    )
    failure = build_workspace_recovery_integration(failure_manifest)
    assert failure.operator_action_required is True
    assert failure.failed_stage_id == "variant_2"
    assert failure.failed_stage_can_retry is True
    assert failure.failed_stage_can_skip is True
    assert "retry" in failure.next_recommended_operator_action.casefold()
    assert "skip" in failure.next_recommended_operator_action.casefold()
    assert failure.public_safe_error_summary_present is True
    assert failure.raw_provider_body_persisted is False
    assert failure.raw_model_output_persisted is False


def test_workspace_recovery_render_and_smoke_are_public_safe() -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    integration = build_workspace_recovery_integration(manifest)
    markdown = render_workspace_recovery_summary_markdown(integration)
    html = render_workspace_recovery_summary_html(integration)
    smoke = build_workspace_recovery_integration_smoke_summary(manifest)
    smoke_markdown = render_workspace_recovery_integration_smoke_markdown(smoke)
    combined = json.dumps(smoke, ensure_ascii=False) + markdown + html

    assert smoke["success"] is True
    assert smoke["workspace_recovery_integrated"] is True
    assert smoke["overview_includes_recovery"] is True
    assert smoke["diagnostics_include_recovery_manifest"] is True
    assert smoke["run_recovery_manifest_present"] is True
    assert smoke["stage_count"] == 10
    assert smoke["completed_stage_count"] == 10
    assert smoke["failed_stage_count"] == 0
    assert smoke["operator_action_required"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["next_recommended_operator_action"] == (
        "No action required / 无需操作"
    )
    assert smoke["failure_fixture_integrated"] is True
    assert smoke["failure_fixture_operator_action_required"] is True
    assert smoke["failure_fixture_failed_stage_id"] == "variant_2"
    assert smoke["failed_stage_can_retry"] is True
    assert smoke["failed_stage_can_skip"] is True
    assert smoke["public_safe_error_summary_present"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["gui_recommended_surface_id"] == "observer_workspace"
    assert smoke["overview_is_default_section"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["command_executed"] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
    assert "raw_provider_body=" not in combined
    assert "raw_model_output=" not in combined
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
        assert text in smoke_markdown


def test_operator_recovery_actions_are_deterministic_for_success_and_failures() -> None:
    successful = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    first = build_operator_recovery_actions(successful)
    second = build_operator_recovery_actions(successful)

    assert first.as_payload() == second.as_payload()
    assert first.operator_recovery_actions_present is True
    assert first.operator_action_required is False
    assert first.default_action_id == "review_workspace"
    assert [action.action_id for action in first.actions] == [
        "review_workspace",
        "export_safe_bundle",
    ]
    assert not any(action.action_type == "retry_stage" for action in first.actions)

    fixtures = build_recovery_failure_fixtures()
    invalid = build_operator_recovery_actions(
        fixtures["invalid_json_mid_variant"]
    )
    invalid_ids = [action.action_id for action in invalid.actions]
    assert invalid.operator_action_required is True
    assert invalid_ids == [
        "retry_variant_2",
        "skip_variant_2",
        "continue_from_variant_1",
        "export_diagnostics",
        "abort_run",
    ]
    assert invalid.actions[0].label == "Retry Variant 2 / 重试变体 2"
    assert invalid.actions[1].label == "Skip Variant 2 / 跳过变体 2"
    endpoint = build_operator_recovery_actions(
        fixtures["endpoint_unavailable_preflight"]
    )
    assert [action.action_id for action in endpoint.actions] == [
        "retry_preflight",
        "export_diagnostics",
        "abort_run",
    ]
    assert not any(action.action_type == "skip_variant" for action in endpoint.actions)
    missing_model = build_operator_recovery_actions(
        fixtures["missing_model_preflight"]
    )
    assert "retry_preflight" in {
        action.action_id for action in missing_model.actions
    }
    assert not any(
        "download" in action.action_id or "start_model" in action.action_id
        for action in missing_model.actions
    )
    prior_success = build_operator_recovery_actions(
        fixtures["failed_variant_after_prior_success"]
    )
    assert "continue_from_variant_1" in {
        action.action_id for action in prior_success.actions
    }
    unsafe_resume_manifest = replace(
        fixtures["failed_variant_after_prior_success"],
        stages=tuple(
            replace(stage, safe_to_resume_from_here=False)
            for stage in fixtures["failed_variant_after_prior_success"].stages
        ),
    )
    unsafe_resume = build_operator_recovery_actions(unsafe_resume_manifest)
    assert not any(
        action.action_type == "continue_from_resume_point"
        for action in unsafe_resume.actions
    )
    for model in (first, invalid, endpoint, missing_model, prior_success):
        assert all(not action.executes_immediately for action in model.actions)
        assert all(not action.automatic_retry for action in model.actions)
        assert all(not action.provider_call_planned for action in model.actions)


def test_operator_recovery_actions_render_public_safe_smoke() -> None:
    fixtures = build_recovery_failure_fixtures()
    model = build_operator_recovery_actions(
        fixtures["invalid_json_mid_variant"]
    )
    markdown = render_operator_recovery_actions_markdown(model)
    html = render_operator_recovery_actions_html(model)
    smoke = build_operator_recovery_actions_smoke_summary()
    smoke_markdown = render_operator_recovery_actions_smoke_markdown(smoke)
    combined = json.dumps(smoke, ensure_ascii=False) + markdown + html

    assert smoke["success"] is True
    assert smoke["operator_recovery_actions_present"] is True
    assert smoke["action_count"] == 5
    assert smoke["successful_run_actions_present"] is True
    assert smoke["failure_fixture_actions_present"] is True
    assert smoke["invalid_json_retry_action_present"] is True
    assert smoke["invalid_json_skip_action_present"] is True
    assert smoke["endpoint_unavailable_retry_preflight_present"] is True
    assert smoke["missing_model_no_auto_download"] is True
    assert smoke["failed_variant_prior_success_preserved"] is True
    assert smoke["default_action_id"] == "review_workspace"
    assert smoke["operator_action_required"] is True
    assert smoke["all_actions_require_confirmation_when_destructive"] is True
    assert smoke["all_actions_execute_immediately_false"] is True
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
        assert smoke[key] is False
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
    assert "raw_provider_body=" not in combined
    assert "raw_model_output=" not in combined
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
        assert text in smoke_markdown


def test_recovery_action_planner_builds_confirmation_ready_plans() -> None:
    successful_manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
    successful_actions = build_operator_recovery_actions(successful_manifest)
    review = build_recovery_action_plan(
        successful_manifest,
        successful_actions,
        "review_workspace",
    )
    export = build_recovery_action_plan(
        successful_manifest,
        successful_actions,
        "export_safe_bundle",
    )
    fixtures = build_recovery_failure_fixtures()
    invalid_manifest = fixtures["invalid_json_mid_variant"]
    invalid_actions = build_operator_recovery_actions(invalid_manifest)
    retry = build_recovery_action_plan(
        invalid_manifest,
        invalid_actions,
        "retry_variant_2",
    )
    skip = build_recovery_action_plan(
        invalid_manifest,
        invalid_actions,
        "skip_variant_2",
    )

    assert review.plan_status == "ready_for_confirmation"
    assert review.provider_call_planned is False
    assert review.stages_to_preserve == tuple(
        stage.stage_id for stage in successful_manifest.stages
    )
    assert export.provider_call_planned is False
    assert export.command_execution_planned is False
    assert retry.plan_id == "plan_retry_variant_2"
    assert retry.target_stage_id == "variant_2"
    assert retry.provider_call_planned is True
    assert retry.executes_immediately is False
    assert retry.automatic_retry is False
    assert retry.stages_to_preserve == (
        "preflight",
        "scenario_pack",
        "party",
        "variant_1",
    )
    assert retry.stages_to_retry == ("variant_2",)
    assert retry.stages_to_skip == ()
    assert retry.safe_resume_point == "variant_2"
    assert skip.provider_call_planned is False
    assert skip.stages_to_skip == ("variant_2",)
    assert skip.safe_resume_point == "variant_3"
    assert retry.requires_operator_confirmation is True
    assert skip.requires_operator_confirmation is True


def test_recovery_action_planner_handles_preflight_and_unavailable_actions() -> None:
    fixtures = build_recovery_failure_fixtures()
    endpoint_manifest = fixtures["endpoint_unavailable_preflight"]
    endpoint_actions = build_operator_recovery_actions(endpoint_manifest)
    endpoint = build_recovery_action_plan(
        endpoint_manifest,
        endpoint_actions,
        "retry_preflight",
    )
    missing_manifest = fixtures["missing_model_preflight"]
    missing_actions = build_operator_recovery_actions(missing_manifest)
    missing = build_recovery_action_plan(
        missing_manifest,
        missing_actions,
        "retry_preflight",
    )
    unavailable = build_recovery_action_plan(
        endpoint_manifest,
        endpoint_actions,
        "not_available",
    )

    assert endpoint.provider_call_planned is True
    assert endpoint.stages_to_retry == ("preflight",)
    assert endpoint.stages_to_preserve == ()
    assert endpoint.safe_resume_point == "preflight"
    assert any("No automatic model download" in item for item in missing.public_safe_warnings)
    assert any("No automatic model start" in item for item in missing.public_safe_warnings)
    assert unavailable.recovery_action_plan_present is True
    assert unavailable.plan_status == "unavailable"
    assert unavailable.blocked_reason
    assert unavailable.executes_immediately is False
    assert unavailable.command_execution_planned is False


def test_recovery_action_planner_renders_public_safe_smoke() -> None:
    fixtures = build_recovery_failure_fixtures()
    manifest = fixtures["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    markdown = render_recovery_action_plan_markdown(plan)
    html = render_recovery_action_plan_html(plan)
    smoke = build_recovery_action_planner_smoke_summary()
    smoke_markdown = render_recovery_action_planner_smoke_markdown(smoke)
    combined = json.dumps(smoke, ensure_ascii=False) + markdown + html

    assert smoke["success"] is True
    assert smoke["recovery_action_plan_present"] is True
    assert smoke["planner_fixture_count"] == 7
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
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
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
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["production_db_path_included"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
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
        assert text in smoke_markdown


def test_run_recovery_state_round_trips_public_safe_summary(
    tmp_path: Path,
) -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="local-smoke-run",
    )
    state_path = write_run_recovery_state(tmp_path, state)
    loaded = read_run_recovery_state(tmp_path)

    assert state.schema_version == 1
    assert state.recovery_state_present is True
    assert state.run_id == "local_smoke_run"
    assert state.workspace_surface_id == "observer_workspace"
    assert state.manifest["stage_count"] == 10
    assert state.manifest["completed_stage_count"] == 10
    assert state.actions["default_action_id"] == "review_workspace"
    assert state.actions["action_count"] == 2
    assert state.selected_plan["plan_id"] == "plan_review_workspace"
    assert state.selected_plan["selected_action_id"] == "review_workspace"
    assert state.selected_plan["provider_call_made"] is False
    assert state.selected_plan["command_executed"] is False
    assert state.selected_plan["executes_immediately"] is False
    assert state.selected_plan["automatic_retry"] is False
    assert state_path == tmp_path / "recovery-state.json"
    assert [path.name for path in tmp_path.iterdir()] == [
        "recovery-state.json"
    ]
    assert loaded.as_payload() == state.as_payload()


def test_run_recovery_state_persists_failure_summary_without_raw_output(
    tmp_path: Path,
) -> None:
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(
        manifest,
        actions,
        "retry_variant_2",
    )
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure-fixture-run",
    )
    combined = json.dumps(state.as_payload(), ensure_ascii=False)

    assert state.manifest["failed_stage_id"] == "variant_2"
    assert state.selected_plan["selected_action_id"] == "retry_variant_2"
    assert state.selected_plan["stages_to_retry"] == ["variant_2"]
    assert state.selected_plan["provider_call_planned"] is True
    assert state.selected_plan["provider_call_made"] is False
    assert state.raw_provider_body_persisted is False
    assert state.raw_model_output_persisted is False
    assert "raw_provider_body=" not in combined
    assert "raw_model_output=" not in combined
    assert write_run_recovery_state(tmp_path, state) is not None


def test_run_recovery_state_rejects_unsafe_targets(tmp_path: Path) -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="safe-run",
    )

    assert (
        write_run_recovery_state(
            tmp_path,
            state,
            state_file_name="../recovery-state.json",
        )
        is None
    )
    assert (
        write_run_recovery_state(
            tmp_path,
            state,
            state_file_name=str(tmp_path.resolve() / "unsafe.json"),
        )
        is None
    )
    assert (
        read_run_recovery_state(
            tmp_path,
            state_file_name="../recovery-state.json",
        ).recovery_state_present
        is False
    )
    assert not list(tmp_path.iterdir())


def test_recovery_state_persistence_renders_public_safe_smoke(
    tmp_path: Path,
) -> None:
    smoke = build_recovery_state_persistence_smoke_summary(tmp_path)
    state = read_run_recovery_state(tmp_path)
    markdown = render_recovery_state_markdown(state)
    html = render_recovery_state_html(state)
    smoke_markdown = render_recovery_state_persistence_smoke_markdown(smoke)
    combined = json.dumps(smoke, ensure_ascii=False) + markdown + html

    assert smoke["success"] is True
    assert smoke["recovery_state_present"] is True
    assert smoke["recovery_state_written"] is True
    assert smoke["recovery_state_loaded"] is True
    assert smoke["recovery_state_schema_version"] == 1
    assert smoke["recovery_state_run_scoped"] is True
    assert smoke["recovery_state_public_safe"] is True
    assert smoke["persisted_manifest_summary_present"] is True
    assert smoke["persisted_actions_summary_present"] is True
    assert smoke["persisted_selected_plan_summary_present"] is True
    assert smoke["persisted_selected_action_id"] == "review_workspace"
    assert smoke["persisted_plan_id"] == "plan_review_workspace"
    assert smoke["persisted_provider_call_made"] is False
    assert smoke["persisted_command_executed"] is False
    assert smoke["persisted_automatic_retry"] is False
    assert smoke["failure_fixture_state_present"] is True
    assert smoke["failure_fixture_raw_body_absent"] is True
    assert smoke["path_traversal_rejected"] is True
    assert smoke["unsafe_absolute_target_rejected"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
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
        assert text in smoke_markdown


def test_loaded_recovery_state_panel_maps_success_and_failure_states() -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="success-run",
    )
    panel = build_loaded_recovery_state_panel(state)

    assert panel.recovery_state_loaded_into_workspace is True
    assert panel.loaded_state_schema_version == 1
    assert panel.loaded_workspace_surface_id == "observer_workspace"
    assert panel.loaded_selected_action_id == "review_workspace"
    assert panel.loaded_plan_id == "plan_review_workspace"
    assert panel.loaded_manifest_stage_count == 10
    assert panel.loaded_manifest_failed_stage_count == 0
    assert panel.loaded_actions_count == 2
    assert panel.loaded_provider_call_made is False
    assert panel.loaded_command_executed is False
    assert panel.loaded_automatic_retry is False

    failure_manifest = build_recovery_failure_fixtures()[
        "invalid_json_mid_variant"
    ]
    failure_actions = build_operator_recovery_actions(failure_manifest)
    failure_plan = build_recovery_action_plan(
        failure_manifest,
        failure_actions,
        "retry_variant_2",
    )
    failure_panel = build_loaded_recovery_state_panel(
        build_run_recovery_state(
            failure_manifest,
            failure_actions,
            failure_plan,
            run_id="failure-run",
        )
    )
    assert failure_panel.loaded_failed_stage_id == "variant_2"
    assert failure_panel.loaded_operator_action_required is True
    assert failure_panel.loaded_selected_action_id == "retry_variant_2"
    assert failure_panel.loaded_raw_provider_body_persisted is False
    assert failure_panel.loaded_raw_model_output_persisted is False


def test_loaded_recovery_state_panel_renders_safe_smoke() -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="success-run",
    )
    panel = build_loaded_recovery_state_panel(state)
    markdown = render_loaded_recovery_state_panel_markdown(panel)
    html = render_loaded_recovery_state_panel_html(panel)
    smoke = build_loaded_recovery_state_workspace_smoke_summary(state)
    smoke_markdown = render_loaded_recovery_state_workspace_smoke_markdown(
        smoke
    )

    assert smoke["success"] is True
    assert smoke["recovery_state_loaded_into_workspace"] is True
    assert smoke["overview_includes_loaded_recovery_state"] is True
    assert smoke["diagnostics_include_loaded_recovery_state"] is True
    assert smoke["loaded_state_schema_version"] == 1
    assert smoke["loaded_selected_action_id"] == "review_workspace"
    assert smoke["loaded_plan_id"] == "plan_review_workspace"
    assert smoke["loaded_manifest_stage_count"] == 10
    assert smoke["loaded_manifest_failed_stage_count"] == 0
    assert smoke["failure_fixture_loaded_state_present"] is True
    assert smoke["failure_fixture_loaded_failed_stage_present"] is True
    assert smoke["failure_fixture_loaded_retry_plan_present"] is True
    assert smoke["fixed_recovery_state_filename_used"] is True
    assert smoke["path_traversal_rejected"] is True
    assert smoke["unsafe_absolute_target_rejected"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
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
    ):
        assert text in smoke_markdown
    assert "Loaded Recovery State / 已加载恢复状态" in markdown


def test_recovery_confirmation_preview_maps_success_failure_and_blocked() -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="success-run",
    )
    preview = build_recovery_confirmation_preview(state, plan)

    assert preview.recovery_confirmation_preview_present is True
    assert preview.confirmation_id == "confirm_plan_review_workspace"
    assert preview.selected_plan_id == "plan_review_workspace"
    assert preview.selected_action_id == "review_workspace"
    assert preview.confirmation_status == "awaiting_operator_confirmation"
    assert preview.requires_operator_confirmation is True
    assert preview.provider_call_planned is False
    assert preview.provider_call_made is False
    assert preview.command_execution_planned is False
    assert preview.command_executed is False
    assert preview.automatic_retry is False
    assert preview.automatic_retry_used is False
    assert preview.executes_immediately is False
    assert preview.will_preserve_stages == tuple(
        stage.stage_id for stage in manifest.stages
    )
    assert preview.will_retry_stages == ()
    assert preview.will_skip_stages == ()
    assert preview.will_not_persist_raw_provider_body is True
    assert preview.will_not_persist_raw_model_output is True

    failure_manifest = build_recovery_failure_fixtures()[
        "invalid_json_mid_variant"
    ]
    failure_actions = build_operator_recovery_actions(failure_manifest)
    failure_plan = build_recovery_action_plan(
        failure_manifest,
        failure_actions,
        "retry_variant_2",
    )
    failure_state = build_run_recovery_state(
        failure_manifest,
        failure_actions,
        failure_plan,
        run_id="failure-run",
    )
    failure_preview = build_recovery_confirmation_preview(
        failure_state,
        failure_plan,
    )

    assert failure_preview.selected_plan_id == "plan_retry_variant_2"
    assert failure_preview.selected_action_id == "retry_variant_2"
    assert failure_preview.provider_call_planned is True
    assert failure_preview.provider_call_made is False
    assert failure_preview.will_preserve_stages == (
        "preflight",
        "scenario_pack",
        "party",
        "variant_1",
    )
    assert failure_preview.will_retry_stages == ("variant_2",)
    assert failure_preview.will_resume_from == "variant_2"
    assert failure_preview.requires_operator_confirmation is True
    assert failure_preview.executes_immediately is False

    blocked_plan = build_recovery_action_plan(
        failure_manifest,
        failure_actions,
        "not_available",
    )
    blocked_state = build_run_recovery_state(
        failure_manifest,
        failure_actions,
        blocked_plan,
        run_id="blocked-run",
    )
    blocked_preview = build_recovery_confirmation_preview(
        blocked_state,
        blocked_plan,
    )
    assert blocked_preview.confirmation_status == "unavailable"
    assert blocked_preview.blocked_reason


def test_recovery_confirmation_preview_renders_public_safe_smoke() -> None:
    smoke = build_recovery_confirmation_preview_smoke_summary()
    markdown = render_recovery_confirmation_preview_smoke_markdown(smoke)
    preview_markdown = render_recovery_confirmation_preview_markdown(
        build_recovery_confirmation_preview(
            build_run_recovery_state(
                build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                build_operator_recovery_actions(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                ),
                build_recovery_action_plan(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                    build_operator_recovery_actions(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                    ),
                    "review_workspace",
                ),
                run_id="success-run",
            )
        )
    )
    html = render_recovery_confirmation_preview_html(
        build_recovery_confirmation_preview(
            build_run_recovery_state(
                build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                build_operator_recovery_actions(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                ),
                build_recovery_action_plan(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                    build_operator_recovery_actions(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                    ),
                    "review_workspace",
                ),
                run_id="success-run",
            )
        )
    )
    combined = json.dumps(smoke, ensure_ascii=False) + preview_markdown + html

    assert smoke["success"] is True
    assert smoke["recovery_confirmation_preview_present"] is True
    assert smoke["confirmation_id"] == "confirm_plan_review_workspace"
    assert smoke["selected_plan_id"] == "plan_review_workspace"
    assert smoke["selected_action_id"] == "review_workspace"
    assert smoke["confirmation_status"] == "awaiting_operator_confirmation"
    assert smoke["requires_operator_confirmation"] is True
    assert smoke["provider_call_planned"] is False
    assert smoke["provider_call_made"] is False
    assert smoke["command_execution_planned"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["executes_immediately"] is False
    assert smoke["will_preserve_stages_present"] is True
    assert smoke["will_retry_stages_present"] is False
    assert smoke["will_skip_stages_present"] is False
    assert smoke["public_safe_confirmation_summary_present"] is True
    assert smoke["failure_fixture_confirmation_present"] is True
    assert smoke["failure_fixture_selected_plan_id"] == "plan_retry_variant_2"
    assert smoke["failure_fixture_provider_call_planned"] is True
    assert smoke["failure_fixture_provider_call_made"] is False
    assert smoke["failure_fixture_will_resume_from"] == "variant_2"
    assert smoke["blocked_confirmation_present"] is True
    assert smoke["blocked_reason_present"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["command_executed"] is False
    assert smoke["production_db_path_included"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in combined
    for forbidden in (
        "raw_provider_body=",
        "raw_model_output=",
        "private_notes",
        "secret_state_refs",
        "canonical_progression",
    ):
        assert forbidden not in combined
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
        assert text in markdown


def test_recovery_confirmation_decision_records_operator_choice_without_execution(
    tmp_path: Path,
) -> None:
    manifest = build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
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
        run_id="success-run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    confirm = build_recovery_confirmation_decision(preview, "confirm")
    cancel = build_recovery_confirmation_decision(preview, "cancel")
    defer = build_recovery_confirmation_decision(preview, "defer")

    assert confirm.recovery_confirmation_decision_present is True
    assert confirm.decision_id == "decision_confirm_plan_review_workspace"
    assert confirm.confirmation_id == "confirm_plan_review_workspace"
    assert confirm.selected_plan_id == "plan_review_workspace"
    assert confirm.selected_action_id == "review_workspace"
    assert confirm.decision == "confirm"
    assert confirm.decision_status == "recorded_not_executed"
    assert confirm.operator_confirmed is True
    assert confirm.operator_cancelled is False
    assert confirm.operator_deferred is False
    assert cancel.operator_cancelled is True
    assert defer.operator_deferred is True
    for record in (confirm, cancel, defer):
        assert record.requires_operator_confirmation is True
        assert record.provider_call_made is False
        assert record.command_executed is False
        assert record.automatic_retry_used is False
        assert record.executes_immediately is False
        assert record.execution_started is False
        assert record.raw_provider_body_persisted is False
        assert record.raw_model_output_persisted is False
        assert record.production_db_touched is False
        assert record.canonical_state_mutated is False
        assert record.review_enqueued is False
        assert record.table_loop_used is False
        assert record.behavior_memory_updated is False

    written = write_recovery_confirmation_decision(tmp_path, confirm)
    loaded = read_recovery_confirmation_decision(tmp_path)

    assert written == tmp_path / "recovery-confirmation-decision.json"
    assert loaded.as_payload() == confirm.as_payload()
    assert (
        write_recovery_confirmation_decision(
            tmp_path,
            confirm,
            decision_file_name="../recovery-confirmation-decision.json",
        )
        is None
    )
    assert (
        write_recovery_confirmation_decision(
            tmp_path,
            confirm,
            decision_file_name=str(tmp_path / "unsafe.json"),
        )
        is None
    )


def test_recovery_confirmation_decision_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    smoke = build_recovery_confirmation_decision_smoke_summary(tmp_path)
    markdown = render_recovery_confirmation_decision_smoke_markdown(smoke)
    decision_markdown = render_recovery_confirmation_decision_markdown(
        build_recovery_confirmation_decision(
            build_recovery_confirmation_preview(
                build_run_recovery_state(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                    build_operator_recovery_actions(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                    ),
                    build_recovery_action_plan(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                        build_operator_recovery_actions(
                            build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                        ),
                        "review_workspace",
                    ),
                    run_id="success-run",
                )
            ),
            "confirm",
        )
    )
    decision_html = render_recovery_confirmation_decision_html(
        build_recovery_confirmation_decision(
            build_recovery_confirmation_preview(
                build_run_recovery_state(
                    build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                    build_operator_recovery_actions(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                    ),
                    build_recovery_action_plan(
                        build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN),
                        build_operator_recovery_actions(
                            build_local_provider_run_recovery_manifest(SUCCESSFUL_RUN)
                        ),
                        "review_workspace",
                    ),
                    run_id="success-run",
                )
            ),
            "confirm",
        )
    )
    combined = json.dumps(smoke, ensure_ascii=False) + decision_markdown + decision_html

    assert smoke["success"] is True
    assert smoke["recovery_confirmation_decision_present"] is True
    assert smoke["decision_id"] == "decision_confirm_plan_review_workspace"
    assert smoke["decision_status"] == "recorded_not_executed"
    assert smoke["operator_confirmed"] is True
    assert smoke["operator_cancelled"] is False
    assert smoke["operator_deferred"] is False
    assert smoke["execution_started"] is False
    assert smoke["executes_immediately"] is False
    assert smoke["provider_call_made"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["successful_confirm_decision_present"] is True
    assert smoke["retry_confirm_decision_present"] is True
    assert smoke["cancel_decision_present"] is True
    assert smoke["defer_decision_present"] is True
    assert smoke["retry_decision_provider_call_planned"] is True
    assert smoke["retry_decision_provider_call_made"] is False
    assert smoke["retry_decision_will_retry_stages_present"] is True
    assert smoke["path_traversal_rejected"] is True
    assert smoke["unsafe_absolute_target_rejected"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["production_db_path_included"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert (tmp_path / "recovery-confirmation-decision.json").exists()
    assert "<script" not in decision_html.casefold()
    assert "src=" not in decision_html.casefold()
    assert "http://" not in decision_html.casefold()
    assert "https://" not in decision_html.casefold()
    assert "data/coc_runner.db" not in combined
    for forbidden in (
        "raw_provider_body=",
        "raw_model_output=",
        "private_notes",
        "secret_state_refs",
        "canonical_progression",
    ):
        assert forbidden not in combined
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
    ):
        assert text in markdown


def test_recovery_execution_eligibility_blocks_or_allows_without_execution() -> None:
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure-run",
    )
    preview = build_recovery_confirmation_preview(state, plan)
    confirm = build_recovery_confirmation_decision(preview, "confirm")
    cancel = build_recovery_confirmation_decision(preview, "cancel")
    defer = build_recovery_confirmation_decision(preview, "defer")
    eligibility = build_recovery_execution_eligibility(confirm, plan, state)

    assert eligibility.recovery_execution_eligibility_present is True
    assert eligibility.eligible_for_future_execution is True
    assert eligibility.eligibility_status == "eligible_not_executed"
    assert eligibility.selected_decision_id == "decision_confirm_plan_retry_variant_2"
    assert eligibility.selected_plan_id == "plan_retry_variant_2"
    assert eligibility.selected_action_id == "retry_variant_2"
    assert eligibility.decision_confirmed is True
    assert eligibility.decision_cancelled is False
    assert eligibility.decision_deferred is False
    assert eligibility.decision_matches_plan is True
    assert eligibility.plan_matches_loaded_state is True
    assert eligibility.target_stage_eligible is True
    assert eligibility.preserved_stages_valid is True
    assert eligibility.provider_call_planned is True
    assert eligibility.provider_call_made is False
    assert eligibility.command_execution_planned is False
    assert eligibility.command_executed is False
    assert eligibility.automatic_retry is False
    assert eligibility.automatic_retry_used is False
    assert eligibility.execution_started is False
    assert eligibility.raw_provider_body_persisted is False
    assert eligibility.raw_model_output_persisted is False
    assert eligibility.blocked_reason == ""

    assert (
        build_recovery_execution_eligibility(cancel, plan, state).blocked_reason
        == "operator_cancelled"
    )
    assert (
        build_recovery_execution_eligibility(defer, plan, state).blocked_reason
        == "operator_deferred"
    )
    unknown_plan = build_recovery_action_plan(manifest, actions, "not_available")
    assert (
        build_recovery_execution_eligibility(confirm, unknown_plan, state).blocked_reason
        == "plan_not_found"
    )
    mismatch = replace(confirm, selected_plan_id="plan_review_workspace")
    assert (
        build_recovery_execution_eligibility(mismatch, plan, state).blocked_reason
        == "decision_plan_mismatch"
    )
    assert (
        build_recovery_execution_eligibility(
            replace(confirm, provider_call_made=True),
            plan,
            state,
        ).blocked_reason
        == "provider_call_made_before_execution"
    )
    assert (
        build_recovery_execution_eligibility(
            replace(confirm, command_executed=True),
            plan,
            state,
        ).blocked_reason
        == "command_executed_before_execution"
    )
    assert (
        build_recovery_execution_eligibility(
            replace(confirm, raw_provider_body_persisted=True),
            plan,
            state,
        ).blocked_reason
        == "raw_provider_body_persisted"
    )
    assert (
        build_recovery_execution_eligibility(
            replace(confirm, raw_model_output_persisted=True),
            plan,
            state,
        ).blocked_reason
        == "raw_model_output_persisted"
    )
    assert (
        build_recovery_execution_eligibility(
            confirm,
            plan,
            replace(state, manifest={**dict(state.manifest), "failed_stage_id": "variant_3"}),
        ).blocked_reason
        == "target_stage_not_eligible"
    )
    assert (
        build_recovery_execution_eligibility(
            confirm,
            plan,
            replace(state, manifest={**dict(state.manifest), "completed_stage_count": 2}),
        ).blocked_reason
        == "preserved_stage_invalid"
    )


def test_recovery_execution_eligibility_smoke_is_public_safe() -> None:
    smoke = build_recovery_execution_eligibility_smoke_summary()
    markdown = render_recovery_execution_eligibility_smoke_markdown(smoke)
    eligibility = build_recovery_execution_eligibility(
        build_recovery_confirmation_decision(
            build_recovery_confirmation_preview(
                build_run_recovery_state(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                    build_operator_recovery_actions(
                        build_recovery_failure_fixtures()["invalid_json_mid_variant"]
                    ),
                    build_recovery_action_plan(
                        build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()["invalid_json_mid_variant"]
                        ),
                        "retry_variant_2",
                    ),
                    run_id="failure-run",
                ),
                build_recovery_action_plan(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                    build_operator_recovery_actions(
                        build_recovery_failure_fixtures()["invalid_json_mid_variant"]
                    ),
                    "retry_variant_2",
                ),
            ),
            "confirm",
        ),
        build_recovery_action_plan(
            build_recovery_failure_fixtures()["invalid_json_mid_variant"],
            build_operator_recovery_actions(
                build_recovery_failure_fixtures()["invalid_json_mid_variant"]
            ),
            "retry_variant_2",
        ),
        build_run_recovery_state(
            build_recovery_failure_fixtures()["invalid_json_mid_variant"],
            build_operator_recovery_actions(
                build_recovery_failure_fixtures()["invalid_json_mid_variant"]
            ),
            build_recovery_action_plan(
                build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                build_operator_recovery_actions(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"]
                ),
                "retry_variant_2",
            ),
            run_id="failure-run",
        ),
    )
    eligibility_markdown = render_recovery_execution_eligibility_markdown(
        eligibility
    )
    eligibility_html = render_recovery_execution_eligibility_html(eligibility)
    combined = json.dumps(smoke, ensure_ascii=False) + eligibility_markdown + eligibility_html

    assert smoke["success"] is True
    assert smoke["recovery_execution_eligibility_present"] is True
    assert smoke["eligible_for_future_execution"] is True
    assert smoke["eligibility_status"] == "eligible_not_executed"
    assert smoke["selected_decision_id"] == "decision_confirm_plan_retry_variant_2"
    assert smoke["selected_plan_id"] == "plan_retry_variant_2"
    assert smoke["selected_action_id"] == "retry_variant_2"
    assert smoke["decision_confirmed"] is True
    assert smoke["decision_cancelled"] is False
    assert smoke["decision_deferred"] is False
    assert smoke["decision_matches_plan"] is True
    assert smoke["plan_matches_loaded_state"] is True
    assert smoke["target_stage_eligible"] is True
    assert smoke["preserved_stages_valid"] is True
    assert smoke["provider_call_planned"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["command_execution_planned"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["execution_started"] is False
    assert smoke["cancel_decision_blocked"] is True
    assert smoke["defer_decision_blocked"] is True
    assert smoke["unknown_plan_blocked"] is True
    assert smoke["mismatch_blocked"] is True
    assert smoke["raw_body_blocked"] is True
    assert smoke["raw_model_output_blocked"] is True
    assert smoke["blocked_reason_present"] is True
    assert smoke["public_safe_eligibility_summary_present"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["production_db_path_included"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in eligibility_html.casefold()
    assert "src=" not in eligibility_html.casefold()
    assert "http://" not in eligibility_html.casefold()
    assert "https://" not in eligibility_html.casefold()
    assert "data/coc_runner.db" not in combined
    for forbidden in (
        "raw_provider_body=",
        "raw_model_output=",
        "private_notes",
        "secret_state_refs",
        "canonical_progression",
    ):
        assert forbidden not in combined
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
    ):
        assert text in markdown


def test_recovery_execution_request_records_future_work_without_execution(
    tmp_path: Path,
) -> None:
    _, _, _, _, preview, decision, eligibility = _retry_execution_context()
    request = build_recovery_execution_request(decision, eligibility)
    cancel_request = build_recovery_execution_request(
        build_recovery_confirmation_decision(preview, "cancel"),
        eligibility,
    )
    defer_request = build_recovery_execution_request(
        build_recovery_confirmation_decision(preview, "defer"),
        eligibility,
    )
    blocked_request = build_recovery_execution_request(
        decision,
        replace(eligibility, eligibility_status="blocked", blocked_reason="blocked"),
    )
    mismatch_request = build_recovery_execution_request(
        replace(decision, selected_plan_id="plan_review_workspace"),
        eligibility,
    )
    provider_called_request = build_recovery_execution_request(
        decision,
        replace(eligibility, provider_call_made=True),
    )
    command_executed_request = build_recovery_execution_request(
        decision,
        replace(eligibility, command_executed=True),
    )
    raw_body_request = build_recovery_execution_request(
        replace(decision, raw_provider_body_persisted=True),
        eligibility,
    )
    raw_model_request = build_recovery_execution_request(
        replace(decision, raw_model_output_persisted=True),
        eligibility,
    )
    markdown = render_recovery_execution_request_markdown(request)
    html = render_recovery_execution_request_html(request)

    assert request.recovery_execution_request_present is True
    assert request.request_id == "request_plan_retry_variant_2"
    assert request.request_status == "request_recorded_not_executed"
    assert request.eligible_for_future_execution is True
    assert request.eligibility_status == "eligible_not_executed"
    assert request.selected_decision_id == "decision_confirm_plan_retry_variant_2"
    assert request.selected_plan_id == "plan_retry_variant_2"
    assert request.selected_action_id == "retry_variant_2"
    assert request.operator_confirmed is True
    assert request.requires_operator_confirmation is True
    assert request.execution_started is False
    assert request.executes_immediately is False
    assert request.provider_call_planned is True
    assert request.provider_call_made is False
    assert request.command_execution_planned is False
    assert request.command_executed is False
    assert request.automatic_retry is False
    assert request.automatic_retry_used is False
    assert request.request_will_preserve_stages == (
        "preflight",
        "scenario_pack",
        "party",
        "variant_1",
    )
    assert request.request_will_retry_stages == ("variant_2",)
    assert request.request_will_skip_stages == ()
    assert request.request_resume_from == "variant_2"
    assert request.blocked_reason == ""
    assert cancel_request.request_status == "request_cancelled"
    assert defer_request.request_status == "request_deferred"
    assert blocked_request.request_status == "request_blocked"
    assert mismatch_request.request_status == "request_blocked"
    assert provider_called_request.request_status == "request_blocked"
    assert command_executed_request.request_status == "request_blocked"
    assert raw_body_request.request_status == "request_blocked"
    assert raw_model_request.request_status == "request_blocked"
    for item in (
        request,
        cancel_request,
        defer_request,
        blocked_request,
        mismatch_request,
        provider_called_request,
        command_executed_request,
        raw_body_request,
        raw_model_request,
    ):
        assert item.raw_provider_body_persisted is False or item is raw_body_request
        assert item.raw_model_output_persisted is False or item is raw_model_request
        assert item.filesystem_search_used is False
        assert item.files_copied is False
        assert item.archive_created is False
        assert item.upload_attempted is False
        assert item.email_sent is False
        assert item.command_executed is False or item is command_executed_request
        assert item.file_opened is False
        assert item.production_db_touched is False
        assert item.canonical_state_mutated is False
        assert item.review_enqueued is False
        assert item.table_loop_used is False
        assert item.behavior_memory_updated is False

    written = write_recovery_execution_request(tmp_path, request)
    loaded = read_recovery_execution_request(tmp_path)

    assert written == tmp_path / "recovery-execution-request.json"
    assert loaded.as_payload() == request.as_payload()
    assert (
        write_recovery_execution_request(
            tmp_path,
            request,
            request_file_name="../recovery-execution-request.json",
        )
        is None
    )
    assert (
        write_recovery_execution_request(
            tmp_path,
            request,
            request_file_name=str(tmp_path / "unsafe.json"),
        )
        is None
    )
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in (json.dumps(request.as_payload()) + markdown + html)
    for text in (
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
    ):
        assert text in markdown


def test_recovery_execution_request_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    smoke = build_recovery_execution_request_smoke_summary(tmp_path)
    markdown = render_recovery_execution_request_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_execution_request_present"] is True
    assert smoke["request_id"] == "request_plan_retry_variant_2"
    assert smoke["request_status"] == "request_recorded_not_executed"
    assert smoke["eligible_for_future_execution"] is True
    assert smoke["eligibility_status"] == "eligible_not_executed"
    assert smoke["selected_decision_id"] == "decision_confirm_plan_retry_variant_2"
    assert smoke["selected_plan_id"] == "plan_retry_variant_2"
    assert smoke["selected_action_id"] == "retry_variant_2"
    assert smoke["operator_confirmed"] is True
    assert smoke["execution_started"] is False
    assert smoke["executes_immediately"] is False
    assert smoke["provider_call_planned"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["command_execution_planned"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["request_will_preserve_stages_present"] is True
    assert smoke["request_will_retry_stages_present"] is True
    assert smoke["request_resume_from_present"] is True
    assert smoke["cancelled_request_present"] is True
    assert smoke["deferred_request_present"] is True
    assert smoke["blocked_request_present"] is True
    assert smoke["mismatch_request_blocked"] is True
    assert smoke["provider_called_request_blocked"] is True
    assert smoke["command_executed_request_blocked"] is True
    assert smoke["raw_body_request_blocked"] is True
    assert smoke["raw_model_output_request_blocked"] is True
    assert smoke["path_traversal_rejected"] is True
    assert smoke["unsafe_absolute_target_rejected"] is True
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["production_db_path_included"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert (tmp_path / "recovery-execution-request.json").exists()
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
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
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
        "No production DB",
    ):
        assert text in markdown


def test_recovery_execution_dry_run_evaluates_request_without_execution() -> None:
    _, _, _, _, _, decision, eligibility = _retry_execution_context()
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    cancelled = build_recovery_execution_dry_run(
        replace(request, request_status="request_cancelled", blocked_reason="operator_cancelled")
    )
    deferred = build_recovery_execution_dry_run(
        replace(request, request_status="request_deferred", blocked_reason="operator_deferred")
    )
    blocked = build_recovery_execution_dry_run(
        replace(request, request_status="request_blocked", blocked_reason="blocked")
    )
    provider_called = build_recovery_execution_dry_run(
        replace(request, provider_call_made=True)
    )
    command_executed = build_recovery_execution_dry_run(
        replace(request, command_executed=True)
    )
    raw_body = build_recovery_execution_dry_run(
        replace(request, raw_provider_body_persisted=True)
    )
    raw_model = build_recovery_execution_dry_run(
        replace(request, raw_model_output_persisted=True)
    )
    markdown = render_recovery_execution_dry_run_markdown(dry_run)
    html = render_recovery_execution_dry_run_html(dry_run)

    assert dry_run.recovery_execution_dry_run_present is True
    assert dry_run.dry_run_id == "dry_run_request_plan_retry_variant_2"
    assert dry_run.request_id == "request_plan_retry_variant_2"
    assert dry_run.dry_run_status == "would_execute_after_confirmation"
    assert dry_run.execution_started is False
    assert dry_run.provider_call_would_be_made is True
    assert dry_run.provider_call_made is False
    assert dry_run.command_would_be_executed is False
    assert dry_run.command_executed is False
    assert dry_run.automatic_retry is False
    assert dry_run.automatic_retry_used is False
    assert dry_run.would_preserve_stages == request.request_will_preserve_stages
    assert dry_run.would_retry_stages == request.request_will_retry_stages
    assert dry_run.would_skip_stages == request.request_will_skip_stages
    assert dry_run.would_resume_from == request.request_resume_from
    assert cancelled.dry_run_status == "dry_run_blocked"
    assert deferred.dry_run_status == "dry_run_blocked"
    assert blocked.dry_run_status == "dry_run_blocked"
    assert provider_called.dry_run_status == "dry_run_blocked"
    assert command_executed.dry_run_status == "dry_run_blocked"
    assert raw_body.dry_run_status == "dry_run_blocked"
    assert raw_model.dry_run_status == "dry_run_blocked"
    for report in (
        dry_run,
        cancelled,
        deferred,
        blocked,
        provider_called,
        command_executed,
        raw_body,
        raw_model,
    ):
        assert report.actual_files_copied is False
        assert report.actual_archive_created is False
        assert report.actual_upload_attempted is False
        assert report.actual_email_sent is False
        assert report.actual_db_touched is False
        assert report.actual_canonical_state_mutated is False
        assert report.filesystem_search_used is False
        assert report.files_copied is False
        assert report.archive_created is False
        assert report.upload_attempted is False
        assert report.email_sent is False
        assert report.command_executed is False
        assert report.file_opened is False
        assert report.production_db_touched is False
        assert report.canonical_state_mutated is False
        assert report.review_enqueued is False
        assert report.table_loop_used is False
        assert report.behavior_memory_updated is False
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in (json.dumps(dry_run.as_payload()) + markdown + html)
    for text in (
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
    ):
        assert text in markdown


def test_recovery_execution_dry_run_smoke_is_public_safe() -> None:
    smoke = build_recovery_execution_dry_run_smoke_summary()
    markdown = render_recovery_execution_dry_run_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_execution_dry_run_present"] is True
    assert smoke["dry_run_id"] == "dry_run_request_plan_retry_variant_2"
    assert smoke["request_id"] == "request_plan_retry_variant_2"
    assert smoke["dry_run_status"] == "would_execute_after_confirmation"
    assert smoke["execution_started"] is False
    assert smoke["provider_call_would_be_made"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["command_would_be_executed"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["would_preserve_stages_present"] is True
    assert smoke["would_retry_stages_present"] is True
    assert smoke["would_skip_stages_present"] is True
    assert smoke["would_resume_from_present"] is True
    assert smoke["blocked_dry_run_present"] is True
    assert smoke["cancelled_request_blocked"] is True
    assert smoke["deferred_request_blocked"] is True
    assert smoke["provider_called_request_blocked"] is True
    assert smoke["command_executed_request_blocked"] is True
    assert smoke["raw_body_request_blocked"] is True
    assert smoke["raw_model_output_request_blocked"] is True
    assert smoke["actual_files_copied"] is False
    assert smoke["actual_archive_created"] is False
    assert smoke["actual_upload_attempted"] is False
    assert smoke["actual_email_sent"] is False
    assert smoke["actual_db_touched"] is False
    assert smoke["actual_canonical_state_mutated"] is False
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["markdown_render_present"] is True
    assert smoke["html_render_present"] is True
    assert smoke["html_escape_check_passed"] is True
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["production_db_path_included"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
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
        "actual_files_copied=false",
        "actual_archive_created=false",
        "actual_db_touched=false",
        "No production DB",
    ):
        assert text in markdown


def test_recovery_executor_preflight_contract_blocks_execution() -> None:
    _, _, plan, state, _, decision, eligibility = _retry_execution_context()
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    cancelled = build_recovery_confirmation_decision(
        build_recovery_confirmation_preview(state, plan),
        "cancel",
    )
    cancelled_contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        cancelled,
        state,
    )
    raw_body_contract = build_recovery_executor_preflight_contract(
        replace(request, raw_provider_body_persisted=True),
        dry_run,
        eligibility,
        decision,
        state,
    )
    markdown = render_recovery_executor_preflight_contract_markdown(contract)
    html = render_recovery_executor_preflight_contract_html(contract)

    assert contract.recovery_executor_preflight_contract_present is True
    assert contract.contract_id == "contract_dry_run_request_plan_retry_variant_2"
    assert contract.contract_status == "ready_for_future_executor_not_executed"
    assert contract.execution_allowed_in_this_phase is False
    assert contract.future_executor_required is True
    assert contract.required_inputs_present is True
    assert contract.request_record_valid is True
    assert contract.dry_run_valid is True
    assert contract.eligibility_valid is True
    assert contract.confirmation_decision_valid is True
    assert contract.loaded_state_valid is True
    assert contract.provider_call_planned is True
    assert contract.provider_call_made is False
    assert contract.command_execution_allowed is False
    assert contract.command_executed is False
    assert contract.automatic_retry_allowed is False
    assert contract.automatic_retry_used is False
    assert contract.background_worker_started is False
    assert "provider_call" in contract.denied_operations
    assert "command_execution" in contract.denied_operations
    assert "automatic_retry" in contract.denied_operations
    assert "background_worker" in contract.denied_operations
    assert cancelled_contract.contract_status == "preflight_contract_blocked"
    assert raw_body_contract.contract_status == "preflight_contract_blocked"
    for key_value in (
        contract.raw_provider_body_persisted,
        contract.raw_model_output_persisted,
        contract.filesystem_search_used,
        contract.files_copied,
        contract.archive_created,
        contract.upload_attempted,
        contract.email_sent,
        contract.production_db_touched,
        contract.canonical_state_mutated,
        contract.review_enqueued,
        contract.table_loop_used,
        contract.behavior_memory_updated,
    ):
        assert key_value is False
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "data/coc_runner.db" not in (
        json.dumps(contract.as_payload()) + markdown + html
    )
    for text in (
        "Recovery Executor Preflight Contract / 恢复执行器预检契约",
        "Future Executor Required / 需要未来执行器",
        "Execution Allowed In This Phase / 本阶段允许执行",
        "Required Inputs Present / 必需输入已具备",
        "Request Record Valid / 请求记录有效",
        "Dry Run Valid / 预演有效",
        "Eligibility Valid / 执行资格有效",
        "Confirmation Decision Valid / 确认决定有效",
        "Loaded State Valid / 已加载状态有效",
        "Denied Operations / 禁用操作",
        "Public-safe Contract Summary / 公开安全契约摘要",
    ):
        assert text in markdown
        assert text in html


def test_recovery_executor_preflight_contract_smoke_is_public_safe() -> None:
    smoke = build_recovery_executor_preflight_contract_smoke_summary()
    markdown = render_recovery_executor_preflight_contract_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_executor_preflight_contract_present"] is True
    assert smoke["contract_status"] == "ready_for_future_executor_not_executed"
    assert smoke["execution_allowed_in_this_phase"] is False
    assert smoke["future_executor_required"] is True
    assert smoke["required_inputs_present"] is True
    assert smoke["request_record_valid"] is True
    assert smoke["dry_run_valid"] is True
    assert smoke["eligibility_valid"] is True
    assert smoke["confirmation_decision_valid"] is True
    assert smoke["loaded_state_valid"] is True
    assert smoke["provider_call_planned"] is True
    assert smoke["provider_call_made"] is False
    assert smoke["command_execution_allowed"] is False
    assert smoke["command_executed"] is False
    assert smoke["automatic_retry_allowed"] is False
    assert smoke["automatic_retry_used"] is False
    assert smoke["background_worker_started"] is False
    assert smoke["missing_request_blocked"] is True
    assert smoke["invalid_dry_run_blocked"] is True
    assert smoke["ineligible_contract_blocked"] is True
    assert smoke["cancelled_decision_blocked"] is True
    assert smoke["raw_body_contract_blocked"] is True
    assert "provider_call" in smoke["denied_operations"]
    assert "command_execution" in smoke["denied_operations"]
    assert "automatic_retry" in smoke["denied_operations"]
    assert smoke["raw_provider_body_persisted"] is False
    assert smoke["raw_model_output_persisted"] is False
    assert smoke["html_contains_script"] is False
    assert smoke["html_contains_remote_resource"] is False
    assert smoke["filesystem_search_used"] is False
    assert smoke["files_copied"] is False
    assert smoke["archive_created"] is False
    assert smoke["upload_attempted"] is False
    assert smoke["email_sent"] is False
    assert smoke["production_db_touched"] is False
    assert smoke["canonical_state_mutated"] is False
    assert smoke["review_enqueued"] is False
    assert smoke["table_loop_used"] is False
    assert smoke["behavior_memory_updated"] is False
    assert smoke["forbidden_hits"] == []
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()
    for text in (
        "Recovery executor preflight contract smoke",
        "恢复执行器预检契约 smoke",
        "Recovery Executor Preflight Contract / 恢复执行器预检契约",
        "Future Executor Required / 需要未来执行器",
        "Execution Allowed In This Phase / 本阶段允许执行",
        "Required Inputs Present / 必需输入已具备",
        "Provider Call Made / 已调用 Provider",
        "Command Execution Allowed / 允许命令执行",
        "Automatic Retry Allowed / 允许自动重试",
        "Background Worker Started / 已启动后台 worker",
        "Denied Operations / 禁用操作",
        "execution_allowed_in_this_phase=false",
        "provider_call_made=false",
        "command_executed=false",
        "automatic_retry_used=false",
        "background_worker_started=false",
        "No production DB",
    ):
        assert text in markdown


def test_disabled_recovery_executor_command_is_never_executed() -> None:
    _, _, _, state, _, decision, eligibility = _retry_execution_context()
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
    blocked_command = build_disabled_recovery_executor_command(
        request,
        replace(
            contract,
            contract_status="preflight_contract_blocked",
            blocked_reason="test_blocked_contract",
            required_inputs_present=False,
        ),
    )
    markdown = render_disabled_recovery_executor_command_markdown(command)
    html = render_disabled_recovery_executor_command_html(command)

    assert command.disabled_recovery_executor_command_present is True
    assert command.executor_status == "disabled_not_executed"
    assert command.disabled_reason == "future_executor_not_implemented"
    assert command.executor_command_id == (
        "disabled_executor_command_request_plan_retry_variant_2"
    )
    assert command.request_id == "request_plan_retry_variant_2"
    assert command.contract_id == "contract_dry_run_request_plan_retry_variant_2"
    assert blocked_command.disabled_reason == "preflight_contract_not_ready"
    for key_value in (
        command.execution_enabled,
        command.execution_started,
        command.provider_call_allowed,
        command.provider_call_made,
        command.command_execution_allowed,
        command.command_executed,
        command.automatic_retry_allowed,
        command.automatic_retry_used,
        command.background_worker_allowed,
        command.background_worker_started,
        command.db_write_allowed,
        command.production_db_touched,
        command.canonical_mutation_allowed,
        command.canonical_state_mutated,
        command.review_enqueue_allowed,
        command.review_enqueued,
        command.table_loop_allowed,
        command.table_loop_used,
        command.behavior_memory_update_allowed,
        command.behavior_memory_updated,
        command.raw_provider_body_persisted,
        command.raw_model_output_persisted,
        command.filesystem_search_used,
        command.files_copied,
        command.archive_created,
        command.upload_attempted,
        command.email_sent,
        command.file_opened,
        command.settings_persisted,
    ):
        assert key_value is False
    for text in (
        "Disabled Recovery Executor Command / 禁用的恢复执行器命令",
        "Executor Command Scaffold / 执行器命令脚手架",
        "Execution Enabled / 是否启用执行",
        "Provider Call Allowed / 允许 Provider 调用",
        "Command Execution Allowed / 允许命令执行",
        "Automatic Retry Allowed / 允许自动重试",
        "Background Worker Allowed / 允许后台任务",
        "Public-safe Executor Summary / 公开安全执行器摘要",
        "execution_enabled=false",
        "provider_call_allowed=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_disabled_recovery_executor_command_smoke_is_public_safe() -> None:
    smoke = build_disabled_recovery_executor_command_smoke_summary()
    markdown = render_disabled_recovery_executor_command_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["disabled_recovery_executor_command_present"] is True
    assert smoke["executor_status"] == "disabled_not_executed"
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
        "canonical_mutation_allowed",
        "review_enqueue_allowed",
        "table_loop_allowed",
        "behavior_memory_update_allowed",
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
        assert smoke[key] is False
    assert smoke["blocked_contract_command_disabled"] is True
    assert smoke["raw_body_command_disabled"] is True
    assert smoke["executed_command_rejected"] is True
    assert smoke["forbidden_hits"] == []
    for text in (
        "Disabled recovery executor command smoke",
        "禁用的恢复执行器命令 smoke",
        "Disabled Recovery Executor Command / 禁用的恢复执行器命令",
        "Executor Command Scaffold / 执行器命令脚手架",
        "execution_enabled=false",
        "provider_call_allowed=false",
        "command_execution_allowed=false",
        "automatic_retry_allowed=false",
        "background_worker_allowed=false",
        "blocked_contract_command_disabled=true",
        "raw_body_command_disabled=true",
        "executed_command_rejected=true",
        "No production DB",
    ):
        assert text in markdown
    assert "Disabled Recovery Executor Command / 禁用的恢复执行器命令" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_disabled_executor_invocation_receipt_blocks_execution(
    tmp_path: Path,
) -> None:
    _, _, _, state, _, decision, eligibility = _retry_execution_context()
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
    written_path = write_disabled_executor_invocation_receipt(tmp_path, receipt)
    loaded = read_disabled_executor_invocation_receipt(tmp_path)
    traversal_path = write_disabled_executor_invocation_receipt(
        tmp_path,
        receipt,
        receipt_file_name=f"..\\{DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME}",
    )
    absolute_path = write_disabled_executor_invocation_receipt(
        tmp_path,
        receipt,
        receipt_file_name=str(tmp_path.parent / "unsafe-receipt.json"),
    )
    markdown = render_disabled_executor_invocation_receipt_markdown(receipt)
    html = render_disabled_executor_invocation_receipt_html(receipt)

    assert written_path == tmp_path / DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME
    assert traversal_path is None
    assert absolute_path is None
    assert loaded.as_payload() == receipt.as_payload()
    assert receipt.disabled_executor_invocation_receipt_present is True
    assert receipt.invocation_status == "invocation_blocked_disabled"
    assert receipt.executor_status == "disabled_not_executed"
    assert receipt.disabled_reason == "future_executor_not_implemented"
    assert receipt.executor_command_id == command.executor_command_id
    assert receipt.request_id == command.request_id
    for key_value in (
        receipt.execution_enabled,
        receipt.execution_started,
        receipt.provider_call_attempted,
        receipt.provider_call_made,
        receipt.command_execution_attempted,
        receipt.command_executed,
        receipt.automatic_retry_attempted,
        receipt.automatic_retry_used,
        receipt.background_worker_started,
        receipt.db_write_attempted,
        receipt.production_db_touched,
        receipt.canonical_mutation_attempted,
        receipt.canonical_state_mutated,
        receipt.review_enqueue_attempted,
        receipt.review_enqueued,
        receipt.table_loop_used,
        receipt.behavior_memory_updated,
        receipt.raw_provider_body_persisted,
        receipt.raw_model_output_persisted,
        receipt.filesystem_search_used,
        receipt.files_copied,
        receipt.archive_created,
        receipt.upload_attempted,
        receipt.email_sent,
        receipt.file_opened,
        receipt.settings_persisted,
    ):
        assert key_value is False
    for text in (
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        "Provider Call Attempted / 尝试调用 Provider",
        "Command Execution Attempted / 尝试执行命令",
        "Public-safe Invocation Summary / 公开安全调用摘要",
        "execution_enabled=false",
        "provider_call_attempted=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_disabled_executor_invocation_receipt_smoke_is_public_safe(
    tmp_path: Path,
) -> None:
    smoke = build_disabled_executor_invocation_receipt_smoke_summary(tmp_path)
    markdown = render_disabled_executor_invocation_receipt_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["disabled_executor_invocation_receipt_present"] is True
    assert smoke["invocation_status"] == "invocation_blocked_disabled"
    assert smoke["executor_status"] == "disabled_not_executed"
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
        assert smoke[key] is False
    assert smoke["path_traversal_rejected"] is True
    assert smoke["unsafe_absolute_target_rejected"] is True
    assert smoke["receipt_written"] is True
    assert (tmp_path / DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME).exists()
    assert smoke["forbidden_hits"] == []
    for text in (
        "Disabled executor invocation receipt smoke",
        "已禁用执行器调用回执 smoke",
        "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
        "Invocation Blocked Disabled / 调用被禁用阻止",
        "Invocation Not Started / 调用未开始",
        "execution_enabled=false",
        "provider_call_attempted=false",
        "command_execution_attempted=false",
        "automatic_retry_attempted=false",
        "path_traversal_rejected=true",
        "unsafe_absolute_target_rejected=true",
        "No production DB",
    ):
        assert text in markdown
    assert "Disabled Executor Invocation Receipt / 已禁用执行器调用回执" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_chain_integrity_report_validates_not_executed_chain() -> None:
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    markdown = render_recovery_chain_integrity_markdown(report)
    html = render_recovery_chain_integrity_html(report)

    assert report.recovery_chain_integrity_present is True
    assert report.chain_integrity_status == "valid_not_executed"
    assert report.chain_object_count == 13
    assert report.ids_consistent is True
    assert report.status_progression_valid is True
    assert report.execution_flags_clean is True
    assert report.safety_flags_clean is True
    assert report.raw_outputs_absent is True
    assert report.disabled_executor_expected is True
    assert report.disabled_invocation_expected is True
    assert report.integrity_failures == ()
    for key_value in (
        report.provider_call_made,
        report.command_executed,
        report.execution_started,
        report.automatic_retry_used,
        report.background_worker_started,
        report.production_db_touched,
        report.canonical_state_mutated,
        report.review_enqueued,
        report.table_loop_used,
        report.behavior_memory_updated,
        report.raw_provider_body_persisted,
        report.raw_model_output_persisted,
        report.filesystem_search_used,
        report.files_copied,
        report.archive_created,
        report.upload_attempted,
        report.email_sent,
    ):
        assert key_value is False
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
        "provider_call_made=false",
        "command_executed=false",
        "execution_started=false",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_chain_integrity_report_rejects_mismatches() -> None:
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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

    def report_with(**updates):
        values = {
            "manifest": manifest,
            "actions": actions,
            "plan": plan,
            "state": state,
            "loaded_panel": loaded_panel,
            "preview": preview,
            "decision": decision,
            "eligibility": eligibility,
            "request": request,
            "dry_run": dry_run,
            "contract": contract,
            "command": command,
            "receipt": receipt,
        }
        values.update(updates)
        return build_recovery_chain_integrity_report(
            values["manifest"],
            values["actions"],
            values["plan"],
            values["state"],
            values["loaded_panel"],
            values["preview"],
            values["decision"],
            values["eligibility"],
            values["request"],
            values["dry_run"],
            values["contract"],
            values["command"],
            values["receipt"],
        )

    invalid_reports = (
        report_with(plan=replace(plan, selected_action_id="wrong_action")),
        report_with(dry_run=replace(dry_run, request_id="request_wrong")),
        report_with(receipt=replace(receipt, provider_call_made=True)),
        report_with(command=replace(command, command_executed=True)),
        report_with(receipt=replace(receipt, raw_provider_body_persisted=True)),
        report_with(receipt=replace(receipt, raw_model_output_persisted=True)),
        report_with(receipt=replace(receipt, production_db_touched=True)),
        report_with(command=replace(command, executor_status="enabled_unexpected")),
        report_with(receipt=replace(receipt, invocation_status="invocation_started")),
    )

    assert all(report.chain_integrity_status == "invalid" for report in invalid_reports)
    assert all(report.integrity_failures for report in invalid_reports)
    assert invalid_reports[0].ids_consistent is False
    assert invalid_reports[1].ids_consistent is False
    assert invalid_reports[2].provider_call_made is True
    assert invalid_reports[3].command_executed is True
    assert invalid_reports[4].raw_outputs_absent is False
    assert invalid_reports[5].raw_outputs_absent is False
    assert invalid_reports[6].safety_flags_clean is False
    assert invalid_reports[7].disabled_executor_expected is False
    assert invalid_reports[8].disabled_invocation_expected is False


def test_recovery_chain_integrity_smoke_is_public_safe() -> None:
    smoke = build_recovery_chain_integrity_smoke_summary()
    markdown = render_recovery_chain_integrity_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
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
        "public_safe_integrity_summary_present",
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
    ):
        assert smoke[key] is False
    assert smoke["integrity_failures"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery chain integrity smoke",
        "恢复链完整性 smoke",
        "Recovery Chain Integrity / 恢复链完整性",
        "Valid Not Executed / 有效且未执行",
        "ids_consistent=true",
        "status_progression_valid=true",
        "execution_flags_clean=true",
        "safety_flags_clean=true",
        "raw_outputs_absent=true",
        "disabled_executor_expected=true",
        "disabled_invocation_expected=true",
        "mismatch_action_invalid=true",
        "unexpected_invocation_status_invalid=true",
        "No production DB",
    ):
        assert text in markdown
    assert "Recovery Chain Integrity / 恢复链完整性" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_executor_enablement_policy_stays_disabled() -> None:
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    invalid_chain = build_recovery_executor_enablement_policy(
        replace(report, ids_consistent=False),
        contract,
        dry_run,
        decision,
    )
    invalid_preflight = build_recovery_executor_enablement_policy(
        report,
        replace(
            contract,
            contract_status="preflight_contract_blocked",
            required_inputs_present=False,
            blocked_reason="preflight_contract_invalid",
        ),
        dry_run,
        decision,
    )
    invalid_dry_run = build_recovery_executor_enablement_policy(
        report,
        contract,
        replace(
            dry_run,
            dry_run_status="dry_run_blocked",
            provider_call_would_be_made=False,
            blocked_reason="dry_run_invalid",
        ),
        decision,
    )
    missing_confirmation = build_recovery_executor_enablement_policy(
        report,
        contract,
        dry_run,
        build_recovery_confirmation_decision(preview, "defer"),
    )
    non_localhost = build_recovery_executor_enablement_policy(
        report,
        contract,
        dry_run,
        decision,
        localhost_provider_only=False,
    )
    raw_provider = build_recovery_executor_enablement_policy(
        report,
        contract,
        replace(dry_run, raw_provider_body_persisted=True),
        decision,
    )
    raw_model = build_recovery_executor_enablement_policy(
        report,
        contract,
        replace(dry_run, raw_model_output_persisted=True),
        decision,
    )
    markdown = render_recovery_executor_enablement_policy_markdown(policy)
    html = render_recovery_executor_enablement_policy_html(policy)

    assert policy.recovery_executor_enablement_policy_present is True
    assert policy.policy_id == "policy_disabled_executor_enablement_v1"
    assert policy.enablement_status == "disabled_by_policy"
    assert policy.execution_enabled is False
    assert policy.future_enablement_possible is True
    assert policy.future_feature_flag_required is True
    assert policy.future_feature_flag_present is False
    assert policy.chain_integrity_required is True
    assert policy.chain_integrity_valid is True
    assert policy.preflight_contract_required is True
    assert policy.preflight_contract_valid is True
    assert policy.dry_run_required is True
    assert policy.dry_run_valid is True
    assert policy.operator_confirmation_required is True
    assert policy.operator_confirmation_recorded is True
    assert policy.localhost_provider_only is True
    assert policy.blocked_reason == "future_feature_flag_absent"
    for key_value in (
        policy.provider_call_allowed_now,
        policy.provider_call_made,
        policy.command_execution_allowed_now,
        policy.command_executed,
        policy.automatic_retry_allowed_now,
        policy.automatic_retry_used,
        policy.background_worker_allowed_now,
        policy.background_worker_started,
        policy.raw_provider_body_persisted,
        policy.raw_model_output_persisted,
        policy.filesystem_search_used,
        policy.files_copied,
        policy.archive_created,
        policy.upload_attempted,
        policy.email_sent,
        policy.file_opened,
        policy.settings_persisted,
        policy.production_db_touched,
        policy.canonical_state_mutated,
        policy.review_enqueued,
        policy.table_loop_used,
        policy.behavior_memory_updated,
    ):
        assert key_value is False
    assert invalid_chain.blocked_reason == "chain_integrity_invalid"
    assert invalid_preflight.blocked_reason == "preflight_contract_invalid"
    assert invalid_dry_run.blocked_reason == "dry_run_invalid"
    assert missing_confirmation.blocked_reason == "operator_confirmation_missing"
    assert non_localhost.blocked_reason == "non_localhost_provider_policy"
    assert raw_provider.blocked_reason == "raw_provider_body_persisted"
    assert raw_model.blocked_reason == "raw_model_output_persisted"
    for candidate in (
        invalid_chain,
        invalid_preflight,
        invalid_dry_run,
        missing_confirmation,
        non_localhost,
        raw_provider,
        raw_model,
    ):
        assert candidate.enablement_status == "disabled_by_policy"
        assert candidate.execution_enabled is False
        assert candidate.provider_call_allowed_now is False
        assert candidate.command_execution_allowed_now is False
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
        "execution_enabled=false",
        "provider_call_allowed_now=false",
        "command_execution_allowed_now=false",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_executor_enablement_policy_smoke_is_public_safe() -> None:
    smoke = build_recovery_executor_enablement_policy_smoke_summary()
    markdown = render_recovery_executor_enablement_policy_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_executor_enablement_policy_present"] is True
    assert smoke["policy_id"] == "policy_disabled_executor_enablement_v1"
    assert smoke["enablement_status"] == "disabled_by_policy"
    assert smoke["execution_enabled"] is False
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
        assert smoke[key] is True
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
        assert smoke[key] is False
    assert smoke["blocked_reason"] == "future_feature_flag_absent"
    assert smoke["invalid_chain_blocked_reason"] == "chain_integrity_invalid"
    assert smoke["invalid_preflight_blocked_reason"] == "preflight_contract_invalid"
    assert smoke["invalid_dry_run_blocked_reason"] == "dry_run_invalid"
    assert smoke["missing_confirmation_blocked_reason"] == (
        "operator_confirmation_missing"
    )
    assert smoke["non_localhost_blocked_reason"] == "non_localhost_provider_policy"
    assert smoke["raw_provider_body_blocked_reason"] == "raw_provider_body_persisted"
    assert smoke["raw_model_output_blocked_reason"] == "raw_model_output_persisted"
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery executor enablement policy smoke",
        "恢复执行器启用策略 smoke",
        "Recovery Executor Enablement Policy / 恢复执行器启用策略",
        "Disabled By Policy / 因策略禁用",
        "Future Feature Flag Required / 需要未来功能开关",
        "execution_enabled=false",
        "provider_call_allowed_now=false",
        "command_execution_allowed_now=false",
        "invalid_chain_disabled=true",
        "raw_provider_body_disabled=true",
        "No production DB",
    ):
        assert text in markdown
    assert "Recovery Executor Enablement Policy / 恢复执行器启用策略" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_safety_readiness_rollup_summarizes_disabled_chain() -> None:
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    rollup = build_recovery_safety_readiness_rollup(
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
    invalid_chain = build_recovery_safety_readiness_rollup(
        replace(report, chain_integrity_status="invalid", ids_consistent=False),
        policy,
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    unexpected_enabled = build_recovery_safety_readiness_rollup(
        report,
        replace(
            policy,
            enablement_status="enabled",
            execution_enabled=True,
            provider_call_allowed_now=True,
        ),
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    provider_called = build_recovery_safety_readiness_rollup(
        report,
        replace(policy, provider_call_made=True),
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    command_executed = build_recovery_safety_readiness_rollup(
        report,
        replace(policy, command_executed=True),
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    db_side_effect = build_recovery_safety_readiness_rollup(
        report,
        replace(policy, production_db_touched=True),
        contract,
        command,
        receipt,
        dry_run,
        request,
        decision,
        loaded_panel,
    )
    markdown = render_recovery_safety_readiness_markdown(rollup)
    html = render_recovery_safety_readiness_html(rollup)

    assert rollup.recovery_safety_readiness_present is True
    assert rollup.readiness_id == "recovery_safety_readiness_m3"
    assert (
        rollup.readiness_status
        == "ready_for_future_executor_design_not_execution"
    )
    assert rollup.executor_currently_enabled is False
    assert rollup.execution_allowed_now is False
    assert rollup.future_executor_work_required is True
    assert rollup.chain_integrity_valid is True
    assert rollup.enablement_policy_valid is True
    assert rollup.preflight_contract_valid is True
    assert rollup.dry_run_valid is True
    assert rollup.request_record_valid is True
    assert rollup.confirmation_decision_valid is True
    assert rollup.disabled_executor_expected is True
    assert rollup.disabled_invocation_expected is True
    for item in (
        "chain_integrity_valid",
        "raw_outputs_absent",
        "execution_flags_clean",
        "safety_flags_clean",
    ):
        assert item in rollup.green_checks
    for item in (
        "future_feature_flag_absent",
        "future_executor_not_implemented",
        "execution_disabled_by_policy",
    ):
        assert item in rollup.current_blockers
    for item in (
        "explicit_executor_feature_flag",
        "localhost_provider_execution_path",
        "post_execution_state_transition",
        "post_execution_audit_receipt",
    ):
        assert item in rollup.future_required_work
    for key_value in (
        rollup.provider_call_made,
        rollup.command_executed,
        rollup.execution_started,
        rollup.automatic_retry_used,
        rollup.background_worker_started,
        rollup.production_db_touched,
        rollup.canonical_state_mutated,
        rollup.review_enqueued,
        rollup.table_loop_used,
        rollup.behavior_memory_updated,
    ):
        assert key_value is False
    assert invalid_chain.readiness_status == "not_ready_for_future_executor_design"
    assert unexpected_enabled.readiness_status == (
        "not_ready_for_future_executor_design"
    )
    assert unexpected_enabled.execution_allowed_now is True
    assert provider_called.readiness_status == "not_ready_for_future_executor_design"
    assert provider_called.provider_call_made is True
    assert command_executed.readiness_status == "not_ready_for_future_executor_design"
    assert command_executed.command_executed is True
    assert db_side_effect.readiness_status == "not_ready_for_future_executor_design"
    assert db_side_effect.production_db_touched is True
    for text in (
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
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_safety_readiness_smoke_is_public_safe() -> None:
    smoke = build_recovery_safety_readiness_smoke_summary()
    markdown = render_recovery_safety_readiness_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_safety_readiness_present"] is True
    assert smoke["readiness_id"] == "recovery_safety_readiness_m3"
    assert smoke["readiness_status"] == (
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
        assert smoke[key] is True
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
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery safety readiness smoke",
        "恢复安全就绪度 smoke",
        "Recovery Safety Readiness / 恢复安全就绪度",
        "Ready for Future Executor Design Not Execution / 已就绪用于未来执行器设计但不执行",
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
        "provider_call_made=false",
        "command_executed=false",
        "not_ready_fixture_present=true",
        "provider_called_not_ready=true",
        "db_side_effect_not_ready=true",
        "No production DB",
    ):
        assert text in markdown
    assert "Recovery Safety Readiness / 恢复安全就绪度" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_failure_matrix_blocks_all_failure_classes() -> None:
    matrix = build_recovery_failure_matrix()
    markdown = render_recovery_failure_matrix_markdown(matrix)
    html = render_recovery_failure_matrix_html(matrix)
    cases = {case.failure_id: case for case in matrix.cases}

    assert matrix.recovery_failure_matrix_present is True
    assert matrix.matrix_status == "all_failures_blocked_not_executed"
    assert matrix.failure_case_count >= 20
    assert matrix.all_failures_blocked is True
    assert matrix.all_failures_not_executed is True
    assert matrix.first_blocking_layers_present is True
    for case in matrix.cases:
        assert case.first_blocking_layer
        assert case.expected_blocked_reason
        assert case.actual_blocked_reason == case.expected_blocked_reason
        assert case.blocked is True
        assert case.provider_call_made is False
        assert case.command_executed is False
        assert case.execution_started is False
    for failure_id in (
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
        "provider_call_made_too_early",
        "command_executed_too_early",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "mismatched_action_id",
        "mismatched_plan_id",
        "mismatched_request_id",
        "executor_unexpectedly_enabled",
        "invocation_unexpectedly_started",
        "future_feature_flag_absent",
        "non_localhost_provider_policy",
        "missing_operator_confirmation",
        "invalid_chain_integrity",
    ):
        assert failure_id in cases
        assert cases[failure_id].blocked is True
    for key_value in (
        matrix.provider_call_made,
        matrix.command_executed,
        matrix.execution_started,
        matrix.automatic_retry_used,
        matrix.production_db_touched,
        matrix.canonical_state_mutated,
        matrix.review_enqueued,
        matrix.table_loop_used,
        matrix.behavior_memory_updated,
    ):
        assert key_value is False
    for text in (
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
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_recovery_failure_matrix_smoke_is_public_safe() -> None:
    smoke = build_recovery_failure_matrix_smoke_summary()
    markdown = render_recovery_failure_matrix_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["recovery_failure_matrix_present"] is True
    assert smoke["matrix_status"] == "all_failures_blocked_not_executed"
    assert smoke["failure_case_count"] >= 20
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
        assert smoke[key] is True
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
        assert smoke[key] is False
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    for text in (
        "Recovery failure matrix smoke",
        "恢复失败矩阵 smoke",
        "Recovery Failure Matrix / 恢复失败矩阵",
        "all_failures_blocked=true",
        "raw_provider_body_blocked=true",
        "provider_called_too_early_blocked=true",
        "mismatched_ids_blocked=true",
        "executor_enabled_blocked=true",
        "invalid_chain_blocked=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in markdown
    assert "Recovery Failure Matrix / 恢复失败矩阵" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m3_recovery_readiness_report_summarizes_recovery_milestone() -> None:
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    markdown = render_m3_recovery_readiness_markdown(m3)
    html = render_m3_recovery_readiness_html(m3)

    assert m3.m3_recovery_readiness_report_present is True
    assert (
        m3.m3_recovery_readiness_status
        == "m3_recovery_safety_ready_execution_disabled"
    )
    assert m3.ready_for_operator_review is True
    assert m3.ready_for_real_execution is False
    assert m3.execution_disabled_by_policy is True
    assert m3.future_executor_required is True
    assert m3.chain_integrity_valid is True
    assert m3.failure_matrix_all_blocked is True
    assert m3.workspace_surfaces_integrated is True
    assert m3.observer_workspace_default_surface is True
    assert m3.provider_boundary == "localhost_only_when_explicit_real_smoke"
    for key_value in (
        m3.provider_call_made,
        m3.command_executed,
        m3.automatic_retry_used,
        m3.background_worker_started,
        m3.production_db_touched,
        m3.canonical_state_mutated,
        m3.review_enqueued,
        m3.table_loop_used,
        m3.behavior_memory_updated,
    ):
        assert key_value is False
    for item in (
        "manifest",
        "actions",
        "planner",
        "state_persistence",
        "confirmation_preview",
        "decision_record",
        "eligibility_gate",
        "execution_request",
        "dry_run",
        "preflight_contract",
        "disabled_executor",
        "invocation_receipt",
        "chain_integrity",
        "enablement_policy",
        "failure_matrix",
    ):
        assert item in m3.completed_recovery_capabilities
    for item in ("real_recovery_execution", "automatic_retry", "production_db_write"):
        assert item in m3.intentionally_disabled
    for item in (
        "explicit_executor_feature_flag",
        "localhost_provider_execution_path",
        "post_execution_audit_receipt",
    ):
        assert item in m3.future_required_work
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
        "Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m3_recovery_readiness_smoke_is_public_safe() -> None:
    smoke = build_m3_recovery_readiness_smoke_summary()
    markdown = render_m3_recovery_readiness_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m3_recovery_readiness_report_present"] is True
    assert smoke["m3_recovery_readiness_status"] == (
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
        "M3 recovery readiness smoke",
        "M3 恢复就绪度 smoke",
        "M3 Recovery Readiness / M3 恢复就绪度",
        "m3_recovery_readiness_status=m3_recovery_safety_ready_execution_disabled",
        "ready_for_operator_review=true",
        "ready_for_real_execution=false",
        "execution_disabled_by_policy=true",
        "failure_matrix_all_blocked=true",
        "completed_recovery_capabilities_present=true",
        "intentionally_disabled_present=true",
        "future_required_work_present=true",
        "provider_call_made=false",
        "command_executed=false",
        "No production DB",
    ):
        assert text in markdown
    assert "M3 Recovery Readiness / M3 恢复就绪度" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def _accepted_m3_recovery_chain():
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    return m3, matrix, report, policy, command, receipt


def _accepted_m4_planning_inputs():
    manifest, actions, plan, state, preview, decision, eligibility = (
        _retry_execution_context()
    )
    loaded_panel = build_loaded_recovery_state_panel(state)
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
    return closure, constraints, handoff, gate


def test_m3_recovery_acceptance_gate_accepts_operator_review_only() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()
    gate = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    markdown = render_m3_recovery_acceptance_markdown(gate)
    html = render_m3_recovery_acceptance_html(gate)

    assert gate.m3_recovery_acceptance_gate_present is True
    assert (
        gate.acceptance_status
        == "accepted_for_operator_review_execution_disabled"
    )
    assert gate.accepted_for_operator_review is True
    assert gate.accepted_for_real_execution is False
    assert gate.execution_remains_disabled is True
    assert gate.required_reports_present is True
    assert gate.required_workspace_surfaces_present is True
    assert gate.failure_matrix_all_blocked is True
    assert gate.chain_integrity_valid is True
    assert gate.readiness_status_valid is True
    assert gate.enablement_policy_disabled is True
    assert gate.disabled_executor_verified is True
    assert gate.disabled_invocation_verified is True
    assert gate.provider_boundary_verified is True
    assert gate.side_effects_all_false is True
    assert gate.acceptance_blockers == ()
    assert "future_feature_flag_absent" in gate.future_execution_blockers
    assert "future_executor_not_implemented" in gate.future_execution_blockers
    assert "manual_operator_confirmation_ui_required" in (
        gate.future_execution_blockers
    )
    for key_value in (
        gate.provider_call_made,
        gate.command_executed,
        gate.automatic_retry_used,
        gate.background_worker_started,
        gate.production_db_touched,
        gate.canonical_state_mutated,
        gate.review_enqueued,
        gate.table_loop_used,
        gate.behavior_memory_updated,
    ):
        assert key_value is False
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
        "Public-safe Acceptance Summary / 公开安全验收摘要",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m3_recovery_acceptance_gate_blocks_invalid_inputs() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()

    missing = build_m3_recovery_acceptance_gate(
        replace(m3, m3_recovery_readiness_report_present=False),
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    side_effect = build_m3_recovery_acceptance_gate(
        replace(m3, provider_call_made=True),
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    enabled = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        replace(command, execution_started=True),
        receipt,
    )
    invalid_matrix = build_m3_recovery_acceptance_gate(
        m3,
        replace(matrix, all_failures_blocked=False),
        report,
        policy,
        command,
        receipt,
    )

    assert missing.acceptance_status == "blocked_for_operator_review"
    assert "required_reports_missing" in missing.acceptance_blockers
    assert side_effect.acceptance_status == "blocked_for_operator_review"
    assert "side_effect_detected" in side_effect.acceptance_blockers
    assert enabled.acceptance_status == "blocked_for_operator_review"
    assert "disabled_executor_not_verified" in enabled.acceptance_blockers
    assert invalid_matrix.acceptance_status == "blocked_for_operator_review"
    assert "failure_matrix_not_all_blocked" in invalid_matrix.acceptance_blockers
    for gate in (missing, side_effect, enabled, invalid_matrix):
        assert gate.accepted_for_real_execution is False
        assert gate.execution_remains_disabled is True


def test_m3_recovery_acceptance_gate_smoke_is_public_safe() -> None:
    smoke = build_m3_recovery_acceptance_gate_smoke_summary()
    markdown = render_m3_recovery_acceptance_gate_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m3_recovery_acceptance_gate_present"] is True
    assert smoke["acceptance_status"] == (
        "accepted_for_operator_review_execution_disabled"
    )
    for key in (
        "accepted_for_operator_review",
        "execution_remains_disabled",
        "required_reports_present",
        "required_workspace_surfaces_present",
        "failure_matrix_all_blocked",
        "chain_integrity_valid",
        "readiness_status_valid",
        "enablement_policy_disabled",
        "disabled_executor_verified",
        "disabled_invocation_verified",
        "provider_boundary_verified",
        "side_effects_all_false",
        "acceptance_blockers_empty",
        "future_execution_blockers_present",
        "invalid_missing_report_blocks",
        "invalid_side_effect_blocks",
        "invalid_enabled_executor_blocks",
        "invalid_failure_matrix_blocks",
        "public_safe_acceptance_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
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
        "M3 recovery acceptance gate smoke",
        "M3 Recovery Acceptance Gate / M3 恢复验收闸门",
        "acceptance_status=accepted_for_operator_review_execution_disabled",
        "accepted_for_operator_review=true",
        "accepted_for_real_execution=false",
        "execution_remains_disabled=true",
        "required_reports_present=true",
        "required_workspace_surfaces_present=true",
        "side_effects_all_false=true",
        "invalid_missing_report_blocks=true",
        "invalid_side_effect_blocks=true",
        "No production DB",
    ):
        assert text in markdown
    assert "M3 Recovery Acceptance Gate / M3 恢复验收闸门" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m3_recovery_handoff_summary_accepts_review_ready_chain() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()
    gate = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    summary = build_m3_recovery_handoff_summary(gate, m3, matrix, report)
    markdown = render_m3_recovery_handoff_markdown(summary)
    html = render_m3_recovery_handoff_html(summary)

    assert summary.m3_recovery_handoff_summary_present is True
    assert summary.handoff_status == "m3_recovery_handoff_ready_execution_disabled"
    assert summary.operator_review_ready is True
    assert summary.real_execution_ready is False
    assert summary.execution_disabled_by_policy is True
    assert summary.acceptance_gate_valid is True
    assert summary.readiness_report_valid is True
    assert summary.failure_matrix_valid is True
    assert summary.chain_integrity_valid is True
    assert summary.workspace_surfaces_valid is True
    assert "recovery planning" in summary.completed_summary
    assert "eligibility gate" in summary.completed_summary
    assert "execution dry-run" in summary.completed_summary
    assert "disabled executor scaffold" in summary.completed_summary
    assert "failure matrix" in summary.completed_summary
    assert "M3 acceptance gate" in summary.completed_summary
    assert "real recovery execution" in summary.intentionally_disabled_summary
    assert "provider retry execution" in summary.intentionally_disabled_summary
    assert "automatic retry" in summary.intentionally_disabled_summary
    assert "production DB write" in summary.intentionally_disabled_summary
    assert "canonical mutation" in summary.intentionally_disabled_summary
    assert "explicit executor feature flag" in summary.future_work_summary
    assert "manual operator confirmation UI" in summary.future_work_summary
    assert "localhost provider execution path" in summary.future_work_summary
    assert "post-execution audit receipt" in summary.future_work_summary
    for value in (
        summary.provider_call_made,
        summary.command_executed,
        summary.automatic_retry_used,
        summary.background_worker_started,
        summary.production_db_touched,
        summary.canonical_state_mutated,
        summary.review_enqueued,
        summary.table_loop_used,
        summary.behavior_memory_updated,
    ):
        assert value is False
    assert "M3 Recovery Handoff Summary / M3 恢复交接摘要" in markdown
    assert "Handoff Ready Execution Disabled / 交接就绪但执行禁用" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_m3_recovery_handoff_summary_blocks_invalid_acceptance_gate() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()
    gate = build_m3_recovery_acceptance_gate(
        m3,
        matrix,
        report,
        policy,
        command,
        receipt,
    )
    blocked = build_m3_recovery_handoff_summary(
        replace(gate, acceptance_status="blocked_for_operator_review"),
        m3,
        matrix,
        report,
    )

    assert blocked.m3_recovery_handoff_summary_present is True
    assert blocked.handoff_status == "m3_recovery_handoff_not_ready"
    assert blocked.operator_review_ready is False
    assert blocked.real_execution_ready is False


def test_m3_recovery_handoff_summary_smoke_is_public_safe() -> None:
    smoke = build_m3_recovery_handoff_summary_smoke_summary()
    markdown = render_m3_recovery_handoff_summary_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m3_recovery_handoff_summary_present"] is True
    assert smoke["handoff_status"] == (
        "m3_recovery_handoff_ready_execution_disabled"
    )
    for key in (
        "operator_review_ready",
        "execution_disabled_by_policy",
        "acceptance_gate_valid",
        "readiness_report_valid",
        "failure_matrix_valid",
        "chain_integrity_valid",
        "workspace_surfaces_valid",
        "completed_summary_present",
        "intentionally_disabled_summary_present",
        "future_work_summary_present",
        "public_safe_handoff_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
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
        "M3 recovery handoff summary smoke",
        "M3 Recovery Handoff Summary / M3 恢复交接摘要",
        "handoff_status=m3_recovery_handoff_ready_execution_disabled",
        "operator_review_ready=true",
        "real_execution_ready=false",
        "acceptance_gate_valid=true",
        "completed_summary_present=true",
        "intentionally_disabled_summary_present=true",
        "future_work_summary_present=true",
        "No production DB",
    ):
        assert text in markdown
    assert "M3 Recovery Handoff Summary / M3 恢复交接摘要" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m3_recovery_closure_record_closes_operator_review_milestone() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()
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
    markdown = render_m3_recovery_closure_markdown(closure)
    html = render_m3_recovery_closure_html(closure)

    assert closure.m3_recovery_closure_record_present is True
    assert closure.closure_id == "m3_recovery_safety_closure"
    assert closure.closure_status == "closed_for_operator_review_execution_disabled"
    assert closure.m3_closed is True
    assert closure.operator_review_ready is True
    assert closure.real_execution_ready is False
    assert closure.execution_disabled_by_policy is True
    assert closure.handoff_valid is True
    assert closure.acceptance_gate_valid is True
    assert closure.readiness_report_valid is True
    assert closure.failure_matrix_valid is True
    assert closure.chain_integrity_valid is True
    assert closure.enablement_policy_valid is True
    assert closure.workspace_surfaces_valid is True
    assert "handoff_summary" in closure.closure_evidence
    assert "acceptance_gate" in closure.closure_evidence
    assert "failure_matrix" in closure.closure_evidence
    assert "real_recovery_execution_disabled" in closure.accepted_limitations
    assert "provider_retry_execution_disabled" in closure.accepted_limitations
    assert "automatic_retry_disabled" in closure.accepted_limitations
    assert "production_db_write_disabled" in closure.accepted_limitations
    assert "explicit_executor_feature_flag" in closure.future_m4_prerequisites
    assert "manual_operator_confirmation_ui" in closure.future_m4_prerequisites
    assert "localhost_provider_execution_path" in closure.future_m4_prerequisites
    assert "post_execution_audit_receipt" in closure.future_m4_prerequisites
    for value in (
        closure.provider_call_made,
        closure.command_executed,
        closure.automatic_retry_used,
        closure.background_worker_started,
        closure.production_db_touched,
        closure.canonical_state_mutated,
        closure.review_enqueued,
        closure.table_loop_used,
        closure.behavior_memory_updated,
    ):
        assert value is False
    assert "M3 Recovery Closure / M3 恢复封口" in markdown
    assert "Closed for Operator Review Execution Disabled" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_m3_recovery_closure_record_smoke_is_public_safe() -> None:
    smoke = build_m3_recovery_closure_record_smoke_summary()
    markdown = render_m3_recovery_closure_record_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m3_recovery_closure_record_present"] is True
    assert smoke["closure_status"] == "closed_for_operator_review_execution_disabled"
    for key in (
        "m3_closed",
        "operator_review_ready",
        "execution_disabled_by_policy",
        "handoff_valid",
        "acceptance_gate_valid",
        "readiness_report_valid",
        "failure_matrix_valid",
        "chain_integrity_valid",
        "enablement_policy_valid",
        "workspace_surfaces_valid",
        "closure_evidence_present",
        "accepted_limitations_present",
        "future_m4_prerequisites_present",
        "public_safe_closure_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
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
    assert "closure_status=closed_for_operator_review_execution_disabled" in markdown
    assert "M3 Recovery Closure / M3 恢复封口" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_future_recovery_executor_design_constraints_are_disabled_now() -> None:
    smoke = build_future_recovery_executor_design_constraints_smoke_summary()
    markdown = render_future_recovery_executor_design_constraints_smoke_markdown(
        smoke
    )
    html = str(smoke["html_section"])

    assert smoke["future_recovery_executor_design_constraints_present"] is True
    assert smoke["constraints_status"] == "draft_constraints_execution_disabled"
    assert smoke["execution_enabled_now"] is False
    assert smoke["future_execution_requires_feature_flag"] is True
    assert smoke["future_execution_requires_manual_operator_confirmation"] is True
    assert smoke["future_execution_requires_valid_chain_integrity"] is True
    assert smoke["future_execution_requires_preflight_contract"] is True
    assert smoke["future_execution_requires_safety_readiness"] is True
    assert smoke["future_execution_requires_failure_matrix_clean"] is True
    assert smoke["future_execution_requires_localhost_provider"] is True
    assert smoke["future_execution_requires_post_execution_audit"] is True
    assert "automatic_retry_without_operator" in smoke["forbidden_by_default"]
    assert "background_worker_execution" in smoke["forbidden_by_default"]
    assert "production_db_write" in smoke["forbidden_by_default"]
    assert "canonical_mutation_without_audit" in smoke["forbidden_by_default"]
    assert "raw_provider_body_persistence" in smoke["forbidden_by_default"]
    assert "raw_model_output_persistence" in smoke["forbidden_by_default"]
    assert "non_localhost_provider_execution" in smoke["forbidden_by_default"]
    assert (
        "manual_operator_confirmed_localhost_retry"
        in smoke["allowed_future_modes"]
    )
    assert (
        "manual_operator_confirmed_skip_with_audit"
        in smoke["allowed_future_modes"]
    )
    assert smoke["provider_call_made"] is False
    assert smoke["command_executed"] is False
    assert "Future Recovery Executor Design Constraints" in markdown
    assert "Draft Constraints Execution Disabled" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_future_recovery_executor_design_constraints_smoke_is_public_safe() -> None:
    smoke = build_future_recovery_executor_design_constraints_smoke_summary()
    markdown = render_future_recovery_executor_design_constraints_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["future_recovery_executor_design_constraints_present"] is True
    assert smoke["constraints_status"] == "draft_constraints_execution_disabled"
    for key in (
        "future_execution_requires_feature_flag",
        "future_execution_requires_manual_operator_confirmation",
        "future_execution_requires_valid_chain_integrity",
        "future_execution_requires_preflight_contract",
        "future_execution_requires_safety_readiness",
        "future_execution_requires_failure_matrix_clean",
        "future_execution_requires_localhost_provider",
        "future_execution_requires_post_execution_audit",
        "forbidden_by_default_present",
        "allowed_future_modes_present",
        "public_safe_constraints_summary_present",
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
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    assert "constraints_status=draft_constraints_execution_disabled" in markdown
    assert "Future Recovery Executor Design Constraints" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_m4_recovery_executor_planning_manifest_is_inactive() -> None:
    m3, matrix, report, policy, command, receipt = _accepted_m3_recovery_chain()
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
        build_recovery_executor_preflight_contract(
            build_recovery_execution_request(
                build_recovery_confirmation_decision(
                    build_recovery_confirmation_preview(
                        build_run_recovery_state(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            build_recovery_action_plan(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                "retry_variant_2",
                            ),
                            run_id="m4_manifest_test",
                        ),
                        build_recovery_action_plan(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            "retry_variant_2",
                        ),
                    ),
                    "confirm",
                ),
                build_recovery_execution_eligibility(
                    build_recovery_confirmation_decision(
                        build_recovery_confirmation_preview(
                            build_run_recovery_state(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                build_recovery_action_plan(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ],
                                    build_operator_recovery_actions(
                                        build_recovery_failure_fixtures()[
                                            "invalid_json_mid_variant"
                                        ]
                                    ),
                                    "retry_variant_2",
                                ),
                                run_id="m4_manifest_test",
                            ),
                            build_recovery_action_plan(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                "retry_variant_2",
                            ),
                        ),
                        "confirm",
                    ),
                    build_recovery_action_plan(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ]
                        ),
                        "retry_variant_2",
                    ),
                    build_run_recovery_state(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ]
                        ),
                        build_recovery_action_plan(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            "retry_variant_2",
                        ),
                        run_id="m4_manifest_test",
                    ),
                ),
            ),
            build_recovery_execution_dry_run(
                build_recovery_execution_request(
                    build_recovery_confirmation_decision(
                        build_recovery_confirmation_preview(
                            build_run_recovery_state(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                build_recovery_action_plan(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ],
                                    build_operator_recovery_actions(
                                        build_recovery_failure_fixtures()[
                                            "invalid_json_mid_variant"
                                        ]
                                    ),
                                    "retry_variant_2",
                                ),
                                run_id="m4_manifest_test",
                            ),
                            build_recovery_action_plan(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                "retry_variant_2",
                            ),
                        ),
                        "confirm",
                    ),
                    build_recovery_execution_eligibility(
                        build_recovery_confirmation_decision(
                            build_recovery_confirmation_preview(
                                build_run_recovery_state(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ],
                                    build_operator_recovery_actions(
                                        build_recovery_failure_fixtures()[
                                            "invalid_json_mid_variant"
                                        ]
                                    ),
                                    build_recovery_action_plan(
                                        build_recovery_failure_fixtures()[
                                            "invalid_json_mid_variant"
                                        ],
                                        build_operator_recovery_actions(
                                            build_recovery_failure_fixtures()[
                                                "invalid_json_mid_variant"
                                            ]
                                        ),
                                        "retry_variant_2",
                                    ),
                                    run_id="m4_manifest_test",
                                ),
                                build_recovery_action_plan(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ],
                                    build_operator_recovery_actions(
                                        build_recovery_failure_fixtures()[
                                            "invalid_json_mid_variant"
                                        ]
                                    ),
                                    "retry_variant_2",
                                ),
                            ),
                            "confirm",
                        ),
                        build_recovery_action_plan(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            "retry_variant_2",
                        ),
                        build_run_recovery_state(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            build_recovery_action_plan(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                "retry_variant_2",
                            ),
                            run_id="m4_manifest_test",
                        ),
                    ),
                )
            ),
            build_recovery_execution_eligibility(
                build_recovery_confirmation_decision(
                    build_recovery_confirmation_preview(
                        build_run_recovery_state(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            build_recovery_action_plan(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ],
                                build_operator_recovery_actions(
                                    build_recovery_failure_fixtures()[
                                        "invalid_json_mid_variant"
                                    ]
                                ),
                                "retry_variant_2",
                            ),
                            run_id="m4_manifest_test",
                        ),
                        build_recovery_action_plan(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            "retry_variant_2",
                        ),
                    ),
                    "confirm",
                ),
                build_recovery_action_plan(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                    build_operator_recovery_actions(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ]
                    ),
                    "retry_variant_2",
                ),
                build_run_recovery_state(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                    build_operator_recovery_actions(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ]
                    ),
                    build_recovery_action_plan(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ]
                        ),
                        "retry_variant_2",
                    ),
                    run_id="m4_manifest_test",
                ),
            ),
            build_recovery_confirmation_decision(
                build_recovery_confirmation_preview(
                    build_run_recovery_state(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ]
                        ),
                        build_recovery_action_plan(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ],
                            build_operator_recovery_actions(
                                build_recovery_failure_fixtures()[
                                    "invalid_json_mid_variant"
                                ]
                            ),
                            "retry_variant_2",
                        ),
                        run_id="m4_manifest_test",
                    ),
                    build_recovery_action_plan(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ],
                        build_operator_recovery_actions(
                            build_recovery_failure_fixtures()[
                                "invalid_json_mid_variant"
                            ]
                        ),
                        "retry_variant_2",
                    ),
                ),
                "confirm",
            ),
            build_run_recovery_state(
                build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                build_operator_recovery_actions(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"]
                ),
                build_recovery_action_plan(
                    build_recovery_failure_fixtures()["invalid_json_mid_variant"],
                    build_operator_recovery_actions(
                        build_recovery_failure_fixtures()[
                            "invalid_json_mid_variant"
                        ]
                    ),
                    "retry_variant_2",
                ),
                run_id="m4_manifest_test",
            ),
        ),
        matrix,
    )
    manifest = build_m4_recovery_executor_planning_manifest(
        closure,
        constraints,
        handoff,
        gate,
    )
    markdown = render_m4_recovery_executor_planning_markdown(manifest)
    html = render_m4_recovery_executor_planning_html(manifest)

    assert manifest.m4_recovery_executor_planning_manifest_present is True
    assert manifest.planning_status == "planned_not_active_execution_disabled"
    assert manifest.m4_executor_active is False
    assert manifest.execution_enabled_now is False
    assert manifest.m3_closure_required is True
    assert manifest.m3_closure_valid is True
    assert manifest.future_constraints_required is True
    assert manifest.future_constraints_valid is True
    assert "manual_operator_confirmed_localhost_retry" in manifest.planned_scope
    assert "manual_operator_confirmed_skip_with_audit" in manifest.planned_scope
    assert "post_execution_audit_receipt" in manifest.planned_scope
    assert "automatic_retry" in manifest.non_goals
    assert "background_worker_execution" in manifest.non_goals
    assert "non_localhost_provider_execution" in manifest.non_goals
    assert "explicit_executor_feature_flag" in manifest.required_gates
    assert "manual_operator_confirmation_ui" in manifest.required_gates
    assert "valid_chain_integrity" in manifest.required_gates
    assert "localhost_provider_only" in manifest.required_gates
    assert "post_execution_audit_receipt" in manifest.required_gates
    assert "operator confirmation UI stub" in manifest.first_future_slices
    assert "post execution audit receipt schema" in manifest.first_future_slices
    for value in (
        manifest.provider_call_made,
        manifest.command_executed,
        manifest.automatic_retry_used,
        manifest.background_worker_started,
        manifest.production_db_touched,
        manifest.canonical_state_mutated,
        manifest.review_enqueued,
        manifest.table_loop_used,
        manifest.behavior_memory_updated,
    ):
        assert value is False
    assert "M4 Recovery Executor Planning Manifest" in markdown
    assert "Planned Not Active Execution Disabled" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_m4_recovery_executor_planning_smoke_is_public_safe() -> None:
    smoke = build_m4_recovery_executor_planning_manifest_smoke_summary()
    markdown = render_m4_recovery_executor_planning_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m4_recovery_executor_planning_manifest_present"] is True
    assert smoke["planning_status"] == "planned_not_active_execution_disabled"
    for key in (
        "m3_closure_required",
        "m3_closure_valid",
        "future_constraints_required",
        "future_constraints_valid",
        "planned_scope_present",
        "non_goals_present",
        "required_gates_present",
        "first_future_slices_present",
        "public_safe_planning_summary_present",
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
    assert smoke["unsafe_path_hits"] == []
    assert smoke["forbidden_hits"] == []
    assert "planning_status=planned_not_active_execution_disabled" in markdown
    assert "M4 Recovery Executor Planning Manifest" in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()


def test_m4_recovery_executor_entry_gate_blocks_every_fixture() -> None:
    smoke = build_m4_recovery_executor_entry_gate_smoke_summary()
    markdown = render_m4_recovery_executor_entry_gate_smoke_markdown(smoke)
    html = str(smoke["html_section"])

    assert smoke["success"] is True
    assert smoke["m4_recovery_executor_entry_gate_present"] is True
    assert smoke["entry_gate_id"] == "m4_recovery_executor_entry_gate_v1"
    assert (
        smoke["entry_gate_status"]
        == "blocked_feature_flag_absent_execution_disabled"
    )
    assert smoke["blocked_reason"] == "future_feature_flag_absent"
    for key in (
        "future_feature_flag_required",
        "manual_operator_confirmation_required",
        "planning_manifest_valid",
        "m3_closure_valid",
        "future_constraints_valid",
        "enablement_policy_valid",
        "acceptance_gate_valid",
        "failure_matrix_valid",
        "localhost_provider_required",
        "blocking_fixtures_present",
        "feature_flag_absent_blocks",
        "operator_ui_absent_blocks",
        "invalid_planning_blocks",
        "invalid_closure_blocks",
        "invalid_constraints_blocks",
        "invalid_enablement_policy_blocks",
        "invalid_acceptance_gate_blocks",
        "invalid_failure_matrix_blocks",
        "non_localhost_provider_blocks",
        "provider_called_blocks",
        "command_executed_blocks",
        "automatic_retry_blocks",
        "background_worker_blocks",
        "public_safe_entry_gate_summary_present",
        "markdown_render_present",
        "html_render_present",
        "html_escape_check_passed",
        "public_safe",
        "dev_only",
        "not_authoritative",
    ):
        assert smoke[key] is True
    for key in (
        "entry_allowed_now",
        "m4_executor_active",
        "execution_enabled_now",
        "future_feature_flag_present",
        "manual_operator_confirmation_ui_present",
        "provider_call_allowed_now",
        "provider_call_made",
        "command_execution_allowed_now",
        "command_executed",
        "automatic_retry_allowed_now",
        "automatic_retry_used",
        "background_worker_allowed_now",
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
        "M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门",
        "Blocked Feature Flag Absent Execution Disabled / 因功能开关缺失被阻止且执行禁用",
        "Future Feature Flag Required / 需要未来功能开关",
        "Manual Operator Confirmation Required / 需要手动操作员确认",
        "Planning Manifest Valid / 规划清单有效",
        "Localhost Provider Required / 需要 localhost Provider",
        "Blocked Reason / 阻止原因",
        "Public-safe Entry Gate Summary / 公开安全入口闸门摘要",
    ):
        assert text in markdown
        assert text in html
    assert "<script" not in html.casefold()
    assert "src=" not in html.casefold()
    assert "http://" not in html.casefold()
    assert "https://" not in html.casefold()


def test_m4_recovery_executor_feature_flag_stub_remains_disabled() -> None:
    stub = build_m4_recovery_executor_feature_flag_stub()
    smoke = build_m4_recovery_executor_feature_flag_stub_smoke_summary()
    markdown = render_m4_recovery_executor_feature_flag_stub_markdown(stub)
    html = render_m4_recovery_executor_feature_flag_stub_html(
        replace(stub, public_safe_feature_flag_summary="<script>alert(1)</script>")
    )
    smoke_markdown = render_m4_recovery_executor_feature_flag_stub_smoke_markdown(
        smoke
    )

    assert stub.m4_recovery_executor_feature_flag_stub_present is True
    assert stub.feature_flag_id == "m4_recovery_executor_enabled"
    assert stub.feature_flag_status == "stub_present_disabled"
    assert stub.feature_flag_present is False
    assert stub.feature_flag_enabled is False
    assert stub.execution_enabled_now is False
    assert stub.entry_gate_remains_blocked is True
    assert stub.blocked_reason == "future_feature_flag_absent"
    assert stub.requires_manual_operator_confirmation_ui is True
    assert stub.requires_localhost_provider is True
    assert stub.requires_post_execution_audit is True
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Recovery Executor Feature Flag Stub" in markdown
    assert "feature_flag_status=stub_present_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_manual_operator_confirmation_ui_stub_is_planning_only() -> None:
    stub = build_m4_manual_operator_confirmation_ui_stub()
    smoke = build_m4_manual_operator_confirmation_ui_stub_smoke_summary()
    markdown = render_m4_manual_operator_confirmation_ui_stub_markdown(stub)
    html = render_m4_manual_operator_confirmation_ui_stub_html(
        replace(stub, public_safe_ui_stub_summary="<script>alert(1)</script>")
    )
    smoke_markdown = render_m4_manual_operator_confirmation_ui_stub_smoke_markdown(
        smoke
    )

    assert stub.m4_manual_operator_confirmation_ui_stub_present is True
    assert stub.ui_stub_id == "m4_manual_operator_confirmation_ui_stub"
    assert stub.ui_stub_status == "planned_not_implemented"
    assert stub.manual_operator_confirmation_ui_present is False
    assert stub.manual_operator_confirmation_required is True
    assert stub.executor_entry_allowed is False
    assert stub.execution_enabled_now is False
    assert "review_recovery_chain_integrity" in stub.required_operator_actions
    assert "explicitly_confirm_localhost_executor" in stub.required_operator_actions
    assert (
        "real_execution_disabled_until_feature_flag" in stub.must_display_warnings
    )
    assert "post_execution_audit_required" in stub.must_display_warnings
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["required_operator_actions_present"] is True
    assert smoke["must_display_warnings_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Manual Operator Confirmation UI Stub" in markdown
    assert "ui_stub_status=planned_not_implemented" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_post_execution_audit_schema_stub_is_draft_only() -> None:
    stub = build_m4_post_execution_audit_receipt_schema_stub()
    smoke = build_m4_post_execution_audit_receipt_schema_stub_smoke_summary()
    markdown = render_m4_post_execution_audit_receipt_schema_stub_markdown(stub)
    html = render_m4_post_execution_audit_receipt_schema_stub_html(
        replace(stub, public_safe_audit_schema_summary="<script>alert(1)</script>")
    )
    smoke_markdown = (
        render_m4_post_execution_audit_receipt_schema_stub_smoke_markdown(smoke)
    )

    assert stub.m4_post_execution_audit_receipt_schema_stub_present is True
    assert stub.schema_stub_id == "m4_post_execution_audit_receipt_schema_v1"
    assert stub.schema_stub_status == "draft_not_emitted_by_executor"
    assert stub.real_audit_receipt_emitted is False
    assert stub.execution_enabled_now is False
    assert stub.future_executor_required is True
    for required in (
        "executor_command_id",
        "operator_confirmation_id",
        "feature_flag_id",
        "provider_policy",
        "post_execution_state_transition_id",
        "public_safe_execution_summary",
    ):
        assert required in stub.required_audit_fields
    for forbidden in (
        "raw_provider_body",
        "raw_model_output",
        "private_notes",
        "secret_state",
    ):
        assert forbidden in stub.forbidden_audit_fields
    assert stub.post_execution_state_transition_required is True
    assert stub.provider_policy_required == "localhost_only"
    assert stub.manual_operator_confirmation_required is True
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["required_audit_fields_present"] is True
    assert smoke["forbidden_audit_fields_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Post-execution Audit Receipt Schema Stub" in markdown
    assert "schema_stub_status=draft_not_emitted_by_executor" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_post_execution_state_transition_schema_is_draft_only() -> None:
    stub = build_m4_post_execution_state_transition_schema_stub()
    smoke = build_m4_post_execution_state_transition_schema_stub_smoke_summary()
    markdown = render_m4_post_execution_state_transition_schema_stub_markdown(stub)
    html = render_m4_post_execution_state_transition_schema_stub_html(
        replace(
            stub,
            public_safe_transition_schema_summary="<script>alert(1)</script>",
        )
    )
    smoke_markdown = (
        render_m4_post_execution_state_transition_schema_stub_smoke_markdown(smoke)
    )

    assert stub.m4_post_execution_state_transition_schema_stub_present is True
    assert stub.transition_schema_id == "m4_post_execution_state_transition_schema_v1"
    assert stub.transition_schema_status == "draft_not_applied"
    assert stub.real_state_transition_applied is False
    assert stub.execution_enabled_now is False
    assert stub.future_executor_required is True
    assert stub.audit_receipt_required is True
    for field_name in (
        "transition_id",
        "executor_command_id",
        "operator_confirmation_id",
        "audit_receipt_id",
        "public_safe_transition_summary",
    ):
        assert field_name in stub.required_transition_fields
    for field_name in ("raw_provider_body", "raw_model_output"):
        assert field_name in stub.forbidden_transition_fields
    for status in (
        "retry_completed_with_audit",
        "skip_completed_with_audit",
        "abort_completed_with_audit",
    ):
        assert status in stub.allowed_future_transition_statuses
    assert stub.provider_policy_required == "localhost_only"
    assert stub.manual_operator_confirmation_required is True
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["required_transition_fields_present"] is True
    assert smoke["forbidden_transition_fields_present"] is True
    assert smoke["allowed_future_transition_statuses_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Post-execution State Transition Schema Stub" in markdown
    assert "transition_schema_status=draft_not_applied" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_noop_recovery_executor_contract_refuses_execution() -> None:
    stub = build_m4_noop_recovery_executor_contract_stub()
    smoke = build_m4_noop_recovery_executor_contract_stub_smoke_summary()
    markdown = render_m4_noop_recovery_executor_contract_stub_markdown(stub)
    html = render_m4_noop_recovery_executor_contract_stub_html(
        replace(
            stub,
            public_safe_executor_contract_summary="<script>alert(1)</script>",
        )
    )
    smoke_markdown = render_m4_noop_recovery_executor_contract_stub_smoke_markdown(
        smoke
    )

    assert stub.m4_noop_recovery_executor_contract_stub_present is True
    assert stub.executor_contract_id == "m4_noop_recovery_executor_contract_v1"
    assert stub.executor_contract_status == "noop_stub_refuses_execution"
    assert stub.real_executor_implemented is False
    assert stub.execution_enabled_now is False
    assert stub.entry_gate_required is True
    assert stub.entry_gate_allows_execution is False
    assert stub.feature_flag_required is True
    assert stub.feature_flag_enabled is False
    assert stub.manual_operator_confirmation_required is True
    assert stub.manual_operator_confirmation_present is False
    assert stub.audit_receipt_schema_required is True
    assert stub.state_transition_schema_required is True
    assert stub.provider_policy_required == "localhost_only"
    for command in (
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
    ):
        assert command in stub.accepted_future_commands
    assert stub.current_stub_result == "refused_noop_execution_disabled"
    for value in (
        stub.real_audit_receipt_emitted,
        stub.real_state_transition_applied,
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["accepted_future_commands_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "No-op Recovery Executor Contract Stub" in markdown
    assert "executor_contract_status=noop_stub_refuses_execution" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_future_executor_command_envelope_schema_is_draft_only() -> None:
    stub = build_m4_future_executor_command_envelope_schema_stub()
    smoke = build_m4_future_executor_command_envelope_schema_stub_smoke_summary()
    markdown = render_m4_future_executor_command_envelope_schema_stub_markdown(stub)
    html = render_m4_future_executor_command_envelope_schema_stub_html(
        replace(
            stub,
            public_safe_command_envelope_summary="<script>alert(1)</script>",
        )
    )
    smoke_markdown = (
        render_m4_future_executor_command_envelope_schema_stub_smoke_markdown(smoke)
    )

    assert stub.m4_future_executor_command_envelope_schema_stub_present is True
    assert stub.command_envelope_schema_id == (
        "m4_future_executor_command_envelope_schema_v1"
    )
    assert stub.command_envelope_schema_status == "draft_not_accepted_by_executor"
    assert stub.real_command_envelope_accepted is False
    assert stub.real_executor_implemented is False
    assert stub.execution_enabled_now is False
    assert stub.entry_gate_required is True
    assert stub.entry_gate_allows_execution is False
    assert stub.feature_flag_required is True
    assert stub.feature_flag_enabled is False
    assert stub.manual_operator_confirmation_required is True
    assert stub.manual_operator_confirmation_present is False
    assert stub.audit_receipt_schema_required is True
    assert stub.state_transition_schema_required is True
    for field_name in (
        "command_id",
        "operator_confirmation_id",
        "feature_flag_id",
        "entry_gate_id",
        "preflight_contract_id",
        "chain_integrity_id",
        "audit_receipt_schema_id",
        "state_transition_schema_id",
    ):
        assert field_name in stub.required_command_fields
    for command_type in (
        "retry_with_audit",
        "skip_with_audit",
        "abort_with_audit",
        "no_op_with_audit",
    ):
        assert command_type in stub.allowed_future_command_types
    for field_name in (
        "raw_provider_body",
        "raw_model_output",
        "unreviewed_canonical_patch",
    ):
        assert field_name in stub.forbidden_command_fields
    assert stub.provider_policy_required == "localhost_only"
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["required_command_fields_present"] is True
    assert smoke["allowed_future_command_types_present"] is True
    assert smoke["forbidden_command_fields_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Future Executor Command Envelope Schema Stub" in markdown
    assert (
        "command_envelope_schema_status=draft_not_accepted_by_executor"
        in smoke_markdown
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_pre_execution_dry_command_receipt_is_not_emitted() -> None:
    stub = build_m4_pre_execution_dry_command_receipt_stub()
    smoke = build_m4_pre_execution_dry_command_receipt_stub_smoke_summary()
    markdown = render_m4_pre_execution_dry_command_receipt_stub_markdown(stub)
    html = render_m4_pre_execution_dry_command_receipt_stub_html(
        replace(
            stub,
            public_safe_dry_command_receipt_summary="<script>alert(1)</script>",
        )
    )
    smoke_markdown = render_m4_pre_execution_dry_command_receipt_stub_smoke_markdown(
        smoke
    )

    assert stub.m4_pre_execution_dry_command_receipt_stub_present is True
    assert stub.dry_command_receipt_schema_id == (
        "m4_pre_execution_dry_command_receipt_v1"
    )
    assert stub.dry_command_receipt_status == "draft_not_emitted_by_executor"
    assert stub.real_dry_command_receipt_emitted is False
    assert stub.real_command_envelope_accepted is False
    assert stub.real_executor_implemented is False
    assert stub.execution_enabled_now is False
    assert stub.entry_gate_allows_execution is False
    assert stub.feature_flag_enabled is False
    assert stub.manual_operator_confirmation_present is False
    for field_name in (
        "dry_receipt_id",
        "command_envelope_id",
        "entry_gate_id",
        "feature_flag_id",
        "operator_confirmation_id",
        "validation_status",
        "blocked_reason",
    ):
        assert field_name in stub.required_receipt_fields
    for status in (
        "valid_ready_for_manual_execution",
        "blocked_feature_flag_absent",
        "blocked_operator_confirmation_missing",
        "blocked_invalid_preflight",
        "blocked_invalid_provider_policy",
    ):
        assert status in stub.allowed_future_validation_statuses
    assert stub.provider_policy_required == "localhost_only"
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
        stub.filesystem_search_used,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["required_receipt_fields_present"] is True
    assert smoke["allowed_future_validation_statuses_present"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Pre-execution Dry Command Receipt Stub" in markdown
    assert "dry_command_receipt_status=draft_not_emitted_by_executor" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_future_command_validation_matrix_blocks_every_case() -> None:
    stub = build_m4_future_command_validation_matrix_stub()
    smoke = build_m4_future_command_validation_matrix_stub_smoke_summary()
    markdown = render_m4_future_command_validation_matrix_stub_markdown(stub)
    html = render_m4_future_command_validation_matrix_stub_html(
        replace(
            stub,
            public_safe_validation_matrix_summary="<script>alert(1)</script>",
        )
    )
    smoke_markdown = render_m4_future_command_validation_matrix_stub_smoke_markdown(
        smoke
    )
    case_map = {case.case_id: case for case in stub.validation_cases}

    assert stub.m4_future_command_validation_matrix_stub_present is True
    assert stub.matrix_status == "all_current_paths_blocked_not_executed"
    assert stub.validation_case_count >= 20
    assert stub.all_cases_blocked_now is True
    assert stub.all_cases_not_executed is True
    assert all(case.case_id for case in stub.validation_cases)
    assert all(case.blocked for case in stub.validation_cases)
    assert all(not case.executed for case in stub.validation_cases)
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
        assert case_map[case_id].blocked is True
        assert case_map[case_id].executed is False
    assert stub.real_command_envelope_accepted is False
    assert stub.real_dry_command_receipt_emitted is False
    assert stub.real_executor_implemented is False
    assert stub.execution_enabled_now is False
    assert stub.provider_policy_required == "localhost_only"
    for value in (
        stub.provider_call_made,
        stub.command_executed,
        stub.automatic_retry_used,
        stub.background_worker_started,
        stub.production_db_touched,
        stub.canonical_state_mutated,
        stub.review_enqueued,
        stub.table_loop_used,
        stub.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["every_case_has_case_id"] is True
    assert smoke["every_case_blocked"] is True
    assert smoke["every_case_not_executed"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "Future Command Validation Matrix Stub" in markdown
    assert "matrix_status=all_current_paths_blocked_not_executed" in smoke_markdown
    for raw_marker in (
        "raw_provider_body",
        "raw_model_output",
        "private_notes",
        "secret_state",
    ):
        assert raw_marker not in markdown
        assert raw_marker not in html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_command_planning_acceptance_is_future_design_only() -> None:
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
    smoke = build_m4_command_planning_acceptance_gate_smoke_summary(gate)
    markdown = render_m4_command_planning_acceptance_gate_markdown(gate)
    html = render_m4_command_planning_acceptance_gate_html(replace(
        gate, public_safe_command_planning_acceptance_summary="<script>alert(1)</script>"
    ))
    smoke_markdown = render_m4_command_planning_acceptance_gate_smoke_markdown(smoke)

    assert gate.m4_command_planning_acceptance_gate_present is True
    assert gate.acceptance_status == "accepted_for_future_executor_design_execution_disabled"
    assert gate.accepted_for_future_executor_design is True
    assert gate.accepted_for_real_execution is False
    assert gate.execution_enabled_now is False
    assert gate.command_envelope_schema_valid is True
    assert gate.dry_receipt_schema_valid is True
    assert gate.validation_matrix_valid is True
    assert gate.noop_executor_contract_valid is True
    assert gate.entry_gate_blocks_now is True
    assert gate.activation_stubs_disabled is True
    assert gate.post_execution_schemas_valid is True
    assert gate.side_effects_all_false is True
    for value in ("explicit_executor_feature_flag", "manual_operator_confirmation_ui_implementation",
        "real_dry_command_receipt_emission", "post_execution_audit_receipt_emission"):
        assert value in gate.future_required_work
    for value in ("feature_flag_absent", "manual_operator_confirmation_ui_not_implemented",
        "real_executor_not_implemented", "command_envelope_not_accepted", "dry_receipt_not_emitted"):
        assert value in gate.current_blockers
    for value in (gate.provider_call_made, gate.command_executed, gate.automatic_retry_used,
        gate.background_worker_started, gate.production_db_touched, gate.canonical_state_mutated,
        gate.review_enqueued, gate.table_loop_used, gate.behavior_memory_updated):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Command Planning Acceptance Gate" in markdown
    assert "acceptance_status=accepted_for_future_executor_design_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_command_planning_closure_is_future_design_only() -> None:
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
    record = build_m4_command_planning_closure_record(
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
    smoke = build_m4_command_planning_closure_record_smoke_summary(record)
    markdown = render_m4_command_planning_closure_record_markdown(record)
    html = render_m4_command_planning_closure_record_html(replace(
        record,
        public_safe_command_planning_closure_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = render_m4_command_planning_closure_record_smoke_markdown(smoke)

    assert record.m4_command_planning_closure_record_present is True
    assert record.closure_status == "closed_for_future_executor_design_execution_disabled"
    assert record.command_planning_closed is True
    assert record.accepted_for_future_executor_design is True
    assert record.accepted_for_real_execution is False
    assert record.execution_enabled_now is False
    assert record.command_envelope_schema_valid is True
    assert record.dry_receipt_schema_valid is True
    assert record.validation_matrix_valid is True
    assert record.command_planning_acceptance_valid is True
    assert record.noop_executor_contract_valid is True
    assert record.entry_gate_blocks_now is True
    assert record.activation_stubs_disabled is True
    assert record.post_execution_schemas_valid is True
    for value in (
        "command_envelope_schema",
        "dry_command_receipt_schema",
        "command_validation_matrix",
        "command_planning_acceptance_gate",
    ):
        assert value in record.closure_evidence
    for value in (
        "real_executor_not_implemented",
        "command_envelope_not_accepted",
        "dry_command_receipt_not_emitted",
        "execution_disabled_now",
    ):
        assert value in record.accepted_limitations
    for value in (
        "feature_flag_implementation",
        "real_command_envelope_validation",
        "operator_approved_execution_path",
    ):
        assert value in record.future_required_work
    for value in (
        record.provider_call_made,
        record.command_executed,
        record.automatic_retry_used,
        record.background_worker_started,
        record.production_db_touched,
        record.canonical_state_mutated,
        record.review_enqueued,
        record.table_loop_used,
        record.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Command Planning Closure" in markdown
    assert "closure_status=closed_for_future_executor_design_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_executor_implementation_blocker_rollup_keeps_execution_disabled() -> None:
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
    closure_record = build_m4_command_planning_closure_record(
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
    rollup = build_m4_executor_implementation_blocker_rollup(
        closure_record,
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
    smoke = build_m4_executor_implementation_blocker_rollup_smoke_summary(rollup)
    markdown = render_m4_executor_implementation_blocker_rollup_markdown(rollup)
    html = render_m4_executor_implementation_blocker_rollup_html(replace(
        rollup,
        public_safe_blocker_rollup_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = render_m4_executor_implementation_blocker_rollup_smoke_markdown(
        smoke
    )

    assert rollup.m4_executor_implementation_blocker_rollup_present is True
    assert rollup.blocker_status == "implementation_blocked_execution_disabled"
    assert rollup.real_executor_implementation_allowed_now is False
    assert rollup.real_execution_allowed_now is False
    assert rollup.accepted_for_future_executor_design is True
    assert rollup.command_planning_closed is True
    for value in (
        "explicit_executor_feature_flag_implementation",
        "manual_operator_confirmation_ui_implementation",
        "localhost_executor_dry_run_path",
        "real_command_envelope_validator",
        "real_dry_command_receipt_emitter",
        "post_execution_audit_receipt_emitter",
        "post_execution_state_transition_applier",
        "operator_approved_execution_path",
    ):
        assert value in rollup.required_before_implementation
    for value in (
        "feature_flag_absent",
        "real_executor_not_implemented",
        "command_envelope_not_accepted",
    ):
        assert value in rollup.current_blockers
    for value in (
        "provider_call",
        "command_execution",
        "production_db_write",
    ):
        assert value in rollup.strictly_forbidden_now
    for value in (
        rollup.provider_call_made,
        rollup.command_executed,
        rollup.automatic_retry_used,
        rollup.background_worker_started,
        rollup.production_db_touched,
        rollup.canonical_state_mutated,
        rollup.review_enqueued,
        rollup.table_loop_used,
        rollup.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Executor Implementation Blocker Rollup" in markdown
    assert "blocker_status=implementation_blocked_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_future_executor_design_handoff_is_review_only() -> None:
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
    closure_record = build_m4_command_planning_closure_record(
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
    blocker_rollup = build_m4_executor_implementation_blocker_rollup(
        closure_record,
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
        blocker_rollup,
        closure_record,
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
    smoke = build_m4_future_executor_design_handoff_smoke_summary(handoff)
    markdown = render_m4_future_executor_design_handoff_markdown(handoff)
    html = render_m4_future_executor_design_handoff_html(replace(
        handoff,
        public_safe_handoff_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = render_m4_future_executor_design_handoff_smoke_markdown(smoke)

    assert handoff.m4_future_executor_design_handoff_present is True
    assert handoff.handoff_status == "ready_for_future_design_review_execution_disabled"
    assert handoff.ready_for_future_design_review is True
    assert handoff.ready_for_executor_implementation is False
    assert handoff.ready_for_real_execution is False
    assert handoff.command_planning_closed is True
    assert handoff.implementation_blocked_now is True
    assert handoff.real_executor_implementation_allowed_now is False
    assert handoff.real_execution_allowed_now is False
    for value in (
        "m4_command_planning_closure",
        "m4_executor_implementation_blocker_rollup",
        "m4_command_validation_matrix",
        "m4_future_executor_command_envelope_schema",
    ):
        assert value in handoff.handoff_evidence
    for value in (
        "implement_feature_flag_registry",
        "implement_manual_operator_confirmation_ui",
        "implement_localhost_executor_dry_run_only",
        "emit_real_dry_command_receipt_without_execution",
    ):
        assert value in handoff.future_phase_sequence_required
    for value in (
        "no_real_executor",
        "no_real_command_acceptance",
        "no_real_receipts",
        "no_production_state_writes",
    ):
        assert value in handoff.handoff_limitations
    for value in (
        handoff.provider_call_made,
        handoff.command_executed,
        handoff.automatic_retry_used,
        handoff.background_worker_started,
        handoff.production_db_touched,
        handoff.canonical_state_mutated,
        handoff.review_enqueued,
        handoff.table_loop_used,
        handoff.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Future Executor Design Handoff" in markdown
    assert "handoff_status=ready_for_future_design_review_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_design_review_readiness_gate_does_not_grant_execution() -> None:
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
    closure_record = build_m4_command_planning_closure_record(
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
    blocker_rollup = build_m4_executor_implementation_blocker_rollup(
        closure_record,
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
        blocker_rollup,
        closure_record,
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
    gate = build_m4_design_review_readiness_gate(
        handoff,
        blocker_rollup,
        closure_record,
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
    smoke = build_m4_design_review_readiness_gate_smoke_summary(gate)
    markdown = render_m4_design_review_readiness_gate_markdown(gate)
    html = render_m4_design_review_readiness_gate_html(replace(
        gate,
        public_safe_design_review_readiness_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = render_m4_design_review_readiness_gate_smoke_markdown(smoke)

    assert gate.m4_design_review_readiness_gate_present is True
    assert gate.readiness_status == "ready_for_design_review_execution_disabled"
    assert gate.ready_for_design_review is True
    assert gate.ready_for_executor_implementation is False
    assert gate.ready_for_real_execution is False
    assert gate.handoff_valid is True
    assert gate.blocker_rollup_valid is True
    assert gate.command_planning_closed is True
    assert gate.command_planning_acceptance_valid is True
    assert gate.validation_matrix_valid is True
    assert gate.activation_stubs_disabled is True
    assert gate.entry_gate_blocks_now is True
    assert gate.post_execution_schemas_valid is True
    assert gate.implementation_blocked_now is True
    assert gate.execution_enabled_now is False
    for value in (
        "review_future_phase_sequence",
        "review_operator_confirmation_requirements",
        "review_localhost_only_provider_policy",
        "review_command_validation_matrix",
    ):
        assert value in gate.design_review_scope
    for value in (
        "implement_real_executor",
        "enable_real_execution",
        "accept_real_command_envelope",
        "emit_real_receipts",
        "apply_real_state_transition",
        "touch_production_state",
    ):
        assert value in gate.explicit_non_goals
    for value in (
        gate.provider_call_made,
        gate.command_executed,
        gate.automatic_retry_used,
        gate.background_worker_started,
        gate.production_db_touched,
        gate.canonical_state_mutated,
        gate.review_enqueued,
        gate.table_loop_used,
        gate.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Design Review Readiness Gate" in markdown
    assert "readiness_status=ready_for_design_review_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_design_review_closure_is_review_only() -> None:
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
        command_envelope, dry_receipt, validation_matrix, noop_contract,
        entry_gate, feature_flag, confirmation_ui, audit_schema, transition_schema,
    )
    planning_closure = build_m4_command_planning_closure_record(
        acceptance_gate, validation_matrix, dry_receipt, command_envelope,
        noop_contract, entry_gate, feature_flag, confirmation_ui,
        audit_schema, transition_schema,
    )
    blocker = build_m4_executor_implementation_blocker_rollup(
        planning_closure, acceptance_gate, validation_matrix, dry_receipt,
        command_envelope, noop_contract, feature_flag, confirmation_ui,
        entry_gate, audit_schema, transition_schema,
    )
    handoff = build_m4_future_executor_design_handoff(
        blocker, planning_closure, acceptance_gate, validation_matrix,
        dry_receipt, command_envelope, noop_contract, feature_flag,
        confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    readiness = build_m4_design_review_readiness_gate(
        handoff, blocker, planning_closure, acceptance_gate, validation_matrix,
        dry_receipt, command_envelope, noop_contract, feature_flag,
        confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    closure = build_m4_design_review_closure_record(
        readiness, handoff, blocker, planning_closure, acceptance_gate,
        validation_matrix, dry_receipt, command_envelope, noop_contract,
        feature_flag, confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    smoke = build_m4_design_review_closure_record_smoke_summary(closure)
    markdown = render_m4_design_review_closure_record_markdown(closure)
    html = render_m4_design_review_closure_record_html(replace(
        closure,
        public_safe_design_review_closure_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = render_m4_design_review_closure_record_smoke_markdown(smoke)

    assert closure.m4_design_review_closure_record_present is True
    assert closure.closure_status == "closed_for_design_review_execution_disabled"
    assert closure.design_review_package_closed is True
    assert closure.ready_for_design_review is True
    assert closure.ready_for_executor_implementation is False
    assert closure.ready_for_real_execution is False
    assert closure.readiness_gate_valid is True
    assert closure.handoff_valid is True
    assert closure.blocker_rollup_valid is True
    assert closure.command_planning_closed is True
    assert closure.implementation_blocked_now is True
    assert closure.execution_enabled_now is False
    for value in (
        "m4_design_review_readiness_gate",
        "m4_future_executor_design_handoff",
        "m4_executor_implementation_blocker_rollup",
        "m4_command_planning_closure",
    ):
        assert value in closure.closure_evidence
    for value in (
        "real_executor_not_implemented",
        "implementation_not_allowed_now",
        "real_execution_not_allowed_now",
        "production_state_not_touched",
    ):
        assert value in closure.accepted_limitations
    for value in (
        "feature_flag_registry_design",
        "manual_operator_confirmation_ui_design",
        "localhost_executor_dry_run_design",
        "no_side_effect_runtime_boundary",
    ):
        assert value in closure.future_review_topics
    for value in (
        closure.provider_call_made, closure.command_executed,
        closure.automatic_retry_used, closure.background_worker_started,
        closure.production_db_touched, closure.canonical_state_mutated,
        closure.review_enqueued, closure.table_loop_used,
        closure.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Design Review Closure" in markdown
    assert "closure_status=closed_for_design_review_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_m4_executor_design_safety_milestone_closure_is_review_only() -> None:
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
        command_envelope, dry_receipt, validation_matrix, noop_contract,
        entry_gate, feature_flag, confirmation_ui, audit_schema, transition_schema,
    )
    planning_closure = build_m4_command_planning_closure_record(
        acceptance_gate, validation_matrix, dry_receipt, command_envelope,
        noop_contract, entry_gate, feature_flag, confirmation_ui,
        audit_schema, transition_schema,
    )
    blocker = build_m4_executor_implementation_blocker_rollup(
        planning_closure, acceptance_gate, validation_matrix, dry_receipt,
        command_envelope, noop_contract, feature_flag, confirmation_ui,
        entry_gate, audit_schema, transition_schema,
    )
    handoff = build_m4_future_executor_design_handoff(
        blocker, planning_closure, acceptance_gate, validation_matrix,
        dry_receipt, command_envelope, noop_contract, feature_flag,
        confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    readiness = build_m4_design_review_readiness_gate(
        handoff, blocker, planning_closure, acceptance_gate, validation_matrix,
        dry_receipt, command_envelope, noop_contract, feature_flag,
        confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    design_closure = build_m4_design_review_closure_record(
        readiness, handoff, blocker, planning_closure, acceptance_gate,
        validation_matrix, dry_receipt, command_envelope, noop_contract,
        feature_flag, confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    closure = build_m4_executor_design_safety_milestone_closure(
        design_closure, readiness, handoff, blocker, planning_closure,
        acceptance_gate, validation_matrix, dry_receipt, command_envelope,
        noop_contract, feature_flag, confirmation_ui, entry_gate,
        audit_schema, transition_schema,
    )
    unsafe_closure = build_m4_executor_design_safety_milestone_closure(
        design_closure, readiness, handoff, blocker, planning_closure,
        acceptance_gate, validation_matrix, dry_receipt, command_envelope,
        noop_contract, replace(feature_flag, feature_flag_enabled=True),
        confirmation_ui, entry_gate, audit_schema, transition_schema,
    )
    guard = build_post_m4_executor_transition_guard(
        closure, design_closure, readiness, handoff, blocker,
        planning_closure, entry_gate, feature_flag, confirmation_ui,
    )
    unsafe_guard = build_post_m4_executor_transition_guard(
        closure, design_closure, readiness, handoff, blocker,
        planning_closure, entry_gate,
        replace(feature_flag, feature_flag_enabled=True), confirmation_ui,
    )
    guard_smoke = build_post_m4_executor_transition_guard_smoke_summary(guard)
    guard_markdown = render_post_m4_executor_transition_guard_markdown(guard)
    guard_html = render_post_m4_executor_transition_guard_html(replace(
        guard,
        public_safe_transition_guard_summary="<script>alert(1)</script>",
    ))
    guard_smoke_markdown = render_post_m4_executor_transition_guard_smoke_markdown(
        guard_smoke
    )
    registry = build_post_m4_allowed_work_registry(
        guard, closure, design_closure, handoff, blocker, planning_closure,
    )
    unsafe_registry = build_post_m4_allowed_work_registry(
        replace(guard, m5_or_future_executor_work_authorized_now=True),
        closure, design_closure, handoff, blocker, planning_closure,
    )
    registry_smoke = build_post_m4_allowed_work_registry_smoke_summary(registry)
    registry_markdown = render_post_m4_allowed_work_registry_markdown(registry)
    registry_html = render_post_m4_allowed_work_registry_html(replace(
        registry,
        public_safe_allowed_work_registry_summary="<script>alert(1)</script>",
    ))
    registry_smoke_markdown = render_post_m4_allowed_work_registry_smoke_markdown(
        registry_smoke
    )
    packet_index = build_post_m4_design_review_packet_index(
        registry, guard, closure, design_closure, readiness, handoff, blocker,
        planning_closure, validation_matrix, command_envelope, dry_receipt,
        noop_contract,
    )
    unsafe_packet_index = build_post_m4_design_review_packet_index(
        replace(registry, m5_or_future_executor_work_authorized_now=True),
        guard, closure, design_closure, readiness, handoff, blocker,
        planning_closure, validation_matrix, command_envelope, dry_receipt,
        noop_contract,
    )
    packet_index_smoke = build_post_m4_design_review_packet_index_smoke_summary(
        packet_index
    )
    packet_index_markdown = render_post_m4_design_review_packet_index_markdown(
        packet_index
    )
    packet_index_html = render_post_m4_design_review_packet_index_html(replace(
        packet_index,
        public_safe_packet_index_summary="<script>alert(1)</script>",
    ))
    packet_index_smoke_markdown = (
        render_post_m4_design_review_packet_index_smoke_markdown(
            packet_index_smoke
        )
    )
    documentation_closure = build_post_m4_documentation_readiness_closure(
        packet_index, registry, guard, closure, design_closure, handoff, blocker,
        planning_closure,
    )
    unsafe_documentation_closure = build_post_m4_documentation_readiness_closure(
        replace(packet_index, packet_ready_for_real_execution=True),
        registry, guard, closure, design_closure, handoff, blocker,
        planning_closure,
    )
    documentation_closure_smoke = (
        build_post_m4_documentation_readiness_closure_smoke_summary(
            documentation_closure
        )
    )
    documentation_closure_markdown = (
        render_post_m4_documentation_readiness_closure_markdown(
            documentation_closure
        )
    )
    documentation_closure_html = (
        render_post_m4_documentation_readiness_closure_html(replace(
            documentation_closure,
            public_safe_documentation_readiness_summary=(
                "<script>alert(1)</script>"
            ),
        ))
    )
    documentation_closure_smoke_markdown = (
        render_post_m4_documentation_readiness_closure_smoke_markdown(
            documentation_closure_smoke
        )
    )
    final_rollup = build_post_m4_final_non_executing_status_rollup(
        documentation_closure, packet_index, registry, guard, closure,
        design_closure, handoff, blocker, planning_closure,
    )
    unsafe_final_rollup = build_post_m4_final_non_executing_status_rollup(
        replace(documentation_closure, ready_for_file_export=True),
        packet_index, registry, guard, closure, design_closure, handoff, blocker,
        planning_closure,
    )
    final_rollup_smoke = (
        build_post_m4_final_non_executing_status_rollup_smoke_summary(final_rollup)
    )
    final_rollup_markdown = render_post_m4_final_non_executing_status_rollup_markdown(
        final_rollup
    )
    final_rollup_html = render_post_m4_final_non_executing_status_rollup_html(
        replace(
            final_rollup,
            public_safe_final_status_summary="<script>alert(1)</script>",
        )
    )
    final_rollup_smoke_markdown = (
        render_post_m4_final_non_executing_status_rollup_smoke_markdown(
            final_rollup_smoke
        )
    )
    smoke = build_m4_executor_design_safety_milestone_closure_smoke_summary(
        closure
    )
    markdown = render_m4_executor_design_safety_milestone_closure_markdown(
        closure
    )
    html = render_m4_executor_design_safety_milestone_closure_html(replace(
        closure,
        public_safe_milestone_closure_summary="<script>alert(1)</script>",
    ))
    smoke_markdown = (
        render_m4_executor_design_safety_milestone_closure_smoke_markdown(smoke)
    )

    assert closure.m4_executor_design_safety_milestone_closure_present is True
    assert closure.milestone_status == "closed_for_future_review_execution_disabled"
    assert closure.m4_executor_design_safety_closed is True
    assert closure.ready_for_future_design_review is True
    assert closure.ready_for_executor_implementation is False
    assert closure.ready_for_real_execution is False
    assert closure.design_review_package_closed is True
    assert closure.command_planning_closed is True
    assert closure.implementation_blocked_now is True
    assert closure.execution_enabled_now is False
    assert unsafe_closure.m4_executor_design_safety_milestone_closure_present is False
    assert unsafe_closure.milestone_status == (
        "milestone_closure_invalid_execution_disabled"
    )
    for value in (
        "m4_design_review_closure",
        "m4_future_executor_design_handoff",
        "m4_executor_implementation_blocker_rollup",
        "m4_command_planning_closure",
        "m4_command_validation_matrix",
    ):
        assert value in closure.required_closure_evidence
    for value in (
        "no_real_executor_implementation",
        "no_real_execution",
        "no_real_command_acceptance",
        "no_production_state_write",
    ):
        assert value in closure.accepted_non_goals
    for value in (
        "review_design_package",
        "review_feature_flag_registry_design",
        "review_manual_operator_confirmation_ui_design",
        "review_runtime_no_side_effect_boundary",
    ):
        assert value in closure.future_review_entry_points
    for value in ("provider_call", "command_execution", "production_db_write"):
        assert value in closure.strictly_forbidden_now
    for value in (
        closure.provider_call_made, closure.command_executed,
        closure.automatic_retry_used, closure.background_worker_started,
        closure.production_db_touched, closure.canonical_state_mutated,
        closure.review_enqueued, closure.table_loop_used,
        closure.behavior_memory_updated,
    ):
        assert value is False
    assert smoke["success"] is True
    assert smoke["forbidden_hits"] == []
    assert smoke["html_escape_check_passed"] is True
    assert "M4 Executor Design Safety Milestone Closure" in markdown
    assert "milestone_status=closed_for_future_review_execution_disabled" in smoke_markdown
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert guard.post_m4_executor_transition_guard_present is True
    assert guard.transition_guard_status == (
        "future_implementation_blocked_pending_explicit_design_review"
    )
    assert guard.m4_executor_design_safety_closed is True
    assert guard.future_design_review_allowed is True
    assert guard.executor_implementation_allowed_now is False
    assert guard.real_execution_allowed_now is False
    assert guard.explicit_human_design_review_required is True
    assert guard.explicit_new_phase_authorization_required is True
    assert guard.m5_or_future_executor_work_authorized_now is False
    assert guard.implementation_permission_granted is False
    assert guard.execution_permission_granted is False
    assert unsafe_guard.post_m4_executor_transition_guard_present is False
    for value in (
        "real_executor_implementation", "feature_flag_activation",
        "real_command_envelope_acceptance", "production_state_write",
    ):
        assert value in guard.guarded_boundaries
    for value in (
        "observer_workspace_summary", "documentation_index",
        "design_review_packet_export",
    ):
        assert value in guard.allowed_next_work
    for value in ("provider_call", "command_execution", "production_db_write"):
        assert value in guard.strictly_forbidden_now
    for value in (
        guard.provider_call_made, guard.command_executed,
        guard.automatic_retry_used, guard.background_worker_started,
        guard.production_db_touched, guard.canonical_state_mutated,
        guard.review_enqueued, guard.table_loop_used,
        guard.behavior_memory_updated,
    ):
        assert value is False
    assert guard_smoke["success"] is True
    assert guard_smoke["forbidden_hits"] == []
    assert guard_smoke["html_escape_check_passed"] is True
    assert "Post-M4 Executor Transition Guard" in guard_markdown
    assert (
        "transition_guard_status=future_implementation_blocked_pending_explicit_design_review"
        in guard_smoke_markdown
    )
    assert "<script>" not in guard_html
    assert "&lt;script&gt;" in guard_html
    assert registry.post_m4_allowed_work_registry_present is True
    assert registry.registry_status == "non_executing_review_work_only"
    assert registry.m4_executor_design_safety_closed is True
    assert registry.executor_implementation_allowed_now is False
    assert registry.real_execution_allowed_now is False
    assert registry.m5_or_future_executor_work_authorized_now is False
    assert unsafe_registry.post_m4_allowed_work_registry_present is False
    for value in (
        "observer_workspace_summary", "documentation_index",
        "design_review_packet_export", "human_review_notes_placeholder",
        "non_executing_readiness_report",
    ):
        assert value in registry.allowed_work_categories
    for value in (
        "real_executor_implementation", "feature_flag_activation",
        "real_command_envelope_acceptance", "real_receipt_emission",
        "production_state_write", "provider_call", "command_execution",
    ):
        assert value in registry.forbidden_work_categories
    for value in (
        "m5_executor_work", "feature_flag_registry_implementation",
        "localhost_executor_dry_run",
    ):
        assert value in registry.requires_explicit_new_phase_authorization_for
    for value in (
        registry.provider_call_made, registry.command_executed,
        registry.automatic_retry_used, registry.background_worker_started,
        registry.production_db_touched, registry.canonical_state_mutated,
        registry.review_enqueued, registry.table_loop_used,
        registry.behavior_memory_updated,
    ):
        assert value is False
    assert registry_smoke["success"] is True
    assert registry_smoke["forbidden_hits"] == []
    assert registry_smoke["html_escape_check_passed"] is True
    assert "Post-M4 Allowed Work Registry" in registry_markdown
    assert "registry_status=non_executing_review_work_only" in registry_smoke_markdown
    assert "<script>" not in registry_html
    assert "&lt;script&gt;" in registry_html
    assert packet_index.post_m4_design_review_packet_index_present is True
    assert packet_index.packet_index_status == (
        "indexed_for_non_executing_design_review"
    )
    assert packet_index.packet_ready_for_human_design_review is True
    assert packet_index.packet_ready_for_executor_implementation is False
    assert packet_index.packet_ready_for_real_execution is False
    assert packet_index.m5_or_future_executor_work_authorized_now is False
    assert unsafe_packet_index.post_m4_design_review_packet_index_present is False
    for value in (
        "post_m4_allowed_work_registry",
        "post_m4_executor_transition_guard",
        "m4_executor_design_safety_milestone_closure",
        "m4_command_validation_matrix",
        "m4_noop_executor_contract",
    ):
        assert value in packet_index.indexed_sections
    for value in (
        "no_file_export", "no_file_copy", "no_archive_creation", "no_upload",
        "no_email", "no_filesystem_search", "no_executor_implementation",
        "no_real_execution",
    ):
        assert value in packet_index.non_goals
    for value in (
        "human_design_review_navigation", "status_report_reference",
        "test_coverage_reference", "workspace_summary_reference",
    ):
        assert value in packet_index.allowed_next_review_uses
    for value in (
        packet_index.provider_call_made, packet_index.command_executed,
        packet_index.automatic_retry_used, packet_index.background_worker_started,
        packet_index.production_db_touched, packet_index.canonical_state_mutated,
        packet_index.review_enqueued, packet_index.table_loop_used,
        packet_index.behavior_memory_updated, packet_index.file_copy_performed,
        packet_index.archive_created, packet_index.upload_performed,
        packet_index.email_sent, packet_index.filesystem_search_performed,
    ):
        assert value is False
    assert packet_index_smoke["success"] is True
    assert packet_index_smoke["forbidden_hits"] == []
    assert packet_index_smoke["html_escape_check_passed"] is True
    assert "Post-M4 Design Review Packet Index" in packet_index_markdown
    assert "packet_ready_for_real_execution=false" in packet_index_smoke_markdown
    assert "<script>" not in packet_index_html
    assert "&lt;script&gt;" in packet_index_html
    assert (
        documentation_closure.post_m4_documentation_readiness_closure_present
        is True
    )
    assert documentation_closure.closure_status == (
        "closed_for_human_review_navigation_only"
    )
    assert documentation_closure.documentation_packet_closed is True
    assert documentation_closure.ready_for_human_review_navigation is True
    assert documentation_closure.ready_for_file_export is False
    assert documentation_closure.ready_for_executor_implementation is False
    assert documentation_closure.ready_for_real_execution is False
    assert documentation_closure.m5_or_future_executor_work_authorized_now is False
    assert documentation_closure.packet_index_valid is True
    assert documentation_closure.allowed_work_registry_valid is True
    assert documentation_closure.transition_guard_valid is True
    assert documentation_closure.m4_executor_design_safety_closed is True
    assert (
        unsafe_documentation_closure.post_m4_documentation_readiness_closure_present
        is False
    )
    for value in (
        "post_m4_design_review_packet_index",
        "post_m4_allowed_work_registry",
        "post_m4_executor_transition_guard",
        "m4_executor_design_safety_milestone_closure",
    ):
        assert value in documentation_closure.closure_evidence
    for value in (
        "no_file_export", "no_file_copy", "no_archive_creation", "no_upload",
        "no_email", "no_filesystem_search", "no_executor_implementation",
        "no_real_execution", "no_m5_authorization",
    ):
        assert value in documentation_closure.accepted_non_goals
    assert "human_design_review_navigation" in (
        documentation_closure.allowed_next_review_uses
    )
    for value in (
        documentation_closure.provider_call_made,
        documentation_closure.command_executed,
        documentation_closure.automatic_retry_used,
        documentation_closure.background_worker_started,
        documentation_closure.production_db_touched,
        documentation_closure.canonical_state_mutated,
        documentation_closure.review_enqueued,
        documentation_closure.table_loop_used,
        documentation_closure.behavior_memory_updated,
        documentation_closure.file_export_performed,
        documentation_closure.file_copy_performed,
        documentation_closure.archive_created,
        documentation_closure.upload_performed,
        documentation_closure.email_sent,
        documentation_closure.filesystem_search_performed,
    ):
        assert value is False
    assert documentation_closure_smoke["success"] is True
    assert documentation_closure_smoke["forbidden_hits"] == []
    assert documentation_closure_smoke["html_escape_check_passed"] is True
    assert "Post-M4 Documentation Readiness Closure" in (
        documentation_closure_markdown
    )
    assert "ready_for_file_export=false" in documentation_closure_smoke_markdown
    assert "<script>" not in documentation_closure_html
    assert "&lt;script&gt;" in documentation_closure_html
    assert final_rollup.post_m4_final_non_executing_status_rollup_present is True
    assert final_rollup.rollup_status == (
        "final_non_executing_status_ready_for_human_review"
    )
    assert final_rollup.m4_executor_design_safety_closed is True
    assert final_rollup.documentation_packet_closed is True
    assert final_rollup.ready_for_human_review_navigation is True
    assert final_rollup.ready_for_design_review is True
    assert final_rollup.ready_for_file_export is False
    assert final_rollup.ready_for_executor_implementation is False
    assert final_rollup.ready_for_real_execution is False
    assert final_rollup.m5_or_future_executor_work_authorized_now is False
    assert final_rollup.allowed_work_registry_valid is True
    assert final_rollup.transition_guard_valid is True
    assert final_rollup.documentation_readiness_valid is True
    assert final_rollup.packet_index_valid is True
    assert unsafe_final_rollup.post_m4_final_non_executing_status_rollup_present is False
    for value in (
        "human_review_navigation", "workspace_status_review",
        "test_coverage_review", "non_executing_readiness_report_review",
    ):
        assert value in final_rollup.final_allowed_work_scope
    for value in (
        "m5_authorization", "executor_implementation", "real_command_acceptance",
        "real_receipt_emission", "production_state_write", "file_export",
        "filesystem_search",
    ):
        assert value in final_rollup.final_forbidden_scope
    for value in (
        final_rollup.provider_call_made, final_rollup.command_executed,
        final_rollup.automatic_retry_used, final_rollup.background_worker_started,
        final_rollup.production_db_touched, final_rollup.canonical_state_mutated,
        final_rollup.review_enqueued, final_rollup.table_loop_used,
        final_rollup.behavior_memory_updated, final_rollup.file_export_performed,
        final_rollup.file_copy_performed, final_rollup.archive_created,
        final_rollup.upload_performed, final_rollup.email_sent,
        final_rollup.filesystem_search_performed,
    ):
        assert value is False
    assert final_rollup_smoke["success"] is True
    assert final_rollup_smoke["forbidden_hits"] == []
    assert final_rollup_smoke["html_escape_check_passed"] is True
    assert "Post-M4 Final Non-executing Status Rollup" in final_rollup_markdown
    assert "ready_for_file_export=false" in final_rollup_smoke_markdown
    assert "<script>" not in final_rollup_html
    assert "&lt;script&gt;" in final_rollup_html


def test_recovery_module_has_no_runtime_side_effect_implementation() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_run_recovery.py"
    ).read_text(encoding="utf-8")

    for forbidden in (
        "subprocess",
        "Popen",
        "threading",
        "Thread(",
        "requests.",
        "httpx.",
        "urllib.",
        "os.walk",
        ".rglob(",
        ".glob(",
        "shutil.",
        "zipfile.",
        "smtplib.",
        "webbrowser.",
    ):
        assert forbidden not in source
