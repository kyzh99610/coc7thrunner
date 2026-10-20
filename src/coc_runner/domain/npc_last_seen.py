from __future__ import annotations

from coc_runner.domain.canonical_state import NpcLastSeenState
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import ParticipantAttendanceStatus, SessionState, ViewerRole
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator
from coc_runner.domain.secrets import project_current_scene_for_viewer


def observe_known_npcs(
    session: SessionState, *, npc_ids: frozenset[str] | None = None,
    actor_ids: frozenset[str] | None = None,
) -> dict[str, dict[str, NpcLastSeenState]]:
    """Capture only co-located witnesses; callers persist this with the state change."""
    state = session.canonical_state
    if state is None:
        return {}
    observations = {actor: dict(items) for actor, items in state.npc_last_seen_by_actor.items()}
    registered_npc_ids = {npc.npc_id for npc in session.scenario.npcs}
    if npc_ids is not None:
        registered_npc_ids.intersection_update(npc_ids)
    scene_ids = {scene.scene_id for scene in session.scenario.scenes}
    for participant in session.participants:
        actor = participant.actor_id
        if actor_ids is not None and actor not in actor_ids:
            continue
        attendance = session.participant_attendance.get(actor)
        if attendance is not None and attendance.status != ParticipantAttendanceStatus.PRESENT:
            continue
        location = investigator_scene(session, actor)
        if location.scene_id not in scene_ids:
            continue
        for npc_id, runtime in state.npc_runtime.items():
            if (npc_id not in registered_npc_ids or not runtime.present_in_scene
                    or runtime.active_scene_id != location.scene_id
                    or not is_npc_known_to_investigator(runtime, actor)):
                continue
            visible_location = project_current_scene_for_viewer(
                session, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
            )
            observations.setdefault(actor, {})[npc_id] = NpcLastSeenState(
                scene_title=visible_location.title,
                observed_at=session.updated_at,
            )
    return observations
