"""The shared library: character cards, and rule notes the keeper can search."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.api.web_character_card import render_delete_source

TEXT_KINDS = {"rulebook": "规则摘录", "house_rule": "房规", "module": "剧本资料", "campaign_note": "团内笔记"}


def source_kind_label(source: Mapping[str, Any]) -> str:
    kind = str(source.get("source_kind") or "")
    return "人物卡" if kind == "character_sheet" else TEXT_KINDS.get(kind, "资料")


def _title(source: Mapping[str, Any]) -> str:
    return str(source.get("source_title_zh") or "未命名资料")


def _character_card(source: Mapping[str, Any]) -> str:
    extraction = source.get("character_sheet_extraction") or {}
    name = str(extraction.get("investigator_name") or _title(source))
    waiting = bool((source.get("character_sheet_review") or {}).get("manual_review_required"))
    if not extraction:
        status = '<span class="tag warn">还没读取</span>'
    else:
        status = '<span class="tag warn">要检查</span>' if waiting else '<span class="tag success">可以使用</span>'
    href = f"/app/knowledge/{quote(str(source.get('source_id') or ''))}"
    use = "/app/setup?" + urlencode({"investigator_1_source_id": str(source.get("source_id") or "")})
    use_link = f'<a class="button-link ghost" href="{escape(use, quote=True)}">用它开新团</a>' if extraction else ""
    return f"""
      <article class="list-card">
        <div class="list-head"><h3>{escape(name)}</h3>{status}</div>
        <p>{escape(str(extraction.get("occupation") or "没写职业"))}</p>
        <div class="toolbar"><a class="button-link secondary" href="{escape(href, quote=True)}">打开</a>{use_link}</div>
      </article>"""


def _note_card(source: Mapping[str, Any]) -> str:
    text = " ".join(str(source.get("normalized_text") or source.get("raw_text") or "").split())
    href = f"/app/knowledge/{quote(str(source.get('source_id') or ''))}"
    excerpt = f"{text[:120]}…" if len(text) > 120 else text or "还没有正文。"
    return f"""
      <article class="list-card">
        <div class="list-head"><h3><a href="{escape(href, quote=True)}">{escape(_title(source))}</a></h3>
          <span class="tag">{source_kind_label(source)}</span></div>
        <p>{escape(excerpt)}</p>
      </article>"""


def render_library(
    sources: Sequence[Mapping[str, Any]], *, upload_action: str,
    note_values: Mapping[str, str] | None = None,
) -> str:
    cards = [item for item in sources if item.get("source_kind") == "character_sheet"]
    notes = [item for item in sources if item.get("source_kind") != "character_sheet"]
    values = note_values or {}
    kinds = "".join(
        f'<option value="{key}"{" selected" if key == values.get("note_kind") else ""}>{label}</option>'
        for key, label in TEXT_KINDS.items()
    )
    return f"""
      <section class="surface" id="knowledge-characters">
        <div class="surface-header"><h2>人物卡</h2>
          <a class="button-link" href="/app/investigators/new">做一张人物卡</a></div>
        <div class="surface-grid">{''.join(map(_character_card, cards)) or '<p class="empty">还没有人物卡。可以现在做一张，也可以导入填好的 Excel 卡。</p>'}</div>
        <details id="knowledge-character-sheet-upload"><summary>导入 Excel 人物卡</summary>
          <form method="post" enctype="multipart/form-data" action="{escape(upload_action, quote=True)}" class="form-stack">
            <label>填好的 COC 七版 Excel 卡（.xlsx）
              <input name="character_sheet_file" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required /></label>
            <button class="button-button" type="submit">导入人物卡</button>
            <p class="helper">用“COC七版规则空白卡.xlsx”填的读得最全，别的表格读不到的地方可以自己补。不超过 4 MB。这里只留读出来的内容，原文件请自己留着。</p>
          </form></details>
      </section>
      <section class="surface" id="knowledge-notes">
        <div class="surface-header"><h2>规则摘录与笔记</h2>
          <a class="button-link secondary" href="/app/rules">查规则</a></div>
        <div class="card-list">{''.join(map(_note_card, notes)) or '<p class="empty">还没有资料。把常用规则、房规或剧本笔记贴进来，主持时就能随时搜到。</p>'}</div>
        <details id="knowledge-add-note"{" open" if values else ""}><summary>添加一段资料</summary>
          <form method="post" action="/app/knowledge/notes" class="form-stack">
            <label>标题<input type="text" name="note_title" maxlength="120" required value="{escape(values.get('note_title', ''), quote=True)}" placeholder="例如：侦查与隐藏线索" /></label>
            <label>类型<select name="note_kind">{kinds}</select></label>
            <label>内容<textarea name="note_text" rows="8" maxlength="20000" required placeholder="用自己的话写下要点，一段一条最好搜。">{escape(values.get('note_text', ''))}</textarea></label>
            <button class="button-button" type="submit">保存资料</button>
          </form></details>
      </section>"""


def render_note_editor(source: Mapping[str, Any]) -> str:
    source_id = str(source.get("source_id") or "")
    kind = str(source.get("source_kind") or "")
    kinds = "".join(
        f'<option value="{key}"{" selected" if key == kind else ""}>{label}</option>' for key, label in TEXT_KINDS.items()
    )
    return f"""
      <section class="surface">
        <form method="post" action="/app/knowledge/notes" class="form-stack">
          <input type="hidden" name="source_id" value="{escape(source_id, quote=True)}" />
          <label>标题<input type="text" name="note_title" maxlength="120" required value="{escape(_title(source), quote=True)}" /></label>
          <label>类型<select name="note_kind">{kinds}</select></label>
          <label>内容<textarea name="note_text" rows="16" maxlength="20000" required>{escape(str(source.get("raw_text") or source.get("normalized_text") or ""))}</textarea></label>
          <button class="button-button" type="submit">保存修改</button>
        </form>{render_delete_source(source_id, card=False)}
      </section>"""


def render_rule_search(query: str, matches: Sequence[tuple[str, str, str]] | None, *, notes: int) -> str:
    """matches are (source id, title, paragraph); None means nothing was asked yet. ``notes``: how many texts there are to search."""
    if not notes:
        return ('<section class="surface"><h2>还没有可以查的资料</h2><p>把常用规则、房规或剧本笔记贴进来，主持时就能在这里搜到。</p>'
                '<div class="toolbar"><a class="button-link" href="/app/knowledge#knowledge-add-note">添加一段资料</a></div></section>')
    form = f"""
      <section class="surface">
        <form method="get" action="/app/rules" class="toolbar" role="search">
          <label style="flex:1 1 260px">想查什么？
            <input type="search" name="q" maxlength="200" value="{escape(query, quote=True)}" placeholder="例如：侦查能发现隐藏线索吗" autofocus /></label>
          <button class="button-button" type="submit">查一下</button>
        </form>
        <p class="helper">搜你自己加的规则、房规和笔记。</p>
      </section>"""
    if matches is None:
        return form
    if not matches:
        return form + '<section class="surface"><p class="empty">没有找到，换个词试试。</p></section>'
    cards = "".join(
        f"""<article class="list-card"><p>{escape(paragraph)}</p>
          <p class="meta-line">出自 <a href="/app/knowledge/{quote(source_id)}">{escape(title)}</a></p></article>"""
        for source_id, title, paragraph in matches
    )
    return form + f'<section class="surface"><h2>找到 {len(matches)} 段</h2><div class="card-list">{cards}</div></section>'
