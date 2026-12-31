from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.document_consultation import (
    Consultation, ConsultationStep, Counterquote, OriginalQuote, consultation_history, consultation_targets, may_pass,
    observation_sources,
)
from coc_runner.domain.document_pairing import pairing_allowed
from coc_runner.domain.investigation_map import map_node_id
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.domain.observation_citation import can_cite
from coc_runner.domain.scenario_handouts import (
    Observation, ReceivedPage, authored_clue_handouts, investigator_originals,
)
from coc_runner.domain.world_time import shown_stamp


async def read_consultation(request: Request, actor: str, *, keeper: bool) -> tuple[ConsultationStep, int]:
    form = await read_handout_fields(request, max_fields=9)
    version = keeper_prompt_version(form)
    choice = form.get("choice", "")
    common = {"choice", "expected_state_version", "confirmed"}
    if keeper:
        common.add("operator_id")
        actor = form.get("operator_id", "")
    fields = {"thread", "message"} if choice == "reply" else {"thread"}
    if choice == "ask":
        fields = {"clue_id", "target", "line", "quote", "message"}
    if choice in {"ask", "reply"} and "observed_at" in form:
        fields.update(("observed_at", "line", "quote"))
    elif choice == "reply" and "reply_clue_id" in form:
        fields.update(("reply_clue_id", "line", "quote"))
    if form.get("confirmed") != "true" or set(form) != common | fields:
        raise ValueError("先选好摘哪一句、问谁。")
    data: dict[str, object] = {
        "actor": actor, "choice": choice, "thread": form.get("thread", ""), "message": form.get("message", ""),
    }
    if "line" in fields:
        line, fragment = form["line"].strip(), form["quote"].strip()
        if bool(line) == bool(fragment):
            raise ValueError("选一行，或者粘贴几个字，不能两样都填。")
        if "observed_at" in form and not form["observed_at"]:
            raise ValueError("请选你自己看到的那一次。")
        if choice == "ask":
            data["passage"] = {"clue_id": form["clue_id"], "target": form["target"], "quote": line or fragment,
                               "observed_at": form.get("observed_at", "")}
        elif "reply_clue_id" in form:
            data["counterquote"] = {"clue_id": form["reply_clue_id"], "quote": line or fragment}
        else:
            data["counterquote"] = {"observed_at": form["observed_at"], "quote": line or fragment}
    return ConsultationStep.model_validate(data), version


def _visible(thread: Consultation, actor: str) -> bool:
    return actor == thread.asker or (
        actor == thread.passage.target and thread.status not in {"pending", "withdrawn", "rejected"}
    )


def consultation_link(session: SessionState, actor: str, workspace: str, *, observations: bool = False) -> str:
    if sum(p.kind == ParticipantKind.HUMAN for p in session.participants) < 2:
        return ""
    visible = [t for t in consultation_history(session).values() if _visible(t, actor)]
    if not visible and not observations and not investigator_originals(session, actor):
        return ""
    count = sum(t.passage.target == actor and t.status == "open" for t in visible)
    label = "拿线索问队友"
    if count:
        label = f"队友问我 · {count} 条等我回答"
    elif visible:
        label = f"和队友的问答 · {len(visible)} 条"
    url = escape(workspace) + "/consultations"
    link = f'<a class="button-link secondary" href="{url}">{label}</a>'
    if observations:
        link += f'<a class="button-link" href="{url}#compare-visits">和队友比比看到的</a>'
    return link


def _hidden(name: str, value: str | int) -> str:
    return f'<input type="hidden" name="{name}" value="{escape(str(value))}">'


def _control(note: str, button: str, choice: str, style: str = "secondary") -> str:
    return ((f'<p class="helper">{note}</p>' if note else "")
            + '<input type="hidden" name="confirmed" value="true" /><div class="toolbar">'
            f'<button type="submit" name="choice" value="{choice}" class="button-button {style}">{button}</button></div>')


def _pick_quote(original: str, observed_at: str = "") -> str:
    lines = []
    for row in original.splitlines():
        line = row.strip()
        if 0 < len(line) <= 120 and line != original.strip():
            lines.append(f'<label class="checkline"><input type="radio" name="line" value="{escape(line)}">'
                         f'<span style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(row)}</span></label>')
        else:
            lines.append(f'<div style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(row)}</div>')
    label = f"我在 {escape(shown_stamp(observed_at))} 看到的" if observed_at else "选一句"
    return f"""<fieldset style="min-width:0"><legend>{label}</legend>
          {_hidden("observed_at", observed_at) if observed_at else ""}
          {"".join(lines)}
          <label class="checkline"><input type="radio" name="line" value="" checked> 只摘几个字</label>
          <input aria-label="摘哪几个字" name="quote" maxlength="120" placeholder="把那几个字粘贴到这里，不能发整份">
        </fieldset>"""


def _ask_form(
    original: str, title: str, key: str, targets: dict[str, str], version: int, observed_at: str = "",
) -> str:
    options = "".join(f'<option value="{escape(actor)}">{escape(name)}</option>' for actor, name in targets.items())
    caption = f"{title} · {shown_stamp(observed_at)}" if observed_at else title
    disclosure = "主持人同意以后，对方才看得到。"
    return f"""<details class="list-card"><summary>{escape(caption)}</summary>
      <form class="form-stack" method="post" autocomplete="off">
        {_hidden("expected_state_version", version)}{_hidden("clue_id", key)}
        <label>问谁<select name="target" style="width:100%" required><option value="">请选一个人</option>{options}</select></label>
        {_pick_quote(original, observed_at)}
        <label>想请对方看什么？<textarea name="message" rows="2" required maxlength="200"
          placeholder="例如：你记得当时下雨了吗？"></textarea></label>
        {_control(disclosure, "问他", "ask")}
      </form></details>"""


def _content(thread: Consultation, *, include_reply: bool) -> str:
    def card(role: str, fragment: str, when: str = "") -> str:
        label = f"{role}看到的 · {escape(shown_stamp(when))}" if when else f"{role}给的一句"
        return (f'<div class="list-card"><strong>{label}</strong>'
                f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(fragment)}</p></div>')

    evidence = card("问的人", thread.passage.quote, thread.passage.observed_at)
    if include_reply and (other := thread.counterquote):
        evidence += card("回答的人", other.quote, other.observed_at if isinstance(other, Counterquote) else "")
    return ('<div style="display:grid;gap:.75rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))">'
            + evidence + '</div>'
            + f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">问：{escape(thread.question)}</p>')


def _comparison_reply(start: str, item: Observation) -> str:
    return (f'<details class="list-card"><summary>用我在 {escape(shown_stamp(item.when))} 看到的回答</summary>'
            + start + _pick_quote(item.text, item.when)
            + '<label>我的看法<textarea name="message" maxlength="200" rows="2" required></textarea></label>'
            + _control("主持人同意以后，对方才看得到。", "回答他", "reply")
            + '</form></details>')


def _original_reply(start: str, key: str, title: str, text: str) -> str:
    return (f'<details class="list-card"><summary>从“{escape(title)}”里摘一句来回答</summary>'
            + start + _hidden("reply_clue_id", key) + _pick_quote(text)
            + '<label>我的看法<textarea name="message" maxlength="200" rows="2" required '
              'placeholder="两句话能对上吗？你还拿不准什么？"></textarea></label>'
            + _control("主持人同意以后，对方才看得到。", "回答他", "reply")
            + '</form></details>')


def _my_thread(
    session: SessionState, actor: str, thread: Consultation, names: dict[str, str], pages: dict[str, ReceivedPage],
    originals: dict[str, str], titles: dict[str, str],
) -> str:
    asking = actor == thread.asker
    title = "我问 " + names[thread.passage.target] if asking else names[thread.asker] + " 问我"
    status = {
        "pending": "主持人在看，对方还没看到", "open": "等队友回答" if asking else "等我回答",
        "answering": "等队友回答" if asking else "回答了，主持人在看",
        "answered": "回答了", "declined": "没有回答", "withdrawn": "收回了，没有给他看", "rejected": "主持人没同意",
    }[thread.status]
    show_reply = thread.status == "answered" or (thread.status == "answering" and not asking)
    body = _content(thread, include_reply=show_reply)
    if show_reply:
        body += f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">回答：{escape(thread.reply)}</p>'
    controls = ""
    if session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        start = ('<form method="post" class="form-stack" autocomplete="off">'
                 + _hidden("expected_state_version", session.state_version) + _hidden("thread", thread.identity))
        for choice in thread.choices(actor, session.keeper_id):
            if choice == "reply":
                if thread.returned_reply:
                    body += '<p>主持人退回了，对方没看到。你可以改了再交。</p>'
                if not may_pass(session, thread):
                    controls += "<p>两个人在一起时才能回答。</p>"
                    continue
                if thread.passage.observed_at:
                    page = pages.get(thread.passage.clue_id)
                    if page and page.observations:
                        controls += '<p>选一次自己看到的来回答，或只说看法。</p>'
                        controls += "".join(_comparison_reply(start, item) for item in page.observations
                                            if len(item.text.strip()) > 1)
                    controls += "<h4>只说看法</h4>"
                elif originals:
                    controls += '<h4>拿我的线索对一对</h4><p>只给他看你选的那一句。</p>'
                    controls += "".join(_original_reply(start, key, titles[key], text)
                                        for key, text in originals.items() if key in titles and len(text.strip()) > 1)
                    controls += "<h4>只说看法</h4>"
                controls += (start + '<label>我的看法<textarea name="message" maxlength="200" rows="3" required>'
                             + escape(thread.returned_reply) + '</textarea></label>'
                             + _control("主持人同意以后，对方才看得到。", "回答他", choice) + '</form>')
            else:
                label = {"withdraw": "不问了", "retract": "收回回答", "decline": "不回答"}[choice]
                controls += start + _control("", label, choice, "ghost") + "</form>"
    if thread.passage.observed_at:
        title = "看到的 · " + title
    elif show_reply and thread.counterquote:
        title = "线索 · " + title
    anchor = ""
    if can_cite(thread, actor):
        node = map_node_id("comparison", thread.identity)
        url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/investigation-map"
        anchor = f' id="{node}"'
        controls += f'<a class="context-link" href="{escape(url)}?focus={node}#{node}">在调查关系图里看</a>'
    return (f'<article class="list-card"{anchor}><h3>{escape(title)}</h3><p class="eyebrow">{status}</p>'
            + body + controls + '</article>')


def _cite_form(session: SessionState, actor: str, thread: Consultation, pending: set[str]) -> str:
    if not can_cite(thread, actor):
        return ""
    if pending:
        if thread.identity in {session.observation_citations.get(key) for key in pending}:
            return '<p class="helper">已经交给主持人了。</p>'
        return '<p class="helper">你已经有一条行动在等结果。</p>'
    if not pairing_allowed(session) or active_action_block_reason(session, actor):
        return ""
    url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/action"
    return f"""<details class="list-card"><summary>接着查下去</summary>
      <p>只交给主持人。</p>
      <form method="post" class="form-stack" action="{escape(url)}" autocomplete="off">
        {_hidden("observation_thread", thread.identity)}{_hidden("private_action", "true")}
        {_hidden("expected_state_version", session.state_version)}
        <label>我打算怎么做？<textarea name="action_text" rows="3" required maxlength="1200"
          placeholder="例如：两个人说的时间不一样，我想去查值班表。"></textarea></label>
        <input type="hidden" name="confirm_comparison" value="true" />
        <button class="button-button" type="submit">交给主持人</button>
      </form></details>"""


def keeper_citations(session: SessionState | None) -> dict[str, str]:
    if not session or not session.observation_citations:
        return {}
    threads = consultation_history(session)
    names = {p.actor_id: p.display_name for p in session.participants}
    cards = {}
    for source in inspect_player_turn(session).source_actions:
        if identity := session.observation_citations.get(source.action_id):
            thread = threads[identity]
            asker, respondent = thread.audience
            label = "看到的" if thread.passage.observed_at else "线索"
            cards[source.action_id] = (
                f'<aside class="list-card"><h4>两人私下比过{label}</h4>'
                f'<p>{escape(names[asker])}问，{escape(names[respondent])}答</p>'
                + _content(thread, include_reply=True)
                + f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">回答：{escape(thread.reply)}</p>'
                '<p class="helper">只有他们两人知道，别写进全桌的叙述。</p></aside>'
            )
    return cards


def render_consultations(session: SessionState, actor: str) -> str:
    names = {p.actor_id: p.display_name for p in session.participants}
    threads = [t for t in reversed(consultation_history(session).values()) if _visible(t, actor)]
    threads.sort(key=lambda t: not (t.status == "open" and actor == t.passage.target))
    pages = observation_sources(session, actor)
    sources = investigator_originals(session, actor)
    titles = {c.clue_id: c.title for c in session.scenario.clues}
    pending = {a.action_id for a in inspect_player_turn(session).source_actions if a.actor_id == actor}
    cards = "".join(
        f'<div id="{escape(t.identity)}">' + _my_thread(session, actor, t, names, pages, sources, titles)
        + _cite_form(session, actor, t, pending) + '</div>' for t in threads
    )
    targets = consultation_targets(session, actor)
    forms = "".join(_ask_form(text, titles[key], key, targets, session.state_version)
                    for key, text in sources.items() if targets and key in titles and len(text.strip()) > 1)
    if sources and not forms:
        forms = "<p>要和队友在一起，才能拿东西给他看。</p>"
    comparisons = ""
    if any(page.observations for page in pages.values()):
        visits = "".join(_ask_form(item.text, page.title, key, targets, session.state_version, item.when)
                         for key, page in pages.items() for item in page.observations
                         if targets and len(item.text.strip()) > 1)
        comparisons = ('<section class="surface" id="compare-visits"><h2>和队友比比看到的</h2>'
                       '<p>选一次你亲眼看到的，写下想问的话。队友可以拿自己看到的来回答，也可以不说。</p>'
                       + (visits or '<p>要和队友在一起，才能比。</p>') + '</section>')
    return ('<section class="surface" id="my-consultations"><h2>和队友的问答</h2>'
            + (cards or "<p>还没有问过。</p>") + '</section>'
            + comparisons
            + ('<section class="surface"><h2>拿一句线索去问</h2>' + forms + '</section>' if forms else ""))


def keeper_consultations(session: SessionState) -> tuple[str, str]:
    pending = [t for t in consultation_history(session).values() if t.status in {"pending", "answering"}]
    if not pending:
        return "", ""
    notice = (f'<aside class="surface"><a href="#keeper-consultations">玩家互相问 · {len(pending)} 条等你看</a></aside>')
    names = {p.actor_id: p.display_name for p in session.participants}
    originals = authored_clue_handouts(session.scenario)
    url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/consultations"
    cards = []
    for t in pending:
        asking = t.status == "pending"
        sender, recipient = t.audience if asking else t.audience[::-1]
        if not asking:
            proof = f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">回答：{escape(t.reply)}</p>'
            if isinstance(t.counterquote, OriginalQuote):
                source = escape(originals[t.counterquote.clue_id])
                proof += ('<details><summary>看这句话出自哪里（只有你看得到）</summary>'
                          f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{source}</p></details>')
        elif t.passage.observed_at:
            proof = '<p>这是他自己看到的，对方只会看到这一句和问题。</p>'
        else:
            source = escape(originals[t.passage.clue_id])
            proof = (f'<details><summary>看整份线索（只有你看得到）</summary>'
                     f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{source}</p></details>')
        submit = ('<button class="button-button" name="choice" value="show">给他看</button>' if asking
                  else '<button class="button-button" name="choice" value="relay">转给他</button>')
        if not may_pass(session, t):
            submit = "<p>现在给不了。两人要在一起，东西也要在手上。</p>"
        cancel = ('<button class="button-button secondary" name="choice" value="reject">不给看</button>' if asking
                  else '<button class="button-button secondary" name="choice" value="return">退回去</button>')
        cards.append(f"""<article class="list-card"><h3>{escape(names[sender])} → {escape(names[recipient])}</h3>
          {_content(t, include_reply=not asking)}{proof}
          <form method="post" class="form-stack" action="{url}">
            {_hidden("expected_state_version", session.state_version)}{_hidden("operator_id", session.keeper_id)}
            {_hidden("thread", t.identity)}
            <input type="hidden" name="confirmed" value="true" />
            <div class="toolbar">{submit}{cancel}</div>
          </form></article>""")
    return notice, ('<section id="keeper-consultations" class="surface"><h2>玩家互相问</h2>'
                    '<p>你同意以后，对方才看得到这句话。不会给出整条线索。</p>' + "".join(cards) + '</section>')
