from __future__ import annotations

import re
from collections.abc import Mapping
from html import escape

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_beat_outcome import is_authenticated_player_declaration
from coc_runner.domain.scenario_investigator_tracks import (
    MAX_INVESTIGATOR_TRACKS, NarrationTrackChange, NarrationTrackSettlement, ScenarioTrack, TrackScope,
)


_DELTA = "track_delta__"
TRACK_FIELDS = (_DELTA,)
MAX_TRACK_FIELDS = 5 * MAX_INVESTIGATOR_TRACKS


def parse_track_settlement(form: Mapping[str, str]) -> NarrationTrackSettlement | None:
    changes = []
    for field, value in form.items():
        if not field.startswith(_DELTA) or not value:
            continue
        if not re.fullmatch(r"[+-]?[0-9]{1,3}", value):
            raise ValueError("计数变化要写整数，例如 2 或 -1。")
        match = re.fullmatch(r"(personal|keeper|public):([1-9]):([0-9]{1,3}):(.{0,80})", field.removeprefix(_DELTA))
        if not match:
            raise ValueError("请重新选要改的计数。")
        scope, key, before, actor = match.groups()
        changes.append(NarrationTrackChange(
            scope=scope, track_key=int(key), expected_value=int(before), actor_id=actor or None,
            delta=int(value), confirmed=True,
        ))
    reason = form.get("track_reason", "").strip()
    if not changes:
        if reason:
            raise ValueError("写了原因，但没有选要改哪个计数。")
        return None
    return NarrationTrackSettlement(changes=changes, keeper_reason=reason or "随这次行动改的")


def _row(spec: ScenarioTrack, before: int, scope: TrackScope, *, actor: str = "", name: str = "") -> str:
    target = escape(f"{scope}:{spec.key}:{before}:{actor}", quote=True)
    label = escape(f"{name} · {spec.title}" if actor else spec.title)
    audience = {"personal": "本人看得到", "keeper": "只有主持人看得到", "public": "全桌看得到"}[scope]
    return f"""
      <div data-track-before="{before}">
        <label>{label}：现在 {before}（最多 {spec.maximum}，{audience}）
          <input type="number" name="{_DELTA}{target}" step="1" min="{-before}" max="{spec.maximum - before}"
                 placeholder="加 2 或 -1，不改就空着" autocomplete="off" />
        </label>
        <output aria-live="polite"></output>
      </div>"""


def render_narration_tracks(session: SessionState) -> str:
    source = session.scenario.authoring_source
    if not source or not (source.shared_tracks or source.investigator_tracks):
        return ""
    turn = inspect_player_turn(session)
    actors = {
        action.actor_id for action in turn.source_actions
        if action.action_id not in turn.pending_draft_source_ids and is_authenticated_player_declaration(session, action)
    }
    if not actors:
        return ""
    rows = [
        _row(item, session.shared_track_values.get(item.key, item.initial), "public" if item.public else "keeper")
        for item in source.shared_tracks
    ]
    for person in session.participants:
        if person.actor_id in actors:
            values = session.investigator_track_values.get(person.actor_id, {})
            rows.extend(_row(item, values.get(item.key, item.initial), "personal", actor=person.actor_id,
                             name=person.display_name) for item in source.investigator_tracks)
    return f"""
      <details class="list-card" id="keeper-narration-tracks">
        <summary>改计数</summary>
        <p class="helper">先在上面勾他的行动。全桌的计数，要发全桌看得到的叙述才能改。</p>
        <div class="field-grid">{''.join(rows)}</div>
        <label>为什么（只给主持人，可以不写）<input name="track_reason" maxlength="300" /></label>
      </details>"""


def keeper_track_receipt(session: SessionState, action_id: str) -> list[str]:
    records = [entry for entry in session.audit_log if entry.details.get("narration_action_id") == action_id
               and entry.details.get("control_type") in {"shared_track", "investigator_track"}]
    if not records:
        return []
    names = {person.actor_id: person.display_name for person in session.participants}
    events = {event.event_id: event for event in session.timeline}
    lines = []
    for entry in records:
        event = events.get(entry.details.get("track_event_id"))
        if not event:
            continue
        if entry.details["control_type"] == "investigator_track":
            label = names.get(entry.subject_id, "调查员") + "（个人）"
        else:
            label = "全桌" if entry.details.get("public") else "只有你能看到"
        lines.append(f"{label}：{event.text.removeprefix('主持人调整了你的')}")
    if lines:
        lines.append(f"原因（只有你能看到）：{records[0].details['keeper_reason']}")
    return lines
