"""Rolled and bought attributes: how they enter the character form, and the record kept of them."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape

from pydantic import ValidationError

from coc_runner.application.investigator_creation import (
    format_manual_skill_allocation_lines, parse_manual_skill_allocation_lines,
)
from coc_runner.domain.character_creation import InvestigatorSkillAllocation, resolve_expected_skill_base_value
from coc_runner.domain.character_point_buy import InvestigatorPointBuy
from coc_runner.domain.character_rolls import (
    STANDARD_CHARACTERISTIC_ROLLS, InitialInvestigatorLuckRoll, StandardInvestigatorRoll, validate_initial_luck_sources,
)
from coc_runner.domain.models import CharacterAttributes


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


def validate_initial_luck_form(values: Mapping[str, str]) -> None:
    if values.get("age_adjustment_applied") == "confirmed":
        raise ValueError("先撤销年龄调整，再掷幸运。")
    if values.get("standard_roll_receipt") or values.get("external_roll_reference"):
        raise ValueError("掷出来的属性已经带了幸运，不用再掷。")
    if values.get("luck_replace_confirmed") != "confirmed":
        raise ValueError("请再确认一次，只会换掉幸运。")


def apply_initial_luck_to_form(values: dict[str, str], receipt: InitialInvestigatorLuckRoll) -> None:
    validate_initial_luck_form(values)
    if receipt.verification_tag is None:
        raise ValueError("请重新掷一次幸运。")
    values["starting_luck"] = str(receipt.starting_luck)
    values["luck_roll_receipt"] = receipt.model_dump_json()
    values["external_luck_reference"] = ""
    for key in ("luck_replace_confirmed", "keeper_review_confirmed", "keeper_point_buy_review_confirmed"):
        values[key] = ""


def _integer(values: Mapping[str, str], key: str, label: str) -> int:
    try:
        return int(values.get(key) or "")
    except ValueError as exc:
        raise ValueError(f"{label}请填整数。") from exc


def apply_point_buy_to_form(values: dict[str, str], *, verified_luck_receipt: InitialInvestigatorLuckRoll | None = None) -> None:
    if values.get("age_adjustment_applied") == "confirmed":
        raise ValueError("先撤销年龄调整，再买点。")
    if (values.get("standard_roll_receipt") or values.get("external_roll_reference")) and values.get("point_buy_replace_confirmed") != "confirmed":
        raise ValueError("买点会换掉之前掷的属性，请再确认一次。")
    reason = values.get("point_buy_minimum_exception_reason", "").strip()
    if reason and values.get("keeper_point_buy_review_confirmed") != "confirmed":
        raise ValueError("智力或体型低于 40，要主持人同意并写下理由。")
    try:
        allocation = InvestigatorPointBuy(
            budget=_integer(values, "point_buy_budget", "总点数"),
            attributes=CharacterAttributes.model_validate({
                name: _integer(values, f"attribute_{name}", label)
                for name, label, _, _ in STANDARD_CHARACTERISTIC_ROLLS if name != "starting_luck"
            }), minimum_exception_reason=reason or None,
        )
    except ValidationError as exc:
        reason_error = next((error.get("ctx", {}).get("error") for error in exc.errors()
                             if isinstance(error.get("ctx", {}).get("error"), ValueError)), None)
        raise ValueError(str(reason_error) if reason_error is not None else
            "总点数要在 120 到 720 之间，每项属性要在 15 到 90 之间。") from exc
    local_luck = (InitialInvestigatorLuckRoll.model_validate_json(values["luck_roll_receipt"])
                  if values.get("luck_roll_receipt") else None)
    external_luck = (InitialInvestigatorLuckRoll.model_validate_json(values["external_luck_reference"])
                     if values.get("external_luck_reference") else None)
    validate_initial_luck_sources(local_luck, external_luck,
        has_standard=bool(values.get("standard_roll_receipt") or values.get("external_roll_reference")))
    if values.get("standard_roll_receipt") and values.get("external_roll_reference"):
        raise ValueError("只能用一份掷骰记录，请重新选。")
    if values.get("standard_roll_receipt"):
        original = StandardInvestigatorRoll.model_validate_json(values["standard_roll_receipt"])
        if verified_luck_receipt is None or verified_luck_receipt.verification_tag is None or verified_luck_receipt.dice != original.dice[-3:]:
            raise ValueError("旧的骰点读不出来，请先点“改成自己填”。")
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


def _current(values: Mapping[str, str], name: str) -> str:
    return escape(values.get(name if name == "starting_luck" else f"attribute_{name}") or "")


def _record(title: str, heads: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    head = "".join(f'<th scope="col">{escape(text)}</th>' for text in heads)
    body = "".join(f'<tr><th scope="row">{row[0]}</th>' + "".join(f"<td>{cell}</td>" for cell in row[1:]) + "</tr>" for row in rows)
    return (f'<h3>{escape(title)}</h3><div class="character-roll-table-wrap"><table class="character-roll-table">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


def render_roll_record(values: Mapping[str, str]) -> str:
    elsewhere = values.get("external_roll_reference") or ""
    raw = values.get("standard_roll_receipt") or elsewhere
    if not raw:
        return ""
    try:
        receipt = StandardInvestigatorRoll.model_validate_json(raw)
    except ValueError:
        return "<p>掷骰记录读不出来，请重新掷，或改成自己填。</p>"
    offset, rows, results = 0, [], receipt.results()
    for name, label, count, bonus in STANDARD_CHARACTERISTIC_ROLLS:
        dice = " + ".join(str(value) for value in receipt.dice[offset:offset + count])
        rows.append((escape(label), f"({dice}{' + 6' if bonus else ''}) × 5", str(results[name]), _current(values, name)))
        offset += count
    return _record("别处掷的属性（只供参考）" if elsewhere else "掷出来的属性", ("属性", "骰子", "掷出", "现在"), rows)


def render_luck_record(values: Mapping[str, str]) -> str:
    elsewhere = values.get("external_luck_reference") or ""
    raw = values.get("luck_roll_receipt") or elsewhere
    if not raw:
        return ""
    try:
        record = InitialInvestigatorLuckRoll.model_validate_json(raw)
    except ValueError:
        return "<p>幸运的掷骰记录读不出来，请重新掷，或改成自己填。</p>"
    title = "别处掷的幸运（只供参考）" if elsewhere else "掷出来的幸运"
    return (f"<h3>{title}</h3><p>({' + '.join(map(str, record.dice))}) × 5 = {record.starting_luck}，"
            f"现在是 {_current(values, 'starting_luck')}。</p>")


def render_point_buy_record(values: Mapping[str, str]) -> str:
    raw = values.get("point_buy_allocation") or ""
    if not raw:
        return ""
    try:
        bought = InvestigatorPointBuy.model_validate_json(raw)
    except ValueError:
        return "<p>买点的记录读不出来，请重新买。</p>"
    return _record(f"买点时的属性（{bought.allocated} / {bought.budget}）", ("属性", "买到", "现在"), [
        (escape(label), str(getattr(bought.attributes, name)), _current(values, name))
        for name, label, _, _ in STANDARD_CHARACTERISTIC_ROLLS if name != "starting_luck"])
