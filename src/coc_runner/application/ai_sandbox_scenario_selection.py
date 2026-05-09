from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
)


JsonObject = dict[str, Any]

MAX_SCENARIO_SELECTION_LABEL_LENGTH = 160
MAX_SCENARIO_SELECTION_TEXT_LENGTH = 600
MAX_SCENARIO_SELECTION_LIST_ITEMS = 8
MAX_SCENARIO_SELECTION_METADATA_ITEMS = 12
MAX_SCENARIO_SELECTION_METADATA_VALUE_LENGTH = 240
MAX_SANDBOX_INVESTIGATORS = 4


class AiSandboxScenarioVisibility(StrEnum):
    PUBLIC = "public"
    ACTOR_PRIVATE = "actor_private"
    KEEPER_ONLY = "keeper_only"


class AiSandboxScenarioSelectionViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxScenarioSelectionViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxScenarioSelectionViolationSeverity = (
        AiSandboxScenarioSelectionViolationSeverity.ERROR
    )

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxScenarioSelectionValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxScenarioSelectionViolation, ...]
    warnings: tuple[AiSandboxScenarioSelectionViolation, ...]
    policy_decision: str

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxModelProfile:
    profile_id: str
    display_name: str
    provider_family: str
    model_name: str
    speed_tier: str | None = None
    quality_tier: str | None = None
    timeout_seconds: float | None = None
    localhost_only: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        profile_id: str,
        display_name: str | None = None,
        provider_family: str = "local",
        model_name: str,
        speed_tier: str | None = None,
        quality_tier: str | None = None,
        timeout_seconds: float | None = None,
        localhost_only: bool = True,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxModelProfile":
        normalized_profile_id = _normalize_required_text(
            profile_id,
            MAX_SCENARIO_SELECTION_LABEL_LENGTH,
        )
        return cls(
            profile_id=normalized_profile_id,
            display_name=_normalize_required_text(
                display_name or normalized_profile_id,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            provider_family=_normalize_required_text(
                provider_family,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            model_name=_normalize_required_text(
                model_name,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            speed_tier=_normalize_optional_text(
                speed_tier,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            quality_tier=_normalize_optional_text(
                quality_tier,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            timeout_seconds=float(timeout_seconds) if timeout_seconds is not None else None,
            localhost_only=bool(localhost_only),
            metadata=_normalize_metadata(metadata or {}),
        )

    def stable_fingerprint(self) -> str:
        return stable_fingerprint(self.to_payload())

    def to_payload(self) -> JsonObject:
        return {
            "profile_id": self.profile_id,
            "display_name": self.display_name,
            "provider_family": self.provider_family,
            "model_name": self.model_name,
            "speed_tier": self.speed_tier,
            "quality_tier": self.quality_tier,
            "timeout_seconds": self.timeout_seconds,
            "localhost_only": self.localhost_only,
            "metadata": dict(self.metadata or {}),
        }

    def to_log_metadata(self) -> JsonObject:
        return {
            "profile_id": self.profile_id,
            "display_name": self.display_name,
            "provider_family": self.provider_family,
            "model_name": self.model_name,
            "localhost_only": self.localhost_only,
            "fingerprint": self.stable_fingerprint(),
            "metadata_keys": sorted((self.metadata or {}).keys()),
        }


@dataclass(frozen=True)
class AiSandboxScenarioPlan:
    scenario_id: str
    title: str
    language: str | None = None
    opening_scene_id: str | None = None
    recommended_player_count: int | None = None
    tone: str | None = None
    era: str | None = None
    location: str | None = None
    available_investigator_hooks: tuple[str, ...] = ()
    public_premise: str | None = None
    kp_only_premise: str | None = None
    initial_visible_facts: tuple[str, ...] = ()
    initial_hidden_facts: tuple[str, ...] = ()
    safety_content_notes: tuple[str, ...] = ()
    source_path: str | None = None
    scenario_pack_metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        scenario_id: str,
        title: str,
        language: str | None = None,
        opening_scene_id: str | None = None,
        recommended_player_count: int | None = None,
        tone: str | None = None,
        era: str | None = None,
        location: str | None = None,
        available_investigator_hooks: Sequence[Any] = (),
        public_premise: str | None = None,
        kp_only_premise: str | None = None,
        initial_visible_facts: Sequence[Any] = (),
        initial_hidden_facts: Sequence[Any] = (),
        safety_content_notes: Sequence[Any] = (),
        source_path: str | None = None,
        scenario_pack_metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxScenarioPlan":
        return cls(
            scenario_id=_normalize_required_text(
                scenario_id,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            title=_normalize_required_text(title, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            language=_normalize_optional_text(language, 32),
            opening_scene_id=_normalize_optional_text(
                opening_scene_id,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            recommended_player_count=(
                int(recommended_player_count)
                if recommended_player_count is not None
                else None
            ),
            tone=_normalize_optional_text(tone, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            era=_normalize_optional_text(era, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            location=_normalize_optional_text(location, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            available_investigator_hooks=_normalize_text_tuple(
                available_investigator_hooks,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            public_premise=_normalize_optional_text(
                public_premise,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            kp_only_premise=_normalize_optional_text(
                kp_only_premise,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            initial_visible_facts=_normalize_text_tuple(
                initial_visible_facts,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            initial_hidden_facts=_normalize_text_tuple(
                initial_hidden_facts,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            safety_content_notes=_normalize_text_tuple(
                safety_content_notes,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            source_path=_normalize_optional_text(
                source_path,
                MAX_SCENARIO_SELECTION_METADATA_VALUE_LENGTH,
            ),
            scenario_pack_metadata=_normalize_metadata(scenario_pack_metadata or {}),
        )

    def stable_fingerprint(self) -> str:
        return stable_fingerprint(self.to_payload())

    def to_payload(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "language": self.language,
            "opening_scene_id": self.opening_scene_id,
            "recommended_player_count": self.recommended_player_count,
            "tone": self.tone,
            "era": self.era,
            "location": self.location,
            "available_investigator_hooks": list(self.available_investigator_hooks),
            "public_premise": self.public_premise,
            "kp_only_premise": self.kp_only_premise,
            "initial_visible_facts": list(self.initial_visible_facts),
            "initial_hidden_facts": list(self.initial_hidden_facts),
            "safety_content_notes": list(self.safety_content_notes),
            "source_path": self.source_path,
            "scenario_pack_metadata": dict(self.scenario_pack_metadata or {}),
        }

    def to_player_preview(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "language": self.language,
            "opening_scene_id": self.opening_scene_id,
            "recommended_player_count": self.recommended_player_count,
            "tone": self.tone,
            "era": self.era,
            "location": self.location,
            "available_investigator_hooks": list(self.available_investigator_hooks),
            "public_premise": self.public_premise,
            "initial_visible_facts": list(self.initial_visible_facts),
            "safety_content_notes": list(self.safety_content_notes),
        }

    def to_keeper_preview(self) -> JsonObject:
        return {
            **self.to_player_preview(),
            "kp_only_premise": self.kp_only_premise,
            "initial_hidden_facts": list(self.initial_hidden_facts),
            "source_path": self.source_path,
            "scenario_pack_metadata": dict(self.scenario_pack_metadata or {}),
        }

    def to_log_metadata(self) -> JsonObject:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "language": self.language,
            "recommended_player_count": self.recommended_player_count,
            "fingerprint": self.stable_fingerprint(),
            "visible_fact_count": len(self.initial_visible_facts),
            "hidden_fact_count": len(self.initial_hidden_facts),
            "hook_count": len(self.available_investigator_hooks),
            "metadata_keys": sorted((self.scenario_pack_metadata or {}).keys()),
        }


@dataclass(frozen=True)
class AiInvestigatorPlan:
    actor_id: str
    display_name: str
    occupation: str | None = None
    archetype: str | None = None
    public_background: str | None = None
    private_background: str | None = None
    motivation: str | None = None
    risk_tolerance: str | None = None
    investigation_style: str | None = None
    speaking_style: str | None = None
    skill_focus: tuple[str, ...] = ()
    relationship_hooks: tuple[str, ...] = ()
    model_profile: str | None = None
    visibility_scope: str = AiSandboxScenarioVisibility.PUBLIC.value
    locked: bool = False
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        actor_id: str,
        display_name: str,
        occupation: str | None = None,
        archetype: str | None = None,
        public_background: str | None = None,
        private_background: str | None = None,
        motivation: str | None = None,
        risk_tolerance: str | None = None,
        investigation_style: str | None = None,
        speaking_style: str | None = None,
        skill_focus: Sequence[Any] = (),
        relationship_hooks: Sequence[Any] = (),
        model_profile: str | None = None,
        visibility_scope: AiSandboxScenarioVisibility | str = (
            AiSandboxScenarioVisibility.PUBLIC
        ),
        locked: bool = False,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiInvestigatorPlan":
        return cls(
            actor_id=_normalize_required_text(actor_id, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            display_name=_normalize_required_text(
                display_name,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            occupation=_normalize_optional_text(
                occupation,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            archetype=_normalize_optional_text(
                archetype,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            public_background=_normalize_optional_text(
                public_background,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            private_background=_normalize_optional_text(
                private_background,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            motivation=_normalize_optional_text(
                motivation,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            risk_tolerance=_normalize_optional_text(
                risk_tolerance,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            investigation_style=_normalize_optional_text(
                investigation_style,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            speaking_style=_normalize_optional_text(
                speaking_style,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            skill_focus=_normalize_text_tuple(skill_focus, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            relationship_hooks=_normalize_text_tuple(
                relationship_hooks,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            model_profile=_normalize_optional_text(
                model_profile,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            visibility_scope=(
                visibility_scope.value
                if isinstance(visibility_scope, AiSandboxScenarioVisibility)
                else str(visibility_scope).strip()
            ),
            locked=bool(locked),
            metadata=_normalize_metadata(metadata or {}),
        )

    def stable_fingerprint(self) -> str:
        return stable_fingerprint(self.to_payload())

    def to_payload(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "occupation": self.occupation,
            "archetype": self.archetype,
            "public_background": self.public_background,
            "private_background": self.private_background,
            "motivation": self.motivation,
            "risk_tolerance": self.risk_tolerance,
            "investigation_style": self.investigation_style,
            "speaking_style": self.speaking_style,
            "skill_focus": list(self.skill_focus),
            "relationship_hooks": list(self.relationship_hooks),
            "model_profile": self.model_profile,
            "visibility_scope": self.visibility_scope,
            "locked": self.locked,
            "metadata": dict(self.metadata or {}),
        }

    def to_public_preview(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "occupation": self.occupation,
            "archetype": self.archetype,
            "public_background": self.public_background,
            "motivation": self.motivation,
            "risk_tolerance": self.risk_tolerance,
            "investigation_style": self.investigation_style,
            "speaking_style": self.speaking_style,
            "skill_focus": list(self.skill_focus),
            "relationship_hooks": list(self.relationship_hooks),
            "model_profile": self.model_profile,
            "locked": self.locked,
        }

    def to_actor_private_preview(self, actor_id: str) -> JsonObject:
        preview = self.to_public_preview()
        if actor_id == self.actor_id:
            preview["private_background"] = self.private_background
        return preview

    def to_log_metadata(self) -> JsonObject:
        return {
            "actor_id": self.actor_id,
            "display_name": self.display_name,
            "occupation": self.occupation,
            "archetype": self.archetype,
            "model_profile": self.model_profile,
            "visibility_scope": self.visibility_scope,
            "locked": self.locked,
            "fingerprint": self.stable_fingerprint(),
            "skill_focus_count": len(self.skill_focus),
            "relationship_hook_count": len(self.relationship_hooks),
            "metadata_keys": sorted((self.metadata or {}).keys()),
        }


@dataclass(frozen=True)
class AiSandboxPartyPlan:
    party_id: str
    scenario_id: str
    count: int
    random_seed: str | None = None
    investigators: tuple[AiInvestigatorPlan, ...] = ()
    coverage_hints: tuple[str, ...] = ()
    duplicate_archetype_policy: str | None = None
    party_public_hook: str | None = None
    model_profile: AiSandboxModelProfile | None = None
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        party_id: str,
        scenario_id: str,
        count: int,
        investigators: Sequence[AiInvestigatorPlan],
        random_seed: str | None = None,
        coverage_hints: Sequence[Any] = (),
        duplicate_archetype_policy: str | None = None,
        party_public_hook: str | None = None,
        model_profile: AiSandboxModelProfile | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "AiSandboxPartyPlan":
        return cls(
            party_id=_normalize_required_text(party_id, MAX_SCENARIO_SELECTION_LABEL_LENGTH),
            scenario_id=_normalize_required_text(
                scenario_id,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            count=int(count),
            random_seed=_normalize_optional_text(
                random_seed,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            investigators=tuple(investigators),
            coverage_hints=_normalize_text_tuple(
                coverage_hints,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            duplicate_archetype_policy=_normalize_optional_text(
                duplicate_archetype_policy,
                MAX_SCENARIO_SELECTION_LABEL_LENGTH,
            ),
            party_public_hook=_normalize_optional_text(
                party_public_hook,
                MAX_SCENARIO_SELECTION_TEXT_LENGTH,
            ),
            model_profile=model_profile,
            metadata=_normalize_metadata(metadata or {}),
        )

    def stable_fingerprint(self) -> str:
        return stable_fingerprint(self.to_payload())

    def to_payload(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "scenario_id": self.scenario_id,
            "count": self.count,
            "random_seed": self.random_seed,
            "investigators": [investigator.to_payload() for investigator in self.investigators],
            "coverage_hints": list(self.coverage_hints),
            "duplicate_archetype_policy": self.duplicate_archetype_policy,
            "party_public_hook": self.party_public_hook,
            "model_profile": (
                self.model_profile.to_payload() if self.model_profile is not None else None
            ),
            "metadata": dict(self.metadata or {}),
        }

    def to_public_preview(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "scenario_id": self.scenario_id,
            "count": self.count,
            "random_seed": self.random_seed,
            "investigators": [
                investigator.to_public_preview() for investigator in self.investigators
            ],
            "coverage_hints": list(self.coverage_hints),
            "duplicate_archetype_policy": self.duplicate_archetype_policy,
            "party_public_hook": self.party_public_hook,
            "model_profile": (
                self.model_profile.to_log_metadata()
                if self.model_profile is not None
                else None
            ),
            "fingerprint": self.stable_fingerprint(),
        }

    def to_keeper_preview(self) -> JsonObject:
        return {
            **self.to_public_preview(),
            "investigators": [
                investigator.to_actor_private_preview(investigator.actor_id)
                for investigator in self.investigators
            ],
            "metadata": dict(self.metadata or {}),
        }

    def to_runner_actor_plans(self, *, start_order: int = 2) -> tuple[AiSandboxActorPlan, ...]:
        return tuple(
            AiSandboxActorPlan.build(
                actor_id=investigator.actor_id,
                display_name=investigator.display_name,
                role=AiSandboxActorRole.PLAYER,
                order=start_order + index,
                model_profile=investigator.model_profile
                or (self.model_profile.profile_id if self.model_profile is not None else None),
                metadata={
                    "party_id": self.party_id,
                    "scenario_id": self.scenario_id,
                },
            )
            for index, investigator in enumerate(self.investigators)
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "party_id": self.party_id,
            "scenario_id": self.scenario_id,
            "count": self.count,
            "random_seed": self.random_seed,
            "actor_ids": [investigator.actor_id for investigator in self.investigators],
            "fingerprint": self.stable_fingerprint(),
            "coverage_hint_count": len(self.coverage_hints),
            "model_profile": (
                self.model_profile.to_log_metadata()
                if self.model_profile is not None
                else None
            ),
            "metadata_keys": sorted((self.metadata or {}).keys()),
        }


class AiSandboxScenarioSelectionPolicy:
    def validate_scenario(
        self,
        scenario: AiSandboxScenarioPlan,
    ) -> AiSandboxScenarioSelectionValidationResult:
        errors: list[AiSandboxScenarioSelectionViolation] = []
        _require_text(scenario.scenario_id, "missing_scenario_id", "scenario_id", errors)
        _require_text(scenario.title, "missing_title", "title", errors)
        if scenario.recommended_player_count is not None and not (
            1 <= scenario.recommended_player_count <= MAX_SANDBOX_INVESTIGATORS
        ):
            errors.append(
                _error(
                    "invalid_recommended_player_count",
                    "recommended_player_count must be between 1 and 4.",
                    "recommended_player_count",
                )
            )
        _validate_text_fields(
            _scenario_text_fields(scenario),
            errors,
            allow_hidden_language=True,
        )
        return _validation_result(errors)

    def validate_investigator(
        self,
        investigator: AiInvestigatorPlan,
    ) -> AiSandboxScenarioSelectionValidationResult:
        errors: list[AiSandboxScenarioSelectionViolation] = []
        _require_text(investigator.actor_id, "missing_actor_id", "actor_id", errors)
        _require_text(investigator.display_name, "missing_display_name", "display_name", errors)
        if investigator.visibility_scope not in {visibility.value for visibility in AiSandboxScenarioVisibility}:
            errors.append(
                _error(
                    "invalid_visibility_scope",
                    "visibility_scope must be public, actor_private, or keeper_only.",
                    "visibility_scope",
                )
            )
        _validate_public_text_fields(
            {
                "public_background": investigator.public_background,
                "motivation": investigator.motivation,
                "relationship_hooks": " ".join(investigator.relationship_hooks),
            },
            errors,
        )
        _validate_text_fields(
            {
                "private_background": investigator.private_background,
                "display_name": investigator.display_name,
                "occupation": investigator.occupation,
                "archetype": investigator.archetype,
                "risk_tolerance": investigator.risk_tolerance,
                "investigation_style": investigator.investigation_style,
                "speaking_style": investigator.speaking_style,
                "skill_focus": " ".join(investigator.skill_focus),
                "model_profile": investigator.model_profile,
                **{
                    f"metadata.{key}": value
                    for key, value in (investigator.metadata or {}).items()
                },
            },
            errors,
            allow_hidden_language=True,
        )
        return _validation_result(errors)

    def validate_party(
        self,
        party: AiSandboxPartyPlan,
    ) -> AiSandboxScenarioSelectionValidationResult:
        errors: list[AiSandboxScenarioSelectionViolation] = []
        if party.count < 1 or party.count > MAX_SANDBOX_INVESTIGATORS:
            errors.append(
                _error(
                    "invalid_party_count",
                    "party count must be between 1 and 4.",
                    "count",
                )
            )
        if len(party.investigators) != party.count:
            errors.append(
                _error(
                    "party_count_mismatch",
                    "party count must match investigator count.",
                    "investigators",
                )
            )
        seen_actor_ids: set[str] = set()
        for investigator in party.investigators:
            if investigator.actor_id in seen_actor_ids:
                errors.append(
                    _error(
                        "duplicate_actor_id",
                        "investigator actor_id values must be unique.",
                        "investigators",
                    )
                )
            seen_actor_ids.add(investigator.actor_id)
            errors.extend(self.validate_investigator(investigator).errors)
        if party.model_profile is not None:
            errors.extend(self.validate_model_profile(party.model_profile).errors)
        _validate_text_fields(
            {
                "party_id": party.party_id,
                "scenario_id": party.scenario_id,
                "random_seed": party.random_seed,
                "coverage_hints": " ".join(party.coverage_hints),
                "duplicate_archetype_policy": party.duplicate_archetype_policy,
                "party_public_hook": party.party_public_hook,
                **{f"metadata.{key}": value for key, value in (party.metadata or {}).items()},
            },
            errors,
            allow_hidden_language=False,
        )
        return _validation_result(errors)

    def validate_model_profile(
        self,
        profile: AiSandboxModelProfile,
    ) -> AiSandboxScenarioSelectionValidationResult:
        errors: list[AiSandboxScenarioSelectionViolation] = []
        _require_text(profile.profile_id, "missing_model_profile_id", "profile_id", errors)
        if not profile.localhost_only:
            errors.append(
                _error(
                    "model_profile_not_localhost",
                    "First sandbox model profiles must be localhost_only.",
                    "localhost_only",
                )
            )
        fields = {
            "profile_id": profile.profile_id,
            "display_name": profile.display_name,
            "provider_family": profile.provider_family,
            "model_name": profile.model_name,
            "speed_tier": profile.speed_tier,
            "quality_tier": profile.quality_tier,
            **{f"metadata.{key}": value for key, value in (profile.metadata or {}).items()},
        }
        for field, value in fields.items():
            if value is None:
                continue
            lowered = str(value).lower()
            if _contains_api_secret_marker(lowered):
                errors.append(
                    _error(
                        "api_key_rejected",
                        "model profile cannot contain API keys or bearer tokens.",
                        field,
                    )
                )
            if _contains_public_endpoint(lowered):
                errors.append(
                    _error(
                        "public_endpoint_rejected",
                        "First sandbox model profiles must not contain public endpoints.",
                        field,
                    )
                )
            if _contains_direct_execution_marker(lowered):
                errors.append(
                    _error(
                        "direct_execution_marker_rejected",
                        "model profile cannot contain direct execution markers.",
                        field,
                    )
                )
        return _validation_result(errors)


def stable_fingerprint(payload: Mapping[str, Any]) -> str:
    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _scenario_text_fields(scenario: AiSandboxScenarioPlan) -> Mapping[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "title": scenario.title,
        "language": scenario.language,
        "opening_scene_id": scenario.opening_scene_id,
        "tone": scenario.tone,
        "era": scenario.era,
        "location": scenario.location,
        "available_investigator_hooks": " ".join(scenario.available_investigator_hooks),
        "public_premise": scenario.public_premise,
        "kp_only_premise": scenario.kp_only_premise,
        "initial_visible_facts": " ".join(scenario.initial_visible_facts),
        "initial_hidden_facts": " ".join(scenario.initial_hidden_facts),
        "safety_content_notes": " ".join(scenario.safety_content_notes),
        "source_path": scenario.source_path,
        **{
            f"scenario_pack_metadata.{key}": value
            for key, value in (scenario.scenario_pack_metadata or {}).items()
        },
    }


def _validate_public_text_fields(
    fields: Mapping[str, Any],
    errors: list[AiSandboxScenarioSelectionViolation],
) -> None:
    _validate_text_fields(fields, errors, allow_hidden_language=False)


def _validate_text_fields(
    fields: Mapping[str, Any],
    errors: list[AiSandboxScenarioSelectionViolation],
    *,
    allow_hidden_language: bool,
) -> None:
    for field, value in fields.items():
        if value is None:
            continue
        lowered = str(value).lower()
        if _contains_direct_execution_marker(lowered):
            errors.append(
                _error(
                    "direct_execution_marker_rejected",
                    "scenario selection text cannot request direct execution or approval.",
                    field,
                )
            )
        if _contains_secret_marker(lowered):
            errors.append(
                _error(
                    "secret_marker_rejected",
                    "scenario selection text cannot contain raw or secret markers.",
                    field,
                )
            )
        if not allow_hidden_language and _contains_hidden_fact_marker(lowered):
            errors.append(
                _error(
                    "hidden_fact_in_player_preview",
                    "player-facing selection text cannot contain hidden clue markers.",
                    field,
                )
            )


def _contains_direct_execution_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "execute_directly",
            "authoritative_apply",
            "mutate_state",
            "auto_approve",
            "auto approve",
        )
    )


def _contains_secret_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "raw_context",
            "raw_model_output",
            "raw_provider_envelope",
            "secret_state_refs",
            "private_notes",
            "ai_player_secret_marker",
            "source_index",
            "typed_relation_group",
            "coverage",
        )
    )


def _contains_hidden_fact_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "hidden clue",
            "hidden_clue",
            "kp-only",
            "kp_only",
            "keeper-only",
            "keeper_only",
        )
    )


def _contains_api_secret_marker(value: str) -> bool:
    return any(
        marker in value
        for marker in (
            "api_key",
            "apikey",
            "bearer ",
            "sk-",
            "token=",
            "password",
            "secret=",
        )
    )


def _contains_public_endpoint(value: str) -> bool:
    if "http://" not in value and "https://" not in value:
        return False
    candidate = value.strip()
    parsed = urlparse(candidate)
    if not parsed.hostname:
        return True
    return parsed.hostname.lower() not in {"127.0.0.1", "localhost", "::1"}


def _require_text(
    value: str | None,
    code: str,
    field: str,
    errors: list[AiSandboxScenarioSelectionViolation],
) -> None:
    if not value:
        errors.append(_error(code, f"{field} is required.", field))


def _validation_result(
    errors: Sequence[AiSandboxScenarioSelectionViolation],
) -> AiSandboxScenarioSelectionValidationResult:
    if errors:
        return AiSandboxScenarioSelectionValidationResult(
            is_valid=False,
            errors=tuple(errors),
            warnings=(),
            policy_decision="reject",
        )
    return AiSandboxScenarioSelectionValidationResult(
        is_valid=True,
        errors=(),
        warnings=(),
        policy_decision="allow_contract",
    )


def _error(
    code: str,
    message: str,
    field: str | None = None,
) -> AiSandboxScenarioSelectionViolation:
    return AiSandboxScenarioSelectionViolation(
        code=code,
        message=message,
        field=field,
        severity=AiSandboxScenarioSelectionViolationSeverity.ERROR,
    )


def _normalize_required_text(value: Any, limit: int) -> str:
    return _normalize_optional_text(value, limit) or ""


def _normalize_optional_text(value: Any, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}…"


def _normalize_text_tuple(values: Sequence[Any], limit: int) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        text = _normalize_optional_text(value, limit)
        if text is None:
            continue
        normalized.append(text)
        if len(normalized) >= MAX_SCENARIO_SELECTION_LIST_ITEMS:
            break
    return tuple(normalized)


def _normalize_metadata(value: Mapping[str, Any]) -> Mapping[str, str]:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = _normalize_optional_text(raw_key, MAX_SCENARIO_SELECTION_LABEL_LENGTH)
        if not key:
            continue
        normalized[key] = _normalize_required_text(
            raw_value,
            MAX_SCENARIO_SELECTION_METADATA_VALUE_LENGTH,
        )
        if len(normalized) >= MAX_SCENARIO_SELECTION_METADATA_ITEMS:
            break
    return normalized
