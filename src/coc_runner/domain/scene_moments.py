"""Time changes what a Keeper can offer, never what an absent player knows."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.scenario_authoring_limits import MAX_MOMENT_TEXT, MAX_SCENE_MOMENTS, ROW_LIMITS
from coc_runner.domain.world_time import RecordedWorldTime, sighting_stamp

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState
    from coc_runner.domain.scenario_authoring import SceneMoment


MAX_SIGHTINGS = ROW_LIMITS["scene"] * MAX_SCENE_MOMENTS * 8


class Sighting(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    receipt: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    scene_id: str = Field(min_length=1, max_length=160)
    starts_at: int = Field(ge=0, strict=True)
    witnesses: tuple[Annotated[str, Field(min_length=1, max_length=80)], ...] = Field(min_length=1, max_length=8)
    description: str = Field(min_length=1, max_length=MAX_MOMENT_TEXT)
    clock: RecordedWorldTime

    @property
    def observed_at(self) -> str:
        return sighting_stamp(game_day=self.clock.game_day, minute_of_day=self.clock.minute_of_day,
                              calendar_date=self.clock.calendar_date, brief=True) + " · 现场见闻"

    def evidence(self) -> dict[str, str]:
        return {"fingerprint": sha256(self.model_dump_json().encode()).hexdigest()}


@dataclass(frozen=True)
class MomentOffer:
    scene_id: str
    moment: SceneMoment
    clock: RecordedWorldTime
    eligible: tuple[str, ...]
    confirmed_text: str | None


def _schedule(session: SessionState) -> dict[str, tuple[SceneMoment, ...]]:
    scenario = session.scenario
    if not (draft := scenario.authoring_source):
        return {}
    return {f"{scenario.scenario_id}.scene.{place.key}": place.moments for place in draft.scenes if place.moments}


def _current(schedule: tuple[SceneMoment, ...], minute: int) -> SceneMoment | None:
    return next((m for m in reversed(schedule) if m.starts.case_minute <= minute), None)


def moment_offers(session: SessionState) -> list[MomentOffer]:
    from coc_runner.domain.handout_recovery import at_source
    from coc_runner.domain.investigator_location import present_investigators_at_scene
    from coc_runner.domain.models import ParticipantKind
    from coc_runner.domain.npc_chronology import absolute_minute, case_chronology, dialogue_time

    if not (schedule := _schedule(session)) or not (clock := dialogue_time(session)):
        return []
    minute = absolute_minute(clock) - case_chronology(session, clock, set())[0]
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    result = []
    for scene_id, moments in schedule.items():
        if not (moment := _current(moments, minute)):
            continue
        issued = [s for s in session.sightings if s.scene_id == scene_id and s.starts_at == moment.starts.case_minute]
        seen = {actor for s in issued for actor in s.witnesses}
        eligible = tuple(actor for actor in present_investigators_at_scene(session, scene_id)
                         if actor in humans - seen and at_source(session, actor, scene_id))
        if eligible:
            result.append(MomentOffer(scene_id, moment, clock, eligible, issued[0].description if issued else None))
    return result


def prepare_sighting(
    session: SessionState, *, scene_id: str, starts_at: int, witnesses: tuple[str, ...], description: str,
) -> Sighting:
    from coc_runner.domain.errors import ConflictError

    offer = next((o for o in moment_offers(session)
                  if o.scene_id == scene_id and o.moment.starts.case_minute == starts_at), None)
    if not offer or not witnesses or len(set(witnesses)) != len(witnesses) or not set(witnesses) <= set(offer.eligible):
        raise ConflictError("请选择仍在现场、还没收到这段描写的调查员。时间或位置改变后请刷新。")
    entry = Sighting(scene_id=scene_id, starts_at=starts_at, witnesses=witnesses,
                     description=description.replace("\r\n", "\n").replace("\r", "\n"), clock=offer.clock)
    if offer.confirmed_text and entry.description != offer.confirmed_text:
        raise ConflictError("同一时段请沿用已经确认的现场描写，额外信息可另行私下说明。")
    return entry


def validate_sightings(session: SessionState) -> None:
    from coc_runner.domain.models import AuditActionType, ParticipantKind
    from coc_runner.domain.npc_chronology import absolute_minute, case_chronology, dialogue_time

    records = [r for r in session.audit_log if r.action == AuditActionType.SCENE_SIGHTING]
    if not session.sightings and not records:
        return
    ids = {s.receipt for s in session.sightings}
    if any(r.action == AuditActionType.ROLLBACK for r in session.audit_log):
        records = [r for r in records if r.subject_id in ids]
    if len(ids) != len(session.sightings) or len(records) != len(session.sightings):
        raise ValueError("现场见闻记录不完整或重复。")
    if not ids:
        return
    if not (now := dialogue_time(session)):
        raise ValueError("现场见闻缺少已确认的游戏时间。")
    origin, _ = case_chronology(session, now, set())
    previous = origin
    schedule = _schedule(session)
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    descriptions: dict[tuple[str, int], str] = {}
    seen: set[tuple[str, int, str]] = set()
    for entry, audit in zip(session.sightings, records, strict=True):
        minute = absolute_minute(entry.clock)
        current = _current(schedule.get(entry.scene_id, ()), minute - origin)
        key = (entry.scene_id, entry.starts_at)
        recipients = {(*key, actor) for actor in entry.witnesses}
        if (not previous <= minute <= absolute_minute(now) or not current or current.starts.case_minute != entry.starts_at
                or descriptions.setdefault(key, entry.description) != entry.description
                or len(recipients) != len(entry.witnesses) or not set(entry.witnesses) <= humans or seen & recipients
                or audit.subject_id != entry.receipt or audit.actor_id != session.keeper_id
                or audit.details != entry.evidence()):
            raise ValueError("现场见闻的时段、文字或接收者与审核记录不一致。")
        seen.update(recipients)
        previous = minute
