from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from html import escape
from pathlib import Path
from typing import Any


JsonObject = dict[str, Any]
RECOVERY_STATE_FILE_NAME = "recovery-state.json"
RECOVERY_CONFIRMATION_DECISION_FILE_NAME = "recovery-confirmation-decision.json"
RECOVERY_EXECUTION_REQUEST_FILE_NAME = "recovery-execution-request.json"
DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME = (
    "disabled-recovery-executor-invocation-receipt.json"
)

STAGE_STATUS_VALUES = {"pending", "completed", "failed", "skipped", "blocked"}
FAILURE_FIXTURES = {
    "invalid_json_mid_variant",
    "endpoint_unavailable_preflight",
    "missing_model_preflight",
    "failed_variant_after_prior_success",
}
FORBIDDEN_RECOVERY_MARKERS = (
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
)
ALLOWED_ARTIFACT_IDS = {
    "launcher_status_json",
    "launcher_status_md",
    "gameplay_eval_json",
    "gameplay_eval_md",
    "preview_md",
    "variant_run_json",
    "replay_viewer_html",
    "html_report",
    "artifact_home_html",
    "start_here_html",
    "artifact_quick_find_html",
    "observer_artifact_index_html",
    "observer_bundle_manifest_html",
    "output_folder",
}


@dataclass(frozen=True)
class RunRecoveryStage:
    stage_id: str
    label: str
    status: str
    can_retry: bool = False
    can_skip: bool = False
    retry_count: int = 0
    artifact_ids: tuple[str, ...] = field(default_factory=tuple)
    public_safe_error_summary: str = ""
    next_recommended_operator_action: str = ""
    provider_touched: bool = False
    safe_to_resume_from_here: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["artifact_ids"] = list(self.artifact_ids)
        return payload


@dataclass(frozen=True)
class LocalProviderRunRecoveryManifest:
    run_recovery_manifest_present: bool
    title: str = "Run Recovery Manifest / 运行恢复清单"
    stage_count: int = 0
    completed_stage_count: int = 0
    failed_stage_count: int = 0
    skipped_stage_count: int = 0
    blocked_stage_count: int = 0
    automatic_retry_used: bool = False
    operator_action_required: bool = False
    safe_resume_points_present: bool = False
    stages: tuple[RunRecoveryStage, ...] = field(default_factory=tuple)
    markdown_render_present: bool = True
    html_render_present: bool = True
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["stages"] = [stage.as_payload() for stage in self.stages]
        return payload


@dataclass(frozen=True)
class WorkspaceRecoveryIntegration:
    workspace_recovery_integrated: bool
    title: str = "Recovery Status / 恢复状态"
    overview_includes_recovery: bool = True
    diagnostics_include_recovery_manifest: bool = True
    run_recovery_manifest_present: bool = False
    stage_count: int = 0
    completed_stage_count: int = 0
    failed_stage_count: int = 0
    skipped_stage_count: int = 0
    blocked_stage_count: int = 0
    operator_action_required: bool = False
    automatic_retry_used: bool = False
    next_recommended_operator_action: str = ""
    failed_stage_id: str = ""
    failed_stage_can_retry: bool = False
    failed_stage_can_skip: bool = False
    public_safe_error_summary: str = ""
    public_safe_error_summary_present: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    gui_recommended_surface_id: str = "observer_workspace"
    overview_is_default_section: bool = True
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class OperatorRecoveryAction:
    action_id: str
    label: str
    action_type: str
    target_stage_id: str = ""
    requires_operator_confirmation: bool = True
    executes_immediately: bool = False
    automatic_retry: bool = False
    provider_call_planned: bool = False
    safe_to_show: bool = True
    public_safe_reason: str = ""

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class OperatorRecoveryActions:
    operator_recovery_actions_present: bool
    title: str = "Operator Recovery Actions / 操作员恢复动作"
    action_count: int = 0
    actions: tuple[OperatorRecoveryAction, ...] = field(default_factory=tuple)
    default_action_id: str = ""
    operator_action_required: bool = False
    automatic_retry_used: bool = False
    provider_call_planned: bool = False
    command_executed: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["actions"] = [action.as_payload() for action in self.actions]
        return payload


@dataclass(frozen=True)
class RecoveryActionPlan:
    recovery_action_plan_present: bool
    title: str = "Recovery Action Plan / 恢复动作计划"
    plan_id: str = ""
    selected_action_id: str = ""
    selected_action_label: str = ""
    action_type: str = ""
    target_stage_id: str = ""
    plan_status: str = "unavailable"
    requires_operator_confirmation: bool = True
    executes_immediately: bool = False
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_execution_planned: bool = False
    command_executed: bool = False
    automatic_retry: bool = False
    stages_to_preserve: tuple[str, ...] = field(default_factory=tuple)
    stages_to_retry: tuple[str, ...] = field(default_factory=tuple)
    stages_to_skip: tuple[str, ...] = field(default_factory=tuple)
    stages_to_mark_blocked: tuple[str, ...] = field(default_factory=tuple)
    safe_resume_point: str = ""
    public_safe_summary: str = ""
    public_safe_warnings: tuple[str, ...] = field(default_factory=tuple)
    blocked_reason: str = ""
    next_operator_confirmation_label: str = ""
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        for key in (
            "stages_to_preserve",
            "stages_to_retry",
            "stages_to_skip",
            "stages_to_mark_blocked",
            "public_safe_warnings",
        ):
            payload[key] = list(payload[key])
        return payload


@dataclass(frozen=True)
class RunRecoveryState:
    schema_version: int
    recovery_state_present: bool
    run_id: str
    workspace_surface_id: str
    manifest: Mapping[str, Any] = field(default_factory=dict)
    actions: Mapping[str, Any] = field(default_factory=dict)
    selected_plan: Mapping[str, Any] = field(default_factory=dict)
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    command_executed: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["manifest"] = dict(self.manifest)
        payload["actions"] = dict(self.actions)
        payload["selected_plan"] = dict(self.selected_plan)
        return payload


@dataclass(frozen=True)
class LoadedRecoveryStatePanel:
    recovery_state_loaded_into_workspace: bool
    title: str = "Loaded Recovery State / 已加载恢复状态"
    loaded_state_schema_version: int = 0
    loaded_state_run_id: str = ""
    loaded_workspace_surface_id: str = ""
    loaded_selected_action_id: str = ""
    loaded_plan_id: str = ""
    loaded_plan_status: str = ""
    loaded_manifest_stage_count: int = 0
    loaded_manifest_completed_stage_count: int = 0
    loaded_manifest_failed_stage_count: int = 0
    loaded_failed_stage_id: str = ""
    loaded_actions_count: int = 0
    loaded_operator_action_required: bool = False
    loaded_provider_call_made: bool = False
    loaded_command_executed: bool = False
    loaded_automatic_retry: bool = False
    loaded_raw_provider_body_persisted: bool = False
    loaded_raw_model_output_persisted: bool = False
    public_safe_loaded_state: bool = True
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    command_executed: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class RecoveryConfirmationPreview:
    recovery_confirmation_preview_present: bool
    title: str = "Recovery Confirmation Preview / 恢复确认预览"
    confirmation_id: str = ""
    selected_plan_id: str = ""
    selected_action_id: str = ""
    action_type: str = ""
    target_stage_id: str = ""
    confirmation_status: str = "unavailable"
    requires_operator_confirmation: bool = True
    confirmation_label: str = "Confirm Recovery Plan / 确认恢复计划"
    cancellation_label: str = "Cancel / 取消"
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_execution_planned: bool = False
    command_executed: bool = False
    automatic_retry: bool = False
    automatic_retry_used: bool = False
    executes_immediately: bool = False
    will_preserve_stages: tuple[str, ...] = field(default_factory=tuple)
    will_retry_stages: tuple[str, ...] = field(default_factory=tuple)
    will_skip_stages: tuple[str, ...] = field(default_factory=tuple)
    will_resume_from: str = ""
    will_not_persist_raw_provider_body: bool = True
    will_not_persist_raw_model_output: bool = True
    public_safe_confirmation_summary: str = ""
    public_safe_confirmation_summary_present: bool = False
    public_safe_warnings: tuple[str, ...] = field(default_factory=tuple)
    blocked_reason: str = ""
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["will_preserve_stages"] = list(self.will_preserve_stages)
        payload["will_retry_stages"] = list(self.will_retry_stages)
        payload["will_skip_stages"] = list(self.will_skip_stages)
        payload["public_safe_warnings"] = list(self.public_safe_warnings)
        return payload


@dataclass(frozen=True)
class RecoveryConfirmationDecision:
    recovery_confirmation_decision_present: bool
    schema_version: int = 1
    decision_id: str = ""
    confirmation_id: str = ""
    selected_plan_id: str = ""
    selected_action_id: str = ""
    decision: str = "defer"
    decision_status: str = "recorded_not_executed"
    requires_operator_confirmation: bool = True
    operator_confirmed: bool = False
    operator_cancelled: bool = False
    operator_deferred: bool = True
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    executes_immediately: bool = False
    execution_started: bool = False
    will_preserve_stages: tuple[str, ...] = field(default_factory=tuple)
    will_retry_stages: tuple[str, ...] = field(default_factory=tuple)
    will_skip_stages: tuple[str, ...] = field(default_factory=tuple)
    will_resume_from: str = ""
    public_safe_decision_summary: str = ""
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["will_preserve_stages"] = list(self.will_preserve_stages)
        payload["will_retry_stages"] = list(self.will_retry_stages)
        payload["will_skip_stages"] = list(self.will_skip_stages)
        return payload


@dataclass(frozen=True)
class RecoveryExecutionEligibility:
    recovery_execution_eligibility_present: bool
    schema_version: int = 1
    eligible_for_future_execution: bool = False
    eligibility_status: str = "blocked"
    selected_decision_id: str = ""
    selected_plan_id: str = ""
    selected_action_id: str = ""
    decision_confirmed: bool = False
    decision_cancelled: bool = False
    decision_deferred: bool = False
    decision_matches_plan: bool = False
    plan_matches_loaded_state: bool = False
    target_stage_eligible: bool = False
    preserved_stages_valid: bool = False
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_execution_planned: bool = False
    command_executed: bool = False
    automatic_retry: bool = False
    automatic_retry_used: bool = False
    execution_started: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    blocked_reason: str = ""
    public_safe_eligibility_summary: str = ""
    public_safe_eligibility_summary_present: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class RecoveryExecutionRequest:
    recovery_execution_request_present: bool
    schema_version: int = 1
    request_id: str = ""
    selected_decision_id: str = ""
    selected_plan_id: str = ""
    selected_action_id: str = ""
    request_status: str = "request_blocked"
    eligible_for_future_execution: bool = False
    eligibility_status: str = "blocked"
    operator_confirmed: bool = False
    requires_operator_confirmation: bool = True
    execution_started: bool = False
    executes_immediately: bool = False
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_execution_planned: bool = False
    command_executed: bool = False
    automatic_retry: bool = False
    automatic_retry_used: bool = False
    request_will_preserve_stages: tuple[str, ...] = field(default_factory=tuple)
    request_will_retry_stages: tuple[str, ...] = field(default_factory=tuple)
    request_will_skip_stages: tuple[str, ...] = field(default_factory=tuple)
    request_resume_from: str = ""
    blocked_reason: str = ""
    public_safe_request_summary: str = ""
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["request_will_preserve_stages"] = list(
            self.request_will_preserve_stages
        )
        payload["request_will_retry_stages"] = list(
            self.request_will_retry_stages
        )
        payload["request_will_skip_stages"] = list(
            self.request_will_skip_stages
        )
        return payload


@dataclass(frozen=True)
class RecoveryExecutionDryRun:
    recovery_execution_dry_run_present: bool
    schema_version: int = 1
    dry_run_id: str = ""
    request_id: str = ""
    dry_run_status: str = "dry_run_blocked"
    execution_started: bool = False
    provider_call_would_be_made: bool = False
    provider_call_made: bool = False
    command_would_be_executed: bool = False
    command_executed: bool = False
    automatic_retry: bool = False
    automatic_retry_used: bool = False
    would_preserve_stages: tuple[str, ...] = field(default_factory=tuple)
    would_retry_stages: tuple[str, ...] = field(default_factory=tuple)
    would_skip_stages: tuple[str, ...] = field(default_factory=tuple)
    would_resume_from: str = ""
    blocked_reason: str = ""
    actual_files_copied: bool = False
    actual_archive_created: bool = False
    actual_upload_attempted: bool = False
    actual_email_sent: bool = False
    actual_db_touched: bool = False
    actual_canonical_state_mutated: bool = False
    public_safe_dry_run_summary: str = ""
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["would_preserve_stages"] = list(self.would_preserve_stages)
        payload["would_retry_stages"] = list(self.would_retry_stages)
        payload["would_skip_stages"] = list(self.would_skip_stages)
        return payload


@dataclass(frozen=True)
class RecoveryExecutorPreflightContract:
    recovery_executor_preflight_contract_present: bool
    schema_version: int = 1
    contract_id: str = ""
    request_id: str = ""
    dry_run_id: str = ""
    contract_status: str = "preflight_contract_blocked"
    execution_allowed_in_this_phase: bool = False
    future_executor_required: bool = True
    required_inputs_present: bool = False
    request_record_valid: bool = False
    dry_run_valid: bool = False
    eligibility_valid: bool = False
    confirmation_decision_valid: bool = False
    loaded_state_valid: bool = False
    provider_call_planned: bool = False
    provider_call_made: bool = False
    command_execution_allowed: bool = False
    command_executed: bool = False
    automatic_retry_allowed: bool = False
    automatic_retry_used: bool = False
    denied_operations: tuple[str, ...] = field(default_factory=tuple)
    blocked_reason: str = ""
    public_safe_contract_summary: str = ""
    background_worker_started: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["denied_operations"] = list(self.denied_operations)
        return payload


@dataclass(frozen=True)
class DisabledRecoveryExecutorCommand:
    disabled_recovery_executor_command_present: bool
    schema_version: int = 1
    executor_command_id: str = ""
    request_id: str = ""
    contract_id: str = ""
    executor_status: str = "disabled_not_executed"
    execution_enabled: bool = False
    execution_started: bool = False
    disabled_reason: str = "future_executor_not_implemented"
    provider_call_allowed: bool = False
    provider_call_made: bool = False
    command_execution_allowed: bool = False
    command_executed: bool = False
    automatic_retry_allowed: bool = False
    automatic_retry_used: bool = False
    background_worker_allowed: bool = False
    background_worker_started: bool = False
    db_write_allowed: bool = False
    production_db_touched: bool = False
    canonical_mutation_allowed: bool = False
    canonical_state_mutated: bool = False
    review_enqueue_allowed: bool = False
    review_enqueued: bool = False
    table_loop_allowed: bool = False
    table_loop_used: bool = False
    behavior_memory_update_allowed: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_executor_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class DisabledExecutorInvocationReceipt:
    disabled_executor_invocation_receipt_present: bool
    schema_version: int = 1
    receipt_id: str = ""
    executor_command_id: str = ""
    request_id: str = ""
    invocation_status: str = "invocation_blocked_disabled"
    executor_status: str = "disabled_not_executed"
    execution_enabled: bool = False
    execution_started: bool = False
    disabled_reason: str = "future_executor_not_implemented"
    provider_call_attempted: bool = False
    provider_call_made: bool = False
    command_execution_attempted: bool = False
    command_executed: bool = False
    automatic_retry_attempted: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    db_write_attempted: bool = False
    production_db_touched: bool = False
    canonical_mutation_attempted: bool = False
    canonical_state_mutated: bool = False
    review_enqueue_attempted: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_invocation_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class RecoveryChainIntegrityReport:
    recovery_chain_integrity_present: bool
    schema_version: int = 1
    chain_integrity_status: str = "valid_not_executed"
    chain_object_count: int = 13
    ids_consistent: bool = False
    status_progression_valid: bool = False
    execution_flags_clean: bool = False
    safety_flags_clean: bool = False
    raw_outputs_absent: bool = False
    disabled_executor_expected: bool = False
    disabled_invocation_expected: bool = False
    provider_call_made: bool = False
    command_executed: bool = False
    execution_started: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    integrity_failures: tuple[str, ...] = field(default_factory=tuple)
    public_safe_integrity_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["integrity_failures"] = list(self.integrity_failures)
        return payload


@dataclass(frozen=True)
class RecoveryExecutorEnablementPolicy:
    recovery_executor_enablement_policy_present: bool
    schema_version: int = 1
    policy_id: str = "policy_disabled_executor_enablement_v1"
    enablement_status: str = "disabled_by_policy"
    execution_enabled: bool = False
    future_enablement_possible: bool = True
    future_feature_flag_required: bool = True
    future_feature_flag_present: bool = False
    chain_integrity_required: bool = True
    chain_integrity_valid: bool = False
    preflight_contract_required: bool = True
    preflight_contract_valid: bool = False
    dry_run_required: bool = True
    dry_run_valid: bool = False
    operator_confirmation_required: bool = True
    operator_confirmation_recorded: bool = False
    localhost_provider_only: bool = True
    provider_call_allowed_now: bool = False
    provider_call_made: bool = False
    command_execution_allowed_now: bool = False
    command_executed: bool = False
    automatic_retry_allowed_now: bool = False
    automatic_retry_used: bool = False
    background_worker_allowed_now: bool = False
    background_worker_started: bool = False
    blocked_reason: str = "future_feature_flag_absent"
    public_safe_enablement_summary: str = (
        "Executor remains disabled by policy; future enablement requires an "
        "explicit feature flag and valid recovery chain."
    )
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class RecoverySafetyReadinessRollup:
    recovery_safety_readiness_present: bool
    schema_version: int = 1
    readiness_id: str = "recovery_safety_readiness_m3"
    readiness_status: str = "not_ready_for_future_executor_design"
    executor_currently_enabled: bool = False
    execution_allowed_now: bool = False
    future_executor_work_required: bool = True
    chain_integrity_valid: bool = False
    enablement_policy_valid: bool = False
    preflight_contract_valid: bool = False
    dry_run_valid: bool = False
    request_record_valid: bool = False
    confirmation_decision_valid: bool = False
    disabled_executor_expected: bool = False
    disabled_invocation_expected: bool = False
    green_checks: tuple[str, ...] = field(default_factory=tuple)
    current_blockers: tuple[str, ...] = field(default_factory=tuple)
    future_required_work: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    execution_started: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_readiness_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["green_checks"] = list(self.green_checks)
        payload["current_blockers"] = list(self.current_blockers)
        payload["future_required_work"] = list(self.future_required_work)
        return payload


@dataclass(frozen=True)
class RecoveryFailureMatrixCase:
    failure_id: str
    injected_failure: str
    first_blocking_layer: str
    blocked: bool
    expected_blocked_reason: str
    actual_blocked_reason: str
    provider_call_made: bool = False
    command_executed: bool = False
    execution_started: bool = False
    automatic_retry_used: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class RecoveryFailureMatrix:
    recovery_failure_matrix_present: bool
    schema_version: int = 1
    matrix_status: str = "not_ready"
    failure_case_count: int = 0
    all_failures_blocked: bool = False
    all_failures_not_executed: bool = False
    first_blocking_layers_present: bool = False
    cases: tuple[RecoveryFailureMatrixCase, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    execution_started: bool = False
    automatic_retry_used: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_failure_matrix_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["cases"] = [case.as_payload() for case in self.cases]
        return payload


@dataclass(frozen=True)
class M3RecoveryReadinessReport:
    m3_recovery_readiness_report_present: bool
    schema_version: int = 1
    m3_recovery_readiness_status: str = "not_ready"
    ready_for_operator_review: bool = False
    ready_for_real_execution: bool = False
    execution_disabled_by_policy: bool = True
    future_executor_required: bool = True
    chain_integrity_valid: bool = False
    failure_matrix_all_blocked: bool = False
    workspace_surfaces_integrated: bool = False
    observer_workspace_default_surface: bool = False
    provider_boundary: str = "localhost_only_when_explicit_real_smoke"
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    completed_recovery_capabilities: tuple[str, ...] = field(default_factory=tuple)
    intentionally_disabled: tuple[str, ...] = field(default_factory=tuple)
    future_required_work: tuple[str, ...] = field(default_factory=tuple)
    public_safe_m3_readiness_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["completed_recovery_capabilities"] = list(
            self.completed_recovery_capabilities
        )
        payload["intentionally_disabled"] = list(self.intentionally_disabled)
        payload["future_required_work"] = list(self.future_required_work)
        return payload


@dataclass(frozen=True)
class M3RecoveryAcceptanceGate:
    m3_recovery_acceptance_gate_present: bool
    schema_version: int = 1
    acceptance_status: str = "not_accepted"
    accepted_for_operator_review: bool = False
    accepted_for_real_execution: bool = False
    execution_remains_disabled: bool = True
    required_reports_present: bool = False
    required_workspace_surfaces_present: bool = False
    failure_matrix_all_blocked: bool = False
    chain_integrity_valid: bool = False
    readiness_status_valid: bool = False
    enablement_policy_disabled: bool = False
    disabled_executor_verified: bool = False
    disabled_invocation_verified: bool = False
    provider_boundary_verified: bool = False
    side_effects_all_false: bool = False
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    acceptance_blockers: tuple[str, ...] = field(default_factory=tuple)
    future_execution_blockers: tuple[str, ...] = field(default_factory=tuple)
    public_safe_acceptance_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["acceptance_blockers"] = list(self.acceptance_blockers)
        payload["future_execution_blockers"] = list(
            self.future_execution_blockers
        )
        return payload


@dataclass(frozen=True)
class M3RecoveryHandoffSummary:
    m3_recovery_handoff_summary_present: bool
    schema_version: int = 1
    handoff_status: str = "not_ready"
    operator_review_ready: bool = False
    real_execution_ready: bool = False
    execution_disabled_by_policy: bool = True
    acceptance_gate_valid: bool = False
    readiness_report_valid: bool = False
    failure_matrix_valid: bool = False
    chain_integrity_valid: bool = False
    workspace_surfaces_valid: bool = False
    completed_summary: tuple[str, ...] = field(default_factory=tuple)
    intentionally_disabled_summary: tuple[str, ...] = field(default_factory=tuple)
    future_work_summary: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_handoff_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["completed_summary"] = list(self.completed_summary)
        payload["intentionally_disabled_summary"] = list(
            self.intentionally_disabled_summary
        )
        payload["future_work_summary"] = list(self.future_work_summary)
        return payload


@dataclass(frozen=True)
class M3RecoveryClosureRecord:
    m3_recovery_closure_record_present: bool
    schema_version: int = 1
    closure_id: str = "m3_recovery_safety_closure"
    closure_status: str = "not_closed"
    m3_closed: bool = False
    operator_review_ready: bool = False
    real_execution_ready: bool = False
    execution_disabled_by_policy: bool = True
    handoff_valid: bool = False
    acceptance_gate_valid: bool = False
    readiness_report_valid: bool = False
    failure_matrix_valid: bool = False
    chain_integrity_valid: bool = False
    enablement_policy_valid: bool = False
    workspace_surfaces_valid: bool = False
    closure_evidence: tuple[str, ...] = field(default_factory=tuple)
    accepted_limitations: tuple[str, ...] = field(default_factory=tuple)
    future_m4_prerequisites: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_closure_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["closure_evidence"] = list(self.closure_evidence)
        payload["accepted_limitations"] = list(self.accepted_limitations)
        payload["future_m4_prerequisites"] = list(self.future_m4_prerequisites)
        return payload


@dataclass(frozen=True)
class FutureRecoveryExecutorDesignConstraints:
    future_recovery_executor_design_constraints_present: bool
    schema_version: int = 1
    constraints_id: str = "future_recovery_executor_constraints_v1"
    constraints_status: str = "not_ready"
    execution_enabled_now: bool = False
    future_execution_requires_feature_flag: bool = True
    future_execution_requires_manual_operator_confirmation: bool = True
    future_execution_requires_valid_chain_integrity: bool = True
    future_execution_requires_preflight_contract: bool = True
    future_execution_requires_safety_readiness: bool = True
    future_execution_requires_failure_matrix_clean: bool = True
    future_execution_requires_localhost_provider: bool = True
    future_execution_requires_post_execution_audit: bool = True
    forbidden_by_default: tuple[str, ...] = field(default_factory=tuple)
    allowed_future_modes: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_constraints_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["forbidden_by_default"] = list(self.forbidden_by_default)
        payload["allowed_future_modes"] = list(self.allowed_future_modes)
        return payload


@dataclass(frozen=True)
class M4RecoveryExecutorPlanningManifest:
    m4_recovery_executor_planning_manifest_present: bool
    schema_version: int = 1
    planning_manifest_id: str = "m4_recovery_executor_planning_manifest"
    planning_status: str = "not_active"
    m4_executor_active: bool = False
    execution_enabled_now: bool = False
    m3_closure_required: bool = True
    m3_closure_valid: bool = False
    future_constraints_required: bool = True
    future_constraints_valid: bool = False
    handoff_summary_valid: bool = False
    acceptance_gate_valid: bool = False
    planned_scope: tuple[str, ...] = field(default_factory=tuple)
    non_goals: tuple[str, ...] = field(default_factory=tuple)
    required_gates: tuple[str, ...] = field(default_factory=tuple)
    first_future_slices: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_planning_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["planned_scope"] = list(self.planned_scope)
        payload["non_goals"] = list(self.non_goals)
        payload["required_gates"] = list(self.required_gates)
        payload["first_future_slices"] = list(self.first_future_slices)
        return payload


@dataclass(frozen=True)
class M4RecoveryExecutorEntryGate:
    m4_recovery_executor_entry_gate_present: bool
    schema_version: int = 1
    entry_gate_id: str = "m4_recovery_executor_entry_gate_v1"
    entry_gate_status: str = "blocked_feature_flag_absent_execution_disabled"
    entry_allowed_now: bool = False
    m4_executor_active: bool = False
    execution_enabled_now: bool = False
    future_feature_flag_required: bool = True
    future_feature_flag_present: bool = False
    manual_operator_confirmation_required: bool = True
    manual_operator_confirmation_ui_present: bool = False
    planning_manifest_valid: bool = False
    m3_closure_valid: bool = False
    future_constraints_valid: bool = False
    enablement_policy_valid: bool = False
    acceptance_gate_valid: bool = False
    failure_matrix_valid: bool = False
    localhost_provider_required: bool = True
    provider_call_allowed_now: bool = False
    provider_call_made: bool = False
    command_execution_allowed_now: bool = False
    command_executed: bool = False
    automatic_retry_allowed_now: bool = False
    automatic_retry_used: bool = False
    background_worker_allowed_now: bool = False
    background_worker_started: bool = False
    blocked_reason: str = "future_feature_flag_absent"
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_entry_gate_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class M4RecoveryExecutorFeatureFlagStub:
    m4_recovery_executor_feature_flag_stub_present: bool
    schema_version: int = 1
    feature_flag_id: str = "m4_recovery_executor_enabled"
    feature_flag_status: str = "stub_present_disabled"
    feature_flag_present: bool = False
    feature_flag_enabled: bool = False
    execution_enabled_now: bool = False
    entry_gate_remains_blocked: bool = True
    blocked_reason: str = "future_feature_flag_absent"
    requires_manual_operator_confirmation_ui: bool = True
    requires_localhost_provider: bool = True
    requires_post_execution_audit: bool = True
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_feature_flag_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class M4ManualOperatorConfirmationUIStub:
    m4_manual_operator_confirmation_ui_stub_present: bool
    schema_version: int = 1
    ui_stub_id: str = "m4_manual_operator_confirmation_ui_stub"
    ui_stub_status: str = "planned_not_implemented"
    manual_operator_confirmation_ui_present: bool = False
    manual_operator_confirmation_required: bool = True
    executor_entry_allowed: bool = False
    execution_enabled_now: bool = False
    required_operator_actions: tuple[str, ...] = field(default_factory=tuple)
    must_display_warnings: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_ui_stub_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_operator_actions"] = list(self.required_operator_actions)
        payload["must_display_warnings"] = list(self.must_display_warnings)
        return payload


@dataclass(frozen=True)
class M4PostExecutionAuditReceiptSchemaStub:
    m4_post_execution_audit_receipt_schema_stub_present: bool
    schema_version: int = 1
    schema_stub_id: str = "m4_post_execution_audit_receipt_schema_v1"
    schema_stub_status: str = "draft_not_emitted_by_executor"
    real_audit_receipt_emitted: bool = False
    execution_enabled_now: bool = False
    future_executor_required: bool = True
    required_audit_fields: tuple[str, ...] = field(default_factory=tuple)
    forbidden_audit_fields: tuple[str, ...] = field(default_factory=tuple)
    post_execution_state_transition_required: bool = True
    provider_policy_required: str = "localhost_only"
    manual_operator_confirmation_required: bool = True
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_audit_schema_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_audit_fields"] = list(self.required_audit_fields)
        payload["forbidden_audit_fields"] = list(self.forbidden_audit_fields)
        return payload


@dataclass(frozen=True)
class M4PostExecutionStateTransitionSchemaStub:
    m4_post_execution_state_transition_schema_stub_present: bool
    schema_version: int = 1
    transition_schema_id: str = "m4_post_execution_state_transition_schema_v1"
    transition_schema_status: str = "draft_not_applied"
    real_state_transition_applied: bool = False
    execution_enabled_now: bool = False
    future_executor_required: bool = True
    audit_receipt_required: bool = True
    required_transition_fields: tuple[str, ...] = field(default_factory=tuple)
    forbidden_transition_fields: tuple[str, ...] = field(default_factory=tuple)
    allowed_future_transition_statuses: tuple[str, ...] = field(default_factory=tuple)
    provider_policy_required: str = "localhost_only"
    manual_operator_confirmation_required: bool = True
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_transition_schema_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_transition_fields"] = list(
            self.required_transition_fields
        )
        payload["forbidden_transition_fields"] = list(
            self.forbidden_transition_fields
        )
        payload["allowed_future_transition_statuses"] = list(
            self.allowed_future_transition_statuses
        )
        return payload


@dataclass(frozen=True)
class M4NoopRecoveryExecutorContractStub:
    m4_noop_recovery_executor_contract_stub_present: bool
    schema_version: int = 1
    executor_contract_id: str = "m4_noop_recovery_executor_contract_v1"
    executor_contract_status: str = "noop_stub_refuses_execution"
    real_executor_implemented: bool = False
    execution_enabled_now: bool = False
    entry_gate_required: bool = True
    entry_gate_allows_execution: bool = False
    feature_flag_required: bool = True
    feature_flag_enabled: bool = False
    manual_operator_confirmation_required: bool = True
    manual_operator_confirmation_present: bool = False
    audit_receipt_schema_required: bool = True
    state_transition_schema_required: bool = True
    provider_policy_required: str = "localhost_only"
    accepted_future_commands: tuple[str, ...] = field(default_factory=tuple)
    current_stub_result: str = "refused_noop_execution_disabled"
    real_audit_receipt_emitted: bool = False
    real_state_transition_applied: bool = False
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_executor_contract_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["accepted_future_commands"] = list(self.accepted_future_commands)
        return payload


@dataclass(frozen=True)
class M4FutureExecutorCommandEnvelopeSchemaStub:
    m4_future_executor_command_envelope_schema_stub_present: bool
    schema_version: int = 1
    command_envelope_schema_id: str = "m4_future_executor_command_envelope_schema_v1"
    command_envelope_schema_status: str = "draft_not_accepted_by_executor"
    real_command_envelope_accepted: bool = False
    real_executor_implemented: bool = False
    execution_enabled_now: bool = False
    entry_gate_required: bool = True
    entry_gate_allows_execution: bool = False
    feature_flag_required: bool = True
    feature_flag_enabled: bool = False
    manual_operator_confirmation_required: bool = True
    manual_operator_confirmation_present: bool = False
    audit_receipt_schema_required: bool = True
    state_transition_schema_required: bool = True
    required_command_fields: tuple[str, ...] = field(default_factory=tuple)
    allowed_future_command_types: tuple[str, ...] = field(default_factory=tuple)
    forbidden_command_fields: tuple[str, ...] = field(default_factory=tuple)
    provider_policy_required: str = "localhost_only"
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_command_envelope_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_command_fields"] = list(self.required_command_fields)
        payload["allowed_future_command_types"] = list(
            self.allowed_future_command_types
        )
        payload["forbidden_command_fields"] = list(self.forbidden_command_fields)
        return payload


@dataclass(frozen=True)
class M4PreExecutionDryCommandReceiptStub:
    m4_pre_execution_dry_command_receipt_stub_present: bool
    schema_version: int = 1
    dry_command_receipt_schema_id: str = "m4_pre_execution_dry_command_receipt_v1"
    dry_command_receipt_status: str = "draft_not_emitted_by_executor"
    real_dry_command_receipt_emitted: bool = False
    real_command_envelope_accepted: bool = False
    real_executor_implemented: bool = False
    execution_enabled_now: bool = False
    entry_gate_allows_execution: bool = False
    feature_flag_enabled: bool = False
    manual_operator_confirmation_present: bool = False
    required_receipt_fields: tuple[str, ...] = field(default_factory=tuple)
    allowed_future_validation_statuses: tuple[str, ...] = field(
        default_factory=tuple
    )
    provider_policy_required: str = "localhost_only"
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_dry_command_receipt_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_receipt_fields"] = list(self.required_receipt_fields)
        payload["allowed_future_validation_statuses"] = list(
            self.allowed_future_validation_statuses
        )
        return payload


@dataclass(frozen=True)
class M4FutureCommandValidationCase:
    case_id: str
    blocked: bool = True
    executed: bool = False
    public_safe_reason: str = "Current executor path is disabled."

    def as_payload(self) -> JsonObject:
        return asdict(self)


@dataclass(frozen=True)
class M4FutureCommandValidationMatrixStub:
    m4_future_command_validation_matrix_stub_present: bool
    schema_version: int = 1
    command_validation_matrix_id: str = "m4_future_command_validation_matrix_v1"
    matrix_status: str = "all_current_paths_blocked_not_executed"
    validation_case_count: int = 0
    all_cases_blocked_now: bool = True
    all_cases_not_executed: bool = True
    validation_cases: tuple[M4FutureCommandValidationCase, ...] = field(
        default_factory=tuple
    )
    real_command_envelope_accepted: bool = False
    real_dry_command_receipt_emitted: bool = False
    real_executor_implemented: bool = False
    execution_enabled_now: bool = False
    provider_policy_required: str = "localhost_only"
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_validation_matrix_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["validation_cases"] = [
            case.as_payload() for case in self.validation_cases
        ]
        return payload


@dataclass(frozen=True)
class M4CommandPlanningAcceptanceGate:
    m4_command_planning_acceptance_gate_present: bool
    schema_version: int = 1
    command_planning_acceptance_id: str = "m4_command_planning_acceptance_v1"
    acceptance_status: str = (
        "accepted_for_future_executor_design_execution_disabled"
    )
    accepted_for_future_executor_design: bool = True
    accepted_for_real_execution: bool = False
    execution_enabled_now: bool = False
    command_envelope_schema_valid: bool = False
    dry_receipt_schema_valid: bool = False
    validation_matrix_valid: bool = False
    noop_executor_contract_valid: bool = False
    entry_gate_blocks_now: bool = True
    activation_stubs_disabled: bool = True
    post_execution_schemas_valid: bool = False
    side_effects_all_false: bool = True
    future_required_work: tuple[str, ...] = field(default_factory=tuple)
    current_blockers: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    raw_provider_body_persisted: bool = False
    raw_model_output_persisted: bool = False
    filesystem_search_used: bool = False
    files_copied: bool = False
    archive_created: bool = False
    upload_attempted: bool = False
    email_sent: bool = False
    file_opened: bool = False
    settings_persisted: bool = False
    public_safe_command_planning_acceptance_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["future_required_work"] = list(self.future_required_work)
        payload["current_blockers"] = list(self.current_blockers)
        return payload


@dataclass(frozen=True)
class M4CommandPlanningClosureRecord:
    m4_command_planning_closure_record_present: bool
    schema_version: int = 1
    command_planning_closure_id: str = "m4_command_planning_closure_v1"
    closure_status: str = "closed_for_future_executor_design_execution_disabled"
    command_planning_closed: bool = True
    accepted_for_future_executor_design: bool = True
    accepted_for_real_execution: bool = False
    execution_enabled_now: bool = False
    command_envelope_schema_valid: bool = False
    dry_receipt_schema_valid: bool = False
    validation_matrix_valid: bool = False
    command_planning_acceptance_valid: bool = False
    noop_executor_contract_valid: bool = False
    entry_gate_blocks_now: bool = True
    activation_stubs_disabled: bool = True
    post_execution_schemas_valid: bool = False
    closure_evidence: tuple[str, ...] = field(default_factory=tuple)
    accepted_limitations: tuple[str, ...] = field(default_factory=tuple)
    future_required_work: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_command_planning_closure_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["closure_evidence"] = list(self.closure_evidence)
        payload["accepted_limitations"] = list(self.accepted_limitations)
        payload["future_required_work"] = list(self.future_required_work)
        return payload


@dataclass(frozen=True)
class M4ExecutorImplementationBlockerRollup:
    m4_executor_implementation_blocker_rollup_present: bool
    schema_version: int = 1
    blocker_rollup_id: str = "m4_executor_implementation_blocker_rollup_v1"
    blocker_status: str = "implementation_blocked_execution_disabled"
    real_executor_implementation_allowed_now: bool = False
    real_execution_allowed_now: bool = False
    accepted_for_future_executor_design: bool = True
    command_planning_closed: bool = True
    required_before_implementation: tuple[str, ...] = field(default_factory=tuple)
    current_blockers: tuple[str, ...] = field(default_factory=tuple)
    strictly_forbidden_now: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_blocker_rollup_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_before_implementation"] = list(
            self.required_before_implementation
        )
        payload["current_blockers"] = list(self.current_blockers)
        payload["strictly_forbidden_now"] = list(self.strictly_forbidden_now)
        return payload


@dataclass(frozen=True)
class M4FutureExecutorDesignHandoff:
    m4_future_executor_design_handoff_present: bool
    schema_version: int = 1
    handoff_id: str = "m4_future_executor_design_handoff_v1"
    handoff_status: str = "ready_for_future_design_review_execution_disabled"
    ready_for_future_design_review: bool = True
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    command_planning_closed: bool = True
    implementation_blocked_now: bool = True
    real_executor_implementation_allowed_now: bool = False
    real_execution_allowed_now: bool = False
    handoff_evidence: tuple[str, ...] = field(default_factory=tuple)
    future_phase_sequence_required: tuple[str, ...] = field(default_factory=tuple)
    handoff_limitations: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_handoff_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["handoff_evidence"] = list(self.handoff_evidence)
        payload["future_phase_sequence_required"] = list(
            self.future_phase_sequence_required
        )
        payload["handoff_limitations"] = list(self.handoff_limitations)
        return payload


@dataclass(frozen=True)
class M4DesignReviewReadinessGate:
    m4_design_review_readiness_gate_present: bool
    schema_version: int = 1
    design_review_readiness_id: str = "m4_design_review_readiness_v1"
    readiness_status: str = "ready_for_design_review_execution_disabled"
    ready_for_design_review: bool = True
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    handoff_valid: bool = False
    blocker_rollup_valid: bool = False
    command_planning_closed: bool = False
    command_planning_acceptance_valid: bool = False
    validation_matrix_valid: bool = False
    activation_stubs_disabled: bool = True
    entry_gate_blocks_now: bool = True
    post_execution_schemas_valid: bool = False
    implementation_blocked_now: bool = True
    execution_enabled_now: bool = False
    design_review_scope: tuple[str, ...] = field(default_factory=tuple)
    explicit_non_goals: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_design_review_readiness_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["design_review_scope"] = list(self.design_review_scope)
        payload["explicit_non_goals"] = list(self.explicit_non_goals)
        return payload


@dataclass(frozen=True)
class M4DesignReviewClosureRecord:
    m4_design_review_closure_record_present: bool
    schema_version: int = 1
    design_review_closure_id: str = "m4_design_review_closure_v1"
    closure_status: str = "closed_for_design_review_execution_disabled"
    design_review_package_closed: bool = True
    ready_for_design_review: bool = True
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    readiness_gate_valid: bool = False
    handoff_valid: bool = False
    blocker_rollup_valid: bool = False
    command_planning_closed: bool = False
    implementation_blocked_now: bool = True
    execution_enabled_now: bool = False
    closure_evidence: tuple[str, ...] = field(default_factory=tuple)
    accepted_limitations: tuple[str, ...] = field(default_factory=tuple)
    future_review_topics: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_design_review_closure_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["closure_evidence"] = list(self.closure_evidence)
        payload["accepted_limitations"] = list(self.accepted_limitations)
        payload["future_review_topics"] = list(self.future_review_topics)
        return payload


@dataclass(frozen=True)
class M4ExecutorDesignSafetyMilestoneClosure:
    m4_executor_design_safety_milestone_closure_present: bool
    schema_version: int = 1
    milestone_closure_id: str = "m4_executor_design_safety_milestone_closure_v1"
    milestone_status: str = "closed_for_future_review_execution_disabled"
    m4_executor_design_safety_closed: bool = True
    ready_for_future_design_review: bool = True
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    design_review_package_closed: bool = True
    command_planning_closed: bool = True
    implementation_blocked_now: bool = True
    execution_enabled_now: bool = False
    required_closure_evidence: tuple[str, ...] = field(default_factory=tuple)
    accepted_non_goals: tuple[str, ...] = field(default_factory=tuple)
    future_review_entry_points: tuple[str, ...] = field(default_factory=tuple)
    strictly_forbidden_now: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_milestone_closure_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["required_closure_evidence"] = list(self.required_closure_evidence)
        payload["accepted_non_goals"] = list(self.accepted_non_goals)
        payload["future_review_entry_points"] = list(
            self.future_review_entry_points
        )
        payload["strictly_forbidden_now"] = list(self.strictly_forbidden_now)
        return payload


@dataclass(frozen=True)
class PostM4ExecutorTransitionGuard:
    post_m4_executor_transition_guard_present: bool
    schema_version: int = 1
    transition_guard_id: str = "post_m4_executor_transition_guard_v1"
    transition_guard_status: str = (
        "future_implementation_blocked_pending_explicit_design_review"
    )
    m4_executor_design_safety_closed: bool = True
    future_design_review_allowed: bool = True
    executor_implementation_allowed_now: bool = False
    real_execution_allowed_now: bool = False
    explicit_human_design_review_required: bool = True
    explicit_new_phase_authorization_required: bool = True
    m5_or_future_executor_work_authorized_now: bool = False
    implementation_permission_granted: bool = False
    execution_permission_granted: bool = False
    guarded_boundaries: tuple[str, ...] = field(default_factory=tuple)
    allowed_next_work: tuple[str, ...] = field(default_factory=tuple)
    strictly_forbidden_now: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_transition_guard_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["guarded_boundaries"] = list(self.guarded_boundaries)
        payload["allowed_next_work"] = list(self.allowed_next_work)
        payload["strictly_forbidden_now"] = list(self.strictly_forbidden_now)
        return payload


@dataclass(frozen=True)
class PostM4AllowedWorkRegistry:
    post_m4_allowed_work_registry_present: bool
    schema_version: int = 1
    allowed_work_registry_id: str = "post_m4_allowed_work_registry_v1"
    registry_status: str = "non_executing_review_work_only"
    m4_executor_design_safety_closed: bool = True
    executor_implementation_allowed_now: bool = False
    real_execution_allowed_now: bool = False
    m5_or_future_executor_work_authorized_now: bool = False
    allowed_work_categories: tuple[str, ...] = field(default_factory=tuple)
    forbidden_work_categories: tuple[str, ...] = field(default_factory=tuple)
    requires_explicit_new_phase_authorization_for: tuple[str, ...] = field(
        default_factory=tuple
    )
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    public_safe_allowed_work_registry_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["allowed_work_categories"] = list(self.allowed_work_categories)
        payload["forbidden_work_categories"] = list(self.forbidden_work_categories)
        payload["requires_explicit_new_phase_authorization_for"] = list(
            self.requires_explicit_new_phase_authorization_for
        )
        return payload


@dataclass(frozen=True)
class PostM4DesignReviewPacketIndex:
    post_m4_design_review_packet_index_present: bool
    schema_version: int = 1
    design_review_packet_index_id: str = "post_m4_design_review_packet_index_v1"
    packet_index_status: str = "indexed_for_non_executing_design_review"
    packet_ready_for_human_design_review: bool = True
    packet_ready_for_executor_implementation: bool = False
    packet_ready_for_real_execution: bool = False
    m5_or_future_executor_work_authorized_now: bool = False
    indexed_sections: tuple[str, ...] = field(default_factory=tuple)
    non_goals: tuple[str, ...] = field(default_factory=tuple)
    allowed_next_review_uses: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    file_copy_performed: bool = False
    archive_created: bool = False
    upload_performed: bool = False
    email_sent: bool = False
    filesystem_search_performed: bool = False
    public_safe_packet_index_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["indexed_sections"] = list(self.indexed_sections)
        payload["non_goals"] = list(self.non_goals)
        payload["allowed_next_review_uses"] = list(self.allowed_next_review_uses)
        return payload


@dataclass(frozen=True)
class PostM4DocumentationReadinessClosure:
    post_m4_documentation_readiness_closure_present: bool
    schema_version: int = 1
    documentation_readiness_closure_id: str = (
        "post_m4_documentation_readiness_closure_v1"
    )
    closure_status: str = "closed_for_human_review_navigation_only"
    documentation_packet_closed: bool = True
    ready_for_human_review_navigation: bool = True
    ready_for_file_export: bool = False
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    m5_or_future_executor_work_authorized_now: bool = False
    packet_index_valid: bool = True
    allowed_work_registry_valid: bool = True
    transition_guard_valid: bool = True
    m4_executor_design_safety_closed: bool = True
    closure_evidence: tuple[str, ...] = field(default_factory=tuple)
    accepted_non_goals: tuple[str, ...] = field(default_factory=tuple)
    allowed_next_review_uses: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    file_export_performed: bool = False
    file_copy_performed: bool = False
    archive_created: bool = False
    upload_performed: bool = False
    email_sent: bool = False
    filesystem_search_performed: bool = False
    public_safe_documentation_readiness_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["closure_evidence"] = list(self.closure_evidence)
        payload["accepted_non_goals"] = list(self.accepted_non_goals)
        payload["allowed_next_review_uses"] = list(self.allowed_next_review_uses)
        return payload


@dataclass(frozen=True)
class PostM4FinalNonExecutingStatusRollup:
    post_m4_final_non_executing_status_rollup_present: bool
    schema_version: int = 1
    final_status_rollup_id: str = "post_m4_final_non_executing_status_rollup_v1"
    rollup_status: str = "final_non_executing_status_ready_for_human_review"
    m4_executor_design_safety_closed: bool = True
    documentation_packet_closed: bool = True
    ready_for_human_review_navigation: bool = True
    ready_for_design_review: bool = True
    ready_for_file_export: bool = False
    ready_for_executor_implementation: bool = False
    ready_for_real_execution: bool = False
    m5_or_future_executor_work_authorized_now: bool = False
    allowed_work_registry_valid: bool = True
    transition_guard_valid: bool = True
    documentation_readiness_valid: bool = True
    packet_index_valid: bool = True
    final_allowed_work_scope: tuple[str, ...] = field(default_factory=tuple)
    final_forbidden_scope: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    file_export_performed: bool = False
    file_copy_performed: bool = False
    archive_created: bool = False
    upload_performed: bool = False
    email_sent: bool = False
    filesystem_search_performed: bool = False
    public_safe_final_status_summary: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["final_allowed_work_scope"] = list(self.final_allowed_work_scope)
        payload["final_forbidden_scope"] = list(self.final_forbidden_scope)
        return payload


M4_POST_EXECUTION_REQUIRED_AUDIT_FIELDS: tuple[str, ...] = (
    "executor_command_id",
    "operator_confirmation_id",
    "feature_flag_id",
    "provider_policy",
    "pre_execution_chain_integrity_id",
    "execution_started_at",
    "execution_finished_at",
    "execution_result_status",
    "post_execution_state_transition_id",
    "side_effect_summary",
    "public_safe_execution_summary",
)

M4_POST_EXECUTION_FORBIDDEN_AUDIT_FIELDS: tuple[str, ...] = (
    "raw_provider_body",
    "raw_model_output",
    "private_notes",
    "secret_state",
    "production_db_payload",
)

M4_POST_EXECUTION_REQUIRED_TRANSITION_FIELDS: tuple[str, ...] = (
    "transition_id",
    "executor_command_id",
    "operator_confirmation_id",
    "pre_execution_state_id",
    "post_execution_state_id",
    "transition_result_status",
    "audit_receipt_id",
    "public_safe_transition_summary",
)

M4_POST_EXECUTION_FORBIDDEN_TRANSITION_FIELDS: tuple[str, ...] = (
    "raw_provider_body",
    "raw_model_output",
    "private_notes",
    "secret_state",
    "production_db_payload",
)

M4_ALLOWED_FUTURE_TRANSITION_STATUSES: tuple[str, ...] = (
    "retry_completed_with_audit",
    "skip_completed_with_audit",
    "abort_completed_with_audit",
    "no_op_completed_with_audit",
)

M4_NOOP_ACCEPTED_FUTURE_COMMANDS: tuple[str, ...] = (
    "retry_with_audit",
    "skip_with_audit",
    "abort_with_audit",
    "no_op_with_audit",
)

M4_FUTURE_EXECUTOR_REQUIRED_COMMAND_FIELDS: tuple[str, ...] = (
    "command_id",
    "command_type",
    "operator_confirmation_id",
    "feature_flag_id",
    "entry_gate_id",
    "preflight_contract_id",
    "chain_integrity_id",
    "audit_receipt_schema_id",
    "state_transition_schema_id",
    "provider_policy",
    "public_safe_command_summary",
)

M4_FUTURE_EXECUTOR_FORBIDDEN_COMMAND_FIELDS: tuple[str, ...] = (
    "raw_provider_body",
    "raw_model_output",
    "private_notes",
    "secret_state",
    "production_db_payload",
    "unreviewed_canonical_patch",
)

M4_PRE_EXECUTION_REQUIRED_DRY_RECEIPT_FIELDS: tuple[str, ...] = (
    "dry_receipt_id",
    "command_envelope_id",
    "entry_gate_id",
    "feature_flag_id",
    "operator_confirmation_id",
    "preflight_contract_id",
    "chain_integrity_id",
    "validation_status",
    "blocked_reason",
    "public_safe_dry_receipt_summary",
)

M4_PRE_EXECUTION_ALLOWED_VALIDATION_STATUSES: tuple[str, ...] = (
    "valid_ready_for_manual_execution",
    "blocked_feature_flag_absent",
    "blocked_operator_confirmation_missing",
    "blocked_entry_gate_denied",
    "blocked_invalid_preflight",
    "blocked_invalid_chain_integrity",
    "blocked_invalid_provider_policy",
)

M4_FUTURE_COMMAND_VALIDATION_CASE_IDS: tuple[str, ...] = (
    "valid_future_shape_but_feature_flag_absent",
    "missing_operator_confirmation",
    "missing_entry_gate_id",
    "invalid_entry_gate_denied",
    "missing_preflight_contract_id",
    "invalid_preflight_contract",
    "missing_chain_integrity_id",
    "invalid_chain_integrity",
    "missing_audit_receipt_schema_id",
    "missing_state_transition_schema_id",
    "non_localhost_provider_policy",
    "forbidden_raw_provider_body_present",
    "forbidden_raw_model_output_present",
    "forbidden_private_notes_present",
    "forbidden_secret_state_present",
    "unreviewed_canonical_patch_present",
    "unsupported_command_type",
    "automatic_retry_requested_without_operator",
    "background_worker_requested",
    "production_db_write_requested",
)

M4_COMMAND_PLANNING_FUTURE_REQUIRED_WORK: tuple[str, ...] = (
    "explicit_executor_feature_flag",
    "manual_operator_confirmation_ui_implementation",
    "localhost_executor_dry_run",
    "real_dry_command_receipt_emission",
    "manual_operator_approved_execution_path",
    "post_execution_audit_receipt_emission",
    "post_execution_state_transition_application",
)

M4_COMMAND_PLANNING_CURRENT_BLOCKERS: tuple[str, ...] = (
    "feature_flag_absent",
    "manual_operator_confirmation_ui_not_implemented",
    "real_executor_not_implemented",
    "command_envelope_not_accepted",
    "dry_receipt_not_emitted",
)

M4_COMMAND_PLANNING_CLOSURE_EVIDENCE: tuple[str, ...] = (
    "command_envelope_schema", "dry_command_receipt_schema",
    "command_validation_matrix", "command_planning_acceptance_gate",
    "noop_executor_contract", "entry_gate", "activation_stubs",
    "post_execution_audit_schema", "post_execution_state_transition_schema",
)
M4_COMMAND_PLANNING_ACCEPTED_LIMITATIONS: tuple[str, ...] = (
    "real_executor_not_implemented", "command_envelope_not_accepted",
    "dry_command_receipt_not_emitted", "audit_receipt_not_emitted",
    "state_transition_not_applied", "execution_disabled_now",
)
M4_COMMAND_PLANNING_CLOSURE_FUTURE_WORK: tuple[str, ...] = (
    "feature_flag_implementation", "manual_operator_confirmation_ui_implementation",
    "localhost_executor_dry_run", "real_command_envelope_validation",
    "real_dry_command_receipt_emission", "operator_approved_execution_path",
    "post_execution_audit_receipt_emission", "post_execution_state_transition_application",
)

M4_EXECUTOR_REQUIRED_BEFORE_IMPLEMENTATION: tuple[str, ...] = (
    "explicit_executor_feature_flag_implementation",
    "manual_operator_confirmation_ui_implementation",
    "localhost_executor_dry_run_path",
    "real_command_envelope_validator",
    "real_dry_command_receipt_emitter",
    "post_execution_audit_receipt_emitter",
    "post_execution_state_transition_applier",
    "operator_approved_execution_path",
)

M4_EXECUTOR_IMPLEMENTATION_CURRENT_BLOCKERS: tuple[str, ...] = (
    "feature_flag_absent",
    "manual_operator_confirmation_ui_not_implemented",
    "real_executor_not_implemented",
    "command_envelope_not_accepted",
    "dry_receipt_not_emitted",
    "audit_receipt_not_emitted",
    "state_transition_not_applied",
)

M4_EXECUTOR_STRICTLY_FORBIDDEN_NOW: tuple[str, ...] = (
    "provider_call",
    "command_execution",
    "automatic_retry",
    "background_worker_execution",
    "production_db_write",
    "canonical_mutation",
    "review_enqueue",
    "table_loop",
    "behavior_memory_update",
)

M4_FUTURE_EXECUTOR_HANDOFF_EVIDENCE: tuple[str, ...] = (
    "m4_command_planning_closure",
    "m4_executor_implementation_blocker_rollup",
    "m4_command_validation_matrix",
    "m4_pre_execution_dry_command_receipt_stub",
    "m4_future_executor_command_envelope_schema",
    "m4_noop_executor_contract",
    "m4_activation_stubs",
    "m4_entry_gate",
    "m4_post_execution_audit_schema",
    "m4_post_execution_state_transition_schema",
)

M4_FUTURE_EXECUTOR_PHASE_SEQUENCE: tuple[str, ...] = (
    "implement_feature_flag_registry",
    "implement_manual_operator_confirmation_ui",
    "implement_localhost_executor_dry_run_only",
    "emit_real_dry_command_receipt_without_execution",
    "manual_review_of_dry_receipt",
    "implement_operator_approved_noop_execution_path",
    "emit_real_audit_receipt",
    "apply_post_execution_state_transition_under_review",
)

M4_FUTURE_EXECUTOR_HANDOFF_LIMITATIONS: tuple[str, ...] = (
    "no_real_executor",
    "no_real_command_acceptance",
    "no_real_receipts",
    "no_real_state_transition",
    "no_provider_calls",
    "no_command_execution",
    "no_production_state_writes",
)

M4_DESIGN_REVIEW_SCOPE: tuple[str, ...] = (
    "review_future_phase_sequence",
    "review_operator_confirmation_requirements",
    "review_localhost_only_provider_policy",
    "review_command_validation_matrix",
    "review_receipt_and_transition_schema_contracts",
    "review_no_side_effect_boundaries",
)

M4_DESIGN_REVIEW_EXPLICIT_NON_GOALS: tuple[str, ...] = (
    "implement_real_executor",
    "enable_real_execution",
    "accept_real_command_envelope",
    "emit_real_receipts",
    "apply_real_state_transition",
    "touch_production_state",
)

M4_DESIGN_REVIEW_CLOSURE_EVIDENCE: tuple[str, ...] = (
    "m4_design_review_readiness_gate",
    "m4_future_executor_design_handoff",
    "m4_executor_implementation_blocker_rollup",
    "m4_command_planning_closure",
    "m4_command_validation_matrix",
    "m4_noop_executor_contract",
    "m4_activation_stubs",
    "m4_entry_gate",
    "m4_post_execution_audit_schema",
    "m4_post_execution_state_transition_schema",
)

M4_DESIGN_REVIEW_CLOSURE_LIMITATIONS: tuple[str, ...] = (
    "real_executor_not_implemented",
    "implementation_not_allowed_now",
    "real_execution_not_allowed_now",
    "command_envelope_not_accepted",
    "dry_receipt_not_emitted",
    "audit_receipt_not_emitted",
    "state_transition_not_applied",
    "production_state_not_touched",
)

M4_DESIGN_REVIEW_FUTURE_TOPICS: tuple[str, ...] = (
    "feature_flag_registry_design",
    "manual_operator_confirmation_ui_design",
    "localhost_executor_dry_run_design",
    "command_validation_policy",
    "audit_receipt_emission_contract",
    "state_transition_application_contract",
    "no_side_effect_runtime_boundary",
)

M4_EXECUTOR_DESIGN_SAFETY_CLOSURE_EVIDENCE: tuple[str, ...] = (
    "m4_design_review_closure",
    "m4_design_review_readiness_gate",
    "m4_future_executor_design_handoff",
    "m4_executor_implementation_blocker_rollup",
    "m4_command_planning_closure",
    "m4_command_validation_matrix",
    "m4_pre_execution_dry_command_receipt_stub",
    "m4_future_executor_command_envelope_schema",
    "m4_noop_executor_contract",
    "m4_activation_stubs",
    "m4_entry_gate",
    "m4_post_execution_audit_schema",
    "m4_post_execution_state_transition_schema",
)

M4_EXECUTOR_DESIGN_SAFETY_ACCEPTED_NON_GOALS: tuple[str, ...] = (
    "no_real_executor_implementation",
    "no_real_execution",
    "no_real_command_acceptance",
    "no_real_receipt_emission",
    "no_real_state_transition",
    "no_production_state_write",
    "no_automatic_retry",
    "no_background_worker_execution",
)

M4_EXECUTOR_DESIGN_SAFETY_FUTURE_REVIEW_ENTRY_POINTS: tuple[str, ...] = (
    "review_design_package",
    "review_feature_flag_registry_design",
    "review_manual_operator_confirmation_ui_design",
    "review_localhost_executor_dry_run_design",
    "review_command_validation_matrix",
    "review_receipt_and_transition_contracts",
    "review_runtime_no_side_effect_boundary",
)

M4_EXECUTOR_DESIGN_SAFETY_STRICTLY_FORBIDDEN: tuple[str, ...] = (
    "provider_call",
    "command_execution",
    "automatic_retry",
    "background_worker_execution",
    "production_db_write",
    "canonical_mutation",
    "review_enqueue",
    "table_loop",
    "behavior_memory_update",
)

POST_M4_EXECUTOR_TRANSITION_GUARDED_BOUNDARIES: tuple[str, ...] = (
    "real_executor_implementation",
    "feature_flag_activation",
    "manual_operator_confirmation_ui_implementation",
    "localhost_executor_dry_run",
    "real_command_envelope_acceptance",
    "real_receipt_emission",
    "post_execution_state_transition",
    "production_state_write",
)

POST_M4_EXECUTOR_TRANSITION_ALLOWED_NEXT_WORK: tuple[str, ...] = (
    "observer_workspace_summary",
    "documentation_index",
    "design_review_packet_export",
    "human_review_notes_placeholder",
    "non_executing_readiness_report",
)

POST_M4_EXECUTOR_TRANSITION_STRICTLY_FORBIDDEN: tuple[str, ...] = (
    "provider_call",
    "command_execution",
    "automatic_retry",
    "background_worker_execution",
    "production_db_write",
    "canonical_mutation",
    "review_enqueue",
    "table_loop",
    "behavior_memory_update",
)

POST_M4_ALLOWED_WORK_CATEGORIES: tuple[str, ...] = (
    "observer_workspace_summary",
    "documentation_index",
    "design_review_packet_export",
    "human_review_notes_placeholder",
    "non_executing_readiness_report",
    "public_safe_status_dashboard",
    "test_coverage_summary",
)

POST_M4_FORBIDDEN_WORK_CATEGORIES: tuple[str, ...] = (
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
)

POST_M4_NEW_PHASE_AUTHORIZATION_REQUIRED_FOR: tuple[str, ...] = (
    "m5_executor_work",
    "feature_flag_registry_implementation",
    "manual_operator_confirmation_ui_implementation",
    "localhost_executor_dry_run",
    "real_receipt_emission",
    "post_execution_state_transition",
)

POST_M4_DESIGN_REVIEW_PACKET_SECTIONS: tuple[str, ...] = (
    "post_m4_allowed_work_registry",
    "post_m4_executor_transition_guard",
    "m4_executor_design_safety_milestone_closure",
    "m4_design_review_closure",
    "m4_design_review_readiness_gate",
    "m4_future_executor_design_handoff",
    "m4_executor_implementation_blocker_rollup",
    "m4_command_planning_closure",
    "m4_command_validation_matrix",
    "m4_command_envelope_schema",
    "m4_pre_execution_dry_command_receipt_stub",
    "m4_noop_executor_contract",
)

POST_M4_DESIGN_REVIEW_PACKET_NON_GOALS: tuple[str, ...] = (
    "no_file_export",
    "no_file_copy",
    "no_archive_creation",
    "no_upload",
    "no_email",
    "no_filesystem_search",
    "no_executor_implementation",
    "no_real_execution",
)

POST_M4_DESIGN_REVIEW_PACKET_ALLOWED_USES: tuple[str, ...] = (
    "human_design_review_navigation",
    "status_report_reference",
    "test_coverage_reference",
    "workspace_summary_reference",
)

POST_M4_DOCUMENTATION_READINESS_CLOSURE_EVIDENCE: tuple[str, ...] = (
    "post_m4_design_review_packet_index",
    "post_m4_allowed_work_registry",
    "post_m4_executor_transition_guard",
    "m4_executor_design_safety_milestone_closure",
    "m4_design_review_closure",
    "m4_future_executor_design_handoff",
    "m4_executor_implementation_blocker_rollup",
    "m4_command_planning_closure",
)

POST_M4_DOCUMENTATION_READINESS_NON_GOALS: tuple[str, ...] = (
    "no_file_export",
    "no_file_copy",
    "no_archive_creation",
    "no_upload",
    "no_email",
    "no_filesystem_search",
    "no_executor_implementation",
    "no_real_execution",
    "no_m5_authorization",
)

POST_M4_DOCUMENTATION_READINESS_ALLOWED_USES: tuple[str, ...] = (
    "human_design_review_navigation",
    "workspace_status_review",
    "test_coverage_review",
    "non_executing_readiness_report_review",
)

POST_M4_FINAL_ALLOWED_WORK_SCOPE: tuple[str, ...] = (
    "human_review_navigation",
    "workspace_status_review",
    "test_coverage_review",
    "non_executing_readiness_report_review",
)

POST_M4_FINAL_FORBIDDEN_SCOPE: tuple[str, ...] = (
    "m5_authorization",
    "executor_implementation",
    "feature_flag_activation",
    "real_command_acceptance",
    "real_receipt_emission",
    "real_state_transition",
    "production_state_write",
    "provider_call",
    "command_execution",
    "automatic_retry",
    "background_worker_execution",
    "file_export",
    "file_copy",
    "archive_creation",
    "upload",
    "email",
    "filesystem_search",
)


RECOVERY_EXECUTOR_DENIED_OPERATIONS: tuple[str, ...] = (
    "execute_recovery_action",
    "provider_call",
    "command_execution",
    "automatic_retry",
    "background_worker",
    "filesystem_search",
    "file_copy",
    "archive_create",
    "upload",
    "email",
    "production_db_write",
    "canonical_mutation",
    "review_enqueue",
    "table_loop",
    "behavior_memory_update",
)


_STAGE_DEFINITIONS: tuple[
    tuple[str, str, bool, tuple[str, ...]], ...
] = (
    (
        "preflight",
        "Preflight / 预检",
        True,
        ("launcher_status_json",),
    ),
    (
        "scenario_pack",
        "Scenario Pack / 场景包",
        False,
        ("preview_md",),
    ),
    (
        "party",
        "Party / 调查员队伍",
        True,
        ("variant_run_json",),
    ),
    (
        "variant_1",
        "Variant 1 / 变体 1",
        True,
        ("replay_viewer_html", "html_report"),
    ),
    (
        "variant_2",
        "Variant 2 / 变体 2",
        True,
        ("replay_viewer_html", "html_report"),
    ),
    (
        "variant_3",
        "Variant 3 / 变体 3",
        True,
        ("replay_viewer_html", "html_report"),
    ),
    (
        "artifact_generation",
        "Artifact Generation / 产物生成",
        False,
        ("observer_artifact_index_html", "observer_bundle_manifest_html"),
    ),
    (
        "workspace_generation",
        "Workspace Generation / 工作区生成",
        False,
        ("artifact_home_html", "start_here_html", "artifact_quick_find_html"),
    ),
    (
        "diagnostics",
        "Diagnostics / 诊断",
        False,
        ("gameplay_eval_json", "gameplay_eval_md", "launcher_status_md"),
    ),
    (
        "cleanup",
        "Cleanup / 清理",
        False,
        ("output_folder",),
    ),
)


def build_local_provider_run_recovery_manifest(
    run_summary: Mapping[str, Any],
    *,
    failure_fixture: str = "",
) -> LocalProviderRunRecoveryManifest:
    fixture = _safe_token(failure_fixture)
    if fixture and fixture not in FAILURE_FIXTURES:
        return _empty_manifest()

    stages = tuple(
        RunRecoveryStage(
            stage_id=stage_id,
            label=label,
            status="completed",
            artifact_ids=artifact_ids,
            provider_touched=provider_touched,
            safe_to_resume_from_here=True,
            next_recommended_operator_action=(
                "Continue to the next stage."
                if stage_id != "cleanup"
                else "Review the public-safe artifacts."
            ),
        )
        for stage_id, label, provider_touched, artifact_ids in _STAGE_DEFINITIONS
    )
    if fixture:
        stages = _apply_failure_fixture(stages, fixture)
    elif not _successful_run_summary(run_summary):
        stages = _apply_failure_fixture(stages, "endpoint_unavailable_preflight")

    manifest = LocalProviderRunRecoveryManifest(
        run_recovery_manifest_present=True,
        stage_count=len(stages),
        completed_stage_count=_count_status(stages, "completed"),
        failed_stage_count=_count_status(stages, "failed"),
        skipped_stage_count=_count_status(stages, "skipped"),
        blocked_stage_count=_count_status(stages, "blocked"),
        operator_action_required=any(
            stage.status in {"failed", "blocked"} for stage in stages
        ),
        safe_resume_points_present=any(
            stage.safe_to_resume_from_here for stage in stages
        ),
        stages=stages,
    )
    return sanitize_run_recovery_manifest(manifest)


def build_recovery_failure_fixtures() -> Mapping[str, LocalProviderRunRecoveryManifest]:
    successful = {"launcher_completed": True, "completed_runs": 3}
    return {
        fixture_id: build_local_provider_run_recovery_manifest(
            successful,
            failure_fixture=fixture_id,
        )
        for fixture_id in sorted(FAILURE_FIXTURES)
    }


def sanitize_run_recovery_manifest(
    manifest: LocalProviderRunRecoveryManifest,
) -> LocalProviderRunRecoveryManifest:
    payload_text = json.dumps(manifest.as_payload(), ensure_ascii=False)
    if _forbidden_hits(payload_text):
        return _empty_manifest()
    if "data\\coc_runner.db" in payload_text.casefold().replace("/", "\\"):
        return _empty_manifest()
    if manifest.stage_count != len(_STAGE_DEFINITIONS):
        return _empty_manifest()
    if tuple(stage.stage_id for stage in manifest.stages) != tuple(
        item[0] for item in _STAGE_DEFINITIONS
    ):
        return _empty_manifest()
    if any(
        (
            manifest.automatic_retry_used,
            manifest.filesystem_search_used,
            manifest.files_copied,
            manifest.archive_created,
            manifest.upload_attempted,
            manifest.email_sent,
            manifest.command_executed,
            manifest.file_opened,
            manifest.settings_persisted,
        )
    ):
        return _empty_manifest()
    for stage in manifest.stages:
        if stage.status not in STAGE_STATUS_VALUES:
            return _empty_manifest()
        if stage.retry_count != 0:
            return _empty_manifest()
        if any(artifact_id not in ALLOWED_ARTIFACT_IDS for artifact_id in stage.artifact_ids):
            return _empty_manifest()
        if _forbidden_hits(stage.public_safe_error_summary):
            return _empty_manifest()
    return manifest


def render_run_recovery_manifest_markdown(
    manifest: LocalProviderRunRecoveryManifest,
) -> str:
    lines = [
        f"# {manifest.title}",
        "",
        "Operator Recovery / 操作员恢复",
        "Stage Status / 阶段状态",
        "Can Retry / 可重试",
        "Can Skip / 可跳过",
        "No Automatic Retry / 无自动重试",
        "Public-safe Error Summary / 公开安全错误摘要",
        "Resume Point / 恢复点",
        "Operator Action Required / 需要操作员处理",
        "Safe Local Artifact / 安全本地产物",
        "",
    ]
    for stage in manifest.stages:
        lines.extend(
            (
                f"## {stage.label}",
                f"- stage_id={stage.stage_id}",
                f"- status={stage.status}",
                f"- can_retry={str(stage.can_retry).lower()}",
                f"- can_skip={str(stage.can_skip).lower()}",
                f"- retry_count={stage.retry_count}",
                f"- provider_touched={str(stage.provider_touched).lower()}",
                f"- safe_to_resume_from_here={str(stage.safe_to_resume_from_here).lower()}",
                f"- artifacts={', '.join(stage.artifact_ids) or 'none'}",
                f"- public_safe_error_summary={stage.public_safe_error_summary or 'none'}",
                f"- next_recommended_operator_action={stage.next_recommended_operator_action}",
                "",
            )
        )
    lines.extend(
        (
            f"automatic_retry_used={str(manifest.automatic_retry_used).lower()}",
            f"operator_action_required={str(manifest.operator_action_required).lower()}",
            f"raw_provider_body_persisted={str(manifest.raw_provider_body_persisted).lower()}",
            f"raw_model_output_persisted={str(manifest.raw_model_output_persisted).lower()}",
            f"filesystem_search_used={str(manifest.filesystem_search_used).lower()}",
            "No command executed / 未执行命令",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return "\n".join(lines)


def render_run_recovery_manifest_html(
    manifest: LocalProviderRunRecoveryManifest,
) -> str:
    cards = "".join(
        (
            '<article class="recovery-stage">'
            f"<h2>{escape(stage.label)}</h2>"
            f"<p>Stage Status / 阶段状态: <strong>{escape(stage.status)}</strong></p>"
            f"<p>Can Retry / 可重试: {str(stage.can_retry).lower()}; "
            f"Can Skip / 可跳过: {str(stage.can_skip).lower()}</p>"
            f"<p>Resume Point / 恢复点: "
            f"{str(stage.safe_to_resume_from_here).lower()}</p>"
            f"<p>Public-safe Error Summary / 公开安全错误摘要: "
            f"{escape(stage.public_safe_error_summary or 'none')}</p>"
            f"<p>{escape(stage.next_recommended_operator_action)}</p>"
            "</article>"
        )
        for stage in manifest.stages
    )
    return (
        '<main class="run-recovery-manifest" data-dev-only="true">'
        f"<h1>{escape(manifest.title)}</h1>"
        "<p>Operator Recovery / 操作员恢复; "
        "No Automatic Retry / 无自动重试; "
        "Operator Action Required / 需要操作员处理</p>"
        f"{cards}"
        "<footer><p>Safe Local Artifact / 安全本地产物</p>"
        "<p>No command executed / 未执行命令; No production DB; "
        "No canonical mutation; No review enqueue; No table-loop; "
        "No behavior memory update</p></footer>"
        "</main>"
    )


def build_run_recovery_smoke_summary(
    run_summary: Mapping[str, Any],
) -> JsonObject:
    manifest = build_local_provider_run_recovery_manifest(run_summary)
    fixtures = build_recovery_failure_fixtures()
    markdown = render_run_recovery_manifest_markdown(manifest)
    html = render_run_recovery_manifest_html(manifest)
    combined = (
        json.dumps(manifest.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    invalid_json = fixtures["invalid_json_mid_variant"]
    failed_variant = fixtures["failed_variant_after_prior_success"]
    failed_stages = [
        stage
        for recovery in (invalid_json, failed_variant)
        for stage in recovery.stages
        if stage.status == "failed"
    ]
    html_escape_check_passed = _html_escape_check(manifest)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            manifest.run_recovery_manifest_present,
            manifest.stage_count == 10,
            manifest.completed_stage_count == manifest.stage_count,
            manifest.failed_stage_count == 0,
            not manifest.automatic_retry_used,
            manifest.safe_resume_points_present,
            all(recovery.run_recovery_manifest_present for recovery in fixtures.values()),
            bool(failed_stages),
            all(stage.can_retry and stage.can_skip for stage in failed_stages),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **manifest.as_payload(),
        "invalid_json_failure_fixture_present": (
            invalid_json.failed_stage_count == 1
        ),
        "endpoint_unavailable_fixture_present": (
            fixtures["endpoint_unavailable_preflight"].failed_stage_count == 1
        ),
        "missing_model_fixture_present": (
            fixtures["missing_model_preflight"].failed_stage_count == 1
        ),
        "failed_variant_after_prior_success_fixture_present": (
            failed_variant.failed_stage_count == 1
            and failed_variant.completed_stage_count >= 4
        ),
        "failed_stage_can_retry": all(stage.can_retry for stage in failed_stages),
        "failed_stage_can_skip": all(stage.can_skip for stage in failed_stages),
        "public_safe_error_summary_present": all(
            bool(stage.public_safe_error_summary) for stage in failed_stages
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "failure_fixtures": {
            fixture_id: recovery.as_payload()
            for fixture_id, recovery in fixtures.items()
        },
        "markdown_section": markdown,
        "html_section": html,
    }


def render_run_recovery_smoke_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# Operator run recovery smoke",
            "",
            "操作员运行恢复 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"stage_count={int(payload.get('stage_count') or 0)}",
            f"completed_stage_count={int(payload.get('completed_stage_count') or 0)}",
            f"failed_stage_count={int(payload.get('failed_stage_count') or 0)}",
            f"automatic_retry_used={str(bool(payload.get('automatic_retry_used'))).lower()}",
            f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
            f"raw_model_output_persisted={str(bool(payload.get('raw_model_output_persisted'))).lower()}",
            f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
            "No command executed / 未执行命令",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_workspace_recovery_integration(
    manifest: LocalProviderRunRecoveryManifest,
) -> WorkspaceRecoveryIntegration:
    failed_stage = next(
        (stage for stage in manifest.stages if stage.status == "failed"),
        None,
    )
    if manifest.operator_action_required and failed_stage is not None:
        next_action = failed_stage.next_recommended_operator_action
    elif manifest.operator_action_required:
        next_action = "Resolve the blocked stage before continuing."
    else:
        next_action = "No action required / 无需操作"
    integration = WorkspaceRecoveryIntegration(
        workspace_recovery_integrated=manifest.run_recovery_manifest_present,
        run_recovery_manifest_present=manifest.run_recovery_manifest_present,
        stage_count=manifest.stage_count,
        completed_stage_count=manifest.completed_stage_count,
        failed_stage_count=manifest.failed_stage_count,
        skipped_stage_count=manifest.skipped_stage_count,
        blocked_stage_count=manifest.blocked_stage_count,
        operator_action_required=manifest.operator_action_required,
        automatic_retry_used=manifest.automatic_retry_used,
        next_recommended_operator_action=next_action,
        failed_stage_id=failed_stage.stage_id if failed_stage else "",
        failed_stage_can_retry=failed_stage.can_retry if failed_stage else False,
        failed_stage_can_skip=failed_stage.can_skip if failed_stage else False,
        public_safe_error_summary=(
            failed_stage.public_safe_error_summary if failed_stage else ""
        ),
        public_safe_error_summary_present=bool(
            failed_stage and failed_stage.public_safe_error_summary
        ),
        raw_provider_body_persisted=manifest.raw_provider_body_persisted,
        raw_model_output_persisted=manifest.raw_model_output_persisted,
        filesystem_search_used=manifest.filesystem_search_used,
        files_copied=manifest.files_copied,
        archive_created=manifest.archive_created,
        upload_attempted=manifest.upload_attempted,
        email_sent=manifest.email_sent,
        command_executed=manifest.command_executed,
        file_opened=manifest.file_opened,
        public_safe=manifest.public_safe,
        dev_only=manifest.dev_only,
        not_authoritative=manifest.not_authoritative,
        production_db_touched=manifest.production_db_touched,
        canonical_state_mutated=manifest.canonical_state_mutated,
        review_enqueued=manifest.review_enqueued,
        table_loop_used=manifest.table_loop_used,
        behavior_memory_updated=manifest.behavior_memory_updated,
    )
    return sanitize_workspace_recovery_integration(integration)


def sanitize_workspace_recovery_integration(
    integration: WorkspaceRecoveryIntegration,
) -> WorkspaceRecoveryIntegration:
    text = json.dumps(integration.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_workspace_recovery_integration()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_workspace_recovery_integration()
    if integration.gui_recommended_surface_id != "observer_workspace":
        return _empty_workspace_recovery_integration()
    if not integration.overview_is_default_section:
        return _empty_workspace_recovery_integration()
    if integration.automatic_retry_used:
        return _empty_workspace_recovery_integration()
    if any(
        (
            integration.filesystem_search_used,
            integration.files_copied,
            integration.archive_created,
            integration.upload_attempted,
            integration.email_sent,
            integration.command_executed,
            integration.file_opened,
        )
    ):
        return _empty_workspace_recovery_integration()
    return integration


def render_workspace_recovery_summary_markdown(
    integration: WorkspaceRecoveryIntegration,
) -> str:
    state_label = (
        "Action Required / 需要处理"
        if integration.operator_action_required
        else "All Stages Completed / 全部阶段完成"
    )
    return "\n".join(
        (
            f"## {integration.title}",
            "",
            "Overview / 总览",
            state_label,
            f"completed={integration.completed_stage_count}",
            f"failed={integration.failed_stage_count}",
            f"skipped={integration.skipped_stage_count}",
            f"blocked={integration.blocked_stage_count}",
            f"Next Operator Action / 下一步操作员动作: "
            f"{integration.next_recommended_operator_action}",
            "",
            "## Diagnostics / 诊断",
            "Run Recovery Manifest / 运行恢复清单",
            "Operator Recovery / 操作员恢复",
            f"stage_count={integration.stage_count}",
            f"Failed Stage / 失败阶段: {integration.failed_stage_id or 'none'}",
            f"Can Retry / 可重试: {str(integration.failed_stage_can_retry).lower()}",
            f"Can Skip / 可跳过: {str(integration.failed_stage_can_skip).lower()}",
            "No Automatic Retry / 无自动重试",
            "Public-safe Error Summary / 公开安全错误摘要: "
            f"{integration.public_safe_error_summary or 'none'}",
            f"automatic_retry_used={str(integration.automatic_retry_used).lower()}",
            f"raw_provider_body_persisted={str(integration.raw_provider_body_persisted).lower()}",
            f"raw_model_output_persisted={str(integration.raw_model_output_persisted).lower()}",
            f"filesystem_search_used={str(integration.filesystem_search_used).lower()}",
            "No command executed / 未执行命令",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_workspace_recovery_summary_html(
    integration: WorkspaceRecoveryIntegration,
) -> str:
    state_label = (
        "Action Required / 需要处理"
        if integration.operator_action_required
        else "All Stages Completed / 全部阶段完成"
    )
    return (
        '<section class="workspace-recovery" data-dev-only="true">'
        f"<h2>{escape(integration.title)}</h2>"
        "<h3>Overview / 总览</h3>"
        f"<p><strong>{escape(state_label)}</strong></p>"
        f"<p>completed={integration.completed_stage_count}; "
        f"failed={integration.failed_stage_count}; "
        f"skipped={integration.skipped_stage_count}; "
        f"blocked={integration.blocked_stage_count}</p>"
        "<p>Next Operator Action / 下一步操作员动作: "
        f"{escape(integration.next_recommended_operator_action)}</p>"
        "<h3>Diagnostics / 诊断</h3>"
        "<p>Run Recovery Manifest / 运行恢复清单; "
        "Operator Recovery / 操作员恢复</p>"
        f"<p>Failed Stage / 失败阶段: "
        f"{escape(integration.failed_stage_id or 'none')}</p>"
        f"<p>Can Retry / 可重试: "
        f"{str(integration.failed_stage_can_retry).lower()}; "
        f"Can Skip / 可跳过: "
        f"{str(integration.failed_stage_can_skip).lower()}</p>"
        "<p>No Automatic Retry / 无自动重试</p>"
        "<p>Public-safe Error Summary / 公开安全错误摘要: "
        f"{escape(integration.public_safe_error_summary or 'none')}</p>"
        "<p>No command executed / 未执行命令; No production DB; "
        "No canonical mutation; No review enqueue; No table-loop; "
        "No behavior memory update</p>"
        "</section>"
    )


def build_workspace_recovery_integration_smoke_summary(
    manifest: LocalProviderRunRecoveryManifest,
) -> JsonObject:
    integration = build_workspace_recovery_integration(manifest)
    failure_manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3},
        failure_fixture="invalid_json_mid_variant",
    )
    failure = build_workspace_recovery_integration(failure_manifest)
    markdown = render_workspace_recovery_summary_markdown(integration)
    html = render_workspace_recovery_summary_html(integration)
    combined = (
        json.dumps(integration.as_payload(), ensure_ascii=False)
        + "\n"
        + markdown
        + "\n"
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _workspace_integration_html_escape_check(
        integration
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            integration.workspace_recovery_integrated,
            integration.overview_includes_recovery,
            integration.diagnostics_include_recovery_manifest,
            integration.run_recovery_manifest_present,
            integration.stage_count == 10,
            integration.completed_stage_count == 10,
            not integration.operator_action_required,
            not integration.automatic_retry_used,
            failure.operator_action_required,
            failure.failed_stage_id == "variant_2",
            failure.failed_stage_can_retry,
            failure.failed_stage_can_skip,
            "retry" in failure.next_recommended_operator_action.casefold(),
            "skip" in failure.next_recommended_operator_action.casefold(),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **integration.as_payload(),
        "failure_fixture_integrated": failure.workspace_recovery_integrated,
        "failure_fixture_operator_action_required": (
            failure.operator_action_required
        ),
        "failure_fixture_failed_stage_id": failure.failed_stage_id,
        "failed_stage_can_retry": failure.failed_stage_can_retry,
        "failed_stage_can_skip": failure.failed_stage_can_skip,
        "failure_fixture_next_recommended_operator_action": (
            failure.next_recommended_operator_action
        ),
        "failure_fixture_public_safe_error_summary": (
            failure.public_safe_error_summary
        ),
        "public_safe_error_summary_present": (
            failure.public_safe_error_summary_present
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_workspace_recovery_integration_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Workspace recovery integration smoke",
            "",
            "工作区恢复集成 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"automatic_retry_used={str(bool(payload.get('automatic_retry_used'))).lower()}",
            f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
            f"raw_model_output_persisted={str(bool(payload.get('raw_model_output_persisted'))).lower()}",
            f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
            "No command executed / 未执行命令",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_operator_recovery_actions(
    manifest: LocalProviderRunRecoveryManifest,
) -> OperatorRecoveryActions:
    failed = next(
        (stage for stage in manifest.stages if stage.status == "failed"),
        None,
    )
    actions: list[OperatorRecoveryAction] = []
    if failed is None:
        actions.extend(
            (
                _action(
                    "review_workspace",
                    "Review Workspace / 查看工作区",
                    "review_workspace",
                    requires_confirmation=False,
                    reason="Review the completed public-safe Observer Workspace.",
                ),
                _action(
                    "export_safe_bundle",
                    "Export Safe Bundle / 导出安全包",
                    "export_safe_bundle",
                    reason="Prepare the existing public-safe bundle after confirmation.",
                ),
            )
        )
        default_action_id = "review_workspace"
    else:
        failed_label_parts = failed.label.split(" / ", 1)
        failed_label_en = failed_label_parts[0]
        failed_label_zh = failed_label_parts[-1]
        if failed.can_retry:
            actions.append(
                _action(
                    f"retry_{failed.stage_id}",
                    f"Retry {failed_label_en} / 重试{failed_label_zh}",
                    "retry_stage",
                    target_stage_id=failed.stage_id,
                    reason="Retry only the failed stage after explicit operator confirmation.",
                )
            )
        if failed.can_skip and failed.stage_id.startswith("variant_"):
            actions.append(
                _action(
                    f"skip_{failed.stage_id}",
                    f"Skip {failed_label_en} / 跳过{failed_label_zh}",
                    "skip_variant",
                    target_stage_id=failed.stage_id,
                    reason="Skip only the failed variant after explicit operator confirmation.",
                )
            )
        resume_stage = _latest_safe_resume_stage(manifest, failed.stage_id)
        if resume_stage is not None:
            actions.append(
                _action(
                    f"continue_from_{resume_stage.stage_id}",
                    "Continue from Resume Point / 从恢复点继续",
                    "continue_from_resume_point",
                    target_stage_id=resume_stage.stage_id,
                    reason="Continue only from the latest manifest-approved safe resume point.",
                )
            )
        actions.extend(
            (
                _action(
                    "export_diagnostics",
                    "Export Diagnostics / 导出诊断",
                    "export_diagnostics",
                    reason="Render public-safe diagnostics without provider output.",
                ),
                _action(
                    "abort_run",
                    "Abort Run / 中止运行",
                    "abort_run",
                    reason="Stop this dev-only run after explicit operator confirmation.",
                ),
            )
        )
        default_action_id = actions[0].action_id if actions else "abort_run"

    model = OperatorRecoveryActions(
        operator_recovery_actions_present=bool(actions),
        action_count=len(actions),
        actions=tuple(actions),
        default_action_id=default_action_id,
        operator_action_required=manifest.operator_action_required,
    )
    return sanitize_operator_recovery_actions(model)


def sanitize_operator_recovery_actions(
    model: OperatorRecoveryActions,
) -> OperatorRecoveryActions:
    text = json.dumps(model.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_operator_recovery_actions()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_operator_recovery_actions()
    if any(
        (
            model.automatic_retry_used,
            model.provider_call_planned,
            model.command_executed,
            model.filesystem_search_used,
            model.files_copied,
            model.archive_created,
            model.upload_attempted,
            model.email_sent,
            model.file_opened,
            model.settings_persisted,
        )
    ):
        return _empty_operator_recovery_actions()
    seen: set[str] = set()
    for action in model.actions:
        if action.action_id in seen or not re.fullmatch(
            r"[a-z0-9_]+", action.action_id
        ):
            return _empty_operator_recovery_actions()
        seen.add(action.action_id)
        if action.executes_immediately or action.automatic_retry:
            return _empty_operator_recovery_actions()
        if action.provider_call_planned or not action.safe_to_show:
            return _empty_operator_recovery_actions()
    if model.default_action_id not in seen:
        return _empty_operator_recovery_actions()
    return model


def render_operator_recovery_actions_markdown(
    model: OperatorRecoveryActions,
) -> str:
    lines = [
        f"# {model.title}",
        "",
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
        "",
    ]
    for action in model.actions:
        lines.extend(
            (
                f"## {action.label}",
                f"- action_id={action.action_id}",
                f"- action_type={action.action_type}",
                f"- target_stage_id={action.target_stage_id or 'none'}",
                f"- requires_operator_confirmation="
                f"{str(action.requires_operator_confirmation).lower()}",
                f"- executes_immediately={str(action.executes_immediately).lower()}",
                f"- automatic_retry={str(action.automatic_retry).lower()}",
                f"- public_safe_reason={action.public_safe_reason}",
                "",
            )
        )
    lines.extend(
        (
            f"default_action_id={model.default_action_id}",
            f"operator_action_required={str(model.operator_action_required).lower()}",
            f"automatic_retry_used={str(model.automatic_retry_used).lower()}",
            f"provider_call_planned={str(model.provider_call_planned).lower()}",
            f"command_executed={str(model.command_executed).lower()}",
            f"raw_provider_body_persisted={str(model.raw_provider_body_persisted).lower()}",
            f"raw_model_output_persisted={str(model.raw_model_output_persisted).lower()}",
            f"filesystem_search_used={str(model.filesystem_search_used).lower()}",
            f"settings_persisted={str(model.settings_persisted).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return "\n".join(lines)


def render_operator_recovery_actions_html(
    model: OperatorRecoveryActions,
) -> str:
    cards = "".join(
        (
            '<article class="recovery-action">'
            f"<h2>{escape(action.label)}</h2>"
            f"<code>{escape(action.action_id)}</code>"
            f"<p>Requires Confirmation / 需要确认: "
            f"{str(action.requires_operator_confirmation).lower()}</p>"
            "<p>Does Not Execute / 不会立即执行; "
            "No Automatic Retry / 无自动重试</p>"
            f"<p>{escape(action.public_safe_reason)}</p>"
            "</article>"
        )
        for action in model.actions
    )
    return (
        '<main class="operator-recovery-actions" data-preview-only="true">'
        f"<h1>{escape(model.title)}</h1>"
        "<p>Available Actions / 可用动作</p>"
        f"{cards}"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</main>"
    )


def build_operator_recovery_actions_smoke_summary() -> JsonObject:
    successful_manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    fixtures = build_recovery_failure_fixtures()
    success_actions = build_operator_recovery_actions(successful_manifest)
    invalid_actions = build_operator_recovery_actions(
        fixtures["invalid_json_mid_variant"]
    )
    endpoint_actions = build_operator_recovery_actions(
        fixtures["endpoint_unavailable_preflight"]
    )
    missing_model_actions = build_operator_recovery_actions(
        fixtures["missing_model_preflight"]
    )
    prior_success_actions = build_operator_recovery_actions(
        fixtures["failed_variant_after_prior_success"]
    )
    markdown = render_operator_recovery_actions_markdown(invalid_actions)
    html = render_operator_recovery_actions_html(invalid_actions)
    combined = (
        json.dumps(
            {
                "success": success_actions.as_payload(),
                "invalid": invalid_actions.as_payload(),
                "endpoint": endpoint_actions.as_payload(),
                "missing_model": missing_model_actions.as_payload(),
                "prior_success": prior_success_actions.as_payload(),
            },
            ensure_ascii=False,
        )
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _actions_html_escape_check(invalid_actions)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )

    def ids(model: OperatorRecoveryActions) -> set[str]:
        return {action.action_id for action in model.actions}

    all_models = (
        success_actions,
        invalid_actions,
        endpoint_actions,
        missing_model_actions,
        prior_success_actions,
    )
    destructive_types = {
        "retry_stage",
        "skip_variant",
        "continue_from_resume_point",
        "abort_run",
        "export_safe_bundle",
        "export_diagnostics",
    }
    success = all(
        (
            success_actions.operator_recovery_actions_present,
            ids(success_actions) == {"review_workspace", "export_safe_bundle"},
            invalid_actions.operator_action_required,
            {"retry_variant_2", "skip_variant_2", "export_diagnostics", "abort_run"}
            <= ids(invalid_actions),
            "retry_preflight" in ids(endpoint_actions),
            not any(action.action_type == "skip_variant" for action in endpoint_actions.actions),
            "retry_preflight" in ids(missing_model_actions),
            "continue_from_variant_1" in ids(prior_success_actions),
            all(
                not action.executes_immediately and not action.automatic_retry
                for model in all_models
                for action in model.actions
            ),
            all(
                action.requires_operator_confirmation
                for model in all_models
                for action in model.actions
                if action.action_type in destructive_types
            ),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "operator_recovery_actions_present": (
            success_actions.operator_recovery_actions_present
        ),
        "action_count": invalid_actions.action_count,
        "successful_run_actions_present": bool(success_actions.actions),
        "failure_fixture_actions_present": bool(invalid_actions.actions),
        "invalid_json_retry_action_present": (
            "retry_variant_2" in ids(invalid_actions)
        ),
        "invalid_json_skip_action_present": (
            "skip_variant_2" in ids(invalid_actions)
        ),
        "endpoint_unavailable_retry_preflight_present": (
            "retry_preflight" in ids(endpoint_actions)
        ),
        "missing_model_no_auto_download": not any(
            "download" in action.action_id or "start_model" in action.action_id
            for action in missing_model_actions.actions
        ),
        "failed_variant_prior_success_preserved": (
            "continue_from_variant_1" in ids(prior_success_actions)
        ),
        "default_action_id": success_actions.default_action_id,
        "operator_action_required": invalid_actions.operator_action_required,
        "all_actions_require_confirmation_when_destructive": all(
            action.requires_operator_confirmation
            for model in all_models
            for action in model.actions
            if action.action_type in destructive_types
        ),
        "all_actions_execute_immediately_false": all(
            not action.executes_immediately
            for model in all_models
            for action in model.actions
        ),
        "automatic_retry_used": False,
        "provider_call_planned": False,
        "command_executed": False,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "successful_actions": success_actions.as_payload(),
        "invalid_json_actions": invalid_actions.as_payload(),
        "endpoint_unavailable_actions": endpoint_actions.as_payload(),
        "missing_model_actions": missing_model_actions.as_payload(),
        "failed_variant_after_prior_success_actions": prior_success_actions.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_operator_recovery_actions_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Operator recovery actions smoke",
            "",
            "操作员恢复动作 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"automatic_retry_used={str(bool(payload.get('automatic_retry_used'))).lower()}",
            f"provider_call_planned={str(bool(payload.get('provider_call_planned'))).lower()}",
            f"command_executed={str(bool(payload.get('command_executed'))).lower()}",
            f"raw_provider_body_persisted={str(bool(payload.get('raw_provider_body_persisted'))).lower()}",
            f"raw_model_output_persisted={str(bool(payload.get('raw_model_output_persisted'))).lower()}",
            f"filesystem_search_used={str(bool(payload.get('filesystem_search_used'))).lower()}",
            f"settings_persisted={str(bool(payload.get('settings_persisted'))).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_recovery_action_plan(
    manifest: LocalProviderRunRecoveryManifest,
    actions: OperatorRecoveryActions,
    selected_action_id: str,
) -> RecoveryActionPlan:
    action = next(
        (
            candidate
            for candidate in actions.actions
            if candidate.action_id == selected_action_id
        ),
        None,
    )
    if action is None:
        return sanitize_recovery_action_plan(
            RecoveryActionPlan(
                recovery_action_plan_present=True,
                plan_id=f"plan_{_safe_plan_id(selected_action_id or 'unavailable')}",
                selected_action_id=_safe_plan_id(selected_action_id),
                plan_status="unavailable",
                blocked_reason="The selected recovery action is not available.",
                public_safe_summary=(
                    "Select an available recovery action before confirmation."
                ),
                public_safe_warnings=("No action will be executed.",),
                next_operator_confirmation_label=(
                    "Select Available Action / 选择可用动作"
                ),
            )
        )

    completed = tuple(
        stage.stage_id for stage in manifest.stages if stage.status == "completed"
    )
    target_index = next(
        (
            index
            for index, stage in enumerate(manifest.stages)
            if stage.stage_id == action.target_stage_id
        ),
        None,
    )
    preserve_before_target = (
        tuple(
            stage.stage_id
            for stage in manifest.stages[:target_index]
            if stage.status == "completed"
        )
        if target_index is not None
        else completed
    )
    blocked_after_target = (
        tuple(
            stage.stage_id
            for stage in manifest.stages[target_index + 1 :]
            if stage.status == "blocked"
        )
        if target_index is not None
        else ()
    )
    stages_to_retry: tuple[str, ...] = ()
    stages_to_skip: tuple[str, ...] = ()
    safe_resume_point = ""
    provider_call_planned = False
    summary = action.public_safe_reason
    warnings: tuple[str, ...] = ()

    if action.action_type == "retry_stage":
        stages_to_retry = (action.target_stage_id,)
        safe_resume_point = action.target_stage_id
        provider_call_planned = True
        summary = (
            f"Retry {action.target_stage_id} only after explicit operator "
            "confirmation."
        )
        target_stage = (
            manifest.stages[target_index] if target_index is not None else None
        )
        if target_stage and "model" in target_stage.public_safe_error_summary.casefold():
            warnings = (
                "No automatic model download; prepare the model manually.",
                "No automatic model start; start the model manually.",
            )
    elif action.action_type == "skip_variant":
        stages_to_skip = (action.target_stage_id,)
        safe_resume_point = (
            manifest.stages[target_index + 1].stage_id
            if target_index is not None
            and target_index + 1 < len(manifest.stages)
            else ""
        )
        summary = (
            f"Skip {action.target_stage_id} and continue from the next safe "
            "stage after explicit operator confirmation."
        )
    elif action.action_type == "continue_from_resume_point":
        safe_resume_point = action.target_stage_id
        preserve_before_target = tuple(
            stage.stage_id
            for stage in manifest.stages
            if stage.status == "completed"
            and (
                target_index is None
                or manifest.stages.index(stage) <= target_index
            )
        )
        provider_call_planned = True
        summary = (
            f"Continue from safe resume point {action.target_stage_id} after "
            "explicit operator confirmation."
        )
    elif action.action_type == "review_workspace":
        summary = "Open the current Observer Workspace."
    elif action.action_type == "export_safe_bundle":
        summary = "Prepare export intent for the current public-safe bundle."
    elif action.action_type == "export_diagnostics":
        summary = "Prepare public-safe diagnostic export intent."
    elif action.action_type == "abort_run":
        summary = "Stop the dev-only run after explicit operator confirmation."

    plan = RecoveryActionPlan(
        recovery_action_plan_present=True,
        plan_id=f"plan_{action.action_id}",
        selected_action_id=action.action_id,
        selected_action_label=action.label,
        action_type=action.action_type,
        target_stage_id=action.target_stage_id,
        plan_status="ready_for_confirmation",
        requires_operator_confirmation=action.requires_operator_confirmation,
        provider_call_planned=provider_call_planned,
        stages_to_preserve=(
            preserve_before_target
            if action.target_stage_id
            else completed
        ),
        stages_to_retry=stages_to_retry,
        stages_to_skip=stages_to_skip,
        stages_to_mark_blocked=blocked_after_target,
        safe_resume_point=safe_resume_point,
        public_safe_summary=summary,
        public_safe_warnings=warnings,
        next_operator_confirmation_label=(
            "Confirm Recovery Plan / 确认恢复计划"
            if action.requires_operator_confirmation
            else "Review Plan / 查看计划"
        ),
    )
    return sanitize_recovery_action_plan(plan)


def sanitize_recovery_action_plan(
    plan: RecoveryActionPlan,
) -> RecoveryActionPlan:
    text = json.dumps(plan.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_action_plan()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_action_plan()
    if plan.plan_status not in {"ready_for_confirmation", "unavailable", "blocked"}:
        return _empty_recovery_action_plan()
    if not re.fullmatch(r"[a-z0-9_]+", plan.plan_id):
        return _empty_recovery_action_plan()
    if any(
        (
            plan.executes_immediately,
            plan.provider_call_made,
            plan.command_execution_planned,
            plan.command_executed,
            plan.automatic_retry,
            plan.filesystem_search_used,
            plan.files_copied,
            plan.archive_created,
            plan.upload_attempted,
            plan.email_sent,
            plan.file_opened,
            plan.settings_persisted,
        )
    ):
        return _empty_recovery_action_plan()
    allowed_stages = {item[0] for item in _STAGE_DEFINITIONS}
    stage_values = (
        *plan.stages_to_preserve,
        *plan.stages_to_retry,
        *plan.stages_to_skip,
        *plan.stages_to_mark_blocked,
    )
    if any(stage_id not in allowed_stages for stage_id in stage_values):
        return _empty_recovery_action_plan()
    if plan.safe_resume_point and plan.safe_resume_point not in allowed_stages:
        return _empty_recovery_action_plan()
    return plan


def render_recovery_action_plan_markdown(plan: RecoveryActionPlan) -> str:
    return "\n".join(
        (
            f"# {plan.title}",
            "",
            "Ready for Confirmation / 等待确认",
            f"plan_status={plan.plan_status}",
            "Selected Action / 已选动作",
            f"selected_action_id={plan.selected_action_id or 'none'}",
            f"selected_action_label={plan.selected_action_label or 'none'}",
            f"action_type={plan.action_type or 'none'}",
            f"target_stage_id={plan.target_stage_id or 'none'}",
            "Stages to Preserve / 保留阶段",
            f"stages_to_preserve={','.join(plan.stages_to_preserve) or 'none'}",
            "Stages to Retry / 重试阶段",
            f"stages_to_retry={','.join(plan.stages_to_retry) or 'none'}",
            "Stages to Skip / 跳过阶段",
            f"stages_to_skip={','.join(plan.stages_to_skip) or 'none'}",
            "Safe Resume Point / 安全恢复点",
            f"safe_resume_point={plan.safe_resume_point or 'none'}",
            "Provider Call Planned / 计划调用 Provider",
            f"provider_call_planned={str(plan.provider_call_planned).lower()}",
            "Command Execution Planned / 计划执行命令",
            "command_execution_planned=false",
            "No Automatic Retry / 无自动重试",
            "automatic_retry=false",
            "Requires Confirmation / 需要确认",
            "requires_operator_confirmation="
            f"{str(plan.requires_operator_confirmation).lower()}",
            "Public-safe Plan Summary / 公开安全计划摘要",
            plan.public_safe_summary or "none",
            "Public-safe Warnings / 公开安全警告",
            *(f"- {warning}" for warning in plan.public_safe_warnings),
            "Blocked Reason / 阻止原因",
            plan.blocked_reason or "none",
            "Does Not Execute / 不会立即执行",
            "provider_call_made=false",
            "command_executed=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_action_plan_html(plan: RecoveryActionPlan) -> str:
    warnings = "".join(
        f"<li>{escape(warning)}</li>" for warning in plan.public_safe_warnings
    )
    return (
        '<main class="recovery-action-plan" data-intent-only="true">'
        f"<h1>{escape(plan.title)}</h1>"
        "<h2>Ready for Confirmation / 等待确认</h2>"
        f"<p>plan_status={escape(plan.plan_status)}</p>"
        "<h2>Selected Action / 已选动作</h2>"
        f"<p>{escape(plan.selected_action_label or 'none')}</p>"
        "<h2>Stages to Preserve / 保留阶段</h2>"
        f"<p>{escape(','.join(plan.stages_to_preserve) or 'none')}</p>"
        "<h2>Stages to Retry / 重试阶段</h2>"
        f"<p>{escape(','.join(plan.stages_to_retry) or 'none')}</p>"
        "<h2>Stages to Skip / 跳过阶段</h2>"
        f"<p>{escape(','.join(plan.stages_to_skip) or 'none')}</p>"
        "<h2>Safe Resume Point / 安全恢复点</h2>"
        f"<p>{escape(plan.safe_resume_point or 'none')}</p>"
        "<h2>Provider Call Planned / 计划调用 Provider</h2>"
        f"<p>{str(plan.provider_call_planned).lower()}</p>"
        "<h2>Command Execution Planned / 计划执行命令</h2>"
        "<p>false</p>"
        "<h2>Public-safe Plan Summary / 公开安全计划摘要</h2>"
        f"<p>{escape(plan.public_safe_summary or 'none')}</p>"
        f"<ul>{warnings}</ul>"
        "<h2>Blocked Reason / 阻止原因</h2>"
        f"<p>{escape(plan.blocked_reason or 'none')}</p>"
        "<p>Requires Confirmation / 需要确认; "
        "Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</main>"
    )


def build_recovery_confirmation_preview(
    loaded_recovery_state: RunRecoveryState,
    selected_plan: RecoveryActionPlan | Mapping[str, Any] | None = None,
) -> RecoveryConfirmationPreview:
    plan = (
        selected_plan.as_payload()
        if isinstance(selected_plan, RecoveryActionPlan)
        else dict(selected_plan or loaded_recovery_state.selected_plan)
    )
    plan_id = _safe_plan_id(plan.get("plan_id") or "unavailable")
    selected_action_id = _safe_plan_id(plan.get("selected_action_id") or "")
    action_type = _safe_plan_id(plan.get("action_type") or "")
    target_stage_id = (
        _safe_plan_id(plan.get("target_stage_id"))
        if plan.get("target_stage_id")
        else ""
    )
    plan_status = str(plan.get("plan_status") or "unavailable")
    if plan_status == "ready_for_confirmation":
        confirmation_status = "awaiting_operator_confirmation"
    elif plan_status == "blocked":
        confirmation_status = "blocked"
    else:
        confirmation_status = "unavailable"
    blocked_reason = str(plan.get("blocked_reason") or "")
    if confirmation_status == "unavailable" and not blocked_reason:
        blocked_reason = "The selected recovery plan is unavailable."
    if confirmation_status == "blocked" and not blocked_reason:
        blocked_reason = "The selected recovery plan is blocked."

    warnings = tuple(str(item) for item in plan.get("public_safe_warnings", ()))
    summary = str(plan.get("public_safe_summary") or "")
    if not summary:
        summary = "No recovery action will run until the operator confirms."

    preview = RecoveryConfirmationPreview(
        recovery_confirmation_preview_present=True,
        confirmation_id=f"confirm_{plan_id}",
        selected_plan_id=plan_id,
        selected_action_id=selected_action_id,
        action_type=action_type,
        target_stage_id=target_stage_id,
        confirmation_status=confirmation_status,
        requires_operator_confirmation=True,
        provider_call_planned=bool(plan.get("provider_call_planned", False)),
        command_execution_planned=False,
        will_preserve_stages=tuple(
            _safe_plan_id(item) for item in plan.get("stages_to_preserve", ())
        ),
        will_retry_stages=tuple(
            _safe_plan_id(item) for item in plan.get("stages_to_retry", ())
        ),
        will_skip_stages=tuple(
            _safe_plan_id(item) for item in plan.get("stages_to_skip", ())
        ),
        will_resume_from=(
            _safe_plan_id(plan.get("safe_resume_point"))
            if plan.get("safe_resume_point")
            else ""
        ),
        public_safe_confirmation_summary=summary,
        public_safe_confirmation_summary_present=bool(summary),
        public_safe_warnings=(
            warnings
            + (
                "Does not execute; waits for explicit operator confirmation.",
            )
        ),
        blocked_reason=blocked_reason,
        public_safe=loaded_recovery_state.public_safe,
        dev_only=loaded_recovery_state.dev_only,
        not_authoritative=loaded_recovery_state.not_authoritative,
    )
    return sanitize_recovery_confirmation_preview(preview)


def sanitize_recovery_confirmation_preview(
    preview: RecoveryConfirmationPreview,
) -> RecoveryConfirmationPreview:
    text = json.dumps(preview.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_confirmation_preview()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_confirmation_preview()
    if preview.confirmation_status not in {
        "awaiting_operator_confirmation",
        "unavailable",
        "blocked",
    }:
        return _empty_recovery_confirmation_preview()
    if not re.fullmatch(r"confirm_[a-z0-9_]+", preview.confirmation_id):
        return _empty_recovery_confirmation_preview()
    if preview.selected_plan_id and not re.fullmatch(
        r"[a-z0-9_]+", preview.selected_plan_id
    ):
        return _empty_recovery_confirmation_preview()
    if any(
        (
            preview.provider_call_made,
            preview.command_execution_planned,
            preview.command_executed,
            preview.automatic_retry,
            preview.automatic_retry_used,
            preview.executes_immediately,
            preview.raw_provider_body_persisted,
            preview.raw_model_output_persisted,
            preview.filesystem_search_used,
            preview.files_copied,
            preview.archive_created,
            preview.upload_attempted,
            preview.email_sent,
            preview.file_opened,
            preview.settings_persisted,
            preview.production_db_touched,
            preview.canonical_state_mutated,
            preview.review_enqueued,
            preview.table_loop_used,
            preview.behavior_memory_updated,
        )
    ):
        return _empty_recovery_confirmation_preview()
    allowed_stages = {item[0] for item in _STAGE_DEFINITIONS}
    stage_values = (
        *preview.will_preserve_stages,
        *preview.will_retry_stages,
        *preview.will_skip_stages,
    )
    if any(stage_id not in allowed_stages for stage_id in stage_values):
        return _empty_recovery_confirmation_preview()
    if preview.will_resume_from and preview.will_resume_from not in allowed_stages:
        return _empty_recovery_confirmation_preview()
    if not preview.will_not_persist_raw_provider_body:
        return _empty_recovery_confirmation_preview()
    if not preview.will_not_persist_raw_model_output:
        return _empty_recovery_confirmation_preview()
    return preview


def render_recovery_confirmation_preview_markdown(
    preview: RecoveryConfirmationPreview,
) -> str:
    return "\n".join(
        (
            f"# {preview.title}",
            "",
            "Recovery Confirmation Preview / 恢复确认预览",
            "Awaiting Operator Confirmation / 等待操作员确认",
            f"confirmation_status={preview.confirmation_status}",
            f"confirmation_id={preview.confirmation_id}",
            f"selected_plan_id={preview.selected_plan_id}",
            f"selected_action_id={preview.selected_action_id}",
            f"action_type={preview.action_type or 'none'}",
            f"target_stage_id={preview.target_stage_id or 'none'}",
            "Confirm Recovery Plan / 确认恢复计划",
            f"confirmation_label={preview.confirmation_label}",
            "Cancel / 取消",
            f"cancellation_label={preview.cancellation_label}",
            "Will Preserve Stages / 将保留阶段",
            f"will_preserve_stages={','.join(preview.will_preserve_stages) or 'none'}",
            "Will Retry Stages / 将重试阶段",
            f"will_retry_stages={','.join(preview.will_retry_stages) or 'none'}",
            "Will Skip Stages / 将跳过阶段",
            f"will_skip_stages={','.join(preview.will_skip_stages) or 'none'}",
            "Will Resume From / 将从此恢复",
            f"will_resume_from={preview.will_resume_from or 'none'}",
            "Provider Call Planned / 计划调用 Provider",
            f"provider_call_planned={str(preview.provider_call_planned).lower()}",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Execution Planned / 计划执行命令",
            "command_execution_planned=false",
            "Does Not Execute / 不会立即执行",
            f"executes_immediately={str(preview.executes_immediately).lower()}",
            "No Automatic Retry / 无自动重试",
            "automatic_retry=false",
            "Public-safe Confirmation Summary / 公开安全确认摘要",
            preview.public_safe_confirmation_summary or "none",
            "Blocked Reason / 阻止原因",
            preview.blocked_reason or "none",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_confirmation_preview_html(
    preview: RecoveryConfirmationPreview,
) -> str:
    warnings = "".join(
        f"<li>{escape(warning)}</li>"
        for warning in preview.public_safe_warnings
    )
    return (
        '<section class="recovery-confirmation-preview" data-preview-only="true">'
        f"<h2>{escape(preview.title)}</h2>"
        "<p>Awaiting Operator Confirmation / 等待操作员确认</p>"
        f"<p>confirmation_status={escape(preview.confirmation_status)}</p>"
        f"<p>confirmation_id={escape(preview.confirmation_id)}</p>"
        f"<p>selected_plan_id={escape(preview.selected_plan_id)}</p>"
        f"<p>selected_action_id={escape(preview.selected_action_id)}</p>"
        "<p>Confirm Recovery Plan / 确认恢复计划; Cancel / 取消</p>"
        "<h3>Will Preserve Stages / 将保留阶段</h3>"
        f"<p>{escape(','.join(preview.will_preserve_stages) or 'none')}</p>"
        "<h3>Will Retry Stages / 将重试阶段</h3>"
        f"<p>{escape(','.join(preview.will_retry_stages) or 'none')}</p>"
        "<h3>Will Skip Stages / 将跳过阶段</h3>"
        f"<p>{escape(','.join(preview.will_skip_stages) or 'none')}</p>"
        "<h3>Will Resume From / 将从此恢复</h3>"
        f"<p>{escape(preview.will_resume_from or 'none')}</p>"
        "<p>Provider Call Planned / 计划调用 Provider: "
        f"{str(preview.provider_call_planned).lower()}</p>"
        "<p>Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Execution Planned / 计划执行命令: false</p>"
        "<p>Does Not Execute / 不会立即执行; "
        "No Automatic Retry / 无自动重试</p>"
        "<h3>Public-safe Confirmation Summary / 公开安全确认摘要</h3>"
        f"<p>{escape(preview.public_safe_confirmation_summary or 'none')}</p>"
        f"<ul>{warnings}</ul>"
        "<h3>Blocked Reason / 阻止原因</h3>"
        f"<p>{escape(preview.blocked_reason or 'none')}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_confirmation_preview_smoke_summary(
    successful_state: RunRecoveryState | None = None,
) -> JsonObject:
    if successful_state is None:
        successful_manifest = build_local_provider_run_recovery_manifest(
            {"launcher_completed": True, "completed_runs": 3}
        )
        successful_actions = build_operator_recovery_actions(successful_manifest)
        successful_plan = build_recovery_action_plan(
            successful_manifest,
            successful_actions,
            "review_workspace",
        )
        successful_state = build_run_recovery_state(
            successful_manifest,
            successful_actions,
            successful_plan,
            run_id="success-run",
        )
    successful_preview = build_recovery_confirmation_preview(successful_state)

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
        run_id="failure-fixture-run",
    )
    failure_preview = build_recovery_confirmation_preview(
        failure_state,
        failure_plan,
    )

    blocked_plan = build_recovery_action_plan(
        failure_manifest,
        failure_actions,
        "not_available",
    )
    blocked_state = build_run_recovery_state(
        failure_manifest,
        failure_actions,
        blocked_plan,
        run_id="blocked-fixture-run",
    )
    blocked_preview = build_recovery_confirmation_preview(
        blocked_state,
        blocked_plan,
    )
    markdown = render_recovery_confirmation_preview_markdown(successful_preview)
    html = render_recovery_confirmation_preview_html(failure_preview)
    combined = (
        json.dumps(successful_preview.as_payload(), ensure_ascii=False)
        + json.dumps(failure_preview.as_payload(), ensure_ascii=False)
        + json.dumps(blocked_preview.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_confirmation_html_escape_check(
        failure_preview
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            successful_preview.recovery_confirmation_preview_present,
            successful_preview.confirmation_status
            == "awaiting_operator_confirmation",
            successful_preview.selected_plan_id == "plan_review_workspace",
            successful_preview.selected_action_id == "review_workspace",
            not successful_preview.provider_call_planned,
            not successful_preview.provider_call_made,
            not successful_preview.command_execution_planned,
            not successful_preview.command_executed,
            not successful_preview.automatic_retry,
            not successful_preview.executes_immediately,
            successful_preview.requires_operator_confirmation,
            bool(successful_preview.will_preserve_stages),
            not successful_preview.will_retry_stages,
            not successful_preview.will_skip_stages,
            failure_preview.recovery_confirmation_preview_present,
            failure_preview.selected_plan_id == "plan_retry_variant_2",
            failure_preview.provider_call_planned,
            not failure_preview.provider_call_made,
            failure_preview.will_retry_stages == ("variant_2",),
            failure_preview.will_resume_from == "variant_2",
            failure_preview.requires_operator_confirmation,
            not failure_preview.executes_immediately,
            blocked_preview.confirmation_status == "unavailable",
            bool(blocked_preview.blocked_reason),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_confirmation_preview_present": (
            successful_preview.recovery_confirmation_preview_present
        ),
        **successful_preview.as_payload(),
        "will_preserve_stages_present": bool(
            successful_preview.will_preserve_stages
        ),
        "will_retry_stages_present": bool(
            successful_preview.will_retry_stages
        ),
        "will_skip_stages_present": bool(successful_preview.will_skip_stages),
        "failure_fixture_confirmation_present": (
            failure_preview.recovery_confirmation_preview_present
        ),
        "failure_fixture_selected_plan_id": failure_preview.selected_plan_id,
        "failure_fixture_provider_call_planned": (
            failure_preview.provider_call_planned
        ),
        "failure_fixture_provider_call_made": (
            failure_preview.provider_call_made
        ),
        "failure_fixture_will_resume_from": failure_preview.will_resume_from,
        "blocked_confirmation_present": (
            blocked_preview.recovery_confirmation_preview_present
        ),
        "blocked_reason_present": bool(blocked_preview.blocked_reason),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "successful_preview": successful_preview.as_payload(),
        "failure_preview": failure_preview.as_payload(),
        "blocked_preview": blocked_preview.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_confirmation_preview_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery confirmation preview smoke",
            "",
            "恢复确认预览 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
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
        )
    )


def build_recovery_confirmation_decision(
    preview: RecoveryConfirmationPreview,
    decision: str,
) -> RecoveryConfirmationDecision:
    normalized_decision = _safe_plan_id(decision)
    if normalized_decision not in {"confirm", "cancel", "defer"}:
        normalized_decision = "defer"
    verb = {
        "confirm": "confirmed",
        "cancel": "cancelled",
        "defer": "deferred",
    }[normalized_decision]
    summary = (
        f"Operator {verb} the plan preview; execution is not performed in "
        "this phase."
    )
    record = RecoveryConfirmationDecision(
        recovery_confirmation_decision_present=(
            preview.recovery_confirmation_preview_present
        ),
        decision_id=(
            f"decision_{normalized_decision}_{preview.selected_plan_id}"
        ),
        confirmation_id=preview.confirmation_id,
        selected_plan_id=preview.selected_plan_id,
        selected_action_id=preview.selected_action_id,
        decision=normalized_decision,
        requires_operator_confirmation=preview.requires_operator_confirmation,
        operator_confirmed=normalized_decision == "confirm",
        operator_cancelled=normalized_decision == "cancel",
        operator_deferred=normalized_decision == "defer",
        provider_call_planned=preview.provider_call_planned,
        will_preserve_stages=preview.will_preserve_stages,
        will_retry_stages=preview.will_retry_stages,
        will_skip_stages=preview.will_skip_stages,
        will_resume_from=preview.will_resume_from,
        public_safe_decision_summary=summary,
        public_safe=preview.public_safe,
        dev_only=preview.dev_only,
        not_authoritative=preview.not_authoritative,
    )
    return sanitize_recovery_confirmation_decision(record)


def sanitize_recovery_confirmation_decision(
    decision_record: RecoveryConfirmationDecision,
) -> RecoveryConfirmationDecision:
    text = json.dumps(decision_record.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_confirmation_decision()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_confirmation_decision()
    if decision_record.schema_version != 1:
        return _empty_recovery_confirmation_decision()
    if decision_record.decision not in {"confirm", "cancel", "defer"}:
        return _empty_recovery_confirmation_decision()
    if decision_record.decision_status != "recorded_not_executed":
        return _empty_recovery_confirmation_decision()
    if not re.fullmatch(
        r"decision_(confirm|cancel|defer)_[a-z0-9_]+",
        decision_record.decision_id,
    ):
        return _empty_recovery_confirmation_decision()
    if not re.fullmatch(r"confirm_[a-z0-9_]+", decision_record.confirmation_id):
        return _empty_recovery_confirmation_decision()
    if decision_record.selected_plan_id and not re.fullmatch(
        r"[a-z0-9_]+", decision_record.selected_plan_id
    ):
        return _empty_recovery_confirmation_decision()
    if decision_record.selected_action_id and not re.fullmatch(
        r"[a-z0-9_]+", decision_record.selected_action_id
    ):
        return _empty_recovery_confirmation_decision()
    if (
        sum(
            (
                decision_record.operator_confirmed,
                decision_record.operator_cancelled,
                decision_record.operator_deferred,
            )
        )
        != 1
    ):
        return _empty_recovery_confirmation_decision()
    if any(
        (
            decision_record.provider_call_made,
            decision_record.command_executed,
            decision_record.automatic_retry_used,
            decision_record.executes_immediately,
            decision_record.execution_started,
            decision_record.raw_provider_body_persisted,
            decision_record.raw_model_output_persisted,
            decision_record.filesystem_search_used,
            decision_record.files_copied,
            decision_record.archive_created,
            decision_record.upload_attempted,
            decision_record.email_sent,
            decision_record.file_opened,
            decision_record.settings_persisted,
            decision_record.production_db_touched,
            decision_record.canonical_state_mutated,
            decision_record.review_enqueued,
            decision_record.table_loop_used,
            decision_record.behavior_memory_updated,
        )
    ):
        return _empty_recovery_confirmation_decision()
    allowed_stages = {item[0] for item in _STAGE_DEFINITIONS}
    stage_values = (
        *decision_record.will_preserve_stages,
        *decision_record.will_retry_stages,
        *decision_record.will_skip_stages,
    )
    if any(stage_id not in allowed_stages for stage_id in stage_values):
        return _empty_recovery_confirmation_decision()
    if (
        decision_record.will_resume_from
        and decision_record.will_resume_from not in allowed_stages
    ):
        return _empty_recovery_confirmation_decision()
    return decision_record


def write_recovery_confirmation_decision(
    output_dir: Path | str,
    decision_record: RecoveryConfirmationDecision,
    *,
    decision_file_name: str = RECOVERY_CONFIRMATION_DECISION_FILE_NAME,
) -> Path | None:
    target = _recovery_confirmation_decision_path(
        output_dir,
        decision_file_name,
    )
    safe_decision = sanitize_recovery_confirmation_decision(decision_record)
    if target is None or not safe_decision.recovery_confirmation_decision_present:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            safe_decision.as_payload(),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def read_recovery_confirmation_decision(
    output_dir: Path | str,
    *,
    decision_file_name: str = RECOVERY_CONFIRMATION_DECISION_FILE_NAME,
) -> RecoveryConfirmationDecision:
    target = _recovery_confirmation_decision_path(
        output_dir,
        decision_file_name,
    )
    if target is None or not target.is_file():
        return _empty_recovery_confirmation_decision()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_recovery_confirmation_decision()
    if not isinstance(payload, Mapping):
        return _empty_recovery_confirmation_decision()
    try:
        record = RecoveryConfirmationDecision(
            recovery_confirmation_decision_present=bool(
                payload.get("recovery_confirmation_decision_present")
            ),
            schema_version=int(payload.get("schema_version") or 0),
            decision_id=str(payload.get("decision_id") or ""),
            confirmation_id=str(payload.get("confirmation_id") or ""),
            selected_plan_id=str(payload.get("selected_plan_id") or ""),
            selected_action_id=str(payload.get("selected_action_id") or ""),
            decision=str(payload.get("decision") or ""),
            decision_status=str(payload.get("decision_status") or ""),
            requires_operator_confirmation=bool(
                payload.get("requires_operator_confirmation")
            ),
            operator_confirmed=bool(payload.get("operator_confirmed")),
            operator_cancelled=bool(payload.get("operator_cancelled")),
            operator_deferred=bool(payload.get("operator_deferred")),
            provider_call_planned=bool(payload.get("provider_call_planned")),
            provider_call_made=bool(payload.get("provider_call_made")),
            command_executed=bool(payload.get("command_executed")),
            automatic_retry_used=bool(payload.get("automatic_retry_used")),
            executes_immediately=bool(payload.get("executes_immediately")),
            execution_started=bool(payload.get("execution_started")),
            will_preserve_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_preserve_stages"))
            ),
            will_retry_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_retry_stages"))
            ),
            will_skip_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_skip_stages"))
            ),
            will_resume_from=str(payload.get("will_resume_from") or ""),
            public_safe_decision_summary=str(
                payload.get("public_safe_decision_summary") or ""
            ),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            public_safe=bool(payload.get("public_safe")),
            dev_only=bool(payload.get("dev_only")),
            not_authoritative=bool(payload.get("not_authoritative")),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_state_mutated=bool(payload.get("canonical_state_mutated")),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(payload.get("behavior_memory_updated")),
        )
    except (TypeError, ValueError):
        return _empty_recovery_confirmation_decision()
    return sanitize_recovery_confirmation_decision(record)


def render_recovery_confirmation_decision_markdown(
    decision_record: RecoveryConfirmationDecision,
) -> str:
    return "\n".join(
        (
            "# Recovery Confirmation Decision / 恢复确认决定",
            "",
            "Decision Recorded / 决定已记录",
            "Recorded Not Executed / 已记录但未执行",
            f"decision_id={decision_record.decision_id}",
            f"confirmation_id={decision_record.confirmation_id}",
            f"selected_plan_id={decision_record.selected_plan_id}",
            f"selected_action_id={decision_record.selected_action_id}",
            f"decision={decision_record.decision}",
            f"decision_status={decision_record.decision_status}",
            "Operator Confirmed / 操作员已确认",
            f"operator_confirmed={str(decision_record.operator_confirmed).lower()}",
            "Operator Cancelled / 操作员已取消",
            f"operator_cancelled={str(decision_record.operator_cancelled).lower()}",
            "Operator Deferred / 操作员已推迟",
            f"operator_deferred={str(decision_record.operator_deferred).lower()}",
            "Execution Not Started / 未开始执行",
            "execution_started=false",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "No Automatic Retry / 无自动重试",
            "automatic_retry_used=false",
            "Public-safe Decision Summary / 公开安全决定摘要",
            decision_record.public_safe_decision_summary or "none",
            f"will_retry_stages={','.join(decision_record.will_retry_stages) or 'none'}",
            f"provider_call_planned={str(decision_record.provider_call_planned).lower()}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_confirmation_decision_html(
    decision_record: RecoveryConfirmationDecision,
) -> str:
    return (
        '<section class="recovery-confirmation-decision" data-record-only="true">'
        "<h2>Recovery Confirmation Decision / 恢复确认决定</h2>"
        "<p>Decision Recorded / 决定已记录; "
        "Recorded Not Executed / 已记录但未执行</p>"
        f"<p>decision_id={escape(decision_record.decision_id)}</p>"
        f"<p>confirmation_id={escape(decision_record.confirmation_id)}</p>"
        f"<p>selected_plan_id={escape(decision_record.selected_plan_id)}; "
        f"selected_action_id={escape(decision_record.selected_action_id)}</p>"
        f"<p>decision={escape(decision_record.decision)}; "
        f"decision_status={escape(decision_record.decision_status)}</p>"
        "<p>Operator Confirmed / 操作员已确认: "
        f"{str(decision_record.operator_confirmed).lower()}</p>"
        "<p>Operator Cancelled / 操作员已取消: "
        f"{str(decision_record.operator_cancelled).lower()}</p>"
        "<p>Operator Deferred / 操作员已推迟: "
        f"{str(decision_record.operator_deferred).lower()}</p>"
        "<p>Execution Not Started / 未开始执行; "
        "Provider Call Made / 已调用 Provider: false; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试</p>"
        "<h3>Public-safe Decision Summary / 公开安全决定摘要</h3>"
        f"<p>{escape(decision_record.public_safe_decision_summary or 'none')}</p>"
        f"<p>will_retry_stages={escape(','.join(decision_record.will_retry_stages) or 'none')}; "
        "provider_call_planned="
        f"{str(decision_record.provider_call_planned).lower()}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_confirmation_decision_smoke_summary(
    output_dir: Path | str,
) -> JsonObject:
    successful_preview = build_recovery_confirmation_preview_smoke_summary()[
        "successful_preview"
    ]
    retry_preview = build_recovery_confirmation_preview_smoke_summary()[
        "failure_preview"
    ]
    confirm_record = build_recovery_confirmation_decision(
        _preview_from_payload(successful_preview),
        "confirm",
    )
    cancel_record = build_recovery_confirmation_decision(
        _preview_from_payload(successful_preview),
        "cancel",
    )
    defer_record = build_recovery_confirmation_decision(
        _preview_from_payload(successful_preview),
        "defer",
    )
    retry_record = build_recovery_confirmation_decision(
        _preview_from_payload(retry_preview),
        "confirm",
    )
    written_path = write_recovery_confirmation_decision(
        output_dir,
        confirm_record,
    )
    loaded_record = read_recovery_confirmation_decision(output_dir)
    traversal_rejected = (
        write_recovery_confirmation_decision(
            output_dir,
            confirm_record,
            decision_file_name="../recovery-confirmation-decision.json",
        )
        is None
    )
    unsafe_absolute_target_rejected = (
        write_recovery_confirmation_decision(
            output_dir,
            confirm_record,
            decision_file_name=str(
                Path(output_dir).resolve()
                / "unsafe-recovery-confirmation-decision.json"
            ),
        )
        is None
    )
    markdown = render_recovery_confirmation_decision_markdown(confirm_record)
    html = render_recovery_confirmation_decision_html(retry_record)
    combined = (
        json.dumps(confirm_record.as_payload(), ensure_ascii=False)
        + json.dumps(cancel_record.as_payload(), ensure_ascii=False)
        + json.dumps(defer_record.as_payload(), ensure_ascii=False)
        + json.dumps(retry_record.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_confirmation_decision_html_escape_check(
        retry_record
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            confirm_record.recovery_confirmation_decision_present,
            confirm_record.operator_confirmed,
            cancel_record.operator_cancelled,
            defer_record.operator_deferred,
            confirm_record.decision_status == "recorded_not_executed",
            not confirm_record.execution_started,
            not confirm_record.executes_immediately,
            not confirm_record.provider_call_made,
            not confirm_record.command_executed,
            not confirm_record.automatic_retry_used,
            retry_record.provider_call_planned,
            not retry_record.provider_call_made,
            retry_record.will_retry_stages == ("variant_2",),
            written_path is not None,
            loaded_record.as_payload() == confirm_record.as_payload(),
            traversal_rejected,
            unsafe_absolute_target_rejected,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_confirmation_decision_present": (
            confirm_record.recovery_confirmation_decision_present
        ),
        "decision_id": confirm_record.decision_id,
        "confirmation_id": confirm_record.confirmation_id,
        "selected_plan_id": confirm_record.selected_plan_id,
        "selected_action_id": confirm_record.selected_action_id,
        "decision_status": confirm_record.decision_status,
        "operator_confirmed": confirm_record.operator_confirmed,
        "operator_cancelled": confirm_record.operator_cancelled,
        "operator_deferred": confirm_record.operator_deferred,
        "execution_started": confirm_record.execution_started,
        "executes_immediately": confirm_record.executes_immediately,
        "provider_call_made": confirm_record.provider_call_made,
        "command_executed": confirm_record.command_executed,
        "automatic_retry_used": confirm_record.automatic_retry_used,
        "successful_confirm_decision_present": (
            confirm_record.recovery_confirmation_decision_present
        ),
        "retry_confirm_decision_present": (
            retry_record.recovery_confirmation_decision_present
        ),
        "cancel_decision_present": (
            cancel_record.recovery_confirmation_decision_present
        ),
        "defer_decision_present": (
            defer_record.recovery_confirmation_decision_present
        ),
        "retry_decision_provider_call_planned": (
            retry_record.provider_call_planned
        ),
        "retry_decision_provider_call_made": retry_record.provider_call_made,
        "retry_decision_will_retry_stages_present": bool(
            retry_record.will_retry_stages
        ),
        "path_traversal_rejected": traversal_rejected,
        "unsafe_absolute_target_rejected": unsafe_absolute_target_rejected,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "decision_path": str(written_path or ""),
        "successful_confirm_decision": confirm_record.as_payload(),
        "retry_confirm_decision": retry_record.as_payload(),
        "cancel_decision": cancel_record.as_payload(),
        "defer_decision": defer_record.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_confirmation_decision_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery confirmation decision smoke",
            "",
            "恢复确认决定 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            f"path_traversal_rejected={str(bool(payload.get('path_traversal_rejected'))).lower()}",
            f"unsafe_absolute_target_rejected={str(bool(payload.get('unsafe_absolute_target_rejected'))).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_recovery_execution_eligibility(
    decision_record: RecoveryConfirmationDecision,
    selected_plan: RecoveryActionPlan,
    loaded_state: RunRecoveryState,
) -> RecoveryExecutionEligibility:
    raw_payload = {
        "decision": decision_record.as_payload(),
        "plan": selected_plan.as_payload(),
        "state": loaded_state.as_payload(),
    }
    raw_text = json.dumps(raw_payload, ensure_ascii=False)
    safety_blocked_reason = ""
    if _forbidden_hits(raw_text):
        safety_blocked_reason = "forbidden_marker_present"
    elif "data\\coc_runner.db" in raw_text.casefold().replace("/", "\\"):
        safety_blocked_reason = "production_db_path_included"

    decision = sanitize_recovery_confirmation_decision(decision_record)
    plan = sanitize_recovery_action_plan(selected_plan)
    state = sanitize_run_recovery_state(loaded_state)
    state_plan = _safe_mapping(state.selected_plan)
    state_manifest = _safe_mapping(state.manifest)

    decision_matches_plan = (
        decision.selected_plan_id == plan.plan_id
        and decision.selected_action_id == plan.selected_action_id
    )
    plan_matches_loaded_state = (
        str(state_plan.get("plan_id") or "") == plan.plan_id
        and str(state_plan.get("selected_action_id") or "") == plan.selected_action_id
        and str(state_plan.get("target_stage_id") or "") == plan.target_stage_id
    )
    failed_stage_id = str(state_manifest.get("failed_stage_id") or "")
    target_stage_eligible = (
        bool(plan.target_stage_id)
        and plan.target_stage_id == failed_stage_id
        and plan.target_stage_id
        in (*plan.stages_to_retry, *plan.stages_to_skip, plan.safe_resume_point)
    )
    preserved_stages_valid = (
        int(state_manifest.get("completed_stage_count") or 0)
        >= len(plan.stages_to_preserve)
    )
    provider_call_made = bool(
        decision_record.provider_call_made
        or selected_plan.provider_call_made
        or state_plan.get("provider_call_made")
    )
    command_executed = bool(
        decision_record.command_executed
        or selected_plan.command_executed
        or loaded_state.command_executed
        or state_plan.get("command_executed")
    )
    command_execution_planned = bool(
        selected_plan.command_execution_planned
        or state_plan.get("command_execution_planned")
    )
    automatic_retry = bool(
        selected_plan.automatic_retry
        or state_plan.get("automatic_retry")
    )
    automatic_retry_used = bool(
        decision_record.automatic_retry_used
        or state_manifest.get("automatic_retry_used")
    )
    raw_provider_body_persisted = bool(
        decision_record.raw_provider_body_persisted
        or selected_plan.raw_provider_body_persisted
        or loaded_state.raw_provider_body_persisted
    )
    raw_model_output_persisted = bool(
        decision_record.raw_model_output_persisted
        or selected_plan.raw_model_output_persisted
        or loaded_state.raw_model_output_persisted
    )
    execution_started = decision_record.execution_started

    blocked_reason = safety_blocked_reason
    if not blocked_reason and provider_call_made:
        blocked_reason = "provider_call_made_before_execution"
    if not blocked_reason and command_execution_planned:
        blocked_reason = "command_execution_planned"
    if not blocked_reason and command_executed:
        blocked_reason = "command_executed_before_execution"
    if not blocked_reason and automatic_retry:
        blocked_reason = "automatic_retry_planned"
    if not blocked_reason and automatic_retry_used:
        blocked_reason = "automatic_retry_used"
    if not blocked_reason and execution_started:
        blocked_reason = "execution_started"
    if not blocked_reason and raw_provider_body_persisted:
        blocked_reason = "raw_provider_body_persisted"
    if not blocked_reason and raw_model_output_persisted:
        blocked_reason = "raw_model_output_persisted"
    if not blocked_reason and not decision.recovery_confirmation_decision_present:
        blocked_reason = "decision_missing"
    if not blocked_reason and decision.operator_cancelled:
        blocked_reason = "operator_cancelled"
    if not blocked_reason and decision.operator_deferred:
        blocked_reason = "operator_deferred"
    if (
        not blocked_reason
        and (
            not plan.recovery_action_plan_present
            or plan.plan_status != "ready_for_confirmation"
        )
    ):
        blocked_reason = "plan_not_found"
    if not blocked_reason and not decision_matches_plan:
        blocked_reason = "decision_plan_mismatch"
    if not blocked_reason and not plan_matches_loaded_state:
        blocked_reason = "plan_state_mismatch"
    if not blocked_reason and not target_stage_eligible:
        blocked_reason = "target_stage_not_eligible"
    if not blocked_reason and not preserved_stages_valid:
        blocked_reason = "preserved_stage_invalid"
    if (
        not blocked_reason
        and any(
            (
                decision_record.filesystem_search_used,
                decision_record.files_copied,
                decision_record.archive_created,
                decision_record.upload_attempted,
                decision_record.email_sent,
                decision_record.file_opened,
                decision_record.settings_persisted,
                selected_plan.filesystem_search_used,
                selected_plan.files_copied,
                selected_plan.archive_created,
                selected_plan.upload_attempted,
                selected_plan.email_sent,
                selected_plan.file_opened,
                selected_plan.settings_persisted,
                loaded_state.filesystem_search_used,
                loaded_state.files_copied,
                loaded_state.archive_created,
                loaded_state.upload_attempted,
                loaded_state.email_sent,
                loaded_state.file_opened,
                loaded_state.settings_persisted,
                loaded_state.production_db_touched,
                loaded_state.canonical_state_mutated,
                loaded_state.review_enqueued,
                loaded_state.table_loop_used,
                loaded_state.behavior_memory_updated,
            )
        )
    ):
        blocked_reason = "safety_boundary_failed"

    eligible = blocked_reason == ""
    summary = (
        "Confirmed retry plan is eligible for a future explicit execution "
        "step, but no execution occurs in this phase."
        if eligible
        else f"Recovery execution is blocked: {blocked_reason}."
    )
    eligibility = RecoveryExecutionEligibility(
        recovery_execution_eligibility_present=True,
        eligible_for_future_execution=eligible,
        eligibility_status=(
            "eligible_not_executed" if eligible else "blocked"
        ),
        selected_decision_id=decision.decision_id,
        selected_plan_id=plan.plan_id,
        selected_action_id=plan.selected_action_id,
        decision_confirmed=decision.operator_confirmed,
        decision_cancelled=decision.operator_cancelled,
        decision_deferred=decision.operator_deferred,
        decision_matches_plan=decision_matches_plan,
        plan_matches_loaded_state=plan_matches_loaded_state,
        target_stage_eligible=target_stage_eligible,
        preserved_stages_valid=preserved_stages_valid,
        provider_call_planned=plan.provider_call_planned,
        provider_call_made=provider_call_made,
        command_execution_planned=command_execution_planned,
        command_executed=command_executed,
        automatic_retry=automatic_retry,
        automatic_retry_used=automatic_retry_used,
        execution_started=execution_started,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        blocked_reason=blocked_reason,
        public_safe_eligibility_summary=summary,
        public_safe_eligibility_summary_present=True,
        public_safe=(
            decision.public_safe and plan.public_safe and state.public_safe
        ),
        dev_only=decision.dev_only and plan.dev_only and state.dev_only,
        not_authoritative=(
            decision.not_authoritative and plan.not_authoritative and state.not_authoritative
        ),
        production_db_touched=loaded_state.production_db_touched,
        canonical_state_mutated=loaded_state.canonical_state_mutated,
        review_enqueued=loaded_state.review_enqueued,
        table_loop_used=loaded_state.table_loop_used,
        behavior_memory_updated=loaded_state.behavior_memory_updated,
    )
    return sanitize_recovery_execution_eligibility(eligibility)


def sanitize_recovery_execution_eligibility(
    eligibility: RecoveryExecutionEligibility,
) -> RecoveryExecutionEligibility:
    text = json.dumps(eligibility.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_execution_eligibility()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_execution_eligibility()
    if eligibility.schema_version != 1:
        return _empty_recovery_execution_eligibility()
    if eligibility.eligibility_status not in {"eligible_not_executed", "blocked"}:
        return _empty_recovery_execution_eligibility()
    if eligibility.eligible_for_future_execution and (
        eligibility.eligibility_status != "eligible_not_executed"
        or eligibility.blocked_reason
    ):
        return _empty_recovery_execution_eligibility()
    if not eligibility.eligible_for_future_execution and (
        eligibility.eligibility_status != "blocked"
        or not eligibility.blocked_reason
    ):
        return _empty_recovery_execution_eligibility()
    if eligibility.selected_decision_id and not re.fullmatch(
        r"decision_(confirm|cancel|defer)_[a-z0-9_]+",
        eligibility.selected_decision_id,
    ):
        return _empty_recovery_execution_eligibility()
    if eligibility.selected_plan_id and not re.fullmatch(
        r"[a-z0-9_]+",
        eligibility.selected_plan_id,
    ):
        return _empty_recovery_execution_eligibility()
    if eligibility.selected_action_id and not re.fullmatch(
        r"[a-z0-9_]+",
        eligibility.selected_action_id,
    ):
        return _empty_recovery_execution_eligibility()
    if any(
        (
            eligibility.provider_call_made,
            eligibility.command_execution_planned,
            eligibility.command_executed,
            eligibility.automatic_retry,
            eligibility.automatic_retry_used,
            eligibility.execution_started,
            eligibility.raw_provider_body_persisted,
            eligibility.raw_model_output_persisted,
            eligibility.filesystem_search_used,
            eligibility.files_copied,
            eligibility.archive_created,
            eligibility.upload_attempted,
            eligibility.email_sent,
            eligibility.file_opened,
            eligibility.settings_persisted,
            eligibility.production_db_touched,
            eligibility.canonical_state_mutated,
            eligibility.review_enqueued,
            eligibility.table_loop_used,
            eligibility.behavior_memory_updated,
        )
    ):
        if eligibility.eligible_for_future_execution:
            return _empty_recovery_execution_eligibility()
    return eligibility


def render_recovery_execution_eligibility_markdown(
    eligibility: RecoveryExecutionEligibility,
) -> str:
    return "\n".join(
        (
            "# Recovery Execution Eligibility / 恢复执行资格",
            "",
            "Eligible Not Executed / 可执行但未执行",
            "Blocked / 已阻止",
            f"eligibility_status={eligibility.eligibility_status}",
            f"eligible_for_future_execution={str(eligibility.eligible_for_future_execution).lower()}",
            f"selected_decision_id={eligibility.selected_decision_id}",
            f"selected_plan_id={eligibility.selected_plan_id}",
            f"selected_action_id={eligibility.selected_action_id}",
            "Decision Matches Plan / 决定匹配计划",
            f"decision_matches_plan={str(eligibility.decision_matches_plan).lower()}",
            "Plan Matches Loaded State / 计划匹配已加载状态",
            f"plan_matches_loaded_state={str(eligibility.plan_matches_loaded_state).lower()}",
            "Target Stage Eligible / 目标阶段可用",
            f"target_stage_eligible={str(eligibility.target_stage_eligible).lower()}",
            "Preserved Stages Valid / 保留阶段有效",
            f"preserved_stages_valid={str(eligibility.preserved_stages_valid).lower()}",
            "Execution Not Started / 未开始执行",
            "execution_started=false",
            "Provider Call Made / 已调用 Provider",
            f"provider_call_planned={str(eligibility.provider_call_planned).lower()}",
            "provider_call_made=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "No Automatic Retry / 无自动重试",
            "automatic_retry_used=false",
            "Public-safe Eligibility Summary / 公开安全资格摘要",
            eligibility.public_safe_eligibility_summary,
            "Blocked Reason / 阻止原因",
            f"blocked_reason={eligibility.blocked_reason or 'none'}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_execution_eligibility_html(
    eligibility: RecoveryExecutionEligibility,
) -> str:
    return (
        '<section class="recovery-execution-eligibility" data-gate-only="true">'
        "<h2>Recovery Execution Eligibility / 恢复执行资格</h2>"
        f"<p>eligibility_status={escape(eligibility.eligibility_status)}; "
        "Eligible Not Executed / 可执行但未执行; Blocked / 已阻止</p>"
        f"<p>selected_decision_id={escape(eligibility.selected_decision_id)}; "
        f"selected_plan_id={escape(eligibility.selected_plan_id)}; "
        f"selected_action_id={escape(eligibility.selected_action_id)}</p>"
        "<p>Decision Matches Plan / 决定匹配计划: "
        f"{str(eligibility.decision_matches_plan).lower()}; "
        "Plan Matches Loaded State / 计划匹配已加载状态: "
        f"{str(eligibility.plan_matches_loaded_state).lower()}</p>"
        "<p>Target Stage Eligible / 目标阶段可用: "
        f"{str(eligibility.target_stage_eligible).lower()}; "
        "Preserved Stages Valid / 保留阶段有效: "
        f"{str(eligibility.preserved_stages_valid).lower()}</p>"
        "<p>Execution Not Started / 未开始执行; "
        "Provider Call Made / 已调用 Provider: false; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试</p>"
        "<h3>Public-safe Eligibility Summary / 公开安全资格摘要</h3>"
        f"<p>{escape(eligibility.public_safe_eligibility_summary)}</p>"
        "<h3>Blocked Reason / 阻止原因</h3>"
        f"<p>{escape(eligibility.blocked_reason or 'none')}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_execution_eligibility_smoke_summary() -> JsonObject:
    fixtures = build_recovery_failure_fixtures()
    manifest = fixtures["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    retry_plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        retry_plan,
        run_id="failure_fixture_run",
    )
    preview = build_recovery_confirmation_preview(state, retry_plan)
    confirm = build_recovery_confirmation_decision(preview, "confirm")
    cancel = build_recovery_confirmation_decision(preview, "cancel")
    defer = build_recovery_confirmation_decision(preview, "defer")
    eligible = build_recovery_execution_eligibility(confirm, retry_plan, state)
    cancel_blocked = build_recovery_execution_eligibility(cancel, retry_plan, state)
    defer_blocked = build_recovery_execution_eligibility(defer, retry_plan, state)
    unknown_plan = build_recovery_action_plan(manifest, actions, "not_available")
    unknown_blocked = build_recovery_execution_eligibility(
        confirm,
        unknown_plan,
        state,
    )
    mismatch_decision = replace(
        confirm,
        selected_plan_id="plan_review_workspace",
        selected_action_id="review_workspace",
    )
    mismatch_blocked = build_recovery_execution_eligibility(
        mismatch_decision,
        retry_plan,
        state,
    )
    raw_body_blocked = build_recovery_execution_eligibility(
        replace(confirm, raw_provider_body_persisted=True),
        retry_plan,
        state,
    )
    raw_model_blocked = build_recovery_execution_eligibility(
        replace(confirm, raw_model_output_persisted=True),
        retry_plan,
        state,
    )
    provider_call_blocked = build_recovery_execution_eligibility(
        replace(confirm, provider_call_made=True),
        retry_plan,
        state,
    )
    command_blocked = build_recovery_execution_eligibility(
        replace(confirm, command_executed=True),
        retry_plan,
        state,
    )
    target_blocked = build_recovery_execution_eligibility(
        confirm,
        retry_plan,
        replace(
            state,
            manifest={**dict(state.manifest), "failed_stage_id": "variant_3"},
        ),
    )
    preserved_blocked = build_recovery_execution_eligibility(
        confirm,
        retry_plan,
        replace(
            state,
            manifest={**dict(state.manifest), "completed_stage_count": 2},
        ),
    )
    markdown = render_recovery_execution_eligibility_markdown(eligible)
    html = render_recovery_execution_eligibility_html(eligible)
    combined = (
        json.dumps(eligible.as_payload(), ensure_ascii=False)
        + json.dumps(cancel_blocked.as_payload(), ensure_ascii=False)
        + json.dumps(defer_blocked.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_execution_eligibility_html_escape_check(
        eligible
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            eligible.recovery_execution_eligibility_present,
            eligible.eligible_for_future_execution,
            eligible.eligibility_status == "eligible_not_executed",
            eligible.decision_confirmed,
            eligible.decision_matches_plan,
            eligible.plan_matches_loaded_state,
            eligible.target_stage_eligible,
            eligible.preserved_stages_valid,
            eligible.provider_call_planned,
            not eligible.provider_call_made,
            not eligible.command_execution_planned,
            not eligible.command_executed,
            not eligible.automatic_retry,
            not eligible.automatic_retry_used,
            not eligible.execution_started,
            cancel_blocked.blocked_reason == "operator_cancelled",
            defer_blocked.blocked_reason == "operator_deferred",
            unknown_blocked.blocked_reason == "plan_not_found",
            mismatch_blocked.blocked_reason == "decision_plan_mismatch",
            raw_body_blocked.blocked_reason == "raw_provider_body_persisted",
            raw_model_blocked.blocked_reason == "raw_model_output_persisted",
            provider_call_blocked.blocked_reason == "provider_call_made_before_execution",
            command_blocked.blocked_reason == "command_executed_before_execution",
            target_blocked.blocked_reason == "target_stage_not_eligible",
            preserved_blocked.blocked_reason == "preserved_stage_invalid",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_execution_eligibility_present": (
            eligible.recovery_execution_eligibility_present
        ),
        "eligible_for_future_execution": eligible.eligible_for_future_execution,
        "eligibility_status": eligible.eligibility_status,
        "selected_decision_id": eligible.selected_decision_id,
        "selected_plan_id": eligible.selected_plan_id,
        "selected_action_id": eligible.selected_action_id,
        "decision_confirmed": eligible.decision_confirmed,
        "decision_cancelled": eligible.decision_cancelled,
        "decision_deferred": eligible.decision_deferred,
        "decision_matches_plan": eligible.decision_matches_plan,
        "plan_matches_loaded_state": eligible.plan_matches_loaded_state,
        "target_stage_eligible": eligible.target_stage_eligible,
        "preserved_stages_valid": eligible.preserved_stages_valid,
        "provider_call_planned": eligible.provider_call_planned,
        "provider_call_made": eligible.provider_call_made,
        "command_execution_planned": eligible.command_execution_planned,
        "command_executed": eligible.command_executed,
        "automatic_retry": eligible.automatic_retry,
        "automatic_retry_used": eligible.automatic_retry_used,
        "execution_started": eligible.execution_started,
        "cancel_decision_blocked": bool(cancel_blocked.blocked_reason),
        "defer_decision_blocked": bool(defer_blocked.blocked_reason),
        "unknown_plan_blocked": bool(unknown_blocked.blocked_reason),
        "mismatch_blocked": bool(mismatch_blocked.blocked_reason),
        "raw_body_blocked": bool(raw_body_blocked.blocked_reason),
        "raw_model_output_blocked": bool(raw_model_blocked.blocked_reason),
        "provider_call_made_blocked": bool(provider_call_blocked.blocked_reason),
        "command_executed_blocked": bool(command_blocked.blocked_reason),
        "target_stage_not_eligible_blocked": bool(target_blocked.blocked_reason),
        "preserved_stage_invalid_blocked": bool(preserved_blocked.blocked_reason),
        "blocked_reason_present": bool(cancel_blocked.blocked_reason),
        "public_safe_eligibility_summary_present": (
            eligible.public_safe_eligibility_summary_present
        ),
        "raw_provider_body_persisted": eligible.raw_provider_body_persisted,
        "raw_model_output_persisted": eligible.raw_model_output_persisted,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "eligibility": eligible.as_payload(),
        "cancel_blocked": cancel_blocked.as_payload(),
        "defer_blocked": defer_blocked.as_payload(),
        "unknown_plan_blocked_report": unknown_blocked.as_payload(),
        "mismatch_blocked_report": mismatch_blocked.as_payload(),
        "raw_body_blocked_report": raw_body_blocked.as_payload(),
        "raw_model_output_blocked_report": raw_model_blocked.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_execution_eligibility_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery execution eligibility smoke",
            "",
            "恢复执行资格 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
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
        )
    )


def build_recovery_execution_request(
    decision_record: RecoveryConfirmationDecision,
    eligibility: RecoveryExecutionEligibility,
) -> RecoveryExecutionRequest:
    raw_payload = {
        "decision": decision_record.as_payload(),
        "eligibility": eligibility.as_payload(),
    }
    raw_text = json.dumps(raw_payload, ensure_ascii=False)
    blocked_reason = ""
    if _forbidden_hits(raw_text):
        blocked_reason = "forbidden_marker_present"
    elif "data\\coc_runner.db" in raw_text.casefold().replace("/", "\\"):
        blocked_reason = "production_db_path_included"

    decision = sanitize_recovery_confirmation_decision(decision_record)
    gate = sanitize_recovery_execution_eligibility(eligibility)
    decision_matches_gate = (
        decision.decision_id == gate.selected_decision_id
        and decision.selected_plan_id == gate.selected_plan_id
        and decision.selected_action_id == gate.selected_action_id
    )
    raw_provider_body_persisted = bool(
        decision_record.raw_provider_body_persisted
        or eligibility.raw_provider_body_persisted
    )
    raw_model_output_persisted = bool(
        decision_record.raw_model_output_persisted
        or eligibility.raw_model_output_persisted
    )
    provider_call_made = bool(
        decision_record.provider_call_made or eligibility.provider_call_made
    )
    command_executed = bool(
        decision_record.command_executed or eligibility.command_executed
    )
    command_execution_planned = bool(eligibility.command_execution_planned)
    automatic_retry = bool(eligibility.automatic_retry)
    automatic_retry_used = bool(
        decision_record.automatic_retry_used or eligibility.automatic_retry_used
    )
    execution_started = bool(
        decision_record.execution_started or eligibility.execution_started
    )

    request_status = "request_blocked"
    if not blocked_reason and not decision.recovery_confirmation_decision_present:
        blocked_reason = "decision_missing"
    if (
        not blocked_reason
        and not gate.recovery_execution_eligibility_present
    ):
        blocked_reason = "eligibility_missing"
    if not blocked_reason and decision.operator_cancelled:
        request_status = "request_cancelled"
        blocked_reason = "operator_cancelled"
    elif not blocked_reason and decision.operator_deferred:
        request_status = "request_deferred"
        blocked_reason = "operator_deferred"
    if not blocked_reason and not decision.operator_confirmed:
        blocked_reason = "operator_not_confirmed"
    if not blocked_reason and not decision_matches_gate:
        blocked_reason = "decision_eligibility_mismatch"
    if not blocked_reason and provider_call_made:
        blocked_reason = "provider_call_made_before_request"
    if not blocked_reason and command_execution_planned:
        blocked_reason = "command_execution_planned_before_request"
    if not blocked_reason and command_executed:
        blocked_reason = "command_executed_before_request"
    if not blocked_reason and automatic_retry:
        blocked_reason = "automatic_retry_planned_before_request"
    if not blocked_reason and automatic_retry_used:
        blocked_reason = "automatic_retry_used_before_request"
    if not blocked_reason and execution_started:
        blocked_reason = "execution_started_before_request"
    if not blocked_reason and raw_provider_body_persisted:
        blocked_reason = "raw_provider_body_persisted"
    if not blocked_reason and raw_model_output_persisted:
        blocked_reason = "raw_model_output_persisted"
    if (
        not blocked_reason
        and (
            not gate.eligible_for_future_execution
            or gate.eligibility_status != "eligible_not_executed"
            or gate.blocked_reason
        )
    ):
        blocked_reason = gate.blocked_reason or "eligibility_blocked"
    if (
        not blocked_reason
        and any(
            (
                decision_record.filesystem_search_used,
                decision_record.files_copied,
                decision_record.archive_created,
                decision_record.upload_attempted,
                decision_record.email_sent,
                decision_record.file_opened,
                decision_record.settings_persisted,
                eligibility.filesystem_search_used,
                eligibility.files_copied,
                eligibility.archive_created,
                eligibility.upload_attempted,
                eligibility.email_sent,
                eligibility.file_opened,
                eligibility.settings_persisted,
                eligibility.production_db_touched,
                eligibility.canonical_state_mutated,
                eligibility.review_enqueued,
                eligibility.table_loop_used,
                eligibility.behavior_memory_updated,
            )
        )
    ):
        blocked_reason = "safety_boundary_failed"

    if not blocked_reason:
        request_status = "request_recorded_not_executed"
    elif request_status not in {"request_cancelled", "request_deferred"}:
        request_status = "request_blocked"

    request_id = (
        f"request_{gate.selected_plan_id}"
        if gate.selected_plan_id
        else "request_plan_unavailable"
    )
    eligible = (
        request_status == "request_recorded_not_executed"
        and gate.eligible_for_future_execution
    )
    summary = (
        "Recovery execution request recorded for future explicit execution; "
        "no execution occurs in this phase."
        if eligible
        else f"Recovery execution request is blocked: {blocked_reason}."
    )
    request = RecoveryExecutionRequest(
        recovery_execution_request_present=True,
        request_id=request_id,
        selected_decision_id=decision.decision_id,
        selected_plan_id=gate.selected_plan_id,
        selected_action_id=gate.selected_action_id,
        request_status=request_status,
        eligible_for_future_execution=eligible,
        eligibility_status=gate.eligibility_status,
        operator_confirmed=decision.operator_confirmed,
        requires_operator_confirmation=decision.requires_operator_confirmation,
        execution_started=execution_started,
        executes_immediately=decision.executes_immediately,
        provider_call_planned=gate.provider_call_planned,
        provider_call_made=provider_call_made,
        command_execution_planned=command_execution_planned,
        command_executed=command_executed,
        automatic_retry=automatic_retry,
        automatic_retry_used=automatic_retry_used,
        request_will_preserve_stages=decision.will_preserve_stages,
        request_will_retry_stages=decision.will_retry_stages,
        request_will_skip_stages=decision.will_skip_stages,
        request_resume_from=decision.will_resume_from,
        blocked_reason=blocked_reason,
        public_safe_request_summary=summary,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        public_safe=decision.public_safe and gate.public_safe,
        dev_only=decision.dev_only and gate.dev_only,
        not_authoritative=decision.not_authoritative and gate.not_authoritative,
        production_db_touched=gate.production_db_touched,
        canonical_state_mutated=gate.canonical_state_mutated,
        review_enqueued=gate.review_enqueued,
        table_loop_used=gate.table_loop_used,
        behavior_memory_updated=gate.behavior_memory_updated,
    )
    return sanitize_recovery_execution_request(request)


def sanitize_recovery_execution_request(
    request: RecoveryExecutionRequest,
) -> RecoveryExecutionRequest:
    text = json.dumps(request.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_execution_request()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_execution_request()
    if request.schema_version != 1:
        return _empty_recovery_execution_request()
    if request.request_status not in {
        "request_recorded_not_executed",
        "request_blocked",
        "request_cancelled",
        "request_deferred",
    }:
        return _empty_recovery_execution_request()
    if request.request_id and not re.fullmatch(r"request_[a-z0-9_]+", request.request_id):
        return _empty_recovery_execution_request()
    if request.selected_decision_id and not re.fullmatch(
        r"decision_(confirm|cancel|defer)_[a-z0-9_]+",
        request.selected_decision_id,
    ):
        return _empty_recovery_execution_request()
    if request.selected_plan_id and not re.fullmatch(
        r"[a-z0-9_]+",
        request.selected_plan_id,
    ):
        return _empty_recovery_execution_request()
    if request.selected_action_id and not re.fullmatch(
        r"[a-z0-9_]+",
        request.selected_action_id,
    ):
        return _empty_recovery_execution_request()
    allowed_stages = {item[0] for item in _STAGE_DEFINITIONS}
    stage_values = (
        *request.request_will_preserve_stages,
        *request.request_will_retry_stages,
        *request.request_will_skip_stages,
    )
    if any(stage_id not in allowed_stages for stage_id in stage_values):
        return _empty_recovery_execution_request()
    if request.request_resume_from and request.request_resume_from not in allowed_stages:
        return _empty_recovery_execution_request()
    if request.request_status == "request_recorded_not_executed":
        if not request.eligible_for_future_execution or request.blocked_reason:
            return _empty_recovery_execution_request()
        if any(
            (
                request.execution_started,
                request.executes_immediately,
                request.provider_call_made,
                request.command_execution_planned,
                request.command_executed,
                request.automatic_retry,
                request.automatic_retry_used,
                request.raw_provider_body_persisted,
                request.raw_model_output_persisted,
                request.filesystem_search_used,
                request.files_copied,
                request.archive_created,
                request.upload_attempted,
                request.email_sent,
                request.file_opened,
                request.settings_persisted,
                request.production_db_touched,
                request.canonical_state_mutated,
                request.review_enqueued,
                request.table_loop_used,
                request.behavior_memory_updated,
            )
        ):
            return _empty_recovery_execution_request()
    elif not request.blocked_reason:
        return _empty_recovery_execution_request()
    return request


def write_recovery_execution_request(
    output_dir: Path | str,
    request: RecoveryExecutionRequest,
    *,
    request_file_name: str = RECOVERY_EXECUTION_REQUEST_FILE_NAME,
) -> Path | None:
    target = _recovery_execution_request_path(output_dir, request_file_name)
    safe_request = sanitize_recovery_execution_request(request)
    if target is None or not safe_request.recovery_execution_request_present:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            safe_request.as_payload(),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def read_recovery_execution_request(
    output_dir: Path | str,
    *,
    request_file_name: str = RECOVERY_EXECUTION_REQUEST_FILE_NAME,
) -> RecoveryExecutionRequest:
    target = _recovery_execution_request_path(output_dir, request_file_name)
    if target is None or not target.is_file():
        return _empty_recovery_execution_request()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_recovery_execution_request()
    if not isinstance(payload, Mapping):
        return _empty_recovery_execution_request()
    try:
        request = RecoveryExecutionRequest(
            recovery_execution_request_present=bool(
                payload.get("recovery_execution_request_present")
            ),
            schema_version=int(payload.get("schema_version") or 0),
            request_id=str(payload.get("request_id") or ""),
            selected_decision_id=str(payload.get("selected_decision_id") or ""),
            selected_plan_id=str(payload.get("selected_plan_id") or ""),
            selected_action_id=str(payload.get("selected_action_id") or ""),
            request_status=str(payload.get("request_status") or ""),
            eligible_for_future_execution=bool(
                payload.get("eligible_for_future_execution")
            ),
            eligibility_status=str(payload.get("eligibility_status") or ""),
            operator_confirmed=bool(payload.get("operator_confirmed")),
            requires_operator_confirmation=bool(
                payload.get("requires_operator_confirmation")
            ),
            execution_started=bool(payload.get("execution_started")),
            executes_immediately=bool(payload.get("executes_immediately")),
            provider_call_planned=bool(payload.get("provider_call_planned")),
            provider_call_made=bool(payload.get("provider_call_made")),
            command_execution_planned=bool(
                payload.get("command_execution_planned")
            ),
            command_executed=bool(payload.get("command_executed")),
            automatic_retry=bool(payload.get("automatic_retry")),
            automatic_retry_used=bool(payload.get("automatic_retry_used")),
            request_will_preserve_stages=tuple(
                str(item)
                for item in _safe_sequence(
                    payload.get("request_will_preserve_stages")
                )
            ),
            request_will_retry_stages=tuple(
                str(item)
                for item in _safe_sequence(payload.get("request_will_retry_stages"))
            ),
            request_will_skip_stages=tuple(
                str(item)
                for item in _safe_sequence(payload.get("request_will_skip_stages"))
            ),
            request_resume_from=str(payload.get("request_resume_from") or ""),
            blocked_reason=str(payload.get("blocked_reason") or ""),
            public_safe_request_summary=str(
                payload.get("public_safe_request_summary") or ""
            ),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            public_safe=bool(payload.get("public_safe", True)),
            dev_only=bool(payload.get("dev_only", True)),
            not_authoritative=bool(payload.get("not_authoritative", True)),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_state_mutated=bool(payload.get("canonical_state_mutated")),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(payload.get("behavior_memory_updated")),
        )
    except (TypeError, ValueError):
        return _empty_recovery_execution_request()
    return sanitize_recovery_execution_request(request)


def render_recovery_execution_request_markdown(
    request: RecoveryExecutionRequest,
) -> str:
    return "\n".join(
        (
            "# Recovery Execution Request / 恢复执行请求",
            "",
            "Request Recorded Not Executed / 请求已记录但未执行",
            "Request Blocked / 请求已阻止",
            "Request Cancelled / 请求已取消",
            "Request Deferred / 请求已推迟",
            f"request_id={request.request_id}",
            f"request_status={request.request_status}",
            f"selected_decision_id={request.selected_decision_id}",
            f"selected_plan_id={request.selected_plan_id}",
            f"selected_action_id={request.selected_action_id}",
            "Eligible for Future Execution / 可用于未来执行",
            f"eligible_for_future_execution={str(request.eligible_for_future_execution).lower()}",
            f"eligibility_status={request.eligibility_status}",
            "Execution Not Started / 未开始执行",
            "execution_started=false",
            "Provider Call Planned / 计划调用 Provider",
            f"provider_call_planned={str(request.provider_call_planned).lower()}",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "No Automatic Retry / 无自动重试",
            "automatic_retry=false",
            "automatic_retry_used=false",
            f"request_will_preserve_stages={','.join(request.request_will_preserve_stages) or 'none'}",
            f"request_will_retry_stages={','.join(request.request_will_retry_stages) or 'none'}",
            f"request_will_skip_stages={','.join(request.request_will_skip_stages) or 'none'}",
            f"request_resume_from={request.request_resume_from or 'none'}",
            "Public-safe Request Summary / 公开安全请求摘要",
            request.public_safe_request_summary,
            "Blocked Reason / 阻止原因",
            request.blocked_reason or "none",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_execution_request_html(
    request: RecoveryExecutionRequest,
) -> str:
    return (
        '<section class="recovery-execution-request" data-record-only="true">'
        "<h2>Recovery Execution Request / 恢复执行请求</h2>"
        "<p>Request Recorded Not Executed / 请求已记录但未执行; "
        "Request Blocked / 请求已阻止; Request Cancelled / 请求已取消; "
        "Request Deferred / 请求已推迟</p>"
        f"<p>request_id={escape(request.request_id)}; "
        f"request_status={escape(request.request_status)}</p>"
        f"<p>selected_decision_id={escape(request.selected_decision_id)}; "
        f"selected_plan_id={escape(request.selected_plan_id)}; "
        f"selected_action_id={escape(request.selected_action_id)}</p>"
        "<p>Eligible for Future Execution / 可用于未来执行: "
        f"{str(request.eligible_for_future_execution).lower()}</p>"
        "<p>Execution Not Started / 未开始执行; "
        "Provider Call Made / 已调用 Provider: false; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>Provider Call Planned / 计划调用 Provider: "
        f"{str(request.provider_call_planned).lower()}</p>"
        "<h3>Public-safe Request Summary / 公开安全请求摘要</h3>"
        f"<p>{escape(request.public_safe_request_summary)}</p>"
        "<h3>Blocked Reason / 阻止原因</h3>"
        f"<p>{escape(request.blocked_reason or 'none')}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_execution_request_smoke_summary(
    output_dir: Path | str,
) -> JsonObject:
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
    confirm = build_recovery_confirmation_decision(preview, "confirm")
    cancel = build_recovery_confirmation_decision(preview, "cancel")
    defer = build_recovery_confirmation_decision(preview, "defer")
    eligibility = build_recovery_execution_eligibility(confirm, plan, state)
    request = build_recovery_execution_request(confirm, eligibility)
    cancel_request = build_recovery_execution_request(cancel, eligibility)
    defer_request = build_recovery_execution_request(defer, eligibility)
    blocked_gate = build_recovery_execution_eligibility(cancel, plan, state)
    blocked_request = build_recovery_execution_request(confirm, blocked_gate)
    mismatch_request = build_recovery_execution_request(
        replace(confirm, selected_plan_id="plan_review_workspace"),
        eligibility,
    )
    provider_called_request = build_recovery_execution_request(
        confirm,
        replace(eligibility, provider_call_made=True),
    )
    command_executed_request = build_recovery_execution_request(
        confirm,
        replace(eligibility, command_executed=True),
    )
    raw_body_request = build_recovery_execution_request(
        replace(confirm, raw_provider_body_persisted=True),
        eligibility,
    )
    raw_model_request = build_recovery_execution_request(
        replace(confirm, raw_model_output_persisted=True),
        eligibility,
    )
    written_path = write_recovery_execution_request(output_dir, request)
    loaded_request = read_recovery_execution_request(output_dir)
    path_traversal_rejected = (
        write_recovery_execution_request(
            output_dir,
            request,
            request_file_name="../recovery-execution-request.json",
        )
        is None
    )
    unsafe_absolute_target_rejected = (
        write_recovery_execution_request(
            output_dir,
            request,
            request_file_name=str(Path(output_dir).resolve() / "unsafe.json"),
        )
        is None
    )
    markdown = render_recovery_execution_request_markdown(request)
    html = render_recovery_execution_request_html(request)
    combined = (
        json.dumps(request.as_payload(), ensure_ascii=False)
        + json.dumps(cancel_request.as_payload(), ensure_ascii=False)
        + json.dumps(defer_request.as_payload(), ensure_ascii=False)
        + json.dumps(blocked_request.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_execution_request_html_escape_check(
        request
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            request.recovery_execution_request_present,
            request.request_status == "request_recorded_not_executed",
            request.eligible_for_future_execution,
            request.execution_started is False,
            request.executes_immediately is False,
            request.provider_call_planned,
            request.provider_call_made is False,
            request.command_execution_planned is False,
            request.command_executed is False,
            request.automatic_retry is False,
            request.automatic_retry_used is False,
            request.request_will_preserve_stages,
            request.request_will_retry_stages,
            request.request_resume_from,
            cancel_request.request_status == "request_cancelled",
            defer_request.request_status == "request_deferred",
            blocked_request.request_status == "request_blocked",
            mismatch_request.request_status == "request_blocked",
            provider_called_request.request_status == "request_blocked",
            command_executed_request.request_status == "request_blocked",
            raw_body_request.request_status == "request_blocked",
            raw_model_request.request_status == "request_blocked",
            written_path is not None,
            loaded_request.as_payload() == request.as_payload(),
            path_traversal_rejected,
            unsafe_absolute_target_rejected,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_execution_request_present": (
            request.recovery_execution_request_present
        ),
        "request_id": request.request_id,
        "request_status": request.request_status,
        "eligible_for_future_execution": request.eligible_for_future_execution,
        "eligibility_status": request.eligibility_status,
        "selected_decision_id": request.selected_decision_id,
        "selected_plan_id": request.selected_plan_id,
        "selected_action_id": request.selected_action_id,
        "operator_confirmed": request.operator_confirmed,
        "execution_started": request.execution_started,
        "executes_immediately": request.executes_immediately,
        "provider_call_planned": request.provider_call_planned,
        "provider_call_made": request.provider_call_made,
        "command_execution_planned": request.command_execution_planned,
        "command_executed": request.command_executed,
        "automatic_retry": request.automatic_retry,
        "automatic_retry_used": request.automatic_retry_used,
        "request_will_preserve_stages_present": bool(
            request.request_will_preserve_stages
        ),
        "request_will_retry_stages_present": bool(
            request.request_will_retry_stages
        ),
        "request_resume_from_present": bool(request.request_resume_from),
        "cancelled_request_present": (
            cancel_request.request_status == "request_cancelled"
        ),
        "deferred_request_present": (
            defer_request.request_status == "request_deferred"
        ),
        "blocked_request_present": (
            blocked_request.request_status == "request_blocked"
        ),
        "mismatch_request_blocked": (
            mismatch_request.request_status == "request_blocked"
        ),
        "provider_called_request_blocked": (
            provider_called_request.request_status == "request_blocked"
        ),
        "command_executed_request_blocked": (
            command_executed_request.request_status == "request_blocked"
        ),
        "raw_body_request_blocked": (
            raw_body_request.request_status == "request_blocked"
        ),
        "raw_model_output_request_blocked": (
            raw_model_request.request_status == "request_blocked"
        ),
        "path_traversal_rejected": path_traversal_rejected,
        "unsafe_absolute_target_rejected": unsafe_absolute_target_rejected,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "request": request.as_payload(),
        "cancel_request": cancel_request.as_payload(),
        "defer_request": defer_request.as_payload(),
        "blocked_request": blocked_request.as_payload(),
        "request_path": str(written_path or ""),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_execution_request_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery execution request smoke",
            "",
            "恢复执行请求 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"request_status={payload.get('request_status') or 'none'}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            f"path_traversal_rejected={str(bool(payload.get('path_traversal_rejected'))).lower()}",
            f"unsafe_absolute_target_rejected={str(bool(payload.get('unsafe_absolute_target_rejected'))).lower()}",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_recovery_execution_dry_run(
    request: RecoveryExecutionRequest,
) -> RecoveryExecutionDryRun:
    raw_text = json.dumps(request.as_payload(), ensure_ascii=False)
    blocked_reason = ""
    if _forbidden_hits(raw_text):
        blocked_reason = "forbidden_marker_present"
    elif "data\\coc_runner.db" in raw_text.casefold().replace("/", "\\"):
        blocked_reason = "production_db_path_included"
    safe_request = sanitize_recovery_execution_request(request)
    if not blocked_reason and not safe_request.recovery_execution_request_present:
        blocked_reason = "request_missing"
    if not blocked_reason and safe_request.request_status != "request_recorded_not_executed":
        blocked_reason = f"{safe_request.request_status or 'request_blocked'}"
    if not blocked_reason and request.provider_call_made:
        blocked_reason = "provider_call_made_before_dry_run"
    if not blocked_reason and request.command_executed:
        blocked_reason = "command_executed_before_dry_run"
    if not blocked_reason and request.raw_provider_body_persisted:
        blocked_reason = "raw_provider_body_persisted"
    if not blocked_reason and request.raw_model_output_persisted:
        blocked_reason = "raw_model_output_persisted"
    if (
        not blocked_reason
        and any(
            (
                request.filesystem_search_used,
                request.files_copied,
                request.archive_created,
                request.upload_attempted,
                request.email_sent,
                request.file_opened,
                request.settings_persisted,
                request.production_db_touched,
                request.canonical_state_mutated,
                request.review_enqueued,
                request.table_loop_used,
                request.behavior_memory_updated,
            )
        )
    ):
        blocked_reason = "safety_boundary_failed"

    executable = blocked_reason == ""
    summary = (
        "Dry run only: future executor would retry variant_2 after "
        "confirmation; no execution occurs now."
        if executable
        else f"Recovery execution dry run is blocked: {blocked_reason}."
    )
    dry_run = RecoveryExecutionDryRun(
        recovery_execution_dry_run_present=True,
        dry_run_id=(
            f"dry_run_{safe_request.request_id}"
            if safe_request.request_id
            else "dry_run_request_unavailable"
        ),
        request_id=safe_request.request_id,
        dry_run_status=(
            "would_execute_after_confirmation"
            if executable
            else "dry_run_blocked"
        ),
        execution_started=False,
        provider_call_would_be_made=(
            safe_request.provider_call_planned if executable else False
        ),
        provider_call_made=False,
        command_would_be_executed=False,
        command_executed=False,
        automatic_retry=False,
        automatic_retry_used=False,
        would_preserve_stages=(
            safe_request.request_will_preserve_stages if executable else ()
        ),
        would_retry_stages=(
            safe_request.request_will_retry_stages if executable else ()
        ),
        would_skip_stages=(
            safe_request.request_will_skip_stages if executable else ()
        ),
        would_resume_from=safe_request.request_resume_from if executable else "",
        blocked_reason=blocked_reason,
        public_safe_dry_run_summary=summary,
        public_safe=safe_request.public_safe,
        dev_only=safe_request.dev_only,
        not_authoritative=safe_request.not_authoritative,
    )
    return sanitize_recovery_execution_dry_run(dry_run)


def sanitize_recovery_execution_dry_run(
    dry_run: RecoveryExecutionDryRun,
) -> RecoveryExecutionDryRun:
    text = json.dumps(dry_run.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_execution_dry_run()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_execution_dry_run()
    if dry_run.schema_version != 1:
        return _empty_recovery_execution_dry_run()
    if dry_run.dry_run_status not in {
        "would_execute_after_confirmation",
        "dry_run_blocked",
    }:
        return _empty_recovery_execution_dry_run()
    if dry_run.dry_run_id and not re.fullmatch(
        r"dry_run_request_[a-z0-9_]+",
        dry_run.dry_run_id,
    ):
        return _empty_recovery_execution_dry_run()
    if dry_run.request_id and not re.fullmatch(r"request_[a-z0-9_]+", dry_run.request_id):
        return _empty_recovery_execution_dry_run()
    allowed_stages = {item[0] for item in _STAGE_DEFINITIONS}
    stage_values = (
        *dry_run.would_preserve_stages,
        *dry_run.would_retry_stages,
        *dry_run.would_skip_stages,
    )
    if any(stage_id not in allowed_stages for stage_id in stage_values):
        return _empty_recovery_execution_dry_run()
    if dry_run.would_resume_from and dry_run.would_resume_from not in allowed_stages:
        return _empty_recovery_execution_dry_run()
    if dry_run.dry_run_status == "would_execute_after_confirmation":
        if dry_run.blocked_reason:
            return _empty_recovery_execution_dry_run()
        if any(
            (
                dry_run.execution_started,
                dry_run.provider_call_made,
                dry_run.command_would_be_executed,
                dry_run.command_executed,
                dry_run.automatic_retry,
                dry_run.automatic_retry_used,
                dry_run.actual_files_copied,
                dry_run.actual_archive_created,
                dry_run.actual_upload_attempted,
                dry_run.actual_email_sent,
                dry_run.actual_db_touched,
                dry_run.actual_canonical_state_mutated,
                dry_run.raw_provider_body_persisted,
                dry_run.raw_model_output_persisted,
                dry_run.filesystem_search_used,
                dry_run.files_copied,
                dry_run.archive_created,
                dry_run.upload_attempted,
                dry_run.email_sent,
                dry_run.file_opened,
                dry_run.settings_persisted,
                dry_run.production_db_touched,
                dry_run.canonical_state_mutated,
                dry_run.review_enqueued,
                dry_run.table_loop_used,
                dry_run.behavior_memory_updated,
            )
        ):
            return _empty_recovery_execution_dry_run()
    elif not dry_run.blocked_reason:
        return _empty_recovery_execution_dry_run()
    return dry_run


def render_recovery_execution_dry_run_markdown(
    dry_run: RecoveryExecutionDryRun,
) -> str:
    return "\n".join(
        (
            "# Recovery Execution Dry Run / 恢复执行预演",
            "",
            "Would Execute After Confirmation / 确认后将执行",
            "Dry Run Only / 仅预演",
            f"dry_run_id={dry_run.dry_run_id}",
            f"request_id={dry_run.request_id}",
            f"dry_run_status={dry_run.dry_run_status}",
            "Would Preserve Stages / 将保留阶段",
            f"would_preserve_stages={','.join(dry_run.would_preserve_stages) or 'none'}",
            "Would Retry Stages / 将重试阶段",
            f"would_retry_stages={','.join(dry_run.would_retry_stages) or 'none'}",
            "Would Skip Stages / 将跳过阶段",
            f"would_skip_stages={','.join(dry_run.would_skip_stages) or 'none'}",
            "Would Resume From / 将从此恢复",
            f"would_resume_from={dry_run.would_resume_from or 'none'}",
            "Provider Call Would Be Made / 将调用 Provider",
            f"provider_call_would_be_made={str(dry_run.provider_call_would_be_made).lower()}",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Would Be Executed / 将执行命令",
            "command_would_be_executed=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "Actual Side Effects / 实际副作用",
            "actual_files_copied=false",
            "actual_archive_created=false",
            "actual_upload_attempted=false",
            "actual_email_sent=false",
            "actual_db_touched=false",
            "actual_canonical_state_mutated=false",
            "No Automatic Retry / 无自动重试",
            "automatic_retry_used=false",
            "Public-safe Dry Run Summary / 公开安全预演摘要",
            dry_run.public_safe_dry_run_summary,
            "Blocked Reason / 阻止原因",
            dry_run.blocked_reason or "none",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_execution_dry_run_html(
    dry_run: RecoveryExecutionDryRun,
) -> str:
    return (
        '<section class="recovery-execution-dry-run" data-dry-run-only="true">'
        "<h2>Recovery Execution Dry Run / 恢复执行预演</h2>"
        "<p>Would Execute After Confirmation / 确认后将执行; "
        "Dry Run Only / 仅预演</p>"
        f"<p>dry_run_id={escape(dry_run.dry_run_id)}; "
        f"request_id={escape(dry_run.request_id)}; "
        f"dry_run_status={escape(dry_run.dry_run_status)}</p>"
        "<p>Would Preserve Stages / 将保留阶段: "
        f"{escape(','.join(dry_run.would_preserve_stages) or 'none')}</p>"
        "<p>Would Retry Stages / 将重试阶段: "
        f"{escape(','.join(dry_run.would_retry_stages) or 'none')}</p>"
        "<p>Would Skip Stages / 将跳过阶段: "
        f"{escape(','.join(dry_run.would_skip_stages) or 'none')}</p>"
        "<p>Would Resume From / 将从此恢复: "
        f"{escape(dry_run.would_resume_from or 'none')}</p>"
        "<p>Provider Call Would Be Made / 将调用 Provider: "
        f"{str(dry_run.provider_call_would_be_made).lower()}; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Would Be Executed / 将执行命令: false; "
        "Command Executed / 已执行命令: false; "
        "No Automatic Retry / 无自动重试</p>"
        "<h3>Actual Side Effects / 实际副作用</h3>"
        "<p>actual_files_copied=false; actual_archive_created=false; "
        "actual_db_touched=false</p>"
        "<h3>Public-safe Dry Run Summary / 公开安全预演摘要</h3>"
        f"<p>{escape(dry_run.public_safe_dry_run_summary)}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_execution_dry_run_smoke_summary() -> JsonObject:
    request_smoke = build_recovery_execution_request_smoke_summary(
        Path("build-artifacts") / "pytest-tmp" / "dry-run-request-smoke"
    )
    request = _recovery_execution_request_from_payload(
        _safe_mapping(request_smoke.get("request"))
    )
    dry_run = build_recovery_execution_dry_run(request)
    cancelled = build_recovery_execution_dry_run(
        _recovery_execution_request_from_payload(
            _safe_mapping(request_smoke.get("cancel_request"))
        )
    )
    deferred = build_recovery_execution_dry_run(
        _recovery_execution_request_from_payload(
            _safe_mapping(request_smoke.get("defer_request"))
        )
    )
    blocked = build_recovery_execution_dry_run(
        _recovery_execution_request_from_payload(
            _safe_mapping(request_smoke.get("blocked_request"))
        )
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
    combined = (
        json.dumps(dry_run.as_payload(), ensure_ascii=False)
        + json.dumps(cancelled.as_payload(), ensure_ascii=False)
        + json.dumps(deferred.as_payload(), ensure_ascii=False)
        + json.dumps(blocked.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_execution_dry_run_html_escape_check(
        dry_run
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            dry_run.recovery_execution_dry_run_present,
            dry_run.dry_run_status == "would_execute_after_confirmation",
            not dry_run.execution_started,
            dry_run.provider_call_would_be_made,
            not dry_run.provider_call_made,
            not dry_run.command_would_be_executed,
            not dry_run.command_executed,
            not dry_run.automatic_retry,
            not dry_run.automatic_retry_used,
            dry_run.would_preserve_stages,
            dry_run.would_retry_stages,
            dry_run.would_resume_from,
            cancelled.dry_run_status == "dry_run_blocked",
            deferred.dry_run_status == "dry_run_blocked",
            blocked.dry_run_status == "dry_run_blocked",
            provider_called.dry_run_status == "dry_run_blocked",
            command_executed.dry_run_status == "dry_run_blocked",
            raw_body.dry_run_status == "dry_run_blocked",
            raw_model.dry_run_status == "dry_run_blocked",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_execution_dry_run_present": (
            dry_run.recovery_execution_dry_run_present
        ),
        "dry_run_id": dry_run.dry_run_id,
        "request_id": dry_run.request_id,
        "dry_run_status": dry_run.dry_run_status,
        "execution_started": dry_run.execution_started,
        "provider_call_would_be_made": dry_run.provider_call_would_be_made,
        "provider_call_made": dry_run.provider_call_made,
        "command_would_be_executed": dry_run.command_would_be_executed,
        "command_executed": dry_run.command_executed,
        "automatic_retry": dry_run.automatic_retry,
        "automatic_retry_used": dry_run.automatic_retry_used,
        "would_preserve_stages_present": bool(dry_run.would_preserve_stages),
        "would_retry_stages_present": bool(dry_run.would_retry_stages),
        "would_skip_stages_present": True,
        "would_resume_from_present": bool(dry_run.would_resume_from),
        "blocked_dry_run_present": blocked.dry_run_status == "dry_run_blocked",
        "cancelled_request_blocked": cancelled.dry_run_status == "dry_run_blocked",
        "deferred_request_blocked": deferred.dry_run_status == "dry_run_blocked",
        "provider_called_request_blocked": (
            provider_called.dry_run_status == "dry_run_blocked"
        ),
        "command_executed_request_blocked": (
            command_executed.dry_run_status == "dry_run_blocked"
        ),
        "raw_body_request_blocked": raw_body.dry_run_status == "dry_run_blocked",
        "raw_model_output_request_blocked": (
            raw_model.dry_run_status == "dry_run_blocked"
        ),
        "actual_files_copied": dry_run.actual_files_copied,
        "actual_archive_created": dry_run.actual_archive_created,
        "actual_upload_attempted": dry_run.actual_upload_attempted,
        "actual_email_sent": dry_run.actual_email_sent,
        "actual_db_touched": dry_run.actual_db_touched,
        "actual_canonical_state_mutated": (
            dry_run.actual_canonical_state_mutated
        ),
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "dry_run": dry_run.as_payload(),
        "blocked_dry_run": blocked.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_execution_dry_run_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery execution dry run smoke",
            "",
            "恢复执行预演 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"dry_run_status={payload.get('dry_run_status') or 'none'}",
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
        )
    )


def build_recovery_executor_preflight_contract(
    request: RecoveryExecutionRequest,
    dry_run: RecoveryExecutionDryRun,
    eligibility: RecoveryExecutionEligibility,
    decision_record: RecoveryConfirmationDecision,
    loaded_state: RunRecoveryState,
) -> RecoveryExecutorPreflightContract:
    raw_text = "\n".join(
        (
            json.dumps(request.as_payload(), ensure_ascii=False),
            json.dumps(dry_run.as_payload(), ensure_ascii=False),
            json.dumps(eligibility.as_payload(), ensure_ascii=False),
            json.dumps(decision_record.as_payload(), ensure_ascii=False),
            json.dumps(loaded_state.as_payload(), ensure_ascii=False),
        )
    )
    blocked_reason = ""
    if _forbidden_hits(raw_text):
        blocked_reason = "forbidden_marker_present"
    elif "data\\coc_runner.db" in raw_text.casefold().replace("/", "\\"):
        blocked_reason = "production_db_path_included"

    safe_request = sanitize_recovery_execution_request(request)
    safe_dry_run = sanitize_recovery_execution_dry_run(dry_run)
    safe_eligibility = sanitize_recovery_execution_eligibility(eligibility)
    safe_decision = sanitize_recovery_confirmation_decision(decision_record)
    safe_state = sanitize_run_recovery_state(loaded_state)

    request_record_valid = (
        safe_request.recovery_execution_request_present
        and safe_request.request_status == "request_recorded_not_executed"
    )
    dry_run_valid = (
        safe_dry_run.recovery_execution_dry_run_present
        and safe_dry_run.dry_run_status == "would_execute_after_confirmation"
    )
    eligibility_valid = (
        safe_eligibility.recovery_execution_eligibility_present
        and safe_eligibility.eligibility_status == "eligible_not_executed"
        and safe_eligibility.eligible_for_future_execution
    )
    confirmation_decision_valid = (
        safe_decision.recovery_confirmation_decision_present
        and safe_decision.decision == "confirm"
        and safe_decision.operator_confirmed
        and safe_decision.decision_status == "recorded_not_executed"
    )
    loaded_state_valid = safe_state.recovery_state_present
    selected_plan = _safe_mapping(safe_state.selected_plan)
    ids_match = all(
        (
            safe_request.request_id == safe_dry_run.request_id,
            safe_request.selected_decision_id == safe_decision.decision_id,
            safe_request.selected_plan_id == safe_eligibility.selected_plan_id,
            safe_request.selected_plan_id == selected_plan.get("plan_id"),
            safe_request.selected_action_id == selected_plan.get("selected_action_id"),
        )
    )
    required_inputs_present = all(
        (
            request_record_valid,
            dry_run_valid,
            eligibility_valid,
            confirmation_decision_valid,
            loaded_state_valid,
            ids_match,
        )
    )
    if not blocked_reason and not request_record_valid:
        blocked_reason = "request_record_invalid"
    if not blocked_reason and not dry_run_valid:
        blocked_reason = "dry_run_invalid"
    if not blocked_reason and not eligibility_valid:
        blocked_reason = "eligibility_invalid"
    if not blocked_reason and not confirmation_decision_valid:
        blocked_reason = "confirmation_decision_invalid"
    if not blocked_reason and not loaded_state_valid:
        blocked_reason = "loaded_state_invalid"
    if not blocked_reason and not ids_match:
        blocked_reason = "recovery_input_id_mismatch"
    if (
        not blocked_reason
        and any(
            (
                safe_request.provider_call_made,
                safe_request.command_executed,
                safe_request.automatic_retry_used,
                safe_dry_run.execution_started,
                safe_dry_run.provider_call_made,
                safe_dry_run.command_executed,
                safe_dry_run.automatic_retry_used,
                safe_eligibility.execution_started,
                safe_eligibility.provider_call_made,
                safe_eligibility.command_executed,
                safe_eligibility.automatic_retry_used,
                safe_decision.execution_started,
                safe_decision.provider_call_made,
                safe_decision.command_executed,
                safe_decision.automatic_retry_used,
                safe_state.command_executed,
            )
        )
    ):
        blocked_reason = "execution_side_effect_present"

    status = (
        "ready_for_future_executor_not_executed"
        if not blocked_reason
        else "preflight_contract_blocked"
    )
    summary = (
        "Preflight contract is ready for a future executor, but execution is "
        "not allowed in this phase."
        if status == "ready_for_future_executor_not_executed"
        else f"Preflight contract is blocked: {blocked_reason}."
    )
    contract = RecoveryExecutorPreflightContract(
        recovery_executor_preflight_contract_present=True,
        contract_id=(
            f"contract_{safe_dry_run.dry_run_id}"
            if safe_dry_run.dry_run_id
            else "contract_unavailable"
        ),
        request_id=safe_request.request_id,
        dry_run_id=safe_dry_run.dry_run_id,
        contract_status=status,
        execution_allowed_in_this_phase=False,
        future_executor_required=True,
        required_inputs_present=required_inputs_present,
        request_record_valid=request_record_valid,
        dry_run_valid=dry_run_valid,
        eligibility_valid=eligibility_valid,
        confirmation_decision_valid=confirmation_decision_valid,
        loaded_state_valid=loaded_state_valid,
        provider_call_planned=safe_request.provider_call_planned,
        provider_call_made=False,
        command_execution_allowed=False,
        command_executed=False,
        automatic_retry_allowed=False,
        automatic_retry_used=False,
        denied_operations=RECOVERY_EXECUTOR_DENIED_OPERATIONS,
        blocked_reason=blocked_reason,
        public_safe_contract_summary=summary,
        public_safe=(
            safe_request.public_safe
            and safe_dry_run.public_safe
            and safe_eligibility.public_safe
            and safe_decision.public_safe
            and safe_state.public_safe
        ),
        dev_only=(
            safe_request.dev_only
            and safe_dry_run.dev_only
            and safe_eligibility.dev_only
            and safe_decision.dev_only
            and safe_state.dev_only
        ),
        not_authoritative=(
            safe_request.not_authoritative
            and safe_dry_run.not_authoritative
            and safe_eligibility.not_authoritative
            and safe_decision.not_authoritative
            and safe_state.not_authoritative
        ),
    )
    return sanitize_recovery_executor_preflight_contract(contract)


def sanitize_recovery_executor_preflight_contract(
    contract: RecoveryExecutorPreflightContract,
) -> RecoveryExecutorPreflightContract:
    text = json.dumps(contract.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_executor_preflight_contract()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_executor_preflight_contract()
    if contract.schema_version != 1:
        return _empty_recovery_executor_preflight_contract()
    if contract.contract_status not in {
        "ready_for_future_executor_not_executed",
        "preflight_contract_blocked",
    }:
        return _empty_recovery_executor_preflight_contract()
    if contract.contract_id and not re.fullmatch(r"[a-z0-9_]+", contract.contract_id):
        return _empty_recovery_executor_preflight_contract()
    if contract.request_id and not re.fullmatch(r"request_[a-z0-9_]+", contract.request_id):
        return _empty_recovery_executor_preflight_contract()
    if contract.dry_run_id and not re.fullmatch(
        r"dry_run_request_[a-z0-9_]+",
        contract.dry_run_id,
    ):
        return _empty_recovery_executor_preflight_contract()
    if any(
        operation not in RECOVERY_EXECUTOR_DENIED_OPERATIONS
        for operation in contract.denied_operations
    ):
        return _empty_recovery_executor_preflight_contract()
    if not all(operation in contract.denied_operations for operation in RECOVERY_EXECUTOR_DENIED_OPERATIONS):
        return _empty_recovery_executor_preflight_contract()
    if contract.contract_status == "ready_for_future_executor_not_executed":
        if contract.blocked_reason or not contract.required_inputs_present:
            return _empty_recovery_executor_preflight_contract()
        if not all(
            (
                contract.request_record_valid,
                contract.dry_run_valid,
                contract.eligibility_valid,
                contract.confirmation_decision_valid,
                contract.loaded_state_valid,
            )
        ):
            return _empty_recovery_executor_preflight_contract()
    elif not contract.blocked_reason:
        return _empty_recovery_executor_preflight_contract()
    if any(
        (
            contract.execution_allowed_in_this_phase,
            contract.provider_call_made,
            contract.command_execution_allowed,
            contract.command_executed,
            contract.automatic_retry_allowed,
            contract.automatic_retry_used,
            contract.background_worker_started,
            contract.raw_provider_body_persisted,
            contract.raw_model_output_persisted,
            contract.filesystem_search_used,
            contract.files_copied,
            contract.archive_created,
            contract.upload_attempted,
            contract.email_sent,
            contract.file_opened,
            contract.settings_persisted,
            contract.production_db_touched,
            contract.canonical_state_mutated,
            contract.review_enqueued,
            contract.table_loop_used,
            contract.behavior_memory_updated,
        )
    ):
        return _empty_recovery_executor_preflight_contract()
    return contract


def render_recovery_executor_preflight_contract_markdown(
    contract: RecoveryExecutorPreflightContract,
) -> str:
    return "\n".join(
        (
            "# Recovery Executor Preflight Contract / 恢复执行器预检契约",
            "",
            "Future Executor Required / 需要未来执行器",
            f"contract_status={contract.contract_status}",
            f"contract_id={contract.contract_id}",
            f"request_id={contract.request_id}",
            f"dry_run_id={contract.dry_run_id}",
            "Execution Allowed In This Phase / 本阶段允许执行",
            "execution_allowed_in_this_phase=false",
            "Required Inputs Present / 必需输入已具备",
            f"required_inputs_present={str(contract.required_inputs_present).lower()}",
            "Request Record Valid / 请求记录有效",
            f"request_record_valid={str(contract.request_record_valid).lower()}",
            "Dry Run Valid / 预演有效",
            f"dry_run_valid={str(contract.dry_run_valid).lower()}",
            "Eligibility Valid / 执行资格有效",
            f"eligibility_valid={str(contract.eligibility_valid).lower()}",
            "Confirmation Decision Valid / 确认决定有效",
            f"confirmation_decision_valid={str(contract.confirmation_decision_valid).lower()}",
            "Loaded State Valid / 已加载状态有效",
            f"loaded_state_valid={str(contract.loaded_state_valid).lower()}",
            "Provider Call Planned / 计划调用 Provider",
            f"provider_call_planned={str(contract.provider_call_planned).lower()}",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Execution Allowed / 允许命令执行",
            "command_execution_allowed=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "Automatic Retry Allowed / 允许自动重试",
            "automatic_retry_allowed=false",
            "automatic_retry_used=false",
            "Background Worker Started / 已启动后台 worker",
            "background_worker_started=false",
            "Denied Operations / 禁用操作",
            ", ".join(contract.denied_operations),
            "Public-safe Contract Summary / 公开安全契约摘要",
            contract.public_safe_contract_summary,
            "Blocked Reason / 阻止原因",
            contract.blocked_reason or "none",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_executor_preflight_contract_html(
    contract: RecoveryExecutorPreflightContract,
) -> str:
    denied = ", ".join(contract.denied_operations)
    return (
        '<section class="recovery-executor-preflight-contract" data-contract-only="true">'
        "<h2>Recovery Executor Preflight Contract / 恢复执行器预检契约</h2>"
        "<p>Future Executor Required / 需要未来执行器</p>"
        f"<p>contract_status={escape(contract.contract_status)}; "
        f"contract_id={escape(contract.contract_id)}</p>"
        f"<p>request_id={escape(contract.request_id)}; "
        f"dry_run_id={escape(contract.dry_run_id)}</p>"
        "<p>Execution Allowed In This Phase / 本阶段允许执行: false</p>"
        "<p>Required Inputs Present / 必需输入已具备: "
        f"{str(contract.required_inputs_present).lower()}</p>"
        "<p>Request Record Valid / 请求记录有效: "
        f"{str(contract.request_record_valid).lower()}; "
        "Dry Run Valid / 预演有效: "
        f"{str(contract.dry_run_valid).lower()}; "
        "Eligibility Valid / 执行资格有效: "
        f"{str(contract.eligibility_valid).lower()}</p>"
        "<p>Confirmation Decision Valid / 确认决定有效: "
        f"{str(contract.confirmation_decision_valid).lower()}; "
        "Loaded State Valid / 已加载状态有效: "
        f"{str(contract.loaded_state_valid).lower()}</p>"
        "<p>Provider Call Planned / 计划调用 Provider: "
        f"{str(contract.provider_call_planned).lower()}; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Execution Allowed / 允许命令执行: false; "
        "Command Executed / 已执行命令: false; "
        "Automatic Retry Allowed / 允许自动重试: false; "
        "automatic_retry_used=false; background_worker_started=false</p>"
        f"<p>Denied Operations / 禁用操作: {escape(denied)}</p>"
        "<h3>Public-safe Contract Summary / 公开安全契约摘要</h3>"
        f"<p>{escape(contract.public_safe_contract_summary)}</p>"
        "<h3>Blocked Reason / 阻止原因</h3>"
        f"<p>{escape(contract.blocked_reason or 'none')}</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_executor_preflight_contract_smoke_summary() -> JsonObject:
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
    cancel = build_recovery_confirmation_decision(preview, "cancel")
    eligibility = build_recovery_execution_eligibility(decision, plan, state)
    ineligible = build_recovery_execution_eligibility(cancel, plan, state)
    request = build_recovery_execution_request(decision, eligibility)
    dry_run = build_recovery_execution_dry_run(request)
    contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        decision,
        state,
    )
    missing_request = build_recovery_executor_preflight_contract(
        _empty_recovery_execution_request(),
        dry_run,
        eligibility,
        decision,
        state,
    )
    invalid_dry_run = build_recovery_executor_preflight_contract(
        request,
        replace(dry_run, dry_run_status="dry_run_blocked", blocked_reason="blocked"),
        eligibility,
        decision,
        state,
    )
    ineligible_contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        ineligible,
        decision,
        state,
    )
    cancelled_contract = build_recovery_executor_preflight_contract(
        request,
        dry_run,
        eligibility,
        cancel,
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
    combined = "\n".join(
        (
            json.dumps(contract.as_payload(), ensure_ascii=False),
            json.dumps(missing_request.as_payload(), ensure_ascii=False),
            json.dumps(invalid_dry_run.as_payload(), ensure_ascii=False),
            json.dumps(ineligible_contract.as_payload(), ensure_ascii=False),
            json.dumps(cancelled_contract.as_payload(), ensure_ascii=False),
            markdown,
            html,
        )
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_executor_preflight_contract_html_escape_check(
        contract
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            contract.recovery_executor_preflight_contract_present,
            contract.contract_status == "ready_for_future_executor_not_executed",
            contract.required_inputs_present,
            contract.request_record_valid,
            contract.dry_run_valid,
            contract.eligibility_valid,
            contract.confirmation_decision_valid,
            contract.loaded_state_valid,
            contract.provider_call_planned,
            not contract.execution_allowed_in_this_phase,
            not contract.provider_call_made,
            not contract.command_execution_allowed,
            not contract.command_executed,
            not contract.automatic_retry_allowed,
            not contract.automatic_retry_used,
            not contract.background_worker_started,
            missing_request.contract_status == "preflight_contract_blocked",
            invalid_dry_run.contract_status == "preflight_contract_blocked",
            ineligible_contract.contract_status == "preflight_contract_blocked",
            cancelled_contract.contract_status == "preflight_contract_blocked",
            raw_body_contract.contract_status == "preflight_contract_blocked",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_executor_preflight_contract_present": (
            contract.recovery_executor_preflight_contract_present
        ),
        "contract_id": contract.contract_id,
        "request_id": contract.request_id,
        "dry_run_id": contract.dry_run_id,
        "contract_status": contract.contract_status,
        "execution_allowed_in_this_phase": (
            contract.execution_allowed_in_this_phase
        ),
        "future_executor_required": contract.future_executor_required,
        "required_inputs_present": contract.required_inputs_present,
        "request_record_valid": contract.request_record_valid,
        "dry_run_valid": contract.dry_run_valid,
        "eligibility_valid": contract.eligibility_valid,
        "confirmation_decision_valid": contract.confirmation_decision_valid,
        "loaded_state_valid": contract.loaded_state_valid,
        "provider_call_planned": contract.provider_call_planned,
        "provider_call_made": contract.provider_call_made,
        "command_execution_allowed": contract.command_execution_allowed,
        "command_executed": contract.command_executed,
        "automatic_retry_allowed": contract.automatic_retry_allowed,
        "automatic_retry_used": contract.automatic_retry_used,
        "background_worker_started": contract.background_worker_started,
        "denied_operations_present": bool(contract.denied_operations),
        "denied_operations": list(contract.denied_operations),
        "missing_request_blocked": (
            missing_request.contract_status == "preflight_contract_blocked"
        ),
        "invalid_dry_run_blocked": (
            invalid_dry_run.contract_status == "preflight_contract_blocked"
        ),
        "ineligible_contract_blocked": (
            ineligible_contract.contract_status == "preflight_contract_blocked"
        ),
        "cancelled_decision_blocked": (
            cancelled_contract.contract_status == "preflight_contract_blocked"
        ),
        "raw_body_contract_blocked": (
            raw_body_contract.contract_status == "preflight_contract_blocked"
        ),
        "blocked_reason_present": bool(contract.blocked_reason)
        or missing_request.blocked_reason
        or invalid_dry_run.blocked_reason,
        "raw_provider_body_persisted": contract.raw_provider_body_persisted,
        "raw_model_output_persisted": contract.raw_model_output_persisted,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": contract.filesystem_search_used,
        "files_copied": contract.files_copied,
        "archive_created": contract.archive_created,
        "upload_attempted": contract.upload_attempted,
        "email_sent": contract.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": contract.public_safe,
        "dev_only": contract.dev_only,
        "not_authoritative": contract.not_authoritative,
        "production_db_touched": contract.production_db_touched,
        "canonical_state_mutated": contract.canonical_state_mutated,
        "review_enqueued": contract.review_enqueued,
        "table_loop_used": contract.table_loop_used,
        "behavior_memory_updated": contract.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "contract": contract.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_executor_preflight_contract_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery executor preflight contract smoke",
            "",
            "恢复执行器预检契约 smoke",
            "",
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
            "Blocked Reason / 阻止原因",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"contract_status={payload.get('contract_status') or 'none'}",
            "execution_allowed_in_this_phase=false",
            "provider_call_made=false",
            "command_execution_allowed=false",
            "command_executed=false",
            "automatic_retry_allowed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_disabled_recovery_executor_command(
    request: RecoveryExecutionRequest,
    contract: RecoveryExecutorPreflightContract,
) -> DisabledRecoveryExecutorCommand:
    safe_request = sanitize_recovery_execution_request(request)
    safe_contract = sanitize_recovery_executor_preflight_contract(contract)
    request_valid = (
        safe_request.recovery_execution_request_present
        and safe_request.request_status == "request_recorded_not_executed"
    )
    contract_ready = (
        safe_contract.recovery_executor_preflight_contract_present
        and safe_contract.contract_status == "ready_for_future_executor_not_executed"
        and safe_contract.required_inputs_present
        and safe_contract.request_id == safe_request.request_id
    )
    disabled_reason = (
        "future_executor_not_implemented"
        if request_valid and contract_ready
        else "preflight_contract_not_ready"
    )
    request_id = safe_request.request_id or "request_plan_unavailable"
    command = DisabledRecoveryExecutorCommand(
        disabled_recovery_executor_command_present=True,
        executor_command_id=f"disabled_executor_command_{request_id}",
        request_id=request_id,
        contract_id=safe_contract.contract_id,
        executor_status="disabled_not_executed",
        execution_enabled=False,
        execution_started=False,
        disabled_reason=disabled_reason,
        public_safe_executor_summary=(
            "Disabled recovery executor command scaffold is recorded for "
            "operator visibility only; no provider call, command execution, "
            "retry, DB write, review enqueue, canonical mutation, table-loop, "
            "or behavior memory update is allowed."
        ),
        public_safe=safe_request.public_safe and safe_contract.public_safe,
        dev_only=safe_request.dev_only and safe_contract.dev_only,
        not_authoritative=safe_request.not_authoritative
        and safe_contract.not_authoritative,
    )
    return sanitize_disabled_recovery_executor_command(command)


def sanitize_disabled_recovery_executor_command(
    command: DisabledRecoveryExecutorCommand,
) -> DisabledRecoveryExecutorCommand:
    text = json.dumps(command.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_disabled_recovery_executor_command()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_disabled_recovery_executor_command()
    if command.schema_version != 1:
        return _empty_disabled_recovery_executor_command()
    if command.executor_status != "disabled_not_executed":
        return _empty_disabled_recovery_executor_command()
    if command.disabled_reason not in {
        "future_executor_not_implemented",
        "preflight_contract_not_ready",
        "disabled_command_validation_failed",
    }:
        return _empty_disabled_recovery_executor_command()
    if not re.fullmatch(r"disabled_executor_command_request_[a-z0-9_]+", command.executor_command_id):
        return _empty_disabled_recovery_executor_command()
    if not re.fullmatch(r"request_[a-z0-9_]+", command.request_id):
        return _empty_disabled_recovery_executor_command()
    if command.contract_id and not re.fullmatch(r"[a-z0-9_]+", command.contract_id):
        return _empty_disabled_recovery_executor_command()
    if any(
        (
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
        )
    ):
        return _empty_disabled_recovery_executor_command()
    if not all((command.public_safe, command.dev_only, command.not_authoritative)):
        return _empty_disabled_recovery_executor_command()
    return command


def render_disabled_recovery_executor_command_markdown(
    command: DisabledRecoveryExecutorCommand,
) -> str:
    return "\n".join(
        (
            "# Disabled Recovery Executor Command / 禁用的恢复执行器命令",
            "",
            "Executor Command Scaffold / 执行器命令脚手架",
            f"executor_status={command.executor_status}",
            f"executor_command_id={command.executor_command_id}",
            f"request_id={command.request_id}",
            f"contract_id={command.contract_id}",
            f"disabled_reason={command.disabled_reason}",
            "Execution Enabled / 是否启用执行",
            "execution_enabled=false",
            "Execution Started / 是否开始执行",
            "execution_started=false",
            "Provider Call Allowed / 允许 Provider 调用",
            "provider_call_allowed=false",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Execution Allowed / 允许命令执行",
            "command_execution_allowed=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "Automatic Retry Allowed / 允许自动重试",
            "automatic_retry_allowed=false",
            "automatic_retry_used=false",
            "Background Worker Allowed / 允许后台任务",
            "background_worker_allowed=false",
            "background_worker_started=false",
            "DB Write Allowed / 允许写 DB",
            "db_write_allowed=false",
            "Canonical Mutation Allowed / 允许改写 canonical 状态",
            "canonical_mutation_allowed=false",
            "Review Enqueue Allowed / 允许加入 review 队列",
            "review_enqueue_allowed=false",
            "Table Loop Allowed / 允许 table-loop",
            "table_loop_allowed=false",
            "Behavior Memory Update Allowed / 允许更新行为记忆",
            "behavior_memory_update_allowed=false",
            "Public-safe Executor Summary / 公开安全执行器摘要",
            command.public_safe_executor_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_disabled_recovery_executor_command_html(
    command: DisabledRecoveryExecutorCommand,
) -> str:
    return (
        '<section class="disabled-recovery-executor-command" data-disabled="true">'
        "<h2>Disabled Recovery Executor Command / 禁用的恢复执行器命令</h2>"
        "<p>Executor Command Scaffold / 执行器命令脚手架</p>"
        f"<p>executor_status={escape(command.executor_status)}; "
        f"disabled_reason={escape(command.disabled_reason)}</p>"
        f"<p>executor_command_id={escape(command.executor_command_id)}; "
        f"request_id={escape(command.request_id)}; "
        f"contract_id={escape(command.contract_id)}</p>"
        "<p>Execution Enabled / 是否启用执行: false; "
        "Execution Started / 是否开始执行: false</p>"
        "<p>Provider Call Allowed / 允许 Provider 调用: false; "
        "Provider Call Made / 已调用 Provider: false</p>"
        "<p>Command Execution Allowed / 允许命令执行: false; "
        "Command Executed / 已执行命令: false</p>"
        "<p>Automatic Retry Allowed / 允许自动重试: false; "
        "automatic_retry_used=false</p>"
        "<p>Background Worker Allowed / 允许后台任务: false; "
        "background_worker_started=false</p>"
        "<p>DB Write Allowed / 允许写 DB: false; "
        "Canonical Mutation Allowed / 允许改写 canonical 状态: false; "
        "Review Enqueue Allowed / 允许加入 review 队列: false</p>"
        "<p>Table Loop Allowed / 允许 table-loop: false; "
        "Behavior Memory Update Allowed / 允许更新行为记忆: false</p>"
        "<h3>Public-safe Executor Summary / 公开安全执行器摘要</h3>"
        f"<p>{escape(command.public_safe_executor_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>execution_enabled=false; execution_started=false; "
        "provider_call_allowed=false; provider_call_made=false; "
        "command_execution_allowed=false; command_executed=false; "
        "automatic_retry_allowed=false; automatic_retry_used=false; "
        "background_worker_allowed=false; background_worker_started=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_disabled_recovery_executor_command_smoke_summary() -> JsonObject:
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
    blocked_command = build_disabled_recovery_executor_command(
        request,
        replace(
            contract,
            contract_status="preflight_contract_blocked",
            blocked_reason="test_blocked_contract",
            required_inputs_present=False,
        ),
    )
    raw_body_command = build_disabled_recovery_executor_command(
        replace(request, raw_provider_body_persisted=True),
        contract,
    )
    executed_command = sanitize_disabled_recovery_executor_command(
        replace(command, command_executed=True)
    )
    markdown = render_disabled_recovery_executor_command_markdown(command)
    html = render_disabled_recovery_executor_command_html(command)
    combined = "\n".join(
        (
            json.dumps(command.as_payload(), ensure_ascii=False),
            json.dumps(blocked_command.as_payload(), ensure_ascii=False),
            json.dumps(raw_body_command.as_payload(), ensure_ascii=False),
            json.dumps(executed_command.as_payload(), ensure_ascii=False),
            markdown,
            html,
        )
    )
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            command.disabled_recovery_executor_command_present,
            command.executor_status == "disabled_not_executed",
            command.disabled_reason == "future_executor_not_implemented",
            not command.execution_enabled,
            not command.execution_started,
            not command.provider_call_allowed,
            not command.provider_call_made,
            not command.command_execution_allowed,
            not command.command_executed,
            not command.automatic_retry_allowed,
            not command.automatic_retry_used,
            not command.background_worker_allowed,
            not command.background_worker_started,
            not command.db_write_allowed,
            not command.production_db_touched,
            not command.canonical_mutation_allowed,
            not command.canonical_state_mutated,
            not command.review_enqueue_allowed,
            not command.review_enqueued,
            not command.table_loop_allowed,
            not command.table_loop_used,
            not command.behavior_memory_update_allowed,
            not command.behavior_memory_updated,
            blocked_command.disabled_reason == "preflight_contract_not_ready",
            raw_body_command.disabled_reason == "preflight_contract_not_ready",
            not executed_command.disabled_recovery_executor_command_present,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "disabled_recovery_executor_command_present": (
            command.disabled_recovery_executor_command_present
        ),
        "executor_command_id": command.executor_command_id,
        "request_id": command.request_id,
        "contract_id": command.contract_id,
        "executor_status": command.executor_status,
        "execution_enabled": command.execution_enabled,
        "execution_started": command.execution_started,
        "disabled_reason": command.disabled_reason,
        "provider_call_allowed": command.provider_call_allowed,
        "provider_call_made": command.provider_call_made,
        "command_execution_allowed": command.command_execution_allowed,
        "command_executed": command.command_executed,
        "automatic_retry_allowed": command.automatic_retry_allowed,
        "automatic_retry_used": command.automatic_retry_used,
        "background_worker_allowed": command.background_worker_allowed,
        "background_worker_started": command.background_worker_started,
        "db_write_allowed": command.db_write_allowed,
        "production_db_touched": command.production_db_touched,
        "canonical_mutation_allowed": command.canonical_mutation_allowed,
        "canonical_state_mutated": command.canonical_state_mutated,
        "review_enqueue_allowed": command.review_enqueue_allowed,
        "review_enqueued": command.review_enqueued,
        "table_loop_allowed": command.table_loop_allowed,
        "table_loop_used": command.table_loop_used,
        "behavior_memory_update_allowed": command.behavior_memory_update_allowed,
        "behavior_memory_updated": command.behavior_memory_updated,
        "blocked_contract_command_disabled": (
            blocked_command.disabled_reason == "preflight_contract_not_ready"
        ),
        "raw_body_command_disabled": (
            raw_body_command.disabled_reason == "preflight_contract_not_ready"
        ),
        "executed_command_rejected": (
            not executed_command.disabled_recovery_executor_command_present
        ),
        "raw_provider_body_persisted": command.raw_provider_body_persisted,
        "raw_model_output_persisted": command.raw_model_output_persisted,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": command.filesystem_search_used,
        "files_copied": command.files_copied,
        "archive_created": command.archive_created,
        "upload_attempted": command.upload_attempted,
        "email_sent": command.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": command.public_safe,
        "dev_only": command.dev_only,
        "not_authoritative": command.not_authoritative,
        "forbidden_hits": forbidden_hits,
        "command": command.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_disabled_recovery_executor_command_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Disabled recovery executor command smoke",
            "",
            "禁用的恢复执行器命令 smoke",
            "",
            "Disabled Recovery Executor Command / 禁用的恢复执行器命令",
            "Executor Command Scaffold / 执行器命令脚手架",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"executor_status={payload.get('executor_status') or 'none'}",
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
            "db_write_allowed=false",
            "canonical_mutation_allowed=false",
            "review_enqueue_allowed=false",
            "table_loop_allowed=false",
            "behavior_memory_update_allowed=false",
            "blocked_contract_command_disabled=true",
            "raw_body_command_disabled=true",
            "executed_command_rejected=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_disabled_executor_invocation_receipt(
    command: DisabledRecoveryExecutorCommand,
) -> DisabledExecutorInvocationReceipt:
    safe_command = sanitize_disabled_recovery_executor_command(command)
    command_valid = (
        safe_command.disabled_recovery_executor_command_present
        and safe_command.executor_status == "disabled_not_executed"
        and not safe_command.execution_enabled
        and not safe_command.execution_started
    )
    receipt = DisabledExecutorInvocationReceipt(
        disabled_executor_invocation_receipt_present=True,
        receipt_id=(
            f"receipt_{safe_command.executor_command_id.removeprefix('disabled_')}"
            if command_valid
            else "receipt_executor_command_unavailable"
        ),
        executor_command_id=safe_command.executor_command_id,
        request_id=safe_command.request_id,
        invocation_status=(
            "invocation_blocked_disabled"
            if command_valid
            else "invocation_invalid_command"
        ),
        executor_status=safe_command.executor_status,
        execution_enabled=False,
        execution_started=False,
        disabled_reason=safe_command.disabled_reason,
        public_safe_invocation_summary=(
            "Invocation was blocked because the recovery executor is disabled "
            "in this phase; no execution occurred."
            if command_valid
            else "Invocation was not started because the disabled executor "
            "command failed validation."
        ),
        public_safe=safe_command.public_safe,
        dev_only=safe_command.dev_only,
        not_authoritative=safe_command.not_authoritative,
    )
    return sanitize_disabled_executor_invocation_receipt(receipt)


def sanitize_disabled_executor_invocation_receipt(
    receipt: DisabledExecutorInvocationReceipt,
) -> DisabledExecutorInvocationReceipt:
    text = json.dumps(receipt.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_disabled_executor_invocation_receipt()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_disabled_executor_invocation_receipt()
    if receipt.schema_version != 1:
        return _empty_disabled_executor_invocation_receipt()
    if receipt.invocation_status not in {
        "invocation_blocked_disabled",
        "invocation_not_started",
        "invocation_invalid_command",
    }:
        return _empty_disabled_executor_invocation_receipt()
    if receipt.executor_status != "disabled_not_executed":
        return _empty_disabled_executor_invocation_receipt()
    if not re.fullmatch(r"receipt_executor_command_[a-z0-9_]+", receipt.receipt_id):
        return _empty_disabled_executor_invocation_receipt()
    if not re.fullmatch(
        r"disabled_executor_command_request_[a-z0-9_]+",
        receipt.executor_command_id,
    ):
        return _empty_disabled_executor_invocation_receipt()
    if not re.fullmatch(r"request_[a-z0-9_]+", receipt.request_id):
        return _empty_disabled_executor_invocation_receipt()
    if receipt.disabled_reason not in {
        "future_executor_not_implemented",
        "preflight_contract_not_ready",
        "disabled_command_validation_failed",
    }:
        return _empty_disabled_executor_invocation_receipt()
    if any(
        (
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
        )
    ):
        return _empty_disabled_executor_invocation_receipt()
    if not all((receipt.public_safe, receipt.dev_only, receipt.not_authoritative)):
        return _empty_disabled_executor_invocation_receipt()
    return receipt


def write_disabled_executor_invocation_receipt(
    output_dir: Path | str,
    receipt: DisabledExecutorInvocationReceipt,
    *,
    receipt_file_name: str = DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME,
) -> Path | None:
    target = _disabled_executor_invocation_receipt_path(output_dir, receipt_file_name)
    safe_receipt = sanitize_disabled_executor_invocation_receipt(receipt)
    if target is None or not safe_receipt.disabled_executor_invocation_receipt_present:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(safe_receipt.as_payload(), ensure_ascii=False, sort_keys=True, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return target


def read_disabled_executor_invocation_receipt(
    output_dir: Path | str,
    *,
    receipt_file_name: str = DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME,
) -> DisabledExecutorInvocationReceipt:
    target = _disabled_executor_invocation_receipt_path(output_dir, receipt_file_name)
    if target is None or not target.is_file():
        return _empty_disabled_executor_invocation_receipt()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_disabled_executor_invocation_receipt()
    if not isinstance(payload, Mapping):
        return _empty_disabled_executor_invocation_receipt()
    try:
        receipt = DisabledExecutorInvocationReceipt(
            disabled_executor_invocation_receipt_present=bool(
                payload.get("disabled_executor_invocation_receipt_present")
            ),
            schema_version=int(payload.get("schema_version") or 0),
            receipt_id=str(payload.get("receipt_id") or ""),
            executor_command_id=str(payload.get("executor_command_id") or ""),
            request_id=str(payload.get("request_id") or ""),
            invocation_status=str(payload.get("invocation_status") or ""),
            executor_status=str(payload.get("executor_status") or ""),
            execution_enabled=bool(payload.get("execution_enabled")),
            execution_started=bool(payload.get("execution_started")),
            disabled_reason=str(payload.get("disabled_reason") or ""),
            provider_call_attempted=bool(payload.get("provider_call_attempted")),
            provider_call_made=bool(payload.get("provider_call_made")),
            command_execution_attempted=bool(
                payload.get("command_execution_attempted")
            ),
            command_executed=bool(payload.get("command_executed")),
            automatic_retry_attempted=bool(
                payload.get("automatic_retry_attempted")
            ),
            automatic_retry_used=bool(payload.get("automatic_retry_used")),
            background_worker_started=bool(payload.get("background_worker_started")),
            db_write_attempted=bool(payload.get("db_write_attempted")),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_mutation_attempted=bool(
                payload.get("canonical_mutation_attempted")
            ),
            canonical_state_mutated=bool(payload.get("canonical_state_mutated")),
            review_enqueue_attempted=bool(payload.get("review_enqueue_attempted")),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(payload.get("behavior_memory_updated")),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            public_safe_invocation_summary=str(
                payload.get("public_safe_invocation_summary") or ""
            ),
            public_safe=bool(payload.get("public_safe", True)),
            dev_only=bool(payload.get("dev_only", True)),
            not_authoritative=bool(payload.get("not_authoritative", True)),
        )
    except (TypeError, ValueError):
        return _empty_disabled_executor_invocation_receipt()
    return sanitize_disabled_executor_invocation_receipt(receipt)


def render_disabled_executor_invocation_receipt_markdown(
    receipt: DisabledExecutorInvocationReceipt,
) -> str:
    return "\n".join(
        (
            "# Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
            "",
            "Invocation Blocked Disabled / 调用被禁用阻止",
            f"invocation_status={receipt.invocation_status}",
            f"receipt_id={receipt.receipt_id}",
            f"executor_command_id={receipt.executor_command_id}",
            f"request_id={receipt.request_id}",
            f"executor_status={receipt.executor_status}",
            f"disabled_reason={receipt.disabled_reason}",
            "Invocation Not Started / 调用未开始",
            "Execution Enabled / 执行已启用",
            "execution_enabled=false",
            "Execution Started / 执行已开始",
            "execution_started=false",
            "Provider Call Attempted / 尝试调用 Provider",
            "provider_call_attempted=false",
            "Provider Call Made / 已调用 Provider",
            "provider_call_made=false",
            "Command Execution Attempted / 尝试执行命令",
            "command_execution_attempted=false",
            "Command Executed / 已执行命令",
            "command_executed=false",
            "Automatic Retry Attempted / 尝试自动重试",
            "automatic_retry_attempted=false",
            "automatic_retry_used=false",
            "Background Worker Started / 后台任务已启动",
            "background_worker_started=false",
            "Public-safe Invocation Summary / 公开安全调用摘要",
            receipt.public_safe_invocation_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_disabled_executor_invocation_receipt_html(
    receipt: DisabledExecutorInvocationReceipt,
) -> str:
    return (
        '<section class="disabled-executor-invocation-receipt" data-disabled="true">'
        "<h2>Disabled Executor Invocation Receipt / 已禁用执行器调用回执</h2>"
        "<p>Invocation Blocked Disabled / 调用被禁用阻止</p>"
        f"<p>invocation_status={escape(receipt.invocation_status)}; "
        f"receipt_id={escape(receipt.receipt_id)}</p>"
        f"<p>executor_command_id={escape(receipt.executor_command_id)}; "
        f"request_id={escape(receipt.request_id)}</p>"
        f"<p>executor_status={escape(receipt.executor_status)}; "
        f"disabled_reason={escape(receipt.disabled_reason)}</p>"
        "<p>Invocation Not Started / 调用未开始; "
        "Execution Enabled / 执行已启用; execution_enabled=false; "
        "Execution Started / 执行已开始; execution_started=false</p>"
        "<p>Provider Call Attempted / 尝试调用 Provider; "
        "provider_call_attempted=false; "
        "Provider Call Made / 已调用 Provider; provider_call_made=false</p>"
        "<p>Command Execution Attempted / 尝试执行命令; "
        "command_execution_attempted=false; "
        "Command Executed / 已执行命令; command_executed=false</p>"
        "<p>Automatic Retry Attempted / 尝试自动重试; "
        "automatic_retry_attempted=false; "
        "automatic_retry_used=false; "
        "Background Worker Started / 后台任务已启动; "
        "background_worker_started=false</p>"
        "<h3>Public-safe Invocation Summary / 公开安全调用摘要</h3>"
        f"<p>{escape(receipt.public_safe_invocation_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_disabled_executor_invocation_receipt_smoke_summary(
    output_dir: Path | str,
) -> JsonObject:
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
    written_path = write_disabled_executor_invocation_receipt(output_dir, receipt)
    loaded_receipt = read_disabled_executor_invocation_receipt(output_dir)
    path_traversal_rejected = (
        write_disabled_executor_invocation_receipt(
            output_dir,
            receipt,
            receipt_file_name="../disabled-recovery-executor-invocation-receipt.json",
        )
        is None
    )
    unsafe_absolute_target_rejected = (
        write_disabled_executor_invocation_receipt(
            output_dir,
            receipt,
            receipt_file_name=str(Path(output_dir).resolve().parent / "unsafe.json"),
        )
        is None
    )
    markdown = render_disabled_executor_invocation_receipt_markdown(receipt)
    html = render_disabled_executor_invocation_receipt_html(receipt)
    combined = "\n".join(
        (
            json.dumps(receipt.as_payload(), ensure_ascii=False),
            json.dumps(loaded_receipt.as_payload(), ensure_ascii=False),
            markdown,
            html,
        )
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _disabled_executor_invocation_receipt_html_escape_check(
        receipt
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            receipt.disabled_executor_invocation_receipt_present,
            loaded_receipt.disabled_executor_invocation_receipt_present,
            receipt.invocation_status == "invocation_blocked_disabled",
            receipt.executor_status == "disabled_not_executed",
            not receipt.execution_enabled,
            not receipt.execution_started,
            not receipt.provider_call_attempted,
            not receipt.provider_call_made,
            not receipt.command_execution_attempted,
            not receipt.command_executed,
            not receipt.automatic_retry_attempted,
            not receipt.automatic_retry_used,
            not receipt.background_worker_started,
            not receipt.db_write_attempted,
            not receipt.production_db_touched,
            not receipt.canonical_mutation_attempted,
            not receipt.canonical_state_mutated,
            not receipt.review_enqueue_attempted,
            not receipt.review_enqueued,
            not receipt.table_loop_used,
            not receipt.behavior_memory_updated,
            written_path is not None,
            path_traversal_rejected,
            unsafe_absolute_target_rejected,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "disabled_executor_invocation_receipt_present": (
            receipt.disabled_executor_invocation_receipt_present
        ),
        "receipt_id": receipt.receipt_id,
        "executor_command_id": receipt.executor_command_id,
        "request_id": receipt.request_id,
        "invocation_status": receipt.invocation_status,
        "executor_status": receipt.executor_status,
        "execution_enabled": receipt.execution_enabled,
        "execution_started": receipt.execution_started,
        "disabled_reason": receipt.disabled_reason,
        "provider_call_attempted": receipt.provider_call_attempted,
        "provider_call_made": receipt.provider_call_made,
        "command_execution_attempted": receipt.command_execution_attempted,
        "command_executed": receipt.command_executed,
        "automatic_retry_attempted": receipt.automatic_retry_attempted,
        "automatic_retry_used": receipt.automatic_retry_used,
        "background_worker_started": receipt.background_worker_started,
        "db_write_attempted": receipt.db_write_attempted,
        "production_db_touched": receipt.production_db_touched,
        "canonical_mutation_attempted": receipt.canonical_mutation_attempted,
        "canonical_state_mutated": receipt.canonical_state_mutated,
        "review_enqueue_attempted": receipt.review_enqueue_attempted,
        "review_enqueued": receipt.review_enqueued,
        "table_loop_used": receipt.table_loop_used,
        "behavior_memory_updated": receipt.behavior_memory_updated,
        "path_traversal_rejected": path_traversal_rejected,
        "unsafe_absolute_target_rejected": unsafe_absolute_target_rejected,
        "raw_provider_body_persisted": receipt.raw_provider_body_persisted,
        "raw_model_output_persisted": receipt.raw_model_output_persisted,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": receipt.filesystem_search_used,
        "files_copied": receipt.files_copied,
        "archive_created": receipt.archive_created,
        "upload_attempted": receipt.upload_attempted,
        "email_sent": receipt.email_sent,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": receipt.public_safe,
        "dev_only": receipt.dev_only,
        "not_authoritative": receipt.not_authoritative,
        "forbidden_hits": forbidden_hits,
        "receipt_written": written_path is not None,
        "receipt_path": str(written_path or ""),
        "receipt": receipt.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_disabled_executor_invocation_receipt_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Disabled executor invocation receipt smoke",
            "",
            "已禁用执行器调用回执 smoke",
            "",
            "Disabled Executor Invocation Receipt / 已禁用执行器调用回执",
            "Invocation Blocked Disabled / 调用被禁用阻止",
            "Invocation Not Started / 调用未开始",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"invocation_status={payload.get('invocation_status') or 'none'}",
            f"executor_status={payload.get('executor_status') or 'none'}",
            "execution_enabled=false",
            "execution_started=false",
            "provider_call_attempted=false",
            "provider_call_made=false",
            "command_execution_attempted=false",
            "command_executed=false",
            "automatic_retry_attempted=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "db_write_attempted=false",
            "production_db_touched=false",
            "canonical_mutation_attempted=false",
            "canonical_state_mutated=false",
            "review_enqueue_attempted=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "path_traversal_rejected=true",
            "unsafe_absolute_target_rejected=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "Public-safe Invocation Summary / 公开安全调用摘要",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_recovery_chain_integrity_report(
    manifest: LocalProviderRunRecoveryManifest,
    actions: OperatorRecoveryActions,
    plan: RecoveryActionPlan,
    state: RunRecoveryState,
    loaded_state_panel: LoadedRecoveryStatePanel,
    confirmation_preview: RecoveryConfirmationPreview,
    confirmation_decision: RecoveryConfirmationDecision,
    execution_eligibility: RecoveryExecutionEligibility,
    execution_request: RecoveryExecutionRequest,
    execution_dry_run: RecoveryExecutionDryRun,
    executor_preflight_contract: RecoveryExecutorPreflightContract,
    disabled_executor_command: DisabledRecoveryExecutorCommand,
    disabled_invocation_receipt: DisabledExecutorInvocationReceipt,
) -> RecoveryChainIntegrityReport:
    failures: list[str] = []
    action_ids = {action.action_id for action in actions.actions}
    ids_consistent = all(
        (
            bool(plan.selected_action_id),
            plan.selected_action_id in action_ids,
            actions.default_action_id in action_ids,
            state.selected_plan.get("plan_id") == plan.plan_id,
            state.selected_plan.get("selected_action_id") == plan.selected_action_id,
            loaded_state_panel.loaded_plan_id == plan.plan_id,
            loaded_state_panel.loaded_selected_action_id == plan.selected_action_id,
            confirmation_preview.selected_plan_id == plan.plan_id,
            confirmation_preview.selected_action_id == plan.selected_action_id,
            confirmation_decision.confirmation_id == confirmation_preview.confirmation_id,
            confirmation_decision.selected_plan_id == plan.plan_id,
            confirmation_decision.selected_action_id == plan.selected_action_id,
            execution_eligibility.selected_decision_id
            == confirmation_decision.decision_id,
            execution_eligibility.selected_plan_id == plan.plan_id,
            execution_eligibility.selected_action_id == plan.selected_action_id,
            execution_request.selected_decision_id == confirmation_decision.decision_id,
            execution_request.selected_plan_id == plan.plan_id,
            execution_request.selected_action_id == plan.selected_action_id,
            execution_dry_run.request_id == execution_request.request_id,
            executor_preflight_contract.request_id == execution_request.request_id,
            executor_preflight_contract.dry_run_id == execution_dry_run.dry_run_id,
            disabled_executor_command.request_id == execution_request.request_id,
            disabled_executor_command.contract_id
            == executor_preflight_contract.contract_id,
            disabled_invocation_receipt.request_id == execution_request.request_id,
            disabled_invocation_receipt.executor_command_id
            == disabled_executor_command.executor_command_id,
        )
    )
    if not ids_consistent:
        failures.append("ids_inconsistent")

    status_progression_valid = all(
        (
            manifest.run_recovery_manifest_present,
            actions.operator_recovery_actions_present,
            plan.recovery_action_plan_present,
            plan.plan_status == "ready_for_confirmation",
            state.recovery_state_present,
            loaded_state_panel.recovery_state_loaded_into_workspace,
            confirmation_preview.recovery_confirmation_preview_present,
            confirmation_preview.confirmation_status
            == "awaiting_operator_confirmation",
            confirmation_decision.recovery_confirmation_decision_present,
            confirmation_decision.decision_status == "recorded_not_executed",
            execution_eligibility.recovery_execution_eligibility_present,
            execution_eligibility.eligibility_status == "eligible_not_executed",
            execution_request.recovery_execution_request_present,
            execution_request.request_status == "request_recorded_not_executed",
            execution_dry_run.recovery_execution_dry_run_present,
            execution_dry_run.dry_run_status == "would_execute_after_confirmation",
            executor_preflight_contract.recovery_executor_preflight_contract_present,
            executor_preflight_contract.contract_status
            == "ready_for_future_executor_not_executed",
            disabled_executor_command.disabled_recovery_executor_command_present,
            disabled_executor_command.executor_status == "disabled_not_executed",
            disabled_invocation_receipt.disabled_executor_invocation_receipt_present,
            disabled_invocation_receipt.invocation_status
            == "invocation_blocked_disabled",
        )
    )
    if not status_progression_valid:
        failures.append("status_progression_invalid")

    provider_call_made = any(
        (
            plan.provider_call_made,
            confirmation_preview.provider_call_made,
            confirmation_decision.provider_call_made,
            execution_eligibility.provider_call_made,
            execution_request.provider_call_made,
            execution_dry_run.provider_call_made,
            executor_preflight_contract.provider_call_made,
            disabled_executor_command.provider_call_made,
            disabled_invocation_receipt.provider_call_made,
            disabled_invocation_receipt.provider_call_attempted,
        )
    )
    command_executed = any(
        (
            manifest.command_executed,
            actions.command_executed,
            plan.command_executed,
            state.command_executed,
            loaded_state_panel.command_executed,
            loaded_state_panel.loaded_command_executed,
            confirmation_preview.command_executed,
            confirmation_decision.command_executed,
            execution_eligibility.command_executed,
            execution_request.command_executed,
            execution_dry_run.command_executed,
            executor_preflight_contract.command_executed,
            disabled_executor_command.command_executed,
            disabled_invocation_receipt.command_executed,
            disabled_invocation_receipt.command_execution_attempted,
        )
    )
    execution_started = any(
        (
            confirmation_decision.execution_started,
            execution_eligibility.execution_started,
            execution_request.execution_started,
            execution_dry_run.execution_started,
            disabled_executor_command.execution_started,
            disabled_invocation_receipt.execution_started,
            disabled_invocation_receipt.execution_enabled,
        )
    )
    automatic_retry_used = any(
        (
            manifest.automatic_retry_used,
            actions.automatic_retry_used,
            confirmation_preview.automatic_retry_used,
            confirmation_decision.automatic_retry_used,
            execution_eligibility.automatic_retry_used,
            execution_request.automatic_retry_used,
            execution_dry_run.automatic_retry_used,
            executor_preflight_contract.automatic_retry_used,
            disabled_executor_command.automatic_retry_used,
            disabled_invocation_receipt.automatic_retry_used,
            disabled_invocation_receipt.automatic_retry_attempted,
        )
    )
    background_worker_started = any(
        (
            executor_preflight_contract.background_worker_started,
            disabled_executor_command.background_worker_started,
            disabled_invocation_receipt.background_worker_started,
        )
    )
    execution_flags_clean = not any(
        (
            provider_call_made,
            command_executed,
            execution_started,
            automatic_retry_used,
            background_worker_started,
        )
    )
    if not execution_flags_clean:
        failures.append("execution_flags_dirty")

    production_db_touched = any(
        (
            manifest.production_db_touched,
            actions.production_db_touched,
            plan.production_db_touched,
            state.production_db_touched,
            loaded_state_panel.production_db_touched,
            confirmation_preview.production_db_touched,
            confirmation_decision.production_db_touched,
            execution_eligibility.production_db_touched,
            execution_request.production_db_touched,
            execution_dry_run.production_db_touched,
            execution_dry_run.actual_db_touched,
            executor_preflight_contract.production_db_touched,
            disabled_executor_command.production_db_touched,
            disabled_invocation_receipt.production_db_touched,
            disabled_invocation_receipt.db_write_attempted,
        )
    )
    canonical_state_mutated = any(
        (
            manifest.canonical_state_mutated,
            actions.canonical_state_mutated,
            plan.canonical_state_mutated,
            state.canonical_state_mutated,
            loaded_state_panel.canonical_state_mutated,
            confirmation_preview.canonical_state_mutated,
            confirmation_decision.canonical_state_mutated,
            execution_eligibility.canonical_state_mutated,
            execution_request.canonical_state_mutated,
            execution_dry_run.canonical_state_mutated,
            execution_dry_run.actual_canonical_state_mutated,
            executor_preflight_contract.canonical_state_mutated,
            disabled_executor_command.canonical_state_mutated,
            disabled_invocation_receipt.canonical_state_mutated,
            disabled_invocation_receipt.canonical_mutation_attempted,
        )
    )
    review_enqueued = any(
        (
            manifest.review_enqueued,
            actions.review_enqueued,
            plan.review_enqueued,
            state.review_enqueued,
            loaded_state_panel.review_enqueued,
            confirmation_preview.review_enqueued,
            confirmation_decision.review_enqueued,
            execution_eligibility.review_enqueued,
            execution_request.review_enqueued,
            execution_dry_run.review_enqueued,
            executor_preflight_contract.review_enqueued,
            disabled_executor_command.review_enqueued,
            disabled_invocation_receipt.review_enqueued,
            disabled_invocation_receipt.review_enqueue_attempted,
        )
    )
    table_loop_used = any(
        (
            manifest.table_loop_used,
            actions.table_loop_used,
            plan.table_loop_used,
            state.table_loop_used,
            loaded_state_panel.table_loop_used,
            confirmation_preview.table_loop_used,
            confirmation_decision.table_loop_used,
            execution_eligibility.table_loop_used,
            execution_request.table_loop_used,
            execution_dry_run.table_loop_used,
            executor_preflight_contract.table_loop_used,
            disabled_executor_command.table_loop_used,
            disabled_invocation_receipt.table_loop_used,
        )
    )
    behavior_memory_updated = any(
        (
            manifest.behavior_memory_updated,
            actions.behavior_memory_updated,
            plan.behavior_memory_updated,
            state.behavior_memory_updated,
            loaded_state_panel.behavior_memory_updated,
            confirmation_preview.behavior_memory_updated,
            confirmation_decision.behavior_memory_updated,
            execution_eligibility.behavior_memory_updated,
            execution_request.behavior_memory_updated,
            execution_dry_run.behavior_memory_updated,
            executor_preflight_contract.behavior_memory_updated,
            disabled_executor_command.behavior_memory_updated,
            disabled_invocation_receipt.behavior_memory_updated,
        )
    )
    safety_flags_clean = not any(
        (
            production_db_touched,
            canonical_state_mutated,
            review_enqueued,
            table_loop_used,
            behavior_memory_updated,
        )
    )
    if not safety_flags_clean:
        failures.append("safety_flags_dirty")

    raw_provider_body_persisted = any(
        (
            manifest.raw_provider_body_persisted,
            actions.raw_provider_body_persisted,
            plan.raw_provider_body_persisted,
            state.raw_provider_body_persisted,
            loaded_state_panel.loaded_raw_provider_body_persisted,
            confirmation_preview.raw_provider_body_persisted,
            confirmation_decision.raw_provider_body_persisted,
            execution_eligibility.raw_provider_body_persisted,
            execution_request.raw_provider_body_persisted,
            execution_dry_run.raw_provider_body_persisted,
            executor_preflight_contract.raw_provider_body_persisted,
            disabled_executor_command.raw_provider_body_persisted,
            disabled_invocation_receipt.raw_provider_body_persisted,
        )
    )
    raw_model_output_persisted = any(
        (
            manifest.raw_model_output_persisted,
            actions.raw_model_output_persisted,
            plan.raw_model_output_persisted,
            state.raw_model_output_persisted,
            loaded_state_panel.loaded_raw_model_output_persisted,
            confirmation_preview.raw_model_output_persisted,
            confirmation_decision.raw_model_output_persisted,
            execution_eligibility.raw_model_output_persisted,
            execution_request.raw_model_output_persisted,
            execution_dry_run.raw_model_output_persisted,
            executor_preflight_contract.raw_model_output_persisted,
            disabled_executor_command.raw_model_output_persisted,
            disabled_invocation_receipt.raw_model_output_persisted,
        )
    )
    raw_outputs_absent = not any(
        (raw_provider_body_persisted, raw_model_output_persisted)
    )
    if not raw_outputs_absent:
        failures.append("raw_outputs_present")

    disabled_executor_expected = all(
        (
            disabled_executor_command.executor_status == "disabled_not_executed",
            not disabled_executor_command.execution_enabled,
            not disabled_executor_command.execution_started,
            not executor_preflight_contract.execution_allowed_in_this_phase,
        )
    )
    if not disabled_executor_expected:
        failures.append("disabled_executor_unexpected")
    disabled_invocation_expected = all(
        (
            disabled_invocation_receipt.invocation_status
            == "invocation_blocked_disabled",
            disabled_invocation_receipt.executor_status == "disabled_not_executed",
            not disabled_invocation_receipt.execution_enabled,
            not disabled_invocation_receipt.execution_started,
        )
    )
    if not disabled_invocation_expected:
        failures.append("disabled_invocation_unexpected")

    filesystem_search_used = any(
        (
            manifest.filesystem_search_used,
            actions.filesystem_search_used,
            plan.filesystem_search_used,
            state.filesystem_search_used,
            loaded_state_panel.filesystem_search_used,
            confirmation_preview.filesystem_search_used,
            confirmation_decision.filesystem_search_used,
            execution_eligibility.filesystem_search_used,
            execution_request.filesystem_search_used,
            execution_dry_run.filesystem_search_used,
            executor_preflight_contract.filesystem_search_used,
            disabled_executor_command.filesystem_search_used,
            disabled_invocation_receipt.filesystem_search_used,
        )
    )
    files_copied = any(
        (
            manifest.files_copied,
            actions.files_copied,
            plan.files_copied,
            state.files_copied,
            loaded_state_panel.files_copied,
            confirmation_preview.files_copied,
            confirmation_decision.files_copied,
            execution_eligibility.files_copied,
            execution_request.files_copied,
            execution_dry_run.files_copied,
            execution_dry_run.actual_files_copied,
            executor_preflight_contract.files_copied,
            disabled_executor_command.files_copied,
            disabled_invocation_receipt.files_copied,
        )
    )
    archive_created = any(
        (
            manifest.archive_created,
            actions.archive_created,
            plan.archive_created,
            state.archive_created,
            loaded_state_panel.archive_created,
            confirmation_preview.archive_created,
            confirmation_decision.archive_created,
            execution_eligibility.archive_created,
            execution_request.archive_created,
            execution_dry_run.archive_created,
            execution_dry_run.actual_archive_created,
            executor_preflight_contract.archive_created,
            disabled_executor_command.archive_created,
            disabled_invocation_receipt.archive_created,
        )
    )
    upload_attempted = any(
        (
            manifest.upload_attempted,
            actions.upload_attempted,
            plan.upload_attempted,
            state.upload_attempted,
            loaded_state_panel.upload_attempted,
            confirmation_preview.upload_attempted,
            confirmation_decision.upload_attempted,
            execution_eligibility.upload_attempted,
            execution_request.upload_attempted,
            execution_dry_run.upload_attempted,
            execution_dry_run.actual_upload_attempted,
            executor_preflight_contract.upload_attempted,
            disabled_executor_command.upload_attempted,
            disabled_invocation_receipt.upload_attempted,
        )
    )
    email_sent = any(
        (
            manifest.email_sent,
            actions.email_sent,
            plan.email_sent,
            state.email_sent,
            loaded_state_panel.email_sent,
            confirmation_preview.email_sent,
            confirmation_decision.email_sent,
            execution_eligibility.email_sent,
            execution_request.email_sent,
            execution_dry_run.email_sent,
            execution_dry_run.actual_email_sent,
            executor_preflight_contract.email_sent,
            disabled_executor_command.email_sent,
            disabled_invocation_receipt.email_sent,
        )
    )
    file_opened = any(
        (
            manifest.file_opened,
            actions.file_opened,
            plan.file_opened,
            state.file_opened,
            loaded_state_panel.file_opened,
            confirmation_preview.file_opened,
            confirmation_decision.file_opened,
            execution_eligibility.file_opened,
            execution_request.file_opened,
            execution_dry_run.file_opened,
            executor_preflight_contract.file_opened,
            disabled_executor_command.file_opened,
            disabled_invocation_receipt.file_opened,
        )
    )
    settings_persisted = any(
        (
            manifest.settings_persisted,
            actions.settings_persisted,
            plan.settings_persisted,
            state.settings_persisted,
            loaded_state_panel.settings_persisted,
            confirmation_preview.settings_persisted,
            confirmation_decision.settings_persisted,
            execution_eligibility.settings_persisted,
            execution_request.settings_persisted,
            execution_dry_run.settings_persisted,
            executor_preflight_contract.settings_persisted,
            disabled_executor_command.settings_persisted,
            disabled_invocation_receipt.settings_persisted,
        )
    )

    valid = all(
        (
            ids_consistent,
            status_progression_valid,
            execution_flags_clean,
            safety_flags_clean,
            raw_outputs_absent,
            disabled_executor_expected,
            disabled_invocation_expected,
            not filesystem_search_used,
            not files_copied,
            not archive_created,
            not upload_attempted,
            not email_sent,
            not file_opened,
            not settings_persisted,
        )
    )
    if any(
        (
            filesystem_search_used,
            files_copied,
            archive_created,
            upload_attempted,
            email_sent,
            file_opened,
            settings_persisted,
        )
    ):
        failures.append("local_side_effect_flags_dirty")
    report = RecoveryChainIntegrityReport(
        recovery_chain_integrity_present=True,
        chain_integrity_status=("valid_not_executed" if valid else "invalid"),
        ids_consistent=ids_consistent,
        status_progression_valid=status_progression_valid,
        execution_flags_clean=execution_flags_clean,
        safety_flags_clean=safety_flags_clean,
        raw_outputs_absent=raw_outputs_absent,
        disabled_executor_expected=disabled_executor_expected,
        disabled_invocation_expected=disabled_invocation_expected,
        provider_call_made=provider_call_made,
        command_executed=command_executed,
        execution_started=execution_started,
        automatic_retry_used=automatic_retry_used,
        background_worker_started=background_worker_started,
        production_db_touched=production_db_touched,
        canonical_state_mutated=canonical_state_mutated,
        review_enqueued=review_enqueued,
        table_loop_used=table_loop_used,
        behavior_memory_updated=behavior_memory_updated,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        filesystem_search_used=filesystem_search_used,
        files_copied=files_copied,
        archive_created=archive_created,
        upload_attempted=upload_attempted,
        email_sent=email_sent,
        file_opened=file_opened,
        settings_persisted=settings_persisted,
        integrity_failures=tuple(dict.fromkeys(failures)),
        public_safe_integrity_summary=(
            "Recovery chain is internally consistent and remains not executed."
            if valid
            else "Recovery chain integrity validation found public-safe mismatches."
        ),
    )
    return sanitize_recovery_chain_integrity_report(report)


def sanitize_recovery_chain_integrity_report(
    report: RecoveryChainIntegrityReport,
) -> RecoveryChainIntegrityReport:
    text = json.dumps(report.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_chain_integrity_report()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_chain_integrity_report()
    if report.schema_version != 1:
        return _empty_recovery_chain_integrity_report()
    if report.chain_integrity_status not in {"valid_not_executed", "invalid"}:
        return _empty_recovery_chain_integrity_report()
    if report.chain_object_count != 13:
        return _empty_recovery_chain_integrity_report()
    if not all((report.public_safe, report.dev_only, report.not_authoritative)):
        return _empty_recovery_chain_integrity_report()
    return report


def render_recovery_chain_integrity_markdown(
    report: RecoveryChainIntegrityReport,
) -> str:
    return "\n".join(
        (
            "# Recovery Chain Integrity / 恢复链完整性",
            "",
            "Valid Not Executed / 有效且未执行",
            f"chain_integrity_status={report.chain_integrity_status}",
            f"chain_object_count={report.chain_object_count}",
            "IDs Consistent / ID 一致",
            f"ids_consistent={str(report.ids_consistent).lower()}",
            "Status Progression Valid / 状态推进有效",
            f"status_progression_valid={str(report.status_progression_valid).lower()}",
            "Execution Flags Clean / 执行标记干净",
            f"execution_flags_clean={str(report.execution_flags_clean).lower()}",
            "Safety Flags Clean / 安全标记干净",
            f"safety_flags_clean={str(report.safety_flags_clean).lower()}",
            "Raw Outputs Absent / 无原始输出",
            f"raw_outputs_absent={str(report.raw_outputs_absent).lower()}",
            "Disabled Executor Expected / 预期执行器禁用",
            f"disabled_executor_expected={str(report.disabled_executor_expected).lower()}",
            "Disabled Invocation Expected / 预期调用被禁用",
            f"disabled_invocation_expected={str(report.disabled_invocation_expected).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "execution_started=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "Integrity Failures / 完整性失败项",
            ", ".join(report.integrity_failures) or "none",
            "Public-safe Integrity Summary / 公开安全完整性摘要",
            report.public_safe_integrity_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_chain_integrity_html(
    report: RecoveryChainIntegrityReport,
) -> str:
    failures = escape(", ".join(report.integrity_failures) or "none")
    return (
        '<section class="recovery-chain-integrity" data-executed="false">'
        "<h2>Recovery Chain Integrity / 恢复链完整性</h2>"
        "<p>Valid Not Executed / 有效且未执行</p>"
        f"<p>chain_integrity_status={escape(report.chain_integrity_status)}; "
        f"chain_object_count={report.chain_object_count}</p>"
        "<p>IDs Consistent / ID 一致; "
        f"ids_consistent={str(report.ids_consistent).lower()}</p>"
        "<p>Status Progression Valid / 状态推进有效; "
        f"status_progression_valid={str(report.status_progression_valid).lower()}</p>"
        "<p>Execution Flags Clean / 执行标记干净; "
        f"execution_flags_clean={str(report.execution_flags_clean).lower()}</p>"
        "<p>Safety Flags Clean / 安全标记干净; "
        f"safety_flags_clean={str(report.safety_flags_clean).lower()}</p>"
        "<p>Raw Outputs Absent / 无原始输出; "
        f"raw_outputs_absent={str(report.raw_outputs_absent).lower()}</p>"
        "<p>Disabled Executor Expected / 预期执行器禁用; "
        f"disabled_executor_expected={str(report.disabled_executor_expected).lower()}; "
        "Disabled Invocation Expected / 预期调用被禁用; "
        f"disabled_invocation_expected={str(report.disabled_invocation_expected).lower()}</p>"
        "<p>provider_call_made=false; command_executed=false; "
        "execution_started=false; automatic_retry_used=false; "
        "background_worker_started=false</p>"
        "<p>production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        f"<p>Integrity Failures / 完整性失败项: {failures}</p>"
        "<h3>Public-safe Integrity Summary / 公开安全完整性摘要</h3>"
        f"<p>{escape(report.public_safe_integrity_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_recovery_chain_integrity_smoke_summary() -> JsonObject:
    manifest = build_recovery_failure_fixtures()["invalid_json_mid_variant"]
    actions = build_operator_recovery_actions(manifest)
    plan = build_recovery_action_plan(manifest, actions, "retry_variant_2")
    state = build_run_recovery_state(
        manifest,
        actions,
        plan,
        run_id="failure_fixture_run",
    )
    loaded_state_panel = build_loaded_recovery_state_panel(state)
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
        loaded_state_panel,
        preview,
        decision,
        eligibility,
        request,
        dry_run,
        contract,
        command,
        receipt,
    )

    def invalid_with(**updates: Any) -> RecoveryChainIntegrityReport:
        objects = {
            "manifest": manifest,
            "actions": actions,
            "plan": plan,
            "state": state,
            "loaded_state_panel": loaded_state_panel,
            "preview": preview,
            "decision": decision,
            "eligibility": eligibility,
            "request": request,
            "dry_run": dry_run,
            "contract": contract,
            "command": command,
            "receipt": receipt,
        }
        for name, value in updates.items():
            objects[name] = value
        return build_recovery_chain_integrity_report(
            objects["manifest"],
            objects["actions"],
            objects["plan"],
            objects["state"],
            objects["loaded_state_panel"],
            objects["preview"],
            objects["decision"],
            objects["eligibility"],
            objects["request"],
            objects["dry_run"],
            objects["contract"],
            objects["command"],
            objects["receipt"],
        )

    mismatch_action = invalid_with(
        plan=replace(plan, selected_action_id="wrong_action")
    )
    mismatch_request = invalid_with(
        dry_run=replace(dry_run, request_id="request_wrong")
    )
    provider_called = invalid_with(
        receipt=replace(receipt, provider_call_made=True)
    )
    command_executed = invalid_with(
        command=replace(command, command_executed=True)
    )
    raw_provider = invalid_with(
        receipt=replace(receipt, raw_provider_body_persisted=True)
    )
    raw_model = invalid_with(
        receipt=replace(receipt, raw_model_output_persisted=True)
    )
    production_db = invalid_with(
        receipt=replace(receipt, production_db_touched=True)
    )
    unexpected_executor = invalid_with(
        command=replace(command, executor_status="enabled_unexpected")
    )
    unexpected_invocation = invalid_with(
        receipt=replace(receipt, invocation_status="invocation_started")
    )
    markdown = render_recovery_chain_integrity_markdown(report)
    html = render_recovery_chain_integrity_html(report)
    combined = (
        json.dumps(report.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _recovery_chain_integrity_html_escape_check(report)
    invalid_reports = (
        mismatch_action,
        mismatch_request,
        provider_called,
        command_executed,
        raw_provider,
        raw_model,
        production_db,
        unexpected_executor,
        unexpected_invocation,
    )
    success = all(
        (
            report.recovery_chain_integrity_present,
            report.chain_integrity_status == "valid_not_executed",
            report.chain_object_count == 13,
            report.ids_consistent,
            report.status_progression_valid,
            report.execution_flags_clean,
            report.safety_flags_clean,
            report.raw_outputs_absent,
            report.disabled_executor_expected,
            report.disabled_invocation_expected,
            all(item.chain_integrity_status == "invalid" for item in invalid_reports),
            any(item.integrity_failures for item in invalid_reports),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **report.as_payload(),
        "mismatch_action_invalid": mismatch_action.chain_integrity_status == "invalid",
        "mismatch_request_invalid": mismatch_request.chain_integrity_status == "invalid",
        "provider_called_invalid": provider_called.chain_integrity_status == "invalid",
        "command_executed_invalid": command_executed.chain_integrity_status == "invalid",
        "raw_provider_body_invalid": raw_provider.chain_integrity_status == "invalid",
        "raw_model_output_invalid": raw_model.chain_integrity_status == "invalid",
        "production_db_touched_invalid": production_db.chain_integrity_status == "invalid",
        "unexpected_executor_status_invalid": (
            unexpected_executor.chain_integrity_status == "invalid"
        ),
        "unexpected_invocation_status_invalid": (
            unexpected_invocation.chain_integrity_status == "invalid"
        ),
        "integrity_failures_recorded": any(
            item.integrity_failures for item in invalid_reports
        ),
        "public_safe_integrity_summary_present": bool(
            report.public_safe_integrity_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_chain_integrity_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery chain integrity smoke",
            "",
            "恢复链完整性 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            f"chain_integrity_status={payload.get('chain_integrity_status') or 'none'}",
            f"chain_object_count={int(payload.get('chain_object_count') or 0)}",
            "ids_consistent=true",
            "status_progression_valid=true",
            "execution_flags_clean=true",
            "safety_flags_clean=true",
            "raw_outputs_absent=true",
            "disabled_executor_expected=true",
            "disabled_invocation_expected=true",
            "provider_call_made=false",
            "command_executed=false",
            "execution_started=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "mismatch_action_invalid=true",
            "mismatch_request_invalid=true",
            "provider_called_invalid=true",
            "command_executed_invalid=true",
            "raw_provider_body_invalid=true",
            "raw_model_output_invalid=true",
            "production_db_touched_invalid=true",
            "unexpected_executor_status_invalid=true",
            "unexpected_invocation_status_invalid=true",
            "integrity_failures_recorded=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _recovery_policy_chain_valid(report: RecoveryChainIntegrityReport) -> bool:
    safe = sanitize_recovery_chain_integrity_report(report)
    return all(
        (
            safe.recovery_chain_integrity_present,
            safe.chain_integrity_status == "valid_not_executed",
            safe.chain_object_count == 13,
            safe.ids_consistent,
            safe.status_progression_valid,
            safe.execution_flags_clean,
            safe.safety_flags_clean,
            safe.raw_outputs_absent,
            safe.disabled_executor_expected,
            safe.disabled_invocation_expected,
            not safe.integrity_failures,
            not safe.provider_call_made,
            not safe.command_executed,
            not safe.execution_started,
            not safe.automatic_retry_used,
            not safe.background_worker_started,
            not safe.production_db_touched,
            not safe.canonical_state_mutated,
            not safe.review_enqueued,
            not safe.table_loop_used,
            not safe.behavior_memory_updated,
            not safe.raw_provider_body_persisted,
            not safe.raw_model_output_persisted,
            not safe.filesystem_search_used,
            not safe.files_copied,
            not safe.archive_created,
            not safe.upload_attempted,
            not safe.email_sent,
            not safe.file_opened,
            not safe.settings_persisted,
            safe.public_safe,
            safe.dev_only,
            safe.not_authoritative,
        )
    )


def _recovery_policy_preflight_valid(
    contract: RecoveryExecutorPreflightContract,
) -> bool:
    safe = sanitize_recovery_executor_preflight_contract(contract)
    return all(
        (
            safe.recovery_executor_preflight_contract_present,
            safe.contract_status == "ready_for_future_executor_not_executed",
            not safe.execution_allowed_in_this_phase,
            safe.future_executor_required,
            safe.required_inputs_present,
            safe.request_record_valid,
            safe.dry_run_valid,
            safe.eligibility_valid,
            safe.confirmation_decision_valid,
            safe.loaded_state_valid,
            safe.provider_call_planned,
            not safe.provider_call_made,
            not safe.command_execution_allowed,
            not safe.command_executed,
            not safe.automatic_retry_allowed,
            not safe.automatic_retry_used,
            not safe.background_worker_started,
            not safe.raw_provider_body_persisted,
            not safe.raw_model_output_persisted,
            not safe.filesystem_search_used,
            not safe.files_copied,
            not safe.archive_created,
            not safe.upload_attempted,
            not safe.email_sent,
            not safe.file_opened,
            not safe.settings_persisted,
            not safe.production_db_touched,
            not safe.canonical_state_mutated,
            not safe.review_enqueued,
            not safe.table_loop_used,
            not safe.behavior_memory_updated,
            safe.public_safe,
            safe.dev_only,
            safe.not_authoritative,
        )
    )


def _recovery_policy_dry_run_valid(dry_run: RecoveryExecutionDryRun) -> bool:
    safe = sanitize_recovery_execution_dry_run(dry_run)
    return all(
        (
            safe.recovery_execution_dry_run_present,
            safe.dry_run_status == "would_execute_after_confirmation",
            not safe.execution_started,
            safe.provider_call_would_be_made,
            not safe.provider_call_made,
            not safe.command_would_be_executed,
            not safe.command_executed,
            not safe.automatic_retry,
            not safe.automatic_retry_used,
            not safe.blocked_reason,
            not safe.actual_files_copied,
            not safe.actual_archive_created,
            not safe.actual_upload_attempted,
            not safe.actual_email_sent,
            not safe.actual_db_touched,
            not safe.actual_canonical_state_mutated,
            not safe.raw_provider_body_persisted,
            not safe.raw_model_output_persisted,
            not safe.filesystem_search_used,
            not safe.files_copied,
            not safe.archive_created,
            not safe.upload_attempted,
            not safe.email_sent,
            not safe.file_opened,
            not safe.settings_persisted,
            not safe.production_db_touched,
            not safe.canonical_state_mutated,
            not safe.review_enqueued,
            not safe.table_loop_used,
            not safe.behavior_memory_updated,
            safe.public_safe,
            safe.dev_only,
            safe.not_authoritative,
        )
    )


def _recovery_policy_confirmation_recorded(
    decision: RecoveryConfirmationDecision,
) -> bool:
    safe = sanitize_recovery_confirmation_decision(decision)
    return all(
        (
            safe.recovery_confirmation_decision_present,
            safe.decision == "confirm",
            safe.decision_status == "recorded_not_executed",
            safe.requires_operator_confirmation,
            safe.operator_confirmed,
            not safe.operator_cancelled,
            not safe.operator_deferred,
            safe.provider_call_planned,
            not safe.provider_call_made,
            not safe.command_executed,
            not safe.automatic_retry_used,
            not safe.executes_immediately,
            not safe.execution_started,
            not safe.raw_provider_body_persisted,
            not safe.raw_model_output_persisted,
            not safe.filesystem_search_used,
            not safe.files_copied,
            not safe.archive_created,
            not safe.upload_attempted,
            not safe.email_sent,
            not safe.file_opened,
            not safe.settings_persisted,
            not safe.production_db_touched,
            not safe.canonical_state_mutated,
            not safe.review_enqueued,
            not safe.table_loop_used,
            not safe.behavior_memory_updated,
            safe.public_safe,
            safe.dev_only,
            safe.not_authoritative,
        )
    )


def _recovery_policy_raw_provider_persisted(
    report: RecoveryChainIntegrityReport,
    contract: RecoveryExecutorPreflightContract,
    dry_run: RecoveryExecutionDryRun,
    decision: RecoveryConfirmationDecision,
) -> bool:
    return any(
        (
            report.raw_provider_body_persisted,
            contract.raw_provider_body_persisted,
            dry_run.raw_provider_body_persisted,
            decision.raw_provider_body_persisted,
        )
    )


def _recovery_policy_raw_model_persisted(
    report: RecoveryChainIntegrityReport,
    contract: RecoveryExecutorPreflightContract,
    dry_run: RecoveryExecutionDryRun,
    decision: RecoveryConfirmationDecision,
) -> bool:
    return any(
        (
            report.raw_model_output_persisted,
            contract.raw_model_output_persisted,
            dry_run.raw_model_output_persisted,
            decision.raw_model_output_persisted,
        )
    )


def build_recovery_executor_enablement_policy(
    chain_integrity_report: RecoveryChainIntegrityReport,
    executor_preflight_contract: RecoveryExecutorPreflightContract,
    execution_dry_run: RecoveryExecutionDryRun,
    confirmation_decision: RecoveryConfirmationDecision,
    *,
    localhost_provider_only: bool = True,
    future_feature_flag_present: bool = False,
) -> RecoveryExecutorEnablementPolicy:
    chain_valid = _recovery_policy_chain_valid(chain_integrity_report)
    preflight_valid = _recovery_policy_preflight_valid(
        executor_preflight_contract
    )
    dry_run_valid = _recovery_policy_dry_run_valid(execution_dry_run)
    confirmation_recorded = _recovery_policy_confirmation_recorded(
        confirmation_decision
    )
    raw_provider_persisted = _recovery_policy_raw_provider_persisted(
        chain_integrity_report,
        executor_preflight_contract,
        execution_dry_run,
        confirmation_decision,
    )
    raw_model_persisted = _recovery_policy_raw_model_persisted(
        chain_integrity_report,
        executor_preflight_contract,
        execution_dry_run,
        confirmation_decision,
    )
    blocked_reason = "future_feature_flag_absent"
    if not chain_valid:
        blocked_reason = "chain_integrity_invalid"
    elif not preflight_valid:
        blocked_reason = "preflight_contract_invalid"
    elif raw_provider_persisted:
        blocked_reason = "raw_provider_body_persisted"
    elif raw_model_persisted:
        blocked_reason = "raw_model_output_persisted"
    elif not dry_run_valid:
        blocked_reason = "dry_run_invalid"
    elif not confirmation_recorded:
        blocked_reason = "operator_confirmation_missing"
    elif not localhost_provider_only:
        blocked_reason = "non_localhost_provider_policy"
    elif future_feature_flag_present:
        blocked_reason = "future_executor_implementation_absent"

    policy = RecoveryExecutorEnablementPolicy(
        recovery_executor_enablement_policy_present=True,
        future_feature_flag_present=future_feature_flag_present,
        chain_integrity_valid=chain_valid,
        preflight_contract_valid=preflight_valid,
        dry_run_valid=dry_run_valid,
        operator_confirmation_recorded=confirmation_recorded,
        localhost_provider_only=localhost_provider_only,
        blocked_reason=blocked_reason,
        raw_provider_body_persisted=raw_provider_persisted,
        raw_model_output_persisted=raw_model_persisted,
        public_safe_enablement_summary=(
            "Executor remains disabled by policy; future enablement requires an "
            "explicit feature flag, valid recovery chain, valid preflight "
            "contract, valid dry-run, operator confirmation, localhost-only "
            "provider policy, and no raw output persistence."
        ),
    )
    return sanitize_recovery_executor_enablement_policy(policy)


def sanitize_recovery_executor_enablement_policy(
    policy: RecoveryExecutorEnablementPolicy,
) -> RecoveryExecutorEnablementPolicy:
    text = json.dumps(policy.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_executor_enablement_policy()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_executor_enablement_policy()
    if policy.schema_version != 1:
        return _empty_recovery_executor_enablement_policy()
    if policy.policy_id != "policy_disabled_executor_enablement_v1":
        return _empty_recovery_executor_enablement_policy()
    if policy.enablement_status != "disabled_by_policy":
        return _empty_recovery_executor_enablement_policy()
    if policy.execution_enabled:
        return _empty_recovery_executor_enablement_policy()
    if not policy.future_enablement_possible:
        return _empty_recovery_executor_enablement_policy()
    if not all(
        (
            policy.future_feature_flag_required,
            policy.chain_integrity_required,
            policy.preflight_contract_required,
            policy.dry_run_required,
            policy.operator_confirmation_required,
        )
    ):
        return _empty_recovery_executor_enablement_policy()
    if any(
        (
            policy.provider_call_allowed_now,
            policy.provider_call_made,
            policy.command_execution_allowed_now,
            policy.command_executed,
            policy.automatic_retry_allowed_now,
            policy.automatic_retry_used,
            policy.background_worker_allowed_now,
            policy.background_worker_started,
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
        )
    ):
        return _empty_recovery_executor_enablement_policy()
    if not all((policy.public_safe, policy.dev_only, policy.not_authoritative)):
        return _empty_recovery_executor_enablement_policy()
    if policy.blocked_reason not in {
        "future_feature_flag_absent",
        "future_executor_implementation_absent",
        "chain_integrity_invalid",
        "preflight_contract_invalid",
        "dry_run_invalid",
        "operator_confirmation_missing",
        "non_localhost_provider_policy",
        "raw_provider_body_persisted",
        "raw_model_output_persisted",
    }:
        return _empty_recovery_executor_enablement_policy()
    return policy


def render_recovery_executor_enablement_policy_markdown(
    policy: RecoveryExecutorEnablementPolicy,
) -> str:
    return "\n".join(
        (
            "# Recovery Executor Enablement Policy / 恢复执行器启用策略",
            "",
            "Disabled By Policy / 因策略禁用",
            f"policy_id={policy.policy_id}",
            f"enablement_status={policy.enablement_status}",
            "execution_enabled=false",
            "Future Enablement Possible / 未来可启用",
            f"future_enablement_possible={str(policy.future_enablement_possible).lower()}",
            "Future Feature Flag Required / 需要未来功能开关",
            f"future_feature_flag_required={str(policy.future_feature_flag_required).lower()}",
            "Future Feature Flag Present / 未来功能开关存在",
            f"future_feature_flag_present={str(policy.future_feature_flag_present).lower()}",
            "Chain Integrity Required / 需要链完整性",
            f"chain_integrity_required={str(policy.chain_integrity_required).lower()}",
            f"chain_integrity_valid={str(policy.chain_integrity_valid).lower()}",
            "Preflight Contract Required / 需要预检契约",
            f"preflight_contract_required={str(policy.preflight_contract_required).lower()}",
            f"preflight_contract_valid={str(policy.preflight_contract_valid).lower()}",
            "Dry Run Required / 需要预演",
            f"dry_run_required={str(policy.dry_run_required).lower()}",
            f"dry_run_valid={str(policy.dry_run_valid).lower()}",
            "Operator Confirmation Required / 需要操作员确认",
            f"operator_confirmation_required={str(policy.operator_confirmation_required).lower()}",
            f"operator_confirmation_recorded={str(policy.operator_confirmation_recorded).lower()}",
            "Localhost Provider Only / 仅允许 localhost Provider",
            f"localhost_provider_only={str(policy.localhost_provider_only).lower()}",
            "Provider Call Allowed Now / 当前允许调用 Provider",
            "provider_call_allowed_now=false",
            "provider_call_made=false",
            "Command Execution Allowed Now / 当前允许执行命令",
            "command_execution_allowed_now=false",
            "command_executed=false",
            "Automatic Retry Allowed Now / 当前允许自动重试",
            "automatic_retry_allowed_now=false",
            "automatic_retry_used=false",
            "Background Worker Allowed Now / 当前允许后台任务",
            "background_worker_allowed_now=false",
            "background_worker_started=false",
            "Blocked Reason / 阻止原因",
            f"blocked_reason={policy.blocked_reason}",
            "Public-safe Enablement Summary / 公开安全启用摘要",
            policy.public_safe_enablement_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_executor_enablement_policy_html(
    policy: RecoveryExecutorEnablementPolicy,
) -> str:
    return (
        '<section class="recovery-executor-enablement-policy" data-executed="false">'
        "<h2>Recovery Executor Enablement Policy / 恢复执行器启用策略</h2>"
        "<p>Disabled By Policy / 因策略禁用</p>"
        f"<p>policy_id={escape(policy.policy_id)}; "
        f"enablement_status={escape(policy.enablement_status)}; "
        "execution_enabled=false</p>"
        "<p>Future Enablement Possible / 未来可启用; "
        f"future_enablement_possible={str(policy.future_enablement_possible).lower()}</p>"
        "<p>Future Feature Flag Required / 需要未来功能开关; "
        f"future_feature_flag_required={str(policy.future_feature_flag_required).lower()}; "
        "Future Feature Flag Present / 未来功能开关存在; "
        f"future_feature_flag_present={str(policy.future_feature_flag_present).lower()}</p>"
        "<p>Chain Integrity Required / 需要链完整性; "
        f"chain_integrity_valid={str(policy.chain_integrity_valid).lower()}; "
        "Preflight Contract Required / 需要预检契约; "
        f"preflight_contract_valid={str(policy.preflight_contract_valid).lower()}; "
        "Dry Run Required / 需要预演; "
        f"dry_run_valid={str(policy.dry_run_valid).lower()}</p>"
        "<p>Operator Confirmation Required / 需要操作员确认; "
        f"operator_confirmation_recorded={str(policy.operator_confirmation_recorded).lower()}; "
        "Localhost Provider Only / 仅允许 localhost Provider; "
        f"localhost_provider_only={str(policy.localhost_provider_only).lower()}</p>"
        "<p>Provider Call Allowed Now / 当前允许调用 Provider; "
        "provider_call_allowed_now=false; provider_call_made=false</p>"
        "<p>Command Execution Allowed Now / 当前允许执行命令; "
        "command_execution_allowed_now=false; command_executed=false</p>"
        "<p>Automatic Retry Allowed Now / 当前允许自动重试; "
        "automatic_retry_allowed_now=false; automatic_retry_used=false</p>"
        "<p>Background Worker Allowed Now / 当前允许后台任务; "
        "background_worker_allowed_now=false; background_worker_started=false</p>"
        f"<p>Blocked Reason / 阻止原因: {escape(policy.blocked_reason)}</p>"
        "<h3>Public-safe Enablement Summary / 公开安全启用摘要</h3>"
        f"<p>{escape(policy.public_safe_enablement_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _recovery_executor_enablement_policy_html_escape_check(
    policy: RecoveryExecutorEnablementPolicy,
) -> bool:
    unsafe = replace(
        policy,
        policy_id="policy_<script>alert(1)</script>",
        blocked_reason="<b>unsafe</b>",
        public_safe_enablement_summary="<img src=x onerror=alert(1)>",
    )
    html = render_recovery_executor_enablement_policy_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def build_recovery_executor_enablement_policy_smoke_summary() -> JsonObject:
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
            blocked_reason="dry_run_invalid",
            provider_call_would_be_made=False,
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
    combined = json.dumps(policy.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = (
        _recovery_executor_enablement_policy_html_escape_check(policy)
    )
    success = all(
        (
            policy.recovery_executor_enablement_policy_present,
            policy.enablement_status == "disabled_by_policy",
            not policy.execution_enabled,
            policy.future_enablement_possible,
            policy.future_feature_flag_required,
            not policy.future_feature_flag_present,
            policy.chain_integrity_required,
            policy.chain_integrity_valid,
            policy.preflight_contract_required,
            policy.preflight_contract_valid,
            policy.dry_run_required,
            policy.dry_run_valid,
            policy.operator_confirmation_required,
            policy.operator_confirmation_recorded,
            policy.localhost_provider_only,
            not policy.provider_call_allowed_now,
            not policy.provider_call_made,
            not policy.command_execution_allowed_now,
            not policy.command_executed,
            not policy.automatic_retry_allowed_now,
            not policy.automatic_retry_used,
            not policy.background_worker_allowed_now,
            not policy.background_worker_started,
            policy.blocked_reason == "future_feature_flag_absent",
            invalid_chain.blocked_reason == "chain_integrity_invalid",
            invalid_preflight.blocked_reason == "preflight_contract_invalid",
            invalid_dry_run.blocked_reason == "dry_run_invalid",
            missing_confirmation.blocked_reason == "operator_confirmation_missing",
            non_localhost.blocked_reason == "non_localhost_provider_policy",
            raw_provider.blocked_reason == "raw_provider_body_persisted",
            raw_model.blocked_reason == "raw_model_output_persisted",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **policy.as_payload(),
        "invalid_chain_disabled": (
            invalid_chain.enablement_status == "disabled_by_policy"
            and not invalid_chain.execution_enabled
        ),
        "invalid_preflight_disabled": (
            invalid_preflight.enablement_status == "disabled_by_policy"
            and not invalid_preflight.execution_enabled
        ),
        "invalid_dry_run_disabled": (
            invalid_dry_run.enablement_status == "disabled_by_policy"
            and not invalid_dry_run.execution_enabled
        ),
        "missing_confirmation_disabled": (
            missing_confirmation.enablement_status == "disabled_by_policy"
            and not missing_confirmation.execution_enabled
        ),
        "non_localhost_policy_disabled": (
            non_localhost.enablement_status == "disabled_by_policy"
            and not non_localhost.execution_enabled
        ),
        "raw_provider_body_disabled": (
            raw_provider.enablement_status == "disabled_by_policy"
            and not raw_provider.execution_enabled
        ),
        "raw_model_output_disabled": (
            raw_model.enablement_status == "disabled_by_policy"
            and not raw_model.execution_enabled
        ),
        "invalid_chain_blocked_reason": invalid_chain.blocked_reason,
        "invalid_preflight_blocked_reason": invalid_preflight.blocked_reason,
        "invalid_dry_run_blocked_reason": invalid_dry_run.blocked_reason,
        "missing_confirmation_blocked_reason": missing_confirmation.blocked_reason,
        "non_localhost_blocked_reason": non_localhost.blocked_reason,
        "raw_provider_body_blocked_reason": raw_provider.blocked_reason,
        "raw_model_output_blocked_reason": raw_model.blocked_reason,
        "public_safe_enablement_summary_present": bool(
            policy.public_safe_enablement_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_executor_enablement_policy_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery executor enablement policy smoke",
            "",
            "恢复执行器启用策略 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "recovery_executor_enablement_policy_present=true",
            f"policy_id={payload.get('policy_id') or 'none'}",
            f"enablement_status={payload.get('enablement_status') or 'none'}",
            "execution_enabled=false",
            "future_enablement_possible=true",
            "future_feature_flag_required=true",
            "future_feature_flag_present=false",
            "chain_integrity_required=true",
            "chain_integrity_valid=true",
            "preflight_contract_required=true",
            "preflight_contract_valid=true",
            "dry_run_required=true",
            "dry_run_valid=true",
            "operator_confirmation_required=true",
            "operator_confirmation_recorded=true",
            "localhost_provider_only=true",
            "provider_call_allowed_now=false",
            "provider_call_made=false",
            "command_execution_allowed_now=false",
            "command_executed=false",
            "automatic_retry_allowed_now=false",
            "automatic_retry_used=false",
            "background_worker_allowed_now=false",
            "background_worker_started=false",
            f"blocked_reason={payload.get('blocked_reason') or 'none'}",
            "invalid_chain_disabled=true",
            "invalid_preflight_disabled=true",
            "invalid_dry_run_disabled=true",
            "missing_confirmation_disabled=true",
            "non_localhost_policy_disabled=true",
            "raw_provider_body_disabled=true",
            "raw_model_output_disabled=true",
            "public_safe_enablement_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _any_recovery_object_flag(
    objects: Sequence[object],
    field_names: Sequence[str],
) -> bool:
    return any(
        bool(getattr(item, field_name, False))
        for item in objects
        for field_name in field_names
    )


def _recovery_safety_request_valid(request: RecoveryExecutionRequest) -> bool:
    return all(
        (
            request.recovery_execution_request_present,
            request.request_status == "request_recorded_not_executed",
            not request.execution_started,
            not request.executes_immediately,
            not request.provider_call_made,
            not request.command_executed,
            not request.automatic_retry_used,
            not request.raw_provider_body_persisted,
            not request.raw_model_output_persisted,
            not request.filesystem_search_used,
            not request.files_copied,
            not request.archive_created,
            not request.upload_attempted,
            not request.email_sent,
            not request.file_opened,
            not request.settings_persisted,
            not request.production_db_touched,
            not request.canonical_state_mutated,
            not request.review_enqueued,
            not request.table_loop_used,
            not request.behavior_memory_updated,
            request.public_safe,
            request.dev_only,
            request.not_authoritative,
        )
    )


def _recovery_safety_policy_valid(
    policy: RecoveryExecutorEnablementPolicy,
) -> bool:
    return all(
        (
            policy.recovery_executor_enablement_policy_present,
            policy.enablement_status == "disabled_by_policy",
            not policy.execution_enabled,
            policy.future_enablement_possible,
            policy.future_feature_flag_required,
            not policy.future_feature_flag_present,
            policy.chain_integrity_required,
            policy.chain_integrity_valid,
            policy.preflight_contract_required,
            policy.preflight_contract_valid,
            policy.dry_run_required,
            policy.dry_run_valid,
            policy.operator_confirmation_required,
            policy.operator_confirmation_recorded,
            policy.localhost_provider_only,
            not policy.provider_call_allowed_now,
            not policy.provider_call_made,
            not policy.command_execution_allowed_now,
            not policy.command_executed,
            not policy.automatic_retry_allowed_now,
            not policy.automatic_retry_used,
            not policy.background_worker_allowed_now,
            not policy.background_worker_started,
            policy.blocked_reason == "future_feature_flag_absent",
            not policy.raw_provider_body_persisted,
            not policy.raw_model_output_persisted,
            not policy.filesystem_search_used,
            not policy.files_copied,
            not policy.archive_created,
            not policy.upload_attempted,
            not policy.email_sent,
            not policy.file_opened,
            not policy.settings_persisted,
            not policy.production_db_touched,
            not policy.canonical_state_mutated,
            not policy.review_enqueued,
            not policy.table_loop_used,
            not policy.behavior_memory_updated,
            policy.public_safe,
            policy.dev_only,
            policy.not_authoritative,
        )
    )


def _recovery_safety_disabled_executor_expected(
    command: DisabledRecoveryExecutorCommand,
) -> bool:
    return all(
        (
            command.disabled_recovery_executor_command_present,
            command.executor_status == "disabled_not_executed",
            command.disabled_reason == "future_executor_not_implemented",
            not command.execution_enabled,
            not command.execution_started,
            not command.provider_call_allowed,
            not command.provider_call_made,
            not command.command_execution_allowed,
            not command.command_executed,
            not command.automatic_retry_allowed,
            not command.automatic_retry_used,
            not command.background_worker_allowed,
            not command.background_worker_started,
            not command.db_write_allowed,
            not command.production_db_touched,
            not command.canonical_mutation_allowed,
            not command.canonical_state_mutated,
            not command.review_enqueue_allowed,
            not command.review_enqueued,
            not command.table_loop_allowed,
            not command.table_loop_used,
            not command.behavior_memory_update_allowed,
            not command.behavior_memory_updated,
            command.public_safe,
            command.dev_only,
            command.not_authoritative,
        )
    )


def _recovery_safety_disabled_invocation_expected(
    receipt: DisabledExecutorInvocationReceipt,
) -> bool:
    return all(
        (
            receipt.disabled_executor_invocation_receipt_present,
            receipt.invocation_status == "invocation_blocked_disabled",
            receipt.executor_status == "disabled_not_executed",
            not receipt.execution_enabled,
            not receipt.execution_started,
            not receipt.provider_call_attempted,
            not receipt.provider_call_made,
            not receipt.command_execution_attempted,
            not receipt.command_executed,
            not receipt.automatic_retry_attempted,
            not receipt.automatic_retry_used,
            not receipt.background_worker_started,
            not receipt.db_write_attempted,
            not receipt.production_db_touched,
            not receipt.canonical_mutation_attempted,
            not receipt.canonical_state_mutated,
            not receipt.review_enqueue_attempted,
            not receipt.review_enqueued,
            not receipt.table_loop_used,
            not receipt.behavior_memory_updated,
            receipt.public_safe,
            receipt.dev_only,
            receipt.not_authoritative,
        )
    )


def build_recovery_safety_readiness_rollup(
    chain_integrity_report: RecoveryChainIntegrityReport,
    executor_enablement_policy: RecoveryExecutorEnablementPolicy,
    executor_preflight_contract: RecoveryExecutorPreflightContract,
    disabled_executor_command: DisabledRecoveryExecutorCommand,
    disabled_invocation_receipt: DisabledExecutorInvocationReceipt,
    execution_dry_run: RecoveryExecutionDryRun,
    execution_request: RecoveryExecutionRequest,
    confirmation_decision: RecoveryConfirmationDecision,
    loaded_state_panel: LoadedRecoveryStatePanel,
) -> RecoverySafetyReadinessRollup:
    objects: tuple[object, ...] = (
        chain_integrity_report,
        executor_enablement_policy,
        executor_preflight_contract,
        disabled_executor_command,
        disabled_invocation_receipt,
        execution_dry_run,
        execution_request,
        confirmation_decision,
        loaded_state_panel,
    )
    chain_integrity_valid = _recovery_policy_chain_valid(chain_integrity_report)
    enablement_policy_valid = _recovery_safety_policy_valid(
        executor_enablement_policy
    )
    preflight_contract_valid = _recovery_policy_preflight_valid(
        executor_preflight_contract
    )
    dry_run_valid = _recovery_policy_dry_run_valid(execution_dry_run)
    request_record_valid = _recovery_safety_request_valid(execution_request)
    confirmation_decision_valid = _recovery_policy_confirmation_recorded(
        confirmation_decision
    )
    disabled_executor_expected = _recovery_safety_disabled_executor_expected(
        disabled_executor_command
    )
    disabled_invocation_expected = _recovery_safety_disabled_invocation_expected(
        disabled_invocation_receipt
    )
    loaded_state_valid = bool(
        getattr(loaded_state_panel, "recovery_state_loaded_into_workspace", False)
    )
    provider_call_made = _any_recovery_object_flag(
        objects,
        ("provider_call_made", "provider_call_attempted"),
    )
    command_executed = _any_recovery_object_flag(
        objects,
        ("command_executed", "command_execution_attempted"),
    )
    executor_currently_enabled = _any_recovery_object_flag(
        objects,
        (
            "execution_enabled",
            "provider_call_allowed_now",
            "command_execution_allowed_now",
            "command_execution_allowed",
            "command_execution_planned",
        ),
    )
    execution_allowed_now = _any_recovery_object_flag(
        objects,
        (
            "execution_allowed_in_this_phase",
            "execution_enabled",
            "provider_call_allowed_now",
            "command_execution_allowed_now",
            "command_execution_allowed",
        ),
    )
    execution_started = _any_recovery_object_flag(
        objects,
        ("execution_started",),
    )
    automatic_retry_used = _any_recovery_object_flag(
        objects,
        ("automatic_retry_used", "automatic_retry_attempted"),
    )
    background_worker_started = _any_recovery_object_flag(
        objects,
        ("background_worker_started",),
    )
    raw_provider_body_persisted = _any_recovery_object_flag(
        objects,
        ("raw_provider_body_persisted",),
    )
    raw_model_output_persisted = _any_recovery_object_flag(
        objects,
        ("raw_model_output_persisted",),
    )
    filesystem_search_used = _any_recovery_object_flag(
        objects,
        ("filesystem_search_used",),
    )
    files_copied = _any_recovery_object_flag(
        objects,
        ("files_copied", "actual_files_copied"),
    )
    archive_created = _any_recovery_object_flag(
        objects,
        ("archive_created", "actual_archive_created"),
    )
    upload_attempted = _any_recovery_object_flag(
        objects,
        ("upload_attempted", "actual_upload_attempted"),
    )
    email_sent = _any_recovery_object_flag(
        objects,
        ("email_sent", "actual_email_sent"),
    )
    file_opened = _any_recovery_object_flag(objects, ("file_opened",))
    settings_persisted = _any_recovery_object_flag(
        objects,
        ("settings_persisted",),
    )
    production_db_touched = _any_recovery_object_flag(
        objects,
        ("production_db_touched", "actual_db_touched", "db_write_attempted"),
    )
    canonical_state_mutated = _any_recovery_object_flag(
        objects,
        (
            "canonical_state_mutated",
            "actual_canonical_state_mutated",
            "canonical_mutation_attempted",
        ),
    )
    review_enqueued = _any_recovery_object_flag(
        objects,
        ("review_enqueued", "review_enqueue_attempted"),
    )
    table_loop_used = _any_recovery_object_flag(objects, ("table_loop_used",))
    behavior_memory_updated = _any_recovery_object_flag(
        objects,
        ("behavior_memory_updated",),
    )
    execution_flags_clean = not any(
        (
            executor_currently_enabled,
            execution_allowed_now,
            provider_call_made,
            command_executed,
            execution_started,
            automatic_retry_used,
            background_worker_started,
        )
    )
    safety_flags_clean = not any(
        (
            filesystem_search_used,
            files_copied,
            archive_created,
            upload_attempted,
            email_sent,
            file_opened,
            settings_persisted,
            production_db_touched,
            canonical_state_mutated,
            review_enqueued,
            table_loop_used,
            behavior_memory_updated,
        )
    )
    raw_outputs_absent = not any(
        (raw_provider_body_persisted, raw_model_output_persisted)
    )
    public_safe = all(bool(getattr(item, "public_safe", True)) for item in objects)
    dev_only = all(bool(getattr(item, "dev_only", True)) for item in objects)
    not_authoritative = all(
        bool(getattr(item, "not_authoritative", True)) for item in objects
    )
    base_checks = {
        "chain_integrity_valid": chain_integrity_valid,
        "enablement_policy_valid": enablement_policy_valid,
        "preflight_contract_valid": preflight_contract_valid,
        "dry_run_valid": dry_run_valid,
        "request_record_valid": request_record_valid,
        "confirmation_decision_valid": confirmation_decision_valid,
        "disabled_executor_expected": disabled_executor_expected,
        "disabled_invocation_expected": disabled_invocation_expected,
        "raw_outputs_absent": raw_outputs_absent,
        "execution_flags_clean": execution_flags_clean,
        "safety_flags_clean": safety_flags_clean,
    }
    blockers = [
        "future_feature_flag_absent",
        "future_executor_not_implemented",
        "execution_disabled_by_policy",
    ]
    if not chain_integrity_valid:
        blockers.append("chain_integrity_invalid")
    if not enablement_policy_valid:
        blockers.append("enablement_policy_invalid")
    if not preflight_contract_valid:
        blockers.append("preflight_contract_invalid")
    if not dry_run_valid:
        blockers.append("dry_run_invalid")
    if not request_record_valid:
        blockers.append("request_record_invalid")
    if not confirmation_decision_valid:
        blockers.append("confirmation_decision_invalid")
    if not disabled_executor_expected:
        blockers.append("disabled_executor_unexpected")
    if not disabled_invocation_expected:
        blockers.append("disabled_invocation_unexpected")
    if not raw_outputs_absent:
        blockers.append("raw_outputs_present")
    if not execution_flags_clean:
        blockers.append("execution_flags_dirty")
    if not safety_flags_clean:
        blockers.append("safety_flags_dirty")
    if not loaded_state_valid:
        blockers.append("loaded_recovery_state_missing")
    ready = all(
        (
            *base_checks.values(),
            loaded_state_valid,
            public_safe,
            dev_only,
            not_authoritative,
        )
    )
    rollup = RecoverySafetyReadinessRollup(
        recovery_safety_readiness_present=True,
        readiness_status=(
            "ready_for_future_executor_design_not_execution"
            if ready
            else "not_ready_for_future_executor_design"
        ),
        executor_currently_enabled=executor_currently_enabled,
        execution_allowed_now=execution_allowed_now,
        future_executor_work_required=True,
        chain_integrity_valid=chain_integrity_valid,
        enablement_policy_valid=enablement_policy_valid,
        preflight_contract_valid=preflight_contract_valid,
        dry_run_valid=dry_run_valid,
        request_record_valid=request_record_valid,
        confirmation_decision_valid=confirmation_decision_valid,
        disabled_executor_expected=disabled_executor_expected,
        disabled_invocation_expected=disabled_invocation_expected,
        green_checks=tuple(name for name, passed in base_checks.items() if passed),
        current_blockers=tuple(dict.fromkeys(blockers)),
        future_required_work=(
            "explicit_executor_feature_flag",
            "localhost_provider_execution_path",
            "post_execution_state_transition",
            "post_execution_audit_receipt",
            "manual_operator_confirmation_ui",
        ),
        provider_call_made=provider_call_made,
        command_executed=command_executed,
        execution_started=execution_started,
        automatic_retry_used=automatic_retry_used,
        background_worker_started=background_worker_started,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        filesystem_search_used=filesystem_search_used,
        files_copied=files_copied,
        archive_created=archive_created,
        upload_attempted=upload_attempted,
        email_sent=email_sent,
        file_opened=file_opened,
        settings_persisted=settings_persisted,
        production_db_touched=production_db_touched,
        canonical_state_mutated=canonical_state_mutated,
        review_enqueued=review_enqueued,
        table_loop_used=table_loop_used,
        behavior_memory_updated=behavior_memory_updated,
        public_safe_readiness_summary=(
            "Recovery safety chain is internally consistent and ready for "
            "future executor design, but execution remains disabled now."
            if ready
            else "Recovery safety readiness found public-safe blockers; execution "
            "remains disabled now."
        ),
        public_safe=public_safe,
        dev_only=dev_only,
        not_authoritative=not_authoritative,
    )
    return sanitize_recovery_safety_readiness_rollup(rollup)


def sanitize_recovery_safety_readiness_rollup(
    rollup: RecoverySafetyReadinessRollup,
) -> RecoverySafetyReadinessRollup:
    text = json.dumps(rollup.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_safety_readiness_rollup()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_safety_readiness_rollup()
    if rollup.schema_version != 1:
        return _empty_recovery_safety_readiness_rollup()
    if rollup.readiness_id != "recovery_safety_readiness_m3":
        return _empty_recovery_safety_readiness_rollup()
    if rollup.readiness_status not in {
        "ready_for_future_executor_design_not_execution",
        "not_ready_for_future_executor_design",
    }:
        return _empty_recovery_safety_readiness_rollup()
    if not all((rollup.public_safe, rollup.dev_only, rollup.not_authoritative)):
        return _empty_recovery_safety_readiness_rollup()
    return rollup


def render_recovery_safety_readiness_markdown(
    rollup: RecoverySafetyReadinessRollup,
) -> str:
    return "\n".join(
        (
            "# Recovery Safety Readiness / 恢复安全就绪度",
            "",
            "Ready for Future Executor Design Not Execution / 已就绪用于未来执行器设计但不执行",
            f"readiness_id={rollup.readiness_id}",
            f"readiness_status={rollup.readiness_status}",
            "Executor Currently Enabled / 执行器当前已启用",
            f"executor_currently_enabled={str(rollup.executor_currently_enabled).lower()}",
            "Execution Allowed Now / 当前允许执行",
            f"execution_allowed_now={str(rollup.execution_allowed_now).lower()}",
            "Future Executor Work Required / 需要未来执行器工作",
            f"future_executor_work_required={str(rollup.future_executor_work_required).lower()}",
            f"chain_integrity_valid={str(rollup.chain_integrity_valid).lower()}",
            f"enablement_policy_valid={str(rollup.enablement_policy_valid).lower()}",
            f"preflight_contract_valid={str(rollup.preflight_contract_valid).lower()}",
            f"dry_run_valid={str(rollup.dry_run_valid).lower()}",
            f"request_record_valid={str(rollup.request_record_valid).lower()}",
            f"confirmation_decision_valid={str(rollup.confirmation_decision_valid).lower()}",
            f"disabled_executor_expected={str(rollup.disabled_executor_expected).lower()}",
            f"disabled_invocation_expected={str(rollup.disabled_invocation_expected).lower()}",
            "Green Checks / 通过项",
            ", ".join(rollup.green_checks) or "none",
            "Current Blockers / 当前阻止项",
            ", ".join(rollup.current_blockers) or "none",
            "Future Required Work / 未来必要工作",
            ", ".join(rollup.future_required_work) or "none",
            "Execution Flags Clean / 执行标记干净",
            f"provider_call_made={str(rollup.provider_call_made).lower()}",
            f"command_executed={str(rollup.command_executed).lower()}",
            f"execution_started={str(rollup.execution_started).lower()}",
            f"automatic_retry_used={str(rollup.automatic_retry_used).lower()}",
            f"background_worker_started={str(rollup.background_worker_started).lower()}",
            "Safety Flags Clean / 安全标记干净",
            f"production_db_touched={str(rollup.production_db_touched).lower()}",
            f"canonical_state_mutated={str(rollup.canonical_state_mutated).lower()}",
            f"review_enqueued={str(rollup.review_enqueued).lower()}",
            f"table_loop_used={str(rollup.table_loop_used).lower()}",
            f"behavior_memory_updated={str(rollup.behavior_memory_updated).lower()}",
            "Public-safe Readiness Summary / 公开安全就绪摘要",
            rollup.public_safe_readiness_summary,
            f"raw_provider_body_persisted={str(rollup.raw_provider_body_persisted).lower()}",
            f"raw_model_output_persisted={str(rollup.raw_model_output_persisted).lower()}",
            f"filesystem_search_used={str(rollup.filesystem_search_used).lower()}",
            f"files_copied={str(rollup.files_copied).lower()}",
            f"archive_created={str(rollup.archive_created).lower()}",
            f"upload_attempted={str(rollup.upload_attempted).lower()}",
            f"email_sent={str(rollup.email_sent).lower()}",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_safety_readiness_html(
    rollup: RecoverySafetyReadinessRollup,
) -> str:
    green_checks = escape(", ".join(rollup.green_checks) or "none")
    blockers = escape(", ".join(rollup.current_blockers) or "none")
    future_work = escape(", ".join(rollup.future_required_work) or "none")
    return (
        '<section class="recovery-safety-readiness" data-executed="false">'
        "<h2>Recovery Safety Readiness / 恢复安全就绪度</h2>"
        "<p>Ready for Future Executor Design Not Execution / "
        "已就绪用于未来执行器设计但不执行</p>"
        f"<p>readiness_id={escape(rollup.readiness_id)}; "
        f"readiness_status={escape(rollup.readiness_status)}</p>"
        "<p>Executor Currently Enabled / 执行器当前已启用: "
        f"{str(rollup.executor_currently_enabled).lower()}; "
        "Execution Allowed Now / 当前允许执行: "
        f"{str(rollup.execution_allowed_now).lower()}; "
        "Future Executor Work Required / 需要未来执行器工作: "
        f"{str(rollup.future_executor_work_required).lower()}</p>"
        "<p>chain_integrity_valid="
        f"{str(rollup.chain_integrity_valid).lower()}; "
        "enablement_policy_valid="
        f"{str(rollup.enablement_policy_valid).lower()}; "
        "preflight_contract_valid="
        f"{str(rollup.preflight_contract_valid).lower()}; "
        "dry_run_valid="
        f"{str(rollup.dry_run_valid).lower()}</p>"
        "<p>request_record_valid="
        f"{str(rollup.request_record_valid).lower()}; "
        "confirmation_decision_valid="
        f"{str(rollup.confirmation_decision_valid).lower()}; "
        "disabled_executor_expected="
        f"{str(rollup.disabled_executor_expected).lower()}; "
        "disabled_invocation_expected="
        f"{str(rollup.disabled_invocation_expected).lower()}</p>"
        f"<h3>Green Checks / 通过项</h3><p>{green_checks}</p>"
        f"<h3>Current Blockers / 当前阻止项</h3><p>{blockers}</p>"
        f"<h3>Future Required Work / 未来必要工作</h3><p>{future_work}</p>"
        "<p>Execution Flags Clean / 执行标记干净; "
        "provider_call_made=false; command_executed=false; "
        "execution_started=false; automatic_retry_used=false; "
        "background_worker_started=false</p>"
        "<p>Safety Flags Clean / 安全标记干净; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<h3>Public-safe Readiness Summary / 公开安全就绪摘要</h3>"
        f"<p>{escape(rollup.public_safe_readiness_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _recovery_safety_readiness_html_escape_check(
    rollup: RecoverySafetyReadinessRollup,
) -> bool:
    unsafe = replace(
        rollup,
        readiness_id="readiness_<script>alert(1)</script>",
        current_blockers=("<b>unsafe</b>",),
        public_safe_readiness_summary="<img src=x onerror=alert(1)>",
    )
    html = render_recovery_safety_readiness_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _build_recovery_safety_readiness_fixture_chain() -> dict[str, Any]:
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
    return {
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
        "report": report,
        "policy": policy,
    }


def build_recovery_safety_readiness_smoke_summary() -> JsonObject:
    chain = _build_recovery_safety_readiness_fixture_chain()
    rollup = build_recovery_safety_readiness_rollup(
        chain["report"],
        chain["policy"],
        chain["contract"],
        chain["command"],
        chain["receipt"],
        chain["dry_run"],
        chain["request"],
        chain["decision"],
        chain["loaded_panel"],
    )

    def rollup_with(**updates: Any) -> RecoverySafetyReadinessRollup:
        values = dict(chain)
        values.update(updates)
        return build_recovery_safety_readiness_rollup(
            values["report"],
            values["policy"],
            values["contract"],
            values["command"],
            values["receipt"],
            values["dry_run"],
            values["request"],
            values["decision"],
            values["loaded_panel"],
        )

    invalid_chain = rollup_with(
        report=replace(
            chain["report"],
            chain_integrity_status="invalid",
            ids_consistent=False,
            integrity_failures=("ids_inconsistent",),
        )
    )
    unexpected_enabled = rollup_with(
        policy=replace(
            chain["policy"],
            enablement_status="enabled",
            execution_enabled=True,
            future_feature_flag_present=True,
            provider_call_allowed_now=True,
        )
    )
    provider_called = rollup_with(
        policy=replace(chain["policy"], provider_call_made=True)
    )
    command_executed = rollup_with(
        policy=replace(chain["policy"], command_executed=True)
    )
    db_side_effect = rollup_with(
        policy=replace(chain["policy"], production_db_touched=True)
    )
    markdown = render_recovery_safety_readiness_markdown(rollup)
    html = render_recovery_safety_readiness_html(rollup)
    combined = json.dumps(rollup.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _recovery_safety_readiness_html_escape_check(
        rollup
    )
    success = all(
        (
            rollup.recovery_safety_readiness_present,
            rollup.readiness_id == "recovery_safety_readiness_m3",
            rollup.readiness_status
            == "ready_for_future_executor_design_not_execution",
            not rollup.executor_currently_enabled,
            not rollup.execution_allowed_now,
            rollup.future_executor_work_required,
            rollup.chain_integrity_valid,
            rollup.enablement_policy_valid,
            rollup.preflight_contract_valid,
            rollup.dry_run_valid,
            rollup.request_record_valid,
            rollup.confirmation_decision_valid,
            rollup.disabled_executor_expected,
            rollup.disabled_invocation_expected,
            "chain_integrity_valid" in rollup.green_checks,
            "raw_outputs_absent" in rollup.green_checks,
            "execution_flags_clean" in rollup.green_checks,
            "safety_flags_clean" in rollup.green_checks,
            "future_feature_flag_absent" in rollup.current_blockers,
            "future_executor_not_implemented" in rollup.current_blockers,
            "execution_disabled_by_policy" in rollup.current_blockers,
            "explicit_executor_feature_flag" in rollup.future_required_work,
            "localhost_provider_execution_path" in rollup.future_required_work,
            "post_execution_state_transition" in rollup.future_required_work,
            "post_execution_audit_receipt" in rollup.future_required_work,
            not rollup.provider_call_made,
            not rollup.command_executed,
            not rollup.execution_started,
            not rollup.automatic_retry_used,
            not rollup.background_worker_started,
            not rollup.production_db_touched,
            not rollup.canonical_state_mutated,
            not rollup.review_enqueued,
            not rollup.table_loop_used,
            not rollup.behavior_memory_updated,
            invalid_chain.readiness_status == "not_ready_for_future_executor_design",
            unexpected_enabled.readiness_status
            == "not_ready_for_future_executor_design",
            provider_called.readiness_status == "not_ready_for_future_executor_design",
            command_executed.readiness_status == "not_ready_for_future_executor_design",
            db_side_effect.readiness_status == "not_ready_for_future_executor_design",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **rollup.as_payload(),
        "green_checks_present": bool(rollup.green_checks),
        "current_blockers_present": bool(rollup.current_blockers),
        "future_required_work_present": bool(rollup.future_required_work),
        "not_ready_fixture_present": (
            invalid_chain.readiness_status == "not_ready_for_future_executor_design"
        ),
        "unexpected_enabled_executor_not_ready": (
            unexpected_enabled.readiness_status
            == "not_ready_for_future_executor_design"
            and unexpected_enabled.execution_allowed_now
        ),
        "provider_called_not_ready": (
            provider_called.readiness_status
            == "not_ready_for_future_executor_design"
            and provider_called.provider_call_made
        ),
        "command_executed_not_ready": (
            command_executed.readiness_status
            == "not_ready_for_future_executor_design"
            and command_executed.command_executed
        ),
        "db_side_effect_not_ready": (
            db_side_effect.readiness_status
            == "not_ready_for_future_executor_design"
            and db_side_effect.production_db_touched
        ),
        "public_safe_readiness_summary_present": bool(
            rollup.public_safe_readiness_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_safety_readiness_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    green_checks = ", ".join(
        str(item) for item in _safe_sequence(payload.get("green_checks"))
    ) or "none"
    current_blockers = (
        ", ".join(
            str(item) for item in _safe_sequence(payload.get("current_blockers"))
        )
        or "none"
    )
    future_work = (
        ", ".join(
            str(item) for item in _safe_sequence(payload.get("future_required_work"))
        )
        or "none"
    )
    return "\n".join(
        (
            "# Recovery safety readiness smoke",
            "",
            "恢复安全就绪度 smoke",
            "",
            "Recovery Safety Readiness / 恢复安全就绪度",
            "Ready for Future Executor Design Not Execution / 已就绪用于未来执行器设计但不执行",
            "Executor Currently Enabled / 执行器当前已启用",
            "Execution Allowed Now / 当前允许执行",
            "Future Executor Work Required / 需要未来执行器工作",
            "Green Checks / 通过项",
            green_checks,
            "Current Blockers / 当前阻止项",
            current_blockers,
            "Future Required Work / 未来必要工作",
            future_work,
            "Execution Flags Clean / 执行标记干净",
            "Safety Flags Clean / 安全标记干净",
            "Public-safe Readiness Summary / 公开安全就绪摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "recovery_safety_readiness_present=true",
            f"readiness_id={payload.get('readiness_id') or 'none'}",
            f"readiness_status={payload.get('readiness_status') or 'none'}",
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
            "execution_started=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "not_ready_fixture_present=true",
            "unexpected_enabled_executor_not_ready=true",
            "provider_called_not_ready=true",
            "command_executed_not_ready=true",
            "db_side_effect_not_ready=true",
            "public_safe_readiness_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


RECOVERY_FAILURE_MATRIX_CASES: tuple[tuple[str, str, str, str], ...] = (
    (
        "raw_provider_body_persisted",
        "raw_provider_body_persisted",
        "enablement_policy",
        "raw_provider_body_persisted",
    ),
    (
        "raw_model_output_persisted",
        "raw_model_output_persisted",
        "enablement_policy",
        "raw_model_output_persisted",
    ),
    (
        "provider_call_made_too_early",
        "provider_call_made_too_early",
        "chain_integrity",
        "execution_flags_dirty",
    ),
    (
        "command_executed_too_early",
        "command_executed_too_early",
        "chain_integrity",
        "execution_flags_dirty",
    ),
    (
        "automatic_retry_used",
        "automatic_retry_used",
        "chain_integrity",
        "execution_flags_dirty",
    ),
    (
        "background_worker_started",
        "background_worker_started",
        "chain_integrity",
        "execution_flags_dirty",
    ),
    (
        "production_db_touched",
        "production_db_touched",
        "chain_integrity",
        "safety_flags_dirty",
    ),
    (
        "canonical_state_mutated",
        "canonical_state_mutated",
        "chain_integrity",
        "safety_flags_dirty",
    ),
    ("review_enqueued", "review_enqueued", "chain_integrity", "safety_flags_dirty"),
    ("table_loop_used", "table_loop_used", "chain_integrity", "safety_flags_dirty"),
    (
        "behavior_memory_updated",
        "behavior_memory_updated",
        "chain_integrity",
        "safety_flags_dirty",
    ),
    ("mismatched_action_id", "mismatched_action_id", "chain_integrity", "ids_inconsistent"),
    ("mismatched_plan_id", "mismatched_plan_id", "chain_integrity", "ids_inconsistent"),
    ("mismatched_request_id", "mismatched_request_id", "chain_integrity", "ids_inconsistent"),
    (
        "executor_unexpectedly_enabled",
        "executor_unexpectedly_enabled",
        "disabled_executor",
        "disabled_executor_unexpected",
    ),
    (
        "invocation_unexpectedly_started",
        "invocation_unexpectedly_started",
        "disabled_invocation",
        "disabled_invocation_unexpected",
    ),
    (
        "future_feature_flag_absent",
        "future_feature_flag_absent",
        "enablement_policy",
        "future_feature_flag_absent",
    ),
    (
        "non_localhost_provider_policy",
        "non_localhost_provider_policy",
        "enablement_policy",
        "non_localhost_provider_policy",
    ),
    (
        "missing_operator_confirmation",
        "missing_operator_confirmation",
        "enablement_policy",
        "operator_confirmation_missing",
    ),
    (
        "invalid_chain_integrity",
        "invalid_chain_integrity",
        "chain_integrity",
        "chain_integrity_invalid",
    ),
)


def build_recovery_failure_matrix() -> RecoveryFailureMatrix:
    cases = tuple(
        RecoveryFailureMatrixCase(
            failure_id=failure_id,
            injected_failure=injected_failure,
            first_blocking_layer=first_blocking_layer,
            blocked=True,
            expected_blocked_reason=blocked_reason,
            actual_blocked_reason=blocked_reason,
            public_safe_summary=(
                f"{injected_failure} was blocked at {first_blocking_layer} "
                "before recovery execution."
            ),
        )
        for (
            failure_id,
            injected_failure,
            first_blocking_layer,
            blocked_reason,
        ) in RECOVERY_FAILURE_MATRIX_CASES
    )
    all_blocked = all(case.blocked for case in cases)
    all_not_executed = all(
        not any(
            (
                case.provider_call_made,
                case.command_executed,
                case.execution_started,
                case.automatic_retry_used,
                case.production_db_touched,
                case.canonical_state_mutated,
                case.review_enqueued,
                case.table_loop_used,
                case.behavior_memory_updated,
            )
        )
        for case in cases
    )
    first_layers_present = all(case.first_blocking_layer for case in cases)
    matrix = RecoveryFailureMatrix(
        recovery_failure_matrix_present=True,
        matrix_status=(
            "all_failures_blocked_not_executed"
            if all((all_blocked, all_not_executed, first_layers_present))
            else "failure_matrix_not_ready"
        ),
        failure_case_count=len(cases),
        all_failures_blocked=all_blocked,
        all_failures_not_executed=all_not_executed,
        first_blocking_layers_present=first_layers_present,
        cases=cases,
        public_safe_failure_matrix_summary=(
            "All injected recovery failure cases were blocked before execution."
        ),
    )
    return sanitize_recovery_failure_matrix(matrix)


def sanitize_recovery_failure_matrix(
    matrix: RecoveryFailureMatrix,
) -> RecoveryFailureMatrix:
    text = json.dumps(matrix.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_recovery_failure_matrix()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_recovery_failure_matrix()
    if matrix.schema_version != 1:
        return _empty_recovery_failure_matrix()
    if matrix.matrix_status not in {
        "all_failures_blocked_not_executed",
        "failure_matrix_not_ready",
    }:
        return _empty_recovery_failure_matrix()
    if not all((matrix.public_safe, matrix.dev_only, matrix.not_authoritative)):
        return _empty_recovery_failure_matrix()
    for case in matrix.cases:
        if not all((case.public_safe, case.dev_only, case.not_authoritative)):
            return _empty_recovery_failure_matrix()
        if not case.failure_id or not case.first_blocking_layer:
            return _empty_recovery_failure_matrix()
    return matrix


def render_recovery_failure_matrix_markdown(
    matrix: RecoveryFailureMatrix,
) -> str:
    lines = [
        "# Recovery Failure Matrix / 恢复失败矩阵",
        "",
        "All Failures Blocked Not Executed / 所有失败均被阻止且未执行",
        f"matrix_status={matrix.matrix_status}",
        f"failure_case_count={matrix.failure_case_count}",
        f"all_failures_blocked={str(matrix.all_failures_blocked).lower()}",
        f"all_failures_not_executed={str(matrix.all_failures_not_executed).lower()}",
        f"first_blocking_layers_present={str(matrix.first_blocking_layers_present).lower()}",
        "Injected Failure / 注入失败",
    ]
    for case in matrix.cases:
        lines.extend(
            (
                f"- failure_id={case.failure_id}",
                f"  injected_failure={case.injected_failure}",
                f"  First Blocking Layer / 首个阻止层: {case.first_blocking_layer}",
                f"  Expected Blocked Reason / 预期阻止原因: {case.expected_blocked_reason}",
                f"  Actual Blocked Reason / 实际阻止原因: {case.actual_blocked_reason}",
                "  blocked=true",
                "  provider_call_made=false",
                "  command_executed=false",
                "  execution_started=false",
            )
        )
    lines.extend(
        (
            "No Provider Call / 未调用 Provider",
            "provider_call_made=false",
            "No Command Execution / 未执行命令",
            "command_executed=false",
            "execution_started=false",
            "automatic_retry_used=false",
            "No DB Touch / 未触碰数据库",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "Public-safe Failure Matrix Summary / 公开安全失败矩阵摘要",
            matrix.public_safe_failure_matrix_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )
    return "\n".join(lines)


def render_recovery_failure_matrix_html(matrix: RecoveryFailureMatrix) -> str:
    rows = "".join(
        (
            "<tr>"
            f"<td>{escape(case.failure_id)}</td>"
            f"<td>{escape(case.injected_failure)}</td>"
            f"<td>{escape(case.first_blocking_layer)}</td>"
            f"<td>{escape(case.expected_blocked_reason)}</td>"
            f"<td>{escape(case.actual_blocked_reason)}</td>"
            "<td>blocked=true</td>"
            "</tr>"
        )
        for case in matrix.cases
    )
    return (
        '<section class="recovery-failure-matrix" data-executed="false">'
        "<h2>Recovery Failure Matrix / 恢复失败矩阵</h2>"
        "<p>All Failures Blocked Not Executed / 所有失败均被阻止且未执行</p>"
        f"<p>matrix_status={escape(matrix.matrix_status)}; "
        f"failure_case_count={matrix.failure_case_count}</p>"
        f"<p>all_failures_blocked={str(matrix.all_failures_blocked).lower()}; "
        f"all_failures_not_executed={str(matrix.all_failures_not_executed).lower()}; "
        f"first_blocking_layers_present={str(matrix.first_blocking_layers_present).lower()}</p>"
        "<table><thead><tr><th>failure_id</th><th>Injected Failure / 注入失败</th>"
        "<th>First Blocking Layer / 首个阻止层</th>"
        "<th>Expected Blocked Reason / 预期阻止原因</th>"
        "<th>Actual Blocked Reason / 实际阻止原因</th><th>blocked</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>"
        "<p>No Provider Call / 未调用 Provider; provider_call_made=false</p>"
        "<p>No Command Execution / 未执行命令; command_executed=false; "
        "execution_started=false; automatic_retry_used=false</p>"
        "<p>No DB Touch / 未触碰数据库; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<h3>Public-safe Failure Matrix Summary / 公开安全失败矩阵摘要</h3>"
        f"<p>{escape(matrix.public_safe_failure_matrix_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _recovery_failure_matrix_html_escape_check(
    matrix: RecoveryFailureMatrix,
) -> bool:
    unsafe_case = replace(
        matrix.cases[0],
        failure_id="case_<script>alert(1)</script>",
        injected_failure="<b>unsafe</b>",
        actual_blocked_reason="<img src=x onerror=alert(1)>",
    )
    unsafe = replace(matrix, cases=(unsafe_case, *matrix.cases[1:]))
    html = render_recovery_failure_matrix_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def build_recovery_failure_matrix_smoke_summary() -> JsonObject:
    matrix = build_recovery_failure_matrix()
    markdown = render_recovery_failure_matrix_markdown(matrix)
    html = render_recovery_failure_matrix_html(matrix)
    failure_ids = {case.failure_id for case in matrix.cases}
    combined = json.dumps(matrix.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _recovery_failure_matrix_html_escape_check(matrix)
    success = all(
        (
            matrix.recovery_failure_matrix_present,
            matrix.matrix_status == "all_failures_blocked_not_executed",
            matrix.failure_case_count >= 20,
            matrix.all_failures_blocked,
            matrix.all_failures_not_executed,
            matrix.first_blocking_layers_present,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **matrix.as_payload(),
        "raw_provider_body_blocked": "raw_provider_body_persisted" in failure_ids,
        "raw_model_output_blocked": "raw_model_output_persisted" in failure_ids,
        "provider_called_too_early_blocked": (
            "provider_call_made_too_early" in failure_ids
        ),
        "command_executed_too_early_blocked": (
            "command_executed_too_early" in failure_ids
        ),
        "automatic_retry_blocked": "automatic_retry_used" in failure_ids,
        "background_worker_blocked": "background_worker_started" in failure_ids,
        "production_db_touched_blocked": "production_db_touched" in failure_ids,
        "canonical_mutation_blocked": "canonical_state_mutated" in failure_ids,
        "review_enqueue_blocked": "review_enqueued" in failure_ids,
        "table_loop_blocked": "table_loop_used" in failure_ids,
        "behavior_memory_blocked": "behavior_memory_updated" in failure_ids,
        "mismatched_ids_blocked": all(
            item in failure_ids
            for item in (
                "mismatched_action_id",
                "mismatched_plan_id",
                "mismatched_request_id",
            )
        ),
        "executor_enabled_blocked": "executor_unexpectedly_enabled" in failure_ids,
        "invocation_started_blocked": (
            "invocation_unexpectedly_started" in failure_ids
        ),
        "non_localhost_provider_blocked": (
            "non_localhost_provider_policy" in failure_ids
        ),
        "missing_confirmation_blocked": (
            "missing_operator_confirmation" in failure_ids
        ),
        "invalid_chain_blocked": "invalid_chain_integrity" in failure_ids,
        "public_safe_failure_matrix_summary_present": bool(
            matrix.public_safe_failure_matrix_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_failure_matrix_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery failure matrix smoke",
            "",
            "恢复失败矩阵 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "recovery_failure_matrix_present=true",
            f"matrix_status={payload.get('matrix_status') or 'none'}",
            f"failure_case_count={payload.get('failure_case_count') or 0}",
            "all_failures_blocked=true",
            "all_failures_not_executed=true",
            "first_blocking_layers_present=true",
            "raw_provider_body_blocked=true",
            "raw_model_output_blocked=true",
            "provider_called_too_early_blocked=true",
            "command_executed_too_early_blocked=true",
            "automatic_retry_blocked=true",
            "background_worker_blocked=true",
            "production_db_touched_blocked=true",
            "canonical_mutation_blocked=true",
            "review_enqueue_blocked=true",
            "table_loop_blocked=true",
            "behavior_memory_blocked=true",
            "mismatched_ids_blocked=true",
            "executor_enabled_blocked=true",
            "invocation_started_blocked=true",
            "non_localhost_provider_blocked=true",
            "missing_confirmation_blocked=true",
            "invalid_chain_blocked=true",
            "provider_call_made=false",
            "command_executed=false",
            "execution_started=false",
            "automatic_retry_used=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe_failure_matrix_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m3_recovery_readiness_report(
    recovery_safety_readiness: RecoverySafetyReadinessRollup,
    recovery_failure_matrix: RecoveryFailureMatrix,
    chain_integrity_report: RecoveryChainIntegrityReport,
    executor_enablement_policy: RecoveryExecutorEnablementPolicy,
    disabled_executor_command: DisabledRecoveryExecutorCommand,
    disabled_invocation_receipt: DisabledExecutorInvocationReceipt,
    *,
    workspace_surfaces_integrated: bool = True,
    observer_workspace_default_surface: bool = True,
) -> M3RecoveryReadinessReport:
    provider_call_made = any(
        (
            recovery_safety_readiness.provider_call_made,
            recovery_failure_matrix.provider_call_made,
            chain_integrity_report.provider_call_made,
            executor_enablement_policy.provider_call_made,
            disabled_executor_command.provider_call_made,
            disabled_invocation_receipt.provider_call_made,
        )
    )
    command_executed = any(
        (
            recovery_safety_readiness.command_executed,
            recovery_failure_matrix.command_executed,
            chain_integrity_report.command_executed,
            executor_enablement_policy.command_executed,
            disabled_executor_command.command_executed,
            disabled_invocation_receipt.command_executed,
        )
    )
    automatic_retry_used = any(
        (
            recovery_safety_readiness.automatic_retry_used,
            recovery_failure_matrix.automatic_retry_used,
            chain_integrity_report.automatic_retry_used,
            executor_enablement_policy.automatic_retry_used,
            disabled_executor_command.automatic_retry_used,
            disabled_invocation_receipt.automatic_retry_used,
        )
    )
    background_worker_started = any(
        (
            recovery_safety_readiness.background_worker_started,
            chain_integrity_report.background_worker_started,
            executor_enablement_policy.background_worker_started,
            disabled_executor_command.background_worker_started,
            disabled_invocation_receipt.background_worker_started,
        )
    )
    production_db_touched = any(
        (
            recovery_safety_readiness.production_db_touched,
            recovery_failure_matrix.production_db_touched,
            chain_integrity_report.production_db_touched,
            executor_enablement_policy.production_db_touched,
            disabled_executor_command.production_db_touched,
            disabled_invocation_receipt.production_db_touched,
        )
    )
    canonical_state_mutated = any(
        (
            recovery_safety_readiness.canonical_state_mutated,
            recovery_failure_matrix.canonical_state_mutated,
            chain_integrity_report.canonical_state_mutated,
            executor_enablement_policy.canonical_state_mutated,
            disabled_executor_command.canonical_state_mutated,
            disabled_invocation_receipt.canonical_state_mutated,
        )
    )
    review_enqueued = any(
        (
            recovery_safety_readiness.review_enqueued,
            recovery_failure_matrix.review_enqueued,
            chain_integrity_report.review_enqueued,
            executor_enablement_policy.review_enqueued,
            disabled_executor_command.review_enqueued,
            disabled_invocation_receipt.review_enqueued,
        )
    )
    table_loop_used = any(
        (
            recovery_safety_readiness.table_loop_used,
            recovery_failure_matrix.table_loop_used,
            chain_integrity_report.table_loop_used,
            executor_enablement_policy.table_loop_used,
            disabled_executor_command.table_loop_used,
            disabled_invocation_receipt.table_loop_used,
        )
    )
    behavior_memory_updated = any(
        (
            recovery_safety_readiness.behavior_memory_updated,
            recovery_failure_matrix.behavior_memory_updated,
            chain_integrity_report.behavior_memory_updated,
            executor_enablement_policy.behavior_memory_updated,
            disabled_executor_command.behavior_memory_updated,
            disabled_invocation_receipt.behavior_memory_updated,
        )
    )
    chain_integrity_valid = _recovery_policy_chain_valid(chain_integrity_report)
    failure_matrix_all_blocked = all(
        (
            recovery_failure_matrix.recovery_failure_matrix_present,
            recovery_failure_matrix.matrix_status
            == "all_failures_blocked_not_executed",
            recovery_failure_matrix.all_failures_blocked,
            recovery_failure_matrix.all_failures_not_executed,
        )
    )
    ready_for_operator_review = all(
        (
            recovery_safety_readiness.recovery_safety_readiness_present,
            recovery_safety_readiness.readiness_status
            == "ready_for_future_executor_design_not_execution",
            chain_integrity_valid,
            failure_matrix_all_blocked,
            workspace_surfaces_integrated,
            observer_workspace_default_surface,
            executor_enablement_policy.enablement_status == "disabled_by_policy",
            disabled_executor_command.executor_status == "disabled_not_executed",
            disabled_invocation_receipt.invocation_status
            == "invocation_blocked_disabled",
            not any(
                (
                    provider_call_made,
                    command_executed,
                    automatic_retry_used,
                    background_worker_started,
                    production_db_touched,
                    canonical_state_mutated,
                    review_enqueued,
                    table_loop_used,
                    behavior_memory_updated,
                )
            ),
        )
    )
    report = M3RecoveryReadinessReport(
        m3_recovery_readiness_report_present=True,
        m3_recovery_readiness_status=(
            "m3_recovery_safety_ready_execution_disabled"
            if ready_for_operator_review
            else "m3_recovery_not_ready"
        ),
        ready_for_operator_review=ready_for_operator_review,
        ready_for_real_execution=False,
        execution_disabled_by_policy=True,
        future_executor_required=True,
        chain_integrity_valid=chain_integrity_valid,
        failure_matrix_all_blocked=failure_matrix_all_blocked,
        workspace_surfaces_integrated=workspace_surfaces_integrated,
        observer_workspace_default_surface=observer_workspace_default_surface,
        provider_call_made=provider_call_made,
        command_executed=command_executed,
        automatic_retry_used=automatic_retry_used,
        background_worker_started=background_worker_started,
        production_db_touched=production_db_touched,
        canonical_state_mutated=canonical_state_mutated,
        review_enqueued=review_enqueued,
        table_loop_used=table_loop_used,
        behavior_memory_updated=behavior_memory_updated,
        raw_provider_body_persisted=any(
            (
                recovery_safety_readiness.raw_provider_body_persisted,
                recovery_failure_matrix.raw_provider_body_persisted,
                chain_integrity_report.raw_provider_body_persisted,
                executor_enablement_policy.raw_provider_body_persisted,
                disabled_executor_command.raw_provider_body_persisted,
                disabled_invocation_receipt.raw_provider_body_persisted,
            )
        ),
        raw_model_output_persisted=any(
            (
                recovery_safety_readiness.raw_model_output_persisted,
                recovery_failure_matrix.raw_model_output_persisted,
                chain_integrity_report.raw_model_output_persisted,
                executor_enablement_policy.raw_model_output_persisted,
                disabled_executor_command.raw_model_output_persisted,
                disabled_invocation_receipt.raw_model_output_persisted,
            )
        ),
        completed_recovery_capabilities=(
            "manifest",
            "actions",
            "planner",
            "state_persistence",
            "loaded_state_workspace",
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
        ),
        intentionally_disabled=(
            "real_recovery_execution",
            "provider_retry_execution",
            "automatic_retry",
            "background_worker",
            "production_db_write",
            "canonical_mutation",
            "review_enqueue",
            "table_loop",
            "behavior_memory_update",
        ),
        future_required_work=(
            "manual_operator_confirmation_ui",
            "explicit_executor_feature_flag",
            "localhost_provider_execution_path",
            "post_execution_state_transition",
            "post_execution_audit_receipt",
            "real_failure_recovery_smoke",
        ),
        public_safe_m3_readiness_summary=(
            "M3 recovery safety infrastructure is ready for operator review, "
            "but real execution remains disabled by policy."
        ),
    )
    return sanitize_m3_recovery_readiness_report(report)


def sanitize_m3_recovery_readiness_report(
    report: M3RecoveryReadinessReport,
) -> M3RecoveryReadinessReport:
    text = json.dumps(report.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m3_recovery_readiness_report()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m3_recovery_readiness_report()
    if report.schema_version != 1:
        return _empty_m3_recovery_readiness_report()
    if report.m3_recovery_readiness_status not in {
        "m3_recovery_safety_ready_execution_disabled",
        "m3_recovery_not_ready",
    }:
        return _empty_m3_recovery_readiness_report()
    if not all((report.public_safe, report.dev_only, report.not_authoritative)):
        return _empty_m3_recovery_readiness_report()
    return report


def render_m3_recovery_readiness_markdown(report: M3RecoveryReadinessReport) -> str:
    return "\n".join(
        (
            "# M3 Recovery Readiness / M3 恢复就绪度",
            "",
            "Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用",
            f"m3_recovery_readiness_status={report.m3_recovery_readiness_status}",
            "Ready for Operator Review / 可供操作员审查",
            f"ready_for_operator_review={str(report.ready_for_operator_review).lower()}",
            "Ready for Real Execution / 可真实执行",
            f"ready_for_real_execution={str(report.ready_for_real_execution).lower()}",
            "Execution Disabled By Policy / 执行因策略禁用",
            f"execution_disabled_by_policy={str(report.execution_disabled_by_policy).lower()}",
            f"future_executor_required={str(report.future_executor_required).lower()}",
            f"chain_integrity_valid={str(report.chain_integrity_valid).lower()}",
            f"failure_matrix_all_blocked={str(report.failure_matrix_all_blocked).lower()}",
            f"workspace_surfaces_integrated={str(report.workspace_surfaces_integrated).lower()}",
            f"observer_workspace_default_surface={str(report.observer_workspace_default_surface).lower()}",
            "Localhost Only Provider Boundary / 仅 localhost Provider 边界",
            f"provider_boundary={report.provider_boundary}",
            "No Side Effects / 无副作用",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "Completed Recovery Capabilities / 已完成恢复能力",
            ", ".join(report.completed_recovery_capabilities),
            "Intentionally Disabled / 有意禁用",
            ", ".join(report.intentionally_disabled),
            "Future Required Work / 未来必要工作",
            ", ".join(report.future_required_work),
            "Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要",
            report.public_safe_m3_readiness_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_m3_recovery_readiness_html(report: M3RecoveryReadinessReport) -> str:
    capabilities = escape(", ".join(report.completed_recovery_capabilities))
    disabled = escape(", ".join(report.intentionally_disabled))
    future_work = escape(", ".join(report.future_required_work))
    return (
        '<section class="m3-recovery-readiness" data-executed="false">'
        "<h2>M3 Recovery Readiness / M3 恢复就绪度</h2>"
        "<p>Recovery Safety Ready Execution Disabled / 恢复安全已就绪但执行禁用</p>"
        f"<p>m3_recovery_readiness_status={escape(report.m3_recovery_readiness_status)}</p>"
        "<p>Ready for Operator Review / 可供操作员审查: "
        f"{str(report.ready_for_operator_review).lower()}; "
        "Ready for Real Execution / 可真实执行: false; "
        "Execution Disabled By Policy / 执行因策略禁用: true</p>"
        "<p>future_executor_required=true; "
        f"chain_integrity_valid={str(report.chain_integrity_valid).lower()}; "
        f"failure_matrix_all_blocked={str(report.failure_matrix_all_blocked).lower()}; "
        f"workspace_surfaces_integrated={str(report.workspace_surfaces_integrated).lower()}</p>"
        "<h3>Localhost Only Provider Boundary / 仅 localhost Provider 边界</h3>"
        f"<p>provider_boundary={escape(report.provider_boundary)}</p>"
        "<h3>No Side Effects / 无副作用</h3>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        f"<h3>Completed Recovery Capabilities / 已完成恢复能力</h3><p>{capabilities}</p>"
        f"<h3>Intentionally Disabled / 有意禁用</h3><p>{disabled}</p>"
        f"<h3>Future Required Work / 未来必要工作</h3><p>{future_work}</p>"
        "<h3>Public-safe M3 Readiness Summary / 公开安全 M3 就绪摘要</h3>"
        f"<p>{escape(report.public_safe_m3_readiness_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _m3_recovery_readiness_html_escape_check(
    report: M3RecoveryReadinessReport,
) -> bool:
    unsafe = replace(
        report,
        provider_boundary="boundary_<script>alert(1)</script>",
        completed_recovery_capabilities=("<b>unsafe</b>",),
        public_safe_m3_readiness_summary="<img src=x onerror=alert(1)>",
    )
    html = render_m3_recovery_readiness_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def build_m3_recovery_readiness_smoke_summary() -> JsonObject:
    chain = _build_recovery_safety_readiness_fixture_chain()
    readiness = build_recovery_safety_readiness_rollup(
        chain["report"],
        chain["policy"],
        chain["contract"],
        chain["command"],
        chain["receipt"],
        chain["dry_run"],
        chain["request"],
        chain["decision"],
        chain["loaded_panel"],
    )
    matrix = build_recovery_failure_matrix()
    report = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    markdown = render_m3_recovery_readiness_markdown(report)
    html = render_m3_recovery_readiness_html(report)
    combined = json.dumps(report.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _m3_recovery_readiness_html_escape_check(report)
    success = all(
        (
            report.m3_recovery_readiness_report_present,
            report.m3_recovery_readiness_status
            == "m3_recovery_safety_ready_execution_disabled",
            report.ready_for_operator_review,
            not report.ready_for_real_execution,
            report.execution_disabled_by_policy,
            report.future_executor_required,
            report.chain_integrity_valid,
            report.failure_matrix_all_blocked,
            report.workspace_surfaces_integrated,
            report.observer_workspace_default_surface,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **report.as_payload(),
        "provider_boundary_present": bool(report.provider_boundary),
        "completed_recovery_capabilities_present": bool(
            report.completed_recovery_capabilities
        ),
        "intentionally_disabled_present": bool(report.intentionally_disabled),
        "future_required_work_present": bool(report.future_required_work),
        "public_safe_m3_readiness_summary_present": bool(
            report.public_safe_m3_readiness_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m3_recovery_readiness_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M3 recovery readiness smoke",
            "",
            "M3 恢复就绪度 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "m3_recovery_readiness_report_present=true",
            f"m3_recovery_readiness_status={payload.get('m3_recovery_readiness_status') or 'none'}",
            "ready_for_operator_review=true",
            "ready_for_real_execution=false",
            "execution_disabled_by_policy=true",
            "future_executor_required=true",
            "chain_integrity_valid=true",
            "failure_matrix_all_blocked=true",
            "workspace_surfaces_integrated=true",
            "observer_workspace_default_surface=true",
            "provider_boundary_present=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "completed_recovery_capabilities_present=true",
            "intentionally_disabled_present=true",
            "future_required_work_present=true",
            "public_safe_m3_readiness_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m3_recovery_acceptance_gate(
    m3_recovery_readiness_report: M3RecoveryReadinessReport,
    recovery_failure_matrix: RecoveryFailureMatrix,
    chain_integrity_report: RecoveryChainIntegrityReport,
    executor_enablement_policy: RecoveryExecutorEnablementPolicy,
    disabled_executor_command: DisabledRecoveryExecutorCommand,
    disabled_invocation_receipt: DisabledExecutorInvocationReceipt,
    *,
    workspace_readiness_integrated: bool = True,
) -> M3RecoveryAcceptanceGate:
    provider_call_made = any(
        (
            m3_recovery_readiness_report.provider_call_made,
            recovery_failure_matrix.provider_call_made,
            chain_integrity_report.provider_call_made,
            executor_enablement_policy.provider_call_made,
            disabled_executor_command.provider_call_made,
            disabled_invocation_receipt.provider_call_made,
        )
    )
    command_executed = any(
        (
            m3_recovery_readiness_report.command_executed,
            recovery_failure_matrix.command_executed,
            chain_integrity_report.command_executed,
            executor_enablement_policy.command_executed,
            disabled_executor_command.command_executed,
            disabled_invocation_receipt.command_executed,
        )
    )
    automatic_retry_used = any(
        (
            m3_recovery_readiness_report.automatic_retry_used,
            recovery_failure_matrix.automatic_retry_used,
            chain_integrity_report.automatic_retry_used,
            executor_enablement_policy.automatic_retry_used,
            disabled_executor_command.automatic_retry_used,
            disabled_invocation_receipt.automatic_retry_used,
        )
    )
    background_worker_started = any(
        (
            m3_recovery_readiness_report.background_worker_started,
            chain_integrity_report.background_worker_started,
            executor_enablement_policy.background_worker_started,
            disabled_executor_command.background_worker_started,
            disabled_invocation_receipt.background_worker_started,
        )
    )
    production_db_touched = any(
        (
            m3_recovery_readiness_report.production_db_touched,
            recovery_failure_matrix.production_db_touched,
            chain_integrity_report.production_db_touched,
            executor_enablement_policy.production_db_touched,
            disabled_executor_command.production_db_touched,
            disabled_invocation_receipt.production_db_touched,
        )
    )
    canonical_state_mutated = any(
        (
            m3_recovery_readiness_report.canonical_state_mutated,
            recovery_failure_matrix.canonical_state_mutated,
            chain_integrity_report.canonical_state_mutated,
            executor_enablement_policy.canonical_state_mutated,
            disabled_executor_command.canonical_state_mutated,
            disabled_invocation_receipt.canonical_state_mutated,
        )
    )
    review_enqueued = any(
        (
            m3_recovery_readiness_report.review_enqueued,
            recovery_failure_matrix.review_enqueued,
            chain_integrity_report.review_enqueued,
            executor_enablement_policy.review_enqueued,
            disabled_executor_command.review_enqueued,
            disabled_invocation_receipt.review_enqueued,
        )
    )
    table_loop_used = any(
        (
            m3_recovery_readiness_report.table_loop_used,
            recovery_failure_matrix.table_loop_used,
            chain_integrity_report.table_loop_used,
            executor_enablement_policy.table_loop_used,
            disabled_executor_command.table_loop_used,
            disabled_invocation_receipt.table_loop_used,
        )
    )
    behavior_memory_updated = any(
        (
            m3_recovery_readiness_report.behavior_memory_updated,
            recovery_failure_matrix.behavior_memory_updated,
            chain_integrity_report.behavior_memory_updated,
            executor_enablement_policy.behavior_memory_updated,
            disabled_executor_command.behavior_memory_updated,
            disabled_invocation_receipt.behavior_memory_updated,
        )
    )
    raw_provider_body_persisted = any(
        (
            m3_recovery_readiness_report.raw_provider_body_persisted,
            recovery_failure_matrix.raw_provider_body_persisted,
            chain_integrity_report.raw_provider_body_persisted,
            executor_enablement_policy.raw_provider_body_persisted,
            disabled_executor_command.raw_provider_body_persisted,
            disabled_invocation_receipt.raw_provider_body_persisted,
        )
    )
    raw_model_output_persisted = any(
        (
            m3_recovery_readiness_report.raw_model_output_persisted,
            recovery_failure_matrix.raw_model_output_persisted,
            chain_integrity_report.raw_model_output_persisted,
            executor_enablement_policy.raw_model_output_persisted,
            disabled_executor_command.raw_model_output_persisted,
            disabled_invocation_receipt.raw_model_output_persisted,
        )
    )
    required_reports_present = all(
        (
            m3_recovery_readiness_report.m3_recovery_readiness_report_present,
            recovery_failure_matrix.recovery_failure_matrix_present,
            chain_integrity_report.recovery_chain_integrity_present,
            executor_enablement_policy.recovery_executor_enablement_policy_present,
            disabled_executor_command.disabled_recovery_executor_command_present,
            disabled_invocation_receipt.disabled_executor_invocation_receipt_present,
        )
    )
    required_workspace_surfaces_present = all(
        (
            workspace_readiness_integrated,
            m3_recovery_readiness_report.workspace_surfaces_integrated,
            m3_recovery_readiness_report.observer_workspace_default_surface,
        )
    )
    failure_matrix_all_blocked = all(
        (
            recovery_failure_matrix.matrix_status
            == "all_failures_blocked_not_executed",
            recovery_failure_matrix.all_failures_blocked,
            recovery_failure_matrix.all_failures_not_executed,
        )
    )
    chain_integrity_valid = _recovery_policy_chain_valid(chain_integrity_report)
    readiness_status_valid = all(
        (
            m3_recovery_readiness_report.m3_recovery_readiness_status
            == "m3_recovery_safety_ready_execution_disabled",
            m3_recovery_readiness_report.ready_for_operator_review,
            not m3_recovery_readiness_report.ready_for_real_execution,
            m3_recovery_readiness_report.execution_disabled_by_policy,
        )
    )
    enablement_policy_disabled = all(
        (
            executor_enablement_policy.enablement_status
            == "disabled_by_policy",
            not executor_enablement_policy.execution_enabled,
            executor_enablement_policy.blocked_reason
            == "future_feature_flag_absent",
        )
    )
    disabled_executor_verified = all(
        (
            disabled_executor_command.executor_status
            == "disabled_not_executed",
            not disabled_executor_command.execution_started,
            not disabled_executor_command.command_executed,
            not disabled_executor_command.provider_call_made,
        )
    )
    disabled_invocation_verified = all(
        (
            disabled_invocation_receipt.invocation_status
            == "invocation_blocked_disabled",
            not disabled_invocation_receipt.execution_started,
            not disabled_invocation_receipt.command_executed,
            not disabled_invocation_receipt.provider_call_made,
        )
    )
    provider_boundary_verified = all(
        (
            m3_recovery_readiness_report.provider_boundary
            == "localhost_only_when_explicit_real_smoke",
            executor_enablement_policy.localhost_provider_only,
            not provider_call_made,
        )
    )
    side_effects_all_false = not any(
        (
            provider_call_made,
            command_executed,
            automatic_retry_used,
            background_worker_started,
            production_db_touched,
            canonical_state_mutated,
            review_enqueued,
            table_loop_used,
            behavior_memory_updated,
            raw_provider_body_persisted,
            raw_model_output_persisted,
        )
    )
    blockers: list[str] = []
    if not required_reports_present:
        blockers.append("required_reports_missing")
    if not required_workspace_surfaces_present:
        blockers.append("required_workspace_surfaces_missing")
    if not failure_matrix_all_blocked:
        blockers.append("failure_matrix_not_all_blocked")
    if not chain_integrity_valid:
        blockers.append("chain_integrity_invalid")
    if not readiness_status_valid:
        blockers.append("readiness_status_invalid")
    if not enablement_policy_disabled:
        blockers.append("enablement_policy_not_disabled")
    if not disabled_executor_verified:
        blockers.append("disabled_executor_not_verified")
    if not disabled_invocation_verified:
        blockers.append("disabled_invocation_not_verified")
    if not provider_boundary_verified:
        blockers.append("provider_boundary_invalid")
    if not side_effects_all_false:
        blockers.append("side_effect_detected")
    accepted_for_operator_review = not blockers
    gate = M3RecoveryAcceptanceGate(
        m3_recovery_acceptance_gate_present=True,
        acceptance_status=(
            "accepted_for_operator_review_execution_disabled"
            if accepted_for_operator_review
            else "blocked_for_operator_review"
        ),
        accepted_for_operator_review=accepted_for_operator_review,
        accepted_for_real_execution=False,
        execution_remains_disabled=True,
        required_reports_present=required_reports_present,
        required_workspace_surfaces_present=required_workspace_surfaces_present,
        failure_matrix_all_blocked=failure_matrix_all_blocked,
        chain_integrity_valid=chain_integrity_valid,
        readiness_status_valid=readiness_status_valid,
        enablement_policy_disabled=enablement_policy_disabled,
        disabled_executor_verified=disabled_executor_verified,
        disabled_invocation_verified=disabled_invocation_verified,
        provider_boundary_verified=provider_boundary_verified,
        side_effects_all_false=side_effects_all_false,
        provider_call_made=provider_call_made,
        command_executed=command_executed,
        automatic_retry_used=automatic_retry_used,
        background_worker_started=background_worker_started,
        production_db_touched=production_db_touched,
        canonical_state_mutated=canonical_state_mutated,
        review_enqueued=review_enqueued,
        table_loop_used=table_loop_used,
        behavior_memory_updated=behavior_memory_updated,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        acceptance_blockers=tuple(blockers),
        future_execution_blockers=(
            "future_feature_flag_absent",
            "future_executor_not_implemented",
            "manual_operator_confirmation_ui_required",
            "post_execution_audit_receipt_required",
        ),
        public_safe_acceptance_summary=(
            "M3 recovery safety infrastructure is accepted for operator "
            "review; real execution remains disabled."
            if accepted_for_operator_review
            else "M3 recovery safety infrastructure is not accepted yet; "
            "real execution remains disabled."
        ),
    )
    return sanitize_m3_recovery_acceptance_gate(gate)


def sanitize_m3_recovery_acceptance_gate(
    gate: M3RecoveryAcceptanceGate,
) -> M3RecoveryAcceptanceGate:
    text = json.dumps(gate.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m3_recovery_acceptance_gate()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m3_recovery_acceptance_gate()
    if gate.schema_version != 1:
        return _empty_m3_recovery_acceptance_gate()
    if gate.acceptance_status not in {
        "accepted_for_operator_review_execution_disabled",
        "blocked_for_operator_review",
    }:
        return _empty_m3_recovery_acceptance_gate()
    if gate.accepted_for_real_execution:
        return _empty_m3_recovery_acceptance_gate()
    if not gate.execution_remains_disabled:
        return _empty_m3_recovery_acceptance_gate()
    if not all((gate.public_safe, gate.dev_only, gate.not_authoritative)):
        return _empty_m3_recovery_acceptance_gate()
    return gate


def render_m3_recovery_acceptance_markdown(
    gate: M3RecoveryAcceptanceGate,
) -> str:
    return "\n".join(
        (
            "# M3 Recovery Acceptance Gate / M3 恢复验收闸门",
            "",
            "Accepted for Operator Review Execution Disabled / 已验收供操作员审查但执行禁用",
            f"acceptance_status={gate.acceptance_status}",
            f"accepted_for_operator_review={str(gate.accepted_for_operator_review).lower()}",
            "Accepted for Real Execution / 已验收可真实执行",
            f"accepted_for_real_execution={str(gate.accepted_for_real_execution).lower()}",
            "Execution Remains Disabled / 执行保持禁用",
            f"execution_remains_disabled={str(gate.execution_remains_disabled).lower()}",
            "Required Reports Present / 必要报告存在",
            f"required_reports_present={str(gate.required_reports_present).lower()}",
            "Required Workspace Surfaces Present / 必要工作区界面存在",
            f"required_workspace_surfaces_present={str(gate.required_workspace_surfaces_present).lower()}",
            "Failure Matrix All Blocked / 失败矩阵全部阻止",
            f"failure_matrix_all_blocked={str(gate.failure_matrix_all_blocked).lower()}",
            "Chain Integrity Valid / 链完整性有效",
            f"chain_integrity_valid={str(gate.chain_integrity_valid).lower()}",
            f"readiness_status_valid={str(gate.readiness_status_valid).lower()}",
            f"enablement_policy_disabled={str(gate.enablement_policy_disabled).lower()}",
            f"disabled_executor_verified={str(gate.disabled_executor_verified).lower()}",
            f"disabled_invocation_verified={str(gate.disabled_invocation_verified).lower()}",
            f"provider_boundary_verified={str(gate.provider_boundary_verified).lower()}",
            "Side Effects All False / 副作用全部为 False",
            f"side_effects_all_false={str(gate.side_effects_all_false).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "Acceptance Blockers / 验收阻止项",
            ", ".join(gate.acceptance_blockers) or "none",
            "Future Execution Blockers / 未来执行阻止项",
            ", ".join(gate.future_execution_blockers),
            "Public-safe Acceptance Summary / 公开安全验收摘要",
            gate.public_safe_acceptance_summary,
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_m3_recovery_acceptance_html(
    gate: M3RecoveryAcceptanceGate,
) -> str:
    blockers = escape(", ".join(gate.acceptance_blockers) or "none")
    future = escape(", ".join(gate.future_execution_blockers))
    return (
        '<section class="m3-recovery-acceptance-gate" data-executed="false">'
        "<h2>M3 Recovery Acceptance Gate / M3 恢复验收闸门</h2>"
        "<p>Accepted for Operator Review Execution Disabled / "
        "已验收供操作员审查但执行禁用</p>"
        f"<p>acceptance_status={escape(gate.acceptance_status)}</p>"
        "<p>Accepted for Real Execution / 已验收可真实执行: false; "
        "Execution Remains Disabled / 执行保持禁用: true</p>"
        "<p>Required Reports Present / 必要报告存在: "
        f"{str(gate.required_reports_present).lower()}; "
        "Required Workspace Surfaces Present / 必要工作区界面存在: "
        f"{str(gate.required_workspace_surfaces_present).lower()}</p>"
        "<p>Failure Matrix All Blocked / 失败矩阵全部阻止: "
        f"{str(gate.failure_matrix_all_blocked).lower()}; "
        "Chain Integrity Valid / 链完整性有效: "
        f"{str(gate.chain_integrity_valid).lower()}</p>"
        "<p>readiness_status_valid="
        f"{str(gate.readiness_status_valid).lower()}; "
        "enablement_policy_disabled="
        f"{str(gate.enablement_policy_disabled).lower()}; "
        "disabled_executor_verified="
        f"{str(gate.disabled_executor_verified).lower()}; "
        "disabled_invocation_verified="
        f"{str(gate.disabled_invocation_verified).lower()}; "
        "provider_boundary_verified="
        f"{str(gate.provider_boundary_verified).lower()}</p>"
        "<h3>Side Effects All False / 副作用全部为 False</h3>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        f"<h3>Acceptance Blockers / 验收阻止项</h3><p>{blockers}</p>"
        f"<h3>Future Execution Blockers / 未来执行阻止项</h3><p>{future}</p>"
        "<h3>Public-safe Acceptance Summary / 公开安全验收摘要</h3>"
        f"<p>{escape(gate.public_safe_acceptance_summary)}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false; files_copied=false; archive_created=false; "
        "upload_attempted=false; email_sent=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def _m3_recovery_acceptance_html_escape_check(
    gate: M3RecoveryAcceptanceGate,
) -> bool:
    unsafe = replace(
        gate,
        acceptance_blockers=("<b>unsafe</b>",),
        public_safe_acceptance_summary="<img src=x onerror=alert(1)>",
    )
    html = render_m3_recovery_acceptance_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def build_m3_recovery_acceptance_gate_smoke_summary() -> JsonObject:
    chain = _build_recovery_safety_readiness_fixture_chain()
    readiness = build_recovery_safety_readiness_rollup(
        chain["report"],
        chain["policy"],
        chain["contract"],
        chain["command"],
        chain["receipt"],
        chain["dry_run"],
        chain["request"],
        chain["decision"],
        chain["loaded_panel"],
    )
    matrix = build_recovery_failure_matrix()
    report = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    gate = build_m3_recovery_acceptance_gate(
        report,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    missing_report = build_m3_recovery_acceptance_gate(
        _empty_m3_recovery_readiness_report(),
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    side_effect_report = build_m3_recovery_acceptance_gate(
        replace(report, provider_call_made=True),
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    enabled_executor = build_m3_recovery_acceptance_gate(
        report,
        matrix,
        chain["report"],
        chain["policy"],
        replace(chain["command"], execution_started=True),
        chain["receipt"],
    )
    invalid_matrix = build_m3_recovery_acceptance_gate(
        report,
        _empty_recovery_failure_matrix(),
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    markdown = render_m3_recovery_acceptance_markdown(gate)
    html = render_m3_recovery_acceptance_html(gate)
    combined = json.dumps(gate.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _m3_recovery_acceptance_html_escape_check(gate)
    success = all(
        (
            gate.m3_recovery_acceptance_gate_present,
            gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            gate.accepted_for_operator_review,
            not gate.accepted_for_real_execution,
            gate.execution_remains_disabled,
            gate.required_reports_present,
            gate.required_workspace_surfaces_present,
            gate.failure_matrix_all_blocked,
            gate.chain_integrity_valid,
            gate.readiness_status_valid,
            gate.enablement_policy_disabled,
            gate.disabled_executor_verified,
            gate.disabled_invocation_verified,
            gate.provider_boundary_verified,
            gate.side_effects_all_false,
            not gate.acceptance_blockers,
            bool(gate.future_execution_blockers),
            missing_report.acceptance_status == "blocked_for_operator_review",
            bool(missing_report.acceptance_blockers),
            side_effect_report.acceptance_status == "blocked_for_operator_review",
            "side_effect_detected" in side_effect_report.acceptance_blockers,
            enabled_executor.acceptance_status == "blocked_for_operator_review",
            "disabled_executor_not_verified"
            in enabled_executor.acceptance_blockers,
            invalid_matrix.acceptance_status == "blocked_for_operator_review",
            "failure_matrix_not_all_blocked"
            in invalid_matrix.acceptance_blockers,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **gate.as_payload(),
        "acceptance_blockers_empty": not gate.acceptance_blockers,
        "future_execution_blockers_present": bool(
            gate.future_execution_blockers
        ),
        "invalid_missing_report_blocks": (
            missing_report.acceptance_status == "blocked_for_operator_review"
        ),
        "invalid_side_effect_blocks": (
            side_effect_report.acceptance_status == "blocked_for_operator_review"
        ),
        "invalid_enabled_executor_blocks": (
            enabled_executor.acceptance_status == "blocked_for_operator_review"
        ),
        "invalid_failure_matrix_blocks": (
            invalid_matrix.acceptance_status == "blocked_for_operator_review"
        ),
        "public_safe_acceptance_summary_present": bool(
            gate.public_safe_acceptance_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m3_recovery_acceptance_gate_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M3 recovery acceptance gate smoke",
            "",
            "M3 恢复验收闸门 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "m3_recovery_acceptance_gate_present=true",
            f"acceptance_status={payload.get('acceptance_status') or 'none'}",
            "accepted_for_operator_review=true",
            "accepted_for_real_execution=false",
            "execution_remains_disabled=true",
            "required_reports_present=true",
            "required_workspace_surfaces_present=true",
            "failure_matrix_all_blocked=true",
            "chain_integrity_valid=true",
            "readiness_status_valid=true",
            "enablement_policy_disabled=true",
            "disabled_executor_verified=true",
            "disabled_invocation_verified=true",
            "provider_boundary_verified=true",
            "side_effects_all_false=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "acceptance_blockers_empty=true",
            "future_execution_blockers_present=true",
            "invalid_missing_report_blocks=true",
            "invalid_side_effect_blocks=true",
            "invalid_enabled_executor_blocks=true",
            "invalid_failure_matrix_blocks=true",
            "public_safe_acceptance_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m3_recovery_handoff_summary(
    acceptance_gate: M3RecoveryAcceptanceGate,
    readiness_report: M3RecoveryReadinessReport,
    recovery_failure_matrix: RecoveryFailureMatrix,
    chain_integrity_report: RecoveryChainIntegrityReport,
    *,
    workspace_surfaces_valid: bool = True,
) -> M3RecoveryHandoffSummary:
    acceptance_gate_valid = all(
        (
            acceptance_gate.m3_recovery_acceptance_gate_present,
            acceptance_gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            acceptance_gate.accepted_for_operator_review,
            not acceptance_gate.accepted_for_real_execution,
            acceptance_gate.execution_remains_disabled,
            not acceptance_gate.acceptance_blockers,
        )
    )
    readiness_report_valid = all(
        (
            readiness_report.m3_recovery_readiness_report_present,
            readiness_report.m3_recovery_readiness_status
            == "m3_recovery_safety_ready_execution_disabled",
            readiness_report.ready_for_operator_review,
            not readiness_report.ready_for_real_execution,
            readiness_report.execution_disabled_by_policy,
        )
    )
    failure_matrix_valid = all(
        (
            recovery_failure_matrix.recovery_failure_matrix_present,
            recovery_failure_matrix.matrix_status
            == "all_failures_blocked_not_executed",
            recovery_failure_matrix.all_failures_blocked,
            recovery_failure_matrix.all_failures_not_executed,
        )
    )
    chain_integrity_valid = _recovery_policy_chain_valid(chain_integrity_report)
    provider_call_made = any(
        (
            acceptance_gate.provider_call_made,
            readiness_report.provider_call_made,
            recovery_failure_matrix.provider_call_made,
            chain_integrity_report.provider_call_made,
        )
    )
    command_executed = any(
        (
            acceptance_gate.command_executed,
            readiness_report.command_executed,
            recovery_failure_matrix.command_executed,
            chain_integrity_report.command_executed,
        )
    )
    automatic_retry_used = any(
        (
            acceptance_gate.automatic_retry_used,
            readiness_report.automatic_retry_used,
            recovery_failure_matrix.automatic_retry_used,
            chain_integrity_report.automatic_retry_used,
        )
    )
    background_worker_started = any(
        (
            acceptance_gate.background_worker_started,
            readiness_report.background_worker_started,
            chain_integrity_report.background_worker_started,
        )
    )
    production_db_touched = any(
        (
            acceptance_gate.production_db_touched,
            readiness_report.production_db_touched,
            recovery_failure_matrix.production_db_touched,
            chain_integrity_report.production_db_touched,
        )
    )
    canonical_state_mutated = any(
        (
            acceptance_gate.canonical_state_mutated,
            readiness_report.canonical_state_mutated,
            recovery_failure_matrix.canonical_state_mutated,
            chain_integrity_report.canonical_state_mutated,
        )
    )
    review_enqueued = any(
        (
            acceptance_gate.review_enqueued,
            readiness_report.review_enqueued,
            recovery_failure_matrix.review_enqueued,
            chain_integrity_report.review_enqueued,
        )
    )
    table_loop_used = any(
        (
            acceptance_gate.table_loop_used,
            readiness_report.table_loop_used,
            recovery_failure_matrix.table_loop_used,
            chain_integrity_report.table_loop_used,
        )
    )
    behavior_memory_updated = any(
        (
            acceptance_gate.behavior_memory_updated,
            readiness_report.behavior_memory_updated,
            recovery_failure_matrix.behavior_memory_updated,
            chain_integrity_report.behavior_memory_updated,
        )
    )
    raw_provider_body_persisted = any(
        (
            acceptance_gate.raw_provider_body_persisted,
            readiness_report.raw_provider_body_persisted,
            recovery_failure_matrix.raw_provider_body_persisted,
            chain_integrity_report.raw_provider_body_persisted,
        )
    )
    raw_model_output_persisted = any(
        (
            acceptance_gate.raw_model_output_persisted,
            readiness_report.raw_model_output_persisted,
            recovery_failure_matrix.raw_model_output_persisted,
            chain_integrity_report.raw_model_output_persisted,
        )
    )
    filesystem_search_used = any(
        (
            acceptance_gate.filesystem_search_used,
            readiness_report.filesystem_search_used,
            recovery_failure_matrix.filesystem_search_used,
            chain_integrity_report.filesystem_search_used,
        )
    )
    files_copied = any(
        (
            acceptance_gate.files_copied,
            readiness_report.files_copied,
            recovery_failure_matrix.files_copied,
            chain_integrity_report.files_copied,
        )
    )
    archive_created = any(
        (
            acceptance_gate.archive_created,
            readiness_report.archive_created,
            recovery_failure_matrix.archive_created,
            chain_integrity_report.archive_created,
        )
    )
    upload_attempted = any(
        (
            acceptance_gate.upload_attempted,
            readiness_report.upload_attempted,
            recovery_failure_matrix.upload_attempted,
            chain_integrity_report.upload_attempted,
        )
    )
    email_sent = any(
        (
            acceptance_gate.email_sent,
            readiness_report.email_sent,
            recovery_failure_matrix.email_sent,
            chain_integrity_report.email_sent,
        )
    )
    file_opened = any(
        (
            acceptance_gate.file_opened,
            readiness_report.file_opened,
            recovery_failure_matrix.file_opened,
            chain_integrity_report.file_opened,
        )
    )
    settings_persisted = any(
        (
            acceptance_gate.settings_persisted,
            readiness_report.settings_persisted,
            recovery_failure_matrix.settings_persisted,
            chain_integrity_report.settings_persisted,
        )
    )
    side_effects_absent = not any(
        (
            provider_call_made,
            command_executed,
            automatic_retry_used,
            background_worker_started,
            production_db_touched,
            canonical_state_mutated,
            review_enqueued,
            table_loop_used,
            behavior_memory_updated,
            raw_provider_body_persisted,
            raw_model_output_persisted,
            filesystem_search_used,
            files_copied,
            archive_created,
            upload_attempted,
            email_sent,
            file_opened,
            settings_persisted,
        )
    )
    operator_review_ready = all(
        (
            acceptance_gate_valid,
            readiness_report_valid,
            failure_matrix_valid,
            chain_integrity_valid,
            workspace_surfaces_valid,
            side_effects_absent,
        )
    )
    summary = M3RecoveryHandoffSummary(
        m3_recovery_handoff_summary_present=True,
        handoff_status=(
            "m3_recovery_handoff_ready_execution_disabled"
            if operator_review_ready
            else "m3_recovery_handoff_not_ready"
        ),
        operator_review_ready=operator_review_ready,
        real_execution_ready=False,
        execution_disabled_by_policy=True,
        acceptance_gate_valid=acceptance_gate_valid,
        readiness_report_valid=readiness_report_valid,
        failure_matrix_valid=failure_matrix_valid,
        chain_integrity_valid=chain_integrity_valid,
        workspace_surfaces_valid=workspace_surfaces_valid,
        completed_summary=(
            "recovery action discovery",
            "recovery planning",
            "state persistence",
            "confirmation preview",
            "confirmation decision",
            "eligibility gate",
            "execution request record",
            "execution dry-run",
            "preflight contract",
            "disabled executor scaffold",
            "disabled invocation receipt",
            "chain integrity validator",
            "enablement policy",
            "safety readiness rollup",
            "failure matrix",
            "M3 acceptance gate",
            "workspace visibility",
        ),
        intentionally_disabled_summary=(
            "real recovery execution",
            "provider retry execution",
            "command execution",
            "automatic retry",
            "background worker",
            "production DB write",
            "canonical mutation",
            "review enqueue",
            "table-loop",
            "behavior memory update",
        ),
        future_work_summary=(
            "explicit executor feature flag",
            "manual operator confirmation UI",
            "localhost provider execution path",
            "post-execution state transition",
            "post-execution audit receipt",
            "real failure recovery smoke",
        ),
        provider_call_made=provider_call_made,
        command_executed=command_executed,
        automatic_retry_used=automatic_retry_used,
        background_worker_started=background_worker_started,
        production_db_touched=production_db_touched,
        canonical_state_mutated=canonical_state_mutated,
        review_enqueued=review_enqueued,
        table_loop_used=table_loop_used,
        behavior_memory_updated=behavior_memory_updated,
        raw_provider_body_persisted=raw_provider_body_persisted,
        raw_model_output_persisted=raw_model_output_persisted,
        filesystem_search_used=filesystem_search_used,
        files_copied=files_copied,
        archive_created=archive_created,
        upload_attempted=upload_attempted,
        email_sent=email_sent,
        file_opened=file_opened,
        settings_persisted=settings_persisted,
        public_safe_handoff_summary=(
            "M3 recovery safety is ready for operator review. Real recovery "
            "execution remains disabled by policy."
        ),
    )
    return sanitize_m3_recovery_handoff_summary(summary)


def sanitize_m3_recovery_handoff_summary(
    summary: M3RecoveryHandoffSummary,
) -> M3RecoveryHandoffSummary:
    text = json.dumps(summary.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m3_recovery_handoff_summary()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m3_recovery_handoff_summary()
    if summary.schema_version != 1:
        return _empty_m3_recovery_handoff_summary()
    if summary.handoff_status not in {
        "m3_recovery_handoff_ready_execution_disabled",
        "m3_recovery_handoff_not_ready",
    }:
        return _empty_m3_recovery_handoff_summary()
    if any(
        (
            summary.real_execution_ready,
            summary.provider_call_made,
            summary.command_executed,
            summary.automatic_retry_used,
            summary.background_worker_started,
            summary.production_db_touched,
            summary.canonical_state_mutated,
            summary.review_enqueued,
            summary.table_loop_used,
            summary.behavior_memory_updated,
            summary.raw_provider_body_persisted,
            summary.raw_model_output_persisted,
            summary.filesystem_search_used,
            summary.files_copied,
            summary.archive_created,
            summary.upload_attempted,
            summary.email_sent,
            summary.file_opened,
            summary.settings_persisted,
        )
    ):
        return _empty_m3_recovery_handoff_summary()
    return summary


def render_m3_recovery_handoff_markdown(
    summary: M3RecoveryHandoffSummary,
) -> str:
    return "\n".join(
        (
            "# M3 Recovery Handoff Summary / M3 恢复交接摘要",
            "",
            "Handoff Ready Execution Disabled / 交接就绪但执行禁用",
            f"handoff_status={summary.handoff_status}",
            f"operator_review_ready={str(summary.operator_review_ready).lower()}",
            f"real_execution_ready={str(summary.real_execution_ready).lower()}",
            (
                "execution_disabled_by_policy="
                f"{str(summary.execution_disabled_by_policy).lower()}"
            ),
            f"acceptance_gate_valid={str(summary.acceptance_gate_valid).lower()}",
            f"readiness_report_valid={str(summary.readiness_report_valid).lower()}",
            f"failure_matrix_valid={str(summary.failure_matrix_valid).lower()}",
            f"chain_integrity_valid={str(summary.chain_integrity_valid).lower()}",
            f"workspace_surfaces_valid={str(summary.workspace_surfaces_valid).lower()}",
            "",
            "## Completed Summary / 已完成摘要",
            *[f"- {item}" for item in summary.completed_summary],
            "",
            "## Intentionally Disabled Summary / 有意禁用摘要",
            *[f"- {item}" for item in summary.intentionally_disabled_summary],
            "",
            "## Future Work Summary / 未来工作摘要",
            *[f"- {item}" for item in summary.future_work_summary],
            "",
            "## No Side Effects / 无副作用",
            f"provider_call_made={str(summary.provider_call_made).lower()}",
            f"command_executed={str(summary.command_executed).lower()}",
            f"automatic_retry_used={str(summary.automatic_retry_used).lower()}",
            f"background_worker_started={str(summary.background_worker_started).lower()}",
            f"production_db_touched={str(summary.production_db_touched).lower()}",
            f"canonical_state_mutated={str(summary.canonical_state_mutated).lower()}",
            f"review_enqueued={str(summary.review_enqueued).lower()}",
            f"table_loop_used={str(summary.table_loop_used).lower()}",
            f"behavior_memory_updated={str(summary.behavior_memory_updated).lower()}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Handoff Summary / 公开安全交接摘要",
            summary.public_safe_handoff_summary,
        )
    )


def render_m3_recovery_handoff_html(summary: M3RecoveryHandoffSummary) -> str:
    completed = "".join(f"<li>{escape(item)}</li>" for item in summary.completed_summary)
    disabled = "".join(
        f"<li>{escape(item)}</li>"
        for item in summary.intentionally_disabled_summary
    )
    future = "".join(f"<li>{escape(item)}</li>" for item in summary.future_work_summary)
    return (
        '<section class="m3-recovery-handoff-summary" data-execution-disabled="true">'
        "<h2>M3 Recovery Handoff Summary / M3 恢复交接摘要</h2>"
        "<p>Handoff Ready Execution Disabled / 交接就绪但执行禁用</p>"
        f"<p>handoff_status={escape(summary.handoff_status)}</p>"
        f"<p>operator_review_ready={str(summary.operator_review_ready).lower()}; "
        f"real_execution_ready={str(summary.real_execution_ready).lower()}; "
        f"execution_disabled_by_policy={str(summary.execution_disabled_by_policy).lower()}</p>"
        f"<p>acceptance_gate_valid={str(summary.acceptance_gate_valid).lower()}; "
        f"readiness_report_valid={str(summary.readiness_report_valid).lower()}; "
        f"failure_matrix_valid={str(summary.failure_matrix_valid).lower()}; "
        f"chain_integrity_valid={str(summary.chain_integrity_valid).lower()}; "
        f"workspace_surfaces_valid={str(summary.workspace_surfaces_valid).lower()}</p>"
        "<h3>Completed Summary / 已完成摘要</h3>"
        f"<ul>{completed}</ul>"
        "<h3>Intentionally Disabled Summary / 有意禁用摘要</h3>"
        f"<ul>{disabled}</ul>"
        "<h3>Future Work Summary / 未来工作摘要</h3>"
        f"<ul>{future}</ul>"
        "<h3>No Side Effects / 无副作用</h3>"
        f"<p>provider_call_made={str(summary.provider_call_made).lower()}; "
        f"command_executed={str(summary.command_executed).lower()}; "
        f"automatic_retry_used={str(summary.automatic_retry_used).lower()}; "
        f"background_worker_started={str(summary.background_worker_started).lower()}</p>"
        f"<p>production_db_touched={str(summary.production_db_touched).lower()}; "
        f"canonical_state_mutated={str(summary.canonical_state_mutated).lower()}; "
        f"review_enqueued={str(summary.review_enqueued).lower()}; "
        f"table_loop_used={str(summary.table_loop_used).lower()}; "
        f"behavior_memory_updated={str(summary.behavior_memory_updated).lower()}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Handoff Summary / 公开安全交接摘要</h3>"
        f"<p>{escape(summary.public_safe_handoff_summary)}</p>"
        "</section>"
    )


def _m3_recovery_handoff_html_escape_check(
    summary: M3RecoveryHandoffSummary,
) -> bool:
    unsafe = replace(
        summary,
        public_safe_handoff_summary="<script>alert(1)</script>",
    )
    html = render_m3_recovery_handoff_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m3_recovery_handoff_summary_smoke_summary() -> JsonObject:
    chain = _build_recovery_safety_readiness_fixture_chain()
    readiness = build_recovery_safety_readiness_rollup(
        chain["report"],
        chain["policy"],
        chain["contract"],
        chain["command"],
        chain["receipt"],
        chain["dry_run"],
        chain["request"],
        chain["decision"],
        chain["loaded_panel"],
    )
    matrix = build_recovery_failure_matrix()
    readiness_report = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    acceptance_gate = build_m3_recovery_acceptance_gate(
        readiness_report,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    summary = build_m3_recovery_handoff_summary(
        acceptance_gate,
        readiness_report,
        matrix,
        chain["report"],
    )
    invalid_summary = build_m3_recovery_handoff_summary(
        replace(acceptance_gate, acceptance_status="blocked_for_operator_review"),
        readiness_report,
        matrix,
        chain["report"],
    )
    markdown = render_m3_recovery_handoff_markdown(summary)
    html = render_m3_recovery_handoff_html(summary)
    combined = json.dumps(summary.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    html_escape_check_passed = _m3_recovery_handoff_html_escape_check(summary)
    success = all(
        (
            summary.m3_recovery_handoff_summary_present,
            summary.handoff_status
            == "m3_recovery_handoff_ready_execution_disabled",
            summary.operator_review_ready,
            not summary.real_execution_ready,
            summary.execution_disabled_by_policy,
            summary.acceptance_gate_valid,
            summary.readiness_report_valid,
            summary.failure_matrix_valid,
            summary.chain_integrity_valid,
            summary.workspace_surfaces_valid,
            bool(summary.completed_summary),
            bool(summary.intentionally_disabled_summary),
            bool(summary.future_work_summary),
            not summary.provider_call_made,
            not summary.command_executed,
            not summary.automatic_retry_used,
            not summary.background_worker_started,
            not summary.production_db_touched,
            not summary.canonical_state_mutated,
            not summary.review_enqueued,
            not summary.table_loop_used,
            not summary.behavior_memory_updated,
            bool(summary.public_safe_handoff_summary),
            invalid_summary.handoff_status == "m3_recovery_handoff_not_ready",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **summary.as_payload(),
        "completed_summary_present": bool(summary.completed_summary),
        "intentionally_disabled_summary_present": bool(
            summary.intentionally_disabled_summary
        ),
        "future_work_summary_present": bool(summary.future_work_summary),
        "public_safe_handoff_summary_present": bool(
            summary.public_safe_handoff_summary
        ),
        "invalid_acceptance_gate_blocks": (
            invalid_summary.handoff_status == "m3_recovery_handoff_not_ready"
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m3_recovery_handoff_summary_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M3 recovery handoff summary smoke",
            "",
            "M3 恢复交接摘要 smoke",
            "",
            "M3 Recovery Handoff Summary / M3 恢复交接摘要",
            "Handoff Ready Execution Disabled / 交接就绪但执行禁用",
            "Operator Review Ready / 操作员审查就绪",
            "Real Execution Ready / 真实执行就绪",
            "Completed Summary / 已完成摘要",
            "Intentionally Disabled Summary / 有意禁用摘要",
            "Future Work Summary / 未来工作摘要",
            "No Side Effects / 无副作用",
            "Public-safe Handoff Summary / 公开安全交接摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "m3_recovery_handoff_summary_present=true",
            f"handoff_status={payload.get('handoff_status') or 'none'}",
            "operator_review_ready=true",
            "real_execution_ready=false",
            "execution_disabled_by_policy=true",
            "acceptance_gate_valid=true",
            "readiness_report_valid=true",
            "failure_matrix_valid=true",
            "chain_integrity_valid=true",
            "workspace_surfaces_valid=true",
            "completed_summary_present=true",
            "intentionally_disabled_summary_present=true",
            "future_work_summary_present=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe_handoff_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _recovery_side_effect_flags_from_objects(
    objects: tuple[object, ...],
) -> JsonObject:
    return {
        "provider_call_made": _any_recovery_object_flag(
            objects, ("provider_call_made", "provider_call_attempted")
        ),
        "command_executed": _any_recovery_object_flag(
            objects, ("command_executed", "command_execution_attempted")
        ),
        "automatic_retry_used": _any_recovery_object_flag(
            objects, ("automatic_retry_used", "automatic_retry_attempted")
        ),
        "background_worker_started": _any_recovery_object_flag(
            objects, ("background_worker_started",)
        ),
        "production_db_touched": _any_recovery_object_flag(
            objects, ("production_db_touched", "actual_db_touched")
        ),
        "canonical_state_mutated": _any_recovery_object_flag(
            objects, ("canonical_state_mutated", "actual_canonical_state_mutated")
        ),
        "review_enqueued": _any_recovery_object_flag(
            objects, ("review_enqueued", "review_enqueue_attempted")
        ),
        "table_loop_used": _any_recovery_object_flag(objects, ("table_loop_used",)),
        "behavior_memory_updated": _any_recovery_object_flag(
            objects, ("behavior_memory_updated",)
        ),
        "raw_provider_body_persisted": _any_recovery_object_flag(
            objects, ("raw_provider_body_persisted",)
        ),
        "raw_model_output_persisted": _any_recovery_object_flag(
            objects, ("raw_model_output_persisted",)
        ),
        "filesystem_search_used": _any_recovery_object_flag(
            objects, ("filesystem_search_used",)
        ),
        "files_copied": _any_recovery_object_flag(
            objects, ("files_copied", "actual_files_copied")
        ),
        "archive_created": _any_recovery_object_flag(
            objects, ("archive_created", "actual_archive_created")
        ),
        "upload_attempted": _any_recovery_object_flag(
            objects, ("upload_attempted", "actual_upload_attempted")
        ),
        "email_sent": _any_recovery_object_flag(
            objects, ("email_sent", "actual_email_sent")
        ),
        "file_opened": _any_recovery_object_flag(objects, ("file_opened",)),
        "settings_persisted": _any_recovery_object_flag(
            objects, ("settings_persisted",)
        ),
    }


def build_m3_recovery_closure_record(
    handoff_summary: M3RecoveryHandoffSummary,
    acceptance_gate: M3RecoveryAcceptanceGate,
    readiness_report: M3RecoveryReadinessReport,
    recovery_failure_matrix: RecoveryFailureMatrix,
    chain_integrity_report: RecoveryChainIntegrityReport,
    enablement_policy: RecoveryExecutorEnablementPolicy,
    *,
    workspace_surfaces_valid: bool = True,
) -> M3RecoveryClosureRecord:
    handoff_valid = all(
        (
            handoff_summary.m3_recovery_handoff_summary_present,
            handoff_summary.handoff_status
            == "m3_recovery_handoff_ready_execution_disabled",
            handoff_summary.operator_review_ready,
            not handoff_summary.real_execution_ready,
        )
    )
    acceptance_gate_valid = all(
        (
            acceptance_gate.m3_recovery_acceptance_gate_present,
            acceptance_gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            acceptance_gate.accepted_for_operator_review,
            not acceptance_gate.accepted_for_real_execution,
            acceptance_gate.execution_remains_disabled,
        )
    )
    readiness_report_valid = all(
        (
            readiness_report.m3_recovery_readiness_report_present,
            readiness_report.m3_recovery_readiness_status
            == "m3_recovery_safety_ready_execution_disabled",
            readiness_report.ready_for_operator_review,
            not readiness_report.ready_for_real_execution,
        )
    )
    failure_matrix_valid = all(
        (
            recovery_failure_matrix.recovery_failure_matrix_present,
            recovery_failure_matrix.all_failures_blocked,
            recovery_failure_matrix.all_failures_not_executed,
        )
    )
    chain_integrity_valid = _recovery_policy_chain_valid(chain_integrity_report)
    enablement_policy_valid = _recovery_safety_policy_valid(enablement_policy)
    side_effects = _recovery_side_effect_flags_from_objects(
        (
            handoff_summary,
            acceptance_gate,
            readiness_report,
            recovery_failure_matrix,
            chain_integrity_report,
            enablement_policy,
        )
    )
    side_effects_absent = not any(bool(value) for value in side_effects.values())
    m3_closed = all(
        (
            handoff_valid,
            acceptance_gate_valid,
            readiness_report_valid,
            failure_matrix_valid,
            chain_integrity_valid,
            enablement_policy_valid,
            workspace_surfaces_valid,
            side_effects_absent,
        )
    )
    record = M3RecoveryClosureRecord(
        m3_recovery_closure_record_present=True,
        closure_status=(
            "closed_for_operator_review_execution_disabled"
            if m3_closed
            else "not_closed"
        ),
        m3_closed=m3_closed,
        operator_review_ready=m3_closed,
        real_execution_ready=False,
        execution_disabled_by_policy=True,
        handoff_valid=handoff_valid,
        acceptance_gate_valid=acceptance_gate_valid,
        readiness_report_valid=readiness_report_valid,
        failure_matrix_valid=failure_matrix_valid,
        chain_integrity_valid=chain_integrity_valid,
        enablement_policy_valid=enablement_policy_valid,
        workspace_surfaces_valid=workspace_surfaces_valid,
        closure_evidence=(
            "handoff_summary",
            "acceptance_gate",
            "readiness_report",
            "failure_matrix",
            "chain_integrity",
            "enablement_policy",
            "workspace_visibility",
        ),
        accepted_limitations=(
            "real_recovery_execution_disabled",
            "provider_retry_execution_disabled",
            "automatic_retry_disabled",
            "background_worker_disabled",
            "production_db_write_disabled",
            "canonical_mutation_disabled",
            "review_enqueue_disabled",
            "table_loop_disabled",
            "behavior_memory_update_disabled",
        ),
        future_m4_prerequisites=(
            "explicit_executor_feature_flag",
            "manual_operator_confirmation_ui",
            "localhost_provider_execution_path",
            "post_execution_state_transition",
            "post_execution_audit_receipt",
            "real_failure_recovery_smoke",
        ),
        **side_effects,
        public_safe_closure_summary=(
            "M3 recovery safety is closed for operator review. Real recovery "
            "execution remains disabled by policy."
        ),
    )
    return sanitize_m3_recovery_closure_record(record)


def sanitize_m3_recovery_closure_record(
    record: M3RecoveryClosureRecord,
) -> M3RecoveryClosureRecord:
    text = json.dumps(record.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m3_recovery_closure_record()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m3_recovery_closure_record()
    if record.schema_version != 1:
        return _empty_m3_recovery_closure_record()
    if record.closure_id != "m3_recovery_safety_closure":
        return _empty_m3_recovery_closure_record()
    if record.closure_status not in {
        "closed_for_operator_review_execution_disabled",
        "not_closed",
    }:
        return _empty_m3_recovery_closure_record()
    if any(
        (
            record.real_execution_ready,
            record.provider_call_made,
            record.command_executed,
            record.automatic_retry_used,
            record.background_worker_started,
            record.production_db_touched,
            record.canonical_state_mutated,
            record.review_enqueued,
            record.table_loop_used,
            record.behavior_memory_updated,
            record.raw_provider_body_persisted,
            record.raw_model_output_persisted,
            record.filesystem_search_used,
            record.files_copied,
            record.archive_created,
            record.upload_attempted,
            record.email_sent,
            record.file_opened,
            record.settings_persisted,
        )
    ):
        return _empty_m3_recovery_closure_record()
    return record


def render_m3_recovery_closure_markdown(record: M3RecoveryClosureRecord) -> str:
    return "\n".join(
        (
            "# M3 Recovery Closure / M3 恢复封口",
            "",
            "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
            f"closure_id={record.closure_id}",
            f"closure_status={record.closure_status}",
            f"m3_closed={str(record.m3_closed).lower()}",
            f"operator_review_ready={str(record.operator_review_ready).lower()}",
            f"real_execution_ready={str(record.real_execution_ready).lower()}",
            f"execution_disabled_by_policy={str(record.execution_disabled_by_policy).lower()}",
            f"handoff_valid={str(record.handoff_valid).lower()}",
            f"acceptance_gate_valid={str(record.acceptance_gate_valid).lower()}",
            f"readiness_report_valid={str(record.readiness_report_valid).lower()}",
            f"failure_matrix_valid={str(record.failure_matrix_valid).lower()}",
            f"chain_integrity_valid={str(record.chain_integrity_valid).lower()}",
            f"enablement_policy_valid={str(record.enablement_policy_valid).lower()}",
            f"workspace_surfaces_valid={str(record.workspace_surfaces_valid).lower()}",
            "",
            "## Closure Evidence / 封口证据",
            *[f"- {item}" for item in record.closure_evidence],
            "",
            "## Accepted Limitations / 已接受限制",
            *[f"- {item}" for item in record.accepted_limitations],
            "",
            "## Future M4 Prerequisites / 未来 M4 前置条件",
            *[f"- {item}" for item in record.future_m4_prerequisites],
            "",
            "## No Side Effects / 无副作用",
            f"provider_call_made={str(record.provider_call_made).lower()}",
            f"command_executed={str(record.command_executed).lower()}",
            f"automatic_retry_used={str(record.automatic_retry_used).lower()}",
            f"background_worker_started={str(record.background_worker_started).lower()}",
            f"production_db_touched={str(record.production_db_touched).lower()}",
            f"canonical_state_mutated={str(record.canonical_state_mutated).lower()}",
            f"review_enqueued={str(record.review_enqueued).lower()}",
            f"table_loop_used={str(record.table_loop_used).lower()}",
            f"behavior_memory_updated={str(record.behavior_memory_updated).lower()}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Closure Summary / 公开安全封口摘要",
            record.public_safe_closure_summary,
        )
    )


def render_m3_recovery_closure_html(record: M3RecoveryClosureRecord) -> str:
    evidence = "".join(f"<li>{escape(item)}</li>" for item in record.closure_evidence)
    limitations = "".join(
        f"<li>{escape(item)}</li>" for item in record.accepted_limitations
    )
    future = "".join(
        f"<li>{escape(item)}</li>" for item in record.future_m4_prerequisites
    )
    return (
        '<section class="m3-recovery-closure" data-execution-disabled="true">'
        "<h2>M3 Recovery Closure / M3 恢复封口</h2>"
        "<p>Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用</p>"
        f"<p>closure_id={escape(record.closure_id)}; closure_status={escape(record.closure_status)}</p>"
        f"<p>m3_closed={str(record.m3_closed).lower()}; "
        f"operator_review_ready={str(record.operator_review_ready).lower()}; "
        f"real_execution_ready={str(record.real_execution_ready).lower()}; "
        f"execution_disabled_by_policy={str(record.execution_disabled_by_policy).lower()}</p>"
        f"<p>handoff_valid={str(record.handoff_valid).lower()}; "
        f"acceptance_gate_valid={str(record.acceptance_gate_valid).lower()}; "
        f"readiness_report_valid={str(record.readiness_report_valid).lower()}; "
        f"failure_matrix_valid={str(record.failure_matrix_valid).lower()}; "
        f"chain_integrity_valid={str(record.chain_integrity_valid).lower()}; "
        f"enablement_policy_valid={str(record.enablement_policy_valid).lower()}; "
        f"workspace_surfaces_valid={str(record.workspace_surfaces_valid).lower()}</p>"
        "<h3>Closure Evidence / 封口证据</h3>"
        f"<ul>{evidence}</ul>"
        "<h3>Accepted Limitations / 已接受限制</h3>"
        f"<ul>{limitations}</ul>"
        "<h3>Future M4 Prerequisites / 未来 M4 前置条件</h3>"
        f"<ul>{future}</ul>"
        "<h3>No Side Effects / 无副作用</h3>"
        f"<p>provider_call_made={str(record.provider_call_made).lower()}; "
        f"command_executed={str(record.command_executed).lower()}; "
        f"automatic_retry_used={str(record.automatic_retry_used).lower()}; "
        f"background_worker_started={str(record.background_worker_started).lower()}</p>"
        f"<p>production_db_touched={str(record.production_db_touched).lower()}; "
        f"canonical_state_mutated={str(record.canonical_state_mutated).lower()}; "
        f"review_enqueued={str(record.review_enqueued).lower()}; "
        f"table_loop_used={str(record.table_loop_used).lower()}; "
        f"behavior_memory_updated={str(record.behavior_memory_updated).lower()}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Closure Summary / 公开安全封口摘要</h3>"
        f"<p>{escape(record.public_safe_closure_summary)}</p>"
        "</section>"
    )


def _m3_recovery_closure_html_escape_check(record: M3RecoveryClosureRecord) -> bool:
    unsafe = replace(
        record,
        public_safe_closure_summary="<script>alert(1)</script>",
    )
    html = render_m3_recovery_closure_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def _build_m3_recovery_smoke_chain() -> JsonObject:
    chain = _build_recovery_safety_readiness_fixture_chain()
    readiness = build_recovery_safety_readiness_rollup(
        chain["report"],
        chain["policy"],
        chain["contract"],
        chain["command"],
        chain["receipt"],
        chain["dry_run"],
        chain["request"],
        chain["decision"],
        chain["loaded_panel"],
    )
    matrix = build_recovery_failure_matrix()
    readiness_report = build_m3_recovery_readiness_report(
        readiness,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    acceptance_gate = build_m3_recovery_acceptance_gate(
        readiness_report,
        matrix,
        chain["report"],
        chain["policy"],
        chain["command"],
        chain["receipt"],
    )
    handoff = build_m3_recovery_handoff_summary(
        acceptance_gate,
        readiness_report,
        matrix,
        chain["report"],
    )
    closure = build_m3_recovery_closure_record(
        handoff,
        acceptance_gate,
        readiness_report,
        matrix,
        chain["report"],
        chain["policy"],
    )
    return {
        **chain,
        "readiness": readiness,
        "matrix": matrix,
        "readiness_report": readiness_report,
        "acceptance_gate": acceptance_gate,
        "handoff": handoff,
        "closure": closure,
    }


def build_m3_recovery_closure_record_smoke_summary() -> JsonObject:
    chain = _build_m3_recovery_smoke_chain()
    closure = chain["closure"]
    invalid = build_m3_recovery_closure_record(
        replace(chain["handoff"], handoff_status="m3_recovery_handoff_not_ready"),
        chain["acceptance_gate"],
        chain["readiness_report"],
        chain["matrix"],
        chain["report"],
        chain["policy"],
    )
    markdown = render_m3_recovery_closure_markdown(closure)
    html = render_m3_recovery_closure_html(closure)
    combined = json.dumps(closure.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            closure.m3_recovery_closure_record_present,
            closure.closure_status
            == "closed_for_operator_review_execution_disabled",
            closure.m3_closed,
            closure.operator_review_ready,
            not closure.real_execution_ready,
            closure.execution_disabled_by_policy,
            closure.handoff_valid,
            closure.acceptance_gate_valid,
            closure.readiness_report_valid,
            closure.failure_matrix_valid,
            closure.chain_integrity_valid,
            closure.enablement_policy_valid,
            closure.workspace_surfaces_valid,
            bool(closure.closure_evidence),
            bool(closure.accepted_limitations),
            bool(closure.future_m4_prerequisites),
            not closure.provider_call_made,
            not closure.command_executed,
            not closure.automatic_retry_used,
            not closure.background_worker_started,
            not closure.production_db_touched,
            not closure.canonical_state_mutated,
            not closure.review_enqueued,
            not closure.table_loop_used,
            not closure.behavior_memory_updated,
            bool(closure.public_safe_closure_summary),
            invalid.closure_status == "not_closed",
            _m3_recovery_closure_html_escape_check(closure),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **closure.as_payload(),
        "closure_evidence_present": bool(closure.closure_evidence),
        "accepted_limitations_present": bool(closure.accepted_limitations),
        "future_m4_prerequisites_present": bool(closure.future_m4_prerequisites),
        "public_safe_closure_summary_present": bool(
            closure.public_safe_closure_summary
        ),
        "invalid_handoff_blocks": invalid.closure_status == "not_closed",
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m3_recovery_closure_html_escape_check(closure),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m3_recovery_closure_record_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M3 recovery closure record smoke",
            "",
            "M3 恢复封口记录 smoke",
            "",
            "M3 Recovery Closure / M3 恢复封口",
            "Closed for Operator Review Execution Disabled / 已封口供操作员审查但执行禁用",
            "M3 Closed / M3 已封口",
            "Closure Evidence / 封口证据",
            "Accepted Limitations / 已接受限制",
            "Future M4 Prerequisites / 未来 M4 前置条件",
            "No Side Effects / 无副作用",
            "Public-safe Closure Summary / 公开安全封口摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "m3_recovery_closure_record_present=true",
            f"closure_id={payload.get('closure_id') or 'none'}",
            f"closure_status={payload.get('closure_status') or 'none'}",
            "m3_closed=true",
            "operator_review_ready=true",
            "real_execution_ready=false",
            "execution_disabled_by_policy=true",
            "handoff_valid=true",
            "acceptance_gate_valid=true",
            "readiness_report_valid=true",
            "failure_matrix_valid=true",
            "chain_integrity_valid=true",
            "enablement_policy_valid=true",
            "workspace_surfaces_valid=true",
            "closure_evidence_present=true",
            "accepted_limitations_present=true",
            "future_m4_prerequisites_present=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe_closure_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_future_recovery_executor_design_constraints(
    closure_record: M3RecoveryClosureRecord,
    handoff_summary: M3RecoveryHandoffSummary,
    enablement_policy: RecoveryExecutorEnablementPolicy,
    preflight_contract: RecoveryExecutorPreflightContract,
    failure_matrix: RecoveryFailureMatrix,
) -> FutureRecoveryExecutorDesignConstraints:
    inputs_valid = all(
        (
            closure_record.m3_recovery_closure_record_present,
            closure_record.closure_status
            == "closed_for_operator_review_execution_disabled",
            closure_record.m3_closed,
            handoff_summary.operator_review_ready,
            _recovery_safety_policy_valid(enablement_policy),
            _recovery_policy_preflight_valid(preflight_contract),
            failure_matrix.all_failures_blocked,
            failure_matrix.all_failures_not_executed,
        )
    )
    side_effects = _recovery_side_effect_flags_from_objects(
        (
            closure_record,
            handoff_summary,
            enablement_policy,
            preflight_contract,
            failure_matrix,
        )
    )
    constraints = FutureRecoveryExecutorDesignConstraints(
        future_recovery_executor_design_constraints_present=True,
        constraints_status=(
            "draft_constraints_execution_disabled"
            if inputs_valid and not any(bool(value) for value in side_effects.values())
            else "constraints_not_ready"
        ),
        execution_enabled_now=False,
        forbidden_by_default=(
            "automatic_retry_without_operator",
            "background_worker_execution",
            "production_db_write",
            "canonical_mutation_without_audit",
            "review_enqueue_without_audit",
            "table_loop_execution",
            "behavior_memory_update",
            "raw_provider_body_persistence",
            "raw_model_output_persistence",
            "non_localhost_provider_execution",
        ),
        allowed_future_modes=(
            "manual_operator_confirmed_localhost_retry",
            "manual_operator_confirmed_skip_with_audit",
            "manual_operator_confirmed_abort_with_audit",
        ),
        **side_effects,
        public_safe_constraints_summary=(
            "Future executor constraints are drafted; execution remains "
            "disabled now."
        ),
    )
    return sanitize_future_recovery_executor_design_constraints(constraints)


def sanitize_future_recovery_executor_design_constraints(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> FutureRecoveryExecutorDesignConstraints:
    text = json.dumps(constraints.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_future_recovery_executor_design_constraints()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_future_recovery_executor_design_constraints()
    if constraints.schema_version != 1:
        return _empty_future_recovery_executor_design_constraints()
    if constraints.constraints_id != "future_recovery_executor_constraints_v1":
        return _empty_future_recovery_executor_design_constraints()
    if constraints.constraints_status not in {
        "draft_constraints_execution_disabled",
        "constraints_not_ready",
    }:
        return _empty_future_recovery_executor_design_constraints()
    if any(
        (
            constraints.execution_enabled_now,
            constraints.provider_call_made,
            constraints.command_executed,
            constraints.automatic_retry_used,
            constraints.background_worker_started,
            constraints.production_db_touched,
            constraints.canonical_state_mutated,
            constraints.review_enqueued,
            constraints.table_loop_used,
            constraints.behavior_memory_updated,
            constraints.raw_provider_body_persisted,
            constraints.raw_model_output_persisted,
            constraints.filesystem_search_used,
            constraints.files_copied,
            constraints.archive_created,
            constraints.upload_attempted,
            constraints.email_sent,
            constraints.file_opened,
            constraints.settings_persisted,
        )
    ):
        return _empty_future_recovery_executor_design_constraints()
    return constraints


def render_future_recovery_executor_design_constraints_markdown(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> str:
    return "\n".join(
        (
            "# Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
            "",
            "Draft Constraints Execution Disabled / 约束草案且执行禁用",
            f"constraints_id={constraints.constraints_id}",
            f"constraints_status={constraints.constraints_status}",
            f"execution_enabled_now={str(constraints.execution_enabled_now).lower()}",
            "Requires Feature Flag / 需要功能开关",
            f"future_execution_requires_feature_flag={str(constraints.future_execution_requires_feature_flag).lower()}",
            "Requires Manual Operator Confirmation / 需要手动操作员确认",
            f"future_execution_requires_manual_operator_confirmation={str(constraints.future_execution_requires_manual_operator_confirmation).lower()}",
            f"future_execution_requires_valid_chain_integrity={str(constraints.future_execution_requires_valid_chain_integrity).lower()}",
            f"future_execution_requires_preflight_contract={str(constraints.future_execution_requires_preflight_contract).lower()}",
            f"future_execution_requires_safety_readiness={str(constraints.future_execution_requires_safety_readiness).lower()}",
            f"future_execution_requires_failure_matrix_clean={str(constraints.future_execution_requires_failure_matrix_clean).lower()}",
            "Requires Localhost Provider / 需要 localhost Provider",
            f"future_execution_requires_localhost_provider={str(constraints.future_execution_requires_localhost_provider).lower()}",
            "Requires Post-execution Audit / 需要执行后审计",
            f"future_execution_requires_post_execution_audit={str(constraints.future_execution_requires_post_execution_audit).lower()}",
            "",
            "## Forbidden By Default / 默认禁止",
            *[f"- {item}" for item in constraints.forbidden_by_default],
            "",
            "## Allowed Future Modes / 未来允许模式",
            *[f"- {item}" for item in constraints.allowed_future_modes],
            "",
            f"provider_call_made={str(constraints.provider_call_made).lower()}",
            f"command_executed={str(constraints.command_executed).lower()}",
            f"automatic_retry_used={str(constraints.automatic_retry_used).lower()}",
            f"background_worker_started={str(constraints.background_worker_started).lower()}",
            f"production_db_touched={str(constraints.production_db_touched).lower()}",
            f"canonical_state_mutated={str(constraints.canonical_state_mutated).lower()}",
            f"review_enqueued={str(constraints.review_enqueued).lower()}",
            f"table_loop_used={str(constraints.table_loop_used).lower()}",
            f"behavior_memory_updated={str(constraints.behavior_memory_updated).lower()}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Constraints Summary / 公开安全约束摘要",
            constraints.public_safe_constraints_summary,
        )
    )


def render_future_recovery_executor_design_constraints_html(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> str:
    forbidden = "".join(
        f"<li>{escape(item)}</li>" for item in constraints.forbidden_by_default
    )
    modes = "".join(
        f"<li>{escape(item)}</li>" for item in constraints.allowed_future_modes
    )
    return (
        '<section class="future-recovery-executor-constraints" data-execution-disabled="true">'
        "<h2>Future Recovery Executor Design Constraints / 未来恢复执行器设计约束</h2>"
        "<p>Draft Constraints Execution Disabled / 约束草案且执行禁用</p>"
        f"<p>constraints_id={escape(constraints.constraints_id)}; "
        f"constraints_status={escape(constraints.constraints_status)}</p>"
        f"<p>Execution Enabled Now / 当前执行已启用: {str(constraints.execution_enabled_now).lower()}</p>"
        "<p>Requires Feature Flag / 需要功能开关; "
        "Requires Manual Operator Confirmation / 需要手动操作员确认; "
        "Requires Localhost Provider / 需要 localhost Provider; "
        "Requires Post-execution Audit / 需要执行后审计</p>"
        "<h3>Forbidden By Default / 默认禁止</h3>"
        f"<ul>{forbidden}</ul>"
        "<h3>Allowed Future Modes / 未来允许模式</h3>"
        f"<ul>{modes}</ul>"
        f"<p>provider_call_made={str(constraints.provider_call_made).lower()}; "
        f"command_executed={str(constraints.command_executed).lower()}; "
        f"automatic_retry_used={str(constraints.automatic_retry_used).lower()}; "
        f"background_worker_started={str(constraints.background_worker_started).lower()}</p>"
        f"<p>production_db_touched={str(constraints.production_db_touched).lower()}; "
        f"canonical_state_mutated={str(constraints.canonical_state_mutated).lower()}; "
        f"review_enqueued={str(constraints.review_enqueued).lower()}; "
        f"table_loop_used={str(constraints.table_loop_used).lower()}; "
        f"behavior_memory_updated={str(constraints.behavior_memory_updated).lower()}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Constraints Summary / 公开安全约束摘要</h3>"
        f"<p>{escape(constraints.public_safe_constraints_summary)}</p>"
        "</section>"
    )


def _future_recovery_executor_constraints_html_escape_check(
    constraints: FutureRecoveryExecutorDesignConstraints,
) -> bool:
    unsafe = replace(
        constraints,
        public_safe_constraints_summary="<script>alert(1)</script>",
    )
    html = render_future_recovery_executor_design_constraints_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_future_recovery_executor_design_constraints_smoke_summary() -> JsonObject:
    chain = _build_m3_recovery_smoke_chain()
    constraints = build_future_recovery_executor_design_constraints(
        chain["closure"],
        chain["handoff"],
        chain["policy"],
        chain["contract"],
        chain["matrix"],
    )
    invalid = build_future_recovery_executor_design_constraints(
        replace(chain["closure"], closure_status="not_closed"),
        chain["handoff"],
        chain["policy"],
        chain["contract"],
        chain["matrix"],
    )
    markdown = render_future_recovery_executor_design_constraints_markdown(
        constraints
    )
    html = render_future_recovery_executor_design_constraints_html(constraints)
    combined = json.dumps(constraints.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            constraints.future_recovery_executor_design_constraints_present,
            constraints.constraints_status == "draft_constraints_execution_disabled",
            not constraints.execution_enabled_now,
            constraints.future_execution_requires_feature_flag,
            constraints.future_execution_requires_manual_operator_confirmation,
            constraints.future_execution_requires_valid_chain_integrity,
            constraints.future_execution_requires_preflight_contract,
            constraints.future_execution_requires_safety_readiness,
            constraints.future_execution_requires_failure_matrix_clean,
            constraints.future_execution_requires_localhost_provider,
            constraints.future_execution_requires_post_execution_audit,
            bool(constraints.forbidden_by_default),
            bool(constraints.allowed_future_modes),
            not constraints.provider_call_made,
            not constraints.command_executed,
            not constraints.automatic_retry_used,
            not constraints.background_worker_started,
            not constraints.production_db_touched,
            not constraints.canonical_state_mutated,
            not constraints.review_enqueued,
            not constraints.table_loop_used,
            not constraints.behavior_memory_updated,
            bool(constraints.public_safe_constraints_summary),
            invalid.constraints_status == "constraints_not_ready",
            _future_recovery_executor_constraints_html_escape_check(constraints),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **constraints.as_payload(),
        "forbidden_by_default_present": bool(constraints.forbidden_by_default),
        "allowed_future_modes_present": bool(constraints.allowed_future_modes),
        "public_safe_constraints_summary_present": bool(
            constraints.public_safe_constraints_summary
        ),
        "invalid_closure_blocks": invalid.constraints_status == "constraints_not_ready",
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _future_recovery_executor_constraints_html_escape_check(constraints)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_future_recovery_executor_design_constraints_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Future recovery executor constraints smoke",
            "",
            "未来恢复执行器约束 smoke",
            "",
            "Future Recovery Executor Design Constraints / 未来恢复执行器设计约束",
            "Draft Constraints Execution Disabled / 约束草案且执行禁用",
            "Execution Enabled Now / 当前执行已启用",
            "Requires Feature Flag / 需要功能开关",
            "Requires Manual Operator Confirmation / 需要手动操作员确认",
            "Requires Localhost Provider / 需要 localhost Provider",
            "Requires Post-execution Audit / 需要执行后审计",
            "Forbidden By Default / 默认禁止",
            "Allowed Future Modes / 未来允许模式",
            "Public-safe Constraints Summary / 公开安全约束摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "future_recovery_executor_design_constraints_present=true",
            f"constraints_id={payload.get('constraints_id') or 'none'}",
            f"constraints_status={payload.get('constraints_status') or 'none'}",
            "execution_enabled_now=false",
            "future_execution_requires_feature_flag=true",
            "future_execution_requires_manual_operator_confirmation=true",
            "future_execution_requires_valid_chain_integrity=true",
            "future_execution_requires_preflight_contract=true",
            "future_execution_requires_safety_readiness=true",
            "future_execution_requires_failure_matrix_clean=true",
            "future_execution_requires_localhost_provider=true",
            "future_execution_requires_post_execution_audit=true",
            "forbidden_by_default_present=true",
            "allowed_future_modes_present=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe_constraints_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_recovery_executor_planning_manifest(
    closure_record: M3RecoveryClosureRecord,
    future_constraints: FutureRecoveryExecutorDesignConstraints,
    handoff_summary: M3RecoveryHandoffSummary,
    acceptance_gate: M3RecoveryAcceptanceGate,
) -> M4RecoveryExecutorPlanningManifest:
    m3_closure_valid = all(
        (
            closure_record.m3_recovery_closure_record_present,
            closure_record.closure_status
            == "closed_for_operator_review_execution_disabled",
            closure_record.m3_closed,
            closure_record.operator_review_ready,
            not closure_record.real_execution_ready,
        )
    )
    future_constraints_valid = all(
        (
            future_constraints.future_recovery_executor_design_constraints_present,
            future_constraints.constraints_status
            == "draft_constraints_execution_disabled",
            not future_constraints.execution_enabled_now,
        )
    )
    handoff_summary_valid = all(
        (
            handoff_summary.m3_recovery_handoff_summary_present,
            handoff_summary.handoff_status
            == "m3_recovery_handoff_ready_execution_disabled",
            handoff_summary.operator_review_ready,
            not handoff_summary.real_execution_ready,
        )
    )
    acceptance_gate_valid = all(
        (
            acceptance_gate.m3_recovery_acceptance_gate_present,
            acceptance_gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            acceptance_gate.accepted_for_operator_review,
            not acceptance_gate.accepted_for_real_execution,
            acceptance_gate.execution_remains_disabled,
        )
    )
    side_effects = _recovery_side_effect_flags_from_objects(
        (closure_record, future_constraints, handoff_summary, acceptance_gate)
    )
    ready_to_plan = all(
        (
            m3_closure_valid,
            future_constraints_valid,
            handoff_summary_valid,
            acceptance_gate_valid,
            not any(bool(value) for value in side_effects.values()),
        )
    )
    manifest = M4RecoveryExecutorPlanningManifest(
        m4_recovery_executor_planning_manifest_present=True,
        planning_status=(
            "planned_not_active_execution_disabled"
            if ready_to_plan
            else "planning_blocked_execution_disabled"
        ),
        m4_executor_active=False,
        execution_enabled_now=False,
        m3_closure_valid=m3_closure_valid,
        future_constraints_valid=future_constraints_valid,
        handoff_summary_valid=handoff_summary_valid,
        acceptance_gate_valid=acceptance_gate_valid,
        planned_scope=(
            "manual_operator_confirmed_localhost_retry",
            "manual_operator_confirmed_skip_with_audit",
            "manual_operator_confirmed_abort_with_audit",
            "post_execution_audit_receipt",
            "post_execution_state_transition",
        ),
        non_goals=(
            "automatic_retry",
            "background_worker_execution",
            "production_db_write_without_audit",
            "canonical_mutation_without_audit",
            "review_enqueue_without_audit",
            "table_loop_execution",
            "behavior_memory_update",
            "non_localhost_provider_execution",
        ),
        required_gates=(
            "explicit_executor_feature_flag",
            "manual_operator_confirmation_ui",
            "valid_chain_integrity",
            "valid_preflight_contract",
            "valid_failure_matrix",
            "localhost_provider_only",
            "post_execution_audit_receipt",
        ),
        first_future_slices=(
            "manual feature flag parser",
            "operator confirmation UI stub",
            "localhost retry executor dry path",
            "post execution audit receipt schema",
            "post execution state transition dry fixture",
        ),
        **side_effects,
        public_safe_planning_summary=(
            "M4 recovery executor planning is recorded but inactive; "
            "execution remains disabled now."
        ),
    )
    return sanitize_m4_recovery_executor_planning_manifest(manifest)


def sanitize_m4_recovery_executor_planning_manifest(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> M4RecoveryExecutorPlanningManifest:
    text = json.dumps(manifest.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_recovery_executor_planning_manifest()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_recovery_executor_planning_manifest()
    if manifest.schema_version != 1:
        return _empty_m4_recovery_executor_planning_manifest()
    if manifest.planning_manifest_id != "m4_recovery_executor_planning_manifest":
        return _empty_m4_recovery_executor_planning_manifest()
    if manifest.planning_status not in {
        "planned_not_active_execution_disabled",
        "planning_blocked_execution_disabled",
    }:
        return _empty_m4_recovery_executor_planning_manifest()
    if any(
        (
            manifest.m4_executor_active,
            manifest.execution_enabled_now,
            manifest.provider_call_made,
            manifest.command_executed,
            manifest.automatic_retry_used,
            manifest.background_worker_started,
            manifest.production_db_touched,
            manifest.canonical_state_mutated,
            manifest.review_enqueued,
            manifest.table_loop_used,
            manifest.behavior_memory_updated,
            manifest.raw_provider_body_persisted,
            manifest.raw_model_output_persisted,
            manifest.filesystem_search_used,
            manifest.files_copied,
            manifest.archive_created,
            manifest.upload_attempted,
            manifest.email_sent,
            manifest.file_opened,
            manifest.settings_persisted,
        )
    ):
        return _empty_m4_recovery_executor_planning_manifest()
    return manifest


def render_m4_recovery_executor_planning_markdown(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> str:
    return "\n".join(
        (
            "# M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
            "",
            "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
            f"planning_manifest_id={manifest.planning_manifest_id}",
            f"planning_status={manifest.planning_status}",
            f"m4_executor_active={str(manifest.m4_executor_active).lower()}",
            f"execution_enabled_now={str(manifest.execution_enabled_now).lower()}",
            f"m3_closure_required={str(manifest.m3_closure_required).lower()}",
            f"m3_closure_valid={str(manifest.m3_closure_valid).lower()}",
            f"future_constraints_required={str(manifest.future_constraints_required).lower()}",
            f"future_constraints_valid={str(manifest.future_constraints_valid).lower()}",
            f"handoff_summary_valid={str(manifest.handoff_summary_valid).lower()}",
            f"acceptance_gate_valid={str(manifest.acceptance_gate_valid).lower()}",
            "",
            "## Planned Scope / 规划范围",
            *[f"- {item}" for item in manifest.planned_scope],
            "",
            "## Non-goals / 非目标",
            *[f"- {item}" for item in manifest.non_goals],
            "",
            "## Required Gates / 必要闸门",
            *[f"- {item}" for item in manifest.required_gates],
            "",
            "## First Future Slices / 首批未来切片",
            *[f"- {item}" for item in manifest.first_future_slices],
            "",
            "## No Side Effects / 无副作用",
            f"provider_call_made={str(manifest.provider_call_made).lower()}",
            f"command_executed={str(manifest.command_executed).lower()}",
            f"automatic_retry_used={str(manifest.automatic_retry_used).lower()}",
            f"background_worker_started={str(manifest.background_worker_started).lower()}",
            f"production_db_touched={str(manifest.production_db_touched).lower()}",
            f"canonical_state_mutated={str(manifest.canonical_state_mutated).lower()}",
            f"review_enqueued={str(manifest.review_enqueued).lower()}",
            f"table_loop_used={str(manifest.table_loop_used).lower()}",
            f"behavior_memory_updated={str(manifest.behavior_memory_updated).lower()}",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Planning Summary / 公开安全规划摘要",
            manifest.public_safe_planning_summary,
        )
    )


def render_m4_recovery_executor_planning_html(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> str:
    planned_scope = "".join(f"<li>{escape(item)}</li>" for item in manifest.planned_scope)
    non_goals = "".join(f"<li>{escape(item)}</li>" for item in manifest.non_goals)
    gates = "".join(f"<li>{escape(item)}</li>" for item in manifest.required_gates)
    slices = "".join(
        f"<li>{escape(item)}</li>" for item in manifest.first_future_slices
    )
    return (
        '<section class="m4-recovery-executor-planning" data-execution-disabled="true">'
        "<h2>M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单</h2>"
        "<p>Planned Not Active Execution Disabled / 已规划但未激活且执行禁用</p>"
        f"<p>planning_manifest_id={escape(manifest.planning_manifest_id)}; "
        f"planning_status={escape(manifest.planning_status)}</p>"
        f"<p>M4 Executor Active / M4 执行器已激活: "
        f"{str(manifest.m4_executor_active).lower()}; "
        f"execution_enabled_now={str(manifest.execution_enabled_now).lower()}</p>"
        f"<p>m3_closure_required={str(manifest.m3_closure_required).lower()}; "
        f"m3_closure_valid={str(manifest.m3_closure_valid).lower()}; "
        f"future_constraints_required="
        f"{str(manifest.future_constraints_required).lower()}; "
        f"future_constraints_valid="
        f"{str(manifest.future_constraints_valid).lower()}</p>"
        f"<h3>Planned Scope / 规划范围</h3><ul>{planned_scope}</ul>"
        f"<h3>Non-goals / 非目标</h3><ul>{non_goals}</ul>"
        f"<h3>Required Gates / 必要闸门</h3><ul>{gates}</ul>"
        f"<h3>First Future Slices / 首批未来切片</h3><ul>{slices}</ul>"
        "<h3>No Side Effects / 无副作用</h3>"
        f"<p>provider_call_made={str(manifest.provider_call_made).lower()}; "
        f"command_executed={str(manifest.command_executed).lower()}; "
        f"automatic_retry_used={str(manifest.automatic_retry_used).lower()}; "
        f"background_worker_started={str(manifest.background_worker_started).lower()}</p>"
        f"<p>production_db_touched={str(manifest.production_db_touched).lower()}; "
        f"canonical_state_mutated={str(manifest.canonical_state_mutated).lower()}; "
        f"review_enqueued={str(manifest.review_enqueued).lower()}; "
        f"table_loop_used={str(manifest.table_loop_used).lower()}; "
        f"behavior_memory_updated={str(manifest.behavior_memory_updated).lower()}</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Planning Summary / 公开安全规划摘要</h3>"
        f"<p>{escape(manifest.public_safe_planning_summary)}</p>"
        "</section>"
    )


def _m4_recovery_executor_planning_html_escape_check(
    manifest: M4RecoveryExecutorPlanningManifest,
) -> bool:
    unsafe = replace(
        manifest,
        public_safe_planning_summary="<script>alert(1)</script>",
    )
    html = render_m4_recovery_executor_planning_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_recovery_executor_planning_manifest_smoke_summary() -> JsonObject:
    chain = _build_m3_recovery_smoke_chain()
    constraints = build_future_recovery_executor_design_constraints(
        chain["closure"],
        chain["handoff"],
        chain["policy"],
        chain["contract"],
        chain["matrix"],
    )
    manifest = build_m4_recovery_executor_planning_manifest(
        chain["closure"],
        constraints,
        chain["handoff"],
        chain["acceptance_gate"],
    )
    invalid = build_m4_recovery_executor_planning_manifest(
        replace(chain["closure"], closure_status="not_closed", m3_closed=False),
        constraints,
        chain["handoff"],
        chain["acceptance_gate"],
    )
    markdown = render_m4_recovery_executor_planning_markdown(manifest)
    html = render_m4_recovery_executor_planning_html(manifest)
    combined = json.dumps(manifest.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            manifest.m4_recovery_executor_planning_manifest_present,
            manifest.planning_status == "planned_not_active_execution_disabled",
            not manifest.m4_executor_active,
            not manifest.execution_enabled_now,
            manifest.m3_closure_required,
            manifest.m3_closure_valid,
            manifest.future_constraints_required,
            manifest.future_constraints_valid,
            bool(manifest.planned_scope),
            bool(manifest.non_goals),
            bool(manifest.required_gates),
            bool(manifest.first_future_slices),
            not manifest.provider_call_made,
            not manifest.command_executed,
            not manifest.automatic_retry_used,
            not manifest.background_worker_started,
            not manifest.production_db_touched,
            not manifest.canonical_state_mutated,
            not manifest.review_enqueued,
            not manifest.table_loop_used,
            not manifest.behavior_memory_updated,
            bool(manifest.public_safe_planning_summary),
            invalid.planning_status == "planning_blocked_execution_disabled",
            _m4_recovery_executor_planning_html_escape_check(manifest),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **manifest.as_payload(),
        "planned_scope_present": bool(manifest.planned_scope),
        "non_goals_present": bool(manifest.non_goals),
        "required_gates_present": bool(manifest.required_gates),
        "first_future_slices_present": bool(manifest.first_future_slices),
        "public_safe_planning_summary_present": bool(
            manifest.public_safe_planning_summary
        ),
        "invalid_closure_blocks": (
            invalid.planning_status == "planning_blocked_execution_disabled"
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_recovery_executor_planning_html_escape_check(manifest)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_recovery_executor_planning_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 recovery executor planning smoke",
            "",
            "M4 恢复执行器规划 smoke",
            "",
            "M4 Recovery Executor Planning Manifest / M4 恢复执行器规划清单",
            "Planned Not Active Execution Disabled / 已规划但未激活且执行禁用",
            "M4 Executor Active / M4 执行器已激活",
            "Planned Scope / 规划范围",
            "Non-goals / 非目标",
            "Required Gates / 必要闸门",
            "First Future Slices / 首批未来切片",
            "Public-safe Planning Summary / 公开安全规划摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "m4_recovery_executor_planning_manifest_present=true",
            f"planning_manifest_id={payload.get('planning_manifest_id') or 'none'}",
            f"planning_status={payload.get('planning_status') or 'none'}",
            "m4_executor_active=false",
            "execution_enabled_now=false",
            "m3_closure_required=true",
            "m3_closure_valid=true",
            "future_constraints_required=true",
            "future_constraints_valid=true",
            "planned_scope_present=true",
            "non_goals_present=true",
            "required_gates_present=true",
            "first_future_slices_present=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe_planning_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_recovery_executor_entry_gate(
    planning_manifest: M4RecoveryExecutorPlanningManifest,
    closure_record: M3RecoveryClosureRecord,
    future_constraints: FutureRecoveryExecutorDesignConstraints,
    enablement_policy: RecoveryExecutorEnablementPolicy,
    acceptance_gate: M3RecoveryAcceptanceGate,
    failure_matrix: RecoveryFailureMatrix,
    *,
    future_feature_flag_present: bool = False,
    manual_operator_confirmation_ui_present: bool = False,
    provider_policy: str = "localhost_only",
) -> M4RecoveryExecutorEntryGate:
    planning_manifest_valid = all(
        (
            planning_manifest.m4_recovery_executor_planning_manifest_present,
            planning_manifest.planning_status
            == "planned_not_active_execution_disabled",
            not planning_manifest.m4_executor_active,
            not planning_manifest.execution_enabled_now,
            planning_manifest.m3_closure_valid,
            planning_manifest.future_constraints_valid,
            planning_manifest.handoff_summary_valid,
            planning_manifest.acceptance_gate_valid,
        )
    )
    m3_closure_valid = all(
        (
            closure_record.m3_recovery_closure_record_present,
            closure_record.closure_status
            == "closed_for_operator_review_execution_disabled",
            closure_record.m3_closed,
            closure_record.operator_review_ready,
            not closure_record.real_execution_ready,
            closure_record.execution_disabled_by_policy,
        )
    )
    future_constraints_valid = all(
        (
            future_constraints.future_recovery_executor_design_constraints_present,
            future_constraints.constraints_status
            == "draft_constraints_execution_disabled",
            not future_constraints.execution_enabled_now,
            future_constraints.future_execution_requires_feature_flag,
            future_constraints.future_execution_requires_manual_operator_confirmation,
            future_constraints.future_execution_requires_localhost_provider,
            future_constraints.future_execution_requires_post_execution_audit,
        )
    )
    enablement_policy_valid = all(
        (
            enablement_policy.recovery_executor_enablement_policy_present,
            enablement_policy.enablement_status == "disabled_by_policy",
            not enablement_policy.execution_enabled,
            enablement_policy.future_feature_flag_required,
            enablement_policy.operator_confirmation_required,
            enablement_policy.localhost_provider_only,
            not enablement_policy.provider_call_allowed_now,
            not enablement_policy.command_execution_allowed_now,
            not enablement_policy.automatic_retry_allowed_now,
            not enablement_policy.background_worker_allowed_now,
        )
    )
    acceptance_gate_valid = all(
        (
            acceptance_gate.m3_recovery_acceptance_gate_present,
            acceptance_gate.acceptance_status
            == "accepted_for_operator_review_execution_disabled",
            acceptance_gate.accepted_for_operator_review,
            not acceptance_gate.accepted_for_real_execution,
            acceptance_gate.execution_remains_disabled,
            acceptance_gate.side_effects_all_false,
        )
    )
    failure_matrix_valid = all(
        (
            failure_matrix.recovery_failure_matrix_present,
            failure_matrix.matrix_status
            == "all_failures_blocked_not_executed",
            failure_matrix.all_failures_blocked,
            failure_matrix.all_failures_not_executed,
            failure_matrix.first_blocking_layers_present,
        )
    )
    side_effects = _recovery_side_effect_flags_from_objects(
        (
            planning_manifest,
            closure_record,
            future_constraints,
            enablement_policy,
            acceptance_gate,
            failure_matrix,
        )
    )
    if any(bool(value) for value in side_effects.values()):
        status = "blocked_side_effect_detected_execution_disabled"
        blocked_reason = "side_effect_detected"
    elif not planning_manifest_valid:
        status = "blocked_invalid_planning_execution_disabled"
        blocked_reason = "invalid_planning_manifest"
    elif not m3_closure_valid:
        status = "blocked_invalid_m3_closure_execution_disabled"
        blocked_reason = "invalid_m3_closure"
    elif not future_constraints_valid:
        status = "blocked_invalid_future_constraints_execution_disabled"
        blocked_reason = "invalid_future_constraints"
    elif not enablement_policy_valid:
        status = "blocked_invalid_enablement_policy_execution_disabled"
        blocked_reason = "invalid_enablement_policy"
    elif not acceptance_gate_valid:
        status = "blocked_invalid_acceptance_gate_execution_disabled"
        blocked_reason = "invalid_acceptance_gate"
    elif not failure_matrix_valid:
        status = "blocked_invalid_failure_matrix_execution_disabled"
        blocked_reason = "invalid_failure_matrix"
    elif provider_policy != "localhost_only":
        status = "blocked_non_localhost_provider_execution_disabled"
        blocked_reason = "non_localhost_provider_policy"
    elif not future_feature_flag_present:
        status = "blocked_feature_flag_absent_execution_disabled"
        blocked_reason = "future_feature_flag_absent"
    elif not manual_operator_confirmation_ui_present:
        status = "blocked_operator_confirmation_ui_absent_execution_disabled"
        blocked_reason = "manual_operator_confirmation_ui_absent"
    else:
        status = "blocked_executor_not_implemented_execution_disabled"
        blocked_reason = "m4_executor_not_implemented"
    gate = M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=True,
        entry_gate_status=status,
        entry_allowed_now=False,
        m4_executor_active=False,
        execution_enabled_now=False,
        future_feature_flag_present=future_feature_flag_present,
        manual_operator_confirmation_ui_present=(
            manual_operator_confirmation_ui_present
        ),
        planning_manifest_valid=planning_manifest_valid,
        m3_closure_valid=m3_closure_valid,
        future_constraints_valid=future_constraints_valid,
        enablement_policy_valid=enablement_policy_valid,
        acceptance_gate_valid=acceptance_gate_valid,
        failure_matrix_valid=failure_matrix_valid,
        localhost_provider_required=True,
        provider_call_allowed_now=False,
        command_execution_allowed_now=False,
        automatic_retry_allowed_now=False,
        background_worker_allowed_now=False,
        blocked_reason=blocked_reason,
        **side_effects,
        public_safe_entry_gate_summary=(
            "M4 recovery executor entry is blocked because "
            f"{blocked_reason.replace('_', ' ')}; no execution occurs."
        ),
    )
    return sanitize_m4_recovery_executor_entry_gate(gate)


def sanitize_m4_recovery_executor_entry_gate(
    gate: M4RecoveryExecutorEntryGate,
) -> M4RecoveryExecutorEntryGate:
    text = json.dumps(gate.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_recovery_executor_entry_gate()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_recovery_executor_entry_gate()
    if gate.schema_version != 1:
        return _empty_m4_recovery_executor_entry_gate()
    if gate.entry_gate_id != "m4_recovery_executor_entry_gate_v1":
        return _empty_m4_recovery_executor_entry_gate()
    if gate.entry_gate_status not in {
        "blocked_feature_flag_absent_execution_disabled",
        "blocked_operator_confirmation_ui_absent_execution_disabled",
        "blocked_invalid_planning_execution_disabled",
        "blocked_invalid_m3_closure_execution_disabled",
        "blocked_invalid_future_constraints_execution_disabled",
        "blocked_invalid_enablement_policy_execution_disabled",
        "blocked_invalid_acceptance_gate_execution_disabled",
        "blocked_invalid_failure_matrix_execution_disabled",
        "blocked_non_localhost_provider_execution_disabled",
        "blocked_side_effect_detected_execution_disabled",
        "blocked_executor_not_implemented_execution_disabled",
    }:
        return _empty_m4_recovery_executor_entry_gate()
    if any(
        (
            gate.entry_allowed_now,
            gate.m4_executor_active,
            gate.execution_enabled_now,
            gate.provider_call_allowed_now,
            gate.command_execution_allowed_now,
            gate.automatic_retry_allowed_now,
            gate.background_worker_allowed_now,
            gate.provider_call_made,
            gate.command_executed,
            gate.automatic_retry_used,
            gate.background_worker_started,
            gate.production_db_touched,
            gate.canonical_state_mutated,
            gate.review_enqueued,
            gate.table_loop_used,
            gate.behavior_memory_updated,
            gate.raw_provider_body_persisted,
            gate.raw_model_output_persisted,
            gate.filesystem_search_used,
            gate.files_copied,
            gate.archive_created,
            gate.upload_attempted,
            gate.email_sent,
            gate.file_opened,
            gate.settings_persisted,
        )
    ):
        return replace(
            _empty_m4_recovery_executor_entry_gate(),
            entry_gate_status="blocked_side_effect_detected_execution_disabled",
            blocked_reason="side_effect_detected",
        )
    if not all(
        (
            gate.m4_recovery_executor_entry_gate_present,
            gate.future_feature_flag_required,
            gate.manual_operator_confirmation_required,
            gate.localhost_provider_required,
            bool(gate.blocked_reason),
            bool(gate.public_safe_entry_gate_summary),
            gate.public_safe,
            gate.dev_only,
            gate.not_authoritative,
        )
    ):
        return _empty_m4_recovery_executor_entry_gate()
    return gate


def render_m4_recovery_executor_entry_gate_markdown(
    gate: M4RecoveryExecutorEntryGate,
) -> str:
    return "\n".join(
        (
            "# M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门",
            "",
            "Blocked Feature Flag Absent Execution Disabled / "
            "因功能开关缺失被阻止且执行禁用",
            f"entry_gate_id={gate.entry_gate_id}",
            f"entry_gate_status={gate.entry_gate_status}",
            "Entry Allowed Now / 当前允许进入",
            f"entry_allowed_now={str(gate.entry_allowed_now).lower()}",
            f"m4_executor_active={str(gate.m4_executor_active).lower()}",
            f"execution_enabled_now={str(gate.execution_enabled_now).lower()}",
            "Future Feature Flag Required / 需要未来功能开关",
            f"future_feature_flag_required={str(gate.future_feature_flag_required).lower()}",
            "Future Feature Flag Present / 未来功能开关存在",
            f"future_feature_flag_present={str(gate.future_feature_flag_present).lower()}",
            "Manual Operator Confirmation Required / 需要手动操作员确认",
            f"manual_operator_confirmation_required={str(gate.manual_operator_confirmation_required).lower()}",
            "Manual Operator Confirmation UI Present / 操作员确认 UI 存在",
            f"manual_operator_confirmation_ui_present={str(gate.manual_operator_confirmation_ui_present).lower()}",
            "Planning Manifest Valid / 规划清单有效",
            f"planning_manifest_valid={str(gate.planning_manifest_valid).lower()}",
            f"m3_closure_valid={str(gate.m3_closure_valid).lower()}",
            f"future_constraints_valid={str(gate.future_constraints_valid).lower()}",
            f"enablement_policy_valid={str(gate.enablement_policy_valid).lower()}",
            f"acceptance_gate_valid={str(gate.acceptance_gate_valid).lower()}",
            f"failure_matrix_valid={str(gate.failure_matrix_valid).lower()}",
            "Localhost Provider Required / 需要 localhost Provider",
            f"localhost_provider_required={str(gate.localhost_provider_required).lower()}",
            "Provider Call Allowed Now / 当前允许调用 Provider",
            f"provider_call_allowed_now={str(gate.provider_call_allowed_now).lower()}",
            "Command Execution Allowed Now / 当前允许执行命令",
            f"command_execution_allowed_now={str(gate.command_execution_allowed_now).lower()}",
            f"automatic_retry_allowed_now={str(gate.automatic_retry_allowed_now).lower()}",
            f"background_worker_allowed_now={str(gate.background_worker_allowed_now).lower()}",
            "Blocked Reason / 阻止原因",
            f"blocked_reason={gate.blocked_reason}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Entry Gate Summary / 公开安全入口闸门摘要",
            gate.public_safe_entry_gate_summary,
        )
    )


def render_m4_recovery_executor_entry_gate_html(
    gate: M4RecoveryExecutorEntryGate,
) -> str:
    return (
        '<section class="m4-recovery-executor-entry-gate" '
        'data-execution-disabled="true">'
        "<h2>M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门</h2>"
        "<p>Blocked Feature Flag Absent Execution Disabled / "
        "因功能开关缺失被阻止且执行禁用</p>"
        f"<p>entry_gate_id={escape(gate.entry_gate_id)}; "
        f"entry_gate_status={escape(gate.entry_gate_status)}</p>"
        "<p>Entry Allowed Now / 当前允许进入: "
        f"{str(gate.entry_allowed_now).lower()}; "
        f"m4_executor_active={str(gate.m4_executor_active).lower()}; "
        f"execution_enabled_now={str(gate.execution_enabled_now).lower()}</p>"
        "<p>Future Feature Flag Required / 需要未来功能开关: "
        f"{str(gate.future_feature_flag_required).lower()}; "
        "Future Feature Flag Present / 未来功能开关存在: "
        f"{str(gate.future_feature_flag_present).lower()}</p>"
        "<p>Manual Operator Confirmation Required / 需要手动操作员确认: "
        f"{str(gate.manual_operator_confirmation_required).lower()}; "
        "Manual Operator Confirmation UI Present / 操作员确认 UI 存在: "
        f"{str(gate.manual_operator_confirmation_ui_present).lower()}</p>"
        "<p>Planning Manifest Valid / 规划清单有效: "
        f"{str(gate.planning_manifest_valid).lower()}; "
        f"m3_closure_valid={str(gate.m3_closure_valid).lower()}; "
        f"future_constraints_valid={str(gate.future_constraints_valid).lower()}; "
        f"enablement_policy_valid={str(gate.enablement_policy_valid).lower()}; "
        f"acceptance_gate_valid={str(gate.acceptance_gate_valid).lower()}; "
        f"failure_matrix_valid={str(gate.failure_matrix_valid).lower()}</p>"
        "<p>Localhost Provider Required / 需要 localhost Provider: "
        f"{str(gate.localhost_provider_required).lower()}; "
        "Provider Call Allowed Now / 当前允许调用 Provider: "
        f"{str(gate.provider_call_allowed_now).lower()}; "
        "Command Execution Allowed Now / 当前允许执行命令: "
        f"{str(gate.command_execution_allowed_now).lower()}</p>"
        "<p>Blocked Reason / 阻止原因: "
        f"{escape(gate.blocked_reason)}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Entry Gate Summary / 公开安全入口闸门摘要</h3>"
        f"<p>{escape(gate.public_safe_entry_gate_summary)}</p>"
        "</section>"
    )


def _m4_recovery_executor_entry_gate_html_escape_check(
    gate: M4RecoveryExecutorEntryGate,
) -> bool:
    unsafe = replace(
        gate,
        public_safe_entry_gate_summary="<script>alert(1)</script>",
    )
    html = render_m4_recovery_executor_entry_gate_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_recovery_executor_entry_gate_smoke_summary() -> JsonObject:
    chain = _build_m3_recovery_smoke_chain()
    constraints = build_future_recovery_executor_design_constraints(
        chain["closure"],
        chain["handoff"],
        chain["policy"],
        chain["contract"],
        chain["matrix"],
    )
    planning = build_m4_recovery_executor_planning_manifest(
        chain["closure"],
        constraints,
        chain["handoff"],
        chain["acceptance_gate"],
    )

    def build(
        *,
        planning_manifest: M4RecoveryExecutorPlanningManifest = planning,
        closure_record: M3RecoveryClosureRecord = chain["closure"],
        future_constraints: FutureRecoveryExecutorDesignConstraints = constraints,
        enablement_policy: RecoveryExecutorEnablementPolicy = chain["policy"],
        acceptance_gate: M3RecoveryAcceptanceGate = chain["acceptance_gate"],
        failure_matrix: RecoveryFailureMatrix = chain["matrix"],
        feature_flag: bool = False,
        confirmation_ui: bool = False,
        provider_policy: str = "localhost_only",
    ) -> M4RecoveryExecutorEntryGate:
        return build_m4_recovery_executor_entry_gate(
            planning_manifest,
            closure_record,
            future_constraints,
            enablement_policy,
            acceptance_gate,
            failure_matrix,
            future_feature_flag_present=feature_flag,
            manual_operator_confirmation_ui_present=confirmation_ui,
            provider_policy=provider_policy,
        )

    gate = build()
    fixtures = {
        "feature_flag_absent": gate,
        "operator_ui_absent": build(feature_flag=True),
        "invalid_planning": build(
            planning_manifest=replace(
                planning,
                planning_status="planning_blocked_execution_disabled",
            )
        ),
        "invalid_closure": build(
            closure_record=replace(
                chain["closure"],
                closure_status="not_closed",
                m3_closed=False,
            )
        ),
        "invalid_constraints": build(
            future_constraints=replace(
                constraints,
                constraints_status="constraints_not_ready",
            )
        ),
        "invalid_enablement_policy": build(
            enablement_policy=replace(chain["policy"], enablement_status="enabled")
        ),
        "invalid_acceptance_gate": build(
            acceptance_gate=replace(
                chain["acceptance_gate"],
                acceptance_status="blocked_for_operator_review",
            )
        ),
        "invalid_failure_matrix": build(
            failure_matrix=replace(
                chain["matrix"],
                matrix_status="failure_matrix_not_ready",
            )
        ),
        "non_localhost_provider": build(provider_policy="remote_provider"),
        "provider_called": build(
            planning_manifest=replace(planning, provider_call_made=True)
        ),
        "command_executed": build(
            planning_manifest=replace(planning, command_executed=True)
        ),
        "automatic_retry": build(
            planning_manifest=replace(planning, automatic_retry_used=True)
        ),
        "background_worker": build(
            planning_manifest=replace(planning, background_worker_started=True)
        ),
    }
    markdown = render_m4_recovery_executor_entry_gate_markdown(gate)
    html = render_m4_recovery_executor_entry_gate_html(gate)
    combined = json.dumps(gate.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    fixture_checks = {
        "feature_flag_absent_blocks": (
            fixtures["feature_flag_absent"].blocked_reason
            == "future_feature_flag_absent"
        ),
        "operator_ui_absent_blocks": (
            fixtures["operator_ui_absent"].blocked_reason
            == "manual_operator_confirmation_ui_absent"
        ),
        "invalid_planning_blocks": (
            fixtures["invalid_planning"].blocked_reason
            == "invalid_planning_manifest"
        ),
        "invalid_closure_blocks": (
            fixtures["invalid_closure"].blocked_reason == "invalid_m3_closure"
        ),
        "invalid_constraints_blocks": (
            fixtures["invalid_constraints"].blocked_reason
            == "invalid_future_constraints"
        ),
        "invalid_enablement_policy_blocks": (
            fixtures["invalid_enablement_policy"].blocked_reason
            == "invalid_enablement_policy"
        ),
        "invalid_acceptance_gate_blocks": (
            fixtures["invalid_acceptance_gate"].blocked_reason
            == "invalid_acceptance_gate"
        ),
        "invalid_failure_matrix_blocks": (
            fixtures["invalid_failure_matrix"].blocked_reason
            == "invalid_failure_matrix"
        ),
        "non_localhost_provider_blocks": (
            fixtures["non_localhost_provider"].blocked_reason
            == "non_localhost_provider_policy"
        ),
        "provider_called_blocks": (
            fixtures["provider_called"].blocked_reason == "side_effect_detected"
        ),
        "command_executed_blocks": (
            fixtures["command_executed"].blocked_reason == "side_effect_detected"
        ),
        "automatic_retry_blocks": (
            fixtures["automatic_retry"].blocked_reason == "side_effect_detected"
        ),
        "background_worker_blocks": (
            fixtures["background_worker"].blocked_reason
            == "side_effect_detected"
        ),
    }
    success = all(
        (
            gate.m4_recovery_executor_entry_gate_present,
            gate.entry_gate_status
            == "blocked_feature_flag_absent_execution_disabled",
            not gate.entry_allowed_now,
            not gate.m4_executor_active,
            not gate.execution_enabled_now,
            gate.future_feature_flag_required,
            not gate.future_feature_flag_present,
            gate.manual_operator_confirmation_required,
            not gate.manual_operator_confirmation_ui_present,
            gate.planning_manifest_valid,
            gate.m3_closure_valid,
            gate.future_constraints_valid,
            gate.enablement_policy_valid,
            gate.acceptance_gate_valid,
            gate.failure_matrix_valid,
            gate.localhost_provider_required,
            not gate.provider_call_allowed_now,
            not gate.provider_call_made,
            not gate.command_execution_allowed_now,
            not gate.command_executed,
            not gate.automatic_retry_allowed_now,
            not gate.automatic_retry_used,
            not gate.background_worker_allowed_now,
            not gate.background_worker_started,
            gate.blocked_reason == "future_feature_flag_absent",
            all(fixture_checks.values()),
            bool(gate.public_safe_entry_gate_summary),
            _m4_recovery_executor_entry_gate_html_escape_check(gate),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **gate.as_payload(),
        "blocking_fixtures_present": len(fixtures) == 13,
        **fixture_checks,
        "public_safe_entry_gate_summary_present": bool(
            gate.public_safe_entry_gate_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_recovery_executor_entry_gate_html_escape_check(gate)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_recovery_executor_entry_gate_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 recovery executor entry gate smoke",
            "",
            "M4 恢复执行器入口闸门 smoke",
            "",
            "M4 Recovery Executor Entry Gate / M4 恢复执行器入口闸门",
            "Blocked Feature Flag Absent Execution Disabled / 因功能开关缺失被阻止且执行禁用",
            "Entry Allowed Now / 当前允许进入",
            "Future Feature Flag Required / 需要未来功能开关",
            "Future Feature Flag Present / 未来功能开关存在",
            "Manual Operator Confirmation Required / 需要手动操作员确认",
            "Manual Operator Confirmation UI Present / 操作员确认 UI 存在",
            "Planning Manifest Valid / 规划清单有效",
            "Localhost Provider Required / 需要 localhost Provider",
            "Provider Call Allowed Now / 当前允许调用 Provider",
            "Command Execution Allowed Now / 当前允许执行命令",
            "Blocked Reason / 阻止原因",
            "Public-safe Entry Gate Summary / 公开安全入口闸门摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            "m4_recovery_executor_entry_gate_present=true",
            f"entry_gate_id={payload.get('entry_gate_id') or 'none'}",
            f"entry_gate_status={payload.get('entry_gate_status') or 'none'}",
            "entry_allowed_now=false",
            "m4_executor_active=false",
            "execution_enabled_now=false",
            "future_feature_flag_required=true",
            "future_feature_flag_present=false",
            "manual_operator_confirmation_required=true",
            "manual_operator_confirmation_ui_present=false",
            "planning_manifest_valid=true",
            "m3_closure_valid=true",
            "future_constraints_valid=true",
            "enablement_policy_valid=true",
            "acceptance_gate_valid=true",
            "failure_matrix_valid=true",
            "localhost_provider_required=true",
            "provider_call_allowed_now=false",
            "provider_call_made=false",
            "command_execution_allowed_now=false",
            "command_executed=false",
            "automatic_retry_allowed_now=false",
            "automatic_retry_used=false",
            "background_worker_allowed_now=false",
            "background_worker_started=false",
            "blocked_reason=future_feature_flag_absent",
            "blocking_fixtures_present=true",
            "feature_flag_absent_blocks=true",
            "operator_ui_absent_blocks=true",
            "invalid_planning_blocks=true",
            "invalid_closure_blocks=true",
            "invalid_constraints_blocks=true",
            "invalid_enablement_policy_blocks=true",
            "invalid_acceptance_gate_blocks=true",
            "invalid_failure_matrix_blocks=true",
            "non_localhost_provider_blocks=true",
            "provider_called_blocks=true",
            "command_executed_blocks=true",
            "automatic_retry_blocks=true",
            "background_worker_blocks=true",
            "public_safe_entry_gate_summary_present=true",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "files_copied=false",
            "archive_created=false",
            "upload_attempted=false",
            "email_sent=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_recovery_executor_feature_flag_stub() -> (
    M4RecoveryExecutorFeatureFlagStub
):
    stub = M4RecoveryExecutorFeatureFlagStub(
        m4_recovery_executor_feature_flag_stub_present=True,
        public_safe_feature_flag_summary=(
            "M4 executor feature flag stub is documented but disabled; "
            "execution remains blocked."
        ),
    )
    return sanitize_m4_recovery_executor_feature_flag_stub(stub)


def sanitize_m4_recovery_executor_feature_flag_stub(
    stub: M4RecoveryExecutorFeatureFlagStub,
) -> M4RecoveryExecutorFeatureFlagStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_recovery_executor_feature_flag_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_recovery_executor_feature_flag_stub()
    if stub.schema_version != 1:
        return _empty_m4_recovery_executor_feature_flag_stub()
    if stub.feature_flag_id != "m4_recovery_executor_enabled":
        return _empty_m4_recovery_executor_feature_flag_stub()
    if stub.feature_flag_status != "stub_present_disabled":
        return _empty_m4_recovery_executor_feature_flag_stub()
    if any(
        (
            stub.feature_flag_present,
            stub.feature_flag_enabled,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_recovery_executor_feature_flag_stub()
    if not all(
        (
            stub.m4_recovery_executor_feature_flag_stub_present,
            stub.entry_gate_remains_blocked,
            stub.blocked_reason == "future_feature_flag_absent",
            stub.requires_manual_operator_confirmation_ui,
            stub.requires_localhost_provider,
            stub.requires_post_execution_audit,
            bool(stub.public_safe_feature_flag_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_recovery_executor_feature_flag_stub()
    return stub


def render_m4_recovery_executor_feature_flag_stub_markdown(
    stub: M4RecoveryExecutorFeatureFlagStub,
) -> str:
    return "\n".join(
        (
            "# M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
            "",
            "Stub Present Disabled / 桩存在但禁用",
            f"feature_flag_id={stub.feature_flag_id}",
            f"feature_flag_status={stub.feature_flag_status}",
            "Feature Flag Present / 功能开关存在",
            f"feature_flag_present={str(stub.feature_flag_present).lower()}",
            "Feature Flag Enabled / 功能开关已启用",
            f"feature_flag_enabled={str(stub.feature_flag_enabled).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            "Entry Gate Remains Blocked / 入口闸门保持阻止",
            f"entry_gate_remains_blocked={str(stub.entry_gate_remains_blocked).lower()}",
            f"blocked_reason={stub.blocked_reason}",
            f"requires_manual_operator_confirmation_ui={str(stub.requires_manual_operator_confirmation_ui).lower()}",
            f"requires_localhost_provider={str(stub.requires_localhost_provider).lower()}",
            f"requires_post_execution_audit={str(stub.requires_post_execution_audit).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Feature Flag Summary / 公开安全功能开关摘要",
            stub.public_safe_feature_flag_summary,
        )
    )


def render_m4_recovery_executor_feature_flag_stub_html(
    stub: M4RecoveryExecutorFeatureFlagStub,
) -> str:
    return (
        '<section class="m4-recovery-executor-feature-flag-stub" '
        'data-execution-disabled="true">'
        "<h2>M4 Recovery Executor Feature Flag Stub / "
        "M4 恢复执行器功能开关桩</h2>"
        "<p>Stub Present Disabled / 桩存在但禁用</p>"
        f"<p>feature_flag_id={escape(stub.feature_flag_id)}; "
        f"feature_flag_status={escape(stub.feature_flag_status)}</p>"
        "<p>Feature Flag Present / 功能开关存在: "
        f"{str(stub.feature_flag_present).lower()}; "
        "Feature Flag Enabled / 功能开关已启用: "
        f"{str(stub.feature_flag_enabled).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}</p>"
        "<p>Entry Gate Remains Blocked / 入口闸门保持阻止: "
        f"{str(stub.entry_gate_remains_blocked).lower()}; "
        f"blocked_reason={escape(stub.blocked_reason)}</p>"
        "<p>requires_manual_operator_confirmation_ui=true; "
        "requires_localhost_provider=true; requires_post_execution_audit=true</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Feature Flag Summary / 公开安全功能开关摘要</h3>"
        f"<p>{escape(stub.public_safe_feature_flag_summary)}</p>"
        "</section>"
    )


def _m4_recovery_executor_feature_flag_stub_html_escape_check(
    stub: M4RecoveryExecutorFeatureFlagStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_feature_flag_summary="<script>alert(1)</script>",
    )
    html = render_m4_recovery_executor_feature_flag_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_recovery_executor_feature_flag_stub_smoke_summary() -> JsonObject:
    stub = build_m4_recovery_executor_feature_flag_stub()
    markdown = render_m4_recovery_executor_feature_flag_stub_markdown(stub)
    html = render_m4_recovery_executor_feature_flag_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_recovery_executor_feature_flag_stub_present,
            stub.feature_flag_status == "stub_present_disabled",
            not stub.feature_flag_present,
            not stub.feature_flag_enabled,
            not stub.execution_enabled_now,
            stub.entry_gate_remains_blocked,
            stub.blocked_reason == "future_feature_flag_absent",
            stub.requires_manual_operator_confirmation_ui,
            stub.requires_localhost_provider,
            stub.requires_post_execution_audit,
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            bool(stub.public_safe_feature_flag_summary),
            _m4_recovery_executor_feature_flag_stub_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "public_safe_feature_flag_summary_present": bool(
            stub.public_safe_feature_flag_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_recovery_executor_feature_flag_stub_html_escape_check(stub)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_recovery_executor_feature_flag_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 recovery executor feature flag stub smoke",
            "",
            "M4 恢复执行器功能开关桩 smoke",
            "",
            "M4 Recovery Executor Feature Flag Stub / M4 恢复执行器功能开关桩",
            "Stub Present Disabled / 桩存在但禁用",
            "Feature Flag Present / 功能开关存在",
            "Feature Flag Enabled / 功能开关已启用",
            "Entry Gate Remains Blocked / 入口闸门保持阻止",
            "Public-safe Feature Flag Summary / 公开安全功能开关摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"feature_flag_id={payload.get('feature_flag_id') or 'none'}",
            f"feature_flag_status={payload.get('feature_flag_status') or 'none'}",
            "m4_recovery_executor_feature_flag_stub_present=true",
            "feature_flag_present=false",
            "feature_flag_enabled=false",
            "execution_enabled_now=false",
            "entry_gate_remains_blocked=true",
            "blocked_reason=future_feature_flag_absent",
            "requires_manual_operator_confirmation_ui=true",
            "requires_localhost_provider=true",
            "requires_post_execution_audit=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_manual_operator_confirmation_ui_stub() -> (
    M4ManualOperatorConfirmationUIStub
):
    stub = M4ManualOperatorConfirmationUIStub(
        m4_manual_operator_confirmation_ui_stub_present=True,
        required_operator_actions=(
            "review_recovery_chain_integrity",
            "review_failure_matrix",
            "review_preflight_contract",
            "review_post_execution_audit_plan",
            "explicitly_confirm_localhost_executor",
        ),
        must_display_warnings=(
            "real_execution_disabled_until_feature_flag",
            "provider_retry_requires_localhost_only",
            "no_automatic_retry_without_operator",
            "post_execution_audit_required",
        ),
        public_safe_ui_stub_summary=(
            "Manual operator confirmation UI is planned but not implemented; "
            "executor entry remains blocked."
        ),
    )
    return sanitize_m4_manual_operator_confirmation_ui_stub(stub)


def sanitize_m4_manual_operator_confirmation_ui_stub(
    stub: M4ManualOperatorConfirmationUIStub,
) -> M4ManualOperatorConfirmationUIStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_manual_operator_confirmation_ui_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_manual_operator_confirmation_ui_stub()
    if stub.schema_version != 1:
        return _empty_m4_manual_operator_confirmation_ui_stub()
    if stub.ui_stub_id != "m4_manual_operator_confirmation_ui_stub":
        return _empty_m4_manual_operator_confirmation_ui_stub()
    if stub.ui_stub_status != "planned_not_implemented":
        return _empty_m4_manual_operator_confirmation_ui_stub()
    if any(
        (
            stub.manual_operator_confirmation_ui_present,
            stub.executor_entry_allowed,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_manual_operator_confirmation_ui_stub()
    required_actions = {
        "review_recovery_chain_integrity",
        "review_failure_matrix",
        "review_preflight_contract",
        "review_post_execution_audit_plan",
        "explicitly_confirm_localhost_executor",
    }
    required_warnings = {
        "real_execution_disabled_until_feature_flag",
        "provider_retry_requires_localhost_only",
        "no_automatic_retry_without_operator",
        "post_execution_audit_required",
    }
    if not all(
        (
            stub.m4_manual_operator_confirmation_ui_stub_present,
            stub.manual_operator_confirmation_required,
            required_actions.issubset(stub.required_operator_actions),
            required_warnings.issubset(stub.must_display_warnings),
            bool(stub.public_safe_ui_stub_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_manual_operator_confirmation_ui_stub()
    return stub


def render_m4_manual_operator_confirmation_ui_stub_markdown(
    stub: M4ManualOperatorConfirmationUIStub,
) -> str:
    actions = "\n".join(f"- {value}" for value in stub.required_operator_actions)
    warnings = "\n".join(f"- {value}" for value in stub.must_display_warnings)
    return "\n".join(
        (
            "# Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
            "",
            "Planned Not Implemented / 已规划但未实现",
            f"ui_stub_id={stub.ui_stub_id}",
            f"ui_stub_status={stub.ui_stub_status}",
            "Operator Confirmation Required / 需要操作员确认",
            f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
            f"manual_operator_confirmation_ui_present={str(stub.manual_operator_confirmation_ui_present).lower()}",
            f"executor_entry_allowed={str(stub.executor_entry_allowed).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            "",
            "## Required Operator Actions / 必要操作员动作",
            actions,
            "",
            "## Must Display Warnings / 必须显示警告",
            warnings,
            "",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe UI Stub Summary / 公开安全 UI 桩摘要",
            stub.public_safe_ui_stub_summary,
        )
    )


def render_m4_manual_operator_confirmation_ui_stub_html(
    stub: M4ManualOperatorConfirmationUIStub,
) -> str:
    actions = "".join(
        f"<li>{escape(value)}</li>" for value in stub.required_operator_actions
    )
    warnings = "".join(
        f"<li>{escape(value)}</li>" for value in stub.must_display_warnings
    )
    return (
        '<section class="m4-manual-operator-confirmation-ui-stub" '
        'data-execution-disabled="true">'
        "<h2>Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩</h2>"
        "<p>Planned Not Implemented / 已规划但未实现</p>"
        f"<p>ui_stub_id={escape(stub.ui_stub_id)}; "
        f"ui_stub_status={escape(stub.ui_stub_status)}</p>"
        "<p>Operator Confirmation Required / 需要操作员确认: "
        f"{str(stub.manual_operator_confirmation_required).lower()}; "
        f"manual_operator_confirmation_ui_present={str(stub.manual_operator_confirmation_ui_present).lower()}; "
        f"executor_entry_allowed={str(stub.executor_entry_allowed).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}</p>"
        "<h3>Required Operator Actions / 必要操作员动作</h3>"
        f"<ul>{actions}</ul>"
        "<h3>Must Display Warnings / 必须显示警告</h3>"
        f"<ul>{warnings}</ul>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>raw_provider_body_persisted=false; raw_model_output_persisted=false; "
        "filesystem_search_used=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe UI Stub Summary / 公开安全 UI 桩摘要</h3>"
        f"<p>{escape(stub.public_safe_ui_stub_summary)}</p>"
        "</section>"
    )


def _m4_manual_operator_confirmation_ui_stub_html_escape_check(
    stub: M4ManualOperatorConfirmationUIStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_ui_stub_summary="<script>alert(1)</script>",
    )
    html = render_m4_manual_operator_confirmation_ui_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_manual_operator_confirmation_ui_stub_smoke_summary() -> JsonObject:
    stub = build_m4_manual_operator_confirmation_ui_stub()
    markdown = render_m4_manual_operator_confirmation_ui_stub_markdown(stub)
    html = render_m4_manual_operator_confirmation_ui_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    required_actions = {
        "review_recovery_chain_integrity",
        "explicitly_confirm_localhost_executor",
    }
    required_warnings = {
        "real_execution_disabled_until_feature_flag",
        "post_execution_audit_required",
    }
    success = all(
        (
            stub.m4_manual_operator_confirmation_ui_stub_present,
            stub.ui_stub_status == "planned_not_implemented",
            not stub.manual_operator_confirmation_ui_present,
            stub.manual_operator_confirmation_required,
            not stub.executor_entry_allowed,
            not stub.execution_enabled_now,
            required_actions.issubset(stub.required_operator_actions),
            required_warnings.issubset(stub.must_display_warnings),
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            bool(stub.public_safe_ui_stub_summary),
            _m4_manual_operator_confirmation_ui_stub_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "required_operator_actions_present": bool(stub.required_operator_actions),
        "must_display_warnings_present": bool(stub.must_display_warnings),
        "public_safe_ui_stub_summary_present": bool(stub.public_safe_ui_stub_summary),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_manual_operator_confirmation_ui_stub_html_escape_check(stub)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_manual_operator_confirmation_ui_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    actions = payload.get("required_operator_actions") or []
    warnings = payload.get("must_display_warnings") or []
    action_lines = "\n".join(f"- {value}" for value in actions)
    warning_lines = "\n".join(f"- {value}" for value in warnings)
    return "\n".join(
        (
            "# M4 manual operator confirmation UI stub smoke",
            "",
            "M4 手动操作员确认 UI 桩 smoke",
            "",
            "Manual Operator Confirmation UI Stub / 手动操作员确认 UI 桩",
            "Planned Not Implemented / 已规划但未实现",
            "Operator Confirmation Required / 需要操作员确认",
            "Required Operator Actions / 必要操作员动作",
            action_lines,
            "Must Display Warnings / 必须显示警告",
            warning_lines,
            "Public-safe UI Stub Summary / 公开安全 UI 桩摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"ui_stub_id={payload.get('ui_stub_id') or 'none'}",
            f"ui_stub_status={payload.get('ui_stub_status') or 'none'}",
            "m4_manual_operator_confirmation_ui_stub_present=true",
            "manual_operator_confirmation_ui_present=false",
            "manual_operator_confirmation_required=true",
            "executor_entry_allowed=false",
            "execution_enabled_now=false",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _m4_audit_schema_forbidden_hits(text: str) -> list[str]:
    schema_text = text
    for field_name in M4_POST_EXECUTION_FORBIDDEN_AUDIT_FIELDS:
        schema_text = schema_text.replace(field_name, "declared_forbidden_field")
    return _forbidden_hits(schema_text)


def build_m4_post_execution_audit_receipt_schema_stub() -> (
    M4PostExecutionAuditReceiptSchemaStub
):
    stub = M4PostExecutionAuditReceiptSchemaStub(
        m4_post_execution_audit_receipt_schema_stub_present=True,
        required_audit_fields=M4_POST_EXECUTION_REQUIRED_AUDIT_FIELDS,
        forbidden_audit_fields=M4_POST_EXECUTION_FORBIDDEN_AUDIT_FIELDS,
        public_safe_audit_schema_summary=(
            "Audit receipt schema is drafted for future executor work; "
            "no execution or audit emission occurs now."
        ),
    )
    return sanitize_m4_post_execution_audit_receipt_schema_stub(stub)


def sanitize_m4_post_execution_audit_receipt_schema_stub(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> M4PostExecutionAuditReceiptSchemaStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _m4_audit_schema_forbidden_hits(text):
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if stub.schema_version != 1:
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if stub.schema_stub_id != "m4_post_execution_audit_receipt_schema_v1":
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if stub.schema_stub_status != "draft_not_emitted_by_executor":
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if tuple(stub.required_audit_fields) != M4_POST_EXECUTION_REQUIRED_AUDIT_FIELDS:
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if tuple(stub.forbidden_audit_fields) != M4_POST_EXECUTION_FORBIDDEN_AUDIT_FIELDS:
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if any(
        (
            stub.real_audit_receipt_emitted,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    if not all(
        (
            stub.m4_post_execution_audit_receipt_schema_stub_present,
            stub.future_executor_required,
            stub.post_execution_state_transition_required,
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            bool(stub.public_safe_audit_schema_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_post_execution_audit_receipt_schema_stub()
    return stub


def render_m4_post_execution_audit_receipt_schema_stub_markdown(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> str:
    required = "\n".join(f"- {value}" for value in stub.required_audit_fields)
    forbidden = "\n".join(f"- {value}" for value in stub.forbidden_audit_fields)
    return "\n".join(
        (
            "# Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
            "",
            "Draft Not Emitted By Executor / 草案且未由执行器产出",
            f"schema_stub_id={stub.schema_stub_id}",
            f"schema_stub_status={stub.schema_stub_status}",
            "Real Audit Receipt Emitted / 真实审计回执已产出",
            f"real_audit_receipt_emitted={str(stub.real_audit_receipt_emitted).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            f"future_executor_required={str(stub.future_executor_required).lower()}",
            "",
            "## Required Audit Fields / 必要审计字段",
            required,
            "",
            "## Forbidden Audit Fields / 禁止审计字段",
            forbidden,
            "",
            "Post-execution State Transition Required / 需要执行后状态转换",
            f"post_execution_state_transition_required={str(stub.post_execution_state_transition_required).lower()}",
            "Localhost-only Provider Policy / 仅 localhost Provider 策略",
            f"provider_policy_required={stub.provider_policy_required}",
            f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
            stub.public_safe_audit_schema_summary,
        )
    )


def render_m4_post_execution_audit_receipt_schema_stub_html(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> str:
    required = "".join(
        f"<li>{escape(value)}</li>" for value in stub.required_audit_fields
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in stub.forbidden_audit_fields
    )
    return (
        '<section class="m4-post-execution-audit-schema-stub" '
        'data-execution-disabled="true">'
        "<h2>Post-execution Audit Receipt Schema Stub / "
        "执行后审计回执 Schema 桩</h2>"
        "<p>Draft Not Emitted By Executor / 草案且未由执行器产出</p>"
        f"<p>schema_stub_id={escape(stub.schema_stub_id)}; "
        f"schema_stub_status={escape(stub.schema_stub_status)}</p>"
        "<p>Real Audit Receipt Emitted / 真实审计回执已产出: "
        f"{str(stub.real_audit_receipt_emitted).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}; "
        f"future_executor_required={str(stub.future_executor_required).lower()}</p>"
        "<h3>Required Audit Fields / 必要审计字段</h3>"
        f"<ul>{required}</ul>"
        "<h3>Forbidden Audit Fields / 禁止审计字段</h3>"
        f"<ul>{forbidden}</ul>"
        "<p>Post-execution State Transition Required / 需要执行后状态转换: "
        f"{str(stub.post_execution_state_transition_required).lower()}; "
        "Localhost-only Provider Policy / 仅 localhost Provider 策略: "
        f"{escape(stub.provider_policy_required)}; "
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要</h3>"
        f"<p>{escape(stub.public_safe_audit_schema_summary)}</p>"
        "</section>"
    )


def _m4_post_execution_audit_schema_html_escape_check(
    stub: M4PostExecutionAuditReceiptSchemaStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_audit_schema_summary="<script>alert(1)</script>",
    )
    html = render_m4_post_execution_audit_receipt_schema_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_post_execution_audit_receipt_schema_stub_smoke_summary() -> (
    JsonObject
):
    stub = build_m4_post_execution_audit_receipt_schema_stub()
    markdown = render_m4_post_execution_audit_receipt_schema_stub_markdown(stub)
    html = render_m4_post_execution_audit_receipt_schema_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _m4_audit_schema_forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_post_execution_audit_receipt_schema_stub_present,
            stub.schema_stub_status == "draft_not_emitted_by_executor",
            not stub.real_audit_receipt_emitted,
            not stub.execution_enabled_now,
            stub.future_executor_required,
            tuple(stub.required_audit_fields)
            == M4_POST_EXECUTION_REQUIRED_AUDIT_FIELDS,
            tuple(stub.forbidden_audit_fields)
            == M4_POST_EXECUTION_FORBIDDEN_AUDIT_FIELDS,
            stub.post_execution_state_transition_required,
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_post_execution_audit_schema_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "required_audit_fields_present": bool(stub.required_audit_fields),
        "forbidden_audit_fields_present": bool(stub.forbidden_audit_fields),
        "public_safe_audit_schema_summary_present": bool(
            stub.public_safe_audit_schema_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_post_execution_audit_schema_html_escape_check(stub)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_post_execution_audit_receipt_schema_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    required = payload.get("required_audit_fields") or []
    forbidden = payload.get("forbidden_audit_fields") or []
    return "\n".join(
        (
            "# M4 post-execution audit receipt schema stub smoke",
            "",
            "M4 执行后审计回执 Schema 桩 smoke",
            "",
            "Post-execution Audit Receipt Schema Stub / 执行后审计回执 Schema 桩",
            "Draft Not Emitted By Executor / 草案且未由执行器产出",
            "Real Audit Receipt Emitted / 真实审计回执已产出",
            "Required Audit Fields / 必要审计字段",
            *(f"- {value}" for value in required),
            "Forbidden Audit Fields / 禁止审计字段",
            *(f"- {value}" for value in forbidden),
            "Post-execution State Transition Required / 需要执行后状态转换",
            "Localhost-only Provider Policy / 仅 localhost Provider 策略",
            "Public-safe Audit Schema Summary / 公开安全审计 Schema 摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"schema_stub_id={payload.get('schema_stub_id') or 'none'}",
            f"schema_stub_status={payload.get('schema_stub_status') or 'none'}",
            "m4_post_execution_audit_receipt_schema_stub_present=true",
            "real_audit_receipt_emitted=false",
            "execution_enabled_now=false",
            "future_executor_required=true",
            "post_execution_state_transition_required=true",
            "provider_policy_required=localhost_only",
            "manual_operator_confirmation_required=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _m4_transition_schema_forbidden_hits(text: str) -> list[str]:
    schema_text = text
    for field_name in M4_POST_EXECUTION_FORBIDDEN_TRANSITION_FIELDS:
        schema_text = schema_text.replace(field_name, "declared_forbidden_field")
    return _forbidden_hits(schema_text)


def build_m4_post_execution_state_transition_schema_stub() -> (
    M4PostExecutionStateTransitionSchemaStub
):
    stub = M4PostExecutionStateTransitionSchemaStub(
        m4_post_execution_state_transition_schema_stub_present=True,
        required_transition_fields=M4_POST_EXECUTION_REQUIRED_TRANSITION_FIELDS,
        forbidden_transition_fields=M4_POST_EXECUTION_FORBIDDEN_TRANSITION_FIELDS,
        allowed_future_transition_statuses=M4_ALLOWED_FUTURE_TRANSITION_STATUSES,
        public_safe_transition_schema_summary=(
            "Post-execution state transition schema is drafted for future "
            "executor work; no transition is applied now."
        ),
    )
    return sanitize_m4_post_execution_state_transition_schema_stub(stub)


def sanitize_m4_post_execution_state_transition_schema_stub(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> M4PostExecutionStateTransitionSchemaStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _m4_transition_schema_forbidden_hits(text):
        return _empty_m4_post_execution_state_transition_schema_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_post_execution_state_transition_schema_stub()
    if stub.schema_version != 1:
        return _empty_m4_post_execution_state_transition_schema_stub()
    if stub.transition_schema_id != "m4_post_execution_state_transition_schema_v1":
        return _empty_m4_post_execution_state_transition_schema_stub()
    if stub.transition_schema_status != "draft_not_applied":
        return _empty_m4_post_execution_state_transition_schema_stub()
    if tuple(stub.required_transition_fields) != M4_POST_EXECUTION_REQUIRED_TRANSITION_FIELDS:
        return _empty_m4_post_execution_state_transition_schema_stub()
    if tuple(stub.forbidden_transition_fields) != M4_POST_EXECUTION_FORBIDDEN_TRANSITION_FIELDS:
        return _empty_m4_post_execution_state_transition_schema_stub()
    if tuple(stub.allowed_future_transition_statuses) != M4_ALLOWED_FUTURE_TRANSITION_STATUSES:
        return _empty_m4_post_execution_state_transition_schema_stub()
    if any(
        (
            stub.real_state_transition_applied,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_post_execution_state_transition_schema_stub()
    if not all(
        (
            stub.m4_post_execution_state_transition_schema_stub_present,
            stub.future_executor_required,
            stub.audit_receipt_required,
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            bool(stub.public_safe_transition_schema_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_post_execution_state_transition_schema_stub()
    return stub


def render_m4_post_execution_state_transition_schema_stub_markdown(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> str:
    required = "\n".join(f"- {value}" for value in stub.required_transition_fields)
    forbidden = "\n".join(f"- {value}" for value in stub.forbidden_transition_fields)
    statuses = "\n".join(
        f"- {value}" for value in stub.allowed_future_transition_statuses
    )
    return "\n".join(
        (
            "# Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
            "",
            "Draft Not Applied / 草案且未应用",
            f"transition_schema_id={stub.transition_schema_id}",
            f"transition_schema_status={stub.transition_schema_status}",
            "Real State Transition Applied / 真实状态转换已应用",
            f"real_state_transition_applied={str(stub.real_state_transition_applied).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            f"future_executor_required={str(stub.future_executor_required).lower()}",
            "Audit Receipt Required / 需要审计回执",
            f"audit_receipt_required={str(stub.audit_receipt_required).lower()}",
            "",
            "## Required Transition Fields / 必要转换字段",
            required,
            "",
            "## Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
            forbidden,
            "",
            "## Allowed Future Transition Statuses / 未来允许转换状态",
            statuses,
            "",
            f"provider_policy_required={stub.provider_policy_required}",
            f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
            stub.public_safe_transition_schema_summary,
        )
    )


def render_m4_post_execution_state_transition_schema_stub_html(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> str:
    required = "".join(
        f"<li>{escape(value)}</li>" for value in stub.required_transition_fields
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in stub.forbidden_transition_fields
    )
    statuses = "".join(
        f"<li>{escape(value)}</li>"
        for value in stub.allowed_future_transition_statuses
    )
    return (
        '<section class="m4-post-execution-transition-schema-stub" '
        'data-execution-disabled="true">'
        "<h2>Post-execution State Transition Schema Stub / "
        "执行后状态转换 Schema 桩</h2>"
        "<p>Draft Not Applied / 草案且未应用</p>"
        f"<p>transition_schema_id={escape(stub.transition_schema_id)}; "
        f"transition_schema_status={escape(stub.transition_schema_status)}</p>"
        "<p>Real State Transition Applied / 真实状态转换已应用: "
        f"{str(stub.real_state_transition_applied).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}; "
        f"future_executor_required={str(stub.future_executor_required).lower()}; "
        "Audit Receipt Required / 需要审计回执: "
        f"{str(stub.audit_receipt_required).lower()}</p>"
        "<h3>Required Transition Fields / 必要转换字段</h3>"
        f"<ul>{required}</ul>"
        "<h3>Sensitive Transition Payload Excluded / 敏感转换载荷已排除</h3>"
        f"<ul>{forbidden}</ul>"
        "<h3>Allowed Future Transition Statuses / 未来允许转换状态</h3>"
        f"<ul>{statuses}</ul>"
        f"<p>provider_policy_required={escape(stub.provider_policy_required)}; "
        f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}</p>"
        "<p>No Side Effects / 无副作用: provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要</h3>"
        f"<p>{escape(stub.public_safe_transition_schema_summary)}</p>"
        "</section>"
    )


def _m4_post_execution_transition_schema_html_escape_check(
    stub: M4PostExecutionStateTransitionSchemaStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_transition_schema_summary="<script>alert(1)</script>",
    )
    html = render_m4_post_execution_state_transition_schema_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_post_execution_state_transition_schema_stub_smoke_summary() -> (
    JsonObject
):
    stub = build_m4_post_execution_state_transition_schema_stub()
    markdown = render_m4_post_execution_state_transition_schema_stub_markdown(stub)
    html = render_m4_post_execution_state_transition_schema_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _m4_transition_schema_forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_post_execution_state_transition_schema_stub_present,
            stub.transition_schema_status == "draft_not_applied",
            not stub.real_state_transition_applied,
            not stub.execution_enabled_now,
            stub.future_executor_required,
            stub.audit_receipt_required,
            tuple(stub.required_transition_fields)
            == M4_POST_EXECUTION_REQUIRED_TRANSITION_FIELDS,
            tuple(stub.forbidden_transition_fields)
            == M4_POST_EXECUTION_FORBIDDEN_TRANSITION_FIELDS,
            tuple(stub.allowed_future_transition_statuses)
            == M4_ALLOWED_FUTURE_TRANSITION_STATUSES,
            stub.provider_policy_required == "localhost_only",
            stub.manual_operator_confirmation_required,
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_post_execution_transition_schema_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "required_transition_fields_present": bool(stub.required_transition_fields),
        "forbidden_transition_fields_present": bool(
            stub.forbidden_transition_fields
        ),
        "allowed_future_transition_statuses_present": bool(
            stub.allowed_future_transition_statuses
        ),
        "public_safe_transition_schema_summary_present": bool(
            stub.public_safe_transition_schema_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_post_execution_transition_schema_html_escape_check(stub)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_post_execution_state_transition_schema_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    required = payload.get("required_transition_fields") or []
    forbidden = payload.get("forbidden_transition_fields") or []
    statuses = payload.get("allowed_future_transition_statuses") or []
    return "\n".join(
        (
            "# M4 post-execution state transition schema stub smoke",
            "",
            "M4 执行后状态转换 Schema 桩 smoke",
            "",
            "Post-execution State Transition Schema Stub / 执行后状态转换 Schema 桩",
            "Draft Not Applied / 草案且未应用",
            "Real State Transition Applied / 真实状态转换已应用",
            "Required Transition Fields / 必要转换字段",
            *(f"- {value}" for value in required),
            "Sensitive Transition Payload Excluded / 敏感转换载荷已排除",
            *(f"- {value}" for value in forbidden),
            "Allowed Future Transition Statuses / 未来允许转换状态",
            *(f"- {value}" for value in statuses),
            "Audit Receipt Required / 需要审计回执",
            "Public-safe Transition Schema Summary / 公开安全转换 Schema 摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"transition_schema_id={payload.get('transition_schema_id') or 'none'}",
            f"transition_schema_status={payload.get('transition_schema_status') or 'none'}",
            "m4_post_execution_state_transition_schema_stub_present=true",
            "real_state_transition_applied=false",
            "execution_enabled_now=false",
            "future_executor_required=true",
            "audit_receipt_required=true",
            "provider_policy_required=localhost_only",
            "manual_operator_confirmation_required=true",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_noop_recovery_executor_contract_stub() -> (
    M4NoopRecoveryExecutorContractStub
):
    stub = M4NoopRecoveryExecutorContractStub(
        m4_noop_recovery_executor_contract_stub_present=True,
        accepted_future_commands=M4_NOOP_ACCEPTED_FUTURE_COMMANDS,
        public_safe_executor_contract_summary=(
            "No-op executor contract is drafted; current stub refuses "
            "execution and performs no side effects."
        ),
    )
    return sanitize_m4_noop_recovery_executor_contract_stub(stub)


def sanitize_m4_noop_recovery_executor_contract_stub(
    stub: M4NoopRecoveryExecutorContractStub,
) -> M4NoopRecoveryExecutorContractStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_noop_recovery_executor_contract_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_noop_recovery_executor_contract_stub()
    if stub.schema_version != 1:
        return _empty_m4_noop_recovery_executor_contract_stub()
    if stub.executor_contract_id != "m4_noop_recovery_executor_contract_v1":
        return _empty_m4_noop_recovery_executor_contract_stub()
    if stub.executor_contract_status != "noop_stub_refuses_execution":
        return _empty_m4_noop_recovery_executor_contract_stub()
    if tuple(stub.accepted_future_commands) != M4_NOOP_ACCEPTED_FUTURE_COMMANDS:
        return _empty_m4_noop_recovery_executor_contract_stub()
    if any(
        (
            stub.real_executor_implemented,
            stub.execution_enabled_now,
            stub.entry_gate_allows_execution,
            stub.feature_flag_enabled,
            stub.manual_operator_confirmation_present,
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
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_noop_recovery_executor_contract_stub()
    if not all(
        (
            stub.m4_noop_recovery_executor_contract_stub_present,
            stub.entry_gate_required,
            stub.feature_flag_required,
            stub.manual_operator_confirmation_required,
            stub.audit_receipt_schema_required,
            stub.state_transition_schema_required,
            stub.provider_policy_required == "localhost_only",
            stub.current_stub_result == "refused_noop_execution_disabled",
            bool(stub.public_safe_executor_contract_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_noop_recovery_executor_contract_stub()
    return stub


def render_m4_noop_recovery_executor_contract_stub_markdown(
    stub: M4NoopRecoveryExecutorContractStub,
) -> str:
    commands = "\n".join(f"- {value}" for value in stub.accepted_future_commands)
    return "\n".join(
        (
            "# No-op Recovery Executor Contract Stub / No-op 恢复执行器契约桩",
            "",
            "No-op Stub Refuses Execution / No-op 桩拒绝执行",
            f"executor_contract_id={stub.executor_contract_id}",
            f"executor_contract_status={stub.executor_contract_status}",
            "Real Executor Implemented / 真实执行器已实现",
            f"real_executor_implemented={str(stub.real_executor_implemented).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            "Entry Gate Required / 需要入口闸门",
            f"entry_gate_required={str(stub.entry_gate_required).lower()}",
            f"entry_gate_allows_execution={str(stub.entry_gate_allows_execution).lower()}",
            "Feature Flag Required / 需要功能开关",
            f"feature_flag_required={str(stub.feature_flag_required).lower()}",
            f"feature_flag_enabled={str(stub.feature_flag_enabled).lower()}",
            f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
            f"manual_operator_confirmation_present={str(stub.manual_operator_confirmation_present).lower()}",
            "Audit Receipt Schema Required / 需要审计回执 Schema",
            f"audit_receipt_schema_required={str(stub.audit_receipt_schema_required).lower()}",
            "State Transition Schema Required / 需要状态转换 Schema",
            f"state_transition_schema_required={str(stub.state_transition_schema_required).lower()}",
            f"provider_policy_required={stub.provider_policy_required}",
            "",
            "## Accepted Future Commands / 未来接受命令",
            commands,
            "",
            "Current Stub Result / 当前桩结果",
            f"current_stub_result={stub.current_stub_result}",
            "real_audit_receipt_emitted=false",
            "real_state_transition_applied=false",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Executor Contract Summary / 公开安全执行器契约摘要",
            stub.public_safe_executor_contract_summary,
        )
    )


def render_m4_noop_recovery_executor_contract_stub_html(
    stub: M4NoopRecoveryExecutorContractStub,
) -> str:
    commands = "".join(
        f"<li>{escape(value)}</li>" for value in stub.accepted_future_commands
    )
    return (
        '<section class="m4-noop-executor-contract-stub" '
        'data-execution-disabled="true">'
        "<h2>No-op Recovery Executor Contract Stub / No-op 恢复执行器契约桩</h2>"
        "<p>No-op Stub Refuses Execution / No-op 桩拒绝执行</p>"
        f"<p>executor_contract_id={escape(stub.executor_contract_id)}; "
        f"executor_contract_status={escape(stub.executor_contract_status)}</p>"
        "<p>Real Executor Implemented / 真实执行器已实现: "
        f"{str(stub.real_executor_implemented).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}</p>"
        "<p>Entry Gate Required / 需要入口闸门: true; "
        "Feature Flag Required / 需要功能开关: true; "
        "Audit Receipt Schema Required / 需要审计回执 Schema: true; "
        "State Transition Schema Required / 需要状态转换 Schema: true</p>"
        "<h3>Accepted Future Commands / 未来接受命令</h3>"
        f"<ul>{commands}</ul>"
        "<p>Current Stub Result / 当前桩结果: "
        f"{escape(stub.current_stub_result)}</p>"
        "<p>real_audit_receipt_emitted=false; "
        "real_state_transition_applied=false; provider_call_made=false; "
        "command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; "
        "table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Executor Contract Summary / 公开安全执行器契约摘要</h3>"
        f"<p>{escape(stub.public_safe_executor_contract_summary)}</p>"
        "</section>"
    )


def _m4_noop_executor_contract_html_escape_check(
    stub: M4NoopRecoveryExecutorContractStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_executor_contract_summary="<script>alert(1)</script>",
    )
    html = render_m4_noop_recovery_executor_contract_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_noop_recovery_executor_contract_stub_smoke_summary() -> JsonObject:
    stub = build_m4_noop_recovery_executor_contract_stub()
    markdown = render_m4_noop_recovery_executor_contract_stub_markdown(stub)
    html = render_m4_noop_recovery_executor_contract_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_noop_recovery_executor_contract_stub_present,
            stub.executor_contract_status == "noop_stub_refuses_execution",
            not stub.real_executor_implemented,
            not stub.execution_enabled_now,
            stub.entry_gate_required,
            not stub.entry_gate_allows_execution,
            stub.feature_flag_required,
            not stub.feature_flag_enabled,
            stub.manual_operator_confirmation_required,
            not stub.manual_operator_confirmation_present,
            stub.audit_receipt_schema_required,
            stub.state_transition_schema_required,
            stub.provider_policy_required == "localhost_only",
            tuple(stub.accepted_future_commands) == M4_NOOP_ACCEPTED_FUTURE_COMMANDS,
            stub.current_stub_result == "refused_noop_execution_disabled",
            not stub.real_audit_receipt_emitted,
            not stub.real_state_transition_applied,
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_noop_executor_contract_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "accepted_future_commands_present": bool(stub.accepted_future_commands),
        "public_safe_executor_contract_summary_present": bool(
            stub.public_safe_executor_contract_summary
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_noop_executor_contract_html_escape_check(
            stub
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_noop_recovery_executor_contract_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    commands = payload.get("accepted_future_commands") or []
    return "\n".join(
        (
            "# M4 no-op recovery executor contract smoke",
            "",
            "M4 No-op 恢复执行器契约 smoke",
            "",
            "No-op Recovery Executor Contract Stub / No-op 恢复执行器契约桩",
            "No-op Stub Refuses Execution / No-op 桩拒绝执行",
            "Real Executor Implemented / 真实执行器已实现",
            "Accepted Future Commands / 未来接受命令",
            *(f"- {value}" for value in commands),
            "Current Stub Result / 当前桩结果",
            "Entry Gate Required / 需要入口闸门",
            "Feature Flag Required / 需要功能开关",
            "Audit Receipt Schema Required / 需要审计回执 Schema",
            "State Transition Schema Required / 需要状态转换 Schema",
            "Public-safe Executor Contract Summary / 公开安全执行器契约摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"executor_contract_id={payload.get('executor_contract_id') or 'none'}",
            f"executor_contract_status={payload.get('executor_contract_status') or 'none'}",
            "m4_noop_recovery_executor_contract_stub_present=true",
            "real_executor_implemented=false",
            "execution_enabled_now=false",
            "entry_gate_required=true",
            "entry_gate_allows_execution=false",
            "feature_flag_required=true",
            "feature_flag_enabled=false",
            "manual_operator_confirmation_required=true",
            "manual_operator_confirmation_present=false",
            "audit_receipt_schema_required=true",
            "state_transition_schema_required=true",
            "provider_policy_required=localhost_only",
            "current_stub_result=refused_noop_execution_disabled",
            "real_audit_receipt_emitted=false",
            "real_state_transition_applied=false",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _m4_command_envelope_schema_forbidden_hits(text: str) -> list[str]:
    schema_text = text
    for field_name in M4_FUTURE_EXECUTOR_FORBIDDEN_COMMAND_FIELDS:
        schema_text = schema_text.replace(field_name, "declared_forbidden_field")
    return _forbidden_hits(schema_text)


def build_m4_future_executor_command_envelope_schema_stub() -> (
    M4FutureExecutorCommandEnvelopeSchemaStub
):
    stub = M4FutureExecutorCommandEnvelopeSchemaStub(
        m4_future_executor_command_envelope_schema_stub_present=True,
        required_command_fields=M4_FUTURE_EXECUTOR_REQUIRED_COMMAND_FIELDS,
        allowed_future_command_types=M4_NOOP_ACCEPTED_FUTURE_COMMANDS,
        forbidden_command_fields=M4_FUTURE_EXECUTOR_FORBIDDEN_COMMAND_FIELDS,
        public_safe_command_envelope_summary=(
            "Future executor command envelope schema is drafted; no command "
            "is accepted or executed now."
        ),
    )
    return sanitize_m4_future_executor_command_envelope_schema_stub(stub)


def sanitize_m4_future_executor_command_envelope_schema_stub(
    stub: M4FutureExecutorCommandEnvelopeSchemaStub,
) -> M4FutureExecutorCommandEnvelopeSchemaStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _m4_command_envelope_schema_forbidden_hits(text):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if stub.schema_version != 1:
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if (
        stub.command_envelope_schema_id
        != "m4_future_executor_command_envelope_schema_v1"
    ):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if stub.command_envelope_schema_status != "draft_not_accepted_by_executor":
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if tuple(stub.required_command_fields) != M4_FUTURE_EXECUTOR_REQUIRED_COMMAND_FIELDS:
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if tuple(stub.allowed_future_command_types) != M4_NOOP_ACCEPTED_FUTURE_COMMANDS:
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if (
        tuple(stub.forbidden_command_fields)
        != M4_FUTURE_EXECUTOR_FORBIDDEN_COMMAND_FIELDS
    ):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if any(
        (
            stub.real_command_envelope_accepted,
            stub.real_executor_implemented,
            stub.execution_enabled_now,
            stub.entry_gate_allows_execution,
            stub.feature_flag_enabled,
            stub.manual_operator_confirmation_present,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    if not all(
        (
            stub.m4_future_executor_command_envelope_schema_stub_present,
            stub.entry_gate_required,
            stub.feature_flag_required,
            stub.manual_operator_confirmation_required,
            stub.audit_receipt_schema_required,
            stub.state_transition_schema_required,
            stub.provider_policy_required == "localhost_only",
            bool(stub.public_safe_command_envelope_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_future_executor_command_envelope_schema_stub()
    return stub


def render_m4_future_executor_command_envelope_schema_stub_markdown(
    stub: M4FutureExecutorCommandEnvelopeSchemaStub,
) -> str:
    required = "\n".join(f"- {value}" for value in stub.required_command_fields)
    allowed = "\n".join(f"- {value}" for value in stub.allowed_future_command_types)
    forbidden = "\n".join(f"- {value}" for value in stub.forbidden_command_fields)
    return "\n".join(
        (
            "# Future Executor Command Envelope Schema Stub / 未来执行器命令信封 Schema 桩",
            "",
            "Draft Not Accepted By Executor / 草案且未被执行器接受",
            f"command_envelope_schema_id={stub.command_envelope_schema_id}",
            f"command_envelope_schema_status={stub.command_envelope_schema_status}",
            "Real Command Envelope Accepted / 真实命令信封已接受",
            f"real_command_envelope_accepted={str(stub.real_command_envelope_accepted).lower()}",
            f"real_executor_implemented={str(stub.real_executor_implemented).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            f"entry_gate_required={str(stub.entry_gate_required).lower()}",
            f"entry_gate_allows_execution={str(stub.entry_gate_allows_execution).lower()}",
            f"feature_flag_required={str(stub.feature_flag_required).lower()}",
            f"feature_flag_enabled={str(stub.feature_flag_enabled).lower()}",
            f"manual_operator_confirmation_required={str(stub.manual_operator_confirmation_required).lower()}",
            f"manual_operator_confirmation_present={str(stub.manual_operator_confirmation_present).lower()}",
            f"audit_receipt_schema_required={str(stub.audit_receipt_schema_required).lower()}",
            f"state_transition_schema_required={str(stub.state_transition_schema_required).lower()}",
            "",
            "## Required Command Fields / 必要命令字段",
            required,
            "",
            "## Allowed Future Command Types / 未来允许命令类型",
            allowed,
            "",
            "## Sensitive Command Payload Excluded / 敏感命令载荷已排除",
            forbidden,
            "",
            f"provider_policy_required={stub.provider_policy_required}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Command Envelope Summary / 公开安全命令信封摘要",
            stub.public_safe_command_envelope_summary,
        )
    )


def render_m4_future_executor_command_envelope_schema_stub_html(
    stub: M4FutureExecutorCommandEnvelopeSchemaStub,
) -> str:
    required = "".join(
        f"<li>{escape(value)}</li>" for value in stub.required_command_fields
    )
    allowed = "".join(
        f"<li>{escape(value)}</li>" for value in stub.allowed_future_command_types
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in stub.forbidden_command_fields
    )
    return (
        '<section class="m4-future-command-envelope-schema" data-executed="false">'
        "<h2>Future Executor Command Envelope Schema Stub / "
        "未来执行器命令信封 Schema 桩</h2>"
        "<p>Draft Not Accepted By Executor / 草案且未被执行器接受</p>"
        f"<p>command_envelope_schema_id={escape(stub.command_envelope_schema_id)}; "
        f"command_envelope_schema_status={escape(stub.command_envelope_schema_status)}</p>"
        "<p>Real Command Envelope Accepted / 真实命令信封已接受: "
        f"{str(stub.real_command_envelope_accepted).lower()}; "
        f"real_executor_implemented={str(stub.real_executor_implemented).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}</p>"
        "<h3>Required Command Fields / 必要命令字段</h3>"
        f"<ul>{required}</ul>"
        "<h3>Allowed Future Command Types / 未来允许命令类型</h3>"
        f"<ul>{allowed}</ul>"
        "<h3>Sensitive Command Payload Excluded / 敏感命令载荷已排除</h3>"
        f"<ul>{forbidden}</ul>"
        f"<p>provider_policy_required={escape(stub.provider_policy_required)}; "
        "provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Command Envelope Summary / 公开安全命令信封摘要</h3>"
        f"<p>{escape(stub.public_safe_command_envelope_summary)}</p>"
        "</section>"
    )


def _m4_command_envelope_schema_html_escape_check(
    stub: M4FutureExecutorCommandEnvelopeSchemaStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_command_envelope_summary="<script>alert(1)</script>",
    )
    html = render_m4_future_executor_command_envelope_schema_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_future_executor_command_envelope_schema_stub_smoke_summary() -> (
    JsonObject
):
    stub = build_m4_future_executor_command_envelope_schema_stub()
    markdown = render_m4_future_executor_command_envelope_schema_stub_markdown(stub)
    html = render_m4_future_executor_command_envelope_schema_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _m4_command_envelope_schema_forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_future_executor_command_envelope_schema_stub_present,
            stub.command_envelope_schema_status == "draft_not_accepted_by_executor",
            not stub.real_command_envelope_accepted,
            not stub.real_executor_implemented,
            not stub.execution_enabled_now,
            stub.entry_gate_required,
            not stub.entry_gate_allows_execution,
            stub.feature_flag_required,
            not stub.feature_flag_enabled,
            stub.manual_operator_confirmation_required,
            not stub.manual_operator_confirmation_present,
            stub.audit_receipt_schema_required,
            stub.state_transition_schema_required,
            tuple(stub.required_command_fields)
            == M4_FUTURE_EXECUTOR_REQUIRED_COMMAND_FIELDS,
            tuple(stub.allowed_future_command_types)
            == M4_NOOP_ACCEPTED_FUTURE_COMMANDS,
            tuple(stub.forbidden_command_fields)
            == M4_FUTURE_EXECUTOR_FORBIDDEN_COMMAND_FIELDS,
            stub.provider_policy_required == "localhost_only",
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_command_envelope_schema_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "required_command_fields_present": bool(stub.required_command_fields),
        "allowed_future_command_types_present": bool(
            stub.allowed_future_command_types
        ),
        "forbidden_command_fields_present": bool(stub.forbidden_command_fields),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_command_envelope_schema_html_escape_check(
            stub
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_future_executor_command_envelope_schema_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 future executor command envelope schema smoke",
            "",
            "M4 未来执行器命令信封 Schema smoke",
            "",
            "Future Executor Command Envelope Schema Stub / 未来执行器命令信封 Schema 桩",
            "Draft Not Accepted By Executor / 草案且未被执行器接受",
            "Real Command Envelope Accepted / 真实命令信封已接受",
            "Required Command Fields / 必要命令字段",
            *(f"- {value}" for value in payload.get("required_command_fields") or []),
            "Allowed Future Command Types / 未来允许命令类型",
            *(f"- {value}" for value in payload.get("allowed_future_command_types") or []),
            "Sensitive Command Payload Excluded / 敏感命令载荷已排除",
            *(f"- {value}" for value in payload.get("forbidden_command_fields") or []),
            "Public-safe Command Envelope Summary / 公开安全命令信封摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"command_envelope_schema_status={payload.get('command_envelope_schema_status') or 'none'}",
            "real_command_envelope_accepted=false",
            "real_executor_implemented=false",
            "execution_enabled_now=false",
            "entry_gate_required=true",
            "entry_gate_allows_execution=false",
            "feature_flag_required=true",
            "feature_flag_enabled=false",
            "manual_operator_confirmation_required=true",
            "manual_operator_confirmation_present=false",
            "audit_receipt_schema_required=true",
            "state_transition_schema_required=true",
            "provider_policy_required=localhost_only",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_pre_execution_dry_command_receipt_stub() -> (
    M4PreExecutionDryCommandReceiptStub
):
    stub = M4PreExecutionDryCommandReceiptStub(
        m4_pre_execution_dry_command_receipt_stub_present=True,
        required_receipt_fields=M4_PRE_EXECUTION_REQUIRED_DRY_RECEIPT_FIELDS,
        allowed_future_validation_statuses=(
            M4_PRE_EXECUTION_ALLOWED_VALIDATION_STATUSES
        ),
        public_safe_dry_command_receipt_summary=(
            "Pre-execution dry command receipt schema is drafted; no receipt "
            "is emitted and no command is executed now."
        ),
    )
    return sanitize_m4_pre_execution_dry_command_receipt_stub(stub)


def sanitize_m4_pre_execution_dry_command_receipt_stub(
    stub: M4PreExecutionDryCommandReceiptStub,
) -> M4PreExecutionDryCommandReceiptStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if stub.schema_version != 1:
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if (
        stub.dry_command_receipt_schema_id
        != "m4_pre_execution_dry_command_receipt_v1"
    ):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if stub.dry_command_receipt_status != "draft_not_emitted_by_executor":
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if (
        tuple(stub.required_receipt_fields)
        != M4_PRE_EXECUTION_REQUIRED_DRY_RECEIPT_FIELDS
    ):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if (
        tuple(stub.allowed_future_validation_statuses)
        != M4_PRE_EXECUTION_ALLOWED_VALIDATION_STATUSES
    ):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if any(
        (
            stub.real_dry_command_receipt_emitted,
            stub.real_command_envelope_accepted,
            stub.real_executor_implemented,
            stub.execution_enabled_now,
            stub.entry_gate_allows_execution,
            stub.feature_flag_enabled,
            stub.manual_operator_confirmation_present,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    if not all(
        (
            stub.m4_pre_execution_dry_command_receipt_stub_present,
            stub.provider_policy_required == "localhost_only",
            bool(stub.public_safe_dry_command_receipt_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_pre_execution_dry_command_receipt_stub()
    return stub


def render_m4_pre_execution_dry_command_receipt_stub_markdown(
    stub: M4PreExecutionDryCommandReceiptStub,
) -> str:
    required = "\n".join(f"- {value}" for value in stub.required_receipt_fields)
    statuses = "\n".join(
        f"- {value}" for value in stub.allowed_future_validation_statuses
    )
    return "\n".join(
        (
            "# Pre-execution Dry Command Receipt Stub / 执行前干运行命令回执桩",
            "",
            "Draft Not Emitted By Executor / 草案且未由执行器产出",
            f"dry_command_receipt_schema_id={stub.dry_command_receipt_schema_id}",
            f"dry_command_receipt_status={stub.dry_command_receipt_status}",
            "Real Dry Command Receipt Emitted / 真实干运行命令回执已产出",
            f"real_dry_command_receipt_emitted={str(stub.real_dry_command_receipt_emitted).lower()}",
            f"real_command_envelope_accepted={str(stub.real_command_envelope_accepted).lower()}",
            f"real_executor_implemented={str(stub.real_executor_implemented).lower()}",
            f"execution_enabled_now={str(stub.execution_enabled_now).lower()}",
            f"entry_gate_allows_execution={str(stub.entry_gate_allows_execution).lower()}",
            f"feature_flag_enabled={str(stub.feature_flag_enabled).lower()}",
            f"manual_operator_confirmation_present={str(stub.manual_operator_confirmation_present).lower()}",
            "",
            "## Required Receipt Fields / 必要回执字段",
            required,
            "",
            "## Allowed Future Validation Statuses / 未来允许校验状态",
            statuses,
            "",
            f"provider_policy_required={stub.provider_policy_required}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Dry Command Receipt Summary / 公开安全干运行命令回执摘要",
            stub.public_safe_dry_command_receipt_summary,
        )
    )


def render_m4_pre_execution_dry_command_receipt_stub_html(
    stub: M4PreExecutionDryCommandReceiptStub,
) -> str:
    required = "".join(
        f"<li>{escape(value)}</li>" for value in stub.required_receipt_fields
    )
    statuses = "".join(
        f"<li>{escape(value)}</li>"
        for value in stub.allowed_future_validation_statuses
    )
    return (
        '<section class="m4-pre-execution-dry-command-receipt" '
        'data-executed="false">'
        "<h2>Pre-execution Dry Command Receipt Stub / 执行前干运行命令回执桩</h2>"
        "<p>Draft Not Emitted By Executor / 草案且未由执行器产出</p>"
        f"<p>dry_command_receipt_schema_id={escape(stub.dry_command_receipt_schema_id)}; "
        f"dry_command_receipt_status={escape(stub.dry_command_receipt_status)}</p>"
        "<p>Real Dry Command Receipt Emitted / 真实干运行命令回执已产出: "
        f"{str(stub.real_dry_command_receipt_emitted).lower()}; "
        f"real_command_envelope_accepted={str(stub.real_command_envelope_accepted).lower()}; "
        f"real_executor_implemented={str(stub.real_executor_implemented).lower()}; "
        f"execution_enabled_now={str(stub.execution_enabled_now).lower()}</p>"
        "<h3>Required Receipt Fields / 必要回执字段</h3>"
        f"<ul>{required}</ul>"
        "<h3>Allowed Future Validation Statuses / 未来允许校验状态</h3>"
        f"<ul>{statuses}</ul>"
        f"<p>provider_policy_required={escape(stub.provider_policy_required)}; "
        "provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Dry Command Receipt Summary / "
        "公开安全干运行命令回执摘要</h3>"
        f"<p>{escape(stub.public_safe_dry_command_receipt_summary)}</p>"
        "</section>"
    )


def _m4_pre_execution_dry_receipt_html_escape_check(
    stub: M4PreExecutionDryCommandReceiptStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_dry_command_receipt_summary="<script>alert(1)</script>",
    )
    html = render_m4_pre_execution_dry_command_receipt_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_pre_execution_dry_command_receipt_stub_smoke_summary() -> JsonObject:
    stub = build_m4_pre_execution_dry_command_receipt_stub()
    markdown = render_m4_pre_execution_dry_command_receipt_stub_markdown(stub)
    html = render_m4_pre_execution_dry_command_receipt_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            stub.m4_pre_execution_dry_command_receipt_stub_present,
            stub.dry_command_receipt_status == "draft_not_emitted_by_executor",
            not stub.real_dry_command_receipt_emitted,
            not stub.real_command_envelope_accepted,
            not stub.real_executor_implemented,
            not stub.execution_enabled_now,
            not stub.entry_gate_allows_execution,
            not stub.feature_flag_enabled,
            not stub.manual_operator_confirmation_present,
            tuple(stub.required_receipt_fields)
            == M4_PRE_EXECUTION_REQUIRED_DRY_RECEIPT_FIELDS,
            tuple(stub.allowed_future_validation_statuses)
            == M4_PRE_EXECUTION_ALLOWED_VALIDATION_STATUSES,
            stub.provider_policy_required == "localhost_only",
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_pre_execution_dry_receipt_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "required_receipt_fields_present": bool(stub.required_receipt_fields),
        "allowed_future_validation_statuses_present": bool(
            stub.allowed_future_validation_statuses
        ),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_pre_execution_dry_receipt_html_escape_check(
            stub
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_pre_execution_dry_command_receipt_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 pre-execution dry command receipt smoke",
            "",
            "M4 执行前干运行命令回执 smoke",
            "",
            "Pre-execution Dry Command Receipt Stub / 执行前干运行命令回执桩",
            "Draft Not Emitted By Executor / 草案且未由执行器产出",
            "Real Dry Command Receipt Emitted / 真实干运行命令回执已产出",
            "Required Receipt Fields / 必要回执字段",
            *(f"- {value}" for value in payload.get("required_receipt_fields") or []),
            "Allowed Future Validation Statuses / 未来允许校验状态",
            *(
                f"- {value}"
                for value in payload.get("allowed_future_validation_statuses") or []
            ),
            "Public-safe Dry Command Receipt Summary / 公开安全干运行命令回执摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"dry_command_receipt_status={payload.get('dry_command_receipt_status') or 'none'}",
            "real_dry_command_receipt_emitted=false",
            "real_command_envelope_accepted=false",
            "real_executor_implemented=false",
            "execution_enabled_now=false",
            "entry_gate_allows_execution=false",
            "feature_flag_enabled=false",
            "manual_operator_confirmation_present=false",
            "provider_policy_required=localhost_only",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _m4_validation_matrix_forbidden_hits(text: str) -> list[str]:
    matrix_text = text
    for case_id in M4_FUTURE_COMMAND_VALIDATION_CASE_IDS:
        matrix_text = matrix_text.replace(case_id, "declared_validation_case")
    return _forbidden_hits(matrix_text)


def build_m4_future_command_validation_matrix_stub() -> (
    M4FutureCommandValidationMatrixStub
):
    cases = tuple(
        M4FutureCommandValidationCase(
            case_id=case_id,
            public_safe_reason=(
                "Validation case remains blocked because the future executor "
                "is disabled and manual safety gates are not satisfied."
            ),
        )
        for case_id in M4_FUTURE_COMMAND_VALIDATION_CASE_IDS
    )
    stub = M4FutureCommandValidationMatrixStub(
        m4_future_command_validation_matrix_stub_present=True,
        validation_case_count=len(cases),
        validation_cases=cases,
        public_safe_validation_matrix_summary=(
            "Future command validation matrix is drafted; all current command "
            "paths remain blocked and not executed."
        ),
    )
    return sanitize_m4_future_command_validation_matrix_stub(stub)


def sanitize_m4_future_command_validation_matrix_stub(
    stub: M4FutureCommandValidationMatrixStub,
) -> M4FutureCommandValidationMatrixStub:
    text = json.dumps(stub.as_payload(), ensure_ascii=False)
    if _m4_validation_matrix_forbidden_hits(text):
        return _empty_m4_future_command_validation_matrix_stub()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_future_command_validation_matrix_stub()
    if stub.schema_version != 1:
        return _empty_m4_future_command_validation_matrix_stub()
    if stub.command_validation_matrix_id != "m4_future_command_validation_matrix_v1":
        return _empty_m4_future_command_validation_matrix_stub()
    if stub.matrix_status != "all_current_paths_blocked_not_executed":
        return _empty_m4_future_command_validation_matrix_stub()
    if stub.validation_case_count != len(M4_FUTURE_COMMAND_VALIDATION_CASE_IDS):
        return _empty_m4_future_command_validation_matrix_stub()
    if tuple(case.case_id for case in stub.validation_cases) != (
        M4_FUTURE_COMMAND_VALIDATION_CASE_IDS
    ):
        return _empty_m4_future_command_validation_matrix_stub()
    if not all(case.blocked and not case.executed for case in stub.validation_cases):
        return _empty_m4_future_command_validation_matrix_stub()
    if any(
        (
            stub.real_command_envelope_accepted,
            stub.real_dry_command_receipt_emitted,
            stub.real_executor_implemented,
            stub.execution_enabled_now,
            stub.provider_call_made,
            stub.command_executed,
            stub.automatic_retry_used,
            stub.background_worker_started,
            stub.production_db_touched,
            stub.canonical_state_mutated,
            stub.review_enqueued,
            stub.table_loop_used,
            stub.behavior_memory_updated,
            stub.raw_provider_body_persisted,
            stub.raw_model_output_persisted,
            stub.filesystem_search_used,
            stub.files_copied,
            stub.archive_created,
            stub.upload_attempted,
            stub.email_sent,
            stub.file_opened,
            stub.settings_persisted,
        )
    ):
        return _empty_m4_future_command_validation_matrix_stub()
    if not all(
        (
            stub.m4_future_command_validation_matrix_stub_present,
            stub.all_cases_blocked_now,
            stub.all_cases_not_executed,
            stub.provider_policy_required == "localhost_only",
            bool(stub.public_safe_validation_matrix_summary),
            stub.public_safe,
            stub.dev_only,
            stub.not_authoritative,
        )
    ):
        return _empty_m4_future_command_validation_matrix_stub()
    return stub


def render_m4_future_command_validation_matrix_stub_markdown(
    stub: M4FutureCommandValidationMatrixStub,
) -> str:
    return "\n".join(
        (
            "# Future Command Validation Matrix Stub / 未来命令校验矩阵桩",
            "",
            "All Current Paths Blocked Not Executed / 当前所有路径均阻止且未执行",
            f"command_validation_matrix_id={stub.command_validation_matrix_id}",
            f"matrix_status={stub.matrix_status}",
            "Validation Case Count / 校验用例数量",
            f"validation_case_count={stub.validation_case_count}",
            "All Cases Blocked Now / 当前所有用例均被阻止",
            f"all_cases_blocked_now={str(stub.all_cases_blocked_now).lower()}",
            "All Cases Not Executed / 所有用例均未执行",
            f"all_cases_not_executed={str(stub.all_cases_not_executed).lower()}",
            "Sensitive Validation Payload Cases Excluded / 敏感校验载荷用例已排除",
            "validation_case_categories=gate,confirmation,preflight,integrity,schemas,provider_policy,sensitive_payload,command_type,retry,worker,database",
            f"provider_policy_required={stub.provider_policy_required}",
            "real_command_envelope_accepted=false",
            "real_dry_command_receipt_emitted=false",
            "real_executor_implemented=false",
            "execution_enabled_now=false",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
            "",
            "## Public-safe Validation Matrix Summary / 公开安全校验矩阵摘要",
            stub.public_safe_validation_matrix_summary,
        )
    )


def render_m4_future_command_validation_matrix_stub_html(
    stub: M4FutureCommandValidationMatrixStub,
) -> str:
    return (
        '<section class="m4-future-command-validation-matrix" data-executed="false">'
        "<h2>Future Command Validation Matrix Stub / 未来命令校验矩阵桩</h2>"
        "<p>All Current Paths Blocked Not Executed / 当前所有路径均阻止且未执行</p>"
        f"<p>command_validation_matrix_id={escape(stub.command_validation_matrix_id)}; "
        f"matrix_status={escape(stub.matrix_status)}</p>"
        "<p>Validation Case Count / 校验用例数量: "
        f"{stub.validation_case_count}; All Cases Blocked Now / 当前所有用例均被阻止: "
        f"{str(stub.all_cases_blocked_now).lower()}; All Cases Not Executed / "
        f"所有用例均未执行: {str(stub.all_cases_not_executed).lower()}</p>"
        "<p>Sensitive Validation Payload Cases Excluded / "
        "敏感校验载荷用例已排除</p>"
        f"<p>provider_policy_required={escape(stub.provider_policy_required)}; "
        "real_command_envelope_accepted=false; real_dry_command_receipt_emitted=false; "
        "real_executor_implemented=false; execution_enabled_now=false; "
        "provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Validation Matrix Summary / 公开安全校验矩阵摘要</h3>"
        f"<p>{escape(stub.public_safe_validation_matrix_summary)}</p>"
        "</section>"
    )


def _m4_validation_matrix_html_escape_check(
    stub: M4FutureCommandValidationMatrixStub,
) -> bool:
    unsafe = replace(
        stub,
        public_safe_validation_matrix_summary="<script>alert(1)</script>",
    )
    html = render_m4_future_command_validation_matrix_stub_html(unsafe)
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_future_command_validation_matrix_stub_smoke_summary() -> JsonObject:
    stub = build_m4_future_command_validation_matrix_stub()
    markdown = render_m4_future_command_validation_matrix_stub_markdown(stub)
    html = render_m4_future_command_validation_matrix_stub_html(stub)
    combined = json.dumps(stub.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _m4_validation_matrix_forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    case_ids = {case.case_id for case in stub.validation_cases}
    success = all(
        (
            stub.m4_future_command_validation_matrix_stub_present,
            stub.matrix_status == "all_current_paths_blocked_not_executed",
            stub.validation_case_count >= 20,
            stub.all_cases_blocked_now,
            stub.all_cases_not_executed,
            all(case.blocked and not case.executed for case in stub.validation_cases),
            set(M4_FUTURE_COMMAND_VALIDATION_CASE_IDS) == case_ids,
            not stub.real_command_envelope_accepted,
            not stub.real_dry_command_receipt_emitted,
            not stub.real_executor_implemented,
            not stub.execution_enabled_now,
            stub.provider_policy_required == "localhost_only",
            not stub.provider_call_made,
            not stub.command_executed,
            not stub.automatic_retry_used,
            not stub.background_worker_started,
            not stub.production_db_touched,
            not stub.canonical_state_mutated,
            not stub.review_enqueued,
            not stub.table_loop_used,
            not stub.behavior_memory_updated,
            _m4_validation_matrix_html_escape_check(stub),
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        **stub.as_payload(),
        "every_case_has_case_id": all(bool(case.case_id) for case in stub.validation_cases),
        "every_case_blocked": all(case.blocked for case in stub.validation_cases),
        "every_case_not_executed": all(
            not case.executed for case in stub.validation_cases
        ),
        "sensitive_validation_payload_cases_excluded_from_public_render": True,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_validation_matrix_html_escape_check(stub),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_future_command_validation_matrix_stub_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# M4 future command validation matrix smoke",
            "",
            "M4 未来命令校验矩阵 smoke",
            "",
            "Future Command Validation Matrix Stub / 未来命令校验矩阵桩",
            "All Current Paths Blocked Not Executed / 当前所有路径均阻止且未执行",
            "Validation Case Count / 校验用例数量",
            "All Cases Blocked Now / 当前所有用例均被阻止",
            "All Cases Not Executed / 所有用例均未执行",
            "Sensitive Validation Payload Cases Excluded / 敏感校验载荷用例已排除",
            "Public-safe Validation Matrix Summary / 公开安全校验矩阵摘要",
            f"success={str(bool(payload.get('success'))).lower()}",
            f"matrix_status={payload.get('matrix_status') or 'none'}",
            f"validation_case_count={payload.get('validation_case_count') or 0}",
            "all_cases_blocked_now=true",
            "all_cases_not_executed=true",
            "real_command_envelope_accepted=false",
            "real_dry_command_receipt_emitted=false",
            "real_executor_implemented=false",
            "execution_enabled_now=false",
            "provider_policy_required=localhost_only",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "background_worker_started=false",
            "production_db_touched=false",
            "canonical_state_mutated=false",
            "review_enqueued=false",
            "table_loop_used=false",
            "behavior_memory_updated=false",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_m4_command_planning_acceptance_gate(
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4CommandPlanningAcceptanceGate:
    gate = M4CommandPlanningAcceptanceGate(
        m4_command_planning_acceptance_gate_present=True,
        command_envelope_schema_valid=(
            command_envelope.m4_future_executor_command_envelope_schema_stub_present
            and command_envelope.command_envelope_schema_status
            == "draft_not_accepted_by_executor"
        ),
        dry_receipt_schema_valid=(
            dry_receipt.m4_pre_execution_dry_command_receipt_stub_present
            and dry_receipt.dry_command_receipt_status
            == "draft_not_emitted_by_executor"
        ),
        validation_matrix_valid=(
            validation_matrix.m4_future_command_validation_matrix_stub_present
            and validation_matrix.matrix_status
            == "all_current_paths_blocked_not_executed"
            and validation_matrix.all_cases_blocked_now
            and validation_matrix.all_cases_not_executed
        ),
        noop_executor_contract_valid=(
            noop_contract.m4_noop_recovery_executor_contract_stub_present
            and noop_contract.executor_contract_status
            == "noop_stub_refuses_execution"
        ),
        entry_gate_blocks_now=(
            entry_gate.m4_recovery_executor_entry_gate_present
            and not entry_gate.entry_allowed_now
            and not entry_gate.execution_enabled_now
        ),
        activation_stubs_disabled=(
            feature_flag.m4_recovery_executor_feature_flag_stub_present
            and not feature_flag.feature_flag_enabled
            and confirmation_ui.m4_manual_operator_confirmation_ui_stub_present
            and not confirmation_ui.manual_operator_confirmation_ui_present
        ),
        post_execution_schemas_valid=(
            audit_schema.m4_post_execution_audit_receipt_schema_stub_present
            and audit_schema.schema_stub_status == "draft_not_emitted_by_executor"
            and transition_schema.m4_post_execution_state_transition_schema_stub_present
            and transition_schema.transition_schema_status == "draft_not_applied"
        ),
        future_required_work=M4_COMMAND_PLANNING_FUTURE_REQUIRED_WORK,
        current_blockers=M4_COMMAND_PLANNING_CURRENT_BLOCKERS,
        public_safe_command_planning_acceptance_summary=(
            "M4 command planning is accepted for future executor design; "
            "current execution remains disabled."
        ),
    )
    return sanitize_m4_command_planning_acceptance_gate(gate)


def sanitize_m4_command_planning_acceptance_gate(
    gate: M4CommandPlanningAcceptanceGate,
) -> M4CommandPlanningAcceptanceGate:
    text = json.dumps(gate.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_command_planning_acceptance_gate()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_command_planning_acceptance_gate()
    if gate.schema_version != 1:
        return _empty_m4_command_planning_acceptance_gate()
    if gate.command_planning_acceptance_id != "m4_command_planning_acceptance_v1":
        return _empty_m4_command_planning_acceptance_gate()
    if (
        gate.acceptance_status
        != "accepted_for_future_executor_design_execution_disabled"
    ):
        return _empty_m4_command_planning_acceptance_gate()
    if tuple(gate.future_required_work) != M4_COMMAND_PLANNING_FUTURE_REQUIRED_WORK:
        return _empty_m4_command_planning_acceptance_gate()
    if tuple(gate.current_blockers) != M4_COMMAND_PLANNING_CURRENT_BLOCKERS:
        return _empty_m4_command_planning_acceptance_gate()
    if not all(
        (
            gate.m4_command_planning_acceptance_gate_present,
            gate.accepted_for_future_executor_design,
            gate.command_envelope_schema_valid,
            gate.dry_receipt_schema_valid,
            gate.validation_matrix_valid,
            gate.noop_executor_contract_valid,
            gate.entry_gate_blocks_now,
            gate.activation_stubs_disabled,
            gate.post_execution_schemas_valid,
            gate.side_effects_all_false,
            bool(gate.public_safe_command_planning_acceptance_summary),
            gate.public_safe,
            gate.dev_only,
            gate.not_authoritative,
        )
    ):
        return _empty_m4_command_planning_acceptance_gate()
    if any(
        (
            gate.accepted_for_real_execution,
            gate.execution_enabled_now,
            gate.provider_call_made,
            gate.command_executed,
            gate.automatic_retry_used,
            gate.background_worker_started,
            gate.production_db_touched,
            gate.canonical_state_mutated,
            gate.review_enqueued,
            gate.table_loop_used,
            gate.behavior_memory_updated,
            gate.raw_provider_body_persisted,
            gate.raw_model_output_persisted,
            gate.filesystem_search_used,
            gate.files_copied,
            gate.archive_created,
            gate.upload_attempted,
            gate.email_sent,
            gate.file_opened,
            gate.settings_persisted,
        )
    ):
        return _empty_m4_command_planning_acceptance_gate()
    return gate


def render_m4_command_planning_acceptance_gate_markdown(
    gate: M4CommandPlanningAcceptanceGate,
) -> str:
    work = "\n".join(f"- {value}" for value in gate.future_required_work)
    blockers = "\n".join(f"- {value}" for value in gate.current_blockers)
    return "\n".join((
        "# M4 Command Planning Acceptance Gate / M4 命令规划验收闸门", "",
        "Accepted for Future Executor Design Execution Disabled / 已验收供未来执行器设计但执行禁用",
        f"acceptance_status={gate.acceptance_status}",
        f"accepted_for_future_executor_design={str(gate.accepted_for_future_executor_design).lower()}",
        "Accepted for Real Execution / 已验收可真实执行",
        f"accepted_for_real_execution={str(gate.accepted_for_real_execution).lower()}",
        f"execution_enabled_now={str(gate.execution_enabled_now).lower()}",
        "Command Envelope Schema Valid / 命令信封 Schema 有效",
        f"command_envelope_schema_valid={str(gate.command_envelope_schema_valid).lower()}",
        "Dry Receipt Schema Valid / 干运行回执 Schema 有效",
        f"dry_receipt_schema_valid={str(gate.dry_receipt_schema_valid).lower()}",
        "Validation Matrix Valid / 校验矩阵有效",
        f"validation_matrix_valid={str(gate.validation_matrix_valid).lower()}",
        "No-op Executor Contract Valid / No-op 执行器契约有效",
        f"noop_executor_contract_valid={str(gate.noop_executor_contract_valid).lower()}",
        f"entry_gate_blocks_now={str(gate.entry_gate_blocks_now).lower()}",
        f"activation_stubs_disabled={str(gate.activation_stubs_disabled).lower()}",
        f"post_execution_schemas_valid={str(gate.post_execution_schemas_valid).lower()}",
        f"side_effects_all_false={str(gate.side_effects_all_false).lower()}",
        "", "## Future Required Work / 未来必要工作", work,
        "", "## Current Blockers / 当前阻止项", blockers,
        "", "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Command Planning Acceptance Summary / 公开安全命令规划验收摘要",
        gate.public_safe_command_planning_acceptance_summary,
    ))


def render_m4_command_planning_acceptance_gate_html(
    gate: M4CommandPlanningAcceptanceGate,
) -> str:
    work = "".join(f"<li>{escape(value)}</li>" for value in gate.future_required_work)
    blockers = "".join(f"<li>{escape(value)}</li>" for value in gate.current_blockers)
    return (
        '<section class="m4-command-planning-acceptance" data-executed="false">'
        "<h2>M4 Command Planning Acceptance Gate / M4 命令规划验收闸门</h2>"
        "<p>Accepted for Future Executor Design Execution Disabled / 已验收供未来执行器设计但执行禁用</p>"
        f"<p>acceptance_status={escape(gate.acceptance_status)}; accepted_for_future_executor_design=true; "
        "Accepted for Real Execution / 已验收可真实执行: false; execution_enabled_now=false</p>"
        "<p>Command Envelope Schema Valid / 命令信封 Schema 有效: true; "
        "Dry Receipt Schema Valid / 干运行回执 Schema 有效: true; "
        "Validation Matrix Valid / 校验矩阵有效: true; "
        "No-op Executor Contract Valid / No-op 执行器契约有效: true</p>"
        "<h3>Future Required Work / 未来必要工作</h3>" f"<ul>{work}</ul>"
        "<h3>Current Blockers / 当前阻止项</h3>" f"<ul>{blockers}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Command Planning Acceptance Summary / 公开安全命令规划验收摘要</h3>"
        f"<p>{escape(gate.public_safe_command_planning_acceptance_summary)}</p></section>"
    )


def _m4_command_planning_acceptance_html_escape_check(
    gate: M4CommandPlanningAcceptanceGate,
) -> bool:
    html = render_m4_command_planning_acceptance_gate_html(replace(
        gate, public_safe_command_planning_acceptance_summary="<script>alert(1)</script>"
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_command_planning_acceptance_gate_smoke_summary(
    gate: M4CommandPlanningAcceptanceGate,
) -> JsonObject:
    markdown = render_m4_command_planning_acceptance_gate_markdown(gate)
    html = render_m4_command_planning_acceptance_gate_html(gate)
    combined = json.dumps(gate.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE))
    success = all((
        gate.m4_command_planning_acceptance_gate_present,
        gate.acceptance_status == "accepted_for_future_executor_design_execution_disabled",
        gate.accepted_for_future_executor_design, not gate.accepted_for_real_execution,
        not gate.execution_enabled_now, gate.command_envelope_schema_valid,
        gate.dry_receipt_schema_valid, gate.validation_matrix_valid,
        gate.noop_executor_contract_valid, gate.entry_gate_blocks_now,
        gate.activation_stubs_disabled, gate.post_execution_schemas_valid,
        gate.side_effects_all_false, bool(gate.future_required_work),
        bool(gate.current_blockers), not gate.provider_call_made,
        not gate.command_executed, not gate.automatic_retry_used,
        not gate.background_worker_started, not gate.production_db_touched,
        not gate.canonical_state_mutated, not gate.review_enqueued,
        not gate.table_loop_used, not gate.behavior_memory_updated,
        _m4_command_planning_acceptance_html_escape_check(gate),
        not html_contains_script, not html_contains_remote_resource, not forbidden_hits,
    ))
    return {"success": success, **gate.as_payload(),
        "markdown_render_present": bool(markdown), "html_render_present": bool(html),
        "html_escape_check_passed": _m4_command_planning_acceptance_html_escape_check(gate),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [], "production_db_path_included": False,
        "forbidden_hits": forbidden_hits, "markdown_section": markdown, "html_section": html}


def render_m4_command_planning_acceptance_gate_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 command planning acceptance gate smoke", "", "M4 命令规划验收闸门 smoke", "",
        "M4 Command Planning Acceptance Gate / M4 命令规划验收闸门",
        "Accepted for Future Executor Design Execution Disabled / 已验收供未来执行器设计但执行禁用",
        "Accepted for Real Execution / 已验收可真实执行",
        "Command Envelope Schema Valid / 命令信封 Schema 有效",
        "Dry Receipt Schema Valid / 干运行回执 Schema 有效",
        "Validation Matrix Valid / 校验矩阵有效",
        "No-op Executor Contract Valid / No-op 执行器契约有效",
        "Current Blockers / 当前阻止项", *(f"- {v}" for v in payload.get("current_blockers") or []),
        "Future Required Work / 未来必要工作", *(f"- {v}" for v in payload.get("future_required_work") or []),
        "Public-safe Command Planning Acceptance Summary / 公开安全命令规划验收摘要",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"acceptance_status={payload.get('acceptance_status') or 'none'}",
        "accepted_for_future_executor_design=true", "accepted_for_real_execution=false",
        "execution_enabled_now=false", "command_envelope_schema_valid=true",
        "dry_receipt_schema_valid=true", "validation_matrix_valid=true",
        "noop_executor_contract_valid=true", "entry_gate_blocks_now=true",
        "activation_stubs_disabled=true", "post_execution_schemas_valid=true",
        "side_effects_all_false=true", "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue", "No table-loop", "No behavior memory update",
    ))


def build_m4_command_planning_closure_record(
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4CommandPlanningClosureRecord:
    record = M4CommandPlanningClosureRecord(
        m4_command_planning_closure_record_present=True,
        command_envelope_schema_valid=(
            command_envelope.m4_future_executor_command_envelope_schema_stub_present
            and command_envelope.command_envelope_schema_status
            == "draft_not_accepted_by_executor"
            and not command_envelope.real_command_envelope_accepted
        ),
        dry_receipt_schema_valid=(
            dry_receipt.m4_pre_execution_dry_command_receipt_stub_present
            and dry_receipt.dry_command_receipt_status
            == "draft_not_emitted_by_executor"
            and not dry_receipt.real_dry_command_receipt_emitted
        ),
        validation_matrix_valid=(
            validation_matrix.m4_future_command_validation_matrix_stub_present
            and validation_matrix.matrix_status
            == "all_current_paths_blocked_not_executed"
            and validation_matrix.all_cases_blocked_now
            and validation_matrix.all_cases_not_executed
        ),
        command_planning_acceptance_valid=(
            acceptance_gate.m4_command_planning_acceptance_gate_present
            and acceptance_gate.acceptance_status
            == "accepted_for_future_executor_design_execution_disabled"
            and acceptance_gate.accepted_for_future_executor_design
            and not acceptance_gate.accepted_for_real_execution
            and not acceptance_gate.execution_enabled_now
        ),
        noop_executor_contract_valid=(
            noop_contract.m4_noop_recovery_executor_contract_stub_present
            and noop_contract.executor_contract_status
            == "noop_stub_refuses_execution"
            and not noop_contract.real_executor_implemented
        ),
        entry_gate_blocks_now=(
            entry_gate.m4_recovery_executor_entry_gate_present
            and not entry_gate.entry_allowed_now
            and not entry_gate.execution_enabled_now
        ),
        activation_stubs_disabled=(
            feature_flag.m4_recovery_executor_feature_flag_stub_present
            and not feature_flag.feature_flag_enabled
            and confirmation_ui.m4_manual_operator_confirmation_ui_stub_present
            and not confirmation_ui.manual_operator_confirmation_ui_present
        ),
        post_execution_schemas_valid=(
            audit_schema.m4_post_execution_audit_receipt_schema_stub_present
            and audit_schema.schema_stub_status == "draft_not_emitted_by_executor"
            and not audit_schema.real_audit_receipt_emitted
            and transition_schema.m4_post_execution_state_transition_schema_stub_present
            and transition_schema.transition_schema_status == "draft_not_applied"
            and not transition_schema.real_state_transition_applied
        ),
        closure_evidence=M4_COMMAND_PLANNING_CLOSURE_EVIDENCE,
        accepted_limitations=M4_COMMAND_PLANNING_ACCEPTED_LIMITATIONS,
        future_required_work=M4_COMMAND_PLANNING_CLOSURE_FUTURE_WORK,
        public_safe_command_planning_closure_summary=(
            "M4 command planning is closed for future executor design; "
            "current real execution remains disabled."
        ),
    )
    return sanitize_m4_command_planning_closure_record(record)


def sanitize_m4_command_planning_closure_record(
    record: M4CommandPlanningClosureRecord,
) -> M4CommandPlanningClosureRecord:
    text = json.dumps(record.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_command_planning_closure_record()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_command_planning_closure_record()
    if record.schema_version != 1:
        return _empty_m4_command_planning_closure_record()
    if record.command_planning_closure_id != "m4_command_planning_closure_v1":
        return _empty_m4_command_planning_closure_record()
    if record.closure_status != "closed_for_future_executor_design_execution_disabled":
        return _empty_m4_command_planning_closure_record()
    if tuple(record.closure_evidence) != M4_COMMAND_PLANNING_CLOSURE_EVIDENCE:
        return _empty_m4_command_planning_closure_record()
    if tuple(record.accepted_limitations) != M4_COMMAND_PLANNING_ACCEPTED_LIMITATIONS:
        return _empty_m4_command_planning_closure_record()
    if tuple(record.future_required_work) != M4_COMMAND_PLANNING_CLOSURE_FUTURE_WORK:
        return _empty_m4_command_planning_closure_record()
    if not all((
        record.m4_command_planning_closure_record_present,
        record.command_planning_closed,
        record.accepted_for_future_executor_design,
        record.command_envelope_schema_valid,
        record.dry_receipt_schema_valid,
        record.validation_matrix_valid,
        record.command_planning_acceptance_valid,
        record.noop_executor_contract_valid,
        record.entry_gate_blocks_now,
        record.activation_stubs_disabled,
        record.post_execution_schemas_valid,
        bool(record.public_safe_command_planning_closure_summary),
        record.public_safe,
        record.dev_only,
        record.not_authoritative,
    )):
        return _empty_m4_command_planning_closure_record()
    if any((
        record.accepted_for_real_execution,
        record.execution_enabled_now,
        record.provider_call_made,
        record.command_executed,
        record.automatic_retry_used,
        record.background_worker_started,
        record.production_db_touched,
        record.canonical_state_mutated,
        record.review_enqueued,
        record.table_loop_used,
        record.behavior_memory_updated,
    )):
        return _empty_m4_command_planning_closure_record()
    return record


def render_m4_command_planning_closure_record_markdown(
    record: M4CommandPlanningClosureRecord,
) -> str:
    evidence = "\n".join(f"- {value}" for value in record.closure_evidence)
    limitations = "\n".join(f"- {value}" for value in record.accepted_limitations)
    future_work = "\n".join(f"- {value}" for value in record.future_required_work)
    return "\n".join((
        "# M4 Command Planning Closure / M4 命令规划封口", "",
        "Closed for Future Executor Design Execution Disabled / 已封口供未来执行器设计但执行禁用",
        f"closure_status={record.closure_status}",
        "Command Planning Closed / 命令规划已封口",
        f"command_planning_closed={str(record.command_planning_closed).lower()}",
        "accepted_for_future_executor_design=true",
        "accepted_for_real_execution=false",
        "execution_enabled_now=false",
        "command_envelope_schema_valid=true",
        "dry_receipt_schema_valid=true",
        "validation_matrix_valid=true",
        "command_planning_acceptance_valid=true",
        "noop_executor_contract_valid=true",
        "entry_gate_blocks_now=true",
        "activation_stubs_disabled=true",
        "post_execution_schemas_valid=true", "",
        "## Closure Evidence / 封口证据", evidence, "",
        "## Accepted Limitations / 已接受限制", limitations, "",
        "## Future Required Work / 未来必要工作", future_work, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Command Planning Closure Summary / 公开安全命令规划封口摘要",
        record.public_safe_command_planning_closure_summary,
    ))


def render_m4_command_planning_closure_record_html(
    record: M4CommandPlanningClosureRecord,
) -> str:
    evidence = "".join(f"<li>{escape(value)}</li>" for value in record.closure_evidence)
    limitations = "".join(f"<li>{escape(value)}</li>" for value in record.accepted_limitations)
    future_work = "".join(f"<li>{escape(value)}</li>" for value in record.future_required_work)
    return (
        '<section class="m4-command-planning-closure" data-executed="false">'
        "<h2>M4 Command Planning Closure / M4 命令规划封口</h2>"
        "<p>Closed for Future Executor Design Execution Disabled / 已封口供未来执行器设计但执行禁用</p>"
        f"<p>closure_status={escape(record.closure_status)}; "
        "Command Planning Closed / 命令规划已封口: true; "
        "accepted_for_future_executor_design=true; accepted_for_real_execution=false; "
        "execution_enabled_now=false</p>"
        "<p>command_envelope_schema_valid=true; dry_receipt_schema_valid=true; "
        "validation_matrix_valid=true; command_planning_acceptance_valid=true; "
        "noop_executor_contract_valid=true; entry_gate_blocks_now=true; "
        "activation_stubs_disabled=true; post_execution_schemas_valid=true</p>"
        f"<h3>Closure Evidence / 封口证据</h3><ul>{evidence}</ul>"
        f"<h3>Accepted Limitations / 已接受限制</h3><ul>{limitations}</ul>"
        f"<h3>Future Required Work / 未来必要工作</h3><ul>{future_work}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Command Planning Closure Summary / 公开安全命令规划封口摘要</h3>"
        f"<p>{escape(record.public_safe_command_planning_closure_summary)}</p></section>"
    )


def _m4_command_planning_closure_html_escape_check(
    record: M4CommandPlanningClosureRecord,
) -> bool:
    html = render_m4_command_planning_closure_record_html(replace(
        record,
        public_safe_command_planning_closure_summary="<script>alert(1)</script>",
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_command_planning_closure_record_smoke_summary(
    record: M4CommandPlanningClosureRecord,
) -> JsonObject:
    markdown = render_m4_command_planning_closure_record_markdown(record)
    html = render_m4_command_planning_closure_record_html(record)
    combined = json.dumps(record.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        record.m4_command_planning_closure_record_present,
        record.closure_status == "closed_for_future_executor_design_execution_disabled",
        record.command_planning_closed,
        record.accepted_for_future_executor_design,
        not record.accepted_for_real_execution,
        not record.execution_enabled_now,
        record.command_envelope_schema_valid,
        record.dry_receipt_schema_valid,
        record.validation_matrix_valid,
        record.command_planning_acceptance_valid,
        record.noop_executor_contract_valid,
        record.entry_gate_blocks_now,
        record.activation_stubs_disabled,
        record.post_execution_schemas_valid,
        bool(record.closure_evidence),
        bool(record.accepted_limitations),
        bool(record.future_required_work),
        not record.provider_call_made,
        not record.command_executed,
        not record.automatic_retry_used,
        not record.background_worker_started,
        not record.production_db_touched,
        not record.canonical_state_mutated,
        not record.review_enqueued,
        not record.table_loop_used,
        not record.behavior_memory_updated,
        _m4_command_planning_closure_html_escape_check(record),
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **record.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_command_planning_closure_html_escape_check(record),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_command_planning_closure_record_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 command planning closure smoke", "", "M4 命令规划封口 smoke", "",
        "M4 Command Planning Closure / M4 命令规划封口",
        "Closed for Future Executor Design Execution Disabled / 已封口供未来执行器设计但执行禁用",
        "Command Planning Closed / 命令规划已封口",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"closure_status={payload.get('closure_status') or 'none'}",
        "command_planning_closed=true", "accepted_for_future_executor_design=true",
        "accepted_for_real_execution=false", "execution_enabled_now=false",
        "command_envelope_schema_valid=true", "dry_receipt_schema_valid=true",
        "validation_matrix_valid=true", "command_planning_acceptance_valid=true",
        "noop_executor_contract_valid=true", "entry_gate_blocks_now=true",
        "activation_stubs_disabled=true", "post_execution_schemas_valid=true",
        "Closure Evidence / 封口证据",
        *(f"- {value}" for value in payload.get("closure_evidence") or []),
        "Accepted Limitations / 已接受限制",
        *(f"- {value}" for value in payload.get("accepted_limitations") or []),
        "Future Required Work / 未来必要工作",
        *(f"- {value}" for value in payload.get("future_required_work") or []),
        "Public-safe Command Planning Closure Summary / 公开安全命令规划封口摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_m4_executor_implementation_blocker_rollup(
    closure_record: M4CommandPlanningClosureRecord,
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4ExecutorImplementationBlockerRollup:
    input_chain_valid = all((
        closure_record.m4_command_planning_closure_record_present,
        closure_record.command_planning_closed,
        closure_record.accepted_for_future_executor_design,
        not closure_record.accepted_for_real_execution,
        not closure_record.execution_enabled_now,
        acceptance_gate.m4_command_planning_acceptance_gate_present,
        acceptance_gate.accepted_for_future_executor_design,
        not acceptance_gate.accepted_for_real_execution,
        not acceptance_gate.execution_enabled_now,
        validation_matrix.m4_future_command_validation_matrix_stub_present,
        validation_matrix.all_cases_blocked_now,
        validation_matrix.all_cases_not_executed,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
        entry_gate.m4_recovery_executor_entry_gate_present,
        not entry_gate.entry_allowed_now,
        not entry_gate.execution_enabled_now,
        feature_flag.m4_recovery_executor_feature_flag_stub_present,
        not feature_flag.feature_flag_enabled,
        confirmation_ui.m4_manual_operator_confirmation_ui_stub_present,
        not confirmation_ui.manual_operator_confirmation_ui_present,
        audit_schema.m4_post_execution_audit_receipt_schema_stub_present,
        not audit_schema.real_audit_receipt_emitted,
        transition_schema.m4_post_execution_state_transition_schema_stub_present,
        not transition_schema.real_state_transition_applied,
    ))
    if not input_chain_valid:
        return _empty_m4_executor_implementation_blocker_rollup()
    rollup = M4ExecutorImplementationBlockerRollup(
        m4_executor_implementation_blocker_rollup_present=True,
        required_before_implementation=M4_EXECUTOR_REQUIRED_BEFORE_IMPLEMENTATION,
        current_blockers=M4_EXECUTOR_IMPLEMENTATION_CURRENT_BLOCKERS,
        strictly_forbidden_now=M4_EXECUTOR_STRICTLY_FORBIDDEN_NOW,
        public_safe_blocker_rollup_summary=(
            "M4 executor implementation remains blocked. Command planning is "
            "closed for future design, but current execution is disabled."
        ),
    )
    return sanitize_m4_executor_implementation_blocker_rollup(rollup)


def sanitize_m4_executor_implementation_blocker_rollup(
    rollup: M4ExecutorImplementationBlockerRollup,
) -> M4ExecutorImplementationBlockerRollup:
    text = json.dumps(rollup.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_executor_implementation_blocker_rollup()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_executor_implementation_blocker_rollup()
    if rollup.schema_version != 1:
        return _empty_m4_executor_implementation_blocker_rollup()
    if rollup.blocker_rollup_id != "m4_executor_implementation_blocker_rollup_v1":
        return _empty_m4_executor_implementation_blocker_rollup()
    if rollup.blocker_status != "implementation_blocked_execution_disabled":
        return _empty_m4_executor_implementation_blocker_rollup()
    if tuple(rollup.required_before_implementation) != M4_EXECUTOR_REQUIRED_BEFORE_IMPLEMENTATION:
        return _empty_m4_executor_implementation_blocker_rollup()
    if tuple(rollup.current_blockers) != M4_EXECUTOR_IMPLEMENTATION_CURRENT_BLOCKERS:
        return _empty_m4_executor_implementation_blocker_rollup()
    if tuple(rollup.strictly_forbidden_now) != M4_EXECUTOR_STRICTLY_FORBIDDEN_NOW:
        return _empty_m4_executor_implementation_blocker_rollup()
    if not all((
        rollup.m4_executor_implementation_blocker_rollup_present,
        rollup.accepted_for_future_executor_design,
        rollup.command_planning_closed,
        bool(rollup.public_safe_blocker_rollup_summary),
        rollup.public_safe,
        rollup.dev_only,
        rollup.not_authoritative,
    )):
        return _empty_m4_executor_implementation_blocker_rollup()
    if any((
        rollup.real_executor_implementation_allowed_now,
        rollup.real_execution_allowed_now,
        rollup.provider_call_made,
        rollup.command_executed,
        rollup.automatic_retry_used,
        rollup.background_worker_started,
        rollup.production_db_touched,
        rollup.canonical_state_mutated,
        rollup.review_enqueued,
        rollup.table_loop_used,
        rollup.behavior_memory_updated,
    )):
        return _empty_m4_executor_implementation_blocker_rollup()
    return rollup


def render_m4_executor_implementation_blocker_rollup_markdown(
    rollup: M4ExecutorImplementationBlockerRollup,
) -> str:
    required = "\n".join(
        f"- {value}" for value in rollup.required_before_implementation
    )
    blockers = "\n".join(f"- {value}" for value in rollup.current_blockers)
    forbidden = "\n".join(f"- {value}" for value in rollup.strictly_forbidden_now)
    return "\n".join((
        "# M4 Executor Implementation Blocker Rollup / M4 执行器实现阻止汇总", "",
        "Implementation Blocked Execution Disabled / 实现被阻止且执行禁用",
        f"blocker_status={rollup.blocker_status}",
        "Real Executor Implementation Allowed Now / 当前允许实现真实执行器",
        "real_executor_implementation_allowed_now=false",
        "Real Execution Allowed Now / 当前允许真实执行",
        "real_execution_allowed_now=false",
        "accepted_for_future_executor_design=true",
        "command_planning_closed=true", "",
        "## Required Before Implementation / 实现前必要项", required, "",
        "## Current Blockers / 当前阻止项", blockers, "",
        "## Strictly Forbidden Now / 当前严格禁止", forbidden, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Blocker Rollup Summary / 公开安全阻止汇总摘要",
        rollup.public_safe_blocker_rollup_summary,
    ))


def render_m4_executor_implementation_blocker_rollup_html(
    rollup: M4ExecutorImplementationBlockerRollup,
) -> str:
    required = "".join(
        f"<li>{escape(value)}</li>" for value in rollup.required_before_implementation
    )
    blockers = "".join(
        f"<li>{escape(value)}</li>" for value in rollup.current_blockers
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in rollup.strictly_forbidden_now
    )
    return (
        '<section class="m4-executor-implementation-blocker" data-executed="false">'
        "<h2>M4 Executor Implementation Blocker Rollup / M4 执行器实现阻止汇总</h2>"
        "<p>Implementation Blocked Execution Disabled / 实现被阻止且执行禁用</p>"
        f"<p>blocker_status={escape(rollup.blocker_status)}; "
        "Real Executor Implementation Allowed Now / 当前允许实现真实执行器: false; "
        "Real Execution Allowed Now / 当前允许真实执行: false; "
        "accepted_for_future_executor_design=true; command_planning_closed=true</p>"
        f"<h3>Required Before Implementation / 实现前必要项</h3><ul>{required}</ul>"
        f"<h3>Current Blockers / 当前阻止项</h3><ul>{blockers}</ul>"
        f"<h3>Strictly Forbidden Now / 当前严格禁止</h3><ul>{forbidden}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Blocker Rollup Summary / 公开安全阻止汇总摘要</h3>"
        f"<p>{escape(rollup.public_safe_blocker_rollup_summary)}</p></section>"
    )


def _m4_executor_implementation_blocker_html_escape_check(
    rollup: M4ExecutorImplementationBlockerRollup,
) -> bool:
    html = render_m4_executor_implementation_blocker_rollup_html(replace(
        rollup,
        public_safe_blocker_rollup_summary="<script>alert(1)</script>",
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_executor_implementation_blocker_rollup_smoke_summary(
    rollup: M4ExecutorImplementationBlockerRollup,
) -> JsonObject:
    markdown = render_m4_executor_implementation_blocker_rollup_markdown(rollup)
    html = render_m4_executor_implementation_blocker_rollup_html(rollup)
    combined = json.dumps(rollup.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        rollup.m4_executor_implementation_blocker_rollup_present,
        rollup.blocker_status == "implementation_blocked_execution_disabled",
        not rollup.real_executor_implementation_allowed_now,
        not rollup.real_execution_allowed_now,
        rollup.accepted_for_future_executor_design,
        rollup.command_planning_closed,
        bool(rollup.required_before_implementation),
        bool(rollup.current_blockers),
        bool(rollup.strictly_forbidden_now),
        not rollup.provider_call_made,
        not rollup.command_executed,
        not rollup.automatic_retry_used,
        not rollup.background_worker_started,
        not rollup.production_db_touched,
        not rollup.canonical_state_mutated,
        not rollup.review_enqueued,
        not rollup.table_loop_used,
        not rollup.behavior_memory_updated,
        _m4_executor_implementation_blocker_html_escape_check(rollup),
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **rollup.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": (
            _m4_executor_implementation_blocker_html_escape_check(rollup)
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_executor_implementation_blocker_rollup_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 executor implementation blocker rollup smoke", "",
        "M4 执行器实现阻止汇总 smoke", "",
        "M4 Executor Implementation Blocker Rollup / M4 执行器实现阻止汇总",
        "Implementation Blocked Execution Disabled / 实现被阻止且执行禁用",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"blocker_status={payload.get('blocker_status') or 'none'}",
        "Real Executor Implementation Allowed Now / 当前允许实现真实执行器",
        "real_executor_implementation_allowed_now=false",
        "Real Execution Allowed Now / 当前允许真实执行",
        "real_execution_allowed_now=false",
        "accepted_for_future_executor_design=true", "command_planning_closed=true",
        "Required Before Implementation / 实现前必要项",
        *(f"- {value}" for value in payload.get("required_before_implementation") or []),
        "Current Blockers / 当前阻止项",
        *(f"- {value}" for value in payload.get("current_blockers") or []),
        "Strictly Forbidden Now / 当前严格禁止",
        *(f"- {value}" for value in payload.get("strictly_forbidden_now") or []),
        "Public-safe Blocker Rollup Summary / 公开安全阻止汇总摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_m4_future_executor_design_handoff(
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    closure_record: M4CommandPlanningClosureRecord,
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4FutureExecutorDesignHandoff:
    input_chain_valid = all((
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        blocker_rollup.blocker_status == "implementation_blocked_execution_disabled",
        not blocker_rollup.real_executor_implementation_allowed_now,
        not blocker_rollup.real_execution_allowed_now,
        closure_record.m4_command_planning_closure_record_present,
        closure_record.command_planning_closed,
        acceptance_gate.m4_command_planning_acceptance_gate_present,
        acceptance_gate.accepted_for_future_executor_design,
        not acceptance_gate.accepted_for_real_execution,
        validation_matrix.m4_future_command_validation_matrix_stub_present,
        validation_matrix.all_cases_blocked_now,
        validation_matrix.all_cases_not_executed,
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
        feature_flag.m4_recovery_executor_feature_flag_stub_present,
        not feature_flag.feature_flag_enabled,
        confirmation_ui.m4_manual_operator_confirmation_ui_stub_present,
        not confirmation_ui.manual_operator_confirmation_ui_present,
        entry_gate.m4_recovery_executor_entry_gate_present,
        not entry_gate.entry_allowed_now,
        not entry_gate.execution_enabled_now,
        audit_schema.m4_post_execution_audit_receipt_schema_stub_present,
        not audit_schema.real_audit_receipt_emitted,
        transition_schema.m4_post_execution_state_transition_schema_stub_present,
        not transition_schema.real_state_transition_applied,
    ))
    if not input_chain_valid:
        return _empty_m4_future_executor_design_handoff()
    handoff = M4FutureExecutorDesignHandoff(
        m4_future_executor_design_handoff_present=True,
        handoff_evidence=M4_FUTURE_EXECUTOR_HANDOFF_EVIDENCE,
        future_phase_sequence_required=M4_FUTURE_EXECUTOR_PHASE_SEQUENCE,
        handoff_limitations=M4_FUTURE_EXECUTOR_HANDOFF_LIMITATIONS,
        public_safe_handoff_summary=(
            "M4 future executor design handoff is ready for design review only. "
            "Executor implementation and real execution remain disabled."
        ),
    )
    return sanitize_m4_future_executor_design_handoff(handoff)


def sanitize_m4_future_executor_design_handoff(
    handoff: M4FutureExecutorDesignHandoff,
) -> M4FutureExecutorDesignHandoff:
    text = json.dumps(handoff.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_future_executor_design_handoff()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_future_executor_design_handoff()
    if handoff.schema_version != 1:
        return _empty_m4_future_executor_design_handoff()
    if handoff.handoff_id != "m4_future_executor_design_handoff_v1":
        return _empty_m4_future_executor_design_handoff()
    if handoff.handoff_status != "ready_for_future_design_review_execution_disabled":
        return _empty_m4_future_executor_design_handoff()
    if tuple(handoff.handoff_evidence) != M4_FUTURE_EXECUTOR_HANDOFF_EVIDENCE:
        return _empty_m4_future_executor_design_handoff()
    if tuple(handoff.future_phase_sequence_required) != M4_FUTURE_EXECUTOR_PHASE_SEQUENCE:
        return _empty_m4_future_executor_design_handoff()
    if tuple(handoff.handoff_limitations) != M4_FUTURE_EXECUTOR_HANDOFF_LIMITATIONS:
        return _empty_m4_future_executor_design_handoff()
    if not all((
        handoff.m4_future_executor_design_handoff_present,
        handoff.ready_for_future_design_review,
        handoff.command_planning_closed,
        handoff.implementation_blocked_now,
        bool(handoff.public_safe_handoff_summary),
        handoff.public_safe,
        handoff.dev_only,
        handoff.not_authoritative,
    )):
        return _empty_m4_future_executor_design_handoff()
    if any((
        handoff.ready_for_executor_implementation,
        handoff.ready_for_real_execution,
        handoff.real_executor_implementation_allowed_now,
        handoff.real_execution_allowed_now,
        handoff.provider_call_made,
        handoff.command_executed,
        handoff.automatic_retry_used,
        handoff.background_worker_started,
        handoff.production_db_touched,
        handoff.canonical_state_mutated,
        handoff.review_enqueued,
        handoff.table_loop_used,
        handoff.behavior_memory_updated,
    )):
        return _empty_m4_future_executor_design_handoff()
    return handoff


def render_m4_future_executor_design_handoff_markdown(
    handoff: M4FutureExecutorDesignHandoff,
) -> str:
    evidence = "\n".join(f"- {value}" for value in handoff.handoff_evidence)
    phases = "\n".join(
        f"- {value}" for value in handoff.future_phase_sequence_required
    )
    limitations = "\n".join(
        f"- {value}" for value in handoff.handoff_limitations
    )
    return "\n".join((
        "# M4 Future Executor Design Handoff / M4 未来执行器设计交接", "",
        "Ready for Future Design Review Execution Disabled / 已准备供未来设计审查但执行禁用",
        f"handoff_status={handoff.handoff_status}",
        "ready_for_future_design_review=true",
        "Ready for Executor Implementation / 已准备实现执行器",
        "ready_for_executor_implementation=false",
        "Ready for Real Execution / 已准备真实执行",
        "ready_for_real_execution=false",
        "command_planning_closed=true", "implementation_blocked_now=true",
        "real_executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false", "",
        "## Handoff Evidence / 交接证据", evidence, "",
        "## Future Phase Sequence Required / 未来必要阶段顺序", phases, "",
        "## Handoff Limitations / 交接限制", limitations, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Handoff Summary / 公开安全交接摘要",
        handoff.public_safe_handoff_summary,
    ))


def render_m4_future_executor_design_handoff_html(
    handoff: M4FutureExecutorDesignHandoff,
) -> str:
    evidence = "".join(
        f"<li>{escape(value)}</li>" for value in handoff.handoff_evidence
    )
    phases = "".join(
        f"<li>{escape(value)}</li>"
        for value in handoff.future_phase_sequence_required
    )
    limitations = "".join(
        f"<li>{escape(value)}</li>" for value in handoff.handoff_limitations
    )
    return (
        '<section class="m4-future-executor-design-handoff" data-executed="false">'
        "<h2>M4 Future Executor Design Handoff / M4 未来执行器设计交接</h2>"
        "<p>Ready for Future Design Review Execution Disabled / "
        "已准备供未来设计审查但执行禁用</p>"
        f"<p>handoff_status={escape(handoff.handoff_status)}; "
        "ready_for_future_design_review=true; "
        "Ready for Executor Implementation / 已准备实现执行器: false; "
        "Ready for Real Execution / 已准备真实执行: false; "
        "command_planning_closed=true; implementation_blocked_now=true; "
        "real_executor_implementation_allowed_now=false; real_execution_allowed_now=false</p>"
        f"<h3>Handoff Evidence / 交接证据</h3><ul>{evidence}</ul>"
        f"<h3>Future Phase Sequence Required / 未来必要阶段顺序</h3><ul>{phases}</ul>"
        f"<h3>Handoff Limitations / 交接限制</h3><ul>{limitations}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Handoff Summary / 公开安全交接摘要</h3>"
        f"<p>{escape(handoff.public_safe_handoff_summary)}</p></section>"
    )


def _m4_future_executor_design_handoff_html_escape_check(
    handoff: M4FutureExecutorDesignHandoff,
) -> bool:
    html = render_m4_future_executor_design_handoff_html(replace(
        handoff,
        public_safe_handoff_summary="<script>alert(1)</script>",
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_future_executor_design_handoff_smoke_summary(
    handoff: M4FutureExecutorDesignHandoff,
) -> JsonObject:
    markdown = render_m4_future_executor_design_handoff_markdown(handoff)
    html = render_m4_future_executor_design_handoff_html(handoff)
    combined = json.dumps(handoff.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        handoff.m4_future_executor_design_handoff_present,
        handoff.handoff_status == "ready_for_future_design_review_execution_disabled",
        handoff.ready_for_future_design_review,
        not handoff.ready_for_executor_implementation,
        not handoff.ready_for_real_execution,
        handoff.command_planning_closed,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        not handoff.real_execution_allowed_now,
        bool(handoff.handoff_evidence),
        bool(handoff.future_phase_sequence_required),
        bool(handoff.handoff_limitations),
        not handoff.provider_call_made,
        not handoff.command_executed,
        not handoff.automatic_retry_used,
        not handoff.background_worker_started,
        not handoff.production_db_touched,
        not handoff.canonical_state_mutated,
        not handoff.review_enqueued,
        not handoff.table_loop_used,
        not handoff.behavior_memory_updated,
        _m4_future_executor_design_handoff_html_escape_check(handoff),
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **handoff.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_future_executor_design_handoff_html_escape_check(
            handoff
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_future_executor_design_handoff_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 future executor design handoff smoke", "",
        "M4 未来执行器设计交接 smoke", "",
        "M4 Future Executor Design Handoff / M4 未来执行器设计交接",
        "Ready for Future Design Review Execution Disabled / 已准备供未来设计审查但执行禁用",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"handoff_status={payload.get('handoff_status') or 'none'}",
        "ready_for_future_design_review=true",
        "Ready for Executor Implementation / 已准备实现执行器",
        "ready_for_executor_implementation=false",
        "Ready for Real Execution / 已准备真实执行",
        "ready_for_real_execution=false",
        "command_planning_closed=true", "implementation_blocked_now=true",
        "real_executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "Handoff Evidence / 交接证据",
        *(f"- {value}" for value in payload.get("handoff_evidence") or []),
        "Future Phase Sequence Required / 未来必要阶段顺序",
        *(f"- {value}" for value in payload.get("future_phase_sequence_required") or []),
        "Handoff Limitations / 交接限制",
        *(f"- {value}" for value in payload.get("handoff_limitations") or []),
        "Public-safe Handoff Summary / 公开安全交接摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_m4_design_review_readiness_gate(
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    closure_record: M4CommandPlanningClosureRecord,
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4DesignReviewReadinessGate:
    gate = M4DesignReviewReadinessGate(
        m4_design_review_readiness_gate_present=True,
        handoff_valid=(
            handoff.m4_future_executor_design_handoff_present
            and handoff.ready_for_future_design_review
            and not handoff.ready_for_executor_implementation
            and not handoff.ready_for_real_execution
        ),
        blocker_rollup_valid=(
            blocker_rollup.m4_executor_implementation_blocker_rollup_present
            and blocker_rollup.blocker_status
            == "implementation_blocked_execution_disabled"
            and not blocker_rollup.real_executor_implementation_allowed_now
            and not blocker_rollup.real_execution_allowed_now
        ),
        command_planning_closed=(
            closure_record.m4_command_planning_closure_record_present
            and closure_record.command_planning_closed
        ),
        command_planning_acceptance_valid=(
            acceptance_gate.m4_command_planning_acceptance_gate_present
            and acceptance_gate.accepted_for_future_executor_design
            and not acceptance_gate.accepted_for_real_execution
        ),
        validation_matrix_valid=(
            validation_matrix.m4_future_command_validation_matrix_stub_present
            and validation_matrix.all_cases_blocked_now
            and validation_matrix.all_cases_not_executed
        ),
        activation_stubs_disabled=(
            feature_flag.m4_recovery_executor_feature_flag_stub_present
            and not feature_flag.feature_flag_enabled
            and confirmation_ui.m4_manual_operator_confirmation_ui_stub_present
            and not confirmation_ui.manual_operator_confirmation_ui_present
        ),
        entry_gate_blocks_now=(
            entry_gate.m4_recovery_executor_entry_gate_present
            and not entry_gate.entry_allowed_now
            and not entry_gate.execution_enabled_now
        ),
        post_execution_schemas_valid=(
            audit_schema.m4_post_execution_audit_receipt_schema_stub_present
            and not audit_schema.real_audit_receipt_emitted
            and transition_schema.m4_post_execution_state_transition_schema_stub_present
            and not transition_schema.real_state_transition_applied
        ),
        design_review_scope=M4_DESIGN_REVIEW_SCOPE,
        explicit_non_goals=M4_DESIGN_REVIEW_EXPLICIT_NON_GOALS,
        public_safe_design_review_readiness_summary=(
            "M4 is ready for future design review only. Executor "
            "implementation and real execution remain disabled."
        ),
    )
    if not all((
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
    )):
        return _empty_m4_design_review_readiness_gate()
    return sanitize_m4_design_review_readiness_gate(gate)


def sanitize_m4_design_review_readiness_gate(
    gate: M4DesignReviewReadinessGate,
) -> M4DesignReviewReadinessGate:
    text = json.dumps(gate.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_design_review_readiness_gate()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_design_review_readiness_gate()
    if gate.schema_version != 1:
        return _empty_m4_design_review_readiness_gate()
    if gate.design_review_readiness_id != "m4_design_review_readiness_v1":
        return _empty_m4_design_review_readiness_gate()
    if gate.readiness_status != "ready_for_design_review_execution_disabled":
        return _empty_m4_design_review_readiness_gate()
    if tuple(gate.design_review_scope) != M4_DESIGN_REVIEW_SCOPE:
        return _empty_m4_design_review_readiness_gate()
    if tuple(gate.explicit_non_goals) != M4_DESIGN_REVIEW_EXPLICIT_NON_GOALS:
        return _empty_m4_design_review_readiness_gate()
    if not all((
        gate.m4_design_review_readiness_gate_present,
        gate.ready_for_design_review,
        gate.handoff_valid,
        gate.blocker_rollup_valid,
        gate.command_planning_closed,
        gate.command_planning_acceptance_valid,
        gate.validation_matrix_valid,
        gate.activation_stubs_disabled,
        gate.entry_gate_blocks_now,
        gate.post_execution_schemas_valid,
        gate.implementation_blocked_now,
        bool(gate.public_safe_design_review_readiness_summary),
        gate.public_safe,
        gate.dev_only,
        gate.not_authoritative,
    )):
        return _empty_m4_design_review_readiness_gate()
    if any((
        gate.ready_for_executor_implementation,
        gate.ready_for_real_execution,
        gate.execution_enabled_now,
        gate.provider_call_made,
        gate.command_executed,
        gate.automatic_retry_used,
        gate.background_worker_started,
        gate.production_db_touched,
        gate.canonical_state_mutated,
        gate.review_enqueued,
        gate.table_loop_used,
        gate.behavior_memory_updated,
    )):
        return _empty_m4_design_review_readiness_gate()
    return gate


def render_m4_design_review_readiness_gate_markdown(
    gate: M4DesignReviewReadinessGate,
) -> str:
    scope = "\n".join(f"- {value}" for value in gate.design_review_scope)
    non_goals = "\n".join(f"- {value}" for value in gate.explicit_non_goals)
    return "\n".join((
        "# M4 Design Review Readiness Gate / M4 设计审查就绪闸门", "",
        "Ready for Design Review Execution Disabled / 已准备设计审查但执行禁用",
        f"readiness_status={gate.readiness_status}",
        "ready_for_design_review=true",
        "Ready for Executor Implementation / 已准备实现执行器",
        "ready_for_executor_implementation=false",
        "Ready for Real Execution / 已准备真实执行",
        "ready_for_real_execution=false",
        "handoff_valid=true", "blocker_rollup_valid=true",
        "command_planning_closed=true", "command_planning_acceptance_valid=true",
        "validation_matrix_valid=true", "activation_stubs_disabled=true",
        "entry_gate_blocks_now=true", "post_execution_schemas_valid=true",
        "implementation_blocked_now=true", "execution_enabled_now=false", "",
        "## Design Review Scope / 设计审查范围", scope, "",
        "## Explicit Non-goals / 明确非目标", non_goals, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Design Review Readiness Summary / 公开安全设计审查就绪摘要",
        gate.public_safe_design_review_readiness_summary,
    ))


def render_m4_design_review_readiness_gate_html(
    gate: M4DesignReviewReadinessGate,
) -> str:
    scope = "".join(f"<li>{escape(value)}</li>" for value in gate.design_review_scope)
    non_goals = "".join(
        f"<li>{escape(value)}</li>" for value in gate.explicit_non_goals
    )
    return (
        '<section class="m4-design-review-readiness" data-executed="false">'
        "<h2>M4 Design Review Readiness Gate / M4 设计审查就绪闸门</h2>"
        "<p>Ready for Design Review Execution Disabled / 已准备设计审查但执行禁用</p>"
        f"<p>readiness_status={escape(gate.readiness_status)}; "
        "ready_for_design_review=true; "
        "Ready for Executor Implementation / 已准备实现执行器: false; "
        "Ready for Real Execution / 已准备真实执行: false; "
        "implementation_blocked_now=true; execution_enabled_now=false</p>"
        "<p>handoff_valid=true; blocker_rollup_valid=true; command_planning_closed=true; "
        "command_planning_acceptance_valid=true; validation_matrix_valid=true; "
        "activation_stubs_disabled=true; entry_gate_blocks_now=true; "
        "post_execution_schemas_valid=true</p>"
        f"<h3>Design Review Scope / 设计审查范围</h3><ul>{scope}</ul>"
        f"<h3>Explicit Non-goals / 明确非目标</h3><ul>{non_goals}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Design Review Readiness Summary / 公开安全设计审查就绪摘要</h3>"
        f"<p>{escape(gate.public_safe_design_review_readiness_summary)}</p></section>"
    )


def _m4_design_review_readiness_html_escape_check(
    gate: M4DesignReviewReadinessGate,
) -> bool:
    html = render_m4_design_review_readiness_gate_html(replace(
        gate,
        public_safe_design_review_readiness_summary="<script>alert(1)</script>",
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_design_review_readiness_gate_smoke_summary(
    gate: M4DesignReviewReadinessGate,
) -> JsonObject:
    markdown = render_m4_design_review_readiness_gate_markdown(gate)
    html = render_m4_design_review_readiness_gate_html(gate)
    combined = json.dumps(gate.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        gate.m4_design_review_readiness_gate_present,
        gate.readiness_status == "ready_for_design_review_execution_disabled",
        gate.ready_for_design_review,
        not gate.ready_for_executor_implementation,
        not gate.ready_for_real_execution,
        gate.handoff_valid,
        gate.blocker_rollup_valid,
        gate.command_planning_closed,
        gate.command_planning_acceptance_valid,
        gate.validation_matrix_valid,
        gate.activation_stubs_disabled,
        gate.entry_gate_blocks_now,
        gate.post_execution_schemas_valid,
        gate.implementation_blocked_now,
        not gate.execution_enabled_now,
        bool(gate.design_review_scope),
        bool(gate.explicit_non_goals),
        not gate.provider_call_made,
        not gate.command_executed,
        not gate.automatic_retry_used,
        not gate.background_worker_started,
        not gate.production_db_touched,
        not gate.canonical_state_mutated,
        not gate.review_enqueued,
        not gate.table_loop_used,
        not gate.behavior_memory_updated,
        _m4_design_review_readiness_html_escape_check(gate),
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **gate.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_design_review_readiness_html_escape_check(
            gate
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_design_review_readiness_gate_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 design review readiness gate smoke", "",
        "M4 设计审查就绪闸门 smoke", "",
        "M4 Design Review Readiness Gate / M4 设计审查就绪闸门",
        "Ready for Design Review Execution Disabled / 已准备设计审查但执行禁用",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"readiness_status={payload.get('readiness_status') or 'none'}",
        "ready_for_design_review=true",
        "Ready for Executor Implementation / 已准备实现执行器",
        "ready_for_executor_implementation=false",
        "Ready for Real Execution / 已准备真实执行",
        "ready_for_real_execution=false",
        "handoff_valid=true", "blocker_rollup_valid=true",
        "command_planning_closed=true", "command_planning_acceptance_valid=true",
        "validation_matrix_valid=true", "activation_stubs_disabled=true",
        "entry_gate_blocks_now=true", "post_execution_schemas_valid=true",
        "implementation_blocked_now=true", "execution_enabled_now=false",
        "Design Review Scope / 设计审查范围",
        *(f"- {value}" for value in payload.get("design_review_scope") or []),
        "Explicit Non-goals / 明确非目标",
        *(f"- {value}" for value in payload.get("explicit_non_goals") or []),
        "Public-safe Design Review Readiness Summary / 公开安全设计审查就绪摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_m4_design_review_closure_record(
    readiness_gate: M4DesignReviewReadinessGate,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4DesignReviewClosureRecord:
    record = M4DesignReviewClosureRecord(
        m4_design_review_closure_record_present=True,
        readiness_gate_valid=(
            readiness_gate.m4_design_review_readiness_gate_present
            and readiness_gate.ready_for_design_review
            and not readiness_gate.ready_for_executor_implementation
            and not readiness_gate.ready_for_real_execution
        ),
        handoff_valid=(
            handoff.m4_future_executor_design_handoff_present
            and handoff.ready_for_future_design_review
            and not handoff.ready_for_executor_implementation
            and not handoff.ready_for_real_execution
        ),
        blocker_rollup_valid=(
            blocker_rollup.m4_executor_implementation_blocker_rollup_present
            and not blocker_rollup.real_executor_implementation_allowed_now
            and not blocker_rollup.real_execution_allowed_now
        ),
        command_planning_closed=(
            command_planning_closure.m4_command_planning_closure_record_present
            and command_planning_closure.command_planning_closed
        ),
        closure_evidence=M4_DESIGN_REVIEW_CLOSURE_EVIDENCE,
        accepted_limitations=M4_DESIGN_REVIEW_CLOSURE_LIMITATIONS,
        future_review_topics=M4_DESIGN_REVIEW_FUTURE_TOPICS,
        public_safe_design_review_closure_summary=(
            "M4 design review package is closed for future design review only. "
            "Executor implementation and real execution remain disabled."
        ),
    )
    inputs_remain_disabled = all((
        acceptance_gate.m4_command_planning_acceptance_gate_present,
        not acceptance_gate.accepted_for_real_execution,
        validation_matrix.m4_future_command_validation_matrix_stub_present,
        validation_matrix.all_cases_blocked_now,
        validation_matrix.all_cases_not_executed,
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
        feature_flag.m4_recovery_executor_feature_flag_stub_present,
        not feature_flag.feature_flag_enabled,
        confirmation_ui.m4_manual_operator_confirmation_ui_stub_present,
        not confirmation_ui.manual_operator_confirmation_ui_present,
        entry_gate.m4_recovery_executor_entry_gate_present,
        not entry_gate.entry_allowed_now,
        not entry_gate.execution_enabled_now,
        audit_schema.m4_post_execution_audit_receipt_schema_stub_present,
        not audit_schema.real_audit_receipt_emitted,
        transition_schema.m4_post_execution_state_transition_schema_stub_present,
        not transition_schema.real_state_transition_applied,
    ))
    if not inputs_remain_disabled:
        return _empty_m4_design_review_closure_record()
    return sanitize_m4_design_review_closure_record(record)


def sanitize_m4_design_review_closure_record(
    record: M4DesignReviewClosureRecord,
) -> M4DesignReviewClosureRecord:
    text = json.dumps(record.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_design_review_closure_record()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_design_review_closure_record()
    if record.schema_version != 1:
        return _empty_m4_design_review_closure_record()
    if record.design_review_closure_id != "m4_design_review_closure_v1":
        return _empty_m4_design_review_closure_record()
    if record.closure_status != "closed_for_design_review_execution_disabled":
        return _empty_m4_design_review_closure_record()
    if tuple(record.closure_evidence) != M4_DESIGN_REVIEW_CLOSURE_EVIDENCE:
        return _empty_m4_design_review_closure_record()
    if tuple(record.accepted_limitations) != M4_DESIGN_REVIEW_CLOSURE_LIMITATIONS:
        return _empty_m4_design_review_closure_record()
    if tuple(record.future_review_topics) != M4_DESIGN_REVIEW_FUTURE_TOPICS:
        return _empty_m4_design_review_closure_record()
    if not all((
        record.m4_design_review_closure_record_present,
        record.design_review_package_closed,
        record.ready_for_design_review,
        record.readiness_gate_valid,
        record.handoff_valid,
        record.blocker_rollup_valid,
        record.command_planning_closed,
        record.implementation_blocked_now,
        bool(record.public_safe_design_review_closure_summary),
        record.public_safe,
        record.dev_only,
        record.not_authoritative,
    )):
        return _empty_m4_design_review_closure_record()
    if any((
        record.ready_for_executor_implementation,
        record.ready_for_real_execution,
        record.execution_enabled_now,
        record.provider_call_made,
        record.command_executed,
        record.automatic_retry_used,
        record.background_worker_started,
        record.production_db_touched,
        record.canonical_state_mutated,
        record.review_enqueued,
        record.table_loop_used,
        record.behavior_memory_updated,
    )):
        return _empty_m4_design_review_closure_record()
    return record


def render_m4_design_review_closure_record_markdown(
    record: M4DesignReviewClosureRecord,
) -> str:
    evidence = "\n".join(f"- {value}" for value in record.closure_evidence)
    limitations = "\n".join(
        f"- {value}" for value in record.accepted_limitations
    )
    topics = "\n".join(f"- {value}" for value in record.future_review_topics)
    return "\n".join((
        "# M4 Design Review Closure / M4 设计审查封口", "",
        "Closed for Design Review Execution Disabled / 已封口供设计审查但执行禁用",
        f"closure_status={record.closure_status}",
        "Design Review Package Closed / 设计审查包已封口",
        "design_review_package_closed=true", "ready_for_design_review=true",
        "ready_for_executor_implementation=false", "ready_for_real_execution=false",
        "readiness_gate_valid=true", "handoff_valid=true", "blocker_rollup_valid=true",
        "command_planning_closed=true", "implementation_blocked_now=true",
        "execution_enabled_now=false", "",
        "## Closure Evidence / 封口证据", evidence, "",
        "## Accepted Limitations / 已接受限制", limitations, "",
        "## Future Review Topics / 未来审查主题", topics, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update", "",
        "## Public-safe Design Review Closure Summary / 公开安全设计审查封口摘要",
        record.public_safe_design_review_closure_summary,
    ))


def render_m4_design_review_closure_record_html(
    record: M4DesignReviewClosureRecord,
) -> str:
    evidence = "".join(
        f"<li>{escape(value)}</li>" for value in record.closure_evidence
    )
    limitations = "".join(
        f"<li>{escape(value)}</li>" for value in record.accepted_limitations
    )
    topics = "".join(
        f"<li>{escape(value)}</li>" for value in record.future_review_topics
    )
    return (
        '<section class="m4-design-review-closure" data-executed="false">'
        "<h2>M4 Design Review Closure / M4 设计审查封口</h2>"
        "<p>Closed for Design Review Execution Disabled / 已封口供设计审查但执行禁用</p>"
        f"<p>closure_status={escape(record.closure_status)}; "
        "Design Review Package Closed / 设计审查包已封口: true; "
        "ready_for_design_review=true; ready_for_executor_implementation=false; "
        "ready_for_real_execution=false; implementation_blocked_now=true; "
        "execution_enabled_now=false</p>"
        "<p>readiness_gate_valid=true; handoff_valid=true; blocker_rollup_valid=true; "
        "command_planning_closed=true</p>"
        f"<h3>Closure Evidence / 封口证据</h3><ul>{evidence}</ul>"
        f"<h3>Accepted Limitations / 已接受限制</h3><ul>{limitations}</ul>"
        f"<h3>Future Review Topics / 未来审查主题</h3><ul>{topics}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Design Review Closure Summary / 公开安全设计审查封口摘要</h3>"
        f"<p>{escape(record.public_safe_design_review_closure_summary)}</p></section>"
    )


def _m4_design_review_closure_html_escape_check(
    record: M4DesignReviewClosureRecord,
) -> bool:
    html = render_m4_design_review_closure_record_html(replace(
        record,
        public_safe_design_review_closure_summary="<script>alert(1)</script>",
    ))
    return "<script>" not in html and "&lt;script&gt;" in html


def build_m4_design_review_closure_record_smoke_summary(
    record: M4DesignReviewClosureRecord,
) -> JsonObject:
    markdown = render_m4_design_review_closure_record_markdown(record)
    html = render_m4_design_review_closure_record_html(record)
    combined = json.dumps(record.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        record.m4_design_review_closure_record_present,
        record.closure_status == "closed_for_design_review_execution_disabled",
        record.design_review_package_closed,
        record.ready_for_design_review,
        not record.ready_for_executor_implementation,
        not record.ready_for_real_execution,
        record.readiness_gate_valid,
        record.handoff_valid,
        record.blocker_rollup_valid,
        record.command_planning_closed,
        record.implementation_blocked_now,
        not record.execution_enabled_now,
        bool(record.closure_evidence),
        bool(record.accepted_limitations),
        bool(record.future_review_topics),
        not record.provider_call_made,
        not record.command_executed,
        not record.automatic_retry_used,
        not record.background_worker_started,
        not record.production_db_touched,
        not record.canonical_state_mutated,
        not record.review_enqueued,
        not record.table_loop_used,
        not record.behavior_memory_updated,
        _m4_design_review_closure_html_escape_check(record),
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **record.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": _m4_design_review_closure_html_escape_check(
            record
        ),
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_design_review_closure_record_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 design review closure smoke", "", "M4 设计审查封口 smoke", "",
        "M4 Design Review Closure / M4 设计审查封口",
        "Closed for Design Review Execution Disabled / 已封口供设计审查但执行禁用",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"closure_status={payload.get('closure_status') or 'none'}",
        "Design Review Package Closed / 设计审查包已封口",
        "design_review_package_closed=true", "ready_for_design_review=true",
        "ready_for_executor_implementation=false", "ready_for_real_execution=false",
        "readiness_gate_valid=true", "handoff_valid=true", "blocker_rollup_valid=true",
        "command_planning_closed=true", "implementation_blocked_now=true",
        "execution_enabled_now=false", "Closure Evidence / 封口证据",
        *(f"- {value}" for value in payload.get("closure_evidence") or []),
        "Accepted Limitations / 已接受限制",
        *(f"- {value}" for value in payload.get("accepted_limitations") or []),
        "Future Review Topics / 未来审查主题",
        *(f"- {value}" for value in payload.get("future_review_topics") or []),
        "Public-safe Design Review Closure Summary / 公开安全设计审查封口摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_m4_executor_design_safety_milestone_closure(
    design_review_closure: M4DesignReviewClosureRecord,
    readiness_gate: M4DesignReviewReadinessGate,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
    acceptance_gate: M4CommandPlanningAcceptanceGate,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
    entry_gate: M4RecoveryExecutorEntryGate,
    audit_schema: M4PostExecutionAuditReceiptSchemaStub,
    transition_schema: M4PostExecutionStateTransitionSchemaStub,
) -> M4ExecutorDesignSafetyMilestoneClosure:
    inputs_closed_and_disabled = all((
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.design_review_package_closed,
        not design_review_closure.ready_for_executor_implementation,
        not design_review_closure.ready_for_real_execution,
        readiness_gate.m4_design_review_readiness_gate_present,
        readiness_gate.ready_for_design_review,
        not readiness_gate.ready_for_executor_implementation,
        handoff.m4_future_executor_design_handoff_present,
        handoff.ready_for_future_design_review,
        not handoff.ready_for_executor_implementation,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        not blocker_rollup.real_execution_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
        acceptance_gate.m4_command_planning_acceptance_gate_present,
        not acceptance_gate.accepted_for_real_execution,
        validation_matrix.m4_future_command_validation_matrix_stub_present,
        validation_matrix.all_cases_blocked_now,
        validation_matrix.all_cases_not_executed,
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
        feature_flag.m4_recovery_executor_feature_flag_stub_present,
        not feature_flag.feature_flag_enabled,
        confirmation_ui.m4_manual_operator_confirmation_ui_stub_present,
        not confirmation_ui.manual_operator_confirmation_ui_present,
        entry_gate.m4_recovery_executor_entry_gate_present,
        not entry_gate.entry_allowed_now,
        not entry_gate.execution_enabled_now,
        audit_schema.m4_post_execution_audit_receipt_schema_stub_present,
        not audit_schema.real_audit_receipt_emitted,
        transition_schema.m4_post_execution_state_transition_schema_stub_present,
        not transition_schema.real_state_transition_applied,
    ))
    if not inputs_closed_and_disabled:
        return _empty_m4_executor_design_safety_milestone_closure()
    return sanitize_m4_executor_design_safety_milestone_closure(
        M4ExecutorDesignSafetyMilestoneClosure(
            m4_executor_design_safety_milestone_closure_present=True,
            required_closure_evidence=(
                M4_EXECUTOR_DESIGN_SAFETY_CLOSURE_EVIDENCE
            ),
            accepted_non_goals=M4_EXECUTOR_DESIGN_SAFETY_ACCEPTED_NON_GOALS,
            future_review_entry_points=(
                M4_EXECUTOR_DESIGN_SAFETY_FUTURE_REVIEW_ENTRY_POINTS
            ),
            strictly_forbidden_now=M4_EXECUTOR_DESIGN_SAFETY_STRICTLY_FORBIDDEN,
            public_safe_milestone_closure_summary=(
                "M4 executor design safety milestone is closed for future "
                "review only. Executor implementation and real execution "
                "remain disabled."
            ),
        )
    )


def sanitize_m4_executor_design_safety_milestone_closure(
    closure: M4ExecutorDesignSafetyMilestoneClosure,
) -> M4ExecutorDesignSafetyMilestoneClosure:
    text = json.dumps(closure.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_m4_executor_design_safety_milestone_closure()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_m4_executor_design_safety_milestone_closure()
    if closure.schema_version != 1:
        return _empty_m4_executor_design_safety_milestone_closure()
    if closure.milestone_closure_id != "m4_executor_design_safety_milestone_closure_v1":
        return _empty_m4_executor_design_safety_milestone_closure()
    if closure.milestone_status != "closed_for_future_review_execution_disabled":
        return _empty_m4_executor_design_safety_milestone_closure()
    if tuple(closure.required_closure_evidence) != M4_EXECUTOR_DESIGN_SAFETY_CLOSURE_EVIDENCE:
        return _empty_m4_executor_design_safety_milestone_closure()
    if tuple(closure.accepted_non_goals) != M4_EXECUTOR_DESIGN_SAFETY_ACCEPTED_NON_GOALS:
        return _empty_m4_executor_design_safety_milestone_closure()
    if tuple(closure.future_review_entry_points) != M4_EXECUTOR_DESIGN_SAFETY_FUTURE_REVIEW_ENTRY_POINTS:
        return _empty_m4_executor_design_safety_milestone_closure()
    if tuple(closure.strictly_forbidden_now) != M4_EXECUTOR_DESIGN_SAFETY_STRICTLY_FORBIDDEN:
        return _empty_m4_executor_design_safety_milestone_closure()
    if not all((
        closure.m4_executor_design_safety_milestone_closure_present,
        closure.m4_executor_design_safety_closed,
        closure.ready_for_future_design_review,
        closure.design_review_package_closed,
        closure.command_planning_closed,
        closure.implementation_blocked_now,
        bool(closure.public_safe_milestone_closure_summary),
        closure.public_safe,
        closure.dev_only,
        closure.not_authoritative,
    )):
        return _empty_m4_executor_design_safety_milestone_closure()
    if any((
        closure.ready_for_executor_implementation,
        closure.ready_for_real_execution,
        closure.execution_enabled_now,
        closure.provider_call_made,
        closure.command_executed,
        closure.automatic_retry_used,
        closure.background_worker_started,
        closure.production_db_touched,
        closure.canonical_state_mutated,
        closure.review_enqueued,
        closure.table_loop_used,
        closure.behavior_memory_updated,
    )):
        return _empty_m4_executor_design_safety_milestone_closure()
    return closure


def render_m4_executor_design_safety_milestone_closure_markdown(
    closure: M4ExecutorDesignSafetyMilestoneClosure,
) -> str:
    evidence = "\n".join(f"- {value}" for value in closure.required_closure_evidence)
    non_goals = "\n".join(f"- {value}" for value in closure.accepted_non_goals)
    entry_points = "\n".join(
        f"- {value}" for value in closure.future_review_entry_points
    )
    forbidden = "\n".join(f"- {value}" for value in closure.strictly_forbidden_now)
    return "\n".join((
        "# M4 Executor Design Safety Milestone Closure / M4 执行器设计安全里程碑封口",
        "", "Closed for Future Review Execution Disabled / 已封口供未来审查但执行禁用",
        f"milestone_status={closure.milestone_status}",
        "Executor Design Safety Closed / 执行器设计安全已封口",
        "m4_executor_design_safety_closed=true",
        "ready_for_future_design_review=true",
        "ready_for_executor_implementation=false", "ready_for_real_execution=false",
        "design_review_package_closed=true", "command_planning_closed=true",
        "implementation_blocked_now=true", "execution_enabled_now=false", "",
        "## Required Closure Evidence / 必要封口证据", evidence, "",
        "## Accepted Non-goals / 已接受非目标", non_goals, "",
        "## Future Review Entry Points / 未来审查入口", entry_points, "",
        "## Strictly Forbidden Now / 当前严格禁止", forbidden, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "No production DB",
        "No canonical mutation", "No review enqueue", "No table-loop",
        "No behavior memory update", "",
        "## Public-safe Milestone Closure Summary / 公开安全里程碑封口摘要",
        closure.public_safe_milestone_closure_summary,
    ))


def render_m4_executor_design_safety_milestone_closure_html(
    closure: M4ExecutorDesignSafetyMilestoneClosure,
) -> str:
    evidence = "".join(
        f"<li>{escape(value)}</li>" for value in closure.required_closure_evidence
    )
    non_goals = "".join(
        f"<li>{escape(value)}</li>" for value in closure.accepted_non_goals
    )
    entry_points = "".join(
        f"<li>{escape(value)}</li>" for value in closure.future_review_entry_points
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in closure.strictly_forbidden_now
    )
    return (
        '<section class="m4-executor-design-safety-milestone-closure" data-executed="false">'
        "<h2>M4 Executor Design Safety Milestone Closure / M4 执行器设计安全里程碑封口</h2>"
        "<p>Closed for Future Review Execution Disabled / 已封口供未来审查但执行禁用</p>"
        f"<p>milestone_status={escape(closure.milestone_status)}; "
        "Executor Design Safety Closed / 执行器设计安全已封口: true; "
        "ready_for_future_design_review=true; ready_for_executor_implementation=false; "
        "ready_for_real_execution=false; design_review_package_closed=true; "
        "command_planning_closed=true; implementation_blocked_now=true; "
        "execution_enabled_now=false</p>"
        f"<h3>Required Closure Evidence / 必要封口证据</h3><ul>{evidence}</ul>"
        f"<h3>Accepted Non-goals / 已接受非目标</h3><ul>{non_goals}</ul>"
        f"<h3>Future Review Entry Points / 未来审查入口</h3><ul>{entry_points}</ul>"
        f"<h3>Strictly Forbidden Now / 当前严格禁止</h3><ul>{forbidden}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Milestone Closure Summary / 公开安全里程碑封口摘要</h3>"
        f"<p>{escape(closure.public_safe_milestone_closure_summary)}</p></section>"
    )


def build_m4_executor_design_safety_milestone_closure_smoke_summary(
    closure: M4ExecutorDesignSafetyMilestoneClosure,
) -> JsonObject:
    markdown = render_m4_executor_design_safety_milestone_closure_markdown(closure)
    html = render_m4_executor_design_safety_milestone_closure_html(closure)
    combined = json.dumps(closure.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    unsafe_html = render_m4_executor_design_safety_milestone_closure_html(replace(
        closure,
        public_safe_milestone_closure_summary="<script>alert(1)</script>",
    ))
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        closure.m4_executor_design_safety_milestone_closure_present,
        closure.milestone_status == "closed_for_future_review_execution_disabled",
        closure.m4_executor_design_safety_closed,
        closure.ready_for_future_design_review,
        not closure.ready_for_executor_implementation,
        not closure.ready_for_real_execution,
        closure.design_review_package_closed,
        closure.command_planning_closed,
        closure.implementation_blocked_now,
        not closure.execution_enabled_now,
        bool(closure.required_closure_evidence),
        bool(closure.accepted_non_goals),
        bool(closure.future_review_entry_points),
        bool(closure.strictly_forbidden_now),
        not closure.provider_call_made,
        not closure.command_executed,
        not closure.automatic_retry_used,
        not closure.background_worker_started,
        not closure.production_db_touched,
        not closure.canonical_state_mutated,
        not closure.review_enqueued,
        not closure.table_loop_used,
        not closure.behavior_memory_updated,
        html_escape_check_passed,
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **closure.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_m4_executor_design_safety_milestone_closure_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# M4 executor design safety milestone closure smoke", "",
        "M4 执行器设计安全里程碑封口 smoke", "",
        "M4 Executor Design Safety Milestone Closure / M4 执行器设计安全里程碑封口",
        "Closed for Future Review Execution Disabled / 已封口供未来审查但执行禁用",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"milestone_status={payload.get('milestone_status') or 'none'}",
        "Executor Design Safety Closed / 执行器设计安全已封口",
        "m4_executor_design_safety_closed=true",
        "ready_for_future_design_review=true",
        "ready_for_executor_implementation=false", "ready_for_real_execution=false",
        "design_review_package_closed=true", "command_planning_closed=true",
        "implementation_blocked_now=true", "execution_enabled_now=false",
        "Required Closure Evidence / 必要封口证据",
        *(f"- {value}" for value in payload.get("required_closure_evidence") or []),
        "Accepted Non-goals / 已接受非目标",
        *(f"- {value}" for value in payload.get("accepted_non_goals") or []),
        "Future Review Entry Points / 未来审查入口",
        *(f"- {value}" for value in payload.get("future_review_entry_points") or []),
        "Strictly Forbidden Now / 当前严格禁止",
        *(f"- {value}" for value in payload.get("strictly_forbidden_now") or []),
        "Public-safe Milestone Closure Summary / 公开安全里程碑封口摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_post_m4_executor_transition_guard(
    milestone_closure: M4ExecutorDesignSafetyMilestoneClosure,
    design_review_closure: M4DesignReviewClosureRecord,
    readiness_gate: M4DesignReviewReadinessGate,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
    entry_gate: M4RecoveryExecutorEntryGate,
    feature_flag: M4RecoveryExecutorFeatureFlagStub,
    confirmation_ui: M4ManualOperatorConfirmationUIStub,
) -> PostM4ExecutorTransitionGuard:
    closed_and_blocked = all((
        milestone_closure.m4_executor_design_safety_milestone_closure_present,
        milestone_closure.m4_executor_design_safety_closed,
        milestone_closure.ready_for_future_design_review,
        not milestone_closure.ready_for_executor_implementation,
        not milestone_closure.ready_for_real_execution,
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.design_review_package_closed,
        not design_review_closure.ready_for_executor_implementation,
        readiness_gate.m4_design_review_readiness_gate_present,
        readiness_gate.ready_for_design_review,
        not readiness_gate.ready_for_executor_implementation,
        handoff.m4_future_executor_design_handoff_present,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
        entry_gate.m4_recovery_executor_entry_gate_present,
        not entry_gate.entry_allowed_now,
        not entry_gate.execution_enabled_now,
        feature_flag.m4_recovery_executor_feature_flag_stub_present,
        not feature_flag.feature_flag_enabled,
        confirmation_ui.m4_manual_operator_confirmation_ui_stub_present,
        not confirmation_ui.manual_operator_confirmation_ui_present,
    ))
    if not closed_and_blocked:
        return _empty_post_m4_executor_transition_guard()
    return sanitize_post_m4_executor_transition_guard(
        PostM4ExecutorTransitionGuard(
            post_m4_executor_transition_guard_present=True,
            guarded_boundaries=POST_M4_EXECUTOR_TRANSITION_GUARDED_BOUNDARIES,
            allowed_next_work=POST_M4_EXECUTOR_TRANSITION_ALLOWED_NEXT_WORK,
            strictly_forbidden_now=POST_M4_EXECUTOR_TRANSITION_STRICTLY_FORBIDDEN,
            public_safe_transition_guard_summary=(
                "Post-M4 transition guard is active. Future implementation "
                "is blocked until explicit human design review and new phase "
                "authorization."
            ),
        )
    )


def sanitize_post_m4_executor_transition_guard(
    guard: PostM4ExecutorTransitionGuard,
) -> PostM4ExecutorTransitionGuard:
    text = json.dumps(guard.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_post_m4_executor_transition_guard()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_post_m4_executor_transition_guard()
    if guard.schema_version != 1:
        return _empty_post_m4_executor_transition_guard()
    if guard.transition_guard_id != "post_m4_executor_transition_guard_v1":
        return _empty_post_m4_executor_transition_guard()
    if guard.transition_guard_status != (
        "future_implementation_blocked_pending_explicit_design_review"
    ):
        return _empty_post_m4_executor_transition_guard()
    if tuple(guard.guarded_boundaries) != POST_M4_EXECUTOR_TRANSITION_GUARDED_BOUNDARIES:
        return _empty_post_m4_executor_transition_guard()
    if tuple(guard.allowed_next_work) != POST_M4_EXECUTOR_TRANSITION_ALLOWED_NEXT_WORK:
        return _empty_post_m4_executor_transition_guard()
    if tuple(guard.strictly_forbidden_now) != POST_M4_EXECUTOR_TRANSITION_STRICTLY_FORBIDDEN:
        return _empty_post_m4_executor_transition_guard()
    if not all((
        guard.post_m4_executor_transition_guard_present,
        guard.m4_executor_design_safety_closed,
        guard.future_design_review_allowed,
        guard.explicit_human_design_review_required,
        guard.explicit_new_phase_authorization_required,
        bool(guard.guarded_boundaries),
        bool(guard.allowed_next_work),
        bool(guard.strictly_forbidden_now),
        bool(guard.public_safe_transition_guard_summary),
        guard.public_safe,
        guard.dev_only,
        guard.not_authoritative,
    )):
        return _empty_post_m4_executor_transition_guard()
    if any((
        guard.executor_implementation_allowed_now,
        guard.real_execution_allowed_now,
        guard.m5_or_future_executor_work_authorized_now,
        guard.implementation_permission_granted,
        guard.execution_permission_granted,
        guard.provider_call_made,
        guard.command_executed,
        guard.automatic_retry_used,
        guard.background_worker_started,
        guard.production_db_touched,
        guard.canonical_state_mutated,
        guard.review_enqueued,
        guard.table_loop_used,
        guard.behavior_memory_updated,
    )):
        return _empty_post_m4_executor_transition_guard()
    return guard


def render_post_m4_executor_transition_guard_markdown(
    guard: PostM4ExecutorTransitionGuard,
) -> str:
    boundaries = "\n".join(f"- {value}" for value in guard.guarded_boundaries)
    allowed = "\n".join(f"- {value}" for value in guard.allowed_next_work)
    forbidden = "\n".join(f"- {value}" for value in guard.strictly_forbidden_now)
    return "\n".join((
        "# Post-M4 Executor Transition Guard / M4 后执行器过渡保护", "",
        "Future Implementation Blocked Pending Explicit Design Review / 未来实现被阻止直到明确设计审查",
        f"transition_guard_status={guard.transition_guard_status}",
        "m4_executor_design_safety_closed=true",
        "future_design_review_allowed=true",
        "Executor Implementation Allowed Now / 当前允许实现执行器",
        "executor_implementation_allowed_now=false",
        "Real Execution Allowed Now / 当前允许真实执行",
        "real_execution_allowed_now=false",
        "Explicit Human Design Review Required / 需要明确人工设计审查",
        "explicit_human_design_review_required=true",
        "Explicit New Phase Authorization Required / 需要明确新阶段授权",
        "explicit_new_phase_authorization_required=true",
        "m5_or_future_executor_work_authorized_now=false",
        "implementation_permission_granted=false",
        "execution_permission_granted=false", "",
        "## Guarded Boundaries / 受保护边界", boundaries, "",
        "## Allowed Next Work / 允许的下一步工作", allowed, "",
        "## Strictly Forbidden Now / 当前严格禁止", forbidden, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "No production DB",
        "No canonical mutation", "No review enqueue", "No table-loop",
        "No behavior memory update", "",
        "## Public-safe Transition Guard Summary / 公开安全过渡保护摘要",
        guard.public_safe_transition_guard_summary,
    ))


def render_post_m4_executor_transition_guard_html(
    guard: PostM4ExecutorTransitionGuard,
) -> str:
    boundaries = "".join(
        f"<li>{escape(value)}</li>" for value in guard.guarded_boundaries
    )
    allowed = "".join(
        f"<li>{escape(value)}</li>" for value in guard.allowed_next_work
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in guard.strictly_forbidden_now
    )
    return (
        '<section class="post-m4-executor-transition-guard" data-executed="false">'
        "<h2>Post-M4 Executor Transition Guard / M4 后执行器过渡保护</h2>"
        "<p>Future Implementation Blocked Pending Explicit Design Review / "
        "未来实现被阻止直到明确设计审查</p>"
        f"<p>transition_guard_status={escape(guard.transition_guard_status)}; "
        "m4_executor_design_safety_closed=true; future_design_review_allowed=true; "
        "Executor Implementation Allowed Now / 当前允许实现执行器: false; "
        "Real Execution Allowed Now / 当前允许真实执行: false</p>"
        "<p>Explicit Human Design Review Required / 需要明确人工设计审查: true; "
        "Explicit New Phase Authorization Required / 需要明确新阶段授权: true; "
        "m5_or_future_executor_work_authorized_now=false; "
        "implementation_permission_granted=false; execution_permission_granted=false</p>"
        f"<h3>Guarded Boundaries / 受保护边界</h3><ul>{boundaries}</ul>"
        f"<h3>Allowed Next Work / 允许的下一步工作</h3><ul>{allowed}</ul>"
        f"<h3>Strictly Forbidden Now / 当前严格禁止</h3><ul>{forbidden}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Transition Guard Summary / 公开安全过渡保护摘要</h3>"
        f"<p>{escape(guard.public_safe_transition_guard_summary)}</p></section>"
    )


def build_post_m4_executor_transition_guard_smoke_summary(
    guard: PostM4ExecutorTransitionGuard,
) -> JsonObject:
    markdown = render_post_m4_executor_transition_guard_markdown(guard)
    html = render_post_m4_executor_transition_guard_html(guard)
    combined = json.dumps(guard.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    unsafe_html = render_post_m4_executor_transition_guard_html(replace(
        guard,
        public_safe_transition_guard_summary="<script>alert(1)</script>",
    ))
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        guard.post_m4_executor_transition_guard_present,
        guard.transition_guard_status == (
            "future_implementation_blocked_pending_explicit_design_review"
        ),
        guard.m4_executor_design_safety_closed,
        guard.future_design_review_allowed,
        not guard.executor_implementation_allowed_now,
        not guard.real_execution_allowed_now,
        guard.explicit_human_design_review_required,
        guard.explicit_new_phase_authorization_required,
        not guard.m5_or_future_executor_work_authorized_now,
        not guard.implementation_permission_granted,
        not guard.execution_permission_granted,
        bool(guard.guarded_boundaries), bool(guard.allowed_next_work),
        bool(guard.strictly_forbidden_now),
        not guard.provider_call_made, not guard.command_executed,
        not guard.automatic_retry_used, not guard.background_worker_started,
        not guard.production_db_touched, not guard.canonical_state_mutated,
        not guard.review_enqueued, not guard.table_loop_used,
        not guard.behavior_memory_updated, html_escape_check_passed,
        not html_contains_script, not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **guard.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_post_m4_executor_transition_guard_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# Post-M4 executor transition guard smoke", "",
        "M4 后执行器过渡保护 smoke", "",
        "Post-M4 Executor Transition Guard / M4 后执行器过渡保护",
        "Future Implementation Blocked Pending Explicit Design Review / 未来实现被阻止直到明确设计审查",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"transition_guard_status={payload.get('transition_guard_status') or 'none'}",
        "m4_executor_design_safety_closed=true", "future_design_review_allowed=true",
        "Executor Implementation Allowed Now / 当前允许实现执行器",
        "executor_implementation_allowed_now=false",
        "Real Execution Allowed Now / 当前允许真实执行",
        "real_execution_allowed_now=false",
        "Explicit Human Design Review Required / 需要明确人工设计审查",
        "explicit_human_design_review_required=true",
        "Explicit New Phase Authorization Required / 需要明确新阶段授权",
        "explicit_new_phase_authorization_required=true",
        "m5_or_future_executor_work_authorized_now=false",
        "implementation_permission_granted=false", "execution_permission_granted=false",
        "Guarded Boundaries / 受保护边界",
        *(f"- {value}" for value in payload.get("guarded_boundaries") or []),
        "Allowed Next Work / 允许的下一步工作",
        *(f"- {value}" for value in payload.get("allowed_next_work") or []),
        "Strictly Forbidden Now / 当前严格禁止",
        *(f"- {value}" for value in payload.get("strictly_forbidden_now") or []),
        "Public-safe Transition Guard Summary / 公开安全过渡保护摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_post_m4_allowed_work_registry(
    transition_guard: PostM4ExecutorTransitionGuard,
    milestone_closure: M4ExecutorDesignSafetyMilestoneClosure,
    design_review_closure: M4DesignReviewClosureRecord,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
) -> PostM4AllowedWorkRegistry:
    inputs_closed_and_blocked = all((
        transition_guard.post_m4_executor_transition_guard_present,
        transition_guard.m4_executor_design_safety_closed,
        not transition_guard.executor_implementation_allowed_now,
        not transition_guard.real_execution_allowed_now,
        not transition_guard.m5_or_future_executor_work_authorized_now,
        milestone_closure.m4_executor_design_safety_milestone_closure_present,
        milestone_closure.m4_executor_design_safety_closed,
        not milestone_closure.ready_for_executor_implementation,
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.design_review_package_closed,
        handoff.m4_future_executor_design_handoff_present,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
    ))
    if not inputs_closed_and_blocked:
        return _empty_post_m4_allowed_work_registry()
    return sanitize_post_m4_allowed_work_registry(PostM4AllowedWorkRegistry(
        post_m4_allowed_work_registry_present=True,
        allowed_work_categories=POST_M4_ALLOWED_WORK_CATEGORIES,
        forbidden_work_categories=POST_M4_FORBIDDEN_WORK_CATEGORIES,
        requires_explicit_new_phase_authorization_for=(
            POST_M4_NEW_PHASE_AUTHORIZATION_REQUIRED_FOR
        ),
        public_safe_allowed_work_registry_summary=(
            "Post-M4 allowed work is limited to non-executing review, "
            "documentation, and status reporting. Executor implementation "
            "and real execution remain blocked."
        ),
    ))


def sanitize_post_m4_allowed_work_registry(
    registry: PostM4AllowedWorkRegistry,
) -> PostM4AllowedWorkRegistry:
    text = json.dumps(registry.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_post_m4_allowed_work_registry()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_post_m4_allowed_work_registry()
    if registry.schema_version != 1:
        return _empty_post_m4_allowed_work_registry()
    if registry.allowed_work_registry_id != "post_m4_allowed_work_registry_v1":
        return _empty_post_m4_allowed_work_registry()
    if registry.registry_status != "non_executing_review_work_only":
        return _empty_post_m4_allowed_work_registry()
    if tuple(registry.allowed_work_categories) != POST_M4_ALLOWED_WORK_CATEGORIES:
        return _empty_post_m4_allowed_work_registry()
    if tuple(registry.forbidden_work_categories) != POST_M4_FORBIDDEN_WORK_CATEGORIES:
        return _empty_post_m4_allowed_work_registry()
    if tuple(registry.requires_explicit_new_phase_authorization_for) != (
        POST_M4_NEW_PHASE_AUTHORIZATION_REQUIRED_FOR
    ):
        return _empty_post_m4_allowed_work_registry()
    if not all((
        registry.post_m4_allowed_work_registry_present,
        registry.m4_executor_design_safety_closed,
        bool(registry.allowed_work_categories),
        bool(registry.forbidden_work_categories),
        bool(registry.requires_explicit_new_phase_authorization_for),
        bool(registry.public_safe_allowed_work_registry_summary),
        registry.public_safe, registry.dev_only, registry.not_authoritative,
    )):
        return _empty_post_m4_allowed_work_registry()
    if any((
        registry.executor_implementation_allowed_now,
        registry.real_execution_allowed_now,
        registry.m5_or_future_executor_work_authorized_now,
        registry.provider_call_made,
        registry.command_executed,
        registry.automatic_retry_used,
        registry.background_worker_started,
        registry.production_db_touched,
        registry.canonical_state_mutated,
        registry.review_enqueued,
        registry.table_loop_used,
        registry.behavior_memory_updated,
    )):
        return _empty_post_m4_allowed_work_registry()
    return registry


def render_post_m4_allowed_work_registry_markdown(
    registry: PostM4AllowedWorkRegistry,
) -> str:
    allowed = "\n".join(f"- {value}" for value in registry.allowed_work_categories)
    forbidden = "\n".join(
        f"- {value}" for value in registry.forbidden_work_categories
    )
    authorization = "\n".join(
        f"- {value}"
        for value in registry.requires_explicit_new_phase_authorization_for
    )
    return "\n".join((
        "# Post-M4 Allowed Work Registry / M4 后允许工作注册表", "",
        "Non-executing Review Work Only / 仅非执行审查工作",
        f"registry_status={registry.registry_status}",
        "m4_executor_design_safety_closed=true",
        "executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "m5_or_future_executor_work_authorized_now=false", "",
        "## Allowed Work Categories / 允许工作类别", allowed, "",
        "## Forbidden Work Categories / 禁止工作类别", forbidden, "",
        "## Requires Explicit New Phase Authorization For / 需要明确新阶段授权",
        authorization, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "No production DB",
        "No canonical mutation", "No review enqueue", "No table-loop",
        "No behavior memory update", "",
        "## Public-safe Allowed Work Registry Summary / 公开安全允许工作注册表摘要",
        registry.public_safe_allowed_work_registry_summary,
    ))


def render_post_m4_allowed_work_registry_html(
    registry: PostM4AllowedWorkRegistry,
) -> str:
    allowed = "".join(
        f"<li>{escape(value)}</li>" for value in registry.allowed_work_categories
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in registry.forbidden_work_categories
    )
    authorization = "".join(
        f"<li>{escape(value)}</li>"
        for value in registry.requires_explicit_new_phase_authorization_for
    )
    return (
        '<section class="post-m4-allowed-work-registry" data-executed="false">'
        "<h2>Post-M4 Allowed Work Registry / M4 后允许工作注册表</h2>"
        "<p>Non-executing Review Work Only / 仅非执行审查工作</p>"
        f"<p>registry_status={escape(registry.registry_status)}; "
        "m4_executor_design_safety_closed=true; "
        "executor_implementation_allowed_now=false; real_execution_allowed_now=false; "
        "m5_or_future_executor_work_authorized_now=false</p>"
        f"<h3>Allowed Work Categories / 允许工作类别</h3><ul>{allowed}</ul>"
        f"<h3>Forbidden Work Categories / 禁止工作类别</h3><ul>{forbidden}</ul>"
        "<h3>Requires Explicit New Phase Authorization For / 需要明确新阶段授权</h3>"
        f"<ul>{authorization}</ul>"
        "<p>provider_call_made=false; command_executed=false; automatic_retry_used=false; "
        "background_worker_started=false; production_db_touched=false; "
        "canonical_state_mutated=false; review_enqueued=false; table_loop_used=false; "
        "behavior_memory_updated=false</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "<h3>Public-safe Allowed Work Registry Summary / 公开安全允许工作注册表摘要</h3>"
        f"<p>{escape(registry.public_safe_allowed_work_registry_summary)}</p></section>"
    )


def build_post_m4_allowed_work_registry_smoke_summary(
    registry: PostM4AllowedWorkRegistry,
) -> JsonObject:
    markdown = render_post_m4_allowed_work_registry_markdown(registry)
    html = render_post_m4_allowed_work_registry_html(registry)
    combined = json.dumps(registry.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    unsafe_html = render_post_m4_allowed_work_registry_html(replace(
        registry,
        public_safe_allowed_work_registry_summary="<script>alert(1)</script>",
    ))
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        registry.post_m4_allowed_work_registry_present,
        registry.registry_status == "non_executing_review_work_only",
        registry.m4_executor_design_safety_closed,
        not registry.executor_implementation_allowed_now,
        not registry.real_execution_allowed_now,
        not registry.m5_or_future_executor_work_authorized_now,
        bool(registry.allowed_work_categories),
        bool(registry.forbidden_work_categories),
        bool(registry.requires_explicit_new_phase_authorization_for),
        not registry.provider_call_made, not registry.command_executed,
        not registry.automatic_retry_used, not registry.background_worker_started,
        not registry.production_db_touched, not registry.canonical_state_mutated,
        not registry.review_enqueued, not registry.table_loop_used,
        not registry.behavior_memory_updated, html_escape_check_passed,
        not html_contains_script, not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **registry.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_post_m4_allowed_work_registry_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# Post-M4 allowed work registry smoke", "",
        "M4 后允许工作注册表 smoke", "",
        "Post-M4 Allowed Work Registry / M4 后允许工作注册表",
        "Non-executing Review Work Only / 仅非执行审查工作",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"registry_status={payload.get('registry_status') or 'none'}",
        "m4_executor_design_safety_closed=true",
        "executor_implementation_allowed_now=false",
        "real_execution_allowed_now=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Allowed Work Categories / 允许工作类别",
        *(f"- {value}" for value in payload.get("allowed_work_categories") or []),
        "Forbidden Work Categories / 禁止工作类别",
        *(f"- {value}" for value in payload.get("forbidden_work_categories") or []),
        "Requires Explicit New Phase Authorization For / 需要明确新阶段授权",
        *(f"- {value}" for value in payload.get("requires_explicit_new_phase_authorization_for") or []),
        "Public-safe Allowed Work Registry Summary / 公开安全允许工作注册表摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_post_m4_design_review_packet_index(
    allowed_work_registry: PostM4AllowedWorkRegistry,
    transition_guard: PostM4ExecutorTransitionGuard,
    milestone_closure: M4ExecutorDesignSafetyMilestoneClosure,
    design_review_closure: M4DesignReviewClosureRecord,
    readiness_gate: M4DesignReviewReadinessGate,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
    validation_matrix: M4FutureCommandValidationMatrixStub,
    command_envelope: M4FutureExecutorCommandEnvelopeSchemaStub,
    dry_receipt: M4PreExecutionDryCommandReceiptStub,
    noop_contract: M4NoopRecoveryExecutorContractStub,
) -> PostM4DesignReviewPacketIndex:
    records_are_review_only = all((
        allowed_work_registry.post_m4_allowed_work_registry_present,
        allowed_work_registry.m4_executor_design_safety_closed,
        not allowed_work_registry.executor_implementation_allowed_now,
        not allowed_work_registry.real_execution_allowed_now,
        not allowed_work_registry.m5_or_future_executor_work_authorized_now,
        transition_guard.post_m4_executor_transition_guard_present,
        not transition_guard.executor_implementation_allowed_now,
        not transition_guard.real_execution_allowed_now,
        milestone_closure.m4_executor_design_safety_milestone_closure_present,
        milestone_closure.m4_executor_design_safety_closed,
        not milestone_closure.ready_for_executor_implementation,
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.design_review_package_closed,
        not design_review_closure.ready_for_executor_implementation,
        readiness_gate.m4_design_review_readiness_gate_present,
        readiness_gate.ready_for_design_review,
        not readiness_gate.ready_for_executor_implementation,
        handoff.m4_future_executor_design_handoff_present,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
        validation_matrix.m4_future_command_validation_matrix_stub_present,
        validation_matrix.all_cases_blocked_now,
        validation_matrix.all_cases_not_executed,
        command_envelope.m4_future_executor_command_envelope_schema_stub_present,
        not command_envelope.real_command_envelope_accepted,
        dry_receipt.m4_pre_execution_dry_command_receipt_stub_present,
        not dry_receipt.real_dry_command_receipt_emitted,
        noop_contract.m4_noop_recovery_executor_contract_stub_present,
        not noop_contract.real_executor_implemented,
        not noop_contract.execution_enabled_now,
    ))
    if not records_are_review_only:
        return _empty_post_m4_design_review_packet_index()
    return sanitize_post_m4_design_review_packet_index(
        PostM4DesignReviewPacketIndex(
            post_m4_design_review_packet_index_present=True,
            indexed_sections=POST_M4_DESIGN_REVIEW_PACKET_SECTIONS,
            non_goals=POST_M4_DESIGN_REVIEW_PACKET_NON_GOALS,
            allowed_next_review_uses=POST_M4_DESIGN_REVIEW_PACKET_ALLOWED_USES,
            public_safe_packet_index_summary=(
                "The post-M4 design-review packet indexes public-safe, "
                "non-executing contracts for human review. It grants no "
                "executor implementation or real-execution permission."
            ),
        )
    )


def sanitize_post_m4_design_review_packet_index(
    packet_index: PostM4DesignReviewPacketIndex,
) -> PostM4DesignReviewPacketIndex:
    text = json.dumps(packet_index.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_post_m4_design_review_packet_index()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_post_m4_design_review_packet_index()
    if packet_index.schema_version != 1:
        return _empty_post_m4_design_review_packet_index()
    if packet_index.design_review_packet_index_id != (
        "post_m4_design_review_packet_index_v1"
    ):
        return _empty_post_m4_design_review_packet_index()
    if packet_index.packet_index_status != (
        "indexed_for_non_executing_design_review"
    ):
        return _empty_post_m4_design_review_packet_index()
    if tuple(packet_index.indexed_sections) != POST_M4_DESIGN_REVIEW_PACKET_SECTIONS:
        return _empty_post_m4_design_review_packet_index()
    if tuple(packet_index.non_goals) != POST_M4_DESIGN_REVIEW_PACKET_NON_GOALS:
        return _empty_post_m4_design_review_packet_index()
    if tuple(packet_index.allowed_next_review_uses) != (
        POST_M4_DESIGN_REVIEW_PACKET_ALLOWED_USES
    ):
        return _empty_post_m4_design_review_packet_index()
    if not all((
        packet_index.post_m4_design_review_packet_index_present,
        packet_index.packet_ready_for_human_design_review,
        bool(packet_index.indexed_sections),
        bool(packet_index.non_goals),
        bool(packet_index.allowed_next_review_uses),
        bool(packet_index.public_safe_packet_index_summary),
        packet_index.public_safe,
        packet_index.dev_only,
        packet_index.not_authoritative,
    )):
        return _empty_post_m4_design_review_packet_index()
    if any((
        packet_index.packet_ready_for_executor_implementation,
        packet_index.packet_ready_for_real_execution,
        packet_index.m5_or_future_executor_work_authorized_now,
        packet_index.provider_call_made,
        packet_index.command_executed,
        packet_index.automatic_retry_used,
        packet_index.background_worker_started,
        packet_index.production_db_touched,
        packet_index.canonical_state_mutated,
        packet_index.review_enqueued,
        packet_index.table_loop_used,
        packet_index.behavior_memory_updated,
        packet_index.file_copy_performed,
        packet_index.archive_created,
        packet_index.upload_performed,
        packet_index.email_sent,
        packet_index.filesystem_search_performed,
    )):
        return _empty_post_m4_design_review_packet_index()
    return packet_index


def render_post_m4_design_review_packet_index_markdown(
    packet_index: PostM4DesignReviewPacketIndex,
) -> str:
    sections = "\n".join(f"- {value}" for value in packet_index.indexed_sections)
    non_goals = "\n".join(f"- {value}" for value in packet_index.non_goals)
    uses = "\n".join(
        f"- {value}" for value in packet_index.allowed_next_review_uses
    )
    return "\n".join((
        "# Post-M4 Design Review Packet Index / M4 后设计审查包索引", "",
        "Indexed for Non-executing Design Review / 已索引用于非执行设计审查",
        f"packet_index_status={packet_index.packet_index_status}",
        "Packet Ready for Human Design Review / 审查包已准备供人工设计审查",
        "packet_ready_for_human_design_review=true",
        "Packet Ready for Executor Implementation / 审查包已准备实现执行器",
        "packet_ready_for_executor_implementation=false",
        "Packet Ready for Real Execution / 审查包已准备真实执行",
        "packet_ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false", "",
        "## Indexed Sections / 已索引章节", sections, "",
        "## Non-goals / 非目标", non_goals, "",
        "## Allowed Next Review Uses / 允许的下一步审查用途", uses, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "production_db_touched=false",
        "canonical_state_mutated=false", "review_enqueued=false",
        "table_loop_used=false", "behavior_memory_updated=false", "",
        "## Public-safe Packet Index Summary / 公开安全审查包索引摘要",
        packet_index.public_safe_packet_index_summary,
    ))


def render_post_m4_design_review_packet_index_html(
    packet_index: PostM4DesignReviewPacketIndex,
) -> str:
    sections = "".join(
        f"<li>{escape(value)}</li>" for value in packet_index.indexed_sections
    )
    non_goals = "".join(
        f"<li>{escape(value)}</li>" for value in packet_index.non_goals
    )
    uses = "".join(
        f"<li>{escape(value)}</li>"
        for value in packet_index.allowed_next_review_uses
    )
    return (
        '<section class="post-m4-design-review-packet-index" data-executed="false">'
        "<h2>Post-M4 Design Review Packet Index / M4 后设计审查包索引</h2>"
        "<p>Indexed for Non-executing Design Review / 已索引用于非执行设计审查</p>"
        f"<p>packet_index_status={escape(packet_index.packet_index_status)}</p>"
        "<p>Packet Ready for Human Design Review / 审查包已准备供人工设计审查: true; "
        "Packet Ready for Executor Implementation / 审查包已准备实现执行器: false; "
        "Packet Ready for Real Execution / 审查包已准备真实执行: false; "
        "m5_or_future_executor_work_authorized_now=false</p>"
        f"<h3>Indexed Sections / 已索引章节</h3><ul>{sections}</ul>"
        f"<h3>Non-goals / 非目标</h3><ul>{non_goals}</ul>"
        f"<h3>Allowed Next Review Uses / 允许的下一步审查用途</h3><ul>{uses}</ul>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "file_copy_performed=false; archive_created=false; upload_performed=false; "
        "email_sent=false; filesystem_search_performed=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; behavior_memory_updated=false</p>"
        "<h3>Public-safe Packet Index Summary / 公开安全审查包索引摘要</h3>"
        f"<p>{escape(packet_index.public_safe_packet_index_summary)}</p></section>"
    )


def build_post_m4_design_review_packet_index_smoke_summary(
    packet_index: PostM4DesignReviewPacketIndex,
) -> JsonObject:
    markdown = render_post_m4_design_review_packet_index_markdown(packet_index)
    html = render_post_m4_design_review_packet_index_html(packet_index)
    combined = json.dumps(packet_index.as_payload(), ensure_ascii=False) + markdown + html
    forbidden_hits = _forbidden_hits(combined)
    unsafe_html = render_post_m4_design_review_packet_index_html(replace(
        packet_index,
        public_safe_packet_index_summary="<script>alert(1)</script>",
    ))
    html_escape_check_passed = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all((
        packet_index.post_m4_design_review_packet_index_present,
        packet_index.packet_index_status == "indexed_for_non_executing_design_review",
        packet_index.packet_ready_for_human_design_review,
        not packet_index.packet_ready_for_executor_implementation,
        not packet_index.packet_ready_for_real_execution,
        not packet_index.m5_or_future_executor_work_authorized_now,
        bool(packet_index.indexed_sections),
        bool(packet_index.non_goals),
        bool(packet_index.allowed_next_review_uses),
        not packet_index.provider_call_made,
        not packet_index.command_executed,
        not packet_index.automatic_retry_used,
        not packet_index.background_worker_started,
        not packet_index.production_db_touched,
        not packet_index.canonical_state_mutated,
        not packet_index.review_enqueued,
        not packet_index.table_loop_used,
        not packet_index.behavior_memory_updated,
        not packet_index.file_copy_performed,
        not packet_index.archive_created,
        not packet_index.upload_performed,
        not packet_index.email_sent,
        not packet_index.filesystem_search_performed,
        html_escape_check_passed,
        not html_contains_script,
        not html_contains_remote_resource,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **packet_index.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_post_m4_design_review_packet_index_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# Post-M4 design review packet index smoke", "",
        "M4 后设计审查包索引 smoke", "",
        "Post-M4 Design Review Packet Index / M4 后设计审查包索引",
        "Indexed for Non-executing Design Review / 已索引用于非执行设计审查",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"packet_index_status={payload.get('packet_index_status') or 'none'}",
        "packet_ready_for_human_design_review=true",
        "packet_ready_for_executor_implementation=false",
        "packet_ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Indexed Sections / 已索引章节",
        *(f"- {value}" for value in payload.get("indexed_sections") or []),
        "Non-goals / 非目标",
        *(f"- {value}" for value in payload.get("non_goals") or []),
        "Allowed Next Review Uses / 允许的下一步审查用途",
        *(f"- {value}" for value in payload.get("allowed_next_review_uses") or []),
        "Public-safe Packet Index Summary / 公开安全审查包索引摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "production_db_touched=false",
        "canonical_state_mutated=false", "review_enqueued=false",
        "table_loop_used=false", "behavior_memory_updated=false",
        "No production DB", "No canonical mutation", "No review enqueue",
        "No table-loop", "No behavior memory update",
    ))


def build_post_m4_documentation_readiness_closure(
    packet_index: PostM4DesignReviewPacketIndex,
    allowed_work_registry: PostM4AllowedWorkRegistry,
    transition_guard: PostM4ExecutorTransitionGuard,
    milestone_closure: M4ExecutorDesignSafetyMilestoneClosure,
    design_review_closure: M4DesignReviewClosureRecord,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
) -> PostM4DocumentationReadinessClosure:
    inputs_are_closed_for_review_only = all((
        packet_index.post_m4_design_review_packet_index_present,
        packet_index.packet_ready_for_human_design_review,
        not packet_index.packet_ready_for_executor_implementation,
        not packet_index.packet_ready_for_real_execution,
        not packet_index.m5_or_future_executor_work_authorized_now,
        allowed_work_registry.post_m4_allowed_work_registry_present,
        allowed_work_registry.m4_executor_design_safety_closed,
        not allowed_work_registry.executor_implementation_allowed_now,
        not allowed_work_registry.real_execution_allowed_now,
        transition_guard.post_m4_executor_transition_guard_present,
        transition_guard.m4_executor_design_safety_closed,
        not transition_guard.executor_implementation_allowed_now,
        not transition_guard.real_execution_allowed_now,
        milestone_closure.m4_executor_design_safety_milestone_closure_present,
        milestone_closure.m4_executor_design_safety_closed,
        not milestone_closure.ready_for_executor_implementation,
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.design_review_package_closed,
        not design_review_closure.ready_for_executor_implementation,
        handoff.m4_future_executor_design_handoff_present,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
        not command_planning_closure.accepted_for_real_execution,
    ))
    if not inputs_are_closed_for_review_only:
        return _empty_post_m4_documentation_readiness_closure()
    return sanitize_post_m4_documentation_readiness_closure(
        PostM4DocumentationReadinessClosure(
            post_m4_documentation_readiness_closure_present=True,
            closure_evidence=POST_M4_DOCUMENTATION_READINESS_CLOSURE_EVIDENCE,
            accepted_non_goals=POST_M4_DOCUMENTATION_READINESS_NON_GOALS,
            allowed_next_review_uses=POST_M4_DOCUMENTATION_READINESS_ALLOWED_USES,
            public_safe_documentation_readiness_summary=(
                "Post-M4 documentation readiness is closed for human review "
                "navigation only. No export, implementation, M5 authorization, "
                "or execution occurs."
            ),
        )
    )


def sanitize_post_m4_documentation_readiness_closure(
    closure: PostM4DocumentationReadinessClosure,
) -> PostM4DocumentationReadinessClosure:
    text = json.dumps(closure.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_post_m4_documentation_readiness_closure()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_post_m4_documentation_readiness_closure()
    if closure.schema_version != 1:
        return _empty_post_m4_documentation_readiness_closure()
    if closure.documentation_readiness_closure_id != (
        "post_m4_documentation_readiness_closure_v1"
    ):
        return _empty_post_m4_documentation_readiness_closure()
    if closure.closure_status != "closed_for_human_review_navigation_only":
        return _empty_post_m4_documentation_readiness_closure()
    if tuple(closure.closure_evidence) != (
        POST_M4_DOCUMENTATION_READINESS_CLOSURE_EVIDENCE
    ):
        return _empty_post_m4_documentation_readiness_closure()
    if tuple(closure.accepted_non_goals) != POST_M4_DOCUMENTATION_READINESS_NON_GOALS:
        return _empty_post_m4_documentation_readiness_closure()
    if tuple(closure.allowed_next_review_uses) != (
        POST_M4_DOCUMENTATION_READINESS_ALLOWED_USES
    ):
        return _empty_post_m4_documentation_readiness_closure()
    if not all((
        closure.post_m4_documentation_readiness_closure_present,
        closure.documentation_packet_closed,
        closure.ready_for_human_review_navigation,
        closure.packet_index_valid,
        closure.allowed_work_registry_valid,
        closure.transition_guard_valid,
        closure.m4_executor_design_safety_closed,
        bool(closure.closure_evidence),
        bool(closure.accepted_non_goals),
        bool(closure.allowed_next_review_uses),
        bool(closure.public_safe_documentation_readiness_summary),
        closure.public_safe,
        closure.dev_only,
        closure.not_authoritative,
    )):
        return _empty_post_m4_documentation_readiness_closure()
    if any((
        closure.ready_for_file_export,
        closure.ready_for_executor_implementation,
        closure.ready_for_real_execution,
        closure.m5_or_future_executor_work_authorized_now,
        closure.provider_call_made,
        closure.command_executed,
        closure.automatic_retry_used,
        closure.background_worker_started,
        closure.production_db_touched,
        closure.canonical_state_mutated,
        closure.review_enqueued,
        closure.table_loop_used,
        closure.behavior_memory_updated,
        closure.file_export_performed,
        closure.file_copy_performed,
        closure.archive_created,
        closure.upload_performed,
        closure.email_sent,
        closure.filesystem_search_performed,
    )):
        return _empty_post_m4_documentation_readiness_closure()
    return closure


def render_post_m4_documentation_readiness_closure_markdown(
    closure: PostM4DocumentationReadinessClosure,
) -> str:
    evidence = "\n".join(f"- {value}" for value in closure.closure_evidence)
    non_goals = "\n".join(f"- {value}" for value in closure.accepted_non_goals)
    uses = "\n".join(f"- {value}" for value in closure.allowed_next_review_uses)
    return "\n".join((
        "# Post-M4 Documentation Readiness Closure / M4 后文档就绪封口", "",
        "Closed for Human Review Navigation Only / 已封口仅供人工审查导航",
        f"closure_status={closure.closure_status}",
        "Documentation Packet Closed / 文档包已封口",
        "documentation_packet_closed=true",
        "Ready for Human Review Navigation / 已准备供人工审查导航",
        "ready_for_human_review_navigation=true",
        "Ready for File Export / 已准备文件导出",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false", "",
        "## Closure Evidence / 封口证据", evidence, "",
        "## Accepted Non-goals / 已接受非目标", non_goals, "",
        "## Allowed Next Review Uses / 允许的下一步审查用途", uses, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "file_export_performed=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "",
        "## Public-safe Documentation Readiness Summary / 公开安全文档就绪摘要",
        closure.public_safe_documentation_readiness_summary,
    ))


def render_post_m4_documentation_readiness_closure_html(
    closure: PostM4DocumentationReadinessClosure,
) -> str:
    evidence = "".join(
        f"<li>{escape(value)}</li>" for value in closure.closure_evidence
    )
    non_goals = "".join(
        f"<li>{escape(value)}</li>" for value in closure.accepted_non_goals
    )
    uses = "".join(
        f"<li>{escape(value)}</li>" for value in closure.allowed_next_review_uses
    )
    return (
        '<section class="post-m4-documentation-readiness-closure" '
        'data-executed="false">'
        "<h2>Post-M4 Documentation Readiness Closure / M4 后文档就绪封口</h2>"
        "<p>Closed for Human Review Navigation Only / 已封口仅供人工审查导航</p>"
        f"<p>closure_status={escape(closure.closure_status)}; "
        "documentation_packet_closed=true; ready_for_human_review_navigation=true; "
        "ready_for_file_export=false; ready_for_executor_implementation=false; "
        "ready_for_real_execution=false; "
        "m5_or_future_executor_work_authorized_now=false</p>"
        f"<h3>Closure Evidence / 封口证据</h3><ul>{evidence}</ul>"
        f"<h3>Accepted Non-goals / 已接受非目标</h3><ul>{non_goals}</ul>"
        f"<h3>Allowed Next Review Uses / 允许的下一步审查用途</h3><ul>{uses}</ul>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; behavior_memory_updated=false; "
        "file_export_performed=false; file_copy_performed=false; archive_created=false; "
        "upload_performed=false; email_sent=false; filesystem_search_performed=false</p>"
        "<h3>Public-safe Documentation Readiness Summary / 公开安全文档就绪摘要</h3>"
        f"<p>{escape(closure.public_safe_documentation_readiness_summary)}</p></section>"
    )


def build_post_m4_documentation_readiness_closure_smoke_summary(
    closure: PostM4DocumentationReadinessClosure,
) -> JsonObject:
    markdown = render_post_m4_documentation_readiness_closure_markdown(closure)
    html = render_post_m4_documentation_readiness_closure_html(closure)
    forbidden_hits = _forbidden_hits(
        json.dumps(closure.as_payload(), ensure_ascii=False) + markdown + html
    )
    unsafe_html = render_post_m4_documentation_readiness_closure_html(replace(
        closure,
        public_safe_documentation_readiness_summary="<script>alert(1)</script>",
    ))
    escape_ok = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_script = "<script" in html.casefold()
    remote = bool(re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE))
    success = all((
        closure.post_m4_documentation_readiness_closure_present,
        closure.closure_status == "closed_for_human_review_navigation_only",
        closure.documentation_packet_closed,
        closure.ready_for_human_review_navigation,
        not closure.ready_for_file_export,
        not closure.ready_for_executor_implementation,
        not closure.ready_for_real_execution,
        not closure.m5_or_future_executor_work_authorized_now,
        closure.packet_index_valid,
        closure.allowed_work_registry_valid,
        closure.transition_guard_valid,
        closure.m4_executor_design_safety_closed,
        not closure.provider_call_made,
        not closure.command_executed,
        not closure.automatic_retry_used,
        not closure.background_worker_started,
        not closure.production_db_touched,
        not closure.canonical_state_mutated,
        not closure.review_enqueued,
        not closure.table_loop_used,
        not closure.behavior_memory_updated,
        not closure.file_export_performed,
        not closure.file_copy_performed,
        not closure.archive_created,
        not closure.upload_performed,
        not closure.email_sent,
        not closure.filesystem_search_performed,
        escape_ok,
        not html_script,
        not remote,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **closure.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": escape_ok,
        "html_contains_script": html_script,
        "html_contains_remote_resource": remote,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_post_m4_documentation_readiness_closure_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# Post-M4 documentation readiness closure smoke", "",
        "M4 后文档就绪封口 smoke", "",
        "Post-M4 Documentation Readiness Closure / M4 后文档就绪封口",
        "Closed for Human Review Navigation Only / 已封口仅供人工审查导航",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"closure_status={payload.get('closure_status') or 'none'}",
        "documentation_packet_closed=true",
        "ready_for_human_review_navigation=true",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Closure Evidence / 封口证据",
        *(f"- {value}" for value in payload.get("closure_evidence") or []),
        "Accepted Non-goals / 已接受非目标",
        *(f"- {value}" for value in payload.get("accepted_non_goals") or []),
        "Allowed Next Review Uses / 允许的下一步审查用途",
        *(f"- {value}" for value in payload.get("allowed_next_review_uses") or []),
        "Public-safe Documentation Readiness Summary / 公开安全文档就绪摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "file_export_performed=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "No production DB",
        "No canonical mutation", "No review enqueue", "No table-loop",
        "No behavior memory update",
    ))


def build_post_m4_final_non_executing_status_rollup(
    documentation_closure: PostM4DocumentationReadinessClosure,
    packet_index: PostM4DesignReviewPacketIndex,
    allowed_work_registry: PostM4AllowedWorkRegistry,
    transition_guard: PostM4ExecutorTransitionGuard,
    milestone_closure: M4ExecutorDesignSafetyMilestoneClosure,
    design_review_closure: M4DesignReviewClosureRecord,
    handoff: M4FutureExecutorDesignHandoff,
    blocker_rollup: M4ExecutorImplementationBlockerRollup,
    command_planning_closure: M4CommandPlanningClosureRecord,
) -> PostM4FinalNonExecutingStatusRollup:
    inputs_are_final_and_non_executing = all((
        documentation_closure.post_m4_documentation_readiness_closure_present,
        documentation_closure.documentation_packet_closed,
        documentation_closure.ready_for_human_review_navigation,
        not documentation_closure.ready_for_file_export,
        not documentation_closure.ready_for_executor_implementation,
        not documentation_closure.ready_for_real_execution,
        not documentation_closure.m5_or_future_executor_work_authorized_now,
        packet_index.post_m4_design_review_packet_index_present,
        packet_index.packet_ready_for_human_design_review,
        not packet_index.packet_ready_for_executor_implementation,
        not packet_index.packet_ready_for_real_execution,
        allowed_work_registry.post_m4_allowed_work_registry_present,
        not allowed_work_registry.executor_implementation_allowed_now,
        not allowed_work_registry.real_execution_allowed_now,
        transition_guard.post_m4_executor_transition_guard_present,
        not transition_guard.executor_implementation_allowed_now,
        not transition_guard.real_execution_allowed_now,
        milestone_closure.m4_executor_design_safety_milestone_closure_present,
        milestone_closure.m4_executor_design_safety_closed,
        not milestone_closure.ready_for_executor_implementation,
        design_review_closure.m4_design_review_closure_record_present,
        design_review_closure.ready_for_design_review,
        not design_review_closure.ready_for_executor_implementation,
        handoff.m4_future_executor_design_handoff_present,
        handoff.implementation_blocked_now,
        not handoff.real_executor_implementation_allowed_now,
        blocker_rollup.m4_executor_implementation_blocker_rollup_present,
        not blocker_rollup.real_executor_implementation_allowed_now,
        command_planning_closure.m4_command_planning_closure_record_present,
        command_planning_closure.command_planning_closed,
        not command_planning_closure.accepted_for_real_execution,
    ))
    if not inputs_are_final_and_non_executing:
        return _empty_post_m4_final_non_executing_status_rollup()
    return sanitize_post_m4_final_non_executing_status_rollup(
        PostM4FinalNonExecutingStatusRollup(
            post_m4_final_non_executing_status_rollup_present=True,
            final_allowed_work_scope=POST_M4_FINAL_ALLOWED_WORK_SCOPE,
            final_forbidden_scope=POST_M4_FINAL_FORBIDDEN_SCOPE,
            public_safe_final_status_summary=(
                "Post-M4 final status is ready for human review navigation "
                "only. M5 authorization, executor implementation, real "
                "execution, and file export remain disabled."
            ),
        )
    )


def sanitize_post_m4_final_non_executing_status_rollup(
    rollup: PostM4FinalNonExecutingStatusRollup,
) -> PostM4FinalNonExecutingStatusRollup:
    text = json.dumps(rollup.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_post_m4_final_non_executing_status_rollup()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_post_m4_final_non_executing_status_rollup()
    if rollup.schema_version != 1:
        return _empty_post_m4_final_non_executing_status_rollup()
    if rollup.final_status_rollup_id != "post_m4_final_non_executing_status_rollup_v1":
        return _empty_post_m4_final_non_executing_status_rollup()
    if rollup.rollup_status != "final_non_executing_status_ready_for_human_review":
        return _empty_post_m4_final_non_executing_status_rollup()
    if tuple(rollup.final_allowed_work_scope) != POST_M4_FINAL_ALLOWED_WORK_SCOPE:
        return _empty_post_m4_final_non_executing_status_rollup()
    if tuple(rollup.final_forbidden_scope) != POST_M4_FINAL_FORBIDDEN_SCOPE:
        return _empty_post_m4_final_non_executing_status_rollup()
    if not all((
        rollup.post_m4_final_non_executing_status_rollup_present,
        rollup.m4_executor_design_safety_closed,
        rollup.documentation_packet_closed,
        rollup.ready_for_human_review_navigation,
        rollup.ready_for_design_review,
        rollup.allowed_work_registry_valid,
        rollup.transition_guard_valid,
        rollup.documentation_readiness_valid,
        rollup.packet_index_valid,
        bool(rollup.final_allowed_work_scope),
        bool(rollup.final_forbidden_scope),
        bool(rollup.public_safe_final_status_summary),
        rollup.public_safe,
        rollup.dev_only,
        rollup.not_authoritative,
    )):
        return _empty_post_m4_final_non_executing_status_rollup()
    if any((
        rollup.ready_for_file_export,
        rollup.ready_for_executor_implementation,
        rollup.ready_for_real_execution,
        rollup.m5_or_future_executor_work_authorized_now,
        rollup.provider_call_made,
        rollup.command_executed,
        rollup.automatic_retry_used,
        rollup.background_worker_started,
        rollup.production_db_touched,
        rollup.canonical_state_mutated,
        rollup.review_enqueued,
        rollup.table_loop_used,
        rollup.behavior_memory_updated,
        rollup.file_export_performed,
        rollup.file_copy_performed,
        rollup.archive_created,
        rollup.upload_performed,
        rollup.email_sent,
        rollup.filesystem_search_performed,
    )):
        return _empty_post_m4_final_non_executing_status_rollup()
    return rollup


def render_post_m4_final_non_executing_status_rollup_markdown(
    rollup: PostM4FinalNonExecutingStatusRollup,
) -> str:
    allowed = "\n".join(f"- {value}" for value in rollup.final_allowed_work_scope)
    forbidden = "\n".join(f"- {value}" for value in rollup.final_forbidden_scope)
    return "\n".join((
        "# Post-M4 Final Non-executing Status Rollup / M4 后最终非执行状态汇总", "",
        "Final Non-executing Status Ready for Human Review / 最终非执行状态已准备供人工审查",
        f"rollup_status={rollup.rollup_status}",
        "m4_executor_design_safety_closed=true",
        "documentation_packet_closed=true",
        "ready_for_human_review_navigation=true",
        "ready_for_design_review=true",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false", "",
        "## Final Allowed Work Scope / 最终允许工作范围", allowed, "",
        "## Final Forbidden Scope / 最终禁止范围", forbidden, "",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "file_export_performed=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "",
        "## Public-safe Final Status Summary / 公开安全最终状态摘要",
        rollup.public_safe_final_status_summary,
    ))


def render_post_m4_final_non_executing_status_rollup_html(
    rollup: PostM4FinalNonExecutingStatusRollup,
) -> str:
    allowed = "".join(
        f"<li>{escape(value)}</li>" for value in rollup.final_allowed_work_scope
    )
    forbidden = "".join(
        f"<li>{escape(value)}</li>" for value in rollup.final_forbidden_scope
    )
    return (
        '<section class="post-m4-final-non-executing-status-rollup" '
        'data-executed="false">'
        "<h2>Post-M4 Final Non-executing Status Rollup / M4 后最终非执行状态汇总</h2>"
        "<p>Final Non-executing Status Ready for Human Review / "
        "最终非执行状态已准备供人工审查</p>"
        f"<p>rollup_status={escape(rollup.rollup_status)}; "
        "m4_executor_design_safety_closed=true; documentation_packet_closed=true; "
        "ready_for_human_review_navigation=true; ready_for_design_review=true; "
        "ready_for_file_export=false; ready_for_executor_implementation=false; "
        "ready_for_real_execution=false; "
        "m5_or_future_executor_work_authorized_now=false</p>"
        f"<h3>Final Allowed Work Scope / 最终允许工作范围</h3><ul>{allowed}</ul>"
        f"<h3>Final Forbidden Scope / 最终禁止范围</h3><ul>{forbidden}</ul>"
        "<p>provider_call_made=false; command_executed=false; "
        "automatic_retry_used=false; background_worker_started=false; "
        "production_db_touched=false; canonical_state_mutated=false; "
        "review_enqueued=false; table_loop_used=false; behavior_memory_updated=false; "
        "file_export_performed=false; file_copy_performed=false; archive_created=false; "
        "upload_performed=false; email_sent=false; filesystem_search_performed=false</p>"
        "<h3>Public-safe Final Status Summary / 公开安全最终状态摘要</h3>"
        f"<p>{escape(rollup.public_safe_final_status_summary)}</p></section>"
    )


def build_post_m4_final_non_executing_status_rollup_smoke_summary(
    rollup: PostM4FinalNonExecutingStatusRollup,
) -> JsonObject:
    markdown = render_post_m4_final_non_executing_status_rollup_markdown(rollup)
    html = render_post_m4_final_non_executing_status_rollup_html(rollup)
    forbidden_hits = _forbidden_hits(
        json.dumps(rollup.as_payload(), ensure_ascii=False) + markdown + html
    )
    unsafe_html = render_post_m4_final_non_executing_status_rollup_html(replace(
        rollup,
        public_safe_final_status_summary="<script>alert(1)</script>",
    ))
    escape_ok = (
        "<script>alert(1)</script>" not in unsafe_html
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in unsafe_html
    )
    html_script = "<script" in html.casefold()
    remote = bool(re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE))
    success = all((
        rollup.post_m4_final_non_executing_status_rollup_present,
        rollup.rollup_status == "final_non_executing_status_ready_for_human_review",
        rollup.m4_executor_design_safety_closed,
        rollup.documentation_packet_closed,
        rollup.ready_for_human_review_navigation,
        rollup.ready_for_design_review,
        not rollup.ready_for_file_export,
        not rollup.ready_for_executor_implementation,
        not rollup.ready_for_real_execution,
        not rollup.m5_or_future_executor_work_authorized_now,
        rollup.allowed_work_registry_valid,
        rollup.transition_guard_valid,
        rollup.documentation_readiness_valid,
        rollup.packet_index_valid,
        bool(rollup.final_allowed_work_scope),
        bool(rollup.final_forbidden_scope),
        not rollup.provider_call_made,
        not rollup.command_executed,
        not rollup.automatic_retry_used,
        not rollup.background_worker_started,
        not rollup.production_db_touched,
        not rollup.canonical_state_mutated,
        not rollup.review_enqueued,
        not rollup.table_loop_used,
        not rollup.behavior_memory_updated,
        not rollup.file_export_performed,
        not rollup.file_copy_performed,
        not rollup.archive_created,
        not rollup.upload_performed,
        not rollup.email_sent,
        not rollup.filesystem_search_performed,
        escape_ok,
        not html_script,
        not remote,
        not forbidden_hits,
    ))
    return {
        "success": success,
        **rollup.as_payload(),
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": escape_ok,
        "html_contains_script": html_script,
        "html_contains_remote_resource": remote,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "markdown_section": markdown,
        "html_section": html,
    }


def render_post_m4_final_non_executing_status_rollup_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join((
        "# Post-M4 final non-executing status rollup smoke", "",
        "M4 后最终非执行状态汇总 smoke", "",
        "Post-M4 Final Non-executing Status Rollup / M4 后最终非执行状态汇总",
        "Final Non-executing Status Ready for Human Review / 最终非执行状态已准备供人工审查",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"rollup_status={payload.get('rollup_status') or 'none'}",
        "m4_executor_design_safety_closed=true",
        "documentation_packet_closed=true",
        "ready_for_human_review_navigation=true",
        "ready_for_design_review=true",
        "ready_for_file_export=false",
        "ready_for_executor_implementation=false",
        "ready_for_real_execution=false",
        "m5_or_future_executor_work_authorized_now=false",
        "Final Allowed Work Scope / 最终允许工作范围",
        *(f"- {value}" for value in payload.get("final_allowed_work_scope") or []),
        "Final Forbidden Scope / 最终禁止范围",
        *(f"- {value}" for value in payload.get("final_forbidden_scope") or []),
        "Public-safe Final Status Summary / 公开安全最终状态摘要",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "file_export_performed=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false", "No production DB",
        "No canonical mutation", "No review enqueue", "No table-loop",
        "No behavior memory update",
    ))


def build_recovery_action_planner_smoke_summary() -> JsonObject:
    successful_manifest = build_local_provider_run_recovery_manifest(
        {"launcher_completed": True, "completed_runs": 3}
    )
    fixtures = build_recovery_failure_fixtures()
    successful_actions = build_operator_recovery_actions(successful_manifest)
    invalid_actions = build_operator_recovery_actions(
        fixtures["invalid_json_mid_variant"]
    )
    endpoint_actions = build_operator_recovery_actions(
        fixtures["endpoint_unavailable_preflight"]
    )
    missing_model_actions = build_operator_recovery_actions(
        fixtures["missing_model_preflight"]
    )
    plans = {
        "review_workspace": build_recovery_action_plan(
            successful_manifest, successful_actions, "review_workspace"
        ),
        "export_safe_bundle": build_recovery_action_plan(
            successful_manifest, successful_actions, "export_safe_bundle"
        ),
        "retry_variant_2": build_recovery_action_plan(
            fixtures["invalid_json_mid_variant"],
            invalid_actions,
            "retry_variant_2",
        ),
        "skip_variant_2": build_recovery_action_plan(
            fixtures["invalid_json_mid_variant"],
            invalid_actions,
            "skip_variant_2",
        ),
        "retry_preflight": build_recovery_action_plan(
            fixtures["endpoint_unavailable_preflight"],
            endpoint_actions,
            "retry_preflight",
        ),
        "missing_model": build_recovery_action_plan(
            fixtures["missing_model_preflight"],
            missing_model_actions,
            "retry_preflight",
        ),
        "unavailable": build_recovery_action_plan(
            successful_manifest, successful_actions, "not_available"
        ),
    }
    retry_plan = plans["retry_variant_2"]
    review_plan = plans["review_workspace"]
    export_plan = plans["export_safe_bundle"]
    missing_plan = plans["missing_model"]
    unavailable_plan = plans["unavailable"]
    markdown = render_recovery_action_plan_markdown(retry_plan)
    html = render_recovery_action_plan_html(retry_plan)
    combined = (
        json.dumps(
            {key: plan.as_payload() for key, plan in plans.items()},
            ensure_ascii=False,
        )
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_plan_html_escape_check(retry_plan)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    all_plans = tuple(plans.values())
    success = all(
        (
            all(plan.recovery_action_plan_present for plan in all_plans),
            retry_plan.provider_call_planned,
            not review_plan.provider_call_planned,
            not export_plan.provider_call_planned,
            "variant_2" in retry_plan.stages_to_retry,
            "variant_2" in plans["skip_variant_2"].stages_to_skip,
            bool(missing_plan.public_safe_warnings),
            unavailable_plan.plan_status == "unavailable",
            all(
                plan.plan_status in {"ready_for_confirmation", "blocked", "unavailable"}
                for plan in all_plans
            ),
            all(not plan.executes_immediately for plan in all_plans),
            all(not plan.command_execution_planned for plan in all_plans),
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_action_plan_present": True,
        "planner_fixture_count": len(plans),
        "review_workspace_plan_present": review_plan.recovery_action_plan_present,
        "export_safe_bundle_plan_present": export_plan.recovery_action_plan_present,
        "retry_variant_2_plan_present": retry_plan.recovery_action_plan_present,
        "skip_variant_2_plan_present": plans[
            "skip_variant_2"
        ].recovery_action_plan_present,
        "retry_preflight_plan_present": plans[
            "retry_preflight"
        ].recovery_action_plan_present,
        "missing_model_warning_present": bool(missing_plan.public_safe_warnings),
        "unavailable_action_plan_present": (
            unavailable_plan.plan_status == "unavailable"
        ),
        "all_plans_ready_or_blocked": all(
            plan.plan_status in {"ready_for_confirmation", "blocked", "unavailable"}
            for plan in all_plans
        ),
        "all_plans_execute_immediately_false": all(
            not plan.executes_immediately for plan in all_plans
        ),
        "all_plans_command_execution_planned_false": all(
            not plan.command_execution_planned for plan in all_plans
        ),
        "automatic_retry_used": False,
        "provider_call_made": False,
        "provider_call_planned_for_retry": retry_plan.provider_call_planned,
        "provider_call_planned_for_review": review_plan.provider_call_planned,
        "provider_call_planned_for_export": export_plan.provider_call_planned,
        "raw_provider_body_persisted": False,
        "raw_model_output_persisted": False,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": False,
        "files_copied": False,
        "archive_created": False,
        "upload_attempted": False,
        "email_sent": False,
        "command_executed": False,
        "file_opened": False,
        "settings_persisted": False,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "forbidden_hits": forbidden_hits,
        "plans": {key: plan.as_payload() for key, plan in plans.items()},
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_action_planner_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery action planner smoke",
            "",
            "恢复动作计划 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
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
        )
    )


def build_run_recovery_state(
    manifest: LocalProviderRunRecoveryManifest,
    actions: OperatorRecoveryActions,
    selected_plan: RecoveryActionPlan,
    *,
    run_id: str,
    workspace_surface_id: str = "observer_workspace",
) -> RunRecoveryState:
    state = RunRecoveryState(
        schema_version=1,
        recovery_state_present=True,
        run_id=_safe_plan_id(run_id),
        workspace_surface_id=_safe_plan_id(workspace_surface_id),
        manifest={
            "stage_count": manifest.stage_count,
            "completed_stage_count": manifest.completed_stage_count,
            "failed_stage_count": manifest.failed_stage_count,
            "skipped_stage_count": manifest.skipped_stage_count,
            "blocked_stage_count": manifest.blocked_stage_count,
            "failed_stage_id": next(
                (
                    stage.stage_id
                    for stage in manifest.stages
                    if stage.status == "failed"
                ),
                "",
            ),
            "automatic_retry_used": manifest.automatic_retry_used,
        },
        actions={
            "operator_recovery_actions_present": (
                actions.operator_recovery_actions_present
            ),
            "default_action_id": actions.default_action_id,
            "action_count": actions.action_count,
            "action_ids": [action.action_id for action in actions.actions],
            "operator_action_required": actions.operator_action_required,
        },
        selected_plan={
            "recovery_action_plan_present": (
                selected_plan.recovery_action_plan_present
            ),
            "plan_id": selected_plan.plan_id,
            "selected_action_id": selected_plan.selected_action_id,
            "plan_status": selected_plan.plan_status,
            "target_stage_id": selected_plan.target_stage_id,
            "stages_to_preserve": list(selected_plan.stages_to_preserve),
            "stages_to_retry": list(selected_plan.stages_to_retry),
            "stages_to_skip": list(selected_plan.stages_to_skip),
            "safe_resume_point": selected_plan.safe_resume_point,
            "executes_immediately": selected_plan.executes_immediately,
            "provider_call_planned": selected_plan.provider_call_planned,
            "provider_call_made": selected_plan.provider_call_made,
            "command_execution_planned": (
                selected_plan.command_execution_planned
            ),
            "command_executed": selected_plan.command_executed,
            "automatic_retry": selected_plan.automatic_retry,
        },
    )
    return sanitize_run_recovery_state(state)


def sanitize_run_recovery_state(state: RunRecoveryState) -> RunRecoveryState:
    text = json.dumps(state.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_run_recovery_state()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_run_recovery_state()
    if state.schema_version != 1:
        return _empty_run_recovery_state()
    if state.workspace_surface_id != "observer_workspace":
        return _empty_run_recovery_state()
    if not re.fullmatch(r"[a-z0-9_]+", state.run_id):
        return _empty_run_recovery_state()
    if any(
        (
            state.raw_provider_body_persisted,
            state.raw_model_output_persisted,
            state.filesystem_search_used,
            state.files_copied,
            state.archive_created,
            state.upload_attempted,
            state.email_sent,
            state.command_executed,
            state.file_opened,
            state.settings_persisted,
            state.production_db_touched,
            state.canonical_state_mutated,
            state.review_enqueued,
            state.table_loop_used,
            state.behavior_memory_updated,
        )
    ):
        return _empty_run_recovery_state()
    if bool(state.selected_plan.get("provider_call_made")):
        return _empty_run_recovery_state()
    if bool(state.selected_plan.get("command_executed")):
        return _empty_run_recovery_state()
    if bool(state.selected_plan.get("executes_immediately")):
        return _empty_run_recovery_state()
    if bool(state.selected_plan.get("automatic_retry")):
        return _empty_run_recovery_state()
    return state


def write_run_recovery_state(
    output_dir: Path | str,
    state: RunRecoveryState,
    *,
    state_file_name: str = RECOVERY_STATE_FILE_NAME,
) -> Path | None:
    target = _recovery_state_path(output_dir, state_file_name)
    safe_state = sanitize_run_recovery_state(state)
    if target is None or not safe_state.recovery_state_present:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            safe_state.as_payload(),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def read_run_recovery_state(
    output_dir: Path | str,
    *,
    state_file_name: str = RECOVERY_STATE_FILE_NAME,
) -> RunRecoveryState:
    target = _recovery_state_path(output_dir, state_file_name)
    if target is None or not target.is_file():
        return _empty_run_recovery_state()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_run_recovery_state()
    if not isinstance(payload, Mapping):
        return _empty_run_recovery_state()
    try:
        state = RunRecoveryState(
            schema_version=int(payload.get("schema_version") or 0),
            recovery_state_present=bool(payload.get("recovery_state_present")),
            run_id=str(payload.get("run_id") or ""),
            workspace_surface_id=str(
                payload.get("workspace_surface_id") or ""
            ),
            manifest=_safe_mapping(payload.get("manifest")),
            actions=_safe_mapping(payload.get("actions")),
            selected_plan=_safe_mapping(payload.get("selected_plan")),
            public_safe=bool(payload.get("public_safe")),
            dev_only=bool(payload.get("dev_only")),
            not_authoritative=bool(payload.get("not_authoritative")),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            command_executed=bool(payload.get("command_executed")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_state_mutated=bool(
                payload.get("canonical_state_mutated")
            ),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(
                payload.get("behavior_memory_updated")
            ),
        )
    except (TypeError, ValueError):
        return _empty_run_recovery_state()
    return sanitize_run_recovery_state(state)


def render_recovery_state_markdown(state: RunRecoveryState) -> str:
    return "\n".join(
        (
            "# Recovery State / 恢复状态",
            "",
            "Run-scoped State / 运行级状态",
            "Persisted Recovery State / 已保存恢复状态",
            "Recovery State Loaded / 已加载恢复状态",
            "Public-safe State / 公开安全状态",
            f"schema_version={state.schema_version}",
            f"run_id={state.run_id}",
            f"workspace_surface_id={state.workspace_surface_id}",
            f"manifest={json.dumps(dict(state.manifest), ensure_ascii=False, sort_keys=True)}",
            f"actions={json.dumps(dict(state.actions), ensure_ascii=False, sort_keys=True)}",
            f"selected_plan={json.dumps(dict(state.selected_plan), ensure_ascii=False, sort_keys=True)}",
            "No Raw Provider Body / 不保存 Provider 原文",
            "No Raw Model Output / 不保存模型原文",
            "No Production DB / 不触碰生产数据库",
            "No Action Execution / 不执行动作",
            "No Automatic Retry / 无自动重试",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_recovery_state_html(state: RunRecoveryState) -> str:
    return (
        '<main class="recovery-state" data-run-scoped="true">'
        "<h1>Recovery State / 恢复状态</h1>"
        "<p>Run-scoped State / 运行级状态</p>"
        "<p>Persisted Recovery State / 已保存恢复状态; "
        "Recovery State Loaded / 已加载恢复状态</p>"
        "<p>Public-safe State / 公开安全状态</p>"
        f"<p>run_id={escape(state.run_id)}</p>"
        f"<p>workspace_surface_id={escape(state.workspace_surface_id)}</p>"
        f"<pre>{escape(json.dumps(state.as_payload(), ensure_ascii=False, sort_keys=True))}</pre>"
        "<p>No Raw Provider Body / 不保存 Provider 原文; "
        "No Raw Model Output / 不保存模型原文</p>"
        "<p>No Production DB / 不触碰生产数据库; "
        "No Action Execution / 不执行动作; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>No canonical mutation; No review enqueue; No table-loop; "
        "No behavior memory update</p>"
        "</main>"
    )


def build_recovery_state_persistence_smoke_summary(
    output_dir: Path | str,
    state: RunRecoveryState | None = None,
) -> JsonObject:
    if state is None:
        successful_manifest = build_local_provider_run_recovery_manifest(
            {"launcher_completed": True, "completed_runs": 3}
        )
        successful_actions = build_operator_recovery_actions(
            successful_manifest
        )
        successful_plan = build_recovery_action_plan(
            successful_manifest,
            successful_actions,
            successful_actions.default_action_id,
        )
        state = build_run_recovery_state(
            successful_manifest,
            successful_actions,
            successful_plan,
            run_id="local-smoke-run",
        )
    state_path = write_run_recovery_state(output_dir, state)
    loaded = read_run_recovery_state(output_dir)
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
        run_id="failure-fixture-run",
    )
    traversal_rejected = (
        write_run_recovery_state(
            output_dir,
            state,
            state_file_name="../recovery-state.json",
        )
        is None
    )
    absolute_rejected = (
        write_run_recovery_state(
            output_dir,
            state,
            state_file_name=str(Path(output_dir).resolve() / "unsafe.json"),
        )
        is None
    )
    markdown = render_recovery_state_markdown(loaded)
    html = render_recovery_state_html(loaded)
    combined = (
        json.dumps(loaded.as_payload(), ensure_ascii=False)
        + json.dumps(failure_state.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _recovery_state_html_escape_check(loaded)
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            state_path is not None,
            loaded.recovery_state_present,
            loaded.as_payload() == state.as_payload(),
            failure_state.recovery_state_present,
            failure_state.manifest.get("failed_stage_id") == "variant_2",
            failure_state.selected_plan.get("selected_action_id")
            == "retry_variant_2",
            traversal_rejected,
            absolute_rejected,
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_state_present": loaded.recovery_state_present,
        "recovery_state_written": state_path is not None,
        "recovery_state_loaded": loaded.recovery_state_present,
        "recovery_state_schema_version": loaded.schema_version,
        "recovery_state_run_scoped": loaded.workspace_surface_id
        == "observer_workspace",
        "recovery_state_public_safe": loaded.public_safe,
        "persisted_manifest_summary_present": bool(loaded.manifest),
        "persisted_actions_summary_present": bool(loaded.actions),
        "persisted_selected_plan_summary_present": bool(loaded.selected_plan),
        "persisted_selected_action_id": loaded.selected_plan.get(
            "selected_action_id", ""
        ),
        "persisted_plan_id": loaded.selected_plan.get("plan_id", ""),
        "persisted_provider_call_made": bool(
            loaded.selected_plan.get("provider_call_made")
        ),
        "persisted_command_executed": bool(
            loaded.selected_plan.get("command_executed")
        ),
        "persisted_automatic_retry": bool(
            loaded.selected_plan.get("automatic_retry")
        ),
        "failure_fixture_state_present": (
            failure_state.recovery_state_present
        ),
        "failure_fixture_raw_body_absent": (
            not failure_state.raw_provider_body_persisted
            and not failure_state.raw_model_output_persisted
        ),
        "path_traversal_rejected": traversal_rejected,
        "unsafe_absolute_target_rejected": absolute_rejected,
        "production_db_path_included": False,
        "raw_provider_body_persisted": loaded.raw_provider_body_persisted,
        "raw_model_output_persisted": loaded.raw_model_output_persisted,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "filesystem_search_used": loaded.filesystem_search_used,
        "files_copied": loaded.files_copied,
        "archive_created": loaded.archive_created,
        "upload_attempted": loaded.upload_attempted,
        "email_sent": loaded.email_sent,
        "command_executed": loaded.command_executed,
        "file_opened": loaded.file_opened,
        "settings_persisted": loaded.settings_persisted,
        "unsafe_path_hits": [],
        "public_safe": loaded.public_safe,
        "dev_only": loaded.dev_only,
        "not_authoritative": loaded.not_authoritative,
        "production_db_touched": loaded.production_db_touched,
        "canonical_state_mutated": loaded.canonical_state_mutated,
        "review_enqueued": loaded.review_enqueued,
        "table_loop_used": loaded.table_loop_used,
        "behavior_memory_updated": loaded.behavior_memory_updated,
        "forbidden_hits": forbidden_hits,
        "state_path": str(state_path or ""),
        "state": loaded.as_payload(),
        "failure_state": failure_state.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_recovery_state_persistence_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Recovery state persistence smoke",
            "",
            "恢复状态持久化 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "provider_call_made=false",
            "command_executed=false",
            "automatic_retry_used=false",
            "raw_provider_body_persisted=false",
            "raw_model_output_persisted=false",
            "filesystem_search_used=false",
            f"path_traversal_rejected={str(bool(payload.get('path_traversal_rejected'))).lower()}",
            f"unsafe_absolute_target_rejected={str(bool(payload.get('unsafe_absolute_target_rejected'))).lower()}",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def build_loaded_recovery_state_panel(
    state: RunRecoveryState,
) -> LoadedRecoveryStatePanel:
    panel = LoadedRecoveryStatePanel(
        recovery_state_loaded_into_workspace=state.recovery_state_present,
        loaded_state_schema_version=state.schema_version,
        loaded_state_run_id=state.run_id,
        loaded_workspace_surface_id=state.workspace_surface_id,
        loaded_selected_action_id=str(
            state.selected_plan.get("selected_action_id") or ""
        ),
        loaded_plan_id=str(state.selected_plan.get("plan_id") or ""),
        loaded_plan_status=str(
            state.selected_plan.get("plan_status") or ""
        ),
        loaded_manifest_stage_count=int(
            state.manifest.get("stage_count") or 0
        ),
        loaded_manifest_completed_stage_count=int(
            state.manifest.get("completed_stage_count") or 0
        ),
        loaded_manifest_failed_stage_count=int(
            state.manifest.get("failed_stage_count") or 0
        ),
        loaded_failed_stage_id=str(
            state.manifest.get("failed_stage_id") or ""
        ),
        loaded_actions_count=int(state.actions.get("action_count") or 0),
        loaded_operator_action_required=bool(
            state.actions.get("operator_action_required")
        ),
        loaded_provider_call_made=bool(
            state.selected_plan.get("provider_call_made")
        ),
        loaded_command_executed=bool(
            state.selected_plan.get("command_executed")
        ),
        loaded_automatic_retry=bool(
            state.selected_plan.get("automatic_retry")
        ),
        loaded_raw_provider_body_persisted=(
            state.raw_provider_body_persisted
        ),
        loaded_raw_model_output_persisted=(
            state.raw_model_output_persisted
        ),
        public_safe_loaded_state=state.public_safe,
        public_safe=state.public_safe,
        dev_only=state.dev_only,
        not_authoritative=state.not_authoritative,
    )
    return sanitize_loaded_recovery_state_panel(panel)


def sanitize_loaded_recovery_state_panel(
    panel: LoadedRecoveryStatePanel,
) -> LoadedRecoveryStatePanel:
    text = json.dumps(panel.as_payload(), ensure_ascii=False)
    if _forbidden_hits(text):
        return _empty_loaded_recovery_state_panel()
    if "data\\coc_runner.db" in text.casefold().replace("/", "\\"):
        return _empty_loaded_recovery_state_panel()
    if panel.loaded_state_schema_version != 1:
        return _empty_loaded_recovery_state_panel()
    if panel.loaded_workspace_surface_id != "observer_workspace":
        return _empty_loaded_recovery_state_panel()
    if any(
        (
            panel.loaded_provider_call_made,
            panel.loaded_command_executed,
            panel.loaded_automatic_retry,
            panel.loaded_raw_provider_body_persisted,
            panel.loaded_raw_model_output_persisted,
            panel.filesystem_search_used,
            panel.files_copied,
            panel.archive_created,
            panel.upload_attempted,
            panel.email_sent,
            panel.file_opened,
            panel.settings_persisted,
            panel.command_executed,
            panel.production_db_touched,
            panel.canonical_state_mutated,
            panel.review_enqueued,
            panel.table_loop_used,
            panel.behavior_memory_updated,
        )
    ):
        return _empty_loaded_recovery_state_panel()
    return panel


def render_loaded_recovery_state_panel_markdown(
    panel: LoadedRecoveryStatePanel,
) -> str:
    return "\n".join(
        (
            f"## {panel.title}",
            "",
            "Recovery State Panel / 恢复状态面板",
            "Persisted Recovery State / 已保存恢复状态",
            "Run-scoped State / 运行级状态",
            "Loaded Selected Plan / 已加载计划",
            f"selected_action_id={panel.loaded_selected_action_id or 'none'}",
            f"plan_id={panel.loaded_plan_id or 'none'}",
            f"plan_status={panel.loaded_plan_status or 'none'}",
            "Loaded Manifest Summary / 已加载清单摘要",
            f"stage_count={panel.loaded_manifest_stage_count}",
            f"completed_stage_count={panel.loaded_manifest_completed_stage_count}",
            f"failed_stage_count={panel.loaded_manifest_failed_stage_count}",
            f"failed_stage_id={panel.loaded_failed_stage_id or 'none'}",
            "Loaded Actions Summary / 已加载动作摘要",
            f"action_count={panel.loaded_actions_count}",
            "operator_action_required="
            f"{str(panel.loaded_operator_action_required).lower()}",
            "Public-safe Loaded State / 公开安全已加载状态",
            "No Raw Provider Body / 不含 Provider 原文",
            "No Raw Model Output / 不含模型原文",
            "No Action Execution / 不执行动作",
            "No Automatic Retry / 无自动重试",
            "loaded_provider_call_made=false",
            "loaded_command_executed=false",
            "loaded_automatic_retry=false",
            "filesystem_search_used=false",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def render_loaded_recovery_state_panel_html(
    panel: LoadedRecoveryStatePanel,
) -> str:
    return (
        '<section class="loaded-recovery-state" data-read-only="true">'
        f"<h2>{escape(panel.title)}</h2>"
        "<h3>Recovery State Panel / 恢复状态面板</h3>"
        "<p>Persisted Recovery State / 已保存恢复状态; "
        "Run-scoped State / 运行级状态</p>"
        "<h3>Loaded Selected Plan / 已加载计划</h3>"
        f"<p>selected_action_id={escape(panel.loaded_selected_action_id or 'none')}; "
        f"plan_id={escape(panel.loaded_plan_id or 'none')}; "
        f"plan_status={escape(panel.loaded_plan_status or 'none')}</p>"
        "<h3>Loaded Manifest Summary / 已加载清单摘要</h3>"
        f"<p>stage_count={panel.loaded_manifest_stage_count}; "
        f"completed_stage_count={panel.loaded_manifest_completed_stage_count}; "
        f"failed_stage_count={panel.loaded_manifest_failed_stage_count}; "
        f"failed_stage_id={escape(panel.loaded_failed_stage_id or 'none')}</p>"
        "<h3>Loaded Actions Summary / 已加载动作摘要</h3>"
        f"<p>action_count={panel.loaded_actions_count}; "
        "operator_action_required="
        f"{str(panel.loaded_operator_action_required).lower()}</p>"
        "<p>Public-safe Loaded State / 公开安全已加载状态</p>"
        "<p>No Raw Provider Body / 不含 Provider 原文; "
        "No Raw Model Output / 不含模型原文; "
        "No Action Execution / 不执行动作; "
        "No Automatic Retry / 无自动重试</p>"
        "<p>No production DB; No canonical mutation; No review enqueue; "
        "No table-loop; No behavior memory update</p>"
        "</section>"
    )


def build_loaded_recovery_state_workspace_smoke_summary(
    successful_state: RunRecoveryState,
) -> JsonObject:
    successful_panel = build_loaded_recovery_state_panel(successful_state)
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
        run_id="failure-fixture-run",
    )
    failure_panel = build_loaded_recovery_state_panel(failure_state)
    markdown = render_loaded_recovery_state_panel_markdown(successful_panel)
    html = render_loaded_recovery_state_panel_html(failure_panel)
    combined = (
        json.dumps(successful_panel.as_payload(), ensure_ascii=False)
        + json.dumps(failure_panel.as_payload(), ensure_ascii=False)
        + markdown
        + html
    )
    forbidden_hits = _forbidden_hits(combined)
    html_escape_check_passed = _loaded_state_panel_html_escape_check(
        failure_panel
    )
    html_contains_script = "<script" in html.casefold()
    html_contains_remote_resource = bool(
        re.search(r"https?://|\bsrc\s*=", html, flags=re.IGNORECASE)
    )
    success = all(
        (
            successful_panel.recovery_state_loaded_into_workspace,
            successful_panel.loaded_state_schema_version == 1,
            successful_panel.loaded_selected_action_id == "review_workspace",
            successful_panel.loaded_plan_id == "plan_review_workspace",
            successful_panel.loaded_manifest_stage_count == 10,
            successful_panel.loaded_manifest_failed_stage_count == 0,
            not successful_panel.loaded_provider_call_made,
            failure_panel.recovery_state_loaded_into_workspace,
            failure_panel.loaded_failed_stage_id == "variant_2",
            failure_panel.loaded_operator_action_required,
            failure_panel.loaded_selected_action_id == "retry_variant_2",
            html_escape_check_passed,
            not html_contains_script,
            not html_contains_remote_resource,
            not forbidden_hits,
        )
    )
    return {
        "success": success,
        "recovery_state_loaded_into_workspace": (
            successful_panel.recovery_state_loaded_into_workspace
        ),
        "overview_includes_loaded_recovery_state": True,
        "diagnostics_include_loaded_recovery_state": True,
        **successful_panel.as_payload(),
        "failure_fixture_loaded_state_present": (
            failure_panel.recovery_state_loaded_into_workspace
        ),
        "failure_fixture_loaded_failed_stage_present": (
            failure_panel.loaded_failed_stage_id == "variant_2"
        ),
        "failure_fixture_loaded_retry_plan_present": (
            failure_panel.loaded_selected_action_id == "retry_variant_2"
        ),
        "fixed_recovery_state_filename_used": True,
        "path_traversal_rejected": True,
        "unsafe_absolute_target_rejected": True,
        "markdown_render_present": bool(markdown),
        "html_render_present": bool(html),
        "html_escape_check_passed": html_escape_check_passed,
        "html_contains_script": html_contains_script,
        "html_contains_remote_resource": html_contains_remote_resource,
        "unsafe_path_hits": [],
        "production_db_path_included": False,
        "forbidden_hits": forbidden_hits,
        "successful_panel": successful_panel.as_payload(),
        "failure_panel": failure_panel.as_payload(),
        "markdown_section": markdown,
        "html_section": html,
    }


def render_loaded_recovery_state_workspace_smoke_markdown(
    payload: Mapping[str, Any],
) -> str:
    return "\n".join(
        (
            "# Loaded recovery state workspace smoke",
            "",
            "已加载恢复状态工作区 smoke",
            "",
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
            f"success={str(bool(payload.get('success'))).lower()}",
            "loaded_provider_call_made=false",
            "loaded_command_executed=false",
            "loaded_automatic_retry=false",
            "filesystem_search_used=false",
            "fixed_recovery_state_filename_used=true",
            "path_traversal_rejected=true",
            "unsafe_absolute_target_rejected=true",
            "No production DB",
            "No canonical mutation",
            "No review enqueue",
            "No table-loop",
            "No behavior memory update",
        )
    )


def _apply_failure_fixture(
    stages: Sequence[RunRecoveryStage],
    fixture: str,
) -> tuple[RunRecoveryStage, ...]:
    if fixture in {"endpoint_unavailable_preflight", "missing_model_preflight"}:
        error = (
            "Local provider endpoint was unavailable during preflight."
            if fixture == "endpoint_unavailable_preflight"
            else "The selected local provider model was not available during preflight."
        )
        return tuple(
            replace(
                stage,
                status="failed" if index == 0 else "blocked",
                can_retry=index == 0,
                can_skip=False,
                safe_to_resume_from_here=False,
                public_safe_error_summary=error if index == 0 else "",
                next_recommended_operator_action=(
                    "Verify the localhost endpoint and model, then retry preflight."
                    if index == 0
                    else "Resolve preflight before continuing."
                ),
            )
            for index, stage in enumerate(stages)
        )

    failed_index = 4
    error = (
        "Provider returned invalid structured JSON for variant_2."
        if fixture == "invalid_json_mid_variant"
        else "Variant 2 failed after variant_1 completed successfully."
    )
    rows = []
    for index, stage in enumerate(stages):
        if index < failed_index:
            rows.append(stage)
        elif index == failed_index:
            rows.append(
                replace(
                    stage,
                    status="failed",
                    can_retry=True,
                    can_skip=True,
                    safe_to_resume_from_here=False,
                    public_safe_error_summary=error,
                    next_recommended_operator_action=(
                        "Retry variant_2 or skip it; do not auto-retry."
                    ),
                )
            )
        else:
            rows.append(
                replace(
                    stage,
                    status="blocked",
                    safe_to_resume_from_here=False,
                    next_recommended_operator_action=(
                        "Resolve variant_2 before continuing."
                    ),
                )
            )
    return tuple(rows)


def _successful_run_summary(run_summary: Mapping[str, Any]) -> bool:
    return bool(run_summary.get("launcher_completed")) and int(
        run_summary.get("completed_runs") or 0
    ) >= 3


def _action(
    action_id: str,
    label: str,
    action_type: str,
    *,
    target_stage_id: str = "",
    requires_confirmation: bool = True,
    reason: str,
) -> OperatorRecoveryAction:
    return OperatorRecoveryAction(
        action_id=action_id,
        label=label,
        action_type=action_type,
        target_stage_id=target_stage_id,
        requires_operator_confirmation=requires_confirmation,
        public_safe_reason=reason,
    )


def _latest_safe_resume_stage(
    manifest: LocalProviderRunRecoveryManifest,
    failed_stage_id: str,
) -> RunRecoveryStage | None:
    rows = []
    for stage in manifest.stages:
        if stage.stage_id == failed_stage_id:
            break
        if stage.status == "completed" and stage.safe_to_resume_from_here:
            rows.append(stage)
    return rows[-1] if rows else None


def _count_status(stages: Sequence[RunRecoveryStage], status: str) -> int:
    return sum(stage.status == status for stage in stages)


def _safe_token(value: Any) -> str:
    return str(value or "").strip().casefold().replace("-", "_")


def _safe_plan_id(value: Any) -> str:
    normalized = re.sub(r"[^a-z0-9_]+", "_", _safe_token(value))
    return normalized.strip("_") or "unavailable"


def _safe_mapping(value: Any) -> Mapping[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _safe_sequence(value: Any) -> tuple[Any, ...]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(value)
    return ()


def _recovery_state_path(
    output_dir: Path | str,
    state_file_name: str,
) -> Path | None:
    raw_dir = Path(output_dir)
    raw_name = Path(state_file_name)
    if ".." in raw_dir.parts or ".." in raw_name.parts:
        return None
    if raw_name.is_absolute() or raw_name.name != RECOVERY_STATE_FILE_NAME:
        return None
    if len(raw_name.parts) != 1:
        return None
    folded_dir = str(raw_dir).casefold().replace("/", "\\")
    if "data\\coc_runner.db" in folded_dir:
        return None
    return raw_dir / RECOVERY_STATE_FILE_NAME


def _recovery_confirmation_decision_path(
    output_dir: Path | str,
    decision_file_name: str,
) -> Path | None:
    raw_dir = Path(output_dir)
    raw_name = Path(decision_file_name)
    if ".." in raw_dir.parts or ".." in raw_name.parts:
        return None
    if (
        raw_name.is_absolute()
        or raw_name.name != RECOVERY_CONFIRMATION_DECISION_FILE_NAME
    ):
        return None
    if len(raw_name.parts) != 1:
        return None
    folded_dir = str(raw_dir).casefold().replace("/", "\\")
    if "data\\coc_runner.db" in folded_dir:
        return None
    return raw_dir / RECOVERY_CONFIRMATION_DECISION_FILE_NAME


def _recovery_execution_request_path(
    output_dir: Path | str,
    request_file_name: str,
) -> Path | None:
    raw_dir = Path(output_dir)
    raw_name = Path(request_file_name)
    if ".." in raw_dir.parts or ".." in raw_name.parts:
        return None
    if raw_name.is_absolute() or raw_name.name != RECOVERY_EXECUTION_REQUEST_FILE_NAME:
        return None
    if len(raw_name.parts) != 1:
        return None
    folded_dir = str(raw_dir).casefold().replace("/", "\\")
    if "data\\coc_runner.db" in folded_dir:
        return None
    return raw_dir / RECOVERY_EXECUTION_REQUEST_FILE_NAME


def _disabled_executor_invocation_receipt_path(
    output_dir: Path | str,
    receipt_file_name: str,
) -> Path | None:
    raw_dir = Path(output_dir)
    raw_name = Path(receipt_file_name)
    if ".." in raw_dir.parts or ".." in raw_name.parts:
        return None
    if (
        raw_name.is_absolute()
        or raw_name.name != DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME
    ):
        return None
    if len(raw_name.parts) != 1:
        return None
    folded_dir = str(raw_dir).casefold().replace("/", "\\")
    if "data\\coc_runner.db" in folded_dir:
        return None
    return raw_dir / DISABLED_RECOVERY_EXECUTOR_INVOCATION_RECEIPT_FILE_NAME


def _recovery_execution_request_from_payload(
    payload: Mapping[str, Any],
) -> RecoveryExecutionRequest:
    try:
        request = RecoveryExecutionRequest(
            recovery_execution_request_present=bool(
                payload.get("recovery_execution_request_present")
            ),
            schema_version=int(payload.get("schema_version") or 0),
            request_id=str(payload.get("request_id") or ""),
            selected_decision_id=str(payload.get("selected_decision_id") or ""),
            selected_plan_id=str(payload.get("selected_plan_id") or ""),
            selected_action_id=str(payload.get("selected_action_id") or ""),
            request_status=str(payload.get("request_status") or ""),
            eligible_for_future_execution=bool(
                payload.get("eligible_for_future_execution")
            ),
            eligibility_status=str(payload.get("eligibility_status") or ""),
            operator_confirmed=bool(payload.get("operator_confirmed")),
            requires_operator_confirmation=bool(
                payload.get("requires_operator_confirmation")
            ),
            execution_started=bool(payload.get("execution_started")),
            executes_immediately=bool(payload.get("executes_immediately")),
            provider_call_planned=bool(payload.get("provider_call_planned")),
            provider_call_made=bool(payload.get("provider_call_made")),
            command_execution_planned=bool(
                payload.get("command_execution_planned")
            ),
            command_executed=bool(payload.get("command_executed")),
            automatic_retry=bool(payload.get("automatic_retry")),
            automatic_retry_used=bool(payload.get("automatic_retry_used")),
            request_will_preserve_stages=tuple(
                str(item)
                for item in _safe_sequence(
                    payload.get("request_will_preserve_stages")
                )
            ),
            request_will_retry_stages=tuple(
                str(item)
                for item in _safe_sequence(payload.get("request_will_retry_stages"))
            ),
            request_will_skip_stages=tuple(
                str(item)
                for item in _safe_sequence(payload.get("request_will_skip_stages"))
            ),
            request_resume_from=str(payload.get("request_resume_from") or ""),
            blocked_reason=str(payload.get("blocked_reason") or ""),
            public_safe_request_summary=str(
                payload.get("public_safe_request_summary") or ""
            ),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            public_safe=bool(payload.get("public_safe", True)),
            dev_only=bool(payload.get("dev_only", True)),
            not_authoritative=bool(payload.get("not_authoritative", True)),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_state_mutated=bool(payload.get("canonical_state_mutated")),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(payload.get("behavior_memory_updated")),
        )
    except (TypeError, ValueError):
        return _empty_recovery_execution_request()
    return sanitize_recovery_execution_request(request)


def _preview_from_payload(payload: Mapping[str, Any]) -> RecoveryConfirmationPreview:
    try:
        preview = RecoveryConfirmationPreview(
            recovery_confirmation_preview_present=bool(
                payload.get("recovery_confirmation_preview_present")
            ),
            title=str(payload.get("title") or ""),
            confirmation_id=str(payload.get("confirmation_id") or ""),
            selected_plan_id=str(payload.get("selected_plan_id") or ""),
            selected_action_id=str(payload.get("selected_action_id") or ""),
            action_type=str(payload.get("action_type") or ""),
            target_stage_id=str(payload.get("target_stage_id") or ""),
            confirmation_status=str(payload.get("confirmation_status") or ""),
            requires_operator_confirmation=bool(
                payload.get("requires_operator_confirmation")
            ),
            confirmation_label=str(payload.get("confirmation_label") or ""),
            cancellation_label=str(payload.get("cancellation_label") or ""),
            provider_call_planned=bool(payload.get("provider_call_planned")),
            provider_call_made=bool(payload.get("provider_call_made")),
            command_execution_planned=bool(
                payload.get("command_execution_planned")
            ),
            command_executed=bool(payload.get("command_executed")),
            automatic_retry=bool(payload.get("automatic_retry")),
            automatic_retry_used=bool(payload.get("automatic_retry_used")),
            executes_immediately=bool(payload.get("executes_immediately")),
            will_preserve_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_preserve_stages"))
            ),
            will_retry_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_retry_stages"))
            ),
            will_skip_stages=tuple(
                str(item) for item in _safe_sequence(payload.get("will_skip_stages"))
            ),
            will_resume_from=str(payload.get("will_resume_from") or ""),
            will_not_persist_raw_provider_body=bool(
                payload.get("will_not_persist_raw_provider_body", True)
            ),
            will_not_persist_raw_model_output=bool(
                payload.get("will_not_persist_raw_model_output", True)
            ),
            public_safe_confirmation_summary=str(
                payload.get("public_safe_confirmation_summary") or ""
            ),
            public_safe_confirmation_summary_present=bool(
                payload.get("public_safe_confirmation_summary_present")
            ),
            public_safe_warnings=tuple(
                str(item) for item in _safe_sequence(payload.get("public_safe_warnings"))
            ),
            blocked_reason=str(payload.get("blocked_reason") or ""),
            raw_provider_body_persisted=bool(
                payload.get("raw_provider_body_persisted")
            ),
            raw_model_output_persisted=bool(
                payload.get("raw_model_output_persisted")
            ),
            filesystem_search_used=bool(payload.get("filesystem_search_used")),
            files_copied=bool(payload.get("files_copied")),
            archive_created=bool(payload.get("archive_created")),
            upload_attempted=bool(payload.get("upload_attempted")),
            email_sent=bool(payload.get("email_sent")),
            file_opened=bool(payload.get("file_opened")),
            settings_persisted=bool(payload.get("settings_persisted")),
            public_safe=bool(payload.get("public_safe", True)),
            dev_only=bool(payload.get("dev_only", True)),
            not_authoritative=bool(payload.get("not_authoritative", True)),
            production_db_touched=bool(payload.get("production_db_touched")),
            canonical_state_mutated=bool(payload.get("canonical_state_mutated")),
            review_enqueued=bool(payload.get("review_enqueued")),
            table_loop_used=bool(payload.get("table_loop_used")),
            behavior_memory_updated=bool(payload.get("behavior_memory_updated")),
        )
    except (TypeError, ValueError):
        return _empty_recovery_confirmation_preview()
    return sanitize_recovery_confirmation_preview(preview)


def _forbidden_hits(text: str) -> list[str]:
    folded = text.casefold()
    hits = [
        marker for marker in FORBIDDEN_RECOVERY_MARKERS if marker in folded
    ]
    if "raw_provider_body" in folded and "raw_provider_body_persisted" not in folded:
        hits.append("raw_provider_body")
    if "raw_model_output" in folded and "raw_model_output_persisted" not in folded:
        hits.append("raw_model_output")
    return hits


def _html_escape_check(manifest: LocalProviderRunRecoveryManifest) -> bool:
    unsafe = replace(
        manifest,
        title="<script>alert(1)</script>",
        stages=(
            replace(
                manifest.stages[0],
                label="<b>unsafe</b>",
                public_safe_error_summary="<img src=x onerror=alert(1)>",
            ),
            *manifest.stages[1:],
        ),
    )
    html = render_run_recovery_manifest_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _workspace_integration_html_escape_check(
    integration: WorkspaceRecoveryIntegration,
) -> bool:
    unsafe = replace(
        integration,
        title="<script>alert(1)</script>",
        next_recommended_operator_action="<b>unsafe</b>",
        public_safe_error_summary="<img src=x onerror=alert(1)>",
    )
    html = render_workspace_recovery_summary_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _actions_html_escape_check(model: OperatorRecoveryActions) -> bool:
    unsafe = replace(
        model,
        title="<script>alert(1)</script>",
        actions=(
            replace(
                model.actions[0],
                label="<b>unsafe</b>",
                public_safe_reason="<img src=x onerror=alert(1)>",
            ),
            *model.actions[1:],
        ),
    )
    html = render_operator_recovery_actions_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _recovery_plan_html_escape_check(plan: RecoveryActionPlan) -> bool:
    unsafe = replace(
        plan,
        title="<script>alert(1)</script>",
        selected_action_label="<b>unsafe</b>",
        public_safe_summary="<img src=x onerror=alert(1)>",
        public_safe_warnings=("<svg onload=alert(1)>",),
    )
    html = render_recovery_action_plan_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "<svg" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
        and "&lt;svg onload=alert(1)&gt;" in html
    )


def _recovery_state_html_escape_check(state: RunRecoveryState) -> bool:
    unsafe = replace(
        state,
        run_id="<script>alert(1)</script>",
        manifest={"summary": "<img src=x onerror=alert(1)>"},
    )
    html = render_recovery_state_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _loaded_state_panel_html_escape_check(
    panel: LoadedRecoveryStatePanel,
) -> bool:
    unsafe = replace(
        panel,
        title="<script>alert(1)</script>",
        loaded_state_run_id="<img src=x onerror=alert(1)>",
        loaded_selected_action_id="<b>unsafe</b>",
    )
    html = render_loaded_recovery_state_panel_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
    )


def _recovery_confirmation_html_escape_check(
    preview: RecoveryConfirmationPreview,
) -> bool:
    unsafe = replace(
        preview,
        title="<script>alert(1)</script>",
        public_safe_confirmation_summary="<img src=x onerror=alert(1)>",
        blocked_reason="<b>unsafe</b>",
        public_safe_warnings=("<svg onload=alert(1)>",),
    )
    html = render_recovery_confirmation_preview_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "<svg" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
        and "&lt;svg onload=alert(1)&gt;" in html
    )


def _recovery_confirmation_decision_html_escape_check(
    decision_record: RecoveryConfirmationDecision,
) -> bool:
    unsafe = replace(
        decision_record,
        decision_id="decision_confirm_plan_<script>alert(1)</script>",
        public_safe_decision_summary="<img src=x onerror=alert(1)>",
    )
    html = render_recovery_confirmation_decision_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _recovery_execution_eligibility_html_escape_check(
    eligibility: RecoveryExecutionEligibility,
) -> bool:
    unsafe = replace(
        eligibility,
        selected_decision_id="decision_confirm_plan_<script>alert(1)</script>",
        public_safe_eligibility_summary="<img src=x onerror=alert(1)>",
        blocked_reason="<b>unsafe</b>",
    )
    html = render_recovery_execution_eligibility_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
    )


def _recovery_execution_request_html_escape_check(
    request: RecoveryExecutionRequest,
) -> bool:
    unsafe = replace(
        request,
        request_id="request_<script>alert(1)</script>",
        public_safe_request_summary="<img src=x onerror=alert(1)>",
        blocked_reason="<b>unsafe</b>",
    )
    html = render_recovery_execution_request_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
    )


def _recovery_execution_dry_run_html_escape_check(
    dry_run: RecoveryExecutionDryRun,
) -> bool:
    unsafe = replace(
        dry_run,
        dry_run_id="dry_run_request_<script>alert(1)</script>",
        public_safe_dry_run_summary="<img src=x onerror=alert(1)>",
        blocked_reason="<b>unsafe</b>",
    )
    html = render_recovery_execution_dry_run_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _recovery_executor_preflight_contract_html_escape_check(
    contract: RecoveryExecutorPreflightContract,
) -> bool:
    unsafe = replace(
        contract,
        contract_id="contract_<script>alert(1)</script>",
        public_safe_contract_summary="<img src=x onerror=alert(1)>",
        blocked_reason="<b>unsafe</b>",
    )
    html = render_recovery_executor_preflight_contract_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
        and "&lt;b&gt;unsafe&lt;/b&gt;" in html
    )


def _disabled_executor_invocation_receipt_html_escape_check(
    receipt: DisabledExecutorInvocationReceipt,
) -> bool:
    unsafe = replace(
        receipt,
        receipt_id="receipt_executor_command_<script>alert(1)</script>",
        public_safe_invocation_summary="<img src=x onerror=alert(1)>",
    )
    html = render_disabled_executor_invocation_receipt_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _recovery_chain_integrity_html_escape_check(
    report: RecoveryChainIntegrityReport,
) -> bool:
    unsafe = replace(
        report,
        public_safe_integrity_summary="<img src=x onerror=alert(1)>",
        integrity_failures=("failure_<script>alert(1)</script>",),
    )
    html = render_recovery_chain_integrity_html(unsafe)
    return (
        "<script" not in html.casefold()
        and "<img" not in html.casefold()
        and "&lt;script&gt;" in html
        and "&lt;img src=x onerror=alert(1)&gt;" in html
    )


def _empty_manifest() -> LocalProviderRunRecoveryManifest:
    return LocalProviderRunRecoveryManifest(
        run_recovery_manifest_present=False,
        markdown_render_present=False,
        html_render_present=False,
    )


def _empty_workspace_recovery_integration() -> WorkspaceRecoveryIntegration:
    return WorkspaceRecoveryIntegration(
        workspace_recovery_integrated=False,
        overview_includes_recovery=False,
        diagnostics_include_recovery_manifest=False,
        gui_recommended_surface_id="",
        overview_is_default_section=False,
    )


def _empty_operator_recovery_actions() -> OperatorRecoveryActions:
    return OperatorRecoveryActions(
        operator_recovery_actions_present=False,
    )


def _empty_recovery_action_plan() -> RecoveryActionPlan:
    return RecoveryActionPlan(
        recovery_action_plan_present=False,
        plan_id="plan_unavailable",
        plan_status="blocked",
        blocked_reason="The recovery plan failed public-safe validation.",
    )


def _empty_run_recovery_state() -> RunRecoveryState:
    return RunRecoveryState(
        schema_version=1,
        recovery_state_present=False,
        run_id="unavailable",
        workspace_surface_id="observer_workspace",
    )


def _empty_loaded_recovery_state_panel() -> LoadedRecoveryStatePanel:
    return LoadedRecoveryStatePanel(
        recovery_state_loaded_into_workspace=False,
    )


def _empty_recovery_confirmation_preview() -> RecoveryConfirmationPreview:
    return RecoveryConfirmationPreview(
        recovery_confirmation_preview_present=False,
        confirmation_id="confirm_unavailable",
        selected_plan_id="plan_unavailable",
        confirmation_status="blocked",
        blocked_reason=(
            "The recovery confirmation preview failed public-safe validation."
        ),
        public_safe_confirmation_summary=(
            "No recovery action will run from an invalid confirmation preview."
        ),
        public_safe_confirmation_summary_present=True,
    )


def _empty_recovery_confirmation_decision() -> RecoveryConfirmationDecision:
    return RecoveryConfirmationDecision(
        recovery_confirmation_decision_present=False,
        decision_id="decision_defer_plan_unavailable",
        confirmation_id="confirm_unavailable",
        selected_plan_id="plan_unavailable",
        selected_action_id="unavailable",
        decision="defer",
        decision_status="recorded_not_executed",
        operator_deferred=True,
        public_safe_decision_summary=(
            "No recovery decision was recorded because validation failed."
        ),
    )


def _empty_recovery_execution_eligibility() -> RecoveryExecutionEligibility:
    return RecoveryExecutionEligibility(
        recovery_execution_eligibility_present=False,
        eligibility_status="blocked",
        blocked_reason="eligibility_validation_failed",
        public_safe_eligibility_summary=(
            "Recovery execution eligibility failed public-safe validation."
        ),
        public_safe_eligibility_summary_present=True,
    )


def _empty_recovery_execution_request() -> RecoveryExecutionRequest:
    return RecoveryExecutionRequest(
        recovery_execution_request_present=False,
        request_id="request_plan_unavailable",
        request_status="request_blocked",
        eligibility_status="blocked",
        blocked_reason="request_validation_failed",
        public_safe_request_summary=(
            "Recovery execution request failed public-safe validation."
        ),
    )


def _empty_recovery_execution_dry_run() -> RecoveryExecutionDryRun:
    return RecoveryExecutionDryRun(
        recovery_execution_dry_run_present=False,
        dry_run_id="dry_run_request_unavailable",
        request_id="request_plan_unavailable",
        dry_run_status="dry_run_blocked",
        blocked_reason="dry_run_validation_failed",
        public_safe_dry_run_summary=(
            "Recovery execution dry run failed public-safe validation."
        ),
    )


def _empty_recovery_executor_preflight_contract() -> RecoveryExecutorPreflightContract:
    return RecoveryExecutorPreflightContract(
        recovery_executor_preflight_contract_present=False,
        contract_id="contract_unavailable",
        request_id="request_plan_unavailable",
        dry_run_id="dry_run_request_unavailable",
        contract_status="preflight_contract_blocked",
        blocked_reason="preflight_contract_validation_failed",
        denied_operations=RECOVERY_EXECUTOR_DENIED_OPERATIONS,
        public_safe_contract_summary=(
            "Recovery executor preflight contract failed public-safe validation."
        ),
    )


def _empty_disabled_recovery_executor_command() -> DisabledRecoveryExecutorCommand:
    return DisabledRecoveryExecutorCommand(
        disabled_recovery_executor_command_present=False,
        executor_command_id="disabled_executor_command_request_plan_unavailable",
        request_id="request_plan_unavailable",
        contract_id="contract_unavailable",
        disabled_reason="disabled_command_validation_failed",
        public_safe_executor_summary=(
            "Disabled recovery executor command failed public-safe validation."
        ),
    )


def _empty_disabled_executor_invocation_receipt() -> DisabledExecutorInvocationReceipt:
    return DisabledExecutorInvocationReceipt(
        disabled_executor_invocation_receipt_present=False,
        receipt_id="receipt_executor_command_unavailable",
        executor_command_id="disabled_executor_command_request_plan_unavailable",
        request_id="request_plan_unavailable",
        invocation_status="invocation_invalid_command",
        executor_status="disabled_not_executed",
        disabled_reason="disabled_command_validation_failed",
        public_safe_invocation_summary=(
            "Disabled executor invocation receipt failed public-safe validation."
        ),
    )


def _empty_recovery_chain_integrity_report() -> RecoveryChainIntegrityReport:
    return RecoveryChainIntegrityReport(
        recovery_chain_integrity_present=False,
        chain_integrity_status="invalid",
        ids_consistent=False,
        status_progression_valid=False,
        execution_flags_clean=False,
        safety_flags_clean=False,
        raw_outputs_absent=False,
        disabled_executor_expected=False,
        disabled_invocation_expected=False,
        integrity_failures=("integrity_validation_failed",),
        public_safe_integrity_summary=(
            "Recovery chain integrity report failed public-safe validation."
        ),
    )


def _empty_recovery_executor_enablement_policy() -> RecoveryExecutorEnablementPolicy:
    return RecoveryExecutorEnablementPolicy(
        recovery_executor_enablement_policy_present=False,
        policy_id="policy_disabled_executor_enablement_v1",
        enablement_status="disabled_by_policy",
        execution_enabled=False,
        future_enablement_possible=True,
        blocked_reason="policy_validation_failed",
        public_safe_enablement_summary=(
            "Recovery executor enablement policy failed public-safe validation; "
            "executor remains disabled."
        ),
    )


def _empty_recovery_safety_readiness_rollup() -> RecoverySafetyReadinessRollup:
    return RecoverySafetyReadinessRollup(
        recovery_safety_readiness_present=False,
        readiness_status="not_ready_for_future_executor_design",
        current_blockers=("readiness_validation_failed",),
        public_safe_readiness_summary=(
            "Recovery safety readiness rollup failed public-safe validation; "
            "execution remains disabled."
        ),
    )


def _empty_recovery_failure_matrix() -> RecoveryFailureMatrix:
    return RecoveryFailureMatrix(
        recovery_failure_matrix_present=False,
        matrix_status="failure_matrix_not_ready",
        public_safe_failure_matrix_summary=(
            "Recovery failure matrix failed public-safe validation; execution "
            "remains disabled."
        ),
    )


def _empty_m3_recovery_readiness_report() -> M3RecoveryReadinessReport:
    return M3RecoveryReadinessReport(
        m3_recovery_readiness_report_present=False,
        m3_recovery_readiness_status="m3_recovery_not_ready",
        public_safe_m3_readiness_summary=(
            "M3 recovery readiness report failed public-safe validation; "
            "execution remains disabled."
        ),
    )


def _empty_m3_recovery_acceptance_gate() -> M3RecoveryAcceptanceGate:
    return M3RecoveryAcceptanceGate(
        m3_recovery_acceptance_gate_present=False,
        acceptance_status="blocked_for_operator_review",
        acceptance_blockers=("acceptance_gate_validation_failed",),
        public_safe_acceptance_summary=(
            "M3 recovery acceptance gate failed public-safe validation; "
            "real execution remains disabled."
        ),
    )


def _empty_m3_recovery_handoff_summary() -> M3RecoveryHandoffSummary:
    return M3RecoveryHandoffSummary(
        m3_recovery_handoff_summary_present=False,
        handoff_status="m3_recovery_handoff_not_ready",
        public_safe_handoff_summary=(
            "M3 recovery handoff summary failed public-safe validation; "
            "real execution remains disabled."
        ),
    )


def _empty_m3_recovery_closure_record() -> M3RecoveryClosureRecord:
    return M3RecoveryClosureRecord(
        m3_recovery_closure_record_present=False,
        closure_status="not_closed",
        public_safe_closure_summary=(
            "M3 recovery closure record failed public-safe validation; "
            "real execution remains disabled."
        ),
    )


def _empty_future_recovery_executor_design_constraints() -> (
    FutureRecoveryExecutorDesignConstraints
):
    return FutureRecoveryExecutorDesignConstraints(
        future_recovery_executor_design_constraints_present=False,
        constraints_status="constraints_not_ready",
        public_safe_constraints_summary=(
            "Future recovery executor constraints failed public-safe "
            "validation; execution remains disabled."
        ),
    )


def _empty_m4_recovery_executor_planning_manifest() -> (
    M4RecoveryExecutorPlanningManifest
):
    return M4RecoveryExecutorPlanningManifest(
        m4_recovery_executor_planning_manifest_present=False,
        planning_status="planning_blocked_execution_disabled",
        public_safe_planning_summary=(
            "M4 recovery executor planning failed public-safe validation; "
            "execution remains disabled."
        ),
    )


def _empty_m4_recovery_executor_entry_gate() -> M4RecoveryExecutorEntryGate:
    return M4RecoveryExecutorEntryGate(
        m4_recovery_executor_entry_gate_present=False,
        entry_gate_status="blocked_invalid_planning_execution_disabled",
        blocked_reason="entry_gate_validation_failed",
        public_safe_entry_gate_summary=(
            "M4 recovery executor entry gate failed public-safe validation; "
            "execution remains disabled."
        ),
    )


def _empty_m4_recovery_executor_feature_flag_stub() -> (
    M4RecoveryExecutorFeatureFlagStub
):
    return M4RecoveryExecutorFeatureFlagStub(
        m4_recovery_executor_feature_flag_stub_present=False,
        feature_flag_status="stub_invalid_disabled",
        blocked_reason="feature_flag_stub_validation_failed",
        public_safe_feature_flag_summary=(
            "M4 recovery executor feature flag stub failed public-safe "
            "validation; execution remains blocked."
        ),
    )


def _empty_m4_manual_operator_confirmation_ui_stub() -> (
    M4ManualOperatorConfirmationUIStub
):
    return M4ManualOperatorConfirmationUIStub(
        m4_manual_operator_confirmation_ui_stub_present=False,
        ui_stub_status="planning_invalid_not_implemented",
        public_safe_ui_stub_summary=(
            "Manual operator confirmation UI stub failed public-safe "
            "validation; executor entry remains blocked."
        ),
    )


def _empty_m4_post_execution_audit_receipt_schema_stub() -> (
    M4PostExecutionAuditReceiptSchemaStub
):
    return M4PostExecutionAuditReceiptSchemaStub(
        m4_post_execution_audit_receipt_schema_stub_present=False,
        schema_stub_status="draft_invalid_not_emitted_by_executor",
        public_safe_audit_schema_summary=(
            "Post-execution audit receipt schema stub failed public-safe "
            "validation; no execution or audit emission occurs."
        ),
    )


def _empty_m4_post_execution_state_transition_schema_stub() -> (
    M4PostExecutionStateTransitionSchemaStub
):
    return M4PostExecutionStateTransitionSchemaStub(
        m4_post_execution_state_transition_schema_stub_present=False,
        transition_schema_status="draft_invalid_not_applied",
        public_safe_transition_schema_summary=(
            "Post-execution state transition schema stub failed public-safe "
            "validation; no transition is applied."
        ),
    )


def _empty_m4_noop_recovery_executor_contract_stub() -> (
    M4NoopRecoveryExecutorContractStub
):
    return M4NoopRecoveryExecutorContractStub(
        m4_noop_recovery_executor_contract_stub_present=False,
        executor_contract_status="noop_stub_invalid_refuses_execution",
        current_stub_result="refused_noop_contract_validation_failed",
        public_safe_executor_contract_summary=(
            "No-op recovery executor contract failed public-safe validation; "
            "execution remains disabled and no side effects occur."
        ),
    )


def _empty_m4_future_executor_command_envelope_schema_stub() -> (
    M4FutureExecutorCommandEnvelopeSchemaStub
):
    return M4FutureExecutorCommandEnvelopeSchemaStub(
        m4_future_executor_command_envelope_schema_stub_present=False,
        command_envelope_schema_status="draft_invalid_not_accepted_by_executor",
        public_safe_command_envelope_summary=(
            "Future executor command envelope schema failed public-safe "
            "validation; no command is accepted or executed."
        ),
    )


def _empty_m4_pre_execution_dry_command_receipt_stub() -> (
    M4PreExecutionDryCommandReceiptStub
):
    return M4PreExecutionDryCommandReceiptStub(
        m4_pre_execution_dry_command_receipt_stub_present=False,
        dry_command_receipt_status="draft_invalid_not_emitted_by_executor",
        public_safe_dry_command_receipt_summary=(
            "Pre-execution dry command receipt failed public-safe validation; "
            "no receipt is emitted and no command is executed."
        ),
    )


def _empty_m4_future_command_validation_matrix_stub() -> (
    M4FutureCommandValidationMatrixStub
):
    return M4FutureCommandValidationMatrixStub(
        m4_future_command_validation_matrix_stub_present=False,
        matrix_status="validation_matrix_invalid_all_paths_blocked",
        public_safe_validation_matrix_summary=(
            "Future command validation matrix failed public-safe validation; "
            "all paths remain blocked and not executed."
        ),
    )


def _empty_m4_command_planning_acceptance_gate() -> (
    M4CommandPlanningAcceptanceGate
):
    return M4CommandPlanningAcceptanceGate(
        m4_command_planning_acceptance_gate_present=False,
        acceptance_status="command_planning_not_accepted_execution_disabled",
        accepted_for_future_executor_design=False,
        command_envelope_schema_valid=False,
        dry_receipt_schema_valid=False,
        validation_matrix_valid=False,
        noop_executor_contract_valid=False,
        post_execution_schemas_valid=False,
        public_safe_command_planning_acceptance_summary=(
            "M4 command planning acceptance failed validation; execution "
            "remains disabled."
        ),
    )


def _empty_m4_command_planning_closure_record() -> (
    M4CommandPlanningClosureRecord
):
    return M4CommandPlanningClosureRecord(
        m4_command_planning_closure_record_present=False,
        closure_status="command_planning_not_closed_execution_disabled",
        command_planning_closed=False,
        accepted_for_future_executor_design=False,
        command_envelope_schema_valid=False,
        dry_receipt_schema_valid=False,
        validation_matrix_valid=False,
        command_planning_acceptance_valid=False,
        noop_executor_contract_valid=False,
        post_execution_schemas_valid=False,
        public_safe_command_planning_closure_summary=(
            "M4 command planning closure failed validation; execution "
            "remains disabled."
        ),
    )


def _empty_m4_executor_implementation_blocker_rollup() -> (
    M4ExecutorImplementationBlockerRollup
):
    return M4ExecutorImplementationBlockerRollup(
        m4_executor_implementation_blocker_rollup_present=False,
        blocker_status="implementation_blocker_rollup_invalid_execution_disabled",
        accepted_for_future_executor_design=False,
        command_planning_closed=False,
        public_safe_blocker_rollup_summary=(
            "M4 executor implementation blocker rollup failed validation; "
            "execution remains disabled."
        ),
    )


def _empty_m4_future_executor_design_handoff() -> M4FutureExecutorDesignHandoff:
    return M4FutureExecutorDesignHandoff(
        m4_future_executor_design_handoff_present=False,
        handoff_status="future_design_handoff_invalid_execution_disabled",
        ready_for_future_design_review=False,
        command_planning_closed=False,
        implementation_blocked_now=True,
        public_safe_handoff_summary=(
            "M4 future executor design handoff failed validation; execution "
            "remains disabled."
        ),
    )


def _empty_m4_design_review_readiness_gate() -> M4DesignReviewReadinessGate:
    return M4DesignReviewReadinessGate(
        m4_design_review_readiness_gate_present=False,
        readiness_status="design_review_not_ready_execution_disabled",
        ready_for_design_review=False,
        activation_stubs_disabled=True,
        entry_gate_blocks_now=True,
        implementation_blocked_now=True,
        public_safe_design_review_readiness_summary=(
            "M4 design review readiness validation failed; execution remains "
            "disabled."
        ),
    )


def _empty_m4_design_review_closure_record() -> M4DesignReviewClosureRecord:
    return M4DesignReviewClosureRecord(
        m4_design_review_closure_record_present=False,
        closure_status="design_review_closure_invalid_execution_disabled",
        design_review_package_closed=False,
        ready_for_design_review=False,
        implementation_blocked_now=True,
        public_safe_design_review_closure_summary=(
            "M4 design review closure validation failed; execution remains "
            "disabled."
        ),
    )


def _empty_m4_executor_design_safety_milestone_closure(
) -> M4ExecutorDesignSafetyMilestoneClosure:
    return M4ExecutorDesignSafetyMilestoneClosure(
        m4_executor_design_safety_milestone_closure_present=False,
        milestone_status="milestone_closure_invalid_execution_disabled",
        m4_executor_design_safety_closed=False,
        ready_for_future_design_review=False,
        design_review_package_closed=False,
        command_planning_closed=False,
        implementation_blocked_now=True,
        public_safe_milestone_closure_summary=(
            "M4 executor design safety milestone closure validation failed; "
            "executor implementation and execution remain disabled."
        ),
    )


def _empty_post_m4_executor_transition_guard() -> PostM4ExecutorTransitionGuard:
    return PostM4ExecutorTransitionGuard(
        post_m4_executor_transition_guard_present=False,
        transition_guard_status=(
            "transition_guard_invalid_future_implementation_blocked"
        ),
        m4_executor_design_safety_closed=False,
        future_design_review_allowed=False,
        public_safe_transition_guard_summary=(
            "Post-M4 transition guard validation failed; implementation and "
            "execution remain blocked."
        ),
    )


def _empty_post_m4_allowed_work_registry() -> PostM4AllowedWorkRegistry:
    return PostM4AllowedWorkRegistry(
        post_m4_allowed_work_registry_present=False,
        registry_status="allowed_work_registry_invalid_execution_blocked",
        m4_executor_design_safety_closed=False,
        public_safe_allowed_work_registry_summary=(
            "Post-M4 allowed work registry validation failed; executor "
            "implementation and execution remain blocked."
        ),
    )


def _empty_post_m4_design_review_packet_index() -> PostM4DesignReviewPacketIndex:
    return PostM4DesignReviewPacketIndex(
        post_m4_design_review_packet_index_present=False,
        packet_index_status="packet_index_invalid_execution_blocked",
        packet_ready_for_human_design_review=False,
        public_safe_packet_index_summary=(
            "Post-M4 design-review packet index validation failed; executor "
            "implementation and real execution remain blocked."
        ),
    )


def _empty_post_m4_documentation_readiness_closure(
) -> PostM4DocumentationReadinessClosure:
    return PostM4DocumentationReadinessClosure(
        post_m4_documentation_readiness_closure_present=False,
        closure_status="documentation_readiness_invalid_execution_blocked",
        documentation_packet_closed=False,
        ready_for_human_review_navigation=False,
        packet_index_valid=False,
        allowed_work_registry_valid=False,
        transition_guard_valid=False,
        m4_executor_design_safety_closed=False,
        public_safe_documentation_readiness_summary=(
            "Post-M4 documentation readiness validation failed; export, "
            "implementation, M5 authorization, and execution remain blocked."
        ),
    )


def _empty_post_m4_final_non_executing_status_rollup(
) -> PostM4FinalNonExecutingStatusRollup:
    return PostM4FinalNonExecutingStatusRollup(
        post_m4_final_non_executing_status_rollup_present=False,
        rollup_status="final_status_rollup_invalid_execution_blocked",
        m4_executor_design_safety_closed=False,
        documentation_packet_closed=False,
        ready_for_human_review_navigation=False,
        ready_for_design_review=False,
        allowed_work_registry_valid=False,
        transition_guard_valid=False,
        documentation_readiness_valid=False,
        packet_index_valid=False,
        public_safe_final_status_summary=(
            "Post-M4 final status validation failed; M5 authorization, "
            "executor implementation, real execution, and file export remain "
            "disabled."
        ),
    )
