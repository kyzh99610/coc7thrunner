from __future__ import annotations

import pytest

from coc_runner.application.ai_sandbox_npc_claim_memory import (
    NPC_CLAIM_STATUS_ZH,
    build_compact_npc_claim_prompt_context,
    build_npc_claim_memory,
    validate_npc_claim_status,
)


def test_rejects_unknown_npc_claim_status() -> None:
    with pytest.raises(ValueError):
        validate_npc_claim_status("confirmed_truth")


def test_claim_statuses_have_zh_labels() -> None:
    assert NPC_CLAIM_STATUS_ZH["asserted"] == "已提出"
    assert NPC_CLAIM_STATUS_ZH["possibly_contradicted"] == "可能矛盾"


def test_fog_hotel_fallback_tracks_named_npc_claims() -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
    )

    assert memory["npc_claim_memory_version"] == "1.0"
    assert memory["npc_claim_memory_public_safe"] is True
    assert memory["not_authoritative"] is True
    assert memory["named_npc_count"] >= 2
    assert memory["npc_claim_count_total"] >= 1
    assert memory["npc_claim_followup_count"] >= 1
    assert memory["npc_claim_possible_contradiction_count"] >= 1
    assert memory["npc_claim_context_included"] is True
    assert {npc["npc_id"] for npc in memory["named_npcs"]} >= {
        "hotel_clerk",
        "night_manager",
    }


def test_claim_entry_shape_is_public_safe_and_non_authoritative() -> None:
    claim = build_npc_claim_memory(
        _timeline_rows(),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
    )["npc_claim_threads"][0]

    assert claim["claim_id"]
    assert claim["npc_id"]
    assert claim["npc_display_name"]
    assert claim["claim_summary"]
    assert claim["claim_summary_zh"]
    assert claim["claim_status"] in NPC_CLAIM_STATUS_ZH
    assert claim["claim_status_zh"]
    assert claim["source_round"] >= 1
    assert claim["source_actor_id"]
    assert isinstance(claim["supported_by_clue_ids"], list)
    assert isinstance(claim["challenged_by_clue_ids"], list)
    assert isinstance(claim["possible_contradiction_ids"], list)
    assert claim["public_safe"] is True
    assert claim["not_authoritative"] is True


def test_possible_contradiction_is_possible_not_confirmed() -> None:
    contradiction = build_npc_claim_memory(
        _timeline_rows(),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
    )["possible_npc_contradictions"][0]

    assert "Possible" in contradiction["contradiction_summary"]
    assert "可能" in contradiction["contradiction_summary_zh"]
    assert "confirmed" not in contradiction["contradiction_summary"].casefold()
    assert contradiction["public_safe"] is True
    assert contradiction["not_authoritative"] is True


def test_locked_museum_fallback_tracks_security_or_archivist() -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(action="cross_check_clue"),
        continuity_ledger=_ledger(
            related_npc="museum staff or guard",
            related_clue="security-log",
            summary="Museum staff claim may not match the security log.",
            summary_zh="博物馆人员说法可能和安保记录不一致。",
        ),
        variant="locked-museum",
    )

    assert {npc["npc_id"] for npc in memory["named_npcs"]} >= {
        "museum_archivist",
        "security_guard",
    }
    assert memory["npc_claim_count_total"] >= 1
    assert memory["npc_claim_possible_contradiction_count"] >= 1


def test_midnight_train_fallback_tracks_passenger_or_conductor() -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(action="press_for_truth"),
        continuity_ledger=_ledger(
            related_npc="passenger or conductor",
            related_clue="timetable",
            summary="Passenger or conductor claim may conflict with the timetable.",
            summary_zh="乘客或列车员说法可能和时刻表冲突。",
        ),
        variant="midnight-train",
    )

    assert {npc["npc_id"] for npc in memory["named_npcs"]} >= {
        "train_conductor",
        "nervous_passenger",
    }
    assert memory["npc_claim_followup_count"] >= 1


def test_prefers_explicit_scenario_npcs() -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
        scenario_npcs=(
            {
                "npc_id": "npc-night-clerk",
                "display_name": "Night Clerk Lin",
                "relationship_tags": ["witness", "ledger"],
                "metadata": {"public_role": "withholding witness"},
            },
        ),
    )

    assert memory["named_npcs"][0]["npc_id"] == "npc-night-clerk"
    assert memory["named_npcs"][0]["name_source"] == "scenario_npc_ref"


def test_builds_round_updates() -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(rounds=2),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
    )

    assert len(memory["npc_claim_updates_by_round"]) == 2
    assert memory["npc_claim_updates_by_round"][-1]["npc_claim_context_included"] is True


def test_prompt_context_uses_two_to_four_bullets_and_boundaries() -> None:
    context = build_compact_npc_claim_prompt_context(
        _timeline_rows(rounds=3),
        continuity_ledger=_ledger(),
        variant="fog-hotel",
        max_bullets=4,
    )

    bullets = context["compact_npc_claim_context"].split(" | ")
    assert 2 <= len(bullets) <= 4
    assert context["npc_claim_context_included"] == "true"
    assert (
        context["npc_claim_memory_instruction"]
        == "Use named NPC claim memory to maintain continuity."
    )
    assert (
        context["npc_claim_followup_instruction"]
        == "If asking/pressing an NPC, refer to a previous public claim when relevant."
    )
    assert (
        context["npc_claim_contradiction_boundary"]
        == "Do not treat possible contradictions as confirmed truth."
    )
    assert (
        context["npc_claim_secret_boundary"]
        == "Do not invent hidden motives or secret identities."
    )
    assert (
        context["npc_claim_advancement_instruction"]
        == "Advance one NPC claim, open question, or clue thread if possible."
    )


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "canonical_progression",
    ),
)
def test_forbidden_markers_are_not_exposed(marker: str) -> None:
    memory = build_npc_claim_memory(
        _timeline_rows(summary=f"unsafe {marker}"),
        continuity_ledger=_ledger(summary=f"unsafe {marker}"),
        variant="fog-hotel",
    )

    assert marker not in str(memory)
    assert memory["npc_claim_memory_public_safe"] is True


def _timeline_rows(
    *,
    rounds: int = 1,
    action: str = "press_for_truth",
    summary: str = "Investigator presses a hotel witness about the guest ledger.",
) -> list[dict[str, object]]:
    return [
        {
            "event_id": f"event-{round_index}",
            "round_index": round_index,
            "actor_id": "investigator-1",
            "event_kind": "player_intent",
            "action_intent": action,
            "keeper_response_type": "shift_npc_reaction",
            "scene_progression_tag": "testimony_collected",
            "public_action_summary": summary,
            "discovered_clue_refs": ["guest-ledger"],
            "not_authoritative": True,
        }
        for round_index in range(1, rounds + 1)
    ]


def _ledger(
    *,
    related_npc: str = "hotel witness",
    related_clue: str = "guest-ledger",
    summary: str = "Witness claim should be compared with the guest ledger.",
    summary_zh: str = "目击者说法需要和住客登记簿交叉核对。",
) -> dict[str, object]:
    return {
        "ledger_version": "1.0",
        "npc_claims": [
            {
                "item_id": "ledger-npc-claim-1",
                "item_type": "npc_claim",
                "summary": summary,
                "summary_zh": summary_zh,
                "source_round": 1,
                "source_actor_id": "investigator-1",
                "related_npc": related_npc,
                "related_clue": related_clue,
                "confidence": "medium",
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
        "open_questions": [
            {
                "item_id": "ledger-open-question-1",
                "item_type": "open_question",
                "summary": "Which witness claim should be checked next?",
                "summary_zh": "下一步要核对哪条证词？",
                "source_round": 1,
                "source_actor_id": "investigator-1",
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
        "suspected_contradictions": [
            {
                "item_id": "ledger-contradiction-1",
                "item_type": "possible_contradiction",
                "summary": "Witness testimony may contradict the ledger.",
                "summary_zh": "证词可能和登记簿存在矛盾。",
                "source_round": 1,
                "source_actor_id": "investigator-1",
                "related_npc": related_npc,
                "related_clue": related_clue,
                "public_safe": True,
                "not_authoritative": True,
            }
        ],
    }
