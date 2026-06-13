from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_local_scenario_pack import (
    editable_scenario_pack_public_metadata,
    load_local_scenario_pack,
    render_editable_scenario_pack_public_summary,
)


JsonObject = dict[str, Any]

DEFAULT_PROVIDER_PRESET = "ollama-generate"
DEFAULT_PROVIDER_MODEL = "qwen2.5:1.5b"
DEFAULT_SCENARIO_CHOICE = "all-three"
DEFAULT_PLAYERS = 2
DEFAULT_MAX_ROUNDS = 5
DEFAULT_INVESTIGATOR_HINTS = ("journalist / 记者", "doctor / 医生")
SUPPORTED_SCENARIO_CHOICES = (
    "all-three",
    "fog-hotel",
    "locked-museum",
    "midnight-train",
)
SUPPORTED_ROLE_OPTIONS = (
    "Journalist / 记者",
    "Doctor / 医生",
    "Detective / 侦探",
    "Professor / 教授",
    "Occultist / 神秘学者",
    "Police / 警员",
    "Student / 学生",
    "Custom / 自定义",
)
FORBIDDEN_PRESET_MARKERS = (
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
)


@dataclass(frozen=True)
class AiSandboxGuiRunPreset:
    preset_name: str
    scenario_choice: str
    variant_choice: str
    provider_preset: str
    provider_model: str
    players: int
    max_rounds: int
    investigator_archetypes: tuple[str, ...]
    investigator_profession_hints: tuple[str, ...]
    tone_hint: str
    observer_mode: bool
    output_dir: str
    local_scenario_pack_path: str = ""
    local_scenario_pack_id: str = ""
    local_scenario_pack_title: str = ""
    local_scenario_pack_title_zh: str = ""
    local_scenario_pack_location_label: str = ""
    local_scenario_pack_location_label_zh: str = ""
    local_scenario_pack_premise_public: str = ""
    local_scenario_pack_premise_public_zh: str = ""
    local_scenario_pack_npc_public_labels: tuple[str, ...] = ()
    local_scenario_pack_clue_public_labels: tuple[str, ...] = ()
    local_scenario_pack_public_safety_notes: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["investigator_archetypes"] = list(self.investigator_archetypes)
        payload["investigator_profession_hints"] = list(
            self.investigator_profession_hints
        )
        payload["local_scenario_pack_npc_public_labels"] = list(
            self.local_scenario_pack_npc_public_labels
        )
        payload["local_scenario_pack_clue_public_labels"] = list(
            self.local_scenario_pack_clue_public_labels
        )
        return payload


def build_default_gui_run_preset(
    *,
    output_dir: str = "build-artifacts/local-model-baseline/phase62a/gui-run",
) -> AiSandboxGuiRunPreset:
    return AiSandboxGuiRunPreset(
        preset_name="Default cyber-cricket observer preset / 默认塞博斗蛐蛐观战预设",
        scenario_choice=DEFAULT_SCENARIO_CHOICE,
        variant_choice=DEFAULT_SCENARIO_CHOICE,
        provider_preset=DEFAULT_PROVIDER_PRESET,
        provider_model=DEFAULT_PROVIDER_MODEL,
        players=DEFAULT_PLAYERS,
        max_rounds=DEFAULT_MAX_ROUNDS,
        investigator_archetypes=DEFAULT_INVESTIGATOR_HINTS,
        investigator_profession_hints=DEFAULT_INVESTIGATOR_HINTS,
        tone_hint="investigative dread / 调查向克苏鲁压迫感",
        observer_mode=True,
        output_dir=output_dir,
    )


def validate_gui_run_preset(preset: AiSandboxGuiRunPreset) -> str | None:
    if not preset.public_safe:
        return "preset_must_be_public_safe"
    if not preset.dev_only:
        return "preset_must_be_dev_only"
    if not preset.not_authoritative:
        return "preset_must_be_not_authoritative"
    if preset.scenario_choice not in SUPPORTED_SCENARIO_CHOICES:
        return "unsupported_scenario_choice"
    if preset.variant_choice not in SUPPORTED_SCENARIO_CHOICES:
        return "unsupported_variant_choice"
    if preset.local_scenario_pack_path:
        try:
            pack = load_local_scenario_pack(Path(preset.local_scenario_pack_path))
        except ValueError:
            return "invalid_local_scenario_pack"
        if preset.local_scenario_pack_id and preset.local_scenario_pack_id != str(
            pack.get("scenario_id", "")
        ):
            return "local_scenario_pack_id_mismatch"
    if preset.players < 2 or preset.players > 4:
        return "players_must_be_2_to_4"
    if not preset.provider_preset.strip():
        return "missing_provider_preset"
    if not preset.provider_model.strip():
        return "missing_provider_model"
    if _contains_forbidden_marker(preset.to_payload()):
        return "forbidden_marker_in_preset"
    return None


def save_gui_run_preset(
    preset: AiSandboxGuiRunPreset,
    path: Path,
) -> None:
    invalid = validate_gui_run_preset(preset)
    if invalid is not None:
        raise ValueError(invalid)
    if _path_mentions_production_db(path):
        raise ValueError("production_db_path_forbidden")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(preset.to_payload(), ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def load_gui_run_preset(path: Path) -> AiSandboxGuiRunPreset:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_preset_json") from exc
    if not isinstance(payload, Mapping):
        raise ValueError("invalid_preset_payload")
    if _contains_forbidden_marker(payload):
        raise ValueError("forbidden_marker_in_preset")
    preset = preset_from_payload(payload)
    invalid = validate_gui_run_preset(preset)
    if invalid is not None:
        raise ValueError(invalid)
    return preset


def preset_from_payload(payload: Mapping[str, Any]) -> AiSandboxGuiRunPreset:
    players = _int(payload.get("players")) or DEFAULT_PLAYERS
    hints = _safe_hint_tuple(
        payload.get("investigator_archetypes")
        or payload.get("investigator_profession_hints")
        or DEFAULT_INVESTIGATOR_HINTS,
        players=players,
    )
    profession_hints = _safe_hint_tuple(
        payload.get("investigator_profession_hints") or hints,
        players=players,
    )
    scenario_choice = _safe_text(payload.get("scenario_choice")) or _safe_text(
        payload.get("variant_choice")
    )
    scenario_choice = scenario_choice or DEFAULT_SCENARIO_CHOICE
    return AiSandboxGuiRunPreset(
        preset_name=_safe_text(payload.get("preset_name")) or "Untitled preset",
        scenario_choice=scenario_choice,
        variant_choice=_safe_text(payload.get("variant_choice")) or scenario_choice,
        provider_preset=_safe_text(payload.get("provider_preset"))
        or DEFAULT_PROVIDER_PRESET,
        provider_model=_safe_text(payload.get("provider_model")) or DEFAULT_PROVIDER_MODEL,
        players=players,
        max_rounds=_int(payload.get("max_rounds")) or DEFAULT_MAX_ROUNDS,
        investigator_archetypes=hints,
        investigator_profession_hints=profession_hints,
        tone_hint=_safe_text(payload.get("tone_hint")),
        observer_mode=_bool(payload.get("observer_mode"), default=True),
        output_dir=_safe_text(payload.get("output_dir")),
        local_scenario_pack_path=_safe_path_text(payload.get("local_scenario_pack_path")),
        local_scenario_pack_id=_safe_text(payload.get("local_scenario_pack_id")),
        local_scenario_pack_title=_safe_text(payload.get("local_scenario_pack_title")),
        local_scenario_pack_title_zh=_safe_text(
            payload.get("local_scenario_pack_title_zh")
        ),
        local_scenario_pack_location_label=_safe_text(
            payload.get("local_scenario_pack_location_label")
        ),
        local_scenario_pack_location_label_zh=_safe_text(
            payload.get("local_scenario_pack_location_label_zh")
        ),
        local_scenario_pack_premise_public=_safe_text(
            payload.get("local_scenario_pack_premise_public")
        ),
        local_scenario_pack_premise_public_zh=_safe_text(
            payload.get("local_scenario_pack_premise_public_zh")
        ),
        local_scenario_pack_npc_public_labels=_safe_text_tuple(
            payload.get("local_scenario_pack_npc_public_labels") or ()
        ),
        local_scenario_pack_clue_public_labels=_safe_text_tuple(
            payload.get("local_scenario_pack_clue_public_labels") or ()
        ),
        local_scenario_pack_public_safety_notes=_safe_text(
            payload.get("local_scenario_pack_public_safety_notes")
        ),
        public_safe=_bool(payload.get("public_safe"), default=True),
        dev_only=_bool(payload.get("dev_only"), default=True),
        not_authoritative=_bool(payload.get("not_authoritative"), default=True),
    )


def public_safe_player_archetype_hints(
    hints: Sequence[str],
    *,
    players: int,
) -> tuple[str, ...]:
    return _safe_hint_tuple(hints, players=players)


def preset_with_local_scenario_pack(
    preset: AiSandboxGuiRunPreset,
    pack_path: Path,
) -> AiSandboxGuiRunPreset:
    pack = load_local_scenario_pack(pack_path)
    metadata = editable_scenario_pack_public_metadata(
        pack,
        scenario_pack_path=pack_path,
    )
    return AiSandboxGuiRunPreset(
        **{
            **preset.to_payload(),
            "local_scenario_pack_path": str(pack_path),
            "local_scenario_pack_id": metadata.scenario_id,
            "local_scenario_pack_title": metadata.scenario_title,
            "local_scenario_pack_title_zh": metadata.scenario_title_zh,
            "local_scenario_pack_location_label": metadata.location_label,
            "local_scenario_pack_location_label_zh": metadata.location_label_zh,
            "local_scenario_pack_premise_public": metadata.premise_public,
            "local_scenario_pack_premise_public_zh": metadata.premise_public_zh,
            "local_scenario_pack_npc_public_labels": metadata.npc_public_labels,
            "local_scenario_pack_clue_public_labels": metadata.clue_public_labels,
            "local_scenario_pack_public_safety_notes": metadata.public_safety_notes,
        }
    )


def preset_without_local_scenario_pack(
    preset: AiSandboxGuiRunPreset,
) -> AiSandboxGuiRunPreset:
    return AiSandboxGuiRunPreset(
        **{
            **preset.to_payload(),
            "local_scenario_pack_path": "",
            "local_scenario_pack_id": "",
            "local_scenario_pack_title": "",
            "local_scenario_pack_title_zh": "",
            "local_scenario_pack_location_label": "",
            "local_scenario_pack_location_label_zh": "",
            "local_scenario_pack_premise_public": "",
            "local_scenario_pack_premise_public_zh": "",
            "local_scenario_pack_npc_public_labels": (),
            "local_scenario_pack_clue_public_labels": (),
            "local_scenario_pack_public_safety_notes": "",
        }
    )


def render_preset_local_scenario_pack_editor_summary(
    preset: AiSandboxGuiRunPreset,
) -> str:
    if not preset.local_scenario_pack_path:
        return "Local scenario pack editor / 本地团本公开字段编辑\nscenario_pack_path=not_selected"
    metadata = editable_scenario_pack_public_metadata(
        load_local_scenario_pack(Path(preset.local_scenario_pack_path)),
        scenario_pack_path=preset.local_scenario_pack_path,
        overrides={
            "scenario_title": preset.local_scenario_pack_title,
            "scenario_title_zh": preset.local_scenario_pack_title_zh,
            "location_label": preset.local_scenario_pack_location_label,
            "location_label_zh": preset.local_scenario_pack_location_label_zh,
            "premise_public": preset.local_scenario_pack_premise_public,
            "premise_public_zh": preset.local_scenario_pack_premise_public_zh,
            "npc_public_labels": preset.local_scenario_pack_npc_public_labels,
            "clue_public_labels": preset.local_scenario_pack_clue_public_labels,
            "player_archetype_hints": preset.investigator_profession_hints,
            "max_rounds_hint": preset.max_rounds,
            "public_safety_notes": preset.local_scenario_pack_public_safety_notes,
        },
    )
    return render_editable_scenario_pack_public_summary(metadata)


def _safe_hint_tuple(value: Any, *, players: int) -> tuple[str, ...]:
    values = list(value) if isinstance(value, list | tuple) else [value]
    hints = tuple(_safe_text(item) for item in values)
    hints = tuple(item for item in hints if item)
    if len(hints) < players:
        hints = (*hints, *(("custom / 自定义",) * (players - len(hints))))
    return hints[:players]


def _safe_text_tuple(value: Any) -> tuple[str, ...]:
    values = list(value) if isinstance(value, list | tuple) else [value]
    return tuple(item for item in (_safe_text(value) for value in values) if item)[:12]


def _safe_text(value: Any) -> str:
    text = str(value or "").strip().replace("\n", " ").replace("\r", " ")
    allowed = "".join(
        char for char in text if char.isalnum() or char in " _-/·，,()（）:"
    )
    if _contains_forbidden_marker(allowed):
        return ""
    return allowed[:96] or ""


def _safe_path_text(value: Any) -> str:
    text = str(value or "").strip().replace("\n", " ").replace("\r", " ")
    if _contains_forbidden_marker(text):
        return ""
    if text.casefold().startswith(("http://", "https://", "file://")):
        return ""
    return text[:260]


def _contains_forbidden_marker(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    return any(marker in text for marker in FORBIDDEN_PRESET_MARKERS)


def _path_mentions_production_db(path: Path) -> bool:
    return "data/coc_runner.db" in str(path).replace("\\", "/").casefold()


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    try:
        return int(float(text)) if text else 0
    except ValueError:
        return 0


def _bool(value: Any, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value).strip().casefold() == "true"
