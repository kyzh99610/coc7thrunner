from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import parse_qsl, quote

from fastapi import Request

from coc_runner.domain.environmental_damage import KeeperEnvironmentalDamageRequest


LIMITS = {"operator_id": 80, "expected_state_version": 12, "target_actor_id": 80,
          "source_player_action_id": 120, "damage_label": 120, "damage_expression": 40,
          "armor_mode": 8, "dice_source": 8, "damage_total": 5, "reason": 300, "damage_confirmed": 5}


async def read_damage_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), errors="strict", keep_blank_values=True, max_num_fields=16)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in LIMITS or len(value) > LIMITS[key] for key, value in pairs):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def damage_request(values: Mapping[str, str]) -> KeeperEnvironmentalDamageRequest:
    def integer(key: str) -> int:
        value = values.get(key, "")
        if not value.isascii() or not value.isdecimal():
            raise ValueError("伤害要填 0 或更大的整数。")
        return int(value)
    return KeeperEnvironmentalDamageRequest(
        operator_id=values.get("operator_id", ""), expected_state_version=integer("expected_state_version"),
        target_actor_id=values.get("target_actor_id", ""), source_player_action_id=values.get("source_player_action_id") or None,
        damage_label=values.get("damage_label", ""), damage_expression=values.get("damage_expression", ""),
        armor_mode=values.get("armor_mode", ""), dice_source=values.get("dice_source", ""),
        damage_total=integer("damage_total") if values.get("damage_total", "").strip() else None,
        reason=values.get("reason", ""), damage_confirmed=values.get("damage_confirmed") == "true",
    )


def render_environmental_damage(snapshot: Mapping[str, Any], values: Mapping[str, str] | None = None) -> str:
    values = values or {}
    if snapshot.get("status") not in {"active", "paused"}:
        return (f'<article class="list-card"><h3>没有保存的伤害</h3><p>现在不能处理，写的字还在这一页。</p>'
                f'<textarea readonly>{escape(values.get("damage_label", ""))}</textarea>'
                f'<textarea readonly>{escape(values.get("reason", ""))}</textarea></article>') if values else ""

    def options(items: list[tuple[str, str]], field: str, placeholder: str, default: str = "") -> str:
        chosen = values.get(field, default)
        valid = {key for key, _ in items}
        return f'<option value=""{" selected" if chosen not in valid else ""}>{escape(placeholder)}</option>' + "".join(
            f'<option value="{escape(key, quote=True)}"{" selected" if key == chosen else ""}>{escape(label)}</option>'
            for key, label in items)

    people = [(str(p["actor_id"]), str(p["display_name"])) for p in snapshot.get("participants") or [] if p.get("kind") == "human"]
    names = dict(people)
    sources = [(str(a["action_id"]), f'{names.get(a["actor_id"], a["actor_id"])}：{a["text"]}')
               for a in (snapshot.get("player_turn_status") or {}).get("pending_actions") or []]
    return f"""<article class="list-card" id="keeper-environmental-damage">
      <p class="helper">只扣血，结果给伤者和你看。发生了什么请另外写进叙述。</p>
      <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/environmental-damage">
        <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
        <label>谁受伤<select name="target_actor_id" required>{options(people, 'target_actor_id', '请选择')}</select></label>
        <label>因为哪个行动（可不选）<select name="source_player_action_id">{options(sources, 'source_player_action_id', '和玩家行动无关')}</select></label>
        <label>发生了什么（伤者看得到）<input name="damage_label" maxlength="120" value="{escape(values.get('damage_label', ''), quote=True)}" required /></label>
        <label>伤害（例如 1d3、2d6+1，或直接填 2）<input name="damage_expression" maxlength="40" value="{escape(values.get('damage_expression', ''), quote=True)}" required /></label>
        <label>护甲有用吗<select name="armor_mode" required>{options([('ignore', '没用'), ('apply', '有用，按人物卡减伤')], 'armor_mode', '请选择')}</select></label>
        <label>谁来掷骰<select name="dice_source" required>{options([('server', '系统掷'), ('table', '我在桌上掷')], 'dice_source', '请选择', 'server')}</select></label>
        <label>桌上掷出多少（系统掷就不填）<input type="number" name="damage_total" min="0" max="2000" value="{escape(values.get('damage_total', ''), quote=True)}" /></label>
        <label>备注（只给主持人）<textarea name="reason" minlength="5" maxlength="300" required>{escape(values.get('reason', ''))}</textarea></label>
        <input type="hidden" name="damage_confirmed" value="true" />
        <button class="button-button secondary" type="submit">算伤害</button>
      </form></article>"""
