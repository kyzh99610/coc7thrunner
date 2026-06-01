from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from coc_runner.application.ai_sandbox_cyber_cricket_telemetry import (
    build_cyber_cricket_telemetry,
)


JsonObject = dict[str, Any]

SUPPORTED_CYBER_CRICKET_TELEMETRY_DIAGNOSTICS = (
    "demo-ready",
    "needs-more-clues",
    "stopped-for-adjudication",
    "needs-more-player-action",
)


def build_cyber_cricket_telemetry_diagnostic_run(
    diagnostic_id: str,
) -> JsonObject:
    """Return a public-safe synthetic run payload for telemetry diagnostics."""

    normalized = str(diagnostic_id or "").strip()
    if normalized == "demo-ready":
        payload = _base_payload(
            diagnostic_id=normalized,
            stop_reason="max_rounds_reached",
            timeline=(
                {
                    "event_id": "diagnostic-round-1-keeper",
                    "round_index": 1,
                    "actor_id": "keeper",
                    "event_kind": "kp_narration",
                    "summary_fingerprint": "diagnostic-kp-demo-ready-summary",
                    "rule_cue_types": ["clue_discovered", "npc_reaction_shift"],
                    "discovered_clue_refs": ["clue-public-ledger"],
                    "uncertain_clue_refs": [],
                },
                {
                    "event_id": "diagnostic-round-1-investigator-1",
                    "round_index": 1,
                    "actor_id": "investigator-1",
                    "event_kind": "player_intent",
                    "summary_fingerprint": "diagnostic-player-demo-ready-summary",
                    "rule_cue_types": [],
                    "discovered_clue_refs": [],
                    "uncertain_clue_refs": [],
                },
            ),
            rule_cue_summary={
                "cue_count": 2,
                "cue_types": ["clue_discovered", "npc_reaction_shift"],
                "stop_reason": None,
                "rule_cue_fingerprint": "diagnostic-rule-cue-demo-ready",
                "clue_progression": {
                    "discovered_clue_refs": ["clue-public-ledger"],
                    "uncertain_clue_refs": [],
                    "remaining_core_clue_count": "0",
                },
            },
        )
        return _with_telemetry(payload)
    if normalized == "needs-more-clues":
        payload = _base_payload(
            diagnostic_id=normalized,
            stop_reason="max_rounds_reached",
            timeline=_timeline_with_player_action(),
            rule_cue_summary={
                "cue_count": 1,
                "cue_types": ["npc_reaction_shift"],
                "stop_reason": None,
                "rule_cue_fingerprint": "diagnostic-rule-cue-needs-more-clues",
                "clue_progression": {
                    "discovered_clue_refs": [],
                    "uncertain_clue_refs": [],
                    "remaining_core_clue_count": "2",
                },
            },
        )
        return _with_telemetry(payload)
    if normalized == "stopped-for-adjudication":
        payload = _base_payload(
            diagnostic_id=normalized,
            stop_reason="keeper_adjudication_needed",
            timeline=_timeline_with_player_action(),
            rule_cue_summary={
                "cue_count": 2,
                "cue_types": ["keeper_adjudication_needed", "clue_missed_or_uncertain"],
                "stop_reason": "keeper_adjudication_needed",
                "rule_cue_fingerprint": "diagnostic-rule-cue-adjudication",
                "clue_progression": {
                    "discovered_clue_refs": ["clue-public-ledger"],
                    "uncertain_clue_refs": ["clue-dangerous-threshold"],
                    "remaining_core_clue_count": "1",
                },
            },
        )
        return _with_telemetry(payload)
    if normalized == "needs-more-player-action":
        payload = _base_payload(
            diagnostic_id=normalized,
            stop_reason="max_rounds_reached",
            timeline=(
                {
                    "event_id": "diagnostic-round-1-keeper",
                    "round_index": 1,
                    "actor_id": "keeper",
                    "event_kind": "kp_narration",
                    "summary_fingerprint": "diagnostic-kp-only-summary",
                    "rule_cue_types": ["clue_discovered"],
                    "discovered_clue_refs": ["clue-public-ledger"],
                    "uncertain_clue_refs": [],
                },
            ),
            rule_cue_summary={
                "cue_count": 1,
                "cue_types": ["clue_discovered"],
                "stop_reason": None,
                "rule_cue_fingerprint": "diagnostic-rule-cue-player-action",
                "clue_progression": {
                    "discovered_clue_refs": ["clue-public-ledger"],
                    "uncertain_clue_refs": [],
                    "remaining_core_clue_count": "1",
                },
            },
        )
        return _with_telemetry(payload)
    raise ValueError("Unsupported cyber-cricket telemetry diagnostic.")


def _with_telemetry(payload: JsonObject) -> JsonObject:
    return {
        **payload,
        "cyber_cricket_telemetry": build_cyber_cricket_telemetry(
            payload,
            replay_viewer_generated=True,
        ),
    }


def _base_payload(
    *,
    diagnostic_id: str,
    stop_reason: str,
    timeline: tuple[Mapping[str, Any], ...],
    rule_cue_summary: Mapping[str, Any],
) -> JsonObject:
    return {
        "diagnostic_id": diagnostic_id,
        "generation_id": f"cyber-cricket-telemetry-diagnostic-{diagnostic_id}",
        "sample_id": "cyber-cricket-telemetry-diagnostic",
        "display_locale": "zh-CN",
        "language_preference": "zh-CN-first",
        "localized_copy_profile": "zh-CN-dev-preview",
        "variant": "diagnostic-example",
        "seed": diagnostic_id,
        "variant_fingerprint": f"diagnostic-variant-{diagnostic_id}",
        "provider_preset": "project-safe-json",
        "provider_request_shape": "project-safe-json",
        "provider_response_shape": "project-safe-json",
        "scenario_artifact_ref": f"diagnostic-scenario-{diagnostic_id}",
        "scenario_artifact_fingerprint": f"diagnostic-scenario-fingerprint-{diagnostic_id}",
        "party_artifact_ref": f"diagnostic-party-{diagnostic_id}",
        "party_artifact_fingerprint": f"diagnostic-party-fingerprint-{diagnostic_id}",
        "generated_scenario_public_premise": (
            "一组调查员在本地沙盒诊断样例中观察线索推进是否足够。"
        ),
        "generated_scenario_public_premise_fingerprint": (
            f"diagnostic-premise-fingerprint-{diagnostic_id}"
        ),
        "scenario_quality_summary": {
            "opening_scene_summary": "开场钩子清楚，但诊断样例刻意削弱某些可看性指标。",
            "location_count": 1,
            "npc_count": 1,
            "clue_count": 1,
            "core_clue_count": 1,
            "red_herring_count": 0,
            "clue_graph_path": "diagnostic-opening-to-review",
        },
        "kp_only_truth_fingerprint": f"diagnostic-kp-truth-fingerprint-{diagnostic_id}",
        "party_roster": (
            {
                "actor_id": "keeper",
                "role": "keeper",
                "display_name": "诊断 KP",
                "keeper_style": "observer-focused",
                "pacing": "diagnostic",
            },
            {
                "actor_id": "investigator-1",
                "role": "player",
                "display_name": "诊断调查员",
                "archetype": "public analyst",
                "occupation": "researcher",
            },
        ),
        "party_quality_summary": {
            "kp_style": "observer-focused",
            "kp_pacing": "diagnostic",
            "kp_safety_boundary": "artifact-only",
            "investigator_public_summaries": (
                {
                    "actor_id": "investigator-1",
                    "display_name": "诊断调查员",
                    "archetype": "public analyst",
                    "occupation": "researcher",
                    "motivation": "验证 telemetry 诊断标签是否稳定",
                    "flaw_or_fear": "过度依赖不完整线索",
                    "personal_hook": "负责检查观察者战报是否可读",
                    "public_summary": "公开安全诊断调查员",
                    "investigation_skills": ("Library Use", "Spot Hidden"),
                },
            ),
        },
        "player_private_preview_actor_ids": ("investigator-1",),
        "run_id": f"diagnostic-run-{diagnostic_id}",
        "players": 1,
        "max_rounds": 1,
        "actor_order": ("keeper", "investigator-1"),
        "actor_call_order": tuple(event["actor_id"] for event in timeline),
        "stop_reason": stop_reason,
        "generation_provider_call_count": 0,
        "run_provider_call_count": len(timeline),
        "total_provider_call_count": len(timeline),
        "retry_count": 0,
        "timeline_count": len(timeline),
        "memory_count": 0,
        "consequence_count": 0,
        "rule_cue_summary": dict(rule_cue_summary),
        "run_fingerprint": f"diagnostic-run-fingerprint-{diagnostic_id}",
        "generation_fingerprint": f"diagnostic-generation-fingerprint-{diagnostic_id}",
        "integrated_fingerprint": f"diagnostic-integrated-fingerprint-{diagnostic_id}",
        "not_authoritative": True,
        "artifact_only": True,
        "sandbox_only": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "requires_human_review_for_handoff": True,
        "provider_mode": "synthetic-diagnostic",
        "mock_provider": True,
        "real_provider_mode": False,
        "actual_http_transport": False,
        "test_http_server": False,
        "real_network_call": False,
        "fake_server_evidence_not_real_success": False,
        "scenario_generated": True,
        "party_generated": True,
        "run_completed": stop_reason == "max_rounds_reached",
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
        "generation_valid": True,
        "loop_ran": True,
        "timeline": tuple(dict(event) for event in timeline),
        "observer_summary": {
            "report_id": f"diagnostic-observer-report-{diagnostic_id}",
            "stop_reason": stop_reason,
            "not_authoritative": True,
        },
        "generation_validation": {"is_valid": True, "violations": []},
        "warnings": [],
    }


def _timeline_with_player_action() -> tuple[Mapping[str, Any], ...]:
    return (
        {
            "event_id": "diagnostic-round-1-keeper",
            "round_index": 1,
            "actor_id": "keeper",
            "event_kind": "kp_narration",
            "summary_fingerprint": "diagnostic-kp-summary",
            "rule_cue_types": ["npc_reaction_shift"],
            "discovered_clue_refs": [],
            "uncertain_clue_refs": [],
        },
        {
            "event_id": "diagnostic-round-1-investigator-1",
            "round_index": 1,
            "actor_id": "investigator-1",
            "event_kind": "player_intent",
            "summary_fingerprint": "diagnostic-player-summary",
            "rule_cue_types": [],
            "discovered_clue_refs": [],
            "uncertain_clue_refs": [],
        },
    )
