from __future__ import annotations

from html import escape
from urllib.parse import quote

from coc_runner.domain.investigation_map import InvestigationMap, InvestigationMapNode, MapNodeKind, MapRelation


# In the order of the columns: places next to clues, people next to what they said.
_KINDS: dict[MapNodeKind, str] = {
    "scene": "地点", "clue": "线索", "npc": "人物", "conversation": "证言与约定", "comparison": "和队友对一对",
}
_BACKWARDS: dict[MapRelation, str] = {
    "scene_clue": "有关的地点", "npc_present": "在这里的人", "npc_statement": "谁说的", "reply": "后来的回应",
    "quoted_from": "我拿它和队友看过",
}


def investigation_map_href(session_id: str, actor_id: str | None = None) -> str:
    role_path = "keeper" if actor_id is None else "investigator/" + quote(actor_id, safe="")
    return f"/app/sessions/{quote(session_id, safe='')}/{role_path}/investigation-map"


def _matches(node: InvestigationMapNode, query: str) -> bool:
    return query.casefold() in " ".join([node.title, node.text, node.status, *node.notes]).casefold()


def _card(node: InvestigationMapNode, graph: InvestigationMap, *, base_href: str, opened: bool, tone: str) -> str:
    by_id = {item.node_id: item for item in graph.nodes}
    related: dict[str, list[InvestigationMapNode]] = {}
    for edge in graph.edges:
        if edge.source == node.node_id:
            related.setdefault(edge.label, []).append(by_id[edge.target])
        elif edge.target == node.node_id:
            related.setdefault(_BACKWARDS[edge.relation], []).append(by_id[edge.source])
    links = "".join(
        f'<li>{escape(label)}：' + "、".join(f'<a href="#{other.node_id}">{escape(other.title)}</a>' for other in others) + "</li>"
        for label, others in related.items()
    )
    notes = "".join(f"<li>{escape(note)}</li>" for note in node.notes)
    outgoing = " ".join(edge.target for edge in graph.edges if edge.source == node.node_id)
    follow = ""
    if node.kind == "comparison":
        url = base_href.removesuffix("/investigation-map") + "/consultations#" + node.node_id
        follow = f'<p><a href="{escape(url)}">回到问答</a></p>'
    return (
        f'<details class="map-card map-{node.kind}{tone}" id="{node.node_id}" name="investigation-map" data-map-links="{outgoing}"'
        f'{" open" if opened else ""}><summary><strong>{escape(node.title)}</strong><span>{escape(node.status)}</span></summary>'
        + ('<p class="helper">以前那场的对话。</p>' if node.from_previous_case else "")
        + (f'<p class="map-source-text">{escape(node.text)}</p>' if node.text else "")
        + (f"<ul>{notes}{links}</ul>" if notes or links else "") + follow + "</details>"
    )


def render_investigation_map(graph: InvestigationMap, *, base_href: str, query: str = "", focus: str = "") -> str:
    query = query.strip()
    results = [node for node in graph.nodes if _matches(node, query)] if query else []
    known = {node.node_id for node in graph.nodes}
    opened = focus if focus in known else results[0].node_id if len(results) == 1 else ""
    found = {node.node_id for node in results}
    feedback = ""
    if focus and focus not in known:
        feedback = '<p class="notice" role="status">图里没有这一项了，请重新选。</p>'
    if query:
        feedback += (
            f'<p role="status">找到 {len(results)} 项：'
            + "、".join(f'<a href="#{node.node_id}">{escape(node.title)}</a>' for node in results) + "</p>"
        ) if results else '<p role="status">没有找到。换个词试试。</p>'
    columns = ""
    for kind, label in _KINDS.items():
        nodes = [node for node in graph.nodes if node.kind == kind]
        if nodes:
            columns += f'<section class="map-column"><h2>{label} <span class="helper">{len(nodes)}</span></h2>' + "".join(
                _card(node, graph, base_href=base_href, opened=node.node_id == opened,
                      tone="" if not query else " found" if node.node_id in found else " faded") for node in nodes) + "</section>"
    clear = f'<a class="button-link ghost" href="{escape(base_href, quote=True)}">清空</a>' if query else ""
    return f"""
      <section id="investigation-map-top" class="surface">
        {'<p class="helper">这里有玩家还不知道的事，不要投屏。</p>' if graph.viewer_role.value == 'keeper' else ''}
        <form class="search-line" method="get" action="{escape(base_href, quote=True)}" role="search" aria-label="搜索调查关系图">
          <input type="search" name="q" maxlength="120" value="{escape(query, quote=True)}" aria-label="查找人物、线索或证言" placeholder="查找人物、线索或证言">
          <button class="button-button secondary" type="submit">查找</button>{clear}
        </form>{feedback}
        <p class="helper">点开一项，看全文和它连着什么。连线只表示有关，不代表谁说的是真的。</p>
      </section>
      {f'<div class="map-board" data-map-board>{columns}</div>' if columns else '<p class="empty">还没有资料。</p>'}
    """
