"""One proposed next assignment per companion, derived from this case alone."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from coc_runner.domain.models import ActorType, DevelopmentPhaseStatus, EventType, SessionState, SessionStatus, VisibilityScope
from coc_runner.domain.npc_investigation import (
    MAX_NPC_INVESTIGATIONS, NpcInvestigation, NpcInvestigationPlan, NpcSearchChoice, available_npc_for_investigation,
    investigation_branch_blocker, investigation_briefing, investigation_promise_blocker, partner_blocker,
)


CHOICE = "keeper_npc_search_priority"


def choice_text(plan: NpcInvestigationPlan, choice: NpcSearchChoice) -> str:
    action = "优先安排" if choice.selected else "撤下优先安排"
    return f"{action}：{plan.title}。仅调整顺序，未出发。"


def search_priorities(session: SessionState) -> dict[str, str]:
    """Replay only typed, Keeper-private decisions. Starting a search spends its priority."""
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    choices: dict[str, str] = {}
    favors: dict[str, str] = {}
    seen: set[str] = set()
    for event in session.timeline:
        choice = event.npc_search_choice
        if choice is None:
            if (favors and event.actor_id == session.keeper_id and event.actor_type == ActorType.KEEPER
                    and event.structured_payload.get("control_type") == "follow_up_npc_conversation"):
                # A later manual choice belongs to the Keeper, not to the old promise.
                actor = favors.pop(str(event.structured_payload.get("record_id")), None)
                if actor:
                    choices.pop(actor, None)
            if event.structured_payload.get("control_type") == CHOICE:
                raise ValueError("缺少同伴优先安排记录。")
            continue
        plan = plans.get(choice.plan_id)
        if (not plan or plan.npc_id != choice.npc_id or event.actor_id != session.keeper_id
                or event.actor_type != ActorType.KEEPER or event.event_type != EventType.MANUAL_ACTION
                or event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to or not event.is_authoritative
                or event.text != choice_text(plan, choice) or event.structured_payload != {"control_type": CHOICE}
                or event.event_id in seen):
            raise ValueError("同伴优先安排与本场方案或主持人私档不符。")
        seen.add(event.event_id)
        if (choices.get(choice.npc_id) == choice.plan_id) == choice.selected and not choice.favor_record_id:
            raise ValueError("重复指定或撤下了错误的查访。")
        favors = {key: npc for key, npc in favors.items() if npc != choice.npc_id}
        if choice.favor_record_id:
            favors[choice.favor_record_id] = choice.npc_id
        if choice.selected:
            choices[choice.npc_id] = choice.plan_id
        else:
            del choices[choice.npc_id]
    used = {t.source_plan_id for t in session.npc_investigations}
    return {npc: pid for npc, pid in choices.items() if pid not in used}


@dataclass(frozen=True)
class SearchOption:
    plan: NpcInvestigationPlan
    priority: bool
    blocker: str | None

    @property
    def rank(self) -> tuple[bool, bool, int, bool, bool]:
        plan = self.plan
        return (not self.priority, plan.latest_start is None, plan.latest_start.case_minute if plan.latest_start else 0,
                not plan.requires_witnessed_promise, not plan.previous_plan_id)

    @property
    def reason(self) -> str:
        if self.priority:
            return "已指定优先"
        if self.plan.latest_start:
            return "出发时限最早"
        if self.plan.requires_witnessed_promise:
            return "已有当面约定"
        if self.plan.previous_plan_id:
            return "接着上次的发现查"
        return "人在当地，按剧本顺序"


def _blocked(
    session: SessionState, plan: NpcInvestigationPlan, registered: dict[str, NpcInvestigation],
) -> str | None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if (session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not clock or not clock.clock_configured):
        return "请先开场并核对游戏时钟"
    if session.active_development_phase and session.active_development_phase.status == DevelopmentPhaseStatus.OPEN:
        return "请先结束成长阶段"
    if len(session.npc_investigations) >= MAX_NPC_INVESTIGATIONS:
        return "本案已达查访上限"
    if reason := plan.start_blocker(clock) or investigation_branch_blocker(plan, registered, clock=clock):
        return reason
    if investigation_briefing(plan, session.npc_conversations).missing:
        return "等待当面出示材料"
    promise = next((r for r in session.npc_conversations if r.investigation_plan_id == plan.plan_id), None)
    if reason := investigation_promise_blocker(plan, promise):
        return reason
    if plan.npc_id in session.active_npc_searches:
        return "手头还有查访，须先处理或暂停"
    try:
        runtime = available_npc_for_investigation(session, plan.npc_id)
    except (LookupError, ValueError) as exc:
        return str(exc)
    if not runtime.present_in_scene or runtime.active_scene_id != plan.scene_id:
        return "尚未到达查访地点"
    return partner_blocker(session, plan)


def next_searches(session: SessionState) -> list[SearchOption]:
    """Never silently substitute another plan for a blocked Keeper preference."""
    priorities = search_priorities(session)
    registered = {t.source_plan_id: t for t in session.npc_investigations if t.source_plan_id}
    rows: dict[str, SearchOption] = {}
    for plan in session.scenario.npc_investigation_plans:
        if plan.plan_id in registered:
            continue
        preferred = priorities.get(plan.npc_id)
        if preferred and preferred != plan.plan_id:
            continue
        option = SearchOption(plan, bool(preferred), _blocked(session, plan, registered))
        if option.blocker and not option.priority:
            continue
        current = rows.get(plan.npc_id)
        if current is None or option.rank < current.rank:
            rows[plan.npc_id] = option
    return list(rows.values())


@dataclass(frozen=True)
class PriorityStop:
    minutes: int
    title: str
    reason: str


def _priority_stops(session: SessionState) -> Iterator[PriorityStop]:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not clock.clock_configured or len(session.npc_investigations) >= MAX_NPC_INVESTIGATIONS:
        return
    choices = search_priorities(session)
    if not choices:
        return
    now = clock.elapsed_minutes_total
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    tasks = {t.source_plan_id: t for t in session.npc_investigations if t.source_plan_id}
    busy = session.active_npc_searches
    for key in choices.values():
        plan = plans[key]
        until = plan.latest_start.elapsed_at(clock) if plan.latest_start else None
        if until is not None and until < now:
            continue
        # Walk back to the last actual search. Ignore paths whose prerequisite has expired.
        step: NpcInvestigationPlan | None = plan
        for _ in range(len(plans)):
            if not step.previous_plan_id or step.previous_plan_id in tasks:
                break
            step = plans[step.previous_plan_id]
            if step.latest_start and step.latest_start.elapsed_at(clock) < now:
                step = None
                break
        if not step:
            continue
        # A delayed result must not change the reminders before its reply arrives.
        previous = tasks.get(step.previous_plan_id) if step.previous_plan_id else None
        if previous and previous.roll and previous.awaiting_reply(clock):
            yield PriorityStop(previous.reply_elapsed - now, plan.title, "前置查访回信")
        elif previous and (previous.status == "cancelled" or
                           (previous.roll and investigation_branch_blocker(step, tasks, clock=clock))):
            continue
        elif previous and previous.status == "pending" and previous.due_elapsed > now:
            yield PriorityStop(previous.due_elapsed - now, plan.title, "前置查访可结算")
        if plan.earliest_start and (opening := plan.earliest_start.elapsed_at(clock)) > now:
            yield PriorityStop(opening - now, plan.title, "到达出发时段")
        if until is not None and until > now:
            yield PriorityStop(until - now, plan.title, "最晚出发")
        for npc_id in plan.npc_ids:
            if npc_id in busy and busy[npc_id].due_elapsed > now:
                yield PriorityStop(busy[npc_id].due_elapsed - now, plan.title, "手头查访可结算")
            if session.companion_care and (care := session.companion_care.conditions.get(npc_id)):
                if remaining := care.remaining(now):
                    yield PriorityStop(remaining, plan.title, "休息结束")


def next_priority_stop(session: SessionState) -> PriorityStop | None:
    """A soft stop only: resuming skips this minute without changing any assignment."""
    return min(_priority_stops(session), key=lambda stop: stop.minutes, default=None)
