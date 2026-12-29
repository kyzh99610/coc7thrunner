"""Only a participant's deliberate reply to a delivered scene can settle its private ending."""
from __future__ import annotations

from typing import TYPE_CHECKING

from coc_runner.domain.timed_plot import TIMED_PLOT_RESOLUTION, TimedPlotEntry

if TYPE_CHECKING:
    from coc_runner.domain.models import AuthoritativeAction, KeeperOutcomeSpec, SessionEvent, SessionState


ANSWER_TO = "personal_answer_to"


def received_questions(session: SessionState, actor: str) -> dict[str, TimedPlotEntry]:
    return {p.personal_receipts[actor]: p for p in session.timed_plot
            if p.decision_group and actor in p.personal_receipts}


def matches_decision(session: SessionState, source: AuthoritativeAction, outcome: KeeperOutcomeSpec | None) -> bool:
    # A plan exists before the Keeper starts the clock. No receipt means no consent.
    if not outcome or not outcome.personal_ending_group or not any(
        p.decision_group == outcome.personal_ending_group for p in session.scenario.timed_plot
    ):
        return ANSWER_TO not in source.structured_action
    event_id = source.structured_action.get(ANSWER_TO)
    entry = received_questions(session, source.actor_id).get(event_id) if isinstance(event_id, str) else None
    return bool(entry and entry.decision_group == outcome.personal_ending_group
                and entry.decision_scene_for(source.actor_id) == outcome.scene_id)


def response_blocker(session: SessionState, actor: str, entry: TimedPlotEntry) -> str:
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.investigator_activity import active_action_block_reason
    from coc_runner.domain.investigator_location import present_investigators_at_scene
    from coc_runner.domain.scenario_beat_outcome import keeper_outcome_deadline_blocker

    if not pairing_allowed(session):
        return "请在自由调查时回应。"
    place = entry.decision_scene_for(actor)
    if not place or actor not in present_investigators_at_scene(session, place):
        return "回到收到这段话的地点后再决定。"
    if reason := active_action_block_reason(session, actor):
        return reason
    if not any(o.personal_ending_group == entry.decision_group and o.scene_id == place
               and not keeper_outcome_deadline_blocker(session, o)
               for beat in session.scenario.beats if (o := beat.keeper_outcome)):
        return "这次抉择的时限已过。仍可向守秘人说明你的打算。"
    return ""


def validate_personal_answers(session: SessionState) -> None:
    from coc_runner.domain.models import ActionEffects, ActorType, AuditActionType, EventType, VisibilityScope
    from coc_runner.domain.scenario_beat_outcome import (
        KEEPER_CONFIRMED_BEAT_KEY, PLAYER_DECLARATION_ROLE_PROOF, investigator_personal_ending_choices,
        is_authenticated_player_declaration, matches_keeper_narration,
    )

    groups = {p.decision_group for p in session.scenario.timed_plot if p.decision_group}
    answers = {a.action_id: a for a in session.authoritative_actions if ANSWER_TO in a.structured_action}
    if not groups and not answers:
        return
    events: dict[str, SessionEvent] = {e.event_id: e for e in session.timeline}
    order = {e.event_id: i for i, e in enumerate(session.timeline)}
    questions = {eid for p in session.timed_plot if p.decision_group for eid in p.personal_receipts.values()}
    delivered = {}
    for audit in session.audit_log:
        eid = audit.details.get("event_id")
        if (audit.action != AuditActionType.KEEPER_LIVE_CONTROL or audit.actor_id != session.keeper_id
                or not isinstance(eid, str) or eid not in questions
                or audit.details.get("control_type") != TIMED_PLOT_RESOLUTION or audit.details.get("decision") != "narrate"):
            continue
        if eid in delivered:
            raise ValueError("同一次个人抉择存在重复的守秘人交付记录。")
        delivered[eid] = audit
    for entry in session.timed_plot:
        if not entry.decision_group:
            continue
        for actor, eid in entry.personal_receipts.items():
            question = events.get(eid)
            record = delivered.get(eid)
            if (not question or question.actor_id != session.keeper_id or not record
                    or record.subject_id != entry.plan_id or record.created_at != question.created_at):
                raise ValueError("个人抉择缺少对应的守秘人交付记录。")
            receipt = record.details
            if entry.additional_decision_scene_ids:
                if receipt.get("decision_actor_id") != actor or receipt.get("decision_scene_id") != entry.decision_scene_for(actor):
                    raise ValueError("个人抉择的接收人或地点与守秘人交付记录不一致。")
            elif "decision_actor_id" in receipt or "decision_scene_id" in receipt:
                raise ValueError("单地点个人抉择不能包含分队交付记录。")
    for source in answers.values():
        actor = source.actor_id
        eid = source.structured_action[ANSWER_TO]
        answer = events.get(source.canonical_event_id or "")
        if (not isinstance(eid, str) or eid not in received_questions(session, actor)
                or not is_authenticated_player_declaration(session, source)
                or source.structured_action != {"type": "free_text_action", PLAYER_DECLARATION_ROLE_PROOF: True, ANSWER_TO: eid}
                or source.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or source.visible_to != [actor]
                or source.effects != ActionEffects() or source.applied_effects or source.applied_beat_transitions
                or not answer or not answer.is_authoritative or answer.event_type != EventType.PLAYER_ACTION
                or answer.actor_type != ActorType.INVESTIGATOR or answer.actor_id != actor or answer.text != source.text
                or answer.created_at != source.created_at or answer.visibility_scope != source.visibility_scope
                or answer.visible_to != [actor] or order[eid] >= order[answer.event_id]
                or answer.structured_payload.get(ANSWER_TO) != eid
                or answer.structured_payload.get("authoritative_action_id") != source.action_id):
            raise ValueError("个人回应须由收到该段叙事的调查员本人在交付后私下提交。")
    branches = {b.beat_id: o for b in session.scenario.beats
                if (o := b.keeper_outcome) and o.personal_ending_group in groups}
    choices = investigator_personal_ending_choices(session)
    decided: set[tuple[str, str]] = set()
    for result in session.authoritative_actions:
        beat = result.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
        if not isinstance(beat, str) or beat not in branches or result.invalidated_by_rollback_version is not None:
            continue
        links = result.structured_action.get("source_player_action_ids")
        reply = answers.get(links[0]) if isinstance(links, list) and len(links) == 1 and isinstance(links[0], str) else None
        event = events.get(result.canonical_event_id or "")
        group = branches[beat].personal_ending_group
        if (not reply or not matches_decision(session, reply, branches[beat]) or not event
                or not matches_keeper_narration(session, result, event, beat)
                or result.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or result.visible_to != [reply.actor_id]
                or order[reply.canonical_event_id or ""] >= order[event.event_id]
                or (reply.actor_id, group) not in choices or (reply.actor_id, group) in decided):
            raise ValueError("个人结局必须与本人在本组的唯一回应和守秘人裁定一致。")
        decided.add((reply.actor_id, group))
