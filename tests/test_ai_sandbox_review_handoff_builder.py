from __future__ import annotations

import re
from pathlib import Path

from coc_runner.application.ai_sandbox_replay_export_builder import (
    AiSandboxReplayExportBuilder,
    AiSandboxReplayExportBuildRequest,
    AiSandboxReplayExportSourceEventRef,
    AiSandboxReplayExportSourceState,
)
from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportPackageManifest,
)
from coc_runner.application.ai_sandbox_review_handoff_builder import (
    AiSandboxReviewHandoffBuilder,
    AiSandboxReviewHandoffBuildRequest,
)
from coc_runner.application.ai_sandbox_review_handoff_contract import (
    AiSandboxReviewHandoffViolationCode,
)


BUILDER = AiSandboxReviewHandoffBuilder()


def test_builder_result_from_replay_export_package_validates() -> None:
    result = BUILDER.build(_request(export_package_manifest=_export_manifest()))

    assert result.validation_result.is_valid
    assert result.handoff_package.export_package_id == "export-package-run-1"
    assert result.handoff_package.replay_package_id == "replay-package-run-1"
    assert result.handoff_package.requires_human_review
    assert not result.handoff_package.creates_draft_action
    assert not result.handoff_package.review_enqueued


def test_builder_candidates_reference_artifact_timeline_consequence_and_replay_ids() -> None:
    result = BUILDER.build(
        _request(
            artifact_ids=("artifact-run-json",),
            timeline_event_ids=("event-1",),
            consequence_ids=("consequence-1",),
            replay_frame_ids=("frame-1",),
        )
    )

    assert result.validation_result.is_valid
    candidates = result.handoff_package.candidate_refs
    assert candidates[0].artifact_id == "artifact-run-json"
    assert candidates[1].timeline_event_id == "event-1"
    assert candidates[2].consequence_id == "consequence-1"
    assert candidates[3].replay_frame_id == "frame-1"


def test_builder_keeps_handoff_package_evidence_only() -> None:
    result = BUILDER.build(_request())

    assert result.validation_result.is_valid
    assert result.handoff_package.not_authoritative
    assert not result.handoff_package.canonical_state_mutated
    assert not result.handoff_package.creates_reviewed_action
    assert not result.handoff_package.creates_authoritative_action
    assert not result.handoff_package.db_written
    assert not result.handoff_package.table_loop_used
    assert not result.handoff_package.auto_approved
    assert not result.handoff_package.ignored_outputs_affect_behavior_memory


def test_builder_fingerprint_deterministic() -> None:
    first = BUILDER.build(_request())
    second = BUILDER.build(_request())

    assert first.build_fingerprint == second.build_fingerprint
    assert first.handoff_package.handoff_fingerprint == (
        second.handoff_package.handoff_fingerprint
    )


def test_changing_candidate_set_changes_handoff_fingerprint() -> None:
    first = BUILDER.build(_request(timeline_event_ids=("event-1",)))
    changed = BUILDER.build(_request(timeline_event_ids=("event-1", "event-2")))

    assert first.build_fingerprint != changed.build_fingerprint
    assert first.handoff_package.handoff_fingerprint != (
        changed.handoff_package.handoff_fingerprint
    )


def test_builder_rejects_empty_candidate_set() -> None:
    result = BUILDER.build(
        _request(
            artifact_ids=(),
            timeline_event_ids=(),
            consequence_ids=(),
            replay_frame_ids=(),
        )
    )

    assert _has_code(result, AiSandboxReviewHandoffViolationCode.MISSING_CANDIDATES)


def test_builder_rejects_forbidden_marker_in_candidate_ref() -> None:
    result = BUILDER.build(_request(artifact_ids=("raw_context",)))

    assert _has_code(result, AiSandboxReviewHandoffViolationCode.RAW_MARKER_REJECTED)


def test_dependency_boundary_builder_does_not_import_runtime_services() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_review_handoff_builder.py"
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


def _request(**overrides: object) -> AiSandboxReviewHandoffBuildRequest:
    values: dict[str, object] = {
        "run_id": "run-1",
        "source_manifest_id": "manifest-1",
        "source_history_entry_id": "history-1",
        "replay_package_id": "replay-package-run-1",
        "export_package_manifest": None,
        "artifact_ids": ("artifact-run-json",),
        "timeline_event_ids": ("event-1",),
        "consequence_ids": ("consequence-1",),
        "replay_frame_ids": ("frame-1",),
        "metadata": {"source": "builder-test"},
        "not_authoritative": True,
        "canonical_state_mutated": False,
    }
    values.update(overrides)
    return AiSandboxReviewHandoffBuildRequest.build(**values)


def _export_manifest() -> AiSandboxExportPackageManifest:
    source_state = AiSandboxReplayExportSourceState.build(
        run_id="run-1",
        state_fingerprint="fp-state",
        timeline_event_refs=(
            AiSandboxReplayExportSourceEventRef.build(
                event_id="event-1",
                round_index=1,
                actor_id="keeper",
                summary_fingerprint="fp-summary",
            ),
        ),
        stop_reason="max_rounds_reached",
    )
    request = AiSandboxReplayExportBuildRequest.build(
        run_id="run-1",
        source_manifest_id="manifest-1",
        source_history_entry_id="history-1",
        source_state=source_state,
    )
    manifest = AiSandboxReplayExportBuilder().build(request).export_package_manifest
    assert manifest is not None
    return manifest


def _has_code(
    result: object,
    code: AiSandboxReviewHandoffViolationCode,
) -> bool:
    validation = result.validation_result
    return any(violation.code == code for violation in validation.violations)
