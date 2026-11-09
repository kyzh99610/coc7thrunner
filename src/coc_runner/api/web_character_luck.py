from __future__ import annotations

from collections.abc import Mapping
from html import escape

from coc_runner.domain.character_rolls import InitialInvestigatorLuckRoll


def validate_initial_luck_form(values: Mapping[str, str]) -> None:
    if values.get("age_adjustment_applied") == "confirmed":
        raise ValueError("请先撤销年龄补正，再填写初始幸运；不会把补正后的结果覆盖。")
    if values.get("standard_roll_receipt") or values.get("external_roll_reference"):
        raise ValueError("标准骰点已包含幸运；请先明确改用购点或手工填写，不能混用来源。")
    if values.get("luck_replace_confirmed") != "confirmed":
        raise ValueError("请先确认只替换初始幸运；属性、技能、购点基准和背景不会修改。")


def apply_initial_luck_to_form(values: dict[str, str], receipt: InitialInvestigatorLuckRoll) -> None:
    validate_initial_luck_form(values)
    if receipt.verification_tag is None:
        raise ValueError("初始幸运缺少本机来源校验，未填写。")
    values["starting_luck"] = str(receipt.starting_luck)
    values["luck_roll_receipt"] = receipt.model_dump_json()
    values["external_luck_reference"] = ""
    for key in ("luck_replace_confirmed", "keeper_review_confirmed", "keeper_point_buy_review_confirmed"):
        values[key] = ""


def render_initial_luck_section(values: Mapping[str, str], *, is_edit: bool) -> str:
    local = values.get("luck_roll_receipt") or ""
    external = values.get("external_luck_reference") or ""
    hidden = "".join(f'<input type="hidden" name="{key}" value="{escape(raw, quote=True)}" />'
                     for key, raw in (("luck_roll_receipt", local), ("external_luck_reference", external)))
    record_html = ""
    if local or external:
        try:
            record = InitialInvestigatorLuckRoll.model_validate_json(local or external)
        except ValueError:
            record_html = '<p class="helper">初始幸运记录无法核对，请重新取得记录或保留当前值按手工方式审阅。</p>'
        else:
            label = "外来初始幸运参考（未由本机验证）" if external else "本机初始幸运记录"
            record_html = (f'<h3>{label}</h3><p>原始幸运：({" + ".join(map(str, record.dice))}) × 5 = {record.starting_luck}；'
                f'当前填写：{escape(values.get("starting_luck") or "")}。</p>'
                '<p class="helper">原始骰点不含年龄补正；当前值允许 Keeper 明确修改，但不会冒充骰出结果。保存前须复核。</p>')
    if is_edit:
        return hidden + (f'<fieldset><legend>创建时的初始幸运记录</legend>{record_html}</fieldset>' if record_html else "")
    standard = bool(values.get("standard_roll_receipt") or values.get("external_roll_reference"))
    disabled = "disabled" if standard or values.get("age_adjustment_applied") == "confirmed" else ""
    hint = '<p class="helper">标准属性骰点已含幸运，无需另掷；改用购点时会单独保留幸运来源。</p>' if standard else ""
    return hidden + f'''<fieldset id="initial-luck-roll"><legend>初始幸运独立掷骰</legend>
      <p class="helper">适用于购点或手工建卡：3d6 × 5，不占用属性或技能预算。只填写幸运，不改八项属性、技能、装备或背景。
        同一草案反复点击保持同一组骰点，重启也不会重掷。15–19 岁的第二次幸运在年龄补正时处理并取较高值。</p>
      {hint}<label class="checkbox-row"><input type="checkbox" name="luck_replace_confirmed" value="confirmed" {disabled} />确认用本机骰点填写初始幸运，不改属性、技能与购点基准</label>
      <button class="button-button secondary" type="submit" name="intent" value="roll_initial_luck" formnovalidate {disabled}>只掷初始幸运（不保存）</button>
      {record_html}<p class="helper">来源核对只证明原始记录，最终数值仍由 Keeper 复核。规则参考：核心规则书第三章（PDF p24–25 / 印刷页16–17）；空白人物卡 幸运 Luck。</p>
    </fieldset>'''
