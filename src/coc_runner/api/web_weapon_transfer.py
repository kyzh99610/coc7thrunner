from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.character_creation import effective_investigator_skill_scores

from coc_runner.domain.combat import (
    resolve_investigator_firearm_skill_value, resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.models import (
    CharacterAttributes, CharacterMeleeWeaponProfile, CharacterWeaponProfile, SessionState,
)
from coc_runner.domain.weapon_transfer import (
    WeaponTransferPlan,
    plan_combat_weapon_transfer, recipient_weapon_skill,
)


def _skills(character: dict[str, Any], state: dict[str, Any]) -> dict[str, int]:
    return effective_investigator_skill_scores(
        attributes=CharacterAttributes.model_validate(character["attributes"])
        if character.get("attributes") else None,
        listed_skills=character.get("skills") or {}, current_skills=state.get("skill_baseline"),
    )


def render_weapon_inventory(character: dict[str, Any], state: dict[str, Any]) -> str:
    rows: list[str] = []
    for field, resolve in (
        ("weapons", resolve_investigator_firearm_skill_value),
        ("melee_weapons", resolve_investigator_melee_weapon_skill_value),
    ):
        for weapon in character.get(field) or []:
            try:
                skill = str(resolve(
                    skill_name=weapon["skill_name"], skills=_skills(character, state),
                    card_skill_value=weapon["card_skill_value"],
                ))
            except ValueError:
                skill = "不会用"
            note = f"{weapon['skill_name']} {skill}"
            if field == "weapons":
                runtime = (state.get("weapon_states") or {}).get(weapon["weapon_id"])
                if runtime is None:
                    note += " · 弹药没有记录"
                else:
                    note += f" · 枪里 {runtime['loaded_ammo']} 发，备用 {runtime['reserve_ammo']} 发"
                    if runtime.get("malfunctioned"):
                        note += " · 坏了，打不响"
            rows.append(
                f'<li data-weapon-id="{escape(weapon["weapon_id"], quote=True)}">'
                f'<strong>{escape(weapon["name"])}</strong> · {escape(note)}</li>'
            )
    return f'<ul class="meta-list weapon-custody-summary">{"".join(rows) or "<li>没有武器</li>"}</ul>'


def render_weapon_transfer_forms(snapshot: Mapping[str, Any], source: Mapping[str, Any]) -> str:
    """Give one of this investigator's weapons to someone standing next to them who can use it."""
    if snapshot.get("status") != "active":
        return ""
    fighting = (snapshot.get("combat_context") or {}).get("status") == "active"
    chasing = (snapshot.get("chase_context") or {}).get("status") in {"setup", "active", "awaiting_keeper_resolution"}
    if fighting or chasing:
        return f'<p class="helper">{"战斗中递武器要用掉行动，去「战斗与追逐」里递" if fighting else "追逐结束后才能递武器"}。</p>'
    current, places = snapshot.get("current_scene") or {}, snapshot.get("investigator_scenes") or {}
    actor_id, character = str(source["actor_id"]), source.get("character") or {}
    here = (places.get(actor_id) or current).get("scene_id")
    near = [p for p in snapshot.get("participants") or [] if p.get("kind") == "human" and p["actor_id"] != actor_id
            and (places.get(p["actor_id"]) or current).get("scene_id") == here]
    forms: list[str] = []
    for kind, field, model in (("firearm", "weapons", CharacterWeaponProfile), ("melee", "melee_weapons", CharacterMeleeWeaponProfile)):
        for raw in character.get(field) or []:
            weapon = model.model_validate(raw)
            options: list[str] = []
            for other in near:
                state = (snapshot.get("character_states") or {}).get(other["actor_id"]) or {}
                try:
                    skill = recipient_weapon_skill(weapon, _skills(other.get("character") or {}, state))
                except ValueError:
                    continue
                options.append(f'<option value="{escape(str(other["actor_id"]), quote=True)}">'
                               f'{escape(str(other.get("display_name")))}（{escape(weapon.skill_name)} {skill}）</option>')
            if not options:
                continue
            url = f'/app/sessions/{quote(str(snapshot["session_id"]), safe="")}/keeper/investigators/{quote(actor_id, safe="")}/weapon-transfer'
            forms.append(f'''<form class="form-stack" method="post" action="{escape(url, quote=True)}">
                <input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}">
                <input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}">
                <input type="hidden" name="weapon_kind" value="{kind}"><input type="hidden" name="transfer_confirmed" value="true">
                <input type="hidden" name="weapon_id" value="{escape(weapon.weapon_id, quote=True)}">
                <div class="form-line"><label>把{escape(weapon.name)}交给<select name="destination_actor_id" required>{"".join(options)}</select></label>
                  <button class="button-button secondary" type="submit">交过去</button></div></form>''')
    return "".join(forms)


def _combat_transfer_form(session: SessionState, plan: WeaponTransferPlan) -> str:
    giving = plan.combat_action_actor_id == plan.source.actor_id
    label = (f"把{plan.weapon.name}递给{plan.destination.display_name}" if giving else
             f"从{plan.source.display_name}那里拿{plan.weapon.name}")
    fields = {
        "operator_id": session.keeper_id, "expected_state_version": str(session.state_version),
        "source_actor_id": plan.source.actor_id, "destination_actor_id": plan.destination.actor_id,
        "combat_action_actor_id": plan.combat_action_actor_id,
        "weapon_kind": "firearm" if isinstance(plan.weapon, CharacterWeaponProfile) else "melee",
        "weapon_id": plan.weapon.weapon_id,
    }
    hidden = "".join(
        f'<input type="hidden" name="{name}" value="{escape(str(value), quote=True)}" />'
        for name, value in fields.items()
    )
    runtime = plan.weapon_state
    ammo = (f" · 枪里 {runtime.loaded_ammo} 发，备用 {runtime.reserve_ammo} 发"
            + (" · 还是坏的" if runtime.malfunctioned else "")) if runtime else ""
    return f'''
      <details class="list-card combat-weapon-transfer-option"><summary>{escape(label)}</summary>
        <p>拿到的人：{escape(plan.weapon.skill_name)} {plan.destination_skill_value}{escape(ammo)}</p>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/combat/weapon-transfer">
          {hidden}
          <input type="hidden" name="reach_confirmed" value="true" />
          <input type="hidden" name="full_action_confirmed" value="true" />
          <input type="hidden" name="transfer_confirmed" value="true" />
          <button class="button-button secondary" type="submit">{escape(label)}（用掉这一轮）</button>
        </form>
      </details>'''


def render_keeper_combat_weapon_transfers(session_id: str, snapshot: dict[str, Any]) -> str:
    if (snapshot.get("combat_context") or {}).get("status") != "active":
        return ""
    session = SessionState.model_validate(snapshot)
    current_actor = session.combat_context.current_actor_id
    plans: list[WeaponTransferPlan] = []
    blocked = "现在没有能交接的武器，或还没轮到这个人。"
    for source in session.participants:
        for destination in session.participants:
            if source.actor_id == destination.actor_id or current_actor not in {source.actor_id, destination.actor_id}:
                continue
            for kind, weapons in (("firearm", source.character.weapons), ("melee", source.character.melee_weapons)):
                for weapon in weapons:
                    try:
                        plans.append(plan_combat_weapon_transfer(
                            session, source_actor_id=source.actor_id,
                            destination_actor_id=destination.actor_id, weapon_kind=kind,
                            weapon_id=weapon.weapon_id, combat_action_actor_id=current_actor,
                            reach_confirmed=True, full_action_confirmed=True,
                        ))
                    except ValueError as exc:
                        blocked = str(exc)
    return (
        '<section id="keeper-combat-weapon-transfer">'
        '<p>两个人要碰得到。对方倒下了也能从他身上拿。</p>'
        + ("".join(_combat_transfer_form(session, plan) for plan in plans)
           or f'<p class="empty">{escape(blocked)}</p>') + '</section>'
    )
