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
        raise ValueError("对照的线索读不出来，请重新选。")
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
        '<label>拿给谁看<select name="show_to_npc_id" aria-label="当面出示给谁">'
        '<option value="">不拿出来</option>' + recipients + '</select></label>'
        '<p class="helper">只有你和主持人看得到这次行动。</p>'
    ) if recipients else ""
    comparison = ""
    if len(known) > 1:
        choices = "".join(option(clue, preview=False) for clue in known)
        fields = "".join(
            f'<label>对照线索 {i}<select name="{field}" data-compare-clue>'
            f'<option value="">不添加</option>{choices}</select></label>'
            for i, field in enumerate(_COMPARISON_FIELDS[:len(known) - 1], start=2)
        )
        comparison = (
            '<details><summary>再拿几条线索来对照</summary>'
            f'<p class="helper">最多一起对照 {MAX_ACTION_CLUES} 条。疑点写在行动里。</p>'
            f'<div class="form-stack">{fields}</div></details>'
        )
    consent = (
        '<div data-confirm-briefing hidden><label class="checkbox-row">'
        '<input type="checkbox" name="show_comparisons" value="true" disabled>'
        '<span>以上线索一起给对方看</span></label></div>'
    ) if show and comparison else ""
    return (
        '<div data-clue-comparison class="form-stack"><label>用到哪条线索'
        '<select name="clue_id" aria-label="引用已知线索">'
        '<option value="">不用线索</option>' + options + '</select></label>'
        + show + comparison
        + '<p data-comparison-status role="status" hidden></p>'
        '<div class="surface-grid" data-comparison-preview hidden></div>'
        + consent
        + '<p class="helper" data-reference-audience>只有同一地点、也知道这条线索的队友看得到这次行动。</p></div>'
    )


def render_clue_action_reference(structured_action: dict[str, Any]) -> str:
    reference = read_clue_reference(structured_action)
    return _render_materials(reference) if reference else ""


def _render_materials(reference: ClueActionReference) -> str:
    if reference.show_to:
        return (f'<p>拿给 {escape(reference.show_to.name)} 看</p>'
                + "".join(_render_quote(item) for item in reference.materials))
    if not reference.comparison_clues:
        return _render_quote(reference)
    return (
        f'<section class="list-card"><h4>拿 {len(reference.materials)} 条线索对照</h4>'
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
    audience = f'<p class="helper">原行动能看到的人：主持人、{readers}。要让更多人看到，就只写能公开的部分。</p>' if readers else ""
    changes = []
    for quote in reference.materials:
        matches = [item for item in session.scenario.clues if item.clue_id == quote.clue_id]
        if len(matches) != 1:
            changes.append(f'<p>「{escape(quote.title)}」找不到对应的线索了，下面是当时的内容。</p>')
            continue
        current = matches[0]
        if (current.title == quote.title and current.status == quote.status
                and current.text[:QUOTE_LIMIT] == quote.text
                and (len(current.text) > QUOTE_LIMIT) == quote.text_is_excerpt
                and (not quote.text_is_excerpt or current.last_updated_at == quote.last_updated_at)):
            continue
        changes.append(
            f'<details><summary>后来改过：{escape(quote.title)} · 看现在的版本</summary>'
            f'<strong>{escape(current.title)}</strong> · {CLUE_STATUS_LABELS.get(current.status, "目前未揭示")}'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(current.text[:QUOTE_LIMIT])}</p>'
            + ('<p>这里只显示开头一段。</p>' if len(current.text) > QUOTE_LIMIT else '')
            + '<p class="helper">只有你看得到。</p></details>'
        )
    return audience + frozen + "".join(changes)


def _render_quote(reference: ClueQuote) -> str:
    return (
        '<details class="clue-action-reference"><summary>线索：'
        f'{escape(reference.title)}</summary>'
        f'<p class="helper">{CLUE_STATUS_LABELS[reference.status]}</p>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reference.text)}</blockquote>'
        + ('<p class="helper">太长，只显示开头。</p>'
           if reference.text_is_excerpt else '')
        + '</details>'
    )
