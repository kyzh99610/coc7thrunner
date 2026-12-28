"""One Keeper decision, with separate local audiences fixed by who actually declared."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from coc_runner.domain.action_audience import expands_source_action_audience
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    AuthoritativeAction, KeeperLiveControlRequest, KeeperNarrationRequest, ParticipantKind,
    SessionState, VisibilityScope,
)
from coc_runner.domain.scenario_beat_outcome import (
    is_authenticated_player_declaration, keeper_confirmed_beat_ids, scene_human_declaration_seats,
)


class LocalResult(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scene_id: str = Field(min_length=1)
    source_ids: tuple[str, ...] = Field(min_length=1, max_length=4)
    text: str = Field(min_length=1, max_length=2000)
    beat_id: str | None = Field(default=None, min_length=1, max_length=120)
    share_confirmed: StrictBool = False


class SimultaneousNarration(KeeperLiveControlRequest):
    model_config = ConfigDict(extra="forbid")

    expected_state_version: int = Field(ge=1, strict=True)
    results: tuple[LocalResult, ...] = Field(min_length=2, max_length=4)


@dataclass(frozen=True)
class NarrationGroup:
    scene_id: str
    title: str
    members: dict[str, str]
    sources: dict[str, AuthoritativeAction]
    outcomes: dict[str, str]
    needs_sharing: bool

    @property
    def ready(self) -> bool:
        return self.members.keys() == self.sources.keys()

    @property
    def source_ids(self) -> tuple[str, ...]:
        return tuple(self.sources[actor].action_id for actor in self.members if actor in self.sources)


def narration_groups(session: SessionState, pending: Sequence[AuthoritativeAction]) -> list[NarrationGroup]:
    from coc_runner.domain.personal_decision import ANSWER_TO

    scenes = {}
    for person in session.participants:
        if person.kind == ParticipantKind.HUMAN:
            scene = investigator_scene(session, person.actor_id)
            scenes[scene.scene_id] = scene.title
    if len(scenes) < 2:
        return []
    confirmed = keeper_confirmed_beat_ids(session)
    groups = []
    for scene_id, title in scenes.items():
        seats = scene_human_declaration_seats(session, scene_id)
        if not seats:
            continue
        members = {p.actor_id: p.display_name for p in session.participants if p.actor_id in seats}
        sources = {
            action.actor_id: action for action in pending
            if action.actor_id in seats and ANSWER_TO not in action.structured_action
            and is_authenticated_player_declaration(session, action)
        }
        outcomes = {
            beat.beat_id: beat.title for beat in session.scenario.beats
            if beat.keeper_outcome and beat.keeper_outcome.scene_id == scene_id
            and beat.keeper_outcome.requires_scene_player_declarations
            and beat.beat_id not in confirmed and not beat.consequences
        }
        needs_sharing = expands_source_action_audience(
            list(sources.values()), result_scope=VisibilityScope.SHARED_SUBSET,
            result_visible_to=seats, investigator_ids=[p.actor_id for p in session.participants],
        )
        groups.append(NarrationGroup(scene_id, title, members, sources, outcomes, needs_sharing))
    return groups


def plan_simultaneous_narration(
    session: SessionState, pending: Sequence[AuthoritativeAction], request: SimultaneousNarration,
) -> list[KeeperNarrationRequest]:
    groups = narration_groups(session, pending)
    if len(groups) < 2 or len(groups) != len(request.results):
        raise ValueError("同时揭晓需要至少两处现场，请核对所有在场小组。")
    selected = [source for result in request.results for source in result.source_ids]
    if len(selected) != len(set(selected)) or sorted(selected) != sorted(a.action_id for a in pending):
        raise ValueError("请逐人核对本轮声明，不能遗漏、重复或替人作决定。")

    rows = []
    for group, result in zip(groups, request.results, strict=True):
        if not group.ready or result.scene_id != group.scene_id or result.source_ids != group.source_ids:
            raise ValueError("地点或声明与在场人员不一致，请重新核对分队。")
        if result.beat_id is not None and result.beat_id not in group.outcomes:
            raise ValueError("只能确认本地点尚未完成、没有附加效果的现场小组结果。")
        if group.needs_sharing and not result.share_confirmed:
            raise ValueError(f"请确认可以把「{group.title}」的结果分享给该组其他成员。")
        actors = list(group.members)
        solo = len(actors) == 1
        rows.append(KeeperNarrationRequest(
            operator_id=request.operator_id, expected_state_version=request.expected_state_version,
            language_preference=request.language_preference, narration_text=result.text,
            visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE if solo else VisibilityScope.SHARED_SUBSET,
            recipient_actor_id=actors[0] if solo else None, recipient_actor_ids=[] if solo else actors,
            source_player_action_ids=list(result.source_ids), audience_expansion_confirmed=result.share_confirmed,
            confirmed_beat_id=result.beat_id, beat_outcome_confirmed=result.beat_id is not None,
            narration_confirmed=True,
        ))
    return rows
