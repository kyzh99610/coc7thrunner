from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, TypedDict

from pydantic import ConfigDict, Field, StrictStr, field_validator

from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_movement_blocker, investigator_scene
from coc_runner.domain.models import (
    AuthoritativeAction, KeeperLiveControlRequest, ScenarioScene, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration
from coc_runner.domain.scene_knowledge import has_manual_entry_permission, is_scene_known_to_investigator


TRAVEL_REQUEST_KEY = "travel_request"
GroupArrivalMode = Literal["together", "regroup"]


class KeeperTravelConfirmationRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    source_player_action_id: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=200)
    confirmed: bool = Field(strict=True)


class KeeperGroupTravelConfirmationRequest(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_state_version: int = Field(ge=1, strict=True)
    source_player_action_ids: list[StrictStr] = Field(min_length=2, max_length=4)
    arrival_mode: GroupArrivalMode = "together"
    reason: str = Field(min_length=1, max_length=200)
    confirmed: bool = Field(strict=True)

    @field_validator("source_player_action_ids")
    @classmethod
    def unique_sources(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(
            not 1 <= len(source) <= 120 or source.strip() != source for source in value
        ):
            raise ValueError("同行请求必须来自不同声明。")
        return value


class TravelRequestReference(TypedDict):
    destination_scene_id: str
    destination_title: str


def known_travel_destination(session: SessionState, actor_id: str, scene_id: str) -> ScenarioScene | None:
    # A privately framed location still needs the manual Keeper movement workflow.
    target = next((scene for scene in session.scenario.scenes if scene.scene_id == scene_id), None)
    if (target is None or target.visibility_scope != VisibilityScope.PUBLIC
            or not is_scene_known_to_investigator(target, actor_id)
            or investigator_scene(session, actor_id).scene_id == scene_id):
        return None
    return target


def travel_request_reference(session: SessionState, actor_id: str, scene_id: str) -> TravelRequestReference:
    target = known_travel_destination(session, actor_id, scene_id)
    if target is None:
        raise ValueError("只能选择自己已知、且与当前不同的普通地点；行动尚未提交。")
    return {"destination_scene_id": target.scene_id, "destination_title": target.title}


def recorded_travel_request(structured_action: Mapping[str, object]) -> TravelRequestReference | None:
    data = structured_action.get(TRAVEL_REQUEST_KEY)
    if not isinstance(data, dict):
        return None
    scene_id = data.get("destination_scene_id")
    title = data.get("destination_title")
    if not isinstance(scene_id, str) or not scene_id or not isinstance(title, str) or not title:
        return None
    return {"destination_scene_id": scene_id, "destination_title": title}


def can_use_direct_travel_confirmation(session: SessionState, actor_id: str, scene_id: str) -> bool:
    if session.status != SessionStatus.ACTIVE or active_action_block_reason(session, actor_id):
        return False
    target = known_travel_destination(session, actor_id, scene_id)
    if target is None or investigator_movement_blocker(session, actor_ids=(actor_id,), target_scene_id=scene_id):
        return False
    gate = session.canonical_state.scene_gate_runtime.get(scene_id) if session.canonical_state else None
    available = (gate.status in {CanonicalSceneGateStatus.AVAILABLE, CanonicalSceneGateStatus.COMPLETED}
                 if gate is not None else target.revealed)
    return available or has_manual_entry_permission(session, target, actor_id)


def group_travel_destination(
    session: SessionState, sources: tuple[AuthoritativeAction, ...], *, arrival_mode: GroupArrivalMode = "together",
) -> str | None:
    if not 2 <= len(sources) <= 4 or len({source.actor_id for source in sources}) != len(sources):
        return None
    origins: set[str] = set()
    destinations: set[str] = set()
    for source in sources:
        reference = recorded_travel_request(source.structured_action)
        if reference is None or not is_authenticated_player_declaration(session, source):
            return None
        destination = reference["destination_scene_id"]
        if not can_use_direct_travel_confirmation(session, source.actor_id, destination):
            return None
        origins.add(investigator_scene(session, source.actor_id).scene_id)
        destinations.add(destination)
    origins_match = (len(origins) == 1 if arrival_mode == "together"
                     else arrival_mode == "regroup" and len(origins) >= 2)
    if len(destinations) != 1 or not origins_match:
        return None
    return next(iter(destinations))
