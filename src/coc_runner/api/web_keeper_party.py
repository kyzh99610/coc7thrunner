"""One card for each investigator at the table: numbers, belongings, money and whether the player is here."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_character_background import background_href
from coc_runner.api.web_keeper_page import render_keeper_entry
from coc_runner.api.web_investigator_navigation import investigator_href
from coc_runner.api.web_weapon_transfer import render_weapon_inventory, render_weapon_transfer_forms
from coc_runner.api.web_weapon_upkeep import render_weapon_upkeep
from coc_runner.domain.investigator_finances import format_usd_cents
from coc_runner.domain.character_state_adjustment import (
    MANAGED_SAN_AFTERMATH_PREFIX, MANAGED_WOUND_STATUS_LABELS, MANAGED_WOUND_TEMPORARY_CONDITION_LABELS,
)
from coc_runner.domain.development import cthulhu_mythos_skill_value


def _form(snapshot: Mapping[str, Any], path: str, fields: str, button: str, css: str = "secondary") -> str:
    url = f'/app/sessions/{quote(str(snapshot["session_id"]), safe="")}/keeper/{path}'
    return (f'<form class="form-stack" method="post" action="{escape(url, quote=True)}">'
            f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
            f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">'
            f'{fields}<button class="button-button {css}" type="submit">{button}</button></form>')


def _belongings(snapshot: Mapping[str, Any], actor: Mapping[str, Any], people: list[Mapping[str, Any]]) -> str:
    actor_id, states = str(actor["actor_id"]), snapshot.get("character_states") or {}
    state = states.get(actor_id) or {}
    items = [str(item) for item in state.get("inventory") or [] if str(item).strip()]
    character = actor.get("character") or {}
    listed = f'<ul class="meta-list">{"".join(f"<li>{escape(item)}</li>" for item in items)}</ul>' if items else ""
    held = [*(character.get("weapons") or []), *(character.get("melee_weapons") or [])]
    weapons = render_weapon_inventory(character, state) if held else ""
    upkeep = render_weapon_upkeep(snapshot, actor_id, character, state)
    form = ""
    if snapshot.get("status") != "completed":
        current, places = snapshot.get("current_scene") or {}, snapshot.get("investigator_scenes") or {}
        here = (places.get(actor_id) or current).get("scene_id")
        others = [other for other in people if other["actor_id"] != actor_id]
        near = "".join(
            f'<option value="{escape(str(other["actor_id"]), quote=True)}">{escape(str(other.get("display_name")))}</option>'
            for other in others if (places.get(other["actor_id"]) or current).get("scene_id") == here)
        away = "、".join(str(other.get("display_name")) for other in others
                        if (places.get(other["actor_id"]) or current).get("scene_id") != here)
        moves = '<option value="add">拿到</option>'
        which = ""
        if items:
            moves += '<option value="remove">用掉或丢掉</option>' + ('<option value="transfer">交给身边的人</option>' if near else "")
            options = "".join(f'<option value="{escape(item, quote=True)}">{escape(item)}</option>' for item in items)
            which = f'<label data-when="operation=remove|transfer">哪一件<select name="item_name" required>{options}</select></label>'
            if near:
                which += f'<label data-when="operation=transfer">给谁<select name="destination_actor_id" required>{near}</select></label>'
        if away and (items or held):
            listed += f'<p class="helper">{escape(away)}不在这里，碰面后才能交东西。</p>'
        form = _form(snapshot, f"investigators/{quote(actor_id, safe='')}/inventory", f'''
            <input type="hidden" name="adjustment_confirmed" value="true"><div class="field-grid">
              <label>怎么了<select name="operation">{moves}</select></label>
              <label data-when="operation=add">拿到什么<input name="item_name" maxlength="120" required placeholder="例如：便携相机（胶卷 2 卷）"></label>
              {which}</div><label>怎么回事（玩家看得到，可以不写）<input name="reason" maxlength="300"></label>''', "保存")
    return (f'<details class="keeper-inventory"><summary>随身物品（{len(items)}）</summary>{listed}{form}</details>'
            + (f'<details class="keeper-weapons"><summary>武器（{len(held)}）</summary>'
               f'{weapons}{upkeep}{render_weapon_transfer_forms(snapshot, actor) if held else ""}</details>' if weapons or upkeep else ""))


def _money(snapshot: Mapping[str, Any], actor_id: str, state: Mapping[str, Any]) -> str:
    finance = state.get("financial_state")
    if not isinstance(finance, dict):
        return ""
    cash = format_usd_cents(int(finance.get("current_cash_cents") or 0))
    free = format_usd_cents(int(finance.get("spending_level_cents") or 0))
    form = "" if snapshot.get("status") == "completed" else _form(snapshot, "purchases", f'''
        <input type="hidden" name="actor_id" value="{escape(actor_id, quote=True)}">
        <div class="field-grid"><label>买什么<input name="item_name" maxlength="120" required placeholder="例如：便携相机"></label>
          <label>多少钱（美元）<input name="price_usd" inputmode="decimal" required placeholder="例如：12.50"></label></div>
        <label class="checkbox-line"><input type="checkbox" name="consistent_with_living_standard" value="true">平常开销，不扣现金</label>
        <label class="checkbox-line"><input type="checkbox" name="add_to_inventory" value="true" checked>放进随身物品</label>''', "买下")
    return (f'<details class="keeper-money"><summary>现金 {escape(cash)}</summary>'
            f'<p class="helper">生活水平：{escape(str(finance.get("living_standard_label") or "没写"))}。一次 {escape(free)} 以内的开销不用记。</p>'
            f'{form}</details>')


def _numbers(actor: Mapping[str, Any], state: Mapping[str, Any]) -> dict[str, tuple[int, int, str]]:
    """Current value, ceiling and label for each number the Keeper may correct."""
    character = actor.get("character") or {}
    attributes = character.get("attributes") or {}
    skills = {str(name): int(value) for name, value in (character.get("skills") or {}).items()}
    hit_points = int(character.get("max_hit_points")
                     or (int(attributes.get("constitution") or 0) + int(attributes.get("size") or 0)) // 10 or 1)
    magic = int(character.get("max_magic_points") or int(attributes.get("power") or 0) // 5 or 1)

    def now(field: str, default: int) -> int:
        value = state.get(field)
        return int(value) if value is not None else default

    return {
        "target_hit_points": (now("current_hit_points", hit_points), hit_points, "生命"),
        "target_sanity": (now("current_sanity", int(attributes.get("power") or 0)),
                          max(0, 99 - cthulhu_mythos_skill_value(skills)), "理智"),
        "target_magic_points": (now("current_magic_points", magic), magic, "魔法"),
        "target_luck": (now("current_luck", 0), 99, "幸运"),
    }


def _correction(snapshot: Mapping[str, Any], actor_id: str, state: Mapping[str, Any],
                numbers: Mapping[str, tuple[int, int, str]]) -> str:
    if snapshot.get("status") not in {"active", "paused"}:
        return ""
    wounded = any(state.get(field) for field in (
        "heavy_wound_active", "is_unconscious", "is_dying", "is_stable", "rescue_window_open", "death_confirmed"))
    note = '<p class="helper">伤势还没处理完，生命先别在这里改。</p>' if wounded else ""
    fields = "".join(
        f'<label>{label}（最多 {top}）<input type="number" name="{name}" value="{value}" min="0" max="{top}" required></label>'
        for name, (value, top, label) in numbers.items())
    lasting = [str(value) for value in state.get("status_effects") or [] if str(value).strip()]
    passing = [str(value) for value in state.get("temporary_conditions") or [] if str(value).strip()]
    removable = "".join(f'<option value="{kind}:{escape(value, quote=True)}">{escape(value)}</option>'
                        for kind, values in (("lasting", lasting), ("passing", passing)) for value in values
                        if value not in MANAGED_WOUND_STATUS_LABELS | MANAGED_WOUND_TEMPORARY_CONDITION_LABELS
                        and not value.startswith(MANAGED_SAN_AFTERMATH_PREFIX))
    remove = (f'<label>去掉状态<select name="remove_state"><option value="">不去掉</option>{removable}</select></label>'
              if removable else "")
    return f'''<details class="keeper-character-state"><summary>改数值和状态</summary>{note}
        {_form(snapshot, f"investigators/{quote(actor_id, safe='')}/character-state", f"""
          <input type="hidden" name="adjustment_confirmed" value="true"><div class="field-grid small">{fields}</div>
          <div class="field-grid"><label>加上状态（可以不写）<input name="add_state" maxlength="120" placeholder="例如：脚踝扭伤"></label>
            <label>会一直在吗<select name="add_state_kind"><option value="passing">过一阵就好</option><option value="lasting">一直都在</option></select></label>{remove}</div>
          <label>为什么改（玩家看得到，可以不写）<input name="reason" maxlength="300"></label>""", "保存")}</details>'''


def _attendance(snapshot: Mapping[str, Any], actor_id: str, record: Mapping[str, Any]) -> str:
    path = f"participants/{quote(actor_id, safe='')}/attendance"
    if record.get("status") == "absent":
        waiting = '<p class="notice">玩家说他回来了。</p>' if record.get("return_requested_at") else ""
        why = f'<p class="meta-line">离开了：{escape(str(record.get("absence_reason") or ""))}</p>'
        return waiting + why + _form(snapshot, path, '<input type="hidden" name="status" value="present">', "回来了", "")
    return f'''<details class="keeper-attendance"><summary>临时离开</summary>{_form(snapshot, path, """
        <input type="hidden" name="status" value="absent">
        <label>为什么（只有你和玩家看得到）<input name="absence_reason" maxlength="240" required placeholder="例如：断线了，过会儿回来"></label>
        <label class="checkbox-line"><input type="checkbox" name="keeper_npc_sweep_defense_proxy_enabled" value="true">有人扫射时，我来决定他怎么躲</label>
        <p class="helper">离开以后，大家不用等他行动。</p>""", "离开了")}</details>'''


def render_keeper_party(snapshot: Mapping[str, Any]) -> str:
    people = [p for p in snapshot.get("participants") or [] if p.get("kind") == "human" and p.get("actor_id")]
    current, places = snapshot.get("current_scene") or {}, snapshot.get("investigator_scenes") or {}
    cards: list[str] = []
    for actor in people:
        actor_id = str(actor["actor_id"])
        state = (snapshot.get("character_states") or {}).get(actor_id) or {}
        record = (snapshot.get("participant_attendance") or {}).get(actor_id) or {}
        numbers, absent = _numbers(actor, state), record.get("status") == "absent"
        states = [str(value) for key in ("status_effects", "temporary_conditions") for value in state.get(key) or [] if str(value).strip()]
        proxy = bool(record.get("keeper_npc_sweep_defense_proxy_enabled"))
        tags = ('<span class="tag warn">离开了</span>' if absent else "") + ('<span class="tag">扫射时由你决定</span>' if absent and proxy else "")
        tags += "".join(f'<span class="tag warn">{escape(value)}</span>' for value in states)
        place = (places.get(actor_id) or current).get("title") if places else ""
        links = (f'<p><a href="{escape(investigator_href(str(snapshot["session_id"]), actor_id), quote=True)}/character-card">人物卡</a> · '
                 f'<a href="{escape(background_href(str(snapshot["session_id"]), actor_id), quote=True)}">改背景</a></p>')
        absence = _attendance(snapshot, actor_id, record) if snapshot.get("status") != "completed" else ""
        cards.append(render_keeper_entry(
            str(actor.get("display_name") or actor_id),
            f'''{f'<p class="meta-line">人在：{escape(str(place))}</p>' if place else ""}{absence if absent else ""}
              {_belongings(snapshot, actor, people)}{_money(snapshot, actor_id, state)}
              {_correction(snapshot, actor_id, state, numbers)}{"" if absent else absence}{links}''',
            summary=" · ".join(f"{label} {value}" + (f"/{top}" if label != "幸运" else "") for value, top, label in numbers.values()),
            tags=tags, css="keeper-person", data={"actor-id": actor_id}, anchor=f"keeper-person-{actor_id}",
            expanded=absent or len(people) == 1))
    return f'<section id="keeper-party"><div class="card-list">{"".join(cards) or "<p>还没有玩家。</p>"}</div></section>'
