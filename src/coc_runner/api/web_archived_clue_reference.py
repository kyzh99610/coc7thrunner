from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.archived_clue_reference import archived_clue_source, archived_clue_reference_payload
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS


def render_archived_clue_selector(
    history: list[dict[str, Any]], *, archive_href: str, selected_key: str | None = None,
) -> str:
    sources = {}
    for memory in history:
        for clue in memory.get("known_clues") or []:
            reference = archived_clue_source(memory, clue)
            if reference is not None:
                sources[reference.reference_key] = reference
    if not sources:
        return '<p class="helper">所选往期材料不在你的档案中；未选择或提交任何引用。</p>' if selected_key else ''
    recent = list(reversed(list(sources)))[0:24]
    if selected_key in sources and selected_key not in recent:
        recent.insert(0, selected_key)
    options = "".join(
        f'<option value="{key}"{" selected" if key == selected_key else ""}>'
        f'{escape(sources[key].source_scenario_title)} · {escape(sources[key].title)} · '
        f'{CLUE_STATUS_LABELS.get(sources[key].status, "旧档案未记理解状态")}</option>' for key in recent
    )
    return (
        '<label>这条行动是否依据旧案材料？（可选）'
        f'<select name="archived_clue_key" aria-label="引用往期线索"{" data-live-retain=\"true\"" if selected_key in sources else ""}>'
        f'<option value=""{" selected" if selected_key not in sources else ""}>不引用旧案材料</option>{options}</select></label>'
        + ('<p class="helper">所选往期材料不在你的档案中，请重新选择；未提交任何引用。</p>'
           if selected_key is not None and selected_key not in sources else '')
        + '<p class="helper">列出最近的 24 份及本次选择的材料。'
        f'<a href="{escape(archive_href, quote=True)}">查找全部往期案件并选择原文</a>。请先选材料，再填写行动文字。'
        '提交只保留旧案副本，不把它登记为本案线索；只向持有同一版本的同地点成员与 Keeper 展示。'
        '旧档案只有摘要或未记理解状态时，不会补读前案或推断已经核验。</p>'
    )


def render_archived_clue_reference(structured_action: dict[str, Any]) -> str:
    payload = archived_clue_reference_payload(structured_action)
    if not payload:
        return ""
    reference = payload["archived_clue_reference"]
    status_label = CLUE_STATUS_LABELS.get(reference["status"], "旧档案未记录理解状态，不推断已经核验")
    return (
        '<details class="archived-clue-action-reference"><summary>引用往期线索（归档副本，不等同本案事实） · '
        f'{escape(reference["title"])}</summary><p class="helper">来自：{escape(reference["source_scenario_title"])} · '
        f'归档于 {escape(reference["archived_at"])} · {status_label}</p>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reference["text"])}</blockquote>'
        + ('<p class="helper">旧档案仅保存摘要；不是完整原文，不补写省略内容。</p>' if reference["summary_only"] else '')
        + ('<p class="helper">材料过长，此处是提交时归档原文的前段节选。</p>' if reference["text_is_excerpt"] else '')
        + '<p class="helper">保留声明提交时引用的归档版本；不会自动分享、揭示本案线索或裁定行动成功。</p></details>'
    )
