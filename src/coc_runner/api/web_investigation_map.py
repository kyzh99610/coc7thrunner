from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode

from coc_runner.domain.investigation_map import InvestigationMap, InvestigationMapNode, MapNodeKind


_KINDS: dict[MapNodeKind, str] = {
    "scene": "地点", "npc": "人物", "clue": "线索", "conversation": "证言与约定", "comparison": "和队友对一对",
}


def investigation_map_href(session_id: str, actor_id: str | None = None) -> str:
    role_path = "keeper" if actor_id is None else "investigator/" + quote(actor_id, safe="")
    return f"/app/sessions/{quote(session_id, safe='')}/{role_path}/investigation-map"


def _matches(node: InvestigationMapNode, query: str) -> bool:
    return query.casefold() in " ".join([node.title, node.text, node.status, *node.notes]).casefold()


def _diagram(graph: InvestigationMap, selected: str) -> str:
    positions: dict[str, tuple[int, int]] = {}
    labels = []
    columns = [kind for kind in _KINDS if kind != "comparison" or any(n.kind == kind for n in graph.nodes)]
    width = 24 + 290 * len(columns)
    for column, kind in enumerate(columns):
        label = _KINDS[kind]
        x = 24 + column * 290
        labels.append(f'<text class="map-column" x="{x}" y="30">{label}</text>')
        for row, node in enumerate(item for item in graph.nodes if item.kind == kind):
            positions[node.node_id] = (x, 110 + row * 100)
    height = max((y + 100 for _, y in positions.values()), default=150)
    lines = []
    for index, edge in enumerate(graph.edges):
        x1, y1 = positions[edge.source]
        x2, y2 = positions[edge.target]
        lane = 48 + index % 8 * 6
        if x1 == x2:
            path = f"M {x1 + 248} {y1 + 34} L {x1 + 266} {y1 + 34} L {x1 + 266} {y2 + 34} L {x2 + 248} {y2 + 34}"
        else:
            a, b = (x1 + 248, x2) if x1 < x2 else (x1, x2 + 248)
            source_gap = a + (12 if x1 < x2 else -12)
            target_gap = b + (-12 if x1 < x2 else 12)
            # Use column gutters and lanes above the cards, never through unrelated nodes.
            path = (f"M {a} {y1 + 34} L {source_gap} {y1 + 34} L {source_gap} {lane} "
                    f"L {target_gap} {lane} L {target_gap} {y2 + 34} L {b} {y2 + 34}")
        dashed = ' stroke-dasharray="6 4"' if edge.relation == "scene_clue" else ""
        lines.append(f'<path class="map-relation" d="{path}" '
                     f'marker-end="url(#map-edge-arrow)"{dashed}><title>{escape(edge.label)}</title></path>')
    boxes = []
    for node in graph.nodes:
        x, y = positions[node.node_id]
        title = node.title[:15] + ("…" if len(node.title) > 15 else "")
        caption = node.status[:17] + ("…" if len(node.status) > 17 else "")
        boxes.append(
            f'<a class="map-node map-{node.kind}{" selected" if node.node_id == selected else ""}" href="#{node.node_id}" aria-label="{escape("看" + node.title, quote=True)}">'
            f'<title>{escape(node.title + "：" + node.status)}</title>'
            f'<rect x="{x}" y="{y}" width="248" height="74" rx="10"/>'
            f'<text class="map-title" x="{x + 14}" y="{y + 30}">{escape(title)}</text>'
            f'<text class="map-caption" x="{x + 14}" y="{y + 54}">{escape(caption)}</text></a>'
        )
    return (
        '<div class="investigation-map-scroll" tabindex="0" role="region" aria-label="调查关系图，可横向和纵向滚动">'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="group" aria-labelledby="map-diagram-title map-diagram-desc">'
        '<title id="map-diagram-title">本局调查关系图</title>'
        '<desc id="map-diagram-desc">按类型分列。点一项跳到下面的全文。</desc>'
        '<defs><marker id="map-edge-arrow" markerWidth="6" markerHeight="6" refX="6" refY="3" orient="auto">'
        '<path d="M 0 0 L 6 3 L 0 6"/></marker></defs>'
        + "".join(labels + lines + boxes) + '</svg></div>'
    )


def render_investigation_map(graph: InvestigationMap, *, base_href: str, query: str = "", focus: str = "") -> str:
    query = query.strip()
    by_id = {node.node_id: node for node in graph.nodes}
    selected = by_id.get(focus)
    results = [node for node in graph.nodes if _matches(node, query)] if query else []
    feedback = ""
    if focus and selected is None:
        feedback = '<p class="notice" role="status">图里没有这一项了，请重新选。</p>'
    if query:
        result_links = "".join(
            '<li><a href="' + escape(base_href + "?" + urlencode({"q": query, "focus": node.node_id}), quote=True)
            + f'#{node.node_id}">{escape(node.title)}</a> · {_KINDS[node.kind]}</li>' for node in results
        )
        feedback += f'<div role="status"><p>找到 {len(results)} 项</p><ul>{result_links}</ul></div>' if results else '<p role="status">没有找到。换个词试试。</p>'
    cards = []
    for node in graph.nodes:
        related = []
        for edge in graph.edges:
            if node.node_id not in {edge.source, edge.target}:
                continue
            other = by_id[edge.target if edge.source == node.node_id else edge.source]
            label = edge.label if edge.source == node.node_id else {
                "scene_clue": "有关的地点", "npc_present": "在这里的人",
                "npc_statement": "谁说的", "reply": "后来的回应",
                "quoted_from": "我拿它和队友看过",
            }[edge.relation]
            related.append(f'<li>{escape(label)}：<a href="#{other.node_id}">{escape(other.title)}</a></li>')
        notes = "".join(f'<li>{escape(note)}</li>' for note in node.notes)
        historical = '<p class="helper">以前那场的对话。</p>' if node.from_previous_case else ""
        follow = ""
        if node.kind == "comparison":
            url = base_href.removesuffix("/investigation-map") + "/consultations#" + node.node_id
            follow = f'<a class="button-link secondary" href="{escape(url)}">回到问答</a> '
        cards.append(
            f'<article id="{node.node_id}" class="list-card investigation-map-detail" tabindex="-1">'
            f'<div class="list-head"><h3>{escape(node.title)}</h3><span class="tag">{_KINDS[node.kind]}</span></div>'
            f'<p class="meta-line">{escape(node.status)}</p>{historical}'
            f'<p class="map-source-text">{escape(node.text)}</p>'
            + (f'<ul>{notes}</ul>' if notes else "")
            + (f'<ul aria-label="有关的资料">{"".join(related)}</ul>' if related else '')
            + follow
            + '<a href="#investigation-map-top">回到图上</a></article>'
        )
    directory = "".join(
        f'<li><a href="#{node.node_id}">{escape(node.title)}</a> · {_KINDS[node.kind]}</li>' for node in graph.nodes
    )
    return f"""
      <section id="investigation-map-top" class="surface">
        {'<p class="helper">这里有玩家还不知道的事，不要投屏。</p>' if graph.viewer_role.value == 'keeper' else ''}
        <form method="get" action="{escape(base_href, quote=True)}" role="search" aria-label="搜索调查关系图">
          <label>查找人物、线索或证言<input type="search" name="q" maxlength="120" value="{escape(query, quote=True)}" placeholder="姓名、地点或证言关键词"></label>
          <div class="toolbar"><button class="button-button" type="submit">查找</button><a class="button-link ghost" href="{escape(base_href, quote=True)}">清空</a></div>
        </form>{feedback}
        <p class="helper">点一项可以看全文。连线表示有关，不代表谁说的是真的。</p>
        {_diagram(graph, selected.node_id if selected else '') if graph.nodes else '<p class="empty">还没有资料。</p>'}
        <details class="map-list"><summary>看成列表</summary><ul class="map-directory">{directory}</ul></details>
      </section>
      <section class="surface"><h2>全部资料</h2><div class="card-list">{''.join(cards) or '<p class="empty">还没有资料。</p>'}</div></section>
    """
