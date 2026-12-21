"""Private, explicitly addressed additions to authored clue handouts."""
from __future__ import annotations

from html import escape
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.application.handout_delivery import KeeperHandoutRequest
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_handouts import page_offers


async def read_delivery_form(request: Request) -> KeeperHandoutRequest:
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
    if len(form) != len(pairs) or form.pop("confirmed", "") != "true":
        raise ValueError("请核对收件人，不要重复填写，并明确确认交付。")
    version = keeper_prompt_version(form)
    del form["expected_state_version"]
    operator = form.pop("operator_id", "")
    edition = form.pop("edition", "")
    if not form or any(not key.startswith("reader__") or value != "true" for key, value in form.items()):
        raise ValueError("请只勾选本次要收取附页的调查员。")
    return KeeperHandoutRequest.model_validate({
        "operator_id": operator, "expected_state_version": version, "edition": edition,
        "readers": [key.removeprefix("reader__") for key in form], "confirmed": True,
    })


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
        status = "".join(f"<li>{names[actor]}：{reason}</li>" for actor, reason in offer.blockers.items())
        if not protected:
            controls = "<p>本局未启用角色隔离，不能交付附页。</p>"
        elif session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
            controls = "<p>仅在开场后至结案前可交付。</p>"
        elif not offer.recipients:
            controls = "<p>当前没有可领取的人。</p>"
        else:
            readers = "".join(
                f'<label class="checkbox-line"><input type="checkbox" name="reader__{escape(actor)}" '
                f'value="true"><span>{names[actor]}</span></label>' for actor in offer.recipients
            )
            url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/clues/{quote(key, safe='')}/handout"
            controls = f"""<form class="form-stack" method="post" action="{escape(url)}">
              <input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">
              <input type="hidden" name="expected_state_version" value="{session.state_version}">
              <input type="hidden" name="edition" value="{'revised' if offer.revised else 'original'}">
              <fieldset><legend>当面交给谁？</legend>{readers}</fieldset>
              <label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>
                <span>已核对收件人与上方内容，每人只能收一次</span></label>
              <button class="button-button" type="submit">只交给勾选的人</button></form>"""
        rows.append(f"""<details class="list-card"><summary>{escape(page.title)} · {len(offer.recipients)} 人符合条件</summary>
          <p>须完整取得《{escape(offer.title)}》{requirement}。</p>{timing}{preview}
          <ul>{status}</ul>{controls}</details>""")
    return (f'<section id="keeper-handout-delivery" class="surface"><h2>单独交付资料附页</h2>'
            f'<p>取得正文不会自动收到附页。勾选当前现场的收件人，附页只归入各自的调查回顾，不随正文分享。</p>'
            f'{"".join(rows)}</section>')
