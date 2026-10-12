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
    COMBAT_WEAPON_TRANSFER_REFERENCE, WeaponTransferPlan,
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
                skill = "待核对"
            note = f"{weapon['skill_name']} {skill}"
            if field == "weapons":
                runtime = (state.get("weapon_states") or {}).get(weapon["weapon_id"])
                if runtime is None:
                    note += " · 弹药待核对"
                else:
                    note += f" · 装填 {runtime['loaded_ammo']} · 备用 {runtime['reserve_ammo']}"
                    if runtime.get("malfunctioned"):
                        note += " · 故障，不能射击"
            rows.append(
                f'<li data-weapon-id="{escape(weapon["weapon_id"], quote=True)}">'
                f'<strong>{escape(weapon["name"])}</strong> · {escape(note)}</li>'
            )
    return (
        '<section class="weapon-custody-summary"><h4>当前武器与弹药</h4>'
        '<ul class="meta-list">' + ("".join(rows) or '<li>未登记武器。</li>')
        + '</ul><p class="helper">交给或取用同伴武器前请声明行动；由 Keeper 确认幕外交接，或在战斗中核对并占用完整行动。不会自动复制武器或补弹。</p></section>'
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
                            note = "需先确认接收者技能"
                    allowed = note not in {"异地，需先汇合", "需先确认接收者技能"}
                    eligible += int(allowed)
                    options.append(
                        f'<option value="{escape(other["actor_id"], quote=True)}"{" disabled" if not allowed else ""}>'
                        f'{escape(str(other.get("display_name") or other["actor_id"]))} · {escape(note)}</option>'
                    )
                if blocked:
                    forms.append(f'<p class="helper">{escape(weapon.name)}：{escape(blocked)}</p>')
                elif eligible == 0:
                    forms.append(f'<p class="helper">{escape(weapon.name)}：没有同地点且已确认对应技能的接收者。</p>')
                else:
                    forms.append(f'''
                      <form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/investigators/{escape(actor_id)}/weapon-transfer">
                        <input type="hidden" name="operator_id" value="{escape(snapshot['keeper_id'], quote=True)}" />
                        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
                        <input type="hidden" name="weapon_kind" value="{kind}" />
                        <input type="hidden" name="weapon_id" value="{escape(weapon.weapon_id, quote=True)}" />
                        <label>接收{escape(weapon.name)}的调查员<select name="destination_actor_id" required><option value="">请选择接收者</option>{''.join(options)}</select></label>
                        <label>交接原因（只向双方与 Keeper 显示）<textarea name="reason" rows="2" minlength="5" maxlength="300" required></textarea></label>
                        <label class="checkbox-line"><input type="checkbox" name="transfer_confirmed" value="true" required /><span>Keeper 已核对当面交接意愿或取得武器的裁定，确认同时更新双方</span></label>
                        <button class="button-button secondary" type="submit">确认转交{escape(weapon.name)}</button>
                      </form>''')
        if forms:
            cards.append(
                f'<article class="list-card"><h4>{escape(str(source.get("display_name") or actor_id))}</h4>'
                + render_weapon_inventory(character, states.get(actor_id) or {}) + "".join(forms) + '</article>'
            )
    return (
        '<article id="keeper-weapon-transfer" class="list-card"><h3>武器交接</h3>'
        '<p>当面交给同伴：武器档案、剩余弹药与故障状态一起移动；原瞄准失效，接收者使用自己的技能。不额外扣款，不自动掷骰。</p>'
        + ("".join(cards) or '<p class="empty">当前没有可交接的登记武器。</p>') + '</article>'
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
            + (" · 故障状态保留" if runtime.malfunctioned else "")) if runtime else ""
    return f'''
      <details class="list-card combat-weapon-transfer-option"><summary>{escape(label)}</summary>
        <p>接收者技能：{escape(plan.weapon.skill_name)} {plan.destination_skill_value}{escape(ammo)}。不额外补弹、不解除故障。</p>
        <form class="form-stack" method="post" action="/app/sessions/{escape(session.session_id, quote=True)}/keeper/combat/weapon-transfer">
          {hidden}
          <label>声明与裁定原因（只向双方与 Keeper 显示）<textarea name="reason" rows="2" minlength="5" maxlength="300" required></textarea></label>
          <label class="checkbox-line"><input type="checkbox" name="reach_confirmed" value="true" required /><span>Keeper 已确认双方可直接接触，武器可取得，无需额外移动或先解决争夺；同一地点本身不代表伸手可及</span></label>
          <label class="checkbox-line"><input type="checkbox" name="full_action_confirmed" value="true" required /><span>玩家已明确声明（或由 Keeper 人工代管），本次裁定占用当前行动者一个完整行动，不包含攻击</span></label>
          <label class="checkbox-line"><input type="checkbox" name="transfer_confirmed" value="true" required /><span>Keeper 确认同时更新武器归属与行动消耗，之后仍须手动推进战斗顺序</span></label>
          <button class="button-button secondary" type="submit">确认{escape(label)} · 消耗完整行动</button>
        </form>
      </details>'''


def render_keeper_combat_weapon_transfers(session_id: str, snapshot: dict[str, Any]) -> str:
    if (snapshot.get("combat_context") or {}).get("status") != "active":
        return ""
    session = SessionState.model_validate(snapshot)
    current_actor = session.combat_context.current_actor_id
    plans: list[WeaponTransferPlan] = []
    blocked = "当前没有可交接的武器，请等待调查员行动位或核对武器与现场状态。"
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
        '<article id="keeper-combat-weapon-transfer" class="list-card"><h3>战斗装备交接</h3>'
        '<p>当前行动者可递交武器，或取用可接触同伴的武器（包括失能同伴）；须先声明，由 Keeper 核对。'
        '按本次人工裁定消耗一个完整行动，不自动移动角色，不免费攻击，不自动推进战斗顺序。</p>'
        f'<p class="helper">{escape(COMBAT_WEAPON_TRANSFER_REFERENCE)}</p>'
        + ("".join(_combat_transfer_form(session, plan) for plan in plans)
           or f'<p class="empty">{escape(blocked)}</p>') + '</article>'
    )
