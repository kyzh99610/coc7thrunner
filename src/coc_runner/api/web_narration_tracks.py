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
_CONFIRM = "track_confirm__"
TRACK_FIELDS = (_DELTA, _CONFIRM)
MAX_TRACK_FIELDS = 2 * 5 * MAX_INVESTIGATOR_TRACKS


def parse_track_settlement(form: Mapping[str, str]) -> NarrationTrackSettlement | None:
    changes = []
    for field, value in form.items():
        if not field.startswith(TRACK_FIELDS):
            continue
        target = field.split("__", 1)[1]
        if field.startswith(_CONFIRM):
            if value != "true" or not form.get(_DELTA + target):
                raise ValueError("勾选的计数请填变化多少，不改的不要勾选。")
            continue
        if not value:
            continue
        if not re.fullmatch(r"[+-]?[0-9]{1,3}", value):
            raise ValueError("计数增减量要为非零整数，例如 2 或 -1。")
        match = re.fullmatch(r"(personal|keeper|public):([1-9]):([0-9]{1,3}):(.{0,80})", target)
        if not match:
            raise ValueError("请重新选要改的计数。")
        scope, key, before, actor = match.groups()
        changes.append(NarrationTrackChange(
            scope=scope, track_key=int(key), expected_value=int(before), actor_id=actor or None,
            delta=int(value), confirmed=form.get(_CONFIRM + target) == "true",
        ))
    reason = form.get("track_reason", "").strip()
    if not changes:
        if reason:
            raise ValueError("写了原因，但没有选要改哪个计数。")
        return None
    return NarrationTrackSettlement(changes=changes, keeper_reason=reason)


def _row(spec: ScenarioTrack, before: int, scope: TrackScope, *, actor: str = "", name: str = "") -> str:
    target = escape(f"{scope}:{spec.key}:{before}:{actor}", quote=True)
    label = escape(f"{name} · {spec.title}" if actor else spec.title)
    audience = {"personal": "只有本人和主持人看得到", "keeper": "只有主持人看得到", "public": "向全桌公布变化"}[scope]
    group = "个人计数" if actor else "全桌计数"
    return f"""
      <div class="list-card" data-track-before="{before}">
        <label>{group} · <strong>{label}</strong> · 现在 {before} / {spec.maximum}
          <input type="number" name="{_DELTA}{target}" step="1" min="{-before}" max="{spec.maximum - before}"
                 placeholder="增减量，留空不改" autocomplete="off" />
        </label>
        <output aria-live="polite"></output>
        <label class="checkbox-row"><input type="checkbox" name="{_CONFIRM}{target}" value="true" />
          确认调整「{label}」 · {audience}</label>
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
        <summary>调整计数（可选）</summary>
        <p>先勾选他的行动。填变化多少：加两点填 2，扣一点填 -1。不改就留空。</p>
        <p class="helper">公开的计数要用全桌能看到的叙述。幕后的数值和原因玩家看不到。</p>
        {''.join(rows)}
        <label>计数原因（只有主持人看得到）<textarea name="track_reason" maxlength="300" rows="2"
               placeholder="有调整时填写，例如：看过了码头的接应记录"></textarea></label>
        <p class="helper">和叙述一起保存。有一项填错就都不会保存。</p>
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
