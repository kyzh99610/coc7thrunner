from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
    AiSandboxArtifactDiscoverySafetyStatus,
    AiSandboxArtifactDiscoverySourceKind,
)
from coc_runner.application.ai_sandbox_artifact_discovery_fixtures import (
    build_fake_full_auto_discovery_candidates,
    build_local_model_baseline_source_root,
    build_manual_provider_smoke_skipped_discovery_candidates,
    build_manual_smoke_source_root,
    build_phase_output_source_root,
    build_provider_backed_mocked_discovery_candidates,
    build_provider_real_mode_fake_server_discovery_candidates,
    build_replay_export_discovery_candidates,
    build_review_handoff_discovery_candidates,
    build_sample_discovery_request,
    build_sample_discovery_result,
    build_sample_manifest_candidates,
    build_skip_report_source_root,
    build_static_fixture_source_root,
    build_visual_smoke_discovery_candidates,
)


POLICY = AiSandboxArtifactDiscoveryPolicy()


def test_local_model_baseline_source_root_validates() -> None:
    assert POLICY.validate_source_root(build_local_model_baseline_source_root()).is_valid


def test_phase_output_source_root_validates() -> None:
    assert POLICY.validate_source_root(build_phase_output_source_root("phase20e")).is_valid


def test_manual_smoke_source_root_validates() -> None:
    assert POLICY.validate_source_root(build_manual_smoke_source_root()).is_valid


def test_static_fixture_source_root_validates() -> None:
    assert POLICY.validate_source_root(build_static_fixture_source_root()).is_valid


def test_skip_report_source_root_validates() -> None:
    assert POLICY.validate_source_root(build_skip_report_source_root()).is_valid


def test_sample_discovery_request_validates() -> None:
    assert POLICY.validate_request(build_sample_discovery_request()).is_valid


def test_fake_full_auto_candidates_validate() -> None:
    _assert_candidates_validate(build_fake_full_auto_discovery_candidates())


def test_provider_backed_mocked_candidates_validate() -> None:
    _assert_candidates_validate(build_provider_backed_mocked_discovery_candidates())


def test_provider_real_mode_fake_server_candidates_validate() -> None:
    _assert_candidates_validate(build_provider_real_mode_fake_server_discovery_candidates())


def test_manual_provider_smoke_skipped_candidates_validate() -> None:
    _assert_candidates_validate(build_manual_provider_smoke_skipped_discovery_candidates())


def test_review_handoff_candidates_validate() -> None:
    _assert_candidates_validate(build_review_handoff_discovery_candidates())


def test_replay_export_candidates_validate() -> None:
    _assert_candidates_validate(build_replay_export_discovery_candidates())


def test_visual_smoke_candidates_validate() -> None:
    _assert_candidates_validate(build_visual_smoke_discovery_candidates())


def test_sample_manifest_candidates_validate() -> None:
    result = build_sample_discovery_result()

    for manifest_candidate in build_sample_manifest_candidates(result.candidates):
        assert POLICY.validate_manifest_candidate(manifest_candidate, result.candidates).is_valid


def test_sample_discovery_result_validates() -> None:
    result = build_sample_discovery_result()

    assert POLICY.validate_result(result, build_sample_discovery_request()).is_valid


def test_sample_result_summary_records_no_files_read() -> None:
    assert build_sample_discovery_result().summary.no_files_read is True


def test_sample_result_summary_records_no_db_read() -> None:
    assert build_sample_discovery_result().summary.no_db_read is True


def test_sample_result_summary_records_no_provider_call() -> None:
    assert build_sample_discovery_result().summary.no_provider_call is True


def test_sample_result_includes_all_required_candidate_kinds() -> None:
    expected = set(AiSandboxArtifactDiscoveryCandidateKind) - {
        AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN
    }

    assert {candidate.candidate_kind for candidate in _candidates()} == expected


def test_sample_result_includes_all_required_source_kinds() -> None:
    request = build_sample_discovery_request()

    assert {root.source_kind for root in request.source_roots} == set(
        AiSandboxArtifactDiscoverySourceKind
    )


def test_sample_result_includes_skip_report_candidate() -> None:
    assert AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT in {
        candidate.candidate_kind for candidate in _candidates()
    }


def test_every_candidate_not_authoritative_true() -> None:
    assert all(candidate.not_authoritative for candidate in _candidates())


def test_every_candidate_canonical_state_mutated_false() -> None:
    assert not any(candidate.canonical_state_mutated for candidate in _candidates())


def test_every_candidate_db_written_false() -> None:
    assert not any(candidate.db_written for candidate in _candidates())


def test_every_candidate_review_enqueued_false() -> None:
    assert not any(candidate.review_enqueued for candidate in _candidates())


def test_every_candidate_table_loop_used_false() -> None:
    assert not any(candidate.table_loop_used for candidate in _candidates())


def test_every_candidate_behavior_memory_updated_false() -> None:
    assert not any(candidate.behavior_memory_updated for candidate in _candidates())


def test_every_manifest_candidate_discovery_only_true() -> None:
    assert all(manifest.discovery_only for manifest in build_sample_discovery_result().manifest_candidates)


def test_every_manifest_candidate_not_source_of_truth_true() -> None:
    assert all(
        manifest.not_source_of_truth
        for manifest in build_sample_discovery_result().manifest_candidates
    )


def test_no_candidate_path_contains_data_coc_runner_db() -> None:
    assert not any(
        "data/coc_runner.db" in candidate.relative_path_label.replace("\\", "/")
        for candidate in _candidates()
    )


def test_no_metadata_contains_raw_context() -> None:
    _assert_metadata_excludes("raw_context")


def test_no_metadata_contains_raw_provider_envelope() -> None:
    _assert_metadata_excludes("raw_provider_envelope")


def test_no_metadata_contains_raw_model_output() -> None:
    _assert_metadata_excludes("raw_model_output")


def test_no_metadata_contains_session_json() -> None:
    _assert_metadata_excludes("session_json")


def test_no_metadata_contains_private_notes() -> None:
    _assert_metadata_excludes("private_notes")


def test_no_metadata_contains_secret_state_refs() -> None:
    _assert_metadata_excludes("secret_state_refs")


def test_no_metadata_contains_ai_player_secret_marker() -> None:
    _assert_metadata_excludes("AI_PLAYER_SECRET_MARKER")


def test_no_metadata_contains_authoritative_apply() -> None:
    _assert_metadata_excludes("authoritative_apply")


def test_no_metadata_contains_enqueue_review() -> None:
    _assert_metadata_excludes("enqueue_review")


def test_no_metadata_contains_approve_action() -> None:
    _assert_metadata_excludes("approve_action")


def test_no_metadata_contains_table_loop() -> None:
    _assert_metadata_excludes("table_loop")


def test_no_metadata_contains_production_ai_enabled() -> None:
    _assert_metadata_excludes("production_ai_enabled")


def test_no_metadata_contains_autonomous_canonical() -> None:
    _assert_metadata_excludes("autonomous_canonical")


def test_no_metadata_contains_canonical_progression() -> None:
    _assert_metadata_excludes("canonical_progression")


def test_no_metadata_contains_production_ui_route_enabled() -> None:
    _assert_metadata_excludes("production UI route enabled")


def test_no_metadata_contains_real_provider_started() -> None:
    _assert_metadata_excludes("real provider started")


def test_no_metadata_contains_review_was_enqueued() -> None:
    _assert_metadata_excludes("review was enqueued")


def test_no_metadata_contains_canonical_state_updated() -> None:
    _assert_metadata_excludes("canonical state updated")


def test_no_metadata_contains_behavior_memory_updated() -> None:
    _assert_metadata_excludes("behavior memory updated")


def test_result_fingerprint_deterministic() -> None:
    first = build_sample_discovery_result()
    second = build_sample_discovery_result()

    assert first.result_fingerprint == second.result_fingerprint
    assert POLICY.compute_result_fingerprint(first) == first.result_fingerprint


def test_changing_candidate_path_changes_result_fingerprint() -> None:
    result = build_sample_discovery_result()
    changed_candidate = replace(
        result.candidates[0],
        relative_path_label="phase22b/changed/run.json",
    )
    changed = replace(
        result,
        candidates=(changed_candidate, *result.candidates[1:]),
        result_fingerprint="",
    )

    assert POLICY.compute_result_fingerprint(result) != POLICY.compute_result_fingerprint(changed)


def test_changing_manifest_candidate_set_changes_result_fingerprint() -> None:
    result = build_sample_discovery_result()
    changed = replace(result, manifest_candidates=result.manifest_candidates[1:], result_fingerprint="")

    assert POLICY.compute_result_fingerprint(result) != POLICY.compute_result_fingerprint(changed)


def test_fixture_source_has_no_filesystem_runtime_calls() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_fixtures.py"
    ).read_text(encoding="utf-8")

    for forbidden in ("open(", ".read", ".glob", "os.listdir", ".iterdir", "Path("):
        assert forbidden not in source


def test_fixture_source_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_discovery_fixtures.py"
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


def _candidates() -> tuple:
    return build_sample_discovery_result().candidates


def _assert_candidates_validate(candidates: tuple) -> None:
    request = build_sample_discovery_request()
    assert candidates
    for candidate in candidates:
        assert POLICY.validate_candidate(candidate, request.source_roots).is_valid


def _assert_metadata_excludes(marker: str) -> None:
    marker_lower = marker.casefold()
    result = build_sample_discovery_result()
    metadata_values: list[str] = []
    for root in build_sample_discovery_request().source_roots:
        metadata_values.extend(f"{key} {value}" for key, value in (root.metadata or {}).items())
    metadata_values.extend(
        f"{key} {value}" for key, value in (build_sample_discovery_request().metadata or {}).items()
    )
    for candidate in result.candidates:
        metadata_values.extend(
            f"{key} {value}" for key, value in (candidate.metadata or {}).items()
        )
    for manifest in result.manifest_candidates:
        metadata_values.extend(
            f"{key} {value}" for key, value in (manifest.metadata or {}).items()
        )
    metadata_values.extend(
        f"{key} {value}" for key, value in (result.summary.metadata or {}).items()
    )
    metadata_values.extend(f"{key} {value}" for key, value in (result.safe_metadata or {}).items())

    assert marker_lower not in " ".join(metadata_values).casefold()
