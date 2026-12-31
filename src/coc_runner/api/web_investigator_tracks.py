from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote


def render_own_investigator_tracks(view: dict[str, Any]) -> str:
    sections = []
    for field, anchor, title, caption in (
        ("public_shared_tracks", "shared", "全桌计数", "全桌共用。"),
        ("own_investigator_tracks", "own", "本局个人计数", ""),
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
        scope = "全桌公开" if public else "只有主持人看得到"
        lines = [f'<h4>{escape(spec["title"])} · {current} / {maximum} <span class="tag">{scope}</span></h4>']
        if spec.get("keeper_note"):
            lines.append(f'<p>主持提示：{escape(spec["keeper_note"])}</p>')
        if key in latest:
            record = latest[key]
            lines.append(f'<p class="helper">上次记录：{int(record["before"])} → {int(record["after"])} · '
                         f'{escape(record["keeper_reason"])}</p>')
        if active:
            confirm = "向全桌公布名称和变化" if public else "只记在幕后，不告诉玩家"
            lines.append(f"""
              <form class="form-stack" method="post" action="{endpoint}">
                <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}" />
                <input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />
                <input type="hidden" name="track_key" value="{key}" />
                <input type="hidden" name="public" value="{str(public).lower()}" />
                <label>调整后的数值<input type="number" name="value" value="{current}" min="0" max="{maximum}" required /></label>
                <label>原因（只有主持人看得到）<input name="reason" maxlength="300" required /></label>
                <input type="hidden" name="confirmed" value="true" />
                <button type="submit" class="button-button secondary">改全桌计数</button>
              </form>""")
        rows.append('<article class="list-card">' + ''.join(lines) + '</article>')
    return ('<section id="keeper-shared-tracks" class="list-card"><h3>本局全桌计数</h3>'
            '<p>整桌共用一个数值。</p>'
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
            note = f'<p>只给主持人看：{escape(spec["keeper_note"])}</p>' if spec.get("keeper_note") else ""
            rows.append(f"""
            <form class="form-stack" method="post" action="{endpoint}">
              <input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}">
              <input type="hidden" name="expected_state_version" value="{version}">
              <input type="hidden" name="actor_id" value="{escape(actor_id, quote=True)}">
              <input type="hidden" name="track_key" value="{key}">
              <h5>{title} · 现在 {current} / {maximum}</h5>{note}
              <label>调整后的数值<input type="number" name="value" value="{current}" min="0" max="{maximum}" required{disabled}></label>
              <label>原因（只有你看得到）<input name="reason" maxlength="300" required{disabled}></label>
              <input type="hidden" name="confirmed" value="true" />
              <button class="button-button secondary" type="submit"{disabled}>改个人计数</button>
            </form>""")
        groups.append(f'<details class="list-card"><summary>{escape(person["display_name"])}</summary>'
                      + ''.join(rows) + '</details>')
    return ('<article id="keeper-investigator-tracks" class="list-card"><h3>本局个人计数</h3>'
            '<p>每人一份，玩家只看得到自己的。</p>'
            + ('' if allowed else '<p>开场之后、结束之前才能改。</p>')
            + ''.join(groups) + '</article>')
