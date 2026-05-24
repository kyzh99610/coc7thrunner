from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserSourceMode,
)
from coc_runner.application.ai_sandbox_artifact_discovery_browser_adapter import (
    AiSandboxArtifactDiscoveryBrowserAdapter,
    AiSandboxDiscoveryBrowserAdapterResult,
    AiSandboxDiscoveryBrowserAdapterViolationCode,
)
from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoverySafetyStatus,
)
from coc_runner.application.ai_sandbox_artifact_discovery_fixtures import (
    build_sample_discovery_result,
)


ADAPTER = AiSandboxArtifactDiscoveryBrowserAdapter()
BROWSER_POLICY = AiSandboxArtifactBrowserPolicy()


def test_adapts_sample_discovery_result() -> None:
    result = _adapter_result()

    assert result.source_result_id == build_sample_discovery_result().result_id
    assert result.browser_items
    assert result.browser_view_model.items == result.browser_items


def test_adapter_result_validates() -> None:
    result = _adapter_result()

    assert result.validation.is_valid
    assert ADAPTER.validate_adapter_result(result).is_valid


def test_output_browser_view_model_validates() -> None:
    assert BROWSER_POLICY.validate_view_model(_view()).is_valid


def test_maps_all_required_candidate_kinds() -> None:
    expected = set(AiSandboxArtifactBrowserKind)
    actual = {
        ADAPTER.map_candidate_kind(kind)
        for kind in AiSandboxArtifactDiscoveryCandidateKind
        if kind is not AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN
    }

    assert actual == expected


def test_maps_all_required_source_modes() -> None:
    assert {item.source_mode for item in _items()} == set(AiSandboxArtifactBrowserSourceMode)


def test_browser_items_preserve_path_fingerprints() -> None:
    discovery_by_id = {
        candidate.candidate_id: candidate for candidate in build_sample_discovery_result().candidates
    }

    assert all(
        item.path_fingerprint == discovery_by_id[item.artifact_id].path_fingerprint
        for item in _items()
    )


def test_browser_items_preserve_content_fingerprints() -> None:
    discovery_by_id = {
        candidate.candidate_id: candidate for candidate in build_sample_discovery_result().candidates
    }

    assert all(
        item.content_fingerprint == discovery_by_id[item.artifact_id].content_fingerprint
        for item in _items()
    )


def test_browser_items_preserve_safe_relative_path_labels() -> None:
    assert all(".." not in item.path_label.replace("\\", "/").split("/") for item in _items())
    assert not any(":" in item.path_label for item in _items())


def test_browser_items_are_not_authoritative_true() -> None:
    assert all(item.not_authoritative for item in _items())


def test_browser_items_canonical_state_mutated_false() -> None:
    assert not any(item.canonical_state_mutated for item in _items())


def test_browser_items_db_written_false() -> None:
    assert not any(item.db_written for item in _items())


def test_browser_items_review_enqueued_false() -> None:
    assert not any(item.review_enqueued for item in _items())


def test_browser_items_table_loop_used_false() -> None:
    assert not any(item.table_loop_used for item in _items())


def test_browser_items_behavior_memory_updated_false() -> None:
    assert not any(item.behavior_memory_updated for item in _items())


def test_view_model_boundary_copy_includes_artifacts_only() -> None:
    assert "Artifacts only" in _view().boundary_copy


def test_view_model_boundary_copy_includes_not_authoritative() -> None:
    assert "Not authoritative" in _view().boundary_copy


def test_view_model_boundary_copy_includes_no_canonical_mutation() -> None:
    assert "No canonical mutation" in _view().boundary_copy


def test_view_model_boundary_copy_includes_no_review_enqueue() -> None:
    assert "No review enqueue" in _view().boundary_copy


def test_groups_include_fake_full_auto() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO)


def test_groups_include_review_handoff_preview() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW)


def test_groups_include_replay_export_package() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE)


def test_groups_include_visual_smoke_reports() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT)


def test_groups_include_manual_provider_smoke_skipped() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED)


def test_adapter_result_no_files_read_true() -> None:
    assert _adapter_result().no_files_read is True


def test_adapter_result_no_db_read_true() -> None:
    assert _adapter_result().no_db_read is True


def test_adapter_result_no_provider_call_true() -> None:
    assert _adapter_result().no_provider_call is True


def test_rejects_invalid_discovery_result() -> None:
    discovery_result = build_sample_discovery_result()
    invalid = replace(
        discovery_result,
        summary=replace(discovery_result.summary, no_files_read=False),
    )

    result = ADAPTER.adapt_result(invalid)

    assert _has_code(result, AiSandboxDiscoveryBrowserAdapterViolationCode.DISCOVERY_RESULT_INVALID)
    assert _has_code(result, AiSandboxDiscoveryBrowserAdapterViolationCode.FILES_READ_REJECTED)


def test_rejects_duplicate_candidate_ids() -> None:
    discovery_result = build_sample_discovery_result()
    duplicated = replace(
        discovery_result,
        candidates=(discovery_result.candidates[0], *discovery_result.candidates),
    )

    result = ADAPTER.adapt_result(duplicated)

    assert _has_code(result, AiSandboxDiscoveryBrowserAdapterViolationCode.DUPLICATE_BROWSER_ITEM_ID)


def test_rejects_unsupported_unknown_candidate() -> None:
    discovery_result = build_sample_discovery_result()
    unknown = replace(
        discovery_result.candidates[0],
        candidate_id="candidate-unknown-artifact",
        relative_path_label="phase22b/unknown.artifact",
        candidate_kind=AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN,
        path_fingerprint="fp-path-unknown-artifact",
    )
    changed = replace(discovery_result, candidates=(unknown, *discovery_result.candidates))

    result = ADAPTER.adapt_result(changed)

    assert _has_code(
        result,
        AiSandboxDiscoveryBrowserAdapterViolationCode.UNKNOWN_CANDIDATE_KIND_REJECTED,
    )


def test_rejects_browser_item_validation_failure() -> None:
    result = _adapter_result()
    bad_item = replace(result.browser_items[0], path_label="../unsafe/run.json")
    changed = replace(result, browser_items=(bad_item, *result.browser_items[1:]))

    validation = ADAPTER.validate_adapter_result(changed)

    assert any(
        violation.code == AiSandboxDiscoveryBrowserAdapterViolationCode.BROWSER_ITEM_INVALID
        for violation in validation.violations
    )


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "production UI route enabled",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
    ),
)
def test_rejects_forbidden_markers(marker: str) -> None:
    result = _adapter_result()
    changed = replace(
        result,
        safe_metadata={"marker": marker},
        adapter_fingerprint=result.adapter_fingerprint,
    )

    assert not ADAPTER.validate_adapter_result(changed).is_valid


def test_adapter_fingerprint_deterministic() -> None:
    first = _adapter_result()
    second = _adapter_result()

    assert first.adapter_fingerprint == second.adapter_fingerprint
    assert ADAPTER.compute_adapter_fingerprint(first) == first.adapter_fingerprint


def test_changing_candidate_path_changes_adapter_fingerprint() -> None:
    discovery_result = build_sample_discovery_result()
    changed_candidate = replace(
        discovery_result.candidates[0],
        relative_path_label="phase22c/changed/run.json",
        path_fingerprint="fp-path-changed",
    )
    changed = replace(
        discovery_result,
        candidates=(changed_candidate, *discovery_result.candidates[1:]),
    )

    assert _adapter_result().adapter_fingerprint != ADAPTER.adapt_result(changed).adapter_fingerprint


def test_changing_source_mode_changes_adapter_fingerprint() -> None:
    discovery_result = build_sample_discovery_result()
    changed_candidate = replace(
        discovery_result.candidates[0],
        metadata={
            **dict(discovery_result.candidates[0].metadata or {}),
            "source_group": AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT.value,
        },
    )
    changed = replace(
        discovery_result,
        candidates=(changed_candidate, *discovery_result.candidates[1:]),
    )

    assert _adapter_result().adapter_fingerprint != ADAPTER.adapt_result(changed).adapter_fingerprint


def test_source_has_no_filesystem_runtime_calls() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_browser_adapter.py"
    ).read_text(encoding="utf-8")

    for forbidden in ("open(", ".read", ".glob", "os.listdir", ".iterdir", "Path("):
        assert forbidden not in source


def test_source_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_browser_adapter.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
        "db",
        "database",
        "review",
        "approve",
    ):
        assert forbidden not in import_tokens


def _adapter_result() -> AiSandboxDiscoveryBrowserAdapterResult:
    return ADAPTER.adapt_result(build_sample_discovery_result())


def _view():
    return _adapter_result().browser_view_model


def _items():
    return _adapter_result().browser_items


def _assert_group_present(source_mode: AiSandboxArtifactBrowserSourceMode) -> None:
    assert source_mode in {group.source_mode for group in _view().groups}


def _has_code(
    result: AiSandboxDiscoveryBrowserAdapterResult,
    code: AiSandboxDiscoveryBrowserAdapterViolationCode,
) -> bool:
    return any(violation.code == code for violation in result.validation.violations)
