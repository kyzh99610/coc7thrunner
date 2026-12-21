from html import escape
from typing import Any

from coc_runner.domain.scenario_authoring import HandoutInsert
from coc_runner.domain.scenario_authoring_limits import INSERT_FIELDS


def parse_insert(row: dict[str, Any], number: int) -> dict[str, Any] | None:
    data = {key.removeprefix("insert_"): row.pop(key) for key in INSERT_FIELDS}
    if not any(data.values()):
        return None
    if not data["text"] or not data["title"]:
        raise ValueError(f"线索 {number} 的附页请同时填写标题与内容。")
    required = data.pop("requires_clue")
    day, time = data.pop("day"), data.pop("time")
    if required:
        if not required.isdecimal() or len(required) > INSERT_FIELDS["insert_requires_clue"]:
            raise ValueError(f"线索 {number} 的附页请填写一条线索编号。")
        data["requires_clue"] = int(required)
    if day or time or data["revised_text"]:
        if not day.isdecimal() or len(day) > 4 or not time or not data["revised_text"]:
            raise ValueError(f"线索 {number} 的附页换版请写齐第几日、时刻与新版内容。")
        data["revised_from"] = {"day": int(day), "time": time}
    return data


def insert_fields(page: HandoutInsert | None) -> dict[str, str]:
    if not page:
        return {}
    return {
        "insert_title": page.title, "insert_text": page.text,
        "insert_requires_clue": str(page.requires_clue or ""),
        "insert_day": str(page.revised_from.day) if page.revised_from else "",
        "insert_time": page.revised_from.time if page.revised_from else "",
        "insert_revised_text": page.revised_text,
    }


def render_insert_preview(page: HandoutInsert | None) -> str:
    if not page:
        return ""
    required = f"另需完整掌握线索 {page.requires_clue}。" if page.requires_clue else ""
    revision = (f'<p>自{page.revised_from.label(None)}（含）起改发：</p>'
                f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page.revised_text)}</p>'
                if page.revised_from else "")
    return (f'<details class="list-card"><summary>单独交付的附页 · {escape(page.title)}</summary>'
            f'<p>{required}仅在主持台按人确认交付。分享正文不附送。</p>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page.text)}</p>{revision}</details>')


def render_received_inserts(inserts: dict[str, str], clues: list[dict[str, Any]]) -> str:
    cards = []
    for clue in clues:
        if not (page := inserts.get(clue["clue_id"])):
            continue
        cards.append(f'<article class="list-card"><h3>{escape(clue["title"])}</h3>'
                     f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page)}</p></article>')
    if not cards:
        return ""
    return ('<section class="surface" id="investigator-inserts" tabindex="-1"><h2>我收到的附页</h2>'
            '<p>这是守秘人当面交给你的版本。分享线索不会转发这些附页。</p>'
            + "".join(cards) + '</section>')


def render_clue_handout(text: str | None, *, keeper_preview: bool = False) -> str:
    if not text:
        return ""
    title = "玩家资料预览（完整交付时随线索发送）" if keeper_preview else "随线索获得的资料"
    return (
        f'<details class="list-card"><summary>{title}</summary>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</p></details>'
    )
