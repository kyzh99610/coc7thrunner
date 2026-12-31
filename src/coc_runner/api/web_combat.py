"""Words, numbers and small pieces that both sides of a fight share."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from html import escape
from typing import Any

from coc_runner.domain.combat import CombatEndReason, CombatStatus, NpcCombatStatus
from coc_runner.domain.firearm_profiles import FirearmDamageBand, format_firearm_damage_profile
from coc_runner.domain.melee_pressure import ARM_REACH_FEET

MELEE_EFFECTS = (
    ("restrain", "擒抱，抓住对方"), ("disarm", "缴械，打掉手里的东西"),
    ("knock_down", "击倒"), ("create_disadvantage", "制造劣势，让对方下一次近战多 1 个惩罚骰"),
)
END_REASONS = {
    CombatEndReason.THREAT_NEUTRALIZED.value: "威胁已解除",
    CombatEndReason.OPPONENTS_WITHDREW.value: "对手已撤退",
    CombatEndReason.INVESTIGATORS_WITHDREW.value: "调查员已撤离",
    CombatEndReason.DEESCALATED.value: "局势已缓和",
}


def combat_status(combat: Mapping[str, Any]) -> str | None:
    return str(combat.get("status") or CombatStatus.ACTIVE.value) if combat else None


def npc_condition_label(value: Any) -> str:
    return {
        NpcCombatStatus.READY.value: "还能打",
        NpcCombatStatus.WOUNDED.value: "受伤了",
        NpcCombatStatus.DEFEATED.value: "打不动了",
    }.get(str(value or ""), "等主持人决定")


def npc_distance(combat: Mapping[str, Any], *, actor_id: str, npc_id: str) -> int | None:
    value = ((combat.get("participant_npc_distance_feet") or {}).get(actor_id) or {}).get(npc_id)
    if value is None:
        value = (combat.get("npc_distance_feet") or {}).get(npc_id)
    return int(value) if value is not None else None


def sweep_gap(combat: Mapping[str, Any], *, shooter: str, targets: tuple[str, str]) -> int | None:
    """How far apart two targets stand, once the Keeper has said one sweep can reach both."""
    first, second = sorted(targets)
    for fact in combat.get("sweep_transition_facts") or []:
        if (fact.get("shooter_actor_id"), fact.get("first_target_actor_id"), fact.get("second_target_actor_id")) == (
                shooter, first, second) and fact.get("within_sweep_arc_confirmed") is True:
            return int(fact["distance_feet"])
    return None


def firearm_numbers(weapon: Mapping[str, Any]) -> tuple[str, str]:
    return format_firearm_damage_profile(
        damage_expression=str(weapon.get("damage_expression") or ""),
        base_range_yards=int(weapon.get("base_range_yards") or 0),
        range_damage_bands=[FirearmDamageBand.model_validate(band) for band in weapon.get("range_damage_bands") or []],
    )


def shots_label(attack: Mapping[str, Any]) -> str:
    mode, rounds = str(attack.get("firing_mode") or "discrete"), attack.get("automatic_rounds")
    if mode == "burst":
        return f"{rounds} 发短点射"
    if mode == "full_auto":
        return f"{rounds} 发全自动射击"
    count = int(attack.get("shot_count") or 1)
    return "开一枪" if count == 1 else f"连开 {count} 枪"


def effect_label(effect: Mapping[str, Any]) -> str:
    text = str(effect.get("effect_label") or "战技状态")
    if effect.get("subject_label"):
        text += f"（{effect['subject_label']}）"
    if int(effect.get("next_melee_penalty_dice_remaining") or 0):
        text += "，下一次近战多 1 个惩罚骰"
    return text


def pick(
    name: str, choices: Iterable[tuple[str, str]], *, label: str, empty: str | None = "请选择", required: bool = True,
) -> str:
    """A menu that starts empty when there is a real choice, so nobody hits the first name by accident.

    With ``empty=None`` the first choice is the sensible default and stays selected.
    """
    choices = list(choices)
    first = f'<option value="">{escape(empty)}</option>' if empty is not None and (len(choices) > 1 or not required) else ""
    options = "".join(f'<option value="{escape(value, quote=True)}">{escape(text)}</option>' for value, text in choices)
    # Touching a name in the turn order chooses that person here.
    aims = " data-aims" if name in {"target_npc_id", "target_actor_id"} else ""
    return f'<label>{escape(label)}<select name="{name}"{" required" if required else ""}{aims}>{first}{options}</select></label>'


def hidden(**values: Any) -> str:
    return "".join(f'<input type="hidden" name="{name}" value="{escape(str(value), quote=True)}" />' for name, value in values.items())


def number(name: str, label: str, *, low: int, high: int, value: int | None = None, required: bool = True) -> str:
    return (
        f'<label>{escape(label)}<input type="number" name="{name}" min="{low}" max="{high}"'
        f'{f" value={chr(34)}{value}{chr(34)}" if value is not None else ""}{" required" if required else ""} /></label>'
    )


def unanswered_attack(combat: Mapping[str, Any], actor_id: str) -> dict[str, Any] | None:
    """The attack this investigator still has to answer, if there is one."""
    attack = combat.get("pending_npc_attack") or combat.get("pending_npc_fighting_maneuver") or {}
    waiting = any(
        target.get("target_actor_id") == actor_id and target.get("response_mode") is None
        for target in attack.get("sweep_targets") or [attack]
    )
    return attack if waiting else None


def turn_order(combat: Mapping[str, Any], notes: Mapping[str, str]) -> str:
    """Who acts when. The one whose turn it is stands out."""
    current = str(combat.get("current_actor_id") or "")
    items = []
    for entry in combat.get("turn_order") or []:
        actor = str(entry.get("actor_id") or "")
        note = notes.get(actor) or ""
        items.append(
            f'<li data-aim="{escape(actor, quote=True)}"{" aria-current=" + chr(34) + "step" + chr(34) if actor == current else ""}>'
            f'<strong>{escape(str(entry.get("display_name") or "没有名字的人"))}</strong>'
            f'<span>敏捷 {escape(str(entry.get("dexterity") or "—"))}{"，举着枪 +50" if entry.get("gun_ready") else ""}'
            f'{escape(" · " + note if note else "")}</span></li>')
    return f'<ol class="turn-order" aria-label="行动顺序">{"".join(items)}</ol>'


def in_a_brawl(combat: Mapping[str, Any], *, npc_id: str, actor_id: str) -> bool:
    """They traded blows this round or the last, and nobody has stepped away since."""
    last = ((combat.get("melee_contacts") or {}).get(npc_id) or {}).get(actor_id)
    if last is None or int(combat.get("round_number") or 1) - int(last) > 1:
        return False
    distance = npc_distance(combat, actor_id=actor_id, npc_id=npc_id)
    return distance is None or distance <= ARM_REACH_FEET


def current_name(combat: Mapping[str, Any]) -> str:
    current = combat.get("current_actor_id")
    return next((str(entry.get("display_name") or "下一位") for entry in combat.get("turn_order") or []
                 if entry.get("actor_id") == current), "下一位")
