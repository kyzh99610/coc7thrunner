from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_artifact_browser_contract import (
    AiSandboxArtifactBrowserFilter,
    AiSandboxArtifactBrowserItem,
    AiSandboxArtifactBrowserKind,
    AiSandboxArtifactBrowserPolicy,
    AiSandboxArtifactBrowserSourceMode,
    AiSandboxArtifactBrowserViewModel,
    AiSandboxArtifactSafetyStatus,
)
from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
    AiSandboxArtifactDiscoveryResult,
    AiSandboxArtifactDiscoverySafetyStatus,
    AiSandboxArtifactDiscoverySourceKind,
    AiSandboxArtifactDiscoverySourceRoot,
    AiSandboxArtifactManifestCandidate,
    AiSandboxArtifactPathCandidate,
)


JsonObject = dict[str, Any]


_BOUNDARY_COPY = (
    "Artifacts only",
    "Not authoritative",
    "No canonical mutation",
    "No DB write",
    "No review enqueue",
    "No behavior memory update",
)


class AiSandboxDiscoveryBrowserAdapterViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxDiscoveryBrowserAdapterViolationCode(StrEnum):
    DISCOVERY_RESULT_INVALID = "discovery_result_invalid"
    MISSING_SOURCE_RESULT_ID = "missing_source_result_id"
    MISSING_ADAPTER_FINGERPRINT = "missing_adapter_fingerprint"
    BROWSER_ITEM_INVALID = "browser_item_invalid"
    BROWSER_VIEW_MODEL_INVALID = "browser_view_model_invalid"
    FILES_READ_REJECTED = "files_read_rejected"
    DB_READ_REJECTED = "db_read_rejected"
    PROVIDER_CALL_REJECTED = "provider_call_rejected"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    DUPLICATE_BROWSER_ITEM_ID = "duplicate_browser_item_id"
    UNKNOWN_SOURCE_MODE = "unknown_source_mode"
    UNKNOWN_ARTIFACT_KIND = "unknown_artifact_kind"
    UNKNOWN_CANDIDATE_KIND_REJECTED = "unknown_candidate_kind_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_MARKER_REJECTED = "production_marker_rejected"


@dataclass(frozen=True)
class AiSandboxDiscoveryBrowserAdapterViolation:
    code: AiSandboxDiscoveryBrowserAdapterViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxDiscoveryBrowserAdapterViolationSeverity = (
        AiSandboxDiscoveryBrowserAdapterViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxDiscoveryBrowserAdapterValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxDiscoveryBrowserAdapterViolation, ...]
    warnings: tuple[AiSandboxDiscoveryBrowserAdapterViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxDiscoveryBrowserAdapterResult:
    source_result_id: str
    browser_items: tuple[AiSandboxArtifactBrowserItem, ...]
    browser_view_model: AiSandboxArtifactBrowserViewModel
    validation: AiSandboxDiscoveryBrowserAdapterValidationResult
    adapter_fingerprint: str
    safe_metadata: Mapping[str, str] | None = None
    no_files_read: bool = True
    no_db_read: bool = True
    no_provider_call: bool = True
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "source_result_id": self.source_result_id,
            "browser_items": [item.to_payload() for item in self.browser_items],
            "browser_view_model": self.browser_view_model.to_payload(),
            "validation": self.validation.to_payload(),
            "adapter_fingerprint": self.adapter_fingerprint,
            "safe_metadata": dict(self.safe_metadata or {}),
            "no_files_read": self.no_files_read,
            "no_db_read": self.no_db_read,
            "no_provider_call": self.no_provider_call,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


class AiSandboxArtifactDiscoveryBrowserAdapter:
    def __init__(
        self,
        *,
        discovery_policy: AiSandboxArtifactDiscoveryPolicy | None = None,
        browser_policy: AiSandboxArtifactBrowserPolicy | None = None,
    ) -> None:
        self._discovery_policy = discovery_policy or AiSandboxArtifactDiscoveryPolicy()
        self._browser_policy = browser_policy or AiSandboxArtifactBrowserPolicy()

    def map_candidate_kind(
        self,
        candidate_kind: AiSandboxArtifactDiscoveryCandidateKind,
    ) -> AiSandboxArtifactBrowserKind:
        mapped = _map_candidate_kind_or_none(candidate_kind)
        if mapped is None:
            raise ValueError("unknown discovery candidate kind cannot become a browser item")
        return mapped

    def map_source_kind(
        self,
        source_kind: AiSandboxArtifactDiscoverySourceKind,
    ) -> AiSandboxArtifactBrowserSourceMode:
        return _SOURCE_KIND_FALLBACKS[source_kind]

    def map_safety_status(
        self,
        status: AiSandboxArtifactDiscoverySafetyStatus | None,
    ) -> AiSandboxArtifactSafetyStatus:
        if status is None:
            return AiSandboxArtifactSafetyStatus.UNKNOWN
        return AiSandboxArtifactSafetyStatus(status.value)

    def adapt_candidate(
        self,
        candidate: AiSandboxArtifactPathCandidate,
        source_root: AiSandboxArtifactDiscoverySourceRoot,
        manifest_candidates: Sequence[AiSandboxArtifactManifestCandidate],
    ) -> AiSandboxArtifactBrowserItem:
        manifest_candidate = _find_manifest_candidate(candidate, manifest_candidates)
        source_mode = _map_candidate_source_mode(candidate, source_root)
        artifact_kind = _map_candidate_kind_or_none(candidate.candidate_kind)
        safety_status = _candidate_safety_status(candidate, manifest_candidate)
        run_id = (
            manifest_candidate.run_id
            if manifest_candidate and manifest_candidate.run_id
            else (candidate.metadata or {}).get("run_id")
        )
        return AiSandboxArtifactBrowserItem.build(
            item_id=f"discovery-browser-item-{candidate.candidate_id}",
            artifact_id=candidate.candidate_id,
            display_name=_display_name(candidate),
            artifact_kind=artifact_kind,
            source_mode=source_mode,
            run_id=run_id,
            path_label=candidate.relative_path_label,
            path_fingerprint=candidate.path_fingerprint,
            content_fingerprint=candidate.content_fingerprint,
            byte_size=candidate.byte_size,
            created_at_label=candidate.created_at_label,
            safety_status=safety_status,
            forbidden_marker_count=(
                manifest_candidate.forbidden_marker_count if manifest_candidate else 0
            ),
            misleading_wording_count=(
                manifest_candidate.misleading_wording_count if manifest_candidate else 0
            ),
            not_authoritative=True,
            canonical_state_mutated=False,
            db_written=False,
            review_enqueued=False,
            table_loop_used=False,
            behavior_memory_updated=False,
            source_manifest_id=(
                manifest_candidate.manifest_candidate_id if manifest_candidate else None
            ),
            related_report_id=(
                manifest_candidate.manifest_candidate_id if manifest_candidate else None
            ),
            related_replay_package_id=_related_replay_package_id(candidate, manifest_candidate),
            related_handoff_package_id=_related_handoff_package_id(candidate, manifest_candidate),
            metadata={
                "adapter": "phase22c_discovery_browser",
                "storage": "fingerprint_only",
                "discovery_only": "true",
                "not_source_of_truth": "true",
                "source_result": "candidate_ref_only",
            },
        )

    def adapt_result(
        self,
        discovery_result: AiSandboxArtifactDiscoveryResult,
    ) -> AiSandboxDiscoveryBrowserAdapterResult:
        source_roots = _source_roots_for_result(discovery_result)
        items = tuple(
            self.adapt_candidate(
                candidate,
                source_roots[candidate.source_root_id],
                discovery_result.manifest_candidates,
            )
            for candidate in discovery_result.candidates
        )
        view = _build_view_model(discovery_result.result_id, items, self._browser_policy)
        discovery_validation = self._discovery_policy.validate_result(discovery_result)
        preliminary = AiSandboxDiscoveryBrowserAdapterResult(
            source_result_id=discovery_result.result_id,
            browser_items=items,
            browser_view_model=view,
            validation=AiSandboxDiscoveryBrowserAdapterValidationResult(
                is_valid=True,
                violations=(),
                sanitized_metadata={},
            ),
            adapter_fingerprint="",
            safe_metadata={
                "adapter": "phase22c_discovery_browser",
                "storage": "fingerprint_only",
            },
            no_files_read=discovery_result.summary.no_files_read,
            no_db_read=discovery_result.summary.no_db_read,
            no_provider_call=discovery_result.summary.no_provider_call,
            not_authoritative=True,
            canonical_state_mutated=False,
        )
        validation = self.validate_adapter_result(
            preliminary,
            discovery_validation_valid=discovery_validation.is_valid,
            require_fingerprint=False,
        )
        with_validation = AiSandboxDiscoveryBrowserAdapterResult(
            source_result_id=preliminary.source_result_id,
            browser_items=preliminary.browser_items,
            browser_view_model=preliminary.browser_view_model,
            validation=validation,
            adapter_fingerprint="",
            safe_metadata=preliminary.safe_metadata,
            no_files_read=preliminary.no_files_read,
            no_db_read=preliminary.no_db_read,
            no_provider_call=preliminary.no_provider_call,
            not_authoritative=preliminary.not_authoritative,
            canonical_state_mutated=preliminary.canonical_state_mutated,
        )
        return AiSandboxDiscoveryBrowserAdapterResult(
            source_result_id=with_validation.source_result_id,
            browser_items=with_validation.browser_items,
            browser_view_model=with_validation.browser_view_model,
            validation=with_validation.validation,
            adapter_fingerprint=self.compute_adapter_fingerprint(with_validation),
            safe_metadata=with_validation.safe_metadata,
            no_files_read=with_validation.no_files_read,
            no_db_read=with_validation.no_db_read,
            no_provider_call=with_validation.no_provider_call,
            not_authoritative=with_validation.not_authoritative,
            canonical_state_mutated=with_validation.canonical_state_mutated,
        )

    def validate_adapter_result(
        self,
        result: AiSandboxDiscoveryBrowserAdapterResult,
        *,
        discovery_validation_valid: bool = True,
        require_fingerprint: bool = True,
    ) -> AiSandboxDiscoveryBrowserAdapterValidationResult:
        errors: list[AiSandboxDiscoveryBrowserAdapterViolation] = []
        if not discovery_validation_valid:
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.DISCOVERY_RESULT_INVALID,
                    "Discovery result must validate before browser adaptation.",
                    "source_result_id",
                )
            )
        if not result.source_result_id:
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.MISSING_SOURCE_RESULT_ID,
                    "source_result_id is required.",
                    "source_result_id",
                )
            )
        if require_fingerprint and not result.adapter_fingerprint:
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.MISSING_ADAPTER_FINGERPRINT,
                    "adapter_fingerprint is required.",
                    "adapter_fingerprint",
                )
            )
        _validate_adapter_boundary(result, errors)
        _validate_unique_item_ids(result.browser_items, errors)
        for item in result.browser_items:
            if item.artifact_kind is None:
                errors.append(
                    _error(
                        AiSandboxDiscoveryBrowserAdapterViolationCode.UNKNOWN_CANDIDATE_KIND_REJECTED,
                        "Unknown discovery candidate kind cannot be exposed as a valid browser item.",
                        f"browser_items.{item.item_id}.artifact_kind",
                    )
                )
            if item.source_mode is None:
                errors.append(
                    _error(
                        AiSandboxDiscoveryBrowserAdapterViolationCode.UNKNOWN_SOURCE_MODE,
                        "Browser source mode must be known.",
                        f"browser_items.{item.item_id}.source_mode",
                    )
                )
            item_validation = self._browser_policy.validate_item(item)
            if not item_validation.is_valid:
                errors.append(
                    _error(
                        AiSandboxDiscoveryBrowserAdapterViolationCode.BROWSER_ITEM_INVALID,
                        "Adapted browser item failed browser policy validation.",
                        item.item_id,
                    )
                )
        view_validation = self._browser_policy.validate_view_model(result.browser_view_model)
        if not view_validation.is_valid:
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.BROWSER_VIEW_MODEL_INVALID,
                    "Adapted browser view model failed browser policy validation.",
                    result.browser_view_model.view_id,
                )
            )
        _validate_marker_fields(_adapter_marker_fields(result), errors)
        return AiSandboxDiscoveryBrowserAdapterValidationResult(
            is_valid=not errors,
            violations=tuple(errors),
            sanitized_metadata=_sanitized_metadata(result.safe_metadata or {}),
        )

    def compute_adapter_fingerprint(
        self,
        result: AiSandboxDiscoveryBrowserAdapterResult,
    ) -> str:
        payload = result.to_payload()
        payload["adapter_fingerprint"] = ""
        return stable_fingerprint(payload)


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


_CANDIDATE_KIND_MAP: Mapping[
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactBrowserKind,
] = {
    AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON: AiSandboxArtifactBrowserKind.RUN_JSON,
    AiSandboxArtifactDiscoveryCandidateKind.MARKDOWN_PREVIEW: (
        AiSandboxArtifactBrowserKind.MARKDOWN_PREVIEW
    ),
    AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY: AiSandboxArtifactBrowserKind.RUN_SUMMARY,
    AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT: AiSandboxArtifactBrowserKind.HTML_REPORT,
    AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_JSON: (
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_JSON
    ),
    AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_PNG: (
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_PNG
    ),
    AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_MD: (
        AiSandboxArtifactBrowserKind.VISUAL_SMOKE_MD
    ),
    AiSandboxArtifactDiscoveryCandidateKind.REPLAY_PACKAGE: (
        AiSandboxArtifactBrowserKind.REPLAY_PACKAGE
    ),
    AiSandboxArtifactDiscoveryCandidateKind.EXPORT_PACKAGE: (
        AiSandboxArtifactBrowserKind.EXPORT_PACKAGE
    ),
    AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE: (
        AiSandboxArtifactBrowserKind.REVIEW_HANDOFF_PACKAGE
    ),
    AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT: AiSandboxArtifactBrowserKind.SKIP_REPORT,
}

_SOURCE_KIND_FALLBACKS: Mapping[
    AiSandboxArtifactDiscoverySourceKind,
    AiSandboxArtifactBrowserSourceMode,
] = {
    AiSandboxArtifactDiscoverySourceKind.LOCAL_MODEL_BASELINE: (
        AiSandboxArtifactBrowserSourceMode.FAKE_FULL_AUTO
    ),
    AiSandboxArtifactDiscoverySourceKind.PHASE_OUTPUT_DIR: (
        AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE
    ),
    AiSandboxArtifactDiscoverySourceKind.MANUAL_SMOKE_OUTPUT: (
        AiSandboxArtifactBrowserSourceMode.PROVIDER_REAL_MODE_FAKE_SERVER
    ),
    AiSandboxArtifactDiscoverySourceKind.STATIC_FIXTURE: (
        AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW
    ),
    AiSandboxArtifactDiscoverySourceKind.SKIP_REPORT_DIR: (
        AiSandboxArtifactBrowserSourceMode.MANUAL_PROVIDER_SMOKE_SKIPPED
    ),
}


def _map_candidate_kind_or_none(
    candidate_kind: AiSandboxArtifactDiscoveryCandidateKind | None,
) -> AiSandboxArtifactBrowserKind | None:
    if candidate_kind is None:
        return None
    return _CANDIDATE_KIND_MAP.get(candidate_kind)


def _map_candidate_source_mode(
    candidate: AiSandboxArtifactPathCandidate,
    source_root: AiSandboxArtifactDiscoverySourceRoot,
) -> AiSandboxArtifactBrowserSourceMode | None:
    metadata = candidate.metadata or {}
    for key in ("browser_source_mode", "source_group"):
        value = metadata.get(key)
        if not value:
            continue
        try:
            return AiSandboxArtifactBrowserSourceMode(value)
        except ValueError:
            continue
    if source_root.source_kind is None:
        return None
    return _SOURCE_KIND_FALLBACKS[source_root.source_kind]


def _candidate_safety_status(
    candidate: AiSandboxArtifactPathCandidate,
    manifest_candidate: AiSandboxArtifactManifestCandidate | None,
) -> AiSandboxArtifactSafetyStatus:
    if manifest_candidate and manifest_candidate.safety_status is not None:
        return AiSandboxArtifactSafetyStatus(manifest_candidate.safety_status.value)
    value = (candidate.metadata or {}).get("safety_status")
    if value:
        try:
            return AiSandboxArtifactSafetyStatus(value)
        except ValueError:
            return AiSandboxArtifactSafetyStatus.UNKNOWN
    return AiSandboxArtifactSafetyStatus.UNKNOWN


def _find_manifest_candidate(
    candidate: AiSandboxArtifactPathCandidate,
    manifest_candidates: Sequence[AiSandboxArtifactManifestCandidate],
) -> AiSandboxArtifactManifestCandidate | None:
    return next(
        (
            manifest_candidate
            for manifest_candidate in manifest_candidates
            if candidate.candidate_id in manifest_candidate.candidate_ids
        ),
        None,
    )


def _related_replay_package_id(
    candidate: AiSandboxArtifactPathCandidate,
    manifest_candidate: AiSandboxArtifactManifestCandidate | None,
) -> str | None:
    if candidate.candidate_kind in {
        AiSandboxArtifactDiscoveryCandidateKind.REPLAY_PACKAGE,
        AiSandboxArtifactDiscoveryCandidateKind.EXPORT_PACKAGE,
    }:
        return candidate.candidate_id
    if manifest_candidate and manifest_candidate.source_mode == (
        AiSandboxArtifactBrowserSourceMode.REPLAY_EXPORT_PACKAGE.value
    ):
        return manifest_candidate.manifest_candidate_id
    return None


def _related_handoff_package_id(
    candidate: AiSandboxArtifactPathCandidate,
    manifest_candidate: AiSandboxArtifactManifestCandidate | None,
) -> str | None:
    if candidate.candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE:
        return candidate.candidate_id
    if manifest_candidate and manifest_candidate.source_mode == (
        AiSandboxArtifactBrowserSourceMode.REVIEW_HANDOFF_PREVIEW.value
    ):
        return manifest_candidate.manifest_candidate_id
    return None


def _display_name(candidate: AiSandboxArtifactPathCandidate) -> str:
    leaf = candidate.relative_path_label.replace("\\", "/").split("/")[-1]
    kind = candidate.candidate_kind.value if candidate.candidate_kind else "unknown"
    return f"{leaf} ({kind})"


def _build_view_model(
    source_result_id: str,
    items: Sequence[AiSandboxArtifactBrowserItem],
    browser_policy: AiSandboxArtifactBrowserPolicy,
) -> AiSandboxArtifactBrowserViewModel:
    groups = browser_policy.group_items(items)
    view = AiSandboxArtifactBrowserViewModel.build(
        view_id=f"artifact-browser-from-discovery-{source_result_id}",
        items=items,
        groups=groups,
        filters=AiSandboxArtifactBrowserFilter.build(),
        boundary_copy=_BOUNDARY_COPY,
        view_fingerprint="",
        metadata={
            "adapter": "phase22c_discovery_browser",
            "storage": "fingerprint_only",
        },
    )
    return AiSandboxArtifactBrowserViewModel.build(
        view_id=view.view_id,
        items=view.items,
        groups=view.groups,
        filters=view.filters,
        boundary_copy=view.boundary_copy,
        view_fingerprint=browser_policy.compute_view_fingerprint(view),
        metadata=view.metadata,
    )


def _source_roots_for_result(
    discovery_result: AiSandboxArtifactDiscoveryResult,
) -> Mapping[str, AiSandboxArtifactDiscoverySourceRoot]:
    return {
        candidate.source_root_id: _synthetic_source_root(candidate.source_root_id)
        for candidate in discovery_result.candidates
    }


def _synthetic_source_root(source_root_id: str) -> AiSandboxArtifactDiscoverySourceRoot:
    return AiSandboxArtifactDiscoverySourceRoot.build(
        source_root_id=source_root_id,
        source_kind=_source_kind_from_id(source_root_id),
        root_label=f"synthetic-root/{source_root_id}",
        root_fingerprint=f"fp-{source_root_id}",
        allowed_relative_prefixes=(),
        metadata={"adapter": "phase22c_discovery_browser", "storage": "fingerprint_only"},
        no_runtime_read=True,
    )


def _source_kind_from_id(source_root_id: str) -> AiSandboxArtifactDiscoverySourceKind:
    lowered = source_root_id.casefold()
    if "skip-report" in lowered:
        return AiSandboxArtifactDiscoverySourceKind.SKIP_REPORT_DIR
    if "manual-smoke" in lowered:
        return AiSandboxArtifactDiscoverySourceKind.MANUAL_SMOKE_OUTPUT
    if "static-fixture" in lowered:
        return AiSandboxArtifactDiscoverySourceKind.STATIC_FIXTURE
    if "phase" in lowered:
        return AiSandboxArtifactDiscoverySourceKind.PHASE_OUTPUT_DIR
    return AiSandboxArtifactDiscoverySourceKind.LOCAL_MODEL_BASELINE


def _validate_adapter_boundary(
    result: AiSandboxDiscoveryBrowserAdapterResult,
    errors: list[AiSandboxDiscoveryBrowserAdapterViolation],
) -> None:
    checks = (
        (
            not result.no_files_read,
            AiSandboxDiscoveryBrowserAdapterViolationCode.FILES_READ_REJECTED,
            "no_files_read",
        ),
        (
            not result.no_db_read,
            AiSandboxDiscoveryBrowserAdapterViolationCode.DB_READ_REJECTED,
            "no_db_read",
        ),
        (
            not result.no_provider_call,
            AiSandboxDiscoveryBrowserAdapterViolationCode.PROVIDER_CALL_REJECTED,
            "no_provider_call",
        ),
        (
            not result.not_authoritative,
            AiSandboxDiscoveryBrowserAdapterViolationCode.NOT_AUTHORITATIVE_REQUIRED,
            "not_authoritative",
        ),
        (
            result.canonical_state_mutated,
            AiSandboxDiscoveryBrowserAdapterViolationCode.CANONICAL_MUTATION_REJECTED,
            "canonical_state_mutated",
        ),
    )
    for failed, code, field in checks:
        if failed:
            errors.append(_error(code, f"{field} must preserve the adapter boundary.", field))


def _validate_unique_item_ids(
    items: Sequence[AiSandboxArtifactBrowserItem],
    errors: list[AiSandboxDiscoveryBrowserAdapterViolation],
) -> None:
    seen: set[str] = set()
    for item in items:
        if item.item_id in seen:
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.DUPLICATE_BROWSER_ITEM_ID,
                    "Browser item ids must be unique.",
                    "browser_items",
                )
            )
        seen.add(item.item_id)


def _adapter_marker_fields(
    result: AiSandboxDiscoveryBrowserAdapterResult,
) -> tuple[tuple[str, str], ...]:
    return (
        ("source_result_id", result.source_result_id),
        *_metadata_fields("safe_metadata", result.safe_metadata or {}),
    )


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple((f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items())


def _validate_marker_fields(
    fields: Sequence[tuple[str, str]],
    errors: list[AiSandboxDiscoveryBrowserAdapterViolation],
) -> None:
    for field, value in fields:
        lowered = _mask_allowed_boundary_phrases(value.casefold()).replace("\\", "/")
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model/session markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.SECRET_MARKER_REJECTED,
                    "Private or secret markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative/canonical markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review, approve, or table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_marker(lowered):
            errors.append(
                _error(
                    AiSandboxDiscoveryBrowserAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
                    "Production/autonomous markers are forbidden.",
                    field,
                )
            )


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _unsafe_text(f"{key} {value}".casefold())
    }


def _unsafe_text(value: str) -> bool:
    value = _mask_allowed_boundary_phrases(value).replace("\\", "/")
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_marker(value)
    )


def _mask_allowed_boundary_phrases(value: str) -> str:
    masked = value
    for phrase in (
        "no canonical mutation",
        "no review enqueue",
        "no table-loop",
        "no behavior memory update",
        "not authoritative",
        "artifacts only",
        "sandbox only",
        "no db write",
    ):
        masked = masked.replace(phrase, "")
    return masked


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_provider_envelope",
            "raw_model_output",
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
            "canonical state updated",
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
            "review was enqueued",
        )
    )


def _contains_production_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "production_ai_enabled",
            "production ui route enabled",
            "real provider started",
            "autonomous_canonical",
            "canonical_progression",
            "behavior memory updated",
        )
    )


def _error(
    code: AiSandboxDiscoveryBrowserAdapterViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxDiscoveryBrowserAdapterViolation:
    return AiSandboxDiscoveryBrowserAdapterViolation(
        code=code,
        message=message,
        field=field,
    )
