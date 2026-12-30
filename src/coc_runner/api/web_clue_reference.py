from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.domain.clue_action_reference import (
    CLUE_STATUS_LABELS, QUOTE_LIMIT, ClueActionReference, ClueQuote, read_clue_reference,
)
from coc_runner.domain.models import MAX_ACTION_CLUES, SessionState


_COMPARISON_FIELDS = tuple(f"comparison_clue_{n}" for n in range(2, MAX_ACTION_CLUES + 1))


def comparison_clue_ids(form: Mapping[str, str], primary: str | None) -> list[str]:
    if any(name.startswith("comparison_clue") and name not in _COMPARISON_FIELDS for name in form):
        raise ValueError("对照材料栏位无效，请刷新后重新选择。")
    keys = [form[name] for name in _COMPARISON_FIELDS if form.get(name)]
    if keys and not primary:
        raise ValueError("请先选择主要线索，再添加对照材料。")
    if primary and len({primary, *keys}) != len(keys) + 1:
        raise ValueError("对照材料重复了，请选择不同的线索。")
    return keys


def render_clue_action_selector(
    clues: list[dict[str, Any]], *, npcs: Sequence[dict[str, Any]] = (),
) -> str:
    known = [clue for clue in clues if clue.get("status") in CLUE_STATUS_LABELS]
    if not known:
        return ""

    def option(clue: dict[str, Any], *, preview: bool) -> str:
        text = str(clue.get("text") or "")
        quote = text[:QUOTE_LIMIT] + ("…（节选）" if len(text) > QUOTE_LIMIT else "")
        data = f' data-quote="{escape(quote)}"' if preview else ""
        return (f'<option value="{escape(str(clue["clue_id"]))}"{data}>'
                f'{escape(str(clue["title"]))} · {CLUE_STATUS_LABELS[clue["status"]]}</option>')

    options = "".join(option(clue, preview=True) for clue in known)
    recipients = "".join(
        f'<option value="{escape(npc["npc_id"])}">{escape(npc["name"])}</option>'
        for npc in npcs if npc.get("known_to_investigators") and npc.get("present_in_scene") and npc.get("name")
    )
    show = (
        '<label>当面出示给谁？（可选）<select name="show_to_npc_id" aria-label="当面出示给谁">'
        '<option value="">不出示，只作参考</option>' + recipients + '</select></label>'
        '<p class="helper">只出示完整的本案材料。声明和答复仅你与 Keeper 可见，'
        '由 Keeper 确认对方是否看过。不会把材料分享给其他调查员。</p>'
    ) if recipients else ""
    comparison = ""
    if len(known) > 1:
        choices = "".join(option(clue, preview=False) for clue in known)
        fields = "".join(
            f'<label>对照材料 {i}<select name="{field}" data-compare-clue>'
            f'<option value="">不添加</option>{choices}</select></label>'
            for i, field in enumerate(_COMPARISON_FIELDS[:len(known) - 1], start=2)
        )
        comparison = (
            '<details><summary>再选材料，交叉核对</summary>'
            f'<p class="helper">连同主要线索，最多对照 {MAX_ACTION_CLUES} 份。请在行动里写下你想核实的疑点。</p>'
            f'<div class="form-stack">{fields}</div></details>'
        )
    consent = (
        '<div data-confirm-briefing hidden><label class="checkbox-row">'
        '<input type="checkbox" name="show_comparisons" value="true" disabled>'
        '<span>我确认一并出示以上全部材料</span></label></div>'
    ) if show and comparison else ""
    return (
        '<div data-clue-comparison class="form-stack"><label>这条行动依据哪份已知材料？（可选）'
        '<select name="clue_id" aria-label="引用已知线索">'
        '<option value="">不引用，直接描述行动</option>' + options + '</select></label>'
        + show + comparison
        + '<p data-comparison-status role="status" hidden></p>'
        '<div class="surface-grid" data-comparison-preview hidden></div>'
        + consent
        + '<p class="helper" data-reference-audience>引用会保留提交时的正文和理解状态，供 Keeper 核对；仍需自己描述行动。'
        '只有同地点且已知全部引用材料（含 NPC 对话和旧案）的成员与 Keeper 可见。'
        '不自动分享、核验或揭示线索。</p></div>'
    )


def render_clue_action_reference(structured_action: dict[str, Any]) -> str:
    reference = read_clue_reference(structured_action)
    return _render_materials(reference) if reference else ""


def _render_materials(reference: ClueActionReference) -> str:
    if reference.show_to:
        return (f'<p>拟当面出示给 {escape(reference.show_to.name)} · 是否看过以 Keeper 回应为准。</p>'
                + "".join(_render_quote(item) for item in reference.materials))
    if not reference.comparison_clues:
        return _render_quote(reference)
    return (
        f'<section class="list-card"><h4>交叉核对 · {len(reference.materials)} 份本案材料</h4>'
        '<p>以下是调查员提出的对照，不表示内容相符或已证实。</p>'
        + "".join(_render_quote(quote) for quote in reference.materials) + '</section>'
    )


def render_keeper_clue_review(action: dict[str, Any], session: SessionState | None) -> str:
    reference = read_clue_reference(action)
    if reference is None:
        return ""
    frozen = _render_materials(reference)
    if session is None:
        return frozen
    recipients = set(action.get("visible_to") or [])
    readers = "、".join(escape(p.display_name) for p in session.participants if p.actor_id in recipients)
    audience = f'<p class="helper">原声明可见：主持人、{readers}。扩大范围时只转述可公开的结果。</p>' if readers else ""
    changes = []
    for quote in reference.materials:
        matches = [item for item in session.scenario.clues if item.clue_id == quote.clue_id]
        if len(matches) != 1:
            changes.append(f'<p>「{escape(quote.title)}」现已无法唯一匹配，只保留提交时的记录。</p>')
            continue
        current = matches[0]
        if (current.title == quote.title and current.status == quote.status
                and current.text[:QUOTE_LIMIT] == quote.text
                and (len(current.text) > QUOTE_LIMIT) == quote.text_is_excerpt
                and (not quote.text_is_excerpt or current.last_updated_at == quote.last_updated_at)):
            continue
        changes.append(
            f'<details><summary>提交后有变动：{escape(quote.title)} · 核对当前版本</summary>'
            f'<strong>{escape(current.title)}</strong> · {CLUE_STATUS_LABELS.get(current.status, "目前未揭示")}'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(current.text[:QUOTE_LIMIT])}</p>'
            + ('<p>仅显示当前正文的前段节选。</p>' if len(current.text) > QUOTE_LIMIT else '')
            + '<p class="helper">仅供主持人核对，未改写原声明，也没有把当前版本发给玩家。</p></details>'
        )
    return audience + frozen + "".join(changes)


def _render_quote(reference: ClueQuote) -> str:
    return (
        '<details class="clue-action-reference"><summary>引用线索（提交时记录；不等同已核验） · '
        f'{escape(reference.title)}</summary>'
        f'<p class="helper">{CLUE_STATUS_LABELS[reference.status]} · '
        f'材料更新时间：{escape(reference.last_updated_at.isoformat())}</p>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reference.text)}</blockquote>'
        + ('<p class="helper">正文过长，此处保留提交时的前段节选；不推断未包含的内容。</p>'
           if reference.text_is_excerpt else '')
        + '<p class="helper">这是声明提交时的引用，不随材料更正而改写；不代表 Keeper 已裁定行动成功。</p></details>'
    )


CLUE_COMPARISON_SCRIPT = r"""
(() => {
  function refresh(panel) {
    if (!panel) return;
    const primary = panel.querySelector('select[name="clue_id"]');
    const fields = [primary, ...panel.querySelectorAll("[data-compare-clue]")];
    const status = panel.querySelector("[data-comparison-status]");
    const preview = panel.querySelector("[data-comparison-preview]");
    const picked = fields.filter(field => field.value);
    const keys = new Set(picked.map(field => field.value));
    const recipient = panel.querySelector('[name="show_to_npc_id"]');
    const showing = recipient?.value;
    const favor = primary.form?.elements.namedItem("favor_to_npc_id")?.value;
    const privacy = primary.form?.elements.namedItem("private_action");
    if (privacy instanceof HTMLInputElement) {
      // Never silently make drafted text public again if the recipient is cleared.
      if (showing || favor) privacy.checked = true;
      privacy.disabled = Boolean(showing || favor);
    }
    panel.querySelector("[data-reference-audience]").hidden = Boolean(showing || favor);
    const error = showing && !primary.value ? "出示时请先选择主要线索。" :
      favor && primary.value && showing !== favor ? "请把材料当面出示给同一位受托人，或移除材料。" :
      picked.length && !primary.value ? "请先选择主要线索。" :
      keys.size !== picked.length ? "材料重复了，请展开交叉核对，选择不同的线索。" : "";
    primary.setCustomValidity(error);
    const consent = panel.querySelector("[data-confirm-briefing]");
    if (consent) {
      const checkbox = consent.querySelector("input");
      const needed = Boolean(showing && !error && picked.length > 1);
      consent.hidden = checkbox.disabled = !needed;
      checkbox.required = needed;
      checkbox.checked = false;
      if (needed) consent.querySelector("span").textContent =
        "我确认将以上 " + picked.length + " 份材料一并出示给" + recipient.selectedOptions[0].textContent;
    }
    status.hidden = !error && picked.length === 0;
    status.textContent = error || (showing ? "仅你与 Keeper 可见。下方是拟出示的材料，请核对。" :
      "本次引用 " + picked.length + " 份本案材料，尚未提交。");
    preview.replaceChildren();
    preview.hidden = !keys.size;
    const options = new Map(Array.from(primary.options, option => [option.value, option]));
    for (const key of keys) {
      const option = options.get(key);
      const card = document.createElement("article");
      card.className = "list-card";
      const name = document.createElement("strong");
      name.textContent = option.textContent;
      const text = document.createElement("p");
      text.style.cssText = "white-space:pre-wrap;overflow-wrap:anywhere;max-height:15rem;overflow:auto";
      text.textContent = option.dataset.quote;
      card.append(name, text);
      preview.append(card);
    }
  }
  document.addEventListener("change", event => {
    if (event.target.name === "favor_to_npc_id") refresh(event.target.form?.querySelector("[data-clue-comparison]"));
    if (event.target instanceof HTMLSelectElement) refresh(event.target.closest("[data-clue-comparison]"));
  });
  document.addEventListener("reset", event => {
    const panel = event.target.querySelector("[data-clue-comparison]");
    if (panel) queueMicrotask(() => refresh(panel));
  });
  window.addEventListener("pageshow", () => refresh(document.querySelector("[data-clue-comparison]")));
})();
"""
