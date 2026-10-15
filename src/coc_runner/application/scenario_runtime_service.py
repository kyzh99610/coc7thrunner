from __future__ import annotations

from datetime import datetime

from coc_runner.domain.canonical_state import (
    BeatOwnedFallbackRuntimeState,
    BeatRuntimeState,
    CanonicalBeatStatus,
    CanonicalSceneGateSource,
    CanonicalSceneGateStatus,
    CanonicalSceneStatus,
    CanonicalVisibilityScope,
    CanonicalWorldState,
    ClueRuntimeState,
    NpcRuntimeState,
    ObjectiveRuntimeState,
    SceneGateOwnedResidualRuntimeState,
    SceneGateRuntimeState,
    SceneRuntimeState,
    UnresolvedResidualRuntimeState,
)
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.effects import CanonicalStateEffectSet
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_runtime import (
    build_beat_runtime_state,
    build_clue_runtime_state,
    build_initial_canonical_world_state,
    build_npc_runtime_state,
    build_objective_runtime_map,
    build_scene_gate_runtime_state,
    build_threat_clock_state,
    collect_scene_ids_for_beat,
    scene_entry_source,
)


class ScenarioRuntimeService:
    def initialize_state(
        self,
        *,
        session: SessionState,
        current_time: datetime,
    ) -> CanonicalWorldState:
        return build_initial_canonical_world_state(
            scenario=session.scenario,
            current_scene=session.current_scene,
            progress_state=session.progress_state,
            current_time=current_time,
        )

    def apply_canonical_effects(
        self,
        *,
        canonical_state: CanonicalWorldState,
        effects: CanonicalStateEffectSet,
    ) -> None:
        if effects.active_scene_id is not None:
            canonical_state.active_scene_id = effects.active_scene_id
        if effects.active_beat_id is not None:
            canonical_state.active_beat_id = effects.active_beat_id
        if effects.completed_beat_ids is not None:
            canonical_state.completed_beat_ids = list(effects.completed_beat_ids)
        if effects.current_location_ref is not None:
            canonical_state.current_location_ref = effects.current_location_ref
        if effects.available_scene_gate_refs is not None:
            canonical_state.available_scene_gate_refs = list(effects.available_scene_gate_refs)

        for update in effects.scene_updates:
            runtime = canonical_state.scene_runtime.get(update.scene_id)
            if runtime is None:
                runtime = canonical_state.scene_runtime[update.scene_id] = SceneRuntimeState(
                    scene_id=update.scene_id
                )
            if update.status is not None:
                runtime.status = update.status
            if update.entered_at is not None:
                runtime.last_entered_at = update.entered_at
            if update.exited_at is not None:
                runtime.last_exited_at = update.exited_at
            if update.current_location_ref is not None:
                runtime.current_location_ref = update.current_location_ref
            if update.increment_entry_count:
                runtime.entry_count += 1
            if update.available_transitions is not None:
                runtime.available_transitions = list(update.available_transitions)
            for flag in update.add_flags:
                if flag and flag not in runtime.flags:
                    runtime.flags.append(flag)

        for update in effects.beat_updates:
            runtime = canonical_state.beat_runtime.get(update.beat_id)
            if runtime is None:
                runtime = canonical_state.beat_runtime[update.beat_id] = BeatRuntimeState(
                    beat_id=update.beat_id
                )
            if update.status is not None:
                runtime.status = update.status
            if update.bound_scene_ids is not None:
                runtime.bound_scene_ids = list(update.bound_scene_ids)
            if update.activated_at is not None:
                runtime.last_activated_at = update.activated_at
            if update.completed_at is not None:
                runtime.last_completed_at = update.completed_at
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at
            if update.increment_entry_count:
                runtime.entry_count += 1
            for flag in update.add_flags:
                if flag and flag not in runtime.flags:
                    runtime.flags.append(flag)

        for update in effects.beat_owned_fallback_updates:
            runtime = canonical_state.beat_owned_fallback_runtime.get(update.source_beat_id)
            if runtime is None:
                runtime = canonical_state.beat_owned_fallback_runtime[update.source_beat_id] = (
                    BeatOwnedFallbackRuntimeState(source_beat_id=update.source_beat_id)
                )
            if update.follow_up_beat_refs is not None:
                runtime.follow_up_beat_refs = list(update.follow_up_beat_refs)
            if update.normalized_source_refs is not None:
                runtime.normalized_source_refs = [
                    item.model_copy(deep=True) for item in update.normalized_source_refs
                ]
            if update.ownership_mode is not None:
                runtime.ownership_mode = update.ownership_mode
            if update.applied_by_action_id is not None:
                runtime.applied_by_action_id = update.applied_by_action_id
            if update.applied_at_version is not None:
                runtime.applied_at_version = update.applied_at_version
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at

        for update in effects.scene_gate_owned_residual_updates:
            runtime = canonical_state.scene_gate_owned_residual_runtime.get(update.target_scene_id)
            if runtime is None:
                runtime = canonical_state.scene_gate_owned_residual_runtime[
                    update.target_scene_id
                ] = SceneGateOwnedResidualRuntimeState(target_scene_id=update.target_scene_id)
            if update.gate_id is not None:
                runtime.gate_id = update.gate_id
            if update.residual_beat_refs is not None:
                runtime.residual_beat_refs = list(update.residual_beat_refs)
            if update.residual_gate_refs is not None:
                runtime.residual_gate_refs = list(update.residual_gate_refs)
            if update.normalized_source_refs is not None:
                runtime.normalized_source_refs = [
                    item.model_copy(deep=True) for item in update.normalized_source_refs
                ]
            if update.ownership_mode is not None:
                runtime.ownership_mode = update.ownership_mode
            if update.residual_source is not None:
                runtime.residual_source = update.residual_source
            if update.applied_by_action_id is not None:
                runtime.applied_by_action_id = update.applied_by_action_id
            if update.applied_at_version is not None:
                runtime.applied_at_version = update.applied_at_version
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at

        for update in effects.unresolved_residual_updates:
            runtime = canonical_state.unresolved_residual_runtime.get(update.unresolved_id)
            if runtime is None:
                runtime = canonical_state.unresolved_residual_runtime[
                    update.unresolved_id
                ] = UnresolvedResidualRuntimeState(unresolved_id=update.unresolved_id)
            if update.source_beat_ids is not None:
                runtime.source_beat_ids = list(update.source_beat_ids)
            if update.residual_scene_refs is not None:
                runtime.residual_scene_refs = list(update.residual_scene_refs)
            if update.residual_beat_refs is not None:
                runtime.residual_beat_refs = list(update.residual_beat_refs)
            if update.residual_gate_refs is not None:
                runtime.residual_gate_refs = list(update.residual_gate_refs)
            if update.normalized_source_refs is not None:
                runtime.normalized_source_refs = [
                    item.model_copy(deep=True) for item in update.normalized_source_refs
                ]
            if update.unresolved_scope is not None:
                runtime.unresolved_scope = update.unresolved_scope
            if update.unresolved_mode is not None:
                runtime.unresolved_mode = update.unresolved_mode
            if update.unresolved_source_kind is not None:
                runtime.unresolved_source_kind = update.unresolved_source_kind
            if update.applied_by_action_id is not None:
                runtime.applied_by_action_id = update.applied_by_action_id
            if update.applied_at_version is not None:
                runtime.applied_at_version = update.applied_at_version
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at

        for update in effects.scene_gate_updates:
            runtime = canonical_state.scene_gate_runtime.get(update.target_scene_id)
            if runtime is None:
                runtime = canonical_state.scene_gate_runtime[update.target_scene_id] = (
                    SceneGateRuntimeState(
                        gate_id=update.gate_id,
                        target_scene_id=update.target_scene_id,
                    )
                )
            runtime.gate_id = update.gate_id
            if update.source_scene_id is not None:
                runtime.source_scene_id = update.source_scene_id
            if update.status is not None:
                runtime.status = update.status
            if update.source_kind is not None:
                runtime.source_kind = update.source_kind
            if update.source_refs is not None:
                runtime.source_refs = list(update.source_refs)
            if update.available_from_scene_ids is not None:
                runtime.available_from_scene_ids = list(update.available_from_scene_ids)
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at

        for update in effects.objective_updates:
            runtime = canonical_state.objective_runtime.get(update.objective_id)
            if runtime is None:
                runtime = canonical_state.objective_runtime[update.objective_id] = (
                    ObjectiveRuntimeState(
                        objective_id=update.objective_id,
                        text=update.text or update.objective_id,
                    )
                )
            if update.text is not None:
                runtime.text = update.text
            if update.scene_id is not None:
                runtime.scene_id = update.scene_id
            if update.beat_id is not None:
                runtime.beat_id = update.beat_id
            if update.status is not None:
                runtime.status = update.status
            if update.activation_source is not None:
                runtime.activation_source = update.activation_source
            if update.completion_source is not None:
                runtime.completion_source = update.completion_source
            if update.consequence_source is not None:
                runtime.consequence_source = update.consequence_source
            if update.attribution_mode is not None:
                runtime.attribution_mode = update.attribution_mode
            if update.linked_next_beat_refs is not None:
                runtime.linked_next_beat_refs = list(update.linked_next_beat_refs)
                runtime.next_beat_attribution_mode = update.next_beat_attribution_mode
            elif update.next_beat_attribution_mode is not None:
                runtime.next_beat_attribution_mode = update.next_beat_attribution_mode
            if update.visibility_scope is not None:
                runtime.visibility_scope = update.visibility_scope
            if update.visible_to is not None:
                runtime.visible_to = list(update.visible_to)
            if update.bound_scene_ids is not None:
                runtime.bound_scene_ids = list(update.bound_scene_ids)
            if update.triggered_gate_refs is not None:
                runtime.triggered_gate_refs = list(update.triggered_gate_refs)
            if update.triggered_beat_refs is not None:
                runtime.triggered_beat_refs = list(update.triggered_beat_refs)
            if update.normalized_source_refs is not None:
                runtime.normalized_source_refs = [
                    item.model_copy(deep=True) for item in update.normalized_source_refs
                ]
            if update.resolved_by_action_id is not None:
                runtime.resolved_by_action_id = update.resolved_by_action_id
            if update.applied_by_action_id is not None:
                runtime.applied_by_action_id = update.applied_by_action_id
            if update.applied_at_version is not None:
                runtime.applied_at_version = update.applied_at_version
            if update.last_changed_at is not None:
                runtime.last_changed_at = update.last_changed_at

        for update in effects.clue_updates:
            runtime = canonical_state.clue_runtime.get(update.clue_id)
            if runtime is None:
                runtime = canonical_state.clue_runtime[update.clue_id] = ClueRuntimeState(
                    clue_id=update.clue_id
                )
            if update.discovered is not None:
                runtime.discovered = update.discovered
            if update.revealed is not None:
                runtime.revealed = update.revealed
            if update.reveal_source is not None:
                runtime.reveal_source = update.reveal_source
            if update.fail_forward_revealed is not None:
                runtime.fail_forward_revealed = update.fail_forward_revealed
            if update.visibility_scope is not None:
                runtime.visibility_scope = update.visibility_scope
            if update.visible_to is not None:
                runtime.visible_to = list(update.visible_to)
            if update.owner_actor_ids is not None:
                runtime.owner_actor_ids = list(update.owner_actor_ids)
            if update.discovered_by_actor_ids is not None:
                runtime.discovered_by_actor_ids = list(update.discovered_by_actor_ids)
            if update.bound_scene_ids is not None:
                runtime.bound_scene_ids = list(update.bound_scene_ids)

        for update in effects.npc_updates:
            runtime = canonical_state.npc_runtime.get(update.npc_id)
            if runtime is None:
                runtime = canonical_state.npc_runtime[update.npc_id] = NpcRuntimeState(
                    npc_id=update.npc_id
                )
            if update.known_to_investigators is not None:
                runtime.known_to_investigators = update.known_to_investigators
            if update.present_in_scene is not None:
                runtime.present_in_scene = update.present_in_scene
            if update.clear_active_scene_id:
                runtime.active_scene_id = None
            elif update.active_scene_id is not None:
                runtime.active_scene_id = update.active_scene_id
            if update.stance is not None:
                runtime.stance = update.stance
            if update.visibility_scope is not None:
                runtime.visibility_scope = update.visibility_scope
            if update.visible_to is not None:
                runtime.visible_to = list(update.visible_to)
            for tag in update.add_state_tags:
                if tag and tag not in runtime.state_tags:
                    runtime.state_tags.append(tag)

        if effects.world_time_advance is not None:
            if effects.world_time_advance.current_phase is not None:
                canonical_state.world_time_state.current_phase = effects.world_time_advance.current_phase
            if effects.world_time_advance.scene_transition_delta:
                canonical_state.world_time_state.scene_transition_count += (
                    effects.world_time_advance.scene_transition_delta
                )
            if effects.world_time_advance.last_advanced_at is not None:
                canonical_state.world_time_state.last_advanced_at = (
                    effects.world_time_advance.last_advanced_at
                )

        if effects.threat_clock_advance is not None:
            if effects.threat_clock_advance.pressure_level is not None:
                canonical_state.threat_clock_state.pressure_level = (
                    effects.threat_clock_advance.pressure_level
                )
            if effects.threat_clock_advance.threat_level is not None:
                canonical_state.threat_clock_state.threat_level = (
                    effects.threat_clock_advance.threat_level
                )
            if effects.threat_clock_advance.countdown_segments is not None:
                canonical_state.threat_clock_state.countdown_segments = (
                    effects.threat_clock_advance.countdown_segments
                )
            if effects.threat_clock_advance.stalled is not None:
                canonical_state.threat_clock_state.stalled = effects.threat_clock_advance.stalled

    def synchronize_with_session(
        self,
        *,
        canonical_state: CanonicalWorldState,
        session: SessionState,
        current_time: datetime,
    ) -> None:
        if canonical_state.active_scene_id != session.current_scene.scene_id:
            canonical_state.active_scene_id = session.current_scene.scene_id
        canonical_state.active_beat_id = session.progress_state.current_beat
        canonical_state.completed_beat_ids = list(session.progress_state.completed_beats)
        canonical_state.current_location_ref = session.current_scene.scene_id
        canonical_state.world_time_state.current_phase = session.current_scene.phase

        revealed_scene_refs = set(session.progress_state.revealed_scene_refs)
        for scene in session.scenario.scenes:
            entry_available = scene_entry_source(scene, session.scenario)[0] != CanonicalSceneGateSource.UNKNOWN
            runtime = canonical_state.scene_runtime.get(scene.scene_id)
            if runtime is None:
                runtime = canonical_state.scene_runtime[scene.scene_id] = SceneRuntimeState(
                    scene_id=scene.scene_id
                )
            if scene.scene_id == canonical_state.active_scene_id:
                runtime.status = CanonicalSceneStatus.ACTIVE
                runtime.current_location_ref = canonical_state.current_location_ref
            elif runtime.status in {CanonicalSceneStatus.COMPLETED, CanonicalSceneStatus.FAILED}:
                pass
            elif runtime.status == CanonicalSceneStatus.SUSPENDED and (
                scene.revealed or scene.scene_id in revealed_scene_refs or entry_available
            ):
                pass
            elif scene.revealed or scene.scene_id in revealed_scene_refs or entry_available:
                runtime.status = CanonicalSceneStatus.AVAILABLE
            else:
                runtime.status = CanonicalSceneStatus.LOCKED
            if runtime.status == CanonicalSceneStatus.ACTIVE and runtime.last_entered_at is None:
                runtime.last_entered_at = current_time
                runtime.entry_count = max(1, runtime.entry_count)

        available_scene_gate_refs: list[str] = []
        for target_scene in session.scenario.scenes:
            if target_scene.scene_id == canonical_state.active_scene_id:
                continue
            existing_gate = canonical_state.scene_gate_runtime.get(target_scene.scene_id)
            inferred_source_kind, inferred_source_refs = self._infer_scene_gate_source(
                session=session,
                target_scene_id=target_scene.scene_id,
            )
            gate = build_scene_gate_runtime_state(
                source_scene_id=canonical_state.active_scene_id,
                target_scene=target_scene,
                active_scene_id=canonical_state.active_scene_id,
                scene_runtime=canonical_state.scene_runtime.get(target_scene.scene_id),
                progress_state=session.progress_state,
                current_time=current_time,
                source_kind=(
                    existing_gate.source_kind
                    if existing_gate is not None
                    and existing_gate.source_kind != CanonicalSceneGateSource.UNKNOWN
                    else inferred_source_kind
                ),
                source_refs=(
                    list(existing_gate.source_refs)
                    if existing_gate is not None and existing_gate.source_refs
                    else inferred_source_refs
                ),
            )
            if existing_gate is not None:
                gate.last_changed_at = existing_gate.last_changed_at or gate.last_changed_at
            if gate.status == CanonicalSceneGateStatus.AVAILABLE:
                available_scene_gate_refs.append(target_scene.scene_id)
            canonical_state.scene_gate_runtime[target_scene.scene_id] = gate

        for scene in session.scenario.scenes:
            runtime = canonical_state.scene_runtime[scene.scene_id]
            if scene.scene_id == canonical_state.active_scene_id:
                runtime.available_transitions = list(available_scene_gate_refs)
            else:
                runtime.available_transitions = []

        for beat in session.scenario.beats:
            existing_runtime = canonical_state.beat_runtime.get(beat.beat_id)
            computed_runtime = build_beat_runtime_state(
                beat=beat,
                scenario=session.scenario,
                progress_state=session.progress_state,
                current_time=current_time,
            )
            if existing_runtime is not None:
                computed_runtime.flags = list(dict.fromkeys([*existing_runtime.flags, *computed_runtime.flags]))
                if existing_runtime.status == computed_runtime.status:
                    computed_runtime.entry_count = existing_runtime.entry_count
                    computed_runtime.last_activated_at = existing_runtime.last_activated_at
                    computed_runtime.last_completed_at = existing_runtime.last_completed_at
                    computed_runtime.last_changed_at = existing_runtime.last_changed_at
                else:
                    computed_runtime.last_changed_at = current_time
                    if computed_runtime.status == CanonicalBeatStatus.CURRENT:
                        computed_runtime.entry_count = max(1, existing_runtime.entry_count + 1)
                        computed_runtime.last_activated_at = current_time
                        computed_runtime.last_completed_at = existing_runtime.last_completed_at
                    elif computed_runtime.status == CanonicalBeatStatus.COMPLETED:
                        computed_runtime.entry_count = existing_runtime.entry_count
                        computed_runtime.last_activated_at = existing_runtime.last_activated_at
                        computed_runtime.last_completed_at = (
                            existing_runtime.last_completed_at or current_time
                        )
                    else:
                        computed_runtime.entry_count = existing_runtime.entry_count
                        computed_runtime.last_activated_at = existing_runtime.last_activated_at
                        computed_runtime.last_completed_at = existing_runtime.last_completed_at
            canonical_state.beat_runtime[beat.beat_id] = computed_runtime

        activated_fail_forward = set(session.progress_state.activated_fail_forward_clues)
        for clue in session.scenario.clues:
            runtime = build_clue_runtime_state(
                clue=clue,
                scenario=session.scenario,
                activated_fail_forward_clues=activated_fail_forward,
            )
            existing = canonical_state.clue_runtime.get(clue.clue_id)
            if existing is not None and existing.reveal_source is not None and runtime.reveal_source is None:
                runtime.reveal_source = existing.reveal_source
            canonical_state.clue_runtime[clue.clue_id] = runtime

        scene_ids = {scene.scene_id for scene in session.scenario.scenes}
        for npc in session.scenario.npcs:
            runtime = canonical_state.npc_runtime.get(npc.npc_id) or build_npc_runtime_state(
                npc=npc,
                progress_state=session.progress_state,
            )
            if npc.combat_profile is not None and not runtime.combat_capable:
                runtime.combat_capable = True
                runtime.max_hit_points = npc.combat_profile.max_hit_points
                runtime.current_hit_points = npc.combat_profile.max_hit_points
                runtime.combat_status = NpcCombatStatus.READY
            firearm_profile = (
                npc.combat_profile.firearm_profile
                if npc.combat_profile is not None
                else None
            )
            if firearm_profile is not None and runtime.firearm_loaded_ammo is None:
                runtime.firearm_loaded_ammo = firearm_profile.starting_loaded_ammo
            if firearm_profile is not None and runtime.firearm_reserve_ammo is None:
                runtime.firearm_reserve_ammo = firearm_profile.starting_reserve_ammo
            runtime.stance = session.progress_state.npc_attitudes.get(npc.npc_id, runtime.stance)
            # A placed NPC stays at that location when the party leaves. Missing
            # placements remain unavailable rather than following Keeper focus.
            if runtime.active_scene_id not in scene_ids:
                runtime.present_in_scene = False
                runtime.active_scene_id = None
            if not runtime.known_to_investigators:
                runtime.visibility_scope = CanonicalVisibilityScope.KP_ONLY
                runtime.visible_to = []
            elif runtime.visibility_scope != CanonicalVisibilityScope.SHARED_SUBSET:
                runtime.visibility_scope = CanonicalVisibilityScope.PUBLIC
                runtime.visible_to = []
            canonical_state.npc_runtime[npc.npc_id] = runtime

        canonical_state.objective_runtime = build_objective_runtime_map(
            scenario=session.scenario,
            progress_state=session.progress_state,
            current_scene_id=canonical_state.active_scene_id,
            current_time=current_time,
            existing_runtime=canonical_state.objective_runtime,
        )

        canonical_state.threat_clock_state = build_threat_clock_state(session.progress_state)
        canonical_state.available_scene_gate_refs = available_scene_gate_refs

    def _infer_scene_gate_source(
        self,
        *,
        session: SessionState,
        target_scene_id: str,
    ) -> tuple[CanonicalSceneGateSource, list[str]]:
        scene = next((item for item in session.scenario.scenes if item.scene_id == target_scene_id), None)
        if scene is not None:
            entry_source = scene_entry_source(scene, session.scenario)
            if entry_source[0] != CanonicalSceneGateSource.UNKNOWN:
                return entry_source
        matching_beats: list[str] = []
        matching_completed_beats: list[str] = []
        for beat in session.scenario.beats:
            bound_scene_ids = collect_scene_ids_for_beat(scenario=session.scenario, beat=beat)
            if target_scene_id not in bound_scene_ids:
                continue
            if beat.beat_id == session.progress_state.current_beat or beat.beat_id in session.progress_state.unlocked_beats:
                matching_beats.append(beat.beat_id)
            if beat.beat_id in session.progress_state.completed_beats:
                matching_completed_beats.append(beat.beat_id)
        if matching_beats:
            return CanonicalSceneGateSource.BEAT_UNLOCK, matching_beats
        if matching_completed_beats:
            return CanonicalSceneGateSource.BEAT_COMPLETION, matching_completed_beats
        scene = next((item for item in session.scenario.scenes if item.scene_id == target_scene_id), None)
        if scene is not None and scene.revealed:
            return CanonicalSceneGateSource.SCENARIO_START, ["scenario:start_revealed"]
        return CanonicalSceneGateSource.UNKNOWN, []
