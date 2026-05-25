from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_artifact_discovery_contract import (
    AiSandboxArtifactDiscoveryCandidateKind,
    AiSandboxArtifactDiscoveryPolicy,
    AiSandboxArtifactDiscoveryRequest,
    AiSandboxArtifactDiscoveryResult,
    AiSandboxArtifactDiscoverySafetyStatus,
    AiSandboxArtifactDiscoverySourceRoot,
    AiSandboxArtifactDiscoveryValidationResult,
    AiSandboxArtifactManifestCandidate,
    AiSandboxArtifactPathCandidate,
    stable_fingerprint,
)


JsonObject = dict[str, Any]


class AiSandboxArtifactDiscoveryRuntimeViolationSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class AiSandboxArtifactDiscoveryRuntimeViolationCode(StrEnum):
    REQUEST_INVALID = "request_invalid"
    ROOT_MISSING = "root_missing"
    ROOT_NOT_DIRECTORY = "root_not_directory"
    ROOT_TRAVERSAL_REJECTED = "root_traversal_rejected"
    ROOT_PRODUCTION_DB_REJECTED = "root_production_db_rejected"
    ROOT_REMOTE_REJECTED = "root_remote_rejected"
    ROOT_SYSTEM_REJECTED = "root_system_rejected"
    CANDIDATE_ESCAPE_REJECTED = "candidate_escape_rejected"
    CANDIDATE_INVALID = "candidate_invalid"
    RESULT_INVALID = "result_invalid"
    MAX_DEPTH_REACHED = "max_depth_reached"
    MAX_FILES_REACHED = "max_files_reached"
    UNSUPPORTED_FILE_WARNING = "unsupported_file_warning"


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryRuntimeConfig:
    max_depth: int = 2
    max_files: int = 100
    include_visual_smoke: bool = True
    include_skipped: bool = True
    allowed_suffixes: tuple[str, ...] = (".json", ".md", ".html", ".png")
    metadata_only: bool = True
    no_db_read: bool = True
    no_provider_call: bool = True
    no_file_body_read: bool = True

    @classmethod
    def build(
        cls,
        *,
        max_depth: int = 2,
        max_files: int = 100,
        include_visual_smoke: bool = True,
        include_skipped: bool = True,
        allowed_suffixes: Sequence[str] = (".json", ".md", ".html", ".png"),
        metadata_only: bool = True,
        no_db_read: bool = True,
        no_provider_call: bool = True,
        no_file_body_read: bool = True,
    ) -> "AiSandboxArtifactDiscoveryRuntimeConfig":
        return cls(
            max_depth=max(0, int(max_depth)),
            max_files=max(0, int(max_files)),
            include_visual_smoke=bool(include_visual_smoke),
            include_skipped=bool(include_skipped),
            allowed_suffixes=tuple(
                _normalize_suffix(suffix) for suffix in allowed_suffixes if str(suffix).strip()
            ),
            metadata_only=bool(metadata_only),
            no_db_read=bool(no_db_read),
            no_provider_call=bool(no_provider_call),
            no_file_body_read=bool(no_file_body_read),
        )

    def to_payload(self) -> JsonObject:
        return {
            "max_depth": self.max_depth,
            "max_files": self.max_files,
            "include_visual_smoke": self.include_visual_smoke,
            "include_skipped": self.include_skipped,
            "allowed_suffixes": list(self.allowed_suffixes),
            "metadata_only": self.metadata_only,
            "no_db_read": self.no_db_read,
            "no_provider_call": self.no_provider_call,
            "no_file_body_read": self.no_file_body_read,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryRuntimeViolation:
    code: AiSandboxArtifactDiscoveryRuntimeViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxArtifactDiscoveryRuntimeViolationSeverity = (
        AiSandboxArtifactDiscoveryRuntimeViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxArtifactDiscoveryRuntimeResult:
    discovery_result: AiSandboxArtifactDiscoveryResult
    runtime_warnings: tuple[AiSandboxArtifactDiscoveryRuntimeViolation, ...]
    runtime_violations: tuple[AiSandboxArtifactDiscoveryRuntimeViolation, ...]
    scanned_root_count: int
    inspected_entry_count: int
    file_body_read: bool = False
    db_read: bool = False
    provider_called: bool = False
    runtime_fingerprint: str = ""

    def to_payload(self) -> JsonObject:
        return {
            "discovery_result": self.discovery_result.to_payload(),
            "runtime_warnings": [warning.to_payload() for warning in self.runtime_warnings],
            "runtime_violations": [
                violation.to_payload() for violation in self.runtime_violations
            ],
            "scanned_root_count": self.scanned_root_count,
            "inspected_entry_count": self.inspected_entry_count,
            "file_body_read": self.file_body_read,
            "db_read": self.db_read,
            "provider_called": self.provider_called,
            "runtime_fingerprint": self.runtime_fingerprint,
        }


@dataclass(frozen=True)
class _ResolvedRoot:
    source_root: AiSandboxArtifactDiscoverySourceRoot
    path: Path


@dataclass(frozen=True)
class _CandidateScan:
    candidate: AiSandboxArtifactPathCandidate | None
    warnings: tuple[AiSandboxArtifactDiscoveryRuntimeViolation, ...] = ()
    violations: tuple[AiSandboxArtifactDiscoveryRuntimeViolation, ...] = ()


class AiSandboxArtifactDiscoveryRuntime:
    def __init__(
        self,
        *,
        policy: AiSandboxArtifactDiscoveryPolicy | None = None,
    ) -> None:
        self._policy = policy or AiSandboxArtifactDiscoveryPolicy()

    def discover(
        self,
        request: AiSandboxArtifactDiscoveryRequest,
        config: AiSandboxArtifactDiscoveryRuntimeConfig | None = None,
    ) -> AiSandboxArtifactDiscoveryRuntimeResult:
        normalized_config = config or AiSandboxArtifactDiscoveryRuntimeConfig.build()
        runtime_warnings: list[AiSandboxArtifactDiscoveryRuntimeViolation] = []
        runtime_violations: list[AiSandboxArtifactDiscoveryRuntimeViolation] = []

        request_validation = self._policy.validate_request(request)
        if not request_validation.is_valid:
            runtime_violations.append(
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.REQUEST_INVALID,
                    "Discovery request must validate before runtime scanning.",
                    "request",
                )
            )

        resolved_roots: list[_ResolvedRoot] = []
        for source_root in request.source_roots:
            root_violations = self.validate_root_path(source_root.root_label)
            if root_violations:
                runtime_violations.extend(root_violations)
                continue
            resolved_path = Path(source_root.root_label).resolve(strict=False)
            resolved_roots.append(_ResolvedRoot(source_root=source_root, path=resolved_path))

        candidates: list[AiSandboxArtifactPathCandidate] = []
        inspected_entry_count = 0
        max_files_reached = False
        for resolved_root in resolved_roots:
            if max_files_reached:
                break
            for entry, depth in self._iter_entries(resolved_root.path, normalized_config.max_depth):
                inspected_entry_count += 1
                if entry.is_dir():
                    if not _is_relative_to(
                        entry.resolve(strict=False),
                        resolved_root.path.resolve(strict=False),
                    ):
                        runtime_violations.append(
                            _violation(
                                AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_ESCAPE_REJECTED,
                                "Directory candidate escaped the explicit source root.",
                                _relative_label(resolved_root.path, entry),
                            )
                        )
                        continue
                    if depth >= normalized_config.max_depth:
                        runtime_warnings.append(
                            _warning(
                                AiSandboxArtifactDiscoveryRuntimeViolationCode.MAX_DEPTH_REACHED,
                                "Maximum discovery depth reached; deeper entries were not scanned.",
                                _relative_label(resolved_root.path, entry),
                            )
                        )
                    continue
                if not entry.is_file():
                    continue
                if len(candidates) >= normalized_config.max_files:
                    runtime_warnings.append(
                        _warning(
                            AiSandboxArtifactDiscoveryRuntimeViolationCode.MAX_FILES_REACHED,
                            "Maximum discovery file count reached; remaining entries were skipped.",
                            _relative_label(resolved_root.path, entry),
                        )
                    )
                    max_files_reached = True
                    break
                scan = self.build_candidate(
                    entry_path=entry,
                    root_path=resolved_root.path,
                    source_root=resolved_root.source_root,
                    config=normalized_config,
                )
                runtime_warnings.extend(scan.warnings)
                runtime_violations.extend(scan.violations)
                if scan.candidate is not None:
                    candidates.append(scan.candidate)

        manifest_candidates = self.build_manifest_candidates(candidates)
        summary = self._policy.build_discovery_summary(request, candidates, manifest_candidates)
        preliminary = AiSandboxArtifactDiscoveryResult.build(
            result_id=f"artifact-discovery-runtime-result-{request.request_id}",
            request_id=request.request_id,
            candidates=candidates,
            manifest_candidates=manifest_candidates,
            summary=summary,
            validation=AiSandboxArtifactDiscoveryValidationResult(
                is_valid=True,
                violations=(),
                sanitized_metadata={"runtime": "phase23b_metadata_only"},
            ),
            result_fingerprint="",
            safe_metadata={
                "runtime": "phase23b_metadata_only",
                "storage": "path_metadata_only",
                "discovery_only": "true",
            },
        )
        validation = self._policy.validate_result(preliminary, request)
        if not validation.is_valid:
            runtime_violations.append(
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.RESULT_INVALID,
                    "Runtime discovery result failed discovery contract validation.",
                    "discovery_result",
                )
            )
        with_validation = AiSandboxArtifactDiscoveryResult.build(
            result_id=preliminary.result_id,
            request_id=preliminary.request_id,
            candidates=preliminary.candidates,
            manifest_candidates=preliminary.manifest_candidates,
            summary=preliminary.summary,
            validation=validation,
            result_fingerprint="",
            safe_metadata=preliminary.safe_metadata,
        )
        discovery_result = AiSandboxArtifactDiscoveryResult.build(
            result_id=with_validation.result_id,
            request_id=with_validation.request_id,
            candidates=with_validation.candidates,
            manifest_candidates=with_validation.manifest_candidates,
            summary=with_validation.summary,
            validation=with_validation.validation,
            result_fingerprint=self._policy.compute_result_fingerprint(with_validation),
            safe_metadata=with_validation.safe_metadata,
        )
        runtime_result = AiSandboxArtifactDiscoveryRuntimeResult(
            discovery_result=discovery_result,
            runtime_warnings=tuple(runtime_warnings),
            runtime_violations=tuple(runtime_violations),
            scanned_root_count=len(resolved_roots),
            inspected_entry_count=inspected_entry_count,
            file_body_read=False,
            db_read=False,
            provider_called=False,
            runtime_fingerprint="",
        )
        return AiSandboxArtifactDiscoveryRuntimeResult(
            discovery_result=runtime_result.discovery_result,
            runtime_warnings=runtime_result.runtime_warnings,
            runtime_violations=runtime_result.runtime_violations,
            scanned_root_count=runtime_result.scanned_root_count,
            inspected_entry_count=runtime_result.inspected_entry_count,
            file_body_read=runtime_result.file_body_read,
            db_read=runtime_result.db_read,
            provider_called=runtime_result.provider_called,
            runtime_fingerprint=self.compute_runtime_fingerprint(runtime_result),
        )

    def validate_root_path(
        self,
        root_label_or_path: str | Path,
    ) -> tuple[AiSandboxArtifactDiscoveryRuntimeViolation, ...]:
        raw_label = str(root_label_or_path).strip()
        normalized = raw_label.replace("\\", "/")
        lowered = normalized.casefold()
        violations: list[AiSandboxArtifactDiscoveryRuntimeViolation] = []
        if not raw_label:
            return (
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_MISSING,
                    "An explicit source root is required.",
                    "source_root.root_label",
                ),
            )
        if "://" in lowered:
            violations.append(
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_REMOTE_REJECTED,
                    "Remote artifact discovery roots are not allowed.",
                    "source_root.root_label",
                )
            )
        if any(part == ".." for part in normalized.split("/")):
            violations.append(
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_TRAVERSAL_REJECTED,
                    "Source roots must not contain path traversal.",
                    "source_root.root_label",
                )
            )
        if "data/coc_runner.db" in lowered:
            violations.append(
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_PRODUCTION_DB_REJECTED,
                    "Production DB paths are not valid discovery roots.",
                    "source_root.root_label",
                )
            )
        if violations:
            return tuple(violations)

        path = Path(raw_label)
        resolved = path.resolve(strict=False)
        if not path.exists():
            return (
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_MISSING,
                    "Explicit source root does not exist.",
                    "source_root.root_label",
                ),
            )
        if not path.is_dir():
            return (
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_NOT_DIRECTORY,
                    "Explicit source root must be a directory.",
                    "source_root.root_label",
                ),
            )
        if _is_system_or_drive_root(resolved):
            return (
                _violation(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.ROOT_SYSTEM_REJECTED,
                    "Home, drive, and global system roots are not valid discovery roots.",
                    "source_root.root_label",
                ),
            )
        return ()

    def classify_candidate(
        self,
        relative_path_label: str,
    ) -> AiSandboxArtifactDiscoveryCandidateKind:
        normalized = relative_path_label.replace("\\", "/")
        name = normalized.rsplit("/", maxsplit=1)[-1].casefold()
        suffix = Path(name).suffix.casefold()
        if "review-handoff" in name or "handoff-package" in name:
            return AiSandboxArtifactDiscoveryCandidateKind.REVIEW_HANDOFF_PACKAGE
        if "replay-package" in name:
            return AiSandboxArtifactDiscoveryCandidateKind.REPLAY_PACKAGE
        if "export-package" in name:
            return AiSandboxArtifactDiscoveryCandidateKind.EXPORT_PACKAGE
        if suffix == ".json":
            if _has_visual_smoke_name(name):
                return AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_JSON
            return AiSandboxArtifactDiscoveryCandidateKind.RUN_JSON
        if suffix == ".md":
            if _has_skip_report_name(name):
                return AiSandboxArtifactDiscoveryCandidateKind.SKIP_REPORT
            if _has_visual_smoke_name(name):
                return AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_MD
            if "run-summary" in name or name == "summary.md" or name.endswith("-summary.md"):
                return AiSandboxArtifactDiscoveryCandidateKind.RUN_SUMMARY
            return AiSandboxArtifactDiscoveryCandidateKind.MARKDOWN_PREVIEW
        if suffix == ".html":
            return AiSandboxArtifactDiscoveryCandidateKind.HTML_REPORT
        if suffix == ".png":
            return AiSandboxArtifactDiscoveryCandidateKind.VISUAL_SMOKE_PNG
        return AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN

    def build_candidate(
        self,
        *,
        entry_path: Path,
        root_path: Path,
        source_root: AiSandboxArtifactDiscoverySourceRoot,
        config: AiSandboxArtifactDiscoveryRuntimeConfig | None = None,
    ) -> _CandidateScan:
        normalized_config = config or AiSandboxArtifactDiscoveryRuntimeConfig.build()
        resolved_entry = entry_path.resolve(strict=False)
        resolved_root = root_path.resolve(strict=False)
        if not _is_relative_to(resolved_entry, resolved_root):
            return _CandidateScan(
                candidate=None,
                violations=(
                    _violation(
                        AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_ESCAPE_REJECTED,
                        "Candidate path escaped the explicit source root.",
                        str(entry_path),
                    ),
                ),
            )

        relative_path_label = _relative_label(resolved_root, resolved_entry)
        candidate_kind = self.classify_candidate(relative_path_label)
        suffix = Path(relative_path_label).suffix.casefold()
        warnings: list[AiSandboxArtifactDiscoveryRuntimeViolation] = []
        if suffix not in normalized_config.allowed_suffixes or (
            candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN
        ):
            warnings.append(
                _warning(
                    AiSandboxArtifactDiscoveryRuntimeViolationCode.UNSUPPORTED_FILE_WARNING,
                    "Unsupported artifact file became an UNKNOWN discovery candidate.",
                    relative_path_label,
                )
            )
            if not normalized_config.include_skipped:
                return _CandidateScan(candidate=None, warnings=tuple(warnings))
            candidate_kind = AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN

        stat_result = entry_path.stat()
        candidate = AiSandboxArtifactPathCandidate.build(
            candidate_id=_candidate_id(source_root.source_root_id, relative_path_label),
            source_root_id=source_root.source_root_id,
            relative_path_label=relative_path_label,
            candidate_kind=candidate_kind,
            path_fingerprint=stable_fingerprint(
                {
                    "source_root_id": source_root.source_root_id,
                    "relative_path_label": relative_path_label,
                    "byte_size": stat_result.st_size,
                    "metadata_only": True,
                }
            ),
            content_fingerprint=None,
            byte_size=stat_result.st_size,
            created_at_label="metadata-only",
            phase_label=_phase_label(relative_path_label),
            metadata={
                "runtime": "phase23b_metadata_only",
                "storage": "path_metadata_only",
                "suffix": suffix or "none",
            },
            not_authoritative=True,
            canonical_state_mutated=False,
            db_written=False,
            review_enqueued=False,
            table_loop_used=False,
            behavior_memory_updated=False,
        )
        validation = self._policy.validate_candidate(candidate, (source_root,))
        if not validation.is_valid:
            return _CandidateScan(
                candidate=candidate,
                warnings=tuple(warnings),
                violations=(
                    _violation(
                        AiSandboxArtifactDiscoveryRuntimeViolationCode.CANDIDATE_INVALID,
                        "Runtime candidate failed discovery contract validation.",
                        relative_path_label,
                    ),
                ),
            )
        return _CandidateScan(candidate=candidate, warnings=tuple(warnings))

    def build_manifest_candidates(
        self,
        candidates: Sequence[AiSandboxArtifactPathCandidate],
    ) -> tuple[AiSandboxArtifactManifestCandidate, ...]:
        grouped: dict[tuple[str, str], list[AiSandboxArtifactPathCandidate]] = {}
        for candidate in candidates:
            grouped.setdefault(
                (candidate.source_root_id, candidate.phase_label or "root"),
                [],
            ).append(candidate)
        manifests: list[AiSandboxArtifactManifestCandidate] = []
        for (source_root_id, phase_label), group_candidates in sorted(grouped.items()):
            candidate_ids = tuple(candidate.candidate_id for candidate in group_candidates)
            inferred_kinds = tuple(
                kind
                for kind in AiSandboxArtifactDiscoveryCandidateKind
                if any(candidate.candidate_kind == kind for candidate in group_candidates)
            )
            safety_status = (
                AiSandboxArtifactDiscoverySafetyStatus.WARNING
                if any(
                    candidate.candidate_kind == AiSandboxArtifactDiscoveryCandidateKind.UNKNOWN
                    for candidate in group_candidates
                )
                else AiSandboxArtifactDiscoverySafetyStatus.SAFE
            )
            manifest_fingerprint = stable_fingerprint(
                {
                    "source_root_id": source_root_id,
                    "phase_label": phase_label,
                    "candidate_ids": candidate_ids,
                    "inferred_kinds": [kind.value for kind in inferred_kinds],
                }
            )
            manifests.append(
                AiSandboxArtifactManifestCandidate.build(
                    manifest_candidate_id=(
                        f"manifest-candidate-{_safe_slug(source_root_id)}-{_safe_slug(phase_label)}"
                    ),
                    run_id=f"runtime-discovery-{_safe_slug(phase_label)}",
                    source_mode="runtime_metadata_only",
                    candidate_ids=candidate_ids,
                    inferred_artifact_kinds=inferred_kinds,
                    safety_status=safety_status,
                    forbidden_marker_count=0,
                    misleading_wording_count=0,
                    manifest_fingerprint=manifest_fingerprint,
                    metadata={
                        "runtime": "phase23b_metadata_only",
                        "storage": "path_metadata_only",
                    },
                    discovery_only=True,
                    not_source_of_truth=True,
                )
            )
        return tuple(manifests)

    def compute_runtime_fingerprint(
        self,
        result: AiSandboxArtifactDiscoveryRuntimeResult,
    ) -> str:
        payload = result.to_payload()
        payload["runtime_fingerprint"] = ""
        return stable_fingerprint(payload)

    def _iter_entries(self, root_path: Path, max_depth: int) -> Iterable[tuple[Path, int]]:
        root_resolved = root_path.resolve(strict=False)
        stack: list[tuple[Path, int]] = [(root_path, 0)]
        while stack:
            directory, depth = stack.pop()
            for entry in sorted(directory.iterdir(), key=lambda item: item.name.casefold()):
                yield entry, depth
                if (
                    entry.is_dir()
                    and depth < max_depth
                    and _is_relative_to(entry.resolve(strict=False), root_resolved)
                ):
                    stack.append((entry, depth + 1))


def _normalize_suffix(suffix: str) -> str:
    normalized = str(suffix).strip().casefold()
    if not normalized:
        return normalized
    return normalized if normalized.startswith(".") else f".{normalized}"


def _relative_label(root_path: Path, candidate_path: Path) -> str:
    try:
        relative = candidate_path.resolve(strict=False).relative_to(root_path.resolve(strict=False))
    except ValueError:
        return candidate_path.name
    return relative.as_posix()


def _is_relative_to(candidate_path: Path, root_path: Path) -> bool:
    try:
        candidate_path.relative_to(root_path)
    except ValueError:
        return False
    return True


def _is_system_or_drive_root(path: Path) -> bool:
    resolved = path.resolve(strict=False)
    home = Path.home().resolve(strict=False)
    if resolved == home:
        return True
    if resolved.parent == resolved:
        return True
    anchor = Path(resolved.anchor).resolve(strict=False) if resolved.anchor else None
    return bool(anchor and resolved == anchor)


def _has_visual_smoke_name(name: str) -> bool:
    return "visual-smoke" in name or "visual_smoke" in name or "smoke" in name


def _has_skip_report_name(name: str) -> bool:
    return (
        "skip-report" in name
        or "skip_report" in name
        or "skipped" in name
        or "-skip." in name
        or "_skip." in name
    )


def _candidate_id(source_root_id: str, relative_path_label: str) -> str:
    slug = _safe_slug(f"{source_root_id}-{relative_path_label}")
    return f"candidate-{slug}-{stable_fingerprint({'path': relative_path_label})[:12]}"


def _phase_label(relative_path_label: str) -> str:
    normalized = relative_path_label.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    return parts[0] if len(parts) > 1 else "root"


def _safe_slug(value: str) -> str:
    return (
        value.strip()
        .replace("\\", "/")
        .replace("/", "-")
        .replace("_", "-")
        .replace(" ", "-")
        .replace(".", "-")
        .casefold()
    )


def _violation(
    code: AiSandboxArtifactDiscoveryRuntimeViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxArtifactDiscoveryRuntimeViolation:
    return AiSandboxArtifactDiscoveryRuntimeViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxArtifactDiscoveryRuntimeViolationSeverity.ERROR,
    )


def _warning(
    code: AiSandboxArtifactDiscoveryRuntimeViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxArtifactDiscoveryRuntimeViolation:
    return AiSandboxArtifactDiscoveryRuntimeViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxArtifactDiscoveryRuntimeViolationSeverity.WARNING,
    )
