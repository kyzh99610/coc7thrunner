"""Keeper-only, stateless review of a simultaneous split-party ruling."""
from __future__ import annotations

import hmac
import secrets
from collections.abc import Mapping
from html import escape

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.scenario_resolution import blocker_label, collect_scenario_resolution_runtime_blockers
from coc_runner.application.source_check_workflow import pending_check_source_ids
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.joint_resolution import confirmed_together
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.scenario_beat_outcome import keeper_confirmed_beat_ids
from coc_runner.domain.simultaneous_narration import (
    LocalResult, NarrationGroup, SimultaneousNarration, narration_groups,
)

_PREVIEW_KEY = secrets.token_bytes(32)


def split_link(session: SessionState) -> str:
    if not session.investigator_scenes or session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        return ""
    groups = narration_groups(session, inspect_player_turn(session).source_actions)
    if len(groups) < 2:
        return ""
    ready = sum(group.ready for group in groups)
    return (
        '<p class="helper"><a class="button-link secondary" '
        f'href="/app/sessions/{escape(session.session_id)}/keeper/simultaneous-narration">分头同时揭晓</a> '
        f'{ready}/{len(groups)} 组写好了行动。各组的结果一起发，每组只看到自己的。</p>'
    )


def _binding(session: SessionState, groups: list[NarrationGroup]) -> dict[str, str]:
    values = {"expected_state_version": str(session.state_version), "operator_id": session.keeper_id}
    for i, group in enumerate(groups):
        values[f"scene_{i}"] = group.scene_id
        values.update({f"source_{i}_{j}": source for j, source in enumerate(group.source_ids)})
    return values


def _proof(session_id: str, draft: SimultaneousNarration) -> str:
    # A confirmation is for the exact preview, not for edits or a different table.
    content = session_id + "\0" + draft.model_dump_json()
    return hmac.digest(_PREVIEW_KEY, content.encode(), "sha256").hex()


def read_split_review(
    session: SessionState, groups: list[NarrationGroup], form: Mapping[str, str],
) -> SimultaneousNarration:
    binding = _binding(session, groups)
    if any(form.get(key) != value for key, value in binding.items()):
        raise ConflictError("队伍的情况变了，请重新打开再写一次。")
    intent = form.get("intent")
    if intent not in {"preview", "edit", "publish"}:
        raise ValueError("请先看一遍各组的结果。")
    allowed = {*binding, "intent"}
    if intent != "preview":
        allowed.update(("proof", "confirmed"))
    rows = []
    for i, group in enumerate(groups):
        allowed.add(f"text_{i}")
        if group.outcomes:
            allowed.add(f"beat_{i}")
        if group.needs_sharing:
            allowed.add(f"share_{i}")
        rows.append(LocalResult(
            scene_id=group.scene_id, source_ids=group.source_ids,
            text=form.get(f"text_{i}", "").replace("\r\n", "\n").replace("\r", "\n"),
            beat_id=form.get(f"beat_{i}") or None, share_confirmed=form.get(f"share_{i}") == "yes",
        ))
    if form.keys() - allowed:
        raise ValueError("分队和接收的人不能改。")
    draft = SimultaneousNarration(
        operator_id=session.keeper_id, expected_state_version=session.state_version, results=tuple(rows),
    )
    if intent == "publish":
        if form.get("confirmed") != "yes":
            raise ValueError("请先看过每组的人和结果。")
        if not hmac.compare_digest(form.get("proof", "").encode(), _proof(session.session_id, draft).encode()):
            raise ValueError("内容和预览时不一样了，请再看一遍。")
    return draft


def _hidden(key: str, value: str) -> str:
    return f'<input type="hidden" name="{key}" value="{escape(value)}">'


def _editor(group: NarrationGroup, i: int, values: Mapping[str, str]) -> str:
    fields = [
        f'<label>结果是什么<textarea name="text_{i}" rows="4" maxlength="2000" required>'
        f'{escape(values.get(f"text_{i}", ""))}</textarea></label>',
    ]
    if group.outcomes:
        options = ['<option value="">没有，只发叙述</option>']
        for key, title in group.outcomes.items():
            selected = " selected" if values.get(f"beat_{i}") == key else ""
            options.append(f'<option value="{escape(key)}"{selected}>{escape(title)}</option>')
        fields.append(f'<label>哪件大事做成了<select name="beat_{i}">{"".join(options)}</select></label>')
    if group.needs_sharing:
        fields.append(
            f'<label class="checkbox-row"><input type="checkbox" name="share_{i}" value="yes" required>有人是私下写的行动。这个结果让全组都知道</label>'
        )
    return "".join(fields)


def _preview(group: NarrationGroup, i: int, result: LocalResult) -> str:
    line = ""
    if result.beat_id:
        line = f'<p>做成了：{escape(group.outcomes[result.beat_id])}</p>' + _hidden(f"beat_{i}", result.beat_id)
    if result.share_confirmed:
        line += _hidden(f"share_{i}", "yes")
    return (
        '<strong>他们会看到</strong>'
        f'<p class="preserve-lines">{escape(result.text)}</p>' + _hidden(f"text_{i}", result.text) + line
    )


def _synchronized_endings(session: SessionState, preview: SimultaneousNarration | None) -> str:
    endings = [c for c in session.scenario.conclusions if c.simultaneous_beat_ids]
    if not endings:
        return ""
    chosen = {r.beat_id for r in preview.results} if preview else set()
    completed = keeper_confirmed_beat_ids(session)
    sites = {s.scene_id: s.title for s in session.scenario.scenes}
    labels = {b.beat_id: f"{sites[b.keeper_outcome.scene_id]}：{b.title}"
              for b in session.scenario.beats if b.keeper_outcome and b.keeper_outcome.requires_scene_player_declarations}
    rows = []
    for ending in endings:
        keys = ending.simultaneous_beat_ids
        missing = [labels[key] for key in keys if key not in chosen]
        if completed.intersection(keys):
            tip = "已经同时揭晓了" if confirmed_together(session, keys) else "已经分开处理过，来不及了"
        elif not missing:
            tip = "都写好了，发送之后才算。"
        elif chosen.intersection(keys):
            tip = "还缺" + "、".join(missing) + "。现在就发，会错过这个结局。"
        else:
            tip = "要一起选：" + "、".join(missing)
        rows.append(f"<li><strong>{escape(ending.title)}</strong> · {escape(tip)}</li>")
    return ('<aside class="keeper-only"><strong>要一起揭晓才能走到的结局</strong><ul class="meta-list">'
            + "".join(rows) + "</ul></aside>")


def render_split_review(
    session: SessionState, groups: list[NarrationGroup], values: Mapping[str, str],
    preview: SimultaneousNarration | None, *, receipts: Mapping[str, str],
) -> str:
    if len(groups) < 2:
        return '<p class="empty">大家分头去了不同的地方，才用得上这一页。</p>'
    reasons = [blocker_label(code) for code in collect_scenario_resolution_runtime_blockers(session)
               if code != "unresolved_player_turn"]
    if pending_check_source_ids(session):
        reasons.append("有行动还没掷骰")
    listed = {source for group in groups for source in group.source_ids}
    if any(action.action_id not in listed for action in inspect_player_turn(session).source_actions):
        reasons.append("还有别的行动或检定没给结果，先回主持台处理")
    if not all(group.ready for group in groups):
        reasons.append("有人还没写行动")
    parts = ['<form class="form-stack" method="post" autocomplete="off" '
             f'action="/app/sessions/{escape(session.session_id)}/keeper/simultaneous-narration">']
    parts.extend(_hidden(key, value) for key, value in _binding(session, groups).items())
    if reasons:
        parts.append('<div class="notice warn" role="status"><strong>现在还不能一起揭晓</strong><ul class="meta-list">'
                     + "".join(f"<li>{escape(reason)}</li>" for reason in reasons) + "</ul></div>")
    elif preview:
        parts.append('<p class="notice" role="status">这是预览，还没有发。</p>')
    parts.append('<div class="field-grid wide">')
    for i, group in enumerate(groups):
        names = escape("、".join(group.members.values()))
        parts.append(
            '<article class="surface form-stack">'
            f'<div class="list-head"><h2>{escape(group.title)}</h2>'
            f'<span class="tag{" success" if group.ready else ""}">{len(group.sources)}/{len(group.members)} 写好了</span></div>'
            f'<p class="helper">只发给{names}</p>'
        )
        for actor, name in group.members.items():
            source = group.sources.get(actor)
            text = source.text if source else "等他写行动"
            check = receipts.get(source.action_id) if source else None
            parts.append(f'<p><b>{escape(name)}</b>：{escape(text)}</p>')
            if check:
                parts.append(f'<p class="helper">{escape(check)}</p>')
        if not reasons:
            parts.append(_preview(group, i, preview.results[i]) if preview else _editor(group, i, values))
        parts.append('</article>')
    parts.append('</div>')
    parts.append(_synchronized_endings(session, preview))
    if not reasons:
        if preview:
            parts.append(_hidden("proof", _proof(session.session_id, preview)))
            parts.append(
                '<input type="hidden" name="confirmed" value="true" />'
                '<div class="toolbar"><button class="button-button" name="intent" value="publish">一起揭晓</button>'
                '<button class="button-button ghost" name="intent" value="edit" formnovalidate>再改改</button></div>'
            )
        else:
            parts.append('<button class="button-button" name="intent" value="preview">先看一遍</button>')
    return "".join(parts) + "</form>"
