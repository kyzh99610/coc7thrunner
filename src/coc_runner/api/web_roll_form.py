"""The parts every "please roll this" form shares: who, against what, with which extra dice."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.api.web_app_layout import ENTER_BUTTON
from coc_runner.domain.character_creation import effective_investigator_skill_scores, effective_skill_key
from coc_runner.domain.check_suggestions import suggested_checks
from coc_runner.domain.models import CharacterAttributes

ATTRIBUTE_LABELS = {
    "strength": "力量", "constitution": "体质", "size": "体型",
    "dexterity": "敏捷", "appearance": "外貌", "intelligence": "智力",
    "power": "意志", "education": "教育", "luck": "幸运",
}
# What real tables ask for most, most often first.
_OFTEN_CALLED = ("skill:侦查", "skill:聆听", "attribute:luck", "attribute:power", "attribute:constitution", "attribute:intelligence",
                 "skill:急救", "skill:潜行")
QUICK_CHECKS = ("skill:侦查", "skill:聆听", "skill:图书馆使用", "skill:心理学", "attribute:intelligence", "attribute:power", "attribute:dexterity", "skill:潜行")
_ALSO_KNOWN = {"intelligence": "（灵感）", "education": "（知识）"}
_DICE = {
    "normal": (0, 0, "没有"), "bonus_1": (1, 0, "1 颗奖励骰"), "bonus_2": (2, 0, "2 颗奖励骰"),
    "penalty_1": (0, 1, "1 颗惩罚骰"), "penalty_2": (0, 2, "2 颗惩罚骰"),
}


def dice_select(name: str, label: str = "奖惩骰") -> str:
    options = "".join(f'<option value="{value}">{text}</option>' for value, (_, _, text) in _DICE.items())
    return f'<label>{label}<select name="{name}">{options}</select></label>'


def read_dice(value: str | None) -> tuple[int, int]:
    """(bonus, penalty) for one of the choices above."""
    choice = _DICE.get(value or "normal")
    if choice is None:
        raise ValueError("请重新选奖惩骰。")
    return choice[:2]


def extra_dice(prompt: Mapping[str, Any], prefix: str = "") -> str:
    """"（1 颗奖励骰）", or nothing for an ordinary roll."""
    for key, label in ((f"{prefix}bonus_dice", "奖励骰"), (f"{prefix}penalty_dice", "惩罚骰")):
        if count := int(prompt.get(key) or 0):
            return f"（{count} 颗{label}）"
    return ""


def roll_outcome_label(outcome: object) -> str:
    return {
        "critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
        "regular_success": "成功", "success": "成功", "failure": "失败", "fumble": "大失败",
    }.get(str(outcome or ""), str(outcome or "未知"))


def effective_roll(result: Mapping[str, Any]) -> tuple[int | str, str]:
    """The total and outcome that count, after any Luck spent on them."""
    roll = result.get("roll") if isinstance(result.get("roll"), dict) else {}
    return (result.get("effective_roll_total") or roll.get("total") or "—",
            str(result.get("effective_outcome") or roll.get("outcome") or ""))


def investigator_names(snapshot: Mapping[str, Any]) -> dict[str, str]:
    return {str(p["actor_id"]): str(p.get("display_name") or p["actor_id"]) for p in snapshot.get("participants") or []}


def investigator_scores(snapshot: Mapping[str, Any], actor_id: str) -> dict[str, int]:
    """Everything one investigator can roll, as "kind:name"."""
    character = next((p.get("character") or {} for p in snapshot.get("participants") or [] if p.get("actor_id") == actor_id), {})
    state = (snapshot.get("character_states") or {}).get(actor_id) or {}
    attributes = character.get("attributes")
    skills = effective_investigator_skill_scores(
        attributes=CharacterAttributes.model_validate(attributes) if attributes else None,
        listed_skills=character.get("skills") or {}, current_skills=state.get("skill_baseline") or {},
    )
    scores = {f"skill:{name}": value for name, value in skills.items()}
    scores |= {f"attribute:{name}": value for name, value in ((attributes or {}) | {"luck": state.get("current_luck")}).items()}
    return {key: value for key, value in scores.items() if isinstance(value, int) and value > 0}


def check_options(
    people: list[tuple[str, dict[str, int]]], *, first: str = "选一项", required: bool = True, names_only: bool = False,
    declaration: str = "",
) -> str:
    """What the declaration sounds like, then the usual calls, characteristics, and skills from best to worst."""
    if len(people) > 1:
        # One line per skill, however each card punctuates its name.
        shared: dict[str, str] = {}
        people = [(who, {shared.setdefault(effective_skill_key(key.split(":", 1)[1]), key): value
                         for key, value in scores.items()}) for who, scores in people]
    names = dict.fromkeys(key for _, scores in people for key in scores)
    best = {key: max(scores.get(key, 0) for _, scores in people) for key in names}
    groups = {"看着合适": suggested_checks(declaration, names)}
    groups["常用"] = [key for key in _OFTEN_CALLED if key in names and key not in groups["看着合适"]]
    rest = [key for key in names if key not in groups["看着合适"] + groups["常用"]]
    groups["属性"] = [key for key in rest if key.startswith("attribute:")]
    groups["技能"] = sorted((key for key in rest if key.startswith("skill:")), key=lambda key: (-best[key], key))

    def option(key: str) -> str:
        kind, name = key.split(":", 1)
        label = ATTRIBUTE_LABELS.get(name, name) + _ALSO_KNOWN.get(name, "") if kind == "attribute" else name
        values = (f" · {best[key]}" if len(people) == 1 else "（" + "，".join(
            f"{who} {scores.get(key, '没有')}" for who, scores in people) + "）")
        return f'<option value="{escape(name if names_only else key, quote=True)}">{escape(label + values)}</option>'

    return f'<option value=""{" selected disabled" if required else ""}>{first}</option>' + "".join(
        f'<optgroup label="{label}">{"".join(map(option, keys))}</optgroup>' for label, keys in groups.items() if keys)


def render_quick_checks(people: list[tuple[str, dict[str, int]]]) -> str:
    """The usual calls: one tap asks whoever is ticked."""
    buttons = "".join(
        f'<button type="submit" name="quick_check" value="{escape(key, quote=True)}" formnovalidate>'
        f'{escape(ATTRIBUTE_LABELS.get(name, name) if kind == "attribute" else name)}</button>'
        for key in QUICK_CHECKS if any(key in scores for _, scores in people) for kind, _, name in (key.partition(":"),))
    return f'{ENTER_BUTTON}<div class="quick"><span class="quick-lead">点一下就掷</span>{buttons}</div>' if buttons else ""


def render_roll_terms(options: str) -> str:
    return f'''<div class="field-grid"><label>技能或属性<select name="check_selection" required>{options}</select></label>
              <label>难度<select name="difficulty"><option value="regular">常规</option>
                <option value="hard">困难（减半）</option><option value="extreme">极难（五分之一）</option></select></label>
              {dice_select("dice_modifier")}</div>'''


def render_people_choice(
    snapshot: Mapping[str, Any], reasons: Mapping[str, str | None], prefix: str, legend: str, *, tick_all: bool = False,
) -> str:
    """One box per investigator. Those where the scene is playing are ticked; the rest say why they are not."""
    names = investigator_names(snapshot)
    here = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    places = snapshot.get("investigator_scenes") or {}
    apart = any(str((places.get(actor_id) or {}).get("scene_id") or here) != here for actor_id in reasons)
    boxes: list[str] = []
    for actor_id, reason in reasons.items():
        place = places.get(actor_id) or snapshot.get("current_scene") or {}
        note = reason or (str(place.get("title") or "") if apart else "")
        state = " disabled" if reason else " checked" if tick_all or str(place.get("scene_id") or here) == here else ""
        boxes.append(
            f'<label class="checkbox-row"><input type="checkbox" name="{escape(prefix + actor_id, quote=True)}" value="true"{state}>'
            f'{escape(names.get(actor_id, actor_id))}' + (f'<span class="helper">{escape(note)}</span>' if note else "") + "</label>")
    return f'<fieldset class="people-choice"><legend>{legend}</legend>{"".join(boxes)}</fieldset>'


def read_people_choice(form: Mapping[str, str], prefix: str, missing: str = "请选让谁掷骰。") -> tuple[str, ...]:
    chosen = tuple(key.removeprefix(prefix) for key, value in form.items() if key.startswith(prefix) and value == "true")
    if not chosen:
        raise ValueError(missing)
    return chosen
