from __future__ import annotations

from datetime import datetime
from html import escape
from urllib.parse import quote

from coc_runner.api.web_timed_plot import event_recorded_time_label
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS
from coc_runner.domain.session_record import RecordEntry, SessionRecord


def _time(value: datetime) -> str:
    """The file is saved on the Keeper's own computer, so its clock is the right one."""
    return value.astimezone().strftime("%Y-%m-%d %H:%M")


def record_notice(record: SessionRecord) -> str:
    return (
        "全桌都可以看。"
        if record.audience == "public" else
        "里面有只有你或部分队友知道的事，别直接发给全桌。"
    )


def _entry_references(entry: RecordEntry) -> list[tuple[str, list[str]]]:
    blocks: list[tuple[str, list[str]]] = []
    for clue in entry.clue_reference.materials if entry.clue_reference else ():
        lines = [clue.title, f"{CLUE_STATUS_LABELS[clue.status]} · {_time(clue.last_updated_at)}", clue.text]
        if clue.text_is_excerpt:
            lines.append("正文较长，这里只有开头。")
        blocks.append(("用到的线索", lines))
    if archive := entry.archived_clue_reference:
        lines = [archive.title, f"来自：{archive.source_scenario_title} · {_time(archive.archived_at)}",
                 CLUE_STATUS_LABELS.get(archive.status, "已发现"), archive.text]
        if archive.summary_only:
            lines.append("只保存了摘要。")
        if archive.text_is_excerpt:
            lines.append("原文较长，这里只有开头。")
        blocks.append(("用到的往期线索", lines))
    if npc := entry.npc_conversation_reference:
        lines = [f"{npc.npc_name} · {npc.kind} · {npc.status}", _time(npc.created_at), npc.text]
        if npc.relayed_by:
            lines.append(f"{npc.relayed_by} 转述")
        lines.extend(f"当时跟进：{note}" for note in npc.follow_up_notes)
        blocks.append(("提到的对话", lines))
    if entry.reference_unavailable:
        blocks.append(("用到的线索", ["引用的内容读不出来了。"]))
    return blocks


def render_record_text(record: SessionRecord) -> str:
    lines = [
        f"{record.scenario_title} · 跑团记录", record_notice(record),
        "这是给人看的记录，不能用来恢复存档。",
        f"{_status(record)} · 保存于 {_time(record.saved_at)}",
    ]
    if record.viewer_name:
        lines.append(f"调查员：{record.viewer_name}")
    lines.extend(["", "时间线"])
    for item in record.entries:
        time_label = event_recorded_time_label(item.recorded_world_time, _time(item.created_at))
        lines.extend([f"[{time_label}] {item.category} · {item.author}", item.text])
        for title, content in _entry_references(item):
            lines.extend([title, *content])
        lines.append("")
    if not record.entries:
        lines.append("还没有记录。")
    lines.extend(["", "已知线索"])
    for clue in record.clues:
        lines.extend([clue.title, clue.text, ""])
    if not record.clues:
        lines.append("还没有线索。")
    if record.npc_conversations:
        lines.extend(["", "人物说过的话"])
        for item in record.npc_conversations:
            lines.extend([f"{item.npc_name} · {item.kind} · {item.status}", item.text])
            if item.relayed_by:
                lines.append(f"{item.relayed_by} 转述")
            lines.extend(f"跟进：{note}" for note in item.follow_up_notes)
            lines.append("")
    if record.ending:
        lines.extend(["", f"本局结局：{record.ending.title}", record.ending.epilogue])
        if record.ending.follow_up:
            lines.append(f"后续：{record.ending.follow_up}")
        if record.ending.own_personal_epilogue:
            lines.extend(["", "我的个人尾声 · 请勿公开转发", record.ending.own_personal_epilogue])
    return "\n".join(lines).rstrip() + "\n"


def _status(record: SessionRecord) -> str:
    return {"planned": "计划中", "active": "进行中", "paused": "已暂停", "completed": "已结束"}[record.status]


def render_record_html(record: SessionRecord) -> str:
    def paragraph(text: str) -> str:
        return f'<p class="prose">{escape(text)}</p>'

    entries = "".join(
        f'<article><p class="meta">{escape(event_recorded_time_label(item.recorded_world_time, _time(item.created_at)))} · '
        f'{escape(item.category)} · {escape(item.author)}</p>'
        + paragraph(item.text) + ''.join(
            f'<aside class="reference"><h4>{escape(title)}</h4>' + ''.join(paragraph(line) for line in content) + '</aside>'
            for title, content in _entry_references(item)
        ) + '</article>' for item in record.entries
    ) or '<p>还没有记录。</p>'
    clues = "".join(f'<article><h3>{escape(clue.title)}</h3>{paragraph(clue.text)}</article>' for clue in record.clues)
    if not clues:
        clues = '<p>还没有线索。</p>'
    conversations = ""
    if record.npc_conversations:
        cards = ""
        for item in record.npc_conversations:
            cards += f'<article><h3>{escape(item.npc_name)} · {escape(item.kind)}</h3><p class="meta">{escape(item.status)}</p>' + paragraph(item.text)
            if item.relayed_by:
                cards += paragraph(f"{item.relayed_by} 转述")
            cards += "".join(paragraph(f"跟进：{note}") for note in item.follow_up_notes) + '</article>'
        conversations = '<section><h2>人物说过的话</h2>' + cards + '</section>'
    ending = ""
    if record.ending:
        ending = '<section><h2>本局结局：' + escape(record.ending.title) + '</h2>' + paragraph(record.ending.epilogue)
        if record.ending.follow_up:
            ending += paragraph('后续：' + record.ending.follow_up)
        if record.ending.own_personal_epilogue:
            ending += '<h3>我的个人尾声 · 请勿公开转发</h3>' + paragraph(record.ending.own_personal_epilogue)
        ending += '</section>'
    viewer = f'<p>调查员：{escape(record.viewer_name)}</p>' if record.viewer_name else ''
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{escape(record.scenario_title)} · 跑团记录</title>
<style>body{{margin:0;background:#f4eee2;color:#302a23;font:17px/1.8 "Palatino Linotype","Songti SC",SimSun,serif}}
main{{max-width:850px;margin:auto;padding:32px 22px}}header{{border-top:5px solid #28605b;padding-top:16px}}
h1{{font-size:2rem;line-height:1.4}}h2{{margin-top:36px;border-bottom:1px solid #c8bda8;padding-bottom:8px}}h3{{font-size:1.1rem}}
article{{padding:12px 0;border-bottom:1px solid #e0d7c7}}.prose{{white-space:pre-wrap;overflow-wrap:anywhere}}
.meta{{font-size:.85rem;color:#62594e;overflow-wrap:anywhere}}.notice{{padding:12px 16px;background:#e3ece8;border-left:4px solid #28605b}}
.reference{{margin:16px 0;padding:8px 16px;background:#eee7da;border-left:3px solid #90734e;overflow-wrap:anywhere}}.reference h4{{margin:8px 0}}
@media print{{body{{background:white;color:black;font-size:11pt}}main{{padding:0;max-width:none}}h2,h3{{break-after:avoid}}article{{break-inside:avoid}}}}
</style></head><body><main><header><p class="meta">跑团记录</p>
<h1>{escape(record.scenario_title)}</h1><p class="notice">{escape(record_notice(record))}</p>
{viewer}<p class="meta">{_status(record)} · 保存于 {escape(_time(record.saved_at))}</p></header>
<section><h2>时间线</h2>{entries}</section><section><h2>已知线索</h2>{clues}</section>{conversations}{ending}</main></body></html>"""


def render_record_downloads(session_id: str, *, actor_id: str | None = None) -> str:
    base = f"/app/sessions/{quote(session_id, safe='')}"
    path = f"{base}/investigator/{quote(actor_id, safe='')}/recap/export" if actor_id else f"{base}/recap/export"
    public_path = path + ("?scope=public&" if actor_id else "?")
    public = " ".join(
        f'<a class="button-link ghost" download href="{escape(public_path + "format=" + fmt, quote=True)}">{label}</a>'
        for fmt, label in (("html", "网页（可打印）"), ("txt", "纯文本"), ("json", "JSON"))
    )
    own = ""
    if actor_id:
        own = '<h3>我自己的记录</h3><p class="helper">包括只有你知道的事，别直接发给全桌。</p>' + " ".join(
            f'<a class="button-link secondary" download href="{escape(path + "?format=" + fmt, quote=True)}">{label}</a>'
            for fmt, label in (("html", "网页（可打印）"), ("txt", "纯文本"), ("json", "JSON"))
        )
    return ('<section id="session-record-downloads" class="surface"><h2>保存跑团记录</h2>'
        '<p class="helper">给人看的故事记录，不能用来恢复存档。</p>'
        + ('<h3>全桌都能看的</h3>' if own else '') + public + own + '</section>')
