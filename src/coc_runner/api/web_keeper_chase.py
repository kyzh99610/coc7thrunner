"""The Keeper's side of a chase: set it up, watch it, and decide what happened."""
from __future__ import annotations

from collections.abc import Iterable
from html import escape
from typing import Any

from coc_runner.api.web_chase import chase_names, chase_obstacle_summary, chase_result_label, render_quarry_turn
from coc_runner.domain.chase import (
    STANDARD_MOVEMENT_RATE,
    ChaseActionType,
    ChaseDirection,
    ChaseFirearmMode,
    ChaseObstacleKind,
    ChaseRulesProfile,
    ChaseStatus,
)
from coc_runner.domain.check_difficulty import difficulty_label
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.models import SessionStatus

_RUNNING = {"setup", "active", "awaiting_keeper_resolution"}
_ATTACK_RESULTS = {
    "hit": "打中了", "miss": "没打中", "dodge_success": "被闪开了",
    "counterattack_success": "被反击了", "kp_review": "平手，等你决定",
}


def _post(session_id: str, snapshot: dict[str, Any], path: str, body: str, *, button: str, tone: str = "secondary") -> str:
    return (
        f'<form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/chase/{path}">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}" />'
        f'{body}<button class="button-button {tone}" type="submit">{escape(button)}</button></form>'
    )


def _hidden(**values: Any) -> str:
    return "".join(
        f'<input type="hidden" name="{name}" value="{escape(str(value), quote=True)}" />' for name, value in values.items())


def render_keeper_chase(session_id: str, snapshot: dict[str, Any]) -> str:
    chase = snapshot.get("chase_context") or {}
    if chase.get("status") not in _RUNNING:
        previous = (
            f'<p class="meta-line">上一场追逐：{escape(str(chase.get("quarry_name") or "对方"))}，{escape(chase_result_label(chase))}。</p>'
            if chase else ""
        )
        return f'<section id="keeper-chase-control">{previous}{_start_form(session_id, snapshot)}</section>'

    names = chase_names(chase, snapshot.get("participants") or [])
    escaping = chase.get("direction") == ChaseDirection.ESCAPE.value
    positioned = chase.get("rules_profile") == ChaseRulesProfile.POSITIONED_COC7.value
    waiting = (snapshot.get("player_turn_status") or {}).get("chase_investigation_pending")
    in_attack = _pending_attack(session_id, snapshot, chase)
    if waiting:
        abort = '<p class="feedback-panel">还有人的行动没处理完，先处理它。</p>'
    elif in_attack:
        abort = ""
    else:
        abort = _post(session_id, snapshot, "decision", _hidden(decision="abort"), button="叫停这场追逐", tone="ghost")
    return f"""
      <article id="keeper-chase-control" class="list-card">
        <div class="list-head"><h3>{"调查员在逃" if escaping else "调查员在追"}</h3>
          <span class="tag warn">第 {int(chase.get("round_number") or 1)} 轮</span></div>
        <p><strong>{escape(_status_line(chase, names, positioned))}</strong></p>
        <p>距离 {int(chase.get("current_gap") or 0)}，到 {int(chase.get("escape_threshold") or 0)} 就逃掉。
          路上的障碍：{escape(chase_obstacle_summary(chase))}</p>
        {in_attack or _decision(session_id, snapshot, chase, escaping)}
        {_people_table(chase, names, positioned)}
        {_npc_quarry_turn(session_id, snapshot)}
        {"" if positioned else _stage(session_id, snapshot, chase)}
        {_course(session_id, snapshot)}
        {_history(chase, names, positioned)}
        {_exits(session_id, snapshot)}
        {abort}
      </article>
    """


def _status_line(chase: dict[str, Any], names: dict[str, str], positioned: bool) -> str:
    status = chase.get("status")
    pursuers = [p for p in chase.get("pursuers") or [] if p.get("actor_id") not in (chase.get("withdrawn_actor_ids") or [])]
    if status == "setup":
        left = [names.get(str(p["actor_id"]), "调查员") for p in pursuers if p.get("speed_check_adjustment") is None]
        return f"等{'、'.join(left)}掷体质，看谁跑得快。" if left else "先掷体质，看谁跑得快。"
    if status == "awaiting_keeper_resolution":
        return "等你决定。"
    if positioned:
        return f"轮到{names.get(str(chase.get('current_turn_actor_id') or ''), '下一位')}。"
    left = [names.get(str(p["actor_id"]), "调查员") for p in pursuers if p["actor_id"] not in (chase.get("acted_actor_ids") or [])]
    return f"等{'、'.join(left)}掷骰。" if left else "这一轮都掷过了。"


def _people_table(chase: dict[str, Any], names: dict[str, str], positioned: bool) -> str:
    acted = {str(actor) for actor in chase.get("acted_actor_ids") or []}
    gone = set(chase.get("withdrawn_actor_ids") or [])
    current = str(chase.get("current_turn_actor_id") or "")

    def rate(base: Any, adjusted: Any) -> str:
        return str(base or "—") if adjusted in (None, base) else f"{base} → {adjusted}"

    if not positioned:
        rows = [(f"{chase.get('quarry_name') or '对方'}", str(chase.get("quarry_movement_rate") or "—"), "")] + [
            (names.get(str(p["actor_id"]), "调查员"), str(p.get("movement_rate") or "—"),
             "已经退出" if p["actor_id"] in gone else "掷过了" if p["actor_id"] in acted else "还没掷")
            for p in chase.get("pursuers") or []]
        head = ("", "移动力", "")
    else:
        head = ("", "移动力", "第几格", "行动点", "")
        turn = chase.get("quarry_turn") or {}
        rows = [(str(chase.get("quarry_name") or "对方"),
                 rate(chase.get("quarry_movement_rate"), chase.get("quarry_adjusted_movement_rate")),
                 str(chase.get("quarry_position") or 0), str(turn.get("movement_actions_remaining", "—")),
                 "轮到他" if current and current == chase.get("quarry_id") else "")]
        for p in chase.get("pursuers") or []:
            actor = str(p["actor_id"])
            if actor in gone:
                note = "已经退出"
            elif p.get("speed_check_adjustment") is None:
                note = "还没掷体质"
            elif not p.get("qualified"):
                note = "太慢，追不上"
            else:
                note = "轮到他" if actor == current else "这一轮动过了" if actor in acted else ""
            rows.append((names.get(actor, "调查员"), rate(p.get("movement_rate"), p.get("adjusted_movement_rate")),
                         str(p.get("position") or 0),
                         f"{p.get('movement_actions_remaining') or 0}/{p.get('movement_actions_per_round') or 0}", note))
    return (
        '<div class="table-wrap"><table><thead><tr>' + "".join(f"<th>{cell}</th>" for cell in head) + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>" for row in rows)
        + "</tbody></table></div>"
    )


def _pending_attack(session_id: str, snapshot: dict[str, Any], chase: dict[str, Any]) -> str:
    if shot := chase.get("pending_investigator_npc_firearm_attack"):
        moving = shot.get("firing_mode") != ChaseFirearmMode.STOP_AND_SHOOT.value
        return (
            f'<div class="feedback-panel"><h4>{escape(str(shot.get("actor_display_name") or "调查员"))}要开枪</h4>'
            f'<p>{escape(str(shot.get("weapon_name") or "火器"))}，{int(shot.get("shot_count") or 1)} 发，'
            f'打{escape(str(shot.get("target_npc_display_name") or "对方"))}。'
            f'{"边跑边开枪，每枪多 1 个惩罚骰。" if moving else "停下来开枪。"}</p></div>'
            + _post(session_id, snapshot, "firearm-resolution",
                    _hidden(npc_id=shot.get("target_npc_id") or "", range_confirmed="true")
                    + '<label>两人隔多远（英尺）<input name="distance_feet" type="number" min="0" max="12000" value="30" required /></label>',
                    button="就按这个距离掷骰")
        )
    if blow := chase.get("pending_investigator_npc_melee_attack"):
        def defend(mode: str, label: str) -> str:
            return _post(session_id, snapshot, "melee-defense",
                         _hidden(npc_id=blow.get("target_npc_id") or "", defense_mode=mode, response_confirmed="true"), button=label)
        return (
            f'<div class="feedback-panel"><h4>{escape(str(blow.get("actor_display_name") or "调查员"))}追到身边，动手了</h4>'
            f'<p>用{escape(str(blow.get("weapon_name") or "徒手"))}打{escape(str(blow.get("target_npc_display_name") or "对方"))}。'
            '他怎么应对？没有行动点也能闪避或反击。</p></div>'
            f'<div class="toolbar">{defend("dodge", "闪避")}{defend("counterattack", "反击")}</div>'
        )
    return ""


def _decision(session_id: str, snapshot: dict[str, Any], chase: dict[str, Any], escaping: bool) -> str:
    if chase.get("status") != "awaiting_keeper_resolution":
        return ""
    candidate = chase.get("outcome_candidate")

    def choose(decision: str, label: str, tone: str = "secondary") -> str:
        return _post(session_id, snapshot, "decision", _hidden(decision=decision), button=label, tone=tone)

    caught = choose("confirm_caught", "被追上了" if escaping else "追上了", "")
    escaped = choose("confirm_escaped", "跑掉了", "")
    says, offered = {
        "caught": ("调查员被追到身边了。" if escaping else "追到身边了。", caught),
        "escaped": ("距离已经拉得够开。", escaped),
    }.get(str(candidate), ("追了很多轮还没分出胜负。", caught + escaped))
    return (f'<div class="feedback-panel"><h4>你来决定</h4><p>{says}</p>'
            f'<div class="toolbar">{offered}{choose("continue", "再追一轮", "ghost")}</div></div>')


def _npc_quarry_turn(session_id: str, snapshot: dict[str, Any]) -> str:
    if (snapshot.get("chase_context") or {}).get("quarry_kind") != "npc":
        return ""
    return render_quarry_turn(session_id, snapshot, keeper=True)


def _stage(session_id: str, snapshot: dict[str, Any], chase: dict[str, Any]) -> str:
    stages = [item for item in chase.get("stage_history") or [] if isinstance(item, dict)]
    goal = str((stages[-1] if stages else {}).get("public_goal") or "追上目标")
    parts = [f"<p>现在要做到：{escape(goal)}</p>"]
    if chase.get("status") == ChaseStatus.ACTIVE.value:
        if chase.get("acted_actor_ids"):
            parts.append('<p class="helper">这一轮已经有人掷骰了，下一轮再改目标。</p>')
        else:
            options = "".join(
                f'<option value="{value}"{" selected" if chase.get("difficulty") == value else ""}>{label}</option>'
                for value, label in (("regular", "普通"), ("hard", "困难"), ("extreme", "极难")))
            parts.append(
                "<details><summary>换一个目标或障碍</summary>"
                + _post(session_id, snapshot, "stage", (
                    '<label>现在要做到什么（玩家看得到）<input name="public_stage_goal" maxlength="120" '
                    f'value="{escape(goal, quote=True)}" required /></label>'
                    '<label>眼前的障碍（玩家看得到）<input name="risk_node_label" maxlength="120" '
                    f'value="{escape(str(chase.get("obstacle_label") or ""), quote=True)}" required /></label>'
                    f'<label>难度<select name="difficulty">{options}</select></label>'), button="保存")
                + "</details>")
    if len(stages) > 1:
        parts.append("<details><summary>之前的目标</summary><ul class=\"meta-list\">" + "".join(
            f'<li>第 {int(item.get("started_round") or 1)} 轮起：{escape(str(item.get("public_goal") or ""))}'
            f'（{escape(str(item.get("risk_node_label") or ""))}，{difficulty_label(item.get("difficulty") or "regular")}难度）</li>'
            for item in stages) + "</ul></details>")
    return "".join(parts)


def _history(chase: dict[str, Any], names: dict[str, str], positioned: bool) -> str:
    def items(key: str, last: int) -> Iterable[dict[str, Any]]:
        return [item for item in chase.get(key) or [] if isinstance(item, dict)][-last:]

    def who(item: dict[str, Any]) -> str:
        return escape(str(item.get("actor_display_name") or item.get("display_name") or names.get(str(item.get("actor_id")), "调查员")))

    def at(item: dict[str, Any]) -> str:
        return f'第 {int(item.get("round_number") or 1)} 轮：'

    def total(item: dict[str, Any]) -> str:
        return escape(str((item.get("roll") or {}).get("total") or "—"))

    quarry = escape(str(chase.get("quarry_name") or "对方"))
    lines: list[str] = []
    if not positioned:
        lines += [f'{at(item)}{who(item)}掷{escape(str(item.get("skill_name") or "技能"))}，掷出 {total(item)}，'
                  f'距离 {int(item.get("gap_before") or 0)} → {int(item.get("gap_after") or 0)}'
                  for item in items("action_history", 6)]
    else:
        lines += [f'{who(item)}掷体质，掷出 {total(item)}，移动力 {int(item.get("base_movement_rate") or 0)} → '
                  f'{int(item.get("adjusted_movement_rate") or 0)}' for item in items("speed_check_history", 4)]
        lines += [f'敏捷一样，{who(item)}掷出 {total(item)} 定先后' for item in items("dexterity_tie_break_history", 10)]
        lines += [f'{at(item)}{who(item)}' + (
            "停在原地" if item.get("action_type") == ChaseActionType.END_TURN.value else
            f'从第 {int(item.get("position_before") or 0)} 格跑到第 {int(item.get("position_after") or 0)} 格')
            for item in items("movement_history", 6)]
        lines += [f'{at(item)}{quarry}从第 {int(item.get("position_before") or 0)} 格跑到第 {int(item.get("position_after") or 0)} 格'
                  for item in items("quarry_movement_history", 4)]
        lines += [f'{at(item)}{who(item)}用{escape(str(item.get("weapon_name") or "徒手"))}攻击，'
                  f'{_ATTACK_RESULTS.get(str(item.get("attack_resolution")), "已经处理")}，伤害 {int(item.get("final_damage") or 0)}'
                  for item in items("melee_conflict_history", 4)]
        lines += [f'{at(item)}{who(item)}用{escape(str(item.get("weapon_name") or "火器"))}开了 {int(item.get("shots_fired") or 0)} 枪，'
                  f'打中 {sum(1 for shot in item.get("shot_results") or [] if shot.get("success"))} 枪，伤害 {int(item.get("final_damage") or 0)}'
                  for item in items("firearm_conflict_history", 4)]
    if not lines:
        return ""
    return ('<details><summary>追逐经过</summary><ul class="meta-list">'
            + "".join(f"<li>{line}</li>" for line in lines) + "</ul></details>")


def _start_form(session_id: str, snapshot: dict[str, Any]) -> str:
    combat = snapshot.get("combat_context") or {}
    session_status = str(snapshot.get("status") or SessionStatus.PLANNED.value)
    state_version = int(snapshot.get("state_version") or 0)
    operator_id = str(snapshot.get("keeper_id") or "")

    candidate_options: list[tuple[str, str]] = []
    for npc in (snapshot.get("scenario") or {}).get("npcs") or []:
        if isinstance(npc, dict) and npc.get("npc_id"):
            if snapshot.get("investigator_scenes"):
                runtime = ((snapshot.get("canonical_state") or {}).get("npc_runtime") or {}).get(npc["npc_id"]) or {}
                if (
                    not runtime.get("present_in_scene")
                    or runtime.get("active_scene_id") != (snapshot.get("current_scene") or {}).get("scene_id")
                ):
                    continue
            candidate_options.append(
                (
                    str(npc["npc_id"]),
                    str(npc.get("name") or "没有名字的人物"),
                )
            )
    for participant in snapshot.get("participants") or []:
        if (
            isinstance(participant, dict)
            and participant.get("actor_id")
            and participant.get("kind") == "human"
            and str(((snapshot.get("investigator_scenes") or {}).get(participant["actor_id"])
                     or snapshot.get("current_scene") or {}).get("scene_id") or "")
            == str((snapshot.get("current_scene") or {}).get("scene_id") or "")
        ):
            rate = (participant.get("character") or {}).get("movement_rate")
            hint = f" · 移动力 {rate}" if isinstance(rate, int) else ""
            candidate_options.append(
                (
                    str(participant["actor_id"]),
                    f"调查员 {participant.get('display_name') or ''}{hint}",
                )
            )
    option_html = "".join(
        f'<option value="{escape(candidate_id)}">{escape(label)}</option>'
        for candidate_id, label in candidate_options
    )
    investigator_choices = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="chase_actor_{escape(str(item["actor_id"]), quote=True)}" '
        f'value="true" checked />{escape(str(item.get("display_name") or "调查员"))}</label>'
        for item in snapshot.get("participants") or []
        if item.get("kind") == "human" and str(
            ((snapshot.get("investigator_scenes") or {}).get(item["actor_id"])
             or snapshot.get("current_scene") or {}).get("scene_id") or ""
        ) == str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    )
    start_disabled_reason = ""
    if session_status != SessionStatus.ACTIVE.value:
        start_disabled_reason = "开场之后才能追逐。"
    elif combat and str(combat.get("status") or CombatStatus.ACTIVE.value) == CombatStatus.ACTIVE.value:
        start_disabled_reason = "先结束战斗，才能开始追逐。"
    elif not candidate_options:
        start_disabled_reason = "这里没有可以追的人。"
    return (
        f"""
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/start">
          <input type="hidden" name="operator_id" value="{escape(operator_id)}" />
          <input type="hidden" name="expected_state_version" value="{escape(str(state_version))}" />
          <div class="field-grid">
            <label>谁追谁
              <select name="direction">
                <option value="pursuit">调查员追他</option>
                <option value="escape">他追调查员</option>
              </select>
            </label>
            <label>对方是谁<select name="quarry_id">{option_html}</select></label>
          </div>
          <input type="hidden" name="participant_selection" value="explicit" />
          <fieldset><legend>哪些调查员参加</legend><div class="people-choice">{investigator_choices}</div></fieldset>
          <div class="field-grid">
            <label>眼前的障碍<input name="obstacle_label" maxlength="120" value="拥挤的街道" required /></label>
            <label>有多难过去
              <select name="difficulty">
                <option value="regular">普通</option>
                <option value="hard">困难</option>
                <option value="extreme">极难</option>
              </select>
            </label>
            <label data-when="direction=pursuit">怎么算
              <select name="rules_profile">
                <option value="{ChaseRulesProfile.LEGACY_GAP.value}" selected>简单：每人每轮掷一次，拉开或追近</option>
                <option value="{ChaseRulesProfile.POSITIONED_COC7.value}">详细：一格一格跑，用行动点</option>
              </select>
            </label>
          </div>
          <div data-when="direction=pursuit"><div class="field-grid" data-when="rules_profile={ChaseRulesProfile.POSITIONED_COC7.value}">
            <label>对方的敏捷<input name="quarry_dexterity" type="number" min="1" max="99" value="50" /></label>
            <label>对方跑得怎么样
              <select name="quarry_speed_check_adjustment">
                <option value="0">正常：移动力不变</option>
                <option value="1">特别快：移动力 +1</option>
                <option value="-1">慢了：移动力 -1</option>
              </select>
            </label>
            <label>没过障碍会怎样
              <select name="obstacle_kind">
                <option value="{ChaseObstacleKind.HAZARD.value}">还是过去了，但丢掉 1D3 个行动点</option>
                <option value="{ChaseObstacleKind.BARRIER.value}">停在前一格</option>
              </select>
            </label>
          </div></div>
          <details>
            <summary>改目标、距离、速度和轮数</summary>
            <div class="field-grid">
            <label>玩家看到的目标<input name="public_stage_goal" maxlength="120" value="追上目标" required /></label>
            <label>对方的移动力<input name="quarry_movement_rate" type="number" min="1" max="12" value="{STANDARD_MOVEMENT_RATE}" required /></label>
            <label>一开始差几格<input name="starting_lead" type="number" min="1" max="19" value="2" required /></label>
            <label>拉开几格算逃掉<input name="escape_threshold" type="number" min="2" max="20" value="8" required /></label>
            <label>最多几轮<input name="max_rounds" type="number" min="1" max="20" value="6" required /></label>
            </div>
          </details>
          <button class="button-button secondary" type="submit">开始追逐</button>
        </form>
        """
        if not start_disabled_reason
        else f'<p class="empty">{escape(start_disabled_reason)}</p>'
    )


def _course(session_id: str, snapshot: dict[str, Any]) -> str:
    chase = snapshot.get('chase_context') or {}
    if chase.get('rules_profile') != 'positioned_coc7' or chase.get('status') != 'active':
        return ''
    blocked = (snapshot.get('status') != 'active'
               or (snapshot.get('player_turn_status') or {}).get('chase_investigation_pending')
               or chase.get('pending_investigator_npc_melee_attack')
               or chase.get('pending_investigator_npc_firearm_attack')
               or any(s.get('pending_damage_context') for s in (snapshot.get('character_states') or {}).values()))
    parts = ['<section id="keeper-chase-course"><h4>路上的障碍</h4>'
             '<p>门开了、路障搬走了，就在这里清掉，后面的人不用再检定。</p>']
    if blocked:
        parts.append('<p>先把还没处理完的检定、攻击或伤害处理掉。</p>')
    else:
        next_position = max([int(chase.get('quarry_position') or 0),
                            *[int(p.get('position') or 0) for p in chase.get('pursuers') or []]]) + 1
        if next_position <= 1000 and len(chase.get('obstacles') or []) < 20:
            parts.append(f'''<details><summary>在前面放一个障碍</summary>
                <form method="post" class="form-stack"
                  action="/app/sessions/{escape(session_id, quote=True)}/keeper/chase/obstacle/place">
                  <input type="hidden" name="operator_id" value="{escape(snapshot['keeper_id'], quote=True)}">
                  <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
                  <input type="hidden" name="chase_id" value="{escape(chase['chase_id'], quote=True)}">
                  <label>是什么（玩家看得到）<input name="label" maxlength="120" required></label>
                  <label>在第几格<input name="position" type="number" min="{next_position}" max="1000" value="{next_position}" required></label>
                  <label>类型<select name="kind"><option value="hazard">危险：失败也能过去，但会受伤或耽误</option>
                    <option value="barrier">障碍：失败就被挡住</option></select></label>
                  <label>难度<select name="difficulty"><option value="regular">普通</option>
                    <option value="hard">困难</option><option value="extreme">极难</option></select></label>
                  <input type="hidden" name="placement_confirmed" value="true" />
                  <button class="button-button" type="submit">放在这里</button></form></details>''')
        for obstacle in chase.get('obstacles') or []:
            if obstacle.get('removed'):
                continue
            parts.append(f'''<form method="post" class="list-card form-stack"
                action="/app/sessions/{escape(session_id, quote=True)}/keeper/chase/obstacle/remove">
                <h5>{escape(obstacle['label'])} · 第 {int(obstacle['position'])} 格</h5>
                <input type="hidden" name="operator_id" value="{escape(snapshot['keeper_id'], quote=True)}">
                <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}">
                <input type="hidden" name="chase_id" value="{escape(chase['chase_id'], quote=True)}">
                <input type="hidden" name="obstacle_id" value="{escape(obstacle['obstacle_id'], quote=True)}">
                <label>怎么清掉的（可以不写）<input name="reason" maxlength="300"></label>
                <input type="hidden" name="removal_confirmed" value="true" />
                <button class="button-button" type="submit">清掉</button></form>''')
    return ''.join(parts) + '</section>'


def _exits(session_id: str, snapshot: dict[str, Any]) -> str:
    chase = snapshot.get('chase_context') or {}
    if chase.get('status') not in {'setup', 'active'}:
        return ''
    if (snapshot.get('player_turn_status') or {}).get('chase_investigation_pending'):
        return '<p class="helper">先处理完这次检定，再退出。</p>'
    if (chase.get('pending_investigator_npc_melee_attack')
            or chase.get('pending_investigator_npc_firearm_attack')
            or any(state.get('pending_damage_context') for state in (snapshot.get('character_states') or {}).values())):
        return '<p class="helper">先处理完这次攻击和伤害，再让他退出。</p>'
    withdrawn = set(chase.get('withdrawn_actor_ids') or [])
    forms = []
    for entry in chase.get('pursuers') or []:
        actor = str(entry['actor_id'])
        if actor in withdrawn:
            continue
        forms.append(f'''<details class="subsection"><summary>{escape(str(entry['display_name']))}</summary>
          <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/chase/participant-exit">
            <input type="hidden" name="operator_id" value="{escape(str(snapshot.get('keeper_id') or ''), quote=True)}">
            <input type="hidden" name="expected_state_version" value="{int(snapshot.get('state_version') or 0)}">
            <input type="hidden" name="chase_id" value="{escape(str(chase.get('chase_id') or ''), quote=True)}">
            <input type="hidden" name="actor_id" value="{escape(actor, quote=True)}">
            <label>为什么停下，停在哪里（只有本人和主持人看得到）<textarea name="reason" maxlength="200" rows="2" required></textarea></label>
            <input type="hidden" name="exit_confirmed" value="true">
            <button class="button-button secondary" type="submit">让他退出追逐</button>
          </form></details>''')
    return ('<section id="keeper-chase-participant-exits"><h4>有人不追了</h4>'
            '<p class="helper">只有这个人停下，其他人接着追。退出后不能再加入这场追逐。</p>'
            + ''.join(forms) + '</section>')
