"""Private, Keeper-mediated invitations based on what a person has actually seen."""
from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import DevelopmentPhaseStatus, SessionState, SessionStatus
from coc_runner.domain.npc_attitude import same_attitude
from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
from coc_runner.domain.npc_conversation import NpcConversationRecord
from coc_runner.domain.npc_dialogue import private_listeners
from coc_runner.domain.npc_recognition import forgot_listener, recognition_gaps
from coc_runner.domain.npc_investigation import (
    NpcInvestigationPlan, available_npc_for_investigation, investigation_branch_blocker,
)


@dataclass(frozen=True)
class ApproachCue:
    plan: NpcInvestigationPlan
    listener_id: str
    waiting_minutes: int
    needs_stance: bool
    needs_clock: bool = False

    @property
    def ready(self) -> bool:
        return self.waiting_minutes == 0 and not self.needs_stance and not self.needs_clock


def _opportunities(
    plan: NpcInvestigationPlan, exchanges: list[tuple[NpcConversationRecord, int]],
) -> dict[str, int]:
    """A joint briefing may complete a path, but a personal favour is never pooled."""
    first_seen: dict[str, int] = {}
    kept: dict[str, int] = {}
    due: dict[str, int] = {}
    if not plan.approach:
        return due
    for record, minute in exchanges:
        if record.npc_id == plan.npc_id:
            if record.pledge_outcome == "fulfilled":
                actor, = record.heard_by_actor_ids
                kept[actor] = min(kept.get(actor, minute), minute)
            for key in record.briefed_clue_ids:
                first_seen[key] = min(first_seen.get(key, minute), minute)
    if not plan.briefing_paths and plan.personal_invitation:
        return {actor: minute + plan.approach.wait_minutes for actor, minute in kept.items()}
    for path in plan.briefing_paths:
        if not set(path).issubset(first_seen):
            continue
        complete = max(first_seen[key] for key in path)
        for record, minute in exchanges:
            if record.npc_id != plan.npc_id or set(path).isdisjoint(record.briefed_clue_ids):
                continue
            listener, = record.heard_by_actor_ids
            if plan.personal_invitation:
                if listener not in kept:
                    continue
                minute = max(minute, kept[listener])
            when = max(complete, minute) + plan.approach.wait_minutes
            due[listener] = min(due.get(listener, when), when)
    return due


def _exchanges(session: SessionState) -> dict[str, NpcConversationRecord]:
    # A sequel carries personal memories, not the previous case's invitation clock.
    current = {event.event_id for event in session.timeline}
    return {r.source_event_id: r for r in session.npc_conversations
            if r.source_event_id in current and (r.briefed_clue_id or r.pledge_outcome == "fulfilled")}


def next_approach_pause(cues: list[ApproachCue]) -> int | None:
    return min((c.waiting_minutes for c in cues if c.waiting_minutes and not c.needs_stance
                and not c.needs_clock), default=None)


def approach_cues(session: SessionState) -> list[ApproachCue]:
    now = dialogue_time(session)
    phase = session.active_development_phase
    if (session.status != SessionStatus.ACTIVE or not session.canonical_state
            or phase is not None and phase.status == DevelopmentPhaseStatus.OPEN):
        return []
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    if not any(p.approach for p in plans.values()):
        return []
    clock = session.canonical_state.world_time_state
    registered = {task.source_plan_id: task for task in session.npc_investigations if task.source_plan_id}
    busy = session.active_npc_searches
    spent = {r.approach_plan_id or r.investigation_plan_id for r in session.npc_conversations}
    records = _exchanges(session)
    times = event_minutes(session, now, set(records)) if now else {}
    exchanges = [(r, times.get(key, 0)) for key, r in records.items()]
    personal = session.personal_npc_attitudes()
    gaps = recognition_gaps(session)
    cues = []
    for key, plan in plans.items():
        if (not plan.approach or (not now and not plan.personal_invitation)
                or key in registered or key in spent or plan.npc_id in busy
                or plan.start_blocker(clock) or investigation_branch_blocker(plan, registered, plans=plans, clock=clock)):
            continue
        try:
            available_npc_for_investigation(session, plan.npc_id)
        except (ValueError, LookupError):
            continue
        opportunities = _opportunities(plan, exchanges)
        for actor in private_listeners(session, plan.npc_id, scene_id=plan.scene_id):
            if actor not in opportunities or active_action_block_reason(session, actor):
                continue
            if plan.personal_invitation and forgot_listener(gaps.get((plan.npc_id, actor))):
                continue
            required = plan.approach.personal_stance
            wait = max(0, opportunities[actor] - absolute_minute(now)) if now else 0
            if now and plan.latest_start and clock.elapsed_minutes_total + wait > plan.latest_start.elapsed_at(clock):
                continue
            cues.append(ApproachCue(plan, actor, wait,
                                    required is not None and not same_attitude(personal.get(plan.npc_id, {}).get(actor), required),
                                    needs_clock=not now))
    return cues


def validate_approach_history(session: SessionState, addresses: list[NpcConversationRecord]) -> None:
    """Check the evidence, elapsed time and individual stance at the original address, not at reload."""
    sent = {row.source_event_id: row for row in addresses if row.approach_plan_id}
    if not sent:
        return
    clock = dialogue_time(session)
    if not clock:
        raise ValueError("主动搭话缺少剧情时间。")
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    exchanges = _exchanges(session)
    times = event_minutes(session, clock, set(exchanges) | set(sent))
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
        if (not stamp or when is None or not when <= absolute_minute(stamp) <= absolute_minute(clock)
                or stance is not None and not same_attitude(personal.get((plan.npc_id, actor)), stance)):
            raise ValueError("主动搭话与当时的出示记录、守约人、时间或个人态度不符。")
        used.add(plan.plan_id)
