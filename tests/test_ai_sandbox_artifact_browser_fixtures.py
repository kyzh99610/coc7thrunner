from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserFilter,
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserSourceMode,
    AiSandboxArtifactSafetyStatus,
)
from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_fake_full_auto_browser_items,
    build_manual_provider_smoke_skipped_browser_items,
    build_provider_backed_mocked_browser_items,
    build_provider_real_mode_fake_server_browser_items,
    build_replay_export_browser_items,
    build_review_handoff_preview_browser_items,
    build_sample_artifact_browser_view_model,
    build_visual_smoke_browser_items,
)


POLICY = AiSandboxArtifactBrowserPolicy()


def test_fake_full_auto_fixtures_validate() -> None:
    _assert_items_validate(build_fake_full_auto_browser_items())


def test_provider_backed_mocked_fixtures_validate() -> None:
    _assert_items_validate(build_provider_backed_mocked_browser_items())


def test_provider_real_mode_fake_server_fixtures_validate() -> None:
    _assert_items_validate(build_provider_real_mode_fake_server_browser_items())


def test_manual_provider_smoke_skipped_fixtures_validate() -> None:
    _assert_items_validate(build_manual_provider_smoke_skipped_browser_items())


def test_review_handoff_preview_fixtures_validate() -> None:
    _assert_items_validate(build_review_handoff_preview_browser_items())


def test_replay_export_fixtures_validate() -> None:
    _assert_items_validate(build_replay_export_browser_items())


def test_visual_smoke_fixtures_validate() -> None:
    _assert_items_validate(build_visual_smoke_browser_items())


def test_sample_view_model_validates() -> None:
    view = build_sample_artifact_browser_view_model()

    assert POLICY.validate_view_model(view).is_valid


def test_sample_view_model_includes_all_source_modes() -> None:
    view = build_sample_artifact_browser_view_model()

    assert {item.source_mode for item in view.items} == set(AiSandboxArtifactBrowserSourceMode)


def test_sample_view_model_includes_all_required_artifact_kinds() -> None:
    view = build_sample_artifact_browser_view_model()

    assert {item.artifact_kind for item in view.items} == set(AiSandboxArtifactBrowserKind)


def test_groups_include_fake_full_auto_group() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO)


def test_groups_include_provider_real_mode_fake_server_group() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER)


def test_groups_include_review_handoff_preview_group() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW)


def test_groups_include_manual_provider_smoke_skipped_group() -> None:
    _assert_group_present(AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED)


def test_boundary_copy_includes_artifacts_only() -> None:
    assert "Artifacts only" in build_sample_artifact_browser_view_model().boundary_copy


def test_boundary_copy_includes_not_authoritative() -> None:
    assert "Not authoritative" in build_sample_artifact_browser_view_model().boundary_copy


def test_boundary_copy_includes_no_canonical_mutation() -> None:
    assert "No canonical mutation" in build_sample_artifact_browser_view_model().boundary_copy


def test_boundary_copy_includes_no_review_enqueue() -> None:
    assert "No review enqueue" in build_sample_artifact_browser_view_model().boundary_copy


def test_every_item_is_not_authoritative_true() -> None:
    assert all(item.not_authoritative for item in _items())


def test_every_item_canonical_state_mutated_false() -> None:
    assert not any(item.canonical_state_mutated for item in _items())


def test_every_item_db_written_false() -> None:
    assert not any(item.db_written for item in _items())


def test_every_item_review_enqueued_false() -> None:
    assert not any(item.review_enqueued for item in _items())


def test_every_item_table_loop_used_false() -> None:
    assert not any(item.table_loop_used for item in _items())


def test_every_item_behavior_memory_updated_false() -> None:
    assert not any(item.behavior_memory_updated for item in _items())


def test_no_item_path_contains_data_coc_runner_db() -> None:
    assert not any("data/coc_runner.db" in item.path_label.replace("\\", "/") for item in _items())


def test_no_item_metadata_contains_raw_context() -> None:
    _assert_metadata_excludes("raw_context")


def test_no_item_metadata_contains_raw_provider_envelope() -> None:
    _assert_metadata_excludes("raw_provider_envelope")


def test_no_item_metadata_contains_raw_model_output() -> None:
    _assert_metadata_excludes("raw_model_output")


def test_no_item_metadata_contains_session_json() -> None:
    _assert_metadata_excludes("session_json")


def test_no_item_metadata_contains_private_notes() -> None:
    _assert_metadata_excludes("private_notes")


def test_no_item_metadata_contains_secret_state_refs() -> None:
    _assert_metadata_excludes("secret_state_refs")


def test_no_item_metadata_contains_ai_player_secret_marker() -> None:
    _assert_metadata_excludes("AI_PLAYER_SECRET_MARKER")


def test_no_item_metadata_contains_authoritative_apply() -> None:
    _assert_metadata_excludes("authoritative_apply")


def test_no_item_metadata_contains_enqueue_review() -> None:
    _assert_metadata_excludes("enqueue_review")


def test_no_item_metadata_contains_approve_action() -> None:
    _assert_metadata_excludes("approve_action")


def test_no_item_metadata_contains_table_loop() -> None:
    _assert_metadata_excludes("table_loop")


def test_no_item_metadata_contains_production_ai_enabled() -> None:
    _assert_metadata_excludes("production_ai_enabled")


def test_no_item_metadata_contains_autonomous_canonical() -> None:
    _assert_metadata_excludes("autonomous_canonical")


def test_no_item_metadata_contains_canonical_progression() -> None:
    _assert_metadata_excludes("canonical_progression")


def test_view_fingerprint_deterministic() -> None:
    first = build_sample_artifact_browser_view_model()
    second = build_sample_artifact_browser_view_model()

    assert first.view_fingerprint == second.view_fingerprint
    assert POLICY.compute_view_fingerprint(first) == first.view_fingerprint


def test_changing_one_item_changes_view_fingerprint() -> None:
    view = build_sample_artifact_browser_view_model()
    changed_items = (replace(view.items[0], content_fingerprint="fp-changed"), *view.items[1:])
    changed_view = replace(view, items=changed_items, view_fingerprint="")

    assert POLICY.compute_view_fingerprint(view) != POLICY.compute_view_fingerprint(changed_view)


def test_filter_by_source_mode_works_on_fixtures() -> None:
    view = build_sample_artifact_browser_view_model()
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        source_modes=(AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW,)
    )

    filtered = POLICY.filter_items(view.items, filter_spec)

    assert filtered
    assert {item.source_mode for item in filtered} == {
        AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW
    }


def test_filter_by_artifact_kind_works_on_fixtures() -> None:
    view = build_sample_artifact_browser_view_model()
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        artifact_kinds=(AiSandboxArtifactBrowserKind.HTML_REPORT,)
    )

    filtered = POLICY.filter_items(view.items, filter_spec)

    assert filtered
    assert {item.artifact_kind for item in filtered} == {AiSandboxArtifactBrowserKind.HTML_REPORT}


def test_filter_by_safety_status_works_on_fixtures() -> None:
    view = build_sample_artifact_browser_view_model()
    filter_spec = AiSandboxArtifactBrowserFilter.build(
        safety_statuses=(AiSandboxArtifactSafetyStatus.SKIPPED,)
    )

    filtered = POLICY.filter_items(view.items, filter_spec)

    assert filtered
    assert {item.safety_status for item in filtered} == {AiSandboxArtifactSafetyStatus.SKIPPED}


def test_dependency_boundary_has_no_runtime_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_artifact_browser_fixtures.py"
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


def _items() -> tuple:
    return build_sample_artifact_browser_view_model().items


def _assert_items_validate(items: tuple) -> None:
    assert items
    for item in items:
        assert POLICY.validate_item(item).is_valid


def _assert_group_present(source_mode: AiSandboxArtifactBrowserSourceMode) -> None:
    view = build_sample_artifact_browser_view_model()

    assert source_mode in {group.source_mode for group in view.groups}


def _assert_metadata_excludes(marker: str) -> None:
    marker_lower = marker.casefold()
    for item in _items():
        metadata_text = " ".join(f"{key} {value}" for key, value in (item.metadata or {}).items())
        assert marker_lower not in metadata_text.casefold()
