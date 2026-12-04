from __future__ import annotations

from collections.abc import Iterable

from pydantic import ConfigDict, Field

from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.models import (
    ActorType, EventType, KeeperLiveControlRequest, ScenarioScene, SessionEvent, SessionState, VisibilityScope,
)

KEEPER_SCENE_TRAVEL_PERMISSION = "keeper_scene_travel_permission"


class KeeperSceneIntroductionRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")

    expected_state_version: int = Field(ge=1)
    actor_ids: list[str] = Field(min_length=1, max_length=8)
    introduction_confirmed: bool = Field(default=False, strict=True)
    travel_permission_confirmed: bool = Field(default=False, strict=True)
    source_discovery_event_id: str | None = Field(default=None, min_length=1, max_length=120)
    source_clue_share_event_id: str | None = Field(default=None, min_length=1, max_length=120)


def is_manual_entry_scene(scene: ScenarioScene, *, authored: bool, gate_status: str | None) -> bool:
    return (authored and scene.entry_policy == "keeper" and scene.visibility_scope == VisibilityScope.PUBLIC
            and not scene.revealed and gate_status == CanonicalSceneGateStatus.LOCKED)


def manual_entry_recipients(
    timeline: Iterable[SessionEvent], *, keeper_id: str, scene_id: str,
) -> set[str]:
    return {
        actor for event in timeline
        if event.is_authoritative and event.event_type == EventType.MANUAL_ACTION
        and event.actor_type == ActorType.KEEPER and event.actor_id == keeper_id
        and event.visibility_scope == VisibilityScope.SHARED_SUBSET
        and event.structured_payload.get("type") == KEEPER_SCENE_TRAVEL_PERMISSION
        and event.structured_payload.get("scene_id") == scene_id
        for actor in event.visible_to
    }


def has_manual_entry_permission(session: SessionState, scene: ScenarioScene, actor_id: str) -> bool:
    gate = session.canonical_state.scene_gate_runtime.get(scene.scene_id) if session.canonical_state else None
    return (
        is_manual_entry_scene(scene, authored=session.scenario.authoring_source is not None,
                              gate_status=gate.status if gate else None)
        and is_scene_known_to_investigator(scene, actor_id)
        and actor_id in manual_entry_recipients(session.timeline, keeper_id=session.keeper_id, scene_id=scene.scene_id)
    )


def is_scene_known_to_investigator(scene: ScenarioScene, actor_id: str | None) -> bool:
    if actor_id is None or scene.visibility_scope in {
        VisibilityScope.KP_ONLY, VisibilityScope.SYSTEM_INTERNAL,
    }:
        return False
    if scene.visibility_scope != VisibilityScope.PUBLIC and actor_id not in scene.visible_to:
        return False
    # None preserves existing public saves; an explicit empty list is Keeper-only knowledge.
    return (scene.revealed if scene.known_to_actor_ids is None
            else actor_id in scene.known_to_actor_ids)


def extended_scene_knowledge(scene: ScenarioScene, actor_ids: tuple[str, ...] | None) -> list[str] | None:
    if actor_ids is None or (scene.revealed and scene.known_to_actor_ids is None):
        return None
    return list(dict.fromkeys([*(scene.known_to_actor_ids or []), *actor_ids]))


def scene_disclosure_recipients(
    session: SessionState, *, visibility_scope: VisibilityScope, visible_to: list[str],
) -> tuple[str, ...] | None:
    if visibility_scope == VisibilityScope.PUBLIC:
        return None
    if visibility_scope in {VisibilityScope.KP_ONLY, VisibilityScope.SYSTEM_INTERNAL}:
        return ()
    participants = {person.actor_id for person in session.participants}
    return tuple(dict.fromkeys(actor for actor in visible_to if actor in participants))


def remember_scene_arrival(session: SessionState, actor_ids: list[str], scene_id: str) -> None:
    scene = next((item for item in session.scenario.scenes if item.scene_id == scene_id), None)
    if scene is not None and scene.visibility_scope == VisibilityScope.PUBLIC:
        # Custom framing of a Keeper-only room never grants its original registry description.
        disclosed = tuple(actor for actor in actor_ids
                          if (placement := session.investigator_scenes.get(actor, session.current_scene)).title == scene.title
                          and placement.summary == scene.summary)
        scene.known_to_actor_ids = extended_scene_knowledge(scene, disclosed)


def known_scene_introductions(session: SessionState, actor_id: str) -> dict[str, ScenarioScene]:
    """Only registry descriptions already known to the investigator can be offered."""
    return {scene.scene_id: scene for scene in session.scenario.scenes
            if scene.visibility_scope == VisibilityScope.PUBLIC and is_scene_known_to_investigator(scene, actor_id)}


def requested_scene_introduction_ids(payload: dict[str, object]) -> list[str] | None:
    key = "requested_scene_introduction_ids"
    if key not in payload:
        return None  # Older requests left a separately reviewed introduction to the Keeper.
    ids = payload[key]
    if not isinstance(ids, list) or any(not isinstance(value, str) for value in ids):
        return []
    return ids


def plan_shared_scene_introductions(
    session: SessionState, *, source_actor_id: str, target_actor_ids: list[str], scene_ids: list[str],
) -> dict[str, tuple[str, ...]]:
    """An explicit handoff shares reviewed descriptions, not entry rights or hidden truth."""
    if len(scene_ids) > 12 or len(scene_ids) != len(set(scene_ids)):
        raise ValueError("clue_share_scene_introduction_invalid")
    participants = {person.actor_id for person in session.participants}
    if scene_ids and (source_actor_id not in participants or not target_actor_ids
                      or not set(target_actor_ids) <= participants
                      or len(target_actor_ids) != len(set(target_actor_ids))):
        raise ValueError("clue_share_scene_introduction_invalid")
    scenes = known_scene_introductions(session, source_actor_id)
    plan: dict[str, tuple[str, ...]] = {}
    for scene_id in scene_ids:
        scene = scenes.get(scene_id)
        if scene is None:
            raise ValueError("clue_share_scene_introduction_not_known")
        recipients = tuple(actor for actor in target_actor_ids if not is_scene_known_to_investigator(scene, actor))
        if not recipients:
            raise ValueError("clue_share_scene_introduction_already_known")
        plan[scene_id] = recipients
    return plan
