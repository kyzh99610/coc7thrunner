"""What the Keeper does for the hurt and the tired: treatment, rest and returning magic points."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.api.web_roll_form import investigator_names, investigator_scores
from coc_runner.api.web_wound_treatment import treatment_summary
from coc_runner.domain.models import KeeperWoundResolution

_MINUTES_PER_DAY = 1440


def recovery_blocker(snapshot: Mapping[str, Any]) -> str | None:
    """Why nobody can rest or let time pass right now."""
    status = str(snapshot.get("status") or "")
    if status not in {"active", "paused"}:
        return "本局已结束。" if status == "completed" else "开场之后再用。"
    if (snapshot.get("combat_context") or {}).get("status") == "active":
        return "先结束战斗。"
    if (snapshot.get("chase_context") or {}).get("status") in {"setup", "active", "awaiting_keeper_resolution"}:
        return "先结束追逐。"
    if any(isinstance(state, dict) and state.get("pending_damage_context") is not None
           for state in (snapshot.get("character_states") or {}).values()):
        return "先算完伤害。"
    return None


def _hidden(snapshot: Mapping[str, Any], **extra: str) -> str:
    values = {"operator_id": str(snapshot.get("keeper_id") or ""),
              "expected_state_version": str(int(snapshot.get("state_version") or 0)), **extra}
    return "".join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}">' for name, value in values.items())


def _path(snapshot: Mapping[str, Any], *parts: str) -> str:
    return escape("/".join(("/app/sessions", str(snapshot.get("session_id") or ""), "keeper", *parts)), quote=True)


def _maximum_hit_points(character: Mapping[str, Any]) -> int:
    attributes = character.get("attributes") or {}
    return int(character.get("max_hit_points")
               or max(1, (int(attributes.get("constitution") or 0) + int(attributes.get("size") or 0)) // 10))


def _minutes_since(world_time: Mapping[str, Any], accounted: object) -> int:
    return max(0, int(world_time.get("elapsed_minutes_total") or 0) - int(str(accounted or 0)))


def _critical(state: Mapping[str, Any]) -> bool:
    return bool(state.get("is_dying") or state.get("rescue_window_open")
                or (state.get("is_unconscious") and not state.get("is_stable")))


def slipped_away(state: Mapping[str, Any]) -> bool:
    """The CON roll failed: nothing more to roll, the Keeper decides."""
    return (state.get("dying_roll") or {}).get("held_on") is False


def hanging_on(snapshot: Mapping[str, Any], actor_id: str) -> str:
    """The round-by-round CON roll of somebody dying, or what a failed one means."""
    state = (snapshot.get("character_states") or {}).get(actor_id) or {}
    if not state.get("is_dying") or (state.get("wound_treatment") or {}).get("temporary_hit_point"):
        return ""
    if slipped_away(state):
        return ('<p class="feedback-panel warn">他没撑住，照规则就是死了。你也可以让他付出代价，留一口气，'
                '比如断一只手、毁了容，或者从此欠下一笔。</p>')
    combat = snapshot.get("combat_context") or {}
    last = (state.get("dying_roll") or {}).get("combat_round")
    if combat.get("status") == "active" and last is not None and last == combat.get("round_number"):
        return '<p class="helper">这一轮撑住了，下一轮再掷。</p>'
    return (f'<form class="form-stack" method="post" action="{_path(snapshot, "wounds", actor_id, "dying")}">{_hidden(snapshot)}'
            '<p class="helper">濒死之后，从下一轮起每轮掷一次体质，直到急救成功。</p>'
            '<button class="button-button" type="submit">替他掷体质，看撑不撑得住</button></form>')


def _resolution_buttons(snapshot: Mapping[str, Any], actor_id: str, state: Mapping[str, Any]) -> str:
    gone = slipped_away(state)
    choices = [(KeeperWoundResolution.STABILIZE_UNCONSCIOUS, "付出代价，留一口气" if gone else "稳住了，还昏迷着", "secondary")]
    if state.get("is_dying") or state.get("rescue_window_open"):
        choices = [(KeeperWoundResolution.KEEP_RESCUE_WINDOW_OPEN, "再给他一轮" if gone else "还来得及抢救", "secondary"), *choices,
                   (KeeperWoundResolution.CONFIRM_DEATH, "确认死亡", "danger")]
    buttons = "".join(
        f'<form method="post" action="{_path(snapshot, "wounds", actor_id, "resolve")}">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
        f'<input type="hidden" name="resolution" value="{choice.value}">'
        f'<button class="button-button {tone}" type="submit"{" data-confirm" if tone == "danger" else ""}>{label}</button></form>'
        for choice, label, tone in choices)
    return f'<div class="toolbar">{buttons}</div>'


def _treatment_form(snapshot: Mapping[str, Any], actor_id: str, state: Mapping[str, Any], world_time: Mapping[str, Any]) -> str:
    treatment = state.get("wound_treatment") or {}
    dying = bool(state.get("is_dying"))
    methods = [(value, label) for value, label, useful in (
        ("first_aid", "急救", dying or not treatment.get("first_aid_succeeded")),
        ("medicine", "医学治疗", not dying and not treatment.get("medicine_succeeded")),
        ("stability_check", "过了一小时，看伤势有没有恶化（掷体质）",
         treatment.get("temporary_hit_point") and treatment.get("needs_medical_care")),
    ) if useful]
    if not methods:
        return '<p class="helper">急救和医学都已经用过了，接下来靠休养。</p>'
    configured = bool(world_time.get("clock_configured"))
    now = (int(world_time.get("game_day") or 1) - 1) * _MINUTES_PER_DAY + int(world_time.get("minute_of_day") or 0)
    injured_at = treatment.get("injured_game_minute")
    timed = configured and injured_at is not None
    age = max(0, now - int(injured_at)) if timed else None
    chosen = ("medicine" if (treatment.get("needs_medical_care") or treatment.get("first_aid_succeeded") or (age or 0) > 60)
              and any(value == "medicine" for value, _ in methods) else methods[0][0])
    due = ""
    if treatment.get("temporary_hit_point") and treatment.get("stabilized_game_minute") is not None and configured:
        if now - int(treatment["stabilized_game_minute"]) >= int(treatment.get("stability_checked_elapsed_minutes") or 0) + 60:
            due = '<p class="helper">又过了一小时，该看一次伤势，或者做完医学治疗。</p>'
    names = investigator_names(snapshot)
    healers = "".join(
        f'<option value="{escape(key, quote=True)}"{" selected" if key != actor_id else ""}>{escape(name)}（急救 {scores.get("skill:急救", 0)}，'
        f'医学 {scores.get("skill:医学", 0)}）</option>'
        for key, name in names.items() if key in (snapshot.get("character_states") or {})
        for scores in (investigator_scores(snapshot, key),))
    tried = [method for method in ("first_aid", "medicine") if treatment.get(f"{method}_attempted")]
    first_aids = [record for record in treatment.get("history") or [] if record.get("method") == "first_aid"]
    can_help = len(first_aids) == 1 and not first_aids[0].get("success") and not first_aids[0].get("pushed")
    timing = (f'<p class="helper">受伤到现在 {age} 分钟。</p>' if timed else
              '<label data-when="method!=stability_check">受伤多久了（分钟）<input name="injury_age_minutes" type="number" min="0" max="525600" required></label>')
    return f'''{due}<form class="form-stack" method="post" action="{_path(snapshot, "wounds", actor_id, "treat")}">
        {_hidden(snapshot, timing_confirmed="true", treatment_confirmed="true")}
        <div class="field-grid"><label>怎么治<select name="method">{"".join(
            f'<option value="{value}"{" selected" if value == chosen else ""}>{label}</option>' for value, label in methods)}</select></label>
          <label data-when="method!=stability_check">谁来治<select name="caregiver_actor_id">{healers}</select></label>
          {timing}
          <label data-when="method=medicine">治了多久（分钟）<input name="treatment_minutes" type="number" value="60" min="60" max="1440" required></label>
          {'' if timed else '<label data-when="method=medicine">什么时候开始治的<select name="same_day"><option value="true">受伤当天</option><option value="false">隔了一天以上（困难）</option></select></label>'}
          {'' if configured else '<label data-when="method=stability_check">稳住之后过了多久（分钟）<input name="stability_elapsed_minutes" type="number" min="60" max="525600" value="60" required></label>'}
          <label>谁来掷骰<select name="dice_source"><option value="server">系统掷</option><option value="table">我在桌上掷</option></select></label>
          <label data-when="dice_source=table">百分骰<input name="roll_total" type="number" min="1" max="100" required></label>
          <label data-when="dice_source=table"><span data-when="method=medicine">成功恢复的 1D3（失败就空着）<input name="healing_roll" type="number" min="1" max="3"></span></label></div>
        <p class="helper" data-when="method=first_aid">受伤一小时内有效，成功恢复 1 点生命。{"他快撑不住了：接着抢救之前，先让他过一次体质。" if dying else "战斗中会用掉这一轮的行动。"}</p>
        <p class="helper" data-when="method=medicine">成功恢复 1D3 点生命。战斗和追逐结束后才能做。</p>
        {f'<label class="checkbox-row" data-when="method={"|".join(tried)}"><input type="checkbox" name="pushed" value="true">上次没成，孤注一掷再试一次</label>' if tried and not dying else ''}
        {'<label class="checkbox-row" data-when="method=first_aid"><input type="checkbox" name="cooperative_first_aid" value="true">另一个人同时帮忙</label>' if can_help else ''}
        <label>备注（可以不写）<input name="reason" maxlength="300"{' placeholder="孤注一掷时，写再失败会怎样"' if tried else ''}></label>
        <button class="button-button secondary" type="submit">治疗</button></form>'''


def _rest_form(snapshot: Mapping[str, Any], actor_id: str, state: Mapping[str, Any], world_time: Mapping[str, Any]) -> str:
    configured = bool(world_time.get("clock_configured"))
    days = min(30, _minutes_since(world_time, state.get("wound_recovery_accounted_through_elapsed_minutes")) // _MINUTES_PER_DAY)
    clock = "true" if configured else "false"
    if state.get("heavy_wound_active"):
        if configured and days < 7:
            return f'<p class="helper">重伤要休养满 7 天才掷一次体质，现在过了 {days} 天。</p>'
        blocked = snapshot.get("recovery_caregiver_blocked_actor_ids") or []
        carers = "".join(
            f'<option value="{escape(key, quote=True)}"{" disabled" if key in blocked else ""}>{escape(name)}（医学 {medicine}'
            f'{"，现在不能照顾别人" if key in blocked else ""}）</option>'
            for key, name in investigator_names(snapshot).items() if key in (snapshot.get("character_states") or {})
            for medicine in (investigator_scores(snapshot, key).get("skill:医学", 0),) if medicine)
        return f'''<form class="form-stack" method="post" action="{_path(snapshot, "wounds", actor_id, "recover")}">
            {_hidden(snapshot, elapsed_days="7", use_world_clock=clock, elapsed_interval_confirmed="true")}
            <div class="field-grid"><label>休养得怎么样<select name="rest_quality"><option value="standard">一般</option>
                <option value="good">很好（奖励骰）</option><option value="poor">很差（惩罚骰）</option></select></label>
              <label>这周谁在照顾他<select name="medical_caregiver_actor_id"><option value="">没有人</option>{carers}</select></label></div>
            <button class="button-button secondary" type="submit">休养一周，掷体质</button></form>'''
    if configured and days < 1:
        return '<p class="helper">休养要满一天，先让剧情时间往前走。</p>'
    return f'''<form class="form-line" method="post" action="{_path(snapshot, "wounds", actor_id, "recover")}">
        {_hidden(snapshot, rest_quality="standard", use_world_clock=clock, elapsed_interval_confirmed="true")}
        <label>休养了几天<input type="number" name="elapsed_days" value="{days if configured else 1}" min="1" max="{days if configured else 30}" required></label>
        <button class="button-button secondary" type="submit">恢复生命</button></form>'''


def render_keeper_wounds(snapshot: Mapping[str, Any], world_time: Mapping[str, Any]) -> str:
    """Everyone who is hurt, the most urgent choices first."""
    people = {str(p["actor_id"]): p for p in snapshot.get("participants") or []}
    blocked, cards = recovery_blocker(snapshot), []
    playing = snapshot.get("status") in {"active", "paused"}
    for actor_id, state in (snapshot.get("character_states") or {}).items():
        person = people.get(actor_id) or {}
        maximum, current = _maximum_hit_points(person.get("character") or {}), int(state.get("current_hit_points") or 0)
        critical, dead = _critical(state), bool(state.get("death_confirmed"))
        if not (current < maximum or critical or dead or state.get("heavy_wound_active") or state.get("is_unconscious")):
            continue
        tags = "".join(f'<span class="tag {tone}">{label}</span>' for key, label, tone in (
            ("death_confirmed", "已死亡", "danger"), ("is_dying", "濒死", "danger"), ("rescue_window_open", "还能抢救", "danger"),
            ("is_unconscious", "昏迷", "danger"), ("heavy_wound_active", "重伤", "warn"), ("is_stable", "已稳住", "success"),
        ) if state.get(key))
        latest = (state.get("wound_recovery_history") or [])[-1:]
        rested = "".join(
            f'<p class="helper">上次休养 {escape(str(item.get("elapsed_days") or "—"))} 天，生命 '
            f'{escape(str(item.get("hp_before") or 0))} → {escape(str(item.get("hp_after") or 0))}。</p>' for item in latest)
        care = ""
        if not dead and playing:
            unfinished = critical or bool((state.get("wound_treatment") or {}).get("needs_medical_care"))
            hurt = current < maximum
            rest = (blocked if blocked else "先处理完急救和治疗，再休养。" if unfinished else "")
            care = (
                hanging_on(snapshot, actor_id)
                + (_resolution_buttons(snapshot, actor_id, state) if critical else "")
                + (f'<details{" open" if unfinished else ""}><summary>急救和治疗</summary>'
                   f'{_treatment_form(snapshot, actor_id, state, world_time)}</details>' if hurt and not slipped_away(state) else "")
                + ("" if not hurt and not state.get("heavy_wound_active") else
                   "<details><summary>休养</summary>"
                   + (f'<p class="helper">{escape(rest)}</p>' if rest else _rest_form(snapshot, actor_id, state, world_time)) + "</details>"))
        elif not dead:
            care = f'<p class="helper">{"本局已结束，接下来的治疗在下一场进行。" if snapshot.get("status") == "completed" else "开场之后再治疗。"}</p>'
        cards.append(
            f'<article class="list-card" id="wound-treatment-{escape(actor_id, quote=True)}"><div class="list-head">'
            f'<h4>{escape(str(person.get("display_name") or actor_id))}</h4><span>生命 <strong>{current}</strong>/{maximum}</span></div>'
            + (f'<p class="pill-row">{tags}</p>' if tags else "") + treatment_summary(state) + rested + care + "</article>")
    return f'<div class="card-list">{"".join(cards)}</div>' if cards else '<p class="empty">没有人受伤。</p>'


def render_keeper_magic_recovery(snapshot: Mapping[str, Any], world_time: Mapping[str, Any]) -> str:
    """Only those who have spent magic points; everyone else is full."""
    people = {str(p["actor_id"]): p for p in snapshot.get("participants") or []}
    blocked, cards = recovery_blocker(snapshot), []
    configured = bool(world_time.get("clock_configured"))
    for actor_id, state in (snapshot.get("character_states") or {}).items():
        person = people.get(actor_id) or {}
        power = int(((person.get("character") or {}).get("attributes") or {}).get("power") or 0)
        full, current = (max(1, power // 5) if power > 0 else 0), int(state.get("current_magic_points") or 0)
        latest = (state.get("magic_point_recovery_history") or [])[-1:]
        if current >= full and not latest:
            continue
        hours = min(168, _minutes_since(world_time, state.get("magic_point_recovery_accounted_through_elapsed_minutes")) // 60)
        if current >= full:
            form = ""
        elif blocked or _critical(state) or state.get("death_confirmed"):
            form = f'<p class="helper">{escape(blocked or "先处理伤势。")}</p>'
        elif configured and hours < 1:
            form = '<p class="helper">要过满一小时，先让剧情时间往前走。</p>'
        else:
            form = f'''<form class="form-line" method="post" action="{_path(snapshot, "magic-points", actor_id, "recover")}">
                {_hidden(snapshot, use_world_clock="true" if configured else "false", elapsed_interval_confirmed="true")}
                <label>过了几小时<input type="number" name="elapsed_hours" value="{hours if configured else 1}" min="1" max="{hours if configured else 168}" required></label>
                <button class="button-button secondary" type="submit">恢复魔法值</button></form>'''
        rested = "".join(
            f'<p class="helper">上次过了 {escape(str(item.get("elapsed_hours") or "—"))} 小时，魔法 '
            f'{escape(str(item.get("mp_before") or 0))} → {escape(str(item.get("mp_after") or 0))}。</p>' for item in latest)
        cards.append(
            f'<article class="list-card"><div class="list-head"><h4>{escape(str(person.get("display_name") or actor_id))}</h4>'
            f'<span>魔法 <strong>{current}</strong>/{full}</span></div>'
            f'<p class="helper">每小时恢复 {power // 100 + 1} 点。</p>{rested}{form}</article>')
    return ('<div id="magic-point-recovery">' + (
        f'<div class="card-list">{"".join(cards)}</div>' if cards else '<p class="empty">所有人的魔法值都是满的。</p>') + "</div>")
