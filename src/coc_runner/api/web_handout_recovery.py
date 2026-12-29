from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request

from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.domain.handout_recovery import (
    RESTORED, CopyChange, MissingCopy, at_source, loss_options, missing_copies,
)
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.domain.scenario_handouts import known_handout_ids
from coc_runner.domain.scene_knowledge import known_scene_introductions


async def read_copy_form(request: Request, player: str | None) -> tuple[CopyChange, str, int]:
    fields = await read_handout_fields(request)
    if fields.pop("confirmed", "") != "true":
        raise ValueError("请核对资料和当事人后再确认。")
    version = fields.pop("expected_state_version", "")
    operator = fields.pop("operator_id", "") if player is None else player
    if not operator or not version.isdecimal():
        raise ValueError("请重新打开本场资料。")
    if player is not None:
        if "owner" in fields:
            raise ValueError("只能重查自己的原件。")
        fields["owner"] = player
    if fields.keys() != {"owner", "choice", "clue_id", "site", "text"}:
        raise ValueError("请使用页面上的原件处理表单。")
    return CopyChange.model_validate(fields), operator, int(version)


def _hidden(name: str, value: str) -> str:
    return f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}">'


def _form(
    session: SessionState, owner: str, key: str, choice: str, site: str | dict[str, str], *,
    label: str, button: str, confirm: str, keeper: bool,
) -> str:
    url = f'/app/sessions/{quote(session.session_id, safe="")}/'
    url += "keeper" if keeper else f'investigator/{quote(owner, safe="")}'
    identity = _hidden("operator_id", session.keeper_id) + _hidden("owner", owner) if keeper else ""
    if isinstance(site, str):
        place = _hidden("site", site)
    else:
        options = "".join(f'<option value="{escape(k)}">{escape(v)}</option>' for k, v in site.items())
        place = ('<label>告诉本人去哪里重查<select name="site" required>'
                 '<option value="">选择已知且可到达的出处</option>' + options + '</select></label>')
    message = (_hidden("text", "撤回本次重查。") if choice == "withdraw" else
               f'<label>{label}<textarea name="text" maxlength="300" rows="2" required></textarea></label>')
    return f"""<form class="form-stack" action="{url}/retrace" method="post" autocomplete="off">
      {_hidden('expected_state_version', str(session.state_version))}{identity}
      {_hidden('choice', choice)}{_hidden('clue_id', key)}{place}{message}
      <label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required>{confirm}</label>
      <button class="button-button secondary" type="submit">{button}</button>
    </form>"""


def _note(label: str, text: str) -> str:
    return f'<p style="white-space:pre-wrap;overflow-wrap:anywhere"><strong>{escape(label)}</strong>{escape(text)}</p>'


def _missing_card(session: SessionState, case: MissingCopy, *, keeper: bool) -> str:
    loss = case.loss
    owner, site = loss.owner, loss.site
    name = next(p.display_name for p in session.participants if p.actor_id == owner)
    title = next(c.title for c in session.scenario.clues if c.clue_id == loss.clue_id)
    place = known_scene_introductions(session, owner).get(site)
    heading = f"{name} · {title}" if keeper else title
    parts = [f'<article class="list-card" style="overflow-wrap:anywhere"><h4>{escape(heading)}</h4>',
             _note("原件遗失：", loss.text),
             _note("重查地点：", place.title if place else "请向守秘人核对出处。")]
    if case.hint:
        parts.append(_note("守秘人提示：", case.hint))
    here = at_source(session, owner, site)
    if case.request:
        parts.append(_note("等待守秘人核对：", case.request.text))
    if not here:
        parts.append("<p>须在自由调查时回到指定地点。地点已封闭或不再可达时，请与守秘人商量其他取回办法。</p>")
    if session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        def form(choice: str, label: str, button: str, confirm: str) -> str:
            return _form(session, owner, loss.clue_id, choice, site,
                         label=label, button=button, confirm=confirm, keeper=keeper)
        if keeper:
            if case.request:
                if here:
                    parts.append(form("recover", "当场发现了什么？仅给本人", "确认找回原件", "我已核对地点和重查经过"))
                parts.append('<details><summary>需要再查</summary>' +
                             form("retry", "还能怎么查？仅给本人", "退回并给出提示", "保留找回途径，不交付原件") +
                             "</details>")
            else:
                parts.append("<p>等待本人到场说明重查办法。</p>")
            parts.append('<details><summary>更正误记或另行补发</summary>' +
                         form("replace", "补发理由或其他取得经过，仅给本人", "另行补发原件",
                              "这是人工裁定，不作为到场重查；只恢复本人的原件") + "</details>")
        elif case.request:
            parts.append(form("withdraw", "", "撤回重查", "只撤回这次申请，不恢复原件"))
        elif here:
            parts.append(form("search", "你在这里怎么找？", "提交重查", "只交给守秘人，等待裁定"))
    return "".join(parts) + "</article>"


def keeper_recovery(session: SessionState) -> tuple[str, str]:
    if not session.scenario.authoring_source:
        return "", ""
    titles = {c.clue_id: c.title for c in session.scenario.clues}
    pending, available = [], []
    active = missing_copies(session)
    for person in session.participants:
        if person.kind != ParticipantKind.HUMAN:
            continue
        owner = person.actor_id
        for key in sorted(known_handout_ids(session, owner)):
            if case := active.get((owner, key)):
                pending.append(_missing_card(session, case, keeper=True))
        for key, places in loss_options(session, owner).items():
            available.append(f'<details><summary>{escape(person.display_name)} · {escape(titles[key])}</summary>' +
                             _form(session, owner, key, "lose", places, keeper=True, label="丢失经过，仅给本人",
                                   button="确认原件遗失", confirm="我已核实有路可回，只暂停此人出示这份原件") +
                             "</details>")
    if not pending and not available:
        return "", ""
    notice = (f'<a class="button-link secondary" href="#keeper-retrace">待找回的原件（{len(pending)}）</a>'
              if pending else "")
    controls = ('<details><summary>登记一份遗失的原件</summary>'
                '<p>仅在剧情明确发生时登记，不因掷骰自动触发。保留已知事实、已交付的摘句和附页。'
                '选择可以重查的出处，不泄露其他调查途径。</p>' + "".join(available) + "</details>" if available else "")
    return notice, ('<section id="keeper-retrace" class="list-card"><h3>原件遗失与重查</h3>'
                    + "".join(pending) + controls + "</section>")


def investigator_recovery(session: SessionState, owner: str) -> str:
    if not session.handout_changes:
        return ""
    known = known_handout_ids(session, owner)
    cases = [case for (who, key), case in missing_copies(session).items() if who == owner and key in known]
    history = [_note(next(c.title for c in session.scenario.clues if c.clue_id == step.clue_id)
                     + (" · 当场找回：" if step.choice == "recover" else " · 另行补发："), step.text)
               for step in session.handout_changes
               if step.owner == owner and step.clue_id in known and step.choice in RESTORED]
    if not cases and not history:
        return ""
    parts = ['<section id="my-retrace" class="list-card">']
    if cases:
        parts.append("<h3>我的原件待找回</h3><p>你仍记得线索，也能看以前的摘句和附页。"
                     "找回前不能引用或分享整份原件，也不能用它作证。</p>")
        parts.extend(_missing_card(session, c, keeper=False) for c in cases)
    if history:
        parts.append('<details><summary>原件找回记录</summary>' + "".join(history) + "</details>")
    return "".join(parts) + "</section>"
