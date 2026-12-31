"""Hand an investigator a weapon, count the ammunition, mend what jammed."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
import re
from typing import Any
from urllib.parse import quote

from coc_runner.domain.common_weapons import COMMON_WEAPONS, CommonWeapon
from coc_runner.domain.weapon_upkeep import KeeperWeaponChangeRequest

_GUN_LIST = "|".join(str(index) for index, weapon in enumerate(COMMON_WEAPONS) if weapon.is_gun)


def _number(text: str | None, label: str, *, low: int = 0, high: int) -> int | None:
    value = (text or "").strip()
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{1,6}", value) or not low <= int(value) <= high:
        raise ValueError(f"{label}要写 {low} 到 {high} 的整数。")
    return int(value)


def weapon_change_from_form(form: Mapping[str, str]) -> KeeperWeaponChangeRequest:
    operation = (form.get("operation") or "").strip()
    fields: dict[str, Any] = {
        "operator_id": (form.get("operator_id") or "").strip(), "operation": operation,
        "expected_state_version": _number(form.get("expected_state_version"), "页面版本", high=999_999) or 0,
        "weapon_id": (form.get("weapon_id") or "").strip(), "reason": (form.get("reason") or "").strip(),
        "loaded_ammo": _number(form.get("loaded_ammo"), "枪里的子弹", high=500),
        "reserve_ammo": _number(form.get("reserve_ammo"), "备用子弹", high=5000),
        "skill_value": _number(form.get("weapon_skill_value"), "成功率", low=1, high=100),
    }
    if operation == "gain":
        weapon = _chosen(form)
        try:
            made = weapon.profile(weapon_id="new", skill_value=fields["skill_value"] or 1, reserve_ammo=fields["reserve_ammo"] or 0)
        except ValueError as exc:
            raise ValueError("伤害写成 1d8、1d4+2+DB 这样，射程写几码。霰弹枪写 4d6/2d6/1d6 和 10/20/50。") from exc
        fields["gun" if weapon.is_gun else "blade"] = made
    return KeeperWeaponChangeRequest(**fields)


def _chosen(form: Mapping[str, str]) -> CommonWeapon:
    known = (form.get("known") or "").strip()
    if known.isascii() and known.isdigit() and int(known) < len(COMMON_WEAPONS):
        return COMMON_WEAPONS[int(known)]
    if known not in {"gun", "melee"}:
        raise ValueError("请选一件武器。")
    text = {name: (form.get(name) or "").strip() for name in ("weapon_name", "weapon_skill", "damage", "reach", "rate")}
    needed = {"weapon_name": "名字", "weapon_skill": "用什么技能", "damage": "伤害"} | ({"reach": "射程"} if known == "gun" else {})
    missing = "、".join(label for name, label in needed.items() if not text[name])
    if missing:
        raise ValueError(f"这件武器还缺：{missing}。")
    return CommonWeapon(
        text["weapon_name"][:120], text["weapon_skill"][:80], text["damage"], impaling=form.get("impaling") == "true",
        reach=text["reach"] if known == "gun" else "", rate=text["rate"][:20] or "1",
        capacity=_number(form.get("capacity"), "装弹量", low=1, high=500) or 1,
        malfunction=_number(form.get("malfunction"), "故障值", low=1, high=100) or 100,
    )


def render_weapon_upkeep(
    snapshot: Mapping[str, Any], actor_id: str, character: Mapping[str, Any], state: Mapping[str, Any],
) -> str:
    if snapshot.get("status") == "completed":
        return ""
    url = f'/app/sessions/{quote(str(snapshot["session_id"]), safe="")}/keeper/investigators/{quote(actor_id, safe="")}/weapons'

    def form(operation: str, fields: str, button: str, *, weapon_id: str = "", css: str = "secondary", confirm: str = "") -> str:
        ask = f' data-confirm="{escape(confirm, quote=True)}"' if confirm else ""
        which = f'<input type="hidden" name="weapon_id" value="{escape(weapon_id, quote=True)}">' if weapon_id else ""
        return (f'<form class="form-stack" method="post" action="{escape(url, quote=True)}">'
                f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
                f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">'
                f'<input type="hidden" name="operation" value="{operation}">{which}{fields}'
                f'<button class="button-button {css}" type="submit"{ask}>{button}</button></form>')

    mine: list[str] = []
    for kind in ("weapons", "melee_weapons"):
        for weapon in character.get(kind) or []:
            weapon_id, name, parts = str(weapon["weapon_id"]), escape(str(weapon.get("name") or "武器")), ""
            if kind == "weapons":
                runtime = (state.get("weapon_states") or {}).get(weapon_id) or {}
                capacity = int(weapon.get("magazine_capacity") or 1)
                if runtime.get("malfunctioned"):
                    parts += form("repair", "", "修好了", weapon_id=weapon_id)
                parts += form("ammo", '<div class="field-grid">'
                              f'<label>枪里几发<input type="number" name="loaded_ammo" min="0" max="{capacity}" value="{int(runtime.get("loaded_ammo") or 0)}" required></label>'
                              f'<label>备用几发<input type="number" name="reserve_ammo" min="0" max="5000" value="{int(runtime.get("reserve_ammo") or 0)}" required></label></div>',
                              "改弹药", weapon_id=weapon_id)
            parts += form("drop", "", "不带了", weapon_id=weapon_id, css="ghost", confirm=f"再点一次，拿走{weapon.get('name') or '这件武器'}")
            mine.append(f'<details><summary>{"改弹药、修理或拿走" if kind == "weapons" else "拿走"}：{name}</summary><div class="form-stack">{parts}</div></details>')

    def options(guns: bool) -> str:
        return "".join(f'<option value="{index}">{escape(weapon.name)}（{escape(weapon.damage)}）</option>'
                       for index, weapon in enumerate(COMMON_WEAPONS) if weapon.is_gun is guns)

    gain = form("gain", f'''
        <label>哪件武器<select name="known" required><option value="">请选择</option>
          <optgroup label="近战">{options(False)}<option value="melee">别的近战武器……</option></optgroup>
          <optgroup label="枪">{options(True)}<option value="gun">别的枪……</option></optgroup></select></label>
        <div class="field-grid" data-when="known=gun|melee">
          <label>名字<input name="weapon_name" maxlength="120" required></label>
          <label>用什么技能<input name="weapon_skill" maxlength="80" required placeholder="例如：斗殴、射击（手枪）"></label>
          <label>伤害<input name="damage" maxlength="40" required placeholder="例如：1d8 或 1d4+DB"></label>
          <label>能贯穿吗<select name="impaling"><option value="false">不能</option><option value="true">能</option></select></label></div>
        <div class="field-grid" data-when="known=gun">
          <label>射程（码）<input name="reach" maxlength="20" required placeholder="例如：15"></label>
          <label>每轮几发<input name="rate" maxlength="20" placeholder="1"></label>
          <label>装弹量<input type="number" name="capacity" min="1" max="500" placeholder="1"></label>
          <label>故障值<input type="number" name="malfunction" min="1" max="100" placeholder="100"></label></div>
        <div class="field-grid"><label data-when="known={_GUN_LIST}|gun">备用几发<input type="number" name="reserve_ammo" min="0" max="5000" placeholder="0"></label>
          <label>成功率（可以不写，按卡上的技能）<input type="number" name="weapon_skill_value" min="1" max="100"></label></div>
        <label>怎么得到的（玩家看得到，可以不写）<input name="reason" maxlength="300"></label>''', f"交给{character.get('name') or '这位调查员'}")
    return "".join(mine) + f"<details{'' if mine else ' open'}><summary>给一件武器</summary>{gain}</details>"
