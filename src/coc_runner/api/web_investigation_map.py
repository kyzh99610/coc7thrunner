from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode

from coc_runner.domain.investigation_map import InvestigationMap, InvestigationMapNode, MapNodeKind


_KINDS: dict[MapNodeKind, str] = {
    "scene": "地点", "npc": "人物", "clue": "线索", "conversation": "证言与约定", "comparison": "与队友核对",
}
_COLORS = {"scene": "#f4ead7", "npc": "#e2eeea", "clue": "#f9dfbf", "conversation": "#eee5db", "comparison": "#dae9ec"}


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
        labels.append(f'<text x="{x}" y="30" fill="#513d31" font-size="19">{label}</text>')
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
        lines.append(f'<path class="map-relation" d="{path}" fill="none" stroke="#7b6757" stroke-width="2" '
                     f'marker-end="url(#map-edge-arrow)"{dashed}><title>{escape(edge.label)}</title></path>')
    boxes = []
    for node in graph.nodes:
        x, y = positions[node.node_id]
        stroke = "#235f5b" if node.node_id == selected else "#a28d7d"
        title = node.title[:15] + ("…" if len(node.title) > 15 else "")
        caption = node.status[:17] + ("…" if len(node.status) > 17 else "")
        boxes.append(
            f'<a href="#{node.node_id}" tabindex="0" aria-label="{escape("查看" + node.title, quote=True)}">'
            f'<title>{escape(node.title + "：" + node.status)}</title>'
            f'<rect x="{x}" y="{y}" width="248" height="74" rx="12" '
            f'fill="{_COLORS[node.kind]}" stroke="{stroke}" stroke-width="{3 if node.node_id == selected else 1}"/>'
            f'<text x="{x + 12}" y="{y + 28}" fill="#332b25" font-size="15">{escape(title)}</text>'
            f'<text x="{x + 12}" y="{y + 54}" fill="#62574f" font-size="12">{escape(caption)}</text></a>'
        )
    return (
        '<div class="investigation-map-scroll" tabindex="0" role="region" aria-label="调查关系图，可横向和纵向滚动">'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="group" aria-labelledby="map-diagram-title map-diagram-desc">'
        '<title id="map-diagram-title">本局调查关系图</title>'
        '<desc id="map-diagram-desc">按资料类型分列。点击节点跳到下方完整资料；每条关系也在文字区列出。</desc>'
        '<defs><marker id="map-edge-arrow" markerWidth="6" markerHeight="6" refX="6" refY="3" orient="auto">'
        '<path d="M 0 0 L 6 3 L 0 6" fill="none" stroke="#7b6757"/></marker></defs>'
        + "".join(labels + lines + boxes) + '</svg></div>'
    )


def render_investigation_map(graph: InvestigationMap, *, base_href: str, query: str = "", focus: str = "") -> str:
    query = query.strip()
    by_id = {node.node_id: node for node in graph.nodes}
    selected = by_id.get(focus)
    results = [node for node in graph.nodes if _matches(node, query)] if query else []
    feedback = ""
    if focus and selected is None:
        feedback = '<p class="notice" role="status">所选节点不在当前可见资料中；请从下方重新选择。</p>'
    if query:
        result_links = "".join(
            '<li><a href="' + escape(base_href + "?" + urlencode({"q": query, "focus": node.node_id}), quote=True)
            + f'#{node.node_id}">{escape(node.title)}</a> · {_KINDS[node.kind]}</li>' for node in results
        )
        feedback += f'<div role="status"><p>找到 {len(results)} 项可见资料</p><ul>{result_links}</ul></div>' if results else '<p role="status">无命中；只搜索你当前可见的资料。</p>'
    cards = []
    for node in graph.nodes:
        related = []
        for edge in graph.edges:
            if node.node_id not in {edge.source, edge.target}:
                continue
            other = by_id[edge.target if edge.source == node.node_id else edge.source]
            label = edge.label if edge.source == node.node_id else {
                "scene_clue": "关联地点（资料登记，不代表发现位置）", "npc_present": "当前在场人物",
                "npc_statement": "发言者", "reply": "后续回应",
                "quoted_from": "我曾用这份资料核对",
            }[edge.relation]
            related.append(f'<li>{escape(label)}：<a href="#{other.node_id}">{escape(other.title)}</a></li>')
        notes = "".join(f'<li>{escape(note)}</li>' for note in node.notes)
        historical = '<p class="helper">来自先前案件的已知记录；不是本局新发生的对话。</p>' if node.from_previous_case else ""
        follow = ""
        if node.kind == "comparison":
            url = base_href.removesuffix("/investigation-map") + "/consultations#" + node.node_id
            follow = f'<a class="button-link secondary" href="{escape(url)}">回到问答，继续调查</a> '
        cards.append(
            f'<article id="{node.node_id}" class="list-card investigation-map-detail" tabindex="-1">'
            f'<div class="list-head"><h3>{escape(node.title)}</h3><span class="tag">{_KINDS[node.kind]}</span></div>'
            f'<p class="meta-line">{escape(node.status)}</p>{historical}'
            f'<p class="map-source-text">{escape(node.text)}</p>'
            + (f'<ul>{notes}</ul>' if notes else "")
            + (f'<ul aria-label="已登记关系">{"".join(related)}</ul>' if related else '<p class="helper">暂无可见的明确关联；不自动推断关系。</p>')
            + follow
            + '<a href="#investigation-map-top">返回关系图</a></article>'
        )
    directory = "".join(
        f'<li><a href="#{node.node_id}">{escape(node.title)}</a> · {_KINDS[node.kind]}</li>' for node in graph.nodes
    )
    return f"""
      <style>
        .investigation-map-scroll {{max-width:100%;max-height:62vh;overflow:auto;border:1px solid #c4b4a2;border-radius:16px;background:linear-gradient(115deg,#faf4e9,#efe4d5)}}
        .investigation-map-scroll a:focus rect {{stroke:#235f5b;stroke-width:4}}
        .investigation-map-detail {{scroll-margin-top:20px;overflow-wrap:anywhere}}
        .investigation-map-detail:target {{outline:3px solid #3c7770;outline-offset:2px}}
        .map-source-text {{white-space:pre-wrap;overflow-wrap:anywhere}}
        .map-directory {{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:8px;padding-left:22px}}
      </style>
      <section id="investigation-map-top" class="surface">
        <h2>调查关系图</h2>
        <p>{'主持人资料包含尚未公开的信息，不要直接投屏给玩家。' if graph.viewer_role.value == 'keeper' else '仅整理你当前已获知的信息；个人获知不代表全队共享。'}</p>
        <p>连线只代表已登记的关联，不证明因果或证言属实。核验状态来自 Keeper 的记录；没有连线也不代表没有关系。</p>
        <form method="get" action="{escape(base_href, quote=True)}" role="search" aria-label="搜索调查关系图">
          <label>查找人物、线索或证言<input type="search" name="q" maxlength="120" value="{escape(query, quote=True)}" placeholder="姓名、地点或证言关键词"></label>
          <div class="toolbar"><button class="button-button" type="submit">查找资料</button><a class="button-link ghost" href="{escape(base_href, quote=True)}">清空筛选</a></div>
        </form>{feedback}
        <p class="helper">当前视图：{len(graph.nodes)} 项资料 · {len(graph.edges)} 条明确关联。点击节点查看完整正文；窄屏可在图内滚动，或使用文字目录。</p>
        {_diagram(graph, selected.node_id if selected else '') if graph.nodes else '<p class="empty">尚无可绘制的资料；等待主持人开场或明确公开信息。</p>'}
        <details><summary>文字目录</summary><ul class="map-directory">{directory}</ul></details>
        <p class="helper">虚线表示地点资料关联，不代表在此发现；实线表示已登记的在场、对话或摘句关系。人物在场与上次见面分开记录。证言及约定不是自动裁定结果。</p>
        <a href="{escape(base_href, quote=True)}.json">查看当前角色的结构化关系图 JSON</a>
      </section>
      <section class="surface"><h2>资料与关系详情</h2><div class="card-list">{''.join(cards) or '<p class="empty">目前没有可见资料。</p>'}</div></section>
    """
