from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


JsonObject = dict[str, Any]

MAX_SCENARIO_PACK_BYTES = 128 * 1024
MAX_TEXT_LENGTH = 600
MAX_ITEMS = 12

REQUIRED_SCENARIO_PACK_FIELDS = (
    "schema_version",
    "scenario_id",
    "title",
    "title_zh",
    "summary",
    "summary_zh",
    "tone_tags",
    "locations",
    "public_npcs",
    "clue_seeds",
    "opening_situation",
    "safety_notes",
    "public_safe",
    "dev_only",
    "not_authoritative",
)

FORBIDDEN_SCENARIO_PACK_MARKERS = (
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

REMOTE_URL_PATTERN = re.compile(r"https?://", re.IGNORECASE)
ABSOLUTE_PATH_PATTERN = re.compile(r"(^|[\s\"'])(([a-zA-Z]:\\)|(/[^/\s]+))")


@dataclass(frozen=True)
class EditableScenarioPackPublicMetadata:
    scenario_pack_path: str
    scenario_id: str
    scenario_title: str
    scenario_title_zh: str
    location_label: str
    location_label_zh: str
    premise_public: str
    premise_public_zh: str
    npc_public_labels: tuple[str, ...]
    clue_public_labels: tuple[str, ...]
    player_archetype_hints: tuple[str, ...]
    max_rounds_hint: int
    public_safety_notes: str
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def to_payload(self) -> JsonObject:
        payload = asdict(self)
        payload["npc_public_labels"] = list(self.npc_public_labels)
        payload["clue_public_labels"] = list(self.clue_public_labels)
        payload["player_archetype_hints"] = list(self.player_archetype_hints)
        return payload


def build_sample_local_scenario_pack() -> JsonObject:
    return {
        "schema_version": "ai-sandbox-local-scenario-pack-v1",
        "scenario_id": "fog-library-demo",
        "title": "Fog Library Demo",
        "title_zh": "雾中图书馆 Demo",
        "summary": "A public-safe original mystery around a missing library card.",
        "summary_zh": "围绕一张失踪借书卡展开的原创公开安全谜案。",
        "tone_tags": ["quiet dread", "archive mystery", "rainy night"],
        "locations": [
            {
                "location_id": "old-library",
                "name": "Old Library",
                "name_zh": "旧图书馆",
                "public_description": "A dim library with fog pressing at the windows.",
                "public_description_zh": "雾气贴着窗户的昏暗图书馆。",
                "public_safe": True,
            },
            {
                "location_id": "reading-room",
                "name": "Reading Room",
                "name_zh": "阅览室",
                "public_description": "A long table, damp coats, and a locked side door.",
                "public_description_zh": "长桌、湿外套，以及一扇上锁侧门。",
                "public_safe": True,
            },
            {
                "location_id": "archive-desk",
                "name": "Archive Desk",
                "name_zh": "档案台",
                "public_description": "Index drawers and a ledger with a torn page.",
                "public_description_zh": "索引抽屉和缺页登记簿。",
                "public_safe": True,
            },
        ],
        "public_npcs": [
            {
                "npc_id": "librarian",
                "display_name": "Mara Vale",
                "display_name_zh": "玛拉·维尔",
                "public_role": "librarian",
                "public_role_zh": "图书管理员",
                "public_description": "A careful librarian worried about the missing card.",
                "public_description_zh": "谨慎的图书管理员，担心失踪借书卡。",
                "public_safe": True,
                "not_secret_identity": True,
            },
            {
                "npc_id": "night-guard",
                "display_name": "Jon Bell",
                "display_name_zh": "乔恩·贝尔",
                "public_role": "night guard",
                "public_role_zh": "夜班保安",
                "public_description": "A tired guard who heard steps near the archive.",
                "public_description_zh": "疲惫的保安，听见档案区附近有脚步声。",
                "public_safe": True,
                "not_secret_identity": True,
            },
        ],
        "clue_seeds": [
            {
                "clue_id": "missing-card",
                "clue_label": "Missing library card",
                "clue_label_zh": "失踪借书卡",
                "public_hook": "The card was checked out after closing.",
                "public_hook_zh": "借书卡在闭馆后被刷走。",
                "related_location_id": "archive-desk",
                "related_npc_id": "librarian",
                "public_safe": True,
                "not_canonical_truth": True,
            },
            {
                "clue_id": "wet-footprint",
                "clue_label": "Wet footprint",
                "clue_label_zh": "潮湿脚印",
                "public_hook": "A wet print leads from the reading room.",
                "public_hook_zh": "潮湿脚印从阅览室延伸出去。",
                "related_location_id": "reading-room",
                "related_npc_id": "night-guard",
                "public_safe": True,
                "not_canonical_truth": True,
            },
            {
                "clue_id": "torn-index-slip",
                "clue_label": "Torn index slip",
                "clue_label_zh": "撕裂索引条",
                "public_hook": "The torn slip points to an unlisted shelf.",
                "public_hook_zh": "撕裂索引条指向一个未登记书架。",
                "related_location_id": "archive-desk",
                "related_npc_id": "librarian",
                "public_safe": True,
                "not_canonical_truth": True,
            },
        ],
        "opening_situation": (
            "The investigators arrive after closing as fog presses against the "
            "old library windows."
        ),
        "safety_notes": "Public-safe dev pack. No hidden solution or private notes.",
        "recommended_investigator_archetypes": ["journalist", "doctor", "detective"],
        "time_pressure": "the archive desk must be checked before midnight",
        "mystery_style": "library clue-chain investigation",
        "observer_pitch": "Watch investigators compare witness claims with library records.",
        "keeper_brief_public": "Keep clues public-safe and non-authoritative.",
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
    }


def validate_local_scenario_pack(payload: Mapping[str, Any]) -> str | None:
    if not isinstance(payload, Mapping):
        return "scenario_pack_must_be_object"
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    if len(encoded) > MAX_SCENARIO_PACK_BYTES:
        return "scenario_pack_too_large"
    for field in REQUIRED_SCENARIO_PACK_FIELDS:
        if field not in payload:
            return f"missing_required_field:{field}"
    if _contains_forbidden_marker(payload):
        return "forbidden_marker_in_scenario_pack"
    if _contains_remote_url(payload):
        return "remote_url_forbidden"
    if _contains_absolute_external_path(payload):
        return "absolute_external_file_reference_forbidden"
    if payload.get("public_safe") is not True:
        return "scenario_pack_must_be_public_safe"
    if payload.get("dev_only") is not True:
        return "scenario_pack_must_be_dev_only"
    if payload.get("not_authoritative") is not True:
        return "scenario_pack_must_be_not_authoritative"
    for section, required in (
        ("locations", ("location_id", "name", "name_zh", "public_safe")),
        ("public_npcs", ("npc_id", "display_name", "display_name_zh", "public_safe", "not_secret_identity")),
        ("clue_seeds", ("clue_id", "clue_label", "clue_label_zh", "public_safe", "not_canonical_truth")),
    ):
        rows = _list(payload.get(section))
        if not rows:
            return f"{section}_required"
        if len(rows) > MAX_ITEMS:
            return f"{section}_too_many_items"
        for row in rows:
            mapping = _mapping(row)
            for field in required:
                if field not in mapping:
                    return f"{section}_missing_required_field:{field}"
            if mapping.get("public_safe") is not True:
                return f"{section}_must_be_public_safe"
            if section == "public_npcs" and mapping.get("not_secret_identity") is not True:
                return "public_npcs_must_not_be_secret_identity"
            if section == "clue_seeds" and mapping.get("not_canonical_truth") is not True:
                return "clue_seeds_must_not_be_canonical_truth"
    if _has_overlong_string(payload):
        return "scenario_pack_string_too_long"
    return None


def load_local_scenario_pack(path: Path) -> JsonObject:
    if _path_mentions_production_db(path):
        raise ValueError("production_db_path_forbidden")
    try:
        if path.stat().st_size > MAX_SCENARIO_PACK_BYTES:
            raise ValueError("scenario_pack_too_large")
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_scenario_pack_json") from exc
    if not isinstance(payload, Mapping):
        raise ValueError("scenario_pack_must_be_object")
    invalid = validate_local_scenario_pack(payload)
    if invalid is not None:
        raise ValueError(invalid)
    return dict(payload)


def write_local_scenario_pack(payload: Mapping[str, Any], path: Path) -> None:
    invalid = validate_local_scenario_pack(payload)
    if invalid is not None:
        raise ValueError(invalid)
    if _path_mentions_production_db(path):
        raise ValueError("production_db_path_forbidden")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


def compact_scenario_pack_context(payload: Mapping[str, Any]) -> JsonObject:
    invalid = validate_local_scenario_pack(payload)
    if invalid is not None:
        raise ValueError(invalid)
    context = {
        "scenario_pack_id": _safe_text(payload.get("scenario_id")),
        "scenario_pack_title": _safe_text(payload.get("title")),
        "scenario_pack_title_zh": _safe_text(payload.get("title_zh")),
        "scenario_pack_summary": _safe_text(payload.get("summary")),
        "scenario_pack_summary_zh": _safe_text(payload.get("summary_zh")),
        "opening_situation": _safe_text(payload.get("opening_situation")),
        "tone_tags": [_safe_text(item) for item in _list(payload.get("tone_tags")) if _safe_text(item)],
        "locations": [
            {
                "location_id": _safe_text(row.get("location_id")),
                "name": _safe_text(row.get("name")),
                "name_zh": _safe_text(row.get("name_zh")),
                "public_description": _safe_text(row.get("public_description")),
                "public_description_zh": _safe_text(row.get("public_description_zh")),
            }
            for row in (_mapping(item) for item in _list(payload.get("locations"))[:5])
        ],
        "public_npcs": [
            {
                "npc_id": _safe_text(row.get("npc_id")),
                "display_name": _safe_text(row.get("display_name")),
                "display_name_zh": _safe_text(row.get("display_name_zh")),
                "public_role": _safe_text(row.get("public_role")),
                "public_role_zh": _safe_text(row.get("public_role_zh")),
            }
            for row in (_mapping(item) for item in _list(payload.get("public_npcs"))[:5])
        ],
        "clue_seeds": [
            {
                "clue_id": _safe_text(row.get("clue_id")),
                "clue_label": _safe_text(row.get("clue_label")),
                "clue_label_zh": _safe_text(row.get("clue_label_zh")),
                "public_hook": _safe_text(row.get("public_hook")),
                "public_hook_zh": _safe_text(row.get("public_hook_zh")),
                "related_location_id": _safe_text(row.get("related_location_id")),
                "related_npc_id": _safe_text(row.get("related_npc_id")),
            }
            for row in (_mapping(item) for item in _list(payload.get("clue_seeds"))[:6])
        ],
        "recommended_investigator_archetypes": [
            _safe_text(item)
            for item in _list(payload.get("recommended_investigator_archetypes"))
            if _safe_text(item)
        ][:4],
        "public_safe": True,
        "dev_only": True,
        "not_authoritative": True,
    }
    context["compact_prompt_context"] = render_compact_prompt_context(context)
    return context


def render_compact_prompt_context(context: Mapping[str, Any]) -> str:
    locations = ", ".join(
        _safe_text(_mapping(item).get("name_zh") or _mapping(item).get("name"))
        for item in _list(context.get("locations"))
    )
    npcs = ", ".join(
        _safe_text(_mapping(item).get("display_name_zh") or _mapping(item).get("display_name"))
        for item in _list(context.get("public_npcs"))
    )
    clues = ", ".join(
        _safe_text(_mapping(item).get("clue_label_zh") or _mapping(item).get("clue_label"))
        for item in _list(context.get("clue_seeds"))
    )
    return " | ".join(
        item
        for item in (
            f"title={_safe_text(context.get('scenario_pack_title'))}",
            f"summary={_safe_text(context.get('scenario_pack_summary'))}",
            f"opening={_safe_text(context.get('opening_situation'))}",
            f"locations={locations}",
            f"public_npcs={npcs}",
            f"clue_seeds={clues}",
        )
        if item and not item.endswith("=")
    )[:1600]


def scenario_pack_metadata(payload: Mapping[str, Any]) -> JsonObject:
    context = compact_scenario_pack_context(payload)
    location_labels = _join_labels(
        _safe_text(_mapping(item).get("name"))
        for item in _list(context.get("locations"))
    )
    location_labels_zh = _join_labels(
        _safe_text(_mapping(item).get("name_zh"))
        for item in _list(context.get("locations"))
    )
    npc_labels = _join_labels(
        _safe_text(_mapping(item).get("public_role") or _mapping(item).get("display_name"))
        for item in _list(context.get("public_npcs"))
    )
    npc_labels_zh = _join_labels(
        _safe_text(_mapping(item).get("public_role_zh") or _mapping(item).get("display_name_zh"))
        for item in _list(context.get("public_npcs"))
    )
    clue_seed_labels = _join_labels(
        _safe_text(_mapping(item).get("clue_label"))
        for item in _list(context.get("clue_seeds"))
    )
    clue_seed_labels_zh = _join_labels(
        _safe_text(_mapping(item).get("clue_label_zh"))
        for item in _list(context.get("clue_seeds"))
    )
    return {
        "local_scenario_pack_used": True,
        "scenario_pack_id": context["scenario_pack_id"],
        "scenario_pack_title": context["scenario_pack_title"],
        "scenario_pack_title_zh": context["scenario_pack_title_zh"],
        "scenario_pack_summary": context["scenario_pack_summary"],
        "scenario_pack_summary_zh": context["scenario_pack_summary_zh"],
        "scenario_pack_public_safe": True,
        "scenario_pack_not_authoritative": True,
        "scenario_pack_location_count": len(context["locations"]),
        "scenario_pack_npc_count": len(context["public_npcs"]),
        "scenario_pack_clue_seed_count": len(context["clue_seeds"]),
        "scenario_pack_location_labels": location_labels,
        "scenario_pack_location_labels_zh": location_labels_zh,
        "scenario_pack_npc_labels": npc_labels,
        "scenario_pack_npc_labels_zh": npc_labels_zh,
        "scenario_pack_clue_seed_labels": clue_seed_labels,
        "scenario_pack_clue_seed_labels_zh": clue_seed_labels_zh,
    }


def editable_scenario_pack_public_metadata(
    payload: Mapping[str, Any],
    *,
    scenario_pack_path: Path | str = "",
    overrides: Mapping[str, Any] | None = None,
) -> EditableScenarioPackPublicMetadata:
    invalid = validate_local_scenario_pack(payload)
    if invalid is not None:
        raise ValueError(invalid)
    override_payload = dict(overrides or {})
    if _contains_forbidden_marker(override_payload):
        raise ValueError("forbidden_marker_in_editable_metadata")

    location_label = _first_label(payload.get("locations"), "name")
    location_label_zh = _first_label(payload.get("locations"), "name_zh")
    npc_labels = _labels_from_rows(
        payload.get("public_npcs"),
        primary="public_role_zh",
        fallback="display_name_zh",
    )
    clue_labels = _labels_from_rows(
        payload.get("clue_seeds"),
        primary="clue_label_zh",
        fallback="clue_label",
    )
    archetypes = tuple(
        _safe_text(item)
        for item in _list(payload.get("recommended_investigator_archetypes"))
        if _safe_text(item)
    )[:4]

    metadata = EditableScenarioPackPublicMetadata(
        scenario_pack_path=_safe_path_text(scenario_pack_path),
        scenario_id=_safe_text(payload.get("scenario_id")),
        scenario_title=_safe_text(
            override_payload.get("scenario_title") or payload.get("title")
        ),
        scenario_title_zh=_safe_text(
            override_payload.get("scenario_title_zh") or payload.get("title_zh")
        ),
        location_label=_safe_text(
            override_payload.get("location_label") or location_label
        ),
        location_label_zh=_safe_text(
            override_payload.get("location_label_zh") or location_label_zh
        ),
        premise_public=_safe_text(
            override_payload.get("premise_public") or payload.get("summary")
        ),
        premise_public_zh=_safe_text(
            override_payload.get("premise_public_zh") or payload.get("summary_zh")
        ),
        npc_public_labels=_safe_label_tuple(
            override_payload.get("npc_public_labels") or npc_labels
        ),
        clue_public_labels=_safe_label_tuple(
            override_payload.get("clue_public_labels") or clue_labels
        ),
        player_archetype_hints=_safe_label_tuple(
            override_payload.get("player_archetype_hints") or archetypes
        ),
        max_rounds_hint=_safe_round_hint(
            override_payload.get("max_rounds_hint")
            or payload.get("max_rounds_hint")
            or 3
        ),
        public_safety_notes=_safe_text(
            override_payload.get("public_safety_notes") or payload.get("safety_notes")
        ),
    )
    if _contains_forbidden_marker(metadata.to_payload()):
        raise ValueError("forbidden_marker_in_editable_metadata")
    return metadata


def render_editable_scenario_pack_public_summary(
    metadata: EditableScenarioPackPublicMetadata,
) -> str:
    labels = metadata.to_payload()
    if _contains_forbidden_marker(labels):
        return ""
    npc_text = ", ".join(metadata.npc_public_labels) or "not_available"
    clue_text = ", ".join(metadata.clue_public_labels) or "not_available"
    archetype_text = ", ".join(metadata.player_archetype_hints) or "not_available"
    return "\n".join(
        (
            "Local scenario pack editor / 本地团本公开字段编辑",
            f"scenario_pack_path={metadata.scenario_pack_path or 'not_selected'}",
            f"scenario_id={metadata.scenario_id}",
            f"scenario_title={metadata.scenario_title}",
            f"scenario_title_zh={metadata.scenario_title_zh}",
            f"location_label={metadata.location_label}",
            f"location_label_zh={metadata.location_label_zh}",
            f"premise_public={metadata.premise_public}",
            f"premise_public_zh={metadata.premise_public_zh}",
            f"npc_public_labels={npc_text}",
            f"clue_public_labels={clue_text}",
            f"player_archetype_hints={archetype_text}",
            f"max_rounds_hint={metadata.max_rounds_hint}",
            f"public_safety_notes={metadata.public_safety_notes}",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )


def write_editable_scenario_pack_public_metadata(
    metadata: EditableScenarioPackPublicMetadata,
    path: Path,
) -> None:
    if _path_mentions_production_db(path):
        raise ValueError("production_db_path_forbidden")
    normalized = path.resolve()
    if "build-artifacts" not in normalized.parts:
        raise ValueError("editable_metadata_export_must_target_build_artifacts")
    payload = metadata.to_payload()
    if _contains_forbidden_marker(payload):
        raise ValueError("forbidden_marker_in_editable_metadata")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


def scenario_pack_context_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(
        compact_scenario_pack_context(payload),
        ensure_ascii=False,
        sort_keys=True,
    )


def scenario_pack_context_from_json(value: str | None) -> JsonObject:
    if not value:
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return dict(payload) if isinstance(payload, Mapping) else {}


def _contains_forbidden_marker(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()
    return any(marker in text for marker in FORBIDDEN_SCENARIO_PACK_MARKERS)


def _contains_remote_url(value: Any) -> bool:
    return bool(REMOTE_URL_PATTERN.search(json.dumps(value, ensure_ascii=False)))


def _contains_absolute_external_path(value: Any) -> bool:
    text = json.dumps(value, ensure_ascii=False)
    return bool(ABSOLUTE_PATH_PATTERN.search(text))


def _has_overlong_string(value: Any) -> bool:
    if isinstance(value, str):
        return len(value) > MAX_TEXT_LENGTH
    if isinstance(value, Mapping):
        return any(_has_overlong_string(item) for item in value.values())
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return any(_has_overlong_string(item) for item in value)
    return False


def _safe_text(value: Any) -> str:
    text = str(value or "").strip().replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if _contains_forbidden_marker(text) or REMOTE_URL_PATTERN.search(text):
        return ""
    return text[:MAX_TEXT_LENGTH]


def _safe_path_text(value: Any) -> str:
    text = str(value or "").strip().replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if _contains_forbidden_marker(text):
        return ""
    if REMOTE_URL_PATTERN.search(text):
        return ""
    return text[:MAX_TEXT_LENGTH]


def _safe_label_tuple(value: Any) -> tuple[str, ...]:
    values = list(value) if isinstance(value, list | tuple) else [value]
    return tuple(_safe_text(item) for item in values if _safe_text(item))[:MAX_ITEMS]


def _safe_round_hint(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 3
    return max(1, min(number, 5))


def _first_label(rows: Any, key: str) -> str:
    for row in (_mapping(item) for item in _list(rows)):
        label = _safe_text(row.get(key))
        if label:
            return label
    return ""


def _labels_from_rows(rows: Any, *, primary: str, fallback: str) -> tuple[str, ...]:
    labels = []
    for row in (_mapping(item) for item in _list(rows)):
        label = _safe_text(row.get(primary) or row.get(fallback))
        if label:
            labels.append(label)
    return tuple(labels[:MAX_ITEMS])


def _join_labels(values: Any) -> str:
    labels = [_safe_text(value) for value in values]
    return ", ".join(label for label in labels if label)[:MAX_TEXT_LENGTH]


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _path_mentions_production_db(path: Path) -> bool:
    return "data/coc_runner.db" in str(path).replace("\\", "/").casefold()
