from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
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


POLICY = AiSandboxArtifactDiscoveryPolicy()
RUNTIME = AiSandboxArtifactDiscoveryRuntime()


def test_discovers_safe_explicit_tmp_path_root(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    result = _discover(tmp_path)

    assert result.scanned_root_count == 1
    assert result.discovery_result.candidates


def test_discovery_result_validates(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")
    request = _request(tmp_path)

    result = RUNTIME.discover(request)

    assert POLICY.validate_result(result.discovery_result, request).is_valid
    assert result.discovery_result.validation.is_valid


def test_runtime_result_records_no_file_body_read(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).file_body_read is False


def test_runtime_result_records_no_db_read(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).db_read is False


def test_runtime_result_records_no_provider_call(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).provider_called is False


@pytest.mark.parametrize(
    ("filename", "expected_kind"),
    (
        ("run.json", AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON),
        ("preview.md", AiSandboxArtifactDiscoveryCandidateKind.MARKDOWN_PREVIEW),
        ("run-summary.md", AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY),
        ("report.html", AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT),
        ("route-visual-smoke.json", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_JSON),
        ("route-visual-smoke.md", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_MD),
        ("route-visual-smoke.png", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_PNG),
        ("replay-package.json", AiSandboxArtifactDiscoveryCandidateKind.REPLAY_PACKAGE),
        ("export-package.json", AiSandboxArtifactDiscoveryCandidateKind.EXPORT_PACKAGE),
        ("review-handoff-package.json", AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE),
        ("manual-skip-report.md", AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT),
    ),
)
def test_classifies_candidate_kinds(
    tmp_path: Path,
    filename: str,
    expected_kind: AiSandboxArtifactDiscoveryCandidateKind,
) -> None:
    _write(tmp_path / filename)

    assert _single_candidate(_discover(tmp_path)).candidate_kind == expected_kind


def test_unsupported_file_becomes_unknown_warning(tmp_path: Path) -> None:
    _write(tmp_path / "notes.txt")

    result = _discover(tmp_path)

    assert _single_candidate(result).candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN
    assert _has_warning(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.UNSUPPORTED_FILE_WARNING)


def test_rejects_missing_root(tmp_path: Path) -> None:
    missing = tmp_path / "missing"

    result = _discover(missing)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_MISSING)
    assert result.discovery_result.candidates == ()


def test_rejects_non_directory_root(tmp_path: Path) -> None:
    file_path = tmp_path / "run.json"
    _write(file_path)

    result = _discover(file_path)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_NOT_DIRECTORY)


def test_rejects_path_traversal_root(tmp_path: Path) -> None:
    root = tmp_path / ".." / tmp_path.name

    result = _discover(root)

    assert _has_violation(
        result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_TRAVERSAL_REJECTED,
    )


def test_rejects_candidate_path_traversal(tmp_path: Path) -> None:
    source_root = _source_root(tmp_path)
    candidate = RUNTIME.build_candidate(
        entry_path=tmp_path / ".." / "outside.json",
        root_path=tmp_path,
        source_root=source_root,
    )

    assert candidate.candidate is None
    assert any(
        violation.code == AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_ESCAPE_REJECTED
        for violation in candidate.violations
    )


def test_rejects_data_coc_runner_db_root(tmp_path: Path) -> None:
    forbidden = tmp_path / "data" / "coc_runner.db"
    forbidden.parent.mkdir()
    _write(forbidden)

    result = _discover(forbidden)

    assert _has_violation(
        result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_PRODUCTION_DB_REJECTED,
    )


def test_rejects_data_coc_runner_db_candidate(tmp_path: Path) -> None:
    forbidden = tmp_path / "data" / "coc_runner.db"
    forbidden.parent.mkdir()
    _write(forbidden)

    result = _discover(tmp_path)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_INVALID)
    assert not result.discovery_result.validation.is_valid


def test_rejects_drive_or_system_root_where_feasible() -> None:
    drive_root = Path(Path.cwd().anchor or "/")

    result = _discover(drive_root)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_SYSTEM_REJECTED)


def test_rejects_absolute_production_path_as_label(tmp_path: Path) -> None:
    source_root = _source_root(tmp_path)
    candidate = RUNTIME.build_candidate(
        entry_path=Path("D:/dev/coc7thrunner/build-artifacts/run.json"),
        root_path=tmp_path,
        source_root=source_root,
    )

    assert candidate.candidate is None
    assert candidate.violations


def test_enforces_max_files(tmp_path: Path) -> None:
    for index in range(3):
        _write(tmp_path / f"run-{index}.json")

    result = _discover(tmp_path, AiSandboxArtifactDiscoveryRuntimeConfig.build(max_files=2))

    assert len(result.discovery_result.candidates) == 2
    assert _has_warning(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.MAX_FILES_REACHED)


def test_enforces_max_depth(tmp_path: Path) -> None:
    deep = tmp_path / "phase23b" / "nested" / "run.json"
    _write(deep)

    result = _discover(tmp_path, AiSandboxArtifactDiscoveryRuntimeConfig.build(max_depth=0))

    assert result.discovery_result.candidates == ()
    assert _has_warning(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.MAX_DEPTH_REACHED)


def test_does_not_read_file_body(tmp_path: Path) -> None:
    body_marker = "THIS_BODY_MUST_NOT_BE_PERSISTED"
    _write(tmp_path / "run.json", body_marker)

    result = _discover(tmp_path)

    assert body_marker not in str(result.to_payload())


def test_does_not_persist_file_content(tmp_path: Path) -> None:
    _write(tmp_path / "run.json", "{\"keeper_secret\":\"not persisted\"}")

    candidate = _single_candidate(_discover(tmp_path))

    assert candidate.content_fingerprint is None
    assert "keeper_secret" not in str(candidate.to_payload())


def test_safe_relative_labels_only(tmp_path: Path) -> None:
    _write(tmp_path / "phase23b" / "run.json")

    label = _single_candidate(_discover(tmp_path)).relative_path_label

    assert label == "phase23b/run.json"
    assert ":" not in label
    assert not label.startswith("/")
    assert ".." not in label.split("/")


def test_candidates_not_authoritative_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert all(candidate.not_authoritative for candidate in _discover(tmp_path).discovery_result.candidates)


def test_candidates_canonical_state_mutated_false(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert not any(candidate.canonical_state_mutated for candidate in _discover(tmp_path).discovery_result.candidates)


def test_candidates_db_written_false(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert not any(candidate.db_written for candidate in _discover(tmp_path).discovery_result.candidates)


def test_candidates_review_enqueued_false(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert not any(candidate.review_enqueued for candidate in _discover(tmp_path).discovery_result.candidates)


def test_candidates_table_loop_used_false(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert not any(candidate.table_loop_used for candidate in _discover(tmp_path).discovery_result.candidates)


def test_candidates_behavior_memory_updated_false(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert not any(
        candidate.behavior_memory_updated
        for candidate in _discover(tmp_path).discovery_result.candidates
    )


def test_manifest_candidates_discovery_only_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert all(manifest.discovery_only for manifest in _discover(tmp_path).discovery_result.manifest_candidates)


def test_manifest_candidates_not_source_of_truth_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert all(
        manifest.not_source_of_truth
        for manifest in _discover(tmp_path).discovery_result.manifest_candidates
    )


def test_summary_no_files_read_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).discovery_result.summary.no_files_read is True


def test_summary_no_db_read_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).discovery_result.summary.no_db_read is True


def test_summary_no_provider_call_true(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    assert _discover(tmp_path).discovery_result.summary.no_provider_call is True


def test_deterministic_runtime_fingerprint(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")

    first = _discover(tmp_path)
    second = _discover(tmp_path)

    assert first.runtime_fingerprint == second.runtime_fingerprint


def test_adding_safe_file_changes_fingerprint(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")
    first = _discover(tmp_path)
    _write(tmp_path / "preview.md")

    assert first.runtime_fingerprint != _discover(tmp_path).runtime_fingerprint


def test_changing_filename_changes_fingerprint(tmp_path: Path) -> None:
    _write(tmp_path / "run.json")
    first = _discover(tmp_path)
    (tmp_path / "run.json").rename(tmp_path / "changed-run.json")

    assert first.runtime_fingerprint != _discover(tmp_path).runtime_fingerprint


def test_duplicate_candidate_ids_avoided(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "run.json")
    _write(tmp_path / "b" / "run.json")

    candidate_ids = [candidate.candidate_id for candidate in _discover(tmp_path).discovery_result.candidates]

    assert len(candidate_ids) == len(set(candidate_ids))


def test_symlink_escape_rejected_or_skipped_with_warning(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    _write(outside / "run.json")
    link = tmp_path / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable in this environment")

    result = _discover(tmp_path)

    assert not any("escape/run.json" == candidate.relative_path_label for candidate in result.discovery_result.candidates)
    assert _has_violation(
        result,
        AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_ESCAPE_REJECTED,
    )


def test_remote_path_rejected() -> None:
    result = _discover("http://127.0.0.1:8000/artifacts")

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_REMOTE_REJECTED)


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
def test_forbidden_markers_rejected_in_labels(tmp_path: Path, marker: str) -> None:
    _write(tmp_path / f"{marker}.json")

    result = _discover(tmp_path)

    assert _has_violation(result, AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_INVALID)
    assert not result.discovery_result.validation.is_valid


def test_source_has_no_runtime_service_imports() -> None:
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


def test_source_has_no_db_write_apis() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_runtime.py"
    ).read_text(encoding="utf-8").casefold()

    for forbidden in ("sqlite", "connect(", ".commit(", "insert into", "update ", "delete from"):
        assert forbidden not in source


def _discover(
    root: Path | str,
    config: AiSandboxArtifactDiscoveryRuntimeConfig | None = None,
) -> AiSandboxArtifactDiscoveryRuntimeResult:
    return RUNTIME.discover(_request(root), config)


def _request(root: Path | str) -> AiSandboxArtifactDiscoveryRequest:
    return AiSandboxArtifactDiscoveryRequest.build(
        request_id="phase23b-runtime-request",
        source_roots=(_source_root(root),),
        allowed_candidate_kinds=tuple(AiSandboxArtifactDiscoveryCandidateKind),
        include_skipped=True,
        include_visual_smoke=True,
        metadata={"runtime": "phase23b_metadata_only"},
        no_filesystem_scan_ack=True,
        no_db_read_ack=True,
        no_provider_ack=True,
        artifact_only_ack=True,
    )


def _source_root(root: Path | str) -> AiSandboxArtifactDiscoverySourceRoot:
    return AiSandboxArtifactDiscoverySourceRoot.build(
        source_root_id="source-root-phase23b-tmp",
        source_kind=AiSandboxArtifactDiscoverySourceKind.PHASE_OUTPUT_DIR,
        root_label=str(root),
        root_fingerprint="fp-source-root-phase23b-tmp",
        allowed_relative_prefixes=(),
        metadata={"runtime": "phase23b_metadata_only"},
        no_runtime_read=True,
    )


def _write(path: Path, content: str = "{}") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _single_candidate(result: AiSandboxArtifactDiscoveryRuntimeResult):
    assert len(result.discovery_result.candidates) == 1
    return result.discovery_result.candidates[0]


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
