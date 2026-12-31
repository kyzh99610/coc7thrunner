"""When the table is stuck: what is still to be found, where, and one Idea roll to get there."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_keeper_page import render_keeper_entry
from coc_runner.api.web_roll_form import investigator_names, investigator_scores
from coc_runner.application.local_llm_service import TableIdea
from coc_runner.domain.loose_ends import Lead, leads, quiet_declarations, seems_stuck
from coc_runner.domain.models import ClueProgressState, SessionState

ANCHOR = "keeper-loose-ends"


def _lead(lead: Lead, names: Mapping[str, str]) -> str:
    clue = lead.clue
    ways = "".join(f"<li>{escape(path)}</li>" for path in clue.alternate_paths)
    where = "、".join(lead.places) or ("、".join(lead.closed_places) + "（还没开放）" if lead.closed_places else "没有指定地点")
    known = f'<p>{escape("、".join(names.get(actor, actor) for actor in lead.known_to))}已经知道了，还没告诉别人。</p>' if lead.known_to else ""
    tags = ('<span class="tag warn">核心</span>' if clue.core_clue_flag else "") + (
        '<span class="tag">知道一部分</span>' if clue.status == ClueProgressState.PARTIALLY_UNDERSTOOD else "")
    return render_keeper_entry(
        clue.title, f'''<p>{escape(clue.text)}</p>{known}
          {f'<p><strong>没查出来也能这样给：</strong>{escape(clue.fail_forward_text)}</p>' if clue.fail_forward_text and not lead.known_to else ""}
          {f'<p>还能这样找到：</p><ul class="meta-list">{ways}</ul>' if ways and not lead.known_to else ""}''',
        summary=where, tags=tags, data={"lead": clue.clue_id})


def _idea_roll(session: SessionState, snapshot: Mapping[str, Any]) -> str:
    """One roll by the sharpest mind present. Either way the clue arrives; the roll decides what it costs."""
    candidates = (snapshot.get("player_turn_status") or {}).get("check_call_candidates") or {}
    names = investigator_names(snapshot)
    minds = {actor: investigator_scores(snapshot, actor).get("attribute:intelligence", 0)
             for actor, reason in candidates.items() if not reason}
    free = sorted(minds, key=lambda actor: -minds[actor])
    if not free:
        return ""
    options = "".join(
        f'<option value="{escape(actor, quote=True)}">{escape(names.get(actor, actor))}'
        f'（智力 {minds[actor]}）</option>' for actor in free)
    return f'''<form class="list-card form-stack" id="keeper-idea-roll" method="post"
        action="/app/sessions/{quote(session.session_id, safe="")}/keeper/check-calls">
      <h4>掷一次灵感</h4>
      <p class="helper">过没过都把线索给他们。过了，是自己想起来的；没过，也找到了，只是一头撞进麻烦里。</p>
      <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}">
      <input type="hidden" name="expected_state_version" value="{session.state_version}">
      <input type="hidden" name="check_selection" value="attribute:intelligence">
      <input type="hidden" name="dice_modifier" value="normal">
      <div class="field-grid"><label>谁来掷<select name="call_actor">{options}</select></label>
        <label>这条线索你提过吗<select name="difficulty"><option value="regular">没提过，或者很久以前（常规）</option>
          <option value="hard">提过一次，没强调（困难）</option><option value="extreme">说过好几次（极难）</option></select></label></div>
      <label>告诉玩家为什么掷<input name="reason" maxlength="300" value="总觉得漏掉了什么。"></label>
      <button class="button-button" type="submit">请掷灵感</button></form>'''


def _ideas(session: SessionState, ideas: Sequence[TableIdea]) -> str:
    """Asked for, read by the Keeper alone, and gone once the table moves on."""
    cards = "".join(
        f'<li>{escape(idea.happens)}' + "".join(f'<br><span class="helper">{label}{escape(text)}</span>' for label, text in (
            ("引向：", idea.leads_to), ("要掷的话：", idea.roll)) if text) + "</li>" for idea in ideas)
    return f'''<form class="list-card form-stack" id="keeper-table-ideas" method="post"
        action="/app/sessions/{quote(session.session_id, safe="")}/keeper/table-ideas">
      <h4>请本地 AI 出主意</h4>
      {f'<ul class="meta-list">{cards}</ul><p class="helper">只有你看得到。合用就拿去改，不合用就不管。</p>' if cards else
       '<p class="helper">它会读这里的地点、人物和没找到的线索，想两三件接下来能发生的事，只给你看。</p>'}
      <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}">
      <button class="button-button secondary" type="submit">{"换几个主意" if cards else "想几个主意"}</button></form>'''


def render_loose_ends(
    session: SessionState, snapshot: Mapping[str, Any], *, ideas: Sequence[TableIdea] | None = None,
) -> tuple[str, str]:
    """The line under "don't forget" and the drawer itself. `ideas` is None when there is no local model to ask."""
    if session.status not in {"active", "paused"}:
        return "", ""
    found, tried, stuck = leads(session), quiet_declarations(session), seems_stuck(session)
    names = investigator_names(snapshot)
    groups = (
        ("这里就能找到", [lead for lead in found if lead.here and not lead.known_to]),
        ("要去别的地方", [lead for lead in found if not lead.here and lead.places and not lead.known_to]),
        ("地点还没开放", [lead for lead in found if not lead.here and not lead.places and not lead.known_to]),
        ("有人知道，还没说", [lead for lead in found if lead.known_to]),
    )
    lists = "".join(f'<h4>{title}</h4>{"".join(_lead(lead, names) for lead in group)}' for title, group in groups if group)
    if not lists:
        return "", ""
    notice = (f'<p>大家试了 {tried} 次，还没有新发现。<a href="#{ANCHOR}">推一把</a></p>' if stuck else "")
    body = ((f'<p class="helper">上次有进展之后，玩家又试了 {tried} 次。</p>' if tried else "") + lists
            + ((_idea_roll(session, snapshot) + (_ideas(session, ideas) if ideas is not None else ""))
               if session.status == "active" else ""))
    return notice, body
