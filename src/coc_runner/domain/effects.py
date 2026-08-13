from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from coc_runner.domain.canonical_state import (
    CanonicalBeatFallbackOwnershipMode,
    CanonicalBeatStatus,
    CanonicalObjectiveActivationSource,
    CanonicalObjectiveAttributionMode,
    CanonicalObjectiveCompletionSource,
    CanonicalObjectiveConsequenceSource,
    CanonicalObjectiveStatus,
    CanonicalRevealSource,
    CanonicalSceneGateResidualOwnershipMode,
    CanonicalSceneGateResidualSource,
    CanonicalSceneGateSource,
    CanonicalSceneGateStatus,
    CanonicalSceneStatus,
    CanonicalUnresolvedResidualMode,
    CanonicalUnresolvedResidualScope,
    CanonicalUnresolvedResidualSourceKind,
    CanonicalUnresolvedSourceRef,
    CanonicalVisibilityScope,
)


class SceneRuntimeUpdate(BaseModel):
    scene_id: str
    status: CanonicalSceneStatus | None = None
    entered_at: datetime | None = None
    exited_at: datetime | None = None
    current_location_ref: str | None = None
    increment_entry_count: bool = False
    add_flags: list[str] = Field(default_factory=list)
    available_transitions: list[str] | None = None


class BeatRuntimeUpdate(BaseModel):
    beat_id: str
    status: CanonicalBeatStatus | None = None
    bound_scene_ids: list[str] | None = None
    activated_at: datetime | None = None
    completed_at: datetime | None = None
    last_changed_at: datetime | None = None
    increment_entry_count: bool = False
    add_flags: list[str] = Field(default_factory=list)


class BeatOwnedFallbackRuntimeUpdate(BaseModel):
    source_beat_id: str
    follow_up_beat_refs: list[str] | None = None
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] | None = None
    ownership_mode: CanonicalBeatFallbackOwnershipMode | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class SceneGateOwnedResidualRuntimeUpdate(BaseModel):
    target_scene_id: str
    gate_id: str | None = None
    residual_beat_refs: list[str] | None = None
    residual_gate_refs: list[str] | None = None
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] | None = None
    ownership_mode: CanonicalSceneGateResidualOwnershipMode | None = None
    residual_source: CanonicalSceneGateResidualSource | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class UnresolvedResidualRuntimeUpdate(BaseModel):
    unresolved_id: str
    source_beat_ids: list[str] | None = None
    residual_scene_refs: list[str] | None = None
    residual_beat_refs: list[str] | None = None
    residual_gate_refs: list[str] | None = None
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] | None = None
    unresolved_scope: CanonicalUnresolvedResidualScope | None = None
    unresolved_mode: CanonicalUnresolvedResidualMode | None = None
    unresolved_source_kind: CanonicalUnresolvedResidualSourceKind | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class SceneGateRuntimeUpdate(BaseModel):
    gate_id: str
    target_scene_id: str
    source_scene_id: str | None = None
    status: CanonicalSceneGateStatus | None = None
    source_kind: CanonicalSceneGateSource | None = None
    source_refs: list[str] | None = None
    available_from_scene_ids: list[str] | None = None
    last_changed_at: datetime | None = None


class ObjectiveRuntimeUpdate(BaseModel):
    objective_id: str
    text: str | None = None
    scene_id: str | None = None
    beat_id: str | None = None
    status: CanonicalObjectiveStatus | None = None
    activation_source: CanonicalObjectiveActivationSource | None = None
    completion_source: CanonicalObjectiveCompletionSource | None = None
    consequence_source: CanonicalObjectiveConsequenceSource | None = None
    attribution_mode: CanonicalObjectiveAttributionMode | None = None
    linked_next_beat_refs: list[str] | None = None
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None = None
    visibility_scope: CanonicalVisibilityScope | None = None
    visible_to: list[str] | None = None
    bound_scene_ids: list[str] | None = None
    triggered_gate_refs: list[str] | None = None
    triggered_beat_refs: list[str] | None = None
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] | None = None
    resolved_by_action_id: str | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class ClueRuntimeUpdate(BaseModel):
    clue_id: str
    discovered: bool | None = None
    revealed: bool | None = None
    reveal_source: CanonicalRevealSource | None = None
    fail_forward_revealed: bool | None = None
    visibility_scope: CanonicalVisibilityScope | None = None
    visible_to: list[str] | None = None
    owner_actor_ids: list[str] | None = None
    discovered_by_actor_ids: list[str] | None = None
    bound_scene_ids: list[str] | None = None


class NpcRuntimeUpdate(BaseModel):
    npc_id: str
    known_to_investigators: bool | None = None
    present_in_scene: bool | None = None
    active_scene_id: str | None = None
    clear_active_scene_id: bool = False
    stance: str | None = None
    add_state_tags: list[str] = Field(default_factory=list)
    visibility_scope: CanonicalVisibilityScope | None = None
    visible_to: list[str] | None = None


class WorldTimeAdvance(BaseModel):
    current_phase: str | None = None
    scene_transition_delta: int = 0
    last_advanced_at: datetime | None = None


class ThreatClockAdvance(BaseModel):
    pressure_level: int | None = None
    threat_level: int | None = None
    countdown_segments: int | None = None
    stalled: bool | None = None


class CanonicalStateEffectSet(BaseModel):
    active_scene_id: str | None = None
    active_beat_id: str | None = None
    completed_beat_ids: list[str] | None = None
    current_location_ref: str | None = None
    available_scene_gate_refs: list[str] | None = None
    scene_updates: list[SceneRuntimeUpdate] = Field(default_factory=list)
    beat_updates: list[BeatRuntimeUpdate] = Field(default_factory=list)
    beat_owned_fallback_updates: list[BeatOwnedFallbackRuntimeUpdate] = Field(default_factory=list)
    scene_gate_owned_residual_updates: list[SceneGateOwnedResidualRuntimeUpdate] = Field(
        default_factory=list
    )
    unresolved_residual_updates: list[UnresolvedResidualRuntimeUpdate] = Field(
        default_factory=list
    )
    scene_gate_updates: list[SceneGateRuntimeUpdate] = Field(default_factory=list)
    objective_updates: list[ObjectiveRuntimeUpdate] = Field(default_factory=list)
    clue_updates: list[ClueRuntimeUpdate] = Field(default_factory=list)
    npc_updates: list[NpcRuntimeUpdate] = Field(default_factory=list)
    world_time_advance: WorldTimeAdvance | None = None
    threat_clock_advance: ThreatClockAdvance | None = None
