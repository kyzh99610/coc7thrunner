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
                raise ValueError("请填写已确认项目的增减量，不改的项目不要勾选。")
            continue
        if not value:
            continue
        if not re.fullmatch(r"[+-]?[0-9]{1,3}", value):
            raise ValueError("计量增减量须为非零整数，例如 2 或 -1。")
        match = re.fullmatch(r"(personal|keeper|public):([1-9]):([0-9]{1,3}):(.{0,80})", target)
        if not match:
            raise ValueError("计量项目无效，请刷新后重新核对。")
        scope, key, before, actor = match.groups()
        changes.append(NarrationTrackChange(
            scope=scope, track_key=int(key), expected_value=int(before), actor_id=actor or None,
            delta=int(value), confirmed=form.get(_CONFIRM + target) == "true",
        ))
    reason = form.get("track_reason", "").strip()
    if not changes:
        if reason:
            raise ValueError("填写了登记原因但未选择计量，请核对后再提交。")
        return None
    return NarrationTrackSettlement(changes=changes, keeper_reason=reason)


def _row(spec: ScenarioTrack, before: int, scope: TrackScope, *, actor: str = "", name: str = "") -> str:
    target = escape(f"{scope}:{spec.key}:{before}:{actor}", quote=True)
    label = escape(f"{name} · {spec.title}" if actor else spec.title)
    audience = {"personal": "仅该调查员和主持人可见", "keeper": "仅主持人可见", "public": "向全桌公布变化"}[scope]
    group = "个人计量" if actor else "全桌计量"
    return f"""
      <div class="list-card" data-track-before="{before}">
        <label>{group} · <strong>{label}</strong> · 当前 {before} / {spec.maximum}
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
        <summary>随本次裁定调整剧本计量（可选）</summary>
        <p>先勾选本人提交的声明。填变化量，不填总值：增加两点填 2，扣一点填 -1。每项单独勾选，不改就留空。</p>
        <p class="helper">只可调整所选声明人的个人计量。公开计量须配合全桌公开叙事；幕后数值和原因不会随正文发出。</p>
        {''.join(rows)}
        <label>计量登记原因（仅主持人）<textarea name="track_reason" maxlength="300" rows="2"
               placeholder="有调整时填写，例如：已核对码头的接应记录"></textarea></label>
        <p class="helper">与叙事一起保存，任一项有误就都不保存。不自动发布剧情或决定结局。</p>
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
            label = "全桌公开" if entry.details.get("public") else "仅主持人"
        lines.append(f"本次计量 · {label}：{event.text.removeprefix('Keeper 调整了你的')}")
    if lines:
        lines.append(f"登记原因（仅主持人）：{records[0].details['keeper_reason']}")
    return lines


TRACK_PREVIEW_SCRIPT = r"""
(() => {
  const form = document.querySelector('#keeper-manual-narration form');
  if (!form) return;
  for (const row of form.querySelectorAll('[data-track-before]')) {
    const input = row.querySelector('input[type="number"]');
    const confirm = row.querySelector('input[type="checkbox"]');
    const preview = row.querySelector('output');
    const before = Number(row.dataset.trackBefore);
    const update = () => {
      confirm.checked = false;
      const delta = input.valueAsNumber;
      preview.textContent = !input.value ? '' :
        input.validity.valid && delta !== 0 && /^[+-]?[0-9]{1,3}$/.test(input.value)
          ? '本次变化：' + before + ' → ' + (before + delta)
          : '请输入范围内的非零整数，或留空不改。';
    };
    input.addEventListener('input', update);
    window.addEventListener('pageshow', update);
  }
})();
"""
