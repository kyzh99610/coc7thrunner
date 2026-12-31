from __future__ import annotations

from html import escape

from coc_runner.domain.firearm_profiles import format_firearm_damage_profile, parse_firearm_damage_profile
from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, NPC_COMBAT_LIMITS


PROFILE_LABELS = {
    "combat_profile": "战斗资料", "firearm_profile": "枪械资料",
    "strength": "力量", "constitution": "体质", "size": "体型", "dexterity": "敏捷",
    "fighting_brawl": "格斗（斗殴）", "dodge": "闪避", "armor_value": "护甲",
    "attack_label": "近战武器", "damage_expression": "近战伤害（db 是伤害加值）", "blows_per_round": "一轮能近战几次",
    "firearm_name": "枪的名字", "firearm_skill_name": "射击技能", "firearm_skill_value": "射击技能值",
    "firearm_damage": "枪的伤害", "firearm_range": "射程（码）", "firearm_attacks": "每轮能打几枪",
    "firearm_capacity": "弹匣容量", "firearm_loaded": "枪里的子弹", "firearm_reserve": "备用子弹",
    "firearm_malfunction": "故障值", "firearm_auto_skill_name": "全自动技能（没有就空着）",
    "firearm_auto_skill_value": "全自动技能值", "firearm_source": "备注（可以不写）",
}
CORE_FIELDS = ("strength", "constitution", "size", "dexterity", "fighting_brawl", "dodge", "armor_value", "attack_label", "damage_expression")
GUN_FIELDS = {
    "weapon_id": "firearm_weapon_id", "name": "firearm_name", "skill_name": "firearm_skill_name",
    "skill_value": "firearm_skill_value", "attacks_per_round": "firearm_attacks",
    "magazine_capacity": "firearm_capacity", "starting_loaded_ammo": "firearm_loaded",
    "starting_reserve_ammo": "firearm_reserve", "malfunction_threshold": "firearm_malfunction",
    "full_auto_skill_name": "firearm_auto_skill_name", "full_auto_skill_value": "firearm_auto_skill_value",
    "source_anchor": "firearm_source",
}


def parse_npc_profile_fields(row: dict[str, str], number: int, *, alone: bool = False) -> dict[str, object] | None:
    """``alone``: the form is about this one person, so there is nobody to count."""
    who = "" if alone else f"第 {number} 个人物："
    def checked(field: str) -> bool:
        if row[field] not in {"", "true"}:
            raise ValueError(f"{who}战斗资料没有勾选好。")
        return row[field] == "true"

    enabled, armed, impaling = (checked(field) for field in ("combat_enabled", "firearm_enabled", "firearm_impaling"))
    if armed and not enabled:
        raise ValueError(f"{who}要先勾上战斗资料，才能加枪。")
    if not enabled:
        return None
    result: dict[str, object] = {field: row[field] for field in CORE_FIELDS}
    if row.get('melee_impaling', '') not in {'', 'true'}:
        raise ValueError(f'{who}近战贯穿没有选好。')
    if row.get('melee_impaling') == 'true':
        result['melee_impaling'] = True
    if row.get('blows_per_round', '') not in {'', '1'}:
        result['blows_per_round'] = row['blows_per_round']
    if armed:
        try:
            bands = parse_firearm_damage_profile(damage_notation=row["firearm_damage"], range_notation=row["firearm_range"])
        except ValueError as exc:
            raise ValueError(f"{who}枪的伤害和射程段数要一样多，写一到三段，射程从近到远。") from exc
        gun: dict[str, object] = {key: row[field] for key, field in GUN_FIELDS.items()}
        gun["weapon_id"] = gun["weapon_id"] or f"authored-npc-{number}.firearm"
        for key in ("full_auto_skill_name", "full_auto_skill_value", "source_anchor"):
            gun[key] = gun[key] or None
        gun.update(damage_expression=bands.damage_expression, base_range_yards=bands.base_range_yards,
                   range_damage_bands=[band.model_dump() for band in bands.range_damage_bands], impaling=impaling)
        result["firearm_profile"] = gun
    return result


def npc_profile_form_values(profile: ScenarioNpcCombatProfile | None) -> dict[str, str]:
    if profile is None:
        return {}
    fields = {field: str(getattr(profile, field)) for field in CORE_FIELDS}
    fields["combat_enabled"] = "true"
    fields['melee_impaling'] = 'true' if profile.melee_impaling else ''
    fields['blows_per_round'] = str(profile.blows_per_round)
    gun = profile.firearm_profile
    if gun is not None:
        fields.update({field: "" if getattr(gun, key) is None else str(getattr(gun, key)) for key, field in GUN_FIELDS.items()})
        damage, distance = format_firearm_damage_profile(
            damage_expression=gun.damage_expression, base_range_yards=gun.base_range_yards,
            range_damage_bands=gun.range_damage_bands,
        )
        fields.update(firearm_enabled="true", firearm_impaling="true" if gun.impaling else "",
                      firearm_damage=damage, firearm_range=distance)
    return fields


def render_npc_profile_editor(values: dict[str, str], number: int, *, live: bool = False, revision: bool = False) -> str:
    def checkbox(field: str, label: str) -> str:
        return (f'<label class="checkbox-line"><input type="checkbox" name="npc_{number}_{field}" value="true" '
                + ('checked ' if values.get(f'npc_{number}_{field}') == 'true' else '') + f'/>{label}</label>')

    def control(field: str) -> str:
        defaults = {"armor_value": "0", "attack_label": "格斗（斗殴）", "damage_expression": "1d3+db",
                    "firearm_skill_name": "射击（手枪）", "firearm_attacks": "1", "firearm_reserve": "0", "blows_per_round": "1",
                    "firearm_malfunction": "100"}
        raw = values.get(f'npc_{number}_{field}', defaults.get(field, ''))
        value = escape(raw, quote=True)
        attrs = ''
        if field in CORE_FIELDS[:7] or field in {"blows_per_round", "firearm_skill_value", "firearm_capacity", "firearm_loaded", "firearm_reserve", "firearm_malfunction", "firearm_auto_skill_value"}:
            minimum = 0 if field in {"armor_value", "firearm_loaded", "firearm_reserve"} else 1
            maximum = 5000 if field == 'firearm_reserve' else 500 if field in {'firearm_capacity', 'firearm_loaded'} else 100 if field == 'firearm_malfunction' else 600 if field in CORE_FIELDS[:3] else 6 if field == 'blows_per_round' else 99
            attrs = f' type="number" min="{minimum}" max="{maximum}" step="1"'
            if raw and not raw.lstrip('-').isdigit():
                attrs = ' type="text" inputmode="numeric"'
        return f'<label>{PROFILE_LABELS[field]}<input name="npc_{number}_{field}" value="{value}" maxlength="{NPC_COMBAT_LIMITS[field]}"{attrs} /></label>'

    core = "".join(control(field) for field in (*CORE_FIELDS, "blows_per_round"))
    gun = "".join(control(field) for field in NPC_COMBAT_FIELDS if field in PROFILE_LABELS and field.startswith("firearm_"))
    weapon_id = escape(values.get(f"npc_{number}_firearm_weapon_id", ""), quote=True)
    about = ("第一次填时按体质和体型算生命。以后再改，不会补满生命和弹药，也不能换枪。" if revision else
             "生命值会按体质和体型算好。" if live else "开团时按体质和体型算生命，不影响已经开的团。")
    fields = (f'<p class="helper">{about}</p><div class="field-grid">{core}</div>'
              + checkbox("melee_impaling", "这件武器能贯穿") + checkbox("firearm_enabled", "他带枪")
              + f'<div data-when="npc_{number}_firearm_enabled=true"><p class="helper">霰弹枪的伤害和射程按距离写三段：4d6/2d6/1d6 和 10/20/50。</p>'
              f'<input type="hidden" name="npc_{number}_firearm_weapon_id" value="{weapon_id}" />'
              f'<div class="field-grid">{gun}</div>{checkbox("firearm_impaling", "子弹能贯穿")}</div>')
    if revision:
        return f'<input type="hidden" name="npc_{number}_combat_enabled" value="true">{fields}'
    return (checkbox("combat_enabled", "他可能会参加战斗")
            + f'<div class="list-card" data-when="npc_{number}_combat_enabled=true">{fields}</div>')


def render_npc_profile_summary(profile: ScenarioNpcCombatProfile | None) -> str:
    if profile is None:
        return '<p>没有战斗资料。</p>'
    rows = [('开场时的生命', str(profile.max_hit_points))] + [(PROFILE_LABELS[field], str(getattr(profile, field))) for field in CORE_FIELDS]
    if profile.blows_per_round > 1:
        rows.append((PROFILE_LABELS['blows_per_round'], str(profile.blows_per_round)))
    if profile.melee_impaling:
        rows.append(('近战贯穿', '能'))
    gun = profile.firearm_profile
    if gun is not None:
        damage, distance = format_firearm_damage_profile(damage_expression=gun.damage_expression,
            base_range_yards=gun.base_range_yards, range_damage_bands=gun.range_damage_bands)
        rows += [('枪械', gun.name), ('射击技能', f'{gun.skill_name} {gun.skill_value}'), ('伤害 / 射程（码）', f'{damage} / {distance}'),
                 ('枪里 / 容量 / 备用', f'{gun.starting_loaded_ammo} / {gun.magazine_capacity} / {gun.starting_reserve_ammo}'),
                 ('每轮 / 故障 / 贯穿', f'{gun.attacks_per_round} / {gun.malfunction_threshold} / {"是" if gun.impaling else "否"}')]
        if gun.full_auto_skill_name is not None:
            rows.append(('全自动技能', f'{gun.full_auto_skill_name} {gun.full_auto_skill_value}'))
    return '<details open><summary>战斗资料</summary><dl class="manual-facts">' + ''.join(
        f'<dt>{escape(label)}</dt><dd>{escape(value)}</dd>' for label, value in rows) + '</dl></details>'
