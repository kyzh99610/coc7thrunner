"""A player's private request can reorder a companion's work only through a witnessed reply."""
from __future__ import annotations

from coc_runner.domain.clue_action_reference import read_clue_reference
from coc_runner.domain.models import (
    ActorType, AuditActionType, AuthoritativeAction, KeeperNpcDialogueResolutionRequest, SessionState,
)
from coc_runner.domain.npc_agenda import search_priorities
from coc_runner.domain.npc_conversation import NpcConversationKind, NpcConversationStatus
from coc_runner.domain.npc_investigation import (
    NpcInvestigationPlan, available_npc_for_investigation, investigation_branch_blocker, investigation_briefing,
)
from coc_runner.domain.npc_recognition import recognition_gaps
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration


def check_recipient(session: SessionState, source: AuthoritativeAction, npc_id: str) -> None:
    from coc_runner.domain.npc_dialogue import clue_recipient

    target = clue_recipient(session, source.actor_id, npc_id)
    if (not is_authenticated_player_declaration(session, source)
            or source.visible_to != [source.actor_id] or source.structured_action["favor_to"] != target.model_dump()):
        raise ValueError("请由本人在原地点向受托人提出请求，不能改派他人代答。")


def favor_blocker(
    session: SessionState, plan: NpcInvestigationPlan, actor_id: str, shown: set[str],
) -> str:
    """May promise a later departure, not a gated branch or somebody else's prior promise."""
    if plan.personal_invitation:
        return "须由守约者回应原邀约"
    if (plan.npc_id, actor_id) in recognition_gaps(session):
        return "请先核对双方是否相认"
    try:
        npc = available_npc_for_investigation(session, plan.npc_id)
    except (ValueError, LookupError) as exc:
        return str(exc)
    if npc.current_hit_points == 0:
        return "对方暂时无法接下委托"
    tasks = {t.source_plan_id: t for t in session.npc_investigations if t.source_plan_id}
    if plan.plan_id in tasks:
        return "已有查访记录"
    if any(r.investigation_plan_id == plan.plan_id for r in session.npc_conversations):
        return "已有当面约定，请跟进原话"
    if search_priorities(session).get(plan.npc_id) not in (None, plan.plan_id):
        return "另有优先待办，请先核对原安排"
    active = {r.record_id for r in session.npc_conversations if r.status == NpcConversationStatus.OPEN}
    if any(c.plan_id == plan.plan_id and c.favor_record_id in active
           for event in session.timeline if (c := event.npc_search_choice)):
        return "此前已接下这件事，请先跟进原约定"
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if clock and clock.clock_configured and plan.latest_start and (
        plan.latest_start.elapsed_at(clock) < clock.elapsed_minutes_total
    ):
        return "已错过出发时段"
    if reason := investigation_branch_blocker(plan, tasks, clock=clock):
        return reason
    if investigation_briefing(plan, session.npc_conversations).missing_after(shown):
        return "尚未确认看齐所需材料"
    return ""


def decide_favor(
    session: SessionState, source: AuthoritativeAction, npc_id: str, request: KeeperNpcDialogueResolutionRequest,
    briefed: tuple[str, ...],
) -> NpcInvestigationPlan | None:
    if "favor_to" not in source.structured_action:
        if request.favor_plan_id is not None:
            raise ValueError("只有调查员本人提出的私下委托才能在答复时安排优先查访。")
        return None
    if (request.favor_plan_id is None or request.investigation_plan_id or request.pledge_decision or request.reunite_npcs
            or request.restore_recognition or (request.kind == NpcConversationKind.PROMISE) != bool(request.favor_plan_id)):
        raise ValueError("请单独回应委托，答应时选择要优先处理的查访。")
    if not request.favor_plan_id:
        return None
    plan = next((p for p in session.scenario.npc_investigation_plans
                 if p.npc_id == npc_id and p.plan_id == request.favor_plan_id), None)
    if not plan:
        raise ValueError("请核对受托人本人的查访方案。")
    if reason := favor_blocker(session, plan, source.actor_id, set(briefed)):
        raise ValueError(reason)
    return plan


def validate_favors(session: SessionState) -> None:
    """The assignment stays in the Keeper's event. The listener receives only the reply."""
    from coc_runner.domain.npc_pledge import validate_dialogue_receipt

    replies = {e.event_id: e for e in session.timeline
               if e.actor_type == ActorType.KEEPER and "favor_response" in e.structured_payload}
    choices = [e for e in session.timeline if e.npc_search_choice and e.npc_search_choice.favor_record_id]
    if not choices and not replies:
        return
    records = {r.source_event_id: r for r in session.npc_conversations if r.source_event_id in replies}
    events = {e.event_id: e for e in session.timeline}
    actions = {a.action_id: a for a in session.authoritative_actions}
    positions = {key: i for i, key in enumerate(events)}
    plans = {p.plan_id: p for p in session.scenario.npc_investigation_plans}
    stamps = {r.subject_id: r for r in session.audit_log if r.action == AuditActionType.KEEPER_LIVE_CONTROL
              and r.details.get("control_type") == "resolve_npc_dialogue"}
    pending = {e.npc_search_choice.favor_record_id: e for e in choices}
    if len(pending) != len(choices) or records.keys() != replies.keys():
        raise ValueError("委托与当面答复不能重复或缺失。")
    used: set[str] = set()
    for event_id, record in records.items():
        event = replies[event_id]
        stamp = stamps.get(record.record_id)
        private = pending.pop(record.record_id, None)
        choice = private.npc_search_choice if private else None
        plan = plans.get(choice.plan_id) if choice else None
        if (len(record.heard_by_actor_ids) != 1 or not stamp or stamp.actor_id != session.keeper_id
                or event.structured_payload["favor_response"] != ("accepted" if plan else "declined")
                or stamp.details.get("favor_plan_id") != (plan.plan_id if plan else None)
                or record.kind != (NpcConversationKind.PROMISE if plan else NpcConversationKind.STATEMENT)
                or record.investigation_plan_id != (plan.plan_id if plan and plan.requires_witnessed_promise else None)
                or record.is_pledge_exchange or record.reply_to_record_id or record.recognition or record.encounter):
            raise ValueError("委托没有与本人及主持人的答复配对。")
        if private and (not plan or not choice.selected or plan.personal_invitation or plan.npc_id != record.npc_id
                        or positions[private.event_id] != positions[event_id] + 1 or private.created_at != event.created_at):
            raise ValueError("委托的受托人、方案或优先安排不符。")
        source = validate_dialogue_receipt(session, record, event, actions=actions, events=events,
                                           positions=positions, used=used)
        target = {"npc_id": record.npc_id, "name": record.npc_name, "scene_id": record.source_scene_id}
        quote = read_clue_reference(source.structured_action)
        if (source.structured_action.get("favor_to") != target
                or events[source.canonical_event_id].structured_payload.get("favor_to") != target
                or stamp.details.get("source_player_action_id") != source.action_id
                or quote and (not quote.show_to or quote.show_to.model_dump() != target)):
            raise ValueError("委托对象与调查员原声明不一致。")
    if pending:
        raise ValueError("优先委托缺少本人请求与当面答复。")
