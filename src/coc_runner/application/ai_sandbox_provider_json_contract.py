from __future__ import annotations

import ast
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


JsonObject = dict[str, Any]

SCENARIO_JSON_REQUIRED_FIELDS = (
    "scenario_id",
    "title",
    "premise",
    "keeper_brief",
    "public_hook",
    "locations",
    "npcs",
    "clues",
    "threat_or_pressure",
    "safety_boundary",
)

PARTY_JSON_REQUIRED_FIELDS = (
    "party_id",
    "keeper",
    "players",
)

PARTY_PLAYER_REQUIRED_FIELDS = (
    "actor_id",
    "display_name",
    "public_role",
    "investigation_style",
    "public_motivation",
)

PROVIDER_JSON_CONTRACT_FORBIDDEN_MARKERS = (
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
class AiSandboxProviderJsonContractDiagnostics:
    contract_stage: str
    contract_error_code: str
    missing_fields: tuple[str, ...] = ()
    wrong_type_fields: tuple[str, ...] = ()
    repair_attempted: bool = False
    repair_success: bool = False
    sanitized_output_shape: Mapping[str, Any] | None = None
    raw_provider_body_persisted: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "contract_stage": self.contract_stage,
            "contract_error_code": self.contract_error_code,
            "missing_fields": list(self.missing_fields),
            "wrong_type_fields": list(self.wrong_type_fields),
            "repair_attempted": self.repair_attempted,
            "repair_success": self.repair_success,
            "sanitized_output_shape": dict(self.sanitized_output_shape or {}),
            "raw_provider_body_persisted": False,
        }


@dataclass(frozen=True)
class AiSandboxProviderJsonContractResult:
    ok: bool
    payload: Mapping[str, Any] | None
    diagnostics: AiSandboxProviderJsonContractDiagnostics


def provider_json_contract_for_request(request_type: str) -> Mapping[str, Any]:
    if request_type == "scenario":
        return {
            "instruction": (
                "Return JSON only. No Markdown. No code fence. No explanation."
            ),
            "language": "zh-CN content, English keys.",
            "max_length_guidance": "Keep each string short and public-safe.",
            "fallback_guidance": (
                "If uncertain, fill safe short placeholder values rather than "
                "omitting required keys."
            ),
            "required_safe_payload_keys": list(SCENARIO_JSON_REQUIRED_FIELDS),
            "example": {
                "status": "ok",
                "safe_payload": {
                    "scenario_id": "scenario-smoke-001",
                    "title": "雨夜旅馆疑案",
                    "premise": "雾中的旅馆有一位客人失踪。",
                    "keeper_brief": "KP 使用慢热、封闭空间的调查节奏。",
                    "public_hook": "调查员抵达前台，发现登记簿被水浸湿。",
                    "locations": ["旅馆大厅", "服务楼梯", "屋顶水箱"],
                    "npcs": ["夜班柜员", "电梯工", "失踪客人"],
                    "clues": ["铜钥匙", "登记簿", "水痕"],
                    "threat_or_pressure": "SAN 压力和矛盾证词",
                    "safety_boundary": "artifact-only, not authoritative",
                },
            },
        }
    if request_type == "party":
        return {
            "instruction": (
                "Return JSON only. No Markdown. No code fence. No explanation."
            ),
            "language": "zh-CN content, English keys.",
            "max_length_guidance": "Keep each string short and public-safe.",
            "fallback_guidance": (
                "If uncertain, fill safe short placeholder values rather than "
                "omitting required keys."
            ),
            "required_safe_payload_keys": list(PARTY_JSON_REQUIRED_FIELDS),
            "required_player_keys": list(PARTY_PLAYER_REQUIRED_FIELDS),
            "example": {
                "status": "ok",
                "safe_payload": {
                    "party_id": "party-smoke-001",
                    "keeper": {
                        "actor_id": "keeper",
                        "display_name": "AI KP",
                        "keeper_style": "线索优先",
                    },
                    "players": [
                        {
                            "actor_id": "investigator-1",
                            "display_name": "AI PL 1",
                            "public_role": "记者",
                            "investigation_style": "证词与摄影",
                            "public_motivation": "找到失踪客人",
                        },
                        {
                            "actor_id": "investigator-2",
                            "display_name": "AI PL 2",
                            "public_role": "医生",
                            "investigation_style": "心理学与急救",
                            "public_motivation": "解释怪异症状",
                        },
                    ],
                },
            },
        }
    return {
        "status": "ok|provider_error|invalid_output|safety_stop",
        "safe_summary": "public safe summary string",
        "event_kind": "KP_NARRATION|PLAYER_INTENT",
        "metadata": "object",
    }


def extract_provider_json_contract(
    *,
    text: str,
    contract_stage: str,
) -> AiSandboxProviderJsonContractResult:
    stage = _normalize_stage(contract_stage)
    if stage not in {"scenario", "party"}:
        return _error(stage, "unsupported_contract_stage")
    if _contains_forbidden_marker(text):
        return _error(stage, "json_schema_unsafe_marker")

    extracted = _extract_first_json_object(_strip_markdown_fence(text))
    if not extracted:
        return _error(stage, "json_parse_failed")

    parsed, repair_attempted, repair_success = _parse_json_with_repair(extracted)
    if parsed is None:
        return _error(
            stage,
            "json_parse_failed",
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
    if not isinstance(parsed, Mapping):
        return _error(
            stage,
            "json_schema_wrong_type",
            wrong_type_fields=("root",),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(parsed),
        )
    if _contains_forbidden_marker(parsed):
        return _error(
            stage,
            "json_schema_unsafe_marker",
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(parsed),
        )

    status = str(parsed.get("status") or "ok").strip().casefold()
    safe_payload = parsed.get("safe_payload")
    if status != "ok":
        payload = {"status": status, "safe_payload": {}}
        return _ok(
            stage,
            payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(payload),
        )
    if isinstance(safe_payload, Mapping):
        contract_payload = dict(safe_payload)
        legacy_result = _legacy_adapter_payload_result(
            stage,
            contract_payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
        if legacy_result is not None:
            return legacy_result
    elif _looks_like_direct_contract(stage, parsed):
        contract_payload = dict(parsed)
    else:
        return _error(
            stage,
            "json_schema_missing_required_field",
            missing_fields=("safe_payload",),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(parsed),
        )

    if stage == "scenario":
        return _validate_scenario_contract(
            contract_payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
    return _validate_party_contract(
        contract_payload,
        repair_attempted=repair_attempted,
        repair_success=repair_success,
    )


def _validate_scenario_contract(
    payload: Mapping[str, Any],
    *,
    repair_attempted: bool,
    repair_success: bool,
) -> AiSandboxProviderJsonContractResult:
    missing = tuple(field for field in SCENARIO_JSON_REQUIRED_FIELDS if field not in payload)
    wrong = tuple(
        field
        for field in (
            "scenario_id",
            "title",
            "premise",
            "keeper_brief",
            "public_hook",
            "threat_or_pressure",
            "safety_boundary",
        )
        if field in payload and not _is_nonempty_text(payload[field])
    ) + tuple(
        field
        for field in ("locations", "npcs", "clues")
        if field in payload and not _is_public_list(payload[field])
    )
    if missing:
        return _error(
            "scenario",
            "json_schema_missing_required_field",
            missing_fields=missing,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(payload),
        )
    if wrong:
        return _error(
            "scenario",
            "json_schema_wrong_type",
            wrong_type_fields=wrong,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(payload),
        )
    normalized = {
        "scenario_id": _safe_text(payload["scenario_id"]),
        "title": _safe_text(payload["title"]),
        "premise": _safe_text(payload["premise"]),
        "public_premise": _safe_text(payload["premise"]),
        "keeper_brief": _safe_text(payload["keeper_brief"]),
        "public_hook": _safe_text(payload["public_hook"]),
        "opening_scene": _safe_text(payload["public_hook"]),
        "locations": _safe_labels(payload["locations"]),
        "npcs": _safe_labels(payload["npcs"]),
        "clues": _safe_labels(payload["clues"]),
        "location_name": _first_label(payload["locations"], "安全地点"),
        "npc_name": _first_label(payload["npcs"], "安全 NPC"),
        "public_clue": _first_label(payload["clues"], "安全线索"),
        "threat_or_pressure": _safe_text(payload["threat_or_pressure"]),
        "safety_boundary": _safe_text(payload["safety_boundary"]),
    }
    return _ok(
        "scenario",
        {"status": "ok", "safe_payload": normalized},
        repair_attempted=repair_attempted,
        repair_success=repair_success,
        shape=_sanitized_shape({"status": "ok", "safe_payload": normalized}),
    )


def _validate_party_contract(
    payload: Mapping[str, Any],
    *,
    repair_attempted: bool,
    repair_success: bool,
) -> AiSandboxProviderJsonContractResult:
    payload = _repair_party_aliases(payload)
    alias_repaired = payload is not None and bool(payload.get("_alias_repair_applied"))
    payload = {
        key: value
        for key, value in dict(payload).items()
        if key != "_alias_repair_applied"
    }
    repair_attempted = repair_attempted or alias_repaired
    repair_success = repair_success or alias_repaired
    missing = tuple(field for field in PARTY_JSON_REQUIRED_FIELDS if field not in payload)
    wrong: list[str] = []
    if "party_id" in payload and not _is_nonempty_text(payload["party_id"]):
        wrong.append("party_id")
    if "keeper" in payload and not isinstance(payload["keeper"], Mapping):
        wrong.append("keeper")
    players = payload.get("players")
    if "players" in payload and not _is_public_list(players):
        wrong.append("players")
    if not missing and isinstance(players, Sequence) and not isinstance(
        players,
        (str, bytes, bytearray),
    ):
        for index, player in enumerate(players):
            if not isinstance(player, Mapping):
                wrong.append(f"players[{index}]")
                continue
            for field in PARTY_PLAYER_REQUIRED_FIELDS:
                if field not in player:
                    missing += (f"players[{index}].{field}",)
                elif not _is_nonempty_text(player[field]):
                    wrong.append(f"players[{index}].{field}")
    if missing:
        return _error(
            "party",
            "json_schema_missing_required_field",
            missing_fields=missing,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(payload),
        )
    if wrong:
        return _error(
            "party",
            "json_schema_wrong_type",
            wrong_type_fields=tuple(wrong),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            shape=_sanitized_shape(payload),
        )
    player_rows = [dict(player) for player in players]  # type: ignore[arg-type]
    normalized = {
        "party_id": _safe_text(payload["party_id"]),
        "keeper": _sanitized_public_object(payload["keeper"]),
        "players": len(player_rows),
        "player_profiles": tuple(_sanitized_public_object(player) for player in player_rows),
        "roster_prefix": _roster_prefix(player_rows),
    }
    return _ok(
        "party",
        {"status": "ok", "safe_payload": normalized},
        repair_attempted=repair_attempted,
        repair_success=repair_success,
        shape=_sanitized_shape({"status": "ok", "safe_payload": normalized}),
    )


def _repair_party_aliases(payload: Mapping[str, Any]) -> JsonObject:
    repaired = dict(payload)
    if "keeper" not in repaired:
        keepers = repaired.get("keepers")
        if (
            isinstance(keepers, Sequence)
            and not isinstance(keepers, (str, bytes, bytearray))
            and keepers
            and isinstance(keepers[0], Mapping)
        ):
            repaired["keeper"] = dict(keepers[0])
            repaired["_alias_repair_applied"] = True
    return repaired


def _legacy_adapter_payload_result(
    stage: str,
    payload: Mapping[str, Any],
    *,
    repair_attempted: bool,
    repair_success: bool,
) -> AiSandboxProviderJsonContractResult | None:
    if stage == "scenario" and _is_nonempty_text(payload.get("public_premise")):
        normalized = {
            "scenario_id": _safe_text(payload.get("scenario_id") or "scenario-local-provider-smoke"),
            "title": _safe_text(payload.get("title") or "Local Provider Smoke Scenario"),
            "premise": _safe_text(payload["public_premise"]),
            "public_premise": _safe_text(payload["public_premise"]),
            "keeper_brief": "安全占位：旧 fake-server adapter 形状。",
            "public_hook": _safe_text(
                payload.get("opening_scene")
                or "调查员抵达后发现一个公开安全的线索钩子。"
            ),
            "opening_scene": _safe_text(
                payload.get("opening_scene")
                or "调查员抵达后发现一个公开安全的线索钩子。"
            ),
            "locations": (
                _safe_text(payload.get("location_name") or "安全地点"),
                "第二安全地点",
                "最终安全地点",
            ),
            "npcs": (
                _safe_text(payload.get("npc_name") or "安全 NPC"),
                "第二安全 NPC",
                "第三安全 NPC",
            ),
            "clues": (
                _safe_text(payload.get("public_clue") or "安全线索"),
                "第二安全线索",
                "第三安全线索",
            ),
            "location_name": _safe_text(payload.get("location_name") or "安全地点"),
            "npc_name": _safe_text(payload.get("npc_name") or "安全 NPC"),
            "public_clue": _safe_text(payload.get("public_clue") or "安全线索"),
            "threat_or_pressure": "安全占位压力",
            "safety_boundary": "artifact-only, not authoritative",
        }
        return _ok(
            "scenario",
            {"status": "ok", "safe_payload": normalized},
            repair_attempted=True,
            repair_success=True,
            shape=_sanitized_shape({"status": "ok", "safe_payload": normalized}),
        )
    if stage == "party" and isinstance(payload.get("players"), int):
        player_count = int(payload.get("players") or 2)
        if player_count < 2 or player_count > 4:
            return None
        prefix = _safe_text(payload.get("roster_prefix") or "Local Provider AI PL")
        normalized = {
            "party_id": _safe_text(payload.get("party_id") or "party-local-provider-smoke"),
            "keeper": {
                "actor_id": "keeper",
                "display_name": "AI KP",
                "keeper_style": "contract smoke",
            },
            "players": player_count,
            "player_profiles": tuple(
                {
                    "actor_id": f"investigator-{index}",
                    "display_name": f"{prefix} {index}",
                    "public_role": "safe placeholder investigator",
                    "investigation_style": "public-safe contract smoke",
                    "public_motivation": "confirm adapter compatibility",
                }
                for index in range(1, player_count + 1)
            ),
            "roster_prefix": prefix,
        }
        return _ok(
            "party",
            {"status": "ok", "safe_payload": normalized},
            repair_attempted=True,
            repair_success=True,
            shape=_sanitized_shape({"status": "ok", "safe_payload": normalized}),
        )
    return None


def _parse_json_with_repair(text: str) -> tuple[Any | None, bool, bool]:
    try:
        return json.loads(text), False, False
    except json.JSONDecodeError:
        pass
    repaired = _strip_trailing_commas(text)
    if repaired != text:
        try:
            return json.loads(repaired), True, True
        except json.JSONDecodeError:
            pass
    try:
        value = ast.literal_eval(repaired)
    except (SyntaxError, ValueError):
        return None, True, False
    if isinstance(value, Mapping | list | tuple | str | int | float | bool) or value is None:
        return _json_safe(value), True, True
    return None, True, False


def _strip_markdown_fence(text: str) -> str:
    match = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


def _extract_first_json_object(text: str) -> str:
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    in_string = False
    escape = False
    for index, char in enumerate(text[start:], start=start):
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return text[start:]


def _strip_trailing_commas(text: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", text)


def _looks_like_direct_contract(stage: str, payload: Mapping[str, Any]) -> bool:
    required = SCENARIO_JSON_REQUIRED_FIELDS if stage == "scenario" else PARTY_JSON_REQUIRED_FIELDS
    return any(field in payload for field in required)


def _is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_public_list(value: Any) -> bool:
    return (
        isinstance(value, Sequence)
        and not isinstance(value, (str, bytes, bytearray))
        and len(value) > 0
    )


def _safe_labels(value: Any) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return ()
    return tuple(_safe_label(item) for item in value if _safe_label(item))


def _first_label(value: Any, fallback: str) -> str:
    labels = _safe_labels(value)
    return labels[0] if labels else fallback


def _safe_label(value: Any) -> str:
    if isinstance(value, Mapping):
        for key in ("display_name", "name", "title", "label", "id", "summary"):
            if _is_nonempty_text(value.get(key)):
                return _safe_text(value[key])
        return "安全条目"
    return _safe_text(value)


def _safe_text(value: Any) -> str:
    return str(value or "").strip()[:240]


def _roster_prefix(players: Sequence[Mapping[str, Any]]) -> str:
    first_name = _safe_text(players[0].get("display_name")) if players else ""
    if first_name:
        return re.sub(r"\s+\d+$", "", first_name).strip() or first_name
    return "Real Provider AI PL"


def _sanitized_public_object(payload: Mapping[str, Any]) -> JsonObject:
    safe: JsonObject = {}
    for key, value in payload.items():
        if isinstance(value, Mapping):
            safe[str(key)] = _sanitized_public_object(value)
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            safe[str(key)] = [_safe_text(item) for item in value[:8]]
        else:
            safe[str(key)] = _safe_text(value)
    return safe


def _sanitized_shape(value: Any) -> JsonObject:
    if isinstance(value, Mapping):
        return {
            str(key): _sanitized_shape(item) if isinstance(item, Mapping) else _shape_name(item)
            for key, item in list(value.items())[:16]
        }
    return {"root": _shape_name(value)}


def _shape_name(value: Any) -> str:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return f"list[{len(value)}]"
    if value is None:
        return "null"
    return type(value).__name__


def _json_safe(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _contains_forbidden_marker(value: Any) -> bool:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    lowered = _strip_allowed_boundary_text(text).casefold()
    return any(
        marker.casefold() in lowered for marker in PROVIDER_JSON_CONTRACT_FORBIDDEN_MARKERS
    )


def _strip_allowed_boundary_text(text: str) -> str:
    replacements = {
        "raw_provider_body_persisted": "provider-body-persisted-boundary",
        "not_authoritative": "not-authoritative-boundary",
        "table_loop_used": "table-loop-boundary",
        "review_enqueued": "review-enqueued-boundary",
        "canonical_state_mutated": "canonical-state-boundary",
    }
    sanitized = text
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized


def _ok(
    stage: str,
    payload: Mapping[str, Any],
    *,
    repair_attempted: bool,
    repair_success: bool,
    shape: Mapping[str, Any],
) -> AiSandboxProviderJsonContractResult:
    return AiSandboxProviderJsonContractResult(
        ok=True,
        payload=dict(payload),
        diagnostics=AiSandboxProviderJsonContractDiagnostics(
            contract_stage=stage,
            contract_error_code="ok",
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            sanitized_output_shape=dict(shape),
        ),
    )


def _error(
    stage: str,
    code: str,
    *,
    missing_fields: tuple[str, ...] = (),
    wrong_type_fields: tuple[str, ...] = (),
    repair_attempted: bool = False,
    repair_success: bool = False,
    shape: Mapping[str, Any] | None = None,
) -> AiSandboxProviderJsonContractResult:
    return AiSandboxProviderJsonContractResult(
        ok=False,
        payload=None,
        diagnostics=AiSandboxProviderJsonContractDiagnostics(
            contract_stage=stage,
            contract_error_code=code,
            missing_fields=missing_fields,
            wrong_type_fields=wrong_type_fields,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            sanitized_output_shape=dict(shape or {}),
        ),
    )


def _normalize_stage(value: str) -> str:
    return str(value or "").strip().casefold()
