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


def _count_status(stages: Sequence[RunRecoveryStage], status: str) -> int:
    return sum(stage.status == status for stage in stages)


def _safe_token(value: Any) -> str:
    return str(value or "").strip().casefold().replace("-", "_")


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
