"""One seat at the table: a ready-made person or a saved card. New campaigns and follow-ups use the same one."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from html import escape
from typing import Any


def options(choices: Mapping[str, str], selected: str) -> str:
    return "".join(
        f'<option value="{escape(value, quote=True)}"{" selected" if value == selected else ""}>{escape(label)}</option>'
        for value, label in choices.items()
    )


def _weapon(name: str, role_field: str, profile: Mapping[str, Any], chosen: str) -> str:
    """Only offered to the role that knows how to use it."""
    key = str(profile["profile_id"])
    kit = "、".join(
        f'{weapon["name"]}（装 {weapon["magazine_capacity"]} 发，备用 {weapon["starting_reserve_ammo"]} 发）' for weapon in profile["weapons"])
    return (
        f'<label class="checkbox-line" data-when="{role_field}={escape(key, quote=True)}"><input type="checkbox" name="{name}" '
        f'value="{escape(key, quote=True)}"{" checked" if chosen == key else ""} /><span>带上 {escape(kit)}</span></label>')


def render_seat(
    prefix: str, index: int, value: Callable[[str], str], *, title: str, optional: bool,
    profiles: Sequence[Mapping[str, Any]], cards: Sequence[Mapping[str, Any]],
) -> str:
    """``value(field)`` gives what was filled in before. Fields are named ``{prefix}_{index}_{field}``."""
    def name(field: str) -> str:
        return f"{prefix}_{index}_{field}"

    role = value("profile") or str(profiles[(index - 1) % len(profiles)]["profile_id"])
    source, inventory, luck, weapon = value("source_id"), value("inventory"), value("luck") or "50", value("weapon_profile")
    saved = ""
    if cards:
        labels = {"": "不用，现配一个"} | {
            str(card["source_id"]): f'{card["investigator_name"]} · {card["occupation"]}'
            + ("（还没检查）" if card["manual_review_required"] else "") for card in cards}
        saved = f'<label>用做好的人物卡<select name="{name("source_id")}">{options(labels, source)}</select></label>'
        saved += f'<p class="helper" data-when="{name("source_id")}!=">名字空着就用卡上的。</p>'
    ready = f"""
          <label>擅长什么
            <select name="{name("profile")}">{options({str(p["profile_id"]): f'{p["label"]}：{p["summary"]}' for p in profiles}, role)}</select>
          </label>
          <details{" open" if inventory or weapon or luck != "50" else ""}><summary>幸运、物品和武器</summary>
            <div class="form-stack">
              <label>幸运
                <input type="number" name="{name("luck")}" min="0" max="99" value="{escape(luck, quote=True)}" />
              </label>
              <label>随身物品
                <textarea name="{name("inventory")}" rows="3" maxlength="7320" placeholder="一行一件，例如：&#10;手电筒&#10;笔记本">{escape(inventory)}</textarea>
              </label>
              {"".join(_weapon(name("weapon_profile"), name("profile"), p, weapon) for p in profiles if p.get("weapons"))}
            </div>
          </details>"""
    if cards:
        ready = f'<div class="form-stack" data-when="{name("source_id")}=">{ready}</div>'
    return f"""
      <article class="list-card" id="{prefix}-seat-{index}">
        <h3>{escape(title)}{' <span class="helper">可以不填</span>' if optional else ''}</h3>
        <div class="form-stack">
          <label>名字
            <input type="text" name="{name("name")}" maxlength="80" autocomplete="off"
              value="{escape(value("name"), quote=True)}" placeholder="{'' if optional else '例如：林晚'}" />
          </label>{saved}{ready}
        </div>
      </article>"""
