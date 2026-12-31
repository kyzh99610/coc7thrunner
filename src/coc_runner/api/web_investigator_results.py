"""What a player just did, shown once at the top of their page."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.api.web_check_prompt import required_difficulty_copy

OUTCOME_LABELS = {
    "critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
    "regular_success": "成功", "success": "成功", "failure": "失败", "fumble": "大失败",
}
_GOOD = frozenset(OUTCOME_LABELS) - {"failure", "fumble"}
_ATTACK_RESULTS = {
    "hit": "命中", "miss": "没打中", "dodge_success": "被闪开了", "counterattack_success": "被反击了",
    "kp_review": "平手，等主持人决定",
}
_FIRING_MODES = {
    "discrete": "单发", "burst": "短点射", "full_auto": "全自动",
    "stop_and_shoot": "停下来射击", "shoot_while_moving": "边跑边射击",
}
_ATTRIBUTES = {
    "strength": "力量", "constitution": "体质", "size": "体型", "dexterity": "敏捷",
    "appearance": "外貌", "intelligence": "智力", "power": "意志", "education": "教育",
}


def outcome_label(value: Any) -> str:
    return OUTCOME_LABELS.get(str(value or ""), str(value or "未知"))


def shown_value(value: Any) -> str:
    return "—" if value is None or value == "" else str(value)


def render_result_card(
    title: str, lines: Sequence[str] = (), *, total: Any = None, target: Any = None, good: bool = True,
) -> str:
    """One result. The number on the die is what players look for first, so it comes first."""
    dice = (
        f'<p class="die" aria-label="掷出 {escape(shown_value(total))}">{escape(shown_value(total))}'
        + (f"<small>/{escape(shown_value(target))}</small>" if target is not None else "") + "</p>"
        if total is not None else ""
    )
    body = "".join(f"<p>{escape(line)}</p>" for line in lines if str(line).strip())
    return (
        f'<section class="feedback-panel roll-result {"success" if good else "warn"}" role="status" data-result>{dice}'
        f"<div><h2>{escape(title)}</h2>{body}</div></section>"
    )


def _roll(payload: Mapping[str, Any], key: str = "roll") -> Mapping[str, Any]:
    return payload.get(key) or {}


def roll_versus(roll: Mapping[str, Any], target: Any) -> str:
    return f"{shown_value(roll.get('total'))}/{shown_value(target)} {outcome_label(roll.get('outcome'))}"


def table_dice_card(payload: Mapping[str, Any]) -> str:
    working = str(payload.get("working") or "")
    return render_result_card(
        str(payload.get("reason") or f"掷了 {payload.get('expression')}"),
        [f"{payload.get('expression')}：{working}" if working != str(payload.get("total"))
         else str(payload.get("expression")) if payload.get("reason") else "",
         "只有主持人看得到。" if payload.get("audience") == "keeper" else ""],
        total=payload.get("total"))


def _firearm_repair(payload: Mapping[str, Any]) -> str:
    roll = payload.get("skill_roll") or {}
    lines = [f"{payload.get('skill_name')} {roll_versus(roll, payload.get('skill_target_value'))}"] if roll else []
    if left := payload.get("repair_actions_remaining"):
        lines.append(f"手法对了，还要修 {left} 轮。")
    elif not payload.get("malfunction_cleared"):
        lines.append("这一轮没有进展，下一轮可以再试。")
    gun = payload.get("weapon_name") or "枪"
    return render_result_card(f"{gun}修好了" if payload.get("malfunction_cleared") else f"{gun}还没修好", lines,
                              good=bool(payload.get("malfunction_cleared") or left))


def _change(label: str, before: Any, after: Any) -> str:
    """One line for what moved, and nothing for what stayed the same."""
    return "" if before == after else f"{label} {shown_value(before)} → {shown_value(after)}".strip()


def _difficulty_lines(payload: Mapping[str, Any]) -> list[str]:
    return [f"{part}。" for part in required_difficulty_copy(dict(payload)).rstrip("。").split("；") if part]


def _check(payload: Mapping[str, Any], *, label: str, target: Any, prefix: str = "") -> str:
    roll = _roll(payload)
    passed = bool(payload.get("success", roll.get("outcome") in _GOOD))
    return render_result_card(
        f"{prefix}{label}：{outcome_label(roll.get('outcome'))}",
        _difficulty_lines(payload), total=roll.get("total"), target=target, good=passed,
    )


def _combined(payload: Mapping[str, Any]) -> str:
    passed = bool(payload.get("success"))
    return render_result_card(
        "组合检定：" + ("通过" if passed else "没通过"),
        [
            "、".join(f"{item.get('skill_name')} {shown_value(item.get('skill_value'))} {outcome_label(item.get('outcome'))}"
                     for item in payload.get("skill_results") or []),
            "有一项成功就行。" if payload.get("resolution_mode") == "any_success" else "每一项都要成功。",
            required_difficulty_copy(dict(payload)).lstrip("；"),
        ],
        total=_roll(payload).get("total"), good=passed,
    )


def _opposed(payload: Mapping[str, Any]) -> str:
    resolution = str(payload.get("resolution") or "")
    title = {"actor_win": "你赢了", "opponent_win": "对方赢了", "draw": "僵持不下", "double_failure": "双方都失败了"}
    return render_result_card(
        "对抗检定：" + title.get(resolution, "等主持人决定"),
        [
            f"你：{payload.get('actor_check_label') or '检定'} {roll_versus(_roll(payload), payload.get('actor_target_value'))}",
            f"{payload.get('opponent_label') or '对方'}：{roll_versus(_roll(payload, 'opponent_roll'), payload.get('opponent_target_value'))}",
            required_difficulty_copy(dict(payload)).lstrip("；"),
        ],
        total=_roll(payload).get("total"), target=payload.get("actor_target_value"), good=resolution == "actor_win",
    )


def _luck_spend(payload: Mapping[str, Any]) -> str:
    return render_result_card(
        f"花了 {payload.get('luck_spent')} 点幸运，{payload.get('check_label') or '检定'}通过了",
        [
            f"{payload.get('original_roll_total')} 改成 {payload.get('effective_roll_total')}："
            f"{outcome_label(payload.get('effective_outcome'))}",
            f"幸运 {payload.get('previous_luck')} → {payload.get('current_luck')}",
        ],
    )


def _pushed(payload: Mapping[str, Any]) -> str:
    roll = _roll(payload)
    passed = bool(payload.get("success"))
    return render_result_card(
        f"孤注一掷 {payload.get('check_label') or '检定'}：{outcome_label(roll.get('outcome'))}",
        [
            *_difficulty_lines(payload),
            "" if passed else f"后果：{shown_value(payload.get('push_failure_consequence'))}",
        ],
        total=roll.get("total"), target=payload.get("target_value"), good=passed,
    )


def _san_check(payload: Mapping[str, Any]) -> str:
    roll = _roll(payload)
    loss = payload.get("applied_sanity_loss")
    return render_result_card(
        f"理智检定：{outcome_label(roll.get('outcome'))}",
        [
            str(payload.get("source_label") or ""),
            "没有损失理智。" if loss == 0 else f"失去 {shown_value(loss)} 点理智"
            f"（{shown_value(payload.get('previous_sanity'))} → {shown_value(payload.get('current_sanity'))}）",
        ],
        total=roll.get("total"), target=payload.get("previous_sanity"), good=roll.get("outcome") in _GOOD,
    )


def _san_int(payload: Mapping[str, Any]) -> str:
    understood = bool(payload.get("int_success"))
    return render_result_card(
        "你看懂了眼前的事" if understood else "你没看懂眼前的事",
        ["智力检定成功，会陷入临时疯狂。怎么发作，由主持人告诉你。" if understood
         else "智力检定失败，反而救了你：不会临时疯狂。"],
        total=payload.get("roll_total"), target=payload.get("intelligence"), good=not understood,
    )


def _chase_action(payload: Mapping[str, Any]) -> str:
    chase = payload.get("chase_context") or {}
    roll = _roll(payload)
    kind = str(payload.get("action_type") or "")
    if kind == "speed_check":
        own = next((item for item in chase.get("pursuers") or [] if item.get("actor_id") == payload.get("viewer_id")), {})
        return render_result_card(
            f"追逐速度检定：{outcome_label(roll.get('outcome'))}",
            [f"移动力 {shown_value(own.get('movement_rate'))} → {shown_value(own.get('adjusted_movement_rate'))}"],
            total=roll.get("total"), good=roll.get("outcome") in _GOOD,
        )
    if kind == "end_turn":
        return render_result_card("你结束了这一轮追逐", [
            f"停在 {shown_value(payload.get('position_after'))}，放弃 {payload.get('movement_actions_forfeited') or 0} 个行动点。"])
    if kind == "move":
        return chase_move_card(payload, title="你在追逐中移动")
    return render_result_card(
        f"{payload.get('skill_name') or '追逐检定'}：{outcome_label(roll.get('outcome'))}",
        [f"距离 {shown_value(payload.get('gap_before'))} → {shown_value(payload.get('gap_after'))}"],
        total=roll.get("total"), target=payload.get("skill_value"), good=bool(payload.get("effective_success")),
    )


def chase_move_card(payload: Mapping[str, Any], *, title: str) -> str:
    roll = _roll(payload)
    spent = f"用掉 {payload.get('movement_actions_spent') or 0} 个行动点，还剩 {payload.get('movement_actions_remaining') or 0} 个"
    delay = payload.get("delay_actions") or 0
    return render_result_card(title, [
        f"位置 {shown_value(payload.get('position_before'))} → {shown_value(payload.get('position_after'))}",
        spent + (f"，耽误 {delay} 点" if delay else "") + "。",
        f"过障碍：{payload.get('skill_name')} {roll_versus(roll, payload.get('skill_value'))}" if roll else "",
        "还被障碍挡着。" if payload.get("barrier_blocked") else "",
    ], total=roll.get("total"), target=payload.get("skill_value") if roll else None, good=not payload.get("barrier_blocked"))


def _declared_attack(payload: Mapping[str, Any]) -> str:
    pending = payload.get("pending_attack") or {}
    target = shown_value(pending.get("target_npc_display_name"))
    weapon = pending.get("weapon_name") or "徒手"
    skill = f"{pending.get('attack_label') or pending.get('skill_name') or '格斗（斗殴）'} " \
            f"{shown_value(pending.get('attack_target_value') or pending.get('skill_value'))}"
    firearm = pending.get("firing_mode")
    return render_result_card(f"你要攻击{target}", [
        f"{weapon} · {skill}" + (f" · {_FIRING_MODES.get(str(firearm), str(firearm))} {pending.get('shot_count') or 1} 发" if firearm else ""),
        _chase_cost(payload),
        _declaration_state(payload, "等主持人判断距离，然后掷骰。" if firearm else "等主持人决定对方怎么防御，然后掷骰。"),
    ])


def _declared_maneuver(payload: Mapping[str, Any]) -> str:
    pending = payload.get("pending_maneuver") or {}
    subject = f"（{pending.get('subject_label')}）" if pending.get("subject_label") else ""
    penalty = pending.get("penalty_dice") or 0
    return render_result_card(f"你要对{shown_value(pending.get('target_npc_display_name'))}用战技", [
        f"{shown_value(pending.get('effect_label'))}{subject}",
        f"对方体格比你大，你有 {penalty} 个惩罚骰。" if penalty else "",
        _declaration_state(payload, "等主持人决定对方怎么防御，然后掷骰。"),
    ])


def _chase_cost(payload: Mapping[str, Any]) -> str:
    if payload.get("movement_actions_remaining") is None:
        return ""
    return f"用掉 {payload.get('movement_actions_spent') or 0} 个行动点，还剩 {payload.get('movement_actions_remaining')} 个。"


def _declaration_state(payload: Mapping[str, Any], waiting: str) -> str:
    if payload.get("historical_receipt"):
        return f"这是第 {shown_value(payload.get('round_number'))} 轮的事，现在的情况看战斗面板。"
    return waiting


def _maneuver_response(payload: Mapping[str, Any]) -> str:
    resolution = str(payload.get("maneuver_resolution") or "")
    title = {
        "maneuver_success": "对方的战技成功了", "maneuver_failed": "对方的战技没有成功",
        "dodge_success": "你闪开了", "counterattack_success": "你反击成功",
    }.get(resolution, "等主持人决定")
    applied = payload.get("applied_effect") or {}
    return render_result_card(title, [
        f"{payload.get('npc_name') or '对方'}：{shown_value(_roll(payload).get('total'))} {outcome_label(_roll(payload).get('outcome'))}"
        f" · 你的{payload.get('defense_label') or '防御'}："
        f"{shown_value(_roll(payload, 'defender_roll').get('total'))} {outcome_label(_roll(payload, 'defender_roll').get('outcome'))}",
        f"你现在：{applied.get('effect_label') or payload.get('effect_label') or '—'}" if payload.get("effect_applied") else "",
        f"反击造成 {payload.get('final_damage')} 点伤害。" if payload.get("final_damage") else "",
    ], good=resolution != "maneuver_success")


def _volley_lines(volleys: Sequence[Any]) -> list[str]:
    lines = []
    for volley in volleys:
        roll = volley.get("roll") or {}
        lines.append(
            f"第 {shown_value(volley.get('volley_number'))} 阵，{volley.get('bullets_fired') or 0} 发：掷出 {shown_value(roll.get('total'))}，"
            + ("不可能命中" if volley.get("impossible") else f"命中 {volley.get('bullets_hit') or 0} 发")
            + (f"，贯穿 {volley.get('impaling_bullets')} 发" if volley.get("impaling_bullets") else "")
            + (f"，{volley.get('final_damage')} 点伤害" if volley.get("final_damage") else "")
        )
    return lines


def sweep_lines(targets: Sequence[Any], name_key: str) -> list[str]:
    lines = []
    for target in targets:
        response = {"dive_for_cover": "卧倒，", "do_not_dive": "没有卧倒，"}.get(str(target.get("response_mode") or ""), "")
        lines.append(
            f"{target.get(name_key) or '目标'}：{response}{target.get('rounds_fired') or 0} 发中了 {target.get('hit_count') or 0} 发，"
            f"{target.get('final_damage') or 0} 点伤害 · {target.get('target_condition_label') or '后果等主持人说'}"
        )
        if target.get("transition_rounds_before"):
            lines.append(f"转向这个目标浪费了 {target.get('transition_rounds_before')} 发。")
        lines.extend(_volley_lines(target.get("volley_results") or []))
    return lines


def malfunction_line(payload: Mapping[str, Any]) -> str:
    return "武器卡壳了。" if payload.get("malfunctioned") else ""


def _own_hp(payload: Mapping[str, Any]) -> str:
    if payload.get("hp_before") is None:
        return "你没有受伤。"
    return f"你的生命 {payload.get('hp_before')} → {payload.get('hp_after')}"


def _dive(payload: Mapping[str, Any]) -> str:
    if payload.get("response_mode") != "dive_for_cover":
        return "你没有卧倒。"
    return "你及时卧倒了。" if payload.get("dive_for_cover_succeeded") else "你想卧倒，但慢了一步。"


def _sweep_attack(payload: Mapping[str, Any]) -> str:
    return render_result_card(f"扫射：命中 {payload.get('hit_count') or 0} 发，共 {payload.get('final_damage') or 0} 点伤害", [
        f"{payload.get('weapon_name') or '武器'}用掉 {payload.get('rounds_expended') or 0} 发，剩 {shown_value(payload.get('ammo_remaining'))} 发。",
        *sweep_lines(payload.get("target_results") or [], "target_npc_name"), malfunction_line(payload),
    ], good=bool(payload.get("hit_count")))


def _sweep_response(payload: Mapping[str, Any]) -> str:
    if not payload.get("resolution_completed"):
        return render_result_card(_dive(payload), [f"还要等 {payload.get('remaining_response_count') or 0} 个人决定，然后才掷骰。"])
    return render_result_card(f"对方扫射：命中 {payload.get('hit_count') or 0} 发", [
        _dive(payload), *sweep_lines(payload.get("target_results") or [], "target_display_name"), malfunction_line(payload),
    ], good=not payload.get("hit_count"))


def _automatic_fire(payload: Mapping[str, Any], *, incoming: bool) -> str:
    fired = f"{_FIRING_MODES.get(str(payload.get('firing_mode') or ''), '自动射击')} {payload.get('rounds_fired') or 0} 发"
    result = f"命中 {payload.get('hit_count') or 0} 发，{payload.get('final_damage') or 0} 点伤害"
    lines = [*_volley_lines(payload.get("volley_results") or []), malfunction_line(payload)]
    if incoming:
        return render_result_card(f"对方{fired}：{result}", [_dive(payload), *lines, _own_hp(payload)], good=not payload.get("final_damage"))
    return render_result_card(f"{fired}：{result}", [
        f"{payload.get('weapon_name') or '武器'}打{shown_value(payload.get('target_npc_name'))}："
        f"{payload.get('target_condition_label') or '后果等主持人说'}",
        *lines, f"弹仓还剩 {shown_value(payload.get('ammo_remaining'))} 发。",
    ], good=bool(payload.get("hit_count")))


def _shot_lines(payload: Mapping[str, Any], *, show_rolls: bool) -> list[str]:
    shots = payload.get("shot_results") or []
    if len(shots) < 2:
        return []
    return [
        f"第 {shown_value(shot.get('shot_number'))} 发："
        + (f"{shown_value((shot.get('roll') or {}).get('total'))} {outcome_label((shot.get('roll') or {}).get('outcome'))}，" if show_rolls else "")
        + (f"命中，{shot.get('final_damage') or 0} 点伤害" if shot.get("success") else "没打中")
        for shot in shots
    ]


def _firearm_attack(payload: Mapping[str, Any]) -> str:
    hit = bool(payload.get("success"))
    roll = _roll(payload)
    return render_result_card(
        f"{payload.get('weapon_name') or '射击'}打{shown_value(payload.get('target_npc_name'))}："
        + (f"命中，{payload.get('final_damage') or 0} 点伤害" if hit else "没打中"),
        [
            f"需要{outcome_label(payload.get('required_outcome'))}，掷出{outcome_label(roll.get('outcome'))}。"
            + ("（瞄准有奖励骰）" if payload.get("aim_bonus_used") else "")
            + ("（连开几枪有惩罚骰）" if payload.get("multiple_shot_penalty_applied") else ""),
            *_shot_lines(payload, show_rolls=True),
            f"对方：{payload.get('target_condition_label')}" if payload.get("target_condition_label") else "",
            malfunction_line(payload), f"弹仓还剩 {shown_value(payload.get('ammo_remaining'))} 发。",
        ],
        total=roll.get("total"), target=payload.get("skill_value"), good=hit,
    )


def _firearm_response(payload: Mapping[str, Any]) -> str:
    hits = payload.get("hit_count") or 0
    return render_result_card(
        f"对方开了 {payload.get('shots_fired') or 1} 枪，" + (f"打中你 {hits} 枪" if hits else "没打中你"),
        [_dive(payload), *_shot_lines(payload, show_rolls=False),
         f"护甲每发挡掉 {payload.get('armor_value')} 点。" if hits and payload.get("armor_value") else "",
         _own_hp(payload), malfunction_line(payload).replace("武器", "对方的枪")],
        good=not hits,
    )


def _npc_defense(payload: Mapping[str, Any]) -> str:
    counter = payload.get("defense_mode") == "counterattack"
    resolution = str(payload.get("attack_resolution") or "")
    title = {
        "hit": "你被打中了", "miss": "对方没打中你", "dodge_success": "你闪开了", "counterattack_success": "你反击成功",
    }.get(resolution, "平手，等主持人决定")
    own = _roll(payload, "defender_roll")
    weapon = f"（{payload.get('counterattack_weapon_name')}）" if payload.get("counterattack_weapon_name") else ""
    return render_result_card(title, [
        f"{payload.get('npc_name') or '对方'}攻击：{shown_value(_roll(payload).get('total'))} {outcome_label(_roll(payload).get('outcome'))}",
        f"你{'反击' + weapon if counter else '闪避'}：{roll_versus(own, payload.get('defense_target_value'))}",
        f"{payload.get('final_damage')} 点伤害 · {payload.get('target_condition_label') or ''}".rstrip(" ·") if payload.get("final_damage") else "",
    ], total=own.get("total"), target=payload.get("defense_target_value"), good=resolution != "hit")


def _plain_attack(payload: Mapping[str, Any]) -> str:
    resolution = str(payload.get("attack_resolution") or "")
    return render_result_card(
        f"攻击{shown_value(payload.get('target_actor_name'))}：{_ATTACK_RESULTS.get(resolution, '等主持人决定')}",
        [f"{payload.get('attack_label') or '攻击'} {shown_value(payload.get('attack_target_value'))}"], good=resolution == "hit",
    )


def _damage(payload: Mapping[str, Any]) -> str:
    return render_result_card(f"{payload.get('target_actor_name') or '目标'}受到 {shown_value(payload.get('final_damage'))} 点伤害", [
        f"伤害骰 {shown_value(payload.get('damage_expression'))}",
        f"生命 {shown_value(payload.get('hp_before'))} → {shown_value(payload.get('hp_after'))}",
        "还要主持人接着处理。" if payload.get("kp_follow_up_required") else "",
    ])


def _first_aid(payload: Mapping[str, Any]) -> str:
    roll = _roll(payload)
    return render_result_card(
        f"给{payload.get('target_actor_name') or '队友'}急救：{outcome_label(roll.get('outcome'))}",
        [
            _change("", payload.get("before_state_label"), payload.get("after_state_label")),
            _change("生命", payload.get("hp_before"), payload.get("hp_after")),
            "只是暂时稳住，还需要医学治疗。" if payload.get("temporary_hit_point") else "",
            f"用掉了第 {payload.get('combat_round_number')} 轮的行动。" if payload.get("combat_action_consumed") is True else "",
        ],
        total=roll.get("total"), target=payload.get("skill_value"), good=roll.get("outcome") in _GOOD,
    )


def _skill_development(payload: Mapping[str, Any]) -> str:
    record = payload.get("record") or {}
    before, after = record.get("skill_before"), record.get("skill_after")
    grew = before != after
    return render_result_card(
        f"{record.get('skill_name') or '技能'}" + (f"提高到 {shown_value(after)}" if grew else "没有提高"),
        [f"成长骰要高于 {shown_value(before)}。" if not grew else f"原来是 {shown_value(before)}。",
         f"技能到了 90，理智恢复 {record.get('sanity_recovered')} 点。" if record.get("sanity_recovered") else ""],
        total=(record.get("improvement_roll") or {}).get("total"), good=grew,
    )


def _luck_recovery(payload: Mapping[str, Any]) -> str:
    record = payload.get("record") or {}
    gained = record.get("luck_recovered") or 0
    return render_result_card(
        f"幸运恢复了 {gained} 点" if gained else "幸运没有恢复",
        [f"幸运 {shown_value(record.get('luck_before'))} → {shown_value(record.get('luck_after'))}"],
        total=(record.get("recovery_roll") or {}).get("total"), good=bool(gained),
    )


_RENDERERS = {
    # The status card right below shows the declared action itself.
    "player_action": lambda p: "",
    "skill_check": lambda p: _check(p, label=str(p.get("skill_name") or "技能"), target=p.get("skill_value")),
    "attribute_check": lambda p: _check(p, label=_ATTRIBUTES.get(
        str(p.get("attribute_name")), str(p.get("attribute_name") or "属性")), target=p.get("attribute_value")),
    "combined_skill_check": _combined,
    "opposed_check": _opposed,
    "luck_spend": _luck_spend,
    "pushed_check": _pushed,
    "push_check_request": lambda p: render_result_card("已经问主持人能不能孤注一掷", [
        f"{p.get('check_label') or '检定'}：{shown_value(p.get('justification'))}"]),
    "chase_action": _chase_action,
    "quarry_chase_action": lambda p: chase_move_card(p, title="你在逃跑中移动"),
    "san_check": _san_check,
    "san_int": _san_int,
    "melee_attack": _plain_attack,
    "ranged_attack": _plain_attack,
    "npc_melee_attack_declaration": _declared_attack,
    "chase_npc_melee_attack_declaration": _declared_attack,
    "chase_npc_firearm_attack_declaration": _declared_attack,
    "npc_fighting_maneuver_declaration": _declared_maneuver,
    "npc_fighting_maneuver_response": _maneuver_response,
    "npc_automatic_fire_sweep": _sweep_attack,
    "npc_automatic_fire_sweep_response": _sweep_response,
    "npc_automatic_fire_attack": lambda p: _automatic_fire(p, incoming=False),
    "npc_automatic_fire_response": lambda p: _automatic_fire(p, incoming=True),
    "npc_firearm_attack": _firearm_attack,
    "npc_firearm_response": _firearm_response,
    "firearm_aim": lambda p: render_result_card(f"你在瞄准{shown_value(p.get('target_npc_name'))}", [
        f"下一次用{p.get('weapon_name') or '这把枪'}打同一个目标，第一枪有 1 个奖励骰。"]),
    "firearm_reload": lambda p: render_result_card(f"装了 {p.get('rounds_loaded') or 0} 发子弹", [
        f"{p.get('weapon_name') or '武器'}：弹仓 {p.get('loaded_ammo') or 0} 发，备用 {p.get('reserve_ammo') or 0} 发"]),
    "firearm_repair": _firearm_repair,
    "table_dice": table_dice_card,
    "npc_defense": _npc_defense,
    "damage_resolution": _damage,
    "first_aid": _first_aid,
    "skill_development": _skill_development,
    "luck_recovery": _luck_recovery,
}


def render_investigator_result(action_result: Mapping[str, Any] | None) -> str:
    if not action_result:
        return ""
    render = _RENDERERS.get(str(action_result.get("kind") or ""))
    return render(action_result.get("payload") or {}) if render else ""
