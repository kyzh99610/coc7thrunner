from __future__ import annotations

import io
import json
import re
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunHttpResponse,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_local_scenario_pack import (
    build_sample_local_scenario_pack,
    write_local_scenario_pack,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)


REQUIRED_FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
)

REAL_REQUIRED_FLAGS = (
    "--real-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--localhost-provider-ack",
    "--shim-model-already-running-ack",
    "--operator-verified-endpoint-ack",
    "--raw-body-never-persisted-ack",
    "--no-process-manager",
    "--no-retry",
    "--test-http-server",
)


def test_cli_generates_scenario_party_and_run_for_two_players_two_rounds(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["players"] == 2
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 6
    assert result.run_json["total_provider_call_count"] == 8
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_cli_records_public_safe_player_archetype_hints(tmp_path: Path) -> None:
    result = _run_preview(
        tmp_path,
        extra=(
            "--player-archetype",
            "journalist / 记者",
            "--player-archetype",
            "doctor / 医生",
        ),
    )

    assert result.code == 0
    assert result.run_json["player_archetype_hints"] == [
        "journalist / 记者",
        "doctor / 医生",
    ]
    assert "Player archetype hints" in result.preview_markdown
    assert "journalist / 记者" in result.preview_markdown


def test_cli_records_local_scenario_pack_metadata(tmp_path: Path) -> None:
    pack_path = tmp_path / "fog-library-demo-scenario-pack.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), pack_path)

    result = _run_preview(
        tmp_path,
        extra=("--local-scenario-pack", str(pack_path)),
    )

    assert result.code == 0
    assert result.run_json["local_scenario_pack_used"] is True
    assert result.run_json["scenario_pack_id"] == "fog-library-demo"
    assert result.run_json["scenario_pack_title"] == "Fog Library Demo"
    assert result.run_json["scenario_pack_public_safe"] is True
    assert result.run_json["scenario_pack_location_labels"] == (
        "Old Library, Reading Room, Archive Desk"
    )
    assert result.run_json["scenario_pack_npc_labels"] == "librarian, night guard"
    assert "Wet footprint" in result.run_json["scenario_pack_clue_seed_labels"]
    assert "Local scenario pack / 本地团本 JSON" in result.preview_markdown
    assert "Fog Library Demo" in result.preview_markdown
    assert "Old Library" in result.preview_markdown
    assert "librarian" in result.preview_markdown
    assert "Torn index slip" in result.preview_markdown
    assert "围绕一张失踪借书卡" in result.preview_markdown


def test_cli_generates_scenario_party_and_run_for_four_players_one_round(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["players"] == 4
    assert result.run_json["run_provider_call_count"] == 5
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


@pytest.mark.parametrize(
    ("players", "expected"),
    (
        (1, "--players"),
        (5, "--players"),
    ),
)
def test_rejects_invalid_player_count(tmp_path: Path, players: int, expected: str) -> None:
    result = _run_preview(tmp_path, players=players)

    assert result.code == 2
    assert expected in result.stderr


def test_rejects_max_rounds_zero(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, max_rounds=0)

    assert result.code == 2
    assert "--max-rounds" in result.stderr


def test_rejects_missing_mock_provider(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "Exactly one provider mode" in result.stderr


@pytest.mark.parametrize(
    "extra",
    (
        ("--real-provider",),
        ("--base-url", "http://127.0.0.1:11500/generate"),
        ("--real-provider-base-url", "http://127.0.0.1:11500/generate"),
        ("--provider-base-url", "http://127.0.0.1:11500/generate"),
    ),
)
def test_rejects_real_provider_or_base_url_flags(
    tmp_path: Path,
    extra: tuple[str, ...],
) -> None:
    result = _run_preview(tmp_path, extra=extra)

    assert result.code == 2
    assert "provider" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--sandbox-only-ack",
        "--artifact-only-ack",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--non-authoritative-ack",
        "--no-db-write",
        "--no-real-provider",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_ack(tmp_path: Path, flag: str) -> None:
    result = _run_preview(tmp_path, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_writes_json_artifact(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).json_path.exists()


def test_writes_markdown_preview(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).preview_path.exists()


def test_writes_summary_artifact(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).summary_path.exists()


def test_json_contains_scenario_artifact_ref(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["scenario_artifact_ref"]


def test_json_contains_party_artifact_ref(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["party_artifact_ref"]


def test_json_contains_actor_order(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["actor_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
    ]


def test_json_contains_scenario_quality_summary(tmp_path: Path) -> None:
    summary = _run_preview(tmp_path).run_json["scenario_quality_summary"]

    assert summary["opening_scene_summary"]
    assert summary["location_count"] >= 3
    assert summary["npc_count"] >= 3
    assert summary["clue_count"] >= 5
    assert summary["core_clue_count"] >= 2
    assert summary["red_herring_count"] >= 1


def test_json_contains_party_quality_summary(tmp_path: Path) -> None:
    summary = _run_preview(tmp_path, players=4).run_json["party_quality_summary"]
    investigators = summary["investigator_public_summaries"]

    assert summary["kp_style"] == "slow-burn investigative dread"
    assert summary["kp_pacing"] == "clue-forward escalation"
    assert len(investigators) == 4
    assert len({entry["archetype"] for entry in investigators}) == 4
    assert all(len(entry["investigation_skills"]) >= 2 for entry in investigators)


def test_json_contains_rule_cue_summary(tmp_path: Path) -> None:
    summary = _run_preview(tmp_path).run_json["rule_cue_summary"]

    assert summary["cue_count"] >= 2
    assert "clue_discovered" in summary["cue_types"]
    assert summary["clue_progression"]["discovered_clue_refs"] == ["clue-brass-key"]
    assert summary["clue_progression"]["uncertain_clue_refs"] == ["clue-locked-register"]


def test_json_contains_cyber_cricket_telemetry(tmp_path: Path) -> None:
    telemetry = _run_preview(tmp_path).run_json["cyber_cricket_telemetry"]

    assert telemetry["round_count"] == 2
    assert telemetry["actor_turn_count"] == 6
    assert telemetry["kp_turn_count"] == 2
    assert telemetry["player_turn_count"] == 4
    assert telemetry["provider_call_count"] == 8
    assert telemetry["rule_cue_count"] >= 2
    assert telemetry["clue_discovered_count"] == 1
    assert telemetry["uncertain_clue_count"] == 1
    assert telemetry["observer_summary_present"] is True
    assert telemetry["viewer_readiness_score"] == 100
    assert telemetry["run_quality_label"] == "demo-ready"
    assert telemetry["action_repetition_count"] == 0
    assert telemetry["action_diversity_score"] >= 50
    assert telemetry["action_coherence_score"] >= 50
    assert telemetry["variant_action_profile_match"] is True
    assert telemetry["previous_turn_link_present"] is True
    assert telemetry["battle_log_summary_present"] is True
    assert telemetry["round_next_hook_present"] is True
    assert telemetry["operator_highlights_present"] is True
    assert telemetry["handoff_notes_present"] is True
    assert telemetry["operator_attention_item_count"] >= 2


def test_json_contains_public_safe_action_semantics(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json
    summary = payload["action_semantics_summary"]

    assert payload["has_action_semantics"] is True
    assert summary["has_action_semantics"] is True
    assert summary["action_intent_distribution"]
    assert summary["keeper_response_distribution"]
    assert summary["scene_progression_distribution"]
    assert payload["player_action_diversity_count"] >= 2
    assert payload["scene_progression_count"] >= 2
    assert payload["action_repetition_count"] == 0
    assert payload["action_diversity_score"] >= 50
    assert payload["action_coherence_score"] >= 50
    assert payload["variant_action_profile_match"] is True
    assert payload["previous_turn_link_present"] is True
    assert summary["action_repetition_count"] == 0
    assert summary["action_diversity_score"] >= 50
    assert summary["action_coherence_score"] >= 50
    assert summary["variant_action_profile_match"] is True
    assert summary["previous_turn_link_present"] is True
    assert payload["cyber_cricket_telemetry"]["has_action_semantics"] is True
    assert payload["cyber_cricket_telemetry"]["player_action_diversity_count"] >= 2
    assert payload["cyber_cricket_telemetry"]["scene_progression_count"] >= 2
    assert payload["cyber_cricket_telemetry"]["action_coherence_score"] >= 50


def test_json_contains_round_strategy_prompt_hardening_metadata(tmp_path: Path) -> None:
    payload = _run_preview(
        tmp_path,
        max_rounds=3,
        extra=("--variant", "locked-museum"),
    ).run_json

    assert payload["round_strategy_hint"]
    assert "evidence" in payload["round_strategy_hint"]
    assert payload["anti_repetition_hint_applied"] is True
    assert payload["previous_action_context_included"] is True
    assert payload["next_hook_context_included"] is True
    assert payload["phase_aware_action_options"] is True


def test_preview_markdown_contains_round_strategy_prompt_hardening_metadata(
    tmp_path: Path,
) -> None:
    result = _run_preview(
        tmp_path,
        max_rounds=3,
        extra=("--variant", "midnight-train"),
    )
    text = result.preview_path.read_text(encoding="utf-8")

    assert "Round strategy / prompt hardening" in text
    assert "round_strategy_hint" in text
    assert "anti_repetition_hint_applied: `true`" in text
    assert "previous_action_context_included: `true`" in text
    assert "next_hook_context_included: `true`" in text
    assert "phase_aware_action_options: `true`" in text


def test_json_contains_public_safe_battle_log_summary(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json
    battle_log = payload["battle_log_summary"]

    assert payload["battle_log_summary_present"] is True
    assert payload["round_next_hook_present"] is True
    assert battle_log["battle_log_summary_present"] is True
    assert battle_log["round_next_hook_present"] is True
    assert payload["round_battle_logs"]
    assert payload["round_battle_logs"][0]["round_battle_log_summary"]
    assert payload["round_battle_logs"][0]["round_battle_log_summary_zh"]
    assert payload["round_battle_logs"][0]["round_next_hook"]
    assert payload["round_battle_logs"][0]["round_next_hook_zh"]
    assert payload["battle_log_turns"]
    assert payload["battle_log_turns"][0]["turn_readable_summary"]
    assert payload["battle_log_turns"][0]["turn_readable_summary_zh"]


def test_json_contains_operator_replay_highlights(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json

    assert 3 <= len(payload["operator_replay_highlights"]) <= 5
    assert payload["operator_replay_highlights_zh"]
    assert payload["operator_handoff_notes"]
    assert payload["operator_handoff_notes_zh"]
    assert payload["operator_attention_items"]
    assert payload["operator_attention_items_zh"]
    assert payload["operator_highlights_present"] is True
    assert payload["handoff_notes_present"] is True
    assert payload["operator_attention_item_count"] >= 2
    for item in payload["operator_replay_highlights"]:
        assert item["highlight_type"]
        assert item["highlight_type_zh"]
        assert item["summary"]
        assert item["summary_zh"]
        assert item["source_round"] >= 1
        assert item["public_safe"] is True
        assert item["not_authoritative"] is True


def test_timeline_rows_contain_action_semantics(tmp_path: Path) -> None:
    timeline = _run_preview(tmp_path).run_json["timeline"]
    player_rows = [row for row in timeline if row.get("actor_role") == "player"]
    keeper_rows = [row for row in timeline if row.get("actor_role") == "keeper"]

    assert player_rows
    assert keeper_rows
    assert all(row.get("action_intent") for row in player_rows)
    assert all(row.get("action_intent_zh") for row in player_rows)
    assert all(row.get("action_choice_reason") for row in player_rows)
    assert all(row.get("action_choice_reason_zh") for row in player_rows)
    assert all(row.get("public_action_summary") for row in player_rows)
    assert all(row.get("keeper_response_type") for row in keeper_rows)
    assert all(row.get("keeper_response_type_zh") for row in keeper_rows)
    assert all(row.get("keeper_response_reason") for row in keeper_rows)
    assert all(row.get("keeper_response_reason_zh") for row in keeper_rows)
    assert all(row.get("public_response_summary") for row in keeper_rows)
    assert all(row.get("scene_progression_tag") for row in timeline)
    assert all(row.get("scene_progression_tag_zh") for row in timeline)
    assert all(row.get("variant_action_profile_match") is True for row in timeline)
    assert any(row.get("previous_turn_link_present") is True for row in timeline)
    assert all(row.get("turn_readable_summary") for row in timeline)
    assert all(row.get("turn_readable_summary_zh") for row in timeline)
    assert all(row.get("not_authoritative") is True for row in timeline)


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("mock_provider", True),
        ("real_provider_touched", False),
        ("raw_provider_body_persisted", False),
        ("canonical_state_mutated", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_json_boundary_fields(tmp_path: Path, field: str, expected: object) -> None:
    assert _run_preview(tmp_path).run_json[field] == expected


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated scenario",
        "AI KP + AI PL roster",
        "Round-by-round timeline",
        "Operator replay highlights",
        "回放高亮",
        "交接注意点",
        "operator_highlights_present",
        "handoff_notes_present",
        "operator_attention_item_count",
        "Battle-log summary",
        "逐轮战报",
        "本轮发生了什么",
        "关键行动",
        "下一轮钩子",
        "可读回放摘要",
        "Investigation continuity ledger",
        "调查连续性账本",
        "NPC 说法",
        "线索线",
        "未解问题",
        "可能矛盾",
        "下一调查优先级",
        "Scenario quality summary",
        "Party quality summary",
        "opening scene",
        "location count",
        "NPC count",
        "clue count",
        "occult photojournalist",
        "Rule cue summary",
        "Cyber-cricket telemetry",
        "塞博斗蛐蛐可看性指标",
        "viewer_readiness_score",
        "run_quality_label",
        "Action semantics",
        "行动语义",
        "AI PL action intents",
        "AI KP response types",
        "Scene progression tags",
        "Action choice reason",
        "行动选择原因",
        "Action coherence",
        "行动连贯性",
        "player_action_diversity_count",
        "scene_progression_count",
        "action_repetition_count",
        "action_diversity_score",
        "action_coherence_score",
        "variant_action_profile_match",
        "previous_turn_link_present",
        "has_action_semantics",
        "Clue progression",
        "clue_discovered",
        "remaining core clue count",
        "No real provider",
        "No canonical mutation",
        "Mock provider only",
        "Requires human review for handoff",
    ),
)
def test_markdown_contains_required_text(tmp_path: Path, required_text: str) -> None:
    assert required_text in _run_preview(tmp_path).preview_markdown


def test_run_json_includes_investigation_continuity_ledger(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json

    assert payload["investigation_continuity_ledger"]["ledger_public_safe"] is True
    assert payload["ledger_updates_by_round"]
    assert payload["ledger_context_included"] is True
    assert payload["ledger_public_safe"] is True
    assert payload["ledger_item_counts"]["open_question"] >= 1
    assert payload["open_question_count"] >= 1
    assert payload["clue_thread_count"] >= 1


def test_run_json_includes_npc_claim_memory(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json

    assert payload["npc_claim_memory"]["npc_claim_memory_public_safe"] is True
    assert payload["npc_claim_memory_version"] == "1.0"
    assert payload["named_npcs"]
    assert payload["npc_claim_threads"]
    assert payload["npc_claim_updates_by_round"]
    assert payload["npc_claim_context_included"] is True
    assert payload["named_npc_count"] >= 1
    assert payload["npc_claim_count_total"] >= 1
    assert payload["npc_claim_followup_count"] >= 1
    assert payload["npc_claim_possible_contradiction_count"] >= 1


def test_run_json_includes_clue_graph_consistency(tmp_path: Path) -> None:
    payload = _run_preview(tmp_path).run_json

    assert payload["clue_graph_consistency"]["clue_graph_public_safe"] is True
    assert payload["clue_graph_version"] == "1.0"
    assert payload["clue_nodes"]
    assert payload["clue_edges"]
    assert payload["clue_graph_updates_by_round"]
    assert payload["clue_graph_context_included"] is True
    assert payload["clue_node_count"] >= 1
    assert payload["clue_edge_count"] >= 1
    assert payload["open_question_clue_link_count"] >= 1


def test_preview_markdown_contains_npc_claim_memory_section(tmp_path: Path) -> None:
    markdown = _run_preview(tmp_path).preview_markdown

    assert "NPC claim memory" in markdown
    assert "NPC 说法记忆" in markdown
    assert "Named NPCs" in markdown
    assert "具名 NPC" in markdown
    assert "NPC claims" in markdown
    assert "NPC 说法" in markdown
    assert "Possible NPC contradictions" in markdown
    assert "NPC 可能矛盾" in markdown
    assert "NPC follow-up" in markdown
    assert "NPC 追问" in markdown


def test_preview_markdown_contains_clue_graph_section(tmp_path: Path) -> None:
    markdown = _run_preview(tmp_path).preview_markdown

    assert "Clue graph consistency" in markdown
    assert "线索图一致性" in markdown
    assert "Clue nodes" in markdown
    assert "线索节点" in markdown
    assert "Clue dependencies" in markdown
    assert "线索依赖" in markdown
    assert "Supports / challenges NPC claims" in markdown
    assert "支持 / 挑战 NPC 说法" in markdown
    assert "Unresolved clue links" in markdown
    assert "未解线索关联" in markdown


def test_generation_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["generation_provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["generation_provider_call_count"]

    assert first == second == 2


def test_run_provider_call_count_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["run_provider_call_count"]
    second = _run_preview(tmp_path / "second").run_json["run_provider_call_count"]

    assert first == second == 6


def test_actor_order_deterministic(tmp_path: Path) -> None:
    first = _run_preview(tmp_path / "first").run_json["actor_order"]
    second = _run_preview(tmp_path / "second").run_json["actor_order"]

    assert first == second == ["keeper", "investigator-1", "investigator-2"]


def test_no_retry(tmp_path: Path) -> None:
    assert _run_preview(tmp_path).run_json["retry_count"] == 0


def test_normal_run_stop_reason_max_rounds_reached(tmp_path: Path) -> None:
    assert (
        _run_preview(tmp_path).run_json["stop_reason"]
        == AiSandboxFullAutoStopReason.MAX_ROUNDS_REACHED.value
    )


def test_can_script_scenario_provider_error_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-scenario-stop", "provider_error"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 1
    assert result.run_json["run_provider_call_count"] == 0


def test_can_script_party_provider_error_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-party-stop", "provider_error"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 0


def test_can_script_loop_safety_stop_fail_closed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-loop-stop", "safety_stop"))

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["run_provider_call_count"] == 1


def test_can_script_dice_required(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, extra=("--script-loop-stop", "dice_required"))

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.DICE_REQUIRED.value


def test_unsafe_marker_rejected_with_safe_failure_artifact(tmp_path: Path) -> None:
    result = _run_preview(
        tmp_path,
        extra=(
            "--script-loop-stop",
            "safety_stop",
            "--script-unsafe-marker",
            "raw_context",
        ),
    )

    assert result.code == 0
    assert result.json_path.exists()
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


def test_public_preview_does_not_expose_kp_only_truth_body(tmp_path: Path) -> None:
    text = _artifact_text_without_allowed_boundary_fields(_run_preview(tmp_path))

    assert "raw_kp_truth" not in text
    assert "kp-only truth body" not in text


def test_public_preview_does_not_expose_player_private_profiles(tmp_path: Path) -> None:
    text = _artifact_text_without_allowed_boundary_fields(_run_preview(tmp_path))

    assert "private_background_fingerprint" not in text
    assert "party_private_summary_fingerprint" not in text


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
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_forbidden_markers_not_in_artifacts(tmp_path: Path, marker: str) -> None:
    result = _run_preview(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_output_traversal_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=Path("..") / "unsafe")

    assert result.code == 2
    assert "traversal" in result.stderr


def test_data_coc_runner_db_output_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, output_dir=tmp_path / "data" / "coc_runner.db")

    assert result.code == 2
    assert "Production DB path" in result.stderr


def test_real_provider_and_mock_provider_are_mutually_exclusive(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--mock-provider",),
        )

    assert result.code == 2
    assert "Exactly one provider mode" in result.stderr


def test_neither_provider_mode_is_rejected(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, omit=("--mock-provider",))

    assert result.code == 2
    assert "Exactly one provider mode" in result.stderr


def test_real_provider_rejects_missing_base_url(tmp_path: Path) -> None:
    result = _run_real_preview(tmp_path, base_url=None)

    assert result.code == 2
    assert "--base-url" in result.stderr


def test_real_provider_rejects_non_localhost_base_url(tmp_path: Path) -> None:
    result = _run_real_preview(tmp_path, base_url="https://example.com/generate")

    assert result.code == 2
    assert "localhost" in result.stderr


def test_real_provider_rejects_missing_timeout(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, timeout_seconds=None)

    assert result.code == 2
    assert "--timeout-seconds" in result.stderr


@pytest.mark.parametrize(
    "flag",
    (
        "--localhost-provider-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "--no-process-manager",
        "--no-retry",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_real_provider_rejects_missing_required_flags(
    tmp_path: Path,
    flag: str,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, omit=(flag,))

    assert result.code == 2
    assert flag in result.stderr


def test_fake_http_server_success_generates_scenario_party_and_two_round_run(
    tmp_path: Path,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, players=2, max_rounds=2)

    assert result.code == 0
    assert result.run_json["real_provider_mode"] is True
    assert result.run_json["actual_http_transport"] is True
    assert result.run_json["test_http_server"] is True
    assert result.run_json["real_network_call"] is False
    assert result.run_json["fake_server_evidence_not_real_success"] is True
    assert result.run_json["scenario_generated"] is True
    assert result.run_json["party_generated"] is True
    assert result.run_json["run_completed"] is True
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 6
    assert result.run_json["total_provider_call_count"] == 8
    assert server.call_count == 8
    assert server.request_types == [
        "scenario",
        "party",
        "loop_turn",
        "loop_turn",
        "loop_turn",
        "loop_turn",
        "loop_turn",
        "loop_turn",
    ]
    assert result.run_json["real_provider_success"] is False
    assert result.run_json["not_mock_provider"] is True
    assert result.run_json["not_fake_server"] is False


def test_localhost_provider_shaped_completion_marks_real_provider_success(
    tmp_path: Path,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            players=2,
            max_rounds=1,
            omit=("--test-http-server",),
            extra=(
                "--provider-preset",
                "ollama-generate",
                "--provider-model",
                "qwen2.5:1.5b",
                "--provider-model-source",
                "ollama_tags",
            ),
        )

    assert result.code == 0
    assert result.run_json["provider_called"] is True
    assert result.run_json["real_provider_success"] is True
    assert result.run_json["real_provider_smoke_status"] == "completed"
    assert result.run_json["not_mock_provider"] is True
    assert result.run_json["not_fake_server"] is True
    assert result.run_json["provider_base_url_host"] == "127.0.0.1"
    assert result.run_json["provider_preset"] == "ollama-generate"
    assert result.run_json["provider_model"] == "qwen2.5:1.5b"
    assert result.run_json["provider_model_source"] == "ollama_tags"
    assert result.run_json["scenario_generated"] is True
    assert result.run_json["party_generated"] is True
    assert result.run_json["loop_ran"] is True
    assert result.run_json["max_rounds_reached"] is True
    assert result.run_json["raw_provider_body_persisted"] is False
    assert result.run_json["retry_count"] == 0
    assert result.run_json["db_written"] is False
    assert result.run_json["review_enqueued"] is False
    assert result.run_json["canonical_state_mutated"] is False
    assert result.run_json["table_loop_used"] is False
    assert result.run_json["behavior_memory_updated"] is False
    assert server.call_count == 5
    assert "Real provider success" in result.preview_markdown
    assert "真实 provider 已跑通" in result.preview_markdown
    assert "provider_model=qwen2.5:1.5b" in result.preview_markdown
    assert "stop_reason=max_rounds_reached" in result.preview_markdown
    assert "raw_provider_body_persisted=false" in result.preview_markdown
    assert "DB/review/canonical/table-loop untouched" in result.preview_markdown


def test_fake_http_server_success_supports_four_pl_one_round(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url, players=4, max_rounds=1)

    assert result.code == 0
    assert result.run_json["run_provider_call_count"] == 5
    assert result.run_json["total_provider_call_count"] == 7
    assert server.call_count == 7
    assert result.run_json["actor_call_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
        "investigator-4",
    ]


def test_fake_server_call_count_deterministic(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as first_server:
        first = _run_real_preview(tmp_path / "first", base_url=first_server.url)
    with _fake_generated_provider_server() as second_server:
        second = _run_real_preview(tmp_path / "second", base_url=second_server.url)

    assert first.run_json["total_provider_call_count"] == second.run_json["total_provider_call_count"] == 8
    assert first_server.call_count == second_server.call_count == 8


def test_real_provider_actor_order_deterministic(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["actor_order"] == ["keeper", "investigator-1", "investigator-2"]
    assert result.run_json["retry_count"] == 0


def test_real_provider_fake_server_output_writes_artifacts(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.code == 0
    assert result.json_path.exists()
    assert result.preview_path.exists()
    assert result.summary_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("real_provider_mode", True),
        ("actual_http_transport", True),
        ("test_http_server", True),
        ("fake_server_evidence_not_real_success", True),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_real_provider_artifact_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json[field] == expected


@pytest.mark.parametrize(
    ("preset", "request_shape", "response_shape"),
    (
        (
            "openai-compatible-chat",
            "openai-compatible-chat.messages",
            "openai-compatible-chat.choices[0].message.content",
        ),
        ("ollama-generate", "ollama-generate.prompt", "ollama-generate.response"),
        (
            "llama-cpp-completion",
            "llama-cpp-completion.prompt",
            "llama-cpp-completion.content",
        ),
    ),
)
def test_fake_http_server_supports_local_provider_presets(
    tmp_path: Path,
    preset: str,
    request_shape: str,
    response_shape: str,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--provider-preset", preset),
        )

    assert result.code == 0
    assert result.run_json["provider_preset"] == preset
    assert result.run_json["provider_request_shape"] == request_shape
    assert result.run_json["provider_response_shape"] == response_shape
    assert result.run_json["fake_server_evidence_not_real_success"] is True
    assert result.run_json["raw_provider_body_persisted"] is False
    assert result.run_json["run_completed"] is True
    assert result.run_json["timeline"][0]["turn_contract_stage"] == "loop_turn"
    assert result.run_json["timeline"][0]["turn_contract_error_code"] == "ok"
    assert server.call_count == 8
    assert {request["provider_preset"] for request in server.requests} == {preset}


def test_fake_http_server_receives_provider_model_for_ollama_preset(
    tmp_path: Path,
) -> None:
    provider_model = "qwen2.5:1.5b"
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=(
                "--provider-preset",
                "ollama-generate",
                "--provider-model",
                provider_model,
            ),
        )

    assert result.code == 0
    assert result.run_json["provider_model"] == provider_model
    assert result.run_json["provider_model_not_required"] is False
    assert all(f'"model": "{provider_model}"' in request["body"] for request in server.requests)


def test_unsupported_provider_preset_is_rejected(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--provider-preset", "haunted-provider"),
        )

    assert result.code == 2
    assert "--provider-preset" in result.stderr
    assert "haunted-provider" not in result.stderr
    assert server.call_count == 0


def test_scenario_http_500_stops_before_party_generation(tmp_path: Path) -> None:
    with _fake_generated_provider_server(http_status_by_request={"scenario": 500}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 1
    assert result.run_json["run_provider_call_count"] == 0
    assert server.request_types == ["scenario"]


def test_party_http_500_stops_before_loop(tmp_path: Path) -> None:
    with _fake_generated_provider_server(http_status_by_request={"party": 500}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 0
    assert server.request_types == ["scenario", "party"]


def test_loop_kp_http_500_stops_before_pls(tmp_path: Path) -> None:
    with _fake_generated_provider_server(http_status_by_actor={"keeper": 500}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.PROVIDER_ERROR.value
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert server.request_types == ["scenario", "party", "loop_turn"]


def test_loop_pl1_failure_skips_later_pls(tmp_path: Path) -> None:
    with _fake_generated_provider_server(status_by_actor={"investigator-1": "safety_stop"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["actor_call_order"] == ["keeper", "investigator-1"]
    assert server.call_count == 4


def test_timeout_maps_timeout_safe_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def fake_post_json(
        self: object,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> object:
        calls.append((url, payload, timeout_seconds))
        if payload.get("request_type") == "scenario":
            return AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body={"status": "ok", "safe_payload": _fake_scenario_payload()},
                text_body=None,
                elapsed_ms=0,
                error_code=None,
            )
        if payload.get("request_type") == "party":
            return AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body={"status": "ok", "safe_payload": _fake_party_payload(2)},
                text_body=None,
                elapsed_ms=0,
                error_code=None,
            )
        raise AiSandboxLiveDryRunTransportTimeout()

    monkeypatch.setattr(AiSandboxActualHttpTransport, "post_json", fake_post_json)
    result = _run_real_preview(tmp_path, base_url="http://127.0.0.1:11500/generate")

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.TIMEOUT.value
    assert result.run_json["generation_provider_call_count"] == 2
    assert result.run_json["run_provider_call_count"] == 1
    assert len(calls) == 3


def test_invalid_json_maps_safe_stop(tmp_path: Path) -> None:
    with _fake_generated_provider_server(invalid_json_by_request={"scenario"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] in {
        AiSandboxFullAutoStopReason.PROVIDER_ERROR.value,
        AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED.value,
    }
    assert result.run_json["generation_provider_call_count"] == 1


def test_provider_preset_extracts_json_object_from_leading_prose(
    tmp_path: Path,
) -> None:
    payload_text = (
        "model note: "
        + json.dumps(
            {"status": "ok", "safe_payload": _fake_scenario_payload()},
            ensure_ascii=False,
            sort_keys=True,
        )
        + " trailing note"
    )
    with _fake_generated_provider_server(
        raw_text_by_request={"scenario": payload_text},
    ) as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--provider-preset", "ollama-generate"),
        )

    assert result.code == 0
    assert result.run_json["scenario_generated"] is True
    assert result.run_json["contract_error_code"] == ""
    assert result.run_json["raw_provider_body_persisted"] is False


def test_provider_preset_contract_error_surfaces_missing_fields(
    tmp_path: Path,
) -> None:
    payload_text = json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "scenario_id": "scenario-missing-contract",
                "title": "Missing contract",
            },
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    with _fake_generated_provider_server(
        raw_text_by_request={"scenario": payload_text},
    ) as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            extra=("--provider-preset", "ollama-generate"),
        )

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SCENARIO_GENERATION_FAILED.value
    assert result.run_json["scenario_generated"] is False
    assert result.run_json["generation_provider_call_count"] == 1
    assert result.run_json["contract_stage"] == "scenario"
    assert result.run_json["contract_error_code"] == "json_schema_missing_required_field"
    assert "premise" in result.run_json["missing_fields"]
    assert result.run_json["raw_provider_body_persisted"] is False
    assert "Missing contract" not in _artifact_text_without_allowed_boundary_fields(result)


def test_provider_preset_loop_turn_contract_error_surfaces_missing_fields(
    tmp_path: Path,
) -> None:
    payload_text = json.dumps(
        {
            "actor_id": "keeper",
            "actor_role": "keeper",
            "turn_kind": "keeper_response",
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    with _fake_generated_provider_server(
        raw_text_by_request={"loop_turn": payload_text},
    ) as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            max_rounds=1,
            extra=("--provider-preset", "ollama-generate"),
        )

    assert result.code == 0
    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.INVALID_JSON.value
    assert result.run_json["scenario_generated"] is True
    assert result.run_json["party_generated"] is True
    assert result.run_json["run_provider_call_count"] == 1
    assert result.run_json["actor_call_order"] == ["keeper"]
    assert result.run_json["turn_contract_stage"] == "loop_turn"
    assert (
        result.run_json["turn_contract_error_code"]
        == "turn_json_missing_required_field"
    )
    assert "keeper_response_type" in result.run_json["turn_contract_missing_fields"]
    assert result.run_json["turn_contract_actor_id"] == "keeper"
    assert result.run_json["turn_contract_actor_role"] == "keeper"
    assert result.run_json["raw_provider_body_persisted"] is False


def test_provider_preset_loop_turn_invalid_enum_surfaces_contract_error(
    tmp_path: Path,
) -> None:
    payload_text = json.dumps(
        {
            "actor_id": "keeper",
            "actor_role": "keeper",
            "turn_kind": "keeper_response",
            "public_turn_summary": "KP 尝试输出非法枚举。",
            "keeper_response_type": "make_truth_authoritative",
            "keeper_response_type_zh": "非法枚举",
            "keeper_response_reason": "Unsafe enum should fail closed.",
            "keeper_response_reason_zh": "非法枚举应安全停止。",
            "scene_progression_tag": "opening_hook",
            "scene_progression_tag_zh": "开场钩子",
            "keeper_visible_text": "公开安全文本。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    with _fake_generated_provider_server(
        raw_text_by_request={"loop_turn": payload_text},
    ) as server:
        result = _run_real_preview(
            tmp_path,
            base_url=server.url,
            max_rounds=1,
            extra=("--provider-preset", "ollama-generate"),
        )

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.INVALID_JSON.value
    assert result.run_json["turn_contract_error_code"] == "turn_json_invalid_enum"
    assert "keeper_response_type" in result.run_json["turn_contract_invalid_enum_fields"]
    assert result.run_json["raw_provider_body_persisted"] is False
    assert "make_truth_authoritative" not in _artifact_text_without_allowed_boundary_fields(result)


def test_unsafe_marker_maps_safety_stop(tmp_path: Path) -> None:
    with _fake_generated_provider_server(unsafe_json_by_request={"scenario": "raw_context"}) as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert result.run_json["stop_reason"] == AiSandboxFullAutoStopReason.SAFETY_STOP.value
    assert result.run_json["generation_provider_call_count"] == 1
    assert "raw_context" not in _artifact_text_without_allowed_boundary_fields(result)


def test_real_provider_public_artifacts_do_not_expose_kp_only_truth(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    text = _artifact_text_without_allowed_boundary_fields(result)
    assert "raw_kp_truth" not in text
    assert "kp-only truth body" not in text


def test_real_provider_public_artifacts_do_not_expose_player_private_profiles(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    text = _artifact_text_without_allowed_boundary_fields(result)
    assert "private_background_fingerprint" not in text
    assert "party_private_summary_fingerprint" not in text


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
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_real_provider_artifacts_exclude_forbidden_markers(
    tmp_path: Path,
    marker: str,
) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    assert marker not in _artifact_text_without_allowed_boundary_fields(result)


def test_real_provider_success_wording_is_not_claimed_in_fake_server_tests(tmp_path: Path) -> None:
    with _fake_generated_provider_server() as server:
        result = _run_real_preview(tmp_path, base_url=server.url)

    text = _artifact_text_without_allowed_boundary_fields(result).casefold()
    assert "fake-server evidence, not real provider success" in text
    assert "real provider success: true" not in text
    assert "real provider started" not in text


def test_source_has_no_real_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/cli/ai_sandbox_generated_provider_full_auto_preview.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "local_llm_service",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert forbidden not in import_tokens


class CliRunResult:
    def __init__(
        self,
        *,
        code: int,
        stdout: str,
        stderr: str,
        output_dir: Path,
    ) -> None:
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.output_dir = output_dir
        self.stdout_json = json.loads(stdout) if stdout.strip() else {}
        self.json_path = Path(
            self.stdout_json.get(
                "json_path",
                output_dir / "generated-provider-full-auto-run.json",
            )
        )
        self.preview_path = Path(
            self.stdout_json.get(
                "preview_path",
                output_dir / "generated-provider-full-auto-preview.md",
            )
        )
        self.summary_path = Path(
            self.stdout_json.get(
                "summary_path",
                output_dir / "generated-provider-full-auto-run-summary.md",
            )
        )
        self.run_json = (
            json.loads(self.json_path.read_text(encoding="utf-8"))
            if self.json_path.exists()
            else {}
        )
        self.preview_markdown = (
            self.preview_path.read_text(encoding="utf-8")
            if self.preview_path.exists()
            else ""
        )
        self.summary_markdown = (
            self.summary_path.read_text(encoding="utf-8")
            if self.summary_path.exists()
            else ""
        )


def _run_preview(
    tmp_path: Path,
    *,
    players: int = 2,
    max_rounds: int = 2,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
    output_dir: Path | None = None,
) -> CliRunResult:
    actual_output_dir = output_dir or tmp_path / "generated-preview-output"
    args = [
        "--sample",
        "generated-fog-hotel-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(actual_output_dir),
        *REQUIRED_FLAGS,
        *extra,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return CliRunResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _run_real_preview(
    tmp_path: Path,
    *,
    base_url: str | None,
    players: int = 2,
    max_rounds: int = 2,
    timeout_seconds: int | None = 5,
    omit: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
) -> CliRunResult:
    actual_output_dir = tmp_path / "generated-real-preview-output"
    args = [
        "--sample",
        "generated-fog-hotel-full-auto",
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        "--output-dir",
        str(actual_output_dir),
    ]
    if base_url is not None:
        args.extend(("--base-url", base_url))
    if timeout_seconds is not None:
        args.extend(("--timeout-seconds", str(timeout_seconds)))
    args.extend((*REAL_REQUIRED_FLAGS, *extra))
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        filtered_args,
        stdout=stdout,
        stderr=stderr,
    )
    return CliRunResult(
        code=code,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        output_dir=actual_output_dir,
    )


def _artifact_text_without_allowed_boundary_fields(result: CliRunResult) -> str:
    text = "\n".join(
        (
            json.dumps(result.run_json, ensure_ascii=False, sort_keys=True),
            result.preview_markdown,
            result.summary_markdown,
        )
    )
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "raw_body_never_persisted": "raw-body-boundary-field",
        "not_authoritative": "not-authoritative-boundary-field",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized


@contextmanager
def _fake_generated_provider_server(
    *,
    status_by_actor: Mapping[str, str] | None = None,
    http_status_by_actor: Mapping[str, int] | None = None,
    http_status_by_request: Mapping[str, int] | None = None,
    invalid_json_by_request: set[str] | None = None,
    unsafe_json_by_request: Mapping[str, str] | None = None,
    raw_text_by_request: Mapping[str, str] | None = None,
) -> Iterator[_ProviderServerState]:
    state = _ProviderServerState()
    actor_statuses = dict(status_by_actor or {})
    actor_http_statuses = dict(http_status_by_actor or {})
    request_http_statuses = dict(http_status_by_request or {})
    invalid_requests = set(invalid_json_by_request or set())
    unsafe_requests = dict(unsafe_json_by_request or {})
    raw_text_requests = dict(raw_text_by_request or {})

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(length).decode("utf-8")
            request_payload = json.loads(request_body)
            provider_preset = _provider_preset_from_request(request_payload)
            contract_payload = _contract_payload_from_request(request_payload)
            request_type = str(contract_payload.get("request_type") or "loop_turn")
            actor_id = str(contract_payload.get("actor_id") or "")
            round_index = int(contract_payload.get("round_index") or 0)
            state.requests.append(
                {
                    "body": request_body,
                    "request_type": request_type,
                    "actor_id": actor_id,
                    "provider_preset": provider_preset or "project-safe-json",
                }
            )
            if request_type in request_http_statuses or actor_id in actor_http_statuses:
                body = b"raw_provider_envelope private_notes"
                self.send_response(
                    request_http_statuses.get(
                        request_type,
                        actor_http_statuses.get(actor_id, 500),
                    )
                )
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if request_type in invalid_requests:
                body = b"not-json raw_provider_envelope"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if request_type in raw_text_requests:
                body = _provider_response_bytes(
                    provider_preset,
                    raw_text_requests[request_type],
                )
            if request_type == "scenario":
                body = body if request_type in raw_text_requests else _provider_response_bytes(
                    provider_preset,
                    {
                        "status": "ok",
                        "safe_payload": _fake_scenario_payload(unsafe_requests.get("scenario")),
                    },
                )
            elif request_type == "party":
                players = int(
                    (contract_payload.get("request_context") or {}).get("players") or 2
                )
                body = body if request_type in raw_text_requests else _provider_response_bytes(
                    provider_preset,
                    {
                        "status": "ok",
                        "safe_payload": _fake_party_payload(
                            players,
                            unsafe_requests.get("party"),
                        ),
                    }
                )
            else:
                body = body if request_type in raw_text_requests else _provider_response_bytes(
                    provider_preset,
                    _fake_turn_response(actor_id, round_index, actor_statuses)
                )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_port}/generate"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _fake_scenario_payload(unsafe_marker: str | None = None) -> dict[str, Any]:
    return {
        "scenario_id": "scenario-generated-fake-http-full-auto",
        "title": "Generated Fake HTTP Scenario",
        "premise": unsafe_marker
        or "A fake HTTP hotel keeps its lighthouse room locked.",
        "public_premise": unsafe_marker
        or "A fake HTTP hotel keeps its lighthouse room locked.",
        "keeper_brief": "Keep the fake-server scene compact, public-safe, and clue-forward.",
        "public_hook": "The generated party arrives under a green storm lantern.",
        "opening_scene": "The generated party arrives under a green storm lantern.",
        "locations": ["Fake HTTP Hotel Lobby", "Service Stair", "Lantern Roof"],
        "npcs": ["Fake HTTP Night Clerk", "Bell Operator", "Missing Guest"],
        "clues": ["Green brass key", "Fake ledger", "Lantern water stain"],
        "threat_or_pressure": "adapter-shaped investigation pressure",
        "safety_boundary": "artifact-only, not authoritative",
        "location_name": "Fake HTTP Hotel Lobby",
        "npc_name": "Fake HTTP Night Clerk",
        "public_clue": "Green brass key",
    }


def _fake_party_payload(players: int, unsafe_marker: str | None = None) -> dict[str, Any]:
    return {
        "players": players,
        "roster_prefix": unsafe_marker or "Fake HTTP AI PL",
    }


def _fake_turn_response(
    actor_id: str,
    round_index: int,
    statuses: Mapping[str, str],
) -> dict[str, Any]:
    return {
        "status": statuses.get(actor_id, "ok"),
        "event_kind": "KP_NARRATION" if actor_id == "keeper" else "PLAYER_INTENT",
        "safe_summary": f"fake-http-generated-summary-round-{round_index}-{actor_id}",
        "metadata": {
            "provider_shape": "generated-fake-http-server",
            "safe": True,
        },
    }


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _provider_response_bytes(
    provider_preset: str | None,
    safe_payload: Mapping[str, Any] | str,
) -> bytes:
    content = (
        safe_payload
        if isinstance(safe_payload, str)
        else json.dumps(safe_payload, ensure_ascii=False, sort_keys=True)
    )
    if provider_preset == "openai-compatible-chat":
        return _json_bytes({"choices": [{"message": {"content": content}}]})
    if provider_preset == "ollama-generate":
        return _json_bytes({"response": content})
    if provider_preset == "llama-cpp-completion":
        return _json_bytes({"content": content})
    return _json_bytes(safe_payload)


def _provider_preset_from_request(payload: Mapping[str, Any]) -> str | None:
    if "messages" in payload:
        return "openai-compatible-chat"
    if "prompt" in payload and "n_predict" in payload:
        return "llama-cpp-completion"
    if "prompt" in payload:
        return "ollama-generate"
    return None


def _contract_payload_from_request(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    prompt = ""
    if "messages" in payload and isinstance(payload["messages"], list | tuple):
        messages = payload["messages"]
        if messages and isinstance(messages[-1], Mapping):
            prompt = str(messages[-1].get("content") or "")
    elif "prompt" in payload:
        prompt = str(payload.get("prompt") or "")
    if not prompt:
        return payload
    try:
        parsed = json.loads(prompt)
    except json.JSONDecodeError:
        return _compact_loop_turn_contract_payload(prompt)
    inner = parsed.get("request_payload")
    return inner if isinstance(inner, Mapping) else parsed


def _compact_loop_turn_contract_payload(prompt: str) -> Mapping[str, Any]:
    rows: dict[str, str] = {}
    for line in prompt.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            rows[key.strip()] = value.strip()
    return {
        "request_type": rows.get("REQUEST_TYPE", "loop_turn"),
        "actor_id": rows.get("REQUEST_ACTOR_ID", ""),
        "role": rows.get("REQUEST_ACTOR_ROLE", ""),
        "round_index": int(rows.get("REQUEST_ROUND_INDEX") or 1),
        "metadata": {"variant": rows.get("REQUEST_VARIANT", "")},
    }


class _ProviderServerState:
    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)

    @property
    def request_types(self) -> list[str]:
        return [str(request["request_type"]) for request in self.requests]
