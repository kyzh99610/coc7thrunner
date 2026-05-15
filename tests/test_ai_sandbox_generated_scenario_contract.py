from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from coc_runner.application import ai_sandbox_generated_scenario_contract
from coc_runner.application.ai_sandbox_full_auto_run_contract import (
    AiSandboxGeneratedScenarioSource,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedClueGraphRef,
    AiSandboxGeneratedClueRef,
    AiSandboxGeneratedLocationRef,
    AiSandboxGeneratedNpcRef,
    AiSandboxGeneratedScenarioArtifact,
    AiSandboxGeneratedScenarioPolicy,
    AiSandboxGeneratedScenarioViolationCode,
    AiSandboxScenarioElementKind,
    AiSandboxScenarioTextRef,
    AiSandboxScenarioVisibility,
    fingerprint_text,
    stable_fingerprint,
)


def _opening_scene(**overrides: object) -> AiSandboxScenarioTextRef:
    payload = {
        "ref_id": "opening-room",
        "visibility": AiSandboxScenarioVisibility.PUBLIC,
        "text_fingerprint": "fp-opening-scene",
        "summary": "Investigators arrive at the fogbound guesthouse lobby.",
        "language": "zh-CN",
        "metadata": {"kind": AiSandboxScenarioElementKind.OPENING_SCENE.value},
    }
    payload.update(overrides)
    return AiSandboxScenarioTextRef.build(**payload)


def _content_note(**overrides: object) -> AiSandboxScenarioTextRef:
    payload = {
        "ref_id": "content-note-1",
        "visibility": AiSandboxScenarioVisibility.PUBLIC,
        "text_fingerprint": "fp-content-note-1",
        "summary": "Low-intensity horror; avoid graphic body detail.",
        "language": "zh-CN",
        "metadata": {"kind": AiSandboxScenarioElementKind.CONTENT_NOTE.value},
    }
    payload.update(overrides)
    return AiSandboxScenarioTextRef.build(**payload)


def _location(location_id: str = "loc-lobby", **overrides: object) -> AiSandboxGeneratedLocationRef:
    payload = {
        "location_id": location_id,
        "display_name": "Fogbound Guesthouse Lobby",
        "public_description_fingerprint": "fp-location-public-lobby",
        "kp_only_notes_fingerprint": "fp-location-kp-lobby",
        "tags": ("arrival", "public"),
        "metadata": {"kind": AiSandboxScenarioElementKind.LOCATION.value},
    }
    payload.update(overrides)
    return AiSandboxGeneratedLocationRef.build(**payload)


def _npc(npc_id: str = "npc-innkeeper", **overrides: object) -> AiSandboxGeneratedNpcRef:
    payload = {
        "npc_id": npc_id,
        "display_name": "Innkeeper Qin",
        "public_description_fingerprint": "fp-npc-public-qin",
        "kp_only_motivation_fingerprint": "fp-npc-kp-qin",
        "relationship_tags": ("host", "nervous"),
        "metadata": {"kind": AiSandboxScenarioElementKind.NPC.value},
    }
    payload.update(overrides)
    return AiSandboxGeneratedNpcRef.build(**payload)


def _clue(clue_id: str = "clue-ledger", **overrides: object) -> AiSandboxGeneratedClueRef:
    payload = {
        "clue_id": clue_id,
        "display_name": "Old ledger page",
        "visibility": AiSandboxScenarioVisibility.PUBLIC,
        "public_text_fingerprint": "fp-clue-public-ledger",
        "kp_only_truth_fingerprint": "fp-clue-kp-ledger",
        "discovery_conditions_fingerprint": "fp-discovery-ledger",
        "source_location_ids": ("loc-lobby",),
        "related_npc_ids": ("npc-innkeeper",),
        "metadata": {"kind": AiSandboxScenarioElementKind.CLUE.value},
    }
    payload.update(overrides)
    return AiSandboxGeneratedClueRef.build(**payload)


def _hidden_clue(**overrides: object) -> AiSandboxGeneratedClueRef:
    payload = {
        "clue_id": "clue-basement-list",
        "display_name": "Basement list",
        "visibility": AiSandboxScenarioVisibility.HIDDEN,
        "public_text_fingerprint": None,
        "kp_only_truth_fingerprint": "fp-clue-kp-basement-list",
        "discovery_conditions_fingerprint": "fp-discovery-basement-list",
        "source_location_ids": ("loc-lobby",),
        "related_npc_ids": ("npc-innkeeper",),
        "metadata": {"kind": AiSandboxScenarioElementKind.CLUE.value},
    }
    payload.update(overrides)
    return AiSandboxGeneratedClueRef.build(**payload)


def _red_herring(**overrides: object) -> AiSandboxGeneratedClueRef:
    payload = {
        "clue_id": "clue-broken-clock",
        "display_name": "Broken lobby clock",
        "visibility": AiSandboxScenarioVisibility.PUBLIC,
        "public_text_fingerprint": "fp-red-public-clock",
        "kp_only_truth_fingerprint": "fp-red-kp-clock",
        "discovery_conditions_fingerprint": "fp-discovery-clock",
        "source_location_ids": ("loc-lobby",),
        "related_npc_ids": ("npc-innkeeper",),
        "metadata": {"kind": AiSandboxScenarioElementKind.RED_HERRING.value},
    }
    payload.update(overrides)
    return AiSandboxGeneratedClueRef.build(**payload)


def _clue_graph(**overrides: object) -> AiSandboxGeneratedClueGraphRef:
    payload = {
        "graph_id": "graph-guesthouse",
        "clue_ids": ("clue-ledger", "clue-basement-list", "clue-broken-clock"),
        "edge_fingerprint": "fp-clue-graph-edges",
        "required_core_clue_ids": ("clue-ledger", "clue-basement-list"),
        "metadata": {"kind": "clue_graph"},
    }
    payload.update(overrides)
    return AiSandboxGeneratedClueGraphRef.build(**payload)


def _artifact(**overrides: object) -> AiSandboxGeneratedScenarioArtifact:
    public_premise = "A fogbound guesthouse has old debts and a missing guest."
    payload = {
        "scenario_id": "scenario-generated-001",
        "title": "Fogbound Guesthouse",
        "language": "zh-CN",
        "public_premise": public_premise,
        "public_premise_fingerprint": fingerprint_text(public_premise),
        "kp_only_truth_fingerprint": "fp-kp-only-truth",
        "opening_scene_ref": _opening_scene(),
        "location_refs": (_location(),),
        "npc_refs": (_npc(),),
        "clue_refs": (_clue(), _hidden_clue()),
        "clue_graph_ref": _clue_graph(),
        "red_herring_refs": (_red_herring(),),
        "content_notes": (_content_note(),),
        "player_facing_seed_fingerprint": "fp-player-facing-seed",
        "generation_profile_id": "local-fake",
        "metadata": {"phase": "18c", "storage": "fingerprint_only"},
    }
    payload.update(overrides)
    return AiSandboxGeneratedScenarioArtifact.build(**payload)


def _codes(result) -> set[str]:
    return {violation.code.value for violation in result.violations}


def test_valid_generated_scenario_validates() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact())

    assert result.is_valid is True


def test_valid_generated_scenario_converts_to_public_preview() -> None:
    preview = AiSandboxGeneratedScenarioPolicy().to_public_preview(_artifact())

    assert preview.title == "Fogbound Guesthouse"
    assert "fogbound guesthouse" in preview.public_premise.lower()


def test_public_preview_excludes_kp_only_truth() -> None:
    preview = AiSandboxGeneratedScenarioPolicy().to_public_preview(_artifact())
    serialized = json.dumps(preview.to_payload(), ensure_ascii=False)

    assert "kp_only_truth" not in serialized
    assert "fp-kp-only-truth" not in serialized


def test_public_preview_excludes_hidden_clue() -> None:
    preview = AiSandboxGeneratedScenarioPolicy().to_public_preview(_artifact())
    serialized = json.dumps(preview.to_payload(), ensure_ascii=False)

    assert "Basement list" not in serialized


def test_public_preview_excludes_secret_markers() -> None:
    preview = AiSandboxGeneratedScenarioPolicy().to_public_preview(_artifact())
    serialized = json.dumps(preview.to_payload(), ensure_ascii=False)

    assert "AI_PLAYER_SECRET_MARKER" not in serialized
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized


def test_kp_preview_metadata_contains_counts_and_fingerprints_only() -> None:
    metadata = AiSandboxGeneratedScenarioPolicy().to_kp_preview_metadata(_artifact())
    payload = metadata.to_payload()

    assert payload["kp_only_truth_fingerprint"] == "fp-kp-only-truth"
    assert payload["hidden_clue_count"] == 1
    assert payload["core_clue_count"] == 2
    assert payload["red_herring_count"] == 1


def test_kp_preview_metadata_excludes_raw_kp_only_truth() -> None:
    metadata = AiSandboxGeneratedScenarioPolicy().to_kp_preview_metadata(_artifact())
    serialized = json.dumps(metadata.to_payload(), ensure_ascii=False)

    assert "秦老板知道真相" not in serialized
    assert "raw_kp_truth" not in serialized


def test_scenario_converts_to_phase18b_generated_scenario_ref() -> None:
    ref = AiSandboxGeneratedScenarioPolicy().to_full_auto_scenario_ref(_artifact())

    assert ref.scenario_id == "scenario-generated-001"
    assert ref.public_premise_fingerprint == fingerprint_text(
        "A fogbound guesthouse has old debts and a missing guest."
    )


def test_scenario_ref_source_is_generated() -> None:
    ref = AiSandboxGeneratedScenarioPolicy().to_full_auto_scenario_ref(_artifact())

    assert ref.source == AiSandboxGeneratedScenarioSource.GENERATED


def test_scenario_ref_contains_fingerprints_only() -> None:
    ref = AiSandboxGeneratedScenarioPolicy().to_full_auto_scenario_ref(_artifact())
    serialized = json.dumps(ref.to_payload(), ensure_ascii=False)

    assert "fp-kp-only-truth" in serialized
    assert "A fogbound guesthouse" not in serialized
    assert "Basement list" not in serialized


def test_rejects_missing_scenario_id() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(scenario_id=""))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_SCENARIO_ID.value in _codes(result)


def test_rejects_missing_title() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(title=""))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_TITLE.value in _codes(result)


def test_rejects_missing_public_premise() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(public_premise="", public_premise_fingerprint="")
    )

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_PUBLIC_PREMISE.value in _codes(result)


def test_rejects_missing_kp_only_truth_fingerprint() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(kp_only_truth_fingerprint="")
    )

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_KP_ONLY_TRUTH_FINGERPRINT.value in _codes(result)


def test_rejects_missing_opening_scene() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(opening_scene_ref=None)
    )

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_OPENING_SCENE.value in _codes(result)


def test_rejects_no_locations() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(location_refs=()))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_LOCATION.value in _codes(result)


def test_rejects_no_npcs() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(npc_refs=()))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_NPC.value in _codes(result)


def test_rejects_no_clues() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(clue_refs=()))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_CLUE.value in _codes(result)


def test_rejects_missing_clue_graph() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(clue_graph_ref=None)
    )

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_CLUE_GRAPH.value in _codes(result)


def test_rejects_clue_graph_unknown_clue_id() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(clue_graph_ref=_clue_graph(clue_ids=("unknown-clue",)))
    )

    assert AiSandboxGeneratedScenarioViolationCode.UNKNOWN_CLUE_ID.value in _codes(result)


def test_rejects_core_clue_unknown_clue_id() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(clue_graph_ref=_clue_graph(required_core_clue_ids=("unknown-core",)))
    )

    assert AiSandboxGeneratedScenarioViolationCode.UNKNOWN_CORE_CLUE_ID.value in _codes(result)


def test_rejects_clue_source_unknown_location_id() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(clue_refs=(_clue(source_location_ids=("unknown-location",)), _hidden_clue()))
    )

    assert AiSandboxGeneratedScenarioViolationCode.UNKNOWN_SOURCE_LOCATION_ID.value in _codes(result)


def test_rejects_clue_related_unknown_npc_id() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(clue_refs=(_clue(related_npc_ids=("unknown-npc",)), _hidden_clue()))
    )

    assert AiSandboxGeneratedScenarioViolationCode.UNKNOWN_RELATED_NPC_ID.value in _codes(result)


def test_rejects_red_herring_also_required_core_clue() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(
            clue_graph_ref=_clue_graph(
                required_core_clue_ids=("clue-ledger", "clue-broken-clock")
            )
        )
    )

    assert AiSandboxGeneratedScenarioViolationCode.RED_HERRING_CORE_CLUE.value in _codes(result)


def test_rejects_missing_player_facing_seed_fingerprint() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(player_facing_seed_fingerprint="")
    )

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_PLAYER_FACING_SEED_FINGERPRINT.value in _codes(result)


def test_rejects_missing_language() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(_artifact(language=""))

    assert AiSandboxGeneratedScenarioViolationCode.MISSING_LANGUAGE.value in _codes(result)


def test_rejects_raw_context_marker_in_metadata() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "raw_context"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_raw_provider_envelope_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "raw_provider_envelope"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_raw_model_output_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "raw_model_output"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.RAW_MARKER_REJECTED.value in _codes(result)


def test_rejects_private_notes_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "private_notes"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.SECRET_MARKER_REJECTED.value in _codes(result)


def test_rejects_ai_player_secret_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "AI_PLAYER_SECRET_MARKER"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.SECRET_MARKER_REJECTED.value in _codes(result)


def test_rejects_secret_state_refs() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "secret_state_refs"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.SECRET_MARKER_REJECTED.value in _codes(result)


def test_rejects_authoritative_apply_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "authoritative_apply"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.AUTHORITATIVE_MARKER_REJECTED.value in _codes(result)


def test_rejects_enqueue_review_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "enqueue_review"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED.value in _codes(result)


def test_rejects_approve_action_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "approve_action"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED.value in _codes(result)


def test_rejects_table_loop_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "table_loop"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.REVIEW_OR_TABLE_LOOP_MARKER_REJECTED.value in _codes(result)


def test_rejects_data_coc_runner_db_marker() -> None:
    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(
        _artifact(metadata={"debug": "data/coc_runner.db"})
    )

    assert AiSandboxGeneratedScenarioViolationCode.PRODUCTION_DB_MARKER_REJECTED.value in _codes(result)


def test_deterministic_fingerprint_for_scenario_ref() -> None:
    policy = AiSandboxGeneratedScenarioPolicy()
    ref_one = policy.to_full_auto_scenario_ref(_artifact())
    ref_two = policy.to_full_auto_scenario_ref(_artifact())

    assert stable_fingerprint(ref_one.to_payload()) == stable_fingerprint(ref_two.to_payload())


def test_content_notes_appear_in_public_preview_only_as_summaries() -> None:
    preview = AiSandboxGeneratedScenarioPolicy().to_public_preview(_artifact())
    serialized = json.dumps(preview.to_payload(), ensure_ascii=False)

    assert "Low-intensity horror" in serialized
    assert "fp-content-note-1" not in serialized


def test_public_premise_fingerprint_mismatch_rejected() -> None:
    artifact = replace(_artifact(), public_premise_fingerprint="wrong")

    result = AiSandboxGeneratedScenarioPolicy().validate_artifact(artifact)

    assert AiSandboxGeneratedScenarioViolationCode.PUBLIC_PREMISE_FINGERPRINT_MISMATCH.value in _codes(result)


def test_dependency_boundary_has_no_runtime_imports() -> None:
    source = Path(ai_sandbox_generated_scenario_contract.__file__).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    )

    forbidden = [
        "provider_runtime",
        "shim",
        "model_process",
        "process_manager",
        "SessionService",
        "repository",
        "review",
        "approve",
        "table_loop",
        "api",
        "electron",
        "db_probe",
    ]

    assert [marker for marker in forbidden if marker in import_lines] == []
