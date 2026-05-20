from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import Any


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


class AiSandboxRunArtifactKind(StrEnum):
    RUN_JSON = "run_json"
    MARKDOWN_PREVIEW = "markdown_preview"
    RUN_SUMMARY = "run_summary"
    HTML_REPORT = "html_report"
    VISUAL_SMOKE_JSON = "visual_smoke_json"
    VISUAL_SMOKE_PNG = "visual_smoke_png"
    VISUAL_SMOKE_MD = "visual_smoke_md"
    REPLAY_EXPORT = "replay_export"
    HANDOFF_PACKAGE = "handoff_package"
    SKIP_REPORT = "skip_report"


class AiSandboxRunSourceMode(StrEnum):
    FAKE_FULL_AUTO = "fake_full_auto"
    PROVIDER_BACKED_ONE_ROUND_MOCKED = "provider_backed_one_round_mocked"
    PROVIDER_REAL_MODE_FAKE_SERVER = "provider_real_mode_fake_server"
    MANUAL_PROVIDER_SMOKE = "manual_provider_smoke"
    MANUAL_PROVIDER_SMOKE_SKIPPED = "manual_provider_smoke_skipped"


class AiSandboxArtifactValidationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxArtifactManifestViolationCode(StrEnum):
    MISSING_MANIFEST_ID = "missing_manifest_id"
    MISSING_RUN_ID = "missing_run_id"
    MISSING_SOURCE_MODE = "missing_source_mode"
    MISSING_SCENARIO_ID = "missing_scenario_id"
    MISSING_PARTY_ID = "missing_party_id"
    MISSING_ARTIFACT_REFS = "missing_artifact_refs"
    DUPLICATE_ARTIFACT_ID = "duplicate_artifact_id"
    INVALID_ARTIFACT_PATH = "invalid_artifact_path"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    MISSING_ARTIFACT_KIND = "missing_artifact_kind"
    MISSING_PATH_FINGERPRINT = "missing_path_fingerprint"
    UNKNOWN_REPORT_ARTIFACT_ID = "unknown_report_artifact_id"
    UNKNOWN_VISUAL_SMOKE_ARTIFACT_ID = "unknown_visual_smoke_artifact_id"
    MISSING_SAFETY_SCAN_SUMMARY = "missing_safety_scan_summary"
    UNSAFE_SCAN_REJECTED = "unsafe_scan_rejected"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    DRAFT_ACTION_CREATION_REJECTED = "draft_action_creation_rejected"
    REVIEWED_ACTION_CREATION_REJECTED = "reviewed_action_creation_rejected"
    AUTHORITATIVE_ACTION_CREATION_REJECTED = "authoritative_action_creation_rejected"
    CANONICAL_REPLAY_REJECTED = "canonical_replay_rejected"
    HISTORY_RUN_ID_MISMATCH = "history_run_id_mismatch"
    HISTORY_NOT_AUTHORITATIVE_REQUIRED = "history_not_authoritative_required"
    MANIFEST_NOT_AUTHORITATIVE_REQUIRED = "manifest_not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    PROCESS_MANAGER_REJECTED = "process_manager_rejected"
    RETRY_REJECTED = "retry_rejected"
    AUTO_APPROVE_REJECTED = "auto_approve_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"
    DUPLICATE_HISTORY_ENTRY_ID = "duplicate_history_entry_id"
    CANONICAL_TIMELINE_REJECTED = "canonical_timeline_rejected"
    MISSING_HISTORY_INDEX_ID = "missing_history_index_id"


@dataclass(frozen=True)
class AiSandboxRunArtifactRef:
    artifact_id: str
    kind: AiSandboxRunArtifactKind | None
    path: str
    path_fingerprint: str
    content_fingerprint: str | None = None
    byte_size: int | None = None
    required_for_replay: bool = False
    safe_to_share: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        artifact_id: str,
        kind: AiSandboxRunArtifactKind | str | None,
        path: str,
        path_fingerprint: str,
        content_fingerprint: str | None = None,
        byte_size: int | None = None,
        required_for_replay: bool = False,
        safe_to_share: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxRunArtifactRef":
        return cls(
            artifact_id=_normalize_required_text(artifact_id),
            kind=_coerce_artifact_kind(kind),
            path=_normalize_required_text(path, _MAX_METADATA_VALUE_LENGTH),
            path_fingerprint=_normalize_required_text(path_fingerprint),
            content_fingerprint=_normalize_optional_text(content_fingerprint),
            byte_size=int(byte_size) if byte_size is not None else None,
            required_for_replay=bool(required_for_replay),
            safe_to_share=bool(safe_to_share),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind.value if self.kind else None,
            "path": self.path,
            "path_fingerprint": self.path_fingerprint,
            "content_fingerprint": self.content_fingerprint,
            "byte_size": self.byte_size,
            "required_for_replay": self.required_for_replay,
            "safe_to_share": self.safe_to_share,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxReportArtifactRef:
    report_id: str
    report_fingerprint: str
    html_artifact_id: str | None = None
    markdown_artifact_id: str | None = None
    visual_smoke_artifact_ids: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        report_id: str,
        report_fingerprint: str,
        html_artifact_id: str | None = None,
        markdown_artifact_id: str | None = None,
        visual_smoke_artifact_ids: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxReportArtifactRef":
        return cls(
            report_id=_normalize_required_text(report_id),
            report_fingerprint=_normalize_required_text(report_fingerprint),
            html_artifact_id=_normalize_optional_text(html_artifact_id),
            markdown_artifact_id=_normalize_optional_text(markdown_artifact_id),
            visual_smoke_artifact_ids=_normalize_text_tuple(visual_smoke_artifact_ids),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "report_id": self.report_id,
            "html_artifact_id": self.html_artifact_id,
            "markdown_artifact_id": self.markdown_artifact_id,
            "visual_smoke_artifact_ids": list(self.visual_smoke_artifact_ids),
            "report_fingerprint": self.report_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxSafetyScanSummary:
    scan_id: str
    scanned_artifact_ids: tuple[str, ...]
    forbidden_marker_count: int
    misleading_wording_count: int
    passed: bool
    scanner_fingerprint: str
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        scan_id: str,
        scanned_artifact_ids: Sequence[Any],
        forbidden_marker_count: int,
        misleading_wording_count: int,
        passed: bool,
        scanner_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxSafetyScanSummary":
        return cls(
            scan_id=_normalize_required_text(scan_id),
            scanned_artifact_ids=_normalize_text_tuple(scanned_artifact_ids),
            forbidden_marker_count=int(forbidden_marker_count),
            misleading_wording_count=int(misleading_wording_count),
            passed=bool(passed),
            scanner_fingerprint=_normalize_required_text(scanner_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "scan_id": self.scan_id,
            "scanned_artifact_ids": list(self.scanned_artifact_ids),
            "forbidden_marker_count": self.forbidden_marker_count,
            "misleading_wording_count": self.misleading_wording_count,
            "passed": self.passed,
            "scanner_fingerprint": self.scanner_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxReviewHandoffReadiness:
    ready_for_handoff: bool
    handoff_package_artifact_id: str | None = None
    requires_human_review: bool = True
    creates_draft_action: bool = False
    creates_reviewed_action: bool = False
    creates_authoritative_action: bool = False
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        ready_for_handoff: bool,
        handoff_package_artifact_id: str | None = None,
        requires_human_review: bool = True,
        creates_draft_action: bool = False,
        creates_reviewed_action: bool = False,
        creates_authoritative_action: bool = False,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxReviewHandoffReadiness":
        return cls(
            ready_for_handoff=bool(ready_for_handoff),
            handoff_package_artifact_id=_normalize_optional_text(handoff_package_artifact_id),
            requires_human_review=bool(requires_human_review),
            creates_draft_action=bool(creates_draft_action),
            creates_reviewed_action=bool(creates_reviewed_action),
            creates_authoritative_action=bool(creates_authoritative_action),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "ready_for_handoff": self.ready_for_handoff,
            "handoff_package_artifact_id": self.handoff_package_artifact_id,
            "requires_human_review": self.requires_human_review,
            "creates_draft_action": self.creates_draft_action,
            "creates_reviewed_action": self.creates_reviewed_action,
            "creates_authoritative_action": self.creates_authoritative_action,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxReplayExportRef:
    export_id: str
    state_fingerprint: str
    timeline_event_count: int
    actor_order: tuple[str, ...]
    artifact_id: str | None = None
    metadata: Mapping[str, str] | None = None
    not_canonical_session_snapshot: bool = True

    @classmethod
    def build(
        cls,
        *,
        export_id: str,
        state_fingerprint: str,
        timeline_event_count: int,
        actor_order: Sequence[Any],
        artifact_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_canonical_session_snapshot: bool = True,
    ) -> "AiSandboxReplayExportRef":
        return cls(
            export_id=_normalize_required_text(export_id),
            state_fingerprint=_normalize_required_text(state_fingerprint),
            timeline_event_count=int(timeline_event_count),
            actor_order=_normalize_text_tuple(actor_order),
            artifact_id=_normalize_optional_text(artifact_id),
            metadata=_normalize_metadata(metadata or {}),
            not_canonical_session_snapshot=bool(not_canonical_session_snapshot),
        )

    def to_payload(self) -> JsonObject:
        return {
            "export_id": self.export_id,
            "artifact_id": self.artifact_id,
            "state_fingerprint": self.state_fingerprint,
            "timeline_event_count": self.timeline_event_count,
            "actor_order": list(self.actor_order),
            "metadata": dict(self.metadata or {}),
            "not_canonical_session_snapshot": self.not_canonical_session_snapshot,
        }


@dataclass(frozen=True)
class AiSandboxRunHistoryEntry:
    history_entry_id: str
    run_id: str
    source_mode: AiSandboxRunSourceMode | None
    scenario_id: str | None
    party_id: str | None
    stop_reason: str
    rounds_completed: int
    actor_order: tuple[str, ...]
    final_state_fingerprint: str
    manifest_fingerprint: str
    observer_report_id: str | None = None
    run_summary_artifact_id: str | None = None
    created_at_label: str | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        history_entry_id: str,
        run_id: str,
        source_mode: AiSandboxRunSourceMode | str | None,
        scenario_id: str | None,
        party_id: str | None,
        stop_reason: str,
        rounds_completed: int,
        actor_order: Sequence[Any],
        final_state_fingerprint: str,
        manifest_fingerprint: str,
        observer_report_id: str | None = None,
        run_summary_artifact_id: str | None = None,
        created_at_label: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxRunHistoryEntry":
        return cls(
            history_entry_id=_normalize_required_text(history_entry_id),
            run_id=_normalize_required_text(run_id),
            source_mode=_coerce_source_mode(source_mode),
            scenario_id=_normalize_optional_text(scenario_id),
            party_id=_normalize_optional_text(party_id),
            stop_reason=_normalize_required_text(stop_reason),
            rounds_completed=int(rounds_completed),
            actor_order=_normalize_text_tuple(actor_order),
            final_state_fingerprint=_normalize_required_text(final_state_fingerprint),
            manifest_fingerprint=_normalize_required_text(manifest_fingerprint),
            observer_report_id=_normalize_optional_text(observer_report_id),
            run_summary_artifact_id=_normalize_optional_text(run_summary_artifact_id),
            created_at_label=_normalize_optional_text(created_at_label),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "history_entry_id": self.history_entry_id,
            "run_id": self.run_id,
            "source_mode": self.source_mode.value if self.source_mode else None,
            "scenario_id": self.scenario_id,
            "party_id": self.party_id,
            "stop_reason": self.stop_reason,
            "rounds_completed": self.rounds_completed,
            "actor_order": list(self.actor_order),
            "final_state_fingerprint": self.final_state_fingerprint,
            "observer_report_id": self.observer_report_id,
            "run_summary_artifact_id": self.run_summary_artifact_id,
            "manifest_fingerprint": self.manifest_fingerprint,
            "created_at_label": self.created_at_label,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True, kw_only=True)
class AiSandboxRunArtifactManifest:
    manifest_id: str
    run_id: str
    source_mode: AiSandboxRunSourceMode | None
    scenario_id: str | None
    party_id: str | None
    artifact_refs: tuple[AiSandboxRunArtifactRef, ...]
    safety_scan_summary: AiSandboxSafetyScanSummary | None
    review_handoff_readiness: AiSandboxReviewHandoffReadiness
    history_entry: AiSandboxRunHistoryEntry
    manifest_fingerprint: str
    report_ref: AiSandboxReportArtifactRef | None = None
    replay_export_ref: AiSandboxReplayExportRef | None = None
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    provider_called: bool | None = None
    real_provider_called: bool | None = None
    process_manager_used: bool = False
    retry_used: bool = False
    auto_approved: bool = False
    table_loop_used: bool = False
    review_enqueued: bool = False

    @classmethod
    def build(
        cls,
        *,
        manifest_id: str,
        run_id: str,
        source_mode: AiSandboxRunSourceMode | str | None,
        scenario_id: str | None,
        party_id: str | None,
        artifact_refs: Sequence[AiSandboxRunArtifactRef],
        safety_scan_summary: AiSandboxSafetyScanSummary | None,
        review_handoff_readiness: AiSandboxReviewHandoffReadiness,
        history_entry: AiSandboxRunHistoryEntry,
        manifest_fingerprint: str,
        report_ref: AiSandboxReportArtifactRef | None = None,
        replay_export_ref: AiSandboxReplayExportRef | None = None,
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
        db_written: bool = False,
        provider_called: bool | None = None,
        real_provider_called: bool | None = None,
        process_manager_used: bool = False,
        retry_used: bool = False,
        auto_approved: bool = False,
        table_loop_used: bool = False,
        review_enqueued: bool = False,
    ) -> "AiSandboxRunArtifactManifest":
        return cls(
            manifest_id=_normalize_required_text(manifest_id),
            run_id=_normalize_required_text(run_id),
            source_mode=_coerce_source_mode(source_mode),
            scenario_id=_normalize_optional_text(scenario_id),
            party_id=_normalize_optional_text(party_id),
            artifact_refs=tuple(artifact_refs),
            report_ref=report_ref,
            safety_scan_summary=safety_scan_summary,
            review_handoff_readiness=review_handoff_readiness,
            replay_export_ref=replay_export_ref,
            history_entry=history_entry,
            manifest_fingerprint=_normalize_required_text(manifest_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
            db_written=bool(db_written),
            provider_called=provider_called if provider_called is None else bool(provider_called),
            real_provider_called=(
                real_provider_called
                if real_provider_called is None
                else bool(real_provider_called)
            ),
            process_manager_used=bool(process_manager_used),
            retry_used=bool(retry_used),
            auto_approved=bool(auto_approved),
            table_loop_used=bool(table_loop_used),
            review_enqueued=bool(review_enqueued),
        )

    def to_payload(self) -> JsonObject:
        return {
            "manifest_id": self.manifest_id,
            "run_id": self.run_id,
            "source_mode": self.source_mode.value if self.source_mode else None,
            "scenario_id": self.scenario_id,
            "party_id": self.party_id,
            "artifact_refs": [artifact.to_payload() for artifact in self.artifact_refs],
            "report_ref": self.report_ref.to_payload() if self.report_ref else None,
            "safety_scan_summary": (
                self.safety_scan_summary.to_payload() if self.safety_scan_summary else None
            ),
            "review_handoff_readiness": self.review_handoff_readiness.to_payload(),
            "replay_export_ref": (
                self.replay_export_ref.to_payload() if self.replay_export_ref else None
            ),
            "history_entry": self.history_entry.to_payload(),
            "manifest_fingerprint": self.manifest_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "provider_called": self.provider_called,
            "real_provider_called": self.real_provider_called,
            "process_manager_used": self.process_manager_used,
            "retry_used": self.retry_used,
            "auto_approved": self.auto_approved,
            "table_loop_used": self.table_loop_used,
            "review_enqueued": self.review_enqueued,
        }


@dataclass(frozen=True)
class AiSandboxRunHistoryIndex:
    index_id: str
    entries: tuple[AiSandboxRunHistoryEntry, ...]
    index_fingerprint: str
    metadata: Mapping[str, str] | None = None
    not_canonical_timeline: bool = True

    @classmethod
    def build(
        cls,
        *,
        index_id: str,
        entries: Sequence[AiSandboxRunHistoryEntry],
        index_fingerprint: str,
        metadata: Mapping[str, Any] | None = None,
        not_canonical_timeline: bool = True,
    ) -> "AiSandboxRunHistoryIndex":
        return cls(
            index_id=_normalize_required_text(index_id),
            entries=tuple(entries),
            index_fingerprint=_normalize_required_text(index_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
            not_canonical_timeline=bool(not_canonical_timeline),
        )

    def to_payload(self) -> JsonObject:
        return {
            "index_id": self.index_id,
            "entries": [entry.to_payload() for entry in self.entries],
            "index_fingerprint": self.index_fingerprint,
            "metadata": dict(self.metadata or {}),
            "not_canonical_timeline": self.not_canonical_timeline,
        }


@dataclass(frozen=True)
class AiSandboxArtifactManifestValidationViolation:
    code: AiSandboxArtifactManifestViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxArtifactValidationSeverity = AiSandboxArtifactValidationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxArtifactManifestValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxArtifactManifestValidationViolation, ...]
    warnings: tuple[AiSandboxArtifactManifestValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxArtifactManifestValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


class AiSandboxRunArtifactManifestPolicy:
    def validate_manifest(
        self,
        manifest: AiSandboxRunArtifactManifest,
    ) -> AiSandboxArtifactManifestValidationResult:
        errors: list[AiSandboxArtifactManifestValidationViolation] = []
        artifact_ids = _validate_manifest_required_fields(manifest, errors)
        _validate_artifact_refs(manifest, errors)
        _validate_report_ref(manifest, artifact_ids, errors)
        _validate_safety_scan(manifest, errors)
        _validate_review_handoff(manifest.review_handoff_readiness, errors)
        _validate_replay_ref(manifest.replay_export_ref, errors)
        _validate_history_entry(manifest, errors)
        _validate_manifest_authority_flags(manifest, errors)
        _validate_marker_fields(_manifest_marker_fields(manifest), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(manifest.metadata or {}),
        )

    def validate_history_index(
        self,
        index: AiSandboxRunHistoryIndex,
    ) -> AiSandboxArtifactManifestValidationResult:
        errors: list[AiSandboxArtifactManifestValidationViolation] = []
        if not index.index_id:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.MISSING_HISTORY_INDEX_ID,
                    "index_id is required.",
                    "index_id",
                )
            )
        seen: set[str] = set()
        for entry in index.entries:
            if entry.history_entry_id in seen:
                errors.append(
                    _error(
                        AiSandboxArtifactManifestViolationCode.DUPLICATE_HISTORY_ENTRY_ID,
                        "Run history entry ids must be unique.",
                        "entries",
                    )
                )
            seen.add(entry.history_entry_id)
            if not entry.not_authoritative:
                errors.append(
                    _error(
                        AiSandboxArtifactManifestViolationCode.HISTORY_NOT_AUTHORITATIVE_REQUIRED,
                        "History entries must remain not_authoritative=True.",
                        f"entries.{entry.history_entry_id}.not_authoritative",
                    )
                )
        if not index.not_canonical_timeline:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.CANONICAL_TIMELINE_REJECTED,
                    "Run history index is not a canonical timeline.",
                    "not_canonical_timeline",
                )
            )
        _validate_marker_fields(_history_index_marker_fields(index), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(index.metadata or {}),
        )

    def compute_manifest_fingerprint(
        self,
        manifest: AiSandboxRunArtifactManifest,
    ) -> str:
        payload = manifest.to_payload()
        payload["manifest_fingerprint"] = ""
        payload["history_entry"]["manifest_fingerprint"] = ""
        return stable_fingerprint(payload)

    def build_history_index(
        self,
        entries: Sequence[AiSandboxRunHistoryEntry],
    ) -> AiSandboxRunHistoryIndex:
        normalized_entries = tuple(entries)
        fingerprint = stable_fingerprint(
            {"entries": [entry.to_payload() for entry in normalized_entries]}
        )
        return AiSandboxRunHistoryIndex.build(
            index_id="ai-sandbox-run-history-index",
            entries=normalized_entries,
            index_fingerprint=fingerprint,
            metadata={"source": "ai_sandbox_run_artifact_manifest_contract"},
            not_canonical_timeline=True,
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_manifest_required_fields(
    manifest: AiSandboxRunArtifactManifest,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> set[str]:
    artifact_ids = {artifact.artifact_id for artifact in manifest.artifact_refs}
    if not manifest.manifest_id:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_MANIFEST_ID,
                "manifest_id is required.",
                "manifest_id",
            )
        )
    if not manifest.run_id:
        errors.append(_error(AiSandboxArtifactManifestViolationCode.MISSING_RUN_ID, "run_id is required.", "run_id"))
    if manifest.source_mode is None:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_SOURCE_MODE,
                "source_mode is required.",
                "source_mode",
            )
        )
    skipped = manifest.source_mode == AiSandboxRunSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED
    if not skipped and not manifest.scenario_id:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_SCENARIO_ID,
                "scenario_id is required unless manual provider smoke was skipped.",
                "scenario_id",
            )
        )
    if not skipped and not manifest.party_id:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_PARTY_ID,
                "party_id is required unless manual provider smoke was skipped.",
                "party_id",
            )
        )
    if not skipped and not manifest.artifact_refs:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_ARTIFACT_REFS,
                "At least one artifact ref is required for non-skip manifests.",
                "artifact_refs",
            )
        )
    return artifact_ids


def _validate_artifact_refs(
    manifest: AiSandboxRunArtifactManifest,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    seen: set[str] = set()
    for artifact in manifest.artifact_refs:
        if artifact.artifact_id in seen:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.DUPLICATE_ARTIFACT_ID,
                    "Artifact ids must be unique.",
                    "artifact_refs",
                )
            )
        seen.add(artifact.artifact_id)
        if artifact.kind is None:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.MISSING_ARTIFACT_KIND,
                    "artifact kind is required.",
                    f"artifact_refs.{artifact.artifact_id}.kind",
                )
            )
        if not artifact.path_fingerprint:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.MISSING_PATH_FINGERPRINT,
                    "path_fingerprint is required.",
                    f"artifact_refs.{artifact.artifact_id}.path_fingerprint",
                )
            )
        _validate_artifact_path(artifact, errors)


def _validate_artifact_path(
    artifact: AiSandboxRunArtifactRef,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    normalized = artifact.path.replace("\\", "/")
    if _contains_production_db_marker(normalized.casefold()):
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.PRODUCTION_DB_PATH_REJECTED,
                "Production DB path is forbidden.",
                f"artifact_refs.{artifact.artifact_id}.path",
            )
        )
    if not _safe_artifact_path(normalized):
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.INVALID_ARTIFACT_PATH,
                "Artifact path must be relative or under build-artifacts/tmp without traversal.",
                f"artifact_refs.{artifact.artifact_id}.path",
            )
        )


def _validate_report_ref(
    manifest: AiSandboxRunArtifactManifest,
    artifact_ids: set[str],
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    report_ref = manifest.report_ref
    if report_ref is None:
        return
    for field_name, artifact_id in (
        ("html_artifact_id", report_ref.html_artifact_id),
        ("markdown_artifact_id", report_ref.markdown_artifact_id),
    ):
        if artifact_id and artifact_id not in artifact_ids:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.UNKNOWN_REPORT_ARTIFACT_ID,
                    "Report ref must reference known artifact ids.",
                    f"report_ref.{field_name}",
                )
            )
    for artifact_id in report_ref.visual_smoke_artifact_ids:
        if artifact_id not in artifact_ids:
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.UNKNOWN_VISUAL_SMOKE_ARTIFACT_ID,
                    "Visual smoke refs must reference known artifact ids.",
                    "report_ref.visual_smoke_artifact_ids",
                )
            )


def _validate_safety_scan(
    manifest: AiSandboxRunArtifactManifest,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    if manifest.safety_scan_summary is None:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.MISSING_SAFETY_SCAN_SUMMARY,
                "safety_scan_summary is required.",
                "safety_scan_summary",
            )
        )
        return
    if not manifest.safety_scan_summary.passed and not _unsafe_scan_allowed(manifest):
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.UNSAFE_SCAN_REJECTED,
                "Unsafe scan is only valid for skip or safe-failure manifests.",
                "safety_scan_summary.passed",
            )
        )


def _validate_review_handoff(
    readiness: AiSandboxReviewHandoffReadiness,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    if not readiness.requires_human_review:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.HUMAN_REVIEW_REQUIRED,
                "Review handoff readiness must require human review.",
                "review_handoff_readiness.requires_human_review",
            )
        )
    if readiness.creates_draft_action:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.DRAFT_ACTION_CREATION_REJECTED,
                "Manifest handoff readiness cannot create DraftAction.",
                "review_handoff_readiness.creates_draft_action",
            )
        )
    if readiness.creates_reviewed_action:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.REVIEWED_ACTION_CREATION_REJECTED,
                "Manifest handoff readiness cannot create ReviewedAction.",
                "review_handoff_readiness.creates_reviewed_action",
            )
        )
    if readiness.creates_authoritative_action:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.AUTHORITATIVE_ACTION_CREATION_REJECTED,
                "Manifest handoff readiness cannot create authoritative action.",
                "review_handoff_readiness.creates_authoritative_action",
            )
        )


def _validate_replay_ref(
    replay_ref: AiSandboxReplayExportRef | None,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    if replay_ref is not None and not replay_ref.not_canonical_session_snapshot:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.CANONICAL_REPLAY_REJECTED,
                "Replay/export refs must not be canonical session snapshots.",
                "replay_export_ref.not_canonical_session_snapshot",
            )
        )


def _validate_history_entry(
    manifest: AiSandboxRunArtifactManifest,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    history = manifest.history_entry
    if history.run_id != manifest.run_id:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.HISTORY_RUN_ID_MISMATCH,
                "History entry run_id must match manifest run_id.",
                "history_entry.run_id",
            )
        )
    if not history.not_authoritative:
        errors.append(
            _error(
                AiSandboxArtifactManifestViolationCode.HISTORY_NOT_AUTHORITATIVE_REQUIRED,
                "History entry must remain not_authoritative=True.",
                "history_entry.not_authoritative",
            )
        )


def _validate_manifest_authority_flags(
    manifest: AiSandboxRunArtifactManifest,
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    flag_checks = (
        (
            not manifest.not_authoritative,
            AiSandboxArtifactManifestViolationCode.MANIFEST_NOT_AUTHORITATIVE_REQUIRED,
            "Manifest must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            manifest.canonical_state_mutated,
            AiSandboxArtifactManifestViolationCode.CANONICAL_MUTATION_REJECTED,
            "Manifest cannot mutate canonical state.",
            "canonical_state_mutated",
        ),
        (
            manifest.db_written,
            AiSandboxArtifactManifestViolationCode.DB_WRITE_REJECTED,
            "Manifest cannot represent DB writes.",
            "db_written",
        ),
        (
            manifest.process_manager_used,
            AiSandboxArtifactManifestViolationCode.PROCESS_MANAGER_REJECTED,
            "Manifest cannot represent process manager usage.",
            "process_manager_used",
        ),
        (
            manifest.retry_used,
            AiSandboxArtifactManifestViolationCode.RETRY_REJECTED,
            "Manifest cannot represent retry usage.",
            "retry_used",
        ),
        (
            manifest.auto_approved,
            AiSandboxArtifactManifestViolationCode.AUTO_APPROVE_REJECTED,
            "Manifest cannot represent auto approval.",
            "auto_approved",
        ),
        (
            manifest.table_loop_used,
            AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED,
            "Manifest cannot represent table-loop usage.",
            "table_loop_used",
        ),
        (
            manifest.review_enqueued,
            AiSandboxArtifactManifestViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Manifest cannot enqueue review.",
            "review_enqueued",
        ),
    )
    for failed, code, message, field in flag_checks:
        if failed:
            errors.append(_error(code, message, field))


def _manifest_marker_fields(
    manifest: AiSandboxRunArtifactManifest,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("manifest_id", manifest.manifest_id),
        ("run_id", manifest.run_id),
        ("scenario_id", manifest.scenario_id or ""),
        ("party_id", manifest.party_id or ""),
        *_metadata_fields("metadata", manifest.metadata or {}),
        *_metadata_fields(
            "review_handoff_readiness.metadata",
            manifest.review_handoff_readiness.metadata or {},
        ),
        *_metadata_fields("history_entry.metadata", manifest.history_entry.metadata or {}),
    ]
    if manifest.safety_scan_summary is not None:
        fields.extend(
            _metadata_fields(
                "safety_scan_summary.metadata",
                manifest.safety_scan_summary.metadata or {},
            )
        )
    if manifest.report_ref is not None:
        fields.extend(_metadata_fields("report_ref.metadata", manifest.report_ref.metadata or {}))
    if manifest.replay_export_ref is not None:
        fields.extend(
            _metadata_fields("replay_export_ref.metadata", manifest.replay_export_ref.metadata or {})
        )
    for artifact in manifest.artifact_refs:
        fields.append((f"artifact_refs.{artifact.artifact_id}.path", artifact.path))
        fields.extend(
            _metadata_fields(
                f"artifact_refs.{artifact.artifact_id}.metadata",
                artifact.metadata or {},
            )
        )
    return tuple(fields)


def _history_index_marker_fields(
    index: AiSandboxRunHistoryIndex,
) -> tuple[tuple[str, str], ...]:
    fields: list[tuple[str, str]] = [
        ("index_id", index.index_id),
        *_metadata_fields("metadata", index.metadata or {}),
    ]
    for entry in index.entries:
        fields.extend(_metadata_fields(f"entries.{entry.history_entry_id}.metadata", entry.metadata or {}))
    return tuple(fields)


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxArtifactManifestValidationViolation],
) -> None:
    for field, value in fields:
        lowered = value.casefold()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative or canonical mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.TABLE_LOOP_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactManifestViolationCode.PRODUCTION_DB_PATH_REJECTED,
                    "Production DB path is forbidden.",
                    field,
                )
            )


def _unsafe_scan_allowed(manifest: AiSandboxRunArtifactManifest) -> bool:
    if manifest.source_mode == AiSandboxRunSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED:
        return True
    metadata = manifest.metadata or {}
    return str(metadata.get("safe_failure", "")).casefold() == "true"


def _safe_artifact_path(path: str) -> bool:
    if not path:
        return False
    if ":" in path:
        return False
    if path.startswith("/"):
        return path.startswith("/build-artifacts/") or path.startswith("/tmp/")
    parts = PurePath(path).parts
    if ".." in parts:
        return False
    return True


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _unsafe_text(f"{key} {value}".casefold())
    }


def _unsafe_text(value: str) -> bool:
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_marker(value)
        or _contains_production_db_marker(value)
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw provider body",
            "raw_provider_envelope",
            "raw_model_output",
            "raw session_json",
            "session_json",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker.casefold() in value
        for marker in (
            "private_notes",
            "secret_state_refs",
            "AI_PLAYER_SECRET_MARKER",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "authoritative_apply",
            "authoritative action",
            "canonical mutation",
            "canonical_state_mutated=true",
        )
    )


def _contains_review_or_table_loop_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "enqueue_review",
            "approve_action",
            "table_loop",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production ai enabled",
            "autonomous canonical",
            "canonical progression",
        )
    )


def _contains_production_db_marker(value: str) -> bool:
    return "data/coc_runner.db" in value.replace("\\", "/")


def _normalize_required_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(value: Any, max_length: int = _MAX_LABEL_LENGTH) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_text_tuple(
    values: Sequence[Any],
    max_length: int = _MAX_LABEL_LENGTH,
) -> tuple[str, ...]:
    return tuple(
        normalized
        for normalized in (
            _normalize_required_text(value, max_length) for value in values
        )
        if normalized
    )


def _normalize_metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for key, value in list(metadata.items())[:_MAX_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:_MAX_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[:_MAX_METADATA_VALUE_LENGTH]
    return normalized


def _coerce_artifact_kind(
    value: AiSandboxRunArtifactKind | str | None,
) -> AiSandboxRunArtifactKind | None:
    if value is None:
        return None
    return value if isinstance(value, AiSandboxRunArtifactKind) else AiSandboxRunArtifactKind(str(value))


def _coerce_source_mode(
    value: AiSandboxRunSourceMode | str | None,
) -> AiSandboxRunSourceMode | None:
    if value is None:
        return None
    return value if isinstance(value, AiSandboxRunSourceMode) else AiSandboxRunSourceMode(str(value))


def _error(
    code: AiSandboxArtifactManifestViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxArtifactManifestValidationViolation:
    return AiSandboxArtifactManifestValidationViolation(
        code=code,
        message=message,
        field=field,
    )


def _validation_result(
    errors: Sequence[AiSandboxArtifactManifestValidationViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxArtifactManifestValidationResult:
    return AiSandboxArtifactManifestValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )
