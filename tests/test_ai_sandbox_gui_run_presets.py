from __future__ import annotations

import json
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_gui_run_presets import (
    DEFAULT_PROVIDER_MODEL,
    DEFAULT_PROVIDER_PRESET,
    AiSandboxGuiRunPreset,
    build_default_gui_run_preset,
    load_gui_run_preset,
    preset_with_local_scenario_pack,
    preset_without_local_scenario_pack,
    public_safe_player_archetype_hints,
    save_gui_run_preset,
    validate_gui_run_preset,
)
from coc_runner.application.ai_sandbox_local_scenario_pack import (
    build_sample_local_scenario_pack,
    write_local_scenario_pack,
)


def test_preset_helper_builds_default_preset() -> None:
    preset = build_default_gui_run_preset()

    assert preset.preset_name
    assert preset.public_safe is True


def test_default_preset_uses_qwen_ollama_two_players_and_gui_rounds() -> None:
    preset = build_default_gui_run_preset()

    assert preset.provider_model == DEFAULT_PROVIDER_MODEL == "qwen2.5:1.5b"
    assert preset.provider_preset == DEFAULT_PROVIDER_PRESET == "ollama-generate"
    assert preset.players == 2
    assert preset.max_rounds == 5


def test_default_preset_uses_all_three_scenario() -> None:
    preset = build_default_gui_run_preset()

    assert preset.scenario_choice == "all-three"
    assert preset.variant_choice == "all-three"


@pytest.mark.parametrize("players", (2, 3, 4))
def test_preset_validates_supported_player_count(players: int) -> None:
    preset = _preset(players=players)

    assert validate_gui_run_preset(preset) is None


@pytest.mark.parametrize("players", (1, 5))
def test_preset_rejects_invalid_player_count(players: int) -> None:
    preset = _preset(players=players)

    assert validate_gui_run_preset(preset) == "players_must_be_2_to_4"


def test_preset_rejects_invalid_scenario_choice() -> None:
    preset = _preset(scenario_choice="haunted-library", variant_choice="haunted-library")

    assert validate_gui_run_preset(preset) == "unsupported_scenario_choice"


def test_preset_serializes_to_json(tmp_path: Path) -> None:
    path = tmp_path / "preset.json"
    save_gui_run_preset(build_default_gui_run_preset(), path)

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["preset_name"]
    assert payload["public_safe"] is True


def test_preset_loads_from_json(tmp_path: Path) -> None:
    path = tmp_path / "preset.json"
    save_gui_run_preset(_preset(players=3), path)

    loaded = load_gui_run_preset(path)

    assert loaded.players == 3
    assert loaded.investigator_archetypes == (
        "journalist / 记者",
        "doctor / 医生",
        "custom / 自定义",
    )


def test_preset_can_store_local_scenario_pack_path_and_id(tmp_path: Path) -> None:
    pack_path = tmp_path / "fog-library-demo.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), pack_path)

    preset = preset_with_local_scenario_pack(build_default_gui_run_preset(), pack_path)

    assert preset.local_scenario_pack_path == str(pack_path)
    assert preset.local_scenario_pack_id == "fog-library-demo"
    assert "图书馆" in preset.local_scenario_pack_title
    assert validate_gui_run_preset(preset) is None


def test_preset_can_clear_local_scenario_pack(tmp_path: Path) -> None:
    pack_path = tmp_path / "fog-library-demo.json"
    write_local_scenario_pack(build_sample_local_scenario_pack(), pack_path)
    preset = preset_with_local_scenario_pack(build_default_gui_run_preset(), pack_path)

    cleared = preset_without_local_scenario_pack(preset)

    assert cleared.local_scenario_pack_path == ""
    assert cleared.local_scenario_pack_id == ""
    assert validate_gui_run_preset(cleared) is None


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
    ),
)
def test_preset_rejects_forbidden_markers(tmp_path: Path, marker: str) -> None:
    path = tmp_path / "preset.json"
    payload = build_default_gui_run_preset().to_payload()
    payload["tone_hint"] = marker
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="forbidden_marker_in_preset"):
        load_gui_run_preset(path)


def test_preset_marks_public_safe_dev_only_and_not_authoritative() -> None:
    preset = build_default_gui_run_preset()

    assert preset.public_safe is True
    assert preset.dev_only is True
    assert preset.not_authoritative is True


def test_public_safe_player_archetype_hints_are_sanitized_and_padded() -> None:
    hints = public_safe_player_archetype_hints(
        ("journalist\nsecret", "doctor"),
        players=4,
    )

    assert hints == (
        "journalist secret",
        "doctor",
        "custom / 自定义",
        "custom / 自定义",
    )


def _preset(**overrides: object) -> AiSandboxGuiRunPreset:
    values = build_default_gui_run_preset().to_payload()
    values.update(overrides)
    return AiSandboxGuiRunPreset(
        preset_name=str(values["preset_name"]),
        scenario_choice=str(values["scenario_choice"]),
        variant_choice=str(values["variant_choice"]),
        provider_preset=str(values["provider_preset"]),
        provider_model=str(values["provider_model"]),
        players=int(values["players"]),
        max_rounds=int(values["max_rounds"]),
        investigator_archetypes=tuple(values["investigator_archetypes"]),
        investigator_profession_hints=tuple(values["investigator_profession_hints"]),
        tone_hint=str(values["tone_hint"]),
        observer_mode=bool(values["observer_mode"]),
        output_dir=str(values["output_dir"]),
        public_safe=bool(values["public_safe"]),
        dev_only=bool(values["dev_only"]),
        not_authoritative=bool(values["not_authoritative"]),
    )
