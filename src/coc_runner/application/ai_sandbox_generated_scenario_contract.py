from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxGeneratedScenarioRef,
    AiSandboxGeneratedScenarioSource,
)


JsonObject = dict[str, Any]

MAX_GENERATED_SCENARIO_LABEL_LENGTH = 160
MAX_GENERATED_SCENARIO_SUMMARY_LENGTH = 480
MAX_GENERATED_SCENARIO_METADATA_ITEMS = 16
MAX_GENERATED_SCENARIO_METADATA_VALUE_LENGTH = 240


class AiSandboxScenarioVisibility(StrEnum):
    PUBLIC = "public"
    KP_ONLY = "kp_only"
    PLAYER_PRIVATE = "player_private"
    SHARED_DISCOVERY = "shared_discovery"
    HIDDEN = "hidden"


class AiSandboxScenarioElementKind(StrEnum):
    LOCATION = "location"
    NPC = "npc"
    CLUE = "clue"
    RED_HERRING = "red_herring"
    OPENING_SCENE = "opening_scene"
    CONTENT_NOTE = "content_note"


class AiSandboxGeneratedScenarioViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AiSandboxGeneratedScenarioViolationCode(StrEnum):
    MISSING_SCENARIO_ID = "missing_scenario_id"
    MISSING_TITLE = "missing_title"
    MISSING_LANGUAGE = "missing_language"
    MISSING_PUBLIC_PREMISE = "missing_public_premise"
    PUBLIC_PREMISE_FINGERPRINT_MISMATCH = "public_premise_fingerprint_mismatch"
    MISSING_KP_ONLY_TRUTH_FINGERPRINT = "missing_kp_only_truth_fingerprint"
    MISSING_OPENING_SCENE = "missing_opening_scene"
    MISSING_LOCATION = "missing_location"
    MISSING_NPC = "missing_npc"
    MISSING_CLUE = "missing_clue"
    MISSING_CLUE_GRAPH = "missing_clue_graph"
    UNKNOWN_CLUE_ID = "unknown_clue_id"
    UNKNOWN_CORE_CLUE_ID = "unknown_core_clue_id"
    UNKNOWN_SOURCE_LOCATION_ID = "unknown_source_location_id"
    UNKNOWN_RELATED_NPC_ID = "unknown_related_npc_id"
    RED_HERRING_CORE_CLUE = "red_herring_core_clue"
    MISSING_PLAYER_FACING_SEED_FINGERPRINT = "missing_player_facing_seed_fingerprint"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_DB_MARKER_REJECTED = "production_db_marker_rejected"
    UNSAFE_PUBLIC_PREVIEW_MARKER = "unsafe_public_preview_marker"
    UNSAFE_CONTENT_NOTE = "unsafe_content_note"
    RAW_KP_TRUTH_REJECTED = "raw_kp_truth_rejected"


@dataclass(frozen=True)
class AiSandboxScenarioTextRef:
    ref_id: str
    visibility: AiSandboxScenarioVisibility
    text_fingerprint: str
    summary: str
    language: str = "zh-CN"
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        ref_id: str,
        visibility: AiSandboxScenarioVisibility | str,
        text_fingerprint: str,
        summary: str,
        language: str = "zh-CN",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxScenarioTextRef":
        return cls(
            ref_id=_normalize_required_text(ref_id),
            visibility=_coerce_visibility(visibility),
            text_fingerprint=_normalize_required_text(text_fingerprint),
            summary=_normalize_required_text(summary, MAX_GENERATED_SCENARIO_SUMMARY_LENGTH),
            language=_normalize_required_text(language, 32),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "ref_id": self.ref_id,
            "visibility": self.visibility.value,
            "text_fingerprint": self.text_fingerprint,
            "summary": self.summary,
            "language": self.language,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedLocationRef:
    location_id: str
    display_name: str
    public_description_fingerprint: str
    kp_only_notes_fingerprint: str | None = None
    tags: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        location_id: str,
        display_name: str,
        public_description_fingerprint: str,
        kp_only_notes_fingerprint: str | None = None,
        tags: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedLocationRef":
        return cls(
            location_id=_normalize_required_text(location_id),
            display_name=_normalize_required_text(display_name),
            public_description_fingerprint=_normalize_required_text(
                public_description_fingerprint
            ),
            kp_only_notes_fingerprint=_normalize_optional_text(kp_only_notes_fingerprint),
            tags=_normalize_text_tuple(tags),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "location_id": self.location_id,
            "display_name": self.display_name,
            "public_description_fingerprint": self.public_description_fingerprint,
            "kp_only_notes_fingerprint": self.kp_only_notes_fingerprint,
            "tags": list(self.tags),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedNpcRef:
    npc_id: str
    display_name: str
    public_description_fingerprint: str
    kp_only_motivation_fingerprint: str | None = None
    relationship_tags: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        npc_id: str,
        display_name: str,
        public_description_fingerprint: str,
        kp_only_motivation_fingerprint: str | None = None,
        relationship_tags: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedNpcRef":
        return cls(
            npc_id=_normalize_required_text(npc_id),
            display_name=_normalize_required_text(display_name),
            public_description_fingerprint=_normalize_required_text(
                public_description_fingerprint
            ),
            kp_only_motivation_fingerprint=_normalize_optional_text(
                kp_only_motivation_fingerprint
            ),
            relationship_tags=_normalize_text_tuple(relationship_tags),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "npc_id": self.npc_id,
            "display_name": self.display_name,
            "public_description_fingerprint": self.public_description_fingerprint,
            "kp_only_motivation_fingerprint": self.kp_only_motivation_fingerprint,
            "relationship_tags": list(self.relationship_tags),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedClueRef:
    clue_id: str
    display_name: str
    visibility: AiSandboxScenarioVisibility
    discovery_conditions_fingerprint: str
    source_location_ids: tuple[str, ...] = ()
    related_npc_ids: tuple[str, ...] = ()
    public_text_fingerprint: str | None = None
    kp_only_truth_fingerprint: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        clue_id: str,
        display_name: str,
        visibility: AiSandboxScenarioVisibility | str,
        discovery_conditions_fingerprint: str,
        source_location_ids: Sequence[Any] = (),
        related_npc_ids: Sequence[Any] = (),
        public_text_fingerprint: str | None = None,
        kp_only_truth_fingerprint: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedClueRef":
        return cls(
            clue_id=_normalize_required_text(clue_id),
            display_name=_normalize_required_text(display_name),
            visibility=_coerce_visibility(visibility),
            public_text_fingerprint=_normalize_optional_text(public_text_fingerprint),
            kp_only_truth_fingerprint=_normalize_optional_text(kp_only_truth_fingerprint),
            discovery_conditions_fingerprint=_normalize_required_text(
                discovery_conditions_fingerprint
            ),
            source_location_ids=_normalize_text_tuple(source_location_ids),
            related_npc_ids=_normalize_text_tuple(related_npc_ids),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "clue_id": self.clue_id,
            "display_name": self.display_name,
            "visibility": self.visibility.value,
            "public_text_fingerprint": self.public_text_fingerprint,
            "kp_only_truth_fingerprint": self.kp_only_truth_fingerprint,
            "discovery_conditions_fingerprint": self.discovery_conditions_fingerprint,
            "source_location_ids": list(self.source_location_ids),
            "related_npc_ids": list(self.related_npc_ids),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedClueGraphRef:
    graph_id: str
    clue_ids: tuple[str, ...]
    edge_fingerprint: str
    required_core_clue_ids: tuple[str, ...] = ()
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        graph_id: str,
        clue_ids: Sequence[Any],
        edge_fingerprint: str,
        required_core_clue_ids: Sequence[Any] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedClueGraphRef":
        return cls(
            graph_id=_normalize_required_text(graph_id),
            clue_ids=_normalize_text_tuple(clue_ids),
            edge_fingerprint=_normalize_required_text(edge_fingerprint),
            required_core_clue_ids=_normalize_text_tuple(required_core_clue_ids),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "graph_id": self.graph_id,
            "clue_ids": list(self.clue_ids),
            "edge_fingerprint": self.edge_fingerprint,
            "required_core_clue_ids": list(self.required_core_clue_ids),
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioArtifact:
    scenario_id: str
    title: str
    language: str
    public_premise: str
    public_premise_fingerprint: str
    kp_only_truth_fingerprint: str
    opening_scene_ref: AiSandboxScenarioTextRef | None
    location_refs: tuple[AiSandboxGeneratedLocationRef, ...]
    npc_refs: tuple[AiSandboxGeneratedNpcRef, ...]
    clue_refs: tuple[AiSandboxGeneratedClueRef, ...]
    clue_graph_ref: AiSandboxGeneratedClueGraphRef | None
    red_herring_refs: tuple[AiSandboxGeneratedClueRef, ...] = ()
    content_notes: tuple[AiSandboxScenarioTextRef, ...] = ()
    player_facing_seed_fingerprint: str = ""
    generation_profile_id: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        scenario_id: str,
        title: str,
        language: str,
        public_premise: str,
        public_premise_fingerprint: str,
        kp_only_truth_fingerprint: str,
        opening_scene_ref: AiSandboxScenarioTextRef | None,
        location_refs: Sequence[AiSandboxGeneratedLocationRef],
        npc_refs: Sequence[AiSandboxGeneratedNpcRef],
        clue_refs: Sequence[AiSandboxGeneratedClueRef],
        clue_graph_ref: AiSandboxGeneratedClueGraphRef | None,
        red_herring_refs: Sequence[AiSandboxGeneratedClueRef] = (),
        content_notes: Sequence[AiSandboxScenarioTextRef] = (),
        player_facing_seed_fingerprint: str = "",
        generation_profile_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedScenarioArtifact":
        return cls(
            scenario_id=_normalize_required_text(scenario_id),
            title=_normalize_required_text(title),
            language=_normalize_required_text(language, 32),
            public_premise=_normalize_required_text(
                public_premise,
                MAX_GENERATED_SCENARIO_SUMMARY_LENGTH,
            ),
            public_premise_fingerprint=_normalize_required_text(
                public_premise_fingerprint
            ),
            kp_only_truth_fingerprint=_normalize_required_text(kp_only_truth_fingerprint),
            opening_scene_ref=opening_scene_ref,
            location_refs=tuple(location_refs),
            npc_refs=tuple(npc_refs),
            clue_refs=tuple(clue_refs),
            clue_graph_ref=clue_graph_ref,
            red_herring_refs=tuple(red_herring_refs),
            content_notes=tuple(content_notes),
            player_facing_seed_fingerprint=_normalize_required_text(
                player_facing_seed_fingerprint
            ),
            generation_profile_id=_normalize_optional_text(generation_profile_id),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "language": self.language,
            "public_premise": self.public_premise,
            "public_premise_fingerprint": self.public_premise_fingerprint,
            "kp_only_truth_fingerprint": self.kp_only_truth_fingerprint,
            "opening_scene_ref": (
                self.opening_scene_ref.to_payload() if self.opening_scene_ref else None
            ),
            "location_refs": [location.to_payload() for location in self.location_refs],
            "npc_refs": [npc.to_payload() for npc in self.npc_refs],
            "clue_refs": [clue.to_payload() for clue in self.clue_refs],
            "clue_graph_ref": (
                self.clue_graph_ref.to_payload() if self.clue_graph_ref else None
            ),
            "red_herring_refs": [clue.to_payload() for clue in self.red_herring_refs],
            "content_notes": [note.to_payload() for note in self.content_notes],
            "player_facing_seed_fingerprint": self.player_facing_seed_fingerprint,
            "generation_profile_id": self.generation_profile_id,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioPublicPreview:
    scenario_id: str
    title: str
    language: str
    public_premise: str
    opening_scene_summary: str
    public_location_summaries: tuple[str, ...]
    public_npc_summaries: tuple[str, ...]
    public_clue_summaries: tuple[str, ...]
    content_note_summaries: tuple[str, ...]
    metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "language": self.language,
            "public_premise": self.public_premise,
            "opening_scene_summary": self.opening_scene_summary,
            "public_location_summaries": list(self.public_location_summaries),
            "public_npc_summaries": list(self.public_npc_summaries),
            "public_clue_summaries": list(self.public_clue_summaries),
            "content_note_summaries": list(self.content_note_summaries),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioKpPreviewMetadata:
    scenario_id: str
    title: str
    kp_only_truth_fingerprint: str
    hidden_clue_count: int
    core_clue_count: int
    red_herring_count: int
    secret_ref_keys: tuple[str, ...]
    metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "kp_only_truth_fingerprint": self.kp_only_truth_fingerprint,
            "hidden_clue_count": self.hidden_clue_count,
            "core_clue_count": self.core_clue_count,
            "red_herring_count": self.red_herring_count,
            "secret_ref_keys": list(self.secret_ref_keys),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioValidationViolation:
    code: AiSandboxGeneratedScenarioViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxGeneratedScenarioViolationSeverity = (
        AiSandboxGeneratedScenarioViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxGeneratedScenarioValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxGeneratedScenarioValidationViolation, ...]
    warnings: tuple[AiSandboxGeneratedScenarioValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None
    policy_decision: str = "reject"

    @property
    def errors(self) -> tuple[AiSandboxGeneratedScenarioValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
            "policy_decision": self.policy_decision,
        }


class AiSandboxGeneratedScenarioPolicy:
    def validate_artifact(
        self,
        artifact: AiSandboxGeneratedScenarioArtifact,
    ) -> AiSandboxGeneratedScenarioValidationResult:
        errors: list[AiSandboxGeneratedScenarioValidationViolation] = []
        _validate_required_fields(artifact, errors)
        _validate_graph_refs(artifact, errors)
        _validate_red_herring_policy(artifact, errors)
        _validate_public_preview_safety(artifact, errors)
        _validate_forbidden_markers(artifact, errors)
        if errors:
            return AiSandboxGeneratedScenarioValidationResult(
                is_valid=False,
                violations=tuple(errors),
                sanitized_metadata=_sanitized_metadata(artifact.metadata or {}),
                policy_decision="reject",
            )
        return AiSandboxGeneratedScenarioValidationResult(
            is_valid=True,
            violations=(),
            sanitized_metadata=_sanitized_metadata(artifact.metadata or {}),
            policy_decision="allow_generated_scenario_contract",
        )

    def to_public_preview(
        self,
        artifact: AiSandboxGeneratedScenarioArtifact,
    ) -> AiSandboxGeneratedScenarioPublicPreview:
        validation = self.validate_artifact(artifact)
        if not validation.is_valid:
            return AiSandboxGeneratedScenarioPublicPreview(
                scenario_id=artifact.scenario_id,
                title=artifact.title,
                language=artifact.language,
                public_premise="",
                opening_scene_summary="",
                public_location_summaries=(),
                public_npc_summaries=(),
                public_clue_summaries=(),
                content_note_summaries=(),
                metadata=dict(validation.sanitized_metadata or {}),
            )
        public_clues = tuple(
            clue.display_name
            for clue in artifact.clue_refs
            if clue.visibility
            in {
                AiSandboxScenarioVisibility.PUBLIC,
                AiSandboxScenarioVisibility.SHARED_DISCOVERY,
            }
        )
        return AiSandboxGeneratedScenarioPublicPreview(
            scenario_id=artifact.scenario_id,
            title=artifact.title,
            language=artifact.language,
            public_premise=artifact.public_premise,
            opening_scene_summary=(
                artifact.opening_scene_ref.summary if artifact.opening_scene_ref else ""
            ),
            public_location_summaries=tuple(
                location.display_name for location in artifact.location_refs
            ),
            public_npc_summaries=tuple(npc.display_name for npc in artifact.npc_refs),
            public_clue_summaries=public_clues,
            content_note_summaries=tuple(note.summary for note in artifact.content_notes),
            metadata=dict(validation.sanitized_metadata or {}),
        )

    def to_kp_preview_metadata(
        self,
        artifact: AiSandboxGeneratedScenarioArtifact,
    ) -> AiSandboxGeneratedScenarioKpPreviewMetadata:
        validation = self.validate_artifact(artifact)
        hidden_clues = tuple(
            clue
            for clue in (*artifact.clue_refs, *artifact.red_herring_refs)
            if clue.visibility
            in {AiSandboxScenarioVisibility.HIDDEN, AiSandboxScenarioVisibility.KP_ONLY}
        )
        core_ids = (
            tuple(artifact.clue_graph_ref.required_core_clue_ids)
            if artifact.clue_graph_ref
            else ()
        )
        secret_keys = tuple(
            sorted(
                {
                    "kp_only_truth_fingerprint",
                    *[f"clue:{clue.clue_id}" for clue in hidden_clues],
                }
            )
        )
        return AiSandboxGeneratedScenarioKpPreviewMetadata(
            scenario_id=artifact.scenario_id,
            title=artifact.title,
            kp_only_truth_fingerprint=artifact.kp_only_truth_fingerprint,
            hidden_clue_count=len(hidden_clues),
            core_clue_count=len(core_ids),
            red_herring_count=len(artifact.red_herring_refs),
            secret_ref_keys=secret_keys,
            metadata=dict(validation.sanitized_metadata or {}),
        )

    def to_full_auto_scenario_ref(
        self,
        artifact: AiSandboxGeneratedScenarioArtifact,
    ) -> AiSandboxGeneratedScenarioRef:
        return AiSandboxGeneratedScenarioRef.build(
            scenario_id=artifact.scenario_id,
            source=AiSandboxGeneratedScenarioSource.GENERATED,
            title=artifact.title,
            public_premise_fingerprint=artifact.public_premise_fingerprint,
            kp_only_truth_fingerprint=artifact.kp_only_truth_fingerprint,
            clue_graph_fingerprint=(
                artifact.clue_graph_ref.edge_fingerprint
                if artifact.clue_graph_ref
                else ""
            ),
            content_notes_fingerprint=stable_fingerprint(
                {
                    "content_note_fingerprints": [
                        note.text_fingerprint for note in artifact.content_notes
                    ]
                }
            ),
            language=artifact.language,
            generated_by_profile_id=artifact.generation_profile_id,
            metadata={
                "scenario_artifact_fingerprint": stable_fingerprint(artifact.to_payload()),
                "player_facing_seed_fingerprint": artifact.player_facing_seed_fingerprint,
            },
        )


def fingerprint_text(value: str) -> str:
    return stable_fingerprint({"text": value})


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_required_fields(
    artifact: AiSandboxGeneratedScenarioArtifact,
    errors: list[AiSandboxGeneratedScenarioValidationViolation],
) -> None:
    if not artifact.scenario_id:
        errors.append(_error(AiSandboxGeneratedScenarioViolationCode.MISSING_SCENARIO_ID, "scenario_id is required.", "scenario_id"))
    if not artifact.title:
        errors.append(_error(AiSandboxGeneratedScenarioViolationCode.MISSING_TITLE, "title is required.", "title"))
    if not artifact.language:
        errors.append(_error(AiSandboxGeneratedScenarioViolationCode.MISSING_LANGUAGE, "language is required.", "language"))
    if not artifact.public_premise:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_PUBLIC_PREMISE,
                "public_premise is required.",
                "public_premise",
            )
        )
    elif artifact.public_premise_fingerprint != fingerprint_text(artifact.public_premise):
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.PUBLIC_PREMISE_FINGERPRINT_MISMATCH,
                "public_premise_fingerprint must match public_premise.",
                "public_premise_fingerprint",
            )
        )
    if not artifact.kp_only_truth_fingerprint:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_KP_ONLY_TRUTH_FINGERPRINT,
                "kp_only_truth_fingerprint is required.",
                "kp_only_truth_fingerprint",
            )
        )
    if artifact.opening_scene_ref is None:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_OPENING_SCENE,
                "opening_scene_ref is required.",
                "opening_scene_ref",
            )
        )
    if not artifact.location_refs:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_LOCATION,
                "At least one location ref is required.",
                "location_refs",
            )
        )
    if not artifact.npc_refs:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_NPC,
                "At least one NPC ref is required.",
                "npc_refs",
            )
        )
    if not artifact.clue_refs:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_CLUE,
                "At least one clue ref is required.",
                "clue_refs",
            )
        )
    if artifact.clue_graph_ref is None:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_CLUE_GRAPH,
                "clue_graph_ref is required.",
                "clue_graph_ref",
            )
        )
    if not artifact.player_facing_seed_fingerprint:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.MISSING_PLAYER_FACING_SEED_FINGERPRINT,
                "player_facing_seed_fingerprint is required.",
                "player_facing_seed_fingerprint",
            )
        )


def _validate_graph_refs(
    artifact: AiSandboxGeneratedScenarioArtifact,
    errors: list[AiSandboxGeneratedScenarioValidationViolation],
) -> None:
    if artifact.clue_graph_ref is None:
        return
    known_clue_ids = {clue.clue_id for clue in (*artifact.clue_refs, *artifact.red_herring_refs)}
    location_ids = {location.location_id for location in artifact.location_refs}
    npc_ids = {npc.npc_id for npc in artifact.npc_refs}
    for clue_id in artifact.clue_graph_ref.clue_ids:
        if clue_id not in known_clue_ids:
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.UNKNOWN_CLUE_ID,
                    "clue_graph_ref.clue_ids must reference known clue ids.",
                    "clue_graph_ref.clue_ids",
                )
            )
    for clue_id in artifact.clue_graph_ref.required_core_clue_ids:
        if clue_id not in known_clue_ids:
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.UNKNOWN_CORE_CLUE_ID,
                    "required_core_clue_ids must reference known clue ids.",
                    "clue_graph_ref.required_core_clue_ids",
                )
            )
    for clue in (*artifact.clue_refs, *artifact.red_herring_refs):
        for location_id in clue.source_location_ids:
            if location_id not in location_ids:
                errors.append(
                    _error(
                        AiSandboxGeneratedScenarioViolationCode.UNKNOWN_SOURCE_LOCATION_ID,
                        "clue source_location_ids must reference known locations.",
                        f"clue_refs.{clue.clue_id}.source_location_ids",
                    )
                )
        for npc_id in clue.related_npc_ids:
            if npc_id not in npc_ids:
                errors.append(
                    _error(
                        AiSandboxGeneratedScenarioViolationCode.UNKNOWN_RELATED_NPC_ID,
                        "clue related_npc_ids must reference known NPCs.",
                        f"clue_refs.{clue.clue_id}.related_npc_ids",
                    )
                )


def _validate_red_herring_policy(
    artifact: AiSandboxGeneratedScenarioArtifact,
    errors: list[AiSandboxGeneratedScenarioValidationViolation],
) -> None:
    if artifact.clue_graph_ref is None:
        return
    red_herring_ids = {clue.clue_id for clue in artifact.red_herring_refs}
    core_ids = set(artifact.clue_graph_ref.required_core_clue_ids)
    if red_herring_ids & core_ids:
        errors.append(
            _error(
                AiSandboxGeneratedScenarioViolationCode.RED_HERRING_CORE_CLUE,
                "Red herrings cannot be required core clues.",
                "red_herring_refs",
            )
        )


def _validate_public_preview_safety(
    artifact: AiSandboxGeneratedScenarioArtifact,
    errors: list[AiSandboxGeneratedScenarioValidationViolation],
) -> None:
    public_fields: list[tuple[str, str]] = [
        ("public_premise", artifact.public_premise),
    ]
    if artifact.opening_scene_ref is not None:
        public_fields.append(("opening_scene_ref.summary", artifact.opening_scene_ref.summary))
    public_fields.extend(("location.display_name", location.display_name) for location in artifact.location_refs)
    public_fields.extend(("npc.display_name", npc.display_name) for npc in artifact.npc_refs)
    public_fields.extend(
        ("clue.display_name", clue.display_name)
        for clue in artifact.clue_refs
        if clue.visibility in {AiSandboxScenarioVisibility.PUBLIC, AiSandboxScenarioVisibility.SHARED_DISCOVERY}
    )
    public_fields.extend(("content_note.summary", note.summary) for note in artifact.content_notes)
    for field, value in public_fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered) or _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.UNSAFE_PUBLIC_PREVIEW_MARKER,
                    "Public preview material cannot contain raw, hidden, private, or secret markers.",
                    field,
                )
            )
    for note in artifact.content_notes:
        if note.visibility not in {
            AiSandboxScenarioVisibility.PUBLIC,
            AiSandboxScenarioVisibility.SHARED_DISCOVERY,
        }:
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.UNSAFE_CONTENT_NOTE,
                    "Content notes must be public or shared-discovery summaries.",
                    "content_notes",
                )
            )


def _validate_forbidden_markers(
    artifact: AiSandboxGeneratedScenarioArtifact,
    errors: list[AiSandboxGeneratedScenarioValidationViolation],
) -> None:
    fields: list[tuple[str, str]] = [
        ("scenario_id", artifact.scenario_id),
        ("title", artifact.title),
        ("public_premise", artifact.public_premise),
        ("generation_profile_id", artifact.generation_profile_id or ""),
    ]
    fields.extend(_metadata_fields("metadata", artifact.metadata or {}))
    if artifact.opening_scene_ref is not None:
        fields.extend(_text_ref_fields("opening_scene_ref", artifact.opening_scene_ref))
    for location in artifact.location_refs:
        fields.extend(_metadata_fields("location.metadata", location.metadata or {}))
    for npc in artifact.npc_refs:
        fields.extend(_metadata_fields("npc.metadata", npc.metadata or {}))
    for clue in (*artifact.clue_refs, *artifact.red_herring_refs):
        fields.append(("clue.display_name", clue.display_name))
        fields.extend(_metadata_fields("clue.metadata", clue.metadata or {}))
    if artifact.clue_graph_ref is not None:
        fields.extend(_metadata_fields("clue_graph.metadata", artifact.clue_graph_ref.metadata or {}))
    for note in artifact.content_notes:
        fields.extend(_text_ref_fields("content_notes", note))

    for field, value in fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.RAW_MARKER_REJECTED,
                    "Raw context/provider/model markers are forbidden.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.SECRET_MARKER_REJECTED,
                    "Secret/private markers are forbidden.",
                    field,
                )
            )
        if _contains_authoritative_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.AUTHORITATIVE_MARKER_REJECTED,
                    "Authoritative/canonical mutation markers are forbidden.",
                    field,
                )
            )
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
                    "Review enqueue, approve, and table-loop markers are forbidden.",
                    field,
                )
            )
        if _contains_production_db_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.PRODUCTION_DB_MARKER_REJECTED,
                    "Production DB paths are forbidden.",
                    field,
                )
            )
        if _contains_raw_kp_truth_marker(lowered):
            errors.append(
                _error(
                    AiSandboxGeneratedScenarioViolationCode.RAW_KP_TRUTH_REJECTED,
                    "Generated scenario artifact metadata must not contain raw KP-only truth.",
                    field,
                )
            )


def _text_ref_fields(prefix: str, ref: AiSandboxScenarioTextRef) -> list[tuple[str, str]]:
    return [
        (f"{prefix}.summary", ref.summary),
        *_metadata_fields(f"{prefix}.metadata", ref.metadata or {}),
    ]


def _metadata_fields(prefix: str, metadata: Mapping[str, str]) -> list[tuple[str, str]]:
    return [(f"{prefix}.{key}", f"{key} {value}") for key, value in metadata.items()]


def _sanitized_metadata(metadata: Mapping[str, str]) -> Mapping[str, str]:
    return {
        key: value
        for key, value in metadata.items()
        if not _unsafe_metadata_text(f"{key} {value}".lower())
    }


def _unsafe_metadata_text(value: str) -> bool:
    return (
        _contains_raw_marker(value)
        or _contains_secret_marker(value)
        or _contains_authoritative_marker(value)
        or _contains_review_or_table_loop_marker(value)
        or _contains_production_db_marker(value)
        or _contains_raw_kp_truth_marker(value)
    )


def _contains_raw_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw provider body",
            "raw_provider_envelope",
            "raw_model_output",
            "session_json",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker.lower() in value
        for marker in (
            "AI_PLAYER_SECRET_MARKER",
            "private_notes",
            "secret_state_refs",
            "hidden clue",
            "hidden clues",
            "hidden fact",
            "hidden facts",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "authoritative_apply",
            "canonical mutation",
            "canonical import",
            "canonical_state_mutated=true",
            "mutate_state",
            "autonomous campaign",
            "production ai enabled",
        )
    )


def _contains_review_or_table_loop_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "enqueue_review",
            "approve_action",
            "table_loop",
            "table-loop",
        )
    )


def _contains_production_db_marker(value: str) -> bool:
    normalized = value.replace("\\", "/")
    return "data/coc_runner.db" in normalized


def _contains_raw_kp_truth_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_kp_truth",
            "kp_only_truth_body",
            "kp-only truth body",
        )
    )


def _normalize_required_text(
    value: Any,
    max_length: int = MAX_GENERATED_SCENARIO_LABEL_LENGTH,
) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(
    value: Any,
    max_length: int = MAX_GENERATED_SCENARIO_LABEL_LENGTH,
) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_text_tuple(
    values: Sequence[Any],
    max_length: int = MAX_GENERATED_SCENARIO_LABEL_LENGTH,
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
    for key, value in list(metadata.items())[:MAX_GENERATED_SCENARIO_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:MAX_GENERATED_SCENARIO_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[
            :MAX_GENERATED_SCENARIO_METADATA_VALUE_LENGTH
        ]
    return normalized


def _coerce_visibility(
    value: AiSandboxScenarioVisibility | str,
) -> AiSandboxScenarioVisibility:
    return value if isinstance(value, AiSandboxScenarioVisibility) else AiSandboxScenarioVisibility(str(value))


def _error(
    code: AiSandboxGeneratedScenarioViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxGeneratedScenarioValidationViolation:
    return AiSandboxGeneratedScenarioValidationViolation(
        code=code,
        message=message,
        field=field,
    )
