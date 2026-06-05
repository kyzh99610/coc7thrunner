from __future__ import annotations

import pytest

from coc_runner.application.ai_sandbox_clue_graph_consistency import (
    AiSandboxClueEdge,
    AiSandboxClueNode,
    build_clue_graph_consistency,
    build_compact_clue_graph_prompt_context,
    build_empty_clue_graph_consistency,
    count_orphan_clues,
)


def test_helper_builds_empty_public_safe_graph() -> None:
    graph = build_empty_clue_graph_consistency()

    assert graph["clue_graph_version"] == "1.0"
    assert graph["clue_nodes"] == []
    assert graph["clue_edges"] == []
    assert graph["clue_graph_public_safe"] is True
    assert graph["not_authoritative"] is True


def test_helper_creates_clue_node_from_clue_thread() -> None:
    graph = build_clue_graph_consistency([], continuity_ledger=_ledger())

    assert graph["clue_nodes"]
    assert any(node["clue_type"] in {"document", "testimony"} for node in graph["clue_nodes"])


def test_helper_creates_clue_node_from_testimony() -> None:
    graph = build_clue_graph_consistency(
        [_event(discovered_clue_refs=["witness testimony"])],
        continuity_ledger=_ledger(),
    )

    assert any(node["clue_type"] == "testimony" for node in graph["clue_nodes"])


def test_helper_creates_clue_node_from_document_evidence() -> None:
    graph = build_clue_graph_consistency(
        [_event(discovered_clue_refs=["guest ledger page"])],
        continuity_ledger=_ledger(),
    )

    assert any(node["clue_type"] == "document" for node in graph["clue_nodes"])


def test_helper_links_clue_to_npc_claim_support() -> None:
    graph = build_clue_graph_consistency(
        [_event()],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(status="supported"),
    )

    assert any(edge["relation_type"] == "supports" for edge in graph["clue_edges"])


def test_helper_links_clue_to_npc_claim_challenge() -> None:
    graph = build_clue_graph_consistency(
        [_event()],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(status="challenged"),
    )

    assert any(edge["relation_type"] == "challenges" for edge in graph["clue_edges"])


def test_helper_links_clue_to_open_question() -> None:
    graph = build_clue_graph_consistency(
        [_event()],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(),
    )

    assert graph["open_question_clue_link_count"] >= 1
    assert any(edge["to_target_type"] == "open_question" for edge in graph["clue_edges"])


def test_helper_creates_dependency_edge() -> None:
    graph = build_clue_graph_consistency(
        [_event(discovered_clue_refs=["guest ledger page", "room stain"])],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(),
    )

    assert any(edge["relation_type"] == "depends_on" for edge in graph["clue_edges"])


def test_helper_counts_orphan_clues() -> None:
    node = AiSandboxClueNode(
        clue_id="clue-orphan",
        clue_label="orphan clue",
        clue_label_zh="孤立线索",
        clue_type="document",
        source_round=1,
        source_actor_id="pl-1",
    )

    assert count_orphan_clues([node], []) == 1


def test_invalid_clue_type_fails_closed() -> None:
    with pytest.raises(ValueError):
        AiSandboxClueNode(
            clue_id="bad",
            clue_label="bad",
            clue_label_zh="bad",
            clue_type="bad_type",
            source_round=1,
            source_actor_id="pl-1",
        )


def test_invalid_relation_type_fails_closed() -> None:
    with pytest.raises(ValueError):
        AiSandboxClueEdge(
            edge_id="bad",
            from_clue_id="clue-1",
            to_target_id="claim-1",
            to_target_type="npc_claim",
            relation_type="bad_relation",
            relation_summary="bad",
            relation_summary_zh="bad",
            source_round=1,
        )


def test_graph_items_are_public_safe_and_not_authoritative() -> None:
    graph = build_clue_graph_consistency(
        [_event()],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(),
    )

    assert all(node["public_safe"] is True for node in graph["clue_nodes"])
    assert all(node["not_authoritative"] is True for node in graph["clue_nodes"])
    assert all(edge["public_safe"] is True for edge in graph["clue_edges"])
    assert all(edge["not_authoritative"] is True for edge in graph["clue_edges"])


@pytest.mark.parametrize(
    "marker",
    [
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
    ],
)
def test_forbidden_markers_are_rejected(marker: str) -> None:
    ledger = _ledger()
    ledger["clue_threads"][0]["summary"] = marker

    graph = build_clue_graph_consistency([_event()], continuity_ledger=ledger)

    assert graph["clue_nodes"] == []
    assert graph["clue_graph_public_safe"] is True


def test_compact_prompt_context_contains_boundaries() -> None:
    context = build_compact_clue_graph_prompt_context(
        [_event()],
        continuity_ledger=_ledger(),
        npc_claim_memory=_npc_memory(),
    )

    assert context["clue_graph_context_included"] == "true"
    assert context["clue_graph_advancement_instruction"] == (
        "Use clue graph context to advance one unresolved clue or open question."
    )
    assert context["clue_graph_truth_boundary"] == "Do not invent hidden truth."
    assert context["clue_graph_hypothesis_boundary"] == (
        "Treat clue relations as public hypotheses, not canonical truth."
    )


def _event(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "event_id": "turn-1",
        "round_index": 1,
        "actor_id": "pl-1",
        "action_intent": "cross_check_clue",
        "keeper_response_type": "reveal_clue",
        "scene_progression_tag": "clue_reframed",
        "discovered_clue_refs": ["guest ledger page"],
        "turn_readable_summary": "The investigator compares witness testimony with a guest ledger page.",
    }
    payload.update(overrides)
    return payload


def _ledger() -> dict[str, object]:
    return {
        "ledger_public_safe": True,
        "not_authoritative": True,
        "clue_threads": [
            {
                "item_id": "ledger-clue-1",
                "summary": "guest ledger page contradicts witness testimony",
                "summary_zh": "住客登记簿与证词存在张力",
                "source_round": 1,
                "source_actor_id": "pl-1",
                "related_clue": "guest-ledger",
            }
        ],
        "open_questions": [
            {
                "item_id": "open-question-1",
                "summary": "Which witness claim should be checked next?",
                "summary_zh": "下一步要核对哪条证词？",
                "source_round": 1,
                "source_actor_id": "pl-1",
            }
        ],
        "suspected_contradictions": [
            {
                "item_id": "contradiction-1",
                "summary": "Possible contradiction between testimony and ledger evidence.",
                "summary_zh": "证词与登记簿证据之间可能存在矛盾。",
                "source_round": 1,
                "source_actor_id": "pl-1",
                "related_npc": "hotel_clerk",
            }
        ],
    }


def _npc_memory(*, status: str = "supported") -> dict[str, object]:
    return {
        "npc_claim_memory_public_safe": True,
        "not_authoritative": True,
        "npc_claim_threads": [
            {
                "claim_id": "claim-1",
                "npc_id": "hotel_clerk",
                "npc_display_name": "Hotel clerk",
                "claim_summary": "The guest ledger is complete.",
                "claim_status": status,
                "source_round": 1,
            }
        ],
    }
