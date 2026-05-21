from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportPackageManifest,
    AiSandboxReplayExportKind,
    AiSandboxReplayPackageRef,
)
from coc_runner.application.ai_sandbox_review_handoff_builder import (
    AiSandboxReviewHandoffBuildRequest,
    AiSandboxReviewHandoffBuilder,
)


JsonObject = dict[str, Any]

_SAMPLE_NAME = "fog-hotel-handoff"
_RUN_ID = "run-fog-hotel-handoff"
_SOURCE_MANIFEST_ID = "manifest-fog-hotel-handoff"
_SOURCE_HISTORY_ENTRY_ID = "history-fog-hotel-handoff"
_SOURCE_REPLAY_PACKAGE_ID = "replay-package-fog-hotel-handoff"
_SOURCE_EXPORT_PACKAGE_ID = "export-package-fog-hotel-handoff"
_MARKDOWN_TITLE = "AI Sandbox Review Handoff Preview"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only AI sandbox review handoff preview. This command writes "
            "review-ready artifact refs only and does not create actions, enqueue "
            "review, write DB state, auto approve, run table automation, or mutate "
            "canonical state."
        )
    )
    parser.add_argument("--sample", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--non-authoritative-ack", action="store_true")
    parser.add_argument("--review-ready-artifact-only", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-draft-action", action="store_true")
    parser.add_argument("--no-reviewed-action", action="store_true")
    parser.add_argument("--no-authoritative-action", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    return parser


def run_ai_sandbox_review_handoff_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    validation_error = _validate_args(args)
    if validation_error is not None:
        _write_json(errors, validation_error)
        return 2

    output_dir = Path(str(args.output_dir))
    files = _artifact_paths(output_dir)
    build_result = AiSandboxReviewHandoffBuilder().build(_build_sample_request())
    payload = _artifact_payload(build_result)
    markdown = _markdown_preview(payload)
    summary = _summary_markdown(payload, files)
    safety_error = _safety_scan(
        (
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            markdown,
            summary,
        )
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    if safety_error is not None:
        files["summary"].write_text(_safe_failure_summary(), encoding="utf-8")
        _write_json(errors, safety_error)
        return 2

    files["json"].write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    files["preview"].write_text(markdown, encoding="utf-8")
    files["summary"].write_text(summary, encoding="utf-8")
    _write_json(
        output,
        {
            "ok": True,
            "run_id": payload["run_id"],
            "package_id": payload["package_id"],
            "artifact_paths": {key: str(path) for key, path in files.items()},
            "candidate_count": payload["candidate_count"],
            "review_ready_artifact_only": True,
            "review_enqueued": False,
            "canonical_state_mutated": False,
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_review_handoff_preview(argv)


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if args.sample != _SAMPLE_NAME:
        return _error("invalid_sample", "Only fog-hotel-handoff is supported.", "sample")
    missing = [
        flag
        for flag, enabled in (
            ("sandbox-only-ack", args.sandbox_only_ack),
            ("non-authoritative-ack", args.non_authoritative_ack),
            ("review-ready-artifact-only", args.review_ready_artifact_only),
            ("no-review-enqueue", args.no_review_enqueue),
            ("no-draft-action", args.no_draft_action),
            ("no-reviewed-action", args.no_reviewed_action),
            ("no-authoritative-action", args.no_authoritative_action),
            ("no-db-write", args.no_db_write),
            ("no-auto-approve", args.no_auto_approve),
            ("no-table-loop", args.no_table_loop),
        )
        if not enabled
    ]
    if missing:
        return _error(
            "missing_required_ack",
            f"Missing required ack flags: {', '.join(missing)}.",
            "ack_flags",
        )
    output_dir = str(args.output_dir)
    if _unsafe_output_dir(output_dir):
        return _error("invalid_output_dir", "Output traversal or production DB path rejected.", "output_dir")
    return None


def _build_sample_request() -> AiSandboxReviewHandoffBuildRequest:
    return AiSandboxReviewHandoffBuildRequest.build(
        run_id=_RUN_ID,
        source_manifest_id=_SOURCE_MANIFEST_ID,
        source_history_entry_id=_SOURCE_HISTORY_ENTRY_ID,
        replay_package_id=_SOURCE_REPLAY_PACKAGE_ID,
        export_package_manifest=_build_sample_export_manifest(),
        artifact_ids=(
            "artifact-fog-hotel-run-json",
            "artifact-fog-hotel-markdown-preview",
            "artifact-fog-hotel-html-report",
            "artifact-fog-hotel-replay-export-package",
        ),
        timeline_event_ids=(
            "timeline-kp-narration-candidate",
            "timeline-pl1-action-candidate",
            "timeline-pl2-action-candidate",
        ),
        consequence_ids=(
            "consequence-clue-exposure-candidate",
            "consequence-next-scene-pressure-candidate",
        ),
        replay_frame_ids=(
            "replay-frame-kp-narration",
            "timeline-index-fog-hotel-handoff",
        ),
        metadata={
            "sample": _SAMPLE_NAME,
            "fingerprint_only": "true",
            "review_ready_artifact_only": "true",
        },
        not_authoritative=True,
        canonical_state_mutated=False,
    )


def _build_sample_export_manifest() -> AiSandboxExportPackageManifest:
    replay_package = AiSandboxReplayPackageRef.build(
        replay_package_id=_SOURCE_REPLAY_PACKAGE_ID,
        run_id=_RUN_ID,
        manifest_id=_SOURCE_MANIFEST_ID,
        history_entry_id=_SOURCE_HISTORY_ENTRY_ID,
        timeline_index_id="timeline-index-fog-hotel-handoff",
        observer_summary_id="observer-summary-fog-hotel-handoff",
        pause_checkpoint_ids=(),
        replay_artifact_id="artifact-fog-hotel-replay-export-package",
        frames=(),
        package_fingerprint="fp-replay-package-fog-hotel-handoff",
        metadata={"source": "review_handoff_preview_sample"},
        not_canonical_session_snapshot=True,
        not_authoritative=True,
        canonical_state_mutated=False,
    )
    return AiSandboxExportPackageManifest.build(
        export_package_id=_SOURCE_EXPORT_PACKAGE_ID,
        run_id=_RUN_ID,
        source_manifest_id=_SOURCE_MANIFEST_ID,
        source_history_entry_id=_SOURCE_HISTORY_ENTRY_ID,
        export_kind=AiSandboxReplayExportKind.HANDOFF_READY_EXPORT,
        replay_package_ref=replay_package,
        export_artifacts=(),
        safety_scan_id="safety-scan-fog-hotel-handoff",
        review_handoff_ready=True,
        review_handoff_package_artifact_id="handoff-artifact-fog-hotel",
        export_fingerprint="fp-export-package-fog-hotel-handoff",
        metadata={"source": "review_handoff_preview_sample"},
        not_authoritative=True,
        not_canonical_session_snapshot=True,
        canonical_state_mutated=False,
        creates_draft_action=False,
        creates_reviewed_action=False,
        creates_authoritative_action=False,
        db_written=False,
        table_loop_used=False,
        auto_approved=False,
        review_enqueued=False,
    )


def _artifact_payload(build_result: Any) -> JsonObject:
    package = build_result.handoff_package
    candidates = package.candidate_refs
    timeline_candidates = [candidate for candidate in candidates if candidate.timeline_event_id]
    consequence_candidates = [candidate for candidate in candidates if candidate.consequence_id]
    artifact_candidates = [candidate for candidate in candidates if candidate.artifact_id]
    replay_candidates = [candidate for candidate in candidates if candidate.replay_frame_id]
    return {
        "run_id": package.run_id,
        "package_id": package.package_id,
        "source_manifest_id": package.source_manifest_id,
        "source_replay_package_id": package.replay_package_id,
        "source_export_package_id": package.export_package_id,
        "candidate_count": len(candidates),
        "candidate_ids": [candidate.candidate_id for candidate in candidates],
        "timeline_candidate_count": len(timeline_candidates),
        "consequence_candidate_count": len(consequence_candidates),
        "artifact_ref_count": len(artifact_candidates),
        "replay_ref_count": len(replay_candidates),
        "handoff_fingerprint": package.handoff_fingerprint,
        "ready_for_review": True,
        "review_ready_artifact_only": True,
        "requires_human_review": package.requires_human_review,
        "creates_draft_action": package.creates_draft_action,
        "creates_reviewed_action": package.creates_reviewed_action,
        "creates_authoritative_action": package.creates_authoritative_action,
        "review_enqueued": package.review_enqueued,
        "canonical_state_mutated": package.canonical_state_mutated,
        "db_written": package.db_written,
        "auto_approved": package.auto_approved,
        "table_loop_used": package.table_loop_used,
        "behavior_memory_updated": package.ignored_outputs_affect_behavior_memory,
        "not_authoritative": package.not_authoritative,
        "validation_passed": build_result.validation_result.is_valid,
        "candidates": [candidate.to_payload() for candidate in candidates],
        "artifact_refs": [candidate.artifact_id for candidate in artifact_candidates],
        "timeline_refs": [candidate.timeline_event_id for candidate in timeline_candidates],
        "consequence_refs": [
            candidate.consequence_id for candidate in consequence_candidates
        ],
        "replay_export_refs": [candidate.replay_frame_id for candidate in replay_candidates],
    }


def _markdown_preview(payload: Mapping[str, Any]) -> str:
    candidate_lines = "\n".join(
        f"- {candidate_id}" for candidate_id in payload["candidate_ids"]
    )
    artifact_lines = "\n".join(f"- {artifact_id}" for artifact_id in payload["artifact_refs"])
    replay_lines = "\n".join(
        f"- {replay_id}" for replay_id in payload["replay_export_refs"]
    )
    return "\n".join(
        (
            f"# {_MARKDOWN_TITLE}",
            "",
            "review-ready artifact only",
            "not a DraftAction",
            "not a ReviewedAction",
            "not authoritative",
            "no review enqueue",
            "no DB write",
            "no auto approve",
            "no table-loop",
            "canonical_state_mutated=false",
            "requires human review",
            "",
            "## candidate summary",
            f"- candidate_count: {payload['candidate_count']}",
            f"- timeline_candidate_count: {payload['timeline_candidate_count']}",
            f"- consequence_candidate_count: {payload['consequence_candidate_count']}",
            candidate_lines,
            "",
            "## artifact refs",
            artifact_lines,
            "",
            "## replay/export refs",
            f"- source_replay_package_id: {payload['source_replay_package_id']}",
            f"- source_export_package_id: {payload['source_export_package_id']}",
            replay_lines,
            "",
            "## fingerprint summary",
            f"- handoff_fingerprint: {payload['handoff_fingerprint']}",
        )
    )


def _summary_markdown(payload: Mapping[str, Any], files: Mapping[str, Path]) -> str:
    return "\n".join(
        (
            "# Review handoff preview run summary",
            "",
            "command boundary: dev-only preview artifact; no review enqueue, no DB, no canonical mutation",
            "safety scan result: passed",
            "review enqueue: no",
            "DB write: no",
            "canonical mutation: no",
            "",
            "## artifact paths",
            f"- json: {files['json'].name}",
            f"- preview: {files['preview'].name}",
            f"- summary: {files['summary'].name}",
            "",
            "## package",
            f"- run_id: {payload['run_id']}",
            f"- package_id: {payload['package_id']}",
            f"- handoff_fingerprint: {payload['handoff_fingerprint']}",
        )
    )


def _artifact_paths(output_dir: Path) -> dict[str, Path]:
    return {
        "json": output_dir / "review-handoff-package.json",
        "preview": output_dir / "review-handoff-preview.md",
        "summary": output_dir / "review-handoff-run-summary.md",
    }


def _safety_scan(texts: Sequence[str]) -> JsonObject | None:
    normalized = _normalized_for_safety_scan("\n".join(texts)).casefold()
    for marker in _FORBIDDEN_MARKERS:
        if marker.casefold() in normalized:
            return _error(
                "unsafe_artifact_text",
                "Unsafe artifact text rejected.",
                "artifacts",
            )
    return None


def _normalized_for_safety_scan(text: str) -> str:
    replacements = {
        "not a DraftAction": "negative-draft-action",
        "not a ReviewedAction": "negative-reviewed-action",
        "not authoritative": "negative-authoritative",
        "no review enqueue": "negative-review-enqueue",
        "no table-loop": "negative-table-loop",
        "canonical_state_mutated=false": "canonical-state-not-mutated",
        '"creates_draft_action": false': '"creates-draft-action": false',
        '"creates_reviewed_action": false': '"creates-reviewed-action": false',
        '"creates_authoritative_action": false': '"creates-authoritative-action": false',
        '"review_enqueued": false': '"review-enqueued": false',
        '"table_loop_used": false': '"table-loop-used": false',
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
    return normalized


_FORBIDDEN_MARKERS = (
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
    "DraftAction",
    "ReviewedAction",
    "authoritative action",
)


def _unsafe_output_dir(path: str) -> bool:
    normalized = path.replace("\\", "/")
    return "data/coc_runner.db" in normalized.casefold() or ".." in Path(path).parts


def _safe_failure_summary() -> str:
    return "\n".join(
        (
            "# Review handoff preview failed closed",
            "",
            "reason: unsafe_artifact_text",
            "review enqueue: no",
            "DB write: no",
            "canonical mutation: no",
        )
    )


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _error(code: str, message: str, field: str | None = None) -> JsonObject:
    return {"ok": False, "error": {"code": code, "message": message, "field": field}}


if __name__ == "__main__":
    raise SystemExit(main())
