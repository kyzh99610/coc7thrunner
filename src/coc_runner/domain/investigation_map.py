from __future__ import annotations

from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, Field

from coc_runner.domain.document_consultation import ComparisonSource
from coc_runner.domain.models import InvestigatorView, LanguagePreference, ViewerRole
from coc_runner.domain.npc_conversation import KIND_LABELS, STATUS_LABELS


MapNodeKind = Literal["scene", "npc", "clue", "conversation", "comparison"]
MapRelation = Literal["scene_clue", "npc_present", "npc_statement", "reply", "quoted_from"]


class InvestigationMapNode(BaseModel):
    node_id: str
    kind: MapNodeKind
    title: str
    text: str = ""
    status: str = ""
    notes: list[str] = Field(default_factory=list)
    from_previous_case: bool = False


class InvestigationMapEdge(BaseModel):
    source: str
    target: str
    relation: MapRelation
    label: str


class InvestigationMap(BaseModel):
    session_id: str
    state_version: int
    title: str
    viewer_role: ViewerRole
    viewer_id: str | None
    language_preference: LanguagePreference
    read_only: Literal[True] = True
    nodes: list[InvestigationMapNode]
    edges: list[InvestigationMapEdge]


def map_node_id(kind: MapNodeKind, source_id: str) -> str:
    # Stable across sorting and refreshes, without putting source IDs into HTML anchors.
    return "map-" + sha256(f"{kind}:{source_id}".encode("utf-8")).hexdigest()[:32]


def build_investigation_map(
    view: InvestigatorView, *, comparisons: dict[str, ComparisonSource] | None = None,
) -> InvestigationMap:
    """Project only the supplied role-scoped view, never the raw session or draft."""
    nodes: dict[str, InvestigationMapNode] = {}
    edges: dict[tuple[str, str, MapRelation], InvestigationMapEdge] = {}

    def add_node(kind: MapNodeKind, source_id: str, **content: object) -> str:
        node_id = map_node_id(kind, source_id)
        nodes[node_id] = InvestigationMapNode(node_id=node_id, kind=kind, **content)
        return node_id

    def connect(source: str, target: str, relation: MapRelation, label: str) -> None:
        # Hidden endpoints must not survive as dangling edges, counts, or identifiers.
        if source in nodes and target in nodes:
            edges[(source, target, relation)] = InvestigationMapEdge(
                source=source, target=target, relation=relation, label=label,
            )

    for scene in view.scenario.scenes:
        add_node("scene", scene.scene_id, title=scene.title, text=scene.summary,
                 status="当前地点" if scene.scene_id == view.current_scene.scene_id else "已登记地点")
    clue_statuses = {
        "undiscovered": "尚未发现（主持人资料）", "discovered": "已发现",
        "partially_understood": "部分理解", "shared_with_party": "已共享",
        "private_to_actor": "个人获知",
    }
    for clue in view.scenario.clues:
        add_node("clue", clue.clue_id, title=clue.title, text=clue.text,
                 status=clue_statuses[clue.status.value], notes=[
                     "可见范围：" + ("全桌公开" if clue.visibility_scope.value == "public" else
                                    "仅主持人" if clue.visibility_scope.value == "kp_only" else "明确授权可见"),
                 ])
    projection = view.canonical_projection
    stance_labels = {"neutral": "中立", "guarded": "戒备", "friendly": "友善", "hostile": "敌对",
                     "suspicious": "怀疑", "cooperative": "愿意配合"}
    for npc in projection.npcs if projection is not None else []:
        notes = [stance_labels.get(npc.stance, npc.stance)]
        if npc.last_seen_scene_title:
            notes.append(f"上次见于：{npc.last_seen_scene_title}（不代表当前位置）")
        add_node("npc", npc.npc_id, title=npc.name or "已登记人物", text=npc.role or "",
                 status="在场" if npc.present_in_scene else "当前是否在场未确认", notes=notes)
    for record in view.visible_npc_conversations:
        npc_key = map_node_id("npc", record.npc_id)
        if npc_key not in nodes:
            add_node("npc", record.npc_id, title=record.npc_name, status="来自已知对话，当前位置未知")
        notes = list(record.follow_up_notes)
        if record.relayed_by:
            notes.insert(0, f"由 {record.relayed_by} 转述；不是亲耳听见。")
        short_text = record.text[:32] + ("…" if len(record.text) > 32 else "")
        add_node("conversation", record.record_id, title=f"{record.npc_name} · {KIND_LABELS[record.kind]}：{short_text}",
                 text=record.text, status=STATUS_LABELS[record.status], notes=notes,
                 from_previous_case=record.source_session_id != view.session_id)
    for scene in view.scenario.scenes:
        for clue_id in scene.linked_clue_ids:
            connect(map_node_id("scene", scene.scene_id), map_node_id("clue", clue_id),
                    "scene_clue", "地点资料关联，不等于在此发现")
    for npc in projection.npcs if projection is not None else []:
        if npc.present_in_scene and npc.active_scene_id:
            connect(map_node_id("npc", npc.npc_id), map_node_id("scene", npc.active_scene_id),
                    "npc_present", "当前在场")
    for record in view.visible_npc_conversations:
        source = map_node_id("conversation", record.record_id)
        connect(map_node_id("npc", record.npc_id), source, "npc_statement", "说过 / 作出约定")
        if record.reply_to_record_id:
            connect(source, map_node_id("conversation", record.reply_to_record_id), "reply", "回应旧记录")
    if comparisons and view.viewer_role == ViewerRole.INVESTIGATOR:
        names = {p.actor_id: p.display_name for p in view.participants}
        for receipt in view.visible_notebook_communications:
            ref = comparisons.get(receipt.share_id)
            if not ref or ref.reader != view.viewer_id or receipt.source_session_id != view.session_id:
                continue
            node = add_node("comparison", ref.thread, title=f'{names.get(ref.peer, "队友")} · {receipt.title}',
                            text=receipt.text, status="两人私下核对 · 看法未经证实")
            connect(node, map_node_id(ref.source_kind, ref.source_id), "quoted_from", "我出示的摘句来自")
    return InvestigationMap(
        session_id=view.session_id, state_version=view.state_version, title=view.scenario.title,
        viewer_role=view.viewer_role, viewer_id=view.viewer_id, language_preference=view.language_preference,
        nodes=list(nodes.values()), edges=list(edges.values()),
    )
