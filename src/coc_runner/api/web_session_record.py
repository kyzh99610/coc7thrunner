from __future__ import annotations

from html import escape
from urllib.parse import quote

from coc_runner.api.web_timed_plot import event_recorded_time_label
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS
from coc_runner.domain.session_record import RecordEntry, SessionRecord


def record_notice(record: SessionRecord) -> str:
    return (
        "全桌公开记录：不含指定小组、私人或主持人专属信息。"
        if record.audience == "public" else
        "我的可见记录：可能包含仅本人或指定小组知晓的内容，请勿直接作为全桌公开记录转发。"
    )


def _entry_references(entry: RecordEntry) -> list[tuple[str, list[str]]]:
    blocks: list[tuple[str, list[str]]] = []
    for clue in entry.clue_reference.materials if entry.clue_reference else ():
        lines = [clue.title, f"{CLUE_STATUS_LABELS[clue.status]} · 材料更新时间：{clue.last_updated_at.isoformat()}", clue.text]
        if clue.text_is_excerpt:
            lines.append("正文过长，只保留提交时的前段节选；不补写省略内容。")
        blocks.append(("引用本案线索（提交时副本，不等同已核验）", lines))
    if archive := entry.archived_clue_reference:
        lines = [archive.title, f"来自：{archive.source_scenario_title} · 归档于 {archive.archived_at.isoformat()}",
                 CLUE_STATUS_LABELS.get(archive.status, "旧档案未记录理解状态，不推断已经核验"), archive.text]
        if archive.summary_only:
            lines.append("旧档案仅保存摘要，不是完整原文；不补写省略内容。")
        if archive.text_is_excerpt:
            lines.append("材料过长，只保留提交时归档原文的前段节选。")
        lines.append(f"原材料 SHA-256：{archive.document_sha256}")
        blocks.append(("引用往期线索（归档副本，不等同本案事实）", lines))
    if npc := entry.npc_conversation_reference:
        lines = [f"{npc.npc_name} · {npc.kind} · {npc.status}", f"原话记录时间：{npc.created_at.isoformat()}", npc.text]
        if npc.relayed_by:
            lines.append(f"由 {npc.relayed_by} 转述，不是亲耳证言。")
        lines.extend(f"当时跟进：{note}" for note in npc.follow_up_notes)
        blocks.append(("引用 NPC 原话（提交时副本，不等同事实）", lines))
    if entry.reference_unavailable:
        warning = "引用元数据不完整，已省略；保留声明正文，不从当前资料或旧案补写引用。"
        blocks.append(("引用未导出", [warning]))
    return blocks


def render_record_text(record: SessionRecord) -> str:
    lines = [
        f"{record.scenario_title} · 跑团记录", record_notice(record),
        "只读留档，不是可恢复存档。玩家声明不是行动结果；NPC 说法也不等于已证实事实。",
        "引用保留提交时副本，不随后来的更正或核验改写；已知资料显示保存时的当前记录。",
        f"保存版本：{record.state_version} · {record.saved_at.isoformat()}",
        f"会话状态：{_status(record)}",
    ]
    if record.viewer_name:
        lines.append(f"调查员：{record.viewer_name}")
    lines.extend(["", "时间线"])
    for item in record.entries:
        time_label = event_recorded_time_label(item.recorded_world_time, item.created_at.isoformat())
        lines.extend([f"[{time_label}] {item.category} · {item.author}", item.text])
        for title, content in _entry_references(item):
            lines.extend([title, *content])
        lines.append("")
    if not record.entries:
        lines.append("暂无符合此可见范围的正式事件。")
    lines.extend(["", "已知线索"])
    for clue in record.clues:
        lines.extend([clue.title, clue.text, ""])
    if not record.clues:
        lines.append("暂无已完整取得且符合此可见范围的线索；部分信息以时间线中的已确认叙事为准。")
    if record.npc_conversations:
        lines.extend(["", "已知 NPC 说法与约定（不等同事实）"])
        for item in record.npc_conversations:
            lines.extend([f"{item.npc_name} · {item.kind} · {item.status}", item.text])
            if item.relayed_by:
                lines.append(f"由 {item.relayed_by} 转述，不是亲耳证言。")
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
        f'<article><p class="meta">{escape(event_recorded_time_label(item.recorded_world_time, item.created_at.isoformat()))} · '
        f'{escape(item.category)} · {escape(item.author)}</p>'
        + paragraph(item.text) + ''.join(
            f'<aside class="reference"><h4>{escape(title)}</h4>' + ''.join(paragraph(line) for line in content) + '</aside>'
            for title, content in _entry_references(item)
        ) + '</article>' for item in record.entries
    ) or '<p>暂无符合此可见范围的正式事件。</p>'
    clues = "".join(f'<article><h3>{escape(clue.title)}</h3>{paragraph(clue.text)}</article>' for clue in record.clues)
    if not clues:
        clues = '<p>暂无已完整取得且符合此可见范围的线索；部分信息以时间线中的已确认叙事为准。</p>'
    conversations = ""
    if record.npc_conversations:
        cards = ""
        for item in record.npc_conversations:
            cards += f'<article><h3>{escape(item.npc_name)} · {escape(item.kind)}</h3><p class="meta">{escape(item.status)}</p>' + paragraph(item.text)
            if item.relayed_by:
                cards += paragraph(f"由 {item.relayed_by} 转述，不是亲耳证言。")
            cards += "".join(paragraph(f"跟进：{note}") for note in item.follow_up_notes) + '</article>'
        conversations = '<section><h2>已知 NPC 说法与约定</h2><p>记录其说法，不等于已证实事实。</p>' + cards + '</section>'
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
</style></head><body><main><header><p class="meta">本地跑团记录 / 离线阅读副本</p>
<h1>{escape(record.scenario_title)}</h1><p class="notice">{escape(record_notice(record))}</p>
{viewer}<p class="meta">保存版本：{record.state_version} · {escape(record.saved_at.isoformat())} · {_status(record)}</p>
<p>只读留档，不是可恢复存档。玩家声明不是行动结果；未审 AI 草稿不在此记录中。</p>
<p>行动下方的引用保留提交时副本，不随后来的更正或核验改写；下方已知资料显示保存时的当前记录。</p></header>
<section><h2>时间线</h2>{entries}</section><section><h2>已知线索</h2>{clues}</section>{conversations}{ending}</main></body></html>"""


def render_record_downloads(session_id: str, *, actor_id: str | None = None) -> str:
    base = f"/app/sessions/{quote(session_id, safe='')}"
    path = f"{base}/investigator/{quote(actor_id, safe='')}/recap/export" if actor_id else f"{base}/recap/export"
    public_path = path + ("?scope=public&" if actor_id else "?")
    public = " ".join(
        f'<a class="button-link ghost" download href="{escape(public_path + "format=" + fmt, quote=True)}">全桌公开记录 · {label}</a>'
        for fmt, label in (("html", "离线阅读 / 打印"), ("txt", "纯文本"), ("json", "JSON"))
    )
    own = ""
    if actor_id:
        own = '<h3>我的可见记录</h3><p>包含本人及指定小组已知信息，不要未经核对转发给全桌。</p>' + " ".join(
            f'<a class="button-link secondary" download href="{escape(path + "?format=" + fmt, quote=True)}">我的记录 · {label}</a>'
            for fmt, label in (("html", "离线阅读 / 打印"), ("txt", "纯文本"), ("json", "JSON"))
        )
    return ('<section id="session-record-downloads" class="surface"><h2>保存跑团记录</h2>'
        '<p>下载已确认的故事、声明与线索，便于离线阅读；不导出未审 AI 草稿，也不读取人物秘密字段、私人笔记或内部审计。' \
        '引用保留提交时的材料及状态，不用当前更正覆盖旧声明。'
        '这是阅读副本，不是可恢复存档。全桌公开版本不会把分队或私人信息自动公开。</p>' + public + own + '</section>')
