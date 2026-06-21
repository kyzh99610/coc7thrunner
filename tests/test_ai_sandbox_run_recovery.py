from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application.ai_sandbox_run_recovery import (
    build_local_provider_run_recovery_manifest,
    build_recovery_failure_fixtures,
    build_run_recovery_smoke_summary,
    build_workspace_recovery_integration,
    build_workspace_recovery_integration_smoke_summary,
    render_run_recovery_manifest_html,
    render_run_recovery_manifest_markdown,
    render_run_recovery_smoke_markdown,
    render_workspace_recovery_integration_smoke_markdown,
    render_workspace_recovery_summary_html,
    render_workspace_recovery_summary_markdown,
)


SUCCESSFUL_RUN = {
    "launcher_completed": True,
    "completed_runs": 3,
    "success_rate": 1.0,
}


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
