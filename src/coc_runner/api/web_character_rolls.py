from __future__ import annotations

from collections.abc import Mapping
from html import escape

from coc_runner.application.investigator_creation import (
    format_manual_skill_allocation_lines,
    parse_manual_skill_allocation_lines,
)
from coc_runner.domain.character_creation import (
    InvestigatorSkillAllocation,
    resolve_expected_skill_base_value,
)
from coc_runner.domain.character_rolls import (
    STANDARD_CHARACTERISTIC_ROLLS,
    StandardInvestigatorRoll,
)


_ROLL_TABLE_STYLE = """<style>
.character-roll-table-wrap { overflow-x: auto; max-width: 100%; }
.character-roll-table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.character-roll-table th, .character-roll-table td {
  padding: .65rem .75rem; text-align: left; border-bottom: 1px solid #e0d7c8;
}
.character-roll-table thead { background: #f4eee4; }
.character-roll-table td:last-child { font-weight: 700; }
@media (max-width: 600px) {
  .character-roll-table th, .character-roll-table td { padding: .5rem .35rem; font-size: .85rem; }
}
</style>"""


def apply_standard_roll_to_form(
    values: dict[str, str], receipt: StandardInvestigatorRoll,
) -> None:
    allocations = parse_manual_skill_allocation_lines(values.get("skills_text") or "")
    attributes = receipt.attributes
    reset_allocations: list[InvestigatorSkillAllocation] = []
    for allocation in allocations:
        expected = resolve_expected_skill_base_value(allocation.skill_name, attributes=attributes)
        reset_allocations.append(InvestigatorSkillAllocation(
            skill_name=allocation.skill_name,
            base_value=(expected.expected_base_value if expected is not None else allocation.base_value),
            occupation_points=0,
            personal_interest_points=0,
        ))
    for name, value in receipt.results().items():
        values[name if name == "starting_luck" else f"attribute_{name}"] = str(value)
    values["standard_roll_receipt"] = receipt.model_dump_json()
    values["external_roll_reference"] = ""
    values["luck_roll_receipt"] = ""
    values["external_luck_reference"] = ""
    values["luck_replace_confirmed"] = ""
    values["point_buy_allocation"] = ""
    values["keeper_point_buy_review_confirmed"] = ""
    values["point_buy_current_values_reason"] = ""
    values["point_buy_minimum_exception_reason"] = ""
    values["skills_text"] = format_manual_skill_allocation_lines(reset_allocations)
    for key in tuple(values):
        if key.startswith("skill_row_"):
            del values[key]
    values["skill_grid_row_count"] = ""
    values["keeper_review_confirmed"] = ""
    values["keeper_skill_rule_override_confirmed"] = ""
    values["keeper_skill_rule_override_reason"] = ""
    values["roll_replace_confirmed"] = ""


def render_standard_roll_section(values: Mapping[str, str], *, is_edit: bool) -> str:
    local_receipt = values.get("standard_roll_receipt") or ""
    external_reference = values.get("external_roll_reference") or ""
    raw_receipt = local_receipt or external_reference
    hidden = ''.join(f'<input type="hidden" name="{key}" value="{escape(raw, quote=True)}" />'
                     for key, raw in (("standard_roll_receipt", local_receipt), ("external_roll_reference", external_reference)))
    receipt_html = ""
    if raw_receipt:
        try:
            receipt = StandardInvestigatorRoll.model_validate_json(raw_receipt)
        except ValueError:
            receipt_html = '<p class="helper">原始骰点记录无效；请重新开始或改为手工填写。</p>'
        else:
            offset = 0
            rows: list[str] = []
            results = receipt.results()
            for name, label, count, bonus in STANDARD_CHARACTERISTIC_ROLLS:
                dice = " + ".join(str(value) for value in receipt.dice[offset:offset + count])
                formula = f"({dice}{' + 6' if bonus else ''}) × 5"
                current = values.get(name if name == "starting_luck" else f"attribute_{name}") or ""
                rows.append(
                    f'<tr><th scope="row">{escape(label)}</th><td>{formula}</td>'
                    f'<td>{results[name]}</td><td>{escape(current)}</td></tr>'
                )
                offset += count
            receipt_html = (
                _ROLL_TABLE_STYLE
                + ('<h3>外来骰点参考（未由本机验证）</h3><p class="helper">以下是导入文件自带的记录，不是本机掷骰凭据。'
                   '当前数值与已记录的年龄补正进度原样保留，不会自动重算；须由 Keeper 对照来源人工复核。</p>'
                   if external_reference else '')
                + '<h3>原始骰点与当前数值</h3><p class="helper">原始骰点不含年龄补正；当前数值允许人工修改。保存时两者分开留档。</p>'
                '<div class="character-roll-table-wrap"><table class="character-roll-table"><thead><tr>'
                '<th scope="col">属性</th><th scope="col">原始骰点</th>'
                '<th scope="col">掷骰草案</th><th scope="col">当前填写</th></tr></thead><tbody>'
                + "".join(rows) + '</tbody></table></div>'
            )
    if is_edit:
        return hidden + (f'<fieldset><legend>创建时的掷骰记录</legend>{receipt_html}</fieldset>' if receipt_html else "")
    disabled = "disabled" if values.get("age_adjustment_applied") == "confirmed" else ""
    return hidden + f"""
        <fieldset id="standard-character-rolls">
          <legend>标准掷骰建卡</legend>
          <p class="helper">STR / CON / DEX / APP / POW 与幸运使用 3d6 × 5；SIZ / INT / EDU 使用 (2d6 + 6) × 5。先生成草案，再应用下方年龄补正，最后分配技能并交 Keeper 核对。</p>
          <p class="helper">同一张草案重复提交保持同一组骰点；想开始另一张卡，请重新选择上方起点。已应用年龄补正时须先撤销，不能直接覆盖。</p>
          <label class="checkbox-row"><input type="checkbox" name="roll_replace_confirmed" value="confirmed" {disabled} />确认替换当前属性与幸运，并清空职业 / 兴趣加点（保留身份、背景与装备）</label>
          <button class="button-button secondary" type="submit" name="intent" value="roll_standard_attributes" formnovalidate {disabled}>掷骰生成属性草案（不保存）</button>
          {receipt_html}
          <button class="button-button ghost" type="submit" name="intent" value="use_manual_attributes" formnovalidate>改为手工填写（保留当前数值）</button>
        </fieldset>
    """
