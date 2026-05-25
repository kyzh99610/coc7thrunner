from __future__ import annotations

import re
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
)
from coc_runner.application.ai_sandbox_artifact_discovery_browser_adapter import (
    AiSandboxArtifactDiscoveryBrowserAdapter,
    AiSandboxDiscoveryBrowserAdapterResult,
    AiSandboxDiscoveryBrowserAdapterViolationCode,
)
from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryRequest,
    AiSandboxArtifactDiscoverySourceKind,
    AiSandboxArtifactDiscoverySourceRoot,
)
from coc_runner.application.ai_sandbox_artifact_discovery_runtime import (
    AiSandboxArtifactDiscoveryRuntime,
    AiSandboxArtifactDiscoveryRuntimeConfig,
    AiSandboxArtifactDiscoveryRuntimeResult,
    AiSandboxArtifactDiscoveryRuntimeViolationCode,
)


RUNTIME = AiSandboxArtifactDiscoveryRuntime()
ADAPTER = AiSandboxArtifactDiscoveryBrowserAdapter()
BROWSER_POLICY = AiSandboxArtifactBrowserPolicy()


def test_runtime_result_adapts_to_browser_view_model(tmp_path: Path) -> None:
    adapter_result = _adapter_result(tmp_path)

    assert adapter_result.browser_view_model.items
    assert adapter_result.browser_view_model.items == adapter_result.browser_items


def test_browser_view_model_validates(tmp_path: Path) -> None:
    view = _adapter_result(tmp_path).browser_view_model

    assert BROWSER_POLICY.validate_view_model(view).is_valid


def test_adapter_result_validates(tmp_path: Path) -> None:
    result = _adapter_result(tmp_path)

    assert result.validation.is_valid
    assert ADAPTER.validate_adapter_result(result).is_valid


@pytest.mark.parametrize(
    "kind",
    (
        AiSandboxArtifactBrowserKind.RUN_JSON,
        AiSandboxArtifactBrowserKind.MARKDOWN_PREVIEW,
        AiSandboxArtifactBrowserKind.RUN_SUMMARY,
        AiSandboxArtifactBrowserKind.HTML_REPORT,
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_JSON,
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_MD,
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_PNG,
        AiSandboxArtifactBrowserKind.REPLAY_PACKAGE,
        AiSandboxArtifactBrowserKind.EXPORT_PACKAGE,
        AiSandboxArtifactBrowserKind.REVIEW_HANDOFF_PACKAGE,
        AiSandboxArtifactBrowserKind.SKIP_REPORT,
    ),
)
def test_browser_items_include_required_artifact_kind(
    tmp_path: Path,
    kind: AiSandboxArtifactBrowserKind,
) -> None:
    assert kind in {item.artifact_kind for item in _adapter_result(tmp_path).browser_items}


def test_browser_groups_are_generated(tmp_path: Path) -> None:
    assert _adapter_result(tmp_path).browser_view_model.groups


@pytest.mark.parametrize(
    "copy",
    (
        "Artifacts only",
        "Not authoritative",
        "No canonical mutation",
        "No DB write",
        "No review enqueue",
    ),
)
def test_browser_boundary_copy(tmp_path: Path, copy: str) -> None:
    assert copy in _adapter_result(tmp_path).browser_view_model.boundary_copy


def test_every_browser_item_has_safe_relative_path_label(tmp_path: Path) -> None:
    for item in _adapter_result(tmp_path).browser_items:
        assert ":" not in item.path_label
        assert not item.path_label.startswith("/")
        assert ".." not in item.path_label.replace("\\", "/").split("/")


def test_no_browser_item_exposes_absolute_tmp_path(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    result = _adapter_result(tmp_path)

    assert not any(str(root) in item.path_label for item in result.browser_items)


def test_every_browser_item_has_path_fingerprint(tmp_path: Path) -> None:
    assert all(item.path_fingerprint for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_not_authoritative_true(tmp_path: Path) -> None:
    assert all(item.not_authoritative for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_canonical_state_mutated_false(tmp_path: Path) -> None:
    assert not any(item.canonical_state_mutated for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_db_written_false(tmp_path: Path) -> None:
    assert not any(item.db_written for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_review_enqueued_false(tmp_path: Path) -> None:
    assert not any(item.review_enqueued for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_table_loop_used_false(tmp_path: Path) -> None:
    assert not any(item.table_loop_used for item in _adapter_result(tmp_path).browser_items)


def test_every_browser_item_behavior_memory_updated_false(tmp_path: Path) -> None:
    assert not any(item.behavior_memory_updated for item in _adapter_result(tmp_path).browser_items)


def test_runtime_result_records_no_file_body_read(tmp_path: Path) -> None:
    assert _runtime_result(tmp_path).file_body_read is False


def test_runtime_result_records_no_db_read(tmp_path: Path) -> None:
    assert _runtime_result(tmp_path).db_read is False


def test_runtime_result_records_no_provider_call(tmp_path: Path) -> None:
    assert _runtime_result(tmp_path).provider_called is False


def test_integration_does_not_read_file_bodies(tmp_path: Path) -> None:
    body_marker = "BODY_MARKER_MUST_NOT_REACH_BROWSER"
    root = _artifact_root(tmp_path)
    _write(root / "full-auto-run.json", body_marker)
    result = _adapter_result_for_root(root)

    assert body_marker not in str(result.to_payload())


def test_changing_tmp_path_filename_changes_runtime_fingerprint(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "full-auto-run.json")
    first = _runtime_result_for_root(root)
    (root / "full-auto-run.json").rename(root / "renamed-full-auto-run.json")

    assert first.runtime_fingerprint != _runtime_result_for_root(root).runtime_fingerprint


def test_changing_tmp_path_filename_changes_adapter_fingerprint(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "full-auto-run.json")
    first = _adapter_result_for_root(root)
    (root / "full-auto-run.json").rename(root / "renamed-full-auto-run.json")

    assert first.adapter_fingerprint != _adapter_result_for_root(root).adapter_fingerprint


def test_unsupported_file_can_be_skipped_without_breaking_browser_view(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "full-auto-run.json")
    _write(root / "unsupported.txt")
    runtime_result = _runtime_result_for_root(
        root,
        AiSandboxArtifactDiscoveryRuntimeConfig.build(include_skipped=False),
    )
    adapter_result = ADAPTER.adapt_result(runtime_result.discovery_result)

    assert _has_warning(
        runtime_result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.UNSUPPORTED_FILE_WARNING,
    )
    assert AiSandboxArtifactBrowserKind.RUN_JSON in {
        item.artifact_kind for item in adapter_result.browser_items
    }
    assert adapter_result.validation.is_valid


def test_unknown_candidate_fails_closed_under_adapter_policy(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "unsupported.txt")
    runtime_result = _runtime_result_for_root(root)
    adapter_result = ADAPTER.adapt_result(runtime_result.discovery_result)

    assert _has_warning(
        runtime_result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.UNSUPPORTED_FILE_WARNING,
    )
    assert _has_adapter_code(
        adapter_result,
        AiSandboxDiscoveryBrowserAdapterViolationCode.UNKNOWN_CANDIDATE_KIND_REJECTED,
    )


def test_path_traversal_root_rejected_fail_closed(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "full-auto-run.json")
    traversal_root = root / ".." / root.name
    result = _runtime_result_for_root(traversal_root)

    assert _has_violation(
        result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_TRAVERSAL_REJECTED,
    )
    assert result.discovery_result.candidates == ()


def test_data_coc_runner_db_candidate_rejected_fail_closed(tmp_path: Path) -> None:
    root = _artifact_root(tmp_path)
    _write(root / "data" / "coc_runner.db")
    result = _runtime_result_for_root(root)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_INVALID)
    assert not result.discovery_result.validation.is_valid


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "enqueue_review",
        "table_loop",
        "canonical_progression",
    ),
)
def test_marker_in_filename_rejected_fail_closed(tmp_path: Path, marker: str) -> None:
    root = _artifact_root(tmp_path)
    _write(root / f"{marker}.json")
    result = _runtime_result_for_root(root)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_INVALID)
    assert not result.discovery_result.validation.is_valid


def test_integration_test_source_does_not_use_real_build_artifacts_path() -> None:
    source = Path(
        "tests/test_ai_sandbox_artifact_discovery_runtime_browser_integration.py"
    ).read_text(encoding="utf-8")
    forbidden = "build" + "-artifacts"

    assert forbidden not in source


def test_runtime_source_still_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_runtime.py"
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


def test_adapter_source_still_has_no_filesystem_runtime_calls() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_browser_adapter.py"
    ).read_text(encoding="utf-8")

    for forbidden in ("open(", ".read", ".glob", "os.listdir", ".iterdir", "Path("):
        assert forbidden not in source


def _adapter_result(tmp_path: Path) -> AiSandboxDiscoveryBrowserAdapterResult:
    return _adapter_result_for_root(_populated_artifact_root(tmp_path))


def _runtime_result(tmp_path: Path) -> AiSandboxArtifactDiscoveryRuntimeResult:
    return _runtime_result_for_root(_populated_artifact_root(tmp_path))


def _adapter_result_for_root(
    root: Path,
    config: AiSandboxArtifactDiscoveryRuntimeConfig | None = None,
) -> AiSandboxDiscoveryBrowserAdapterResult:
    runtime_result = _runtime_result_for_root(root, config)
    return ADAPTER.adapt_result(runtime_result.discovery_result)


def _runtime_result_for_root(
    root: Path,
    config: AiSandboxArtifactDiscoveryRuntimeConfig | None = None,
) -> AiSandboxArtifactDiscoveryRuntimeResult:
    return RUNTIME.discover(_request(root), config)


def _populated_artifact_root(tmp_path: Path) -> Path:
    root = _artifact_root(tmp_path)
    for filename in (
        "full-auto-run.json",
        "full-auto-preview.md",
        "full-auto-run-summary.md",
        "full-auto-report.html",
        "full-auto-visual-smoke.json",
        "full-auto-visual-smoke.md",
        "full-auto-1280x720.png",
        "replay-package.json",
        "export-package.json",
        "review-handoff-package.json",
        "manual-provider-smoke-skip.md",
    ):
        _write(root / filename)
    return root


def _artifact_root(tmp_path: Path) -> Path:
    root = tmp_path / "sandbox-artifacts"
    root.mkdir(exist_ok=True)
    return root


def _request(root: Path) -> AiSandboxArtifactDiscoveryRequest:
    return AiSandboxArtifactDiscoveryRequest.build(
        request_id="phase23c-runtime-browser-integration",
        source_roots=(_source_root(root),),
        allowed_candidate_kinds=tuple(AiSandboxArtifactDiscoveryCandidateKind),
        include_skipped=True,
        include_visual_smoke=True,
        metadata={"integration": "phase23c_tmp_path_only"},
        no_filesystem_scan_ack=True,
        no_db_read_ack=True,
        no_provider_ack=True,
        artifact_only_ack=True,
    )


def _source_root(root: Path) -> AiSandboxArtifactDiscoverySourceRoot:
    return AiSandboxArtifactDiscoverySourceRoot.build(
        source_root_id="source-root-phase23c-tmp",
        source_kind=AiSandboxArtifactDiscoverySourceKind.PHASE_OUTPUT_DIR,
        root_label=str(root),
        root_fingerprint="fp-source-root-phase23c-tmp",
        allowed_relative_prefixes=(),
        metadata={"integration": "phase23c_tmp_path_only"},
        no_runtime_read=True,
    )


def _write(path: Path, content: str = "{}") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _has_violation(
    result: AiSandboxArtifactDiscoveryRuntimeResult,
    code: AiSandboxArtifactDiscoveryRuntimeViolationCode,
) -> bool:
    return any(violation.code == code for violation in result.runtime_violations)


def _has_warning(
    result: AiSandboxArtifactDiscoveryRuntimeResult,
    code: AiSandboxArtifactDiscoveryRuntimeViolationCode,
) -> bool:
    return any(warning.code == code for warning in result.runtime_warnings)


def _has_adapter_code(
    result: AiSandboxDiscoveryBrowserAdapterResult,
    code: AiSandboxDiscoveryBrowserAdapterViolationCode,
) -> bool:
    return any(violation.code == code for violation in result.validation.violations)
