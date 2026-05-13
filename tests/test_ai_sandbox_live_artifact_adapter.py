from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application import ai_sandbox_live_artifact_adapter
from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
    AiSandboxLiveArtifactBundle,
    AiSandboxLiveArtifactInput,
    AiSandboxLiveArtifactPolicy,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


def _proposal(**overrides: object) -> AiSandboxLiveCollectedProposal:
    payload = {
        "actor_id": "ai-investigator-1",
        "role": AiSandboxActorRole.PLAYER,
        "round_index": 1,
        "summary": "调查员检查旅店账房里公开可见的旧账册。",
        "action_label": "inspect_visible_ledger",
        "rationale_summary": "只基于玩家可见信息，等待 Keeper 人工审核。",
        "proposal_fingerprint": "proposal-fp",
        "validation_status": "valid",
        "warnings": ("no_auto_approve boundary preserved",),
    }
    payload.update(overrides)
    return AiSandboxLiveCollectedProposal(**payload)  # type: ignore[arg-type]


def _input(output_dir: Path | str, **overrides: object) -> AiSandboxLiveArtifactInput:
    payload = {
        "session_id": "session-live-artifact",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "stop_reason": "max_rounds_reached",
        "rounds_completed": 1,
        "max_rounds": 1,
        "db_pre_snapshot_metadata": {
            "session_id": "session-live-artifact",
            "state_version": 2,
            "draft_count": 0,
            "reviewed_count": 0,
            "authoritative_count": 4,
            "fingerprint": "db-pre-fp",
        },
        "db_post_snapshot_metadata": {
            "session_id": "session-live-artifact",
            "state_version": 2,
            "draft_count": 0,
            "reviewed_count": 0,
            "authoritative_count": 4,
            "fingerprint": "db-post-fp",
        },
        "db_unchanged": True,
        "visible_summary_refs_metadata": (
            {
                "actor_id": "ai-investigator-1",
                "role": "player",
                "round_index": 1,
                "state_version": 2,
                "context_fingerprint": "context-fp",
                "summary_fingerprint": "summary-fp",
                "synthetic_memory_fingerprint": "memory-fp",
            },
        ),
        "dry_run_results_metadata": (
            {
                "status": "completed",
                "elapsed_ms": 12,
                "context_fingerprint": "context-fp",
                "summary_fingerprint": "summary-fp",
                "synthetic_memory_fingerprint": "memory-fp",
                "proposal_fingerprint": "proposal-fp",
            },
        ),
        "collected_proposals": (_proposal(),),
        "synthetic_memory_digest_metadata": {
            "memory_fingerprint": "memory-fp",
            "visible_public_count": 1,
            "keeper_only_count": 0,
            "actor_private_count": 0,
            "character_count": 24,
            "budget_remaining": 23,
            "drift_risk_level": "low",
        },
        "output_dir": str(output_dir),
        "request_flags": {
            "dry_run_only": True,
            "no_auto_approve": True,
            "no_table_loop": True,
            "no_review_enqueue": True,
            "allow_localhost_provider": True,
        },
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "warnings": ("synthetic_memory_may_drift",),
    }
    payload.update(overrides)
    return AiSandboxLiveArtifactInput.build(**payload)  # type: ignore[arg-type]


def _write(tmp_path: Path, **overrides: object):
    return AiSandboxLiveArtifactAdapter().write_artifacts(_input(tmp_path, **overrides))


def _codes(result) -> set[str]:
    return {error.code for error in result.validation.errors}


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in output_dir.iterdir())


def test_valid_input_writes_all_live_shadow_loop_artifacts(tmp_path: Path) -> None:
    result = _write(tmp_path)

    assert result.success is True
    assert (tmp_path / "live-shadow-loop-read-model.json").exists()
    assert (tmp_path / "live-shadow-loop-preview.md").exists()
    assert (tmp_path / "live-shadow-loop-report.html").exists()
    assert (tmp_path / "live-shadow-loop-run-summary.md").exists()
    assert (tmp_path / "live-shadow-loop-smoke-placeholder.json").exists()


def test_result_includes_artifact_paths_and_file_sizes(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = result.to_payload()

    assert payload["files"]["read_model_json"].endswith("live-shadow-loop-read-model.json")
    assert result.file_sizes["read_model_json"] > 0
    assert result.file_sizes["report_html"] > 0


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


def test_json_includes_db_unchanged_true(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["db_unchanged"] is True


def test_json_includes_collected_proposal_metadata(tmp_path: Path) -> None:
    result = _write(tmp_path)
    payload = json.loads(result.bundle.read_model_json.read_text(encoding="utf-8"))

    assert payload["collected_proposals"][0]["proposal_fingerprint"] == "proposal-fp"
    assert payload["collected_proposals"][0]["action_label"] == "inspect_visible_ledger"


def test_json_excludes_raw_context_model_provider_fields(tmp_path: Path) -> None:
    result = _write(tmp_path)
    text = result.bundle.read_model_json.read_text(encoding="utf-8").casefold()

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_markdown_includes_live_adapter_shadow_loop_and_synthetic_memory(
    tmp_path: Path,
) -> None:
    result = _write(tmp_path)
    markdown = result.bundle.preview_markdown.read_text(encoding="utf-8")

    assert "live-adapter" in markdown
    assert "shadow loop" in markdown
    assert "synthetic memory" in markdown


def test_markdown_includes_safety_boundaries(tmp_path: Path) -> None:
    result = _write(tmp_path)
    markdown = result.bundle.preview_markdown.read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_html_contains_live_shadow_loop_preview_heading(tmp_path: Path) -> None:
    result = _write(tmp_path)
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "AI Sandbox Live Shadow Loop Preview" in html


def test_html_escapes_script_in_scenario_title(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="<script>alert(1)</script>")
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_escapes_img_in_actor_label_or_metadata(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        collected_proposals=(_proposal(actor_id='<img src=x onerror="bad">'),),
    )
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "<img" not in html
    assert "&lt;img src=x" in html


def test_missing_session_id_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, session_id="")

    assert result.success is False
    assert "missing_session_id" in _codes(result)


def test_missing_output_dir_rejected(tmp_path: Path) -> None:
    result = AiSandboxLiveArtifactAdapter().write_artifacts(_input(""))

    assert result.success is False
    assert "missing_output_dir" in _codes(result)
    assert result.file_sizes == {}


def test_output_dir_traversal_rejected(tmp_path: Path) -> None:
    result = AiSandboxLiveArtifactAdapter().write_artifacts(
        _input(tmp_path / ".." / "unsafe")
    )

    assert result.success is False
    assert "unsafe_output_dir" in _codes(result)


def test_canonical_state_mutated_true_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, canonical_state_mutated=True)

    assert result.success is False
    assert "canonical_state_mutated" in _codes(result)


def test_not_authoritative_false_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, not_authoritative=False)

    assert result.success is False
    assert "not_authoritative_required" in _codes(result)


def test_requires_human_review_false_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, requires_human_review=False)

    assert result.success is False
    assert "requires_human_review_required" in _codes(result)


def test_dry_run_only_false_rejected(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        request_flags={
            "dry_run_only": False,
            "no_auto_approve": True,
            "no_table_loop": True,
            "no_review_enqueue": True,
        },
    )

    assert "dry_run_only_required" in _codes(result)


def test_no_auto_approve_false_rejected(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        request_flags={
            "dry_run_only": True,
            "no_auto_approve": False,
            "no_table_loop": True,
            "no_review_enqueue": True,
        },
    )

    assert "no_auto_approve_required" in _codes(result)


def test_no_table_loop_false_rejected(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        request_flags={
            "dry_run_only": True,
            "no_auto_approve": True,
            "no_table_loop": False,
            "no_review_enqueue": True,
        },
    )

    assert "no_table_loop_required" in _codes(result)


def test_no_review_enqueue_false_rejected(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        request_flags={
            "dry_run_only": True,
            "no_auto_approve": True,
            "no_table_loop": True,
            "no_review_enqueue": False,
        },
    )

    assert "no_review_enqueue_required" in _codes(result)


def test_raw_context_marker_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_context")

    assert result.success is False
    assert "safety_marker_rejected" in _codes(result)


def test_raw_model_output_marker_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_model_output")

    assert "safety_marker_rejected" in _codes(result)


def test_raw_provider_envelope_marker_rejected(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_provider_envelope")

    assert "safety_marker_rejected" in _codes(result)


def test_secret_private_marker_rejected(tmp_path: Path) -> None:
    for marker in ("secret_state_refs", "private_notes", "AI_PLAYER_SECRET_MARKER"):
        result = _write(tmp_path / marker.lower(), scenario_title=marker)

        assert "safety_marker_rejected" in _codes(result)


def test_direct_mutate_approve_marker_rejected(tmp_path: Path) -> None:
    for marker in ("execute_directly", "mutate_state", "approve_action"):
        result = _write(tmp_path / marker, scenario_title=marker)

        assert "direct_mutation_marker_rejected" in _codes(result)


def test_table_loop_autonomous_marker_rejected(tmp_path: Path) -> None:
    for marker in ("table_loop", "autonomous campaign", "production AI enabled"):
        result = _write(tmp_path / marker.replace(" ", "-"), scenario_title=marker)

        assert result.success is False


def test_no_auto_approve_wording_allowed(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="no_auto_approve / no table-loop")

    assert result.success is True


def test_unsafe_marker_writes_only_safe_failure_summary(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_context")

    assert result.success is False
    assert result.bundle.run_summary_markdown.exists()
    assert not result.bundle.read_model_json.exists()
    assert not result.bundle.report_html.exists()


def test_safe_failure_summary_contains_no_unsafe_marker(tmp_path: Path) -> None:
    result = _write(tmp_path, scenario_title="raw_context")
    summary = result.bundle.run_summary_markdown.read_text(encoding="utf-8")

    assert "raw_context" not in summary
    assert "Safety Stop" in summary


def test_db_pre_post_metadata_panel_present(tmp_path: Path) -> None:
    result = _write(tmp_path)
    html = result.bundle.report_html.read_text(encoding="utf-8")

    assert "DB Pre/Post" in html
    assert "draft_count=0" in html
    assert "authoritative_count=4" in html


def test_missing_optional_fingerprints_do_not_crash_when_not_essential(
    tmp_path: Path,
) -> None:
    result = _write(
        tmp_path,
        visible_summary_refs_metadata=({"actor_id": "ai-investigator-1"},),
        dry_run_results_metadata=({"status": "completed"},),
        synthetic_memory_digest_metadata={"memory_fingerprint": "memory-fp"},
    )

    assert result.success is True


def test_log_metadata_excludes_raw_proposal_text_if_unsafe(tmp_path: Path) -> None:
    result = _write(
        tmp_path,
        collected_proposals=(_proposal(summary="raw_context should not persist"),),
    )
    metadata = str(result.log_metadata)

    assert result.success is False
    assert "raw_context" not in metadata


def test_bundle_uses_expected_live_shadow_loop_names(tmp_path: Path) -> None:
    bundle = AiSandboxLiveArtifactBundle.for_output_dir(tmp_path)

    assert bundle.read_model_json.name == "live-shadow-loop-read-model.json"
    assert bundle.preview_markdown.name == "live-shadow-loop-preview.md"
    assert bundle.report_html.name == "live-shadow-loop-report.html"
    assert bundle.run_summary_markdown.name == "live-shadow-loop-run-summary.md"
    assert bundle.smoke_placeholder_json.name == "live-shadow-loop-smoke-placeholder.json"


def test_policy_refuses_bundle_path_outside_output_dir(tmp_path: Path) -> None:
    bundle = AiSandboxLiveArtifactBundle(
        output_dir=tmp_path / "safe",
        read_model_json=tmp_path / "outside.json",
        preview_markdown=tmp_path / "safe" / "live-shadow-loop-preview.md",
        report_html=tmp_path / "safe" / "live-shadow-loop-report.html",
        run_summary_markdown=tmp_path / "safe" / "live-shadow-loop-run-summary.md",
        smoke_placeholder_json=tmp_path / "safe" / "live-shadow-loop-smoke-placeholder.json",
    )
    validation = AiSandboxLiveArtifactPolicy().validate_bundle(bundle)

    assert validation.is_valid is False
    assert "output_path_outside_output_dir" in {
        error.code for error in validation.errors
    }


def test_adapter_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_live_artifact_adapter.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_adapter_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_live_artifact_adapter.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_adapter_has_no_api_table_loop_or_ui_import() -> None:
    source = Path(ai_sandbox_live_artifact_adapter.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "electron" not in source.lower()


def test_existing_shadow_loop_artifact_renderer_is_not_replaced() -> None:
    source = Path(ai_sandbox_live_artifact_adapter.__file__).read_text(encoding="utf-8")

    assert "live-shadow-loop-read-model.json" in source
