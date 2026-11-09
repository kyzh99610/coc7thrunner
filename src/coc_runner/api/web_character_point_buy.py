from __future__ import annotations

from collections.abc import Mapping
from html import escape
from pydantic import ValidationError

from coc_runner.domain.character_point_buy import InvestigatorPointBuy, POINT_BUY_RULE_REFERENCE
from coc_runner.domain.character_rolls import (
    STANDARD_CHARACTERISTIC_ROLLS, InitialInvestigatorLuckRoll, StandardInvestigatorRoll,
    validate_initial_luck_sources,
)
from coc_runner.domain.models import CharacterAttributes
from coc_runner.api.web_character_rolls import _ROLL_TABLE_STYLE


def _integer(values: Mapping[str, str], key: str, label: str) -> int:
    try:
        return int(values.get(key) or "")
    except ValueError as exc:
        raise ValueError(f"{label}请填写整数；未建立购点草案。") from exc


def apply_point_buy_to_form(values: dict[str, str], *, verified_luck_receipt: InitialInvestigatorLuckRoll | None = None) -> None:
    if values.get("age_adjustment_applied") == "confirmed":
        raise ValueError("请先撤销年龄补正，再建立购点基准；不会把补正后的属性算作原始购点。")
    if (values.get("standard_roll_receipt") or values.get("external_roll_reference")) and values.get("point_buy_replace_confirmed") != "confirmed":
        raise ValueError("请先明确确认改用购点；原骰点参考不会与购点草案混用。")
    reason = values.get("point_buy_minimum_exception_reason", "").strip()
    if reason and values.get("keeper_point_buy_review_confirmed") != "confirmed":
        raise ValueError("使用最低属性特例前，请由 Keeper 明确复核购点预算与特例理由。")
    try:
        allocation = InvestigatorPointBuy(
            budget=_integer(values, "point_buy_budget", "本团属性购点预算"),
            attributes=CharacterAttributes.model_validate({
                name: _integer(values, f"attribute_{name}", label)
                for name, label, _, _ in STANDARD_CHARACTERISTIC_ROLLS if name != "starting_luck"
            }), minimum_exception_reason=reason or None,
        )
    except ValidationError as exc:
        reason_error = next((error.get("ctx", {}).get("error") for error in exc.errors()
                             if isinstance(error.get("ctx", {}).get("error"), ValueError)), None)
        raise ValueError(str(reason_error) if reason_error is not None else
            "购点字段无法核对：预算须为 120–720 的整数，八项基准属性须为 15–90 的整数。未建立草案。") from exc
    local_luck = (InitialInvestigatorLuckRoll.model_validate_json(values["luck_roll_receipt"])
                  if values.get("luck_roll_receipt") else None)
    external_luck = (InitialInvestigatorLuckRoll.model_validate_json(values["external_luck_reference"])
                     if values.get("external_luck_reference") else None)
    validate_initial_luck_sources(local_luck, external_luck,
        has_standard=bool(values.get("standard_roll_receipt") or values.get("external_roll_reference")))
    if values.get("standard_roll_receipt") and values.get("external_roll_reference"):
        raise ValueError("不能同时使用本机与外来标准骰点记录；未建立购点草案。")
    if values.get("standard_roll_receipt"):
        original = StandardInvestigatorRoll.model_validate_json(values["standard_roll_receipt"])
        if verified_luck_receipt is None or verified_luck_receipt.verification_tag is None or verified_luck_receipt.dice != original.dice[-3:]:
            raise ValueError("请通过本机创建入口核对旧骰点，再改用购点；幸运来源未丢弃。")
        values["luck_roll_receipt"] = verified_luck_receipt.model_dump_json()
    elif values.get("external_roll_reference"):
        original = StandardInvestigatorRoll.model_validate_json(values["external_roll_reference"])
        values["external_luck_reference"] = InitialInvestigatorLuckRoll(dice=original.dice[-3:]).model_dump_json()
    values["point_buy_allocation"] = allocation.model_dump_json()
    values["standard_roll_receipt"] = ""
    values["external_roll_reference"] = ""
    for key in ("keeper_review_confirmed", "keeper_point_buy_review_confirmed",
                "point_buy_current_values_reason", "point_buy_replace_confirmed", "luck_replace_confirmed"):
        values[key] = ""


def render_point_buy_section(values: Mapping[str, str], *, is_edit: bool) -> str:
    raw = values.get("point_buy_allocation") or ""
    hidden = f'<input type="hidden" name="point_buy_allocation" value="{escape(raw, quote=True)}" />'
    comparison = ""
    if raw:
        try:
            allocation = InvestigatorPointBuy.model_validate_json(raw)
        except ValueError:
            comparison = '<p class="helper">购点草案无法核对；没有把它标记为已通过。</p>'
        else:
            rows = "".join(f'<tr><th scope="row">{escape(label)}</th><td>{getattr(allocation.attributes, name)}</td>'
                f'<td>{escape(values.get(f"attribute_{name}") or "")}</td></tr>'
                for name, label, _, _ in STANDARD_CHARACTERISTIC_ROLLS if name != "starting_luck")
            comparison = (
                f'<h3>创建时的购点基准：{allocation.allocated} / {allocation.budget}</h3>'
                '<p class="helper">这是年龄补正前的草案，不是当前数值已自动通过规则验证的证明。当前值可以经 Keeper 明确修改；差异和理由单独留档。</p>'
                '<div class="character-roll-table-wrap"><table class="character-roll-table"><thead><tr>'
                '<th>属性</th><th>购点基准</th><th>当前填写</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
            )
    checked = "checked" if values.get("keeper_point_buy_review_confirmed") == "confirmed" else ""
    fields = (f'<input type="hidden" name="point_buy_budget" value="{escape(values.get("point_buy_budget") or "460", quote=True)}" />'
              f'<input type="hidden" name="point_buy_minimum_exception_reason" value="{escape(values.get("point_buy_minimum_exception_reason") or "", quote=True)}" />') if is_edit else f'''
      <label>本团属性购点预算<input type="number" name="point_buy_budget" min="120" max="720" value="{escape(values.get('point_buy_budget') or '460', quote=True)}" /></label>
      <p class="helper">默认 460 点；房规允许 Keeper 指定其他本团预算。上方八项属性分配至预算总额，每项 15–90，INT/SIZ 通常至少 40。不自动分配属性，不消耗技能点，幸运不计入此预算。可在下方单独掷初始幸运；旧标准骰点中的幸运会保留来源。</p>
      <label>INT/SIZ 最低值特例理由（仅 Keeper）<textarea name="point_buy_minimum_exception_reason" maxlength="600" rows="3">{escape(values.get('point_buy_minimum_exception_reason') or '')}</textarea></label>
      <label class="checkbox-row"><input type="checkbox" name="point_buy_replace_confirmed" value="confirmed" />确认改用购点时移除旧属性骰点参考，单独保留幸运来源与当前数值，不改技能分配</label>
      <button class="button-button secondary" name="intent" value="prepare_point_buy" type="submit" formnovalidate>建立购点属性草案（不保存）</button>'''
    return hidden + _ROLL_TABLE_STYLE + f'''<fieldset id="character-point-buy"><legend>按本团预算购点</legend>
      <p class="helper">{escape(POINT_BUY_RULE_REFERENCE)}</p>{fields}{comparison}
      <label class="checkbox-row"><input type="checkbox" name="keeper_point_buy_review_confirmed" value="confirmed" {checked} />Keeper 已与玩家核对本团购点预算、最低属性特例及当前最终数值</label>
      <label>当前值与购点基准的差异说明（年龄补正或人工修改，仅 Keeper）<textarea name="point_buy_current_values_reason" maxlength="600" rows="3">{escape(values.get('point_buy_current_values_reason') or '')}</textarea></label>
      <p class="helper">建立草案后仍须应用年龄补正，并核对技能预算；最终值不同于基准时，需至少 8 个字说明差异。保存草稿或导入备份不会延续复核勾选；不调用 AI。</p>
    </fieldset>'''
