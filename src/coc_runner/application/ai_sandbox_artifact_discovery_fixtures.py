from __future__ import annotations

from collections.abc import Sequence

from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
    AiSandboxArtifactDiscoveryRequest,
    AiSandboxArtifactDiscoveryResult,
    AiSandboxArtifactDiscoverySafetyStatus,
    AiSandboxArtifactDiscoverySourceKind,
    AiSandboxArtifactDiscoverySourceRoot,
    AiSandboxArtifactDiscoveryValidationResult,
    AiSandboxArtifactManifestCandidate,
    AiSandboxArtifactPathCandidate,
    stable_fingerprint,
)


_POLICY = AiSandboxArtifactDiscoveryPolicy()
_ALL_CANDIDATE_KINDS = tuple(AiSandboxArtifactDiscoveryCandidateKind)


def build_local_model_baseline_source_root() -> AiSandboxArtifactDiscoverySourceRoot:
    return _source_root(
        source_root_id="source-root-local-model-baseline",
        source_kind=AiSandboxArtifactDiscoverySourceKind.LOCAL_MODEL_BASELINE,
        root_label="build-artifacts/local-model-baseline",
        root_fingerprint="fp-source-root-local-model-baseline",
        prefixes=("phase20b", "phase20h", "phase21p"),
    )


def build_phase_output_source_root(phase_label: str) -> AiSandboxArtifactDiscoverySourceRoot:
    normalized_phase = _safe_slug(phase_label)
    return _source_root(
        source_root_id=f"source-root-{normalized_phase}",
        source_kind=AiSandboxArtifactDiscoverySourceKind.PHASE_OUTPUT_DIR,
        root_label=f"build-artifacts/local-model-baseline/{normalized_phase}",
        root_fingerprint=f"fp-source-root-{normalized_phase}",
        prefixes=(normalized_phase,),
    )


def build_manual_smoke_source_root() -> AiSandboxArtifactDiscoverySourceRoot:
    return _source_root(
        source_root_id="source-root-manual-smoke",
        source_kind=AiSandboxArtifactDiscoverySourceKind.MANUAL_SMOKE_OUTPUT,
        root_label="manual-smoke-output",
        root_fingerprint="fp-source-root-manual-smoke",
        prefixes=("manual-smoke",),
    )


def build_static_fixture_source_root() -> AiSandboxArtifactDiscoverySourceRoot:
    return _source_root(
        source_root_id="source-root-static-fixture",
        source_kind=AiSandboxArtifactDiscoverySourceKind.STATIC_FIXTURE,
        root_label="static-fixtures/ai-sandbox",
        root_fingerprint="fp-source-root-static-fixture",
        prefixes=("phase21c", "phase22b"),
    )


def build_skip_report_source_root() -> AiSandboxArtifactDiscoverySourceRoot:
    return _source_root(
        source_root_id="source-root-skip-report",
        source_kind=AiSandboxArtifactDiscoverySourceKind.SKIP_REPORT_DIR,
        root_label="skip-report-output",
        root_fingerprint="fp-source-root-skip-report",
        prefixes=("phase19i", "phase21m"),
    )


def build_fake_full_auto_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("fake-full-auto-run-json", "phase20b/fake-full-auto/run.json", AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON, "source-root-local-model-baseline", "fake_full_auto", "run-fake-full-auto"),
        _candidate("fake-full-auto-markdown-preview", "phase20b/fake-full-auto/preview.md", AiSandboxArtifactDiscoveryCandidateKind.MARKDOWN_PREVIEW, "source-root-local-model-baseline", "fake_full_auto", "run-fake-full-auto"),
        _candidate("fake-full-auto-run-summary", "phase20b/fake-full-auto/run-summary.md", AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY, "source-root-local-model-baseline", "fake_full_auto", "run-fake-full-auto"),
        _candidate("fake-full-auto-html-report", "phase20b/fake-full-auto/report.html", AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT, "source-root-local-model-baseline", "fake_full_auto", "run-fake-full-auto"),
    )


def build_provider_backed_mocked_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("provider-backed-mocked-run-json", "phase20b/provider-backed-mocked/run.json", AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON, "source-root-local-model-baseline", "provider_backed_one_round_mocked", "run-provider-backed-mocked"),
        _candidate("provider-backed-mocked-html-report", "phase20b/provider-backed-mocked/report.html", AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT, "source-root-local-model-baseline", "provider_backed_one_round_mocked", "run-provider-backed-mocked"),
    )


def build_provider_real_mode_fake_server_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("provider-real-mode-fake-server-run-json", "phase20b/provider-real-mode-fake-server/run.json", AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON, "source-root-local-model-baseline", "provider_real_mode_fake_server", "run-provider-real-mode-fake-server"),
        _candidate("provider-real-mode-fake-server-html-report", "phase20b/provider-real-mode-fake-server/report.html", AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT, "source-root-local-model-baseline", "provider_real_mode_fake_server", "run-provider-real-mode-fake-server"),
    )


def build_manual_provider_smoke_skipped_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("manual-provider-smoke-skipped-report", "phase19i/manual-smoke/skip-report.md", AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT, "source-root-skip-report", "manual_provider_smoke_skipped", "run-manual-provider-smoke-skipped", safety_status=AiSandboxArtifactDiscoverySafetyStatus.SKIPPED),
    )


def build_review_handoff_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("review-handoff-package", "phase20g/review-handoff-package.json", AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE, "source-root-local-model-baseline", "review_handoff_preview", "run-fog-hotel-handoff"),
        _candidate("review-handoff-preview-md", "phase20g/review-handoff-preview.md", AiSandboxArtifactDiscoveryCandidateKind.MARKDOWN_PREVIEW, "source-root-local-model-baseline", "review_handoff_preview", "run-fog-hotel-handoff"),
        _candidate("review-handoff-summary-md", "phase20g/review-handoff-run-summary.md", AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY, "source-root-local-model-baseline", "review_handoff_preview", "run-fog-hotel-handoff"),
        _candidate("review-handoff-html-report", "phase20h/review-handoff-report.html", AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT, "source-root-local-model-baseline", "review_handoff_preview", "run-fog-hotel-handoff"),
    )


def build_replay_export_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("replay-package-fog-hotel", "phase20e/replay-package.json", AiSandboxArtifactDiscoveryCandidateKind.REPLAY_PACKAGE, "source-root-phase20e", "replay_export_package", "run-fog-hotel-handoff"),
        _candidate("export-package-fog-hotel", "phase20e/export-package.json", AiSandboxArtifactDiscoveryCandidateKind.EXPORT_PACKAGE, "source-root-phase20e", "replay_export_package", "run-fog-hotel-handoff"),
    )


def build_visual_smoke_discovery_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        _candidate("visual-smoke-json", "phase21p/no-db-electron-static-html-smoke.json", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_JSON, "source-root-local-model-baseline", "visual_smoke_report", "run-fog-hotel-handoff"),
        _candidate("visual-smoke-png", "phase21p/no-db-electron-static-html-1280x720.png", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_PNG, "source-root-local-model-baseline", "visual_smoke_report", "run-fog-hotel-handoff", safety_status=AiSandboxArtifactDiscoverySafetyStatus.WARNING),
        _candidate("visual-smoke-md", "phase21p/no-db-electron-static-html-smoke.md", AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_MD, "source-root-local-model-baseline", "visual_smoke_report", "run-fog-hotel-handoff"),
    )


def build_sample_discovery_request() -> AiSandboxArtifactDiscoveryRequest:
    return AiSandboxArtifactDiscoveryRequest.build(
        request_id="artifact-discovery-request-static-fixtures",
        source_roots=_source_roots(),
        allowed_candidate_kinds=_ALL_CANDIDATE_KINDS,
        include_skipped=True,
        include_visual_smoke=True,
        metadata={"fixture": "phase22b_static", "storage": "fingerprint_only"},
        no_filesystem_scan_ack=True,
        no_db_read_ack=True,
        no_provider_ack=True,
        artifact_only_ack=True,
    )


def build_sample_manifest_candidates(
    candidates: Sequence[AiSandboxArtifactPathCandidate],
) -> tuple[AiSandboxArtifactManifestCandidate, ...]:
    grouped: dict[tuple[str, str], list[AiSandboxArtifactPathCandidate]] = {}
    for candidate in candidates:
        source_group = str((candidate.metadata or {}).get("source_group", "unknown"))
        run_id = str((candidate.metadata or {}).get("run_id", "run-static-fixture"))
        grouped.setdefault((source_group, run_id), []).append(candidate)
    return tuple(
        _manifest_candidate(source_group, run_id, group_candidates)
        for (source_group, run_id), group_candidates in sorted(grouped.items())
    )


def build_sample_discovery_result() -> AiSandboxArtifactDiscoveryResult:
    request = build_sample_discovery_request()
    candidates = _all_candidates()
    manifest_candidates = build_sample_manifest_candidates(candidates)
    summary = _POLICY.build_discovery_summary(request, candidates, manifest_candidates)
    validation = AiSandboxArtifactDiscoveryValidationResult(
        is_valid=True,
        violations=(),
        sanitized_metadata={"storage": "fingerprint_only"},
    )
    result = AiSandboxArtifactDiscoveryResult.build(
        result_id="artifact-discovery-result-static-fixtures",
        request_id=request.request_id,
        candidates=candidates,
        manifest_candidates=manifest_candidates,
        summary=summary,
        validation=validation,
        result_fingerprint="",
        safe_metadata={"fixture": "phase22b_static", "storage": "fingerprint_only"},
    )
    return AiSandboxArtifactDiscoveryResult.build(
        result_id=result.result_id,
        request_id=result.request_id,
        candidates=result.candidates,
        manifest_candidates=result.manifest_candidates,
        summary=result.summary,
        validation=result.validation,
        result_fingerprint=_POLICY.compute_result_fingerprint(result),
        safe_metadata=result.safe_metadata,
    )


def _source_roots() -> tuple[AiSandboxArtifactDiscoverySourceRoot, ...]:
    return (
        build_local_model_baseline_source_root(),
        build_phase_output_source_root("phase20e"),
        build_manual_smoke_source_root(),
        build_static_fixture_source_root(),
        build_skip_report_source_root(),
    )


def _all_candidates() -> tuple[AiSandboxArtifactPathCandidate, ...]:
    return (
        *build_fake_full_auto_discovery_candidates(),
        *build_provider_backed_mocked_discovery_candidates(),
        *build_provider_real_mode_fake_server_discovery_candidates(),
        *build_manual_provider_smoke_skipped_discovery_candidates(),
        *build_review_handoff_discovery_candidates(),
        *build_replay_export_discovery_candidates(),
        *build_visual_smoke_discovery_candidates(),
    )


def _source_root(
    *,
    source_root_id: str,
    source_kind: AiSandboxArtifactDiscoverySourceKind,
    root_label: str,
    root_fingerprint: str,
    prefixes: Sequence[str],
) -> AiSandboxArtifactDiscoverySourceRoot:
    return AiSandboxArtifactDiscoverySourceRoot.build(
        source_root_id=source_root_id,
        source_kind=source_kind,
        root_label=root_label,
        root_fingerprint=root_fingerprint,
        allowed_relative_prefixes=prefixes,
        metadata={"fixture": "phase22b_static", "storage": "fingerprint_only"},
        no_runtime_read=True,
    )


def _candidate(
    slug: str,
    relative_path_label: str,
    candidate_kind: AiSandboxArtifactDiscoveryCandidateKind,
    source_root_id: str,
    source_group: str,
    run_id: str,
    *,
    safety_status: AiSandboxArtifactDiscoverySafetyStatus = (
        AiSandboxArtifactDiscoverySafetyStatus.SAFE
    ),
) -> AiSandboxArtifactPathCandidate:
    return AiSandboxArtifactPathCandidate.build(
        candidate_id=f"candidate-{slug}",
        source_root_id=source_root_id,
        relative_path_label=relative_path_label,
        candidate_kind=candidate_kind,
        path_fingerprint=f"fp-path-{slug}",
        content_fingerprint=f"fp-content-{slug}",
        byte_size=2048,
        created_at_label="phase22b-static-fixture",
        phase_label=relative_path_label.split("/", maxsplit=1)[0],
        metadata={
            "fixture": "phase22b_static",
            "storage": "fingerprint_only",
            "source_group": source_group,
            "run_id": run_id,
            "safety_status": safety_status.value,
        },
        not_authoritative=True,
        canonical_state_mutated=False,
        db_written=False,
        review_enqueued=False,
        table_loop_used=False,
        behavior_memory_updated=False,
    )


def _manifest_candidate(
    source_group: str,
    run_id: str,
    candidates: Sequence[AiSandboxArtifactPathCandidate],
) -> AiSandboxArtifactManifestCandidate:
    candidate_ids = tuple(candidate.candidate_id for candidate in candidates)
    inferred_kinds = tuple(
        kind
        for kind in _ALL_CANDIDATE_KINDS
        if any(candidate.candidate_kind == kind for candidate in candidates)
    )
    safety_status = (
        AiSandboxArtifactDiscoverySafetyStatus.SKIPPED
        if any(
            candidate.candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT
            for candidate in candidates
        )
        else AiSandboxArtifactDiscoverySafetyStatus.WARNING
        if any(
            str((candidate.metadata or {}).get("safety_status", ""))
            == AiSandboxArtifactDiscoverySafetyStatus.WARNING.value
            for candidate in candidates
        )
        else AiSandboxArtifactDiscoverySafetyStatus.SAFE
    )
    fingerprint_payload = {
        "source_group": source_group,
        "run_id": run_id,
        "candidate_ids": candidate_ids,
        "inferred_kinds": [kind.value for kind in inferred_kinds],
    }
    return AiSandboxArtifactManifestCandidate.build(
        manifest_candidate_id=f"manifest-candidate-{_safe_slug(source_group)}-{_safe_slug(run_id)}",
        run_id=run_id,
        source_mode=source_group,
        candidate_ids=candidate_ids,
        inferred_artifact_kinds=inferred_kinds,
        safety_status=safety_status,
        forbidden_marker_count=0,
        misleading_wording_count=0,
        manifest_fingerprint=stable_fingerprint(fingerprint_payload),
        metadata={"fixture": "phase22b_static", "storage": "fingerprint_only"},
        discovery_only=True,
        not_source_of_truth=True,
    )


def _safe_slug(value: str) -> str:
    return (
        value.strip()
        .replace(" ", "-")
        .replace("_", "-")
        .replace("/", "-")
        .casefold()
    )
