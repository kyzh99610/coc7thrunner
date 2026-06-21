from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from html import escape
from typing import Any


JsonObject = dict[str, Any]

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
