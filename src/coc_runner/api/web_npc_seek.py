"""The Keeper sees the search and its timing. A listener sees only the knock."""
from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import quote

from coc_runner.api.web_npc_letter import _confirm, _message
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_investigation import NpcInvestigation
from coc_runner.domain.npc_letter import enclosure_digest
from coc_runner.domain.npc_seek import VisitCue, known_recipients, next_visit_pause, visit_cues, visit_still_live
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time


def _at(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _arrange(form: str, options: str) -> str:
    return ('<details><summary>让他去找某个调查员</summary>'
            f'{form}<label>找谁<select name="recipient" required><option value="">请选择</option>'
            f'{options}</select></label>'
            '<label>离上次见面至少几分钟<input type="number" name="interval" min="0" max="1440" value="60" required></label>'
            '<label>要不要避开别人<select name="alone"><option value="yes">等他一个人的时候</option>'
            '<option value="no">有别人在也行</option></select></label>'
            '<p class="helper">一天里什么时候能去找他。两个都是 00:00 就是不限。</p>'
            '<label>从<input type="time" name="start" value="00:00" required></label>'
            '<label>到<input type="time" name="end" value="00:00" required></label>'
            + _confirm("", "到时候提醒我") + '</details>')


def _invite(session: SessionState, task: NpcInvestigation, cue: VisitCue, form: str, draft: str) -> str:
    site = next(s.title for s in session.scenario.scenes if s.scene_id == cue.scene_id)
    travel = ('<input type="hidden" name="arrival_confirmed" value="true" />'
              if cue.travel else f'<p>双方已在{escape(site)}。</p>')
    attachment = ""
    if task.succeeded:
        clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
        if clue:
            attachment = ('<label class="checkline"><input type="checkbox" name="enclose_clue" value="true">'
                          f'听完后会收到：{escape(clue.title)}</label><p>{escape(clue.text)}</p>')
    else:
        attachment = '<p>没查到。可以说遇到的麻烦，或指个方向。</p>'
    return (f'{form}<input type="hidden" name="scene_id" value="{escape(cue.scene_id)}">'
            f'<input type="hidden" name="recipient" value="{escape(task.seek.recipient)}">{travel}'
            '<label>对方愿意听的话，他说<textarea name="message" rows="3" maxlength="600" required>'
            f'{escape(draft)}</textarea></label>{attachment}'
            '<label class="checkline"><input type="checkbox" name="record_statement" value="true">'
            '记下来，玩家以后可以追问</label>'
            + _confirm("他愿意听，才会收到这些话。旁边的人可能看见他们。", "去找他"))


def keeper_visit_controls(session: SessionState, values: Mapping[str, str]) -> dict[str, Any]:
    if not session.npc_investigations:
        return {}
    cues = visit_cues(session)
    controls, notices = {}, []
    people = {p.actor_id: f"{i} 号 · {escape(p.display_name)}" for i, p in enumerate(session.participants, 1)}
    names = {n.npc_id: escape(n.name) for n in session.scenario.npcs}
    for task in session.npc_investigations:
        if task.letter or (task.status != "rolled" and not task.seek):
            continue
        action = f'/app/sessions/{quote(session.session_id, safe="")}/keeper/npc-investigation/{task.task_id}'

        def form(step: str) -> str:
            return (f'<form class="form-stack" action="{action}/{step}" method="post" autocomplete="off">'
                    f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
                    f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')

        plan = task.seek
        if not plan:
            if (session.status == SessionStatus.ACTIVE and session.canonical_state
                    and session.canonical_state.world_time_state.clock_configured):
                options = "".join(f'<option value="{escape(a)}">{people[a]}</option>'
                                  for a in known_recipients(session, task))
                if options:
                    controls[task.task_id] = _arrange(form("seek"), options)
            continue
        name = names.get(task.npc_id, "同伴")
        who = people[plan.recipient]
        if task.status == "reported":
            controls[task.task_id] = f'<p>{who} 听过了。</p>{_message(plan.invitation)}'
            continue
        window = "不限时" if plan.start == plan.end else f"{_at(plan.start)} 至 {_at(plan.end)}"
        conditions = "等他一个人的时候" if plan.alone else "有别人在也行"
        body = f'<h4>{name} 想找 {who}</h4><p>{window} · {conditions} · 离上次见面至少 {plan.interval} 分钟</p>'
        if plan.invitation:
            label = "等他回应"
            body += ('<p>谁走开了，或时间过了，就算没谈成。</p>'
                     + _message(plan.invitation))
            if plan.invitation.enclosure:
                body += '<p>听完还会拿到线索。</p>'
        else:
            cue = cues[task.task_id]
            if plan.outcome == "interrupted":
                body += '<p>上次没谈成，什么都没说出去。</p>'
            label = cue.blocker or (f'{format_elapsed_minutes(cue.minutes)}后再看' if cue.minutes else "可以去找他了")
            if not cue.blocker:
                if cue.since_contact is not None:
                    body += f'<p>上次见面是 {cue.since_contact} 分钟前。</p>'
                if cue.ready:
                    place = next(s.title for s in session.scenario.scenes if s.scene_id == cue.scene_id)
                    label += " · " + place
            body += f'<p><strong>{escape(label)}</strong></p>'
            if cue.ready:
                draft = values.get("message", "") if values.get("task_id") == task.task_id and values.get("step") == "invite" else ""
                body += _invite(session, task, cue, form("invite"), draft)
        if session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            notices.append(f'<li><a href="#{task.task_id}">{name} 找 {who} · {escape(label)}</a></li>')
            body += form("dismiss") + _confirm("", "不找了")
        controls[task.task_id] = body
    notice = ('<section class="surface"><h3>有人想找调查员谈</h3><ul>' + "".join(notices) + '</ul></section>'
              if notices else "")
    return {"npc_visit_controls": controls, "npc_visit_notice": notice, "npc_visit_pause": next_visit_pause(cues)}


def investigator_visits_from_npcs(session: SessionState, actor: str) -> tuple[str, str]:
    url = f'/app/sessions/{quote(session.session_id, safe="")}/investigator/{quote(actor, safe="")}'
    invitations = ""
    heard = {}
    for task in session.npc_investigations:
        if not task.seek or task.seek.recipient != actor or not (offer := task.seek.invitation):
            continue
        name = escape(offer.sender)
        if task.status == "reported":
            when = format_world_time(game_day=offer.clock.game_day, minute_of_day=offer.clock.minute_of_day,
                                     calendar_date=offer.clock.calendar_date)
            note = ""
            if offer.record_statement:
                record = next(r for r in session.npc_conversations if r.source_event_id == task.report_event_id)
                note = f'<p><a href="{url}#npc-conversation-{escape(record.record_id)}">回看可追问的证言</a></p>'
            if offer.enclosure:
                clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
                if clue and is_clue_known_to_investigator(clue, actor_id=actor) and enclosure_digest(clue) == offer.enclosure:
                    note += f'<a href="{url}/recap#investigator-recap-clues">查看线索：{escape(clue.title)}</a>'
            heard[task.report_event_id] = (f'<article class="list-card"><h3>{name} · {escape(when)}</h3>'
                                           + _message(offer) + note + '</article>')
        elif visit_still_live(session, task):
            invitations += (
                f'<h3>{name}想和你谈谈</h3><p>只对你说。时间过了、有人离开或情况变了，要重新约。</p>'
                f'<form method="post" action="{url}/answer-visit" autocomplete="off">'
                f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
                f'<input type="hidden" name="invitation_id" value="{offer.letter_id}">'
                '<div class="toolbar"><button type="submit" name="decision" value="listen" class="button-button">听听看</button>'
                '<button type="submit" name="decision" value="decline" class="button-button secondary">先不谈</button></div></form>'
            )
    if not heard and not invitations:
        return "", ""
    heading = '<section class="surface" id="companion-visits"><h2>同伴来找我</h2>'
    records = [heard[e.event_id] for e in reversed(session.timeline) if e.event_id in heard]
    if records:
        invitations += records[0] + f'<a href="{url}/recap#companion-visits">回看全部当面回报</a>'
    return heading + invitations + '</section>', (heading + "".join(records) + '</section>' if records else "")
