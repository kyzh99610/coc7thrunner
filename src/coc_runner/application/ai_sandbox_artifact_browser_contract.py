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


class AiSandboxArtifactBrowserSourceMode(StrEnum):
    FAKE_FULL_AUTO = "fake_full_auto"
    PROVIDER_BACKED_ONE_ROUND_MOCKED = "provider_backed_one_round_mocked"
    PROVIDER_REAL_MODE_FAKE_SERVER = "provider_real_mode_fake_server"
    MANUAL_PROVIDER_SMOKE_SKIPPED = "manual_provider_smoke_skipped"
    REVIEW_HANDOFF_PREVIEW = "review_handoff_preview"
    REPLAY_EXPORT_PACKAGE = "replay_export_package"
    VISUAL_SMOKE_REPORT = "visual_smoke_report"


class AiSandboxArtifactBrowserKind(StrEnum):
    RUN_JSON = "run_json"
    MARKDOWN_PREVIEW = "markdown_preview"
    RUN_SUMMARY = "run_summary"
    HTML_REPORT = "html_report"
    VISUAL_SMOKE_JSON = "visual_smoke_json"
    VISUAL_SMOKE_PNG = "visual_smoke_png"
    VISUAL_SMOKE_MD = "visual_smoke_md"
    REPLAY_PACKAGE = "replay_package"
    EXPORT_PACKAGE = "export_package"
    REVIEW_HANDOFF_PACKAGE = "review_handoff_package"
    SKIP_REPORT = "skip_report"


class AiSandboxArtifactSafetyStatus(StrEnum):
    SAFE = "safe"
    WARNING = "warning"
    FAILED_SCAN = "failed_scan"
    SKIPPED = "skipped"
    UNKNOWN = "unknown"


class AiSandboxArtifactBrowserViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxArtifactBrowserViolationCode(StrEnum):
    MISSING_ITEM_ID = "missing_item_id"
    MISSING_ARTIFACT_ID = "missing_artifact_id"
    MISSING_DISPLAY_NAME = "missing_display_name"
    MISSING_ARTIFACT_KIND = "missing_artifact_kind"
    MISSING_SOURCE_MODE = "missing_source_mode"
    MISSING_PATH_LABEL = "missing_path_label"
    MISSING_PATH_FINGERPRINT = "missing_path_fingerprint"
    MISSING_SAFETY_STATUS = "missing_safety_status"
    INVALID_FORBIDDEN_MARKER_COUNT = "invalid_forbidden_marker_count"
    INVALID_MISLEADING_WORDING_COUNT = "invalid_misleading_wording_count"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DB_WRITE_REJECTED = "db_write_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    BEHAVIOR_MEMORY_UPDATE_REJECTED = "behavior_memory_update_rejected"
    INVALID_ARTIFACT_PATH = "invalid_artifact_path"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"
    UNKNOWN_GROUP_ITEM_ID = "unknown_group_item_id"
    DUPLICATE_ITEM_ID = "duplicate_item_id"
    MISSING_VIEW_ID = "missing_view_id"


@dataclass(frozen=True)
class AiSandboxArtifactBrowserItem:
    item_id: str
    artifact_id: str
    display_name: str
    artifact_kind: AiSandboxArtifactBrowserKind | None
    source_mode: AiSandboxArtifactBrowserSourceMode | None
    path_label: str
    path_fingerprint: str
    safety_status: AiSandboxArtifactSafetyStatus | None
    forbidden_marker_count: int = 0
    misleading_wording_count: int = 0
    run_id: str | None = None
    scenario_id: str | None = None
    party_id: str | None = None
    content_fingerprint: str | None = None
    byte_size: int | None = None
    created_at_label: str | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    source_manifest_id: str | None = None
    related_report_id: str | None = None
    related_replay_package_id: str | None = None
    related_handoff_package_id: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        item_id: str,
        artifact_id: str,
        display_name: str,
        artifact_kind: AiSandboxArtifactBrowserKind | str | None,
        source_mode: AiSandboxArtifactBrowserSourceMode | str | None,
        path_label: str,
        path_fingerprint: str,
        safety_status: AiSandboxArtifactSafetyStatus | str | None,
        forbidden_marker_count: int = 0,
        misleading_wording_count: int = 0,
        run_id: str | None = None,
        scenario_id: str | None = None,
        party_id: str | None = None,
        content_fingerprint: str | None = None,
        byte_size: int | None = None,
        created_at_label: str | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
        db_written: bool = False,
        review_enqueued: bool = False,
        table_loop_used: bool = False,
        behavior_memory_updated: bool = False,
        source_manifest_id: str | None = None,
        related_report_id: str | None = None,
        related_replay_package_id: str | None = None,
        related_handoff_package_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxArtifactBrowserItem":
        return cls(
            item_id=_normalize_required_text(item_id),
            artifact_id=_normalize_required_text(artifact_id),
            display_name=_normalize_required_text(display_name),
            artifact_kind=_coerce_artifact_kind(artifact_kind),
            source_mode=_coerce_source_mode(source_mode),
            path_label=_normalize_required_text(path_label, _MAX_METADATA_VALUE_LENGTH),
            path_fingerprint=_normalize_required_text(path_fingerprint),
            content_fingerprint=_normalize_optional_text(content_fingerprint),
            byte_size=int(byte_size) if byte_size is not None else None,
            created_at_label=_normalize_optional_text(created_at_label),
            safety_status=_coerce_safety_status(safety_status),
            forbidden_marker_count=int(forbidden_marker_count),
            misleading_wording_count=int(misleading_wording_count),
            run_id=_normalize_optional_text(run_id),
            scenario_id=_normalize_optional_text(scenario_id),
            party_id=_normalize_optional_text(party_id),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
            db_written=bool(db_written),
            review_enqueued=bool(review_enqueued),
            table_loop_used=bool(table_loop_used),
            behavior_memory_updated=bool(behavior_memory_updated),
            source_manifest_id=_normalize_optional_text(source_manifest_id),
            related_report_id=_normalize_optional_text(related_report_id),
            related_replay_package_id=_normalize_optional_text(related_replay_package_id),
            related_handoff_package_id=_normalize_optional_text(related_handoff_package_id),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "item_id": self.item_id,
            "artifact_id": self.artifact_id,
            "display_name": self.display_name,
            "artifact_kind": self.artifact_kind.value if self.artifact_kind else None,
            "source_mode": self.source_mode.value if self.source_mode else None,
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "party_id": self.party_id,
            "path_label": self.path_label,
            "path_fingerprint": self.path_fingerprint,
            "content_fingerprint": self.content_fingerprint,
            "byte_size": self.byte_size,
            "created_at_label": self.created_at_label,
            "safety_status": self.safety_status.value if self.safety_status else None,
            "forbidden_marker_count": self.forbidden_marker_count,
            "misleading_wording_count": self.misleading_wording_count,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "source_manifest_id": self.source_manifest_id,
            "related_report_id": self.related_report_id,
            "related_replay_package_id": self.related_replay_package_id,
            "related_handoff_package_id": self.related_handoff_package_id,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxArtifactBrowserFilter:
    source_modes: tuple[AiSandboxArtifactBrowserSourceMode, ...] = ()
    artifact_kinds: tuple[AiSandboxArtifactBrowserKind, ...] = ()
    safety_statuses: tuple[AiSandboxArtifactSafetyStatus, ...] = ()
    run_id: str | None = None
    review_ready_only: bool = False
    visual_smoke_only: bool = False
    skipped_only: bool = False
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        source_modes: Sequence[AiSandboxArtifactBrowserSourceMode | str] = (),
        artifact_kinds: Sequence[AiSandboxArtifactBrowserKind | str] = (),
        safety_statuses: Sequence[AiSandboxArtifactSafetyStatus | str] = (),
        run_id: str | None = None,
        review_ready_only: bool = False,
        visual_smoke_only: bool = False,
        skipped_only: bool = False,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxArtifactBrowserFilter":
        return cls(
            source_modes=tuple(_coerce_source_mode(mode) for mode in source_modes),
            artifact_kinds=tuple(_coerce_artifact_kind(kind) for kind in artifact_kinds),
            safety_statuses=tuple(_coerce_safety_status(status) for status in safety_statuses),
            run_id=_normalize_optional_text(run_id),
            review_ready_only=bool(review_ready_only),
            visual_smoke_only=bool(visual_smoke_only),
            skipped_only=bool(skipped_only),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "source_modes": [mode.value for mode in self.source_modes],
            "artifact_kinds": [kind.value for kind in self.artifact_kinds],
            "safety_statuses": [status.value for status in self.safety_statuses],
            "run_id": self.run_id,
            "review_ready_only": self.review_ready_only,
            "visual_smoke_only": self.visual_smoke_only,
            "skipped_only": self.skipped_only,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxArtifactBrowserGroup:
    group_id: str
    source_mode: AiSandboxArtifactBrowserSourceMode | None
    label: str
    badge_copy: str
    item_ids: tuple[str, ...]
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        group_id: str,
        source_mode: AiSandboxArtifactBrowserSourceMode | str | None,
        label: str,
        badge_copy: str,
        item_ids: Sequence[Any],
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxArtifactBrowserGroup":
        return cls(
            group_id=_normalize_required_text(group_id),
            source_mode=_coerce_source_mode(source_mode),
            label=_normalize_required_text(label),
            badge_copy=_normalize_required_text(badge_copy),
            item_ids=_normalize_text_tuple(item_ids),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "group_id": self.group_id,
            "source_mode": self.source_mode.value if self.source_mode else None,
            "label": self.label,
            "badge_copy": self.badge_copy,
            "item_ids": list(self.item_ids),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxArtifactBrowserViewModel:
    view_id: str
    items: tuple[AiSandboxArtifactBrowserItem, ...]
    groups: tuple[AiSandboxArtifactBrowserGroup, ...]
    filters: AiSandboxArtifactBrowserFilter
    boundary_copy: tuple[str, ...]
    view_fingerprint: str
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        view_id: str,
        items: Sequence[AiSandboxArtifactBrowserItem],
        groups: Sequence[AiSandboxArtifactBrowserGroup],
        filters: AiSandboxArtifactBrowserFilter | None = None,
        boundary_copy: Sequence[Any] = (),
        view_fingerprint: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxArtifactBrowserViewModel":
        return cls(
            view_id=_normalize_required_text(view_id),
            items=tuple(items),
            groups=tuple(groups),
            filters=filters or AiSandboxArtifactBrowserFilter.build(),
            boundary_copy=_normalize_text_tuple(boundary_copy),
            view_fingerprint=_normalize_required_text(view_fingerprint),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "view_id": self.view_id,
            "items": [item.to_payload() for item in self.items],
            "groups": [group.to_payload() for group in self.groups],
            "filters": self.filters.to_payload(),
            "boundary_copy": list(self.boundary_copy),
            "view_fingerprint": self.view_fingerprint,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxArtifactBrowserValidationViolation:
    code: AiSandboxArtifactBrowserViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxArtifactBrowserViolationSeverity = (
        AiSandboxArtifactBrowserViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxArtifactBrowserValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxArtifactBrowserValidationViolation, ...]
    warnings: tuple[AiSandboxArtifactBrowserValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    @property
    def errors(self) -> tuple[AiSandboxArtifactBrowserValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


class AiSandboxArtifactBrowserPolicy:
    def validate_item(
        self,
        item: AiSandboxArtifactBrowserItem,
    ) -> AiSandboxArtifactBrowserValidationResult:
        errors: list[AiSandboxArtifactBrowserValidationViolation] = []
        _validate_item_required_fields(item, errors)
        _validate_item_counts(item, errors)
        _validate_item_boundary_flags(item, errors)
        _validate_path_label(item.path_label, "path_label", errors)
        _validate_marker_fields(_item_marker_fields(item), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(item.metadata or {}),
        )

    def validate_view_model(
        self,
        view: AiSandboxArtifactBrowserViewModel,
    ) -> AiSandboxArtifactBrowserValidationResult:
        errors: list[AiSandboxArtifactBrowserValidationViolation] = []
        if not view.view_id:
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.MISSING_VIEW_ID,
                    "view_id is required.",
                    "view_id",
                )
            )
        item_ids: set[str] = set()
        for item in view.items:
            if item.item_id in item_ids:
                errors.append(
                    _error(
                        AiSandboxArtifactBrowserViolationCode.DUPLICATE_ITEM_ID,
                        "Browser item ids must be unique.",
                        "items",
                    )
                )
            item_ids.add(item.item_id)
            errors.extend(self.validate_item(item).violations)
        for group in view.groups:
            for item_id in group.item_ids:
                if item_id not in item_ids:
                    errors.append(
                        _error(
                            AiSandboxArtifactBrowserViolationCode.UNKNOWN_GROUP_ITEM_ID,
                            "Group item ids must reference known browser items.",
                            f"groups.{group.group_id}.item_ids",
                        )
                    )
            _validate_marker_fields(_group_marker_fields(group), errors)
        _validate_marker_fields(_view_marker_fields(view), errors)
        return _validation_result(
            errors,
            sanitized_metadata=_sanitized_metadata(view.metadata or {}),
        )

    def filter_items(
        self,
        items: Sequence[AiSandboxArtifactBrowserItem],
        filter_spec: AiSandboxArtifactBrowserFilter,
    ) -> tuple[AiSandboxArtifactBrowserItem, ...]:
        return tuple(item for item in items if _item_matches_filter(item, filter_spec))

    def group_items(
        self,
        items: Sequence[AiSandboxArtifactBrowserItem],
    ) -> tuple[AiSandboxArtifactBrowserGroup, ...]:
        grouped: dict[AiSandboxArtifactBrowserSourceMode, list[str]] = {}
        for item in items:
            if item.source_mode is None:
                continue
            grouped.setdefault(item.source_mode, []).append(item.item_id)
        return tuple(
            AiSandboxArtifactBrowserGroup.build(
                group_id=f"group-{source_mode.value}",
                source_mode=source_mode,
                label=_SOURCE_MODE_LABELS[source_mode],
                badge_copy=_SOURCE_MODE_BADGES[source_mode],
                item_ids=item_ids,
                metadata={"source": "artifact_browser_contract"},
            )
            for source_mode, item_ids in grouped.items()
        )

    def compute_view_fingerprint(self, view: AiSandboxArtifactBrowserViewModel) -> str:
        payload = view.to_payload()
        payload["view_fingerprint"] = ""
        return stable_fingerprint(payload)


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


_SOURCE_MODE_LABELS: Mapping[AiSandboxArtifactBrowserSourceMode, str] = {
    AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO: "Fake full-auto sandbox",
    AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED: (
        "Provider-backed one-round mocked"
    ),
    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER: (
        "Provider real-mode fake-server evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED: (
        "Manual provider smoke skipped"
    ),
    AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW: "Review handoff preview",
    AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE: "Replay/export package",
    AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT: "Visual smoke reports",
}

_SOURCE_MODE_BADGES: Mapping[AiSandboxArtifactBrowserSourceMode, str] = {
    AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO: "Ready artifact source",
    AiSandboxArtifactBrowserSourceMode.PROVIDER_BACKED_ONE_ROUND_MOCKED: (
        "Provider-shaped evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER: (
        "Fake-server transport evidence"
    ),
    AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED: "Optional evidence",
    AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW: "Review-ready evidence only",
    AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE: "Replay/export metadata",
    AiSandboxArtifactBrowserSourceMode.VISUAL_SMOKE_REPORT: "Source check only",
}


def _validate_item_required_fields(
    item: AiSandboxArtifactBrowserItem,
    errors: list[AiSandboxArtifactBrowserValidationViolation],
) -> None:
    required = (
        (
            item.item_id,
            AiSandboxArtifactBrowserViolationCode.MISSING_ITEM_ID,
            "item_id is required.",
            "item_id",
        ),
        (
            item.artifact_id,
            AiSandboxArtifactBrowserViolationCode.MISSING_ARTIFACT_ID,
            "artifact_id is required.",
            "artifact_id",
        ),
        (
            item.display_name,
            AiSandboxArtifactBrowserViolationCode.MISSING_DISPLAY_NAME,
            "display_name is required.",
            "display_name",
        ),
        (
            item.path_label,
            AiSandboxArtifactBrowserViolationCode.MISSING_PATH_LABEL,
            "path_label is required.",
            "path_label",
        ),
        (
            item.path_fingerprint,
            AiSandboxArtifactBrowserViolationCode.MISSING_PATH_FINGERPRINT,
            "path_fingerprint is required.",
            "path_fingerprint",
        ),
    )
    for value, code, message, field in required:
        if not value:
            errors.append(_error(code, message, field))
    if item.artifact_kind is None:
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.MISSING_ARTIFACT_KIND,
                "artifact_kind is required.",
                "artifact_kind",
            )
        )
    if item.source_mode is None:
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.MISSING_SOURCE_MODE,
                "source_mode is required.",
                "source_mode",
            )
        )
    if item.safety_status is None:
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.MISSING_SAFETY_STATUS,
                "safety_status is required.",
                "safety_status",
            )
        )


def _validate_item_counts(
    item: AiSandboxArtifactBrowserItem,
    errors: list[AiSandboxArtifactBrowserValidationViolation],
) -> None:
    if item.forbidden_marker_count < 0:
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.INVALID_FORBIDDEN_MARKER_COUNT,
                "forbidden_marker_count must be greater than or equal to zero.",
                "forbidden_marker_count",
            )
        )
    if item.misleading_wording_count < 0:
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.INVALID_MISLEADING_WORDING_COUNT,
                "misleading_wording_count must be greater than or equal to zero.",
                "misleading_wording_count",
            )
        )


def _validate_item_boundary_flags(
    item: AiSandboxArtifactBrowserItem,
    errors: list[AiSandboxArtifactBrowserValidationViolation],
) -> None:
    flag_checks = (
        (
            not item.not_authoritative,
            AiSandboxArtifactBrowserViolationCode.NOT_AUTHORITATIVE_REQUIRED,
            "Browser item must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            item.canonical_state_mutated,
            AiSandboxArtifactBrowserViolationCode.CANONICAL_MUTATION_REJECTED,
            "Browser item cannot represent canonical mutation.",
            "canonical_state_mutated",
        ),
        (
            item.db_written,
            AiSandboxArtifactBrowserViolationCode.DB_WRITE_REJECTED,
            "Browser item cannot represent DB writes.",
            "db_written",
        ),
        (
            item.review_enqueued,
            AiSandboxArtifactBrowserViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Browser item cannot represent review enqueue.",
            "review_enqueued",
        ),
        (
            item.table_loop_used,
            AiSandboxArtifactBrowserViolationCode.TABLE_LOOP_REJECTED,
            "Browser item cannot represent table-loop usage.",
            "table_loop_used",
        ),
        (
            item.behavior_memory_updated,
            AiSandboxArtifactBrowserViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
            "Browser item cannot represent behavior memory updates.",
            "behavior_memory_updated",
        ),
    )
    for failed, code, message, field in flag_checks:
        if failed:
            errors.append(_error(code, message, field))


def _validate_path_label(
    path_label: str,
    field: str,
    errors: list[AiSandboxArtifactBrowserValidationViolation],
) -> None:
    normalized = path_label.replace("\\", "/")
    if _contains_production_db_marker(normalized.casefold()):
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.PRODUCTION_DB_PATH_REJECTED,
                "Production DB path is forbidden.",
                field,
            )
        )
    if not _safe_artifact_path(normalized):
        errors.append(
            _error(
                AiSandboxArtifactBrowserViolationCode.INVALID_ARTIFACT_PATH,
                "Artifact path label must be relative or under build-artifacts/tmp without traversal.",
                field,
            )
        )


def _item_matches_filter(
    item: AiSandboxArtifactBrowserItem,
    filter_spec: AiSandboxArtifactBrowserFilter,
) -> bool:
    if filter_spec.source_modes and item.source_mode not in filter_spec.source_modes:
        return False
    if filter_spec.artifact_kinds and item.artifact_kind not in filter_spec.artifact_kinds:
        return False
    if filter_spec.safety_statuses and item.safety_status not in filter_spec.safety_statuses:
        return False
    if filter_spec.run_id and item.run_id != filter_spec.run_id:
        return False
    if filter_spec.review_ready_only and not item.related_handoff_package_id:
        return False
    if filter_spec.visual_smoke_only and item.artifact_kind not in {
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_JSON,
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_PNG,
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_MD,
    }:
        return False
    if filter_spec.skipped_only and item.safety_status != AiSandboxArtifactSafetyStatus.SKIPPED:
        return False
    return True


def _item_marker_fields(
    item: AiSandboxArtifactBrowserItem,
) -> tuple[tuple[str, str], ...]:
    return (
        ("item_id", item.item_id),
        ("artifact_id", item.artifact_id),
        ("display_name", item.display_name),
        ("path_label", item.path_label),
        ("run_id", item.run_id or ""),
        ("scenario_id", item.scenario_id or ""),
        ("party_id", item.party_id or ""),
        ("source_manifest_id", item.source_manifest_id or ""),
        ("related_report_id", item.related_report_id or ""),
        ("related_replay_package_id", item.related_replay_package_id or ""),
        ("related_handoff_package_id", item.related_handoff_package_id or ""),
        *_metadata_fields("metadata", item.metadata or {}),
    )


def _group_marker_fields(
    group: AiSandboxArtifactBrowserGroup,
) -> tuple[tuple[str, str], ...]:
    return (
        ("group_id", group.group_id),
        ("label", group.label),
        ("badge_copy", group.badge_copy),
        *_metadata_fields("metadata", group.metadata or {}),
    )


def _view_marker_fields(
    view: AiSandboxArtifactBrowserViewModel,
) -> tuple[tuple[str, str], ...]:
    return (
        ("view_id", view.view_id),
        ("boundary_copy", " ".join(view.boundary_copy)),
        *_metadata_fields("metadata", view.metadata or {}),
        *_metadata_fields("filters.metadata", view.filters.metadata or {}),
    )


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxArtifactBrowserValidationViolation],
) -> None:
    for field, value in fields:
        lowered = _mask_allowed_boundary_phrases(value.casefold())
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative or canonical mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous wording markers are forbidden.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxArtifactBrowserViolationCode.PRODUCTION_DB_PATH_REJECTED,
                    "Production DB path is forbidden.",
                    field,
                )
            )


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
    value = _mask_allowed_boundary_phrases(value)
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_marker(value)
        or _contains_production_db_marker(value)
    )


def _mask_allowed_boundary_phrases(value: str) -> str:
    allowed = (
        "no canonical mutation",
        "no review enqueue",
        "no table-loop",
        "not authoritative",
        "artifacts only",
        "sandbox only",
        "no db write",
    )
    masked = value
    for phrase in allowed:
        masked = masked.replace(phrase, "")
    return masked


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
            "production_ai_enabled",
            "autonomous canonical",
            "autonomous_canonical",
            "canonical progression",
            "canonical_progression",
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
        for normalized in (_normalize_required_text(value, max_length) for value in values)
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


def _coerce_source_mode(
    value: AiSandboxArtifactBrowserSourceMode | str | None,
) -> AiSandboxArtifactBrowserSourceMode | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactBrowserSourceMode)
        else AiSandboxArtifactBrowserSourceMode(str(value))
    )


def _coerce_artifact_kind(
    value: AiSandboxArtifactBrowserKind | str | None,
) -> AiSandboxArtifactBrowserKind | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactBrowserKind)
        else AiSandboxArtifactBrowserKind(str(value))
    )


def _coerce_safety_status(
    value: AiSandboxArtifactSafetyStatus | str | None,
) -> AiSandboxArtifactSafetyStatus | None:
    if value is None:
        return None
    return (
        value
        if isinstance(value, AiSandboxArtifactSafetyStatus)
        else AiSandboxArtifactSafetyStatus(str(value))
    )


def _error(
    code: AiSandboxArtifactBrowserViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxArtifactBrowserValidationViolation:
    return AiSandboxArtifactBrowserValidationViolation(
        code=code,
        message=message,
        field=field,
    )


def _validation_result(
    errors: Sequence[AiSandboxArtifactBrowserValidationViolation],
    *,
    sanitized_metadata: Mapping[str, str],
) -> AiSandboxArtifactBrowserValidationResult:
    return AiSandboxArtifactBrowserValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=sanitized_metadata,
    )
