from __future__ import annotations

import json

from coc_runner.application.ai_sandbox_provider_json_contract import (
    KEEPER_TURN_JSON_REQUIRED_FIELDS,
    PARTY_JSON_REQUIRED_FIELDS,
    PARTY_PLAYER_REQUIRED_FIELDS,
    PLAYER_TURN_JSON_REQUIRED_FIELDS,
    SCENARIO_JSON_REQUIRED_FIELDS,
    extract_provider_json_contract,
    provider_json_contract_for_request,
)


def test_scenario_contract_prompt_lists_required_fields() -> None:
    contract = provider_json_contract_for_request("scenario")
    text = json.dumps(contract, ensure_ascii=False)

    assert "Return JSON only." in text
    assert "No Markdown." in text
    assert "No code fence." in text
    assert "No explanation." in text
    assert "zh-CN content, English keys." in text
    for field in SCENARIO_JSON_REQUIRED_FIELDS:
        assert field in text


def test_party_contract_prompt_lists_player_required_fields() -> None:
    contract = provider_json_contract_for_request("party")
    text = json.dumps(contract, ensure_ascii=False)

    for field in PARTY_JSON_REQUIRED_FIELDS:
        assert field in text
    for field in PARTY_PLAYER_REQUIRED_FIELDS:
        assert field in text


def test_loop_turn_contract_prompt_lists_player_fields_and_enums() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {"actor_id": "investigator-1", "role": "player"},
    )
    text = json.dumps(contract, ensure_ascii=False)

    assert "Return JSON only." in text
    assert "Use exactly this object shape." in text
    assert "Use exactly these keys." in text
    assert "Do not translate JSON keys." in text
    assert "Boolean must be true" in text
    assert "No Markdown." in text
    assert "player_action" in text
    assert "inspect_scene" in text
    assert "complicate_clue" not in text
    assert "call_for_rule_cue" not in text
    for field in PLAYER_TURN_JSON_REQUIRED_FIELDS:
        assert field in text


def test_loop_turn_contract_prompt_lists_keeper_fields_and_enums() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {"actor_id": "keeper", "role": "keeper"},
    )
    text = json.dumps(contract, ensure_ascii=False)

    assert "keeper_response" in text
    assert "frame_scene" in text
    assert "reveal_clue" in text
    assert "complicate_clue" not in text
    assert "shift_npc_reaction" not in text
    assert "call_for_rule_cue" not in text
    for field in KEEPER_TURN_JSON_REQUIRED_FIELDS:
        assert field in text


def test_loop_turn_player_prompt_uses_locked_museum_intent_subset() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {
            "actor_id": "investigator-1",
            "role": "player",
            "metadata": {"variant": "locked-museum"},
        },
    )
    text = json.dumps(contract, ensure_ascii=False)

    for value in ("inspect_object", "research_archive", "cross_check_clue", "test_hypothesis"):
        assert value in text
    assert "ask_npc" not in text
    assert "avoid_danger" not in text


def test_loop_turn_player_prompt_uses_phase_aware_action_options() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {
            "actor_id": "investigator-1",
            "role": "player",
            "metadata": {
                "variant": "locked-museum",
                "phase_aware_action_options": "true",
                "phase_aware_action_option_list": "inspect_object,research_archive",
                "previous_actor_action_intent": "inspect_object",
                "preferred_action_intent": "research_archive",
            },
        },
    )

    assert contract["allowed_action_intent"] == ["research_archive"]
    assert contract["example"]["action_intent"] == "research_archive"


def test_loop_turn_keeper_prompt_uses_phase_aware_response_options() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {
            "actor_id": "keeper",
            "role": "keeper",
            "metadata": {
                "phase_aware_keeper_response_options": "frame_scene,reveal_clue",
                "previous_keeper_response_type": "frame_scene",
                "preferred_keeper_response_type": "reveal_clue",
            },
        },
    )

    assert contract["allowed_keeper_response_type"] == ["reveal_clue"]
    assert contract["example"]["keeper_response_type"] == "reveal_clue"


def test_loop_turn_player_prompt_uses_midnight_train_intent_subset() -> None:
    contract = provider_json_contract_for_request(
        "loop_turn",
        {
            "actor_id": "investigator-1",
            "role": "player",
            "metadata": {"variant": "midnight-train"},
        },
    )
    text = json.dumps(contract, ensure_ascii=False)

    for value in ("move_to_location", "ask_npc", "avoid_danger", "press_for_truth"):
        assert value in text
    assert "research_archive" not in text
    assert "test_hypothesis" not in text


def test_extracts_first_json_object_from_prose_and_normalizes_scenario() -> None:
    result = extract_provider_json_contract(
        text=f"preface {_scenario_json()} trailing words",
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["public_premise"] == "雾中旅馆有客人失踪。"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_strips_markdown_fence_in_memory() -> None:
    result = extract_provider_json_contract(
        text=f"```json\n{_party_json()}\n```",
        contract_stage="party",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["players"] == 2
    assert result.diagnostics.repair_attempted is False


def test_trailing_comma_repair_is_deterministic_and_sanitized() -> None:
    raw = _scenario_json().replace(
        '"safety_boundary": "artifact-only, not authoritative"',
        '"safety_boundary": "artifact-only, not authoritative",',
    )
    result = extract_provider_json_contract(text=raw, contract_stage="scenario")

    assert result.ok is True
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    payload = result.diagnostics.to_payload()
    assert payload["raw_provider_body_persisted"] is False
    assert "雾中旅馆有客人失踪" not in json.dumps(payload, ensure_ascii=False)


def test_missing_required_field_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    del payload["safe_payload"]["premise"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_missing_required_field"
    assert result.diagnostics.missing_fields == ("premise",)


def test_scenario_response_contract_example_shape_repairs_in_memory() -> None:
    payload = json.loads(_scenario_json())
    result = extract_provider_json_contract(
        text=json.dumps(
            {
                "status": "ok",
                "request_type": "scenario",
                "response_contract": {
                    "example": {
                        "status": "ok",
                        "safe_payload": payload["safe_payload"],
                    }
                },
            },
            ensure_ascii=False,
        ),
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["scenario_id"] == "scenario-contract-test"
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    assert result.diagnostics.repair_actions == (
        "wrapped_response_contract_example_safe_payload",
    )
    assert result.diagnostics.raw_provider_body_persisted is False


def test_direct_generation_payload_shape_repairs_in_memory() -> None:
    payload = json.loads(_scenario_json())["safe_payload"]
    result = extract_provider_json_contract(
        text=json.dumps({"status": "ok", **payload}, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["scenario_id"] == "scenario-contract-test"
    assert result.diagnostics.repair_actions == ("wrapped_direct_generation_payload",)


def test_wrong_type_field_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    payload["safe_payload"]["locations"] = "not-a-list"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_wrong_type"
    assert result.diagnostics.wrong_type_fields == ("locations",)


def test_party_player_missing_field_fails_closed() -> None:
    payload = json.loads(_party_json())
    del payload["safe_payload"]["players"][0]["public_motivation"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="party",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_missing_required_field"
    assert result.diagnostics.missing_fields == ("players[0].public_motivation",)


def test_party_keeper_plural_alias_repairs_in_memory() -> None:
    payload = json.loads(_party_json())
    payload["safe_payload"]["keepers"] = [payload["safe_payload"].pop("keeper")]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="party",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["keeper"]["actor_id"] == "keeper"
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    assert result.diagnostics.raw_provider_body_persisted is False


def test_unsafe_marker_in_parsed_json_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    payload["safe_payload"]["premise"] = "raw_context"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_unsafe_marker"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_legacy_fake_server_adapter_shape_is_normalized_without_raw_body() -> None:
    result = extract_provider_json_contract(
        text=json.dumps(
            {
                "status": "ok",
                "safe_payload": {
                    "scenario_id": "legacy-scenario",
                    "title": "Legacy",
                    "public_premise": "兼容旧 fake-server 输出。",
                    "opening_scene": "公开安全开场。",
                    "location_name": "旧大厅",
                    "npc_name": "旧 NPC",
                    "public_clue": "旧线索",
                },
            },
            ensure_ascii=False,
        ),
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["premise"] == "兼容旧 fake-server 输出。"
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.raw_provider_body_persisted is False


def test_player_turn_contract_normalizes_valid_payload() -> None:
    result = extract_provider_json_contract(
        text=f"preface {_player_turn_json()}",
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["status"] == "ok"
    assert result.payload["safe_summary"].startswith(
        "player:inspect_scene:object_examined:"
    )
    assert "我检查前台登记簿。" in result.payload["safe_summary"]
    assert result.payload["metadata"]["action_intent"] == "inspect_scene"
    assert result.payload["metadata"]["action_intent_zh"] == "调查现场"
    assert result.payload["metadata"]["scene_progression_tag"] == "object_examined"
    assert result.payload["metadata"]["turn_contract_error_code"] == "ok"
    assert result.diagnostics.to_payload()["actor_role"] == "player"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_keeper_turn_contract_normalizes_valid_payload() -> None:
    result = extract_provider_json_contract(
        text=f"```json\n{_keeper_turn_json()}\n```",
        contract_stage="loop_turn",
        actor_id="keeper",
        actor_role="keeper",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_summary"].startswith("keeper:frame_scene:opening_hook:")
    assert "雾气让证词互相矛盾。" in result.payload["safe_summary"]
    assert result.payload["metadata"]["keeper_response_type"] == "frame_scene"
    assert result.payload["metadata"]["keeper_response_type_zh"] == "铺设场景"
    assert result.payload["metadata"]["scene_progression_tag_zh"] == "开场钩子"


def test_turn_safe_summary_includes_semantic_tags_to_avoid_false_repeat() -> None:
    first = json.loads(_player_turn_json())
    second = json.loads(_player_turn_json())
    second["action_intent"] = "cross_check_clue"
    second["scene_progression_tag"] = "clue_progressed"
    second["player_visible_text"] = first["player_visible_text"]
    second["public_turn_summary"] = first["public_turn_summary"]

    first_result = extract_provider_json_contract(
        text=json.dumps(first, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )
    second_result = extract_provider_json_contract(
        text=json.dumps(second, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert first_result.ok is True
    assert second_result.ok is True
    assert first_result.payload is not None
    assert second_result.payload is not None
    assert first_result.payload["safe_summary"] != second_result.payload["safe_summary"]


def test_turn_contract_derives_missing_zh_labels_when_enums_are_valid() -> None:
    payload = json.loads(_player_turn_json())
    del payload["action_intent_zh"]
    del payload["scene_progression_tag_zh"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["action_intent_zh"] == "调查现场"
    assert result.payload["metadata"]["scene_progression_tag_zh"] == "检查物件"
    assert "filled_zh_label_from_enum" in result.diagnostics.repair_actions
    assert "filled_zh_label_from_enum" in result.payload["metadata"]["turn_contract_repair_actions"]


def test_turn_contract_coerces_string_boolean_and_records_repair() -> None:
    payload = json.loads(_player_turn_json())
    payload["not_authoritative"] = "true"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.diagnostics.repair_attempted is True
    assert "coerced_not_authoritative_boolean" in result.diagnostics.repair_actions
    assert "coerced_not_authoritative_boolean" in result.payload["metadata"]["turn_contract_repair_actions"]


def test_turn_contract_fills_missing_not_authoritative_boundary() -> None:
    payload = json.loads(_keeper_turn_json())
    del payload["not_authoritative"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="keeper",
        actor_role="keeper",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["turn_contract_repair_attempted"] == "true"
    assert result.payload["metadata"]["turn_contract_repair_success"] == "true"
    assert "filled_not_authoritative_boundary" in result.diagnostics.repair_actions
    assert "filled_not_authoritative_boundary" in result.payload["metadata"][
        "turn_contract_repair_actions"
    ]
    assert result.diagnostics.raw_provider_body_persisted is False


def test_turn_contract_fills_missing_actor_id_from_request() -> None:
    payload = json.loads(_player_turn_json())
    del payload["actor_id"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["turn_contract_actor_id"] == "investigator-1"
    assert "filled_actor_id_from_request" in result.diagnostics.repair_actions


def test_turn_contract_fills_summary_from_visible_text() -> None:
    payload = json.loads(_keeper_turn_json())
    del payload["public_turn_summary"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="keeper",
        actor_role="keeper",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["public_turn_summary"] == "雾气让证词互相矛盾。"
    assert "filled_summary_from_visible_text" in result.diagnostics.repair_actions


def test_turn_contract_fills_scene_progression_default_when_missing() -> None:
    payload = json.loads(_keeper_turn_json())
    del payload["scene_progression_tag"]
    del payload["scene_progression_tag_zh"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="keeper",
        actor_role="keeper",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["scene_progression_tag"] == "round_stabilized"
    assert result.payload["metadata"]["scene_progression_tag_zh"] == "本轮稳定"
    assert "filled_scene_progression_tag_default" in result.diagnostics.repair_actions


def test_turn_contract_missing_required_field_fails_closed() -> None:
    payload = json.loads(_player_turn_json())
    del payload["action_intent"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "turn_json_missing_required_field"
    assert result.diagnostics.missing_fields == ("action_intent",)
    assert result.diagnostics.actor_id == "investigator-1"


def test_turn_contract_invalid_enum_fails_closed() -> None:
    payload = json.loads(_keeper_turn_json())
    payload["keeper_response_type"] = "make_canonical_truth"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="keeper",
        actor_role="keeper",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "turn_json_invalid_enum"
    assert result.diagnostics.invalid_enum_fields == ("keeper_response_type",)


def test_turn_contract_wrong_role_or_kind_fails_closed() -> None:
    payload = json.loads(_player_turn_json())
    payload["actor_role"] = "keeper"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "turn_json_wrong_type"
    assert "actor_role" in result.diagnostics.wrong_type_fields


def test_turn_contract_trailing_comma_repair_is_sanitized() -> None:
    raw = _player_turn_json().replace(
        '"not_authoritative": true',
        '"not_authoritative": true,',
    )
    result = extract_provider_json_contract(
        text=raw,
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    diagnostics_text = json.dumps(result.diagnostics.to_payload(), ensure_ascii=False)
    assert "我检查前台登记簿" not in diagnostics_text


def test_turn_contract_unsafe_marker_fails_closed() -> None:
    payload = json.loads(_player_turn_json())
    payload["player_visible_text"] = "raw_context"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "turn_json_unsafe_marker"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_legacy_loop_turn_fake_server_shape_is_normalized() -> None:
    result = extract_provider_json_contract(
        text=json.dumps(
            {
                "status": "ok",
                "event_kind": "PLAYER_INTENT",
                "safe_summary": "legacy fake turn",
                "metadata": {"provider_shape": "fake"},
            },
            ensure_ascii=False,
        ),
        contract_stage="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["turn_contract_legacy_shape_repaired"] == "true"
    assert result.payload["metadata"]["action_intent"] == "inspect_scene"


def _scenario_json() -> str:
    return json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "scenario_id": "scenario-contract-test",
                "title": "雾旅馆",
                "premise": "雾中旅馆有客人失踪。",
                "keeper_brief": "慢热封闭空间调查。",
                "public_hook": "登记簿湿透，钥匙还在柜台。",
                "locations": ["大厅", "楼梯", "屋顶"],
                "npcs": ["柜员", "电梯工", "失踪客人"],
                "clues": ["钥匙", "登记簿", "水痕"],
                "threat_or_pressure": "SAN 压力",
                "safety_boundary": "artifact-only, not authoritative",
            },
        },
        ensure_ascii=False,
    )


def _party_json() -> str:
    return json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "party_id": "party-contract-test",
                "keeper": {"actor_id": "keeper", "display_name": "AI KP"},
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
                        "public_motivation": "解释症状",
                    },
                ],
            },
        },
        ensure_ascii=False,
    )


def _player_turn_json() -> str:
    return json.dumps(
        {
            "actor_id": "investigator-1",
            "actor_role": "player",
            "turn_kind": "player_action",
            "public_turn_summary": "调查员检查前台登记簿。",
            "action_intent": "inspect_scene",
            "action_intent_zh": "调查现场",
            "action_choice_reason": "Looks for public-safe evidence before moving.",
            "action_choice_reason_zh": "先找公开安全证据，再决定是否移动。",
            "scene_progression_tag": "object_examined",
            "scene_progression_tag_zh": "检查物件",
            "player_visible_text": "我检查前台登记簿。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
    )


def _keeper_turn_json() -> str:
    return json.dumps(
        {
            "actor_id": "keeper",
            "actor_role": "keeper",
            "turn_kind": "keeper_response",
            "public_turn_summary": "KP 描述雾气与矛盾证词。",
            "keeper_response_type": "frame_scene",
            "keeper_response_type_zh": "铺设场景",
            "keeper_response_reason": "Keeps the opening clue public-safe.",
            "keeper_response_reason_zh": "让开场线索保持公开安全。",
            "scene_progression_tag": "opening_hook",
            "scene_progression_tag_zh": "开场钩子",
            "keeper_visible_text": "雾气让证词互相矛盾。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
    )
