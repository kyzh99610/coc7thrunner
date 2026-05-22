from __future__ import annotations

from collections.abc import Sequence

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserFilter,
    AiSandboxArtifactBrowserItem,
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserSourceMode,
    AiSandboxArtifactBrowserViewModel,
    AiSandboxArtifactSafetyStatus,
)


_POLICY = AiSandboxArtifactBrowserPolicy()
_BASE_PATH = "build-artifacts/static-fixtures/phase21c"
_BOUNDARY_COPY = (
    "Artifacts only",
    "Not authoritative",
    "No canonical mutation",
    "No DB write",
    "No review enqueue",
    "No behavior memory update",
)


def build_fake_full_auto_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="fake-full-auto-run-json",
            display_name="Fake full-auto run JSON",
            artifact_kind=AiSandboxArtifactBrowserKind.RUN_JSON,
            source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO,
            run_id="full-auto-fake-run-001",
            scenario_id="scenario-fog-hotel",
            party_id="party-fog-hotel-3pl",
            related_report_id="report-fake-full-auto",
            related_replay_package_id="replay-package-fake-full-auto",
        ),
        _item(
            slug="fake-full-auto-markdown-preview",
            display_name="Fake full-auto Markdown preview",
            artifact_kind=AiSandboxArtifactBrowserKind.MARKDOWN_PREVIEW,
            source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO,
            run_id="full-auto-fake-run-001",
            scenario_id="scenario-fog-hotel",
            party_id="party-fog-hotel-3pl",
            related_report_id="report-fake-full-auto",
        ),
        _item(
            slug="fake-full-auto-run-summary",
            display_name="Fake full-auto run summary",
            artifact_kind=AiSandboxArtifactBrowserKind.RUN_SUMMARY,
            source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO,
            run_id="full-auto-fake-run-001",
            scenario_id="scenario-fog-hotel",
            party_id="party-fog-hotel-3pl",
            related_report_id="report-fake-full-auto",
        ),
        _item(
            slug="fake-full-auto-html-report",
            display_name="Fake full-auto HTML report",
            artifact_kind=AiSandboxArtifactBrowserKind.HTML_REPORT,
            source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO,
            run_id="full-auto-fake-run-001",
            scenario_id="scenario-fog-hotel",
            party_id="party-fog-hotel-3pl",
            related_report_id="report-fake-full-auto",
        ),
    )


def build_provider_backed_mocked_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="provider-backed-mocked-run-json",
            display_name="Provider-backed mocked run JSON",
            artifact_kind=AiSandboxArtifactBrowserKind.RUN_JSON,
            source_mode=AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED,
            run_id="provider-one-round-mocked-run-001",
            scenario_id="scenario-fog-hotel-provider",
            party_id="party-fog-hotel-provider-2pl",
            related_report_id="report-provider-backed-mocked",
        ),
        _item(
            slug="provider-backed-mocked-html-report",
            display_name="Provider-backed mocked HTML report",
            artifact_kind=AiSandboxArtifactBrowserKind.HTML_REPORT,
            source_mode=AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED,
            run_id="provider-one-round-mocked-run-001",
            scenario_id="scenario-fog-hotel-provider",
            party_id="party-fog-hotel-provider-2pl",
            related_report_id="report-provider-backed-mocked",
        ),
    )


def build_provider_real_mode_fake_server_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="provider-real-mode-fake-server-run-json",
            display_name="Provider real-mode fake-server run JSON",
            artifact_kind=AiSandboxArtifactBrowserKind.RUN_JSON,
            source_mode=AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER,
            run_id="provider-real-mode-fake-server-run-001",
            scenario_id="scenario-fog-hotel-provider",
            party_id="party-fog-hotel-provider-2pl",
            related_report_id="report-provider-real-mode-fake-server",
        ),
        _item(
            slug="provider-real-mode-fake-server-html-report",
            display_name="Provider real-mode fake-server HTML report",
            artifact_kind=AiSandboxArtifactBrowserKind.HTML_REPORT,
            source_mode=AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER,
            run_id="provider-real-mode-fake-server-run-001",
            scenario_id="scenario-fog-hotel-provider",
            party_id="party-fog-hotel-provider-2pl",
            related_report_id="report-provider-real-mode-fake-server",
        ),
    )


def build_manual_provider_smoke_skipped_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="manual-provider-smoke-skipped-report",
            display_name="Manual provider smoke skipped report",
            artifact_kind=AiSandboxArtifactBrowserKind.SKIP_REPORT,
            source_mode=AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED,
            run_id="manual-provider-smoke-skipped",
            scenario_id=None,
            party_id=None,
            safety_status=AiSandboxArtifactSafetyStatus.SKIPPED,
        ),
    )


def build_review_handoff_preview_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="review-handoff-package",
            display_name="Review handoff package preview",
            artifact_kind=AiSandboxArtifactBrowserKind.REVIEW_HANDOFF_PACKAGE,
            source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
            related_replay_package_id="replay-package-fog-hotel-handoff",
            related_handoff_package_id="handoff-package-fog-hotel",
        ),
        _item(
            slug="review-handoff-markdown-preview",
            display_name="Review handoff Markdown preview",
            artifact_kind=AiSandboxArtifactBrowserKind.MARKDOWN_PREVIEW,
            source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
            related_handoff_package_id="handoff-package-fog-hotel",
        ),
        _item(
            slug="review-handoff-run-summary",
            display_name="Review handoff run summary",
            artifact_kind=AiSandboxArtifactBrowserKind.RUN_SUMMARY,
            source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
            related_handoff_package_id="handoff-package-fog-hotel",
        ),
        _item(
            slug="review-handoff-html-report",
            display_name="Review handoff HTML report",
            artifact_kind=AiSandboxArtifactBrowserKind.HTML_REPORT,
            source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
            related_handoff_package_id="handoff-package-fog-hotel",
        ),
    )


def build_replay_export_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="replay-package-fog-hotel",
            display_name="Replay package metadata",
            artifact_kind=AiSandboxArtifactBrowserKind.REPLAY_PACKAGE,
            source_mode=AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE,
            run_id="run-fog-hotel-handoff",
            related_replay_package_id="replay-package-fog-hotel-handoff",
        ),
        _item(
            slug="export-package-fog-hotel",
            display_name="Export package metadata",
            artifact_kind=AiSandboxArtifactBrowserKind.EXPORT_PACKAGE,
            source_mode=AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE,
            run_id="run-fog-hotel-handoff",
            related_replay_package_id="replay-package-fog-hotel-handoff",
            related_handoff_package_id="handoff-package-fog-hotel",
        ),
    )


def build_visual_smoke_browser_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        _item(
            slug="visual-smoke-json",
            display_name="Visual smoke JSON",
            artifact_kind=AiSandboxArtifactBrowserKind.VISUAL_SMOKE_JSON,
            source_mode=AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
        ),
        _item(
            slug="visual-smoke-png",
            display_name="Visual smoke PNG",
            artifact_kind=AiSandboxArtifactBrowserKind.VISUAL_SMOKE_PNG,
            source_mode=AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
            safety_status=AiSandboxArtifactSafetyStatus.WARNING,
            misleading_wording_count=0,
        ),
        _item(
            slug="visual-smoke-md",
            display_name="Visual smoke Markdown",
            artifact_kind=AiSandboxArtifactBrowserKind.VISUAL_SMOKE_MD,
            source_mode=AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT,
            run_id="run-fog-hotel-handoff",
            related_report_id="report-review-handoff",
        ),
    )


def build_sample_artifact_browser_view_model() -> AiSandboxArtifactBrowserViewModel:
    items = _all_items()
    groups = _POLICY.group_items(items)
    view = AiSandboxArtifactBrowserViewModel.build(
        view_id="artifact-browser-static-fixtures",
        items=items,
        groups=groups,
        filters=AiSandboxArtifactBrowserFilter.build(),
        boundary_copy=_BOUNDARY_COPY,
        view_fingerprint="",
        metadata={
            "fixture": "phase21c_static",
            "storage": "fingerprint_only",
        },
    )
    return AiSandboxArtifactBrowserViewModel.build(
        view_id=view.view_id,
        items=view.items,
        groups=view.groups,
        filters=view.filters,
        boundary_copy=view.boundary_copy,
        view_fingerprint=_POLICY.compute_view_fingerprint(view),
        metadata=view.metadata,
    )


def _all_items() -> tuple[AiSandboxArtifactBrowserItem, ...]:
    return (
        *build_fake_full_auto_browser_items(),
        *build_provider_backed_mocked_browser_items(),
        *build_provider_real_mode_fake_server_browser_items(),
        *build_manual_provider_smoke_skipped_browser_items(),
        *build_review_handoff_preview_browser_items(),
        *build_replay_export_browser_items(),
        *build_visual_smoke_browser_items(),
    )


def _item(
    *,
    slug: str,
    display_name: str,
    artifact_kind: AiSandboxArtifactBrowserKind,
    source_mode: AiSandboxArtifactBrowserSourceMode,
    run_id: str | None,
    scenario_id: str | None = "scenario-fog-hotel",
    party_id: str | None = "party-fog-hotel",
    safety_status: AiSandboxArtifactSafetyStatus = AiSandboxArtifactSafetyStatus.SAFE,
    forbidden_marker_count: int = 0,
    misleading_wording_count: int = 0,
    related_report_id: str | None = None,
    related_replay_package_id: str | None = None,
    related_handoff_package_id: str | None = None,
) -> AiSandboxArtifactBrowserItem:
    return AiSandboxArtifactBrowserItem.build(
        item_id=f"browser-item-{slug}",
        artifact_id=f"artifact-{slug}",
        display_name=display_name,
        artifact_kind=artifact_kind,
        source_mode=source_mode,
        run_id=run_id,
        scenario_id=scenario_id,
        party_id=party_id,
        path_label=f"{_BASE_PATH}/{source_mode.value}/{slug}.{_extension_for(artifact_kind)}",
        path_fingerprint=f"fp-path-{slug}",
        content_fingerprint=f"fp-content-{slug}",
        byte_size=1024,
        created_at_label="phase21c-static-fixture",
        safety_status=safety_status,
        forbidden_marker_count=forbidden_marker_count,
        misleading_wording_count=misleading_wording_count,
        not_authoritative=True,
        canonical_state_mutated=False,
        db_written=False,
        review_enqueued=False,
        table_loop_used=False,
        behavior_memory_updated=False,
        source_manifest_id=f"manifest-{run_id}" if run_id else None,
        related_report_id=related_report_id,
        related_replay_package_id=related_replay_package_id,
        related_handoff_package_id=related_handoff_package_id,
        metadata={
            "fixture": "phase21c_static",
            "storage": "fingerprint_only",
            "source_mode": source_mode.value,
            "artifact_kind": artifact_kind.value,
        },
    )


def _extension_for(kind: AiSandboxArtifactBrowserKind) -> str:
    mapping: dict[AiSandboxArtifactBrowserKind, str] = {
        AiSandboxArtifactBrowserKind.RUN_JSON: "json",
        AiSandboxArtifactBrowserKind.MARKDOWN_PREVIEW: "md",
        AiSandboxArtifactBrowserKind.RUN_SUMMARY: "md",
        AiSandboxArtifactBrowserKind.HTML_REPORT: "html",
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_JSON: "json",
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_PNG: "png",
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_MD: "md",
        AiSandboxArtifactBrowserKind.REPLAY_PACKAGE: "json",
        AiSandboxArtifactBrowserKind.EXPORT_PACKAGE: "json",
        AiSandboxArtifactBrowserKind.REVIEW_HANDOFF_PACKAGE: "json",
        AiSandboxArtifactBrowserKind.SKIP_REPORT: "md",
    }
    return mapping[kind]
