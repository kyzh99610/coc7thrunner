from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_replay_highlights import (
    HIGHLIGHT_TYPES,
    build_operator_replay_highlights,
    validate_highlight_type,
)


def test_highlight_helper_builds_three_to_five_public_safe_highlights() -> None:
    highlights = build_operator_replay_highlights(
        variant="locked-museum",
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary("locked-museum"),
        round_battle_logs=_round_battle_logs("locked-museum"),
        telemetry={"run_quality_label": "demo-ready", "run_quality_label_zh": "可展示 Demo"},
    )

    assert 3 <= len(highlights.highlights) <= 5
    assert all(item.public_safe is True for item in highlights.highlights)
    assert all(item.not_authoritative is True for item in highlights.highlights)
    assert highlights.operator_highlights_present is True
    assert highlights.handoff_notes_present is True
    assert highlights.operator_attention_item_count >= 2


def test_highlight_helper_builds_fallback_highlights_for_sparse_run() -> None:
    highlights = build_operator_replay_highlights(
        variant="fog-hotel",
        timeline=[],
        battle_log_summary={},
        round_battle_logs=[],
        telemetry={},
    )

    assert len(highlights.highlights) == 2
    assert {item.highlight_type for item in highlights.highlights} == {
        "opening_hook",
        "handoff_attention",
    }


def test_every_highlight_has_required_public_fields() -> None:
    payload = build_operator_replay_highlights(
        variant="locked-museum",
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary("locked-museum"),
        round_battle_logs=_round_battle_logs("locked-museum"),
        telemetry={},
    ).to_payload()

    for item in payload["operator_replay_highlights"]:
        assert item["highlight_type"]
        assert item["highlight_type_zh"]
        assert item["summary"]
        assert item["summary_zh"]
        assert item["source_round"] >= 1
        assert item["public_safe"] is True
        assert item["not_authoritative"] is True


def test_highlight_ordering_is_deterministic() -> None:
    first = build_operator_replay_highlights(
        variant="midnight-train",
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary("midnight-train"),
        round_battle_logs=_round_battle_logs("midnight-train"),
        telemetry={},
    )
    second = build_operator_replay_highlights(
        variant="midnight-train",
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary("midnight-train"),
        round_battle_logs=_round_battle_logs("midnight-train"),
        telemetry={},
    )

    assert [item.highlight_type for item in first.highlights] == [
        item.highlight_type for item in second.highlights
    ]
    assert first.highlights_fingerprint == second.highlights_fingerprint


def test_highlight_types_are_allowlisted() -> None:
    highlights = build_operator_replay_highlights(
        variant="locked-museum",
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary("locked-museum"),
        round_battle_logs=_round_battle_logs("locked-museum"),
        telemetry={},
    )

    assert {item.highlight_type for item in highlights.highlights} <= set(HIGHLIGHT_TYPES)


def test_invalid_highlight_type_is_rejected() -> None:
    with pytest.raises(ValueError):
        validate_highlight_type("raw_secret_dump")


@pytest.mark.parametrize(
    ("variant", "expected"),
    (
        ("fog-hotel", ("NPC", "testimony", "social pressure")),
        ("locked-museum", ("archive", "object", "evidence")),
        ("midnight-train", ("movement", "danger", "urgency")),
    ),
)
def test_variant_specific_highlights_have_distinct_style(
    variant: str,
    expected: tuple[str, str, str],
) -> None:
    highlights = build_operator_replay_highlights(
        variant=variant,
        timeline=_timeline(),
        battle_log_summary=_battle_log_summary(variant),
        round_battle_logs=_round_battle_logs(variant),
        telemetry={},
    )
    text = json.dumps(highlights.to_payload(), ensure_ascii=False)

    for label in expected:
        assert label in text


def test_highlight_payload_does_not_expose_forbidden_markers() -> None:
    text = json.dumps(
        build_operator_replay_highlights(
            variant="fog-hotel",
            timeline=_timeline(),
            battle_log_summary=_battle_log_summary("fog-hotel"),
            round_battle_logs=_round_battle_logs("fog-hotel"),
            telemetry={},
        ).to_payload(),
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
        assert marker not in text


def _timeline() -> list[dict[str, object]]:
    return [
        {
            "event_id": "event-kp-1",
            "round_index": 1,
            "actor_id": "keeper",
            "actor_role": "keeper",
            "keeper_response_type": "reveal_clue",
            "keeper_response_type_zh": "揭示线索",
            "keeper_response_reason": "responds to public evidence check",
            "keeper_response_reason_zh": "回应公开物证检查",
            "scene_progression_tag": "opening_hook",
            "scene_progression_tag_zh": "开场钩子",
            "turn_readable_summary": "KP revealed a public clue.",
            "turn_readable_summary_zh": "KP 揭示了一条公开线索。",
        },
        {
            "event_id": "event-pl-1",
            "round_index": 1,
            "actor_id": "investigator-1",
            "actor_role": "player",
            "action_intent": "inspect_object",
            "action_intent_zh": "检查物件",
            "action_choice_reason": "prior KP response reveal_clue points at evidence",
            "action_choice_reason_zh": "承接上一段 KP 回应并检查物证",
            "scene_progression_tag": "object_examined",
            "scene_progression_tag_zh": "检查物件",
            "turn_readable_summary": "The investigator inspected public evidence.",
            "turn_readable_summary_zh": "调查员检查了公开物证。",
        },
    ]


def _battle_log_summary(variant: str) -> dict[str, object]:
    return {
        "variant": variant,
        "battle_log_summary_present": True,
        "round_next_hook_present": True,
        "battle_log_profile": f"{variant} public-safe battle-log profile",
    }


def _round_battle_logs(variant: str) -> list[dict[str, object]]:
    style = {
        "fog-hotel": "NPC testimony and social pressure",
        "locked-museum": "archive object evidence",
        "midnight-train": "movement danger urgency",
    }.get(variant, "NPC testimony and social pressure")
    return [
        {
            "round_index": 1,
            "round_battle_log_summary": f"Round 1 uses {style}.",
            "round_battle_log_summary_zh": f"第 1 轮使用 {style}。",
            "round_next_hook": f"Follow {style} into the next public clue.",
            "round_next_hook_zh": f"继续沿着 {style} 推进下一条公开线索。",
        }
    ]
