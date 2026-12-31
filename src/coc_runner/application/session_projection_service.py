from __future__ import annotations

from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator

from coc_runner.domain.canonical_state import (
    CanonicalBeatStatus,
    CanonicalBeatOwnedFallbackProjection,
    CanonicalBeatProjection,
    CanonicalClueProjection,
    CanonicalNpcProjection,
    CanonicalObjectiveStatus,
    CanonicalObjectiveProjection,
    CanonicalSceneGateProjection,
    CanonicalSceneGateSource,
    CanonicalSceneGateOwnedResidualProjection,
    CanonicalSceneProjection,
    CanonicalUnresolvedResidualProjection,
    CanonicalWorldProjection,
    ThreatClockState,
)
from coc_runner.domain.models import InvestigatorView, SessionState, ViewerRole, VisibilityScope
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator
from coc_runner.domain.scenario_beat_outcome import requires_keeper_outcome
from coc_runner.domain.secrets import (
    filter_session_for_viewer,
    is_visible_to_viewer,
    project_current_scene_for_viewer,
)


class SessionProjectionService:
    def build_view(
        self,
        *,
        session: SessionState,
        viewer_id: str | None,
        viewer_role: ViewerRole,
    ) -> InvestigatorView:
        base_view = filter_session_for_viewer(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        canonical_projection = self.build_canonical_projection(
            session=session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        return base_view.model_copy(update={"canonical_projection": canonical_projection})

    def build_canonical_projection(
        self,
        *,
        session: SessionState,
        viewer_id: str | None,
        viewer_role: ViewerRole,
    ) -> CanonicalWorldProjection | None:
        canonical_state = session.canonical_state
        if canonical_state is None:
            return None
        if viewer_role != ViewerRole.KEEPER and viewer_id in session.investigator_scenes:
            # Viewer-local focus is not a mutation of the Keeper's canonical focus.
            own_scene_id = session.investigator_scenes[viewer_id].scene_id
            canonical_state = canonical_state.model_copy(
                update={"active_scene_id": own_scene_id, "current_location_ref": own_scene_id}
            )
        scene_by_id = {scene.scene_id: scene for scene in session.scenario.scenes}
        beat_by_id = {beat.beat_id: beat for beat in session.scenario.beats}
        clue_by_id = {clue.clue_id: clue for clue in session.scenario.clues}
        npc_by_id = {npc.npc_id: npc for npc in session.scenario.npcs}
        projected_current_scene = project_current_scene_for_viewer(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        visible_scene_ids = {
            scene.scene_id
            for scene in session.scenario.scenes
            if viewer_role == ViewerRole.KEEPER
            or is_scene_known_to_investigator(scene, viewer_id)
        }
        hidden_scene_ids = set(scene_by_id) - visible_scene_ids

        def project_scene_ref(scene_ref: str | None) -> str | None:
            if scene_ref is None or viewer_role == ViewerRole.KEEPER:
                return scene_ref
            if scene_ref in visible_scene_ids:
                return scene_ref
            if scene_ref == canonical_state.active_scene_id:
                return projected_current_scene.scene_id
            return None

        def reference_is_public_safe(reference: str) -> bool:
            return not any(scene_id in reference for scene_id in hidden_scene_ids)

        scene_projections: list[CanonicalSceneProjection] = []
        for scene_id, runtime in canonical_state.scene_runtime.items():
            scene = scene_by_id.get(scene_id)
            if viewer_role != ViewerRole.KEEPER:
                if scene is None or not is_scene_known_to_investigator(scene, viewer_id):
                    continue
            scene_projections.append(
                CanonicalSceneProjection(
                    scene_id=scene_id,
                    title=scene.title if scene is not None else scene_id,
                    phase=scene.phase if scene is not None else None,
                    status=runtime.status,
                    entry_count=runtime.entry_count,
                    is_active=scene_id == canonical_state.active_scene_id,
                    available_transitions=(
                        list(runtime.available_transitions)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            scene_id
                            for scene_id in runtime.available_transitions
                            if scene_id in visible_scene_ids
                        ]
                    ),
                    # Runtime flags include rule predicates, even alternatives that never fired.
                    # They are not evidence witnessed by everyone who knows this location.
                    flags=list(runtime.flags) if viewer_role == ViewerRole.KEEPER else [],
                )
            )
        if (
            viewer_role != ViewerRole.KEEPER
            and canonical_state.active_scene_id in hidden_scene_ids
            and (
                active_runtime := canonical_state.scene_runtime.get(
                    canonical_state.active_scene_id
                )
            )
            is not None
        ):
            scene_projections.append(
                CanonicalSceneProjection(
                    scene_id=projected_current_scene.scene_id,
                    title=projected_current_scene.title,
                    phase=projected_current_scene.phase,
                    status=active_runtime.status,
                    entry_count=active_runtime.entry_count,
                    is_active=True,
                    available_transitions=[
                        scene_id
                        for scene_id in active_runtime.available_transitions
                        if scene_id in visible_scene_ids
                    ],
                    flags=[],
                )
            )

        beat_projections: list[CanonicalBeatProjection] = []
        for beat in session.scenario.beats:
            runtime = canonical_state.beat_runtime.get(beat.beat_id)
            if runtime is None:
                continue
            if viewer_role != ViewerRole.KEEPER and requires_keeper_outcome(session, beat):
                # Outcome attestations may be Keeper-only or scoped to a group.
                # The public narration, not internal beat status, conveys them.
                continue
            if viewer_role != ViewerRole.KEEPER and runtime.status not in {
                CanonicalBeatStatus.CURRENT,
                CanonicalBeatStatus.COMPLETED,
            }:
                continue
            bound_scene_ids = list(runtime.bound_scene_ids)
            if viewer_role != ViewerRole.KEEPER:
                bound_scene_ids = [
                    scene_id
                    for scene_id in bound_scene_ids
                    if (scene := scene_by_id.get(scene_id)) is not None
                    and is_scene_known_to_investigator(scene, viewer_id)
                ]
                if not bound_scene_ids:
                    continue
            beat_projections.append(
                CanonicalBeatProjection(
                    beat_id=beat.beat_id,
                    title=beat.title,
                    status=runtime.status,
                    bound_scene_ids=bound_scene_ids,
                    entry_count=runtime.entry_count,
                    flags=list(runtime.flags) if viewer_role == ViewerRole.KEEPER else [],
                )
                )

        visible_beat_ids = {beat.beat_id for beat in beat_projections}
        beat_owned_fallback_projections: list[CanonicalBeatOwnedFallbackProjection] = []
        if viewer_role == ViewerRole.KEEPER:
            for source_beat_id, runtime in canonical_state.beat_owned_fallback_runtime.items():
                source_beat = beat_by_id.get(source_beat_id)
                beat_owned_fallback_projections.append(
                    CanonicalBeatOwnedFallbackProjection(
                        source_beat_id=source_beat_id,
                        source_beat_title=source_beat.title if source_beat is not None else source_beat_id,
                        follow_up_beat_refs=list(runtime.follow_up_beat_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        ownership_mode=runtime.ownership_mode,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        scene_gate_owned_residual_projections: list[
            CanonicalSceneGateOwnedResidualProjection
        ] = []
        if viewer_role == ViewerRole.KEEPER:
            for target_scene_id, runtime in canonical_state.scene_gate_owned_residual_runtime.items():
                target_scene = scene_by_id.get(target_scene_id)
                scene_gate_owned_residual_projections.append(
                    CanonicalSceneGateOwnedResidualProjection(
                        target_scene_id=target_scene_id,
                        target_scene_title=(
                            target_scene.title if target_scene is not None else target_scene_id
                        ),
                        gate_id=runtime.gate_id,
                        residual_beat_refs=list(runtime.residual_beat_refs),
                        residual_gate_refs=list(runtime.residual_gate_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        ownership_mode=runtime.ownership_mode,
                        residual_source=runtime.residual_source,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        unresolved_residual_projections: list[CanonicalUnresolvedResidualProjection] = []
        if viewer_role == ViewerRole.KEEPER:
            for unresolved_id, runtime in canonical_state.unresolved_residual_runtime.items():
                unresolved_residual_projections.append(
                    CanonicalUnresolvedResidualProjection(
                        unresolved_id=unresolved_id,
                        source_beat_ids=list(runtime.source_beat_ids),
                        residual_scene_refs=list(runtime.residual_scene_refs),
                        residual_beat_refs=list(runtime.residual_beat_refs),
                        residual_gate_refs=list(runtime.residual_gate_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        unresolved_scope=runtime.unresolved_scope,
                        unresolved_mode=runtime.unresolved_mode,
                        unresolved_source_kind=runtime.unresolved_source_kind,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        gate_projections: list[CanonicalSceneGateProjection] = []
        for target_scene_id, runtime in canonical_state.scene_gate_runtime.items():
            target_scene = scene_by_id.get(target_scene_id)
            if target_scene is None:
                continue
            if viewer_role != ViewerRole.KEEPER:
                if not is_scene_known_to_investigator(target_scene, viewer_id):
                    continue
            gate_projections.append(
                CanonicalSceneGateProjection(
                    gate_id=(
                        runtime.gate_id
                        if viewer_role == ViewerRole.KEEPER
                        or reference_is_public_safe(runtime.gate_id)
                        else f"gate.public-current-to.{target_scene_id}"
                    ),
                    target_scene_id=target_scene_id,
                    target_scene_title=target_scene.title,
                    source_scene_id=project_scene_ref(runtime.source_scene_id),
                    status=runtime.status,
                    source_kind=(CanonicalSceneGateSource.UNKNOWN
                                 if viewer_role != ViewerRole.KEEPER and runtime.source_kind == CanonicalSceneGateSource.CLUE_DISCOVERY
                                 else runtime.source_kind),
                    source_refs=(
                        list(runtime.source_refs)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            reference
                            for reference in runtime.source_refs
                            if runtime.source_kind != CanonicalSceneGateSource.CLUE_DISCOVERY and reference_is_public_safe(reference)
                        ]
                    ),
                    available_from_scene_ids=[
                        projected
                        for scene_id in runtime.available_from_scene_ids
                        if (projected := project_scene_ref(scene_id)) is not None
                    ],
                )
            )

        objective_projections: list[CanonicalObjectiveProjection] = []
        visible_gate_refs = {gate.target_scene_id for gate in gate_projections}
        for objective_id, runtime in canonical_state.objective_runtime.items():
            if viewer_role != ViewerRole.KEEPER:
                if runtime.status != CanonicalObjectiveStatus.ACTIVE:
                    continue
                if not is_visible_to_viewer(
                    visibility_scope=VisibilityScope(runtime.visibility_scope.value),
                    visible_to=runtime.visible_to,
                    viewer_id=viewer_id,
                    viewer_role=viewer_role,
                ):
                    continue
                visible_bound_scene_ids = [
                    scene_id
                    for scene_id in runtime.bound_scene_ids
                    if (scene := scene_by_id.get(scene_id)) is not None
                    and is_scene_known_to_investigator(scene, viewer_id)
                ]
                if runtime.bound_scene_ids and not visible_bound_scene_ids:
                    continue
            target_scene = scene_by_id.get(runtime.scene_id or "")
            objective_projections.append(
                CanonicalObjectiveProjection(
                    objective_id=objective_id,
                    text=runtime.text,
                    scene_id=runtime.scene_id,
                    scene_title=target_scene.title if target_scene is not None else None,
                    beat_id=runtime.beat_id,
                    status=runtime.status,
                    activation_source=runtime.activation_source,
                    completion_source=runtime.completion_source,
                    consequence_source=(
                        runtime.consequence_source
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    attribution_mode=(
                        runtime.attribution_mode
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    triggered_gate_refs=(
                        list(runtime.triggered_gate_refs)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            gate_ref
                            for gate_ref in runtime.triggered_gate_refs
                            if gate_ref in visible_gate_refs
                        ]
                    ),
                    triggered_beat_refs=list(runtime.triggered_beat_refs)
                    if viewer_role == ViewerRole.KEEPER
                    else [
                        beat_ref
                        for beat_ref in runtime.triggered_beat_refs
                        if beat_ref in visible_beat_ids
                    ],
                    normalized_source_refs=(
                        [item.model_copy(deep=True) for item in runtime.normalized_source_refs]
                        if viewer_role == ViewerRole.KEEPER
                        else []
                    ),
                    linked_next_beat_refs=list(runtime.linked_next_beat_refs)
                    if viewer_role == ViewerRole.KEEPER
                    else [
                        beat_ref
                        for beat_ref in runtime.linked_next_beat_refs
                        if beat_ref in visible_beat_ids
                    ],
                    next_beat_attribution_mode=(
                        runtime.next_beat_attribution_mode
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    applied_by_action_id=(
                        runtime.applied_by_action_id
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    applied_at_version=(
                        runtime.applied_at_version
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                )
            )

        clue_projections: list[CanonicalClueProjection] = []
        for clue_id, runtime in canonical_state.clue_runtime.items():
            clue = clue_by_id.get(clue_id)
            if clue is None:
                continue
            if not is_visible_to_viewer(
                visibility_scope=VisibilityScope(runtime.visibility_scope.value),
                visible_to=runtime.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            ):
                continue
            owner_actor_ids = list(runtime.owner_actor_ids)
            visible_to = list(runtime.visible_to)
            if viewer_role != ViewerRole.KEEPER:
                owner_actor_ids = [actor_id for actor_id in owner_actor_ids if actor_id == viewer_id]
                visible_to = [actor_id for actor_id in visible_to if actor_id == viewer_id]
            clue_projections.append(
                CanonicalClueProjection(
                    clue_id=clue_id,
                    title=clue.title,
                    status=clue.status.value,
                    discovered=runtime.discovered,
                    revealed=runtime.revealed,
                    reveal_source=runtime.reveal_source,
                    fail_forward_revealed=runtime.fail_forward_revealed,
                    owner_actor_ids=owner_actor_ids,
                    visible_to=visible_to,
                )
            )

        npc_projections: list[CanonicalNpcProjection] = []
        personal = session.personal_npc_attitudes() if viewer_role == ViewerRole.INVESTIGATOR else {}
        for npc_id, runtime in canonical_state.npc_runtime.items():
            npc = npc_by_id.get(npc_id)
            if npc is None:
                continue
            if viewer_role != ViewerRole.KEEPER and not is_npc_known_to_investigator(runtime, viewer_id):
                continue
            remote_npc = viewer_role != ViewerRole.KEEPER and (
                not runtime.present_in_scene
                or runtime.active_scene_id != canonical_state.active_scene_id
            )
            last_seen = canonical_state.npc_last_seen_by_actor.get(viewer_id or "", {}).get(npc_id)
            npc_projections.append(
                CanonicalNpcProjection(
                    npc_id=npc_id,
                    name=npc.name,
                    role=npc.role,
                    known_to_investigators=runtime.known_to_investigators,
                    present_in_scene=runtime.present_in_scene and not remote_npc,
                    active_scene_id=None if remote_npc else project_scene_ref(runtime.active_scene_id),
                    last_seen_scene_title=last_seen.scene_title if last_seen is not None else None,
                    last_seen_at=last_seen.observed_at if last_seen is not None else None,
                    stance="不知道现在在哪" if remote_npc else runtime.stance,
                    personal_stance=None if remote_npc else personal.get(npc_id, {}).get(viewer_id or ""),
                    state_tags=(
                        list(runtime.state_tags)
                        if viewer_role == ViewerRole.KEEPER
                        else []
                    ),
                    combat_capable=runtime.combat_capable and not remote_npc,
                    max_hit_points=(
                        runtime.max_hit_points
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    current_hit_points=(
                        runtime.current_hit_points
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    combat_status=None if remote_npc else runtime.combat_status,
                    fighting_maneuver_effects=list(
                        runtime.fighting_maneuver_effects
                    ) if not remote_npc else [],
                )
            )

        active_scene = scene_by_id.get(canonical_state.active_scene_id or "")
        visible_beat_id_list = [beat.beat_id for beat in beat_projections]
        active_scene_is_visible = (
            viewer_role == ViewerRole.KEEPER
            or active_scene is None
            or active_scene.scene_id in visible_scene_ids
        )
        active_scene_title = (
            active_scene.title
            if active_scene is not None and active_scene_is_visible
            else projected_current_scene.title
        )
        projected_world_time_state = canonical_state.world_time_state.model_copy(deep=True)
        if not active_scene_is_visible:
            projected_world_time_state.current_phase = projected_current_scene.phase
        return CanonicalWorldProjection(
            active_scene_id=project_scene_ref(canonical_state.active_scene_id),
            active_scene_title=active_scene_title,
            active_beat_id=(
                canonical_state.active_beat_id
                if viewer_role == ViewerRole.KEEPER or canonical_state.active_beat_id in visible_beat_id_list
                else None
            ),
            completed_beat_ids=(
                list(canonical_state.completed_beat_ids)
                if viewer_role == ViewerRole.KEEPER
                else [beat_id for beat_id in canonical_state.completed_beat_ids if beat_id in visible_beat_id_list]
            ),
            current_location_ref=project_scene_ref(canonical_state.current_location_ref),
            world_time_state=projected_world_time_state,
            # These totals summarize hidden Keeper prompts and beats, not audible or visible clocks.
            threat_clock_state=(canonical_state.threat_clock_state.model_copy(deep=True)
                                if viewer_role == ViewerRole.KEEPER else ThreatClockState()),
            available_scene_gate_refs=(
                list(canonical_state.available_scene_gate_refs)
                if viewer_role == ViewerRole.KEEPER
                else [
                    gate_ref
                    for gate_ref in canonical_state.available_scene_gate_refs
                    if gate_ref in visible_gate_refs
                ]
            ),
            scenes=scene_projections,
            beats=beat_projections,
            beat_owned_fallbacks=beat_owned_fallback_projections,
            scene_gate_owned_residuals=scene_gate_owned_residual_projections,
            unresolved_residuals=unresolved_residual_projections,
            scene_gates=gate_projections,
            objectives=objective_projections,
            clues=clue_projections,
            npcs=npc_projections,
        )
