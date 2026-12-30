from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request
from pydantic import BaseModel, ConfigDict

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring_limits import MAX_MOMENT_TEXT
from coc_runner.domain.scene_moments import MomentOffer, Sighting, moment_offers
from coc_runner.domain.world_time import RecordedWorldTime, format_world_time


class SightingForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: str
    starts_at: int
    description: str
    witnesses: tuple[str, ...]
    confirmed: bool


async def read_sighting_form(request: Request) -> tuple[SightingForm, str, int]:
    form = await read_handout_fields(request, max_fields=14)
    version = keeper_prompt_version(form)
    operator = form.pop("operator_id", "")
    form.pop("expected_state_version")
    keys = (f"witness_{i}" for i in range(8))
    selected = tuple(form.pop(k) for k in keys if k in form)
    if (not operator or form.pop("confirmed", "") != "true" or not selected
            or set(form) != {"scene_id", "starts_at", "description"} or not form["starts_at"].isascii()
            or not form["starts_at"].isdecimal() or not form["description"].strip()):
        raise ValueError("请填写现场描写，选中在场者并确认后再发送。")
    return SightingForm.model_validate({**form, "witnesses": selected, "confirmed": True}), operator, version


def _when(clock: RecordedWorldTime) -> str:
    return escape(format_world_time(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                                    calendar_date=clock.calendar_date))


def _offer(session: SessionState, offer: MomentOffer, title: str, names: dict[str, str]) -> str:
    start = offer.moment.starts
    fixed = offer.confirmed_text is not None
    text = offer.confirmed_text or offer.moment.description
    url = f"/app/sessions/{quote(session.session_id, safe='')}/keeper/sightings"
    choices = "".join(f'<label class="checkline"><input type="checkbox" name="witness_{i}" value="{escape(actor)}">'
                      f'{escape(names[actor])}</label>' for i, actor in enumerate(offer.eligible))
    hint = "同一时段沿用已发出的版本，晚到的人只会收到这一段。" if fixed else "可按桌上实际情况改写。发送后，这一时段的描述固定。"
    return (
        f'<article class="list-card"><h3>{escape(title)} · {_when(offer.clock)}</h3>'
        f'<p>本案第 {start.day} 日 {start.time} 起 · {hint}</p>'
        f'<form class="form-stack" method="post" action="{url}" autocomplete="off">'
        f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
        f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
        f'<input type="hidden" name="scene_id" value="{escape(offer.scene_id)}">'
        f'<input type="hidden" name="starts_at" value="{start.case_minute}">'
        f'<label>现场描写<textarea name="description" rows="3" required maxlength="{MAX_MOMENT_TEXT}"'
        + (' readonly' if fixed else '') + f'>{escape(text)}</textarea></label>'
        + f'<fieldset style="min-width:0"><legend>在场且还没收到的人</legend>{choices}</fieldset>'
        '<label class="checkline"><input type="checkbox" name="confirmed" value="true" required>'
        '已核对现场，只告诉选中的人</label>'
        '<button class="button-button secondary" type="submit">发送现场见闻</button></form></article>'
    )


def keeper_moments(session: SessionState) -> tuple[str, str]:
    offers = moment_offers(session)
    if not offers and not session.sightings:
        return "", ""
    names = {p.actor_id: p.display_name for p in session.participants}
    titles = {s.scene_id: s.title for s in session.scenario.scenes}
    notice = body = ""
    if offers:
        notice = ('<aside class="surface"><a href="#keeper-sightings">核对现场变化：'
                  + escape("、".join(titles[o.scene_id] for o in offers)) + '</a> · 可稍后处理，不会自动发送。</aside>')
        body = '<p>仅提供当前时段。不改地点通行、线索归属或玩家行动。跳过的时段不会补发。</p>'
        body += "".join(_offer(session, o, titles[o.scene_id], names) for o in offers)
    if session.sightings:
        rows = "".join(
            f'<li>{escape(titles[s.scene_id])} · {_when(s.clock)} · {escape("、".join(names[a] for a in s.witnesses))}'
            f'<p style="white-space:pre-wrap">{escape(s.description)}</p></li>' for s in reversed(session.sightings)
        )
        body += f'<details><summary>查看已发出的现场见闻</summary><ol>{rows}</ol></details>'
    return notice, f'<section class="surface" id="keeper-sightings"><h2>现场变化</h2>{body}</section>'


def _memory(s: Sighting, label: str) -> str:
    return (f'<article class="list-card"><strong>{label} · {_when(s.clock)}</strong>'
            f'<p style="white-space:pre-wrap">{escape(s.description)}</p></article>')


def investigator_moments(session: SessionState, actor: str) -> tuple[str, str]:
    by_place: dict[str, list[Sighting]] = {}
    for s in reversed(session.sightings):
        if actor in s.witnesses:
            by_place.setdefault(s.scene_id, []).append(s)
    if not by_place:
        return "", ""
    here = investigator_scene(session, actor).scene_id
    titles = {s.scene_id: s.title for s in session.scenario.scenes}
    blocks = []
    for key, sightings in by_place.items():
        body = _memory(sightings[0], "最近所见")
        if len(sightings) > 1:
            body += _memory(sightings[1], "上一次")
        if len(sightings) > 2:
            body += ('<details><summary>更早的见闻</summary>'
                     + "".join(_memory(s, "当时") for s in sightings[2:]) + '</details>')
        blocks.append(f'<h3>{escape(titles[key])}</h3>{body}')
    recap = ('<section class="surface" id="my-sightings"><h2>我的现场见闻</h2>'
             '<p>按亲眼见到的时刻记录，不代表现在仍然如此。</p>' + "".join(blocks) + '</section>')
    url = f"/app/sessions/{quote(session.session_id, safe='')}/investigator/{quote(actor, safe='')}/recap#my-sightings"
    recent = _memory(by_place[here][0], escape(titles[here]) + " · 上次所见") if here in by_place else ""
    return (f'<section class="surface">{recent}<a href="{url}">回顾我的现场见闻（{len(by_place)} 处）</a></section>',
            recap)
