from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from coc_runner.compat import StrEnum
from coc_runner.domain.game_calendar import CalendarDate
from coc_runner.domain.combat import (
    COC7_FIGHTING_MANEUVER_RULE_REFERENCE,
    FightingManeuverEffect,
    NpcCombatStatus,
)


class CanonicalSceneStatus(StrEnum):
    LOCKED = "locked"
    AVAILABLE = "available"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    SUSPENDED = "suspended"


class CanonicalBeatStatus(StrEnum):
    LOCKED = "locked"
    UNLOCKED = "unlocked"
    CURRENT = "current"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    SUSPENDED = "suspended"


class CanonicalRevealSource(StrEnum):
    DIRECT = "direct"
    FAIL_FORWARD = "fail_forward"
    KEEPER_GRANTED = "keeper_granted"
    IMPORTED = "imported"
    UNKNOWN = "unknown"


class CanonicalVisibilityScope(StrEnum):
    PUBLIC = "public"
    INVESTIGATOR_PRIVATE = "investigator_private"
    KP_ONLY = "kp_only"
    SHARED_SUBSET = "shared_subset"
    SHARED_CLUE = "shared_clue"
    HIDDEN_CLUE = "hidden_clue"
    SYSTEM_INTERNAL = "system_internal"


class CanonicalSceneGateStatus(StrEnum):
    LOCKED = "locked"
    AVAILABLE = "available"
    COMPLETED = "completed"


class CanonicalSceneGateSource(StrEnum):
    SCENARIO_START = "scenario_start"
    CLUE_DISCOVERY = "clue_discovery"
    BEAT_UNLOCK = "beat_unlock"
    BEAT_COMPLETION = "beat_completion"
    FAIL_FORWARD = "fail_forward"
    MANUAL_KEEPER_ACTION = "manual_keeper_action"
    SCENE_TRANSITION = "scene_transition"
    UNKNOWN = "unknown"


class CanonicalObjectiveStatus(StrEnum):
    LOCKED = "locked"
    AVAILABLE = "available"
    ACTIVE = "active"
    COMPLETED = "completed"
    HIDDEN = "hidden"


class CanonicalObjectiveCompletionSource(StrEnum):
    BEAT_CONSEQUENCE = "beat_consequence"
    MANUAL_KEEPER_ACTION = "manual_keeper_action"
    AUTHORITATIVE_ACTION = "authoritative_action"
    SCENE_REVEAL = "scene_reveal"
    UNKNOWN = "unknown"


class CanonicalObjectiveActivationSource(StrEnum):
    SCENE_REVEAL = "scene_reveal"
    BEAT_FALLBACK = "beat_fallback"
    KEEPER_ACTION = "keeper_action"
    IMPORTED_SCAFFOLD = "imported_scaffold"
    UNKNOWN = "unknown"


class CanonicalObjectiveConsequenceSource(StrEnum):
    BEAT_CONSEQUENCE = "beat_consequence"
    MANUAL_KEEPER_ACTION = "manual_keeper_action"
    AUTHORITATIVE_ACTION = "authoritative_action"
    UNKNOWN = "unknown"


class CanonicalObjectiveAttributionMode(StrEnum):
    OBJECTIVE_SCOPED = "objective_scoped"
    SHARED_CONSEQUENCE = "shared_consequence"
    PARTIAL_ACTION_FALLBACK = "partial_action_fallback"
    ACTION_FALLBACK = "action_fallback"


class CanonicalBeatFallbackOwnershipMode(StrEnum):
    DEFAULT_NEXT_BEAT_PROGRESSION = "default_next_beat_progression"
    SHARED_DEFAULT_NEXT_BEAT_PROGRESSION = "shared_default_next_beat_progression"
    PARTIAL_ACTION_FALLBACK = "partial_action_fallback"
    ACTION_FALLBACK = "action_fallback"


class CanonicalSceneGateResidualOwnershipMode(StrEnum):
    SCENE_GATE_OWNED = "scene_gate_owned"
    SHARED_SCENE_GATE_OWNED = "shared_scene_gate_owned"
    PARTIAL_SCENE_GATE_FALLBACK = "partial_scene_gate_fallback"
    ACTION_FALLBACK = "action_fallback"


class CanonicalSceneGateResidualSource(StrEnum):
    SCENE_REVEAL = "scene_reveal"
    GATE_UNLOCK = "gate_unlock"
    SCENE_TRANSITION = "scene_transition"
    OTHER_SCENE_GATE_OWNED_RESIDUAL = "other_scene_gate_owned_residual"


class CanonicalUnresolvedResidualScope(StrEnum):
    ACTION_LEVEL = "action_level"
    BEAT_FOLLOW_UP = "beat_follow_up"
    MIXED_SCOPE = "mixed_scope"


class CanonicalUnresolvedResidualMode(StrEnum):
    AMBIGUOUS_MULTI_OBJECTIVE_CONSEQUENCE = "ambiguous_multi_objective_consequence"
    MIXED_SCENE_GATE_BEAT_OVERLAP = "mixed_scene_gate_beat_overlap"
    ACTION_LEVEL_MIXED_GATE_BEAT_OVERLAP = "action_level_mixed_gate_beat_overlap"
    ACTION_LEVEL_MIXED_SCENE_SOURCE_BATCH = "action_level_mixed_scene_source_batch"
    SHARED_ACTION_LEVEL_RESIDUAL = "shared_action_level_residual"
    OTHER_UNRESOLVED_RESIDUAL = "other_unresolved_residual"


class CanonicalUnresolvedResidualSourceKind(StrEnum):
    NEXT_BEAT_FOLLOW_UP = "next_beat_follow_up"
    ACTION_LEVEL_BATCH = "action_level_batch"
    SCENE_REVEAL_BATCH = "scene_reveal_batch"
    MIXED_SCENE_GATE_BEAT_BATCH = "mixed_scene_gate_beat_batch"


class CanonicalUnresolvedSourceRefKind(StrEnum):
    SCENE_REF = "scene_ref"
    GATE_REF = "gate_ref"
    BEAT_REF = "beat_ref"


class CanonicalUnresolvedSourceRefOrigin(StrEnum):
    ACTION_TRIGGERED_SCENE = "action_triggered_scene"
    ACTION_TRIGGERED_GATE = "action_triggered_gate"
    ACTION_TRIGGERED_BEAT = "action_triggered_beat"
    BEAT_OWNED_FOLLOW_UP = "beat_owned_follow_up"
    OBJECTIVE_TRIGGERED_GATE = "objective_triggered_gate"
    OBJECTIVE_TRIGGERED_BEAT = "objective_triggered_beat"
    OBJECTIVE_LINKED_NEXT_BEAT = "objective_linked_next_beat"
    SCENE_GATE_RESIDUAL_GATE = "scene_gate_residual_gate"
    SCENE_GATE_RESIDUAL_BEAT = "scene_gate_residual_beat"


class CanonicalUnresolvedSourceRefTargetKind(StrEnum):
    SCENE = "scene"
    BEAT = "beat"
    GATE = "gate"
    UNKNOWN = "unknown"


class CanonicalUnresolvedSourceRefOwnershipStatus(StrEnum):
    OWNED = "owned"
    SHARED_OWNED = "shared_owned"
    PARTIAL_FALLBACK = "partial_fallback"
    ACTION_FALLBACK = "action_fallback"
    UNRESOLVED = "unresolved"
    SHARED_UNRESOLVED = "shared_unresolved"


class CanonicalUnresolvedSourceRefVisibilityHint(StrEnum):
    TARGET_VISIBLE = "target_visible"
    TARGET_HIDDEN = "target_hidden"
    TARGET_MIXED = "target_mixed"
    TARGET_UNKNOWN = "target_unknown"


class WorldTimeState(BaseModel):
    current_phase: str | None = None
    scene_transition_count: int = Field(default=0, ge=0)
    last_advanced_at: datetime | None = None
    clock_configured: bool = False
    game_day: int = Field(default=1, ge=1)
    minute_of_day: int = Field(default=0, ge=0, lt=1440)
    calendar_day_one: CalendarDate | None = Field(default=None, exclude_if=lambda value: value is None)
    elapsed_minutes_total: int = Field(default=0, ge=0)
    last_advance_minutes: int = Field(default=0, ge=0)
    clock_last_changed_at: datetime | None = None
    last_advance_reason: str | None = Field(
        default=None,
        max_length=200,
        description="Public-safe table-facing explanation supplied by the Keeper.",
    )


class ThreatClockState(BaseModel):
    pressure_level: int = Field(default=0, ge=0)
    threat_level: int = Field(default=0, ge=0)
    countdown_segments: int = Field(default=0, ge=0)
    stalled: bool = False


class SceneRuntimeState(BaseModel):
    scene_id: str
    status: CanonicalSceneStatus = CanonicalSceneStatus.LOCKED
    entry_count: int = Field(default=0, ge=0)
    last_entered_at: datetime | None = None
    last_exited_at: datetime | None = None
    current_location_ref: str | None = None
    available_transitions: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class BeatRuntimeState(BaseModel):
    beat_id: str
    status: CanonicalBeatStatus = CanonicalBeatStatus.LOCKED
    bound_scene_ids: list[str] = Field(default_factory=list)
    entry_count: int = Field(default=0, ge=0)
    last_activated_at: datetime | None = None
    last_completed_at: datetime | None = None
    last_changed_at: datetime | None = None
    flags: list[str] = Field(default_factory=list)


class BeatOwnedFallbackRuntimeState(BaseModel):
    source_beat_id: str
    follow_up_beat_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    ownership_mode: CanonicalBeatFallbackOwnershipMode | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class SceneGateOwnedResidualRuntimeState(BaseModel):
    target_scene_id: str
    gate_id: str | None = None
    residual_beat_refs: list[str] = Field(default_factory=list)
    residual_gate_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    ownership_mode: CanonicalSceneGateResidualOwnershipMode | None = None
    residual_source: CanonicalSceneGateResidualSource | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class CanonicalUnresolvedSourceRef(BaseModel):
    source_ref_id: str
    source_ref_kind: CanonicalUnresolvedSourceRefKind
    source_ref_origin: CanonicalUnresolvedSourceRefOrigin
    target_kind: CanonicalUnresolvedSourceRefTargetKind = (
        CanonicalUnresolvedSourceRefTargetKind.UNKNOWN
    )
    ownership_status: CanonicalUnresolvedSourceRefOwnershipStatus = (
        CanonicalUnresolvedSourceRefOwnershipStatus.UNRESOLVED
    )
    visibility_hint: CanonicalUnresolvedSourceRefVisibilityHint = (
        CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN
    )


class UnresolvedResidualRuntimeState(BaseModel):
    unresolved_id: str
    source_beat_ids: list[str] = Field(default_factory=list)
    residual_scene_refs: list[str] = Field(default_factory=list)
    residual_beat_refs: list[str] = Field(default_factory=list)
    residual_gate_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    unresolved_scope: CanonicalUnresolvedResidualScope | None = None
    unresolved_mode: CanonicalUnresolvedResidualMode | None = None
    unresolved_source_kind: CanonicalUnresolvedResidualSourceKind | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class SceneGateRuntimeState(BaseModel):
    gate_id: str
    target_scene_id: str
    source_scene_id: str | None = None
    status: CanonicalSceneGateStatus = CanonicalSceneGateStatus.LOCKED
    source_kind: CanonicalSceneGateSource = CanonicalSceneGateSource.UNKNOWN
    source_refs: list[str] = Field(default_factory=list)
    available_from_scene_ids: list[str] = Field(default_factory=list)
    last_changed_at: datetime | None = None


class ClueRuntimeState(BaseModel):
    clue_id: str
    discovered: bool = False
    revealed: bool = False
    reveal_source: CanonicalRevealSource | None = None
    fail_forward_revealed: bool = False
    visibility_scope: CanonicalVisibilityScope = CanonicalVisibilityScope.KP_ONLY
    visible_to: list[str] = Field(default_factory=list)
    owner_actor_ids: list[str] = Field(default_factory=list)
    discovered_by_actor_ids: list[str] = Field(default_factory=list)
    bound_scene_ids: list[str] = Field(default_factory=list)


class FightingManeuverEffectState(BaseModel):
    effect_id: str = Field(min_length=1, max_length=120)
    effect: FightingManeuverEffect
    effect_label: str = Field(min_length=1, max_length=80)
    source_actor_id: str = Field(min_length=1, max_length=80)
    source_actor_name: str = Field(min_length=1, max_length=80)
    subject_label: str | None = Field(default=None, min_length=1, max_length=80)
    applied_round: int = Field(ge=1)
    next_melee_penalty_dice_remaining: int = Field(
        default=0,
        ge=0,
        le=1,
        exclude_if=lambda value: value == 0,
    )
    rules_reference: str = COC7_FIGHTING_MANEUVER_RULE_REFERENCE
    applied_at: datetime

    @model_validator(mode="after")
    def validate_effect_shape(self) -> "FightingManeuverEffectState":
        if self.effect == FightingManeuverEffect.DISARM and self.subject_label is None:
            raise ValueError("a disarm effect requires a public subject label")
        expected_penalty = int(
            self.effect == FightingManeuverEffect.CREATE_DISADVANTAGE
        )
        if self.next_melee_penalty_dice_remaining != expected_penalty:
            raise ValueError(
                "only create_disadvantage carries one next-melee penalty die"
            )
        return self


NpcFightingManeuverEffectState = FightingManeuverEffectState


class NpcRuntimeState(BaseModel):
    npc_id: str
    known_to_investigators: bool = False
    present_in_scene: bool = False
    active_scene_id: str | None = None
    stance: str = Field(default="neutral", min_length=1)
    state_tags: list[str] = Field(default_factory=list)
    combat_capable: bool = Field(default=False, exclude_if=lambda value: not value)
    max_hit_points: int | None = Field(
        default=None,
        ge=1,
        le=999,
        exclude_if=lambda value: value is None,
    )
    current_hit_points: int | None = Field(
        default=None,
        ge=0,
        le=999,
        exclude_if=lambda value: value is None,
    )
    combat_status: NpcCombatStatus | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    firearm_loaded_ammo: int | None = Field(
        default=None,
        ge=0,
        le=500,
        exclude_if=lambda value: value is None,
    )
    firearm_reserve_ammo: int | None = Field(
        default=None,
        ge=0,
        le=5000,
        exclude_if=lambda value: value is None,
    )
    firearm_malfunctioned: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    firearm_repair_actions_remaining: int | None = Field(
        default=None,
        ge=1,
        le=5,
        exclude_if=lambda value: value is None,
    )
    firearm_aimed_target_actor_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=80,
        exclude_if=lambda value: value is None,
    )
    fighting_maneuver_effects: list[NpcFightingManeuverEffectState] = Field(
        default_factory=list,
        max_length=8,
        exclude_if=lambda value: not value,
    )
    visibility_scope: CanonicalVisibilityScope = CanonicalVisibilityScope.KP_ONLY
    visible_to: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_firearm_repair_state(self) -> "NpcRuntimeState":
        if (
            self.firearm_repair_actions_remaining is not None
            and not self.firearm_malfunctioned
        ):
            raise ValueError("NPC firearm repair progress requires a malfunction")
        if (
            self.firearm_malfunctioned
            and self.firearm_aimed_target_actor_id is not None
        ):
            raise ValueError("a malfunctioned NPC firearm cannot retain aim")
        effect_ids = [effect.effect_id for effect in self.fighting_maneuver_effects]
        if len(effect_ids) != len(set(effect_ids)):
            raise ValueError("NPC fighting maneuver effect ids must be unique")
        return self


class ObjectiveRuntimeState(BaseModel):
    objective_id: str
    text: str = Field(min_length=1)
    scene_id: str | None = None
    beat_id: str | None = None
    status: CanonicalObjectiveStatus = CanonicalObjectiveStatus.ACTIVE
    activation_source: CanonicalObjectiveActivationSource | None = None
    completion_source: CanonicalObjectiveCompletionSource | None = None
    consequence_source: CanonicalObjectiveConsequenceSource | None = None
    attribution_mode: CanonicalObjectiveAttributionMode | None = None
    linked_next_beat_refs: list[str] = Field(default_factory=list)
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None = None
    visibility_scope: CanonicalVisibilityScope = CanonicalVisibilityScope.PUBLIC
    visible_to: list[str] = Field(default_factory=list)
    bound_scene_ids: list[str] = Field(default_factory=list)
    triggered_gate_refs: list[str] = Field(default_factory=list)
    triggered_beat_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    resolved_by_action_id: str | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)
    last_changed_at: datetime | None = None


class NpcLastSeenState(BaseModel):
    scene_title: str = Field(min_length=1)
    observed_at: datetime


class CanonicalWorldState(BaseModel):
    schema_version: int = Field(default=1, ge=1)
    active_scene_id: str | None = None
    active_beat_id: str | None = None
    completed_beat_ids: list[str] = Field(default_factory=list)
    current_location_ref: str | None = None
    world_time_state: WorldTimeState = Field(default_factory=WorldTimeState)
    threat_clock_state: ThreatClockState = Field(default_factory=ThreatClockState)
    available_scene_gate_refs: list[str] = Field(default_factory=list)
    scene_runtime: dict[str, SceneRuntimeState] = Field(default_factory=dict)
    beat_runtime: dict[str, BeatRuntimeState] = Field(default_factory=dict)
    beat_owned_fallback_runtime: dict[str, BeatOwnedFallbackRuntimeState] = Field(default_factory=dict)
    scene_gate_owned_residual_runtime: dict[str, SceneGateOwnedResidualRuntimeState] = Field(
        default_factory=dict
    )
    unresolved_residual_runtime: dict[str, UnresolvedResidualRuntimeState] = Field(
        default_factory=dict
    )
    scene_gate_runtime: dict[str, SceneGateRuntimeState] = Field(default_factory=dict)
    objective_runtime: dict[str, ObjectiveRuntimeState] = Field(default_factory=dict)
    clue_runtime: dict[str, ClueRuntimeState] = Field(default_factory=dict)
    npc_runtime: dict[str, NpcRuntimeState] = Field(default_factory=dict)
    npc_last_seen_by_actor: dict[str, dict[str, NpcLastSeenState]] = Field(
        default_factory=dict, exclude_if=lambda value: not value,
    )


class CanonicalSceneProjection(BaseModel):
    scene_id: str
    title: str | None = None
    phase: str | None = None
    status: CanonicalSceneStatus
    entry_count: int = Field(default=0, ge=0)
    is_active: bool = False
    available_transitions: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class CanonicalBeatProjection(BaseModel):
    beat_id: str
    title: str | None = None
    status: CanonicalBeatStatus
    bound_scene_ids: list[str] = Field(default_factory=list)
    entry_count: int = Field(default=0, ge=0)
    flags: list[str] = Field(default_factory=list)


class CanonicalBeatOwnedFallbackProjection(BaseModel):
    source_beat_id: str
    source_beat_title: str | None = None
    follow_up_beat_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    ownership_mode: CanonicalBeatFallbackOwnershipMode | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)


class CanonicalSceneGateOwnedResidualProjection(BaseModel):
    target_scene_id: str
    target_scene_title: str | None = None
    gate_id: str | None = None
    residual_beat_refs: list[str] = Field(default_factory=list)
    residual_gate_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    ownership_mode: CanonicalSceneGateResidualOwnershipMode | None = None
    residual_source: CanonicalSceneGateResidualSource | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)


class CanonicalUnresolvedResidualProjection(BaseModel):
    unresolved_id: str
    source_beat_ids: list[str] = Field(default_factory=list)
    residual_scene_refs: list[str] = Field(default_factory=list)
    residual_beat_refs: list[str] = Field(default_factory=list)
    residual_gate_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    unresolved_scope: CanonicalUnresolvedResidualScope | None = None
    unresolved_mode: CanonicalUnresolvedResidualMode | None = None
    unresolved_source_kind: CanonicalUnresolvedResidualSourceKind | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)


class CanonicalSceneGateProjection(BaseModel):
    gate_id: str
    target_scene_id: str
    target_scene_title: str | None = None
    source_scene_id: str | None = None
    status: CanonicalSceneGateStatus
    source_kind: CanonicalSceneGateSource
    source_refs: list[str] = Field(default_factory=list)
    available_from_scene_ids: list[str] = Field(default_factory=list)


class CanonicalClueProjection(BaseModel):
    clue_id: str
    title: str | None = None
    status: str | None = None
    discovered: bool = False
    revealed: bool = False
    reveal_source: CanonicalRevealSource | None = None
    fail_forward_revealed: bool = False
    owner_actor_ids: list[str] = Field(default_factory=list)
    visible_to: list[str] = Field(default_factory=list)


class CanonicalObjectiveProjection(BaseModel):
    objective_id: str
    text: str = Field(min_length=1)
    scene_id: str | None = None
    scene_title: str | None = None
    beat_id: str | None = None
    status: CanonicalObjectiveStatus
    activation_source: CanonicalObjectiveActivationSource | None = None
    completion_source: CanonicalObjectiveCompletionSource | None = None
    consequence_source: CanonicalObjectiveConsequenceSource | None = None
    attribution_mode: CanonicalObjectiveAttributionMode | None = None
    triggered_gate_refs: list[str] = Field(default_factory=list)
    triggered_beat_refs: list[str] = Field(default_factory=list)
    linked_next_beat_refs: list[str] = Field(default_factory=list)
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] = Field(default_factory=list)
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None = None
    applied_by_action_id: str | None = None
    applied_at_version: int | None = Field(default=None, ge=1)


class CanonicalNpcProjection(BaseModel):
    npc_id: str
    name: str | None = None
    role: str | None = None
    known_to_investigators: bool = False
    present_in_scene: bool = False
    active_scene_id: str | None = None
    last_seen_scene_title: str | None = Field(default=None, exclude_if=lambda value: value is None)
    last_seen_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    stance: str = Field(default="neutral", min_length=1)
    personal_stance: str | None = Field(default=None, exclude_if=lambda value: value is None)
    state_tags: list[str] = Field(default_factory=list)
    combat_capable: bool = Field(default=False, exclude_if=lambda value: not value)
    max_hit_points: int | None = Field(
        default=None,
        ge=1,
        le=999,
        exclude_if=lambda value: value is None,
    )
    current_hit_points: int | None = Field(
        default=None,
        ge=0,
        le=999,
        exclude_if=lambda value: value is None,
    )
    combat_status: NpcCombatStatus | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    fighting_maneuver_effects: list[NpcFightingManeuverEffectState] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
    )


class CanonicalWorldProjection(BaseModel):
    active_scene_id: str | None = None
    active_scene_title: str | None = None
    active_beat_id: str | None = None
    completed_beat_ids: list[str] = Field(default_factory=list)
    current_location_ref: str | None = None
    world_time_state: WorldTimeState = Field(default_factory=WorldTimeState)
    threat_clock_state: ThreatClockState = Field(default_factory=ThreatClockState)
    available_scene_gate_refs: list[str] = Field(default_factory=list)
    scenes: list[CanonicalSceneProjection] = Field(default_factory=list)
    beats: list[CanonicalBeatProjection] = Field(default_factory=list)
    beat_owned_fallbacks: list[CanonicalBeatOwnedFallbackProjection] = Field(default_factory=list)
    scene_gate_owned_residuals: list[CanonicalSceneGateOwnedResidualProjection] = Field(
        default_factory=list
    )
    unresolved_residuals: list[CanonicalUnresolvedResidualProjection] = Field(
        default_factory=list
    )
    scene_gates: list[CanonicalSceneGateProjection] = Field(default_factory=list)
    objectives: list[CanonicalObjectiveProjection] = Field(default_factory=list)
    clues: list[CanonicalClueProjection] = Field(default_factory=list)
    npcs: list[CanonicalNpcProjection] = Field(default_factory=list)
