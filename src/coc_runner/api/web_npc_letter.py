"""Private correspondence for a completed companion search."""
from __future__ import annotations

from html import escape
from typing import Mapping
from urllib.parse import quote

from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_letter import AddressedReport, can_open, deposit_options, enclosure_digest
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.world_time import format_world_time


def _stamp(letter: AddressedReport, place: str) -> str:
    time = format_world_time(game_day=letter.clock.game_day, minute_of_day=letter.clock.minute_of_day,
                             calendar_date=letter.clock.calendar_date)
    return f'{escape(letter.sender)} · {escape(place)}<br><small>{escape(time)} 留下</small>'


def _message(letter: AddressedReport) -> str:
    return ('<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7;'
            'margin:0.75rem 0;padding-left:0.8rem;border-left:3px solid var(--accent)">'
            f'{escape(letter.message)}</blockquote>')


def _confirm(label: str, button: str) -> str:
    return ((f'<p class="helper">{escape(label)}</p>' if label else "") + '<input type="hidden" name="confirmed" value="true" />'
            f'<button class="button-button" type="submit">{escape(button)}</button></form>')


def keeper_letters(session: SessionState, values: Mapping[str, str]) -> dict[str, str]:
    controls: dict[str, str] = {}
    if not session.npc_investigations:
        return controls
    people = {p.actor_id: f"{seat} 号 · {escape(p.display_name)}"
              for seat, p in enumerate(session.participants, 1)}
    sites = {s.scene_id: s.title for s in session.scenario.scenes}
    prefix = f'/app/sessions/{quote(session.session_id, safe="")}/keeper/npc-investigation'
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
              f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')
    for task in session.npc_investigations:
        action = f'{prefix}/{quote(task.task_id, safe="")}'
        if letter := task.letter:
            status = "取走了" if task.status == "reported" else (
                "他就在那里，可以拆开" if can_open(session, task, letter.recipient) else "还没去拿"
            )
            attachment = " · 附了线索" if letter.enclosure else ""
            body = (f'<p><strong>致 {people[letter.recipient]} · {status}</strong>{attachment}</p>'
                    f'<p class="meta-line">{_stamp(letter, sites[letter.scene_id])}</p>{_message(letter)}')
            if task.status == "rolled" and session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                body += (f'<form method="post" action="{action}/recall" autocomplete="off">{hidden}'
                         + _confirm("", "收回这封信"))
            controls[task.task_id] = body
            continue
        options = deposit_options(session, task)
        if not options:
            continue
        site, recipients = options
        current = values if values.get("task_id") == task.task_id and values.get("step") == "seal" else {}
        choices = '<option value="">请选择</option>'
        for actor in recipients:
            selected = " selected" if actor == current.get("recipient") else ""
            choices += f'<option value="{escape(actor)}"{selected}>{people[actor]}</option>'
        enclosure = ""
        if task.succeeded and task.clue_id:
            clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
            if clue:
                enclosure = ('<label class="checkline"><input type="checkbox" name="enclose_clue" value="true"> '
                             f'把线索也放进去：{escape(clue.title)}</label>'
                             f'<p class="meta-line">{escape(clue.text)}</p>')
        elif not task.succeeded:
            enclosure = '<p>没查到。可以写遇到的麻烦，或指个方向。</p>'
        expanded = " open" if current else ""
        controls[task.task_id] = (
            f'<details{expanded}><summary>在{escape(sites[site])}给某个人留封信</summary>'
            '<p>收信人到了那里拆开才看得到，在那之前可以收回。</p>'
            f'<form method="post" action="{action}/seal" autocomplete="off">{hidden}'
            f'<input type="hidden" name="scene_id" value="{escape(site)}">'
            f'<label>给谁<select name="recipient" required>{choices}</select></label>'
            '<label>信里写<textarea name="message" rows="3" maxlength="600" required>'
            f'{escape(current.get("message", ""))}</textarea></label>{enclosure}'
            + _confirm("", "留下信") + '</details>'
        )
    return controls


def investigator_letters(session: SessionState, actor: str) -> tuple[str, str]:
    pending: list[str] = []
    opened: dict[str, str] = {}
    url = f'/app/sessions/{quote(session.session_id, safe="")}/investigator/{quote(actor, safe="")}'
    for task in reversed(session.npc_investigations):
        letter = task.letter
        if not letter or letter.recipient != actor:
            continue
        if task.status != "reported" and not can_open(session, task, actor):
            continue
        site = next(s.title for s in session.scenario.scenes if s.scene_id == letter.scene_id)
        stamp = _stamp(letter, site)
        if task.status == "reported":
            note = ""
            if letter.enclosure:
                clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
                if (clue and is_clue_known_to_investigator(clue, actor_id=actor)
                        and enclosure_digest(clue) == letter.enclosure):
                    note = (f'<a href="{url}/recap#investigator-recap-clues">'
                            f'看附上的线索：{escape(clue.title)}</a>')
            opened[task.report_event_id] = f'<article class="list-card"><h3>{stamp}</h3>{_message(letter)}{note}</article>'
        else:
            pending.append(
                f'<form method="post" action="{url}/open-letter" autocomplete="off"><p>{stamp}</p>'
                f'<input type="hidden" name="letter_id" value="{letter.letter_id}">'
                f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
                + _confirm("", "拆开看")
            )
    if not pending and not opened:
        return "", ""
    recap = recent = ""
    if opened:
        # A player can open an older letter last, even within the same game minute.
        received = [opened[e.event_id] for e in reversed(session.timeline) if e.event_id in opened]
        recap = '<section class="surface" id="my-letters"><h2>我收到的信</h2>' + "".join(received) + '</section>'
        recent = (f'<details open><summary>看过的 · {len(received)} 封</summary>{received[0]}'
                  f'<a href="{url}/recap#my-letters">看全部</a></details>')
    return ('<section class="surface" id="my-letters"><h2>给我的信</h2>'
            + "".join(pending) + recent + '</section>', recap)
