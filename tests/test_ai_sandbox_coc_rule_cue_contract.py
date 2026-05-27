import json
import re
from pathlib import Path

from coc_runner.application.ai_sandbox_coc_rule_cue_contract import (
    AiSandboxCocRuleCue,
    AiSandboxCocRuleCueSummary,
    AiSandboxCocRuleCueType,
    build_rule_cues_from_metadata,
    discovered_clue_refs_from_cues,
    stop_reason_for_rule_cues,
    uncertain_clue_refs_from_cues,
)
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)


def test_builds_dice_required_rule_cue() -> None:
    cue = AiSandboxCocRuleCue.build(
        cue_id="cue-1",
        cue_type=AiSandboxCocRuleCueType.DICE_REQUIRED,
        actor_id="keeper",
        round_index=1,
    )

    assert cue.cue_type == AiSandboxCocRuleCueType.DICE_REQUIRED
    assert cue.stop_reason == AiSandboxFullAutoStopReason.DICE_REQUIRED


def test_san_check_suggested_maps_to_combat_or_san_required() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "san_check_suggested"},
        actor_id="keeper",
        round_index=1,
    )

    assert stop_reason_for_rule_cues(cues) == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED


def test_combat_or_chase_possible_maps_to_combat_or_san_required() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "combat_or_chase_possible"},
        actor_id="keeper",
        round_index=1,
    )

    assert stop_reason_for_rule_cues(cues) == AiSandboxFullAutoStopReason.COMBAT_OR_SAN_REQUIRED


def test_keeper_adjudication_maps_to_manual_review_required() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "keeper_adjudication_needed"},
        actor_id="keeper",
        round_index=1,
    )

    assert stop_reason_for_rule_cues(cues) == AiSandboxFullAutoStopReason.MANUAL_REVIEW_REQUIRED


def test_informational_clue_cues_do_not_stop() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cues": "clue_discovered,npc_reaction_shift"},
        actor_id="keeper",
        round_index=1,
    )

    assert stop_reason_for_rule_cues(cues) is None


def test_discovers_clue_refs_from_metadata() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "clue_discovered", "discovered_clue_refs": "clue-ledger"},
        actor_id="keeper",
        round_index=1,
    )

    assert discovered_clue_refs_from_cues(cues) == ("clue-ledger",)


def test_tracks_uncertain_clue_refs_from_metadata() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "clue_missed_or_uncertain", "uncertain_clue_refs": "clue-cellar"},
        actor_id="investigator-1",
        round_index=1,
    )

    assert uncertain_clue_refs_from_cues(cues) == ("clue-cellar",)


def test_summary_tracks_remaining_core_clue_count() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "clue_discovered", "discovered_clue_refs": "clue-ledger"},
        actor_id="keeper",
        round_index=1,
    )
    summary = AiSandboxCocRuleCueSummary.build(
        cues=cues,
        discovered_clue_refs=("clue-ledger",),
        uncertain_clue_refs=("clue-cellar",),
        core_clue_refs=("clue-ledger", "clue-cellar"),
    )

    assert summary.clue_progression.remaining_core_clue_count == 1


def test_rule_cue_summary_is_not_authoritative() -> None:
    summary = AiSandboxCocRuleCueSummary.build(
        cues=(),
        discovered_clue_refs=(),
        uncertain_clue_refs=(),
        core_clue_refs=("clue-ledger",),
    )

    assert summary.not_authoritative is True
    assert summary.canonical_state_mutated is False
    assert summary.db_written is False
    assert summary.review_enqueued is False
    assert summary.table_loop_used is False
    assert summary.behavior_memory_updated is False


def test_raw_provider_body_not_persisted_in_payload() -> None:
    cues = build_rule_cues_from_metadata(
        metadata={"rule_cue": "clue_discovered", "raw_body": "not copied"},
        actor_id="keeper",
        round_index=1,
    )

    assert "raw_body" not in _payload_text(cues)


def test_forbidden_marker_metadata_is_sanitized() -> None:
    cue = AiSandboxCocRuleCue.build(
        cue_id="cue-1",
        cue_type="clue_discovered",
        actor_id="keeper",
        round_index=1,
        metadata={"bad": "raw_context"},
    )

    assert "raw_context" not in _payload_text(cue)


def test_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_coc_rule_cue_contract.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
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


def _payload_text(payload: object) -> str:
    if hasattr(payload, "to_payload"):
        payload = payload.to_payload()
    if isinstance(payload, tuple):
        payload = [item.to_payload() if hasattr(item, "to_payload") else item for item in payload]
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)
