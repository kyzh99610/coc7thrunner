from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote


def render_own_investigator_tracks(view: dict[str, Any]) -> str:
    entries = view.get("own_investigator_tracks") or []
    if not entries:
        return ""
    rows = "".join(f'<li><strong>{escape(entry["title"])}</strong> · {int(entry["value"])} / {int(entry["maximum"])}</li>'
                   for entry in entries)
    return ('<section id="investigator-own-tracks" class="list-card"><h3>本案个人计量</h3>'
            f'<p>只有你和 Keeper 能看见这些数值，不会自动替你作出选择。</p><ul>{rows}</ul></section>')


def render_keeper_investigator_tracks(session_id: str, snapshot: dict[str, Any], *, operator_id: str) -> str:
    source = (snapshot.get("scenario") or {}).get("authoring_source") or {}
    specs = source.get("investigator_tracks") or []
    if not specs:
        return ""
    values = snapshot.get("investigator_track_values") or {}
    version = int(snapshot["state_version"])
    allowed = snapshot["status"] in {"active", "paused"}
    disabled = "" if allowed else " disabled"
    endpoint = f'/app/sessions/{quote(session_id, safe="")}/keeper/investigator-track'
    groups: list[str] = []
    for person in snapshot.get("participants") or []:
        if person["kind"] != "human":
            continue
        actor_id = person["actor_id"]
        current_values = values.get(actor_id) or {}
        rows: list[str] = []
        for spec in specs:
            key, maximum = int(spec["key"]), int(spec["maximum"])
            current = int(current_values.get(str(key), current_values.get(key, spec["initial"])))
            title = escape(spec["title"])
            note = f'<p>仅 Keeper：{escape(spec["keeper_note"])}</p>' if spec.get("keeper_note") else ""
            rows.append(f"""
            <form class="form-stack" method="post" action="{endpoint}">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}">
              <input type="hidden" name="expected_state_version" value="{version}">
              <input type="hidden" name="actor_id" value="{escape(actor_id, quote=True)}">
              <input type="hidden" name="track_key" value="{key}">
              <h5>{title} · 当前 {current} / {maximum}</h5>{note}
              <label>调整后的数值<input type="number" name="value" value="{current}" min="0" max="{maximum}" required{disabled}></label>
              <label>仅 Keeper：登记原因<input name="reason" maxlength="300" required{disabled}></label>
              <label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required{disabled}>
                我确认此人的实际结果，只登记计量</label>
              <button class="button-button secondary" type="submit"{disabled}>登记个人计量</button>
            </form>""")
        groups.append(f'<details class="list-card"><summary>{escape(person["display_name"])}</summary>'
                      + ''.join(rows) + '</details>')
    return ('<article id="keeper-investigator-tracks" class="list-card"><h3>本案个人计量</h3>'
            '<p>每人独立登记。玩家只看到自己的数值；原因仅 Keeper 可见。</p>'
            '<p>此操作不会自动检定、扣 HP 或 SAN、移动角色或决定结局。</p>'
            + ('' if allowed else '<p>本案未开始或已结束，只读。</p>')
            + ''.join(groups) + '</article>')
