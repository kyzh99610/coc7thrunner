from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.api.web_clue_reference import render_keeper_clue_review
from coc_runner.api.web_npc_investigation import briefing_options
from coc_runner.api.web_npc_recognition import LABELS as RECOGNITION_LABELS, personal_gaps, reminder_cards
from coc_runner.api.web_npc_encounters import encounter_cards, encounter_label
from coc_runner.domain.npc_encounters import encounter_history, reunion_candidate
from coc_runner.domain.clue_action_reference import ClueActionReference, read_clue_reference
from coc_runner.domain.npc_investigation import investigation_briefing
from coc_runner.domain.models import SessionState
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.npc_approach import ApproachCue
from coc_runner.domain.npc_favor import favor_blocker
from coc_runner.domain.npc_pledge import answered_invitation, referenced_pledge
from coc_runner.domain.npc_recognition import forgot_listener, recognition_gaps, reminder_matches
from coc_runner.domain.npc_dialogue import npc_dialogue_witnesses, private_listeners
from coc_runner.domain.npc_conversation import (
    KIND_LABELS, PLEDGE_LABELS, STATUS_LABELS, NpcConversationRecord, VisibleNpcConversation,
    allowed_conversation_statuses, npc_conversation_reference_payload,
)


def render_pledge_selector(npcs: list[dict[str, Any]]) -> str:
    choices = ''.join(
        f'<option value="{escape(npc["npc_id"])}">{escape(npc["name"])}</option>'
        for npc in npcs if npc.get("known_to_investigators") and npc.get("present_in_scene") and npc.get("name")
    )
    if not choices:
        return ""
    return (
        '<details><summary>私下拜托某人帮忙查一件事</summary>'
        '<label>拜托谁<select name="favor_to_npc_id" aria-label="私下拜托谁">'
        '<option value="">不拜托</option>' + choices + '</select></label>'
        '<p class="helper">要查什么写在行动里。对方可以拒绝，只有你和主持人知道。</p></details>'
        '<details><summary>私下答应某人一件事</summary><label>答应谁'
        '<select name="pledge_to_npc_id"><option value="">不答应</option>' + choices + '</select></label>'
        '<p class="helper">答应什么写在行动里。只有你和主持人知道。</p></details>'
    )


def render_personal_pledges(session: SessionState) -> str:
    names = {actor.actor_id: actor.display_name for actor in session.participants}
    rows = ''.join(
        f'<li><a href="#npc-conversation-{escape(r.record_id)}">{escape(names[r.heard_by_actor_ids[0]])}'
        f' 对 {escape(r.npc_name)} · {PLEDGE_LABELS[r.status]}</a>：{escape(r.pledged_words)}'
        f' · 回应：{escape(r.follow_ups[-1].note if r.follow_ups else r.text)}</li>'
        for r in session.npc_conversations if r.pledged_words and r.heard_by_actor_ids[0] in names
    )
    return ('<details data-ending-pledges style="overflow-wrap:anywhere"><summary>写个人尾声前，回看约定</summary>'
            '<ul>' + rows + '</ul></details>') if rows else ''


def _conversation_body(record: NpcConversationRecord | VisibleNpcConversation) -> str:
    if record.encounter:
        return (f'<p><strong>当时 · {escape(encounter_label(record))}</strong></p>'
                f'<blockquote style="overflow-wrap:anywhere">{escape(record.text)}</blockquote>')
    if record.recognition:
        label = RECOGNITION_LABELS[record.recognition.kind]
        if isinstance(record, NpcConversationRecord):
            label = {"forgot_you": "人物没认出调查员", "unfamiliar": "调查员一时没认出人物"}.get(record.recognition.kind, label)
        return (f'<p><strong>{escape(record.npc_name)} · {label}</strong></p>'
                f'<blockquote style="overflow-wrap:anywhere">{escape(record.text)}</blockquote>')
    if record.pledged_words or record.pledge_outcome:
        label = PLEDGE_LABELS[record.pledge_outcome or record.status]
        return (
            f'<div style="overflow-wrap:anywhere"><strong>{escape(record.npc_name)} · 私约</strong>'
            f' <span class="tag">{label}</span>'
            + (f'<p>本人承诺：{escape(record.pledged_words)}</p>' if record.pledged_words else '')
            + f'<blockquote>{escape(record.text)}</blockquote></div>'
        )
    notes = (
        [item.note for item in record.follow_ups]
        if isinstance(record, NpcConversationRecord) else record.follow_up_notes
    )
    follow_ups = "".join(f"<li>{escape(note)}</li>" for note in notes)
    origin = {"in_person": "当面回报", "remote": "远程回报", "rendezvous": "同伴赶来碰面", "visit": "同伴主动邀谈"}
    source = f' · {origin[record.report_delivery]}' if record.report_delivery else ""
    return (
        f'<p><strong>{escape(record.npc_name)} · {KIND_LABELS[record.kind]}{source}</strong>'
        f' <span class="tag">{STATUS_LABELS[record.status]}</span></p>'
        f'<blockquote>{escape(record.text)}</blockquote>'
        + (f'<p class="meta-line">队友 {escape(record.relayed_by)} 转述，非亲耳证言。</p>'
           if isinstance(record, VisibleNpcConversation) and record.relayed_by else "")
        + (f'<details><summary>追问和核实（{len(notes)}）</summary><ol>{follow_ups}</ol></details>' if notes else "")
    )


def _conversation_connections(
    record: NpcConversationRecord | VisibleNpcConversation,
    known: dict[str, NpcConversationRecord] | dict[str, VisibleNpcConversation],
) -> str:
    links: list[str] = []
    parent = known.get(record.reply_to_record_id or "")
    if parent is not None:
        links.append(
            '<div class="npc-conversation-previous"><p class="meta-line">接续追问 · 回应的旧证言</p>'
            f'<blockquote>{escape(parent.text)}</blockquote>'
            f'<a href="#npc-conversation-{escape(parent.record_id, quote=True)}">回看原记录</a></div>'
        )
    children = [item for item in known.values() if item.reply_to_record_id == record.record_id]
    if children:
        links.append('<nav aria-label="这段对话的后续回答"><p class="meta-line">后续回答</p><ul>' + ''.join(
            f'<li><a href="#npc-conversation-{escape(item.record_id, quote=True)}">{escape(item.text[:80])}</a></li>'
            for item in children
        ) + '</ul></nav>')
    return ''.join(links)


def _promise_selector(
    snapshot: dict[str, Any], *, speakers: set[str] | None = None, invitation: NpcConversationRecord | None = None,
) -> str:
    scenario = snapshot.get("scenario") or {}
    names = {npc["npc_id"]: npc["name"] for npc in scenario.get("npcs") or []}
    linked = {r.get("investigation_plan_id") for r in snapshot.get("npc_conversations") or []}
    options = "".join(
        f'<option value="{escape(plan["plan_id"], quote=True)}">{escape(names[plan["npc_id"]])} · '
        f'{escape(plan["title"])}</option>'
        for plan in scenario.get("npc_investigation_plans") or []
        if plan.get("requires_witnessed_promise") and plan["plan_id"] not in linked
        and (not (plan.get("approach") or {}).get("requires_kept_pledge")
             or invitation and invitation.approach_plan_id == plan["plan_id"])
        and (speakers is None or plan["npc_id"] in speakers)
    )
    if not options:
        return ""
    return (
        '<label>当面答应的查访（只有主持人看得到）<select name="investigation_plan_id">'
        f'<option value="">和查访无关</option>{options}</select></label>'
        '<p class="helper">他真的答应了才选「约定」。在场的人只听到原话。之后要另外开始查访。</p>'
    )


def private_listener_choices(session: SessionState) -> dict[str, list[str]]:
    return {npc.npc_id: listeners for npc in session.scenario.npcs
            if (listeners := private_listeners(session, npc.npc_id))}


def render_npc_approaches(session: SessionState, cues: list[ApproachCue]) -> str:
    if not cues:
        return ""
    names = {p.actor_id: p.display_name for p in session.participants}
    speakers = {npc.npc_id: npc.name for npc in session.scenario.npcs}
    places = {s.scene_id: s.title for s in session.scenario.scenes}
    cards: list[str] = []
    for cue in cues:
        plan = cue.plan
        draft = plan.approach
        if not draft:
            continue
        listener = escape(names[cue.listener_id])
        heading = (f'<strong>{escape(speakers[plan.npc_id])} 想单独找 {listener} 谈</strong>'
                   f' · {escape(places[plan.scene_id])} · {escape(plan.title)}')
        if plan.personal_invitation:
            heading += f'<br>{listener} 守住了和他的约定。要不要回报，你来决定。'
        if not cue.ready:
            blockers = []
            if cue.needs_clock:
                blockers.append('<a href="#keeper-world-time">先设好剧情时间，再按剧本等候</a>')
            if cue.waiting_minutes:
                blockers.append(f'还要等 {cue.waiting_minutes} 个游戏分钟。'
                                '<a href="#keeper-world-time">查看时间和推进计划</a>')
            if cue.needs_stance:
                blockers.append(f"他对这位调查员的态度要是「{escape(draft.personal_stance or '')}」")
            cards.append(f'<p>{heading}<br>{"；".join(blockers)}</p>')
            continue
        cards.append(f"""
          <form class="form-stack" data-npc-approach method="post"
                action="/app/sessions/{escape(session.session_id)}/keeper/npc-conversations">
            <input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">
            <input type="hidden" name="expected_state_version" value="{session.state_version}">
            <input type="hidden" name="npc_id" value="{escape(plan.npc_id)}">
            <input type="hidden" name="private_listener_id" value="{escape(cue.listener_id)}">
            <input type="hidden" name="approach_plan_id" value="{escape(plan.plan_id)}">
            <input type="hidden" name="kind" value="statement">
            <p class="helper">给主持人参考：{escape(plan.assignment)}</p>
            <label>{heading}<textarea name="text" maxlength="600" rows="3" required>{escape(draft.line)}</textarea></label>
            <input type="hidden" name="record_confirmed" value="true" />
            <button class="button-button secondary" type="submit">单独对 {listener} 说</button>
          </form>""")
    return (
        '<details class="surface" id="keeper-npc-approaches">'
        f'<summary>人物主动搭话 · {sum(c.ready for c in cues)} 个机会可用</summary>'
        '<p>每次查访只能找一个人说，也可以先不说。对方开口不等于答应，'
        '</p>' + "".join(cards) + '</details>'
    )


def _listener_selector(snapshot: dict[str, Any]) -> str:
    available = snapshot.get("private_listener_choices") or {}
    if not available:
        return ""
    names = {npc["npc_id"]: npc["name"] for npc in snapshot["scenario"]["npcs"]}
    options = []
    for actor in snapshot["participants"]:
        known = [names[key] for key, actors in available.items() if actor["actor_id"] in actors]
        if known:
            options.append(f'<option value="{escape(actor["actor_id"])}">{escape(actor["display_name"])}'
                           f'（可与{escape("、".join(known))}交谈）</option>')
    return ('<label>只跟一人说（可选）<select name="private_listener_id"><option value="">不指定</option>'
            + "".join(options) + '</select></label>'
            '<p class="helper">选了一个人，就只有他和主持人能看到。</p>')


def render_keeper_npc_conversations(session_id: str, snapshot: dict[str, Any]) -> str:
    records = [NpcConversationRecord.model_validate(item) for item in snapshot.get("npc_conversations") or []]
    known = {record.record_id: record for record in records}
    active = snapshot.get("status") in {"active", "paused"}
    version = int(snapshot.get("state_version") or 0)
    operator_id = str(snapshot.get("keeper_id") or "")
    identity_fields = (
        f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{version}" />'
    )
    npc_options = "".join(
        f'<option value="{escape(str(npc["npc_id"]), quote=True)}">{escape(str(npc["name"]))}</option>'
        for npc in (snapshot.get("scenario") or {}).get("npcs") or []
    )
    creation_form = ""
    if active and npc_options:
        creation_form = f"""
          <details id="keeper-record-npc-conversation"><summary>记录证言或约定</summary>
            <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npc-conversations">
              {identity_fields}
              <label>人物<select name="npc_id" aria-label="人物" required>{npc_options}</select></label>
              <label>类型<select name="kind" aria-label="类型"><option value="statement">证言（还没核实）</option><option value="promise">约定（以后再问有没有做到）</option></select></label>
              <label>人物原话 / 约定内容<textarea name="text" maxlength="600" rows="3" required></textarea></label>
              {_promise_selector(snapshot)}
              {_listener_selector(snapshot)}
              <label class="checkbox-row"><input type="checkbox" name="publish_to_witnesses" value="true" /> 让这里认识他的调查员听到（不勾选就只有主持人看得到）</label>
              <input type="hidden" name="record_confirmed" value="true" />
              <button class="button-button secondary" type="submit">确认记录对话</button>
            </form>
          </details>
        """
    names = {str(actor["actor_id"]): str(actor["display_name"]) for actor in snapshot.get("participants") or []}
    plans = {plan["plan_id"]: plan["title"]
             for plan in (snapshot.get("scenario") or {}).get("npc_investigation_plans") or []}
    replies = {row.reply_to_record_id for row in records if row.investigation_plan_id}
    cards: list[str] = []
    clues = {row["clue_id"]: row["title"] for row in (snapshot.get("scenario") or {}).get("clues") or []}
    for record in reversed(records):
        witnesses = "、".join(names[actor_id] for actor_id in record.heard_by_actor_ids if actor_id in names)
        audience = f"原听众：{witnesses}" if witnesses else "只有主持人看得到（当时听到的人都不在）"
        follow_up_form = ""
        if active and not (record.is_pledge_exchange or record.recognition or record.encounter):
            status_options = "".join(
                f'<option value="{status.value}" {"selected" if status == record.status else ""}>{STATUS_LABELS[status]}</option>'
                for status in allowed_conversation_statuses(record.kind)
            )
            follow_up_form = f"""
              <details><summary>追问 / 更新核实结果</summary>
                <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npc-conversations/{escape(record.record_id)}/follow-up">
                  {identity_fields}
                  <label>跟进状态<select name="status" aria-label="跟进状态">{status_options}</select></label>
                  <label>依据，或怎么处理的<textarea name="note" maxlength="600" rows="2" required></textarea></label>
                  <input type="hidden" name="follow_up_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">确认对话跟进</button>
                </form>
              </details>
            """
        provenance = "上一场记录" if record.source_session_id != session_id else "本场记录"
        if record.pledged_words and record.status == "open":
            follow_up_form = '<p class="helper">等玩家提起这个约定，再在上面回答里决定。</p>'
        if record.private_address:
            provenance = "单独交谈"
        assignment = ""
        if record.pledge_outcome == "fulfilled" and snapshot.get("npc_approach_html"):
            assignment = '<p><a href="#keeper-npc-approaches">看谁想来搭话</a>，对方还没答应。</p>'
        if record.approach_plan_id in plans and record.record_id not in replies:
            assignment = (f'<p>只有主持人看得到 · {escape(plans[record.approach_plan_id])}：'
                          f'「{escape(witnesses)}」可引用原话私下回应，也可以不接。还没记录查访。</p>')
        if record.investigation_plan_id in plans:
            provenance = "本场约定"
            assignment = (
                f'<p>只给主持人看：<a href="#keeper-npc-investigation">查访 · {escape(plans[record.investigation_plan_id])}</a>。他改口的话，结束这条约定，查访会暂停。</p>'
            )
        if record.briefed_clue_id:
            title = "」「".join(escape(clues[key]) for key in record.briefed_clue_ids)
            assignment += (f'<p>只有主持人看得到 · {escape(witnesses)} 向 {escape(record.npc_name)} 出示了「{title}」。'
                           '这是当时给他看的样子，不代表他相信或愿意帮忙。</p>')
        share_cards: list[str] = []
        for share in reversed(record.shares):
            targets = "、".join(names.get(actor_id, actor_id) for actor_id in share.target_actor_ids)
            decision_label = {"pending": "等主持人确认", "approved": "已批准转述", "rejected": "未批准"}[share.decision]
            decision_form = ""
            if active and share.decision == "pending":
                decision_form = f"""
                  <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npc-conversations/{escape(record.record_id)}/shares/{escape(share.share_id)}/decision">
                    {identity_fields}
                    <input type="hidden" name="decision_confirmed" value="true" />
                    <div class="toolbar"><button class="button-button secondary" type="submit" name="decision" value="approve">批准转述</button>
                    <button class="button-button ghost" type="submit" name="decision" value="reject">不批准转述</button></div>
                  </form>
                """
            share_cards.append(
                f'<article class="list-card npc-conversation-share" data-share-id="{escape(share.share_id, quote=True)}">'
                f'<h4>{escape(share.source_actor_name)} → {escape(targets)}</h4><p>{decision_label}</p>'
                f'{_conversation_body(share.snapshot)}<p class="helper">这是提出时的内容，后来改了也不会显示。</p>{decision_form}</article>'
            )
        cards.append(
            f'<article class="list-card" id="npc-conversation-{escape(record.record_id, quote=True)}" data-conversation-id="{escape(record.record_id, quote=True)}">'
            f'{_conversation_body(record)}<p class="meta-line">{provenance} · {escape(audience)}</p>'
            f'{assignment}{_conversation_connections(record, known)}'
            f'{follow_up_form}{"".join(share_cards)}</article>'
        )
    return f"""
      <article id="keeper-npc-conversations" class="list-card">
        <p class="helper">记住谁说过什么、答应过什么。只有当时在场的玩家能翻到，下一场也还在。</p>
        {render_keeper_npc_dialogue(session_id, snapshot)}
        {snapshot.get("encounter_controls", "")}
        {snapshot.get("recognition_controls", "")}
        {creation_form}
        <div class="card-list">{''.join(cards) or '<p class="empty">还没有记录的人物对话。</p>'}</div>
      </article>
    """


def _briefing_hints(session: SessionState, quote: ClueActionReference) -> str:
    if not quote.show_to:
        return ""
    supplied = {item.clue_id for item in quote.materials}
    titles = {clue.clue_id: clue.title for clue in session.scenario.clues}
    started = {task.source_plan_id for task in session.npc_investigations}
    hints = []
    for plan in session.scenario.npc_investigation_plans:
        if (plan.npc_id != quote.show_to.npc_id or plan.plan_id in started
                or not any(supplied.intersection(path) for path in plan.briefing_paths)):
            continue
        prior = investigation_briefing(plan, session.npc_conversations)
        remaining = prior.missing_after(supplied)
        status = "材料都看过了" if prior.record_ids else (
            "看过的话，还差：" + briefing_options(remaining, titles) if remaining else "看过的话，材料就齐了"
        )
        line = plan.guarded_reply if remaining else plan.ready_reply
        suggestion = (
            f'<blockquote style="margin-inline:0;overflow-wrap:anywhere;white-space:pre-wrap">{escape(line)}</blockquote>'
            '<button type="button" class="button-button secondary" data-use-npc-reply>填入回答，继续编辑</button>'
            '<p class="helper" role="status"></p>'
        ) if line else ""
        hints.append(f'<aside class="list-card" data-briefing-hint><strong>{escape(plan.title)}</strong>'
                     f'<p>{status}。</p>{suggestion}</aside>')
    return "".join(hints)


def _favor_selector(session: SessionState, actor: str, npc: str, quote: ClueActionReference | None) -> str:
    offered = {c.clue_id for c in quote.materials} if quote and quote.show_to else set()
    options = ['<label class="checkbox-row"><input type="radio" name="favor_plan_id" value="" checked>'
               '<span>只答话，先不答应</span></label>']
    notes = []
    for plan in session.scenario.npc_investigation_plans:
        if plan.npc_id != npc:
            continue
        reason = favor_blocker(session, plan, actor, offered)
        title = escape(plan.title)
        if reason:
            notes.append(f'<li>{title}：{escape(reason)}</li>')
            continue
        needs = investigation_briefing(plan, session.npc_conversations).missing
        hint = '（需确认看过材料）' if needs else ''
        options.append(f'<label class="checkbox-row"><input type="radio" name="favor_plan_id" value="{escape(plan.plan_id)}">'
                       f'<span>答应优先查：{title}{hint}</span></label>')
    blocked = f'<ul>{"".join(notes)}</ul>' if notes else ''
    if len(options) == 1 and not notes:
        blocked = '<p>没有预设查访。可先答话，再由主持人另行安排。</p>'
    return (
        '<fieldset style="min-width:0;margin:0;padding:.65rem;overflow-wrap:anywhere">'
        '<legend>接不接这件事？</legend>' + "".join(options) + '</fieldset>' + blocked
        + '<p class="helper">答应后会记下约定，但不会马上出发。对方只听到你的回答。</p>'
    )


def render_keeper_npc_dialogue(session_id: str, snapshot: dict[str, Any]) -> str:
    if snapshot.get("status") not in {"active", "paused"} or not snapshot.get("authoritative_actions"):
        return ""
    session = SessionState.model_validate(snapshot)
    batch = inspect_player_turn(session)
    gaps = recognition_gaps(session)
    names = {actor.actor_id: actor.display_name for actor in session.participants}
    cards: list[str] = []
    for source in batch.source_actions:
        quote = read_clue_reference(source.structured_action)
        showing = quote.show_to if quote else None
        options: list[str] = []
        eligible_npc_ids: set[str] = set()
        reminders: list[str] = []
        offer = source.structured_action.get("pledge_to")
        favor = source.structured_action.get("favor_to")
        prior = referenced_pledge(session, source)
        invitation = answered_invitation(session, source, investigator_scene(session, source.actor_id).scene_id)
        referenced_npc = (source.structured_action.get("npc_conversation_reference") or {}).get("npc_id")
        related = gaps.get((referenced_npc, source.actor_id))
        if forgot_listener(related):
            invitation = None
        for npc in session.scenario.npcs:
            try:
                witnesses = npc_dialogue_witnesses(session, source, npc.npc_id)
            except ValueError:
                continue
            label = f'{npc.name}（听众：{"、".join(names[actor] for actor in witnesses)}）'
            eligible_npc_ids.add(npc.npc_id)
            gap = gaps.get((npc.npc_id, source.actor_id))
            if gap:
                status = "他没认出这位调查员，旧交情用不上" if forgot_listener(gap) else "调查员一时没认出人物"
                reminders.append(f'<li>{escape(npc.name)} · {status}：{escape(gap.text)}</li>')
            personal = snapshot.get("personal_npc_attitudes", {}).get(npc.npc_id, {}).get(source.actor_id)
            if personal:
                reminders.append(f'<li>{escape(npc.name)} 对 {escape(names[source.actor_id])}：{escape(personal)}</li>')
            for record in session.npc_conversations:
                if (record.pledged_words and record.npc_id == npc.npc_id and record.npc_name == npc.name
                        and record.heard_by_actor_ids == [source.actor_id]):
                    reminders.append(
                        f'<li>向 {escape(npc.name)} 的私约 · {PLEDGE_LABELS[record.status]}：'
                        f'{escape(record.pledged_words)}。上次答复：'
                        f'{escape(record.follow_ups[-1].note if record.follow_ups else record.text)}</li>'
                    )
            options.append(f'<option value="{escape(npc.npc_id, quote=True)}" {"selected" if npc.npc_id == referenced_npc else ""}>{escape(label)}</option>')
        if not options:
            if favor:
                cards.append(f'<p>{escape(names[source.actor_id])} 托付的人现在没法回应。先到原来的地方会合，或换个办法。</p>')
            elif offer or prior:
                cards.append(f'<p>{escape(names[source.actor_id])} 约好的人现在没法回应。先会合，或换个办法。</p>')
            elif showing:
                cards.append(f'<p>{escape(names[source.actor_id])} 想给 {escape(showing.name)} 看材料，但两人不在一起。先让他们见面，或换一种方式处理。</p>')
            continue
        if showing:
            referenced_npc = showing.npc_id
        if referenced_npc not in eligible_npc_ids and (len(options) > 1 or referenced_npc is not None):
            options.insert(0, '<option value="" selected>请选择实际回应的人物</option>')
        if source.action_id in batch.pending_draft_source_ids:
            response_form = '<p class="helper">这条行动有一份草稿还没处理，先采用或退回。</p>'
        else:
            show_control = ""
            if showing and quote:
                titles = "」「".join(escape(item.title) for item in quote.materials)
                show_control = (
                    render_keeper_clue_review(source.structured_action, session)
                    + '<label class="checkbox-row"><input type="checkbox" name="clue_seen" value="true" /> '
                    f'确认 {escape(showing.name)} 看过「{titles}」'
                    '（不勾选则只记回答，不视为看过）</label>'
                    + _briefing_hints(session, quote)
                )
            reminder = (
                '<aside class="helper" style="overflow-wrap:anywhere">关于他们的交情<ul>'
                + "".join(reminders) + '</ul></aside>'
            ) if reminders else ""
            stance = ""
            kinds = '<option value="statement">证言（还没核实）</option><option value="promise">约定（等待后续履行）</option>'
            if offer or prior:
                kinds = '<option value="statement">只答话，不改变私约</option>'
                if offer:
                    kinds += '<option value="accept">接下约定，记住这名调查员的承诺</option>'
                elif prior and prior.status == "open" and not forgot_listener(related):
                    kinds += ('<option value="fulfilled">确认已兑现</option><option value="broken">确认失约</option>'
                              '<option value="closed">解除约定，不计失约</option>')
                    stance = (
                        '<details><summary>顺便调整彼此的交情</summary>'
                        f'<label>{escape(prior.npc_name)} 对 {escape(names[source.actor_id])} 的新态度'
                        '<input name="pledge_stance" maxlength="120" placeholder="例如：愿意把备用钥匙交给你" /></label>'
                        '<label class="checkbox-row"><input type="checkbox" name="pledge_stance_confirmed" value="true" />'
                        '只改他对这位调查员的态度</label>'
                        '<p>两个人都要在这里。不改就留空。</p></details>'
                    )
            if reminder_matches(related, source):
                kinds += '<option value="recognize">两人认出了对方（约定和交情不变）</option>'
            if referenced_npc in eligible_npc_ids and (pair := reunion_candidate(session, source, referenced_npc)):
                old, last = pair
                if old.encounter:
                    _, latest = encounter_history(session.npc_conversations)[old.npc_id, old.encounter.peer_id]
                    newer = (
                        f'<p>后来还发生了这些，提问的人没见过：{escape(encounter_label(latest))}。记不记得由玩家说。</p>'
                    ) if last.record_id != latest.record_id else ""
                    reminder += (
                        '<aside class="list-card" style="overflow-wrap:anywhere">'
                        f'<strong>提问者随后还见过：{escape(encounter_label(last))}</strong>'
                        f'<blockquote>{escape(last.text)}</blockquote>{newer}'
                        f'<p>若这次{escape(old.npc_name)}当面认出了{escape(old.encounter.peer_name)}，'
                        '可选「当面认出」。只答话可保留疑问。</p>'
                        '<strong>这次回答只告诉提问者。</strong></aside>'
                    )
                    kinds += '<option value="reunite">当面认出 · 记录这次碰面</option>'
            kind_selector = (_favor_selector(session, source.actor_id, favor["npc_id"], quote) if favor else
                             f'<label>回答类型<select name="kind" aria-label="回答类型">{kinds}</select></label>')
            response_form = f"""
              <form class="form-stack npc-dialogue-response-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/npc-dialogue-resolution">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <input type="hidden" name="source_player_action_id" value="{escape(source.action_id, quote=True)}" />
                <label>回应人物与听众<select name="npc_id" aria-label="回应人物与听众" required>{"".join(options)}</select></label>
                {reminder}
                {show_control}
                {kind_selector}
                <label>人物的回答<textarea name="text" aria-label="人物的回答" maxlength="600" rows="3" required></textarea></label>
                {'' if favor or offer or prior else _promise_selector(snapshot, speakers=eligible_npc_ids, invitation=invitation)}
                {stance}
                <input type="hidden" name="dialogue_confirmed" value="true" />
                <button class="button-button secondary" type="submit">确认回答并结束提问</button>
              </form>
            """
        header = f' 私下拜托 {escape(favor["name"])} 优先查访' if favor else '的行动'
        cards.append(
            f'<article class="list-card npc-dialogue-question" data-source-action-id="{escape(source.action_id, quote=True)}">'
            f'<h4>{escape(names[source.actor_id])}{header}</h4><blockquote>{escape(source.text)}</blockquote>'
            f'{render_npc_conversation_action_reference(source.structured_action)}{response_form}</article>'
        )
    if not cards:
        return ""
    return (
        '<section id="keeper-npc-dialogue"><h4>回答玩家的提问</h4>'
        '<p class="helper">玩家在和人说话时才用。写下对方的回答，玩家可以接着问。</p>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )


def render_private_addresses(records: list[dict[str, Any]], *, present: set[str] | None = None) -> str:
    recognition = reminder_cards(records, present or set())
    encounters = encounter_cards(records, present or set())
    anchors = {r["recognition"]["memory_id"] for r in personal_gaps(records).values()}
    promises = ''.join(
        f'<article class="list-card" style="overflow-wrap:anywhere"><strong>你答应过{escape(item["npc_name"])}</strong>'
        f'<p>{escape(item["pledged_words"])}</p>'
        f'<button type="button" class="button-button secondary" data-address-reference="{escape(item["record_id"])}">'
        '去赴约</button></article>'
        for item in records if item.get("pledged_words") and item["status"] == "open" and item["record_id"] not in anchors
    )
    answered = {item.get("reply_to_record_id") for item in records}
    pending = [item for item in reversed(records) if item.get("addressed_to_you") and item["status"] == "open"
               and item["record_id"] not in answered and item["kind"] == "statement"
               and not item.get("recognition") and item["record_id"] not in anchors]
    if not pending and not promises and not recognition and not encounters:
        return ""
    cards = "".join(
        f'<article class="list-card"><strong>{escape(item["npc_name"])} 单独找你谈</strong>'
        f'<p style="overflow-wrap:anywhere">{escape(item["text"])}</p>'
        f'<button type="button" class="button-button secondary" data-address-reference="{escape(item["record_id"])}">'
        '私下回应</button></article>' for item in pending[:3]
    )
    return ('<aside data-private-addresses>' + encounters + recognition + promises + cards
            + '<p class="helper" role="status">也可以晚点再回应。</p></aside>')


def _personal_favors(view: dict[str, Any]) -> dict[str, str]:
    # Join only declarations already visible in this seat. A relayed answer does not carry the request.
    actor = view.get("viewer_id")
    actions = {a["action_id"]: a for a in view.get("visible_authoritative_actions") or [] if a.get("visible_to") == [actor]}
    labels = {}
    for action in actions.values():
        data = action.get("structured_action") or {}
        if (data.get("control_type") != "resolve_npc_dialogue" or data.get("source_actor_id") != actor
                or data.get("favor_response") not in ("accepted", "declined")):
            continue
        sources = data.get("source_player_action_ids") or []
        request = actions.get(sources[0]) if len(sources) == 1 else None
        if not request or request.get("actor_id") != actor or not request["structured_action"].get("favor_to"):
            continue
        label = "当时答应优先查访" if data["favor_response"] == "accepted" else "当时未接下"
        labels[data["npc_conversation_record_id"]] = (
            f'<p style="overflow-wrap:anywhere"><strong>我的委托 · {label}</strong><br>{escape(request["text"])}</p>'
        )
    return labels


def render_visible_npc_conversations(
    records: list[dict[str, Any]], *, view: dict[str, Any] | None = None,
) -> str:
    if not records:
        return ""
    view = view or {}
    favors = _personal_favors(view)
    projected = [VisibleNpcConversation.model_validate(item) for item in records]
    known = {record.record_id: record for record in projected}
    targets = set(view.get("npc_conversation_share_targets") or [])
    target_options = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="share_target__{escape(str(actor["actor_id"]), quote=True)}" value="true" /> {escape(str(actor["display_name"]))}</label>'
        for actor in view.get("participants") or [] if actor["actor_id"] in targets
    )
    cards: list[str] = []
    for record in reversed(projected):
        share_form = ""
        if (view.get("session_status") == "active" and target_options
                and not (record.pledged_words or record.pledge_outcome or record.recognition or record.encounter)):
            share_form = f"""
              <details><summary>转告队友</summary>
                <form class="form-stack" method="post" action="/app/sessions/{escape(str(view['session_id']))}/investigator/{escape(str(view['viewer_id']))}/npc-conversations/{escape(record.record_id)}/share">
                  <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}" />
                  <fieldset><legend>告诉谁</legend>{target_options}</fieldset>
                  <input type="hidden" name="share_confirmed" value="true" />
                  <button class="button-button secondary" type="submit">转告（主持人同意后对方才听到）</button>
                </form>
              </details>
            """
        cards.append(
            f'<article class="list-card" id="npc-conversation-{escape(record.record_id, quote=True)}">'
            f'{favors.get(record.record_id, "")}{_conversation_body(record)}{_conversation_connections(record, known)}{share_form}</article>'
        )
    return (
        '<section class="investigator-npc-conversations"><h4>他们对你说过的话</h4>'
        f'<div class="card-list">{"".join(cards)}</div></section>'
    )


def render_npc_conversation_action_selector(records: list[dict[str, Any]]) -> str:
    if not records:
        return ""
    options = "".join(
        f'<option value="{escape(record.record_id, quote=True)}">'
        f'{escape(encounter_label(record) or record.npc_name)} · {("私约 · " + PLEDGE_LABELS[record.status]) if record.pledged_words else KIND_LABELS[record.kind]}'
        f' · {escape((record.pledged_words or record.text)[:80])}</option>'
        for record in (VisibleNpcConversation.model_validate(item) for item in reversed(records))
    )
    return (
        '<label>追问谁说过的话'
        '<select name="npc_conversation_record_id" aria-label="引用已知人物对话">'
        '<option value="">不追问</option>' + options + '</select></label>'
    )


def render_npc_conversation_action_reference(structured_action: dict[str, Any]) -> str:
    payload = npc_conversation_reference_payload(structured_action)
    if not payload:
        return ""
    record = VisibleNpcConversation.model_validate(payload["npc_conversation_reference"])
    return (
        '<div class="npc-conversation-action-reference"><p class="helper">你追问的原话</p>'
        + _conversation_body(record) + '</div>'
    )
