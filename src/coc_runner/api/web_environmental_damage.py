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
        raise ValueError("请使用主持台的环境伤害表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise ValueError("环境伤害表单过长，未掷骰或写入伤势。")
    try:
        pairs = parse_qsl(body.decode("utf-8"), errors="strict", keep_blank_values=True, max_num_fields=16)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("环境伤害表单编码或字段数量无效。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(key not in LIMITS or len(value) > LIMITS[key] for key, value in pairs):
        raise ValueError("环境伤害表单含重复、不支持或过长字段。")
    return dict(pairs)


def damage_request(values: Mapping[str, str]) -> KeeperEnvironmentalDamageRequest:
    def integer(key: str) -> int:
        value = values.get(key, "")
        if not value.isascii() or not value.isdecimal():
            raise ValueError("版本与伤害出目须为非负整数；未掷骰或写入伤势。")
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
        return (f'<article class="list-card"><h3>未提交的环境伤害记录</h3><p>当前不能结算；文字仅保留在本页。</p>'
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
    return f"""<article class="list-card" id="keeper-environmental-damage"><h3>环境伤害 · 跌落 / 落物等事故</h3>
      <p class="helper">仅由 Keeper 确认真实发生的事故，不因检定失败自动受伤，不替代攻击、防御或中毒等专用裁定。公式与护甲适用性由 Keeper 决定；不附加角色伤害加值。</p>
      <p class="helper">结果只交给伤者和 Keeper；依据仅主持人保存。不会关闭玩家声明、移动人物、发放线索或推进时间；叙事仍需单独裁定。死亡不会自动确认，重伤与抢救衔接现有流程。</p>
      <form class="form-stack" method="post" action="/app/sessions/{quote(str(snapshot['session_id']), safe='')}/keeper/environmental-damage">
        <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
        <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
        <label>本次伤者<select name="target_actor_id" required>{options(people, 'target_actor_id', '请选择伤者')}</select></label>
        <label>关联待办声明（可选）<select name="source_player_action_id">{options(sources, 'source_player_action_id', '独立环境事故，不关联声明')}</select></label>
        <label>伤者可见的事故说明<input name="damage_label" maxlength="120" value="{escape(values.get('damage_label', ''), quote=True)}" required /></label>
        <label>伤害公式（例如 1d3、2d6+1 或固定值 2）<input name="damage_expression" maxlength="40" value="{escape(values.get('damage_expression', ''), quote=True)}" required /></label>
        <label>本次护甲是否适用<select name="armor_mode" required>{options([('ignore', '不适用，不减护甲'), ('apply', '适用，减人物卡已登记护甲')], 'armor_mode', '请明确选择')}</select></label>
        <label>伤害骰来源<select name="dice_source" required>{options([('server', '系统掷骰一次'), ('table', '录入桌面骰')], 'dice_source', '请选择骰子来源', 'server')}</select></label>
        <label>桌面伤害出目（系统骰留空）<input type="number" name="damage_total" min="0" max="2000" value="{escape(values.get('damage_total', ''), quote=True)}" /></label>
        <label>事故与护甲依据（仅 Keeper 可见）<textarea name="reason" minlength="5" maxlength="300" required>{escape(values.get('reason', ''))}</textarea></label>
        <label class="checkbox-row"><input type="checkbox" name="damage_confirmed" value="true" required />我确认实际事故、伤者、公式和护甲处理，立即结算一次</label>
        <button class="button-button secondary" type="submit">确认结算环境伤害</button>
      </form></article>"""
