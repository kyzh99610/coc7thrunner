from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.character_creation import effective_investigator_skill_scores

from coc_runner.domain.combat import (
    resolve_investigator_firearm_skill_value, resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.models import CharacterAttributes, CharacterMeleeWeaponProfile, CharacterWeaponProfile
from coc_runner.domain.weapon_transfer import recipient_weapon_skill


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
        + '</ul><p class="helper">交给同伴前请声明行动，由 Keeper 在非战斗、非追逐时确认交接；不会自动复制武器或补弹。</p></section>'
    )


def render_keeper_weapon_transfers(session_id: str, snapshot: dict[str, Any]) -> str:
    participants = [p for p in snapshot.get("participants") or [] if p.get("kind") == "human"]
    placements = snapshot.get("investigator_scenes") or {}
    current = snapshot.get("current_scene") or {}
    states = snapshot.get("character_states") or {}
    chase = snapshot.get("chase_context") or {}
    blocked = (
        "请先开始或继续本局。" if snapshot.get("status") != "active" else
        "战斗或追逐中不开放幕外交接；请先结束，不能绕过行动消耗。"
        if (snapshot.get("combat_context") or {}).get("status") == "active" or chase.get("status") in {
            "setup", "active", "awaiting_keeper_resolution",
        } else None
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
