from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request
from pydantic import BaseModel, ConfigDict

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.domain.field_visit import FINDINGS, Choice, Visit, field_history, field_sites, known_field_sites
from coc_runner.domain.handout_recovery import accessible_sites, at_source
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.world_time import format_world_time, shown_stamp


class FieldForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choice: Choice
    text: str
    request_id: str = ""
    clue_id: str = ""
    scene_id: str = ""


async def read_field_form(request: Request, player: str | None) -> tuple[FieldForm, str, int]:
    form = await read_handout_fields(request)
    version = keeper_prompt_version(form)
    operator = form.pop("operator_id", "") if player is None else player
    form.pop("expected_state_version")
    required = {"scene_id", "clue_id"} if form.get("choice") == "ask" else {"request_id"}
    if not operator or form.pop("confirmed", "") != "true" or set(form) != required | {"choice", "text"}:
        raise ValueError("请检查内容，勾选后再提交。")
    return FieldForm.model_validate(form), operator, version


def _form(session: SessionState, player: str | None, fields: dict[str, str], body: str) -> str:
    role = "keeper" if player is None else f"investigator/{quote(player, safe='')}"
    url = f"/app/sessions/{quote(session.session_id, safe='')}/{role}/field-visits"
    hidden = {"expected_state_version": str(session.state_version), **fields}
    if player is None:
        hidden["operator_id"] = session.keeper_id
    inputs = "".join(f'<input type="hidden" name="{k}" value="{escape(v)}">' for k, v in hidden.items())
    return f'<form class="form-stack" method="post" action="{url}" autocomplete="off">{inputs}{body}</form>'


def _send(label: str, button: str) -> str:
    return ('<input type="hidden" name="confirmed" value="true" /><button class="button-button secondary" type="submit">' + button + '</button>')


def _method(visit: Visit) -> str:
    time = ""
    if stamp := visit.request.clock:
        time = format_world_time(game_day=stamp.game_day, minute_of_day=stamp.minute_of_day,
                                 calendar_date=stamp.calendar_date) + " · "
    return f'<p style="white-space:pre-wrap"><strong>{escape(time)}查法：</strong>{escape(visit.request.text)}</p>'


def _finding(visit: Visit) -> str:
    result = visit.response
    if not result or not visit.observed_at:
        return ""
    return ('<article class="list-card" style="min-width:0">'
            f'<strong style="display:block;text-wrap:balance">{escape(shown_stamp(visit.observed_at))}</strong>'
            f'<p style="white-space:pre-wrap">{escape(result.text)}</p>'
            f'<details><summary>当时怎么查的</summary>{_method(visit)}</details></article>')


def _compare(visits: list[Visit]) -> str:
    seen = [v for v in visits if v.observed_at]
    if not seen:
        return ""
    older = (f'<details><summary>更早的记录（{len(seen)-2}）</summary>'
             + ''.join(map(_finding, reversed(seen[:-2]))) + '</details>' if len(seen) > 2 else "")
    return ('<div style="display:grid;gap:.7rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))">'
            + ''.join(map(_finding, seen[-2:])) + '</div>' + older)


def investigator_visits(session: SessionState, actor: str) -> tuple[str, bool]:
    sites = known_field_sites(session, actor)
    if not sites:
        return "", False
    places = accessible_sites(session, actor)
    history = [v for v in field_history(session) if v.request.owner == actor]
    pending = next((v for v in history if not v.response), None)
    active = session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}
    titles = {clue.clue_id: clue.title for clue in session.scenario.clues}
    cards = []
    for key, site in sites.items():
        visits = [v for v in history if v.request.clue_id == key]
        place = places.get(site.scene_id)
        if not visits and (not place or not active):
            continue
        body = f'<p>{escape(site.question)}</p>' if place else ""
        body += _compare(visits)
        status = ""
        if pending and pending.request.clue_id == key:
            status = " · 待答复"
            body += '<strong>已经私下交给主持人</strong>' + _method(pending)
            if active:
                body += _form(session, actor, {"request_id": pending.request.step_id, "choice": "withdraw",
                                              "text": "已撤回。"}, _send("撤回申请，不删旧记录", "收回复查"))
        else:
            if visits and (last := visits[-1].response):
                if last.choice == "guide":
                    status = " · 有新方向"
                    body += f'<p style="white-space:pre-wrap"><strong>主持人提示：</strong>{escape(last.text)}</p>'
                elif last.choice in FINDINGS:
                    status = f" · {FINDINGS[last.choice]}"
                else:
                    status = " · 已撤回"
            if active and not pending:
                if at_source(session, actor, site.scene_id):
                    body += _form(session, actor, {"clue_id": key, "scene_id": site.scene_id, "choice": "ask"},
                                  '<label>这次怎么核实？<textarea name="text" rows="2" required maxlength="360" '
                                  'placeholder="说说你准备怎么听、看或比对。"></textarea></label>'
                                  + _send("只把查法交给主持人，不预设结果", "申请复查现场"))
                else:
                    body += "<p>到了那个地方，可以再查一次。去不了就和主持人商量。</p>"
        label = escape(titles[key]) + (" · " + escape(place) if place else "")
        expanded = " open" if visits and not visits[-1].response else ""
        cards.append(f'<details class="list-card" style="overflow-wrap:anywhere"{expanded}>'
                     f'<summary>{label}{status}</summary>{body}</details>')
    if not cards:
        return "", False
    return ('<section class="list-card" id="my-field-visits"><h3>回现场核实</h3>'
            '<p>对照前后看到的。只有自己看得到。</p>'
            + ''.join(cards) + '</section>'), any(v.observed_at and v.request.clue_id in sites for v in history)


def keeper_visits(session: SessionState) -> tuple[str, str]:
    if not session.field_visits:
        return "", ""
    names = {p.actor_id: p.display_name for p in session.participants}
    sites = field_sites(session)
    titles = {c.clue_id: c.title for c in session.scenario.clues}
    places = {s.scene_id: s.title for s in session.scenario.scenes}
    active = session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}
    pending, past = [], []
    history = field_history(session)
    for visit in reversed(history):
        step = visit.request
        key, actor = step.clue_id, step.owner
        heading = escape(f"{names[actor]} · {titles[key]} · {places[step.scene_id]}")
        if visit.response:
            if visit.observed_at:
                past.append(f'<details><summary>{heading} · {escape(shown_stamp(visit.observed_at))}</summary>{_finding(visit)}</details>')
            continue
        body = f'<h4>{heading}</h4><p>{escape(sites[key].question)}</p>' + _method(visit)
        prior = [v for v in history if v.observed_at and v.request.owner == actor and v.request.clue_id == key]
        if prior:
            body += "<p>他上次核实的结果</p>" + _finding(prior[-1])
        if active:
            choices = {"guide": "退回并提示，不记录"}
            if at_source(session, actor, step.scene_id) and key in known_field_sites(session, actor):
                choices = FINDINGS | choices
            else:
                body += "<p>现在没法当场核实。可以等本人回来，或只指个方向。</p>"
            options = "".join(f'<option value="{k}">{v}</option>' for k, v in choices.items())
            body += _form(session, None, {"request_id": step.step_id},
                          '<label>本次结论<select name="choice" required><option value="">请选择</option>'
                          + options + '</select></label><label>只告诉他本人：看到听到了什么，或者下一步往哪走'
                          '<textarea name="text" rows="3" required maxlength="360"></textarea></label>'
                          + _send("现场和检定都对，原来的线索不变", "看私下答复"))
        pending.append(f'<article class="list-card">{body}</article>')
    if not pending and not past:
        return "", ""
    notice = (f'<a class="button-link secondary" href="#keeper-field-visits">现场复查（{len(pending)}）</a>'
              if pending and active else "")
    archive = '<details><summary>已给出的观察</summary>' + ''.join(past) + '</details>' if past else ""
    return notice, ('<section class="list-card" style="overflow-wrap:anywhere" id="keeper-field-visits"><h3>现场复查</h3>'
                    + ''.join(pending) + archive + '</section>')
