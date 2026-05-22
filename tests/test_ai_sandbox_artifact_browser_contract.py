from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserFilter,
    AiSandboxArtifactBrowserGroup,
    AiSandboxArtifactBrowserItem,
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserSourceMode,
    AiSandboxArtifactBrowserValidationResult,
    AiSandboxArtifactBrowserViolationCode,
    AiSandboxArtifactBrowserViewModel,
    AiSandboxArtifactSafetyStatus,
)


POLICY = AiSandboxArtifactBrowserPolicy()


def test_valid_browser_item_validates() -> None:
    assert POLICY.validate_item(_item()).is_valid


def test_valid_view_model_validates() -> None:
    view = _view()

    assert POLICY.validate_view_model(view).is_valid


def test_groups_fake_full_auto_item() -> None:
    groups = POLICY.group_items((_item(source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO),))

    assert groups[0].source_mode == AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO
    assert groups[0].badge_copy == "Ready artifact source"


def test_groups_review_handoff_item() -> None:
    item = _item(
        item_id="handoff-item",
        source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
        related_handoff_package_id="handoff-package-1",
    )

    groups = POLICY.group_items((item,))

    assert groups[0].source_mode == AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW
    assert groups[0].badge_copy == "Review-ready evidence only"


def test_filter_by_source_mode() -> None:
    items = (
        _item(item_id="fake", source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO),
        _item(
            item_id="handoff",
            source_mode=AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,
        ),
    )
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        source_modes=(AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,)
    )

    filtered = POLICY.filter_items(items, filter_spec)

    assert [item.item_id for item in filtered] == ["handoff"]


def test_filter_by_artifact_kind() -> None:
    items = (
        _item(item_id="json", artifact_kind=AiSandboxArtifactBrowserKind.RUN_JSON),
        _item(item_id="html", artifact_kind=AiSandboxArtifactBrowserKind.HTML_REPORT),
    )
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        artifact_kinds=(AiSandboxArtifactBrowserKind.HTML_REPORT,)
    )

    filtered = POLICY.filter_items(items, filter_spec)

    assert [item.item_id for item in filtered] == ["html"]


def test_filter_by_safety_status() -> None:
    items = (
        _item(item_id="safe", safety_status=AiSandboxArtifactSafetyStatus.SAFE),
        _item(item_id="warning", safety_status=AiSandboxArtifactSafetyStatus.WARNING),
    )
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        safety_statuses=(AiSandboxArtifactSafetyStatus.WARNING,)
    )

    filtered = POLICY.filter_items(items, filter_spec)

    assert [item.item_id for item in filtered] == ["warning"]


def test_rejects_missing_item_id() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), item_id="")),
        AiSandboxArtifactBrowserViolationCode.MISSING_ITEM_ID,
    )


def test_rejects_missing_artifact_id() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), artifact_id="")),
        AiSandboxArtifactBrowserViolationCode.MISSING_ARTIFACT_ID,
    )


def test_rejects_missing_display_name() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), display_name="")),
        AiSandboxArtifactBrowserViolationCode.MISSING_DISPLAY_NAME,
    )


def test_rejects_missing_artifact_kind() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), artifact_kind=None)),
        AiSandboxArtifactBrowserViolationCode.MISSING_ARTIFACT_KIND,
    )


def test_rejects_missing_source_mode() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), source_mode=None)),
        AiSandboxArtifactBrowserViolationCode.MISSING_SOURCE_MODE,
    )


def test_rejects_missing_path_fingerprint() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), path_fingerprint="")),
        AiSandboxArtifactBrowserViolationCode.MISSING_PATH_FINGERPRINT,
    )


def test_rejects_negative_forbidden_marker_count() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), forbidden_marker_count=-1)),
        AiSandboxArtifactBrowserViolationCode.INVALID_FORBIDDEN_MARKER_COUNT,
    )


def test_rejects_negative_misleading_wording_count() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), misleading_wording_count=-1)),
        AiSandboxArtifactBrowserViolationCode.INVALID_MISLEADING_WORDING_COUNT,
    )


def test_rejects_not_authoritative_false() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), not_authoritative=False)),
        AiSandboxArtifactBrowserViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_canonical_state_mutated_true() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), canonical_state_mutated=True)),
        AiSandboxArtifactBrowserViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_db_written_true() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), db_written=True)),
        AiSandboxArtifactBrowserViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_review_enqueued_true() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), review_enqueued=True)),
        AiSandboxArtifactBrowserViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_table_loop_used_true() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), table_loop_used=True)),
        AiSandboxArtifactBrowserViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_behavior_memory_updated_true() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), behavior_memory_updated=True)),
        AiSandboxArtifactBrowserViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
    )


def test_rejects_path_traversal() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), path_label="../secrets/run.json")),
        AiSandboxArtifactBrowserViolationCode.INVALID_ARTIFACT_PATH,
    )


def test_rejects_data_coc_runner_db() -> None:
    assert _has_code(
        POLICY.validate_item(replace(_item(), path_label="data/coc_runner.db")),
        AiSandboxArtifactBrowserViolationCode.PRODUCTION_DB_PATH_REJECTED,
    )


@pytest.mark.parametrize(
    ("marker", "code"),
    (
        ("raw_context", AiSandboxArtifactBrowserViolationCode.RAW_MARKER_REJECTED),
        ("raw_provider_envelope", AiSandboxArtifactBrowserViolationCode.RAW_MARKER_REJECTED),
        ("raw_model_output", AiSandboxArtifactBrowserViolationCode.RAW_MARKER_REJECTED),
        ("session_json", AiSandboxArtifactBrowserViolationCode.RAW_MARKER_REJECTED),
        ("private_notes", AiSandboxArtifactBrowserViolationCode.SECRET_MARKER_REJECTED),
        ("secret_state_refs", AiSandboxArtifactBrowserViolationCode.SECRET_MARKER_REJECTED),
        ("AI_PLAYER_SECRET_MARKER", AiSandboxArtifactBrowserViolationCode.SECRET_MARKER_REJECTED),
        (
            "authoritative_apply",
            AiSandboxArtifactBrowserViolationCode.AUTHORITATIVE_MARKER_REJECTED,
        ),
        (
            "enqueue_review",
            AiSandboxArtifactBrowserViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
        ),
        (
            "approve_action",
            AiSandboxArtifactBrowserViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
        ),
        (
            "table_loop",
            AiSandboxArtifactBrowserViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
        ),
        ("production_ai_enabled", AiSandboxArtifactBrowserViolationCode.PRODUCTION_MARKER_REJECTED),
        ("autonomous_canonical", AiSandboxArtifactBrowserViolationCode.PRODUCTION_MARKER_REJECTED),
        ("canonical_progression", AiSandboxArtifactBrowserViolationCode.PRODUCTION_MARKER_REJECTED),
    ),
)
def test_rejects_forbidden_markers(
    marker: str,
    code: AiSandboxArtifactBrowserViolationCode,
) -> None:
    assert _has_code(POLICY.validate_item(_item(metadata={"marker": marker})), code)


def test_rejects_group_unknown_item_id() -> None:
    group = AiSandboxArtifactBrowserGroup.build(
        group_id="group-fake",
        source_mode=AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO,
        label="Fake full-auto sandbox",
        badge_copy="Ready artifact source",
        item_ids=("missing",),
    )
    view = _view(groups=(group,))

    assert _has_code(
        POLICY.validate_view_model(view),
        AiSandboxArtifactBrowserViolationCode.UNKNOWN_GROUP_ITEM_ID,
    )


def test_view_fingerprint_deterministic() -> None:
    view = _view()

    assert POLICY.compute_view_fingerprint(view) == POLICY.compute_view_fingerprint(view)


def test_changing_item_changes_view_fingerprint() -> None:
    first = _view()
    changed_item = replace(_item(), content_fingerprint="fp-changed")
    changed = _view(items=(changed_item,))

    assert POLICY.compute_view_fingerprint(first) != POLICY.compute_view_fingerprint(changed)


def test_dependency_boundary_has_no_runtime_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_browser_contract.py"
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


def _item(
    *,
    item_id: str = "item-run-json",
    artifact_id: str = "artifact-run-json",
    display_name: str = "Run JSON",
    artifact_kind: AiSandboxArtifactBrowserKind = AiSandboxArtifactBrowserKind.RUN_JSON,
    source_mode: AiSandboxArtifactBrowserSourceMode = (
        AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO
    ),
    path_label: str = "build-artifacts/local-model-baseline/phase21b/run.json",
    path_fingerprint: str = "fp-path-run-json",
    safety_status: AiSandboxArtifactSafetyStatus = AiSandboxArtifactSafetyStatus.SAFE,
    related_handoff_package_id: str | None = None,
    metadata: dict[str, str] | None = None,
) -> AiSandboxArtifactBrowserItem:
    return AiSandboxArtifactBrowserItem.build(
        item_id=item_id,
        artifact_id=artifact_id,
        display_name=display_name,
        artifact_kind=artifact_kind,
        source_mode=source_mode,
        run_id="run-1",
        scenario_id="scenario-fog-hotel",
        party_id="party-fog-hotel",
        path_label=path_label,
        path_fingerprint=path_fingerprint,
        content_fingerprint="fp-content-run-json",
        byte_size=256,
        created_at_label="phase21b-fixture",
        safety_status=safety_status,
        forbidden_marker_count=0,
        misleading_wording_count=0,
        not_authoritative=True,
        canonical_state_mutated=False,
        db_written=False,
        review_enqueued=False,
        table_loop_used=False,
        behavior_memory_updated=False,
        source_manifest_id="manifest-1",
        related_report_id="report-1",
        related_replay_package_id="replay-package-1",
        related_handoff_package_id=related_handoff_package_id,
        metadata=metadata or {"storage": "fingerprint_only"},
    )


def _view(
    *,
    items: tuple[AiSandboxArtifactBrowserItem, ...] | None = None,
    groups: tuple[AiSandboxArtifactBrowserGroup, ...] | None = None,
) -> AiSandboxArtifactBrowserViewModel:
    normalized_items = items or (_item(),)
    normalized_groups = groups if groups is not None else POLICY.group_items(normalized_items)
    return AiSandboxArtifactBrowserViewModel.build(
        view_id="artifact-browser-view",
        items=normalized_items,
        groups=normalized_groups,
        filters=AiSandboxArtifactBrowserFilter.build(),
        boundary_copy=(
            "Artifacts only",
            "Not authoritative",
            "No canonical mutation",
            "No review enqueue",
        ),
        view_fingerprint="fp-view",
        metadata={"surface": "internal_shell_artifact_browser"},
    )


def _has_code(
    validation: AiSandboxArtifactBrowserValidationResult,
    code: AiSandboxArtifactBrowserViolationCode,
) -> bool:
    return any(violation.code == code for violation in validation.violations)
