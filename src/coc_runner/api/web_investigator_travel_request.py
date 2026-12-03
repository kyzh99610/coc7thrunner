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
        raise ValueError("请使用主持台的同行确认表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise ValueError("同行确认表单过长，未移动任何人。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=9)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("同行确认表单无效，未移动任何人。") from exc
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("同行确认表单含重复字段，未移动任何人。")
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
      <label>请求前往已知地点（可选）
        <select name="travel_destination_scene_id"><option value="">不指定目的地</option>{options}</select>
        <span class="helper">请在上方写你想怎么走。选择地点后，这条声明仅你和 Keeper 可见，不会立即移动。探索未知地点或引用材料时，只写自由行动，不选择此项。</span>
      </label>
    """


def render_pending_travel_reference(pending: dict[str, Any]) -> str:
    reference = recorded_travel_request(pending)
    if reference is None:
        return ""
    return (f'<p class="helper">请求前往：<strong>{escape(reference["destination_title"])}</strong>'
            '。Keeper 确认前，你仍在原地点。</p>')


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
    events = (f' <a href="#keeper-timed-plot">抵达前有 {arrival.pending_before_arrival} 条固定事件待核对</a>'
              '（含已到点的事件）。' if arrival.pending_before_arrival else '')
    return (f'<p class="helper keeper-travel-timing">{departure}，预计 {duration}，{time} 抵达。{events}'
            '先核对经过的游戏内时间；查看预估不移动任何人，也不推进时钟。</p>')


def _regroup_timing(
    session: SessionState, origins: Sequence[tuple[str, int | None]],
) -> str:
    notes = "".join(f'<li>{escape(label)}：{escape(format_elapsed_minutes(minutes)) if minutes is not None else "未填写"}</li>'
                    for label, minutes in origins)
    shared = parallel_travel_minutes(minutes for _, minutes in origins)
    estimate = (_timing_forecast(session, shared, departure="若所列各组同时从现在出发，按最长一段估算")
                if shared is not None else '<p class="helper">有出发地尚无路程参考，不推算全部会合时间。</p>')
    return '<div class="keeper-regroup-timing"><ul>' + notes + '</ul>' + estimate + (
        '<p class="helper">只选部分人，或各组在不同时刻出发时，请按实际安排重新核对。</p></div>'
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
              else "选择已各自提出请求的同行者（至少 2 人）")
    confirmation = ("我已核对所选调查员都已各自请求前往此处，确认他们分别抵达后会合" if is_regroup
                    else "我已核对每名选中调查员都同意一起前往")
    button = "确认所选调查员分别抵达会合" if is_regroup else "确认所选调查员一起抵达"
    helper = ("这不是一起出发。会合说明只写抵达后共同得知的情况，不写各人的出发地、原请求或私有线索。"
              if is_regroup else "只写同行者可以共同得知的内容。各自原来的请求仍然私密；留守者不会移动。")
    audience = "仅会合者可见" if is_regroup else "仅同行者可见"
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
          <label class="checkbox-row"><input type="checkbox" name="group_travel_confirmed" value="true" required />{confirmation}</label>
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
            details += _timing_forecast(session, minutes, departure="若现在出发")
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
                <label>抵达说明（仅该调查员可见）<input name="reason" required maxlength="200" /></label>
                <label class="checkbox-row"><input type="checkbox" name="transition_confirmed" value="true" required />我已裁定此人的请求，只移动这名调查员</label>
                <button type="submit" class="button-button secondary">确认按请求抵达</button>
              </form>
            """
        else:
            details += '<p class="helper">暂不能按原请求直接抵达；请先核对地点、待裁定行动或冲突，再用下方手动处理。</p>'
        cards.append(f'<article class="list-card">{details}</article>')
    if not cards:
        return ""
    together = "".join(
        _render_group_confirmation(session, origin_title=group_titles[key][0], destination_title=group_titles[key][1],
                                   choices=choices,
                                   timing_html=_timing_forecast(session, travel_times[key], departure="若同路现在出发")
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
        <p class="helper">以下都是私下提交给 Keeper 的声明。可单独确认；同地同路可一起前往，不同出发地可在同一目的地会合。所有选中者须已各自提交请求。</p>
        {together}
        {regroup}
        {"".join(cards)}
      </div>
    """
