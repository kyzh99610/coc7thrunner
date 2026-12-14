from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from typing import Any
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.api.web_narration_tracks import MAX_TRACK_FIELDS, TRACK_FIELDS


_SOURCE_PREFIX = "resolve_player_action__"
_TEXT_FIELDS = {
    "narration_text": 8192,
    "beat_outcome_override_reason": 2048,
    "beat_report_note": 2048,
    "npc_outcome_stance": 512,
    "track_reason": 1024,
}
_FORM_FIELDS = {
    *_TEXT_FIELDS, "operator_id", "expected_state_version", "visibility_scope",
    "recipient_actor_id", "narration_confirmed", "audience_expansion_confirmed",
    "confirmed_beat_id", "beat_outcome_confirmed", "beat_outcome_override_confirmed",
    "beat_report_receiver", "beat_report_confirmed",
    "npc_outcome_id", "npc_outcome_present", "npc_outcome_confirmed", "npc_introduction_only",
}
_VALIDATION_MESSAGES = {
    "keeper narration text must not be blank": "请填写裁定正文。",
    "keeper narration source action IDs must be 1-120 characters": "来源声明无效，请从当前待裁定区重新选择。",
    "keeper narration source action IDs must be unique": "不能重复选择同一条来源声明。",
    "unsupported keeper narration audience": "请选择有效的叙事可见范围。",
    "group narration must not also name a private recipient": "小组叙事不能同时填写单人私语目标。",
    "group narration requires 2-4 unique investigators": "小组叙事至少选择 2 名、最多 4 名不同调查员。",
    "invalid group narration recipient": "小组接收者无效，请从当前调查员中重新选择。",
    "only group narration may specify multiple recipients": "只有小组叙事可以勾选小组接收者。",
    "private keeper narration requires one recipient": "单人私语必须选择一名目标调查员。",
    "private keeper narration may resolve at most one player action": "单人私语只能裁定一条来源声明。",
    "public or Keeper-only narration must not name a recipient": "公开或仅 Keeper 叙事不应填写单人私语目标。",
    "Keeper-only narration must not resolve player actions": "仅 Keeper 记录不能关闭调查员声明，请重新核对来源与可见范围。",
}


def keeper_narration_validation_message(exc: ValidationError) -> str:
    labels = {
        "narration_text": "裁定正文", "npc_outcome": "NPC 结果", "stance": "NPC 状态文字",
        "beat_outcome_override_reason": "剧情结果例外说明", "visibility_scope": "叙事可见范围",
        "recipient_actor_id": "私语目标", "recipient_actor_ids": "小组接收者",
        "receiver_actor_id": "回报接收者", "keeper_note": "回报核实经过", "keeper_reason": "计量登记原因",
        "source_player_action_ids": "来源声明", "operator_id": "主持人身份",
    }
    messages: list[str] = []
    # Never echo the submitted dict, internal model name, or validation-library URL.
    for error in exc.errors(include_input=False, include_url=False):
        path = error.get("loc") or ()
        label = labels.get(str(path[-1]), "裁定填写内容") if path else "裁定填写内容"
        kind = error["type"]
        if kind == "value_error":
            message = error["msg"].removeprefix("Value error, ")
            message = _VALIDATION_MESSAGES.get(message, message)
        elif path == ("expected_state_version",):
            message = "页面版本无效，请重新打开最新主持台并核对选择。"
        elif kind == "string_too_long":
            message = f"{label}不能超过 {error['ctx']['max_length']} 字。"
        elif kind == "string_too_short":
            message = f"请填写{label}。"
        else:
            message = f"请重新核对{label}。"
        if message not in messages:
            messages.append(message)
    return "；".join(messages) or "请重新核对裁定填写内容。"


async def read_keeper_narration_form(request: Request) -> dict[str, str]:
    """Bound the failed-form echo and reject ambiguous duplicate selections."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise ValueError("请使用 Keeper 叙事表单提交文字；未执行裁定。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 65536:
            raise ValueError("输入超出副本保留上限，未执行裁定；请返回原页面检查文字。")
        body.extend(chunk)
    try:
        pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, errors="strict",
                         max_num_fields=48 + MAX_TRACK_FIELDS)
        track_fields = sum(key.startswith(TRACK_FIELDS) for key, _ in pairs)
        if track_fields > MAX_TRACK_FIELDS or len(pairs) - track_fields > 48:
            raise ValueError("too many fields")
    except (ValueError, UnicodeError) as exc:
        raise ValueError("表单编码或字段数量无效，未执行裁定；请返回原页面检查文字。") from exc
    form: dict[str, str] = {}
    for key, value in pairs:
        if key in form:
            raise ValueError("表单存在重复字段，无法确定原选择；未执行裁定。请返回原页面检查文字。")
        if (
            len(key) > 256 or len(value) > _TEXT_FIELDS.get(key, 256)
            or not (key in _FORM_FIELDS or key.startswith((_SOURCE_PREFIX, "narration_recipient__", *TRACK_FIELDS)))
        ):
            raise ValueError("输入超出副本保留上限或包含未知字段，未执行裁定；请返回原页面检查文字。")
        form[key] = value
    return form


@dataclass(frozen=True, slots=True)
class KeeperNarrationWorkingCopy:
    """Ephemeral Keeper text, never a saved draft or a repeatable command."""

    narration_text: str
    beat_outcome_override_reason: str
    npc_outcome_stance: str
    source_ids: tuple[str, ...]
    beat_report_note: str = ""
    track_reason: str = ""

    @classmethod
    def from_form(cls, form: Mapping[str, str]) -> KeeperNarrationWorkingCopy | None:
        if not any(form.get(name) for name in _TEXT_FIELDS):
            return None
        return cls(
            narration_text=form.get("narration_text", ""),
            beat_outcome_override_reason=form.get("beat_outcome_override_reason", ""),
            npc_outcome_stance=form.get("npc_outcome_stance", ""),
            beat_report_note=form.get("beat_report_note", ""),
            track_reason=form.get("track_reason", ""),
            source_ids=tuple(key.removeprefix(_SOURCE_PREFIX) for key, value in form.items()
                             if key.startswith(_SOURCE_PREFIX) and value == "true"),
        )


def render_keeper_narration_working_copy(
    copy: KeeperNarrationWorkingCopy | None, *, snapshot: Mapping[str, Any],
) -> str:
    if copy is None:
        return ""
    turn = snapshot.get("player_turn_status") or {}
    pending = {str(action["action_id"]): action for action in turn.get("pending_actions", [])}
    blocked = set(turn.get("pending_draft_source_ids", []))
    available = snapshot.get("status") in {"active", "paused"} and all(
        source_id in pending and source_id not in blocked for source_id in copy.source_ids
    )
    names = {actor["actor_id"]: actor["display_name"] for actor in snapshot.get("participants", [])}
    references = []
    for source_id in copy.source_ids:
        action = pending.get(source_id)
        label = (
            f"{names.get(action['actor_id'], action['actor_id'])}：{action.get('text', '')[:220]}"
            if action else "原声明已不在待裁定区；不可套用到其他声明。"
        )
        references.append(f"<li>{escape(label)}</li>")
    reference_html = "<ul>" + "".join(references) + "</ul>" if references else "<p>原提交未选择调查员声明。</p>"
    fields = "".join(
        f'<label>{label}<textarea rows="{rows}" readonly data-narration-copy-field="{name}">\n'
        f'{escape(getattr(copy, name))}</textarea></label>'
        for name, label, rows in (
            ("narration_text", "未提交的裁定正文", 6),
            ("beat_outcome_override_reason", "未提交的剧情结果例外说明", 3),
            ("beat_report_note", "未提交的回报核实经过（仅 Keeper）", 3),
            ("track_reason", "未提交的计量登记原因（仅主持人）", 2),
            ("npc_outcome_stance", "未提交的 NPC 状态文字", 2),
        )
        if getattr(copy, name)
    )
    restore = (
        '<button type="button" class="button-button secondary" data-narration-copy-restore>仅填回文字，重新核对选择</button>'
        if available else ""
    )
    if not available:
        message = "会话已结束，或原声明已裁定、撤回、已有待审草稿。副本仅供复制参考，不能直接套用到其他声明。"
    elif copy.source_ids:
        message = "原声明仍在待裁定区。可以填回文字，再重新选择来源、接收者、NPC 和剧情结果。"
    else:
        message = "这是未关联声明的独立叙事。可以填回文字，重新核对当前场景、可见范围及其他选择。"
    return f"""
    <section id="keeper-narration-working-copy" class="surface" data-narration-copy>
      <h2>未提交的裁定文字已保留</h2>
      <p>{message}</p>
      <p class="helper">仅在当前 Keeper 页面保留，未写入历史、存档或行为记忆；刷新或关闭会丢失。不会自动重试。</p>
      <details><summary>原来源参考（不自动勾选）</summary>{reference_html}</details>
      {fields}
      <div class="toolbar">{restore}
        <button type="button" class="button-button ghost" data-narration-copy-discard>不再保留这份裁定副本</button>
      </div>
      <p class="helper" data-narration-copy-status role="status" aria-live="polite"></p>
      <noscript>可手动复制文字；来源、可见范围与所有确认都需重新选择。副本未保存，不会自动提交。</noscript>
    </section>
    """


KEEPER_NARRATION_COPY_SCRIPT = r"""
(() => {
  const copy = document.querySelector('[data-narration-copy]');
  if (!copy) return;
  const form = document.querySelector('#keeper-manual-narration form');
  const output = copy.querySelector('[data-narration-copy-status]');
  const fields = Array.from(copy.querySelectorAll('[data-narration-copy-field]'));
  let adopted = false, leaving = false;
  const pending = () => !copy.hidden;
  const block = event => { event.preventDefault(); event.stopImmediatePropagation(); };
  copy.querySelector('[data-narration-copy-restore]')?.addEventListener('click', () => {
    if (!form) return;
    if (fields.some(source => {
      const target = form.elements.namedItem(source.dataset.narrationCopyField);
      return !target || (target.value && target.value !== source.value);
    })) {
      output.textContent = '表单已变化或已有不同文字，未覆盖。请按当前表单手动复制所需文字。';
      return;
    }
    // Carry prose only: never revive recipients, source selections, or approval.
    for (const input of form.elements) {
      if (input.type === 'checkbox' || input.type === 'radio') input.checked = false;
      if (input.name?.startsWith('track_delta__')) {
        input.value = '';
        input.dispatchEvent(new Event('input'));
      }
      if (input.tagName === 'SELECT') input.value = '';
    }
    for (const source of fields) form.elements.namedItem(source.dataset.narrationCopyField).value = source.value;
    adopted = true;
    output.textContent = '已填回文字，尚未提交。请重新核对当前场景，选择来源与可见范围，并重新确认；NPC 和剧情结果不会自动采用。';
    window.CocKeeperTools?.reveal(form);
    form.scrollIntoView({block: 'center', behavior: 'smooth'});
    form.elements.namedItem('narration_text').focus();
  });
  copy.querySelector('[data-narration-copy-discard]')?.addEventListener('click', () => {
    copy.replaceChildren(); copy.hidden = true;
  });
  document.addEventListener('submit', event => {
    if (event.defaultPrevented || String(event.target.method).toLowerCase() !== 'post') return;
    if (pending() && (event.target !== form || !adopted)) {
      block(event);
      output.textContent = '还有未提交的裁定副本。请先填回并核对，或明确放弃副本，再执行这项操作。';
      copy.scrollIntoView({block: 'center'});
      return;
    }
    leaving = true;
    queueMicrotask(() => { if (event.defaultPrevented) leaving = false; });
  }, true);
  window.addEventListener('beforeunload', event => {
    if (!leaving && pending()) { event.preventDefault(); event.returnValue = ''; }
  });
  window.addEventListener('pageshow', () => { leaving = false; });
})();
"""
