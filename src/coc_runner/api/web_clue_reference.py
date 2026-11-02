from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS, ClueActionReference, clue_reference_payload


def render_clue_action_selector(clues: list[dict[str, Any]]) -> str:
    options = "".join(
        f'<option value="{escape(str(clue["clue_id"]), quote=True)}">'
        f'{escape(str(clue["title"]))} · {CLUE_STATUS_LABELS[clue["status"]]}</option>'
        for clue in clues if clue.get("status") in CLUE_STATUS_LABELS
    )
    if not options:
        return ""
    return (
        '<label>这条行动依据哪份已知材料？（可选）'
        '<select name="clue_id" aria-label="引用已知线索">'
        '<option value="">不引用，直接描述行动</option>' + options + '</select></label>'
        '<p class="helper">引用会保留提交时的正文和理解状态，供 Keeper 核对；仍需自己描述行动。'
        '只向已知这份材料的同地点成员与 Keeper 展示，不自动分享、核验或揭示线索。'
        '同时引用 NPC 对话时，只有两份材料都知情的成员可见。</p>'
    )


def render_clue_action_reference(structured_action: dict[str, Any]) -> str:
    payload = clue_reference_payload(structured_action)
    if not payload:
        return ""
    reference = ClueActionReference.model_validate(payload["clue_reference"])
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
