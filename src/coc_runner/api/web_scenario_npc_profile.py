from __future__ import annotations

from html import escape

from coc_runner.domain.firearm_profiles import format_firearm_damage_profile, parse_firearm_damage_profile
from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, NPC_COMBAT_LIMITS


PROFILE_LABELS = {
    "combat_profile": "战斗资料", "firearm_profile": "枪械资料",
    "strength": "力量", "constitution": "体质", "size": "体型", "dexterity": "敏捷",
    "fighting_brawl": "格斗（斗殴）", "dodge": "闪避", "armor_value": "护甲",
    "attack_label": "近战攻击名称", "damage_expression": "近战伤害（可使用 db）",
    "firearm_name": "枪械名称", "firearm_skill_name": "射击技能名称", "firearm_skill_value": "射击技能值",
    "firearm_damage": "枪械伤害", "firearm_range": "射程（码）", "firearm_attacks": "每轮射击次数",
    "firearm_capacity": "装弹容量", "firearm_loaded": "初始装填弹药", "firearm_reserve": "初始备用弹药",
    "firearm_malfunction": "故障值", "firearm_auto_skill_name": "全自动技能名称（不用则留空）",
    "firearm_auto_skill_value": "全自动技能值（不用则留空）", "firearm_source": "资料出处（可空）",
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


def parse_npc_profile_fields(row: dict[str, str], number: int) -> dict[str, object] | None:
    def checked(field: str) -> bool:
        if row[field] not in {"", "true"}:
            raise ValueError(f"NPC {number} 的战斗确认选项无效。")
        return row[field] == "true"

    enabled, armed, impaling = (checked(field) for field in ("combat_enabled", "firearm_enabled", "firearm_impaling"))
    if armed and not enabled:
        raise ValueError(f"NPC {number} 配置枪械前，请先启用并核对战斗资料。")
    if not enabled:
        return None
    result: dict[str, object] = {field: row[field] for field in CORE_FIELDS}
    if row.get('melee_impaling', '') not in {'', 'true'}:
        raise ValueError(f'NPC {number} 的近战贯穿选项无效。')
    if row.get('melee_impaling') == 'true':
        result['melee_impaling'] = True
    if armed:
        try:
            bands = parse_firearm_damage_profile(damage_notation=row["firearm_damage"], range_notation=row["firearm_range"])
        except ValueError as exc:
            raise ValueError(f"NPC {number} 的枪械伤害 / 射程无效；请按相同数量填写一至三段，射程须递增。") from exc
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
        defaults = {"armor_value": "0", "attack_label": "格斗（斗殴）", "damage_expression": "1d3+db"}
        raw = values.get(f'npc_{number}_{field}', defaults.get(field, ''))
        value = escape(raw, quote=True)
        attrs = ''
        if field in CORE_FIELDS[:7] or field in {"firearm_skill_value", "firearm_capacity", "firearm_loaded", "firearm_reserve", "firearm_malfunction", "firearm_auto_skill_value"}:
            minimum = 0 if field in {"armor_value", "firearm_loaded", "firearm_reserve"} else 1
            maximum = 5000 if field == 'firearm_reserve' else 500 if field in {'firearm_capacity', 'firearm_loaded'} else 100 if field == 'firearm_malfunction' else 99
            attrs = f' type="number" min="{minimum}" max="{maximum}" step="1"'
            if raw and not raw.lstrip('-').isdigit():
                attrs = ' type="text" inputmode="numeric"'
        return f'<label>{PROFILE_LABELS[field]}<input name="npc_{number}_{field}" value="{value}" maxlength="{NPC_COMBAT_LIMITS[field]}"{attrs} /></label>'

    enabled = values.get(f'npc_{number}_combat_enabled') == 'true'
    gun_controls = ''.join(control(field) for field in NPC_COMBAT_FIELDS if field in PROFILE_LABELS and field.startswith('firearm_'))
    weapon_id = escape(values.get(f'npc_{number}_firearm_weapon_id', ''), quote=True)
    explanation = ('登记时按体质与体型计算初始 HP；只初始化这个新人物，不修改其他 NPC 的伤势或弹药。'
                   if live else '创建新团时按体质与体型计算初始 HP；此处是剧本初始配置，不是旧团伤势记录。')
    if revision:
        explanation = ('只在首次补齐资料时按体质与体型初始化 HP；首次添枪时核对初始弹药。'
                       '已有 HP、弹药、故障与伤势保留，不会按初始值重发；不能借此换枪或删除既有枪械。')
    continuation = ('这是原 NPC 的资料修订，不会新建、介绍或移动人物。' if revision else
                    '继续同一人物请使用跨场次回忆与生命值裁定。')
    heading = '战斗资料（仅 Keeper）' if revision else '战斗资料（可选，仅 Keeper）'
    return (f'<details class="list-card" {"open" if enabled or revision else ""}><summary>{heading}</summary>'
            '<p>普通人物可不填写。勾选后须核对数值。' + explanation
            + '不会自动介绍 NPC 或开始战斗；' + continuation + '</p>'
            + checkbox('combat_enabled', '我已核对并启用此 NPC 的战斗资料')
            + f'<div class="form-grid">{"".join(control(field) for field in CORE_FIELDS)}</div>'
            + checkbox('melee_impaling', '我已核对：这件近战武器可贯穿（不按名称推断）')
            + '<details><summary>枪械与初始弹药（可选）</summary><p>按人物卡武器栏填写；霰弹伤害与射程可成对填写，如 4d6/2d6/1d6 与 10/20/50。'
            '枪械伤害不加 db。全自动必须同时核对对应技能名称与技能值。</p>'
            + checkbox('firearm_enabled', '我已核对此 NPC 的枪械与初始弹药')
            + f'<input type="hidden" name="npc_{number}_firearm_weapon_id" value="{weapon_id}" />'
            + f'<div class="form-grid">{gun_controls}</div>' + checkbox('firearm_impaling', '此枪械可贯穿')
            + '</details></details>')


def render_npc_profile_summary(profile: ScenarioNpcCombatProfile | None) -> str:
    if profile is None:
        return '<p>战斗资料：未配置；不会自动补数值。</p>'
    rows = [('初始 HP', str(profile.max_hit_points))] + [(PROFILE_LABELS[field], str(getattr(profile, field))) for field in CORE_FIELDS]
    if profile.melee_impaling:
        rows.append(('近战贯穿', '已核对，可贯穿'))
    gun = profile.firearm_profile
    if gun is not None:
        damage, distance = format_firearm_damage_profile(damage_expression=gun.damage_expression,
            base_range_yards=gun.base_range_yards, range_damage_bands=gun.range_damage_bands)
        rows += [('枪械', gun.name), ('射击技能', f'{gun.skill_name} {gun.skill_value}'), ('枪械伤害 / 射程（码）', f'{damage} / {distance}'),
                 ('初始装填 / 容量 / 备用', f'{gun.starting_loaded_ammo} / {gun.magazine_capacity} / {gun.starting_reserve_ammo}'),
                 ('每轮 / 故障 / 贯穿', f'{gun.attacks_per_round} / {gun.malfunction_threshold} / {"是" if gun.impaling else "否"}')]
        if gun.full_auto_skill_name is not None:
            rows.append(('全自动技能', f'{gun.full_auto_skill_name} {gun.full_auto_skill_value}'))
    return '<details open><summary>战斗资料（仅 Keeper，初始配置）</summary><dl class="detail-list">' + ''.join(
        f'<dt>{escape(label)}</dt><dd>{escape(value)}</dd>' for label, value in rows) + '</dl></details>'
