"""What the Keeper just did, shown once at the top of the Keeper page."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from coc_runner.api.web_check_prompt import no_roll_action_cost_copy
from coc_runner.api.web_investigator_results import (
    chase_move_card, malfunction_line, outcome_label, render_result_card, roll_versus, shown_value,
    sweep_lines, table_dice_card,
)
from coc_runner.domain.investigator_finances import format_usd_cents
from coc_runner.domain.npc_attitude import npc_attitude_text
from coc_runner.domain.scenario_beat_outcome import BEAT_OUTCOME_CONFIRMED_KEY, KEEPER_CONFIRMED_BEAT_KEY
from coc_runner.domain.wound_treatment import ACTION_LABELS as TREATMENT_LABELS

_COMBAT_END = {
    "threat_neutralized": "威胁解除了", "opponents_withdrew": "对手撤退了",
    "investigators_withdrew": "调查员撤离了", "deescalated": "局势缓和了",
}
_SOCIAL_OUTCOMES = {
    "no_change": "对方态度没变", "limited_cooperation": "对方答应帮一点忙", "opportunity_opened": "多了一条门路",
    "refused": "对方拒绝了", "backfired": "弄巧成拙", "insight_obtained": "看出了对方的心思",
}


def _told(message: Any) -> str:
    """A saved sentence is the whole result: what happened is the title, the rest is what to do next."""
    first, _, rest = str(message or "").strip().partition("。")
    return render_result_card(first, [rest.strip()]) if first else ""


def _parried(npc: str, payload: Mapping[str, Any]) -> str:
    if payload.get("defense_mode") == "caught":
        return f"{npc}没反应过来"
    return (f"{npc}{'反击' if payload.get('defense_mode') == 'counterattack' else '闪避'}："
            f"{roll_versus(payload.get('defender_roll') or {}, payload.get('defense_target_value'))}")


def _melee(payload: Mapping[str, Any]) -> str:
    resolution = str(payload.get("attack_resolution") or "")
    result = {
        "hit": "打中了", "miss": "没打中", "dodge_success": "被闪开了", "counterattack_success": "被反击了",
    }.get(resolution, "平手，等你决定")
    npc, damage = shown_value(payload.get("target_npc_name")), payload.get("final_damage") or 0
    hurt = payload.get("target_condition_label")
    return render_result_card(f"{shown_value(payload.get('attacker_actor_name'))}攻击{npc}：{result}", [
        f"{payload.get('weapon_name') or '徒手'}：{roll_versus(payload.get('roll') or {}, payload.get('attack_target_value'))}",
        _parried(npc, payload),
        f"{payload.get('damage_target_name') or '目标'}受到 {damage} 点伤害" + (f" · {hurt}" if hurt else "") if damage else "",
    ], good=resolution == "hit")


def _chase_shot(payload: Mapping[str, Any]) -> str:
    shots = [item for item in payload.get("shot_results") or [] if isinstance(item, dict)]
    hits = sum(1 for item in shots if item.get("success"))
    single = (shots[0].get("roll") or {}) if len(shots) == 1 else {}
    return render_result_card(
        f"{shown_value(payload.get('attacker_actor_name'))}向{shown_value(payload.get('target_npc_name'))}射击："
        + (f"命中 {hits} 发，{payload.get('final_damage') or 0} 点伤害" if hits else "没打中"),
        [
            f"{payload.get('weapon_name') or '武器'}，{shown_value(payload.get('distance_feet'))} 英尺，"
            f"开了 {payload.get('shots_fired') or 0} 枪。",
            *([] if single else [
                f"第 {index} 枪：{roll_versus(item.get('roll') or {}, payload.get('skill_value'))}，"
                + (f"命中，{item.get('final_damage') or 0} 点伤害" if item.get("success") else "没打中")
                for index, item in enumerate(shots, 1)
            ]),
            "边跑边射击，每枪有 1 个惩罚骰。" if payload.get("chase_moving_penalty_applied") else "",
            malfunction_line(payload),
        ],
        total=single.get("total"), target=payload.get("skill_value") if single else None, good=bool(hits),
    )


def _maneuver(payload: Mapping[str, Any]) -> str:
    resolution = str(payload.get("maneuver_resolution") or "")
    result = {
        "maneuver_success": "成功", "maneuver_failed": "没有得手",
        "dodge_success": "被闪开了", "counterattack_success": "被反击了",
    }.get(resolution, "平手，等你决定")
    npc, damage = shown_value(payload.get("target_npc_name")), payload.get("final_damage") or 0
    effect = (payload.get("applied_effect") or {}).get("effect_label") or payload.get("effect_label") or "战技"
    penalty = payload.get("penalty_dice") or 0
    return render_result_card(
        f"{shown_value(payload.get('attacker_actor_name'))}对{npc}用“{payload.get('effect_label') or '战技'}”：{result}",
        [
            f"攻击：{roll_versus(payload.get('roll') or {}, payload.get('attack_target_value'))}"
            + (f"（对方体格更大，有 {penalty} 个惩罚骰）" if penalty else ""),
            _parried(npc, payload),
            f"{npc}现在：{effect}" if payload.get("effect_applied") else "",
            f"{payload.get('damage_target_name') or '目标'}受到 {damage} 点伤害" if damage else "",
        ],
        good=resolution == "maneuver_success",
    )


def _repair(payload: Mapping[str, Any]) -> str:
    roll = payload.get("skill_roll") or {}
    remaining = payload.get("repair_actions_remaining")
    title = f"{shown_value(payload.get('npc_name'))}" + (
        f"修好了{payload.get('weapon_name') or '枪'}" if payload.get("malfunction_cleared")
        else f"还没修好{payload.get('weapon_name') or '枪'}")
    return render_result_card(title, [
        f"{payload.get('skill_name') or '维修'}：{outcome_label(roll.get('outcome'))}" if roll else "",
        f"还要 {remaining} 个行动。" if remaining else "",
    ], total=roll.get("total"), target=payload.get("skill_target_value") if roll else None,
        good=payload.get("skill_succeeded") is not False)


def _sweep_response(payload: Mapping[str, Any]) -> str:
    waiting = payload.get("remaining_response_count") or 0
    if not payload.get("resolution_completed"):
        return render_result_card("替缺席的调查员决定好了", [f"还要等 {waiting} 个人决定，然后才掷骰。" if waiting else ""])
    return render_result_card(
        f"{payload.get('npc_name') or '对方'}扫射：命中 {payload.get('hit_count') or 0} 发",
        [*sweep_lines(payload.get("target_results") or [], "target_display_name"), malfunction_line(payload)],
    )


def _group_check(payload: Mapping[str, Any]) -> str:
    passed = bool(payload.get("aggregate_success"))
    return render_result_card(
        f"{payload.get('objective_label') or '多人检定'}：" + ("成功" if passed else "失败"),
        [
            f"{item.get('actor_name') or '调查员'}：{item.get('skill_name') or '检定'} "
            f"{shown_value(item.get('effective_roll_total'))}/{shown_value(item.get('skill_value'))} "
            f"{outcome_label(item.get('effective_outcome'))}"
            for item in payload.get("participant_results") or [] if isinstance(item, dict)
        ],
        good=passed,
    )


def _combat(payload: Mapping[str, Any]) -> str:
    combat = payload.get("combat_context") or {}
    if payload.get("kind") == "combat_end" or combat.get("status") == "resolved":
        return render_result_card("战斗结束了", [
            f"打了 {shown_value(combat.get('round_number'))} 轮，{_COMBAT_END.get(str(combat.get('end_reason') or ''), '由你宣布结束')}。"])
    actor = next((item.get("display_name") for item in combat.get("turn_order") or []
                  if item.get("actor_id") == combat.get("current_actor_id")), None)
    return render_result_card(f"轮到{actor}" if actor else "战斗顺序排好了", [
        f"战斗第 {shown_value(combat.get('round_number'))} 轮，共 {len(combat.get('turn_order') or [])} 人。"])


def _chase(payload: Mapping[str, Any]) -> str:
    chase = payload.get("chase_context") or {}
    status, escaping = str(chase.get("status") or ""), chase.get("direction") == "escape"
    name = chase.get("quarry_name") or "对方"
    if status in {"caught", "escaped", "aborted"}:
        ending = {
            "caught": f"{name}追上了调查员" if escaping else f"追上了{name}",
            "escaped": "调查员甩掉了追兵" if escaping else f"{name}逃掉了",
            "aborted": "追逐中止了",
        }[status]
        return render_result_card(ending, [f"追了 {shown_value(chase.get('round_number'))} 轮。"])
    lines = [f"第 {shown_value(chase.get('round_number'))} 轮，距离 {shown_value(chase.get('current_gap'))}，"
             f"拉开到 {shown_value(chase.get('escape_threshold'))} 就算{'甩掉' if escaping else '逃掉'}。"]
    stages = chase.get("stage_history") or []
    if chase.get("rules_profile") != "positioned_coc7" and stages:
        lines += [f"目标：{stages[-1].get('public_goal') or '—'}", f"难处：{stages[-1].get('risk_node_label') or '—'}"]
    title = "追逐到了要你决定的时候" if status == "awaiting_keeper_resolution" else (
        "追逐开始" if payload.get("kind") == "chase_start" else "追逐继续")
    return render_result_card(title, lines)


def _purchase(payload: Mapping[str, Any]) -> str:
    purchase, finance = payload.get("purchase") or {}, payload.get("financial_state") or {}
    paid = int(purchase.get("cash_deducted_cents") or 0)
    return render_result_card(
        f"买了{purchase.get('item_name') or '东西'}，{format_usd_cents(int(purchase.get('price_cents') or 0))}",
        [f"付了 {format_usd_cents(paid)}，还剩现金 {format_usd_cents(int(finance.get('current_cash_cents') or 0))}。"
         if paid else "平时的生活水准买得起，不用扣现金。"],
    )


def _wound(payload: Mapping[str, Any]) -> str:
    now = ("已经死亡。" if payload.get("death_confirmed")
           else "还在生死关头，可以继续抢救。" if payload.get("rescue_window_open") or payload.get("is_dying")
           else "昏迷，但伤势稳住了。" if payload.get("is_unconscious") and payload.get("is_stable")
           else "伤势稳住了。" if payload.get("is_stable") else "")
    return render_result_card(str(payload.get("message") or "伤势更新了").rstrip("。"), [now])


def _treatment(payload: Mapping[str, Any]) -> str:
    record = payload.get("record") or {}
    name, before, after = shown_value(payload.get("target_actor_name")), record.get("hp_before"), record.get("hp_after")
    return render_result_card(
        f"给{name}{TREATMENT_LABELS.get(record.get('method'), '治疗')}：{'成功' if record.get('success') else '失败'}",
        [f"生命 {shown_value(before)} → {shown_value(after)}" if before != after else f"生命还是 {shown_value(after)}",
         str(payload.get("boundary") or "")],
        total=record.get("roll_total"), target=record.get("skill_value"), good=bool(record.get("success")),
    )


def _narration(payload: Mapping[str, Any]) -> str:
    structured = (payload.get("authoritative_action") or {}).get("structured_action") or {}
    beat_done = bool(structured.get(KEEPER_CONFIRMED_BEAT_KEY)) and structured.get(BEAT_OUTCOME_CONFIRMED_KEY) is True
    return render_result_card("叙述发出去了", [
        str(payload.get("message") or ""), *payload.get("track_receipt", []),
        no_roll_action_cost_copy(structured), "这一段剧情已经完成。" if beat_done else "",
    ])


def _inventory(payload: Mapping[str, Any]) -> str:
    item = payload.get("item_name") or "东西"
    after, receiver = payload.get("primary_after") or {}, payload.get("destination_after") or {}
    owner = after.get("display_name") or (payload.get("primary_before") or {}).get("display_name") or "调查员"
    title = {
        "add": f"{owner}得到了{item}", "remove": f"{owner}不再带着{item}",
        "transfer": f"{owner}把{item}交给了{receiver.get('display_name') or '同伴'}",
    }.get(str(payload.get("operation") or ""), "随身物品改好了")
    return render_result_card(title, [
        f"{person.get('display_name') or owner}现在带着：{'、'.join(map(str, person.get('inventory') or [])) or '没有东西'}。"
        for person in (after, receiver) if person
    ])


def _social(payload: Mapping[str, Any]) -> str:
    outcome = str(payload.get("outcome") or "")
    personal = payload.get("stance_scope") == "personal"
    stance = payload.get("effective_stance") if personal else (payload.get("npc_state") or {}).get("stance")
    return render_result_card(
        f"{shown_value(payload.get('source_actor_name'))}和{shown_value(payload.get('npc_name'))}："
        f"{_SOCIAL_OUTCOMES.get(outcome, '结果记下了')}",
        [
            f"{payload.get('check_label') or '检定'}：{outcome_label(payload.get('effective_outcome'))}",
            f"{'只对这位调查员' if personal else '对大家'}的态度：{npc_attitude_text(str(stance))}" if stance else "",
        ],
        total=payload.get("effective_roll_total"), good=bool(payload.get("success")),
    )


def _hidden_check(payload: Mapping[str, Any]) -> str:
    rolls = payload.get("rolls") or []
    if len(rolls) == 1:
        one = rolls[0]
        return render_result_card(
            f"{one['name']}的{one['check_label']}：{outcome_label(one['outcome'])}",
            ["" if one["success"] == (one["total"] <= one["value"]) else "没到要求的难度。", "玩家看不到这次暗骰。"],
            total=one["total"], target=one["required_target"], good=one["success"])
    return render_result_card("暗骰", [
        *(f"{one['name']}的{one['check_label']}：{one['total']}/{one['required_target']} {outcome_label(one['outcome'])}"
          + ("" if one["success"] or one["total"] > one["value"] else "，没到要求的难度") for one in rolls),
        "玩家看不到这次暗骰。"])


def _saved(payload: Mapping[str, Any]) -> str:
    title = str(payload.get("title") or "保存好了")
    # Some saved sentences only repeat the title.
    lines = [str(line) for line in payload.get("lines") or [] if str(line).strip().rstrip("。") not in {"", title}]
    panel = render_result_card(title, lines, total=payload.get("total"), target=payload.get("target"),
                               good=payload.get("good") is not False)
    body = panel + str(payload.get("discovery_route_introductions_html") or "")
    return f'<div id="keeper-clue-share-receipt">{body}</div>' if payload.get("clue_share_receipt") else body


# Everything that is not listed here is one sentence, which the page already shows as a short message.
_RENDERERS = {
    "quarry_chase_action": lambda p: chase_move_card(p, title=str(p.get("message") or "追逐继续").rstrip("。")),
    "chase_course_placement": lambda p: _told(p.get("message")),
    "saved_scene_transition": lambda p: _told(p.get("message")),
    "npc_attack_declaration": lambda p: _told(p.get("message")),
    "saved_wound_treatment": _treatment,
    "investigator_purchase": _purchase,
    "npc_melee_defense": _melee,
    "chase_npc_melee_defense": _melee,
    "chase_npc_firearm_resolution": _chase_shot,
    "npc_fighting_maneuver_defense": _maneuver,
    "npc_firearm_repair": _repair,
    "table_dice": table_dice_card,
    "hidden_check": _hidden_check,
    "npc_automatic_fire_sweep_proxy_response": _sweep_response,
    "keeper_group_skill_check_resolution": _group_check,
    "wound_resolution": _wound,
    "keeper_narration": _narration,
    "saved_recovery": lambda p: (
        f'<div id="keeper-recovery-receipt">{_saved(p)}'
        '<a class="button-link ghost" href="#keeper-tools-wounds">回到伤势与恢复</a></div>'),
    "saved_keeper_control": _saved,
    "keeper_inventory": _inventory,
    "keeper_npc_social": _social,
    **{kind: (lambda p, kind=kind: _combat({**p, "kind": kind})) for kind in ("combat_start", "combat_advance", "combat_end")},
    **{kind: (lambda p, kind=kind: _chase({**p, "kind": kind})) for kind in ("chase_start", "chase_stage", "chase_decision")},
}


def render_keeper_result(action_result: Mapping[str, Any] | None) -> str:
    if not action_result:
        return ""
    render = _RENDERERS.get(str(action_result.get("kind") or ""))
    return render(action_result.get("payload") or {}) if render else ""
