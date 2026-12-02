from __future__ import annotations

from datetime import datetime
from dataclasses import dataclass

from coc_runner.domain.canonical_state import (
    BeatOwnedFallbackRuntimeState,
    BeatRuntimeState,
    CanonicalObjectiveActivationSource,
    CanonicalObjectiveAttributionMode,
    CanonicalBeatFallbackOwnershipMode,
    CanonicalSceneGateResidualOwnershipMode,
    CanonicalSceneGateResidualSource,
    CanonicalBeatStatus,
    CanonicalObjectiveCompletionSource,
    CanonicalObjectiveConsequenceSource,
    CanonicalObjectiveStatus,
    CanonicalRevealSource,
    CanonicalSceneGateSource,
    CanonicalUnresolvedResidualMode,
    CanonicalUnresolvedResidualScope,
    CanonicalUnresolvedResidualSourceKind,
    CanonicalUnresolvedSourceRef,
    CanonicalUnresolvedSourceRefKind,
    CanonicalUnresolvedSourceRefOrigin,
    CanonicalUnresolvedSourceRefOwnershipStatus,
    CanonicalUnresolvedSourceRefTargetKind,
    CanonicalUnresolvedSourceRefVisibilityHint,
    SceneGateOwnedResidualRuntimeState,
    CanonicalSceneGateStatus,
    CanonicalSceneStatus,
    CanonicalVisibilityScope,
    CanonicalWorldState,
    ClueRuntimeState,
    NpcRuntimeState,
    ObjectiveRuntimeState,
    SceneGateRuntimeState,
    SceneRuntimeState,
    ThreatClockState,
    UnresolvedResidualRuntimeState,
    WorldTimeState,
)
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import (
    CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
    ActiveSceneObjective,
    BeatConsequence,
    BeatCondition,
    ClueProgressState,
    CampaignNpcMemory,
    CompletedObjectiveRecord,
    MarkSceneObjectiveCompleteConsequence,
    ObjectiveOrigin,
    ScenarioBeat,
    ScenarioClue,
    ScenarioNPC,
    ScenarioProgressState,
    ScenarioScaffold,
    ScenarioScene,
    SceneState,
    VisibilityScope,
)
from coc_runner.domain.scenario_clue_routes import complete_clue_routes


@dataclass(frozen=True)
class ObjectiveConsequenceAttribution:
    triggered_gate_refs: list[str]
    triggered_beat_refs: list[str]
    attribution_mode: CanonicalObjectiveAttributionMode | None
    linked_next_beat_refs: list[str]
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None


@dataclass(frozen=True)
class BeatOwnedFallbackAttribution:
    source_beat_id: str
    follow_up_beat_refs: list[str]
    ownership_mode: CanonicalBeatFallbackOwnershipMode


@dataclass(frozen=True)
class SceneGateOwnedResidualAttribution:
    target_scene_id: str
    gate_id: str | None
    residual_beat_refs: list[str]
    residual_gate_refs: list[str]
    ownership_mode: CanonicalSceneGateResidualOwnershipMode
    residual_source: CanonicalSceneGateResidualSource


@dataclass(frozen=True)
class UnresolvedResidualAttribution:
    unresolved_id: str
    source_beat_ids: list[str]
    residual_scene_refs: list[str]
    residual_beat_refs: list[str]
    residual_gate_refs: list[str]
    normalized_source_refs: list[CanonicalUnresolvedSourceRef]
    unresolved_scope: CanonicalUnresolvedResidualScope
    unresolved_mode: CanonicalUnresolvedResidualMode
    unresolved_source_kind: CanonicalUnresolvedResidualSourceKind


def to_canonical_visibility_scope(
    visibility_scope: VisibilityScope | str,
) -> CanonicalVisibilityScope:
    if isinstance(visibility_scope, VisibilityScope):
        return CanonicalVisibilityScope(visibility_scope.value)
    return CanonicalVisibilityScope(str(visibility_scope))


def derive_reveal_source(
    *,
    discovered_via: str | None,
    activated_fail_forward_clues: set[str],
    clue_id: str,
) -> CanonicalRevealSource | None:
    normalized = (discovered_via or "").strip().lower()
    if clue_id in activated_fail_forward_clues or "fail_forward" in normalized:
        return CanonicalRevealSource.FAIL_FORWARD
    if normalized.startswith("import"):
        return CanonicalRevealSource.IMPORTED
    if normalized.startswith("keeper"):
        return CanonicalRevealSource.KEEPER_GRANTED
    if normalized:
        return CanonicalRevealSource.DIRECT
    return None


def resolve_canonical_beat_status(
    *,
    progress_state: ScenarioProgressState,
    beat_id: str,
) -> CanonicalBeatStatus:
    if beat_id in progress_state.completed_beats:
        return CanonicalBeatStatus.COMPLETED
    if beat_id in progress_state.blocked_beats:
        return CanonicalBeatStatus.BLOCKED
    if beat_id == progress_state.current_beat:
        return CanonicalBeatStatus.CURRENT
    if beat_id in progress_state.unlocked_beats:
        return CanonicalBeatStatus.UNLOCKED
    return CanonicalBeatStatus.LOCKED


def build_scene_gate_id(
    *,
    source_scene_id: str | None,
    target_scene_id: str,
) -> str:
    normalized_source = source_scene_id or "any"
    return f"gate:{normalized_source}->{target_scene_id}"


def _collect_scene_ids_from_condition(
    condition: BeatCondition | None,
) -> list[str]:
    if condition is None:
        return []
    collected: list[str] = []
    if condition.all_of:
        for nested in condition.all_of:
            collected.extend(_collect_scene_ids_from_condition(nested))
    if condition.any_of:
        for nested in condition.any_of:
            collected.extend(_collect_scene_ids_from_condition(nested))
    if condition.scene_is is not None and condition.scene_is.scene_id:
        collected.append(condition.scene_is.scene_id)
    if condition.current_scene_in is not None:
        collected.extend(condition.current_scene_in.scene_ids)
    ordered: list[str] = []
    for scene_id in collected:
        if scene_id and scene_id not in ordered:
            ordered.append(scene_id)
    return ordered


def collect_scene_ids_for_beat(
    *,
    scenario: ScenarioScaffold,
    beat: ScenarioBeat,
) -> list[str]:
    scene_ids: list[str] = [
        scene.scene_id
        for scene in scenario.scenes
        if any(objective.beat_id == beat.beat_id for objective in scene.scene_objectives)
    ]
    for condition in (
        beat.unlock_conditions or beat.unlock_when,
        beat.block_conditions or beat.block_when,
        beat.complete_conditions or beat.complete_when,
    ):
        for scene_id in _collect_scene_ids_from_condition(condition):
            if scene_id not in scene_ids:
                scene_ids.append(scene_id)
    return scene_ids


def _scene_for_objective(
    *,
    scenario: ScenarioScaffold,
    objective: ActiveSceneObjective | CompletedObjectiveRecord,
) -> ScenarioScene | None:
    if objective.scene_id is not None:
        return next(
            (scene for scene in scenario.scenes if scene.scene_id == objective.scene_id),
            None,
        )
    if objective.beat_id is not None:
        for scene in scenario.scenes:
            if any(item.beat_id == objective.beat_id for item in scene.scene_objectives):
                return scene
    return None


def build_objective_runtime_state(
    *,
    objective: ActiveSceneObjective | CompletedObjectiveRecord,
    scenario: ScenarioScaffold,
    status: CanonicalObjectiveStatus,
    current_time: datetime,
    activation_source: CanonicalObjectiveActivationSource | None = None,
    completion_source: CanonicalObjectiveCompletionSource | None = None,
    consequence_source: CanonicalObjectiveConsequenceSource | None = None,
    attribution_mode: CanonicalObjectiveAttributionMode | None = None,
    triggered_gate_refs: list[str] | None = None,
    triggered_beat_refs: list[str] | None = None,
    normalized_source_refs: list[CanonicalUnresolvedSourceRef] | None = None,
    linked_next_beat_refs: list[str] | None = None,
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None = None,
    resolved_by_action_id: str | None = None,
    applied_by_action_id: str | None = None,
    applied_at_version: int | None = None,
) -> ObjectiveRuntimeState:
    scene = _scene_for_objective(scenario=scenario, objective=objective)
    bound_scene_ids: list[str] = []
    visibility_scope = CanonicalVisibilityScope.PUBLIC
    visible_to: list[str] = []
    if normalized_source_refs is None:
        normalized_source_refs = []
    if scene is not None:
        bound_scene_ids.append(scene.scene_id)
        visibility_scope = to_canonical_visibility_scope(scene.visibility_scope)
        visible_to = list(scene.visible_to)
        definition = next((item for item in scene.scene_objectives if item.objective_id == objective.objective_id), None)
        if definition is not None and definition.keeper_only:
            visibility_scope = CanonicalVisibilityScope.KP_ONLY
            visible_to = []
    return ObjectiveRuntimeState(
        objective_id=objective.objective_id,
        text=objective.text,
        scene_id=objective.scene_id or (scene.scene_id if scene is not None else None),
        beat_id=objective.beat_id,
        status=status,
        activation_source=activation_source,
        completion_source=completion_source,
        consequence_source=consequence_source,
        attribution_mode=attribution_mode,
        linked_next_beat_refs=list(linked_next_beat_refs or []),
        next_beat_attribution_mode=next_beat_attribution_mode,
        visibility_scope=visibility_scope,
        visible_to=visible_to,
        bound_scene_ids=bound_scene_ids,
        triggered_gate_refs=list(triggered_gate_refs or []),
        triggered_beat_refs=list(triggered_beat_refs or []),
        normalized_source_refs=list(normalized_source_refs),
        resolved_by_action_id=resolved_by_action_id,
        applied_by_action_id=applied_by_action_id,
        applied_at_version=applied_at_version,
        last_changed_at=current_time,
    )


def resolve_objective_activation_source(
    *,
    origin: ObjectiveOrigin,
    source_action_id: str | None,
) -> CanonicalObjectiveActivationSource:
    if origin == ObjectiveOrigin.BEAT_FALLBACK:
        return CanonicalObjectiveActivationSource.BEAT_FALLBACK
    if source_action_id is None:
        return CanonicalObjectiveActivationSource.IMPORTED_SCAFFOLD
    if source_action_id.startswith("keeper-control-"):
        return CanonicalObjectiveActivationSource.KEEPER_ACTION
    return CanonicalObjectiveActivationSource.SCENE_REVEAL


def _build_synthetic_scene_objective(
    *,
    scene: ScenarioScene,
    objective_id: str,
    text: str,
    beat_id: str | None,
) -> ActiveSceneObjective:
    return ActiveSceneObjective(
        objective_id=objective_id,
        text=text,
        scene_id=scene.scene_id,
        beat_id=beat_id,
        origin=ObjectiveOrigin.SCENE,
        source_action_id=None,
        trigger_reason="canonical_scene_registration",
        resolved=False,
    )


def _build_synthetic_beat_objective(
    *,
    beat: ScenarioBeat,
    scene_id: str | None,
) -> ActiveSceneObjective:
    return ActiveSceneObjective(
        objective_id=f"beat:{beat.beat_id}",
        text=beat.scene_objective or beat.title,
        scene_id=scene_id,
        beat_id=beat.beat_id,
        origin=ObjectiveOrigin.BEAT_FALLBACK,
        source_action_id=None,
        trigger_reason="canonical_beat_fallback_registration",
        resolved=False,
    )


def _preserve_objective_runtime_metadata(
    *,
    computed_runtime: ObjectiveRuntimeState,
    existing_runtime: ObjectiveRuntimeState | None,
) -> ObjectiveRuntimeState:
    if existing_runtime is None:
        return computed_runtime
    if (
        computed_runtime.status == existing_runtime.status
        and existing_runtime.last_changed_at is not None
    ):
        computed_runtime.last_changed_at = existing_runtime.last_changed_at
    if (
        computed_runtime.activation_source is None
        and existing_runtime.activation_source is not None
    ):
        computed_runtime.activation_source = existing_runtime.activation_source
    if (
        computed_runtime.completion_source is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.completion_source is not None
    ):
        computed_runtime.completion_source = existing_runtime.completion_source
    if (
        computed_runtime.consequence_source is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.consequence_source is not None
    ):
        computed_runtime.consequence_source = existing_runtime.consequence_source
    if (
        computed_runtime.attribution_mode is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.attribution_mode is not None
    ):
        computed_runtime.attribution_mode = existing_runtime.attribution_mode
    if (
        not computed_runtime.triggered_gate_refs
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.triggered_gate_refs
    ):
        computed_runtime.triggered_gate_refs = list(existing_runtime.triggered_gate_refs)
    if (
        not computed_runtime.triggered_beat_refs
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.triggered_beat_refs
    ):
        computed_runtime.triggered_beat_refs = list(existing_runtime.triggered_beat_refs)
    if (
        not computed_runtime.normalized_source_refs
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.normalized_source_refs
    ):
        computed_runtime.normalized_source_refs = [
            item.model_copy(deep=True) for item in existing_runtime.normalized_source_refs
        ]
    if (
        not computed_runtime.linked_next_beat_refs
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.linked_next_beat_refs
    ):
        computed_runtime.linked_next_beat_refs = list(existing_runtime.linked_next_beat_refs)
    if (
        computed_runtime.next_beat_attribution_mode is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.next_beat_attribution_mode is not None
    ):
        computed_runtime.next_beat_attribution_mode = existing_runtime.next_beat_attribution_mode
    if (
        computed_runtime.resolved_by_action_id is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.resolved_by_action_id is not None
    ):
        computed_runtime.resolved_by_action_id = existing_runtime.resolved_by_action_id
    if (
        computed_runtime.applied_by_action_id is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.applied_by_action_id is not None
    ):
        computed_runtime.applied_by_action_id = existing_runtime.applied_by_action_id
    if (
        computed_runtime.applied_at_version is None
        and computed_runtime.status == CanonicalObjectiveStatus.COMPLETED
        and existing_runtime.applied_at_version is not None
    ):
        computed_runtime.applied_at_version = existing_runtime.applied_at_version
    return computed_runtime


def _objective_matches_consequence_mark(
    *,
    source_beat: ScenarioBeat,
    objective_mark: MarkSceneObjectiveCompleteConsequence,
    completed_objective: CompletedObjectiveRecord,
) -> bool:
    if objective_mark.objective_id is not None:
        return objective_mark.objective_id == completed_objective.objective_id
    if objective_mark.scene_id is not None and objective_mark.scene_id != completed_objective.scene_id:
        return False
    target_beat_id = objective_mark.beat_id or source_beat.beat_id
    if completed_objective.beat_id is not None and target_beat_id != completed_objective.beat_id:
        return False
    if objective_mark.objective_label is not None:
        return objective_mark.objective_label == completed_objective.text
    if objective_mark.scene_id is not None:
        return objective_mark.scene_id == completed_objective.scene_id
    return target_beat_id == completed_objective.beat_id


def build_beat_owned_fallback_runtime_state(
    *,
    source_beat_id: str,
    follow_up_beat_refs: list[str],
    normalized_source_refs: list[CanonicalUnresolvedSourceRef],
    ownership_mode: CanonicalBeatFallbackOwnershipMode,
    current_time: datetime,
    applied_by_action_id: str | None = None,
    applied_at_version: int | None = None,
) -> BeatOwnedFallbackRuntimeState:
    return BeatOwnedFallbackRuntimeState(
        source_beat_id=source_beat_id,
        follow_up_beat_refs=list(follow_up_beat_refs),
        normalized_source_refs=list(normalized_source_refs),
        ownership_mode=ownership_mode,
        applied_by_action_id=applied_by_action_id,
        applied_at_version=applied_at_version,
        last_changed_at=current_time,
    )


def build_scene_gate_owned_residual_runtime_state(
    *,
    target_scene_id: str,
    gate_id: str | None,
    residual_beat_refs: list[str],
    residual_gate_refs: list[str],
    normalized_source_refs: list[CanonicalUnresolvedSourceRef],
    ownership_mode: CanonicalSceneGateResidualOwnershipMode,
    residual_source: CanonicalSceneGateResidualSource,
    current_time: datetime,
    applied_by_action_id: str | None = None,
    applied_at_version: int | None = None,
) -> SceneGateOwnedResidualRuntimeState:
    return SceneGateOwnedResidualRuntimeState(
        target_scene_id=target_scene_id,
        gate_id=gate_id,
        residual_beat_refs=list(residual_beat_refs),
        residual_gate_refs=list(residual_gate_refs),
        normalized_source_refs=list(normalized_source_refs),
        ownership_mode=ownership_mode,
        residual_source=residual_source,
        applied_by_action_id=applied_by_action_id,
        applied_at_version=applied_at_version,
        last_changed_at=current_time,
    )


def build_unresolved_residual_runtime_state(
    *,
    unresolved_id: str,
    source_beat_ids: list[str],
    residual_scene_refs: list[str],
    residual_beat_refs: list[str],
    residual_gate_refs: list[str],
    normalized_source_refs: list[CanonicalUnresolvedSourceRef],
    unresolved_scope: CanonicalUnresolvedResidualScope,
    unresolved_mode: CanonicalUnresolvedResidualMode,
    unresolved_source_kind: CanonicalUnresolvedResidualSourceKind,
    current_time: datetime,
    applied_by_action_id: str | None = None,
    applied_at_version: int | None = None,
) -> UnresolvedResidualRuntimeState:
    return UnresolvedResidualRuntimeState(
        unresolved_id=unresolved_id,
        source_beat_ids=list(source_beat_ids),
        residual_scene_refs=list(residual_scene_refs),
        residual_beat_refs=list(residual_beat_refs),
        residual_gate_refs=list(residual_gate_refs),
        normalized_source_refs=list(normalized_source_refs),
        unresolved_scope=unresolved_scope,
        unresolved_mode=unresolved_mode,
        unresolved_source_kind=unresolved_source_kind,
        applied_by_action_id=applied_by_action_id,
        applied_at_version=applied_at_version,
        last_changed_at=current_time,
    )


def _is_scene_runtime_visible(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    scene_id: str,
) -> bool | None:
    scene = next((item for item in scenario.scenes if item.scene_id == scene_id), None)
    if scene is None:
        return None
    if scene.visibility_scope == VisibilityScope.KP_ONLY:
        return False
    return scene.revealed or scene.scene_id in revealed_scene_refs


def _resolve_scene_visibility_hint(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    scene_id: str,
) -> CanonicalUnresolvedSourceRefVisibilityHint:
    is_visible = _is_scene_runtime_visible(
        scenario=scenario,
        revealed_scene_refs=revealed_scene_refs,
        scene_id=scene_id,
    )
    if is_visible is None:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN
    if is_visible:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_VISIBLE
    return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_HIDDEN


def _resolve_beat_visibility_hint(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    beat_id: str,
) -> CanonicalUnresolvedSourceRefVisibilityHint:
    beat = next((item for item in scenario.beats if item.beat_id == beat_id), None)
    if beat is None:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN
    bound_scene_ids = collect_scene_ids_for_beat(scenario=scenario, beat=beat)
    if not bound_scene_ids:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN
    visible_states = {
        _is_scene_runtime_visible(
            scenario=scenario,
            revealed_scene_refs=revealed_scene_refs,
            scene_id=scene_id,
        )
        for scene_id in bound_scene_ids
    }
    if visible_states == {True}:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_VISIBLE
    if visible_states == {False}:
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_HIDDEN
    if visible_states in ({True, False}, {True, None}, {False, None}, {True, False, None}):
        return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_MIXED
    return CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN


def build_normalized_unresolved_source_ref_batch(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    source_beat_ids: list[str],
    residual_scene_refs: list[str],
    residual_gate_refs: list[str],
    residual_beat_refs: list[str],
    unresolved_mode: CanonicalUnresolvedResidualMode,
) -> list[CanonicalUnresolvedSourceRef]:
    ownership_status = (
        CanonicalUnresolvedSourceRefOwnershipStatus.SHARED_UNRESOLVED
        if unresolved_mode in {
            CanonicalUnresolvedResidualMode.AMBIGUOUS_MULTI_OBJECTIVE_CONSEQUENCE,
            CanonicalUnresolvedResidualMode.SHARED_ACTION_LEVEL_RESIDUAL,
        }
        or len(set(source_beat_ids)) > 1
        else CanonicalUnresolvedSourceRefOwnershipStatus.UNRESOLVED
    )
    normalized_refs: list[CanonicalUnresolvedSourceRef] = []
    for scene_ref in list(dict.fromkeys(residual_scene_refs)):
        normalized_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=scene_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.SCENE_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.ACTION_TRIGGERED_SCENE,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.SCENE,
                ownership_status=ownership_status,
                visibility_hint=_resolve_scene_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    scene_id=scene_ref,
                ),
            )
        )
    for gate_ref in list(dict.fromkeys(residual_gate_refs)):
        normalized_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=gate_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.GATE_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.ACTION_TRIGGERED_GATE,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.SCENE,
                ownership_status=ownership_status,
                visibility_hint=_resolve_scene_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    scene_id=gate_ref,
                ),
            )
        )
    for beat_ref in list(dict.fromkeys(residual_beat_refs)):
        normalized_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=beat_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.BEAT_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.ACTION_TRIGGERED_BEAT,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.BEAT,
                ownership_status=ownership_status,
                visibility_hint=_resolve_beat_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    beat_id=beat_ref,
                ),
            )
        )
    return normalized_refs


def _resolve_owned_source_ref_ownership_status(
    *,
    attribution_mode: CanonicalObjectiveAttributionMode | None = None,
    beat_ownership_mode: CanonicalBeatFallbackOwnershipMode | None = None,
    ownership_mode: CanonicalSceneGateResidualOwnershipMode | None = None,
) -> CanonicalUnresolvedSourceRefOwnershipStatus:
    if attribution_mode is not None:
        return {
            CanonicalObjectiveAttributionMode.OBJECTIVE_SCOPED: (
                CanonicalUnresolvedSourceRefOwnershipStatus.OWNED
            ),
            CanonicalObjectiveAttributionMode.SHARED_CONSEQUENCE: (
                CanonicalUnresolvedSourceRefOwnershipStatus.SHARED_OWNED
            ),
            CanonicalObjectiveAttributionMode.PARTIAL_ACTION_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.PARTIAL_FALLBACK
            ),
            CanonicalObjectiveAttributionMode.ACTION_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.ACTION_FALLBACK
            ),
        }.get(
            attribution_mode,
            CanonicalUnresolvedSourceRefOwnershipStatus.OWNED,
        )
    if beat_ownership_mode is not None:
        return {
            CanonicalBeatFallbackOwnershipMode.DEFAULT_NEXT_BEAT_PROGRESSION: (
                CanonicalUnresolvedSourceRefOwnershipStatus.OWNED
            ),
            CanonicalBeatFallbackOwnershipMode.SHARED_DEFAULT_NEXT_BEAT_PROGRESSION: (
                CanonicalUnresolvedSourceRefOwnershipStatus.SHARED_OWNED
            ),
            CanonicalBeatFallbackOwnershipMode.PARTIAL_ACTION_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.PARTIAL_FALLBACK
            ),
            CanonicalBeatFallbackOwnershipMode.ACTION_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.ACTION_FALLBACK
            ),
        }.get(
            beat_ownership_mode,
            CanonicalUnresolvedSourceRefOwnershipStatus.OWNED,
        )
    if ownership_mode is not None:
        return {
            CanonicalSceneGateResidualOwnershipMode.SCENE_GATE_OWNED: (
                CanonicalUnresolvedSourceRefOwnershipStatus.OWNED
            ),
            CanonicalSceneGateResidualOwnershipMode.SHARED_SCENE_GATE_OWNED: (
                CanonicalUnresolvedSourceRefOwnershipStatus.SHARED_OWNED
            ),
            CanonicalSceneGateResidualOwnershipMode.PARTIAL_SCENE_GATE_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.PARTIAL_FALLBACK
            ),
            CanonicalSceneGateResidualOwnershipMode.ACTION_FALLBACK: (
                CanonicalUnresolvedSourceRefOwnershipStatus.ACTION_FALLBACK
            ),
        }.get(
            ownership_mode,
            CanonicalUnresolvedSourceRefOwnershipStatus.OWNED,
        )
    return CanonicalUnresolvedSourceRefOwnershipStatus.OWNED


def build_normalized_beat_owned_source_ref_batch(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    follow_up_beat_refs: list[str],
    ownership_mode: CanonicalBeatFallbackOwnershipMode | None,
) -> list[CanonicalUnresolvedSourceRef]:
    source_refs: list[CanonicalUnresolvedSourceRef] = []
    ownership_status = _resolve_owned_source_ref_ownership_status(
        beat_ownership_mode=ownership_mode
    )
    for beat_ref in list(dict.fromkeys(follow_up_beat_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=beat_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.BEAT_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.BEAT_OWNED_FOLLOW_UP,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.BEAT,
                ownership_status=ownership_status,
                visibility_hint=_resolve_beat_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    beat_id=beat_ref,
                ),
            )
        )
    return source_refs


def build_normalized_objective_consequence_source_ref_batch(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    triggered_gate_refs: list[str],
    triggered_beat_refs: list[str],
    linked_next_beat_refs: list[str],
    attribution_mode: CanonicalObjectiveAttributionMode | None,
    next_beat_attribution_mode: CanonicalObjectiveAttributionMode | None,
) -> list[CanonicalUnresolvedSourceRef]:
    source_refs: list[CanonicalUnresolvedSourceRef] = []
    ownership_status = _resolve_owned_source_ref_ownership_status(
        attribution_mode=attribution_mode
    )
    for gate_ref in list(dict.fromkeys(triggered_gate_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=gate_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.GATE_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.OBJECTIVE_TRIGGERED_GATE,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.SCENE,
                ownership_status=ownership_status,
                visibility_hint=_resolve_scene_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    scene_id=gate_ref,
                ),
            )
        )
    for beat_ref in list(dict.fromkeys(triggered_beat_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=beat_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.BEAT_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.OBJECTIVE_TRIGGERED_BEAT,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.BEAT,
                ownership_status=ownership_status,
                visibility_hint=_resolve_beat_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    beat_id=beat_ref,
                ),
            )
        )
    next_beat_ownership_status = _resolve_owned_source_ref_ownership_status(
        attribution_mode=next_beat_attribution_mode
    )
    for beat_ref in list(dict.fromkeys(linked_next_beat_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=beat_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.BEAT_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.OBJECTIVE_LINKED_NEXT_BEAT,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.BEAT,
                ownership_status=next_beat_ownership_status,
                visibility_hint=_resolve_beat_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    beat_id=beat_ref,
                ),
            )
        )
    return source_refs


def build_normalized_scene_gate_residual_source_ref_batch(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    residual_gate_refs: list[str],
    residual_beat_refs: list[str],
    ownership_mode: CanonicalSceneGateResidualOwnershipMode | None,
) -> list[CanonicalUnresolvedSourceRef]:
    source_refs: list[CanonicalUnresolvedSourceRef] = []
    ownership_status = _resolve_owned_source_ref_ownership_status(
        ownership_mode=ownership_mode
    )
    for gate_ref in list(dict.fromkeys(residual_gate_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=gate_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.GATE_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.SCENE_GATE_RESIDUAL_GATE,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.SCENE,
                ownership_status=ownership_status,
                visibility_hint=_resolve_scene_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    scene_id=gate_ref,
                ),
            )
        )
    for beat_ref in list(dict.fromkeys(residual_beat_refs)):
        source_refs.append(
            CanonicalUnresolvedSourceRef(
                source_ref_id=beat_ref,
                source_ref_kind=CanonicalUnresolvedSourceRefKind.BEAT_REF,
                source_ref_origin=CanonicalUnresolvedSourceRefOrigin.SCENE_GATE_RESIDUAL_BEAT,
                target_kind=CanonicalUnresolvedSourceRefTargetKind.BEAT,
                ownership_status=ownership_status,
                visibility_hint=_resolve_beat_visibility_hint(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    beat_id=beat_ref,
                ),
            )
        )
    return source_refs


def resolve_beat_owned_fallback_attribution(
    *,
    source_beat: ScenarioBeat,
    action_completed_objectives: list[CompletedObjectiveRecord],
    action_triggered_beat_refs: list[str],
    excluded_follow_up_refs: list[str] | None = None,
) -> BeatOwnedFallbackAttribution | None:
    excluded_follow_up_ref_set = set(excluded_follow_up_refs or [])
    follow_up_beat_refs = [
        next_beat_id
        for next_beat_id in list(dict.fromkeys(source_beat.next_beats))
        if next_beat_id in action_triggered_beat_refs
        and next_beat_id not in excluded_follow_up_ref_set
    ]
    if not follow_up_beat_refs:
        return None

    related_completed_objective_ids = {
        record.objective_id
        for record in action_completed_objectives
        if record.beat_id == source_beat.beat_id
    }
    if len(related_completed_objective_ids) <= 1:
        ownership_mode = CanonicalBeatFallbackOwnershipMode.DEFAULT_NEXT_BEAT_PROGRESSION
    else:
        ownership_mode = CanonicalBeatFallbackOwnershipMode.SHARED_DEFAULT_NEXT_BEAT_PROGRESSION

    return BeatOwnedFallbackAttribution(
        source_beat_id=source_beat.beat_id,
        follow_up_beat_refs=follow_up_beat_refs,
        ownership_mode=ownership_mode,
    )


def resolve_scene_gate_owned_residual_attribution(
    *,
    scenario: ScenarioScaffold,
    source_beat: ScenarioBeat,
    action_completed_objectives: list[CompletedObjectiveRecord],
    action_triggered_beat_refs: list[str],
    action_gate_source_kinds: dict[str, CanonicalSceneGateSource],
    action_gate_ids: dict[str, str],
    scene_reveal_target_ids: set[str],
) -> list[SceneGateOwnedResidualAttribution]:
    related_completed_objective_ids = {
        record.objective_id
        for record in action_completed_objectives
        if record.beat_id == source_beat.beat_id
    }
    if len(related_completed_objective_ids) <= 1:
        ownership_mode = CanonicalSceneGateResidualOwnershipMode.SCENE_GATE_OWNED
    else:
        ownership_mode = CanonicalSceneGateResidualOwnershipMode.SHARED_SCENE_GATE_OWNED

    grouped_refs: dict[str, list[str]] = {}
    for next_beat_id in list(dict.fromkeys(source_beat.next_beats)):
        if next_beat_id not in action_triggered_beat_refs:
            continue
        target_beat = next(
            (beat for beat in scenario.beats if beat.beat_id == next_beat_id),
            None,
        )
        if target_beat is None:
            continue
        matching_scene_ids = [
            scene_id
            for scene_id in collect_scene_ids_for_beat(scenario=scenario, beat=target_beat)
            if scene_id in action_gate_source_kinds
        ]
        if len(matching_scene_ids) != 1:
            continue
        target_scene_id = matching_scene_ids[0]
        grouped_refs.setdefault(target_scene_id, []).append(next_beat_id)

    attributions: list[SceneGateOwnedResidualAttribution] = []
    for target_scene_id, residual_beat_refs in grouped_refs.items():
        if target_scene_id in scene_reveal_target_ids:
            residual_source = CanonicalSceneGateResidualSource.SCENE_REVEAL
        else:
            gate_source_kind = action_gate_source_kinds.get(
                target_scene_id,
                CanonicalSceneGateSource.UNKNOWN,
            )
            if gate_source_kind == CanonicalSceneGateSource.SCENE_TRANSITION:
                residual_source = CanonicalSceneGateResidualSource.SCENE_TRANSITION
            elif gate_source_kind in {
                CanonicalSceneGateSource.BEAT_UNLOCK,
                CanonicalSceneGateSource.BEAT_COMPLETION,
                CanonicalSceneGateSource.FAIL_FORWARD,
                CanonicalSceneGateSource.SCENARIO_START,
                CanonicalSceneGateSource.MANUAL_KEEPER_ACTION,
            }:
                residual_source = CanonicalSceneGateResidualSource.GATE_UNLOCK
            else:
                residual_source = (
                    CanonicalSceneGateResidualSource.OTHER_SCENE_GATE_OWNED_RESIDUAL
                )
        attributions.append(
            SceneGateOwnedResidualAttribution(
                target_scene_id=target_scene_id,
                gate_id=action_gate_ids.get(target_scene_id),
                residual_beat_refs=residual_beat_refs,
                residual_gate_refs=[],
                ownership_mode=ownership_mode,
                residual_source=residual_source,
            )
        )
    return attributions


def resolve_unresolved_residual_attribution(
    *,
    scenario: ScenarioScaffold,
    source_beat: ScenarioBeat,
    action_completed_objectives: list[CompletedObjectiveRecord],
    action_triggered_beat_refs: list[str],
    action_gate_source_kinds: dict[str, CanonicalSceneGateSource],
    revealed_scene_refs: set[str],
    excluded_follow_up_refs: list[str] | None = None,
) -> list[UnresolvedResidualAttribution]:
    excluded_follow_up_ref_set = set(excluded_follow_up_refs or [])
    related_completed_objective_ids = {
        record.objective_id
        for record in action_completed_objectives
        if record.beat_id == source_beat.beat_id
    }
    unresolved_refs_by_mode: dict[CanonicalUnresolvedResidualMode, list[str]] = {}

    for next_beat_id in list(dict.fromkeys(source_beat.next_beats)):
        if (
            next_beat_id not in action_triggered_beat_refs
            or next_beat_id in excluded_follow_up_ref_set
        ):
            continue
        target_beat = next(
            (beat for beat in scenario.beats if beat.beat_id == next_beat_id),
            None,
        )
        if target_beat is None:
            continue
        matching_scene_ids = [
            scene_id
            for scene_id in collect_scene_ids_for_beat(scenario=scenario, beat=target_beat)
            if scene_id in action_gate_source_kinds
        ]
        if len(matching_scene_ids) <= 1:
            continue
        unresolved_mode = (
            CanonicalUnresolvedResidualMode.AMBIGUOUS_MULTI_OBJECTIVE_CONSEQUENCE
            if len(related_completed_objective_ids) > 1
            else CanonicalUnresolvedResidualMode.MIXED_SCENE_GATE_BEAT_OVERLAP
        )
        unresolved_refs_by_mode.setdefault(unresolved_mode, []).append(next_beat_id)

    unresolved_attributions: list[UnresolvedResidualAttribution] = []
    for unresolved_mode, residual_beat_refs in unresolved_refs_by_mode.items():
        unresolved_id = f"unresolved:{source_beat.beat_id}:{unresolved_mode.value}"
        unresolved_attributions.append(
            UnresolvedResidualAttribution(
                unresolved_id=unresolved_id,
                source_beat_ids=[source_beat.beat_id],
                residual_scene_refs=[],
                residual_beat_refs=residual_beat_refs,
                residual_gate_refs=[],
                normalized_source_refs=build_normalized_unresolved_source_ref_batch(
                    scenario=scenario,
                    revealed_scene_refs=revealed_scene_refs,
                    source_beat_ids=[source_beat.beat_id],
                    residual_scene_refs=[],
                    residual_gate_refs=[],
                    residual_beat_refs=residual_beat_refs,
                    unresolved_mode=unresolved_mode,
                ),
                unresolved_scope=CanonicalUnresolvedResidualScope.BEAT_FOLLOW_UP,
                unresolved_mode=unresolved_mode,
                unresolved_source_kind=CanonicalUnresolvedResidualSourceKind.NEXT_BEAT_FOLLOW_UP,
            )
        )
    return unresolved_attributions


def resolve_action_level_unresolved_residual_attribution(
    *,
    scenario: ScenarioScaffold,
    revealed_scene_refs: set[str],
    action_completed_objectives: list[CompletedObjectiveRecord],
    action_triggered_scene_refs: list[str],
    action_triggered_gate_refs: list[str],
    action_triggered_beat_refs: list[str],
    claimed_scene_refs: list[str],
    claimed_gate_refs: list[str],
    claimed_beat_refs: list[str],
) -> UnresolvedResidualAttribution | None:
    remaining_scene_refs = [
        scene_ref
        for scene_ref in list(dict.fromkeys(action_triggered_scene_refs))
        if scene_ref not in claimed_scene_refs
    ]
    remaining_gate_refs = [
        gate_ref
        for gate_ref in list(dict.fromkeys(action_triggered_gate_refs))
        if gate_ref not in claimed_gate_refs
    ]
    source_beat_ids = list(
        dict.fromkeys(
            objective.beat_id
            for objective in action_completed_objectives
            if objective.beat_id is not None
        )
    )
    remaining_beat_refs = [
        beat_ref
        for beat_ref in list(dict.fromkeys(action_triggered_beat_refs))
        if beat_ref not in claimed_beat_refs and beat_ref not in source_beat_ids
    ]
    if not remaining_scene_refs and not remaining_gate_refs and not remaining_beat_refs:
        return None
    completed_objective_ids = {
        objective.objective_id for objective in action_completed_objectives
    }

    if remaining_scene_refs and (remaining_gate_refs or remaining_beat_refs):
        unresolved_mode = (
            CanonicalUnresolvedResidualMode.SHARED_ACTION_LEVEL_RESIDUAL
            if len(completed_objective_ids) > 1 or len(source_beat_ids) > 1
            else CanonicalUnresolvedResidualMode.ACTION_LEVEL_MIXED_SCENE_SOURCE_BATCH
        )
        unresolved_source_kind = (
            CanonicalUnresolvedResidualSourceKind.MIXED_SCENE_GATE_BEAT_BATCH
        )
    elif len(completed_objective_ids) > 1 or len(source_beat_ids) > 1:
        unresolved_mode = CanonicalUnresolvedResidualMode.SHARED_ACTION_LEVEL_RESIDUAL
        unresolved_source_kind = CanonicalUnresolvedResidualSourceKind.ACTION_LEVEL_BATCH
    elif remaining_scene_refs:
        unresolved_mode = CanonicalUnresolvedResidualMode.OTHER_UNRESOLVED_RESIDUAL
        unresolved_source_kind = CanonicalUnresolvedResidualSourceKind.SCENE_REVEAL_BATCH
    elif remaining_gate_refs and remaining_beat_refs:
        unresolved_mode = CanonicalUnresolvedResidualMode.ACTION_LEVEL_MIXED_GATE_BEAT_OVERLAP
        unresolved_source_kind = CanonicalUnresolvedResidualSourceKind.ACTION_LEVEL_BATCH
    else:
        unresolved_mode = CanonicalUnresolvedResidualMode.OTHER_UNRESOLVED_RESIDUAL
        unresolved_source_kind = CanonicalUnresolvedResidualSourceKind.ACTION_LEVEL_BATCH

    unresolved_id_source = "__".join(source_beat_ids) if source_beat_ids else "action"
    return UnresolvedResidualAttribution(
        unresolved_id=f"unresolved:action:{unresolved_id_source}:{unresolved_mode.value}",
        source_beat_ids=source_beat_ids,
        residual_scene_refs=remaining_scene_refs,
        residual_beat_refs=remaining_beat_refs,
        residual_gate_refs=remaining_gate_refs,
        normalized_source_refs=build_normalized_unresolved_source_ref_batch(
            scenario=scenario,
            revealed_scene_refs=revealed_scene_refs,
            source_beat_ids=source_beat_ids,
            residual_scene_refs=remaining_scene_refs,
            residual_gate_refs=remaining_gate_refs,
            residual_beat_refs=remaining_beat_refs,
            unresolved_mode=unresolved_mode,
        ),
        unresolved_scope=CanonicalUnresolvedResidualScope.ACTION_LEVEL,
        unresolved_mode=unresolved_mode,
        unresolved_source_kind=unresolved_source_kind,
    )


def resolve_objective_consequence_attribution(
    *,
    scenario: ScenarioScaffold,
    completed_objective: CompletedObjectiveRecord,
    action_completed_objectives: list[CompletedObjectiveRecord],
    action_triggered_gate_refs: list[str],
    action_triggered_beat_refs: list[str],
) -> ObjectiveConsequenceAttribution:
    action_gate_refs = list(dict.fromkeys(action_triggered_gate_refs))
    action_beat_refs = list(dict.fromkeys(action_triggered_beat_refs))
    if not action_gate_refs and not action_beat_refs:
        return ObjectiveConsequenceAttribution(
            triggered_gate_refs=[],
            triggered_beat_refs=[],
            attribution_mode=None,
            linked_next_beat_refs=[],
            next_beat_attribution_mode=None,
        )

    matched_consequences: list[tuple[ScenarioBeat, BeatConsequence]] = []
    shared_objective_match = False
    for beat in scenario.beats:
        for consequence in beat.consequences:
            matching_marks = [
                mark
                for mark in consequence.mark_scene_objectives_complete
                if _objective_matches_consequence_mark(
                    source_beat=beat,
                    objective_mark=mark,
                    completed_objective=completed_objective,
                )
            ]
            if not matching_marks:
                continue
            if len(consequence.mark_scene_objectives_complete) > 1:
                shared_objective_match = True
            matched_consequences.append((beat, consequence))

    if not matched_consequences:
        matched_consequence_beat_ids: list[str] = []
    else:
        matched_consequence_beat_ids = list(
            dict.fromkeys([beat.beat_id for beat, _ in matched_consequences])
        )

    objective_gate_refs: list[str] = []
    objective_beat_refs: list[str] = []
    for source_beat, consequence in matched_consequences:
        for reveal_scene in consequence.reveal_scenes:
            target_scene_id = reveal_scene.scene_id or reveal_scene.scene_ref
            if (
                target_scene_id
                and target_scene_id in action_gate_refs
                and target_scene_id not in objective_gate_refs
            ):
                objective_gate_refs.append(target_scene_id)
        for beat_id in consequence.unlock_beat_ids:
            if beat_id in action_beat_refs and beat_id not in objective_beat_refs:
                objective_beat_refs.append(beat_id)

    if not objective_gate_refs and not objective_beat_refs:
        return ObjectiveConsequenceAttribution(
            triggered_gate_refs=[],
            triggered_beat_refs=[],
            attribution_mode=CanonicalObjectiveAttributionMode.ACTION_FALLBACK,
            linked_next_beat_refs=[],
            next_beat_attribution_mode=None,
        )
    if shared_objective_match:
        attribution_mode = CanonicalObjectiveAttributionMode.SHARED_CONSEQUENCE
    else:
        attribution_mode = CanonicalObjectiveAttributionMode.OBJECTIVE_SCOPED

    return ObjectiveConsequenceAttribution(
        triggered_gate_refs=objective_gate_refs,
        triggered_beat_refs=objective_beat_refs,
        attribution_mode=attribution_mode,
        linked_next_beat_refs=[],
        next_beat_attribution_mode=None,
    )


def _scene_objective_lifecycle_status(
    *,
    scene: ScenarioScene,
    objective_id: str,
    active_by_id: dict[str, ActiveSceneObjective],
    completed_by_id: dict[str, CompletedObjectiveRecord],
    current_scene_id: str | None,
    revealed_scene_refs: set[str],
) -> CanonicalObjectiveStatus:
    if objective_id in completed_by_id:
        return CanonicalObjectiveStatus.COMPLETED
    if objective_id in active_by_id or scene.scene_id == current_scene_id:
        return CanonicalObjectiveStatus.ACTIVE
    if scene.revealed or scene.scene_id in revealed_scene_refs:
        if scene.visibility_scope == VisibilityScope.KP_ONLY:
            return CanonicalObjectiveStatus.HIDDEN
        return CanonicalObjectiveStatus.AVAILABLE
    return CanonicalObjectiveStatus.LOCKED


def _fallback_objective_lifecycle_status(
    *,
    beat: ScenarioBeat,
    active_by_id: dict[str, ActiveSceneObjective],
    completed_by_id: dict[str, CompletedObjectiveRecord],
    progress_state: ScenarioProgressState,
) -> CanonicalObjectiveStatus:
    objective_id = f"beat:{beat.beat_id}"
    if objective_id in completed_by_id:
        return CanonicalObjectiveStatus.COMPLETED
    if objective_id in active_by_id or beat.beat_id == progress_state.current_beat:
        return CanonicalObjectiveStatus.ACTIVE
    if beat.beat_id in progress_state.unlocked_beats:
        return CanonicalObjectiveStatus.AVAILABLE
    return CanonicalObjectiveStatus.LOCKED


def _scene_objective_default_activation_source(
    *,
    scene: ScenarioScene,
    status: CanonicalObjectiveStatus,
    revealed_scene_refs: set[str],
) -> CanonicalObjectiveActivationSource | None:
    if status == CanonicalObjectiveStatus.LOCKED:
        return None
    if scene.scene_id in revealed_scene_refs:
        return CanonicalObjectiveActivationSource.SCENE_REVEAL
    if scene.revealed:
        return CanonicalObjectiveActivationSource.IMPORTED_SCAFFOLD
    return None


def build_objective_runtime_map(
    *,
    scenario: ScenarioScaffold,
    progress_state: ScenarioProgressState,
    current_scene_id: str | None,
    current_time: datetime,
    existing_runtime: dict[str, ObjectiveRuntimeState] | None = None,
) -> dict[str, ObjectiveRuntimeState]:
    existing_runtime = existing_runtime or {}
    active_by_id = {
        objective.objective_id: objective
        for objective in progress_state.active_scene_objectives
        if not objective.resolved
    }
    completed_by_id = {
        record.objective_id: record for record in progress_state.completed_objective_history
    }
    revealed_scene_refs = set(progress_state.revealed_scene_refs)
    objective_runtime: dict[str, ObjectiveRuntimeState] = {}

    for scene in scenario.scenes:
        for scene_objective in scene.scene_objectives:
            objective_id = scene_objective.objective_id
            existing = existing_runtime.get(objective_id)
            completed = completed_by_id.get(objective_id)
            active = active_by_id.get(objective_id)
            if completed is not None:
                runtime = build_objective_runtime_state(
                    objective=completed,
                    scenario=scenario,
                    status=CanonicalObjectiveStatus.COMPLETED,
                    current_time=completed.completed_at,
                    activation_source=(
                        existing.activation_source
                        if existing is not None and existing.activation_source is not None
                        else resolve_objective_activation_source(
                            origin=completed.origin,
                            source_action_id=completed.source_action_id,
                        )
                    ),
                    completion_source=(
                        existing.completion_source
                        if existing is not None and existing.completion_source is not None
                        else (
                            CanonicalObjectiveCompletionSource.BEAT_CONSEQUENCE
                            if completed.beat_id is not None
                            else CanonicalObjectiveCompletionSource.UNKNOWN
                        )
                    ),
                    triggered_gate_refs=(
                        list(existing.triggered_gate_refs) if existing is not None else []
                    ),
                    triggered_beat_refs=(
                        list(existing.triggered_beat_refs) if existing is not None else []
                    ),
                    resolved_by_action_id=completed.source_action_id,
                )
            else:
                status = _scene_objective_lifecycle_status(
                    scene=scene,
                    objective_id=objective_id,
                    active_by_id=active_by_id,
                    completed_by_id=completed_by_id,
                    current_scene_id=current_scene_id,
                    revealed_scene_refs=revealed_scene_refs,
                )
                runtime = build_objective_runtime_state(
                    objective=active
                    if active is not None
                    else _build_synthetic_scene_objective(
                        scene=scene,
                        objective_id=objective_id,
                        text=scene_objective.text,
                        beat_id=scene_objective.beat_id,
                    ),
                    scenario=scenario,
                    status=status,
                    current_time=current_time,
                    activation_source=(
                        resolve_objective_activation_source(
                            origin=active.origin,
                            source_action_id=active.source_action_id,
                        )
                        if active is not None
                        else _scene_objective_default_activation_source(
                            scene=scene,
                            status=status,
                            revealed_scene_refs=revealed_scene_refs,
                        )
                    ),
                )
            objective_runtime[objective_id] = _preserve_objective_runtime_metadata(
                computed_runtime=runtime,
                existing_runtime=existing,
            )

    for beat in scenario.beats:
        if beat.scene_objective is None:
            continue
        if any(
            objective.beat_id == beat.beat_id
            for scene in scenario.scenes
            for objective in scene.scene_objectives
        ):
            continue
        objective_id = f"beat:{beat.beat_id}"
        existing = existing_runtime.get(objective_id)
        completed = completed_by_id.get(objective_id)
        active = active_by_id.get(objective_id)
        synthetic_objective = active or _build_synthetic_beat_objective(
            beat=beat,
            scene_id=(
                active.scene_id
                if active is not None
                else current_scene_id
                if beat.beat_id == progress_state.current_beat
                else None
            ),
        )
        if completed is not None:
            runtime = build_objective_runtime_state(
                objective=completed,
                scenario=scenario,
                status=CanonicalObjectiveStatus.COMPLETED,
                current_time=completed.completed_at,
                activation_source=(
                    existing.activation_source
                    if existing is not None and existing.activation_source is not None
                    else resolve_objective_activation_source(
                        origin=completed.origin,
                        source_action_id=completed.source_action_id,
                    )
                ),
                completion_source=(
                    existing.completion_source
                    if existing is not None and existing.completion_source is not None
                    else (
                        CanonicalObjectiveCompletionSource.BEAT_CONSEQUENCE
                        if completed.beat_id is not None
                        else CanonicalObjectiveCompletionSource.UNKNOWN
                    )
                ),
                triggered_gate_refs=(
                    list(existing.triggered_gate_refs) if existing is not None else []
                ),
                triggered_beat_refs=(
                    list(existing.triggered_beat_refs) if existing is not None else []
                ),
                resolved_by_action_id=completed.source_action_id,
            )
        else:
            status = _fallback_objective_lifecycle_status(
                beat=beat,
                active_by_id=active_by_id,
                completed_by_id=completed_by_id,
                progress_state=progress_state,
            )
            runtime = build_objective_runtime_state(
                objective=synthetic_objective,
                scenario=scenario,
                status=status,
                current_time=current_time,
                activation_source=(
                    resolve_objective_activation_source(
                        origin=active.origin,
                        source_action_id=active.source_action_id,
                    )
                    if active is not None
                    else (
                        CanonicalObjectiveActivationSource.IMPORTED_SCAFFOLD
                        if status
                        in {
                            CanonicalObjectiveStatus.ACTIVE,
                            CanonicalObjectiveStatus.AVAILABLE,
                        }
                        else None
                    )
                ),
            )
        objective_runtime[objective_id] = _preserve_objective_runtime_metadata(
            computed_runtime=runtime,
            existing_runtime=existing,
        )

    return objective_runtime


def is_scene_entry_clue_confirmed(clue: ScenarioClue) -> bool:
    return clue.status in {
        ClueProgressState.DISCOVERED, ClueProgressState.SHARED_WITH_PARTY, ClueProgressState.PRIVATE_TO_ACTOR,
    }


def satisfied_scene_clue_routes(
    scene: ScenarioScene, scenario: ScenarioScaffold,
) -> tuple[tuple[str, ...], ...]:
    if scene.entry_policy != "clues":
        return ()
    discovered = {clue.clue_id for clue in scenario.clues if is_scene_entry_clue_confirmed(clue)}
    return tuple(route for route in complete_clue_routes(scene.entry_clue_ids, scene.entry_clue_routes)
                 if set(route) <= discovered)


def scene_entry_source(
    scene: ScenarioScene, scenario: ScenarioScaffold,
) -> tuple[CanonicalSceneGateSource, list[str]]:
    """Eligibility never publishes a location or moves an investigator."""
    if scene.entry_policy == "open":
        return CanonicalSceneGateSource.SCENARIO_START, ["scenario:authored_entry"]
    routes = satisfied_scene_clue_routes(scene, scenario)
    if routes:
        return CanonicalSceneGateSource.CLUE_DISCOVERY, list(routes[0])
    return CanonicalSceneGateSource.UNKNOWN, []


def build_initial_canonical_world_state(
    *,
    scenario: ScenarioScaffold,
    current_scene: SceneState,
    progress_state: ScenarioProgressState,
    current_time: datetime,
) -> CanonicalWorldState:
    revealed_scene_refs = set(progress_state.revealed_scene_refs)
    activated_fail_forward = set(progress_state.activated_fail_forward_clues)
    active_scene_id = current_scene.scene_id
    scene_runtime: dict[str, SceneRuntimeState] = {}
    for scene in scenario.scenes:
        status = CanonicalSceneStatus.LOCKED
        flags: list[str] = []
        if scene.scene_id == active_scene_id:
            status = CanonicalSceneStatus.ACTIVE
            flags.append("active")
        elif scene.revealed or scene.scene_id in revealed_scene_refs:
            status = CanonicalSceneStatus.AVAILABLE
            flags.append("revealed")
        elif scene_entry_source(scene, scenario)[0] != CanonicalSceneGateSource.UNKNOWN:
            status = CanonicalSceneStatus.AVAILABLE
        scene_runtime[scene.scene_id] = SceneRuntimeState(
            scene_id=scene.scene_id,
            status=status,
            entry_count=1 if scene.scene_id == active_scene_id else 0,
            last_entered_at=current_time if scene.scene_id == active_scene_id else None,
            current_location_ref=scene.scene_id if scene.scene_id == active_scene_id else None,
            available_transitions=[],
            flags=flags,
        )

    if active_scene_id and active_scene_id not in scene_runtime:
        scene_runtime[active_scene_id] = SceneRuntimeState(
            scene_id=active_scene_id,
            status=CanonicalSceneStatus.ACTIVE,
            entry_count=1,
            last_entered_at=current_time,
            current_location_ref=active_scene_id,
            flags=["active", "implicit_scene_state"],
        )

    beat_runtime = {
        beat.beat_id: build_beat_runtime_state(
            beat=beat,
            scenario=scenario,
            progress_state=progress_state,
            current_time=current_time,
        )
        for beat in scenario.beats
    }
    clue_runtime = {
        clue.clue_id: build_clue_runtime_state(
            clue=clue,
            scenario=scenario,
            activated_fail_forward_clues=activated_fail_forward,
        )
        for clue in scenario.clues
    }
    npc_runtime = {
        npc.npc_id: build_npc_runtime_state(
            npc=npc,
            progress_state=progress_state,
        )
        for npc in scenario.npcs
    }
    objective_runtime = build_objective_runtime_map(
        scenario=scenario,
        progress_state=progress_state,
        current_scene_id=active_scene_id,
        current_time=current_time,
    )

    available_scene_gate_refs = [
        scene_id
        for scene_id, runtime in scene_runtime.items()
        if runtime.status in {CanonicalSceneStatus.AVAILABLE, CanonicalSceneStatus.SUSPENDED}
        and scene_id != active_scene_id
    ]
    scene_gate_runtime = {
        gate.target_scene_id: gate
        for gate in (
            build_scene_gate_runtime_state(
                source_scene_id=active_scene_id,
                target_scene=scene,
                active_scene_id=active_scene_id,
                scene_runtime=scene_runtime.get(scene.scene_id),
                progress_state=progress_state,
                current_time=current_time,
                source_kind=(
                    CanonicalSceneGateSource.SCENARIO_START
                    if scene.revealed and scene.scene_id != active_scene_id
                    else scene_entry_source(scene, scenario)[0]
                ),
                source_refs=(["scenario:start_revealed"] if scene.revealed and scene.scene_id != active_scene_id
                             else scene_entry_source(scene, scenario)[1]),
            )
            for scene in scenario.scenes
            if scene.scene_id != active_scene_id
        )
    }
    return CanonicalWorldState(
        active_scene_id=active_scene_id,
        active_beat_id=progress_state.current_beat,
        completed_beat_ids=list(progress_state.completed_beats),
        current_location_ref=active_scene_id,
        world_time_state=WorldTimeState(
            current_phase=current_scene.phase,
            scene_transition_count=0,
            last_advanced_at=current_time,
        ),
        threat_clock_state=build_threat_clock_state(progress_state),
        available_scene_gate_refs=available_scene_gate_refs,
        scene_runtime=scene_runtime,
        beat_runtime=beat_runtime,
        scene_gate_runtime=scene_gate_runtime,
        objective_runtime=objective_runtime,
        clue_runtime=clue_runtime,
        npc_runtime=npc_runtime,
    )


def build_beat_runtime_state(
    *,
    beat: ScenarioBeat,
    scenario: ScenarioScaffold,
    progress_state: ScenarioProgressState,
    current_time: datetime,
) -> BeatRuntimeState:
    status = resolve_canonical_beat_status(progress_state=progress_state, beat_id=beat.beat_id)
    activated_at = current_time if status == CanonicalBeatStatus.CURRENT else None
    completed_at = current_time if status == CanonicalBeatStatus.COMPLETED else None
    return BeatRuntimeState(
        beat_id=beat.beat_id,
        status=status,
        bound_scene_ids=collect_scene_ids_for_beat(scenario=scenario, beat=beat),
        entry_count=1 if status == CanonicalBeatStatus.CURRENT else 0,
        last_activated_at=activated_at,
        last_completed_at=completed_at,
        last_changed_at=current_time if status != CanonicalBeatStatus.LOCKED else None,
        flags=[],
    )


def build_scene_gate_runtime_state(
    *,
    source_scene_id: str | None,
    target_scene: ScenarioScene,
    active_scene_id: str | None,
    scene_runtime: SceneRuntimeState | None,
    progress_state: ScenarioProgressState,
    current_time: datetime,
    source_kind: CanonicalSceneGateSource,
    source_refs: list[str],
) -> SceneGateRuntimeState:
    status = CanonicalSceneGateStatus.LOCKED
    if target_scene.scene_id == active_scene_id:
        status = CanonicalSceneGateStatus.COMPLETED
    elif scene_runtime is not None and scene_runtime.status in {
        CanonicalSceneStatus.AVAILABLE,
        CanonicalSceneStatus.SUSPENDED,
    }:
        status = CanonicalSceneGateStatus.AVAILABLE
    return SceneGateRuntimeState(
        gate_id=build_scene_gate_id(
            source_scene_id=source_scene_id,
            target_scene_id=target_scene.scene_id,
        ),
        target_scene_id=target_scene.scene_id,
        source_scene_id=source_scene_id,
        status=status,
        source_kind=source_kind,
        source_refs=list(source_refs),
        available_from_scene_ids=[active_scene_id] if active_scene_id else [],
        last_changed_at=current_time
        if status != CanonicalSceneGateStatus.LOCKED or source_kind != CanonicalSceneGateSource.UNKNOWN
        else None,
    )


def build_clue_runtime_state(
    *,
    clue: ScenarioClue,
    scenario: ScenarioScaffold,
    activated_fail_forward_clues: set[str],
) -> ClueRuntimeState:
    discovered = clue.status != ClueProgressState.UNDISCOVERED or bool(clue.discovered_by)
    revealed = discovered or clue.visibility_scope != VisibilityScope.KP_ONLY or bool(clue.visible_to)
    reveal_source = derive_reveal_source(
        discovered_via=clue.discovered_via,
        activated_fail_forward_clues=activated_fail_forward_clues,
        clue_id=clue.clue_id,
    )
    return ClueRuntimeState(
        clue_id=clue.clue_id,
        discovered=discovered,
        revealed=revealed,
        reveal_source=reveal_source,
        fail_forward_revealed=(
            clue.clue_id in activated_fail_forward_clues
            or reveal_source == CanonicalRevealSource.FAIL_FORWARD
        ),
        visibility_scope=to_canonical_visibility_scope(clue.visibility_scope),
        visible_to=list(clue.visible_to),
        owner_actor_ids=list(clue.owner_actor_ids),
        discovered_by_actor_ids=list(clue.discovered_by),
        bound_scene_ids=[
            scene.scene_id for scene in scenario.scenes if clue.clue_id in scene.linked_clue_ids
        ],
    )


def is_npc_known_to_investigator(runtime: NpcRuntimeState, actor_id: str | None) -> bool:
    return runtime.known_to_investigators and (
        runtime.visibility_scope != CanonicalVisibilityScope.SHARED_SUBSET
        or actor_id in runtime.visible_to
    )


def campaign_npc_can_be_recalled(memory: CampaignNpcMemory) -> bool:
    """Reconstruct only a complete reviewed identity with an explicit audience."""
    return memory.keeper_npc_definition is not None and memory.known_to_actor_ids is not None


def campaign_npc_recall_physical_state(memory: CampaignNpcMemory) -> NpcRuntimeState | None:
    """Carry recorded resources, never reconstruct health or ammunition from defaults."""
    profile = memory.keeper_npc_definition.combat_profile if memory.keeper_npc_definition else None
    archived = memory.keeper_combat_runtime
    hp_state = (memory.current_hit_points, memory.max_hit_points, memory.combat_status)
    if profile is None:
        if hp_state != (None, None, None) or archived is not None:
            raise ValueError("前案人物有战斗遗留，但缺少对应战斗设定；不能猜测或清除伤势。")
        return None
    if archived is None:
        raise ValueError("前案缺少原始战斗状态，不能按初始设定恢复生命或弹药。")
    if (
        not archived.combat_capable
        or archived.npc_id != memory.source_npc_id
        or archived.max_hit_points != profile.max_hit_points
        or archived.current_hit_points is None
        or not 0 <= archived.current_hit_points <= profile.max_hit_points
        or hp_state != (archived.current_hit_points, archived.max_hit_points, archived.combat_status)
    ):
        raise ValueError("前案人物的战斗设定与伤势记录不一致，不能带回。")
    expected_status = (
        NpcCombatStatus.DEFEATED if archived.current_hit_points == 0 else
        NpcCombatStatus.WOUNDED if archived.current_hit_points < profile.max_hit_points else
        NpcCombatStatus.READY
    )
    if archived.combat_status != expected_status:
        raise ValueError("前案人物的生命值与战斗状态不一致，不能带回。")
    if archived.fighting_maneuver_effects:
        raise ValueError("前案仍有未解除的战技效果，不能在接续时自动解除或猜测其后果。")
    firearm = profile.firearm_profile
    if firearm is not None:
        if (
            archived.firearm_loaded_ammo is None
            or archived.firearm_reserve_ammo is None
            or not 0 <= archived.firearm_loaded_ammo <= firearm.magazine_capacity
            or not 0 <= archived.firearm_reserve_ammo <= 5000
        ):
            raise ValueError("前案缺少完整或有效的弹药记录，不能自动补弹。")
    elif (
        archived.firearm_loaded_ammo is not None
        or archived.firearm_reserve_ammo is not None
        or archived.firearm_malfunctioned
        or archived.firearm_repair_actions_remaining is not None
        or archived.firearm_aimed_target_actor_id is not None
    ):
        raise ValueError("前案枪械状态与人物设定不一致，不能带回。")
    return archived.model_copy(deep=True, update={
        "present_in_scene": False, "active_scene_id": None,
        "known_to_investigators": False, "visibility_scope": CanonicalVisibilityScope.KP_ONLY,
        "visible_to": [], "stance": memory.final_stance, "state_tags": list(memory.state_tags),
        # Aim belongs to the old encounter, unlike persistent injury/ammunition.
        "firearm_aimed_target_actor_id": None,
    })


def campaign_npc_archive_audience(
    runtime: NpcRuntimeState | None, participant_ids: list[str],
) -> list[str] | None:
    """Missing or contradictory historic visibility is not an all-party introduction."""
    if runtime is None:
        return None
    if not runtime.known_to_investigators:
        return []
    if runtime.visibility_scope == CanonicalVisibilityScope.PUBLIC:
        return list(participant_ids)
    if runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET:
        known_ids = [actor for actor in participant_ids if actor in runtime.visible_to]
        return known_ids or None
    return None


def campaign_npc_known_actor_ids(
    memory: CampaignNpcMemory, participant_ids: list[str]
) -> list[str]:
    if not memory.known_to_investigators:
        return []
    # Old archives have only a boolean; explicit adoption retains their old policy.
    archived_ids = memory.known_to_actor_ids
    if archived_ids is None:
        return list(participant_ids)
    return [actor_id for actor_id in participant_ids if actor_id in archived_ids]


def resolve_npc_knowledge_scope(
    *,
    runtime: NpcRuntimeState | None,
    known_to_investigators: bool,
    known_to_actor_ids: list[str] | None,
    participant_ids: list[str],
) -> tuple[CanonicalVisibilityScope, list[str]]:
    if known_to_actor_ids is not None and (
        not known_to_investigators
        or not known_to_actor_ids
        or not set(known_to_actor_ids).issubset(participant_ids)
    ):
        raise ValueError("NPC 已知调查员必须属于当前会话。")
    if not known_to_investigators:
        return CanonicalVisibilityScope.KP_ONLY, []
    if known_to_actor_ids is not None:
        if set(known_to_actor_ids) == set(participant_ids):
            return CanonicalVisibilityScope.PUBLIC, []
        return CanonicalVisibilityScope.SHARED_SUBSET, list(known_to_actor_ids)
    # Ordinary stance changes cannot widen an earlier explicit introduction.
    if (
        runtime is not None
        and runtime.known_to_investigators
        and runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET
    ):
        return CanonicalVisibilityScope.SHARED_SUBSET, list(runtime.visible_to)
    return CanonicalVisibilityScope.PUBLIC, []


def build_npc_runtime_state(
    *,
    npc: ScenarioNPC,
    progress_state: ScenarioProgressState,
) -> NpcRuntimeState:
    combat_profile = npc.combat_profile
    firearm_profile = (
        combat_profile.firearm_profile if combat_profile is not None else None
    )
    return NpcRuntimeState(
        npc_id=npc.npc_id,
        known_to_investigators=False,
        present_in_scene=npc.initial_scene_id is not None,
        active_scene_id=npc.initial_scene_id,
        stance=progress_state.npc_attitudes.get(npc.npc_id, npc.initial_attitude),
        state_tags=[],
        combat_capable=combat_profile is not None,
        max_hit_points=(combat_profile.max_hit_points if combat_profile is not None else None),
        current_hit_points=(
            combat_profile.max_hit_points if combat_profile is not None else None
        ),
        combat_status=(NpcCombatStatus.READY if combat_profile is not None else None),
        firearm_loaded_ammo=(
            firearm_profile.starting_loaded_ammo
            if firearm_profile is not None
            else None
        ),
        firearm_reserve_ammo=(
            firearm_profile.starting_reserve_ammo
            if firearm_profile is not None
            else None
        ),
    )


def build_threat_clock_state(progress_state: ScenarioProgressState) -> ThreatClockState:
    return ThreatClockState(
        pressure_level=len(
            [
                prompt
                for prompt in progress_state.queued_kp_prompts
                if prompt.status.value in {"pending", "acknowledged"}
                and prompt.category != CAMPAIGN_THREAD_CONTINUATION_CATEGORY
            ]
        ),
        threat_level=len([objective for objective in progress_state.active_scene_objectives if not objective.resolved]),
        countdown_segments=max(
            0,
            len(progress_state.unlocked_beats) - len(progress_state.completed_beats),
        ),
        stalled=(
            not progress_state.current_beat
            and not progress_state.active_scene_objectives
            and not progress_state.queued_kp_prompts
        ),
    )
