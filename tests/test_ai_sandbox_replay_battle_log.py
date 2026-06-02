from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_replay_battle_log import (
    annotate_timeline_with_turn_summaries,
    build_replay_battle_log,
)


def test_battle_log_helper_builds_public_safe_round_summary() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")

    round_payload = battle_log.rounds[0].to_payload()

    assert round_payload["round_battle_log_summary"]
    assert "Round 1" in round_payload["round_battle_log_summary"]
    assert "inspect_object" in round_payload["round_battle_log_summary"]
    assert battle_log.not_authoritative is True
    assert battle_log.canonical_state_mutated is False


def test_battle_log_helper_builds_zh_round_summary() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")

    assert "第 1 轮" in battle_log.rounds[0].round_battle_log_summary_zh
    assert "关键行动" in battle_log.rounds[0].round_battle_log_summary_zh


def test_battle_log_helper_builds_next_hook() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")

    assert "archive record" in battle_log.rounds[0].round_next_hook
    assert "object evidence" in battle_log.rounds[0].round_next_hook


def test_battle_log_helper_builds_zh_next_hook() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")

    assert "档案记录" in battle_log.rounds[0].round_next_hook_zh
    assert "展品物证" in battle_log.rounds[0].round_next_hook_zh


def test_per_turn_readable_summary_exists_for_pl_turn() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")
    player_turn = next(row for row in battle_log.turns if row.actor_id == "investigator-1")

    assert "inspect_object" in player_turn.turn_readable_summary
    assert "行动原因" in player_turn.turn_readable_summary_zh


def test_per_turn_readable_summary_exists_for_kp_turn() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")
    keeper_turn = next(row for row in battle_log.turns if row.actor_id == "keeper")

    assert "KP responded with reveal_clue" in keeper_turn.turn_readable_summary
    assert "KP 回应原因" in keeper_turn.turn_readable_summary_zh


def test_battle_log_uses_action_intent_keeper_response_scene_and_reasons() -> None:
    battle_log = build_replay_battle_log(_timeline(), variant="locked-museum")
    text = json.dumps(battle_log.to_payload(), ensure_ascii=False)

    assert "inspect_object" in text
    assert "reveal_clue" in text
    assert "object_examined" in text
    assert "prior KP response reveal_clue" in text
    assert "responds to prior player action inspect_object" in text


@pytest.mark.parametrize(
    ("variant", "expected"),
    (
        ("locked-museum", ("archive", "object", "evidence")),
        ("fog-hotel", ("NPC", "testimony", "social pressure")),
        ("midnight-train", ("movement", "danger", "urgency")),
    ),
)
def test_variant_battle_logs_have_distinct_profiles(
    variant: str,
    expected: tuple[str, str, str],
) -> None:
    battle_log = build_replay_battle_log(_timeline(), variant=variant)
    text = json.dumps(battle_log.to_payload(), ensure_ascii=False)

    for label in expected:
        assert label in text


def test_annotates_timeline_with_turn_readable_summaries() -> None:
    timeline = _timeline()
    battle_log = build_replay_battle_log(timeline, variant="locked-museum")
    annotated = annotate_timeline_with_turn_summaries(timeline, battle_log)

    assert all(row["turn_readable_summary"] for row in annotated)
    assert all(row["turn_readable_summary_zh"] for row in annotated)


def test_battle_log_public_payload_does_not_expose_forbidden_markers() -> None:
    payload_text = json.dumps(
        build_replay_battle_log(_timeline(), variant="fog-hotel").to_payload(),
        ensure_ascii=False,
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
        assert marker not in payload_text


def _timeline() -> list[dict[str, object]]:
    return [
        {
            "event_id": "event-kp-1",
            "round_index": 1,
            "actor_id": "keeper",
            "event_kind": "kp_narration",
            "keeper_response_type": "reveal_clue",
            "keeper_response_type_zh": "揭示线索",
            "keeper_response_reason": "responds to prior player action inspect_object",
            "keeper_response_reason_zh": "回应上一段玩家行动",
            "scene_progression_tag": "object_examined",
            "scene_progression_tag_zh": "检查物件",
            "public_response_summary": "KP reveals a public object clue.",
        },
        {
            "event_id": "event-pl-1",
            "round_index": 1,
            "actor_id": "investigator-1",
            "event_kind": "player_intent",
            "action_intent": "inspect_object",
            "action_intent_zh": "检查物件",
            "action_choice_reason": "prior KP response reveal_clue points at evidence",
            "action_choice_reason_zh": "承接上一段 KP 回应并检查物证",
            "scene_progression_tag": "evidence_linked",
            "scene_progression_tag_zh": "证据串联",
            "public_action_summary": "The investigator checks a public exhibit clue.",
        },
    ]
