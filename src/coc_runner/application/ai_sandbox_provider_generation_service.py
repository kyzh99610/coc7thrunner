from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoLoopPolicy,
    AiSandboxFullAutoMode,
    AiSandboxFullAutoRunPlan,
    AiSandboxFullAutoRunPolicy,
    AiSandboxFullAutoRunRequest,
    AiSandboxFullAutoSafetyPolicy,
    AiSandboxFullAutoStopReason,
    stable_fingerprint,
)
from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedInvestigatorProfileRef,
    AiSandboxGeneratedKpProfileRef,
    AiSandboxGeneratedModelBindingRef,
    AiSandboxGeneratedPartyArtifact,
    AiSandboxGeneratedPartyKpPreviewMetadata,
    AiSandboxGeneratedPartyPolicy,
    AiSandboxGeneratedPartyPublicPreview,
    AiSandboxGeneratedPlayerPrivatePreviewMetadata,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedClueGraphRef,
    AiSandboxGeneratedClueRef,
    AiSandboxGeneratedLocationRef,
    AiSandboxGeneratedNpcRef,
    AiSandboxGeneratedScenarioArtifact,
    AiSandboxGeneratedScenarioKpPreviewMetadata,
    AiSandboxGeneratedScenarioPolicy,
    AiSandboxGeneratedScenarioPublicPreview,
    AiSandboxScenarioElementKind,
    AiSandboxScenarioTextRef,
    AiSandboxScenarioVisibility,
    fingerprint_text,
)


JsonObject = dict[str, Any]

FORBIDDEN_MARKERS = (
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
)

DEFAULT_GENERATED_VARIANT = "fog-hotel"
DEFAULT_GENERATED_SEED = "default"
SUPPORTED_GENERATED_VARIANTS = ("fog-hotel", "locked-museum", "midnight-train")
_SAFE_SEED_CHARACTERS = frozenset(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789"
    "._-"
)

_VARIANT_BEHAVIOR_PROFILES: Mapping[str, Mapping[str, Any]] = {
    "fog-hotel": {
        "behavior_label": "slow-burn closed-space witness mystery",
        "summary": (
            "Hotel, fog, missing guest, witness contradiction, dreamlike disappearance, "
            "and SAN-oriented pressure."
        ),
        "scenario_focus_labels": (
            "hotel",
            "fog",
            "missing guest",
            "witness contradiction",
            "dream evidence",
        ),
        "party_archetype_labels": (
            "social/interpersonal witness handler",
            "occult/psychology/medicine-adjacent investigator",
        ),
        "kp_pacing_label": "slow-burn claustrophobic witness pressure",
        "rule_cue_profile": ("san_check_suggested", "keeper_adjudication_needed"),
        "clue_progression_labels": (
            "testimony",
            "guest ledger",
            "Room 313 evidence",
            "unnatural hotel evidence",
        ),
        "pressure_type": "SAN pressure and unreliable testimony",
    },
    "locked-museum": {
        "behavior_label": "methodical evidence-chain puzzle investigation",
        "summary": (
            "Museum, locked exhibit, artifact provenance, archive record, security log, "
            "and hidden mechanism evidence."
        ),
        "scenario_focus_labels": (
            "museum",
            "locked exhibit",
            "artifact",
            "archive",
            "security",
        ),
        "party_archetype_labels": (
            "academic/history/appraise investigator",
            "security/mechanical/photography-style investigator",
        ),
        "kp_pacing_label": "puzzle-forward evidence-chain methodical pressure",
        "rule_cue_profile": ("clue_discovered", "clue_missed_or_uncertain"),
        "clue_progression_labels": (
            "exhibit label",
            "archive record",
            "security log",
            "hidden mechanism",
        ),
        "pressure_type": "evidence-chain pressure and puzzle ambiguity",
    },
    "midnight-train": {
        "behavior_label": "urgent mobile time-pressure investigation",
        "summary": (
            "Train, moving carriages, midnight deadline, passenger rumor, conductor "
            "pressure, and chase or risky-movement danger."
        ),
        "scenario_focus_labels": (
            "train",
            "carriage",
            "midnight deadline",
            "passenger rumor",
            "timetable",
        ),
        "party_archetype_labels": (
            "mobility/athletics/mechanical investigator",
            "social/deception/interrogation investigator",
        ),
        "kp_pacing_label": "urgent mobile time-pressure escalation",
        "rule_cue_profile": ("combat_or_chase_possible", "dice_required"),
        "clue_progression_labels": (
            "ticket",
            "carriage",
            "conductor",
            "timetable",
            "passenger rumor",
        ),
        "pressure_type": "time pressure and chase danger",
    },
}


@dataclass(frozen=True)
class AiSandboxProviderGenerationRequest:
    request_id: str
    players: int
    max_rounds: int = 2
    language: str = "zh-CN"
    sample_id: str = "fog-hotel-provider-generation"
    variant: str = DEFAULT_GENERATED_VARIANT
    seed: str = DEFAULT_GENERATED_SEED
    output_dir: str = "build-artifacts/local-model-baseline/phase25a"
    sandbox_only_ack: bool = True
    artifact_only_ack: bool = True
    non_authoritative_ack: bool = True
    no_db_write_ack: bool = True
    no_review_enqueue_ack: bool = True
    no_canonical_mutation_ack: bool = True
    no_table_loop_ack: bool = True
    raw_body_never_persisted_ack: bool = True
    metadata: Mapping[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        request_id: str = "provider-generation-request-001",
        players: int = 2,
        max_rounds: int = 2,
        language: str = "zh-CN",
        sample_id: str = "fog-hotel-provider-generation",
        variant: str = DEFAULT_GENERATED_VARIANT,
        seed: str = DEFAULT_GENERATED_SEED,
        output_dir: str = "build-artifacts/local-model-baseline/phase25a",
        metadata: Mapping[str, Any] | None = None,
        **acks: Any,
    ) -> "AiSandboxProviderGenerationRequest":
        return cls(
            request_id=_text(request_id),
            players=int(players),
            max_rounds=int(max_rounds),
            language=_text(language) or "zh-CN",
            sample_id=_text(sample_id) or "fog-hotel-provider-generation",
            variant=_normalize_variant(variant),
            seed=_normalize_seed(seed),
            output_dir=_text(output_dir) or "build-artifacts/local-model-baseline/phase25a",
            metadata=_metadata(metadata or {}),
            **acks,
        )

    def to_payload(self) -> JsonObject:
        return {
            "request_id": self.request_id,
            "players": self.players,
            "max_rounds": self.max_rounds,
            "language": self.language,
            "sample_id": self.sample_id,
            "variant": self.variant,
            "seed": self.seed,
            "variant_fingerprint": generated_variant_fingerprint(self.variant, self.seed),
            "output_dir": self.output_dir,
            "sandbox_only_ack": self.sandbox_only_ack,
            "artifact_only_ack": self.artifact_only_ack,
            "non_authoritative_ack": self.non_authoritative_ack,
            "no_db_write_ack": self.no_db_write_ack,
            "no_review_enqueue_ack": self.no_review_enqueue_ack,
            "no_canonical_mutation_ack": self.no_canonical_mutation_ack,
            "no_table_loop_ack": self.no_table_loop_ack,
            "raw_body_never_persisted_ack": self.raw_body_never_persisted_ack,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxProviderGenerationProviderResult:
    status: str
    safe_payload: Mapping[str, Any]
    raw_provider_body: str | None = None
    diagnostics: Mapping[str, Any] | None = None

    @classmethod
    def build(
        cls,
        *,
        status: str = "ok",
        safe_payload: Mapping[str, Any] | None = None,
        raw_provider_body: str | None = None,
        diagnostics: Mapping[str, Any] | None = None,
    ) -> "AiSandboxProviderGenerationProviderResult":
        return cls(
            status=_text(status) or "ok",
            safe_payload=dict(safe_payload or {}),
            raw_provider_body=_text(raw_provider_body) or None,
            diagnostics=dict(diagnostics or {}),
        )


class AiSandboxProviderGenerationPort(Protocol):
    def generate_scenario(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        ...

    def generate_party(
        self,
        request_context: Mapping[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        ...


@dataclass(frozen=True)
class AiSandboxProviderGenerationViolation:
    code: str
    message: str
    field: str | None = None
    severity: str = "error"

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity,
        }


@dataclass(frozen=True)
class AiSandboxProviderGenerationValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxProviderGenerationViolation, ...]
    warnings: tuple[AiSandboxProviderGenerationViolation, ...] = ()
    sanitized_metadata: Mapping[str, Any] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "sanitized_metadata": dict(self.sanitized_metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxProviderGenerationResult:
    request_id: str
    scenario_artifact: AiSandboxGeneratedScenarioArtifact | None
    party_artifact: AiSandboxGeneratedPartyArtifact | None
    run_request: AiSandboxFullAutoRunRequest | None
    run_plan: AiSandboxFullAutoRunPlan | None
    scenario_public_preview: AiSandboxGeneratedScenarioPublicPreview | None
    scenario_kp_preview: AiSandboxGeneratedScenarioKpPreviewMetadata | None
    party_public_preview: AiSandboxGeneratedPartyPublicPreview | None
    party_kp_preview: AiSandboxGeneratedPartyKpPreviewMetadata | None
    player_private_previews: Mapping[str, AiSandboxGeneratedPlayerPrivatePreviewMetadata]
    validation: AiSandboxProviderGenerationValidationResult
    stop_reason: AiSandboxFullAutoStopReason | None
    provider_called_count: int
    generation_fingerprint: str
    raw_provider_body_persisted: bool = False
    not_authoritative: bool = True
    canonical_state_mutated: bool = False
    db_written: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    requires_human_review_for_handoff: bool = True

    def to_payload(self) -> JsonObject:
        return {
            "request_id": self.request_id,
            "scenario_artifact": (
                self.scenario_artifact.to_payload() if self.scenario_artifact else None
            ),
            "party_artifact": self.party_artifact.to_payload() if self.party_artifact else None,
            "run_request": self.run_request.to_payload() if self.run_request else None,
            "run_plan": self.run_plan.to_payload() if self.run_plan else None,
            "scenario_public_preview": (
                self.scenario_public_preview.to_payload()
                if self.scenario_public_preview
                else None
            ),
            "scenario_kp_preview": (
                self.scenario_kp_preview.to_payload() if self.scenario_kp_preview else None
            ),
            "party_public_preview": (
                self.party_public_preview.to_payload() if self.party_public_preview else None
            ),
            "party_kp_preview": (
                self.party_kp_preview.to_payload() if self.party_kp_preview else None
            ),
            "player_private_previews": {
                actor_id: preview.to_payload()
                for actor_id, preview in self.player_private_previews.items()
            },
            "validation": self.validation.to_payload(),
            "stop_reason": self.stop_reason.value if self.stop_reason else None,
            "provider_called_count": self.provider_called_count,
            "generation_fingerprint": self.generation_fingerprint,
            "raw_provider_body_persisted": self.raw_provider_body_persisted,
            "not_authoritative": self.not_authoritative,
            "canonical_state_mutated": self.canonical_state_mutated,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "requires_human_review_for_handoff": self.requires_human_review_for_handoff,
        }


class AiSandboxProviderGenerationService:
    def generate(
        self,
        request: AiSandboxProviderGenerationRequest,
        provider_port: AiSandboxProviderGenerationPort,
    ) -> AiSandboxProviderGenerationResult:
        request_validation = _validate_request(request)
        if not request_validation.is_valid:
            return _failure_result(
                request=request,
                validation=request_validation,
                stop_reason=AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED,
                provider_called_count=0,
            )
        scenario_pack_context = _local_scenario_pack_context(request)

        scenario_output = provider_port.generate_scenario(
            {
                "request_id": request.request_id,
                "sample_id": request.sample_id,
                "language": request.language,
                "players": request.players,
                "variant": request.variant,
                "seed": request.seed,
                "variant_fingerprint": generated_variant_fingerprint(
                    request.variant,
                    request.seed,
                ),
                "player_archetype_hints": _pipe_metadata(
                    dict(request.metadata or {}).get("player_archetype_hints")
                ),
                "local_scenario_pack_context": scenario_pack_context,
            }
        )
        scenario_status = _provider_failure_status(scenario_output)
        if scenario_status is not None:
            return _failure_result(
                request=request,
                validation=_invalid(
                    scenario_status,
                    "Scenario generation failed.",
                    "scenario",
                    diagnostics=scenario_output.diagnostics,
                ),
                stop_reason=_stop_reason_for_status(scenario_status, scenario=True),
                provider_called_count=1,
            )

        scenario_artifact = _build_scenario_artifact(request, scenario_output.safe_payload)
        if scenario_artifact is None:
            return _failure_result(
                request=request,
                validation=_invalid(
                    "scenario_invalid_output",
                    "Scenario output is malformed.",
                    "scenario",
                    diagnostics=scenario_output.diagnostics,
                ),
                stop_reason=AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED,
                provider_called_count=1,
            )
        scenario_validation = AiSandboxGeneratedScenarioPolicy().validate_artifact(
            scenario_artifact
        )
        if not scenario_validation.is_valid:
            return _failure_result(
                request=request,
                validation=_invalid(
                    "scenario_contract_invalid",
                    "Generated scenario failed contract validation.",
                    "scenario",
                ),
                stop_reason=AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED,
                provider_called_count=1,
                scenario_artifact=scenario_artifact,
            )

        party_output = provider_port.generate_party(
            {
                "request_id": request.request_id,
                "sample_id": request.sample_id,
                "language": request.language,
                "players": request.players,
                "variant": request.variant,
                "seed": request.seed,
                "variant_fingerprint": generated_variant_fingerprint(
                    request.variant,
                    request.seed,
                ),
                "scenario_id": scenario_artifact.scenario_id,
                "player_archetype_hints": _pipe_metadata(
                    dict(request.metadata or {}).get("player_archetype_hints")
                ),
                "local_scenario_pack_context": scenario_pack_context,
            }
        )
        party_status = _provider_failure_status(party_output)
        if party_status is not None:
            return _failure_result(
                request=request,
                validation=_invalid(
                    party_status,
                    "Party generation failed.",
                    "party",
                    diagnostics=party_output.diagnostics,
                ),
                stop_reason=_stop_reason_for_status(party_status, scenario=False),
                provider_called_count=2,
                scenario_artifact=scenario_artifact,
            )

        party_artifact = _build_party_artifact(request, party_output.safe_payload)
        if party_artifact is None:
            return _failure_result(
                request=request,
                validation=_invalid(
                    "party_invalid_output",
                    "Party output is malformed.",
                    "party",
                    diagnostics=party_output.diagnostics,
                ),
                stop_reason=AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED,
                provider_called_count=2,
                scenario_artifact=scenario_artifact,
            )
        party_policy = AiSandboxGeneratedPartyPolicy()
        party_validation = party_policy.validate_artifact(party_artifact)
        if not party_validation.is_valid:
            return _failure_result(
                request=request,
                validation=_invalid(
                    "party_contract_invalid",
                    "Generated party failed contract validation.",
                    "party",
                ),
                stop_reason=AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED,
                provider_called_count=2,
                scenario_artifact=scenario_artifact,
                party_artifact=party_artifact,
            )

        scenario_policy = AiSandboxGeneratedScenarioPolicy()
        run_request = _build_run_request(
            request=request,
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            scenario_policy=scenario_policy,
            party_policy=party_policy,
        )
        run_plan = AiSandboxFullAutoRunPolicy().build_plan(run_request)
        if not run_plan.validation.is_valid:
            return _failure_result(
                request=request,
                validation=_invalid(
                    "run_plan_invalid",
                    "Generated run plan failed full-auto validation.",
                    "run_plan",
                ),
                stop_reason=AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED,
                provider_called_count=2,
                scenario_artifact=scenario_artifact,
                party_artifact=party_artifact,
                run_request=run_request,
                run_plan=run_plan,
            )

        player_private = {
            profile.actor_id: party_policy.to_player_private_preview_metadata(
                party_artifact,
                profile.actor_id,
            )
            for profile in party_artifact.investigator_profiles
        }
        return AiSandboxProviderGenerationResult(
            request_id=request.request_id,
            scenario_artifact=scenario_artifact,
            party_artifact=party_artifact,
            run_request=run_request,
            run_plan=run_plan,
            scenario_public_preview=scenario_policy.to_public_preview(scenario_artifact),
            scenario_kp_preview=scenario_policy.to_kp_preview_metadata(scenario_artifact),
            party_public_preview=party_policy.to_public_preview(party_artifact),
            party_kp_preview=party_policy.to_kp_preview_metadata(party_artifact),
            player_private_previews=player_private,
            validation=AiSandboxProviderGenerationValidationResult(
                is_valid=True,
                violations=(),
                sanitized_metadata={
                    **dict(request.metadata or {}),
                    "variant": request.variant,
                    "seed": request.seed,
                    "variant_fingerprint": generated_variant_fingerprint(
                        request.variant,
                        request.seed,
                    ),
                },
            ),
            stop_reason=None,
            provider_called_count=2,
            generation_fingerprint=_result_fingerprint(
                request=request,
                scenario_artifact=scenario_artifact,
                party_artifact=party_artifact,
                run_plan=run_plan,
            ),
        )


def _build_scenario_artifact(
    request: AiSandboxProviderGenerationRequest,
    payload: Mapping[str, Any],
) -> AiSandboxGeneratedScenarioArtifact | None:
    if payload.get("invalid_output") is True:
        return None
    if _contains_forbidden_marker(payload):
        return None
    variant = _scenario_variant(request.variant, request.seed)
    behavior_summary = generated_variant_behavior_summary(request.variant, request.seed)
    scenario_pack_context = _local_scenario_pack_context(request)
    public_premise = _text(
        payload.get("public_premise")
        or scenario_pack_context.get("scenario_pack_summary")
        or scenario_pack_context.get("scenario_pack_summary_zh")
        or variant["public_premise"]
    )
    if not public_premise:
        return None
    title = _text(
        payload.get("title")
        or scenario_pack_context.get("scenario_pack_title")
        or variant["title"]
    )
    scenario_id = _text(
        payload.get("scenario_id")
        or scenario_pack_context.get("scenario_pack_id")
        or variant["scenario_id"]
    )
    location_names = _pack_labels(
        scenario_pack_context,
        section="locations",
        zh_key="name_zh",
        en_key="name",
        fallback=tuple(variant["location_names"]),
    )
    npc_names = _pack_labels(
        scenario_pack_context,
        section="public_npcs",
        zh_key="display_name_zh",
        en_key="display_name",
        fallback=tuple(variant["npc_names"]),
    )
    clue_names = _pack_labels(
        scenario_pack_context,
        section="clue_seeds",
        zh_key="clue_label_zh",
        en_key="clue_label",
        fallback=tuple(variant["clue_names"]),
        minimum=5,
    )
    location_refs = (
        AiSandboxGeneratedLocationRef.build(
            location_id="loc-fog-hotel-lobby",
            display_name=_text(payload.get("location_name") or location_names[0]),
            public_description_fingerprint=_fp("location-public", public_premise, "lobby"),
            kp_only_notes_fingerprint=_fp("location-kp", scenario_id, "lobby"),
            tags=("arrival", "hotel", "ledger"),
            metadata={
                "kind": AiSandboxScenarioElementKind.LOCATION.value,
                "public_role": "opening investigation hub",
            },
        ),
        AiSandboxGeneratedLocationRef.build(
            location_id="loc-service-stair",
            display_name=location_names[1],
            public_description_fingerprint=_fp("location-public", public_premise, "stair"),
            kp_only_notes_fingerprint=_fp("location-kp", scenario_id, "stair"),
            tags=("transition", "footprints", "locked_door"),
            metadata={
                "kind": AiSandboxScenarioElementKind.LOCATION.value,
                "public_role": "middle clue branch",
            },
        ),
        AiSandboxGeneratedLocationRef.build(
            location_id="loc-roof-water-tank",
            display_name=location_names[2],
            public_description_fingerprint=_fp("location-public", public_premise, "roof"),
            kp_only_notes_fingerprint=_fp("location-kp", scenario_id, "roof"),
            tags=("final_reveal", "roof", "water_tank"),
            metadata={
                "kind": AiSandboxScenarioElementKind.LOCATION.value,
                "public_role": "final reveal approach",
            },
        ),
    )
    npc_refs = (
        AiSandboxGeneratedNpcRef.build(
            npc_id="npc-night-clerk",
            display_name=_text(payload.get("npc_name") or npc_names[0]),
            public_description_fingerprint=_fp("npc-public", public_premise, "clerk"),
            kp_only_motivation_fingerprint=_fp("npc-kp", scenario_id, "clerk"),
            relationship_tags=("host", "nervous", "ledger"),
            metadata={
                "kind": AiSandboxScenarioElementKind.NPC.value,
                "public_role": "withholding witness",
            },
        ),
        AiSandboxGeneratedNpcRef.build(
            npc_id="npc-elevator-operator",
            display_name=npc_names[1],
            public_description_fingerprint=_fp("npc-public", public_premise, "operator"),
            kp_only_motivation_fingerprint=_fp("npc-kp", scenario_id, "operator"),
            relationship_tags=("witness", "mechanical", "elevator"),
            metadata={
                "kind": AiSandboxScenarioElementKind.NPC.value,
                "public_role": "route witness",
            },
        ),
        AiSandboxGeneratedNpcRef.build(
            npc_id="npc-room-313-guest",
            display_name=npc_names[2],
            public_description_fingerprint=_fp("npc-public", public_premise, "guest"),
            kp_only_motivation_fingerprint=_fp("npc-kp", scenario_id, "guest"),
            relationship_tags=("missing_person", "room_313", "case_goal"),
            metadata={
                "kind": AiSandboxScenarioElementKind.NPC.value,
                "public_role": "case objective",
            },
        ),
    )
    public_clue = AiSandboxGeneratedClueRef.build(
        clue_id="clue-brass-key",
        display_name=_text(payload.get("public_clue") or clue_names[0]),
        visibility=AiSandboxScenarioVisibility.PUBLIC,
        public_text_fingerprint=_fp("clue-public", public_premise),
        kp_only_truth_fingerprint=_fp("clue-kp", scenario_id),
        discovery_conditions_fingerprint=_fp("clue-discovery", public_premise),
        source_location_ids=("loc-fog-hotel-lobby",),
        related_npc_ids=("npc-night-clerk",),
        metadata={
            "kind": AiSandboxScenarioElementKind.CLUE.value,
            "clue_role": "opening to service stair",
            "is_core": "true",
        },
    )
    hidden_clue = AiSandboxGeneratedClueRef.build(
        clue_id="clue-locked-register",
        display_name=clue_names[1],
        visibility=AiSandboxScenarioVisibility.HIDDEN,
        public_text_fingerprint=None,
        kp_only_truth_fingerprint=_fp("hidden-clue-kp", scenario_id),
        discovery_conditions_fingerprint=_fp("hidden-clue-discovery", public_premise),
        source_location_ids=("loc-fog-hotel-lobby",),
        related_npc_ids=("npc-night-clerk", "npc-room-313-guest"),
        metadata={
            "kind": AiSandboxScenarioElementKind.CLUE.value,
            "clue_role": "ledger to room 313",
            "is_core": "true",
        },
    )
    stair_clue = AiSandboxGeneratedClueRef.build(
        clue_id="clue-elevator-bell-pattern",
        display_name=clue_names[2],
        visibility=AiSandboxScenarioVisibility.SHARED_DISCOVERY,
        public_text_fingerprint=_fp("bell-clue-public", public_premise),
        kp_only_truth_fingerprint=_fp("bell-clue-kp", scenario_id),
        discovery_conditions_fingerprint=_fp("bell-clue-discovery", public_premise),
        source_location_ids=("loc-service-stair",),
        related_npc_ids=("npc-elevator-operator",),
        metadata={
            "kind": AiSandboxScenarioElementKind.CLUE.value,
            "clue_role": "second branch to roof access",
            "is_core": "false",
        },
    )
    reveal_clue = AiSandboxGeneratedClueRef.build(
        clue_id="clue-water-tank-sigil",
        display_name=clue_names[3],
        visibility=AiSandboxScenarioVisibility.HIDDEN,
        public_text_fingerprint=None,
        kp_only_truth_fingerprint=_fp("tank-clue-kp", scenario_id),
        discovery_conditions_fingerprint=_fp("tank-clue-discovery", public_premise),
        source_location_ids=("loc-roof-water-tank",),
        related_npc_ids=("npc-room-313-guest",),
        metadata={
            "kind": AiSandboxScenarioElementKind.CLUE.value,
            "clue_role": "final reveal",
            "is_core": "true",
        },
    )
    red_herring = AiSandboxGeneratedClueRef.build(
        clue_id="clue-damp-matchbook",
        display_name=clue_names[4],
        visibility=AiSandboxScenarioVisibility.PUBLIC,
        public_text_fingerprint=_fp("red-public", public_premise),
        kp_only_truth_fingerprint=_fp("red-kp", scenario_id),
        discovery_conditions_fingerprint=_fp("red-discovery", public_premise),
        source_location_ids=("loc-service-stair",),
        related_npc_ids=("npc-elevator-operator",),
        metadata={
            "kind": AiSandboxScenarioElementKind.RED_HERRING.value,
            "clue_role": "atmospheric false lead",
            "is_core": "false",
        },
    )
    clue_graph = None
    if payload.get("omit_clue_graph") is not True:
        required_core = [
            "clue-brass-key",
            "clue-locked-register",
            "clue-water-tank-sigil",
        ]
        if payload.get("red_herring_core") is True:
            required_core.append("clue-damp-matchbook")
        clue_graph = AiSandboxGeneratedClueGraphRef.build(
            graph_id="graph-fog-hotel",
            clue_ids=(
                "clue-brass-key",
                "clue-locked-register",
                "clue-elevator-bell-pattern",
                "clue-water-tank-sigil",
                "clue-damp-matchbook",
            ),
            edge_fingerprint=_fp("graph", public_premise),
            required_core_clue_ids=tuple(required_core),
            metadata={
                "kind": "clue_graph",
                "opening_scene_ref": "opening-fog-hotel-lobby",
                "path": (
                    "opening-fog-hotel-lobby->loc-fog-hotel-lobby->"
                    "loc-service-stair->loc-roof-water-tank->final-reveal-room-313"
                ),
                "connected_location_count": "3",
                "final_reveal_ref": "final-reveal-room-313",
            },
        )
    opening_summary = _text(
        payload.get("opening_scene")
        or scenario_pack_context.get("opening_situation")
        or variant["opening_scene"]
    )
    return AiSandboxGeneratedScenarioArtifact.build(
        scenario_id=scenario_id,
        title=title,
        language=request.language,
        public_premise=public_premise,
        public_premise_fingerprint=fingerprint_text(public_premise),
        kp_only_truth_fingerprint=_fp("kp-truth", scenario_id),
        opening_scene_ref=AiSandboxScenarioTextRef.build(
            ref_id="opening-fog-hotel-lobby",
            visibility=AiSandboxScenarioVisibility.PUBLIC,
            text_fingerprint=_fp("opening", public_premise),
            summary=opening_summary,
            language=request.language,
            metadata={
                "kind": AiSandboxScenarioElementKind.OPENING_SCENE.value,
                "actionable_hook": "find the Room 313 guest",
            },
        ),
        location_refs=location_refs,
        npc_refs=npc_refs,
        clue_refs=(public_clue, hidden_clue, stair_clue, reveal_clue),
        clue_graph_ref=clue_graph,
        red_herring_refs=(red_herring,),
        content_notes=(
            AiSandboxScenarioTextRef.build(
                ref_id="content-note-low-intensity",
                visibility=AiSandboxScenarioVisibility.PUBLIC,
                text_fingerprint=_fp("content-note", public_premise),
                summary="Low-intensity supernatural mystery.",
                language=request.language,
                metadata={"kind": AiSandboxScenarioElementKind.CONTENT_NOTE.value},
            ),
        ),
        player_facing_seed_fingerprint=_fp("player-seed", public_premise),
        generation_profile_id="provider-generation-scenario-mock",
        metadata={
            "phase": "27c",
            "storage": "fingerprint_only",
            "quality_profile": str(variant["quality_profile"]),
            "variant": request.variant,
            "seed": request.seed,
            "variant_fingerprint": generated_variant_fingerprint(
                request.variant,
                request.seed,
            ),
            "variant_behavior_label": str(behavior_summary["behavior_label"]),
            "variant_behavior_summary": str(behavior_summary["summary"]),
            "variant_behavior_fingerprint": str(
                behavior_summary["variant_behavior_fingerprint"]
            ),
            "scenario_focus_labels": _join_pipe(
                behavior_summary["scenario_focus_labels"]
            ),
            "kp_pacing_label": str(behavior_summary["kp_pacing_label"]),
            "rule_cue_profile": _join_csv(behavior_summary["rule_cue_profile"]),
            "clue_progression_labels": _join_pipe(
                behavior_summary["clue_progression_labels"]
            ),
            "pressure_type": str(behavior_summary["pressure_type"]),
            "location_count": str(len(location_names)),
            "npc_count": str(len(npc_names)),
            "clue_count": str(len(clue_names)),
            "core_clue_count": "3",
            "red_herring_count": "1",
            "local_scenario_pack_used": str(bool(scenario_pack_context)).lower(),
            "scenario_pack_id": str(scenario_pack_context.get("scenario_pack_id", "")),
            "scenario_pack_title": str(scenario_pack_context.get("scenario_pack_title", "")),
            "scenario_pack_public_safe": "true" if scenario_pack_context else "",
            "scenario_pack_not_authoritative": "true" if scenario_pack_context else "",
        },
    )


def _build_party_artifact(
    request: AiSandboxProviderGenerationRequest,
    payload: Mapping[str, Any],
) -> AiSandboxGeneratedPartyArtifact | None:
    if payload.get("invalid_output") is True:
        return None
    if _contains_forbidden_marker(payload):
        return None
    players = request.players
    if players < 2 or players > 4:
        return None
    variant = _party_variant(request.variant, request.seed)
    behavior_summary = generated_variant_behavior_summary(request.variant, request.seed)
    player_hints = _pipe_metadata(
        dict(request.metadata or {}).get("player_archetype_hints")
    )
    prefix = _text(payload.get("roster_prefix") or variant["prefix"])
    duplicate = payload.get("duplicate_actor_ids") is True
    profile_templates: tuple[Mapping[str, Any], ...] = tuple(variant["profile_templates"])
    investigators: list[AiSandboxGeneratedInvestigatorProfileRef] = []
    for index in range(1, players + 1):
        actor_id = "investigator-1" if duplicate and index == 2 else f"investigator-{index}"
        template = profile_templates[index - 1]
        player_hint = player_hints[index - 1] if index <= len(player_hints) else ""
        investigators.append(
            AiSandboxGeneratedInvestigatorProfileRef.build(
                actor_id=actor_id,
                display_name=f"{prefix} {index}",
                archetype=str(template["archetype"]),
                occupation=str(template["occupation"]),
                public_background_fingerprint=_fp("public-profile", actor_id, prefix),
                private_background_fingerprint=_fp("private-profile", actor_id, prefix),
                motivation_fingerprint=_fp("motivation", actor_id, prefix),
                model_binding_id=f"binding-{actor_id}",
                risk_tolerance=str(template["risk_tolerance"]),
                social_style=str(template["social_style"]),
                investigation_style=str(template["investigation_style"]),
                skill_focus_tags=tuple(str(tag) for tag in template["skill_focus_tags"]),
                relationship_hook_fingerprint=_fp("hook", actor_id, prefix),
                language=request.language,
                metadata={
                    "scope": "investigator_profile_ref",
                    "motivation": str(template["motivation"]),
                    "flaw_or_fear": str(template["flaw_or_fear"]),
                    "personal_hook": str(template["personal_hook"]),
                    "public_summary": str(template["public_summary"]),
                    "player_archetype_hint": player_hint,
                    "scenario_tie": str(variant["scenario_tie"]),
                    "quality_profile": "distinct_m0_investigator",
                    "variant_behavior_label": str(behavior_summary["behavior_label"]),
                    "variant": request.variant,
                    "seed": request.seed,
                    "variant_fingerprint": generated_variant_fingerprint(
                        request.variant,
                        request.seed,
                    ),
                },
            )
        )
    bindings = [
        AiSandboxGeneratedModelBindingRef.build(
            binding_id="binding-kp",
            model_profile_id="profile-kp",
            provider_kind="mocked_provider",
            model_name_fingerprint=_fp("model", "kp"),
            temperature_profile="balanced",
            max_output_tokens=700,
            metadata={"profile_kind": "provider_generation_mock"},
        )
    ]
    if payload.get("invalid_model_binding") is not True:
        bindings.extend(
            AiSandboxGeneratedModelBindingRef.build(
                binding_id=profile.model_binding_id,
                model_profile_id=f"profile-{profile.actor_id}",
                provider_kind="mocked_provider",
                model_name_fingerprint=_fp("model", profile.actor_id),
                temperature_profile="balanced",
                max_output_tokens=700,
                metadata={"profile_kind": "provider_generation_mock"},
            )
            for profile in investigators
        )
    return AiSandboxGeneratedPartyArtifact.build(
        party_id=f"{variant['party_id_prefix']}-{players}pl",
        language=request.language,
        kp_profile=AiSandboxGeneratedKpProfileRef.build(
            actor_id="keeper",
            display_name="AI KP",
            public_style_fingerprint=_fp("kp-public-style", prefix),
            kp_only_style_fingerprint=_fp("kp-private-style", prefix),
            model_binding_id="binding-kp",
            language=request.language,
            metadata={
                "scope": "kp_profile_ref",
                "keeper_style": str(variant["keeper_style"]),
                "pacing": str(variant["kp_pacing"]),
                "kp_pacing_label": str(behavior_summary["kp_pacing_label"]),
                "variant_behavior_label": str(behavior_summary["behavior_label"]),
                "safety_boundary": "sandbox evidence only",
                "variant": request.variant,
                "seed": request.seed,
                "variant_fingerprint": generated_variant_fingerprint(
                    request.variant,
                    request.seed,
                ),
            },
        ),
        investigator_profiles=tuple(investigators),
        model_bindings=tuple(bindings),
        party_public_summary_fingerprint=_fp("party-public", prefix, str(players)),
        party_private_summary_fingerprint=_fp("party-private", prefix, str(players)),
        generation_profile_id="provider-generation-party-mock",
        metadata={
            "phase": "27c",
            "storage": "fingerprint_only",
            "quality_profile": "distinct_investigator_roster",
            "variant": request.variant,
            "seed": request.seed,
            "variant_fingerprint": generated_variant_fingerprint(
                request.variant,
                request.seed,
            ),
            "variant_behavior_label": str(behavior_summary["behavior_label"]),
            "variant_behavior_summary": str(behavior_summary["summary"]),
            "variant_behavior_fingerprint": str(
                behavior_summary["variant_behavior_fingerprint"]
            ),
            "party_archetype_profile": _join_pipe(
                behavior_summary["party_archetype_labels"]
            ),
            "rule_cue_profile": _join_csv(behavior_summary["rule_cue_profile"]),
            "clue_progression_labels": _join_pipe(
                behavior_summary["clue_progression_labels"]
            ),
            "player_archetype_hints": _join_pipe(player_hints),
            "investigator_count": str(players),
        },
    )


def _build_run_request(
    *,
    request: AiSandboxProviderGenerationRequest,
    scenario_artifact: AiSandboxGeneratedScenarioArtifact,
    party_artifact: AiSandboxGeneratedPartyArtifact,
    scenario_policy: AiSandboxGeneratedScenarioPolicy,
    party_policy: AiSandboxGeneratedPartyPolicy,
) -> AiSandboxFullAutoRunRequest:
    return AiSandboxFullAutoRunRequest.build(
        run_id=f"{request.request_id}-full-auto-run",
        mode=AiSandboxFullAutoMode.PROVIDER_BACKED_SANDBOX,
        scenario_ref=scenario_policy.to_full_auto_scenario_ref(scenario_artifact),
        party_ref=party_policy.to_full_auto_party_ref(party_artifact),
        actors=party_policy.to_full_auto_actor_plans(party_artifact),
        model_profiles=party_policy.to_full_auto_model_profile_refs(party_artifact),
        loop_policy=AiSandboxFullAutoLoopPolicy(
            max_rounds=request.max_rounds,
            max_investigators=4,
            allow_ai_kp=True,
            allow_ai_players=True,
            stop_on_safety=True,
            stop_on_combat_or_san=True,
            stop_on_dice_required=True,
            stop_on_repeated_action_loop=True,
            drift_warning_ack=True,
            sandbox_only_ack=True,
            non_authoritative_ack=True,
        ),
        safety_policy=AiSandboxFullAutoSafetyPolicy(
            require_visibility_validation=True,
            require_secret_scan=True,
            require_raw_output_sanitization=True,
            require_human_review_for_handoff=True,
            forbid_canonical_mutation=True,
            forbid_auto_approve=True,
            forbid_table_loop=True,
        ),
        output_dir=request.output_dir,
        requested_by="provider-generation-service",
        metadata={"phase": "25a", "artifact_only": "true"},
    )


def _scenario_variant(variant: str, seed: str) -> Mapping[str, Any]:
    suffix = _seed_suffix(seed)
    if variant == "locked-museum":
        return {
            "title": f"Locked Museum Sandbox Scenario{suffix}",
            "scenario_id": _variant_id("scenario-provider-generation-locked-museum", seed),
            "public_premise": (
                "Inside the sealed Calder Museum, a moonlit fossil gallery ticks "
                f"like a clock while curator badges vanish from locked cases{suffix}."
            ),
            "opening_scene": (
                "At 12:03 a.m., the fossil hall clock strikes thirteen and the "
                "night guard asks the investigators to find the missing curator badge."
            ),
            "location_names": (
                f"Calder Museum moonlit atrium{suffix}",
                f"Fossil gallery with ticking display cases{suffix}",
                f"Restoration vault below the sealed exhibit{suffix}",
            ),
            "npc_names": (
                f"Night Guard Wen{suffix}",
                f"Assistant Curator Vale{suffix}",
                f"Missing donor in the restoration ledger{suffix}",
            ),
            "clue_names": (
                f"Locked exhibit label{suffix}",
                f"Archive acquisition record{suffix}",
                f"Security log chime sequence{suffix}",
                f"Hidden mechanism under the restoration vault{suffix}",
                f"Torn gala invitation{suffix}",
            ),
            "quality_profile": "locked_museum_investigation",
        }
    if variant == "midnight-train":
        return {
            "title": f"Midnight Train Sandbox Scenario{suffix}",
            "scenario_id": _variant_id("scenario-provider-generation-midnight-train", seed),
            "public_premise": (
                "On the midnight Aster Line, the dining car windows show the "
                f"wrong coastline and a conductor's punch marks impossible stations{suffix}."
            ),
            "opening_scene": (
                "At 12:17 a.m., the brake lantern swings by itself while the "
                "conductor asks the investigators to find a passenger who boarded twice."
            ),
            "location_names": (
                f"Aster Line rain-streaked dining car{suffix}",
                f"Baggage car with salt-damp trunks{suffix}",
                f"Observation platform under a black signal lamp{suffix}",
            ),
            "npc_names": (
                f"Conductor Marlowe{suffix}",
                f"Sleeping porter Imani{suffix}",
                f"Passenger listed twice on the manifest{suffix}",
            ),
            "clue_names": (
                f"Twice-punched ticket{suffix}",
                f"Passenger rumor in the dining carriage{suffix}",
                f"Conductor's impossible timetable{suffix}",
                f"Brake mark on the observation carriage{suffix}",
                f"Salt-stained timetable{suffix}",
            ),
            "quality_profile": "midnight_train_investigation",
        }
    return {
        "title": f"Fog Hotel Sandbox Scenario{suffix}",
        "scenario_id": _variant_id("scenario-provider-generation-001", seed),
        "public_premise": (
            "At the fog-choked Hotel Eon, room numbers change after midnight "
            f"and wet footprints lead from the lobby ledger to the roof tank{suffix}."
        ),
        "opening_scene": (
            "At 11:47 p.m., the lobby bell rings from the sealed service stair "
            "while the clerk asks the investigators to find the Room 313 guest."
        ),
        "location_names": (
            f"Hotel Eon rain-lit lobby{suffix}",
            f"Service stair with wet footprints{suffix}",
            f"Roof water tank above Room 313{suffix}",
        ),
        "npc_names": (
            f"Night Clerk Lin{suffix}",
            f"Silent elevator operator{suffix}",
            f"Missing guest of Room 313{suffix}",
        ),
        "clue_names": (
            f"Room 313 wet brass key{suffix}",
            f"Contradictory guest ledger{suffix}",
            f"Elevator witness bell pattern{suffix}",
            f"Dream-stained room evidence on the water tank{suffix}",
            f"Damp matchbook{suffix}",
        ),
        "quality_profile": "fog_hotel_investigation",
    }


def _party_variant(variant: str, seed: str) -> Mapping[str, Any]:
    suffix = _seed_suffix(seed)
    if variant == "locked-museum":
        return {
            "prefix": f"Museum AI PL{suffix}",
            "party_id_prefix": _variant_id("party-provider-generation-locked-museum", seed),
            "scenario_tie": f"Calder Museum sealed gallery{suffix}",
            "keeper_style": "locked-room antiquarian dread",
            "kp_pacing": "evidence-board escalation",
            "profile_templates": (
                _profile_template(
                    "museum provenance researcher",
                    "archival curator",
                    "bold",
                    "precise",
                    "records_and_objects",
                    ("library_use", "appraise"),
                    f"Recover the missing curator badge before the exhibit opens{suffix}.",
                    "Trusts catalog numbers more than witnesses.",
                    f"Authenticated a Calder Museum fossil that now ticks after midnight{suffix}.",
                    "Reads provenance chains and object damage like testimony.",
                ),
                _profile_template(
                    "night watch radio hobbyist",
                    "museum guard",
                    "steady",
                    "plainspoken",
                    "routes_and_sounds",
                    ("listen", "electrical_repair"),
                    f"Keep the museum staff from being blamed for the impossible chimes{suffix}.",
                    "Will not leave a colleague behind in a sealed wing.",
                    f"Heard a thirteen-count chime from a display case with no clock{suffix}.",
                    "Knows patrol routes and when a sound is out of place.",
                ),
                _profile_template(
                    "skeptical insurance inspector",
                    "claims investigator",
                    "careful",
                    "dry",
                    "fraud_and_access",
                    ("accounting", "spot_hidden"),
                    f"Prove whether the vanished badge is fraud or ritual evidence{suffix}.",
                    "Assumes every supernatural sign hides a mundane accomplice.",
                    f"Audited the locked cases the night before the gallery sealed itself{suffix}.",
                    "Checks locks, money trails, and contradictory alibis.",
                ),
                _profile_template(
                    "society columnist with a debt",
                    "newspaper society writer",
                    "social",
                    "charming",
                    "rumor_and_guest_lists",
                    ("charm", "psychology"),
                    f"Find the donor whose gala invitation is torn in the vault{suffix}.",
                    "Covers fear with gossip when silence would work better.",
                    f"Recognized the missing donor's handwriting on the torn invitation{suffix}.",
                    "Turns party gossip into actionable leads.",
                ),
            ),
        }
    if variant == "midnight-train":
        return {
            "prefix": f"Train AI PL{suffix}",
            "party_id_prefix": _variant_id("party-provider-generation-midnight-train", seed),
            "scenario_tie": f"Aster Line midnight train{suffix}",
            "keeper_style": "claustrophobic travel dread",
            "kp_pacing": "station-by-station clue pressure",
            "profile_templates": (
                _profile_template(
                    "signal tower mechanic",
                    "railway electrician",
                    "steady",
                    "plainspoken",
                    "systems_and_signals",
                    ("electrical_repair", "mechanical_repair"),
                    f"Explain why the black signal lamp answers no known switch{suffix}.",
                    "Cannot ignore a dangerous machine even when ordered away.",
                    f"Installed the signal box that now names impossible stations{suffix}.",
                    "Follows wires, brakes, and lamp codes.",
                ),
                _profile_template(
                    "dining car singer informant",
                    "traveling performer",
                    "social",
                    "charming",
                    "rumor_and_tickets",
                    ("charm", "listen"),
                    f"Learn why the missing passenger requested the same song twice{suffix}.",
                    "Fills every silence before hearing what it hides.",
                    f"Saw the same ticket punched in two different hands{suffix}.",
                    "Turns passenger rumors and songs into leads.",
                ),
                _profile_template(
                    "railway accident photographer",
                    "press photographer",
                    "bold",
                    "probing",
                    "visual_evidence",
                    ("photography", "spot_hidden"),
                    f"Capture proof of the passenger who boarded twice{suffix}.",
                    "Steps too close to danger for the perfect plate.",
                    f"Was assigned to document the Aster Line after a vanished signal crew{suffix}.",
                    "Photographs tickets, reflections, and impossible scenery.",
                ),
                _profile_template(
                    "company doctor with doubts",
                    "rail physician",
                    "careful",
                    "clinical",
                    "injury_and_witness",
                    ("first_aid", "psychology"),
                    f"Keep panic contained while proving what sickened the dining car{suffix}.",
                    "Downplays dread until symptoms become undeniable.",
                    f"Treated a passenger whose pulse matched the signal bell{suffix}.",
                    "Reads passengers and injuries under pressure.",
                ),
            ),
        }
    return {
        "prefix": f"AI PL{suffix}",
        "party_id_prefix": _variant_id("party-provider-generation", seed),
        "scenario_tie": f"Hotel Eon Room 313{suffix}",
        "keeper_style": "slow-burn investigative dread",
        "kp_pacing": "clue-forward escalation",
        "profile_templates": (
            _profile_template(
                "occult photojournalist",
                "newspaper photographer",
                "bold",
                "probing",
                "visual_evidence",
                ("spot_hidden", "photography"),
                f"Recover the last plate photograph of the Room 313 guest{suffix}.",
                "Freezes when a flashbulb catches standing water.",
                f"Was hired to document Hotel Eon before the rooms shifted{suffix}.",
                "Photographs evidence first and asks uncomfortable questions.",
            ),
                _profile_template(
                    "jazz singer informant",
                    "hotel lounge performer",
                    "social",
                    "charming",
                    "rumor_and_records",
                ("charm", "library_use"),
                f"Find out why the missing guest requested the same song nightly{suffix}.",
                "Hates silence after midnight and fills it too quickly.",
                    f"Heard the Room 313 guest whisper the roof tank number in a song{suffix}.",
                    "Turns rumors into leads and knows who lies in the lounge.",
                ),
                _profile_template(
                    "skeptical hotel physician",
                    "night doctor",
                    "careful",
                    "clinical",
                    "witness_and_injury",
                    ("psychology", "first_aid"),
                    f"Prove the hotel panic has a human cause before dawn{suffix}.",
                    "Dismisses omens until they become physical evidence.",
                    f"Signed the missing Room 313 guest into the Hotel Eon clinic ledger{suffix}.",
                    "Reads people and injuries, but resists supernatural explanations.",
                ),
                _profile_template(
                    "union elevator mechanic",
                    "maintenance foreman",
                    "steady",
                    "plainspoken",
                    "systems_and_sounds",
                    ("mechanical_repair", "listen"),
                    f"Keep workers from being blamed for the shifting elevator bells{suffix}.",
                    "Won't abandon a trapped person, even when the route is unsafe.",
                    f"Recognizes the service stair bell sequence as impossible{suffix}.",
                    "Follows mechanical inconsistencies and protects the crew.",
                ),
            ),
        }


def _profile_template(
    archetype: str,
    occupation: str,
    risk_tolerance: str,
    social_style: str,
    investigation_style: str,
    skill_focus_tags: tuple[str, str],
    motivation: str,
    flaw_or_fear: str,
    personal_hook: str,
    public_summary: str,
) -> Mapping[str, Any]:
    return {
        "archetype": archetype,
        "occupation": occupation,
        "risk_tolerance": risk_tolerance,
        "social_style": social_style,
        "investigation_style": investigation_style,
        "skill_focus_tags": skill_focus_tags,
        "motivation": motivation,
        "flaw_or_fear": flaw_or_fear,
        "personal_hook": personal_hook,
        "public_summary": public_summary,
    }


def _seed_suffix(seed: str) -> str:
    return "" if seed == DEFAULT_GENERATED_SEED else f" [{seed}]"


def _variant_id(base: str, seed: str) -> str:
    return base if seed == DEFAULT_GENERATED_SEED else f"{base}-{seed}"


def _provider_failure_status(
    output: AiSandboxProviderGenerationProviderResult,
) -> str | None:
    status = output.status.strip().casefold()
    if status != "ok":
        return status if status else "provider_error"
    if not isinstance(output.safe_payload, Mapping):
        return "invalid_output"
    if _contains_forbidden_marker(output.safe_payload):
        return "safety_stop"
    return None


def _stop_reason_for_status(status: str, *, scenario: bool) -> AiSandboxFullAutoStopReason:
    normalized = status.strip().casefold()
    if normalized in {"safety_stop", "json_schema_unsafe_marker"}:
        return AiSandboxFullAutoStopReason.SAFETY_STOP
    if normalized in {
        "invalid_output",
        "invalid_json",
        "collector_mismatch",
        "json_parse_failed",
        "json_schema_missing_required_field",
        "json_schema_wrong_type",
        "unsupported_contract_stage",
    }:
        return (
            AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED
            if scenario
            else AiSandboxFullAutoStopReason.ACTOR_GENERATION_FAILED
        )
    return AiSandboxFullAutoStopReason.PROVIDER_ERROR


def _validate_request(
    request: AiSandboxProviderGenerationRequest,
) -> AiSandboxProviderGenerationValidationResult:
    errors: list[AiSandboxProviderGenerationViolation] = []
    if request.players < 2 or request.players > 4:
        errors.append(_violation("invalid_player_count", "players must be 2..4.", "players"))
    if request.max_rounds < 1:
        errors.append(_violation("invalid_max_rounds", "max_rounds must be positive.", "max_rounds"))
    if request.variant not in SUPPORTED_GENERATED_VARIANTS:
        errors.append(
            _violation(
                "unsupported_variant",
                "variant must be one of the supported generated presets.",
                "variant",
            )
        )
    if not is_safe_generated_seed(request.seed):
        errors.append(_violation("unsafe_seed", "seed must be a safe short token.", "seed"))
    required_acks = {
        "sandbox_only_ack": request.sandbox_only_ack,
        "artifact_only_ack": request.artifact_only_ack,
        "non_authoritative_ack": request.non_authoritative_ack,
        "no_db_write_ack": request.no_db_write_ack,
        "no_review_enqueue_ack": request.no_review_enqueue_ack,
        "no_canonical_mutation_ack": request.no_canonical_mutation_ack,
        "no_table_loop_ack": request.no_table_loop_ack,
        "raw_body_never_persisted_ack": request.raw_body_never_persisted_ack,
    }
    for field, enabled in required_acks.items():
        if not enabled:
            errors.append(_violation("missing_ack", f"{field} is required.", field))
    if _contains_forbidden_marker(request.to_payload()):
        errors.append(_violation("unsafe_request", "request contains forbidden marker.", "request"))
    return AiSandboxProviderGenerationValidationResult(
        is_valid=not errors,
        violations=tuple(errors),
        sanitized_metadata=_metadata(request.metadata or {}),
    )


def _failure_result(
    *,
    request: AiSandboxProviderGenerationRequest,
    validation: AiSandboxProviderGenerationValidationResult,
    stop_reason: AiSandboxFullAutoStopReason,
    provider_called_count: int,
    scenario_artifact: AiSandboxGeneratedScenarioArtifact | None = None,
    party_artifact: AiSandboxGeneratedPartyArtifact | None = None,
    run_request: AiSandboxFullAutoRunRequest | None = None,
    run_plan: AiSandboxFullAutoRunPlan | None = None,
) -> AiSandboxProviderGenerationResult:
    return AiSandboxProviderGenerationResult(
        request_id=request.request_id,
        scenario_artifact=scenario_artifact,
        party_artifact=party_artifact,
        run_request=run_request,
        run_plan=run_plan,
        scenario_public_preview=None,
        scenario_kp_preview=None,
        party_public_preview=None,
        party_kp_preview=None,
        player_private_previews={},
        validation=validation,
        stop_reason=stop_reason,
        provider_called_count=provider_called_count,
        generation_fingerprint=stable_fingerprint(
            {
                "request": request.to_payload(),
                "validation": validation.to_payload(),
                "stop_reason": stop_reason.value,
                "provider_called_count": provider_called_count,
            }
        ),
    )


def _result_fingerprint(
    *,
    request: AiSandboxProviderGenerationRequest,
    scenario_artifact: AiSandboxGeneratedScenarioArtifact,
    party_artifact: AiSandboxGeneratedPartyArtifact,
    run_plan: AiSandboxFullAutoRunPlan,
) -> str:
    return stable_fingerprint(
        {
            "request": request.to_payload(),
            "scenario": scenario_artifact.to_payload(),
            "party": party_artifact.to_payload(),
            "run_plan": run_plan.plan_fingerprint,
            "not_authoritative": True,
            "canonical_state_mutated": False,
        }
    )


def _invalid(
    code: str,
    message: str,
    field: str,
    *,
    diagnostics: Mapping[str, Any] | None = None,
) -> AiSandboxProviderGenerationValidationResult:
    return AiSandboxProviderGenerationValidationResult(
        is_valid=False,
        violations=(_violation(code, message, field),),
        sanitized_metadata=_diagnostics_metadata(
            diagnostics,
            contract_stage=field,
            fallback_error_code=code,
        ),
    )


def _violation(code: str, message: str, field: str) -> AiSandboxProviderGenerationViolation:
    return AiSandboxProviderGenerationViolation(code=code, message=message, field=field)


def _contains_forbidden_marker(payload: Any) -> bool:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True) if not isinstance(payload, str) else payload
    lowered = _strip_allowed_boundary_text(text).casefold()
    return any(marker.casefold() in lowered for marker in FORBIDDEN_MARKERS)


def _diagnostics_metadata(
    diagnostics: Mapping[str, Any] | None,
    *,
    contract_stage: str,
    fallback_error_code: str,
) -> Mapping[str, Any]:
    if not diagnostics:
        return {
            "contract_stage": contract_stage,
            "contract_error_code": fallback_error_code,
            "raw_provider_body_persisted": False,
        }
    safe: JsonObject = {}
    for key in (
        "contract_stage",
        "contract_error_code",
        "missing_fields",
        "wrong_type_fields",
        "repair_attempted",
        "repair_success",
        "sanitized_output_shape",
        "raw_provider_body_persisted",
    ):
        if key not in diagnostics:
            continue
        value = diagnostics[key]
        if _contains_forbidden_marker(value):
            continue
        safe[key] = _safe_diagnostic_value(value)
    safe.setdefault("contract_stage", contract_stage)
    safe.setdefault("contract_error_code", fallback_error_code)
    safe["raw_provider_body_persisted"] = False
    return safe


def _safe_diagnostic_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            _text(key): _safe_diagnostic_value(item)
            for key, item in list(value.items())[:16]
            if not _contains_forbidden_marker(f"{key} {item}")
        }
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [
            _text(item)
            for item in list(value)[:16]
            if not _contains_forbidden_marker(item)
        ]
    if isinstance(value, bool):
        return value
    return _text(value)


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "no_table_loop_ack": "table-loop-ack-boundary",
        "table_loop_used": "table-loop-used-boundary",
        "no_review_enqueue_ack": "review-enqueue-ack-boundary",
        "review_enqueued": "review-enqueued-boundary",
        "no_canonical_mutation_ack": "canonical-mutation-ack-boundary",
        "canonical_state_mutated": "canonical-state-mutated-boundary",
        "raw_body_never_persisted_ack": "raw-body-never-persisted-ack-boundary",
        "raw_provider_body_persisted": "raw-provider-body-persisted-boundary",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
        normalized = normalized.replace(source.casefold(), replacement.casefold())
    return normalized


def _fp(*parts: str) -> str:
    return stable_fingerprint({"parts": list(parts)})


def generated_variant_behavior_summary(
    variant: str,
    seed: str = DEFAULT_GENERATED_SEED,
) -> JsonObject:
    normalized_variant = _normalize_variant(variant)
    normalized_seed = _normalize_seed(seed)
    profile = _VARIANT_BEHAVIOR_PROFILES.get(
        normalized_variant,
        _VARIANT_BEHAVIOR_PROFILES[DEFAULT_GENERATED_VARIANT],
    )
    payload: JsonObject = {
        "variant": normalized_variant,
        "seed": normalized_seed,
        "behavior_label": str(profile["behavior_label"]),
        "summary": str(profile["summary"]),
        "scenario_focus_labels": list(profile["scenario_focus_labels"]),
        "party_archetype_labels": list(profile["party_archetype_labels"]),
        "kp_pacing_label": str(profile["kp_pacing_label"]),
        "rule_cue_profile": list(profile["rule_cue_profile"]),
        "clue_progression_labels": list(profile["clue_progression_labels"]),
        "pressure_type": str(profile["pressure_type"]),
    }
    payload["variant_behavior_fingerprint"] = stable_fingerprint(payload)
    return payload


def generated_variant_fingerprint(variant: str, seed: str) -> str:
    return stable_fingerprint(
        {
            "variant": _normalize_variant(variant),
            "seed": _normalize_seed(seed),
            "supported_variants": list(SUPPORTED_GENERATED_VARIANTS),
        }
    )


def is_safe_generated_seed(seed: str) -> bool:
    normalized = _normalize_seed(seed)
    if normalized != seed:
        return False
    if len(normalized) > 64:
        return False
    if not normalized:
        return False
    if normalized[0] in ".-_":
        return False
    if any(character not in _SAFE_SEED_CHARACTERS for character in normalized):
        return False
    return not _contains_forbidden_marker(normalized)


def _normalize_variant(value: Any) -> str:
    return (_text(value) or DEFAULT_GENERATED_VARIANT).casefold()


def _normalize_seed(value: Any) -> str:
    return _text(value) or DEFAULT_GENERATED_SEED


def _join_csv(values: Any) -> str:
    if isinstance(values, str):
        return values
    if isinstance(values, Sequence):
        return ",".join(str(value) for value in values)
    return ""


def _join_pipe(values: Any) -> str:
    if isinstance(values, str):
        return values
    if isinstance(values, Sequence):
        return " | ".join(str(value) for value in values)
    return ""


def _pipe_metadata(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raw_values: Sequence[Any] = value.split("|")
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_values = value
    else:
        raw_values = (value,)
    safe_values: list[str] = []
    for item in raw_values:
        text = _text(item)
        if not text or _contains_forbidden_marker(text):
            continue
        if text not in safe_values:
            safe_values.append(text)
        if len(safe_values) >= 4:
            break
    return tuple(safe_values)


def _local_scenario_pack_context(
    request: AiSandboxProviderGenerationRequest,
) -> Mapping[str, Any]:
    value = dict(request.metadata or {}).get("local_scenario_pack_context")
    if not value or not isinstance(value, str):
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, Mapping) or _contains_forbidden_marker(payload):
        return {}
    return payload


def _pack_labels(
    context: Mapping[str, Any],
    *,
    section: str,
    zh_key: str,
    en_key: str,
    fallback: tuple[str, ...],
    minimum: int = 3,
) -> tuple[str, ...]:
    values: list[str] = []
    for item in _sequence(context.get(section)):
        mapping = item if isinstance(item, Mapping) else {}
        label = _text(mapping.get(zh_key) or mapping.get(en_key))
        if label and not _contains_forbidden_marker(label):
            values.append(label)
    for item in fallback:
        if len(values) >= minimum:
            break
        values.append(_text(item))
    return tuple(values[: max(minimum, len(values))])


def _sequence(value: Any) -> tuple[Any, ...]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(value)
    return ()


def _text(value: Any) -> str:
    return str(value or "").strip()[:160]


def _metadata(metadata: Mapping[str, Any]) -> Mapping[str, str]:
    safe: dict[str, str] = {}
    for key, value in list(metadata.items())[:16]:
        text = f"{key} {value}"
        if _contains_forbidden_marker(text):
            continue
        safe[_text(key)] = _text(value)
    return safe
