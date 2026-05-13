from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application import ai_sandbox_shadow_loop_artifacts
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_artifacts import (
    AiSandboxShadowLoopArtifactBundle,
    AiSandboxShadowLoopArtifactPolicy,
    AiSandboxShadowLoopArtifactRenderer,
)
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowLoopActorStep,
    AiSandboxShadowLoopArtifactManifest,
    AiSandboxShadowLoopDbProbeSnapshot,
    AiSandboxShadowLoopPolicy,
    AiSandboxShadowLoopRequest,
    AiSandboxShadowLoopRunResult,
    AiSandboxShadowLoopRunStatus,
    AiSandboxShadowLoopStepStatus,
    AiSandboxShadowLoopStopReason,
)
from coc_runner.application.ai_sandbox_shadow_loop_service import (
    AiSandboxShadowLoopServiceResult,
    AiSandboxShadowLoopServiceTrace,
)


def _request(**overrides: object) -> AiSandboxShadowLoopRequest:
    payload = {
        "session_id": "session-shadow-loop-artifacts",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "keeper_actor_id": "keeper",
        "player_actor_ids": ("ai-investigator-1", "ai-investigator-2"),
        "max_rounds": 2,
        "base_url": "http://127.0.0.1:11500",
        "output_dir": "build-artifacts/local-model-baseline/phase15p",
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "dry_run_only": True,
        "no_auto_approve": True,
    }
    payload.update(overrides)
    return AiSandboxShadowLoopRequest.build(**payload)


def _snapshot() -> AiSandboxShadowLoopDbProbeSnapshot:
    return AiSandboxShadowLoopDbProbeSnapshot(
        state_version=2,
        draft_count=0,
        reviewed_count=0,
        authoritative_count=4,
        fingerprint="db-fp",
    )


def _service_result(
    *,
    scenario_title: str = "雾港旅店的低语",
    actor_id: str = "ai-investigator-1",
    stop_reason: AiSandboxShadowLoopStopReason = (
        AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
    ),
    summary_fingerprint: str | None = "summary-fp",
    proposal_fingerprint: str | None = "proposal-fp",
    trace_events: tuple[str, ...] = ("round:1:start", "actor:1:keeper:completed"),
) -> AiSandboxShadowLoopServiceResult:
    request = _request(scenario_title=scenario_title)
    plan = AiSandboxShadowLoopPolicy().build_plan(request)
    step = AiSandboxShadowLoopActorStep(
        actor_id=actor_id,
        role=AiSandboxActorRole.PLAYER,
        round_index=1,
        status=AiSandboxShadowLoopStepStatus.COMPLETED,
        summary_fingerprint=summary_fingerprint,
        proposal_fingerprint=proposal_fingerprint,
        memory_entry_id="memory-1",
    )
    manifest = AiSandboxShadowLoopArtifactManifest.planned_for(request.output_dir)
    run_result = AiSandboxShadowLoopRunResult(
        status=(
            AiSandboxShadowLoopRunStatus.COMPLETED
            if stop_reason == AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
            else AiSandboxShadowLoopRunStatus.FAILED_SAFE
        ),
        stop_reason=stop_reason,
        rounds_completed=1,
        actor_steps=(step,),
        artifact_manifest=manifest,
        db_pre_snapshot=_snapshot(),
        db_post_snapshot=_snapshot(),
        db_unchanged=True,
    )
    trace = AiSandboxShadowLoopServiceTrace(
        validation=plan.validation,
        events=trace_events,
        actor_steps=(step,),
        stop_reason=stop_reason,
        port_call_counts={"dry_run_client": 1},
        db_pre_snapshot=_snapshot(),
        db_post_snapshot=_snapshot(),
        db_unchanged=True,
        artifact_manifest_status="written",
    )
    return AiSandboxShadowLoopServiceResult(
        plan=plan,
        run_result=run_result,
        trace=trace,
        read_model={
            "mode": "fake_shadow_loop_read_model",
            "rounds": [1],
            "memory_entry_count": 1,
        },
        memory_entries=(),
    )


def _write(tmp_path: Path, **overrides: object):
    return AiSandboxShadowLoopArtifactRenderer().write_service_result(
        service_result=_service_result(**overrides),
        output_dir=tmp_path,
    )


def test_renderer_writes_json_markdown_html_and_run_summary(tmp_path: Path) -> None:
    result = _write(tmp_path)

    assert result.success is True
    assert result.bundle.read_model_json.exists()
    assert result.bundle.preview_markdown.exists()
    assert result.bundle.report_html.exists()
    assert result.bundle.run_summary_markdown.exists()


def test_json_includes_canonical_state_mutated_false(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["canonical_state_mutated"] is False


def test_json_includes_not_authoritative_true(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["not_authoritative"] is True


def test_json_includes_requires_human_review_true(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["requires_human_review"] is True


def test_json_includes_stop_reason_max_rounds_reached(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["stop_reason"] == "max_rounds_reached"


def test_markdown_includes_fake_port_shadow_loop_and_synthetic_memory(tmp_path: Path) -> None:
    result = _write(tmp_path)
    markdown = result.bundle.preview_markdown.read_text(encoding="utf-8")

    assert "fake-port" in markdown
    assert "shadow loop" in markdown
    assert "synthetic memory" in markdown


def test_markdown_includes_safety_boundaries(tmp_path: Path) -> None:
    result = _write(tmp_path)
    markdown = result.bundle.preview_markdown.read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_html_includes_shadow_loop_preview_title(tmp_path: Path) -> None:
    result = _write(tmp_path)
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "AI Sandbox Shadow Loop Preview" in html


def test_html_escapes_script_in_scenario_title(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="<script>alert(1)</script>")
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_actor_label(tmp_path: Path) -> None:
    result = _write(tmp_path, actor_id='<img src=x onerror="bad">')
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "<img" not in html
    assert "&lt;img src=x" in html


def test_renderer_rejects_raw_context_model_and_provider_markers(tmp_path: Path) -> None:
    for marker in ("raw_context", "raw_model_output", "raw_provider_envelope"):
        output_dir = tmp_path / marker
        result = _write(output_dir, scenario_title=marker)

        assert result.success is False
        assert result.safety_scan_passed is False


def test_renderer_rejects_secret_markers(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="AI_PLAYER_SECRET_MARKER")

    assert result.success is False


def test_renderer_rejects_direct_mutate_and_authoritative_markers(tmp_path: Path) -> None:
    for marker in ("execute_directly", "mutate_state", "authoritative_apply"):
        result = _write(tmp_path / marker, scenario_title=marker)

        assert result.success is False


def test_renderer_rejects_misleading_production_or_autonomous_wording(tmp_path: Path) -> None:
    for marker in ("production AI enabled", "autonomous campaign", "live autonomous", "autopilot"):
        result = _write(tmp_path / marker.replace(" ", "-"), scenario_title=marker)

        assert result.success is False


def test_renderer_allows_no_auto_approve(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="no auto approve")

    assert result.success is True


def test_renderer_refuses_output_path_outside_output_dir(tmp_path: Path) -> None:
    bundle = AiSandboxShadowLoopArtifactBundle.for_output_dir(tmp_path / "safe")
    unsafe_bundle = AiSandboxShadowLoopArtifactBundle(
        output_dir=bundle.output_dir,
        read_model_json=tmp_path / "outside.json",
        preview_markdown=bundle.preview_markdown,
        report_html=bundle.report_html,
        run_summary_markdown=bundle.run_summary_markdown,
        smoke_placeholder_json=bundle.smoke_placeholder_json,
    )

    ok, warnings = AiSandboxShadowLoopArtifactPolicy().validate_bundle(
        bundle=unsafe_bundle
    )

    assert ok is False
    assert "output_path_outside_output_dir" in warnings


def test_missing_optional_fingerprints_does_not_crash(tmp_path: Path) -> None:
    result = _write(tmp_path, summary_fingerprint=None, proposal_fingerprint=None)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["actor_steps"][0]["summary_fingerprint"] is None
    assert payload["actor_steps"][0]["proposal_fingerprint"] is None


def test_failed_loop_result_still_writes_safe_summary_artifact(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        stop_reason=AiSandboxShadowLoopStopReason.SAFETY_STOP,
    )

    assert result.success is True
    assert result.bundle.run_summary_markdown.exists()
    assert "safety_stop" in result.bundle.run_summary_markdown.read_text(encoding="utf-8")


def test_artifact_manifest_file_sizes_recorded(tmp_path: Path) -> None:
    result = _write(tmp_path)

    assert result.file_sizes["read_model_json"] > 0
    assert result.file_sizes["preview_markdown"] > 0
    assert result.file_sizes["report_html"] > 0
    assert result.file_sizes["run_summary_markdown"] > 0


def test_trace_metadata_excludes_raw_provider_output(tmp_path: Path) -> None:
    result = _write(tmp_path, trace_events=("round:1:start", "actor:1:keeper:completed"))
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert "raw_model_output" not in json.dumps(payload, ensure_ascii=False)


def test_unsafe_failure_summary_excludes_raw_markers(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_context")

    summary = result.bundle.run_summary_markdown.read_text(encoding="utf-8")
    assert "raw_context" not in summary
    assert "marker_count" in summary


def test_module_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_loop_artifacts.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_module_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_shadow_loop_artifacts.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_loop_artifacts.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
