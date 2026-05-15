from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoActorPlan,
    AiSandboxFullAutoModelProfileRef,
    AiSandboxGeneratedPartyRef,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

MAX_GENERATED_PARTY_LABEL_LENGTH = 160
MAX_GENERATED_PARTY_METADATA_ITEMS = 16
MAX_GENERATED_PARTY_METADATA_VALUE_LENGTH = 240
MIN_GENERATED_INVESTIGATORS = 2
MAX_GENERATED_INVESTIGATORS = 4


class AiSandboxGeneratedActorRole(StrEnum):
    KP = "kp"
    INVESTIGATOR = "investigator"


class AiSandboxGeneratedActorVisibilityScope(StrEnum):
    PUBLIC = "public"
    ACTOR_PRIVATE = "actor_private"
    KP_ONLY = "kp_only"
    RUN_METADATA = "run_metadata"


class AiSandboxGeneratedPartyViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class AiSandboxGeneratedPartyViolationCode(StrEnum):
    MISSING_PARTY_ID = "missing_party_id"
    MISSING_LANGUAGE = "missing_language"
    INVALID_INVESTIGATOR_COUNT = "invalid_investigator_count"
    DUPLICATE_ACTOR_ID = "duplicate_actor_id"
    KP_ACTOR_DUPLICATED = "kp_actor_duplicated"
    MISSING_ACTOR_ID = "missing_actor_id"
    MISSING_DISPLAY_NAME = "missing_display_name"
    MISSING_PUBLIC_BACKGROUND_FINGERPRINT = "missing_public_background_fingerprint"
    MISSING_PRIVATE_BACKGROUND_FINGERPRINT = "missing_private_background_fingerprint"
    MISSING_MOTIVATION_FINGERPRINT = "missing_motivation_fingerprint"
    MISSING_MODEL_BINDING_ID = "missing_model_binding_id"
    MODEL_BINDING_NOT_FOUND = "model_binding_not_found"
    CREDENTIAL_MARKER_REJECTED = "credential_marker_rejected"
    RAW_MARKER_REJECTED = "raw_marker_rejected"
    SECRET_MARKER_REJECTED = "secret_marker_rejected"
    AUTHORITATIVE_MARKER_REJECTED = "authoritative_marker_rejected"
    REVIEW_OR_TABLE_LOOP_MARKER_REJECTED = "review_or_table_loop_marker_rejected"
    PRODUCTION_DB_MARKER_REJECTED = "production_db_marker_rejected"
    MISSING_PARTY_PUBLIC_SUMMARY_FINGERPRINT = "missing_party_public_summary_fingerprint"
    MISSING_PARTY_PRIVATE_SUMMARY_FINGERPRINT = "missing_party_private_summary_fingerprint"
    UNKNOWN_PLAYER_ACTOR = "unknown_player_actor"


@dataclass(frozen=True)
class AiSandboxGeneratedModelBindingRef:
    binding_id: str
    model_profile_id: str
    provider_kind: str
    model_name_fingerprint: str
    temperature_profile: str | None = None
    max_output_tokens: int | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        binding_id: str,
        model_profile_id: str,
        provider_kind: str,
        model_name_fingerprint: str,
        temperature_profile: str | None = None,
        max_output_tokens: int | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedModelBindingRef":
        return cls(
            binding_id=_normalize_required_text(binding_id),
            model_profile_id=_normalize_required_text(model_profile_id),
            provider_kind=_normalize_required_text(provider_kind),
            model_name_fingerprint=_normalize_required_text(model_name_fingerprint),
            temperature_profile=_normalize_optional_text(temperature_profile),
            max_output_tokens=int(max_output_tokens) if max_output_tokens is not None else None,
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "binding_id": self.binding_id,
            "model_profile_id": self.model_profile_id,
            "provider_kind": self.provider_kind,
            "model_name_fingerprint": self.model_name_fingerprint,
            "temperature_profile": self.temperature_profile,
            "max_output_tokens": self.max_output_tokens,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedKpProfileRef:
    actor_id: str
    display_name: str
    public_style_fingerprint: str
    kp_only_style_fingerprint: str
    model_binding_id: str
    language: str = "zh-CN"
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        display_name: str,
        public_style_fingerprint: str,
        kp_only_style_fingerprint: str,
        model_binding_id: str,
        language: str = "zh-CN",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedKpProfileRef":
        return cls(
            actor_id=_normalize_required_text(actor_id),
            display_name=_normalize_required_text(display_name),
            public_style_fingerprint=_normalize_required_text(public_style_fingerprint),
            kp_only_style_fingerprint=_normalize_required_text(kp_only_style_fingerprint),
            model_binding_id=_normalize_required_text(model_binding_id),
            language=_normalize_required_text(language, 32),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "public_style_fingerprint": self.public_style_fingerprint,
            "kp_only_style_fingerprint": self.kp_only_style_fingerprint,
            "model_binding_id": self.model_binding_id,
            "language": self.language,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedInvestigatorProfileRef:
    actor_id: str
    display_name: str
    archetype: str
    occupation: str
    public_background_fingerprint: str
    private_background_fingerprint: str
    motivation_fingerprint: str
    model_binding_id: str
    risk_tolerance: str | None = None
    social_style: str | None = None
    investigation_style: str | None = None
    skill_focus_tags: tuple[str, ...] = ()
    relationship_hook_fingerprint: str | None = None
    language: str = "zh-CN"
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        display_name: str,
        archetype: str,
        occupation: str,
        public_background_fingerprint: str,
        private_background_fingerprint: str,
        motivation_fingerprint: str,
        model_binding_id: str,
        risk_tolerance: str | None = None,
        social_style: str | None = None,
        investigation_style: str | None = None,
        skill_focus_tags: Sequence[Any] = (),
        relationship_hook_fingerprint: str | None = None,
        language: str = "zh-CN",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedInvestigatorProfileRef":
        return cls(
            actor_id=_normalize_required_text(actor_id),
            display_name=_normalize_required_text(display_name),
            archetype=_normalize_required_text(archetype),
            occupation=_normalize_required_text(occupation),
            public_background_fingerprint=_normalize_required_text(
                public_background_fingerprint
            ),
            private_background_fingerprint=_normalize_required_text(
                private_background_fingerprint
            ),
            motivation_fingerprint=_normalize_required_text(motivation_fingerprint),
            model_binding_id=_normalize_required_text(model_binding_id),
            risk_tolerance=_normalize_optional_text(risk_tolerance),
            social_style=_normalize_optional_text(social_style),
            investigation_style=_normalize_optional_text(investigation_style),
            skill_focus_tags=_normalize_text_tuple(skill_focus_tags),
            relationship_hook_fingerprint=_normalize_optional_text(
                relationship_hook_fingerprint
            ),
            language=_normalize_required_text(language, 32),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "archetype": self.archetype,
            "occupation": self.occupation,
            "public_background_fingerprint": self.public_background_fingerprint,
            "private_background_fingerprint": self.private_background_fingerprint,
            "motivation_fingerprint": self.motivation_fingerprint,
            "risk_tolerance": self.risk_tolerance,
            "social_style": self.social_style,
            "investigation_style": self.investigation_style,
            "skill_focus_tags": list(self.skill_focus_tags),
            "relationship_hook_fingerprint": self.relationship_hook_fingerprint,
            "model_binding_id": self.model_binding_id,
            "language": self.language,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyArtifact:
    party_id: str
    language: str
    kp_profile: AiSandboxGeneratedKpProfileRef | None
    investigator_profiles: tuple[AiSandboxGeneratedInvestigatorProfileRef, ...]
    model_bindings: tuple[AiSandboxGeneratedModelBindingRef, ...]
    party_public_summary_fingerprint: str
    party_private_summary_fingerprint: str
    generation_profile_id: str | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        party_id: str,
        language: str,
        kp_profile: AiSandboxGeneratedKpProfileRef | None,
        investigator_profiles: Sequence[AiSandboxGeneratedInvestigatorProfileRef],
        model_bindings: Sequence[AiSandboxGeneratedModelBindingRef],
        party_public_summary_fingerprint: str,
        party_private_summary_fingerprint: str,
        generation_profile_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxGeneratedPartyArtifact":
        return cls(
            party_id=_normalize_required_text(party_id),
            language=_normalize_required_text(language, 32),
            kp_profile=kp_profile,
            investigator_profiles=tuple(investigator_profiles),
            model_bindings=tuple(model_bindings),
            party_public_summary_fingerprint=_normalize_required_text(
                party_public_summary_fingerprint
            ),
            party_private_summary_fingerprint=_normalize_required_text(
                party_private_summary_fingerprint
            ),
            generation_profile_id=_normalize_optional_text(generation_profile_id),
            metadata=_normalize_metadata(metadata or {}),
        )

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "language": self.language,
            "kp_profile": self.kp_profile.to_payload() if self.kp_profile else None,
            "investigator_profiles": [
                investigator.to_payload() for investigator in self.investigator_profiles
            ],
            "model_bindings": [binding.to_payload() for binding in self.model_bindings],
            "party_public_summary_fingerprint": self.party_public_summary_fingerprint,
            "party_private_summary_fingerprint": self.party_private_summary_fingerprint,
            "generation_profile_id": self.generation_profile_id,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyPublicPreview:
    party_id: str
    language: str
    kp_display_name: str
    investigator_public_summaries: tuple[Mapping[str, str], ...]
    model_profile_summary_keys: tuple[str, ...]
    metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "language": self.language,
            "kp_display_name": self.kp_display_name,
            "investigator_public_summaries": [
                dict(summary) for summary in self.investigator_public_summaries
            ],
            "model_profile_summary_keys": list(self.model_profile_summary_keys),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyKpPreviewMetadata:
    party_id: str
    kp_actor_id: str
    investigator_count: int
    actor_ids: tuple[str, ...]
    private_profile_fingerprint_keys: tuple[str, ...]
    model_binding_keys: tuple[str, ...]
    metadata: Mapping[str, str]

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "kp_actor_id": self.kp_actor_id,
            "investigator_count": self.investigator_count,
            "actor_ids": list(self.actor_ids),
            "private_profile_fingerprint_keys": list(self.private_profile_fingerprint_keys),
            "model_binding_keys": list(self.model_binding_keys),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPlayerPrivatePreviewMetadata:
    party_id: str
    actor_id: str
    private_background_fingerprint: str | None
    motivation_fingerprint: str | None
    relationship_hook_fingerprint: str | None = None
    metadata: Mapping[str, str] | None = None
    is_found: bool = True
    error_code: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "actor_id": self.actor_id,
            "private_background_fingerprint": self.private_background_fingerprint,
            "motivation_fingerprint": self.motivation_fingerprint,
            "relationship_hook_fingerprint": self.relationship_hook_fingerprint,
            "metadata": dict(self.metadata or {}),
            "is_found": self.is_found,
            "error_code": self.error_code,
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyValidationViolation:
    code: AiSandboxGeneratedPartyViolationCode
    message: str
    field: str | None = None
    severity: AiSandboxGeneratedPartyViolationSeverity = (
        AiSandboxGeneratedPartyViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxGeneratedPartyValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxGeneratedPartyValidationViolation, ...]
    warnings: tuple[AiSandboxGeneratedPartyValidationViolation, ...] = ()
    sanitized_metadata: Mapping[str, str] | None = None
    policy_decision: str = "reject"

    @property
    def errors(self) -> tuple[AiSandboxGeneratedPartyValidationViolation, ...]:
        return self.violations

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
            "policy_decision": self.policy_decision,
        }


class AiSandboxGeneratedPartyPolicy:
    def validate_artifact(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> AiSandboxGeneratedPartyValidationResult:
        errors: list[AiSandboxGeneratedPartyValidationViolation] = []
        _validate_required_fields(artifact, errors)
        _validate_actor_policy(artifact, errors)
        _validate_model_bindings(artifact, errors)
        _validate_forbidden_markers(artifact, errors)
        if errors:
            return AiSandboxGeneratedPartyValidationResult(
                is_valid=False,
                violations=tuple(errors),
                sanitized_metadata=_sanitized_metadata(artifact.metadata or {}),
                policy_decision="reject",
            )
        return AiSandboxGeneratedPartyValidationResult(
            is_valid=True,
            violations=(),
            sanitized_metadata=_sanitized_metadata(artifact.metadata or {}),
            policy_decision="allow_generated_party_contract",
        )

    def to_public_preview(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> AiSandboxGeneratedPartyPublicPreview:
        validation = self.validate_artifact(artifact)
        if not validation.is_valid:
            return AiSandboxGeneratedPartyPublicPreview(
                party_id=artifact.party_id,
                language=artifact.language,
                kp_display_name="",
                investigator_public_summaries=(),
                model_profile_summary_keys=(),
                metadata=dict(validation.sanitized_metadata or {}),
            )
        return AiSandboxGeneratedPartyPublicPreview(
            party_id=artifact.party_id,
            language=artifact.language,
            kp_display_name=artifact.kp_profile.display_name if artifact.kp_profile else "",
            investigator_public_summaries=tuple(
                {
                    "actor_id": profile.actor_id,
                    "display_name": profile.display_name,
                    "archetype": profile.archetype,
                    "occupation": profile.occupation,
                    "risk_tolerance": profile.risk_tolerance or "",
                    "social_style": profile.social_style or "",
                    "investigation_style": profile.investigation_style or "",
                    "public_background_fingerprint": profile.public_background_fingerprint,
                    "model_binding_id": profile.model_binding_id,
                }
                for profile in artifact.investigator_profiles
            ),
            model_profile_summary_keys=tuple(
                binding.model_profile_id for binding in artifact.model_bindings
            ),
            metadata=dict(validation.sanitized_metadata or {}),
        )

    def to_kp_preview_metadata(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> AiSandboxGeneratedPartyKpPreviewMetadata:
        validation = self.validate_artifact(artifact)
        return AiSandboxGeneratedPartyKpPreviewMetadata(
            party_id=artifact.party_id,
            kp_actor_id=artifact.kp_profile.actor_id if artifact.kp_profile else "",
            investigator_count=len(artifact.investigator_profiles),
            actor_ids=tuple(profile.actor_id for profile in artifact.investigator_profiles),
            private_profile_fingerprint_keys=tuple(
                f"{profile.actor_id}:private_background_fingerprint"
                for profile in artifact.investigator_profiles
            ),
            model_binding_keys=tuple(binding.binding_id for binding in artifact.model_bindings),
            metadata=dict(validation.sanitized_metadata or {}),
        )

    def to_player_private_preview_metadata(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
        actor_id: str,
    ) -> AiSandboxGeneratedPlayerPrivatePreviewMetadata:
        normalized_actor_id = _normalize_required_text(actor_id)
        for profile in artifact.investigator_profiles:
            if profile.actor_id == normalized_actor_id:
                return AiSandboxGeneratedPlayerPrivatePreviewMetadata(
                    party_id=artifact.party_id,
                    actor_id=profile.actor_id,
                    private_background_fingerprint=profile.private_background_fingerprint,
                    motivation_fingerprint=profile.motivation_fingerprint,
                    relationship_hook_fingerprint=profile.relationship_hook_fingerprint,
                    metadata={"scope": "actor_private"},
                )
        return AiSandboxGeneratedPlayerPrivatePreviewMetadata(
            party_id=artifact.party_id,
            actor_id=normalized_actor_id,
            private_background_fingerprint=None,
            motivation_fingerprint=None,
            relationship_hook_fingerprint=None,
            metadata={"scope": "actor_private", "status": "not_found"},
            is_found=False,
            error_code=AiSandboxGeneratedPartyViolationCode.UNKNOWN_PLAYER_ACTOR.value,
        )

    def to_full_auto_party_ref(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> AiSandboxGeneratedPartyRef:
        actor_ids = tuple(profile.actor_id for profile in artifact.investigator_profiles)
        return AiSandboxGeneratedPartyRef.build(
            party_id=artifact.party_id,
            investigator_count=len(artifact.investigator_profiles),
            actor_ids=actor_ids,
            public_profiles_fingerprint=artifact.party_public_summary_fingerprint,
            private_profiles_fingerprint=artifact.party_private_summary_fingerprint,
            model_profile_fingerprints={
                profile.actor_id: _model_fingerprint_for(artifact, profile.model_binding_id)
                for profile in artifact.investigator_profiles
            },
            metadata={
                "party_artifact_fingerprint": stable_fingerprint(artifact.to_payload()),
                "generation_profile_id": artifact.generation_profile_id or "",
            },
        )

    def to_full_auto_actor_plans(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> tuple[AiSandboxFullAutoActorPlan, ...]:
        actors: list[AiSandboxFullAutoActorPlan] = []
        if artifact.kp_profile is not None:
            actors.append(
                AiSandboxFullAutoActorPlan.build(
                    actor_id=artifact.kp_profile.actor_id,
                    display_name=artifact.kp_profile.display_name,
                    role=AiSandboxActorRole.KEEPER,
                    order=0,
                    model_profile_id=_profile_id_for_binding(
                        artifact,
                        artifact.kp_profile.model_binding_id,
                    ),
                    public_profile_fingerprint=artifact.kp_profile.public_style_fingerprint,
                    private_profile_fingerprint=artifact.kp_profile.kp_only_style_fingerprint,
                    visibility_scope=AiSandboxGeneratedActorVisibilityScope.KP_ONLY.value,
                    is_ai_controlled=True,
                    metadata={"source": "generated_party_contract"},
                )
            )
        for order, profile in enumerate(artifact.investigator_profiles, start=1):
            actors.append(
                AiSandboxFullAutoActorPlan.build(
                    actor_id=profile.actor_id,
                    display_name=profile.display_name,
                    role=AiSandboxActorRole.PLAYER,
                    order=order,
                    model_profile_id=_profile_id_for_binding(artifact, profile.model_binding_id),
                    public_profile_fingerprint=profile.public_background_fingerprint,
                    private_profile_fingerprint=profile.private_background_fingerprint,
                    visibility_scope=AiSandboxGeneratedActorVisibilityScope.ACTOR_PRIVATE.value,
                    is_ai_controlled=True,
                    metadata={"source": "generated_party_contract"},
                )
            )
        return tuple(actors)

    def to_full_auto_model_profile_refs(
        self,
        artifact: AiSandboxGeneratedPartyArtifact,
    ) -> tuple[AiSandboxFullAutoModelProfileRef, ...]:
        return tuple(
            AiSandboxFullAutoModelProfileRef.build(
                profile_id=binding.model_profile_id,
                provider_kind=binding.provider_kind,
                endpoint_ref=binding.binding_id,
                model_name_fingerprint=binding.model_name_fingerprint,
                temperature_profile=binding.temperature_profile,
                max_output_tokens=binding.max_output_tokens,
                metadata={"source_binding_id": binding.binding_id},
            )
            for binding in artifact.model_bindings
        )


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _validate_required_fields(
    artifact: AiSandboxGeneratedPartyArtifact,
    errors: list[AiSandboxGeneratedPartyValidationViolation],
) -> None:
    if not artifact.party_id:
        errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_PARTY_ID, "party_id is required.", "party_id"))
    if not artifact.language:
        errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_LANGUAGE, "language is required.", "language"))
    if not artifact.party_public_summary_fingerprint:
        errors.append(
            _error(
                AiSandboxGeneratedPartyViolationCode.MISSING_PARTY_PUBLIC_SUMMARY_FINGERPRINT,
                "party_public_summary_fingerprint is required.",
                "party_public_summary_fingerprint",
            )
        )
    if not artifact.party_private_summary_fingerprint:
        errors.append(
            _error(
                AiSandboxGeneratedPartyViolationCode.MISSING_PARTY_PRIVATE_SUMMARY_FINGERPRINT,
                "party_private_summary_fingerprint is required.",
                "party_private_summary_fingerprint",
            )
        )


def _validate_actor_policy(
    artifact: AiSandboxGeneratedPartyArtifact,
    errors: list[AiSandboxGeneratedPartyValidationViolation],
) -> None:
    if artifact.kp_profile is None:
        errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_ACTOR_ID, "KP profile is required.", "kp_profile"))
    investigator_count = len(artifact.investigator_profiles)
    if investigator_count < MIN_GENERATED_INVESTIGATORS or investigator_count > MAX_GENERATED_INVESTIGATORS:
        errors.append(
            _error(
                AiSandboxGeneratedPartyViolationCode.INVALID_INVESTIGATOR_COUNT,
                "Generated party requires 2-4 AI PL investigators.",
                "investigator_profiles",
            )
        )
    actor_ids: set[str] = set()
    if artifact.kp_profile is not None:
        if not artifact.kp_profile.actor_id:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_ACTOR_ID, "KP actor_id is required.", "kp_profile.actor_id"))
        if not artifact.kp_profile.display_name:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_DISPLAY_NAME, "KP display_name is required.", "kp_profile.display_name"))
        if not artifact.kp_profile.model_binding_id:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_MODEL_BINDING_ID, "KP model_binding_id is required.", "kp_profile.model_binding_id"))
        actor_ids.add(artifact.kp_profile.actor_id)

    seen_investigators: set[str] = set()
    for index, profile in enumerate(artifact.investigator_profiles):
        field = f"investigator_profiles.{index}"
        if not profile.actor_id:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_ACTOR_ID, "investigator actor_id is required.", f"{field}.actor_id"))
        if not profile.display_name:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_DISPLAY_NAME, "investigator display_name is required.", f"{field}.display_name"))
        if not profile.public_background_fingerprint:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_PUBLIC_BACKGROUND_FINGERPRINT, "public_background_fingerprint is required.", f"{field}.public_background_fingerprint"))
        if not profile.private_background_fingerprint:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_PRIVATE_BACKGROUND_FINGERPRINT, "private_background_fingerprint is required.", f"{field}.private_background_fingerprint"))
        if not profile.motivation_fingerprint:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_MOTIVATION_FINGERPRINT, "motivation_fingerprint is required.", f"{field}.motivation_fingerprint"))
        if not profile.model_binding_id:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.MISSING_MODEL_BINDING_ID, "model_binding_id is required.", f"{field}.model_binding_id"))
        if profile.actor_id in seen_investigators:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.DUPLICATE_ACTOR_ID, "investigator actor ids must be unique.", field))
        seen_investigators.add(profile.actor_id)
        if profile.actor_id in actor_ids:
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.KP_ACTOR_DUPLICATED, "KP actor id cannot be reused by an investigator.", field))
        actor_ids.add(profile.actor_id)


def _validate_model_bindings(
    artifact: AiSandboxGeneratedPartyArtifact,
    errors: list[AiSandboxGeneratedPartyValidationViolation],
) -> None:
    binding_ids = {binding.binding_id for binding in artifact.model_bindings}
    used_ids: list[tuple[str, str]] = []
    if artifact.kp_profile is not None:
        used_ids.append(("kp_profile.model_binding_id", artifact.kp_profile.model_binding_id))
    used_ids.extend(
        (f"investigator_profiles.{profile.actor_id}.model_binding_id", profile.model_binding_id)
        for profile in artifact.investigator_profiles
    )
    for field, binding_id in used_ids:
        if binding_id and binding_id not in binding_ids:
            errors.append(
                _error(
                    AiSandboxGeneratedPartyViolationCode.MODEL_BINDING_NOT_FOUND,
                    "model_binding_id must reference an existing binding.",
                    field,
                )
            )
    for binding in artifact.model_bindings:
        _validate_model_metadata(binding.metadata or {}, errors)


def _validate_model_metadata(
    metadata: Mapping[str, str],
    errors: list[AiSandboxGeneratedPartyValidationViolation],
) -> None:
    for key, value in metadata.items():
        combined = f"{key} {value}".lower()
        if any(
            marker in combined
            for marker in (
                "api_key",
                "api key",
                "bearer ",
                "authorization",
                "secret_key",
                "raw_endpoint_secret",
                "raw endpoint secret",
            )
        ):
            errors.append(
                _error(
                    AiSandboxGeneratedPartyViolationCode.CREDENTIAL_MARKER_REJECTED,
                    "Model binding metadata must not store credentials or raw endpoint secrets.",
                    f"model_bindings.metadata.{key}",
                )
            )


def _validate_forbidden_markers(
    artifact: AiSandboxGeneratedPartyArtifact,
    errors: list[AiSandboxGeneratedPartyValidationViolation],
) -> None:
    fields: list[tuple[str, str]] = [
        ("party_id", artifact.party_id),
        ("language", artifact.language),
        ("generation_profile_id", artifact.generation_profile_id or ""),
    ]
    fields.extend(_metadata_fields("metadata", artifact.metadata or {}))
    if artifact.kp_profile is not None:
        fields.append(("kp_profile.display_name", artifact.kp_profile.display_name))
        fields.extend(_metadata_fields("kp_profile.metadata", artifact.kp_profile.metadata or {}))
    for profile in artifact.investigator_profiles:
        fields.append(("investigator.display_name", profile.display_name))
        fields.append(("investigator.archetype", profile.archetype))
        fields.append(("investigator.occupation", profile.occupation))
        fields.extend(_metadata_fields("investigator.metadata", profile.metadata or {}))
    for binding in artifact.model_bindings:
        fields.extend(_metadata_fields("model_binding.metadata", binding.metadata or {}))

    for field, value in fields:
        lowered = value.lower()
        if _contains_raw_marker(lowered):
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.RAW_MARKER_REJECTED, "Raw provider/model/context markers are forbidden.", field))
        if _contains_secret_marker(lowered):
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.SECRET_MARKER_REJECTED, "Secret/private markers are forbidden.", field))
        if _contains_authoritative_marker(lowered):
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.AUTHORITATIVE_MARKER_REJECTED, "Authoritative/canonical mutation markers are forbidden.", field))
        if _contains_review_or_table_loop_marker(lowered):
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED, "Review enqueue, approve, and table-loop markers are forbidden.", field))
        if _contains_production_db_marker(lowered):
            errors.append(_error(AiSandboxGeneratedPartyViolationCode.PRODUCTION_DB_MARKER_REJECTED, "Production DB paths are forbidden.", field))


def _model_fingerprint_for(
    artifact: AiSandboxGeneratedPartyArtifact,
    binding_id: str,
) -> str:
    for binding in artifact.model_bindings:
        if binding.binding_id == binding_id:
            return binding.model_name_fingerprint
    return ""


def _profile_id_for_binding(
    artifact: AiSandboxGeneratedPartyArtifact,
    binding_id: str,
) -> str:
    for binding in artifact.model_bindings:
        if binding.binding_id == binding_id:
            return binding.model_profile_id
    return binding_id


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
            "raw private background",
            "kp-only notes",
            "kp_only_notes",
        )
    )


def _contains_authoritative_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "authoritative_apply",
            "canonical mutation",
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


def _normalize_required_text(
    value: Any,
    max_length: int = MAX_GENERATED_PARTY_LABEL_LENGTH,
) -> str:
    return str(value or "").strip()[:max_length]


def _normalize_optional_text(
    value: Any,
    max_length: int = MAX_GENERATED_PARTY_LABEL_LENGTH,
) -> str | None:
    normalized = str(value).strip()[:max_length] if value is not None else ""
    return normalized or None


def _normalize_text_tuple(
    values: Sequence[Any],
    max_length: int = MAX_GENERATED_PARTY_LABEL_LENGTH,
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
    for key, value in list(metadata.items())[:MAX_GENERATED_PARTY_METADATA_ITEMS]:
        normalized_key = str(key).strip()[:MAX_GENERATED_PARTY_LABEL_LENGTH]
        if not normalized_key:
            continue
        normalized[normalized_key] = str(value).strip()[
            :MAX_GENERATED_PARTY_METADATA_VALUE_LENGTH
        ]
    return normalized


def _error(
    code: AiSandboxGeneratedPartyViolationCode,
    message: str,
    field: str | None = None,
) -> AiSandboxGeneratedPartyValidationViolation:
    return AiSandboxGeneratedPartyValidationViolation(
        code=code,
        message=message,
        field=field,
    )
