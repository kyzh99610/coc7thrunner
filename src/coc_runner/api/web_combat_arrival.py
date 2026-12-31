"""Let an investigator who is elsewhere, or who left, join a fight that is already running."""
from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.api.web_combat import current_name, hidden, number, pick

_PENDING = (
    "pending_npc_attack", "pending_npc_fighting_maneuver",
    "pending_investigator_npc_melee_attack", "pending_investigator_npc_fighting_maneuver",
)


def _can_come(actor: str, snapshot: dict[str, Any]) -> bool:
    state = (snapshot.get("character_states") or {}).get(actor) or {}
    seat = (snapshot.get("participant_attendance") or {}).get(actor) or {}
    return (state.get("current_hit_points", 0) != 0 and seat.get("status", "present") == "present"
            and not any(state.get(flag) for flag in ("is_unconscious", "is_dying", "death_confirmed")))


def render_keeper_combat_arrivals(session_id: str, snapshot: dict[str, Any]) -> str:
    combat = snapshot.get("combat_context") or {}
    fighting = combat.get("participant_actor_ids") or []
    coming = [
        person for person in snapshot.get("participants") or []
        if person.get("kind") == "human" and person["actor_id"] not in fighting and _can_come(str(person["actor_id"]), snapshot)
    ]
    if combat.get("status") != "active" or not coming:
        return ""
    if (any(combat.get(field) for field in _PENDING)
            or (snapshot.get("player_turn_status") or {}).get("combat_investigation_pending")
            or any(state.get("pending_damage_context") for state in (snapshot.get("character_states") or {}).values())):
        return '<p class="helper">先处理完这次攻击和伤害，再让人加入战斗。</p>'
    return '<section id="keeper-combat-arrivals">' + "".join(_arrival(session_id, snapshot, combat, person) for person in coming) + "</section>"


def _arrival(session_id: str, snapshot: dict[str, Any], combat: dict[str, Any], person: dict[str, Any]) -> str:
    actor, name = str(person["actor_id"]), str(person.get("display_name") or "调查员")
    names = {npc["npc_id"]: npc["name"] for npc in (snapshot.get("scenario") or {}).get("npcs") or []}
    here = snapshot.get("current_scene") or {}
    origin = (snapshot.get("investigator_scenes") or {}).get(actor, here)
    dexterity = int(((person.get("character") or {}).get("attributes") or {}).get("dexterity") or 0)
    ties = [entry for entry in combat.get("turn_order") or [] if entry["dexterity"] == dexterity]
    order = pick(
        "tie_before_actor_id", [(str(entry["actor_id"]), f"排在{entry['display_name']}前面") for entry in ties],
        label="敏捷一样，排在哪里", empty="排在最后", required=False) + hidden(tie_order_confirmed="true") if ties else ""
    distances = "".join(
        number(f"arrival_npc_distance__{escape(str(npc_id), quote=True)}", f"离{names.get(npc_id, '对方')}多远（英尺）", low=0, high=12000)
        for npc_id in combat.get("selected_npc_ids") or [])
    waiting = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="resolve_player_action__{escape(str(action["action_id"]), quote=True)}" value="true">'
        f'{escape(str(action["text"]))}</label>'
        for action in (snapshot.get("player_turn_status") or {}).get("pending_actions") or [] if action["actor_id"] == actor)
    sources = f"<fieldset><legend>一起了结他等着的行动</legend>{waiting}</fieldset>" if waiting else ""
    owed = (combat.get("departed_action_debts") or {}).get(actor)
    debt = f'<p class="helper">他之前卧倒过，进来后还要跳过 {int(owed)} 次行动。</p>' if owed else ""
    known = (
        '<label class="checkbox-row"><input type="checkbox" name="npc_introductions_confirmed" value="true">让他认识眼前的对手</label>')
    return f"""
      <details><summary>让{escape(name)}加入战斗</summary>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combat/arrive">
          {hidden(operator_id=snapshot.get("keeper_id") or "", expected_state_version=int(snapshot.get("state_version") or 0),
                  actor_id=actor, target_scene_id=here.get("scene_id") or "", transition_confirmed="true")}
          <p class="helper">他现在在{escape(str(origin.get("title") or "别处"))}，敏捷 {dexterity}。</p>{debt}
          <label>什么时候开始行动<select name="arrival_timing"><option value="next_round">下一轮</option>
            <option value="remaining_round">这一轮，还没轮过他的位置</option></select></label>
          <p class="helper">这一轮撤走过的人，下一轮才能行动。现在轮到{escape(current_name(combat))}。</p>
          {order}{distances}{known}{sources}
          <label>他赶到时看到什么（只告诉他）<textarea name="reason" maxlength="200" required rows="2"></textarea></label>
          <details><summary>他还不知道这个地方</summary>
            <label>他看到的地名<input name="public_title" maxlength="120"></label>
            <label>他看到的样子<textarea name="public_summary" maxlength="600" rows="2"></textarea></label>
            <label class="checkbox-row"><input type="checkbox" name="keeper_override_confirmed" value="true">这里还没开放也让他来</label>
          </details>
          <button class="button-button secondary" type="submit">让他加入</button>
        </form></details>"""
