"""One line across the table: a question to the Keeper, a word to the others. Never anybody's turn."""
from __future__ import annotations

from html import escape

from coc_runner.api.web_navigation import session_path


def render_table_talk(session_id: str, *, viewer_id: str | None = None, operator_id: str = "") -> str:
    where = ("keeper",) if viewer_id is None else ("investigator", viewer_id)
    example = "例如：今天先到船厂为止" if viewer_id is None else "例如：这里一共几层？我能补个侦查吗？"
    only = "" if viewer_id is None else (
        '<label class="checkbox-line"><input type="checkbox" name="private" value="true" /><span>只问主持人</span></label>')
    hidden = f'<input type="hidden" name="operator_id" value="{escape(operator_id, quote=True)}">' if viewer_id is None else ""
    return (f'<form id="table-talk" class="table-talk" method="post" action="{session_path(session_id, *where, "talk")}">{hidden}'
            '<label>桌边说一句<input name="text" maxlength="300" required autocomplete="off" '
            f'placeholder="{example}"></label><div class="toolbar"><button class="button-button secondary" type="submit">说</button>{only}</div>'
            '<p class="helper">不算行动，随时能说。</p></form>')


def render_rethink(session_id: str, viewer_id: str) -> str:
    return (f'<form id="investigator-rethink" class="toolbar" method="post" action="{session_path(session_id, "investigator", viewer_id, "rethink")}">'
            '<span class="helper">听着太难？骰子还没掷，可以</span><button class="button-button ghost" type="submit">换个做法</button></form>')
