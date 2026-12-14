from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote


def render_own_investigator_tracks(view: dict[str, Any]) -> str:
    sections = []
    for field, anchor, title, caption in (
        ("public_shared_tracks", "shared", "全桌计量", "所有人共用同一份进度，由 Keeper 核对后更新。"),
        ("own_investigator_tracks", "own", "本案个人计量", "只有你和 Keeper 能看见这些数值，不会自动替你作出选择。"),
    ):
        entries = view.get(field) or []
        if entries:
            rows = "".join(f'<li><strong>{escape(entry["title"])}</strong> · {int(entry["value"])} / {int(entry["maximum"])}</li>'
                           for entry in entries)
            sections.append(f'<section id="investigator-{anchor}-tracks" class="list-card"><h3>{title}</h3>'
                            f'<p>{caption}</p><ul>{rows}</ul></section>')
    return "".join(sections)


def render_keeper_shared_tracks(session_id: str, snapshot: dict[str, Any], *, operator_id: str) -> str:
    source = (snapshot.get("scenario") or {}).get("authoring_source") or {}
    specs = source.get("shared_tracks") or []
    if not specs:
        return ""
    values = snapshot.get("shared_track_values") or {}
    active = snapshot["status"] in {"active", "paused"}
    endpoint = f'/app/sessions/{quote(session_id, safe="")}/keeper/shared-track'
    latest = {record["details"].get("track_key"): record["details"] for record in snapshot.get("audit_log", [])
              if record.get("details", {}).get("control_type") == "shared_track"}
    rows = []
    for spec in specs:
        key, maximum = int(spec["key"]), int(spec["maximum"])
        current = int(values.get(str(key), values.get(key, spec["initial"])))
        public = spec.get("public", False)
        scope = "全桌公开" if public else "仅 Keeper"
        lines = [f'<h4>{escape(spec["title"])} · {current} / {maximum} <span class="tag">{scope}</span></h4>']
        if spec.get("keeper_note"):
            lines.append(f'<p>主持提示：{escape(spec["keeper_note"])}</p>')
        if key in latest:
            record = latest[key]
            lines.append(f'<p class="helper">上次登记：{int(record["before"])} → {int(record["after"])} · '
                         f'{escape(record["keeper_reason"])}</p>')
        if active:
            confirm = "确认向全桌公布本项名称和数值变化" if public else "确认只记在幕后，不通知玩家"
            lines.append(f"""
              <form class="form-stack" method="post" action="{endpoint}">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />
                <input type="hidden" name="track_key" value="{key}" />
                <input type="hidden" name="public" value="{str(public).lower()}" />
                <label>调整后的数值<input type="number" name="value" value="{current}" min="0" max="{maximum}" required /></label>
                <label>登记原因（仅 Keeper）<input name="reason" maxlength="300" required /></label>
                <label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required />{confirm}</label>
                <button type="submit" class="button-button secondary">登记全桌计量</button>
              </form>""")
        rows.append('<article class="list-card">' + ''.join(lines) + '</article>')
    return ('<section id="keeper-shared-tracks" class="list-card"><h3>本案全桌计量</h3>'
            '<p>整桌共用一个数值。推进时钟不会自动改数，登记也不会自动发布剧情或决定结局。</p>'
            + ''.join(rows) + '</section>')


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
