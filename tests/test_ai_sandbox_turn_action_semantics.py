from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_turn_action_semantics import (
    KEEPER_RESPONSE_TYPES,
    PLAYER_ACTION_INTENTS,
    SCENE_PROGRESSION_TAGS,
    build_turn_action_semantics,
    summarize_action_semantics,
    top_distribution_labels,
    validate_action_intent,
    validate_keeper_response_type,
    validate_scene_progression_tag,
)


def test_player_turn_semantics_are_public_safe_and_zh_labeled() -> None:
    semantics = build_turn_action_semantics(
        actor_id="investigator-1",
        actor_role="player",
        actor_order=1,
        round_index=1,
        variant="fog-hotel",
    )

    assert semantics["actor_id"] == "investigator-1"
    assert semantics["actor_role"] == "player"
    assert semantics["action_intent"] in PLAYER_ACTION_INTENTS
    assert semantics["action_intent_zh"]
    assert semantics["action_choice_reason"]
    assert semantics["action_choice_reason_zh"]
    assert semantics["public_action_summary"]
    assert semantics["scene_progression_tag"] in SCENE_PROGRESSION_TAGS
    assert semantics["scene_progression_tag_zh"]
    assert semantics["variant_action_profile_match"] is True
    assert semantics["previous_turn_link_present"] is False
    assert semantics["not_authoritative"] is True


def test_keeper_turn_semantics_are_public_safe_and_zh_labeled() -> None:
    semantics = build_turn_action_semantics(
        actor_id="keeper",
        actor_role="keeper",
        actor_order=0,
        round_index=1,
        variant="locked-museum",
    )

    assert semantics["actor_id"] == "keeper"
    assert semantics["actor_role"] == "keeper"
    assert semantics["keeper_response_type"] in KEEPER_RESPONSE_TYPES
    assert semantics["keeper_response_type_zh"]
    assert semantics["keeper_response_reason"]
    assert semantics["keeper_response_reason_zh"]
    assert semantics["public_response_summary"]
    assert semantics["scene_progression_tag"] in SCENE_PROGRESSION_TAGS
    assert semantics["scene_progression_tag_zh"]
    assert semantics["variant_action_profile_match"] is True
    assert semantics["previous_turn_link_present"] is False
    assert semantics["not_authoritative"] is True


@pytest.mark.parametrize(
    ("variant", "expected_intents", "expected_tags"),
    (
        (
            "fog-hotel",
            {"ask_npc", "inspect_scene", "press_for_truth"},
            {"testimony_collected", "npc_pressure_changed", "clue_progressed"},
        ),
        (
            "locked-museum",
            {"inspect_object", "research_archive", "cross_check_clue", "test_hypothesis"},
            {"object_examined", "evidence_linked", "clue_progressed"},
        ),
        (
            "midnight-train",
            {"move_to_location", "ask_npc", "avoid_danger", "press_for_truth"},
            {"location_changed", "danger_escalated", "npc_pressure_changed"},
        ),
    ),
)
def test_variant_profiles_have_distinct_player_intents_and_scene_tags(
    variant: str,
    expected_intents: set[str],
    expected_tags: set[str],
) -> None:
    rows = [
        build_turn_action_semantics(
            actor_id=f"investigator-{index}",
            actor_role="player",
            actor_order=index,
            round_index=1,
            variant=variant,
        )
        for index in range(1, 5)
    ]

    assert expected_intents & {row["action_intent"] for row in rows}
    assert expected_tags & {row["scene_progression_tag"] for row in rows}


def test_semantics_summary_counts_distributions_and_fingerprint() -> None:
    keeper = build_turn_action_semantics(
        actor_id="keeper",
        actor_role="keeper",
        actor_order=0,
        round_index=1,
        variant="fog-hotel",
    )
    first_player = build_turn_action_semantics(
        actor_id="investigator-1",
        actor_role="player",
        actor_order=1,
        round_index=1,
        variant="fog-hotel",
        prior_events=(keeper,),
    )
    second_player = build_turn_action_semantics(
        actor_id="investigator-2",
        actor_role="player",
        actor_order=2,
        round_index=1,
        variant="fog-hotel",
        prior_events=(keeper, first_player),
    )
    events = [keeper, first_player, second_player]

    summary = summarize_action_semantics(events)

    assert summary["has_action_semantics"] is True
    assert summary["player_action_diversity_count"] >= 2
    assert summary["scene_progression_count"] >= 2
    assert summary["action_repetition_count"] == 0
    assert summary["action_diversity_score"] >= 50
    assert summary["action_coherence_score"] >= 50
    assert summary["variant_action_profile_match"] is True
    assert summary["previous_turn_link_present"] is True
    assert summary["not_authoritative"] is True
    assert summary["canonical_state_mutated"] is False
    assert summary["db_written"] is False
    assert summary["review_enqueued"] is False
    assert summary["table_loop_used"] is False
    assert summary["behavior_memory_updated"] is False
    assert summary["action_semantics_fingerprint"]


def test_player_reason_links_to_previous_keeper_response() -> None:
    prior_events = (
        {
            "actor_id": "keeper",
            "metadata": {
                "actor_role": "keeper",
                "keeper_response_type": "reveal_clue",
                "scene_progression_tag": "clue_progressed",
            },
        },
    )

    semantics = build_turn_action_semantics(
        actor_id="investigator-1",
        actor_role="player",
        actor_order=1,
        round_index=2,
        variant="locked-museum",
        prior_events=prior_events,
    )

    assert semantics["action_intent"] in {
        "cross_check_clue",
        "inspect_object",
        "test_hypothesis",
    }
    assert "prior KP response reveal_clue" in semantics["action_choice_reason"]
    assert "承接上一段 KP 回应" in semantics["action_choice_reason_zh"]
    assert semantics["previous_turn_link_present"] is True


def test_player_turn_avoids_adjacent_same_actor_repetition_when_alternative_exists() -> None:
    prior_events = (
        {
            "actor_id": "investigator-1",
            "metadata": {
                "actor_role": "player",
                "action_intent": "research_archive",
                "scene_progression_tag": "object_examined",
            },
        },
    )

    semantics = build_turn_action_semantics(
        actor_id="investigator-1",
        actor_role="player",
        actor_order=1,
        round_index=1,
        variant="locked-museum",
        prior_events=prior_events,
    )

    assert semantics["action_intent"] != "research_archive"


@pytest.mark.parametrize(
    ("action_intent", "expected_responses"),
    (
        ("ask_npc", {"answer_question", "shift_npc_reaction"}),
        ("inspect_object", {"reveal_clue", "complicate_clue"}),
        ("research_archive", {"reveal_clue", "complicate_clue"}),
        ("press_for_truth", {"shift_npc_reaction", "raise_pressure"}),
        ("move_to_location", {"frame_scene", "raise_pressure"}),
        ("test_hypothesis", {"complicate_clue", "reveal_clue"}),
    ),
)
def test_keeper_response_maps_to_previous_player_action(
    action_intent: str,
    expected_responses: set[str],
) -> None:
    prior_events = (
        {
            "actor_id": "investigator-1",
            "metadata": {
                "actor_role": "player",
                "action_intent": action_intent,
                "scene_progression_tag": "clue_progressed",
            },
        },
    )

    semantics = build_turn_action_semantics(
        actor_id="keeper",
        actor_role="keeper",
        actor_order=0,
        round_index=2,
        variant="fog-hotel",
        prior_events=prior_events,
    )

    assert semantics["keeper_response_type"] in expected_responses
    assert f"prior PL action {action_intent}" in semantics["keeper_response_reason"]
    assert "回应上一段 PL 行动" in semantics["keeper_response_reason_zh"]
    assert semantics["previous_turn_link_present"] is True


def test_top_distribution_labels_are_deterministic() -> None:
    assert top_distribution_labels({"b": 2, "a": 2, "c": 1}) == ("a", "b", "c")


def test_invalid_semantic_values_fail_closed() -> None:
    with pytest.raises(ValueError):
        validate_action_intent("invent_authoritative_truth")
    with pytest.raises(ValueError):
        validate_keeper_response_type("mutate_canonical_state")
    with pytest.raises(ValueError):
        validate_scene_progression_tag("leak_secret_truth")


def test_semantics_do_not_include_raw_or_private_markers() -> None:
    text = json.dumps(
        summarize_action_semantics(
            [
                build_turn_action_semantics(
                    actor_id="investigator-1",
                    actor_role="player",
                    actor_order=1,
                    round_index=1,
                    variant="midnight-train",
                )
            ]
        ),
        ensure_ascii=False,
        sort_keys=True,
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in text
