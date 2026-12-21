"""Private, explicitly addressed additions to authored clue handouts."""
from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.application.handout_delivery import KeeperHandoutRequest, KeeperStudyRequest
from coc_runner.domain.document_reading import ReadingOptions
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_authoring import HandoutReading
from coc_runner.domain.scenario_handouts import PageOffer, page_offers


async def _read_fields(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用主持台的附页交付表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("附页交付表单过长，未发送。")
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, errors="strict", max_num_fields=8)
    except ValueError as exc:
        raise ValueError("附页表单格式无效，请重新选择收件人。") from exc
    form = dict(pairs)
    if len(form) != len(pairs):
        raise ValueError("表单含重复信息，未保存。")
    return form


async def read_study_form(request: Request) -> KeeperStudyRequest:
    form = await _read_fields(request)
    if (set(form) != {"expected_state_version", "reader", "operator_id", "minutes", "study_confirmed"}
            or form["study_confirmed"] != "true" or not form["minutes"].isdecimal() or len(form["minutes"]) > 4):
        raise ValueError("请核对查阅人和分钟数，确认本次推进游戏时间。")
    return KeeperStudyRequest(operator_id=form["operator_id"], reader=form["reader"], study_confirmed=True,
                              expected_state_version=keeper_prompt_version(form), minutes=int(form["minutes"]))


async def read_delivery_form(request: Request) -> KeeperHandoutRequest:
    form = await _read_fields(request)
    if form.pop("confirmed", "") != "true":
        raise ValueError("请核对收件人，不要重复填写，并明确确认交付。")
    version = keeper_prompt_version(form)
    del form["expected_state_version"]
    operator = form.pop("operator_id", "")
    edition = form.pop("edition", "")
    method, reason = form.pop("method", ""), form.pop("reason", "")
    if not form or any(not key.startswith("reader__") or value != "true" for key, value in form.items()):
        raise ValueError("请只勾选本次要收取附页的调查员。")
    return KeeperHandoutRequest.model_validate({
        "operator_id": operator, "expected_state_version": version, "edition": edition,
        "readers": [key.removeprefix("reader__") for key in form], "confirmed": True, "method": method, "reason": reason,
    })


def _study_controls(rule: HandoutReading, options: ReadingOptions, url: str, identity: str, actor: str) -> str:
    if not rule.study_minutes:
        return ""
    progress = f'<p>查阅：{options.spent} / {rule.study_minutes} 分钟。</p>'
    if not options.remaining:
        return progress + '<p>可以核对译文，尚未交付。</p>'
    if options.study_block:
        return progress + f'<p>{escape(options.study_block)}。</p>'
    return progress + f"""<form class="form-stack" method="post" action="{url}/study">{identity}
      <input type="hidden" name="reader" value="{escape(actor)}">
      <label>本次查阅（分钟）<input type="number" min="1" max="{options.remaining}" name="minutes"
       value="{options.remaining}" required></label>
      <p>只推进游戏时间，不发译文。遇到需停下的事件先暂停，按实际经过时间累计，之后可继续。</p>
      <label class="checkbox-line"><input type="checkbox" name="study_confirmed" value="true" required>
        <span>玩家已选择在此查阅，我确认推进全桌时间</span></label>
      <button class="button-button secondary" type="submit">计入这次查阅</button></form>"""


def _reading_controls(
    session: SessionState, offer: PageOffer, rule: HandoutReading, url: str, identity: str, names: dict[str, str],
) -> str:
    notes = [f"<p>原件语种：{escape(rule.language)}。自读需达到 {rule.minimum}，或另选下方途径。</p>"]
    if rule.interpreters:
        people = {n.key: n.name for n in session.scenario.authoring_source.npcs}
        interpreters = "、".join(escape(people[n]) for n in rule.interpreters)
        notes.append(f"<p>可请{interpreters}协助。只列出收件人已认识且在场可帮忙的译者，须确认对方愿意。</p>")
    if rule.study_scene:
        place = next(s.title for s in session.scenario.authoring_source.scenes if s.key == rule.study_scene)
        notes.append(f"<p>也可在《{escape(place)}》对照资料，共需 {rule.study_minutes} 分钟。</p>")
    for actor, options in offer.reading_options.items():
        score = str(options.score) if options.score is not None else "未标明此语种"
        choices = ['<option value="">请选择实际解读方式</option>']
        if options.score is not None and options.score >= rule.minimum:
            choices.append('<option value="self">自行读懂</option>')
        for index, name in options.interpreters.items():
            choices.append(f'<option value="npc:{index}">{escape(name)}当面口译</option>')
        if rule.study_minutes and not options.remaining:
            choices.append('<option value="study">已完成查阅</option>')
        notes.append(f"""<article class="list-card"><h3>{names[actor]} · {escape(rule.language)}：{score}</h3>
          {_study_controls(rule, options, url, identity, actor)}
          <form class="form-stack" method="post" action="{url}">{identity}
            <input type="hidden" name="reader__{escape(actor)}" value="true">
            <input type="hidden" name="edition" value="{'revised' if offer.revised else 'original'}">
            <label>解读依据<select name="method" required>{''.join(choices)}
              <option value="ruling">守秘人另行裁定（须写明原因）</option></select></label>
            <label>仅另行裁定时填写原因（主持人私档）<textarea name="reason" rows="2" maxlength="300"></textarea></label>
            <label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>
              <span>已核对本人行动和解读依据，只给 {names[actor]} 发送上方译文</span></label>
            <button class="button-button" type="submit">确认交付译文</button></form></article>""")
    return "".join(notes)


def investigator_reading_hints(session: SessionState, actor: str) -> list[str]:
    """Do not expose an insert's title, other readers, hidden locations or unintroduced interpreters."""
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        return []
    hints = []
    for offer in page_offers(session).values():
        options = offer.reading_options.get(actor)
        rule = offer.page.reading
        if not options or not rule:
            continue
        ways = []
        if options.score is not None and options.score >= rule.minimum:
            ways.append("你可以尝试自行读懂")
        # The roster of willing/available interpreters can reflect another player's private errand.
        if rule.interpreters:
            ways.append("可打听谁愿意当面翻译")
        if rule.study_minutes:
            if not options.remaining:
                ways.append("查阅已完成，等守秘人核对译文")
            elif session.current_scene.scene_id == f"{session.scenario.scenario_id}.scene.{rule.study_scene}":
                ways.append(f"此处可以对照资料，还需 {options.remaining} 分钟")
            elif options.spent:
                ways.append(f"已查阅 {options.spent} 分钟，之后还可继续")
        if not ways:
            ways.append("可打听谁能翻译，或寻找对照资料")
        hints.append(f"《{offer.title}》· {rule.language}原件。{'；'.join(ways)}。")
    return hints


def render_reading_hints(hints: list[str]) -> str:
    if not hints:
        return ""
    return ('<section class="surface" id="investigator-reading"><h2>手中的未读原件</h2><ul>'
            + "".join(f"<li>{escape(hint)}</li>" for hint in hints)
            + '</ul><p>想尝试解读时，请说明做法。译文由守秘人单独交给你。</p>'
              '<a class="button-link secondary" href="#investigator-free-action">描述我的做法</a></section>')


def render_delivery_controls(session: SessionState, *, protected: bool) -> str:
    offers = page_offers(session)
    if not offers:
        return ""
    names = {p.actor_id: escape(p.display_name) for p in session.participants}
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    rows = []
    for key, offer in offers.items():
        page = offer.page
        requirement = f"和《{escape(offer.requirement)}》" if offer.requirement else ""
        timing = (f"<p>从{escape(page.revised_from.label(clock))}（含）起发新版。已交付的原版不会替换。</p>"
                  if page.revised_from else "")
        preview = "<p>请先确认游戏时钟，才能确定发放版本。</p>"
        if offer.revised is not None:
            text = page.revised_text if offer.revised else page.text
            label = "新版" if offer.revised else "原版"
            preview = (f'<p>本次交付 · {label}</p>'
                       f'<blockquote style="margin:0.6em 0;padding-left:0.75em;border-left:3px solid currentColor;'
                       f'white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</blockquote>')
        status = "".join(f"<li>{names[actor]}：{escape(reason)}</li>" for actor, reason in offer.blockers.items())
        url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/clues/{quote(key, safe='')}/handout"
        identity = (f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
                    f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')
        if not protected:
            controls = "<p>本局未启用角色隔离，不能交付附页。</p>"
        elif session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            controls = "<p>仅在开场后至结案前可交付。</p>"
        elif page.reading:
            controls = _reading_controls(session, offer, page.reading, url, identity, names)
        elif not offer.recipients:
            controls = "<p>当前没有可领取的人。</p>"
        else:
            readers = "".join(
                f'<label class="checkbox-line"><input type="checkbox" name="reader__{escape(actor)}" '
                f'value="true"><span>{names[actor]}</span></label>' for actor in offer.recipients
            )
            controls = f"""<form class="form-stack" method="post" action="{escape(url)}">
              {identity}
              <input type="hidden" name="edition" value="{'revised' if offer.revised else 'original'}">
              <fieldset><legend>当面交给谁？</legend>{readers}</fieldset>
              <label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>
                <span>已核对收件人与上方内容，每人只能收一次</span></label>
              <button class="button-button" type="submit">只交给勾选的人</button></form>"""
        eligibility = "人可核对解读" if page.reading else "人符合条件"
        rows.append(f"""<details class="list-card"><summary>{escape(page.title)} · {len(offer.recipients)} {eligibility}</summary>
          <p>须完整取得《{escape(offer.title)}》{requirement}。</p>{timing}{preview}
          <ul>{status}</ul>{controls}</details>""")
    return (f'<section id="keeper-handout-delivery" class="surface"><h2>单独交付资料附页</h2>'
            f'<p>取得正文不会自动收到附页。勾选当前现场的收件人，附页只归入各自的调查回顾，不随正文分享。</p>'
            f'{"".join(rows)}</section>')
