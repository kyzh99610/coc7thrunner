from __future__ import annotations

from typing import Any

from coc_runner.domain.npc_attitude import npc_attitude_text


def draft_effect_lines(effects: dict[str, Any], snapshot: dict[str, Any]) -> list[str]:
    """What else happens when this draft is adopted, in the Keeper's words."""
    scenario = snapshot.get("scenario") or {}
    clues = {str(item.get("clue_id")): str(item.get("title") or "") for item in scenario.get("clues") or []}
    scenes = {str(item.get("scene_id")): str(item.get("title") or "") for item in scenario.get("scenes") or []}
    npcs = {str(item.get("npc_id")): str(item.get("name") or "") for item in scenario.get("npcs") or []}
    people = {str(item.get("actor_id")): str(item.get("display_name") or "")
              for item in snapshot.get("participants") or []}
    lines = []
    for item in effects.get("clue_state_effects") or []:
        title = clues.get(str(item.get("clue_id"))) or str(item.get("clue_title") or "一条线索")
        receivers = "、".join(filter(None, (
            people.get(str(actor)) for actor in item.get("private_to_actor_ids") or item.get("add_visible_to") or [])))
        lines.append(f"把线索「{title}」" + ("告诉全队" if item.get("share_with_party") else
                                          f"只告诉{receivers}" if receivers else "记为有变化"))
    for item in effects.get("scene_transitions") or []:
        title = str(item.get("title") or scenes.get(str(item.get("scene_id"))) or "下一个地点")
        lines.append(f"带全队前往「{title}」")
    for item in effects.get("npc_state_effects") or []:
        lines.append(f"更新{npcs.get(str(item.get('npc_id'))) or '一位人物'}的状态：{npc_attitude_text(str(item.get('stance') or ''))}")
    for key, label in (("character_stat_effects", "人物数值"), ("inventory_effects", "随身物品"),
                       ("financial_effects", "现金与资产"), ("status_effects", "人物状态")):
        names = "、".join(dict.fromkeys(filter(None, (
            people.get(str(item.get("actor_id"))) for item in effects.get(key) or []))))
        if effects.get(key):
            lines.append(f"改动{names or '调查员'}的{label}")
    if effects.get("location_state_effects"):
        lines.append("更新地点状况")
    if effects.get("visibility_effects"):
        lines.append("改变谁能看到某些内容")
    return lines
