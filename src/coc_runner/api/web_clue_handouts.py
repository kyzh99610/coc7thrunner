from html import escape


def render_clue_handout(text: str | None, *, keeper_preview: bool = False) -> str:
    if not text:
        return ""
    title = "玩家资料预览（完整交付时随线索发送）" if keeper_preview else "随线索获得的资料"
    return (
        f'<details class="list-card"><summary>{title}</summary>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</p></details>'
    )
