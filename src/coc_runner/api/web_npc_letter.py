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
    return ('<label class="checkline"><input type="checkbox" name="confirmed" value="true" required> '
            f'{label}</label><button class="button-button" type="submit">{button}</button></form>')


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
            status = "已签收" if task.status == "reported" else (
                "可在现场拆信" if can_open(session, task, letter.recipient) else "尚不能领取，核对地点、出勤和交付条件"
            )
            attachment = " · 附关联线索" if letter.enclosure else " · 仅信件"
            body = (f'<p><strong>致 {people[letter.recipient]} · {status}</strong>{attachment}</p>'
                    f'<p class="meta-line">{_stamp(letter, sites[letter.scene_id])}</p>{_message(letter)}')
            if task.status == "rolled" and session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
                body += (f'<form method="post" action="{action}/recall" autocomplete="off">{hidden}'
                         + _confirm("撤回后保留原检定，可重新留信或改用其他方式。", "撤回留信"))
            controls[task.task_id] = body
            continue
        options = deposit_options(session, task)
        if not options:
            continue
        site, recipients = options
        current = values if values.get("task_id") == task.task_id and values.get("step") == "seal" else {}
        choices = '<option value="">选择一位收件人</option>'
        for actor in recipients:
            selected = " selected" if actor == current.get("recipient") else ""
            choices += f'<option value="{escape(actor)}"{selected}>{people[actor]}</option>'
        enclosure = ""
        if task.succeeded and task.clue_id:
            clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
            if clue:
                enclosure = ('<label class="checkline"><input type="checkbox" name="enclose_clue" value="true"> '
                             f'随信交给本人：{escape(clue.title)}</label>'
                             f'<p class="meta-line">{escape(clue.text)}</p>')
        elif not task.succeeded:
            enclosure = '<p>未达到难度，不能附线索。可以写下遇到的阻碍或下一条查访方向。</p>'
        expanded = " open" if current else ""
        controls[task.task_id] = (
            f'<details{expanded}><summary>在{escape(sites[site])}留信，等本人回来</summary>'
            '<p>同伴留信后可以离开。收件人到现场亲自拆信才会收到内容，之前可撤回。</p>'
            f'<form method="post" action="{action}/seal" autocomplete="off">{hidden}'
            f'<input type="hidden" name="scene_id" value="{escape(site)}">'
            f'<label>收件人<select name="recipient" required>{choices}</select></label>'
            '<label>信中原话<textarea name="message" rows="3" maxlength="600" required>'
            f'{escape(current.get("message", ""))}</textarea></label>{enclosure}'
            + _confirm("已核对收件人、信件和附件，允许本人到场后拆信。", "封好留信") + '</details>'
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
                            f'查看随信线索：{escape(clue.title)}</a>')
            opened[task.report_event_id] = f'<article class="list-card"><h3>{stamp}</h3>{_message(letter)}{note}</article>'
        else:
            pending.append(
                f'<form method="post" action="{url}/open-letter" autocomplete="off"><p>{stamp}</p>'
                f'<input type="hidden" name="letter_id" value="{letter.letter_id}">'
                f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
                + _confirm("这封信写给我，由我亲自领取。", "拆开留信")
            )
    if not pending and not opened:
        return "", ""
    recap = recent = ""
    if opened:
        # A player can open an older letter last, even within the same game minute.
        received = [opened[e.event_id] for e in reversed(session.timeline) if e.event_id in opened]
        recap = '<section class="surface" id="my-letters"><h2>我收到的留信</h2>' + "".join(received) + '</section>'
        recent = (f'<details open><summary>已签收 · {len(received)} 封</summary>{received[0]}'
                  f'<a href="{url}/recap#my-letters">回看全部留信</a></details>')
    return ('<section class="surface" id="my-letters"><h2>给我的留信</h2>'
            + "".join(pending) + recent + '</section>', recap)
