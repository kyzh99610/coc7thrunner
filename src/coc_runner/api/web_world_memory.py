from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import urlencode

from coc_runner.api.web_case_memory import OUTCOME_LABELS
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.npc_attitude import npc_attitude_text
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time


WORLD_HISTORY_PAGE_SIZE = 5


def location_access_label(value: object) -> str:
    return {
        "unknown": "没写能不能进",
        "open": "可进入",
        "restricted": "受限",
        "closed": "关闭",
        "destroyed": "已毁",
    }.get(str(value or ""), "没写能不能进")


def render_world_memory_cards(history: list[dict[str, Any]], *, limit: int) -> str:
    return "".join(_world_memory_card(memory) for memory in reversed(history[-limit:]))


def _notes(label: str, notes: list[Any]) -> str:
    items = "".join(f"<li>{escape(str(note))}</li>" for note in notes)
    return f'<details><summary>{label}</summary><ul class="meta-list">{items}</ul></details>' if items else ""


def _world_memory_card(memory: dict[str, Any]) -> str:
    def rows(key: str) -> list[dict[str, Any]]:
        return [item for item in memory.get(key) or [] if isinstance(item, dict)]

    people = []
    for npc in rows("npc_memories"):
        facts = [str(npc.get("role") or ""), npc_attitude_text(str(npc.get("final_stance") or "neutral")),
                 f"在{npc['final_scene_title']}" if npc.get("final_scene_title") else ""]
        if npc.get("current_hit_points") is not None:
            facts.append(f"生命 {npc['current_hit_points']}/{npc.get('max_hit_points') or '—'}")
        people.append(
            f'<li><strong>{escape(str(npc.get("name") or "没有名字的人物"))}</strong> · '
            f'{escape(" · ".join(fact for fact in facts if fact))}{_notes("你的备注", npc.get("keeper_notes") or [])}</li>')

    places = []
    for place in rows("location_memories"):
        facts = [f"去过 {int(place.get('entry_count') or 0)} 次"]
        if place.get("was_current"):
            facts.append("最后在这里")
        if place.get("keeper_condition"):
            known = str(place.get("access_state") or "unknown") != "unknown"
            facts.append((f"{location_access_label(place['access_state'])}，" if known else "") + str(place["keeper_condition"]))
        if place.get("public_summary"):
            facts.append(f"玩家看到的：{place['public_summary']}")
        places.append(
            f'<li><strong>{escape(str(place.get("title") or "没有名字的地点"))}</strong> · {escape(" · ".join(facts))}'
            f'{_notes("你的备注", [*(place.get("keeper_notes") or []), *(place.get("runtime_notes") or [])])}</li>')

    threads = []
    for thread in rows("unresolved_threads"):
        place = str(thread.get("source_scene_title") or thread.get("source_beat_title") or "")
        threads.append(
            f'<li>{escape(str(thread.get("text") or "没写名字的事"))}{escape(f" · {place}" if place else "")} · '
            f'{"玩家知道" if thread.get("public_to_investigators") else "只有你知道"}</li>')

    if memory.get("world_time_configured"):
        day = int(memory.get("final_world_day") or 1)
        clock = format_world_time(
            game_day=day, minute_of_day=int(memory.get("final_minute_of_day") or 0),
            calendar_date=game_calendar_date(memory.get("calendar_day_one"), day))
        ended = f"结束在 {clock}，一共过了 {format_elapsed_minutes(int(memory.get('elapsed_minutes_total') or 0))}"
        if reason := memory.get("final_world_time_reason"):
            ended += f"（{reason}）"
    else:
        ended = "没有设剧情时间"
    if memory.get("final_scene_title"):
        ended = f"最后在{memory['final_scene_title']} · {ended}"

    def block(title: str, items: list[str]) -> str:
        return f'<h5>{title}</h5><ul class="meta-list">{"".join(items)}</ul>' if items else ""

    return f"""
      <article class="list-card keeper-world-memory-case">
        <div class="list-head">
          <h4>第 {escape(str(memory.get('campaign_sequence_number') or '—'))} 场 · {escape(str(memory.get('scenario_title') or '上一场'))}</h4>
          <span class="tag">{escape(OUTCOME_LABELS.get(str(memory.get('outcome')), '已结束'))}</span>
        </div>
        <p><strong>{escape(str(memory.get('conclusion_title') or '已结束'))}</strong></p>
        <p class="meta-line">{escape(ended)}</p>
        {block("人物后来怎样", people)}{block("去过的地方", places)}{block("没做完的事", threads)}
      </article>
    """


def _searchable_world_text(memory: dict[str, Any]) -> str:
    # Only index displayed archive fields, not stored NPC definitions or live state.
    values = [memory.get(key) for key in (
        "scenario_title", "conclusion_title", "final_scene_title", "final_world_time_reason",
    )]
    for key, fields, lists in (
        ("npc_memories", ("name", "role", "final_stance", "final_scene_title"), ("keeper_notes",)),
        ("location_memories", ("title", "keeper_condition", "public_summary"), ("keeper_notes", "runtime_notes")),
        ("unresolved_threads", ("text", "source_scene_title", "source_beat_title"), ()),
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
            ("较新的", selected_page - 1, selected_page > 1),
            ("较早的", selected_page + 1, selected_page < page_count),
        ) if available
    )
    empty = ("没有找到。换个人物、地点或备注试试。" if query
             else "还没有上一场的记录。开了下一场后，这里才有内容。")
    return f"""
      <section class="surface">
        <form method="get" action="{escape(base_href, quote=True)}" class="form-grid">
          <label>找什么<input type="search" name="q" value="{escape(query, quote=True)}" maxlength="120" placeholder="人物、地点、没做完的事或备注"></label>
          <div class="toolbar"><button class="button-button" type="submit">查找</button>
            <a class="button-link ghost" href="{escape(base_href, quote=True)}">清空</a></div>
        </form>
      </section>
      <section id="world-history-results" class="surface">
        <div class="surface-header"><div><h2>{len(matches)} 场</h2>
          <p>只有你看得到，里面有玩家不知道的事。这是每场结束时的情况，后来可能变了。</p></div>
          {f'<span class="tag">第 {selected_page}/{page_count} 页</span>' if page_count > 1 else ''}</div>
        <div class="card-list">{cards or f'<p class="empty" role="status">{empty}</p>'}</div>
        <nav class="toolbar" aria-label="翻页">{links}</nav>
      </section>
    """
