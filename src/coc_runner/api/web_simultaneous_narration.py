"""Keeper-only, stateless review of a simultaneous split-party ruling."""
from __future__ import annotations

import hmac
import secrets
from collections.abc import Mapping
from html import escape

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.scenario_resolution import collect_scenario_resolution_runtime_blockers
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
        f'href="/app/sessions/{escape(session.session_id)}/keeper/simultaneous-narration">分队同时揭晓</a> '
        f'已有 {ready}/{len(groups)} 组交齐声明。可分别写结果，一起发送，各组只看自己的部分。</p>'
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
        raise ConflictError("本局或分队已经变化。请重新打开，逐组核对，不要直接沿用旧结果。")
    intent = form.get("intent")
    if intent not in {"preview", "edit", "publish"}:
        raise ValueError("请先预览各组结果。")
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
        raise ValueError("请勿添加其他接收人或修改分队。")
    draft = SimultaneousNarration(
        operator_id=session.keeper_id, expected_state_version=session.state_version, results=tuple(rows),
    )
    if intent == "publish":
        if form.get("confirmed") != "yes":
            raise ValueError("请先明确确认所有小组的接收人和结果。")
        if not hmac.compare_digest(form.get("proof", "").encode(), _proof(session.session_id, draft).encode()):
            raise ValueError("结果与上次预览不一致，请重新核对。")
    return draft


def _hidden(key: str, value: str) -> str:
    return f'<input type="hidden" name="{key}" value="{escape(value)}">'


def _editor(group: NarrationGroup, i: int, values: Mapping[str, str]) -> str:
    fields = [
        f'<label>只发给本组的结果<textarea name="text_{i}" rows="4" maxlength="2000" required>'
        f'{escape(values.get(f"text_{i}", ""))}</textarea></label>',
    ]
    if group.outcomes:
        options = ['<option value="">只裁定行动，不确认剧情结果</option>']
        for key, title in group.outcomes.items():
            selected = " selected" if values.get(f"beat_{i}") == key else ""
            options.append(f'<option value="{escape(key)}"{selected}>{escape(title)}</option>')
        fields.append(f'<label>同时确认现场剧情结果<select name="beat_{i}">{"".join(options)}</select></label>')
    if group.needs_sharing:
        fields.append(
            f'<label class="checkbox-row"><input type="checkbox" name="share_{i}" value="yes" required>'
            '有人单独提交了声明。我已核对，以上结果可以告诉组内所有人。</label>'
        )
    return "".join(fields)


def _preview(group: NarrationGroup, i: int, result: LocalResult) -> str:
    line = '<p class="helper">只裁定行动，不确认剧情结果</p>'
    if result.beat_id:
        line = f'<p>同时确认：{escape(group.outcomes[result.beat_id])}</p>' + _hidden(f"beat_{i}", result.beat_id)
    if result.share_confirmed:
        line += _hidden(f"share_{i}", "yes") + '<p class="helper">已核对组内分享范围</p>'
    return (
        '<strong>他们会看到</strong>'
        f'<p style="white-space:pre-wrap">{escape(result.text)}</p>' + _hidden(f"text_{i}", result.text) + line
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
            tip = "已同次揭晓" if confirmed_together(session, keys) else "已分次裁定，不能补记同步"
        elif not missing:
            tip = "本次已配齐，确认发送后才计入。不会自动结案。"
        elif chosen.intersection(keys):
            tip = "还缺" + "、".join(missing) + "。现在发送将错过这个结局；可返回修改。"
        else:
            tip = "同次选择 " + " ＋ ".join(missing)
        rows.append(f"<li><strong>{escape(ending.title)}</strong> · {escape(tip)}</li>")
    return '<aside class="list-card"><h3>同步条件 · 仅守秘人</h3><ul>' + "".join(rows) + "</ul></aside>"


def render_split_review(
    session: SessionState, groups: list[NarrationGroup], values: Mapping[str, str],
    preview: SimultaneousNarration | None, *, blockers: Mapping[str, str], receipts: Mapping[str, str],
) -> str:
    if len(groups) < 2:
        return '<article class="list-card">至少两处地点各有在场的真人调查员时，才可同时揭晓。</article>'
    reasons = [blockers.get(code, "仍有待处理的流程") for code in collect_scenario_resolution_runtime_blockers(session)
               if code != "unresolved_player_turn"]
    if pending_check_source_ids(session):
        reasons.append("有声明仍待检定")
    if not all(group.ready for group in groups):
        reasons.append("请等各组成员亲自提交声明，收齐后刷新本页")
    parts = ['<form class="form-stack" method="post" autocomplete="off" '
             f'action="/app/sessions/{escape(session.session_id)}/keeper/simultaneous-narration">']
    parts.extend(_hidden(key, value) for key, value in _binding(session, groups).items())
    if reasons:
        parts.append(f'<p role="status">{"；".join(map(escape, reasons))}。暂不能同时揭晓。</p>')
    elif preview:
        parts.append('<p role="status">预览中，还没有发送。地点、原声明和剧情选项仅供 Keeper 核对。</p>')
    parts.append('<div class="field-grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr))">')
    for i, group in enumerate(groups):
        names = escape("、".join(group.members.values()))
        parts.append(
            '<article class="list-card form-stack" style="overflow-wrap:anywhere">'
            f'<div class="list-head"><h2>{escape(group.title)}</h2>'
            f'<span class="tag">{len(group.sources)}/{len(group.members)} 已提交</span></div>'
            f'<strong>只发给：{names}</strong>'
        )
        for actor, name in group.members.items():
            source = group.sources.get(actor)
            text = source.text if source else "等待本人声明"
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
                '<label class="checkbox-row"><input type="checkbox" name="confirmed" value="yes" required>'
                '我已核对每组接收人、叙事和剧情结果，确认一次写入本局历史。</label>'
                '<div class="inline-form-grid">'
                '<button class="button-button secondary" name="intent" value="edit" formnovalidate>返回修改</button>'
                '<button class="button-button" name="intent" value="publish">确认同时揭晓</button></div>'
            )
        else:
            parts.append('<button class="button-button" name="intent" value="preview">预览各组结果</button>')
    return "".join(parts) + "</form>"
