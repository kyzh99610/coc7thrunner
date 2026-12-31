from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_keeper_page import render_next_step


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
        return ("打开调查员页面", f"/app/sessions/{session_id}/investigator/{quote(actor_id, safe='')}#{target}")

    combat = snapshot.get("combat_context") or {}
    chase = snapshot.get("chase_context") or {}
    combat_live = bool(combat) and combat.get("status", "active") == "active"
    chase_live = chase.get("status") in {"setup", "active", "awaiting_keeper_resolution"}
    combat_link = ("去战斗面板", "#keeper-combat-control")
    chase_link = ("去追逐面板", "#keeper-chase-control")
    phase = f"战斗 · 第 {combat.get('round_number') or 1} 轮" if combat_live else "追逐" if chase_live else "伤害后续"
    damage_owners = [actor for actor, state in (snapshot.get("character_states") or {}).items()
                     if state.get("pending_damage_context")]
    if damage_owners:
        owner = damage_owners[0]
        names = "、".join(str(people.get(actor) or "调查员") for actor in damage_owners)
        return KeeperConflictGuidance(
            "先算伤害", f"{names} 已被击中，还没扣血。",
            phase, names, "持有伤害待办的调查员",
            (("打开这名调查员的页面", f"/app/sessions/{session_id}/investigator/{quote(owner, safe='')}"),),
        )
    if combat_live:
        phase = f"战斗 · 第 {combat.get('round_number') or 1} 轮"
        order = {entry["actor_id"]: entry for entry in combat.get("turn_order") or []}
        actor = str(combat.get("current_actor_id") or "")
        name = str((order.get(actor) or {}).get("display_name") or people.get(actor) or "轮到谁")
        incoming = combat.get("pending_npc_attack") or combat.get("pending_npc_fighting_maneuver")
        outgoing = (combat.get("pending_investigator_npc_melee_attack")
                    or combat.get("pending_investigator_npc_fighting_maneuver"))
        if incoming:
            targets = incoming.get("sweep_targets") or [incoming]
            blocked = set(snapshot.get("defense_blocked_actor_ids") or [])
            if any(target.get("target_actor_id") in blocked for target in targets):
                links = [("看一下或收回原攻击", "#keeper-npc-attack-cancellations")]
                if snapshot.get("unopposed_npc_attack_choices"):
                    links.insert(0, ("处理没法防的攻击", "#keeper-unopposed-attacks"))
                return KeeperConflictGuidance(
                    "对方没法防，先处理这次攻击",
                    "目标伤得太重，没法闪避或反击。先处理昏迷与伤势，或撤回这次攻击。",
                    phase, name, "直接决定这次攻击", tuple(links),
                )
            unanswered = [target for target in incoming.get("sweep_targets") or [] if not target.get("response_mode")]
            target = str((unanswered[0] if unanswered else incoming).get("target_actor_id") or "")
            target_name = str(people.get(target) or incoming.get("target_display_name") or "目标调查员")
            return KeeperConflictGuidance(
                "等被攻击的人选防御", f"{target_name} 要先选闪避或反击。",
                phase, target_name, "待回应调查员", (combat_link, actor_link(target)) if target in people else (combat_link,),
            )
        if outgoing:
            return KeeperConflictGuidance(
                "替对方选闪避或反击", "调查员已经出手，等你替人物选防御。",
                phase, str(outgoing.get("actor_display_name") or name), "要攻击的调查员", (combat_link,),
            )
        if (snapshot.get("player_turn_status") or {}).get("combat_investigation_pending"):
            return KeeperConflictGuidance(
                "先处理战斗中的其他行动", "有人在战斗里做了别的事。没掷骰的检定可以取消。",
                phase, name, "战斗行动焦点", (("看检定和待办", "#keeper-check-requests"), combat_link),
            )
        if combat.get("current_turn_action_recorded"):
            return KeeperConflictGuidance(
                "这一位行动完了，轮到下一位", "点「下一位」继续，或结束战斗。",
                phase, name, "已完成本次行动", (combat_link,),
            )
        if (order.get(actor) or {}).get("actor_kind") == "npc":
            return KeeperConflictGuidance(
                "轮到人物行动", f"{name} 要做什么由你决定。",
                phase, name, "人物行动位", (combat_link,),
            )
        return KeeperConflictGuidance(
            "等调查员行动", f"现在轮到{name}。",
            phase, name, "调查员战斗行动位", (combat_link, actor_link(actor)) if actor in people else (combat_link,),
        )
    if not chase_live:
        return None
    phase = f"追逐 · 第 {chase.get('round_number') or 1} 轮"
    actor = str(chase.get("current_turn_actor_id") or "")
    name = str(people.get(actor) or (chase.get("quarry_name") if actor == chase.get("quarry_id") else "追逐里的人"))
    if chase.get("pending_investigator_npc_melee_attack") or chase.get("pending_investigator_npc_firearm_attack"):
        return KeeperConflictGuidance(
            "先处理追逐中的攻击", "确认距离或替人物选防御，再继续追。",
            phase, name, "追逐冲突待办", (chase_link,),
        )
    if chase.get("status") == "setup":
        waiting = [str(p.get("display_name") or people.get(p.get("actor_id")) or "调查员")
                   for p in chase.get("pursuers") or [] if p.get("speed_check_adjustment") is None]
        return KeeperConflictGuidance(
            "等速度检定", "、".join(waiting) + " 还没掷速度检定。",
            phase, "、".join(waiting) or "追逐参与者", "待完成追逐准备", (chase_link,),
        )
    if chase.get("status") == "awaiting_keeper_resolution":
        return KeeperConflictGuidance(
            "确认追逐结果", "追上了还是逃掉了，由你决定。",
            phase, "主持人", "追逐有结果了", (chase_link,),
        )
    if chase.get("rules_profile") == "legacy_gap":
        acted = set(chase.get("acted_actor_ids") or [])
        withdrawn = set(chase.get("withdrawn_actor_ids") or [])
        waiting = [str(p.get("display_name") or people.get(p.get("actor_id")) or "调查员")
                   for p in chase.get("pursuers") or []
                   if p.get("actor_id") not in acted | withdrawn and p.get("qualified", True)]
        names = "、".join(waiting)
        return KeeperConflictGuidance(
            "等追逐检定" if waiting else "这一轮追完了，看看结果",
            (f"还没掷骰：{names}。" if waiting else "所有人都掷过了。"),
            phase, names or "本段参与者", "简化追逐参与者", (chase_link,),
        )
    if actor == chase.get("quarry_id"):
        human = chase.get("quarry_kind") == "investigator"
        return KeeperConflictGuidance(
            "等被追的调查员行动" if human else "轮到被追的人",
            f"现在轮到{name}。",
            phase, name, "目标行动位", (chase_link, actor_link(actor, chase=True)) if human else (chase_link,),
        )
    return KeeperConflictGuidance(
        "追逐继续", f"现在轮到{name}。",
        phase, name, "追逐行动焦点", (chase_link, actor_link(actor, chase=True)) if actor in people else (chase_link,),
    )


def render_keeper_conflict_guidance(guidance: KeeperConflictGuidance) -> str:
    """Nothing, when all there is to say is "look at the fight": that panel is right underneath."""
    elsewhere = [link for link in guidance.links if link[1] not in {"#keeper-combat-control", "#keeper-chase-control"}]
    if not elsewhere:
        return ""
    links = "".join(f'<a class="button-link secondary" href="{escape(href, quote=True)}">{escape(label)}</a>'
                    for label, href in elsewhere)
    return render_next_step(guidance.heading, guidance.description, links)
