from __future__ import annotations

from html import escape
from typing import Any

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
                skill = "还没看"
            note = f"{weapon['skill_name']} {skill}"
            if field == "weapons":
                runtime = (state.get("weapon_states") or {}).get(weapon["weapon_id"])
                if runtime is None:
                    note += " · 弹药等你看"
                else:
                    note += f" · 装填 {runtime['loaded_ammo']} · 备用 {runtime['reserve_ammo']}"
                    if runtime.get("malfunctioned"):
                        note += " · 故障，不能射击"
            rows.append(
                f'<li data-weapon-id="{escape(weapon["weapon_id"], quote=True)}">'
                f'<strong>{escape(weapon["name"])}</strong> · {escape(note)}</li>'
            )
    return (
        '<section class="weapon-custody-summary"><h3>武器</h3>'
        '<ul class="meta-list">' + ("".join(rows) or '<li>没有武器</li>')
        + '</ul></section>'
    )


def render_keeper_weapon_transfers(session_id: str, snapshot: dict[str, Any]) -> str:
    participants = [p for p in snapshot.get("participants") or [] if p.get("kind") == "human"]
    placements = snapshot.get("investigator_scenes") or {}
    current = snapshot.get("current_scene") or {}
    states = snapshot.get("character_states") or {}
    chase = snapshot.get("chase_context") or {}
    blocked = (
        "请先开始或继续本局。" if snapshot.get("status") != "active" else
        "追逐中不开放幕外交接；请先结束，不能绕过行动消耗。" if chase.get("status") in {
            "setup", "active", "awaiting_keeper_resolution",
        } else "战斗中请使用下方战斗装备交接，不能绕过行动消耗。"
        if (snapshot.get("combat_context") or {}).get("status") == "active" else None
    )
    cards: list[str] = []
    for source in participants:
        actor_id = source["actor_id"]
        character = source.get("character") or {}
        forms: list[str] = []
        for kind, field, model in (
            ("firearm", "weapons", CharacterWeaponProfile),
            ("melee", "melee_weapons", CharacterMeleeWeaponProfile),
        ):
            for raw in character.get(field) or []:
                weapon = model.model_validate(raw)
                options: list[str] = []
                eligible = 0
                for other in participants:
                    if other["actor_id"] == actor_id:
                        continue
                    note = ""
                    if (placements.get(actor_id) or current).get("scene_id") != (placements.get(other["actor_id"]) or current).get("scene_id"):
                        note = "异地，需先汇合"
                    else:
                        try:
                            skill = recipient_weapon_skill(weapon, _skills(
                                other.get("character") or {}, states.get(other["actor_id"]) or {},
                            ))
                            note = f"{weapon.skill_name} {skill}"
                        except ValueError:
                            note = "先看看对方会不会用"
                    allowed = note not in {"异地，需先汇合", "先看看对方会不会用"}
                    eligible += int(allowed)
                    options.append(
                        f'<option value="{escape(other["actor_id"], quote=True)}"{" disabled" if not allowed else ""}>'
                        f'{escape(str(other.get("display_name") or other["actor_id"]))} · {escape(note)}</option>'
                    )
                if blocked:
                    forms.append(f'<p class="helper">{escape(weapon.name)}：{escape(blocked)}</p>')
                elif eligible == 0:
                    forms.append(f'<p class="helper">{escape(weapon.name)}：旁边没有会用它的人。</p>')
                else:
                    forms.append(f'''
                      <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/investigators/{escape(actor_id)}/weapon-transfer">
                        <input type="hidden" name="operator_id" value="{escape(snapshot['keeper_id'], quote=True)}" />
                        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
                        <input type="hidden" name="weapon_kind" value="{kind}" />
                        <input type="hidden" name="weapon_id" value="{escape(weapon.weapon_id, quote=True)}" />
                        <label>接收{escape(weapon.name)}的调查员<select name="destination_actor_id" required><option value="">给谁</option>{''.join(options)}</select></label>
                        <label>交接原因（只向双方与主持人显示）<textarea name="reason" rows="2" minlength="5" maxlength="300" required></textarea></label>
                        <input type="hidden" name="transfer_confirmed" value="true" />
                        <button class="button-button secondary" type="submit">确认转交{escape(weapon.name)}</button>
                      </form>''')
        if forms:
            cards.append(
                f'<article class="list-card"><h4>{escape(str(source.get("display_name") or actor_id))}</h4>'
                + render_weapon_inventory(character, states.get(actor_id) or {}) + "".join(forms) + '</article>'
            )
    return (
        '<article id="keeper-weapon-transfer" class="list-card">'
        '<p>弹药和故障跟着武器走，接手的人用自己的技能。</p>'
        + ("".join(cards) or '<p class="empty">没有人带着武器。</p>') + '</article>'
    )


def _combat_transfer_form(session: SessionState, plan: WeaponTransferPlan) -> str:
    giving = plan.combat_action_actor_id == plan.source.actor_id
    label = (f"递交{plan.weapon.name}给 {plan.destination.display_name}" if giving else
             f"从 {plan.source.display_name} 处取用{plan.weapon.name}")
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
    ammo = (f" · 装填 {runtime.loaded_ammo} · 备用 {runtime.reserve_ammo}"
            + (" · 还是坏的" if runtime.malfunctioned else "")) if runtime else ""
    return f'''
      <details class="list-card combat-weapon-transfer-option"><summary>{escape(label)}</summary>
        <p>对方的技能：{escape(plan.weapon.skill_name)} {plan.destination_skill_value}{escape(ammo)}。不额外补弹、不解除故障。</p>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/combat/weapon-transfer">
          {hidden}
          <label>为什么可以这样做（双方和主持人能看到）<textarea name="reason" rows="2" minlength="5" maxlength="300" required></textarea></label>
          <label class="checkbox-line"><input type="checkbox" name="reach_confirmed" value="true" required /><span>两个人碰得到，武器也拿得到</span></label>
          <input type="hidden" name="full_action_confirmed" value="true" />
          <input type="hidden" name="transfer_confirmed" value="true" />
          <button class="button-button secondary" type="submit">确认{escape(label)} · 消耗完整行动</button>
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
        '<article id="keeper-combat-weapon-transfer" class="list-card">'
        '<p>可以把武器递给同伴，也可以从身边的同伴那里拿（对方倒下了也行）。用掉一个行动，不能同时攻击。</p>'
        + ("".join(_combat_transfer_form(session, plan) for plan in plans)
           or f'<p class="empty">{escape(blocked)}</p>') + '</article>'
    )
