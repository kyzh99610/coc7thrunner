from __future__ import annotations

import ast
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coc_runner.application.ai_sandbox_turn_action_semantics import (
    KEEPER_RESPONSE_TYPES,
    KEEPER_RESPONSE_TYPE_ZH,
    PLAYER_ACTION_INTENTS,
    PLAYER_ACTION_INTENT_ZH,
    SCENE_PROGRESSION_TAGS,
    SCENE_PROGRESSION_TAG_ZH,
    validate_action_intent,
    validate_keeper_response_type,
    validate_scene_progression_tag,
)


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

PLAYER_TURN_JSON_REQUIRED_FIELDS = (
    "actor_id",
    "actor_role",
    "turn_kind",
    "public_turn_summary",
    "action_intent",
    "action_intent_zh",
    "action_choice_reason",
    "action_choice_reason_zh",
    "scene_progression_tag",
    "scene_progression_tag_zh",
    "player_visible_text",
    "not_authoritative",
)

KEEPER_TURN_JSON_REQUIRED_FIELDS = (
    "actor_id",
    "actor_role",
    "turn_kind",
    "public_turn_summary",
    "keeper_response_type",
    "keeper_response_type_zh",
    "keeper_response_reason",
    "keeper_response_reason_zh",
    "scene_progression_tag",
    "scene_progression_tag_zh",
    "keeper_visible_text",
    "not_authoritative",
)

KEEPER_TURN_PROMPT_RESPONSE_TYPES = (
    "frame_scene",
    "answer_question",
    "reveal_clue",
    "raise_pressure",
    "close_round",
)

SCENE_PROGRESSION_PROMPT_TAGS = (
    "clue_progressed",
    "round_stabilized",
    "object_examined",
    "testimony_collected",
    "danger_escalated",
    "location_changed",
)

PLAYER_TURN_PROMPT_INTENTS_BY_VARIANT = {
    "locked-museum": (
        "inspect_object",
        "research_archive",
        "cross_check_clue",
        "test_hypothesis",
    ),
    "fog-hotel": (
        "ask_npc",
        "inspect_scene",
        "press_for_truth",
        "cross_check_clue",
    ),
    "midnight-train": (
        "move_to_location",
        "ask_npc",
        "avoid_danger",
        "press_for_truth",
    ),
}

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
    invalid_enum_fields: tuple[str, ...] = ()
    repair_actions: tuple[str, ...] = ()
    repair_attempted: bool = False
    repair_success: bool = False
    actor_id: str = ""
    actor_role: str = ""
    sanitized_output_shape: Mapping[str, Any] | None = None
    raw_provider_body_persisted: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "contract_stage": self.contract_stage,
            "contract_error_code": self.contract_error_code,
            "missing_fields": list(self.missing_fields),
            "wrong_type_fields": list(self.wrong_type_fields),
            "invalid_enum_fields": list(self.invalid_enum_fields),
            "repair_actions": list(self.repair_actions),
            "repair_attempted": self.repair_attempted,
            "repair_success": self.repair_success,
            "actor_id": self.actor_id,
            "actor_role": self.actor_role,
            "sanitized_output_shape": dict(self.sanitized_output_shape or {}),
            "raw_provider_body_persisted": False,
        }


@dataclass(frozen=True)
class AiSandboxProviderJsonContractResult:
    ok: bool
    payload: Mapping[str, Any] | None
    diagnostics: AiSandboxProviderJsonContractDiagnostics


def provider_json_contract_for_request(
    request_type: str,
    request_payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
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
    if request_type == "loop_turn":
        role = _expected_actor_role(request_payload)
        actor_id = _expected_actor_id(request_payload)
        variant = _expected_variant(request_payload)
        common = {
            "instruction": (
                "Return JSON only. No Markdown. No code fence. No explanation. "
                "Use exactly this object shape. Use exactly these keys. Do not include comments. "
                "Do not translate JSON keys. Only values may be Chinese. "
                "Boolean must be true, not 'true'."
            ),
            "language": "zh-CN visible text, English keys.",
            "max_length_guidance": "Keep strings short. Visible text is 1-2 short sentences.",
            "fallback_guidance": (
                "If uncertain, fill safe short placeholder values rather than "
                "omitting required keys. Choose one of these exact enum strings."
            ),
            "allowed_scene_progression_tag": list(SCENE_PROGRESSION_PROMPT_TAGS),
            "required_boundary": {
                "not_authoritative": True,
                "raw_provider_body_persisted": False,
            },
        }
        if role == "keeper":
            keeper_responses = _phase_aware_keeper_responses(request_payload)
            keeper_response = keeper_responses[0]
            return {
                **common,
                "minimal_mode": True,
                "actor_role": "keeper",
                "turn_kind": "keeper_response",
                "required_safe_payload_keys": list(KEEPER_TURN_JSON_REQUIRED_FIELDS),
                "allowed_keeper_response_type": list(keeper_responses),
                "example": {
                    "actor_id": actor_id or "keeper",
                    "actor_role": "keeper",
                    "turn_kind": "keeper_response",
                    "public_turn_summary": "short public summary",
                    "keeper_response_type": keeper_response,
                    "keeper_response_type_zh": KEEPER_RESPONSE_TYPE_ZH[keeper_response],
                    "keeper_response_reason": "short public reason",
                    "keeper_response_reason_zh": "简短公开原因",
                    "scene_progression_tag": "round_stabilized",
                    "scene_progression_tag_zh": SCENE_PROGRESSION_TAG_ZH["round_stabilized"],
                    "keeper_visible_text": "1-2 short sentences visible to players",
                    "not_authoritative": True,
                },
            }
        player_intents = _phase_aware_player_intents(
            request_payload,
            fallback=_player_prompt_intents(variant),
        )
        return {
            **common,
            "minimal_mode": True,
            "actor_role": "player",
            "turn_kind": "player_action",
            "required_safe_payload_keys": list(PLAYER_TURN_JSON_REQUIRED_FIELDS),
            "allowed_action_intent": list(player_intents),
            "variant_prompt_profile": variant,
            "example": {
                "actor_id": actor_id or "investigator-1",
                "actor_role": "player",
                "turn_kind": "player_action",
                "public_turn_summary": "short public summary",
                "action_intent": player_intents[0],
                "action_intent_zh": PLAYER_ACTION_INTENT_ZH[player_intents[0]],
                "action_choice_reason": "short public reason",
                "action_choice_reason_zh": "简短公开原因",
                "scene_progression_tag": "clue_progressed",
                "scene_progression_tag_zh": SCENE_PROGRESSION_TAG_ZH["clue_progressed"],
                "player_visible_text": "1-2 short sentences visible to Keeper and table",
                "not_authoritative": True,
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
    actor_id: str | None = None,
    actor_role: str | None = None,
) -> AiSandboxProviderJsonContractResult:
    stage = _normalize_stage(contract_stage)
    if stage not in {"scenario", "party", "loop_turn"}:
        return _error(stage, "unsupported_contract_stage")
    if _contains_forbidden_marker(text):
        return _error(stage, _unsafe_error_code(stage), actor_id=actor_id, actor_role=actor_role)

    extracted = _extract_first_json_object(_strip_markdown_fence(text))
    if not extracted:
        return _error(stage, _empty_or_parse_error_code(stage, empty=True), actor_id=actor_id, actor_role=actor_role)

    parsed, repair_attempted, repair_success = _parse_json_with_repair(extracted)
    if parsed is None:
        return _error(
            stage,
            _repair_or_parse_error_code(stage, repair_attempted),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=actor_id,
            actor_role=actor_role,
        )
    if not isinstance(parsed, Mapping):
        return _error(
            stage,
            _wrong_type_error_code(stage),
            wrong_type_fields=("root",),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=actor_id,
            actor_role=actor_role,
            shape=_sanitized_shape(parsed),
        )
    if _contains_forbidden_marker(parsed):
        return _error(
            stage,
            _unsafe_error_code(stage),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=actor_id,
            actor_role=actor_role,
            shape=_sanitized_shape(parsed),
        )
    if stage == "loop_turn":
        return _validate_loop_turn_contract(
            parsed,
            expected_actor_id=_safe_text(actor_id),
            expected_actor_role=_normalize_actor_role(actor_role),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )

    parsed, shape_repair_actions = _repair_generation_safe_payload_wrapper(stage, parsed)
    repair_attempted = repair_attempted or bool(shape_repair_actions)
    repair_success = repair_success or bool(shape_repair_actions)
    status = str(parsed.get("status") or "ok").strip().casefold()
    safe_payload = parsed.get("safe_payload")
    if status != "ok":
        payload = {"status": status, "safe_payload": {}}
        return _ok(
            stage,
            payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            repair_actions=shape_repair_actions,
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
        result = _validate_scenario_contract(
            contract_payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
    else:
        result = _validate_party_contract(
            contract_payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
    if result.ok and result.payload is not None and shape_repair_actions:
        return _ok(
            stage,
            result.payload,
            repair_attempted=True,
            repair_success=True,
            repair_actions=shape_repair_actions,
            shape=result.diagnostics.sanitized_output_shape,
        )
    return result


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


def _validate_loop_turn_contract(
    payload: Mapping[str, Any],
    *,
    expected_actor_id: str,
    expected_actor_role: str,
    repair_attempted: bool,
    repair_success: bool,
) -> AiSandboxProviderJsonContractResult:
    legacy_result = _legacy_turn_adapter_payload_result(
        payload,
        expected_actor_id=expected_actor_id,
        expected_actor_role=expected_actor_role,
        repair_attempted=repair_attempted,
        repair_success=repair_success,
    )
    if legacy_result is not None:
        return legacy_result

    expected_role = expected_actor_role or _normalize_actor_role(payload.get("actor_role"))
    payload, repair_actions = _repair_turn_safe_fields(
        payload,
        expected_actor_id=expected_actor_id,
        expected_role=expected_role,
    )
    repair_attempted = repair_attempted or bool(repair_actions)
    repair_success = repair_success or bool(repair_actions)
    role = _safe_text(payload.get("actor_role")).casefold()
    required = (
        KEEPER_TURN_JSON_REQUIRED_FIELDS
        if expected_role == "keeper"
        else PLAYER_TURN_JSON_REQUIRED_FIELDS
    )
    missing = tuple(field for field in required if field not in payload)
    wrong: list[str] = []
    for field in required:
        if field not in payload:
            continue
        if field == "not_authoritative":
            if payload[field] is not True:
                wrong.append(field)
            continue
        if not _is_nonempty_text(payload[field]):
            wrong.append(field)
    if expected_actor_id and _safe_text(payload.get("actor_id")) != expected_actor_id:
        wrong.append("actor_id")
    if role != expected_role:
        wrong.append("actor_role")
    if expected_role == "keeper":
        if _safe_text(payload.get("turn_kind")) != "keeper_response":
            wrong.append("turn_kind")
    elif _safe_text(payload.get("turn_kind")) != "player_action":
        wrong.append("turn_kind")

    invalid_enum = _turn_invalid_enum_fields(payload, expected_role)
    if missing:
        return _error(
            "loop_turn",
            "turn_json_missing_required_field",
            missing_fields=missing,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            repair_actions=repair_actions,
            actor_id=expected_actor_id,
            actor_role=expected_role,
            shape=_sanitized_shape(payload),
        )
    if wrong:
        return _error(
            "loop_turn",
            "turn_json_wrong_type",
            wrong_type_fields=tuple(dict.fromkeys(wrong)),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            repair_actions=repair_actions,
            actor_id=expected_actor_id,
            actor_role=expected_role,
            shape=_sanitized_shape(payload),
        )
    if invalid_enum:
        return _error(
            "loop_turn",
            "turn_json_invalid_enum",
            invalid_enum_fields=invalid_enum,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            repair_actions=repair_actions,
            actor_id=expected_actor_id,
            actor_role=expected_role,
            shape=_sanitized_shape(payload),
        )

    normalized = _normalized_turn_payload(
        payload,
        expected_role,
        repair_actions=repair_actions,
    )
    return _ok(
        "loop_turn",
        normalized,
        repair_attempted=repair_attempted,
        repair_success=repair_success,
        repair_actions=repair_actions,
        actor_id=expected_actor_id,
        actor_role=expected_role,
        shape=_sanitized_shape(normalized),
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


def _legacy_turn_adapter_payload_result(
    payload: Mapping[str, Any],
    *,
    expected_actor_id: str,
    expected_actor_role: str,
    repair_attempted: bool,
    repair_success: bool,
) -> AiSandboxProviderJsonContractResult | None:
    status = _safe_text(payload.get("status")).casefold()
    if status and status != "ok":
        return _ok(
            "loop_turn",
            {
                "status": status,
                "safe_summary": _safe_text(payload.get("safe_summary") or status),
                "event_kind": _safe_text(payload.get("event_kind") or ""),
                "metadata": _sanitized_metadata(payload.get("metadata")),
            },
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=expected_actor_id,
            actor_role=expected_actor_role,
            shape=_sanitized_shape(payload),
        )
    if not _is_nonempty_text(payload.get("safe_summary")):
        return None
    role = expected_actor_role or "player"
    if role == "keeper":
        base: JsonObject = {
            "actor_id": expected_actor_id or _safe_text(payload.get("actor_id") or "keeper"),
            "actor_role": "keeper",
            "turn_kind": "keeper_response",
            "public_turn_summary": _safe_text(payload["safe_summary"]),
            "keeper_response_type": "frame_scene",
            "keeper_response_type_zh": KEEPER_RESPONSE_TYPE_ZH["frame_scene"],
            "keeper_response_reason": "Legacy safe turn shape normalized to keeper response.",
            "keeper_response_reason_zh": "旧 fake-server 回合形状被安全规范化为 KP 回应。",
            "scene_progression_tag": "opening_hook",
            "scene_progression_tag_zh": SCENE_PROGRESSION_TAG_ZH["opening_hook"],
            "keeper_visible_text": _safe_text(payload["safe_summary"]),
            "not_authoritative": True,
        }
    else:
        base = {
            "actor_id": expected_actor_id or _safe_text(payload.get("actor_id") or "investigator-1"),
            "actor_role": "player",
            "turn_kind": "player_action",
            "public_turn_summary": _safe_text(payload["safe_summary"]),
            "action_intent": "inspect_scene",
            "action_intent_zh": PLAYER_ACTION_INTENT_ZH["inspect_scene"],
            "action_choice_reason": "Legacy safe turn shape normalized to player action.",
            "action_choice_reason_zh": "旧 fake-server 回合形状被安全规范化为 PL 行动。",
            "scene_progression_tag": "object_examined",
            "scene_progression_tag_zh": SCENE_PROGRESSION_TAG_ZH["object_examined"],
            "player_visible_text": _safe_text(payload["safe_summary"]),
            "not_authoritative": True,
        }
    normalized = _normalized_turn_payload(
        {
            **base,
            "legacy_metadata": _sanitized_metadata(payload.get("metadata")),
            "event_kind": _safe_text(payload.get("event_kind") or ""),
        },
        role,
    )
    metadata = dict(normalized.get("metadata") or {})
    metadata.update(_sanitized_metadata(payload.get("metadata")))
    metadata["turn_contract_legacy_shape_repaired"] = "true"
    normalized["metadata"] = metadata
    return _ok(
        "loop_turn",
        normalized,
        repair_attempted=True,
        repair_success=True,
        actor_id=str(base["actor_id"]),
        actor_role=role,
        shape=_sanitized_shape(normalized),
    )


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


def _repair_turn_safe_fields(
    payload: Mapping[str, Any],
    *,
    expected_actor_id: str,
    expected_role: str,
) -> tuple[JsonObject, tuple[str, ...]]:
    repaired = dict(payload)
    actions: list[str] = []
    if expected_actor_id and not _is_nonempty_text(repaired.get("actor_id")):
        repaired["actor_id"] = expected_actor_id
        actions.append("filled_actor_id_from_request")
    if repaired.get("not_authoritative") == "true":
        repaired["not_authoritative"] = True
        actions.append("coerced_not_authoritative_boolean")
    if "not_authoritative" not in repaired:
        repaired["not_authoritative"] = True
        actions.append("filled_not_authoritative_boundary")
    visible_field = "keeper_visible_text" if expected_role == "keeper" else "player_visible_text"
    if not _is_nonempty_text(repaired.get("public_turn_summary")) and _is_nonempty_text(
        repaired.get(visible_field)
    ):
        repaired["public_turn_summary"] = _safe_text(repaired[visible_field])
        actions.append("filled_summary_from_visible_text")
    if not _is_nonempty_text(repaired.get("scene_progression_tag")):
        repaired["scene_progression_tag"] = "round_stabilized"
        actions.append("filled_scene_progression_tag_default")
    scene = _safe_text(repaired.get("scene_progression_tag"))
    if scene in SCENE_PROGRESSION_TAG_ZH and not _is_nonempty_text(
        repaired.get("scene_progression_tag_zh")
    ):
        repaired["scene_progression_tag_zh"] = SCENE_PROGRESSION_TAG_ZH[scene]
        actions.append("filled_zh_label_from_enum")
    if expected_role == "keeper":
        response = _safe_text(repaired.get("keeper_response_type"))
        if response in KEEPER_RESPONSE_TYPE_ZH and not _is_nonempty_text(
            repaired.get("keeper_response_type_zh")
        ):
            repaired["keeper_response_type_zh"] = KEEPER_RESPONSE_TYPE_ZH[response]
            actions.append("filled_zh_label_from_enum")
    else:
        intent = _safe_text(repaired.get("action_intent"))
        if intent in PLAYER_ACTION_INTENT_ZH and not _is_nonempty_text(
            repaired.get("action_intent_zh")
        ):
            repaired["action_intent_zh"] = PLAYER_ACTION_INTENT_ZH[intent]
            actions.append("filled_zh_label_from_enum")
    return repaired, tuple(dict.fromkeys(actions))


def _turn_invalid_enum_fields(
    payload: Mapping[str, Any],
    expected_role: str,
) -> tuple[str, ...]:
    invalid: list[str] = []
    try:
        validate_scene_progression_tag(_safe_text(payload.get("scene_progression_tag")))
    except ValueError:
        invalid.append("scene_progression_tag")
    if expected_role == "keeper":
        try:
            validate_keeper_response_type(_safe_text(payload.get("keeper_response_type")))
        except ValueError:
            invalid.append("keeper_response_type")
        return tuple(invalid)
    try:
        validate_action_intent(_safe_text(payload.get("action_intent")))
    except ValueError:
        invalid.append("action_intent")
    return tuple(invalid)


def _normalized_turn_payload(
    payload: Mapping[str, Any],
    expected_role: str,
    *,
    repair_actions: Sequence[str] = (),
) -> JsonObject:
    scene = validate_scene_progression_tag(_safe_text(payload.get("scene_progression_tag")))
    metadata: JsonObject = {
        "turn_contract_stage": "loop_turn",
        "turn_contract_error_code": "ok",
        "turn_contract_actor_id": _safe_text(payload.get("actor_id")),
        "turn_contract_actor_role": expected_role,
        "turn_contract_repair_attempted": "false",
        "turn_contract_repair_success": "false",
        "turn_contract_repair_actions": ",".join(repair_actions),
        "raw_provider_body_persisted": "false",
        "actor_role": expected_role,
        "scene_progression_tag": scene,
        "scene_progression_tag_zh": _safe_text(
            payload.get("scene_progression_tag_zh")
            or SCENE_PROGRESSION_TAG_ZH[scene]
        ),
        "public_turn_summary": _safe_text(payload.get("public_turn_summary")),
    }
    if expected_role == "keeper":
        response = validate_keeper_response_type(_safe_text(payload.get("keeper_response_type")))
        metadata.update(
            {
                "keeper_response_type": response,
                "keeper_response_type_zh": _safe_text(
                    payload.get("keeper_response_type_zh")
                    or KEEPER_RESPONSE_TYPE_ZH[response]
                ),
                "keeper_response_reason": _safe_text(payload.get("keeper_response_reason")),
                "keeper_response_reason_zh": _safe_text(
                    payload.get("keeper_response_reason_zh")
                ),
                "public_response_summary": _safe_text(payload.get("public_turn_summary")),
            }
        )
        return {
            "status": "ok",
            "safe_summary": _turn_safe_summary(
                payload,
                expected_role=expected_role,
                semantic_tag=response,
                scene_tag=scene,
            ),
            "event_kind": _safe_text(payload.get("event_kind") or "KP_NARRATION"),
            "metadata": metadata,
        }
    intent = validate_action_intent(_safe_text(payload.get("action_intent")))
    metadata.update(
        {
            "action_intent": intent,
            "action_intent_zh": _safe_text(
                payload.get("action_intent_zh") or PLAYER_ACTION_INTENT_ZH[intent]
            ),
            "action_choice_reason": _safe_text(payload.get("action_choice_reason")),
            "action_choice_reason_zh": _safe_text(
                payload.get("action_choice_reason_zh")
            ),
            "public_action_summary": _safe_text(payload.get("public_turn_summary")),
        }
    )
    return {
        "status": "ok",
        "safe_summary": _turn_safe_summary(
            payload,
            expected_role=expected_role,
            semantic_tag=intent,
            scene_tag=scene,
        ),
        "event_kind": _safe_text(payload.get("event_kind") or "PLAYER_INTENT"),
        "metadata": metadata,
    }


def _turn_safe_summary(
    payload: Mapping[str, Any],
    *,
    expected_role: str,
    semantic_tag: str,
    scene_tag: str,
) -> str:
    visible_field = "keeper_visible_text" if expected_role == "keeper" else "player_visible_text"
    visible = _safe_text(payload.get(visible_field) or payload.get("public_turn_summary"))
    return _safe_text(
        f"{expected_role}:{semantic_tag}:{scene_tag}:{visible or 'safe public turn'}"
    )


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
    if stage == "scenario":
        required = SCENARIO_JSON_REQUIRED_FIELDS
    elif stage == "party":
        required = PARTY_JSON_REQUIRED_FIELDS
    else:
        required = PLAYER_TURN_JSON_REQUIRED_FIELDS + KEEPER_TURN_JSON_REQUIRED_FIELDS
    return any(field in payload for field in required)


def _repair_generation_safe_payload_wrapper(
    stage: str,
    payload: Mapping[str, Any],
) -> tuple[Mapping[str, Any], tuple[str, ...]]:
    if stage not in {"scenario", "party"} or isinstance(payload.get("safe_payload"), Mapping):
        return payload, ()
    if _looks_like_direct_contract(stage, payload):
        return {"status": payload.get("status") or "ok", "safe_payload": dict(payload)}, (
            "wrapped_direct_generation_payload",
        )
    response_contract = payload.get("response_contract")
    if isinstance(response_contract, Mapping):
        example = response_contract.get("example")
        if isinstance(example, Mapping):
            safe_payload = example.get("safe_payload")
            if isinstance(safe_payload, Mapping) and _looks_like_direct_contract(
                stage,
                safe_payload,
            ):
                return {
                    "status": payload.get("status") or example.get("status") or "ok",
                    "safe_payload": dict(safe_payload),
                }, ("wrapped_response_contract_example_safe_payload",)
    return payload, ()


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


def _sanitized_metadata(value: Any) -> JsonObject:
    if not isinstance(value, Mapping):
        return {}
    safe: JsonObject = {}
    for key, item in list(value.items())[:8]:
        if isinstance(item, (str, int, float, bool)) or item is None:
            safe[str(key)] = _safe_text(item)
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
    repair_actions: Sequence[str] = (),
    actor_id: str | None = None,
    actor_role: str | None = None,
    shape: Mapping[str, Any],
) -> AiSandboxProviderJsonContractResult:
    if stage == "loop_turn":
        payload = _payload_with_turn_repair_metadata(
            payload,
            repair_attempted=repair_attempted,
            repair_success=repair_success,
        )
    return AiSandboxProviderJsonContractResult(
        ok=True,
        payload=dict(payload),
        diagnostics=AiSandboxProviderJsonContractDiagnostics(
            contract_stage=stage,
            contract_error_code="ok",
            repair_actions=tuple(repair_actions),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=_safe_text(actor_id),
            actor_role=_normalize_actor_role(actor_role),
            sanitized_output_shape=dict(shape),
        ),
    )


def _error(
    stage: str,
    code: str,
    *,
    missing_fields: tuple[str, ...] = (),
    wrong_type_fields: tuple[str, ...] = (),
    invalid_enum_fields: tuple[str, ...] = (),
    repair_actions: Sequence[str] = (),
    repair_attempted: bool = False,
    repair_success: bool = False,
    actor_id: str | None = None,
    actor_role: str | None = None,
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
            invalid_enum_fields=invalid_enum_fields,
            repair_actions=tuple(repair_actions),
            repair_attempted=repair_attempted,
            repair_success=repair_success,
            actor_id=_safe_text(actor_id),
            actor_role=_normalize_actor_role(actor_role),
            sanitized_output_shape=dict(shape or {}),
        ),
    )


def _normalize_stage(value: str) -> str:
    return str(value or "").strip().casefold()


def _expected_actor_role(request_payload: Mapping[str, Any] | None) -> str:
    if not isinstance(request_payload, Mapping):
        return "player"
    role = request_payload.get("role") or request_payload.get("actor_role")
    return _normalize_actor_role(role)


def _expected_actor_id(request_payload: Mapping[str, Any] | None) -> str:
    if not isinstance(request_payload, Mapping):
        return ""
    return _safe_text(request_payload.get("actor_id"))


def _expected_variant(request_payload: Mapping[str, Any] | None) -> str:
    if not isinstance(request_payload, Mapping):
        return "fog-hotel"
    metadata = request_payload.get("metadata")
    value = request_payload.get("variant")
    if not value and isinstance(metadata, Mapping):
        value = metadata.get("variant")
    normalized = str(value or "fog-hotel").strip().casefold()
    return normalized if normalized in PLAYER_TURN_PROMPT_INTENTS_BY_VARIANT else "fog-hotel"


def _player_prompt_intents(variant: str) -> tuple[str, ...]:
    return PLAYER_TURN_PROMPT_INTENTS_BY_VARIANT.get(
        str(variant or "").strip().casefold(),
        PLAYER_TURN_PROMPT_INTENTS_BY_VARIANT["fog-hotel"],
    )


def _phase_aware_player_intents(
    request_payload: Mapping[str, Any] | None,
    *,
    fallback: tuple[str, ...],
) -> tuple[str, ...]:
    metadata = _request_metadata(request_payload)
    configured = _csv_values(
        metadata.get("phase_aware_action_option_list")
        or metadata.get("phase_aware_action_options")
    )
    allowed = tuple(
        item for item in configured if item in PLAYER_ACTION_INTENTS and item in fallback
    )
    previous = _safe_text(metadata.get("previous_actor_action_intent"))
    if previous and len(allowed) > 1:
        filtered = tuple(item for item in allowed if item != previous)
        if filtered:
            allowed = filtered
    preferred = _safe_text(metadata.get("preferred_action_intent"))
    if preferred in allowed:
        allowed = (preferred, *(item for item in allowed if item != preferred))
    return allowed or fallback


def _phase_aware_keeper_responses(
    request_payload: Mapping[str, Any] | None,
) -> tuple[str, ...]:
    metadata = _request_metadata(request_payload)
    configured = _csv_values(metadata.get("phase_aware_keeper_response_options"))
    allowed = tuple(item for item in configured if item in KEEPER_RESPONSE_TYPES)
    previous = _safe_text(metadata.get("previous_keeper_response_type"))
    if previous and len(allowed) > 1:
        filtered = tuple(item for item in allowed if item != previous)
        if filtered:
            allowed = filtered
    preferred = _safe_text(metadata.get("preferred_keeper_response_type"))
    if preferred in allowed:
        allowed = (preferred, *(item for item in allowed if item != preferred))
    return allowed or KEEPER_TURN_PROMPT_RESPONSE_TYPES


def _request_metadata(request_payload: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not isinstance(request_payload, Mapping):
        return {}
    metadata = request_payload.get("metadata")
    return metadata if isinstance(metadata, Mapping) else {}


def _csv_values(value: Any) -> tuple[str, ...]:
    rows: list[str] = []
    for item in str(value or "").split(","):
        normalized = item.strip()
        if normalized and normalized not in rows:
            rows.append(normalized)
    return tuple(rows)


def _normalize_actor_role(value: Any) -> str:
    role = str(value or "").strip().casefold()
    if role in {"keeper", "kp"}:
        return "keeper"
    if role in {"player", "pl", "investigator"}:
        return "player"
    return ""


def _unsafe_error_code(stage: str) -> str:
    return "turn_json_unsafe_marker" if stage == "loop_turn" else "json_schema_unsafe_marker"


def _wrong_type_error_code(stage: str) -> str:
    return "turn_json_wrong_type" if stage == "loop_turn" else "json_schema_wrong_type"


def _empty_or_parse_error_code(stage: str, *, empty: bool) -> str:
    if stage != "loop_turn":
        return "json_parse_failed"
    return "turn_json_empty_output" if empty else "turn_json_parse_failed"


def _repair_or_parse_error_code(stage: str, repair_attempted: bool) -> str:
    if stage != "loop_turn":
        return "json_parse_failed"
    return "turn_json_repair_failed" if repair_attempted else "turn_json_parse_failed"


def _payload_with_turn_repair_metadata(
    payload: Mapping[str, Any],
    *,
    repair_attempted: bool,
    repair_success: bool,
) -> JsonObject:
    if not isinstance(payload.get("metadata"), Mapping):
        return dict(payload)
    updated = dict(payload)
    metadata = dict(payload["metadata"])
    metadata["turn_contract_repair_attempted"] = str(bool(repair_attempted)).lower()
    metadata["turn_contract_repair_success"] = str(bool(repair_success)).lower()
    updated["metadata"] = metadata
    return updated
