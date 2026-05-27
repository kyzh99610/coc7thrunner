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


@dataclass(frozen=True)
class AiSandboxProviderGenerationRequest:
    request_id: str
    players: int
    max_rounds: int = 2
    language: str = "zh-CN"
    sample_id: str = "fog-hotel-provider-generation"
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

    @classmethod
    def build(
        cls,
        *,
        status: str = "ok",
        safe_payload: Mapping[str, Any] | None = None,
        raw_provider_body: str | None = None,
    ) -> "AiSandboxProviderGenerationProviderResult":
        return cls(
            status=_text(status) or "ok",
            safe_payload=dict(safe_payload or {}),
            raw_provider_body=_text(raw_provider_body) or None,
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
    sanitized_metadata: Mapping[str, str] | None = None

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

        scenario_output = provider_port.generate_scenario(
            {
                "request_id": request.request_id,
                "sample_id": request.sample_id,
                "language": request.language,
                "players": request.players,
            }
        )
        scenario_status = _provider_failure_status(scenario_output)
        if scenario_status is not None:
            return _failure_result(
                request=request,
                validation=_invalid(scenario_status, "Scenario generation failed.", "scenario"),
                stop_reason=_stop_reason_for_status(scenario_status, scenario=True),
                provider_called_count=1,
            )

        scenario_artifact = _build_scenario_artifact(request, scenario_output.safe_payload)
        if scenario_artifact is None:
            return _failure_result(
                request=request,
                validation=_invalid("scenario_invalid_output", "Scenario output is malformed.", "scenario"),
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
                "scenario_id": scenario_artifact.scenario_id,
            }
        )
        party_status = _provider_failure_status(party_output)
        if party_status is not None:
            return _failure_result(
                request=request,
                validation=_invalid(party_status, "Party generation failed.", "party"),
                stop_reason=_stop_reason_for_status(party_status, scenario=False),
                provider_called_count=2,
                scenario_artifact=scenario_artifact,
            )

        party_artifact = _build_party_artifact(request, party_output.safe_payload)
        if party_artifact is None:
            return _failure_result(
                request=request,
                validation=_invalid("party_invalid_output", "Party output is malformed.", "party"),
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
                sanitized_metadata=dict(request.metadata or {}),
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
    public_premise = _text(
        payload.get("public_premise")
        or (
            "At the fog-choked Hotel Eon, room numbers change after midnight "
            "and wet footprints lead from the lobby ledger to the roof tank."
        )
    )
    if not public_premise:
        return None
    title = _text(payload.get("title") or "Fog Hotel Sandbox Scenario")
    scenario_id = _text(payload.get("scenario_id") or "scenario-provider-generation-001")
    location_refs = (
        AiSandboxGeneratedLocationRef.build(
            location_id="loc-fog-hotel-lobby",
            display_name=_text(payload.get("location_name") or "Hotel Eon rain-lit lobby"),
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
            display_name="Service stair with wet footprints",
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
            display_name="Roof water tank above Room 313",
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
            display_name=_text(payload.get("npc_name") or "Night Clerk Lin"),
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
            display_name="Silent elevator operator",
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
            display_name="Missing guest of Room 313",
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
        display_name=_text(payload.get("public_clue") or "Brass room key"),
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
        display_name="Locked guest register",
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
        display_name="Elevator bell pattern",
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
        display_name="Chalk sigil on the water tank",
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
        display_name="Damp matchbook",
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
        or (
            "At 11:47 p.m., the lobby bell rings from the sealed service stair "
            "while the clerk asks the investigators to find the Room 313 guest."
        )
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
            "quality_profile": "fog_hotel_investigation",
            "location_count": "3",
            "npc_count": "3",
            "clue_count": "5",
            "core_clue_count": "3",
            "red_herring_count": "1",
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
    players = int(payload.get("players") or request.players)
    if players < 2 or players > 4:
        return None
    prefix = _text(payload.get("roster_prefix") or "AI PL")
    duplicate = payload.get("duplicate_actor_ids") is True
    profile_templates: tuple[Mapping[str, Any], ...] = (
        {
            "archetype": "occult photojournalist",
            "occupation": "newspaper photographer",
            "risk_tolerance": "bold",
            "social_style": "probing",
            "investigation_style": "visual_evidence",
            "skill_focus_tags": ("spot_hidden", "photography"),
            "motivation": "Recover the last plate photograph of the Room 313 guest.",
            "flaw_or_fear": "Freezes when a flashbulb catches standing water.",
            "personal_hook": "Was hired to document Hotel Eon before the rooms shifted.",
            "public_summary": "Photographs evidence first and asks uncomfortable questions.",
        },
        {
            "archetype": "skeptical hotel physician",
            "occupation": "night doctor",
            "risk_tolerance": "careful",
            "social_style": "clinical",
            "investigation_style": "witness_and_injury",
            "skill_focus_tags": ("psychology", "first_aid"),
            "motivation": "Prove the hotel panic has a human cause before dawn.",
            "flaw_or_fear": "Dismisses omens until they become physical evidence.",
            "personal_hook": "Signed the missing Room 313 guest into the Hotel Eon clinic ledger.",
            "public_summary": "Reads people and injuries, but resists supernatural explanations.",
        },
        {
            "archetype": "union elevator mechanic",
            "occupation": "maintenance foreman",
            "risk_tolerance": "steady",
            "social_style": "plainspoken",
            "investigation_style": "systems_and_sounds",
            "skill_focus_tags": ("mechanical_repair", "listen"),
            "motivation": "Keep workers from being blamed for the shifting elevator bells.",
            "flaw_or_fear": "Won't abandon a trapped person, even when the route is unsafe.",
            "personal_hook": "Recognizes the service stair bell sequence as impossible.",
            "public_summary": "Follows mechanical inconsistencies and protects the crew.",
        },
        {
            "archetype": "jazz singer informant",
            "occupation": "hotel lounge performer",
            "risk_tolerance": "social",
            "social_style": "charming",
            "investigation_style": "rumor_and_records",
            "skill_focus_tags": ("charm", "library_use"),
            "motivation": "Find out why the missing guest requested the same song nightly.",
            "flaw_or_fear": "Hates silence after midnight and fills it too quickly.",
            "personal_hook": "Heard the Room 313 guest whisper the roof tank number in a song.",
            "public_summary": "Turns rumors into leads and knows who lies in the lounge.",
        },
    )
    investigators: list[AiSandboxGeneratedInvestigatorProfileRef] = []
    for index in range(1, players + 1):
        actor_id = "investigator-1" if duplicate and index == 2 else f"investigator-{index}"
        template = profile_templates[index - 1]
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
                    "scenario_tie": "Hotel Eon Room 313",
                    "quality_profile": "distinct_m0_investigator",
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
        party_id=f"party-provider-generation-{players}pl",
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
                "keeper_style": "slow-burn investigative dread",
                "pacing": "clue-forward escalation",
                "safety_boundary": "sandbox evidence only",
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
    if normalized == "safety_stop":
        return AiSandboxFullAutoStopReason.SAFETY_STOP
    if normalized in {"invalid_output", "invalid_json", "collector_mismatch"}:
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
) -> AiSandboxProviderGenerationValidationResult:
    return AiSandboxProviderGenerationValidationResult(
        is_valid=False,
        violations=(_violation(code, message, field),),
    )


def _violation(code: str, message: str, field: str) -> AiSandboxProviderGenerationViolation:
    return AiSandboxProviderGenerationViolation(code=code, message=message, field=field)


def _contains_forbidden_marker(payload: Any) -> bool:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True) if not isinstance(payload, str) else payload
    lowered = _strip_allowed_boundary_text(text).casefold()
    return any(marker.casefold() in lowered for marker in FORBIDDEN_MARKERS)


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
