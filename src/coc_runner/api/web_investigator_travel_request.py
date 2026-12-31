from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from html import escape
import re
from typing import Any
from urllib.parse import parse_qsl

from fastapi import Request

from coc_runner.domain.investigator_travel_request import (
    GroupArrivalMode, can_use_direct_travel_confirmation, recorded_travel_request,
)
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.models import SessionState, VisibilityScope
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration
from coc_runner.domain.travel_timing import forecast_travel_arrival, parallel_travel_minutes
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time


async def read_group_travel_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=9)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    return result


def render_travel_request_selector(scenes: Sequence[dict[str, Any]], *, current_scene_id: str) -> str:
    options = "".join(
        f'<option value="{escape(scene["scene_id"], quote=True)}">{escape(scene["title"])}</option>'
        for scene in scenes
        if scene.get("visibility_scope") == VisibilityScope.PUBLIC
        and isinstance(scene.get("scene_id"), str) and scene["scene_id"] != current_scene_id
        and isinstance(scene.get("title"), str)
    )
    if not options:
        return ""
    return f"""
      <label>去哪里
        <select name="travel_destination_scene_id"><option value="">留在这里</option>{options}</select>
        <span class="helper">主持人同意后才会动身。只有你和主持人看得到。</span>
      </label>
    """


def render_pending_travel_reference(pending: dict[str, Any]) -> str:
    reference = recorded_travel_request(pending)
    if reference is None:
        return ""
    return (f'<p class="helper">想去：<strong>{escape(reference["destination_title"])}</strong>'
            '。主持人同意前，你还在原地。</p>')


def _travel_times(session: SessionState) -> dict[tuple[str, str], int]:
    scenario = session.scenario
    source = scenario.authoring_source
    if source is None:
        return {}
    prefix = scenario.scenario_id
    return {(f"{prefix}.scene.{row.origin_scene}", f"{prefix}.scene.{row.destination_scene}"): row.estimated_minutes
            for row in source.travel_estimates}


def _timing_forecast(session: SessionState, minutes: int, *, departure: str) -> str:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    duration = escape(format_elapsed_minutes(minutes))
    arrival = forecast_travel_arrival(clock, minutes, session.timed_plot)
    if arrival is None:
        return f'<p class="helper keeper-travel-timing">参考路程：{duration}。<a href="#keeper-world-time">设置游戏内时钟</a>后可估算到达时刻。</p>'
    date = game_calendar_date(clock.calendar_day_one, arrival.game_day) if clock else None
    time = escape(format_world_time(game_day=arrival.game_day, minute_of_day=arrival.minute_of_day, calendar_date=date))
    events = (f' <a href="#keeper-timed-plot">抵达前有 {arrival.pending_before_arrival} 件事到点了</a>'
              '（包括已经到时间的）。' if arrival.pending_before_arrival else '')
    return (f'<p class="helper keeper-travel-timing">{departure}，预计 {duration}，{time} 抵达。{events}'
            '先看要花多久。</p>')


def _regroup_timing(
    session: SessionState, origins: Sequence[tuple[str, int | None]],
) -> str:
    notes = "".join(f'<li>{escape(label)}：{escape(format_elapsed_minutes(minutes)) if minutes is not None else "未填写"}</li>'
                    for label, minutes in origins)
    shared = parallel_travel_minutes(minutes for _, minutes in origins)
    estimate = (_timing_forecast(session, shared, departure="大家现在一起出发，按最远的算")
                if shared is not None else '<p class="helper">有人的路程不知道，算不出总时间。</p>')
    return '<div class="keeper-regroup-timing"><ul>' + notes + '</ul>' + estimate + (
        '<p class="helper">只选了几个人，或分头出发时，时间要重新算。</p></div>'
    )


def _render_group_confirmation(
    session: SessionState, *, destination_title: str, origin_title: str, choices: list[tuple[str, str]],
    arrival_mode: GroupArrivalMode = "together",
    timing_html: str = "",
) -> str:
    checkboxes = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="resolve_player_action__{escape(source, quote=True)}" '
        f'value="true" />{escape(name)}</label>'
        for source, name in choices
    )
    is_regroup = arrival_mode == "regroup"
    destination = escape(destination_title)
    summary = (f"分头抵达会合：{destination}" if is_regroup
               else f"一起前往：{escape(origin_title)} → {destination}")
    legend = ("选择来自至少两处出发地、并各自提出相同目的地的调查员" if is_regroup
              else "选一起走的人（至少 2 人，都要自己提过）")
    confirmation = ("他们都要去这里，到了会合" if is_regroup
                    else "选中的人都同意一起去")
    button = "分头到达，会合" if is_regroup else "一起到达"
    helper = ("会合说明只写到了之后大家都知道的事。"
              if is_regroup else "写同行的人都能知道的内容。")
    audience = "只有会合的人看得到" if is_regroup else "只有同行的人看得到"
    return f"""
      <details class="list-card">
        <summary>{summary}</summary>
        {timing_html}
        <form method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/travel-request/confirm-group" class="form-stack">
          <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{session.state_version}" />
          <input type="hidden" name="arrival_mode" value="{arrival_mode}" />
          <fieldset><legend>{legend}</legend>{checkboxes}</fieldset>
          <label>共同抵达说明（{audience}）<input name="reason" required maxlength="200" /></label>
          <p class="helper">{helper}</p>
          <input type="hidden" name="group_travel_confirmed" value="true" />
          <button type="submit" class="button-button secondary">{button}</button>
        </form>
      </details>
    """


def render_keeper_travel_requests(session: SessionState, turn_status: dict[str, Any]) -> str:
    pending = turn_status.get("pending_actions") or []
    blocked = set(turn_status.get("pending_draft_source_ids") or []) | set(turn_status.get("pending_check_source_ids") or [])
    pending_counts = Counter(row["actor_id"] for row in pending)
    names = {person.actor_id: person.display_name for person in session.participants}
    source_lookup = {action.action_id: action for action in session.authoritative_actions}
    groups: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    group_titles: dict[tuple[str, str], tuple[str, str]] = {}
    cards: list[str] = []
    travel_times = _travel_times(session)
    for row in pending:
        reference = recorded_travel_request(row)
        actor_id = row["actor_id"]
        if reference is None or actor_id not in names:
            continue
        action_id = row["action_id"]
        scene_id = reference["destination_scene_id"]
        title = escape(reference["destination_title"])
        details = f'<strong>{escape(names[actor_id])} 请求前往 {title}</strong><p>{escape(row["text"])}</p>'
        origin = investigator_scene(session, actor_id)
        if minutes := travel_times.get((origin.scene_id, scene_id)):
            details += _timing_forecast(session, minutes, departure="现在出发的话")
        ready = (
            pending_counts[actor_id] == 1 and action_id not in blocked
            and can_use_direct_travel_confirmation(session, actor_id, scene_id)
        )
        if ready:
            source = source_lookup.get(action_id)
            if source is not None and is_authenticated_player_declaration(session, source):
                key = (origin.scene_id, scene_id)
                groups[key].append((action_id, names[actor_id]))
                group_titles[key] = (origin.title, reference["destination_title"])
            details += f"""
              <form method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/travel-request/confirm" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <input type="hidden" name="source_player_action_id" value="{escape(action_id, quote=True)}" />
                <label>到了之后看到什么（只有本人看得到）<input name="reason" required maxlength="200" /></label>
                <input type="hidden" name="transition_confirmed" value="true" />
                <button type="submit" class="button-button secondary">到达</button>
              </form>
            """
        else:
            details += '<p class="helper">现在不能直接过去，请在下面手动安排。</p>'
        cards.append(f'<article class="list-card">{details}</article>')
    if not cards:
        return ""
    together = "".join(
        _render_group_confirmation(session, origin_title=group_titles[key][0], destination_title=group_titles[key][1],
                                   choices=choices,
                                   timing_html=_timing_forecast(session, travel_times[key], departure="一起现在出发的话")
                                   if key in travel_times else "")
        for key, choices in groups.items() if 2 <= len(choices) <= 4
    )
    destinations: dict[str, list[tuple[str, str, list[tuple[str, str]]]]] = defaultdict(list)
    for key, choices in groups.items():
        destinations[key[1]].append((key[0], group_titles[key][0], choices))
    regroup = "".join(
        _render_group_confirmation(session, destination_title=group_titles[parts[0][0], destination][1], origin_title="",
                                   choices=[item for _, _, group in parts for item in group], arrival_mode="regroup",
                                   timing_html=_regroup_timing(session, [
                                       (label, travel_times.get((origin_id, destination))) for origin_id, label, _ in parts
                                   ]) if travel_times else "")
        for destination, parts in destinations.items() if len(parts) > 1
    )
    return f"""
      <div id="keeper-travel-requests">
        <h5>调查员的前往请求</h5>
        <p class="helper">他们各自说要去别处。同路的可以一起走。</p>
        {together}
        {regroup}
        {"".join(cards)}
      </div>
    """
