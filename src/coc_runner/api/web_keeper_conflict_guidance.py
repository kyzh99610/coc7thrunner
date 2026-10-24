from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any
from urllib.parse import quote


@dataclass(frozen=True)
class KeeperConflictGuidance:
    heading: str
    description: str
    phase: str
    actor_name: str
    focus_label: str
    links: tuple[tuple[str, str], ...]


def keeper_conflict_guidance(
    snapshot: dict[str, Any], *, include_paused: bool = False,
) -> KeeperConflictGuidance | None:
    """Describe saved conflict state without choosing, executing, or advancing an action."""
    if snapshot.get("status") != "active" and not (include_paused and snapshot.get("status") == "paused"):
        return None
    session_id = quote(str(snapshot.get("session_id") or ""), safe="")
    people = {p["actor_id"]: p.get("display_name") or p["actor_id"]
              for p in snapshot.get("participants") or []}

    def actor_link(actor_id: str, *, chase: bool = False) -> tuple[str, str]:
        target = "investigator-chase-control" if chase else "investigator-combat-controls"
        return ("查看对应调查员待办", f"/app/sessions/{session_id}/investigator/{quote(actor_id, safe='')}#{target}")

    combat = snapshot.get("combat_context") or {}
    chase = snapshot.get("chase_context") or {}
    combat_live = bool(combat) and combat.get("status", "active") == "active"
    chase_live = chase.get("status") in {"setup", "active", "awaiting_keeper_resolution"}
    combat_link = ("查看战斗待办", "#keeper-combat-control")
    chase_link = ("查看追逐待办", "#keeper-chase-control")
    phase = f"战斗 · 第 {combat.get('round_number') or 1} 轮" if combat_live else "追逐" if chase_live else "伤害后续"
    damage_owners = [actor for actor, state in (snapshot.get("character_states") or {}).items()
                     if state.get("pending_damage_context")]
    if damage_owners:
        owner = damage_owners[0]
        names = "、".join(str(people.get(actor) or "调查员") for actor in damage_owners)
        return KeeperConflictGuidance(
            "先处理已命中的待结算伤害", f"{names} 仍有待结算伤害。先核对对应攻击，再结算一次；不要重新声明攻击或重掷命中。",
            phase, names, "持有伤害待办的调查员",
            (("打开伤害结算详细页", f"/playtest/sessions/{session_id}/investigator/{quote(owner, safe='')}"),),
        )
    if combat_live:
        phase = f"战斗 · 第 {combat.get('round_number') or 1} 轮"
        order = {entry["actor_id"]: entry for entry in combat.get("turn_order") or []}
        actor = str(combat.get("current_actor_id") or "")
        name = str((order.get(actor) or {}).get("display_name") or people.get(actor) or "当前行动者")
        incoming = combat.get("pending_npc_attack") or combat.get("pending_npc_fighting_maneuver")
        outgoing = (combat.get("pending_investigator_npc_melee_attack")
                    or combat.get("pending_investigator_npc_fighting_maneuver"))
        if incoming:
            targets = incoming.get("sweep_targets") or [incoming]
            blocked = set(snapshot.get("defense_blocked_actor_ids") or [])
            if any(target.get("target_actor_id") in blocked for target in targets):
                links = [("核对或撤回原攻击", "#keeper-npc-attack-cancellations")]
                if snapshot.get("unopposed_npc_attack_choices"):
                    links.insert(0, ("核对无法防御攻击", "#keeper-unopposed-attacks"))
                return KeeperConflictGuidance(
                    "先由 Keeper 处理无法防御的攻击",
                    "目标伤势已阻止防御回应。请先处理意识与伤势，或明确撤回原声明；"
                    "已确认昏迷且仍有 HP 的单目标攻击，可核对专用裁定表单。不能要求玩家补选防御或伪造防御骰。",
                    phase, name, "Keeper 攻击裁定", tuple(links),
                )
            unanswered = [target for target in incoming.get("sweep_targets") or [] if not target.get("response_mode")]
            target = str((unanswered[0] if unanswered else incoming).get("target_actor_id") or "")
            target_name = str(people.get(target) or incoming.get("target_display_name") or "目标调查员")
            return KeeperConflictGuidance(
                "先处理 NPC 攻击的防御回应", f"{target_name} 尚需回应已保存的攻击或战技。由本人选择；缺席代管仅按现有授权处理，不能重复声明 NPC 攻击。",
                phase, target_name, "待回应调查员", (combat_link, actor_link(target)) if target in people else (combat_link,),
            )
        if outgoing:
            return KeeperConflictGuidance(
                "先由 Keeper 回应调查员的攻击", "攻击或战技意图已经保存，尚待 NPC 防御。核对后明确选择闪避或反击；不要重复声明或先推进顺序。",
                phase, str(outgoing.get("actor_display_name") or name), "已声明攻击的调查员", (combat_link,),
            )
        if (snapshot.get("player_turn_status") or {}).get("combat_investigation_pending"):
            return KeeperConflictGuidance(
                "先裁定战斗中其他行动的后果", "检查已预留的检定和声明。已掷骰结果不得重掷；尚未掷骰的请求可以明确取消，已执行行动仍须收束。",
                phase, name, "战斗行动焦点", (("查看指定检定与待办", "#keeper-check-requests"), combat_link),
            )
        if combat.get("current_turn_action_recorded"):
            return KeeperConflictGuidance(
                "本行动位已完成，核对后推进顺序", "本次行动已经保存。核对伤势和结果后，由 Keeper 明确推进到下一位，或按真实局势确认结束战斗；不会自动推进。",
                phase, name, "已完成本次行动", (combat_link,),
            )
        if (order.get(actor) or {}).get("actor_kind") == "npc":
            return KeeperConflictGuidance(
                "由 Keeper 决定 NPC 的本次行动", f"当前轮到{name}。核对距离、目标与公开行动意图，再选择现有战斗控件；系统不会替 NPC 自动行动。",
                phase, name, "NPC 行动位", (combat_link,),
            )
        return KeeperConflictGuidance(
            "等待当前调查员选择战斗行动", f"当前轮到{name}。由调查员本人决定行动；Keeper 可以核对、明确跳过或结束冲突，不应先收束全桌调查声明。",
            phase, name, "调查员战斗行动位", (combat_link, actor_link(actor)) if actor in people else (combat_link,),
        )
    if not chase_live:
        return None
    phase = f"追逐 · 第 {chase.get('round_number') or 1} 轮"
    actor = str(chase.get("current_turn_actor_id") or "")
    name = str(people.get(actor) or (chase.get("quarry_name") if actor == chase.get("quarry_id") else "当前追逐参与者"))
    if chase.get("pending_investigator_npc_melee_attack") or chase.get("pending_investigator_npc_firearm_attack"):
        return KeeperConflictGuidance(
            "先处理追逐中的待裁定攻击", "攻击声明已保存。请先由 Keeper 核对距离或 NPC 防御并结算这次冲突，不重复消耗弹药或移动行动。",
            phase, name, "追逐冲突待办", (chase_link,),
        )
    if chase.get("status") == "setup":
        waiting = [str(p.get("display_name") or people.get(p.get("actor_id")) or "调查员")
                   for p in chase.get("pursuers") or [] if p.get("speed_check_adjustment") is None]
        return KeeperConflictGuidance(
            "先完成追逐准备检定", "、".join(waiting) + " 尚有准备检定待完成。由调查员在各自工作区执行一次；不会自动重掷或开始移动。",
            phase, "、".join(waiting) or "追逐参与者", "待完成追逐准备", (chase_link,),
        )
    if chase.get("status") == "awaiting_keeper_resolution":
        return KeeperConflictGuidance(
            "由 Keeper 确认追逐结果", "规则状态已等待结局裁定，不等于目标已经被抓住、自动逃脱或受到伤害。请核对实际情形并明确确认。",
            phase, "Keeper", "追逐结果待确认", (chase_link,),
        )
    if chase.get("rules_profile") == "legacy_gap":
        acted = set(chase.get("acted_actor_ids") or [])
        withdrawn = set(chase.get("withdrawn_actor_ids") or [])
        waiting = [str(p.get("display_name") or people.get(p.get("actor_id")) or "调查员")
                   for p in chase.get("pursuers") or []
                   if p.get("actor_id") not in acted | withdrawn and p.get("qualified", True)]
        names = "、".join(waiting)
        return KeeperConflictGuidance(
            "等待本段调查员执行关键检定" if waiting else "核对本段已记录的追逐结果",
            (f"尚未执行本轮关键检定：{names}。" if waiting else "本段参与者的行动已记录，请核对追逐待办。")
            + "房规简化追逐按每人每轮一次关键检定处理，全组共用距离，不使用 DEX 顺序或行动点；结果仍须 Keeper 确认。",
            phase, names or "本段参与者", "简化追逐参与者", (chase_link,),
        )
    if actor == chase.get("quarry_id"):
        human = chase.get("quarry_kind") == "investigator"
        return KeeperConflictGuidance(
            "等待目标调查员决定脱身行动" if human else "由 Keeper 处理目标的追逐行动",
            f"当前轮到{name}。核对剩余行动与遇到的障碍；不能自动跨越障碍，也不能替调查员决定行动。",
            phase, name, "目标行动位", (chase_link, actor_link(actor, chase=True)) if human else (chase_link,),
        )
    return KeeperConflictGuidance(
        "继续当前追逐行动", f"当前焦点：{name}。按追逐规则档、当前参与者和剩余行动处理；调查声明仍保留，不会先按普通调查轮收束。",
        phase, name, "追逐行动焦点", (chase_link, actor_link(actor, chase=True)) if actor in people else (chase_link,),
    )


def render_keeper_conflict_guidance(guidance: KeeperConflictGuidance) -> str:
    links = "".join(f'<a class="button-link secondary" href="{escape(href, quote=True)}">{escape(label)}</a>'
                    for label, href in guidance.links)
    return (
        '<article id="keeper-demo-turn" class="keeper-next-action-card"><div><p class="eyebrow">当前冲突 · 下一步</p>'
        f'<h3>{escape(guidance.heading)}</h3><p>{escape(guidance.description)}</p></div>'
        f'<div class="toolbar">{links}</div><p class="helper">这里只导航到已保存的待办，不执行行动、推进轮次或调用 AI。</p></article>'
    )
