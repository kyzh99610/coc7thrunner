from __future__ import annotations

from html import escape
from urllib.parse import quote

from coc_runner.application.investigator_card_export import CardCheck, InvestigatorCardExport
from coc_runner.api.web_campaign_settings import render_campaign_settings
from coc_runner.api.web_character_background import background_fields


def _checks(checks: list[CardCheck], *, skills: bool = False) -> str:
    rows = "".join(
        f'<tr><th scope="row">{escape(check.name)}</th><td>{check.regular}</td>'
        f'<td>{check.hard}</td><td>{check.extreme}</td>'
        + (f'<td>{"✓" if check.development_marked else "—"}</td>' if skills else "") + '</tr>'
        for check in checks
    )
    return ('<table><thead><tr><th scope="col">项目</th><th scope="col">普通</th>'
            '<th scope="col">困难</th><th scope="col">极难</th>'
            + ('<th scope="col">成长标记</th>' if skills else '')
            + '</tr></thead><tbody>' + rows + '</tbody></table>')


def render_investigator_card(card: InvestigatorCardExport, *, offline: bool = False) -> str:
    base = (f"/app/sessions/{quote(card.session_id, safe='')}/investigator/"
            f"{quote(card.actor_id, safe='')}")
    navigation = "" if offline else f"""
      <nav aria-label="人物卡操作"><a href="{escape(base, quote=True)}">返回我的调查</a>
        <a href="{escape(base, quote=True)}/character-card?download=true">下载离线人物卡</a>
        <a href="{escape(base, quote=True)}/character-card.json">下载 JSON 数据</a></nav>"""
    stats = "".join(f'<div><dt>{label}</dt><dd>{escape(str(value))}</dd></div>' for label, value in (
        ("体力 HP", f"{card.hit_points} / {card.max_hit_points}"),
        ("理智 SAN", f"{card.sanity} / {card.max_sanity}"),
        ("魔法 MP", f"{card.magic_points} / {card.max_magic_points}"), ("幸运 Luck", card.luck),
        ("移动力 MOV", card.movement_rate), ("伤害加值 DB", card.damage_bonus),
        ("体格 Build", card.build), ("护甲 Armor", card.armor),
    ))
    weapon_rows: list[str] = []
    for weapon in card.weapons:
        detail = (f"基础射程 {weapon.base_range_yards} yd · 每轮 {weapon.attacks_per_round} · "
                  f"弹仓容量 {weapon.magazine_capacity} · 已装 {weapon.loaded_ammo if weapon.loaded_ammo is not None else '未记录'} · "
                  f"备用 {weapon.reserve_ammo if weapon.reserve_ammo is not None else '未记录'} · "
                  f"故障阈值 {weapon.malfunction_threshold} · "
                  f"{'已故障' if weapon.malfunctioned else '未故障' if weapon.malfunctioned is False else '故障状态未记录'}"
                  if weapon.kind == "firearm" else "近战武器")
        if weapon.range_damage_bands:
            detail += " · 分段伤害 " + " / ".join(weapon.range_damage_bands)
        weapon_rows.append(f"<tr><th scope='row'>{escape(weapon.name)}</th>"
                           f"<td>{escape(weapon.skill_name)} {weapon.skill_value}</td>"
                           f"<td>{escape(weapon.damage)}{' · 可穿刺' if weapon.impaling else ''}</td>"
                           f"<td>{escape(detail)}</td></tr>")
    weapons = ('<table><thead><tr><th scope="col">武器</th><th scope="col">技能</th>'
               '<th scope="col">伤害</th><th scope="col">当前装备状态</th></tr></thead><tbody>'
               + ''.join(weapon_rows) + '</tbody></table>' if weapon_rows else '<p>未记录武器。</p>')
    inventory = ''.join(f'<li>{escape(item)}</li>' for item in card.inventory)
    finance = card.finances
    finance_html = (
        '<section><h2>资产</h2><dl class="stats">' + ''.join(
            f'<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>' for label, value in (
                ("财务参考表", finance.era), ("生活水平", finance.living_standard),
                ("当前现金", finance.cash), ("其他资产", finance.other_assets),
                ("消费水平", finance.spending_level),
            )) + '</dl></section>' if finance else ''
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{escape(card.name)} · 当前人物卡</title><style>
:root{{color-scheme:light;--ink:#28322d;--paper:#f4f0e6;--accent:#805034;--line:#d8d0bf}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(135deg,#e7e7d9,var(--paper));color:var(--ink);font-family:"Noto Serif SC","Microsoft YaHei",serif;line-height:1.6}}
main{{max-width:1080px;margin:auto;padding:32px}}header{{border-top:6px solid var(--accent);padding-top:20px}}h1{{font-size:2.2rem;margin:8px 0}}h2{{font-size:1.3rem;color:var(--accent)}}.eyebrow{{letter-spacing:.12em}}nav{{display:flex;flex-wrap:wrap;gap:12px}}a{{color:var(--accent);padding:6px 0}}section{{padding:16px 0;border-bottom:1px solid var(--line)}}
.stats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}}dt{{font-size:.85rem}}dd{{margin:0;font-size:1.15rem;font-weight:600}}table{{width:100%;border-collapse:collapse;font-size:.9rem}}th,td{{text-align:left;border-bottom:1px solid var(--line);padding:8px;overflow-wrap:anywhere}}p,li,dd,h1,th{{overflow-wrap:anywhere}}footer{{font-size:.8rem;padding-top:24px}}.hint{{color:#566257}}
@media(max-width:600px){{main{{padding:16px}}.stats{{grid-template-columns:repeat(2,minmax(0,1fr))}}th,td{{padding:5px}}}}
@media print{{@page{{size:A4;margin:14mm}}body{{background:white}}main{{padding:0;max-width:none}}nav,.print-help{{display:none}}h2,thead{{break-after:avoid}}tr,.stats>div{{break-inside:avoid}}thead{{display:table-header-group}}header{{border-top-width:3px}}}}
</style></head><body><main><header><div class="eyebrow">调查员档案 / CURRENT CHARACTER SHEET</div>
<h1>{escape(card.name)}</h1><p>{escape(card.occupation)} · {card.age} 岁</p>{navigation}
<p class="print-help">打印或保存 PDF：使用浏览器菜单中的“打印”（Ctrl+P）。离线人物卡无需联网即可打开。</p>
<p class="hint">这是当前已保存人物数值的只读副本，不是完整存档，不能用于导入恢复。私密笔记、线索、剧情记录与 Keeper 秘密不会打包在此卡中。</p></header>
{render_campaign_settings(card.campaign_settings)}
<section><h2>当前状态</h2><dl class="stats">{stats}</dl><p>伤势与状态：{escape('、'.join(card.conditions) or '未记录异常状态')}</p>
<p>Keeper 确认的理智后续：{escape(card.sanity_condition or '暂无已确认的疯狂状态')}</p></section>
<section><h2>属性与检定</h2>{_checks(card.attributes)}</section>
<section><h2>技能与成长</h2><p class="hint">包含已保存的成长数值；勾选表示仍待成长检定，不代表已加点。</p>{_checks(card.skills, skills=True)}</section>
<section><h2>武器与弹药</h2>{weapons}</section><section><h2>随身物品</h2><ul>{inventory or '<li>未记录随身物品。</li>'}</ul></section>
{finance_html}{'<section><h2>人物背景（个人私密）</h2>' + background_fields(card.background) + '</section>' if card.background else ''}<footer>保存版本 {card.state_version} · {escape(card.saved_at.isoformat())}<br>
会话 {escape(card.session_id)} · 角色 {escape(card.actor_id)} · {card.schema_version}</footer></main></body></html>"""
