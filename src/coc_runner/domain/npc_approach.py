"""Private, Keeper-mediated invitations based on what a person has actually seen."""
from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import ActorType, DevelopmentPhaseStatus, EventType, SessionState, SessionStatus
from coc_runner.domain.npc_conversation import NpcConversationRecord
from coc_runner.domain.npc_dialogue import private_listeners
from coc_runner.domain.npc_investigation import (
    NpcInvestigationPlan, available_npc_for_investigation, investigation_branch_blocker,
)
from coc_runner.domain.world_time import MINUTES_PER_DAY, RecordedWorldTime


@dataclass(frozen=True)
class ApproachCue:
    plan: NpcInvestigationPlan
    listener_id: str
    waiting_minutes: int
    needs_stance: bool

    @property
    def ready(self) -> bool:
        return self.waiting_minutes == 0 and not self.needs_stance


def dialogue_time(session: SessionState) -> RecordedWorldTime | None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not clock.clock_configured:
        return None
    return RecordedWorldTime(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                             calendar_date=game_calendar_date(clock.calendar_day_one, clock.game_day))


def _minute(time: RecordedWorldTime) -> int:
    return (time.game_day - 1) * MINUTES_PER_DAY + time.minute_of_day


def _opportunities(
    plan: NpcInvestigationPlan, exchanges: list[tuple[NpcConversationRecord, int]],
) -> dict[str, int]:
    """Only contributors to a complete path qualify. Repeat showings do not reset its timer."""
    first_seen: dict[str, int] = {}
    due: dict[str, int] = {}
    if not plan.approach:
        return due
    for record, minute in exchanges:
        if record.npc_id == plan.npc_id:
            for key in record.briefed_clue_ids:
                first_seen.setdefault(key, minute)
    for path in plan.briefing_paths:
        if not set(path).issubset(first_seen):
            continue
        complete = max(first_seen[key] for key in path)
        for record, minute in exchanges:
            if record.npc_id != plan.npc_id or set(path).isdisjoint(record.briefed_clue_ids):
                continue
            listener, = record.heard_by_actor_ids
            when = max(complete, minute) + plan.approach.wait_minutes
            due[listener] = min(due.get(listener, when), when)
    return due


def _dialogue_minutes(session: SessionState, now: RecordedWorldTime) -> dict[str, int]:
    # Unstamped older exchanges still have a position between Keeper clock advances.
    # Rewind only this case, not elapsed time carried over from a previous one.
    ids = {r.source_event_id for r in session.npc_conversations if r.briefed_clue_id or r.approach_plan_id}
    minute = _minute(now)
    times: dict[str, int] = {}
    for event in reversed(session.timeline):
        if event.event_id in ids:
            if event.recorded_world_time and _minute(event.recorded_world_time) != minute:
                raise ValueError("主动搭话或出示材料的时间与游戏时钟不符。")
            times[event.event_id] = minute
        elif (event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
              and event.is_authoritative and event.event_type == EventType.MANUAL_ACTION
              and event.structured_payload.get("control_type") == "keeper_world_time_advanced"):
            elapsed = event.structured_payload.get("elapsed_minutes")
            if type(elapsed) is not int or not 0 < elapsed <= minute:
                raise ValueError("无法核对出示材料后的游戏时间。")
            minute -= elapsed
    return times


def approach_cues(session: SessionState) -> list[ApproachCue]:
    now = dialogue_time(session)
    phase = session.active_development_phase
    if (not now or session.status != SessionStatus.ACTIVE or not session.canonical_state
            or phase is not None and phase.status == DevelopmentPhaseStatus.OPEN):
        return []
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    if not any(p.approach for p in plans.values()):
        return []
    clock = session.canonical_state.world_time_state
    registered = {task.source_plan_id: task for task in session.npc_investigations if task.source_plan_id}
    busy = {task.npc_id for task in session.npc_investigations if task.status == "pending"}
    spent = {r.approach_plan_id or r.investigation_plan_id for r in session.npc_conversations}
    times = _dialogue_minutes(session, now)
    exchanges = [(r, times[r.source_event_id]) for r in session.npc_conversations if r.briefed_clue_id]
    personal = session.personal_npc_attitudes()
    cues = []
    for key, plan in plans.items():
        if (not plan.approach or plan.scene_id != session.current_scene.scene_id
                or key in registered or key in spent or plan.npc_id in busy
                or plan.start_blocker(clock) or investigation_branch_blocker(plan, registered, plans=plans, clock=clock)):
            continue
        try:
            available_npc_for_investigation(session, plan.npc_id)
        except (ValueError, LookupError):
            continue
        opportunities = _opportunities(plan, exchanges)
        for actor in private_listeners(session, plan.npc_id):
            if actor not in opportunities or active_action_block_reason(session, actor):
                continue
            required = plan.approach.personal_stance
            cues.append(ApproachCue(plan, actor, max(0, opportunities[actor] - _minute(now)),
                                    required is not None and personal.get(plan.npc_id, {}).get(actor) != required))
    return cues


def validate_approach_history(session: SessionState, addresses: list[NpcConversationRecord]) -> None:
    """Check the evidence, elapsed time and individual stance at the original address, not at reload."""
    sent = {row.source_event_id: row for row in addresses if row.approach_plan_id}
    if not sent:
        return
    clock = dialogue_time(session)
    if not clock:
        raise ValueError("主动搭话缺少游戏时钟。")
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    times = _dialogue_minutes(session, clock)
    exchanges = {r.source_event_id: r for r in session.npc_conversations if r.briefed_clue_id}
    heard: list[tuple[NpcConversationRecord, int]] = []
    used: set[str] = set()
    personal: dict[tuple[str, str], str | None] = {}
    for event in session.timeline:
        if event.event_id in exchanges:
            heard.append((exchanges[event.event_id], times[event.event_id]))
        if change := event.personal_npc_attitude:
            personal[change.npc_id, change.investigator_id] = change.stance
        record = sent.get(event.event_id)
        if not record:
            continue
        plan = plans.get(record.approach_plan_id or "")
        if (not plan or not plan.approach or plan.npc_id != record.npc_id or plan.plan_id in used
                or plan.scene_id != record.source_scene_id):
            raise ValueError("主动搭话的原方案缺失、人物不符或重复。")
        actor, = record.heard_by_actor_ids
        when = _opportunities(plan, heard).get(actor)
        stamp = event.recorded_world_time
        stance = plan.approach.personal_stance
        if (not stamp or when is None or not when <= _minute(stamp) <= _minute(clock)
                or stance is not None and personal.get((plan.npc_id, actor)) != stance):
            raise ValueError("主动搭话与当时的出示记录、时间或个人态度不符。")
        used.add(plan.plan_id)
