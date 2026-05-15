from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxFullAutoStopReason,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_synthetic_state_contract import (
    AiSandboxPauseResumeCheckpoint,
    AiSandboxProposedConsequence,
    AiSandboxSyntheticActorState,
    AiSandboxSyntheticClueExposure,
    AiSandboxSyntheticClueExposureState,
    AiSandboxSyntheticEventKind,
    AiSandboxSyntheticMemoryEntry,
    AiSandboxSyntheticSandboxState,
    AiSandboxSyntheticStatePolicy,
    AiSandboxSyntheticStateViolationCode,
    AiSandboxSyntheticTimelineEvent,
    AiSandboxSyntheticVisibility,
)


POLICY = AiSandboxSyntheticStatePolicy()


def _actor(
    actor_id: str,
    role: AiSandboxActorRole,
    **overrides: Any,
) -> AiSandboxSyntheticActorState:
    data: dict[str, Any] = {
        "actor_id": actor_id,
        "role": role,
        "display_name": "Keeper" if role == AiSandboxActorRole.KEEPER else actor_id,
        "current_location_id": "location-foyer",
        "public_state_fingerprint": f"fp-public-state-{actor_id}",
        "private_state_fingerprint": f"fp-private-state-{actor_id}",
        "synthetic_memory_fingerprint": f"fp-memory-{actor_id}",
        "last_action_fingerprint": f"fp-last-action-{actor_id}",
        "metadata": {"scope": "synthetic_actor_state"},
    }
    data.update(overrides)
    return AiSandboxSyntheticActorState.build(**data)


def _kp_actor(**overrides: Any) -> AiSandboxSyntheticActorState:
    return _actor("keeper", AiSandboxActorRole.KEEPER, **overrides)


def _pl_actor(actor_id: str = "investigator-1", **overrides: Any) -> (
    AiSandboxSyntheticActorState
):
    return _actor(actor_id, AiSandboxActorRole.PLAYER, **overrides)


def _event(event_id: str = "event-1", **overrides: Any) -> AiSandboxSyntheticTimelineEvent:
    data: dict[str, Any] = {
        "event_id": event_id,
        "round_index": 1,
        "actor_id": "keeper",
        "event_kind": AiSandboxSyntheticEventKind.KP_NARRATION,
        "visibility": AiSandboxSyntheticVisibility.PUBLIC,
        "summary_fingerprint": f"fp-summary-{event_id}",
        "proposed_event_fingerprint": f"fp-proposed-{event_id}",
        "affected_actor_ids": ("investigator-1",),
        "clue_ids": ("clue-1",),
        "location_ids": ("location-foyer",),
        "npc_ids": ("npc-clerk",),
        "metadata": {"kind": "synthetic_timeline_event"},
        "not_authoritative": True,
        "canonical_state_mutated": False,
    }
    data.update(overrides)
    return AiSandboxSyntheticTimelineEvent.build(**data)


def _system_stop_event(**overrides: Any) -> AiSandboxSyntheticTimelineEvent:
    data: dict[str, Any] = {
        "event_id": "event-system-stop",
        "round_index": 1,
        "actor_id": None,
        "event_kind": AiSandboxSyntheticEventKind.SYSTEM_STOP,
        "visibility": AiSandboxSyntheticVisibility.PUBLIC,
        "summary_fingerprint": "fp-summary-system-stop",
        "proposed_event_fingerprint": "fp-proposed-system-stop",
        "affected_actor_ids": (),
        "stop_reason": AiSandboxFullAutoStopReason.USER_PAUSE,
        "metadata": {"kind": "system_stop"},
    }
    data.update(overrides)
    return AiSandboxSyntheticTimelineEvent.build(**data)


def _memory(memory_id: str = "memory-1", **overrides: Any) -> AiSandboxSyntheticMemoryEntry:
    data: dict[str, Any] = {
        "memory_id": memory_id,
        "actor_id": "investigator-1",
        "round_index": 1,
        "visibility": AiSandboxSyntheticVisibility.PUBLIC,
        "summary_fingerprint": f"fp-memory-summary-{memory_id}",
        "source_event_ids": ("event-1",),
        "metadata": {"kind": "synthetic_memory"},
        "not_authoritative": True,
    }
    data.update(overrides)
    return AiSandboxSyntheticMemoryEntry.build(**data)


def _consequence(
    consequence_id: str = "consequence-1",
    **overrides: Any,
) -> AiSandboxProposedConsequence:
    data: dict[str, Any] = {
        "consequence_id": consequence_id,
        "source_event_id": "event-1",
        "summary_fingerprint": f"fp-consequence-summary-{consequence_id}",
        "risk_level": "low",
        "requires_review_for_handoff": True,
        "metadata": {"kind": "proposed_consequence"},
        "not_authoritative": True,
    }
    data.update(overrides)
    return AiSandboxProposedConsequence.build(**data)


def _clue(clue_id: str = "clue-1", **overrides: Any) -> AiSandboxSyntheticClueExposure:
    data: dict[str, Any] = {
        "clue_id": clue_id,
        "exposure_state": AiSandboxSyntheticClueExposureState.KP_ONLY,
        "visibility": AiSandboxSyntheticVisibility.KP_ONLY,
        "visible_to_actor_ids": ("keeper",),
        "exposed_round_index": None,
        "exposure_event_id": None,
        "public_text_fingerprint": None,
        "kp_only_truth_fingerprint": f"fp-kp-truth-{clue_id}",
        "metadata": {"kind": "clue_exposure"},
    }
    data.update(overrides)
    return AiSandboxSyntheticClueExposure.build(**data)


def _state(
    *,
    actor_states: tuple[AiSandboxSyntheticActorState, ...] | None = None,
    timeline_events: tuple[AiSandboxSyntheticTimelineEvent, ...] | None = None,
    memory_entries: tuple[AiSandboxSyntheticMemoryEntry, ...] | None = None,
    proposed_consequences: tuple[AiSandboxProposedConsequence, ...] | None = None,
    clue_exposures: tuple[AiSandboxSyntheticClueExposure, ...] | None = None,
    **overrides: Any,
) -> AiSandboxSyntheticSandboxState:
    events = timeline_events or (_event(),)
    data: dict[str, Any] = {
        "sandbox_state_id": "synthetic-state-001",
        "run_id": "full-auto-run-001",
        "scenario_id": "scenario-generated-001",
        "party_id": "party-generated-001",
        "round_index": 1,
        "actor_states": actor_states
        or (_kp_actor(), _pl_actor("investigator-1"), _pl_actor("investigator-2")),
        "clue_exposures": clue_exposures or (_clue(),),
        "timeline_events": events,
        "memory_entries": memory_entries or (_memory(),),
        "proposed_consequences": proposed_consequences or (_consequence(),),
        "stop_reason": None,
        "state_fingerprint": "",
        "metadata": {"kind": "synthetic_sandbox_state"},
        "not_authoritative": True,
        "canonical_state_mutated": False,
    }
    data.update(overrides)
    return AiSandboxSyntheticSandboxState.build(**data)


def _codes(state: AiSandboxSyntheticSandboxState) -> set[
    AiSandboxSyntheticStateViolationCode
]:
    return {violation.code for violation in POLICY.validate_state(state).violations}


def _assert_invalid(
    state: AiSandboxSyntheticSandboxState,
    code: AiSandboxSyntheticStateViolationCode,
) -> None:
    validation = POLICY.validate_state(state)
    assert not validation.is_valid
    assert code in {violation.code for violation in validation.violations}


def _payload_text(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def test_valid_synthetic_state_validates_with_one_kp_and_two_pl() -> None:
    validation = POLICY.validate_state(_state())

    assert validation.is_valid
    assert validation.policy_decision == "allow_synthetic_state_contract"


def test_valid_synthetic_state_validates_with_one_kp_and_four_pl() -> None:
    actors = (
        _kp_actor(),
        _pl_actor("investigator-1"),
        _pl_actor("investigator-2"),
        _pl_actor("investigator-3"),
        _pl_actor("investigator-4"),
    )

    validation = POLICY.validate_state(_state(actor_states=actors))

    assert validation.is_valid


def test_rejects_missing_sandbox_state_id() -> None:
    _assert_invalid(
        _state(sandbox_state_id=""),
        AiSandboxSyntheticStateViolationCode.MISSING_SANDBOX_STATE_ID,
    )


def test_rejects_missing_run_id() -> None:
    _assert_invalid(_state(run_id=""), AiSandboxSyntheticStateViolationCode.MISSING_RUN_ID)


def test_rejects_missing_scenario_id() -> None:
    _assert_invalid(
        _state(scenario_id=""),
        AiSandboxSyntheticStateViolationCode.MISSING_SCENARIO_ID,
    )


def test_rejects_missing_party_id() -> None:
    _assert_invalid(_state(party_id=""), AiSandboxSyntheticStateViolationCode.MISSING_PARTY_ID)


def test_rejects_negative_round_index() -> None:
    _assert_invalid(
        _state(round_index=-1),
        AiSandboxSyntheticStateViolationCode.INVALID_ROUND_INDEX,
    )


def test_rejects_zero_kp_actor_states() -> None:
    actors = (_pl_actor("investigator-1"), _pl_actor("investigator-2"))

    _assert_invalid(_state(actor_states=actors), AiSandboxSyntheticStateViolationCode.INVALID_KP_COUNT)


def test_rejects_fewer_than_two_pl_actor_states() -> None:
    actors = (_kp_actor(), _pl_actor("investigator-1"))

    _assert_invalid(_state(actor_states=actors), AiSandboxSyntheticStateViolationCode.INVALID_PL_COUNT)


def test_rejects_more_than_four_pl_actor_states() -> None:
    actors = (
        _kp_actor(),
        _pl_actor("investigator-1"),
        _pl_actor("investigator-2"),
        _pl_actor("investigator-3"),
        _pl_actor("investigator-4"),
        _pl_actor("investigator-5"),
    )

    _assert_invalid(_state(actor_states=actors), AiSandboxSyntheticStateViolationCode.INVALID_PL_COUNT)


def test_rejects_duplicate_actor_ids() -> None:
    actors = (_kp_actor(), _pl_actor("investigator-1"), _pl_actor("investigator-1"))

    _assert_invalid(_state(actor_states=actors), AiSandboxSyntheticStateViolationCode.DUPLICATE_ACTOR_ID)


def test_rejects_duplicate_timeline_event_ids() -> None:
    events = (_event("event-1"), _event("event-1"))

    _assert_invalid(
        _state(timeline_events=events),
        AiSandboxSyntheticStateViolationCode.DUPLICATE_TIMELINE_EVENT_ID,
    )


def test_rejects_duplicate_memory_ids() -> None:
    memories = (_memory("memory-1"), _memory("memory-1"))

    _assert_invalid(
        _state(memory_entries=memories),
        AiSandboxSyntheticStateViolationCode.DUPLICATE_MEMORY_ID,
    )


def test_rejects_duplicate_clue_exposure_ids() -> None:
    clues = (_clue("clue-1"), _clue("clue-1"))

    _assert_invalid(
        _state(clue_exposures=clues),
        AiSandboxSyntheticStateViolationCode.DUPLICATE_CLUE_EXPOSURE_ID,
    )


def test_rejects_event_actor_unknown() -> None:
    event = _event(actor_id="missing-actor")

    _assert_invalid(
        _state(timeline_events=(event,)),
        AiSandboxSyntheticStateViolationCode.UNKNOWN_EVENT_ACTOR,
    )


def test_allows_system_stop_without_actor() -> None:
    event = _system_stop_event()
    state = _state(
        timeline_events=(event,),
        memory_entries=(_memory(source_event_ids=("event-system-stop",)),),
        proposed_consequences=(
            _consequence(source_event_id="event-system-stop"),
        ),
    )

    assert POLICY.validate_state(state).is_valid


def test_rejects_affected_actor_unknown() -> None:
    event = _event(affected_actor_ids=("missing-actor",))

    _assert_invalid(
        _state(timeline_events=(event,)),
        AiSandboxSyntheticStateViolationCode.UNKNOWN_AFFECTED_ACTOR,
    )


def test_rejects_memory_source_event_unknown() -> None:
    memory = _memory(source_event_ids=("missing-event",))

    _assert_invalid(
        _state(memory_entries=(memory,)),
        AiSandboxSyntheticStateViolationCode.UNKNOWN_MEMORY_SOURCE_EVENT,
    )


def test_rejects_consequence_source_event_unknown() -> None:
    consequence = _consequence(source_event_id="missing-event")

    _assert_invalid(
        _state(proposed_consequences=(consequence,)),
        AiSandboxSyntheticStateViolationCode.UNKNOWN_CONSEQUENCE_SOURCE_EVENT,
    )


def test_rejects_clue_exposure_visible_actor_unknown() -> None:
    clue = _clue(visible_to_actor_ids=("missing-actor",))

    _assert_invalid(
        _state(clue_exposures=(clue,)),
        AiSandboxSyntheticStateViolationCode.UNKNOWN_CLUE_VISIBLE_ACTOR,
    )


def test_rejects_state_canonical_state_mutated_true() -> None:
    _assert_invalid(
        _state(canonical_state_mutated=True),
        AiSandboxSyntheticStateViolationCode.CANONICAL_STATE_MUTATION_REJECTED,
    )


def test_rejects_timeline_event_canonical_state_mutated_true() -> None:
    event = _event(canonical_state_mutated=True)

    _assert_invalid(
        _state(timeline_events=(event,)),
        AiSandboxSyntheticStateViolationCode.CANONICAL_STATE_MUTATION_REJECTED,
    )


def test_rejects_state_not_authoritative_false() -> None:
    _assert_invalid(
        _state(not_authoritative=False),
        AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_event_not_authoritative_false() -> None:
    event = _event(not_authoritative=False)

    _assert_invalid(
        _state(timeline_events=(event,)),
        AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_memory_not_authoritative_false() -> None:
    memory = _memory(not_authoritative=False)

    _assert_invalid(
        _state(memory_entries=(memory,)),
        AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_consequence_not_authoritative_false() -> None:
    consequence = _consequence(not_authoritative=False)

    _assert_invalid(
        _state(proposed_consequences=(consequence,)),
        AiSandboxSyntheticStateViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_consequence_missing_review_requirement() -> None:
    consequence = _consequence(requires_review_for_handoff=False)

    _assert_invalid(
        _state(proposed_consequences=(consequence,)),
        AiSandboxSyntheticStateViolationCode.REVIEW_HANDOFF_REQUIRED,
    )


def test_rejects_raw_context_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "raw_context"}),
        AiSandboxSyntheticStateViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_provider_envelope_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "raw_provider_envelope"}),
        AiSandboxSyntheticStateViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_model_output_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "raw_model_output"}),
        AiSandboxSyntheticStateViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_raw_session_json_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "raw session_json"}),
        AiSandboxSyntheticStateViolationCode.RAW_MARKER_REJECTED,
    )


def test_rejects_private_notes_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "private_notes"}),
        AiSandboxSyntheticStateViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_ai_player_secret_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "AI_PLAYER_SECRET_MARKER"}),
        AiSandboxSyntheticStateViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_secret_state_refs_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "secret_state_refs"}),
        AiSandboxSyntheticStateViolationCode.SECRET_MARKER_REJECTED,
    )


def test_rejects_authoritative_apply_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "authoritative_apply"}),
        AiSandboxSyntheticStateViolationCode.AUTHORITATIVE_MARKER_REJECTED,
    )


def test_rejects_enqueue_review_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "enqueue_review"}),
        AiSandboxSyntheticStateViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_approve_action_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "approve_action"}),
        AiSandboxSyntheticStateViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_table_loop_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "table_loop"}),
        AiSandboxSyntheticStateViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED,
    )


def test_rejects_data_coc_runner_db_marker() -> None:
    _assert_invalid(
        _state(metadata={"bad": "D:/dev/coc7thrunner/data/coc_runner.db"}),
        AiSandboxSyntheticStateViolationCode.PRODUCTION_DB_MARKER_REJECTED,
    )


def test_rejects_hidden_clue_exposure_visible_to_pl_unless_revealed_or_shared() -> None:
    clue = _clue(
        exposure_state=AiSandboxSyntheticClueExposureState.HIDDEN,
        visibility=AiSandboxSyntheticVisibility.HIDDEN,
        visible_to_actor_ids=("keeper", "investigator-1"),
    )

    _assert_invalid(
        _state(clue_exposures=(clue,)),
        AiSandboxSyntheticStateViolationCode.SECRET_CLUE_VISIBILITY_VIOLATION,
    )


def test_computes_deterministic_state_fingerprint() -> None:
    state = _state()

    assert POLICY.compute_state_fingerprint(state) == POLICY.compute_state_fingerprint(_state())


def test_observer_report_snapshot_contains_fingerprints_only() -> None:
    state = _state()
    report = POLICY.to_observer_report_snapshot(state)
    payload = report.to_payload()

    assert payload["state_fingerprint"] == POLICY.compute_state_fingerprint(state)
    assert payload["public_summary_fingerprint"]
    assert payload["timeline_event_ids"] == ["event-1"]
    assert payload["not_authoritative"] is True


def test_observer_report_excludes_raw_timeline_text() -> None:
    state = _state(timeline_events=(_event(metadata={"note": "raw timeline text"}),))
    report = POLICY.to_observer_report_snapshot(state)
    text = _payload_text(report.to_payload())

    assert "raw timeline text" not in text
    assert "summary text" not in text


def test_run_history_snapshot_is_not_canonical_session_snapshot() -> None:
    state = _state()
    report = POLICY.to_observer_report_snapshot(state)
    snapshot = POLICY.to_run_history_snapshot(state, report)

    assert snapshot.not_canonical_session_snapshot is True
    assert snapshot.to_payload()["not_canonical_session_snapshot"] is True


def test_pause_resume_checkpoint_is_not_canonical_session_snapshot() -> None:
    checkpoint = AiSandboxPauseResumeCheckpoint(
        checkpoint_id="pause-1",
        run_id="full-auto-run-001",
        state_fingerprint="fp-state",
        round_index=1,
        next_actor_id="investigator-2",
        pause_reason="user_pause",
        metadata={"scope": "sandbox_pause_only"},
        not_canonical_session_snapshot=True,
    )

    assert checkpoint.not_canonical_session_snapshot is True
    assert checkpoint.to_payload()["not_canonical_session_snapshot"] is True


def test_dependency_boundary_has_no_runtime_or_authoritative_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_synthetic_state_contract.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
    )
    for marker in forbidden_import_fragments:
        assert marker not in import_lines
