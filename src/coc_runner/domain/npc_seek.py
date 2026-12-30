"""A companion's intention to seek out one investigator, not permission to move or speak."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.npc_letter import AddressedReport, enclosure_digest
from coc_runner.domain.world_time import MINUTES_PER_DAY

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState
    from coc_runner.domain.npc_investigation import NpcInvestigation


class VisitPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    recipient: str = Field(min_length=1, max_length=80)
    interval: int = Field(ge=0, le=1440)
    alone: bool
    start: int = Field(ge=0, lt=1440)
    end: int = Field(ge=0, lt=1440)
    outcome: Literal["waiting", "declined", "interrupted"] = "waiting"
    invitation: AddressedReport | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def validate_offer(self) -> VisitPlan:
        if self.start == self.end and self.start != 0:
            raise ValueError("不限时请将起止都设为 00:00。")
        if self.invitation and (self.invitation.recipient != self.recipient or self.outcome != "waiting"
                                or self.until_window(self.invitation.clock.minute_of_day)):
            raise ValueError("当面邀谈与约定的对象或时段不符。")
        return self

    def until_window(self, minute: int) -> int:
        if self.start == self.end or (minute - self.start) % MINUTES_PER_DAY < (self.end - self.start) % MINUTES_PER_DAY:
            return 0
        return (self.start - minute) % MINUTES_PER_DAY


@dataclass(frozen=True)
class VisitCue:
    blocker: str = ""
    minutes: int = 0
    scene_id: str = ""
    travel: bool = False
    since_contact: int | None = None

    @property
    def ready(self) -> bool:
        return not self.blocker and not self.minutes and bool(self.scene_id)


def known_recipients(session: SessionState, task: NpcInvestigation) -> list[str]:
    from coc_runner.domain.models import ParticipantKind
    from coc_runner.domain.npc_recognition import forgot_listener, recognition_gaps
    from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator

    npc = session.canonical_state.npc_runtime.get(task.npc_id) if session.canonical_state else None
    gaps = recognition_gaps(session)
    return [p.actor_id for p in session.participants if npc and p.kind == ParticipantKind.HUMAN
            and is_npc_known_to_investigator(npc, p.actor_id) and not forgot_listener(gaps.get((task.npc_id, p.actor_id)))]


def _since_contact(session: SessionState, task: NpcInvestigation, actor: str) -> int | None:
    from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes

    # Count actual first-hand contact in this case, never another player's briefing,
    # a remote message, a letter or a wall-clock save timestamp.
    ids = {r.source_event_id for r in session.npc_conversations if r.npc_id == task.npc_id
           and actor in r.heard_by_actor_ids and r.report_delivery != "remote"}
    reports = {t.report_event_id for t in session.npc_investigations if t.npc_id == task.npc_id and t.report_event_id}
    ids.update(e.event_id for e in session.timeline if e.event_id in reports and actor in e.visible_to
               and e.structured_payload.get("delivery") in {"visit", "in_person", "rendezvous"})
    now = dialogue_time(session)
    if not ids or not now:
        return None
    times = event_minutes(session, now, ids)
    return absolute_minute(now) - max(times.values()) if times else None


def visit_cue(session: SessionState, task: NpcInvestigation) -> VisitCue:
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.investigator_activity import active_action_block_reason
    from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
    from coc_runner.domain.npc_investigation import available_npc_for_investigation, require_investigation_promise
    from coc_runner.domain.npc_schedule import npc_schedule_is_due
    from coc_runner.domain.npc_scene_travel import plan_npc_relocation

    plan = task.seek
    state = session.canonical_state
    if not plan or task.status != "rolled" or not state or not state.world_time_state.clock_configured:
        return VisitCue("没有待处理的找人安排")
    if plan.outcome == "declined":
        return VisitCue("对方选择先不谈；请尊重决定，另择方式或保留私档")
    if not pairing_allowed(session):
        return VisitCue("当前不能单独交谈")
    actor = plan.recipient
    if actor not in known_recipients(session, task):
        return VisitCue("先核对双方是否相识")
    if task.npc_id in session.active_npc_searches:
        return VisitCue("同伴另有查访在身")
    if any(e.npc_id == task.npc_id and npc_schedule_is_due(session, e) for e in session.npc_schedule):
        return VisitCue("先处理这位同伴已到点的日程")
    if any(other.task_id != task.task_id and other.status == "rolled" and other.seek and other.seek.invitation
           and (other.npc_id == task.npc_id or other.seek.recipient == actor) for other in session.npc_investigations):
        return VisitCue("另一场邀谈尚未结束")
    scene = investigator_scene(session, actor).scene_id
    if not any(s.scene_id == scene for s in session.scenario.scenes):
        return VisitCue("请先核对调查员所在的模组地点")
    present = present_investigators_at_scene(session, scene)
    if actor not in present or active_action_block_reason(session, actor):
        return VisitCue("对方缺席或暂时无法行动")
    if plan.alone and len(present) != 1:
        return VisitCue("等对方落单，现场还有其他调查员")
    try:
        require_investigation_promise(session, task.source_plan_id)
        npc = available_npc_for_investigation(session, task.npc_id)
        if not npc.present_in_scene or not npc.active_scene_id:
            return VisitCue("先核对同伴的出发地点")
        travel = npc.active_scene_id != scene
        if travel:
            plan_npc_relocation(session, npc_id=task.npc_id, target_scene_id=scene)
    except (LookupError, ValueError) as exc:
        return VisitCue(str(exc))
    clock = state.world_time_state
    elapsed = clock.elapsed_minutes_total
    since = _since_contact(session, task, actor)
    gap = elapsed - task.start_elapsed if since is None else since
    wait = max(0, plan.interval - gap, task.reply_elapsed - elapsed)
    wait += plan.until_window(clock.minute_of_day + wait)
    return VisitCue(minutes=wait, scene_id=scene, travel=travel, since_contact=since)


def visit_still_live(session: SessionState, task: NpcInvestigation) -> bool:
    plan = task.seek
    if not plan or not (offer := plan.invitation) or not session.canonical_state:
        return False
    clock = session.canonical_state.world_time_state
    if (clock.game_day, clock.minute_of_day) != (offer.clock.game_day, offer.clock.minute_of_day):
        return False
    if offer.record_statement and len(session.npc_conversations) >= 512:
        return False
    cue = visit_cue(session, task)
    if not cue.ready or cue.travel or cue.scene_id != offer.scene_id:
        return False
    if offer.enclosure:
        clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
        if not task.succeeded or not clue or enclosure_digest(clue) != offer.enclosure:
            return False
    return True


def visit_cues(session: SessionState) -> dict[str, VisitCue]:
    return {t.task_id: visit_cue(session, t) for t in session.npc_investigations
            if t.seek and t.status == "rolled" and not t.seek.invitation}


def next_visit_pause(cues: dict[str, VisitCue]) -> int | None:
    return min((c.minutes for c in cues.values() if c.minutes), default=None)
