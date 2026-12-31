"""A saved character card as the keeper sees it in the library."""
from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode

from coc_runner.domain.firearm_profiles import format_firearm_damage_profile
from coc_runner.domain.combat import format_melee_damage_profile
from coc_runner.domain.investigator_finances import INVESTIGATOR_FINANCIAL_ERA_LABELS
from knowledge.schemas import CharacterSheetExtraction, KnowledgeSourceState


ATTRIBUTE_NAMES = {
    "strength": "力量", "constitution": "体质", "size": "体型", "dexterity": "敏捷", "appearance": "外貌",
    "intelligence": "智力", "power": "意志", "education": "教育",
}
_DERIVED = (("hp", "生命"), ("mp", "魔法"), ("san", "理智"), ("luck", "幸运"), ("movement_rate", "移动力"),
            ("damage_bonus", "伤害加值"), ("armor", "护甲"))
_ERAS = {era.value: label for era, label in INVESTIGATOR_FINANCIAL_ERA_LABELS.items()}


def _tiles(items: list[tuple[str, object]]) -> str:
    return '<dl class="card-facts wide">' + "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(str(value))}</dd></div>" for label, value in items) + "</dl>"


def _lines(text: str) -> str:
    return "".join(f"<p>{escape(line)}</p>" for line in text.splitlines() if line.strip())


def _weapons(sheet: CharacterSheetExtraction) -> str:
    rows = []
    for gun in sheet.weapons:
        damage, reach = format_firearm_damage_profile(
            damage_expression=gun.damage_expression, base_range_yards=gun.base_range_yards,
            range_damage_bands=gun.range_damage_bands)
        rows.append((gun.name, f"{gun.skill_name} {gun.card_skill_value}",
                     f"伤害 {damage}，射程 {reach} 码，每轮 {gun.attacks_per_round} 发，装 {gun.magazine_capacity} 发，"
                     f"备用 {gun.starting_reserve_ammo} 发"))
    for blade in sheet.melee_weapons:
        damage = format_melee_damage_profile(
            damage_expression=blade.damage_expression, damage_bonus_mode=blade.damage_bonus_mode)
        rows.append((blade.name, f"{blade.skill_name} {blade.card_skill_value}", f"伤害 {damage}"))
    return "".join(f"<li><strong>{escape(name)}</strong>，{escape(skill)}。{escape(rest)}。</li>" for name, skill, rest in rows)


def _remarks(source: KnowledgeSourceState, sheet: CharacterSheetExtraction) -> list[str]:
    facts, record = source.source_metadata, sheet.source_metadata
    workbook = facts.get("source_workbook_filename") or ""
    found = [
        (bool(workbook), f"从 {workbook} 导入的。"),
        (facts.get("skill_rule_override_used") == "true", "技能点由主持人破例。"),
        (record.get("background_override_used") == "true", "背景没写完，主持人同意了。"),
        (bool(record.get("external_roll_reference_json")), "属性是在别处掷的。"),
        (facts.get("initial_luck_record_kind") == "external_unverified", "幸运是在别处掷的。"),
        (bool(facts.get("point_buy_budget")),
         f"属性用点数买的：{facts.get('point_buy_allocated')} / {facts.get('point_buy_budget')}（按年龄调整之前）。"),
        (facts.get("keeper_secret_present") == "true" or bool(sheet.secrets), "有只给主持人看的秘密，修改的时候能看到。"),
        (facts.get("player_private_notes_present") == "true" or bool(sheet.campaign_notes), "有这个人自己的笔记。"),
    ]
    return [text for yes, text in found if yes]


def render_delete_source(source_id: str, *, card: bool) -> str:
    return (f'<form method="post" action="/app/knowledge/{quote(source_id, safe="")}/delete">'
            f'<button class="button-button ghost" type="submit" data-confirm>{"删掉这张卡" if card else "删掉这份资料"}</button></form>')


def render_character_card(source: KnowledgeSourceState) -> str:
    here = f"/app/knowledge/{quote(source.source_id, safe='')}"
    sheet = source.character_sheet_extraction
    if sheet is None:
        return (f'<section class="surface"><h2>还没读取</h2><p>这份 Excel 人物卡还没有读出来。</p><div class="toolbar">'
                f'<form method="post" action="{here}/import-character-sheet"><button class="button-button" type="submit">读取人物卡</button></form>'
                f"{render_delete_source(source.source_id, card=True)}</div></section>")
    facts = source.source_metadata
    made_here = facts.get("creation_origin") == "manual_web_builder"
    waiting = bool(source.character_sheet_review and source.character_sheet_review.manual_review_required)
    ready = made_here or bool(source.character_sheet_revisions) or not waiting
    change = (
        f'<a class="button-link secondary" href="{here}/edit-investigator">修改</a>' if made_here else
        f'<a class="button-link{" secondary" if ready else ""}" href="{here}/review-character-sheet">{"修改" if ready else "检查这张卡"}</a>'
        if source.source_format == "xlsx" else "")
    use = "/app/setup?" + urlencode({"investigator_1_source_id": source.source_id})
    who = [sheet.occupation or "没写职业", f"{sheet.age} 岁" if sheet.age is not None else "", _ERAS.get(sheet.era, sheet.era),
           sheet.sex or "", f"住在{sheet.residence}" if sheet.residence else "", f"老家{sheet.hometown}" if sheet.hometown else "",
           f"由 {sheet.player_name} 扮演" if sheet.player_name else ""]
    derived = [(label, sheet.derived_stats[key]) for key, label in _DERIVED
               if key in sheet.derived_stats and (key != "armor" or sheet.derived_stats[key])]
    skills = "".join(f"<li>{escape(name)} <strong>{value}</strong></li>"
                     for name, value in sorted(sheet.skills.items(), key=lambda item: (-item[1], item[0])) if value)
    money = "，".join(f"{label} {facts[key]}" for key, label in (
        ("living_standard_label", "生活水平"), ("cash_label", "现金"), ("other_assets_label", "其他资产")) if facts.get(key))
    weapons, items = _weapons(sheet), "".join(f"<li>{escape(item)}</li>" for item in sheet.starting_inventory)
    remarks = "".join(f"<li>{escape(text)}</li>" for text in _remarks(source, sheet))
    points = " · ".join(
        f"{label} {facts[f'{key}_points_spent']} / {facts.get(f'{key}_point_budget')}"
        for key, label in (("occupation", "职业点"), ("personal_interest", "兴趣点")) if facts.get(f"{key}_points_spent"))
    return f"""
      <section class="surface">
        <div class="surface-header"><h2>{escape(sheet.investigator_name)}</h2>
          <span class="tag{' success' if ready else ' warn'}">{'可以使用' if ready else '要检查'}</span></div>
        <p>{escape(' · '.join(filter(None, who)))}</p>
        {_tiles([*derived, *((label, sheet.core_stats[key]) for key, label in ATTRIBUTE_NAMES.items() if key in sheet.core_stats)])}
        <div class="toolbar"><a class="button-link{'' if ready else ' secondary'}" href="{escape(use, quote=True)}">用它开新团</a>{change}
          {render_delete_source(source.source_id, card=True)}</div>
        <p class="helper">修改和删掉都不影响已经开始的团。</p>
      </section>
      <section class="surface"><h2>技能</h2>{f'<p class="helper">{escape(points)}</p>' if points else ''}
        <ul class="skill-chips">{skills or '<li>没有读到技能</li>'}</ul></section>
      <section class="surface"><h2>带着什么</h2>{f'<p>{escape(money)}。</p>' if money else ''}
        {f'<ul>{weapons}{items}</ul>' if weapons or items else '<p class="empty">没有写物品和武器。</p>'}</section>
      {f'<section class="surface"><h2>背景</h2>{_lines(sheet.background_traits)}</section>' if sheet.background_traits else ''}
      {f'<section class="surface"><h2>备注</h2><ul>{remarks}</ul></section>' if remarks else ''}"""
