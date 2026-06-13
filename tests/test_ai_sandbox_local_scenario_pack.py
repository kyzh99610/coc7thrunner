from __future__ import annotations

import json
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_local_scenario_pack import (
    build_sample_local_scenario_pack,
    compact_scenario_pack_context,
    editable_scenario_pack_public_metadata,
    load_local_scenario_pack,
    render_editable_scenario_pack_public_summary,
    scenario_pack_context_json,
    scenario_pack_metadata,
    validate_local_scenario_pack,
    write_editable_scenario_pack_public_metadata,
    write_local_scenario_pack,
)


def test_scenario_pack_helper_builds_valid_sample_pack() -> None:
    payload = build_sample_local_scenario_pack()

    assert validate_local_scenario_pack(payload) is None
    assert payload["scenario_id"] == "fog-library-demo"
    assert payload["public_safe"] is True


def test_scenario_pack_validates_required_fields() -> None:
    payload = build_sample_local_scenario_pack()

    assert validate_local_scenario_pack(payload) is None


def test_scenario_pack_rejects_missing_title() -> None:
    payload = build_sample_local_scenario_pack()
    payload.pop("title")

    assert validate_local_scenario_pack(payload) == "missing_required_field:title"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "canonical_progression",
    ),
)
def test_scenario_pack_rejects_forbidden_markers(marker: str) -> None:
    payload = build_sample_local_scenario_pack()
    payload["summary"] = marker

    assert validate_local_scenario_pack(payload) == "forbidden_marker_in_scenario_pack"


def test_scenario_pack_rejects_remote_url_fields() -> None:
    payload = build_sample_local_scenario_pack()
    payload["summary"] = "See https://example.com/module"

    assert validate_local_scenario_pack(payload) == "remote_url_forbidden"


def test_scenario_pack_rejects_absolute_external_file_references() -> None:
    payload = build_sample_local_scenario_pack()
    payload["summary"] = "Read D:\\secret\\scenario.txt"

    assert (
        validate_local_scenario_pack(payload)
        == "absolute_external_file_reference_forbidden"
    )


def test_scenario_pack_enforces_public_safe_true() -> None:
    payload = build_sample_local_scenario_pack()
    payload["public_safe"] = False

    assert validate_local_scenario_pack(payload) == "scenario_pack_must_be_public_safe"


def test_scenario_pack_enforces_dev_only_true() -> None:
    payload = build_sample_local_scenario_pack()
    payload["dev_only"] = False

    assert validate_local_scenario_pack(payload) == "scenario_pack_must_be_dev_only"


def test_scenario_pack_serializes_to_json(tmp_path: Path) -> None:
    path = tmp_path / "scenario-pack.json"

    write_local_scenario_pack(build_sample_local_scenario_pack(), path)

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["scenario_id"] == "fog-library-demo"


def test_scenario_pack_loads_from_json(tmp_path: Path) -> None:
    path = tmp_path / "scenario-pack.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), path)

    payload = load_local_scenario_pack(path)

    assert payload["title"] == "Fog Library Demo"
    assert payload["dev_only"] is True


def test_scenario_pack_produces_compact_prompt_context() -> None:
    context = compact_scenario_pack_context(build_sample_local_scenario_pack())

    assert context["scenario_pack_id"] == "fog-library-demo"
    assert "compact_prompt_context" in context
    assert "Fog Library Demo" in context["compact_prompt_context"]


def test_compact_prompt_context_includes_locations_public_npcs_and_clue_seeds() -> None:
    context = compact_scenario_pack_context(build_sample_local_scenario_pack())
    prompt_context = context["compact_prompt_context"]

    assert "旧图书馆" in prompt_context
    assert "玛拉" in prompt_context
    assert "失踪借书卡" in prompt_context


def test_scenario_pack_context_json_is_public_safe() -> None:
    rendered = scenario_pack_context_json(build_sample_local_scenario_pack())

    assert "fog-library-demo" in rendered
    assert "raw_context" not in rendered
    assert "private_notes" not in rendered


def test_scenario_pack_metadata_includes_public_safe_display_labels() -> None:
    metadata = scenario_pack_metadata(build_sample_local_scenario_pack())

    assert metadata["scenario_pack_location_labels"] == (
        "Old Library, Reading Room, Archive Desk"
    )
    assert metadata["scenario_pack_npc_labels"] == "librarian, night guard"
    assert metadata["scenario_pack_clue_seed_labels"] == (
        "Missing library card, Wet footprint, Torn index slip"
    )


def test_editable_scenario_pack_metadata_exposes_public_fields(tmp_path: Path) -> None:
    pack = build_sample_local_scenario_pack()
    pack_path = tmp_path / "fog-library-demo.json"
    write_local_scenario_pack(pack, pack_path)

    metadata = editable_scenario_pack_public_metadata(
        load_local_scenario_pack(pack_path),
        scenario_pack_path=pack_path,
        overrides={
            "scenario_title": "Edited Fog Library Demo",
            "scenario_title_zh": "编辑后的雾中图书馆",
            "location_label_zh": "主阅览室",
            "npc_public_labels": ["图书管理员", "夜班保安"],
            "clue_public_labels": ["失踪借书卡", "潮湿脚印"],
            "max_rounds_hint": 5,
        },
    )

    assert metadata.scenario_pack_path == str(pack_path)
    assert metadata.scenario_id == "fog-library-demo"
    assert metadata.scenario_title == "Edited Fog Library Demo"
    assert metadata.scenario_title_zh == "编辑后的雾中图书馆"
    assert metadata.location_label_zh == "主阅览室"
    assert metadata.npc_public_labels == ("图书管理员", "夜班保安")
    assert metadata.clue_public_labels == ("失踪借书卡", "潮湿脚印")
    assert metadata.max_rounds_hint == 5
    assert metadata.public_safe is True
    assert metadata.dev_only is True
    assert metadata.not_authoritative is True


def test_editable_scenario_pack_summary_is_public_safe() -> None:
    metadata = editable_scenario_pack_public_metadata(build_sample_local_scenario_pack())
    summary = render_editable_scenario_pack_public_summary(metadata)

    assert "Local scenario pack editor / 本地团本公开字段编辑" in summary
    assert "scenario_id=fog-library-demo" in summary
    assert "scenario_title_zh=雾中图书馆 Demo" in summary
    assert "location_label_zh=旧图书馆" in summary
    assert "npc_public_labels=图书管理员, 夜班保安" in summary
    assert "clue_public_labels=失踪借书卡, 潮湿脚印, 撕裂索引条" in summary
    assert "public_safe=true" in summary
    assert "raw_provider_body" not in summary
    assert "raw_model_output" not in summary
    assert "private_notes" not in summary
    assert "secret_state_refs" not in summary


def test_editable_scenario_pack_export_writes_only_safe_dev_artifact_path(
    tmp_path: Path,
) -> None:
    metadata = editable_scenario_pack_public_metadata(build_sample_local_scenario_pack())
    output = tmp_path / "build-artifacts" / "editable-scenario-pack-metadata.json"

    write_editable_scenario_pack_public_metadata(metadata, output)

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["scenario_id"] == "fog-library-demo"
    assert payload["public_safe"] is True


def test_editable_scenario_pack_export_rejects_non_artifact_path(tmp_path: Path) -> None:
    metadata = editable_scenario_pack_public_metadata(build_sample_local_scenario_pack())

    with pytest.raises(ValueError, match="editable_metadata_export_must_target_build_artifacts"):
        write_editable_scenario_pack_public_metadata(
            metadata,
            Path("docs") / "editable-scenario-pack-metadata.json",
        )
