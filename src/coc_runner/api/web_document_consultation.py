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
        raise ValueError("请核对摘句、对象和本次操作，勾选确认后再发送。")
    data: dict[str, object] = {
        "actor": actor, "choice": choice, "thread": form.get("thread", ""), "message": form.get("message", ""),
    }
    if "line" in fields:
        line, fragment = form["line"].strip(), form["quote"].strip()
        if bool(line) == bool(fragment):
            raise ValueError("请选原文中的一行，或只粘贴其中一段。两种方式只选一种。")
        if "observed_at" in form and not form["observed_at"]:
            raise ValueError("请选择本人记录的现场时刻。")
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
    label = "摘句求助 · 和队友对照原件"
    if count:
        label = f"摘句求助 · {count} 条等我答复"
    elif visible:
        label = f"摘句求助 · 查看本场问答（{len(visible)}）"
    url = escape(workspace) + "/consultations"
    link = f'<a class="button-link secondary" href="{url}">{label}</a>'
    if observations:
        link += f'<a class="button-link" href="{url}#compare-visits">和队友对照现场记录</a>'
    return link


def _hidden(name: str, value: str | int) -> str:
    return f'<input type="hidden" name="{name}" value="{escape(str(value))}">'


def _control(label: str, button: str, choice: str) -> str:
    return (f'<label class="checkline"><input type="checkbox" name="confirmed" value="true" required> {label}</label>'
            f'<button type="submit" name="choice" value="{choice}" class="button-button secondary">{button}</button>')


def _pick_quote(original: str, observed_at: str = "") -> str:
    lines = []
    for row in original.splitlines():
        line = row.strip()
        if 0 < len(line) <= 120 and line != original.strip():
            lines.append(f'<label class="checkline"><input type="radio" name="line" value="{escape(line)}">'
                         f'<span style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(row)}</span></label>')
        else:
            lines.append(f'<div style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(row)}</div>')
    label = f"我在 {escape(observed_at)} 看到的" if observed_at else "我的原件 · 不含附页"
    return f"""<fieldset style="min-width:0"><legend>{label}</legend>
          {_hidden("observed_at", observed_at) if observed_at else ""}
          {"".join(lines)}
          <label class="checkline"><input type="radio" name="line" value="" checked> 只摘其中几个字</label>
          <input aria-label="短摘句" name="quote" maxlength="120" placeholder="复制一段连续原文，不能发整份">
        </fieldset>"""


def _ask_form(
    original: str, title: str, key: str, targets: dict[str, str], version: int, observed_at: str = "",
) -> str:
    options = "".join(f'<option value="{escape(actor)}">{escape(name)}</option>' for actor, name in targets.items())
    caption = f"{title} · {observed_at}" if observed_at else title
    disclosure = "出示上方记录标注、摘句和问题，先请守秘人核对" if observed_at else "只出示这段原话和我的问题，先请守秘人核对"
    return f"""<details class="list-card"><summary>{escape(caption)}</summary>
      <form class="form-stack" method="post" autocomplete="off">
        {_hidden("expected_state_version", version)}{_hidden("clue_id", key)}
        <label>只问谁<select name="target" style="width:100%" required><option value="">选一名在场队友</option>{options}</select></label>
        {_pick_quote(original, observed_at)}
        <label>想请对方核对什么？<textarea name="message" rows="2" required maxlength="200"
          placeholder="例如：你记得当时下雨了吗？"></textarea></label>
        {_control(disclosure, "申请核对现场记录" if observed_at else "申请出示摘句", "ask")}
      </form></details>"""


def _content(thread: Consultation, *, include_reply: bool) -> str:
    def card(role: str, fragment: str, when: str = "") -> str:
        label = f"{role}所见 · {escape(when)}" if when else f"{role}摘句"
        return (f'<div class="list-card"><strong>{label}</strong>'
                f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(fragment)}</p></div>')

    evidence = card("提问人", thread.passage.quote, thread.passage.observed_at)
    if include_reply and (other := thread.counterquote):
        evidence += card("答复人", other.quote, other.observed_at if isinstance(other, Counterquote) else "")
    return ('<div style="display:grid;gap:.75rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))">'
            + evidence + '</div>'
            + f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">提问：{escape(thread.question)}</p>')


def _comparison_reply(start: str, item: Observation) -> str:
    return (f'<details class="list-card"><summary>用我在 {escape(item.when)} 的记录答复</summary>'
            + start + _pick_quote(item.text, item.when)
            + '<label>我的看法<textarea name="message" maxlength="200" rows="2" required></textarea></label>'
            + _control("仅向提问人出示记录标注、摘句和答复，先请守秘人核对", "提交对照答复", "reply")
            + '</form></details>')


def _original_reply(start: str, key: str, title: str, text: str) -> str:
    return (f'<details class="list-card"><summary>从「{escape(title)}」摘一句回应</summary>'
            + start + _hidden("reply_clue_id", key) + _pick_quote(text)
            + '<label>我的看法<textarea name="message" maxlength="200" rows="2" required '
              'placeholder="两句话能对上吗？你还拿不准什么？"></textarea></label>'
            + _control("只向提问人出示摘句和答复，不附标题和其余原文，先请守秘人核对", "提交原件对照", "reply")
            + '</form></details>')


def _my_thread(
    session: SessionState, actor: str, thread: Consultation, names: dict[str, str], pages: dict[str, ReceivedPage],
    originals: dict[str, str], titles: dict[str, str],
) -> str:
    asking = actor == thread.asker
    title = "我问 " + names[thread.passage.target] if asking else names[thread.asker] + " 问我"
    status = {
        "pending": "守秘人核对中，对方还没看到", "open": "等待队友答复" if asking else "待我答复",
        "answering": "等待队友答复" if asking else "答复待守秘人核对",
        "answered": "已答复", "declined": "本次不作答", "withdrawn": "已撤回，未出示", "rejected": "未获准出示",
    }[thread.status]
    show_reply = thread.status == "answered" or (thread.status == "answering" and not asking)
    body = _content(thread, include_reply=show_reply)
    if show_reply:
        body += f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">答复：{escape(thread.reply)}</p>'
    controls = ""
    if session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        start = ('<form method="post" class="form-stack" autocomplete="off">'
                 + _hidden("expected_state_version", session.state_version) + _hidden("thread", thread.identity))
        for choice in thread.choices(actor, session.keeper_id):
            if choice == "reply":
                if thread.returned_reply:
                    body += '<p>守秘人已退回，原答复未交付。你可以修改后重新提交。</p>'
                if not may_pass(session, thread):
                    controls += "<p>等双方都能当面交流时再答复。</p>"
                    continue
                if thread.passage.observed_at:
                    page = pages.get(thread.passage.clue_id)
                    if page and page.observations:
                        controls += '<p>选择一次自己的观察回应，或只说看法。不会交出其他记录。</p>'
                        controls += "".join(_comparison_reply(start, item) for item in page.observations
                                            if len(item.text.strip()) > 1)
                    controls += "<h4>只说看法，不附记录</h4>"
                elif originals:
                    controls += '<h4>拿我的原件对一对</h4><p>可以选另一份资料，不必交出整条线索。</p>'
                    controls += "".join(_original_reply(start, key, titles[key], text)
                                        for key, text in originals.items() if key in titles and len(text.strip()) > 1)
                    controls += "<h4>只说看法，不附原文</h4>"
                controls += (start + '<label>我的看法<textarea name="message" maxlength="200" rows="3" required>'
                             + escape(thread.returned_reply) + '</textarea></label>'
                             + _control("只回复提问人，仍需守秘人确认", "提交答复", choice) + '</form>')
            else:
                label = {"withdraw": "撤回提问", "retract": "撤回答复", "decline": "这次不作答"}[choice]
                controls += (f'<details><summary>{label}</summary>' + start
                             + _control("我确认" + label, label, choice) + '</form></details>')
    if thread.passage.observed_at:
        title = "现场对照 · " + title
    elif show_reply and thread.counterquote:
        title = "原件对照 · " + title
    anchor = ""
    if can_cite(thread, actor):
        node = map_node_id("comparison", thread.identity)
        url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/investigation-map"
        anchor = f' id="{node}"'
        controls += f'<a class="context-link" href="{escape(url)}?focus={node}#{node}">在调查关系图中查看这组对照</a>'
    return (f'<article class="list-card"{anchor}><h3>{escape(title)}</h3><p class="eyebrow">{status}</p>'
            + body + controls + '</article>')


def _cite_form(session: SessionState, actor: str, thread: Consultation, pending: set[str]) -> str:
    if not can_cite(thread, actor):
        return ""
    if pending:
        if thread.identity in {session.observation_citations.get(key) for key in pending}:
            return '<p class="helper">已将这组对照交给守秘人，正在等待裁定。</p>'
        return '<p class="helper">已有待裁定的行动，处理后可引用这组对照。</p>'
    if not pairing_allowed(session) or active_action_block_reason(session, actor):
        return ""
    url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/action"
    return f"""<details class="list-card"><summary>依据这组对照发起行动</summary>
      <p>只交给守秘人。附上双方已核对的两条摘句和问答，不附整页，不替你判断哪一种解释正确。</p>
      <form method="post" class="form-stack" action="{escape(url)}" autocomplete="off">
        {_hidden("observation_thread", thread.identity)}{_hidden("private_action", "true")}
        {_hidden("expected_state_version", session.state_version)}
        <label>接下来我打算怎么查？<textarea name="action_text" rows="3" required maxlength="1200"
          placeholder="说出你注意到的关联或差异，以及你要怎样验证。"></textarea></label>
        <label class="checkline"><input type="checkbox" name="confirm_comparison" value="true" required>
          确认引用这组对照，私下提交我的行动</label>
        <button class="button-button" type="submit">交给守秘人裁定</button>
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
            label = "现场对照" if thread.passage.observed_at else "原件对照"
            cards[source.action_id] = (
                f'<aside class="list-card"><h4>本次依据 · 私下{label}</h4>'
                f'<p>提问：{escape(names[asker])} · 答复：{escape(names[respondent])}</p>'
                + _content(thread, include_reply=True)
                + f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">答复：{escape(thread.reply)}</p>'
                '<p class="helper">只供本次裁定参考。两人的看法不是已证实的结论，请勿把私密摘句写入公开叙述。</p></aside>'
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
        forms = "<p>需要可摘录的原件，且有能当面交流的真人队友。</p>"
    comparisons = ""
    if any(page.observations for page in pages.values()):
        visits = "".join(_ask_form(item.text, page.title, key, targets, session.state_version, item.when)
                         for key, page in pages.items() for item in page.observations
                         if targets and len(item.text.strip()) > 1)
        comparisons = ('<section class="surface" id="compare-visits"><h2>和队友对照现场记录</h2>'
                       '<p>选一次亲历的记录，只分享标注、摘句和问题。标注包含当时的时间或复核结论与序号。队友可以拿自己的记录回应，也可以不出示。</p>'
                       + (visits or '<p>需有可摘录的记录和能当面交流的队友。</p>') + '</section>')
    return ('<section class="surface" id="my-consultations"><h2>本场问答</h2>'
            + (cards or "<p>暂时没有问答。</p>") + '</section>'
            + comparisons
            + ('<section class="surface"><h2>从我的资料中摘一句</h2>' + forms + '</section>' if forms else ""))


def keeper_consultations(session: SessionState) -> tuple[str, str]:
    pending = [t for t in consultation_history(session).values() if t.status in {"pending", "answering"}]
    if not pending:
        return "", ""
    notice = (f'<aside class="surface"><a href="#keeper-consultations">摘句求助 · {len(pending)} 条待核对</a></aside>')
    names = {p.actor_id: p.display_name for p in session.participants}
    originals = authored_clue_handouts(session.scenario)
    url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/consultations"
    cards = []
    for t in pending:
        asking = t.status == "pending"
        sender, recipient = t.audience if asking else t.audience[::-1]
        if not asking:
            proof = f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">答复：{escape(t.reply)}</p>'
            if isinstance(t.counterquote, OriginalQuote):
                source = escape(originals[t.counterquote.clue_id])
                proof += ('<details><summary>核对答复人的原件（不转发）</summary>'
                          f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{source}</p></details>')
        elif t.passage.observed_at:
            proof = '<p>摘句来自本人的记录。只出示记录标注、摘句和问题。</p>'
        else:
            source = escape(originals[t.passage.clue_id])
            proof = (f'<details><summary>核对整份原件（不转发）</summary>'
                     f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{source}</p></details>')
        submit = ('<button class="button-button" name="choice" value="show">出示摘句和问题</button>' if asking
                  else '<button class="button-button" name="choice" value="relay">转交答复</button>')
        if not may_pass(session, t):
            submit = "<p>暂不可交付，请核对双方是否能当面交流、出示人是否仍持有原件。</p>"
        cancel = ('<button class="button-button secondary" name="choice" value="reject">不出示</button>' if asking
                  else '<button class="button-button secondary" name="choice" value="return">退回答复</button>')
        cards.append(f"""<article class="list-card"><h3>{escape(names[sender])} → {escape(names[recipient])}</h3>
          {_content(t, include_reply=not asking)}{proof}
          <form method="post" class="form-stack" action="{url}">
            {_hidden("expected_state_version", session.state_version)}{_hidden("operator_id", session.keeper_id)}
            {_hidden("thread", t.identity)}
            <label class="checkline"><input type="checkbox" name="confirmed" value="true" required> 已核对对象和文字，仅限两人</label>
            <div class="toolbar">{submit}{cancel}</div>
          </form></article>""")
    return notice, ('<section id="keeper-consultations" class="surface"><h2>摘句求助</h2>'
                    '<p>只传递当面交流的原话。答复是个人看法，不授予线索或译文。</p>' + "".join(cards) + '</section>')
