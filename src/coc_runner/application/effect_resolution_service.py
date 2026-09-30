from __future__ import annotations

from datetime import datetime

from coc_runner.domain.canonical_state import (
    CanonicalBeatStatus,
    CanonicalObjectiveCompletionSource,
    CanonicalObjectiveConsequenceSource,
    CanonicalObjectiveStatus,
    CanonicalRevealSource,
    CanonicalSceneGateSource,
    CanonicalSceneGateStatus,
    CanonicalSceneStatus,
    CanonicalUnresolvedResidualScope,
    CanonicalVisibilityScope,
)
from coc_runner.domain.effects import (
    BeatOwnedFallbackRuntimeUpdate,
    BeatRuntimeUpdate,
    CanonicalStateEffectSet,
    ClueRuntimeUpdate,
    NpcRuntimeUpdate,
    ObjectiveRuntimeUpdate,
    SceneGateOwnedResidualRuntimeUpdate,
    SceneGateRuntimeUpdate,
    SceneRuntimeUpdate,
    ThreatClockAdvance,
    UnresolvedResidualRuntimeUpdate,
    WorldTimeAdvance,
)
from coc_runner.domain.models import (
    AuthoritativeAction,
    AuthoritativeActionSource,
    ScenarioBeat,
    ScenarioBeatTransitionRecord,
    ScenarioBeatTransitionType,
    ScenarioClue,
    SessionState,
)
from coc_runner.domain.scenario_runtime import (
    build_normalized_beat_owned_source_ref_batch,
    build_normalized_objective_consequence_source_ref_batch,
    build_normalized_scene_gate_residual_source_ref_batch,
    build_scene_gate_id,
    build_threat_clock_state,
    collect_scene_ids_for_beat,
    derive_reveal_source,
    resolve_npc_knowledge_scope,
    resolve_action_level_unresolved_residual_attribution,
    resolve_scene_gate_owned_residual_attribution,
    resolve_beat_owned_fallback_attribution,
    resolve_objective_consequence_attribution,
    resolve_objective_activation_source,
    resolve_canonical_beat_status,
    resolve_unresolved_residual_attribution,
    to_canonical_visibility_scope,
)


class EffectResolutionService:
    def resolve_authoritative_action(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        current_time: datetime,
        previous_active_scene_id: str | None,
    ) -> CanonicalStateEffectSet:
        scene_updates: list[SceneRuntimeUpdate] = []
        current_scene_id = session.current_scene.scene_id
        if previous_active_scene_id and previous_active_scene_id != current_scene_id:
            scene_updates.append(
                SceneRuntimeUpdate(
                    scene_id=previous_active_scene_id,
                    status=CanonicalSceneStatus.SUSPENDED,
                    exited_at=current_time,
                    current_location_ref=None,
                )
            )
        if authoritative_action.effects.scene_transitions:
            consequence_tags = [
                tag
                for effect in authoritative_action.effects.scene_transitions
                for tag in effect.consequence_tags
                if tag.strip()
            ]
            scene_updates.append(
                SceneRuntimeUpdate(
                    scene_id=current_scene_id,
                    status=CanonicalSceneStatus.ACTIVE,
                    entered_at=current_time,
                    current_location_ref=current_scene_id,
                    increment_entry_count=previous_active_scene_id != current_scene_id,
                    add_flags=consequence_tags,
                )
            )
        for applied_effect in authoritative_action.applied_effects:
            if applied_effect.effect_type != "beat_consequence.reveal_scene":
                continue
            if applied_effect.target_ref == current_scene_id:
                continue
            scene_updates.append(
                SceneRuntimeUpdate(
                    scene_id=applied_effect.target_ref,
                    status=CanonicalSceneStatus.AVAILABLE,
                    add_flags=["revealed_by_progression"],
                )
            )

        beat_updates: dict[str, BeatRuntimeUpdate] = {}
        scene_gate_updates: dict[str, SceneGateRuntimeUpdate] = {}
        for transition in authoritative_action.applied_beat_transitions:
            beat = self._find_beat(session, beat_id=transition.beat_id)
            if beat is None:
                continue
            beat_update = beat_updates.get(beat.beat_id)
            if beat_update is None:
                beat_update = beat_updates[beat.beat_id] = BeatRuntimeUpdate(
                    beat_id=beat.beat_id,
                    status=resolve_canonical_beat_status(
                        progress_state=session.progress_state,
                        beat_id=beat.beat_id,
                    ),
                    bound_scene_ids=collect_scene_ids_for_beat(
                        scenario=session.scenario,
                        beat=beat,
                    ),
                    last_changed_at=current_time,
                )
            self._merge_beat_transition_flags(beat_update, transition)
            if transition.transition == ScenarioBeatTransitionType.CURRENT:
                beat_update.status = CanonicalBeatStatus.CURRENT
                beat_update.activated_at = current_time
                beat_update.increment_entry_count = True
            elif transition.transition == ScenarioBeatTransitionType.COMPLETED:
                beat_update.status = CanonicalBeatStatus.COMPLETED
                beat_update.completed_at = current_time
            elif transition.transition == ScenarioBeatTransitionType.BLOCKED:
                beat_update.status = CanonicalBeatStatus.BLOCKED
            elif transition.transition == ScenarioBeatTransitionType.UNLOCKED:
                beat_update.status = CanonicalBeatStatus.UNLOCKED

            for scene_id in beat_update.bound_scene_ids or []:
                if scene_id == current_scene_id:
                    continue
                gate_update = scene_gate_updates.get(scene_id)
                if gate_update is None:
                    gate_update = scene_gate_updates[scene_id] = SceneGateRuntimeUpdate(
                        gate_id=build_scene_gate_id(
                            source_scene_id=current_scene_id,
                            target_scene_id=scene_id,
                        ),
                        target_scene_id=scene_id,
                        source_scene_id=current_scene_id,
                    )
                gate_update.status = (
                    CanonicalSceneGateStatus.AVAILABLE
                    if scene_id in session.progress_state.revealed_scene_refs
                    else CanonicalSceneGateStatus.LOCKED
                )
                gate_update.source_kind = self._transition_gate_source_kind(
                    authoritative_action=authoritative_action,
                    transition=transition,
                )
                gate_update.source_refs = self._gate_source_refs(beat=beat, transition=transition)
                gate_update.available_from_scene_ids = [current_scene_id]
                gate_update.last_changed_at = current_time

        if (
            previous_active_scene_id
            and previous_active_scene_id != current_scene_id
            and current_scene_id
        ):
            scene_gate_updates[current_scene_id] = SceneGateRuntimeUpdate(
                gate_id=build_scene_gate_id(
                    source_scene_id=previous_active_scene_id,
                    target_scene_id=current_scene_id,
                ),
                target_scene_id=current_scene_id,
                source_scene_id=previous_active_scene_id,
                status=CanonicalSceneGateStatus.COMPLETED,
                source_kind=(
                    CanonicalSceneGateSource.MANUAL_KEEPER_ACTION
                    if authoritative_action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
                    else CanonicalSceneGateSource.SCENE_TRANSITION
                ),
                source_refs=[authoritative_action.action_id],
                available_from_scene_ids=[previous_active_scene_id],
                last_changed_at=current_time,
            )

        for applied_effect in authoritative_action.applied_effects:
            if applied_effect.effect_type != "beat_consequence.reveal_scene":
                continue
            if applied_effect.target_ref == current_scene_id:
                continue
            gate_update = scene_gate_updates.get(applied_effect.target_ref)
            if gate_update is None:
                gate_update = scene_gate_updates[applied_effect.target_ref] = SceneGateRuntimeUpdate(
                    gate_id=build_scene_gate_id(
                        source_scene_id=current_scene_id,
                        target_scene_id=applied_effect.target_ref,
                    ),
                    target_scene_id=applied_effect.target_ref,
                    source_scene_id=current_scene_id,
                )
            gate_update.status = (
                CanonicalSceneGateStatus.AVAILABLE
                if applied_effect.target_ref in session.progress_state.revealed_scene_refs
                else CanonicalSceneGateStatus.LOCKED
            )
            gate_update.source_kind = (
                CanonicalSceneGateSource.MANUAL_KEEPER_ACTION
                if authoritative_action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
                else CanonicalSceneGateSource.BEAT_COMPLETION
            )
            gate_update.source_refs = [applied_effect.target_ref]
            gate_update.available_from_scene_ids = [current_scene_id]
            gate_update.last_changed_at = current_time

        objective_updates: list[ObjectiveRuntimeUpdate] = []
        beat_owned_fallback_updates: list[BeatOwnedFallbackRuntimeUpdate] = []
        scene_gate_owned_residual_updates: list[SceneGateOwnedResidualRuntimeUpdate] = []
        unresolved_residual_updates: list[UnresolvedResidualRuntimeUpdate] = []
        activated_objectives = [
            objective
            for objective in session.progress_state.active_scene_objectives
            if not objective.resolved and objective.source_action_id == authoritative_action.action_id
        ]
        resolved_objectives = [
            objective
            for objective in session.progress_state.active_scene_objectives
            if objective.resolved and objective.resolved_by_action_id == authoritative_action.action_id
        ]
        resolved_objective_ids = {objective.objective_id for objective in resolved_objectives}
        completed_records = [
            record
            for record in session.progress_state.completed_objective_history
            if record.source_action_id == authoritative_action.action_id
        ]
        for record in completed_records:
            if record.objective_id in resolved_objective_ids:
                continue
            resolved_objectives.append(record)
        triggered_gate_refs = [
            update.target_scene_id
            for update in scene_gate_updates.values()
            if update.status in {
                CanonicalSceneGateStatus.AVAILABLE,
                CanonicalSceneGateStatus.COMPLETED,
            }
        ]
        triggered_beat_refs = [
            transition.beat_id
            for transition in authoritative_action.applied_beat_transitions
            if transition.transition in {
                ScenarioBeatTransitionType.CURRENT,
                ScenarioBeatTransitionType.COMPLETED,
                ScenarioBeatTransitionType.UNLOCKED,
            }
        ]
        objective_completion_source = self._objective_completion_source(
            authoritative_action=authoritative_action,
        )
        objective_consequence_source = self._objective_consequence_source(
            authoritative_action=authoritative_action,
            triggered_gate_refs=triggered_gate_refs,
            triggered_beat_refs=triggered_beat_refs,
        )
        applied_at_version = session.state_version + 1
        scene_reveal_target_ids = {
            applied_effect.target_ref
            for applied_effect in authoritative_action.applied_effects
            if applied_effect.effect_type == "beat_consequence.reveal_scene"
        }
        gate_source_kinds = {
            target_scene_id: update.source_kind or CanonicalSceneGateSource.UNKNOWN
            for target_scene_id, update in scene_gate_updates.items()
        }
        gate_ids = {
            target_scene_id: update.gate_id
            for target_scene_id, update in scene_gate_updates.items()
        }
        for objective in activated_objectives:
            objective_updates.append(
                ObjectiveRuntimeUpdate(
                    objective_id=objective.objective_id,
                    text=objective.text,
                    scene_id=objective.scene_id,
                    beat_id=objective.beat_id,
                    status=CanonicalObjectiveStatus.ACTIVE,
                    activation_source=resolve_objective_activation_source(
                        origin=objective.origin,
                        source_action_id=objective.source_action_id,
                    ),
                    last_changed_at=current_time,
                )
            )
        for objective in resolved_objectives:
            attribution = resolve_objective_consequence_attribution(
                scenario=session.scenario,
                completed_objective=objective,
                action_completed_objectives=resolved_objectives,
                action_triggered_gate_refs=triggered_gate_refs,
                action_triggered_beat_refs=triggered_beat_refs,
            )
            objective_updates.append(
                ObjectiveRuntimeUpdate(
                    objective_id=objective.objective_id,
                    text=objective.text,
                    scene_id=objective.scene_id,
                    beat_id=objective.beat_id,
                    status=CanonicalObjectiveStatus.COMPLETED,
                    activation_source=resolve_objective_activation_source(
                        origin=objective.origin,
                        source_action_id=objective.source_action_id,
                    ),
                    completion_source=objective_completion_source,
                    consequence_source=objective_consequence_source,
                    attribution_mode=attribution.attribution_mode,
                    triggered_gate_refs=attribution.triggered_gate_refs,
                    triggered_beat_refs=attribution.triggered_beat_refs,
                    normalized_source_refs=build_normalized_objective_consequence_source_ref_batch(
                        scenario=session.scenario,
                        revealed_scene_refs=set(session.progress_state.revealed_scene_refs),
                        triggered_gate_refs=attribution.triggered_gate_refs,
                        triggered_beat_refs=attribution.triggered_beat_refs,
                        linked_next_beat_refs=attribution.linked_next_beat_refs,
                        attribution_mode=attribution.attribution_mode,
                        next_beat_attribution_mode=attribution.next_beat_attribution_mode,
                    ),
                    linked_next_beat_refs=attribution.linked_next_beat_refs,
                    next_beat_attribution_mode=attribution.next_beat_attribution_mode,
                    resolved_by_action_id=authoritative_action.action_id,
                    applied_by_action_id=(
                        authoritative_action.action_id
                        if objective_consequence_source is not None
                        else None
                    ),
                    applied_at_version=(
                        applied_at_version if objective_consequence_source is not None else None
                    ),
                    last_changed_at=current_time,
                )
            )
        completed_beat_ids = [
            transition.beat_id
            for transition in authoritative_action.applied_beat_transitions
            if transition.transition == ScenarioBeatTransitionType.COMPLETED
        ]
        for completed_beat_id in completed_beat_ids:
            source_beat = self._find_beat(session, beat_id=completed_beat_id)
            if source_beat is None:
                continue
            scene_gate_owned_residuals = resolve_scene_gate_owned_residual_attribution(
                scenario=session.scenario,
                source_beat=source_beat,
                action_completed_objectives=resolved_objectives,
                action_triggered_beat_refs=triggered_beat_refs,
                action_gate_source_kinds=gate_source_kinds,
                action_gate_ids=gate_ids,
                scene_reveal_target_ids=scene_reveal_target_ids,
            )
            scene_gate_owned_follow_up_refs = [
                beat_ref
                for residual in scene_gate_owned_residuals
                for beat_ref in residual.residual_beat_refs
            ]
            unresolved_residuals = resolve_unresolved_residual_attribution(
                scenario=session.scenario,
                source_beat=source_beat,
                action_completed_objectives=resolved_objectives,
                action_triggered_beat_refs=triggered_beat_refs,
                action_gate_source_kinds=gate_source_kinds,
                revealed_scene_refs=set(session.progress_state.revealed_scene_refs),
                excluded_follow_up_refs=scene_gate_owned_follow_up_refs,
            )
            unresolved_follow_up_refs = [
                beat_ref
                for unresolved in unresolved_residuals
                for beat_ref in unresolved.residual_beat_refs
            ]
            for residual in scene_gate_owned_residuals:
                scene_gate_owned_residual_updates.append(
                    SceneGateOwnedResidualRuntimeUpdate(
                        target_scene_id=residual.target_scene_id,
                        gate_id=residual.gate_id,
                        residual_beat_refs=residual.residual_beat_refs,
                        residual_gate_refs=residual.residual_gate_refs,
                        normalized_source_refs=build_normalized_scene_gate_residual_source_ref_batch(
                            scenario=session.scenario,
                            revealed_scene_refs=set(session.progress_state.revealed_scene_refs),
                            residual_gate_refs=residual.residual_gate_refs,
                            residual_beat_refs=residual.residual_beat_refs,
                            ownership_mode=residual.ownership_mode,
                        ),
                        ownership_mode=residual.ownership_mode,
                        residual_source=residual.residual_source,
                        applied_by_action_id=authoritative_action.action_id,
                        applied_at_version=applied_at_version,
                        last_changed_at=current_time,
                    )
                )
            for unresolved in unresolved_residuals:
                unresolved_residual_updates.append(
                    UnresolvedResidualRuntimeUpdate(
                        unresolved_id=unresolved.unresolved_id,
                        source_beat_ids=unresolved.source_beat_ids,
                        residual_scene_refs=unresolved.residual_scene_refs,
                        residual_beat_refs=unresolved.residual_beat_refs,
                        residual_gate_refs=unresolved.residual_gate_refs,
                        normalized_source_refs=unresolved.normalized_source_refs,
                        unresolved_scope=unresolved.unresolved_scope,
                        unresolved_mode=unresolved.unresolved_mode,
                        unresolved_source_kind=unresolved.unresolved_source_kind,
                        applied_by_action_id=authoritative_action.action_id,
                        applied_at_version=applied_at_version,
                        last_changed_at=current_time,
                    )
                )
            beat_fallback = resolve_beat_owned_fallback_attribution(
                source_beat=source_beat,
                action_completed_objectives=resolved_objectives,
                action_triggered_beat_refs=triggered_beat_refs,
                excluded_follow_up_refs=[
                    *scene_gate_owned_follow_up_refs,
                    *unresolved_follow_up_refs,
                ],
            )
            if beat_fallback is None:
                continue
            beat_owned_fallback_updates.append(
                BeatOwnedFallbackRuntimeUpdate(
                    source_beat_id=beat_fallback.source_beat_id,
                    follow_up_beat_refs=beat_fallback.follow_up_beat_refs,
                    normalized_source_refs=build_normalized_beat_owned_source_ref_batch(
                        scenario=session.scenario,
                        revealed_scene_refs=set(session.progress_state.revealed_scene_refs),
                        follow_up_beat_refs=beat_fallback.follow_up_beat_refs,
                        ownership_mode=beat_fallback.ownership_mode,
                    ),
                    ownership_mode=beat_fallback.ownership_mode,
                    applied_by_action_id=authoritative_action.action_id,
                    applied_at_version=applied_at_version,
                    last_changed_at=current_time,
                )
            )

        claimed_gate_refs = {
            gate_ref
            for update in objective_updates
            for gate_ref in update.triggered_gate_refs or []
        }
        claimed_gate_refs.update(
            gate_ref
            for update in scene_gate_owned_residual_updates
            for gate_ref in update.residual_gate_refs or []
        )
        claimed_gate_refs.update(
            gate_ref
            for update in unresolved_residual_updates
            if update.unresolved_scope == CanonicalUnresolvedResidualScope.ACTION_LEVEL
            for gate_ref in update.residual_gate_refs or []
        )
        claimed_scene_refs = {
            scene_ref
            for update in objective_updates
            for scene_ref in update.triggered_gate_refs or []
        }
        claimed_scene_refs.update(
            update.target_scene_id for update in scene_gate_owned_residual_updates
        )
        claimed_scene_refs.update(
            scene_ref
            for update in unresolved_residual_updates
            if update.unresolved_scope == CanonicalUnresolvedResidualScope.ACTION_LEVEL
            for scene_ref in update.residual_scene_refs or []
        )
        claimed_beat_refs = {
            beat_ref
            for update in objective_updates
            for beat_ref in (update.triggered_beat_refs or [])
        }
        claimed_beat_refs.update(
            beat_ref
            for update in objective_updates
            for beat_ref in (update.linked_next_beat_refs or [])
        )
        claimed_beat_refs.update(
            beat_ref
            for update in beat_owned_fallback_updates
            for beat_ref in update.follow_up_beat_refs or []
        )
        claimed_beat_refs.update(
            beat_ref
            for update in scene_gate_owned_residual_updates
            for beat_ref in update.residual_beat_refs or []
        )
        claimed_beat_refs.update(
            beat_ref
            for update in unresolved_residual_updates
            for beat_ref in update.residual_beat_refs or []
        )
        action_level_unresolved = resolve_action_level_unresolved_residual_attribution(
            scenario=session.scenario,
            revealed_scene_refs=set(session.progress_state.revealed_scene_refs),
            action_completed_objectives=resolved_objectives,
            action_triggered_scene_refs=list(scene_reveal_target_ids),
            action_triggered_gate_refs=triggered_gate_refs,
            action_triggered_beat_refs=triggered_beat_refs,
            claimed_scene_refs=list(claimed_scene_refs),
            claimed_gate_refs=list(claimed_gate_refs),
            claimed_beat_refs=list(claimed_beat_refs),
        )
        if action_level_unresolved is not None:
            unresolved_residual_updates.append(
                UnresolvedResidualRuntimeUpdate(
                    unresolved_id=action_level_unresolved.unresolved_id,
                    source_beat_ids=action_level_unresolved.source_beat_ids,
                    residual_scene_refs=action_level_unresolved.residual_scene_refs,
                    residual_beat_refs=action_level_unresolved.residual_beat_refs,
                    residual_gate_refs=action_level_unresolved.residual_gate_refs,
                    normalized_source_refs=action_level_unresolved.normalized_source_refs,
                    unresolved_scope=action_level_unresolved.unresolved_scope,
                    unresolved_mode=action_level_unresolved.unresolved_mode,
                    unresolved_source_kind=action_level_unresolved.unresolved_source_kind,
                    applied_by_action_id=authoritative_action.action_id,
                    applied_at_version=applied_at_version,
                    last_changed_at=current_time,
                )
            )

        clue_updates: list[ClueRuntimeUpdate] = []
        activated_fail_forward = set(session.progress_state.activated_fail_forward_clues)
        for effect in authoritative_action.effects.clue_state_effects:
            clue = self._find_clue(
                session,
                clue_id=effect.clue_id,
                clue_title=effect.clue_title,
            )
            if clue is None:
                continue
            reveal_source = derive_reveal_source(
                discovered_via=clue.discovered_via,
                activated_fail_forward_clues=activated_fail_forward,
                clue_id=clue.clue_id,
            )
            if effect.activate_fail_forward and reveal_source is None:
                reveal_source = CanonicalRevealSource.FAIL_FORWARD
            clue_updates.append(
                ClueRuntimeUpdate(
                    clue_id=clue.clue_id,
                    discovered=clue.status.value != "undiscovered" or bool(clue.discovered_by),
                    revealed=(
                        clue.status.value != "undiscovered"
                        or clue.visibility_scope.value != "kp_only"
                        or bool(clue.visible_to)
                    ),
                    reveal_source=reveal_source,
                    fail_forward_revealed=(
                        effect.activate_fail_forward
                        or clue.clue_id in activated_fail_forward
                        or reveal_source == CanonicalRevealSource.FAIL_FORWARD
                    ),
                    visibility_scope=to_canonical_visibility_scope(clue.visibility_scope),
                    visible_to=list(clue.visible_to),
                    owner_actor_ids=list(clue.owner_actor_ids),
                    discovered_by_actor_ids=list(clue.discovered_by),
                    bound_scene_ids=[
                        scene.scene_id
                        for scene in session.scenario.scenes
                        if clue.clue_id in scene.linked_clue_ids
                    ],
                )
            )

        npc_updates: list[NpcRuntimeUpdate] = []
        participant_ids = [participant.actor_id for participant in session.participants]
        npc_runtime = session.canonical_state.npc_runtime if session.canonical_state is not None else {}
        seen_npc_ids: set[str] = set()
        for npc_id, attitude in session.progress_state.npc_attitudes.items():
            if npc_id in seen_npc_ids:
                continue
            seen_npc_ids.add(npc_id)
            npc_updates.append(
                NpcRuntimeUpdate(
                    npc_id=npc_id,
                    stance=attitude,
                )
            )
        for applied_effect in authoritative_action.applied_effects:
            if applied_effect.effect_type != "beat_consequence.npc_attitude":
                continue
            npc_id = applied_effect.target_ref
            visibility_scope, visible_to = resolve_npc_knowledge_scope(
                runtime=npc_runtime.get(npc_id),
                known_to_investigators=True,
                known_to_actor_ids=None,
                participant_ids=participant_ids,
            )
            if npc_id in seen_npc_ids:
                npc_updates.append(
                    NpcRuntimeUpdate(
                        npc_id=npc_id,
                        stance=session.progress_state.npc_attitudes.get(npc_id),
                        known_to_investigators=True,
                        present_in_scene=True,
                        active_scene_id=current_scene_id,
                        visibility_scope=visibility_scope,
                        visible_to=visible_to if visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET else None,
                        add_state_tags=["attitude_shift", "beat_progression"],
                    )
                )
                continue
            seen_npc_ids.add(npc_id)
            npc_updates.append(
                NpcRuntimeUpdate(
                    npc_id=npc_id,
                    stance=session.progress_state.npc_attitudes.get(npc_id),
                    known_to_investigators=True,
                    present_in_scene=True,
                    active_scene_id=current_scene_id,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to if visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET else None,
                    add_state_tags=["attitude_shift", "beat_progression"],
                )
            )
        for effect in authoritative_action.effects.npc_state_effects:
            visibility_scope, visible_to = resolve_npc_knowledge_scope(
                runtime=npc_runtime.get(effect.npc_id),
                known_to_investigators=effect.known_to_investigators,
                known_to_actor_ids=effect.known_to_actor_ids,
                participant_ids=participant_ids,
            )
            npc_updates.append(
                NpcRuntimeUpdate(
                    npc_id=effect.npc_id,
                    stance=session.progress_state.npc_attitudes.get(
                        effect.npc_id,
                        effect.stance,
                    ),
                    known_to_investigators=effect.known_to_investigators,
                    present_in_scene=effect.present_in_current_scene,
                    active_scene_id=(
                        current_scene_id if effect.present_in_current_scene else None
                    ),
                    clear_active_scene_id=not effect.present_in_current_scene,
                    visibility_scope=visibility_scope,
                    visible_to=visible_to,
                )
            )

        threat_clock = build_threat_clock_state(session.progress_state)
        scene_transition_delta = 1 if previous_active_scene_id != current_scene_id else 0
        return CanonicalStateEffectSet(
            active_scene_id=current_scene_id,
            active_beat_id=session.progress_state.current_beat,
            completed_beat_ids=list(session.progress_state.completed_beats),
            current_location_ref=current_scene_id,
            available_scene_gate_refs=list(session.progress_state.revealed_scene_refs),
            scene_updates=scene_updates,
            beat_updates=list(beat_updates.values()),
            beat_owned_fallback_updates=beat_owned_fallback_updates,
            scene_gate_owned_residual_updates=scene_gate_owned_residual_updates,
            unresolved_residual_updates=unresolved_residual_updates,
            scene_gate_updates=list(scene_gate_updates.values()),
            objective_updates=objective_updates,
            clue_updates=clue_updates,
            npc_updates=npc_updates,
            world_time_advance=WorldTimeAdvance(
                current_phase=session.current_scene.phase,
                scene_transition_delta=scene_transition_delta,
                last_advanced_at=current_time if scene_transition_delta else None,
            ),
            threat_clock_advance=ThreatClockAdvance(
                pressure_level=threat_clock.pressure_level,
                threat_level=threat_clock.threat_level,
                countdown_segments=threat_clock.countdown_segments,
                stalled=threat_clock.stalled,
            ),
        )

    @staticmethod
    def _merge_beat_transition_flags(
        beat_update: BeatRuntimeUpdate,
        transition: ScenarioBeatTransitionRecord,
    ) -> None:
        refs = [
            f"transition:{transition.transition.value}",
            *transition.condition_refs,
            *transition.consequence_refs,
        ]
        for ref in refs:
            if ref and ref not in beat_update.add_flags:
                beat_update.add_flags.append(ref)

    @staticmethod
    def _transition_gate_source_kind(
        *,
        authoritative_action: AuthoritativeAction,
        transition: ScenarioBeatTransitionRecord,
    ) -> CanonicalSceneGateSource:
        if transition.transition == ScenarioBeatTransitionType.FAIL_FORWARD_ACTIVATED:
            return CanonicalSceneGateSource.FAIL_FORWARD
        if authoritative_action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR:
            return CanonicalSceneGateSource.MANUAL_KEEPER_ACTION
        if transition.transition == ScenarioBeatTransitionType.COMPLETED:
            return CanonicalSceneGateSource.BEAT_COMPLETION
        return CanonicalSceneGateSource.BEAT_UNLOCK

    @staticmethod
    def _gate_source_refs(
        *,
        beat: ScenarioBeat,
        transition: ScenarioBeatTransitionRecord,
    ) -> list[str]:
        refs = [f"beat:{beat.beat_id}", *transition.condition_refs, *transition.consequence_refs]
        return [ref for ref in refs if ref]

    @staticmethod
    def _objective_completion_source(
        *,
        authoritative_action: AuthoritativeAction,
    ) -> CanonicalObjectiveCompletionSource:
        if authoritative_action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR:
            return CanonicalObjectiveCompletionSource.MANUAL_KEEPER_ACTION
        if any(
            applied_effect.effect_type == "beat_consequence.scene_objective"
            for applied_effect in authoritative_action.applied_effects
        ):
            return CanonicalObjectiveCompletionSource.BEAT_CONSEQUENCE
        return CanonicalObjectiveCompletionSource.AUTHORITATIVE_ACTION

    @staticmethod
    def _objective_consequence_source(
        *,
        authoritative_action: AuthoritativeAction,
        triggered_gate_refs: list[str],
        triggered_beat_refs: list[str],
    ) -> CanonicalObjectiveConsequenceSource | None:
        if not triggered_gate_refs and not triggered_beat_refs:
            return None
        if authoritative_action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR:
            return CanonicalObjectiveConsequenceSource.MANUAL_KEEPER_ACTION
        if any(
            applied_effect.effect_type == "beat_consequence.scene_objective"
            for applied_effect in authoritative_action.applied_effects
        ):
            return CanonicalObjectiveConsequenceSource.BEAT_CONSEQUENCE
        return CanonicalObjectiveConsequenceSource.AUTHORITATIVE_ACTION

    @staticmethod
    def _find_clue(
        session: SessionState,
        *,
        clue_id: str | None,
        clue_title: str | None,
    ) -> ScenarioClue | None:
        for clue in session.scenario.clues:
            if clue_id and clue.clue_id == clue_id:
                return clue
            if clue_title and clue.title == clue_title:
                return clue
        return None

    @staticmethod
    def _find_beat(
        session: SessionState,
        *,
        beat_id: str,
    ) -> ScenarioBeat | None:
        for beat in session.scenario.beats:
            if beat.beat_id == beat_id:
                return beat
        return None
