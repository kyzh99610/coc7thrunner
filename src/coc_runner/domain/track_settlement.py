from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import AuthoritativeAction, ParticipantKind, SessionState, VisibilityScope
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration
from coc_runner.domain.scenario_investigator_tracks import NarrationTrackSettlement, TrackScope


@dataclass(frozen=True, slots=True)
class TrackUpdate:
    key: int
    title: str
    maximum: int
    before: int
    after: int
    actor_id: str | None
    scope: TrackScope


def plan_track_update(
    session: SessionState, *, actor_id: str | None, scope: TrackScope, key: int,
    value: int, expected: int | None = None,
) -> TrackUpdate:
    source = session.scenario.authoring_source
    if not source:
        raise ValueError("本局没有要记的数。")
    if actor_id is None:
        spec = next((item for item in source.shared_tracks if item.key == key), None)
        if spec is None or scope != ("public" if spec.public else "keeper"):
            raise ValueError("请看一眼全桌计数和公开给谁。")
        before = session.shared_track_values.get(key, spec.initial)
    else:
        if scope != "personal" or not any(
            person.actor_id == actor_id and person.kind == ParticipantKind.HUMAN for person in session.participants
        ):
            raise ValueError("请选择本局中的一名真人调查员。")
        spec = next((item for item in source.investigator_tracks if item.key == key), None)
        if spec is None:
            raise ValueError("剧本里没有这个计数。")
        before = session.investigator_track_values.get(actor_id, {}).get(key, spec.initial)
    if expected is not None and before != expected:
        raise ConflictError("计数刚刚变了，请刷新后再改。")
    if not 0 <= value <= spec.maximum:
        raise ValueError(f"调整后的计数要在 0 至 {spec.maximum} 之间。")
    if before == value:
        raise ValueError("数值没有变化，未记录。")
    return TrackUpdate(key, spec.title, spec.maximum, before, value, actor_id, scope)


def plan_narration_tracks(
    session: SessionState, settlement: NarrationTrackSettlement, sources: Sequence[AuthoritativeAction],
    visibility: VisibilityScope,
) -> list[TrackUpdate]:
    if not sources or not all(is_authenticated_player_declaration(session, action) for action in sources):
        raise ValueError("只能合并玩家自己提交的行动。")
    actors = {action.actor_id for action in sources}
    updates = []
    for change in settlement.changes:
        if change.actor_id is not None and change.actor_id not in actors:
            raise ValueError("只能改这次选中的调查员。")
        if change.scope == "public" and visibility != VisibilityScope.PUBLIC:
            raise ValueError("只给几个人看的叙述，不能同时公布全桌计数，请分开做。")
        updates.append(plan_track_update(
            session, actor_id=change.actor_id, scope=change.scope, key=change.track_key,
            value=change.expected_value + change.delta, expected=change.expected_value,
        ))
    return updates
