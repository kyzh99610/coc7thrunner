"""The player's side of a chase."""
from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.api.web_chase import chase_names, chase_obstacle_summary, chase_result_label, render_quarry_turn
from coc_runner.domain.chase import (
    ChaseActionType,
    ChaseDirection,
    ChaseFirearmMode,
    ChaseObstacleKind,
    ChaseQuarryKind,
    ChaseRulesProfile,
)
from coc_runner.domain.models import CharacterMeleeWeaponProfile, CharacterWeaponProfile, SessionStatus
from coc_runner.domain.combat import (
    format_melee_damage_profile,
    resolve_firearm_max_shots_per_round,
    resolve_investigator_combat_skill_value,
    resolve_investigator_firearm_skill_value,
    resolve_investigator_melee_weapon_skill_value,
)


def render_investigator_chase(
    *,
    session_id: str,
    viewer_id: str,
    view: dict[str, Any],
    participant: dict[str, Any],
    skill_options: list[tuple[str, int]],
    session_status: str,
) -> str:
    chase = view.get("chase_context") or {}
    if not chase:
        return ""
    names = chase_names(chase, view.get("participants") or [])

    def actor_name(actor_id: Any) -> str:
        return names.get(str(actor_id), "对方") if actor_id else "所有人掷体质"

    if viewer_id in (chase.get('withdrawn_actor_ids') or []):
        return ('<section id="investigator-chase-control" class="surface"><h2>追逐</h2>'
                '<p>你已经退出这场追逐。接下来在哪里、做什么，和主持人说。</p></section>')
    if (chase.get('status') in {'setup', 'active', 'awaiting_keeper_resolution'}
            and view.get('active_action_block_reason')
            and (chase.get('quarry_id') == viewer_id
                 or any(p.get('actor_id') == viewer_id for p in chase.get('pursuers') or []))):
        return ('<section id="investigator-chase-control" class="surface"><h2>追逐</h2>'
                f'<p>{escape(str(view["active_action_block_reason"]))}</p>'
                '<p>请先处理伤势。</p></section>')
    own_state = view.get('own_character_state') or {}
    own_attendance = (view.get('participant_attendance') or {}).get(viewer_id) or {}
    if (chase.get('status') in {'setup', 'active'}
            and any(entry.get('actor_id') == viewer_id for entry in chase.get('pursuers') or [])
            and (own_state.get('current_hit_points') == 0 or own_state.get('is_unconscious')
                 or own_state.get('is_dying') or own_state.get('death_confirmed')
                 or own_state.get('pending_damage_context')
                 or own_attendance.get('status', 'present') != 'present'
                 or any(effect.get('effect') in {'restrain', 'knock_down'}
                        for effect in own_state.get('fighting_maneuver_effects') or []))):
        return ('<section id="investigator-chase-control" class="surface"><h2>追逐</h2>'
                '<p>你现在追不动了。先处理伤势或束缚，或者请主持人让你退出。</p></section>')
    chase_status = str(chase.get("status") or "")
    escaping = chase.get("direction") == ChaseDirection.ESCAPE.value
    rules_profile = str(chase.get("rules_profile") or ChaseRulesProfile.LEGACY_GAP.value)
    positioned = rules_profile == ChaseRulesProfile.POSITIONED_COC7.value
    if positioned and chase.get('quarry_id') == viewer_id:
        return render_quarry_turn(session_id, view, keeper=False, participant=participant)
    if positioned and (view.get('player_turn_status') or {}).get('chase_investigation_pending'):
        prompt_waiting = any((p.get('structured_action') or {}).get('chase_action_context')
                             for p in (view.get('player_turn_status') or {}).get('ordinary_check_prompts') or [])
        return ('<section id="investigator-chase-control" class="surface"><h2>追逐</h2>'
                + ('<p>先掷主持人要的那次骰。</p><a href="#investigator-requested">去掷骰</a>'
                   if prompt_waiting else '<p>掷过骰了，等主持人说结果。</p>')
                + '</section>')
    pursuer = next(
        (
            item
            for item in chase.get("pursuers") or []
            if isinstance(item, dict) and item.get("actor_id") == viewer_id
        ),
        None,
    )
    acted = viewer_id in {str(item) for item in chase.get("acted_actor_ids") or []}
    pending_chase_melee = (
        chase.get("pending_investigator_npc_melee_attack") or {}
    )
    pending_chase_firearm = (
        chase.get("pending_investigator_npc_firearm_attack") or {}
    )
    skill_option_html = "".join(
        f'<option value="{escape(skill_name)}">{escape(skill_name)}（{escape(str(score))}）</option>'
        for skill_name, score in skill_options
        if score > 0
    )
    obstacle = next(
        (item for item in chase.get("obstacles") or [] if isinstance(item, dict) and not item.get('removed')),
        None,
    )
    chase_melee_weapon_options = ""
    chase_firearm_weapon_options = ""
    if positioned:
        chase_skills = dict(skill_options)
        attributes = (participant.get("character") or {}).get("attributes") or {}
        chase_brawl_value = resolve_investigator_combat_skill_value(
            skill_name="格斗（斗殴）",
            skills=chase_skills,
            dexterity=int(attributes.get("dexterity") or 1),
        )
        chase_melee_options: list[tuple[str, str]] = [
            ("", f"徒手 · 格斗（斗殴） {chase_brawl_value} · 1d3+DB")
        ]
        for weapon_item in (
            (participant.get("character") or {}).get("melee_weapons") or []
        ):
            if not isinstance(weapon_item, dict):
                continue
            try:
                weapon = CharacterMeleeWeaponProfile.model_validate(weapon_item)
                skill_value = resolve_investigator_melee_weapon_skill_value(
                    skill_name=weapon.skill_name,
                    skills=chase_skills,
                    card_skill_value=weapon.card_skill_value,
                )
            except ValueError:
                continue
            chase_melee_options.append(
                (
                    weapon.weapon_id,
                    (
                        f"{weapon.name} · {weapon.skill_name} {skill_value} · "
                        f"{format_melee_damage_profile(damage_expression=weapon.damage_expression, damage_bonus_mode=weapon.damage_bonus_mode)}"
                    ),
                )
            )
        chase_melee_weapon_options = "".join(
            f'<option value="{escape(weapon_id, quote=True)}">{escape(label)}</option>'
            for weapon_id, label in chase_melee_options
        )
        chase_firearm_options: list[tuple[str, str]] = []
        own_weapon_states = (
            (view.get("own_character_state") or {}).get("weapon_states") or {}
        )
        for weapon_item in (participant.get("character") or {}).get("weapons") or []:
            if not isinstance(weapon_item, dict):
                continue
            try:
                weapon = CharacterWeaponProfile.model_validate(weapon_item)
                skill_value = resolve_investigator_firearm_skill_value(
                    skill_name=weapon.skill_name,
                    skills=chase_skills,
                    card_skill_value=weapon.card_skill_value,
                )
                max_shots = resolve_firearm_max_shots_per_round(
                    weapon.attacks_per_round
                )
            except ValueError:
                continue
            runtime = own_weapon_states.get(weapon.weapon_id) or {}
            loaded_ammo = int(runtime.get("loaded_ammo") or 0)
            if loaded_ammo < 1 or runtime.get("malfunctioned"):
                continue
            chase_firearm_options.append(
                (
                    weapon.weapon_id,
                    (
                        f"{weapon.name} · {weapon.skill_name} {skill_value} · "
                        f"每轮至多 {max_shots} 发 · 弹仓 {loaded_ammo}"
                    ),
                )
            )
        chase_firearm_weapon_options = "".join(
            f'<option value="{escape(weapon_id, quote=True)}">{escape(label)}</option>'
            for weapon_id, label in chase_firearm_options
        )
    action_html = ""
    if positioned:
        if chase_status == "setup":
            if pursuer is None:
                action_html = '<p class="empty">这场追逐里没有你。</p>'
            elif pursuer.get("speed_check_adjustment") is None:
                action_html = f"""
                  <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                    <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                    <input type="hidden" name="action_type" value="{ChaseActionType.SPEED_CHECK.value}" />
                    <button class="button-button secondary" type="submit">掷体质，看你跑多快</button>
                  </form>
                  <p class="helper">极难成功以上移动力 +1，失败 -1。</p>
                """
            else:
                action_html = '<p class="empty">掷好了，等其他人。</p>'
        elif chase_status == "active":
            if pursuer is None:
                action_html = '<p class="empty">这场追逐里没有你。</p>'
            elif not pursuer.get("qualified"):
                action_html = '<p class="empty">你跑得没有对方快，追不上。</p>'
            elif pending_chase_firearm:
                if str(pending_chase_firearm.get("actor_id") or "") == viewer_id:
                    spent = int(
                        pending_chase_firearm.get("movement_actions_spent") or 0
                    )
                    action_html = f"""
                      <div class="feedback-panel">
                        <h4>你要开枪，等主持人判断距离</h4>
                        <p>用{escape(str(pending_chase_firearm.get('weapon_name') or '枪'))}打{escape(str(chase.get('quarry_name') or '对方'))}，{escape(str(pending_chase_firearm.get('shot_count') or 1))} 发。</p>
                        <p class="helper">用掉了 {escape(str(spent))} 个行动点。</p>
                      </div>
                    """
                else:
                    action_html = '<p class="empty">队友要开枪，等主持人判断距离。</p>'
            elif str(chase.get("current_turn_actor_id") or "") != viewer_id:
                action_html = f'<p class="empty">现在轮到{escape(actor_name(chase.get("current_turn_actor_id")))}。</p>'
            elif int(pursuer.get("movement_actions_remaining") or 0) < 1:
                action_html = f'''<p>行动点用完了。</p>
                  <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                    <input type="hidden" name="expected_state_version" value="{int(view.get('state_version') or 0)}">
                    <input type="hidden" name="action_type" value="end_turn">
                    <input type="hidden" name="positions_to_move" value="0">
                    <button class="button-button" type="submit">结束这一轮</button>
                  </form>'''
            elif session_status == SessionStatus.ACTIVE.value:
                max_actions = int(pursuer.get("movement_actions_remaining") or 1)
                cautious_option_html = '<option value="0">不放慢</option>'
                if (
                    obstacle is not None
                    and obstacle.get("kind") == ChaseObstacleKind.HAZARD.value
                    and viewer_id
                    not in {
                        str(actor_id)
                        for actor_id in obstacle.get("cleared_by_actor_ids") or []
                    }
                    and int(pursuer.get("position") or 0)
                    < int(obstacle.get("position") or 0)
                    <= int(pursuer.get("position") or 0) + max_actions
                ):
                    max_cautious_actions = min(2, max(0, max_actions - 1))
                    cautious_option_html += "".join(
                        f'<option value="{action_points}">用 {action_points} 个行动点，加 {action_points} 个奖励骰</option>'
                        for action_points in range(1, max_cautious_actions + 1)
                    )
                optional_skill_options = (
                    '<option value="">前面没有障碍</option>'
                    + skill_option_html
                )
                current_round = int(chase.get("round_number") or 1)
                already_attacked = any(
                    isinstance(item, dict)
                    and str(item.get("actor_id") or "") == viewer_id
                    and int(item.get("round_number") or 0) == current_round
                    for item in (
                        list(chase.get("melee_conflict_history") or [])
                        + list(chase.get("firearm_conflict_history") or [])
                    )
                )
                firearm_action_html = ""
                if (
                    str(chase.get("quarry_kind") or ChaseQuarryKind.NPC.value)
                    == ChaseQuarryKind.NPC.value
                    and chase_firearm_weapon_options
                    and not already_attacked
                ):
                    firearm_action_html = f"""
                      <div class="feedback-panel">
                        <h4>开枪</h4>
                      </div>
                      <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/firearm-attack">
                        <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                        <label>用什么枪<select name="weapon_id" required>{chase_firearm_weapon_options}</select></label>
                        <label>开几枪<input name="shot_count" type="number" min="1" max="20" value="1" required /></label>
                        <label>怎么开枪
                          <select name="firing_mode">
                            <option value="{ChaseFirearmMode.STOP_AND_SHOOT.value}">停下来开枪（用 1 个行动点）</option>
                            <option value="{ChaseFirearmMode.SHOOT_WHILE_MOVING.value}">边跑边开枪（不用行动点，每枪多 1 个惩罚骰）</option>
                          </select>
                        </label>
                        <button class="button-button secondary" type="submit">开枪</button>
                      </form>
                      <p class="helper">一轮只能攻击一次。主持人判断距离后再掷骰。</p>
                    """
                elif already_attacked:
                    firearm_action_html = '<p class="helper">这一轮已经攻击过了。</p>'
                action_html = f"""
                  <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                    <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                    <input type="hidden" name="action_type" value="{ChaseActionType.MOVE.value}" />
                    <label>往前几格<input name="positions_to_move" type="number" min="1" max="{escape(str(max_actions))}" value="1" required /></label>
                    <label>放慢脚步换奖励骰
                      <select name="cautious_action_points">
                        {cautious_option_html}
                      </select>
                    </label>
                    <label>过障碍用什么技能<select name="skill_name">{optional_skill_options}</select></label>
                    <button class="button-button secondary" type="submit">往前跑</button>
                  </form>
                  <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                    <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                    <input type="hidden" name="action_type" value="{ChaseActionType.END_TURN.value}" />
                    <input type="hidden" name="positions_to_move" value="0" />
                    <button class="button-button ghost" type="submit">停在这里，结束这一轮</button>
                  </form>
                  <p class="helper">一格用 1 个行动点，还剩 {escape(str(max_actions))} 点。</p>
                  {firearm_action_html}
                """
            else:
                action_html = '<p class="empty">主持人继续之后才能移动。</p>'
        elif chase_status == "awaiting_keeper_resolution":
            contact_actor_id = str(chase.get("contact_actor_id") or "")
            current_round = int(chase.get("round_number") or 1)
            already_attacked = any(
                isinstance(item, dict)
                and str(item.get("actor_id") or "") == viewer_id
                and int(item.get("round_number") or 0) == current_round
                for item in (
                    list(chase.get("melee_conflict_history") or [])
                    + list(chase.get("firearm_conflict_history") or [])
                )
            )
            remaining_actions = int(
                (pursuer or {}).get("movement_actions_remaining") or 0
            )
            if pending_chase_melee:
                if str(pending_chase_melee.get("actor_id") or "") == viewer_id:
                    action_html = f"""
                      <div class="feedback-panel">
                        <h4>你出手了</h4>
                        <p>用{escape(str(pending_chase_melee.get('weapon_name') or '徒手'))}打{escape(str(chase.get('quarry_name') or '对方'))}。</p>
                        <p class="helper">等主持人替对方选闪避或反击。</p>
                      </div>
                    """
                else:
                    action_html = '<p class="empty">队友正在攻击，等主持人决定对方怎么防御。</p>'
            elif contact_actor_id != viewer_id:
                action_html = '<p class="empty">追逐到了关键时刻，等主持人决定。</p>'
            elif already_attacked:
                action_html = '<p class="empty">这一轮已经攻击过了，等主持人。</p>'
            elif str(chase.get("quarry_kind") or ChaseQuarryKind.NPC.value) != ChaseQuarryKind.NPC.value:
                action_html = '<p class="empty">你追上了，等主持人决定后续。</p>'
            elif remaining_actions < 1:
                action_html = '<p class="empty">你追上了，但行动点用完了，等主持人。</p>'
            elif session_status != SessionStatus.ACTIVE.value:
                action_html = '<p class="empty">主持人继续之后才能攻击。</p>'
            else:
                action_html = f"""
                  <div class="feedback-panel">
                    <h4>你追上了</h4>
                    <p>还剩 {escape(str(remaining_actions))} 个行动点。可以用 1 点攻击，也可以不攻击，等主持人。</p>
                  </div>
                  <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/melee-attack">
                    <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                    <label>用什么打<select name="weapon_id">{chase_melee_weapon_options}</select></label>
                    <p class="helper">对方可以闪避或反击。</p>
                    <button class="button-button secondary" type="submit">攻击</button>
                  </form>
                """
        elif chase_status in {"caught", "escaped", "aborted"}:
            action_html = '<p class="empty">追逐结束了。</p>'
        else:
            action_html = '<p class="empty">等主持人。</p>'
    elif chase_status == "active" and pursuer is not None and not acted:
        if session_status == SessionStatus.ACTIVE.value and skill_option_html:
            action_html = f"""
              <form method="post" action="/app/sessions/{escape(session_id)}/investigator/{escape(viewer_id)}/chase/action">
                <input type="hidden" name="expected_state_version" value="{escape(str(view.get('state_version') or 0))}" />
                <label>这一轮用什么技能<select name="skill_name" required><option value="" selected disabled>选一个技能</option>{skill_option_html}</select></label>
                <button class="button-button secondary" type="submit">掷骰</button>
              </form>
            """
        else:
            action_html = '<p class="empty">现在不能掷骰。</p>'
    elif chase_status == "awaiting_keeper_resolution":
        action_html = '<p class="empty">追逐到了关键时刻，等主持人决定。</p>'
    elif chase_status in {"caught", "escaped", "aborted"}:
        action_html = f'<p class="empty">追逐结束：{escape(chase_result_label(chase))}</p>'
    elif pursuer is None:
        action_html = ('<p class="empty">这次逃跑里没有你。</p>' if escaping
                       else '<p class="empty">这场追逐里没有你。</p>')
    elif acted:
        action_html = '<p class="empty">这一轮掷过了，等其他人。</p>'
    else:
        action_html = '<p class="empty">等主持人。</p>'

    obstacle_line = chase_obstacle_summary(chase)
    if positioned:
        chase_intro = ""
        target_detail = (
            f"移动力 {escape(str(chase.get('quarry_adjusted_movement_rate') or chase.get('quarry_movement_rate') or '—'))} "
            f"· 第 {escape(str(chase.get('quarry_position') or 0))} 格"
        )
        own_status = f"第 {escape(str((pursuer or {}).get('position') or 0))} 格"
        own_detail = (
            f"移动力 {escape(str((pursuer or {}).get('adjusted_movement_rate') or (pursuer or {}).get('movement_rate') or '—'))} "
            f"· 行动点 {escape(str((pursuer or {}).get('movement_actions_remaining') or 0))}/"
            f"{escape(str((pursuer or {}).get('movement_actions_per_round') or 0))}"
        )
        turn_detail = f"轮到{escape(actor_name(chase.get('current_turn_actor_id')))}"
    else:
        chase_intro = "每一轮选一个技能来掷，成功就拉近距离。"
        if escaping:
            chase_intro = (
                "你在逃。每一轮选一个技能来掷，成功就拉开距离。"
                if pursuer is not None else
                "队友在逃跑。"
            )
            if chase_status in {"caught", "escaped", "aborted"}:
                chase_intro = "逃跑结束了。"
        target_detail = f"移动力 {escape(str(chase.get('quarry_movement_rate') or '—'))}"
        own_status = "旁观" if pursuer is None else "掷过了" if acted else "还没掷"
        if escaping and pursuer is not None and chase_status in {"caught", "escaped", "aborted"}:
            own_status = chase_result_label(chase)
        own_detail = (
            f"移动力 {escape(str(pursuer.get('movement_rate') or '—'))}"
            if pursuer is not None else ""
        )
        turn_detail = ""
    stages = [
        item for item in chase.get("stage_history") or []
        if isinstance(item, dict)
    ]
    current_stage = stages[-1] if stages else {}
    stage_line = (
        f'<p>现在的目标：'
        f'{escape(str(current_stage.get("public_goal") or "追上目标"))}</p>'
        if not positioned else ""
    )
    return f"""
      <section id="investigator-chase-control" class="surface">
        <div class="surface-header">
          <div><h2>追逐</h2><p>{chase_intro}</p></div>
          <span class="tag warn">第 {escape(str(chase.get('round_number') or 1))} 轮</span>
        </div>
        <div class="metric-grid">
          <article class="metric"><p class="metric-label">{'追兵' if escaping else '目标'}</p><strong>{escape(str(chase.get('quarry_name') or '—'))}</strong><span>{target_detail}</span></article>
          <article class="metric"><p class="metric-label">距离</p><strong>{escape(str(chase.get('current_gap') or 0))}</strong><span>到 {escape(str(chase.get('escape_threshold') or '—'))} 就逃脱</span></article>
          <article class="metric"><p class="metric-label">你</p><strong>{own_status}</strong><span>{own_detail}</span></article>
        </div>
        <p>路上的障碍：{escape(obstacle_line)}</p>
        {stage_line}
        {f'<p>{turn_detail}</p>' if turn_detail else ''}
        {action_html}
      </section>
    """
