from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_investigation_continuity_ledger import (
    LEDGER_ITEM_TYPES,
    build_compact_ledger_prompt_context,
    build_empty_investigation_continuity_ledger,
    build_investigation_continuity_ledger,
    build_ledger_updates_by_round,
    validate_ledger_item_type,
)


def test_ledger_helper_builds_empty_public_safe_ledger() -> None:
    ledger = build_empty_investigation_continuity_ledger()

    assert ledger["ledger_version"] == "1.0"
    assert ledger["ledger_public_safe"] is True
    assert ledger["not_authoritative"] is True


def test_ledger_updates_public_facts_from_battle_log_text() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(turn_readable_summary="Round text establishes public facts.")]
    )

    assert ledger["public_facts"]


def test_fog_hotel_style_turn_adds_npc_claim() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="ask_npc", turn_readable_summary="NPC witness testimony")],
        variant="fog-hotel",
    )

    assert ledger["npc_claims"]
    assert "目击者" in ledger["npc_claims"][0]["summary_zh"]


def test_locked_museum_style_turn_adds_clue_thread() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="research_archive", scene_progression_tag="clue_progressed")],
        variant="locked-museum",
    )

    assert ledger["clue_threads"]
    assert "档案" in ledger["clue_threads"][0]["summary_zh"]


def test_midnight_train_style_turn_adds_location_thread() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="move_to_location", scene_progression_tag="carriage_shift")],
        variant="midnight-train",
    )

    assert ledger["location_threads"]
    assert "车厢" in ledger["location_threads"][0]["summary_zh"]


def test_ledger_creates_open_questions_from_next_hooks() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="cross_check_clue", scene_progression_tag="clue_progressed")]
    )

    assert ledger["open_questions"]
    assert "下一步" in ledger["open_questions"][0]["summary_zh"]


def test_possible_contradictions_are_marked_possible_not_confirmed() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="press_for_truth", turn_readable_summary="witness contradiction")],
        variant="fog-hotel",
    )
    item = ledger["suspected_contradictions"][0]

    assert item["item_type"] == "possible_contradiction"
    assert "Possible contradiction" in item["summary"]
    assert "confirmed" not in item["summary"].casefold()


def test_ledger_items_are_public_safe_and_not_authoritative() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="ask_npc", scene_progression_tag="clue_progressed")]
    )
    items = _all_items(ledger)

    assert items
    assert all(item["public_safe"] is True for item in items)
    assert all(item["not_authoritative"] is True for item in items)


def test_ledger_item_types_are_allowlisted() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(action_intent="ask_npc", scene_progression_tag="clue_progressed")]
    )

    assert {item["item_type"] for item in _all_items(ledger)} <= set(LEDGER_ITEM_TYPES)


def test_invalid_ledger_item_type_fails_closed() -> None:
    with pytest.raises(ValueError):
        validate_ledger_item_type("confirmed_truth")


def test_ledger_does_not_include_forbidden_markers() -> None:
    ledger = build_investigation_continuity_ledger(
        [_event(turn_readable_summary="raw_context private_notes raw_model_output")]
    )
    text = json.dumps(ledger, ensure_ascii=False, sort_keys=True)

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
    ):
        assert marker not in text


def test_compact_prompt_context_contains_continuity_instructions() -> None:
    context = build_compact_ledger_prompt_context(
        [_event(action_intent="ask_npc", scene_progression_tag="clue_progressed")]
    )

    assert context["ledger_context_included"] == "true"
    assert context["do_not_contradict_public_facts"] == "true"
    assert context["advance_one_open_question_if_possible"] == "true"
    assert "do not invent hidden facts" in context["public_ledger_instruction"]


def test_compact_prompt_context_keeps_three_to_five_bullets() -> None:
    context = build_compact_ledger_prompt_context(
        [
            _event(round_index=index, action_intent="ask_npc", scene_progression_tag="clue_progressed")
            for index in range(1, 5)
        ]
    )

    bullets = [item for item in context["compact_ledger_context"].split(" | ") if item]
    assert 3 <= len(bullets) <= 5


def test_ledger_updates_by_round_track_counts() -> None:
    updates = build_ledger_updates_by_round(
        [
            _event(round_index=1, action_intent="ask_npc"),
            _event(round_index=2, action_intent="cross_check_clue"),
        ]
    )

    assert [item["round_index"] for item in updates] == [1, 2]
    assert updates[-1]["open_question_count"] >= 1
    assert updates[-1]["ledger_public_safe"] is True


def _event(**overrides: object) -> dict[str, object]:
    event = {
        "event_id": "event-1",
        "round_index": 1,
        "actor_id": "investigator-1",
        "action_intent": "",
        "keeper_response_type": "",
        "scene_progression_tag": "round_stabilized",
        "turn_readable_summary": "A public-safe turn summary.",
        "turn_readable_summary_zh": "公开安全的回合摘要。",
        "public_action_summary": "public action",
        "public_response_summary": "",
        "discovered_clue_refs": [],
        "uncertain_clue_refs": [],
    }
    event.update(overrides)
    return event


def _all_items(ledger: dict[str, object]) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for key in (
        "public_facts",
        "npc_claims",
        "clue_threads",
        "open_questions",
        "suspected_contradictions",
        "location_threads",
        "pressure_threads",
        "next_investigation_priorities",
    ):
        items.extend(ledger.get(key) or [])
    return items
