"""The page where a person makes or changes an investigator."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
import json
from urllib.parse import quote
from uuid import uuid4

from fastapi.responses import HTMLResponse

from coc_runner.api.campaign_setup import setup_investigator_profiles
from coc_runner.api.character_form import (
    ATTRIBUTE_LABELS, CardSoFar, card_so_far, default_form_values, follows_attributes, skill_grid_rows,
)
from coc_runner.api.web_app_layout import PageTab, render_tabs, render_web_app_shell
from coc_runner.api.web_character_rolls import render_luck_record, render_point_buy_record, render_roll_record
from coc_runner.domain.character_background import BACKGROUND_LABELS
from coc_runner.domain.character_age_adjustment import investigator_age_adjustment_band
from coc_runner.domain.character_creation import (
    OCCUPATION_BONUS_ATTRIBUTE_LABELS, OCCUPATION_POINT_FORMULA_LABELS, suggested_investigator_skill_names,
)
from coc_runner.domain.common_weapons import COMMON_WEAPONS
from coc_runner.domain.investigator_finances import INVESTIGATOR_FINANCIAL_ERA_LABELS
from coc_runner.domain.investigator_occupation_templates import ORIGINAL_OCCUPATION_TEMPLATES


NEW_CHARACTER = "/app/investigators/new"
DRAFTS = "/app/investigators/workcopies"
# Kept in the form so that a posted page is complete by itself. None of these is typed by a person.
_CARRIED = (
    "creation_request_id", "preset_id", "standard_roll_receipt", "external_roll_reference", "luck_roll_receipt",
    "external_luck_reference", "point_buy_allocation", "age_adjustment_applied", "age_adjustment_applied_age",
    "age_adjustment_before",
)
_GUN_CELLS = (
    ("名字", "text", "例如：左轮手枪"), ("技能", "gun-skills", "射击（手枪）"), ("成功率", "number", "空着就用技能值"),
    ("伤害", "text", "1d8"), ("射程（码）", "text", "15"), ("贯穿", "yesno", ""), ("每轮几发", "text", "1(3)"),
    ("装弹量", "number", "6"), ("故障值", "number", "100"), ("备用弹药", "number", "12"),
)
_MELEE_CELLS = (
    ("名字", "text", "例如：小刀"), ("技能", "melee-skills", "斗殴"), ("成功率", "number", "空着就用技能值"),
    ("伤害", "text", "1d4+DB"), ("贯穿", "yesno", ""),
)


def _q(value: object) -> str:
    return escape(str(value if value is not None else ""), quote=True)


class _Fields:
    def __init__(self, values: Mapping[str, str]) -> None:
        self.values = values

    def get(self, name: str) -> str:
        return str(self.values.get(name) or "")

    def line(self, name: str, label: str, most: int, *, hint: str = "", more: str = "") -> str:
        return (f'<label>{escape(label)}<input type="text" name="{name}" maxlength="{most}" value="{_q(self.get(name))}" '
                f'placeholder="{_q(hint)}" {more}/></label>')

    def number(self, name: str, label: str, low: int, high: int, *, more: str = "") -> str:
        return (f'<label>{escape(label)}<input type="number" name="{name}" min="{low}" max="{high}" '
                f'value="{_q(self.get(name))}" inputmode="numeric" {more}/></label>')

    def text(self, name: str, label: str, most: int, *, rows: int = 3, hint: str = "", more: str = "") -> str:
        return (f'<label>{escape(label)}<textarea name="{name}" rows="{rows}" maxlength="{most}" placeholder="{_q(hint)}" {more}>'
                f"{escape(self.get(name))}</textarea></label>")

    def choose(self, name: str, label: str, options: Sequence[tuple[str, str]]) -> str:
        items = "".join(
            f'<option value="{_q(value)}"{" selected" if value == self.get(name) else ""}>{escape(text)}</option>'
            for value, text in options)
        return f'<label>{escape(label)}<select name="{name}">{items}</select></label>'


def _button(intent: str, label: str, *, tone: str = "secondary", confirm: str = "", disabled: bool = False) -> str:
    ask = f' data-confirm="{_q(confirm)}"' if confirm else ""
    return (f'<button class="button-button {tone}" type="submit" name="intent" value="{_q(intent)}" formnovalidate{ask}'
            f'{" disabled" if disabled else ""}>{escape(label)}</button>')


def _fold(title: str, body: str, *, opened: bool = False) -> str:
    return f'<details{" open" if opened else ""}><summary>{escape(title)}</summary><div class="form-stack">{body}</div></details>'


# ---------------------------------------------------------------- the five tabs
def _who(field: _Fields, *, editing: bool) -> str:
    starts = "" if editing else (
        '<section class="surface"><h2>从哪种人开始</h2>'
        '<p class="helper">选一个，属性、技能和装备会先填好，都可以再改。</p><div class="choice-grid">'
        + "".join(
            f'<button class="choice-card" type="submit" name="intent" value="use_preset:{_q(profile["profile_id"])}" formnovalidate '
            f'data-confirm="再点一次，换掉技能和装备" aria-pressed="{str(profile["profile_id"] == field.get("preset_id")).lower()}">'
            f'<strong>{escape(str(profile["label"]))}</strong><span>{escape(str(profile["summary"]))}</span></button>'
            for profile in setup_investigator_profiles())
        + "</div></section>")
    return starts + (
        '<section class="surface form-stack"><h2>这个人是谁</h2><div class="field-grid">'
        + field.line("investigator_name", "名字", 80, more='id="character-name" required ')
        + field.line("occupation", "职业", 80, more='id="character-occupation" required ')
        + field.number("age", "年龄", 15, 99, more='id="character-age" required ')
        + field.choose("era", "年代（影响财产和技能）", [(era.value, label) for era, label in INVESTIGATOR_FINANCIAL_ERA_LABELS.items()])
        + "</div>"
        + _fold("更多（可以不填）", '<div class="field-grid">' + field.line("player_name", "谁来扮演", 80)
                + field.line("sex", "性别或称呼", 40) + field.line("residence", "住在哪里", 120)
                + field.line("hometown", "老家", 120) + "</div>",
                opened=any(field.get(name) for name in ("player_name", "sex", "residence", "hometown")))
        + "</section>"
    )


def _age_text(age: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    """What this age does, and the losses a person has to spread themselves."""
    try:
        band = investigator_age_adjustment_band(int(age))
    except ValueError as exc:
        return (str(exc) if age.strip().isdigit() else "先在“身份”里填年龄。"), ()
    if band.teenage_strength_size_loss:
        return (f"教育减 {band.teenage_education_loss}，幸运再掷一次取高的。力量和体型一共减 {band.teenage_strength_size_loss}，你来分：",
                (("age_strength_loss", "力量减"), ("age_size_loss", "体型减")))
    if not band.physical_loss:
        return f"教育有 {band.education_checks} 次成长机会，别的不变。", ()
    return (f"教育有 {band.education_checks} 次成长机会，外貌减 {band.appearance_loss}。"
            f"力量、体质和敏捷一共减 {band.physical_loss}，你来分：",
            (("age_strength_loss", "力量减"), ("age_constitution_loss", "体质减"), ("age_dexterity_loss", "敏捷减")))


def _numbers(field: _Fields, *, editing: bool) -> str:
    adjusted = field.get("age_adjustment_applied") == "confirmed"
    rolled = bool(field.get("standard_roll_receipt") or field.get("external_roll_reference"))
    bought = bool(field.get("point_buy_allocation"))
    records = render_roll_record(field.values) + render_luck_record(field.values) + render_point_buy_record(field.values)
    boxes = "".join(field.number(f"attribute_{name}", label, 1, 99, more="required ") for name, label in ATTRIBUTE_LABELS)
    grid = (f'<div class="field-grid attribute-grid" id="character-attributes">{boxes}'
            + field.number("starting_luck", "幸运", 0, 99, more="required ") + "</div>")
    differs = field.text(
        "point_buy_current_values_reason", "和买点时不一样的话，写明原因（只有主持人看得到）", 600, rows=2) if bought or field.get("point_buy_current_values_reason") else ""
    if editing:
        return (f'<section class="surface form-stack"><h2>属性</h2>{grid}{differs}</section>'
                + (f'<section class="surface">{_fold("最初的数值", records)}</section>' if records else ""))
    ways = "" if adjusted else (
        '<p class="helper">可以直接改数字，也可以掷骰，或者用点数买。</p><div class="toolbar">'
        + _button("roll_standard_attributes", "回到掷出来的" if field.get("standard_roll_receipt") else "掷骰决定", confirm="再点一次，换掉属性和加点")
        + _button("roll_initial_luck", "只掷幸运", tone="ghost", confirm="再点一次，换掉幸运", disabled=rolled)
        + (_button("use_manual_attributes", "改成自己填", tone="ghost") if rolled or bought or field.get("luck_roll_receipt") else "")
        + "</div>")
    buying = "" if adjusted else _fold(
        "用点数买属性",
        '<p class="helper">在上面把 8 项属性填好，加起来正好等于总点数。每项 15 到 90，智力和体型通常不低于 40。</p>'
        + field.number("point_buy_budget", "一共多少点", 120, 720)
        + field.text("point_buy_minimum_exception_reason", "智力或体型低于 40 的理由（只有主持人看得到）", 600, rows=2)
        + '<input type="hidden" name="point_buy_replace_confirmed" value="confirmed" />'
        + _button("prepare_point_buy", "就按上面的属性买"), opened=bought)
    told, losses = _age_text(field.get("age"))
    aging = (
        '<p>年龄已经算进去了。</p>' + _button("undo_age_adjustment", "撤销年龄调整", tone="ghost")
        if adjusted else
        f"<p>{escape(told)}</p>"
        + (f'<div class="field-grid">{"".join(field.number(name, label, 0, 99) for name, label in losses)}</div>' if losses else "")
        + (_button("apply_age_adjustment", "按年龄调整") if told and "先在" not in told else ""))
    unused = "".join(
        f'<input type="hidden" name="{name}" value="0" />'
        for name in ("age_strength_loss", "age_constitution_loss", "age_dexterity_loss", "age_size_loss")
        if adjusted or name not in {key for key, _ in losses})
    return (
        f'<section class="surface form-stack"><h2>属性和幸运</h2>{ways}{grid}'
        '<input type="hidden" name="roll_replace_confirmed" value="confirmed" />'
        '<input type="hidden" name="luck_replace_confirmed" value="confirmed" />'
        f"{buying}{differs}"
        + (_fold("掷骰和买点的记录", records) if records else "") + "</section>"
        '<section class="surface form-stack" id="character-age-adjustment"><h2>年龄的影响</h2>'
        f'<div data-live="age" class="form-stack">{aging}{unused}</div></section>'
    )


def _skill_total(row: Mapping[str, str], own: Sequence[str]) -> str:
    try:
        total = sum(int(row[name] or 0) for name in ("base", "occupation", "interest")) if row["name"].strip() else None
    except ValueError:
        total = None
    if total is None:
        return ""
    return f"{total}" + (' <span class="tag">本职</span>' if row["name"].strip() in own else "")


def _filled(skill_name: str) -> str:
    """The page may fill in an empty base by itself, and keeps a base that follows an attribute up to date."""
    return ' data-fill="always"' if follows_attributes(skill_name) else " data-fill"


def _skills(field: _Fields, card: CardSoFar) -> str:
    rows = skill_grid_rows(field.values)
    own = card.occupation.allowed_skills if card.occupation else ()
    lines = "".join(
        '<div class="skill-line">'
        f'<label><span>技能</span><input type="text" name="skill_row_{index}_name" list="skill-names" maxlength="120" '
        f'autocomplete="off" value="{_q(row["name"])}" /></label>'
        + "".join(
            f'<label><span>{label}</span><input type="number" name="skill_row_{index}_{key}" min="0" max="100" inputmode="numeric" '
            f'value="{_q(row[key])}"{_filled(row["name"]) if key == "base" else ""} /></label>'
            for key, label in (("base", "初始"), ("occupation", "职业点"), ("interest", "兴趣点")))
        + f'<output data-live="skill-{index}">{_skill_total(row, own)}</output></div>'
        for index, row in enumerate(rows))
    names = "".join(f'<option value="{_q(name)}"></option>'
                    for name in suggested_investigator_skill_names(modern_era=field.get("era") == "modern"))
    allowed = ("<p>本职技能：" + escape("、".join(own)) + "</p>") if own else "<p>自己定的职业，本职技能由主持人说了算。</p>"
    occupations = [("", "自己定"), *((key, template.occupation) for key, template in ORIGINAL_OCCUPATION_TEMPLATES.items())]
    custom = not field.get("occupation_template_id")
    return (
        '<section class="surface form-stack" id="character-skills"><h2>技能</h2>'
        f'<div data-live="points">{_points(card)}{allowed}</div>'
        f'<datalist id="skill-names">{names}</datalist>'
        '<input type="hidden" name="skill_entry_mode" value="grid" />'
        f'<input type="hidden" name="skill_grid_row_count" value="{len(rows)}" />'
        '<div class="skill-lines"><div class="skill-line skill-head" aria-hidden="true">'
        "<span>技能</span><span>初始</span><span>职业点</span><span>兴趣点</span><span>成功率</span></div>"
        f"{lines}</div>"
        f'<div class="toolbar">{_button("add_skill_rows", "＋ 再加 3 项")}</div>'
        '<p class="helper">初始值空着会自动补上。</p>'
        + _fold(
            "怎么算点",
            field.choose("occupation_template_id", "按哪个职业算", occupations)
            + '<div class="field-grid">'
            + field.choose("occupation_point_formula", "职业点怎么算", [(key.value, label) for key, label in OCCUPATION_POINT_FORMULA_LABELS.items()])
            + field.choose("occupation_bonus_attribute", "再加哪项属性",
                           [("", "不用"), *((key.value, label) for key, label in OCCUPATION_BONUS_ATTRIBUTE_LABELS.items())])
            + field.number("occupation_credit_rating_minimum", "信用评级最低", 0, 99)
            + field.number("occupation_credit_rating_maximum", "信用评级最高", 0, 99) + "</div>"
            '<p class="helper">先用职业点把信用评级加到最低要求。</p>', opened=custom)
        + _fold(
            "主持人破例",
            field.text("keeper_skill_rule_override_reason", "为什么可以不守上面的规矩（只有主持人看得到）", 600)
            + '<p class="helper">写了理由，点数超出、信用评级不合或者没见过的技能也能保存。</p>',
            opened=bool(field.get("keeper_skill_rule_override_reason")))
        + "</section>"
    )


def render_weapon_fields(guns: str, blades: str) -> str:
    """The two weapon lists of a card. The page's script turns every line into labelled boxes."""
    skills = suggested_investigator_skill_names(modern_era=True)

    def named(prefix: str) -> str:
        return "".join(f'<option value="{_q(name)}"></option>' for name in skills if name.startswith(prefix))

    def rows(name: str, label: str, text: str, most: int, cells: tuple[tuple[str, str, str], ...], add: str, *, gun: bool) -> str:
        order = " | ".join(cell[0] for cell in cells)
        common = [weapon.line() for weapon in COMMON_WEAPONS if weapon.is_gun is gun]
        return (f'<label>{label}<textarea name="{name}" rows="3" maxlength="{most}" placeholder="{_q(f"一行一件：{order}")}" '
                f'data-cells="{_q(json.dumps(cells, ensure_ascii=False))}" data-common="{_q(json.dumps(common, ensure_ascii=False))}" '
                f'data-add="{_q(add)}">{escape(text)}</textarea></label>')

    return (
        f'<datalist id="gun-skills">{named("射击")}</datalist><datalist id="melee-skills">{named("格斗")}</datalist>'
        + rows("weapons_text", "枪", guns, 4000, _GUN_CELLS, "＋ 自己写一把枪", gun=True)
        + rows("melee_weapons_text", "近战武器", blades, 3000, _MELEE_CELLS, "＋ 自己写一件近战武器", gun=False)
        + '<p class="helper">空手打人不用写，谁都会。伤害里的 DB 是伤害加值。</p>'
    )


def _gear(field: _Fields) -> str:
    return (
        '<section class="surface form-stack" id="character-gear"><h2>带着什么</h2>'
        + field.text("inventory_text", "物品，一行一件", 2400, rows=5) + "</section>"
        '<section class="surface form-stack"><h2>武器</h2>'
        + render_weapon_fields(field.get("weapons_text"), field.get("melee_weapons_text")) + "</section>"
    )


def _story(field: _Fields) -> str:
    return (
        '<section class="surface form-stack" id="character-background"><h2>给大家看的</h2>'
        '<p class="helper">一两句就够。同桌的人都看得到，秘密写在下面。</p><div class="field-grid wide">'
        + "".join(field.text(name, BACKGROUND_LABELS[name] + more, 600, hint=hint) for name, more, hint in (
            ("personal_description", "（可以不填）", "例如：总穿一件洗白的工装外套"),
            ("social_background", "", "例如：码头搬运工的女儿，靠奖学金读完大学"),
            ("core_motivation", "", "为什么要查下去。例如：想知道哥哥当年为什么没有回来"),
            ("ideology_and_beliefs", "", "例如：凡事总有一份记录"),
            ("significant_people", "", "例如：教自己拍照的老周"),
            ("meaningful_locations", "", "例如：老家废弃的灯塔"),
            ("treasured_possessions", "", "例如：停在九点一刻的怀表"),
            ("traits", "", "例如：越害怕话越多"),
        ))
        + '</div></section><section class="surface form-stack"><h2>不给大家看的</h2>'
        + field.text("fears_and_weaknesses", BACKGROUND_LABELS["fears_and_weaknesses"] + "（本人和主持人看得到）", 600, hint="例如：不敢一个人待在黑屋子里")
        + field.text("player_private_notes", "自己的笔记（本人和主持人看得到，可以不填）", 1200)
        + field.text("keeper_secret", "只告诉主持人的秘密（可以不填）", 1200)
        + _fold("背景先不写完", field.text(
            "keeper_background_override_reason", "为什么可以先不写完（只有主持人看得到）", 600, rows=2),
                opened=bool(field.get("keeper_background_override_reason")))
        + "</section>"
    )


# ---------------------------------------------------------------- what the card says so far
def _points(card: CardSoFar) -> str:
    if card.budget is None:
        return '<p class="helper">属性和技能都是有效数字以后，这里会显示还剩多少点。</p>'
    bars = ""
    for label, spent, total in (
        ("职业点", card.budget.occupation_spent, card.budget.occupation_budget),
        ("兴趣点", card.budget.personal_interest_spent, card.budget.personal_interest_budget),
    ):
        left = f"还剩 {total - spent}" if spent <= total else f"多用了 {spent - total}"
        bars += (f'<div class="point-bar{" over" if spent > total else ""}"><span>{label}</span>'
                 f'<progress max="{max(total, 1)}" value="{min(spent, total)}"></progress><span>{spent} / {total}，{left}</span></div>')
    return bars


def _summary(values: Mapping[str, str], card: CardSoFar) -> str:
    facts = "".join(f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>" for label, value in card.derived.items())
    money = (f'<p>生活水平{escape(card.finances.living_standard_label)}，手头现金 {escape(card.finances.cash_label)}，'
             f'其他资产 {escape(card.finances.other_assets_label)}。</p>') if card.finances else ""
    todo = _todo(card)
    state = f"<h3>还差 {len(card.problems)} 处</h3>{todo}" if todo else '<p class="ready">都填好了，可以保存。</p>'
    excused = (f'<details><summary>主持人破例 {len(card.excused)} 处</summary><ul>'
               + "".join(f"<li>{escape(text)}</li>" for text in card.excused) + "</ul></details>") if card.excused else ""
    return (f'<h2>{escape(str(values.get("investigator_name") or "").strip() or "还没起名")}</h2>'
            f'<dl class="card-facts">{facts}</dl>{_points(card)}{money}{state}{excused}')


def _todo(card: CardSoFar) -> str:
    items = "".join(
        f"<li>{escape(item.text)}"
        + (f' <button class="link-button" type="submit" name="intent" value="{_q(item.fix)}" formnovalidate>改过来</button>' if item.fix
           else f' <a href="#{item.anchor}">去填</a>' if item.anchor else "") + "</li>"
        for item in card.problems)
    return f'<ul class="todo">{items}</ul>' if items else ""


def render_character_editor(
    values: Mapping[str, str] | None = None, *, problem: str = "", refused: bool = False, notice: str = "", source_id: str | None = None,
    expected_fingerprint: str = "", sidebar_html: str, status_code: int = 200,
) -> HTMLResponse:
    """``source_id`` is set when a saved card is being changed; otherwise this is a new one that saves itself as a draft.

    ``refused``: the card was sent off unfinished, so the alert repeats the whole list instead of one ``problem``.
    """
    editing = source_id is not None
    filled = dict(values or default_form_values())
    field = _Fields(filled)
    card = card_so_far({**filled, "editing": "true" if editing else ""})
    action = f"/app/knowledge/{quote(source_id, safe='')}/edit-investigator" if source_id is not None else NEW_CHARACTER
    drafted = field.get("character_workcopy_revision") not in {"", "0"}
    hidden = {name: field.get(name) for name in _CARRIED} | {"keeper_review_confirmed": "confirmed"}
    if field.get("point_buy_allocation"):
        hidden["keeper_point_buy_review_confirmed"] = "confirmed"
    if editing:
        hidden["expected_fingerprint"] = expected_fingerprint
        hidden |= {name: field.get(name) for name in ("point_buy_budget", "point_buy_minimum_exception_reason")}
        saving = ""
    else:
        hidden["character_workcopy_id"] = field.get("character_workcopy_id") or uuid4().hex
        hidden["character_workcopy_revision"] = field.get("character_workcopy_revision") or "0"
        saving = (f' data-autosave="{DRAFTS}/save" data-autosave-id="character_workcopy_id" '
                  f'data-autosave-revision="character_workcopy_revision" data-autosave-home="{DRAFTS}/"')
    told = _todo(card) if refused and card.problems else f"<p>{escape(problem)}</p>" if problem else ""
    title = "改人物卡" if editing else "做一张人物卡"
    lead = "已经开始的团不受影响，以后开团用新的。" if editing else "没填完也会自动存成草稿，下次接着填。"
    back = (f'<a class="button-link ghost" href="/app/knowledge/{quote(source_id, safe="")}">不改了</a>' if source_id is not None else
            f'<a class="button-link ghost" href="{DRAFTS}">我的草稿</a>')
    tabs = [
        PageTab("character-who", "身份", _who(field, editing=editing)),
        PageTab("character-numbers", "属性", _numbers(field, editing=editing)),
        PageTab("character-skill-table", "技能", _skills(field, card)),
        PageTab("character-things", "装备", _gear(field)),
        PageTab("character-story", "背景", _story(field)),
    ]
    status = ("" if editing else
              f'<span class="helper" id="autosave-status" role="status">{"草稿已保存" if drafted else "开始填就会自动保存"}</span>')
    body = (
        f'<header class="page-head"><h1>{title}</h1><p>{lead}</p></header>'
        + (f'<section class="notice-panel success" data-flash><p>{escape(notice)}</p></section>' if notice else "")
        + (f'<section class="detail-error" role="alert"><h2>没有保存</h2>{told}</section>' if told else "")
        + f'<form method="post" action="{_q(action)}" class="character-form" novalidate data-no-draft data-recount="{_q(action)}"{saving}>'
        + "".join(f'<input type="hidden" name="{name}" value="{_q(value)}" />' for name, value in hidden.items())
        # Pressing Enter without scripts uses the first button of the form: let that one be harmless.
        + '<button type="submit" name="intent" value="recount" hidden></button>'
        + '<div class="character-layout"><div>'
        + render_tabs(tabs, group_id="character-tabs", label="人物卡分区", default="character-who", keep=editing or drafted)
        + '</div><aside class="surface card-now" aria-label="这张卡现在的样子">'
        + f'<div data-live="card">{_summary(filled, card)}</div>'
        + '<div class="toolbar"><button class="button-button" type="submit" name="intent" value="save">保存人物卡</button>'
        + '<noscript><button class="button-button secondary" type="submit" name="intent" value="recount">重新算一遍</button></noscript>'
        + back + f"</div>{status}</aside></div></form>"
    )
    response = render_web_app_shell(title=title, sidebar_html=sidebar_html, body_html=body, status_code=status_code)
    response.headers["Cache-Control"] = "no-store"
    return response
