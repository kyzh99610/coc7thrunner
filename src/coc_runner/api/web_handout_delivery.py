"""Private, explicitly addressed additions to authored clue handouts."""
from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.application.handout_delivery import (
    KeeperHandoutRequest, KeeperStudyCheckRequest, KeeperStudyRequest, study_declarations,
)
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target
from coc_runner.domain.document_reading import ReadingOptions
from coc_runner.domain.investigator_location import investigator_scene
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


async def read_study_check_form(request: Request) -> KeeperStudyCheckRequest:
    form = await _read_fields(request)
    modifier = form.pop("dice_modifier", "0")
    if (set(form) != {"expected_state_version", "reader", "operator_id", "source_id", "check_confirmed"}
            or form["check_confirmed"] != "true" or modifier not in {"-2", "-1", "0", "1", "2"}):
        raise ValueError("请核对查阅人和对应的私密行动，确认请求检定。")
    return KeeperStudyCheckRequest(operator_id=form["operator_id"], expected_state_version=keeper_prompt_version(form),
                                   reader=form["reader"], source_id=form["source_id"], check_confirmed=True,
                                   dice_modifier=int(modifier))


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


def _study_check_controls(
    session: SessionState, rule: HandoutReading, options: ReadingOptions, url: str, identity: str, actor: str,
) -> str:
    if not options.library_skill:
        return "<p>角色卡缺少可用的图书馆使用技能，请改用其他解读方法。</p>"
    sources = study_declarations(session, actor)
    if not sources:
        return ("<p>请在开场后，让查阅人描述做法并勾选「仅我与 Keeper 可见」。"
                "若已指定其他检定或正在审稿，请先处理。</p>")
    items = "".join(f'<option value="{escape(key)}">{escape(value)}</option>' for key, value in sources.items())
    return f"""<form class="form-stack" method="post" action="{url}/check">{identity}
      <input type="hidden" name="reader" value="{escape(actor)}">
      <p>图书馆使用 {options.library_skill} · 通过阈值 {difficulty_target(options.library_skill, rule.study_difficulty)}</p>
      <label>本人的查阅行动<select name="source_id" required><option value="">请选择私密行动</option>{items}</select></label>
      <label>准备与环境<select name="dice_modifier"><option value="0">无调整</option>
        <option value="1">1 颗奖励骰</option><option value="2">2 颗奖励骰</option>
        <option value="-1">1 颗惩罚骰</option><option value="-2">2 颗惩罚骰</option></select></label>
      <label class="checkbox-line"><input type="checkbox" name="check_confirmed" value="true" required>
        <span>已核对查阅行动、难度和失败代价，由本人掷骰</span></label>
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
                     f'未达标可再花 {rule.study_extra_minutes} 分钟补查，或改用其他途径。</p>')
        if check := study.check:
            if not check.receipt_id:
                return progress + "<p>已请求，等本人掷骰。若要改用其他方法，请先取消检定。</p>"
            progress += f'<p>有效骰点 {check.total} · 阈值 {check.threshold} · {"已达标" if check.passed else "未达标"}</p>'
            if not check.finalized:
                return (progress + '<p>先与玩家核对是否调整，再处理对应行动。尚未交付。</p>'
                        '<a class="button-link secondary" href="#keeper-manual-narration">前往人工裁定</a>')
            if not check.passed:
                progress += f'<p>补查还需 {options.remaining} 分钟，无需重掷。</p>'
    if study.completed(rule):
        return progress + '<p>可以核对译文，尚未交付。</p>'
    if options.study_block:
        return progress + f'<p>{escape(options.study_block)}。</p>'
    if not options.remaining:
        return progress + _study_check_controls(session, rule, options, url, identity, actor)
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
        notes.append(f'<article class="list-card"><h3>{names[actor]} · {escape(rule.language)}：{score}</h3>')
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
    for offer in page_offers(session, reader=actor).values():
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
            if options.study.completed(rule):
                ways.append("查阅已完成，等守秘人核对译文")
            elif check := options.study.check:
                if not check.receipt_id:
                    ways.append("请在本人的指定检定中掷骰")
                elif not check.finalized:
                    ways.append("已掷骰，先与守秘人核对结果并处理行动")
                else:
                    ways.append(f"未达标，可回到查阅处再花 {options.remaining} 分钟补查，无需重掷")
            elif investigator_scene(session, actor).scene_id == f"{session.scenario.scenario_id}.scene.{rule.study_scene}":
                if options.remaining:
                    ways.append(f"此处可以对照资料，还需 {options.remaining} 分钟")
                if rule.study_difficulty:
                    ways.append(f"查阅后须做{difficulty_label(rule.study_difficulty)}图书馆使用检定，"
                                f"未达标可补查 {rule.study_extra_minutes} 分钟。请描述查阅做法，勾选「仅我与 Keeper 可见」")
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
