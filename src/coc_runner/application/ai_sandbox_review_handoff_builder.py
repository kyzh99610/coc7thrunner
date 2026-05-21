from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_replay_export_contract import (
    AiSandboxExportPackageManifest,
    stable_fingerprint,
)
from coc_runner.application.ai_sandbox_review_handoff_contract import (
    AiSandboxReviewHandoffCandidateKind,
    AiSandboxReviewHandoffCandidateRef,
    AiSandboxReviewHandoffPackage,
    AiSandboxReviewHandoffPackageKind,
    AiSandboxReviewHandoffPolicy,
    AiSandboxReviewHandoffValidationResult,
)


JsonObject = dict[str, Any]

_MAX_LABEL_LENGTH = 180
_MAX_METADATA_ITEMS = 32
_MAX_METADATA_VALUE_LENGTH = 280


@dataclass(frozen=True)
class AiSandboxReviewHandoffBuildRequest:
    run_id: str
    source_manifest_id: str
    source_history_entry_id: str | None = None
    replay_package_id: str | None = None
    export_package_manifest: AiSandboxExportPackageManifest | None = None
    artifact_ids: tuple[str, ...] = ()
    timeline_event_ids: tuple[str, ...] = ()
    consequence_ids: tuple[str, ...] = ()
    replay_frame_ids: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None
    not_authoritative: bool = True
    canonical_state_mutated: bool = False

    @classmethod
    def build(
        cls,
        *,
        run_id: str,
        source_manifest_id: str,
        source_history_entry_id: str | None = None,
        replay_package_id: str | None = None,
        export_package_manifest: AiSandboxExportPackageManifest | None = None,
        artifact_ids: Sequence[Any] = (),
        timeline_event_ids: Sequence[Any] = (),
        consequence_ids: Sequence[Any] = (),
        replay_frame_ids: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
        not_authoritative: bool = True,
        canonical_state_mutated: bool = False,
    ) -> "AiSandboxReviewHandoffBuildRequest":
        return cls(
            run_id=_normalize_required_text(run_id),
            source_manifest_id=_normalize_required_text(source_manifest_id),
            source_history_entry_id=_normalize_optional_text(source_history_entry_id),
            replay_package_id=_normalize_optional_text(replay_package_id),
            export_package_manifest=export_package_manifest,
            artifact_ids=_normalize_text_tuple(artifact_ids),
            timeline_event_ids=_normalize_text_tuple(timeline_event_ids),
            consequence_ids=_normalize_text_tuple(consequence_ids),
            replay_frame_ids=_normalize_text_tuple(replay_frame_ids),
            metadata=_normalize_metadata(metadata or {}),
            not_authoritative=bool(not_authoritative),
            canonical_state_mutated=bool(canonical_state_mutated),
        )

    def to_payload(self) -> JsonObject:
        return {
            "run_id": self.run_id,
            "source_manifest_id": self.source_manifest_id,
            "source_history_entry_id": self.source_history_entry_id,
            "replay_package_id": self.replay_package_id,
            "export_package_manifest": (
                self.export_package_manifest.to_payload()
                if self.export_package_manifest
                else None
            ),
            "artifact_ids": list(self.artifact_ids),
            "timeline_event_ids": list(self.timeline_event_ids),
            "consequence_ids": list(self.consequence_ids),
            "replay_frame_ids": list(self.replay_frame_ids),
            "metadata": dict(self.metadata or {}),
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
        }


@dataclass(frozen=True)
class AiSandboxReviewHandoffBuildResult:
    handoff_package: AiSandboxReviewHandoffPackage
    validation_result: AiSandboxReviewHandoffValidationResult
    build_fingerprint: str
    safe_metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "handoff_package": self.handoff_package.to_payload(),
            "validation_result": self.validation_result.to_payload(),
            "build_fingerprint": self.build_fingerprint,
            "safe_metadata": dict(self.safe_metadata),
        }


class AiSandboxReviewHandoffBuilder:
    def __init__(self) -> None:
        self._policy = AiSandboxReviewHandoffPolicy()

    def build_candidates(
        self,
        request: AiSandboxReviewHandoffBuildRequest,
    ) -> tuple[AiSandboxReviewHandoffCandidateRef, ...]:
        candidates: list[AiSandboxReviewHandoffCandidateRef] = []
        for index, artifact_id in enumerate(request.artifact_ids):
            candidates.append(
                _candidate(
                    candidate_id=f"handoff-candidate-artifact-{index:04d}",
                    candidate_kind=AiSandboxReviewHandoffCandidateKind.ARTIFACT_REF,
                    artifact_id=artifact_id,
                )
            )
        for index, timeline_event_id in enumerate(request.timeline_event_ids):
            candidates.append(
                _candidate(
                    candidate_id=f"handoff-candidate-timeline-{index:04d}",
                    candidate_kind=AiSandboxReviewHandoffCandidateKind.TIMELINE_EVENT,
                    timeline_event_id=timeline_event_id,
                )
            )
        for index, consequence_id in enumerate(request.consequence_ids):
            candidates.append(
                _candidate(
                    candidate_id=f"handoff-candidate-consequence-{index:04d}",
                    candidate_kind=AiSandboxReviewHandoffCandidateKind.PROPOSED_CONSEQUENCE,
                    consequence_id=consequence_id,
                    risk_level="requires_review",
                )
            )
        for index, replay_frame_id in enumerate(request.replay_frame_ids):
            candidates.append(
                _candidate(
                    candidate_id=f"handoff-candidate-replay-frame-{index:04d}",
                    candidate_kind=AiSandboxReviewHandoffCandidateKind.REPLAY_FRAME,
                    replay_frame_id=replay_frame_id,
                )
            )
        return tuple(candidates)

    def build_package(
        self,
        request: AiSandboxReviewHandoffBuildRequest,
        candidates: Sequence[AiSandboxReviewHandoffCandidateRef],
    ) -> AiSandboxReviewHandoffPackage:
        export_manifest = request.export_package_manifest
        source_history_entry_id = (
            request.source_history_entry_id
            or (export_manifest.source_history_entry_id if export_manifest else None)
        )
        replay_package_id = request.replay_package_id
        if replay_package_id is None and export_manifest and export_manifest.replay_package_ref:
            replay_package_id = export_manifest.replay_package_ref.replay_package_id
        package = AiSandboxReviewHandoffPackage.build(
            package_id=f"handoff-package-{request.run_id}",
            run_id=request.run_id,
            source_manifest_id=request.source_manifest_id,
            source_history_entry_id=source_history_entry_id,
            replay_package_id=replay_package_id,
            export_package_id=export_manifest.export_package_id if export_manifest else None,
            package_kind=AiSandboxReviewHandoffPackageKind.REVIEW_READY_ARTIFACT,
            candidate_refs=tuple(candidates),
            handoff_fingerprint="pending",
            metadata={
                "source": "ai_sandbox_review_handoff_builder",
                "evidence_only": "true",
            },
            requires_human_review=True,
            creates_draft_action=False,
            creates_reviewed_action=False,
            creates_authoritative_action=False,
            review_enqueued=False,
            canonical_state_mutated=False,
            not_authoritative=True,
            db_written=False,
            table_loop_used=False,
            auto_approved=False,
            ignored_outputs_affect_behavior_memory=False,
        )
        return AiSandboxReviewHandoffPackage.build(
            package_id=package.package_id,
            run_id=package.run_id,
            source_manifest_id=package.source_manifest_id,
            source_history_entry_id=package.source_history_entry_id,
            replay_package_id=package.replay_package_id,
            export_package_id=package.export_package_id,
            package_kind=package.package_kind,
            candidate_refs=package.candidate_refs,
            handoff_fingerprint=self._policy.compute_handoff_fingerprint(package),
            metadata=package.metadata,
            requires_human_review=True,
            creates_draft_action=False,
            creates_reviewed_action=False,
            creates_authoritative_action=False,
            review_enqueued=False,
            canonical_state_mutated=False,
            not_authoritative=True,
            db_written=False,
            table_loop_used=False,
            auto_approved=False,
            ignored_outputs_affect_behavior_memory=False,
        )

    def build(
        self,
        request: AiSandboxReviewHandoffBuildRequest,
    ) -> AiSandboxReviewHandoffBuildResult:
        candidates = self.build_candidates(request)
        package = self.build_package(request, candidates)
        validation = self._policy.validate_package(package)
        build_fingerprint = stable_fingerprint(
            {
                "request": request.to_payload(),
                "package": package.to_payload(),
                "validation": validation.to_payload(),
            }
        )
        return AiSandboxReviewHandoffBuildResult(
            handoff_package=package,
            validation_result=validation,
            build_fingerprint=build_fingerprint,
            safe_metadata=dict(validation.sanitized_metadata or {}),
        )


def _candidate(
    *,
    candidate_id: str,
    candidate_kind: AiSandboxReviewHandoffCandidateKind,
    artifact_id: str | None = None,
    timeline_event_id: str | None = None,
    consequence_id: str | None = None,
    replay_frame_id: str | None = None,
    risk_level: str | None = None,
) -> AiSandboxReviewHandoffCandidateRef:
    summary_fingerprint = stable_fingerprint(
        {
            "artifact_id": artifact_id,
            "timeline_event_id": timeline_event_id,
            "consequence_id": consequence_id,
            "replay_frame_id": replay_frame_id,
        }
    )
    return AiSandboxReviewHandoffCandidateRef.build(
        candidate_id=candidate_id,
        candidate_kind=candidate_kind,
        artifact_id=artifact_id,
        timeline_event_id=timeline_event_id,
        consequence_id=consequence_id,
        replay_frame_id=replay_frame_id,
        summary_fingerprint=summary_fingerprint,
        risk_level=risk_level,
        metadata={"source": "ai_sandbox_review_handoff_builder"},
        not_authoritative=True,
        canonical_state_mutated=False,
        evidence_only=True,
        affects_behavior_memory=False,
    )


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
