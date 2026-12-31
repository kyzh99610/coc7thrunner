"""Private, explicitly addressed additions to authored clue handouts."""
from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.application.handout_delivery import (
    KeeperHandoutRequest, KeeperInviteRequest, KeeperPairDecision, KeeperStudyCheckRequest, KeeperStudyRequest,
    study_declarations,
)
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target
from coc_runner.domain.document_pairing import ReadingPair
from coc_runner.domain.document_reading import ReadingOptions
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_authoring import HandoutReading
from coc_runner.domain.scenario_handouts import PageOffer, page_offers


async def read_handout_fields(request: Request, *, max_fields: int = 8) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, errors="strict", max_num_fields=max_fields)
    except ValueError as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    form = dict(pairs)
    if len(form) != len(pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    return form


async def read_pair_form(request: Request) -> KeeperInviteRequest | KeeperPairDecision:
    form = await read_handout_fields(request)
    keys = {"invitation_id", "choice"} if "choice" in form else {"reader", "translator", "edition"}
    if form.pop("confirmed", "") != "true" or set(form) != keys | {"operator_id", "expected_state_version"}:
        raise ValueError("请选好和谁一起看。")
    fields = {**form, "expected_state_version": keeper_prompt_version(form), "confirmed": True}
    if "choice" in form:
        return KeeperPairDecision.model_validate(fields)
    return KeeperInviteRequest.model_validate(fields)


async def read_reply_form(request: Request) -> tuple[str, int]:
    form = await read_handout_fields(request)
    if (set(form) != {"expected_state_version", "choice", "confirmed"} or form["confirmed"] != "true"
            or form["choice"] not in {"accept", "decline", "withdraw"}):
        raise ValueError("请选愿意还是不愿意。")
    return form["choice"], keeper_prompt_version(form)


async def read_study_form(request: Request) -> KeeperStudyRequest:
    form = await read_handout_fields(request)
    if (set(form) != {"expected_state_version", "reader", "operator_id", "minutes", "study_confirmed"}
            or form["study_confirmed"] != "true" or not form["minutes"].isdecimal() or len(form["minutes"]) > 4):
        raise ValueError("请检查是谁在查、查了几分钟。")
    return KeeperStudyRequest(operator_id=form["operator_id"], reader=form["reader"], study_confirmed=True,
                              expected_state_version=keeper_prompt_version(form), minutes=int(form["minutes"]))


async def read_study_check_form(request: Request) -> KeeperStudyCheckRequest:
    form = await read_handout_fields(request)
    modifier = form.pop("dice_modifier", "0")
    if (set(form) != {"expected_state_version", "reader", "operator_id", "source_id", "check_confirmed"}
            or form["check_confirmed"] != "true" or modifier not in {"-2", "-1", "0", "1", "2"}):
        raise ValueError("请检查是谁在查、对应哪次行动。")
    return KeeperStudyCheckRequest(operator_id=form["operator_id"], expected_state_version=keeper_prompt_version(form),
                                   reader=form["reader"], source_id=form["source_id"], check_confirmed=True,
                                   dice_modifier=int(modifier))


async def read_delivery_form(request: Request) -> KeeperHandoutRequest:
    form = await read_handout_fields(request)
    if form.pop("confirmed", "") != "true":
        raise ValueError("请检查收件人。")
    version = keeper_prompt_version(form)
    del form["expected_state_version"]
    operator = form.pop("operator_id", "")
    edition = form.pop("edition", "")
    method, reason = form.pop("method", ""), form.pop("reason", "")
    if not form or any(not key.startswith("reader__") or value != "true" for key, value in form.items()):
        raise ValueError("请重新选给谁。")
    return KeeperHandoutRequest.model_validate({
        "operator_id": operator, "expected_state_version": version, "edition": edition,
        "readers": [key.removeprefix("reader__") for key in form], "confirmed": True, "method": method, "reason": reason,
    })


def _study_check_controls(
    session: SessionState, rule: HandoutReading, options: ReadingOptions, url: str, identity: str, actor: str,
) -> str:
    if not options.library_skill:
        return "<p>他的人物卡上没有图书馆使用，请换别的办法。</p>"
    sources = study_declarations(session, actor)
    if not sources:
        return ("<p>开局后，让看资料的人写下做法，并勾选“只让主持人知道”。</p>")
    items = "".join(f'<option value="{escape(key)}">{escape(value)}</option>' for key, value in sources.items())
    return f"""<form class="form-stack" method="post" action="{url}/check">{identity}
      <input type="hidden" name="reader" value="{escape(actor)}">
      <p>图书馆使用 {options.library_skill} · 要掷到 {difficulty_target(options.library_skill, rule.study_difficulty)}</p>
      <label>本人的查阅行动<select name="source_id" required><option value="">请选择私密行动</option>{items}</select></label>
      <label>准备与环境<select name="dice_modifier"><option value="0">无调整</option>
        <option value="1">1 颗奖励骰</option><option value="2">2 颗奖励骰</option>
        <option value="-1">1 颗惩罚骰</option><option value="-2">2 颗惩罚骰</option></select></label>
      <input type="hidden" name="check_confirmed" value="true" />
      <button class="button-button secondary" type="submit">请求查阅检定</button></form>"""


def _study_controls(
    session: SessionState, rule: HandoutReading, options: ReadingOptions, url: str, identity: str, actor: str,
) -> str:
    if not rule.study_minutes:
        return ""
    study = options.study
    progress = f'<p>查阅：{options.spent} / {study.required_minutes(rule)} 分钟。</p>'
    if rule.study_difficulty:
        progress += (f'<p>{difficulty_label(rule.study_difficulty)}图书馆使用。'
                     f'没过可以再花 {rule.study_extra_minutes} 分钟接着查，或换别的办法。</p>')
        if check := study.check:
            if not check.receipt_id:
                return progress + "<p>等本人掷骰。要换别的办法，先取消这次检定。</p>"
            progress += f'<p>掷出 {check.total}，要 {check.threshold} 以内：{"过了" if check.passed else "没过"}</p>'
            if not check.finalized:
                return (progress + '<p>先问问玩家要不要改，还没有给出去。</p>'
                        '<a class="button-link secondary" href="#keeper-manual-narration">去处理</a>')
            if not check.passed:
                progress += f'<p>补查还需 {options.remaining} 分钟，不用重掷。</p>'
    if study.completed(rule):
        return progress + '<p>可以看译文了，还没给出。</p>'
    if options.study_block:
        return progress + f'<p>{escape(options.study_block)}。</p>'
    if not options.remaining:
        return progress + _study_check_controls(session, rule, options, url, identity, actor)
    return progress + f"""<form class="form-stack" method="post" action="{url}/study">{identity}
      <input type="hidden" name="reader" value="{escape(actor)}">
      <label>看了多久（分钟）<input type="number" min="1" max="{options.remaining}" name="minutes"
       value="{options.remaining}" required></label>
      <p>只让剧情时间往前走。中途有事会停下来，之后可以接着看。</p>
      <input type="hidden" name="study_confirmed" value="true" />
      <button class="button-button secondary" type="submit">计入这次查阅</button></form>"""


def _translator_label(pair: ReadingPair, names: dict[str, str]) -> str:
    basis = "已经有这份译文" if pair.score is None else f"语言技能 {pair.score}"
    return f"{names[pair.translator]}（{basis}）"


def _pair_note(pair: ReadingPair, names: dict[str, str]) -> str:
    edition = "新版" if pair.revised else "原版"
    return f"当面共读 · {edition} · {names[pair.translator]} 为 {names[pair.reader]} 解读"


def _keeper_pair_controls(offer: PageOffer, url: str, identity: str, names: dict[str, str]) -> str:
    rows = [f"<p>已给出：{_pair_note(p, names)}</p>" for p in offer.completed_pairs]
    for invite in offer.invitations:
        pair = invite.pair
        status = "".join(f"<li>{names[a]}：{'已同意' if a in invite.accepted else '待答复'}</li>" for a in pair.actors)
        note = ""
        buttons = '<button class="button-button secondary" name="choice" value="cancel">取消共读</button>'
        if pair not in offer.pairs:
            note = "<p>现在给不了。看看两人还在不在原来的地方，或取消后重新邀请。</p>"
        elif invite.ready:
            targets = "、".join(names[a] for a in pair.recipients)
            note = f"<p>只交给：{targets}</p>"
            buttons = '<button class="button-button" name="choice" value="deliver">给出共读译文</button>' + buttons
        rows.append(f"""<form class="list-card form-stack" method="post" action="{url}/pair">{identity}
          <h3>当面共读 · {'新版' if pair.revised else '原版'}</h3>
          <p>{_translator_label(pair, names)} 为 {names[pair.reader]} 解读。</p>
          <ul>{status}</ul>{note}
          <input type="hidden" name="invitation_id" value="{escape(invite.invitation_id)}">
          <input type="hidden" name="confirmed" value="true" /><div class="inline-form-grid">{buttons}</div></form>""")
    return "".join(rows)


def _invite_control(actor: str, offer: PageOffer, url: str, identity: str, names: dict[str, str]) -> str:
    choices = "".join(f'<option value="{escape(p.translator)}">{_translator_label(p, names)}</option>'
                      for p in offer.available_pairs if p.reader == actor)
    if not choices:
        return ""
    return f"""<form class="form-stack" method="post" action="{url}/pair">{identity}
        <input type="hidden" name="reader" value="{escape(actor)}">
        <input type="hidden" name="edition" value="{'revised' if offer.revised else 'original'}">
        <label>请谁为 {names[actor]} 当面解读？<select name="translator" required>
          <option value="">选择持有同一原件的队友</option>{choices}</select></label>
        <input type="hidden" name="confirmed" value="true" />
        <button class="button-button secondary" type="submit">邀请两人共读</button></form>"""


def _reading_controls(
    session: SessionState, offer: PageOffer, rule: HandoutReading, url: str, identity: str, names: dict[str, str],
) -> str:
    notes = [f"<p>写的是{escape(rule.language)}。自己读要有 {rule.minimum}，也可以用下面的办法。</p>"]
    if rule.interpreters:
        people = {n.key: n.name for n in session.scenario.authoring_source.npcs}
        interpreters = "、".join(escape(people[n]) for n in rule.interpreters)
        notes.append(f"<p>可请{interpreters}帮忙。先问过对方愿不愿意。</p>")
    if rule.study_scene:
        place = next(s.title for s in session.scenario.authoring_source.scenes if s.key == rule.study_scene)
        notes.append(f"<p>也可在《{escape(place)}》对照资料，共需 {rule.study_minutes} 分钟。</p>")
    notes.append(_keeper_pair_controls(offer, url, identity, names))
    for actor, options in offer.reading_options.items():
        score = str(options.score) if options.score is not None else "没有写是什么语言"
        notes.append(f'<article class="list-card"><h3>{names[actor]} · {escape(rule.language)}：{score}</h3>')
        notes.append(_invite_control(actor, offer, url, identity, names))
        notes.append(_study_controls(session, rule, options, url, identity, actor))
        if options.study.check and not options.study.check.finalized:
            notes.append("</article>")
            continue
        choices = ['<option value="">请选择实际解读方式</option>']
        if options.score is not None and options.score >= rule.minimum:
            choices.append('<option value="self">自行读懂</option>')
        for index, name in options.interpreters.items():
            choices.append(f'<option value="npc:{index}">{escape(name)}当面口译</option>')
        if options.study.completed(rule):
            choices.append('<option value="study">已完成查阅</option>')
        notes.append(f"""<form class="form-stack" method="post" action="{url}">{identity}
            <input type="hidden" name="reader__{escape(actor)}" value="true">
            <input type="hidden" name="edition" value="{'revised' if offer.revised else 'original'}">
            <label>解读依据<select name="method" required>{''.join(choices)}
              <option value="ruling">主持人直接决定（写明原因）</option></select></label>
            <label>破例时写原因（只有主持人看到）<textarea name="reason" rows="2" maxlength="300"></textarea></label>
            <input type="hidden" name="confirmed" value="true" />
            <button class="button-button" type="submit">确认给出译文</button></form></article>""")
    return "".join(notes)


def personal_pair_notes(session: SessionState, actor: str, offers: dict[str, PageOffer]) -> dict[str, list[str]]:
    names = {p.actor_id: p.display_name for p in session.participants}
    return {key: [_pair_note(p, names) for p in offer.completed_pairs if actor in p.actors]
            for key, offer in offers.items() if offer.completed_pairs}


def render_reading_invitations(session: SessionState, actor: str, offers: dict[str, PageOffer]) -> str:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        return ""
    names = {p.actor_id: escape(p.display_name) for p in session.participants}
    url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/reading-pairs"
    rows = []
    for offer in offers.values():
        for invite in offer.invitations:
            pair = invite.pair
            if actor not in pair.actors:
                continue
            task = (f"请你为 {names[pair.reader]} 解读" if actor == pair.translator
                    else f"请 {names[pair.translator]} 为你解读")
            buttons = '<button class="button-button secondary" name="choice" value="decline">不参与</button>'
            if actor in invite.accepted:
                buttons = '<button class="button-button secondary" name="choice" value="withdraw">撤回同意</button>'
                task += "。你已同意，可在给出前撤回"
            elif invite.can_accept(session, actor, offer.revised):
                buttons = '<button class="button-button" name="choice" value="accept">同意共读</button>' + buttons
            else:
                task += "。现在参加不了，问问主持人"
            rows.append(f"""<form class="list-card form-stack" method="post" action="{url}/{quote(invite.invitation_id, safe='')}">
              <input type="hidden" name="expected_state_version" value="{session.state_version}">
              <h3>《{escape(offer.title)}》 · {escape(offer.page.reading.language)} · {'新版' if pair.revised else '原版'}</h3>
              <p>{task}。</p>
              <input type="hidden" name="confirmed" value="true" /><div class="inline-form-grid">{buttons}</div></form>""")
    if not rows:
        return ""
    return ('<section class="surface" id="investigator-paired-reading"><h2>当面共读邀请</h2>'
            '<p>两人都同意后，由你把译文交给他们。</p>'
            + "".join(rows) + "</section>")


def investigator_reading_hints(
    session: SessionState, actor: str, offers: dict[str, PageOffer] | None = None,
) -> list[str]:
    """Do not expose an insert's title, other readers, hidden locations or unintroduced interpreters."""
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        return []
    hints = []
    if offers is None:
        offers = page_offers(session, reader=actor)
    for offer in offers.values():
        options = offer.reading_options.get(actor)
        rule = offer.page.reading
        if not options or not rule:
            continue
        ways = []
        if options.score is not None and options.score >= rule.minimum:
            ways.append("你可以尝试自行读懂")
        if len(session.participants) > 1:
            ways.append("也可请主持人安排与持有同一原件的队友当面共读")
        # The roster of willing/available interpreters can reflect another player's private errand.
        if rule.interpreters:
            ways.append("可打听谁愿意当面翻译")
        if rule.study_minutes:
            if options.study.completed(rule):
                ways.append("看完了，等主持人给译文")
            elif check := options.study.check:
                if not check.receipt_id:
                    ways.append("请在主持人要求的检定里掷骰")
                elif not check.finalized:
                    ways.append("已经掷过，等主持人说结果")
                else:
                    ways.append(f"没过，可以回到查阅的地方再花 {options.remaining} 分钟补查，不用重掷")
            elif investigator_scene(session, actor).scene_id == f"{session.scenario.scenario_id}.scene.{rule.study_scene}":
                if options.remaining:
                    ways.append(f"这里可以对照资料，还要 {options.remaining} 分钟")
                if rule.study_difficulty:
                    ways.append(f"查阅后须做{difficulty_label(rule.study_difficulty)}图书馆使用检定，"
                                f"没过可以接着查 {rule.study_extra_minutes} 分钟。请写下怎么看，并勾选“只让主持人知道”")
            elif options.spent:
                ways.append(f"已查阅 {options.spent} 分钟，之后还可继续")
        if not ways:
            ways.append("可打听谁能翻译，或寻找对照资料")
        hints.append(f"《{offer.title}》· {rule.language}原件。{'；'.join(ways)}。")
    return hints


def render_reading_hints(hints: list[str]) -> str:
    if not hints:
        return ""
    return ('<section class="surface" id="investigator-reading"><h2>手里没读过的原件</h2><ul>'
            + "".join(f"<li>{escape(hint)}</li>" for hint in hints)
            + '</ul><p>想试着读懂，就写下你怎么做。译文由主持人单独给你。</p>'
              '<a class="button-link secondary" href="#investigator-free-action">描述我的做法</a></section>')


def render_pairing_notice(offers: dict[str, PageOffer]) -> str:
    pending = [i for offer in offers.values() for i in offer.invitations]
    if not pending:
        return ""
    ready = sum(i.ready and i.pair in offers[i.pair.clue_id].pairs for i in pending)
    return (f'<aside class="surface" role="status">当面共读 · {len(pending)} 组待处理，{ready} 组可以给出。'
            '<a href="#keeper-handout-delivery">看双方答复和译文</a></aside>')


def render_delivery_controls(session: SessionState, *, protected: bool, offers: dict[str, PageOffer]) -> str:
    if not offers:
        return ""
    names = {p.actor_id: escape(p.display_name) for p in session.participants}
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    rows = []
    for key, offer in offers.items():
        page = offer.page
        requirement = f"和《{escape(offer.requirement)}》" if offer.requirement else ""
        timing = (f"<p>从{escape(page.revised_from.label(clock))}起发新版。已经给出去的不会换。</p>"
                  if page.revised_from else "")
        if page.observation_scene:
            location = next(s.title for s in session.scenario.scenes
                            if s.scene_id == f"{session.scenario.scenario_id}.scene.{page.observation_scene}")
            timing = (f"<p>现场复查 · {escape(location)}。只记下这次亲眼看到的。</p>")
            if offer.observation and offer.observation <= 1 + len(page.later_editions):
                following = (page.revised_from if offer.observation == 1 else
                             page.later_editions[offer.observation - 2].starts)
                timing += f"<p>下次换版：{following.label(None)}。</p>"
        preview = "<p>先设好剧情时间，才知道该给哪一版。</p>"
        if offer.revised is not None:
            text = page.edition_text(offer.observation or (2 if offer.revised else 1))
            label = f"第 {offer.observation} 版" if offer.observation else ("新版" if offer.revised else "原版")
            preview = (f'<p>给出了 · {label}</p>'
                       f'<blockquote style="margin:0.6em 0;padding-left:0.75em;border-left:3px solid currentColor;'
                       f'white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</blockquote>')
        status = "".join(f"<li>{names[actor]}：{escape(reason)}</li>" for actor, reason in offer.blockers.items())
        url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/clues/{quote(key, safe='')}/handout"
        identity = (f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
                    f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')
        if not protected:
            controls = "<p>没有加入码的旧团不能单独给附页。</p>"
        elif session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            controls = "<p>开局后、结束前才能给。</p>"
        elif page.reading:
            controls = _reading_controls(session, offer, page.reading, url, identity, names)
        elif not offer.recipients:
            controls = "<p>现在没有能拿的人。</p>"
        else:
            confirmation = ("本人就在这里看到的" if page.observation_scene
                            else "收件人没错")
            readers = "".join(
                f'<label class="checkbox-line"><input type="checkbox" name="reader__{escape(actor)}" '
                f'value="true"><span>{names[actor]}'
                + (f'（之前已经 {offer.prior_counts[actor]} 次）' if actor in offer.prior_counts else '')
                + '</span></label>' for actor in offer.recipients
            )
            controls = f"""<form class="form-stack" method="post" action="{escape(url)}">
              {identity}
              <input type="hidden" name="edition" value="{offer.edition}">
              <fieldset><legend>当面交给谁？</legend>{readers}</fieldset>
              <input type="hidden" name="confirmed" value="true" />
              <button class="button-button" type="submit">只交给勾选的人</button></form>"""
        eligibility = "人可以看解读" if page.reading else "人符合条件"
        pending = f" · {len(offer.invitations)} 组在等你处理一起读" if offer.invitations else ""
        opened = " open" if pending else ""
        rows.append(f"""<details class="list-card"{opened}><summary>{escape(page.title)} · {len(offer.recipients)} {eligibility}{pending}</summary>
          <p>要先拿到完整的《{escape(offer.title)}》{requirement}。</p>{timing}{preview}
          <ul>{status}</ul>{controls}</details>""")
    return (f'<section id="keeper-handout-delivery" class="surface"><h2>单独给出资料附页</h2>'
            f'<p>选在场的谁能收到。附页会放进他们自己的回顾里。</p>'
            f'{"".join(rows)}</section>')
