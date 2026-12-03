from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import urlencode

from coc_runner.api.web_case_memory import OUTCOME_LABELS
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time


WORLD_HISTORY_PAGE_SIZE = 5


def location_access_label(value: object) -> str:
    return {
        "unknown": "尚未裁定",
        "open": "可进入",
        "restricted": "受限",
        "closed": "关闭",
        "destroyed": "已毁",
    }.get(str(value or ""), str(value or "尚未裁定"))


def render_world_memory_cards(history: list[dict[str, Any]], *, limit: int) -> str:
    cards: list[str] = []
    for memory in reversed(history[-limit:]):
        npc_rows: list[str] = []
        for npc in memory.get("npc_memories") or []:
            if not isinstance(npc, dict):
                continue
            role = str(npc.get("role") or "身份未记录")
            location = str(npc.get("final_scene_title") or "最终地点未记录")
            tags = [str(value) for value in npc.get("state_tags") or []]
            hit_points = ""
            if npc.get("current_hit_points") is not None:
                hit_points = (
                    f" · HP {escape(str(npc.get('current_hit_points')))}"
                    f"/{escape(str(npc.get('max_hit_points') or '?'))}"
                )
            note_rows = "".join(
                f"<li>{escape(str(note))}</li>"
                for note in npc.get("keeper_notes") or []
            )
            npc_rows.append(
                f"""
                <li class="world-memory-row">
                  <strong>{escape(str(npc.get('name') or '未命名 NPC'))}</strong>
                  <span> · {escape(role)} · {escape(str(npc.get('final_stance') or 'neutral'))}</span>
                  <span> · {escape(location)}{hit_points}</span>
                  {f'<p class="meta-line">状态标签：{escape("、".join(tags))}</p>' if tags else ''}
                  {f'<details><summary>Keeper-only 备注</summary><ul class="meta-list">{note_rows}</ul></details>' if note_rows else ''}
                </li>
                """
            )

        location_rows: list[str] = []
        for location in memory.get("location_memories") or []:
            if not isinstance(location, dict):
                continue
            note_rows = "".join(
                f"<li>{escape(str(note))}</li>"
                for note in [
                    *(location.get("keeper_notes") or []),
                    *(location.get("runtime_notes") or []),
                ]
            )
            structured_condition = str(location.get("keeper_condition") or "")
            public_summary = str(location.get("public_summary") or "")
            access_state = str(location.get("access_state") or "")
            location_rows.append(
                f"""
                <li class="world-memory-row">
                  <strong>{escape(str(location.get('title') or '未命名地点'))}</strong>
                  <span> · {escape(str(location.get('final_status') or 'unknown'))}</span>
                  <span> · 进入 {escape(str(location.get('entry_count') or 0))} 次</span>
                  {'<span class="tag">结案时所在</span>' if location.get('was_current') else ''}
                  {f'<p class="meta-line">结构化状况：{escape(location_access_label(access_state))} · {escape(structured_condition)}</p>' if structured_condition else ''}
                  {f'<p class="meta-line">调查员公开摘要：{escape(public_summary)}</p>' if public_summary else ''}
                  {f'<details><summary>Keeper-only 地点备注</summary><ul class="meta-list">{note_rows}</ul></details>' if note_rows else ''}
                </li>
                """
            )

        thread_rows: list[str] = []
        for thread in memory.get("unresolved_threads") or []:
            if not isinstance(thread, dict):
                continue
            source_label = str(
                thread.get("source_scene_title")
                or thread.get("source_beat_title")
                or "来源未标注"
            )
            thread_rows.append(
                f"""
                <li class="world-memory-row">
                  <strong>{escape(str(thread.get('text') or '未命名未解事项'))}</strong>
                  <span> · {escape(str(thread.get('status') or 'active'))}</span>
                  <span> · {escape(source_label)}</span>
                  <span class="tag {'success' if thread.get('public_to_investigators') else 'warn'}">
                    {'调查员公开' if thread.get('public_to_investigators') else 'Keeper-only'}
                  </span>
                </li>
                """
            )

        if memory.get("world_time_configured"):
            day = int(memory.get("final_world_day") or 1)
            archived_world_time = format_world_time(
                game_day=day,
                minute_of_day=int(memory.get("final_minute_of_day") or 0),
                calendar_date=game_calendar_date(memory.get("calendar_day_one"), day),
            )
            archived_time_reason = str(
                memory.get("final_world_time_reason") or "未记录公开说明"
            )
            world_time_summary = (
                f"世界时间：{escape(archived_world_time)} · 前案累计记录 "
                f"{escape(format_elapsed_minutes(int(memory.get('elapsed_minutes_total') or 0)))}"
                f" · {escape(archived_time_reason)}"
            )
        else:
            world_time_summary = "世界时间：时钟未设置（未自动推断）"

        cards.append(
            f"""
            <article class="list-card keeper-world-memory-case">
              <div class="list-head">
                <div>
                  <p class="eyebrow">第 {escape(str(memory.get('campaign_sequence_number') or '?'))} 场归档</p>
                  <h3>{escape(str(memory.get('scenario_title') or '前案'))}</h3>
                  <p>{escape(str(memory.get('conclusion_title') or 'Keeper 已收束'))}</p>
                </div>
                <span class="tag">{escape(OUTCOME_LABELS.get(str(memory.get('outcome')), 'Keeper 已收束'))}</span>
              </div>
              <ul class="meta-list">
                <li>结案地点：{escape(str(memory.get('final_scene_title') or '未记录'))}</li>
                <li>{world_time_summary}</li>
              </ul>
              <h4>NPC 最终状态</h4>
              <ul class="meta-list">{''.join(npc_rows) or '<li>没有归档到发生过变化的 NPC。</li>'}</ul>
              <h4>到访地点状态</h4>
              <ul class="meta-list">{''.join(location_rows) or '<li>没有归档到到访地点。</li>'}</ul>
              <h4>未解事项</h4>
              <ul class="meta-list">{''.join(thread_rows) or '<li>结案时没有仍处于可行动状态的目标。</li>'}</ul>
              <details>
                <summary>来源与归档边界</summary>
                <ul class="meta-list">
                  <li>{escape(str(memory.get('rules_reference') or ''))}</li>
                  <li>{escape(str(memory.get('character_sheet_reference') or ''))}</li>
                  <li>source session：<code>{escape(str(memory.get('source_session_id') or ''))}</code></li>
                </ul>
              </details>
            </article>
            """
        )

    return "".join(cards)


def _searchable_world_text(memory: dict[str, Any]) -> str:
    # Only index displayed archive fields, not stored NPC definitions or live state.
    values = [memory.get(key) for key in (
        "scenario_title", "conclusion_title", "final_scene_title", "final_world_time_reason",
    )]
    for key, fields, lists in (
        ("npc_memories", ("name", "role", "final_stance", "final_scene_title"), ("state_tags", "keeper_notes")),
        ("location_memories", ("title", "final_status", "keeper_condition", "public_summary"), ("keeper_notes", "runtime_notes")),
        ("unresolved_threads", ("text", "status", "source_scene_title", "source_beat_title"), ()),
    ):
        for item in memory.get(key) or []:
            if isinstance(item, dict):
                values.extend(item.get(field) for field in fields)
                for field in lists:
                    values.extend(item.get(field) or [])
    return "\n".join(" ".join(str(value or "").split()) for value in values).casefold()


def render_world_history_archive(
    history: list[dict[str, Any]], *, base_href: str, query: str, page: int,
) -> str:
    query = " ".join(query.split())
    matches = [memory for memory in history if not query or query.casefold() in _searchable_world_text(memory)]
    page_count = max(1, (len(matches) + WORLD_HISTORY_PAGE_SIZE - 1) // WORLD_HISTORY_PAGE_SIZE)
    selected_page = min(max(page, 1), page_count)
    start = (selected_page - 1) * WORLD_HISTORY_PAGE_SIZE
    items = list(reversed(matches))[start:start + WORLD_HISTORY_PAGE_SIZE]
    cards = render_world_memory_cards(list(reversed(items)), limit=WORLD_HISTORY_PAGE_SIZE)
    links = "".join(
        f'<a class="button-link ghost" href="{escape(base_href + "?" + urlencode({"q": query, "page": number}), quote=True)}#world-history-results">{label}</a>'
        for label, number, available in (
            ("较新的交接", selected_page - 1, selected_page > 1),
            ("较早的交接", selected_page + 1, selected_page < page_count),
        ) if available
    )
    empty = ("没有找到匹配的世界交接。试试人物、地点、未解事项或主持人备注。" if query
             else "还没有前案世界交接。确认结案并创建下一场后，可在这里查阅。")
    return f"""
      <section class="surface">
        <h2>查找前案世界交接</h2>
        <p>按剧本、NPC、到访地点、未解事项或 Keeper 备注查找；仅搜索结案时已归档的内容。</p>
        <form method="get" action="{escape(base_href, quote=True)}" class="form-grid">
          <label>搜索世界交接<input type="search" name="q" value="{escape(query, quote=True)}" maxlength="120" placeholder="人物、地点、未解事项或备注"></label>
          <div class="toolbar"><button type="submit">查找交接</button>
            <a class="button-link ghost" href="{escape(base_href, quote=True)}">清除搜索</a></div>
        </form>
      </section>
      <section id="world-history-results" class="surface">
        <div class="surface-header"><div><h2>前案世界交接档案</h2>
          <p>仅供本局 Keeper 查阅；包含尚未向调查员公开的历史备注。</p></div>
          <span class="tag">第 {selected_page} / {page_count} 页 · {len(matches)} 场</span></div>
        <div class="callout warning"><strong>不会自动套用到当前案件</strong>
          <p>这些是结案时冻结的只读交接摘要，不是当前世界事实；人物、地点或后果的沿用仍需主持人在新场明确确认。</p></div>
        <div class="card-list">{cards or f'<p class="empty" role="status">{empty}</p>'}</div>
        <nav class="toolbar" aria-label="世界交接翻页">{links}</nav>
      </section>
    """
