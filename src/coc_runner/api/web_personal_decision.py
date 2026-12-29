"""Player text comes only from delivered private scenes, never from the Keeper's outline."""
from __future__ import annotations

from html import escape

from coc_runner.api.web_personal_memory import memory_for_event
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionState
from coc_runner.domain.personal_decision import ANSWER_TO, received_questions, response_blocker
from coc_runner.domain.timed_plot import TimedPlotEntry
from coc_runner.domain.scenario_beat_outcome import investigator_personal_ending_choices


def decision_link(session: SessionState, actor: str, url: str) -> str:
    entries = received_questions(session, actor)
    if not entries:
        return ""
    decisions = investigator_personal_ending_choices(session)
    waiting = {a.structured_action.get(ANSWER_TO) for a in inspect_player_turn(session).source_actions
               if a.actor_id == actor}
    count = sum(eid not in waiting and (actor, entry.decision_group) not in decisions
                for eid, entry in entries.items())
    label = f"有 {count} 段私下遭遇 · 查看抉择" if count else "查看我的个人抉择"
    return f'<a class="button-link secondary" href="{escape(url)}/personal-decisions">{label}</a>'


def _delivery_place(session: SessionState, entry: TimedPlotEntry, actor: str) -> str:
    if not entry.additional_decision_scene_ids:
        return ""
    place = entry.decision_scene_for(actor)
    title = next(s.title for s in session.scenario.scenes if s.scene_id == place)
    return f'<p class="personal-prose">收到问题时：{escape(title)}</p>'


def render_decisions(session: SessionState, actor: str, url: str) -> str:
    pending = [a for a in inspect_player_turn(session).source_actions if a.actor_id == actor]
    decisions = investigator_personal_ending_choices(session)
    entries = received_questions(session, actor)
    replies = {a.action_id: a for a in session.authoritative_actions
               if a.actor_id == actor and ANSWER_TO in a.structured_action}
    cards = []
    for event in reversed(session.timeline):
        if not (entry := entries.get(event.event_id)):
            continue
        answer = next((a for a in pending if a.structured_action.get(ANSWER_TO) == event.event_id), None)
        if result := decisions.get((actor, entry.decision_group)):
            controls = ""
            reply = replies.get(result.source_action_id)
            if reply and reply.structured_action[ANSWER_TO] == event.event_id:
                controls = f'<h3>我当时的回答</h3><p class="personal-prose">{escape(reply.text)}</p>'
            controls += f'<h3>我的个人结局</h3><p class="personal-prose">{escape(result.narration)}</p>'
        elif answer:
            controls = (f'<h3>已私下回应 · 等待守秘人裁定</h3><p class="personal-prose">{escape(answer.text)}</p>'
                        f'<a href="{escape(url)}#investigator-turn-status">查看行动或申请撤回</a>')
        elif pending:
            controls = "<p>还有行动待裁定，请先处理或撤回。</p>"
        elif reason := response_blocker(session, actor, entry):
            controls = f'<p>{escape(reason)}</p>'
        else:
            controls = f"""<form class="form-stack" action="{escape(url)}/action" method="post" autocomplete="off">
              <input type="hidden" name="expected_state_version" value="{session.state_version}">
              <input type="hidden" name="private_action" value="true">
              <input type="hidden" name="personal_answer_to" value="{escape(event.event_id)}">
              <label>你打算怎么做？<textarea required rows="3" maxlength="1200" name="action_text"
                 placeholder="用自己的话回答。可以提出别的办法，也可以先离开。"></textarea></label>
              <label class="checkline"><input type="checkbox" name="confirm_answer" value="true" required>
                这是我自己的决定，只交给守秘人，可能决定我的结局。</label>
              <button class="button-button" type="submit">私下回应</button>
            </form>"""
        cards.append(f'<article class="surface">{memory_for_event(session, actor, event.event_id)}'
                     f'<h2>守秘人对你说</h2>{_delivery_place(session, entry, actor)}'
                     f'<p class="personal-prose">{escape(event.text)}</p>'
                     + controls + '</article>')
    return ('<style>.personal-prose{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8}</style>'
            + "".join(cards)) if cards else '<p class="empty">还没有收到需要你亲自回应的遭遇。</p>'


def keeper_decision_context(session: SessionState | None) -> dict[str, str]:
    if not session or not any(p.decision_group for p in session.timed_plot):
        return {}
    events = {e.event_id: e.text for e in session.timeline}
    cards = {}
    for source in inspect_player_turn(session).source_actions:
        eid = source.structured_action.get(ANSWER_TO)
        if not eid or not (entry := received_questions(session, source.actor_id).get(eid)):
            continue
        full_reply = (f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">回应全文：{escape(source.text)}</p>'
                      if len(source.text) > 220 else "")
        cards[source.action_id] = (
            f'<aside class="list-card"><strong>本人私下回应 · {escape(entry.decision_group)}</strong>'
            f'{_delivery_place(session, entry, source.actor_id)}'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">你当时问：{escape(events[eid])}</p>'
            f'{full_reply}<p>只选这一条，私下发给本人。核对原话再选个人结局；若还没决定，可以只叙事、不选结局。</p></aside>'
        )
    return cards
