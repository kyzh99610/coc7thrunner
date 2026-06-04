from __future__ import annotations

import json

import pytest

from coc_runner.application.ai_sandbox_local_provider_preset import (
    SUPPORTED_LOCAL_PROVIDER_PRESETS,
    build_local_provider_request,
    extract_local_provider_json,
    extract_local_provider_text,
    local_provider_request_shape,
    local_provider_response_shape,
    validate_local_provider_preset,
)


def test_preset_allowlist_includes_openai_compatible_chat() -> None:
    assert "openai-compatible-chat" in SUPPORTED_LOCAL_PROVIDER_PRESETS


def test_preset_allowlist_includes_ollama_generate() -> None:
    assert "ollama-generate" in SUPPORTED_LOCAL_PROVIDER_PRESETS


def test_preset_allowlist_includes_llama_cpp_completion() -> None:
    assert "llama-cpp-completion" in SUPPORTED_LOCAL_PROVIDER_PRESETS


def test_unsupported_preset_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported_preset"):
        validate_local_provider_preset("haunted-provider")


def test_openai_compatible_chat_builds_expected_request_shape() -> None:
    request = _request("openai-compatible-chat")

    assert request["model"] == "local-ai-sandbox"
    assert request["stream"] is False
    assert isinstance(request["messages"], tuple)
    assert request["messages"][0]["role"] == "system"
    assert request["messages"][1]["role"] == "user"
    assert "scenario" in request["messages"][1]["content"]
    assert local_provider_request_shape("openai-compatible-chat") == (
        "openai-compatible-chat.messages"
    )
    assert "Return JSON only." in request["messages"][1]["content"]
    assert "No Markdown." in request["messages"][1]["content"]
    assert "scenario_id" in request["messages"][1]["content"]
    assert "premise" in request["messages"][1]["content"]


def test_ollama_generate_builds_expected_request_shape() -> None:
    request = _request("ollama-generate")

    assert request["model"] == "local-ai-sandbox"
    assert request["prompt"]
    assert request["format"] == "json"
    assert request["options"] == {"num_predict": 700, "temperature": 0}
    assert request["keep_alive"] == 0
    assert request["stream"] is False
    assert local_provider_request_shape("ollama-generate") == "ollama-generate.prompt"


def test_ollama_request_includes_provider_model_when_supplied() -> None:
    request = _request("ollama-generate", provider_model="qwen2.5:1.5b")

    assert request["model"] == "qwen2.5:1.5b"
    assert request["prompt"]
    assert request["format"] == "json"
    assert request["keep_alive"] == 0
    assert request["stream"] is False


def test_openai_compatible_request_includes_provider_model_when_supplied() -> None:
    request = _request("openai-compatible-chat", provider_model="local-chat-model")

    assert request["model"] == "local-chat-model"
    assert request["stream"] is False


def test_llama_cpp_completion_ignores_provider_model_in_request_body() -> None:
    request = _request("llama-cpp-completion", provider_model="ignored-model")

    assert "model" not in request
    assert request["prompt"]


def test_llama_cpp_completion_builds_expected_request_shape() -> None:
    request = _request("llama-cpp-completion")

    assert request["prompt"]
    assert request["n_predict"] == 700
    assert request["stream"] is False
    assert local_provider_request_shape("llama-cpp-completion") == (
        "llama-cpp-completion.prompt"
    )


def test_loop_turn_request_includes_player_turn_contract() -> None:
    request = build_local_provider_request(
        preset="ollama-generate",
        request_type="loop_turn",
        request_payload={
            "request_type": "loop_turn",
            "actor_id": "investigator-1",
            "role": "player",
        },
    )
    prompt = str(request["prompt"])

    assert "Use exactly these keys." in prompt
    assert "Use exactly this object shape." in prompt
    assert "Do not translate JSON keys." in prompt
    assert "Boolean must be true" in prompt
    assert "player_action" in prompt
    assert "action_intent" in prompt
    assert "inspect_scene" in prompt
    assert "complicate_clue" not in prompt


def test_loop_turn_request_includes_keeper_turn_contract() -> None:
    request = build_local_provider_request(
        preset="openai-compatible-chat",
        request_type="loop_turn",
        request_payload={
            "request_type": "loop_turn",
            "actor_id": "keeper",
            "role": "keeper",
        },
    )
    prompt = str(request["messages"][1]["content"])

    assert "keeper_response" in prompt
    assert "keeper_response_type" in prompt
    assert "frame_scene" in prompt
    assert "call_for_rule_cue" not in prompt


def test_loop_turn_request_uses_locked_museum_intent_subset() -> None:
    request = build_local_provider_request(
        preset="ollama-generate",
        request_type="loop_turn",
        request_payload={
            "request_type": "loop_turn",
            "actor_id": "investigator-1",
            "role": "player",
            "metadata": {"variant": "locked-museum"},
        },
    )
    prompt = str(request["prompt"])

    assert "inspect_object" in prompt
    assert "research_archive" in prompt
    assert "cross_check_clue" in prompt
    assert "test_hypothesis" in prompt
    assert "avoid_danger" not in prompt


def test_loop_turn_request_uses_midnight_train_intent_subset() -> None:
    request = build_local_provider_request(
        preset="ollama-generate",
        request_type="loop_turn",
        request_payload={
            "request_type": "loop_turn",
            "actor_id": "investigator-1",
            "role": "player",
            "metadata": {"variant": "midnight-train"},
        },
    )
    prompt = str(request["prompt"])

    assert "move_to_location" in prompt
    assert "ask_npc" in prompt
    assert "avoid_danger" in prompt
    assert "press_for_truth" in prompt
    assert "research_archive" not in prompt


def test_loop_turn_request_includes_round_strategy_and_anti_repeat_context() -> None:
    request = build_local_provider_request(
        preset="ollama-generate",
        request_type="loop_turn",
        request_payload={
            "request_type": "loop_turn",
            "actor_id": "investigator-1",
            "role": "player",
            "round_index": 2,
            "metadata": {
                "variant": "locked-museum",
                "round_strategy_hint": "cross-check archive and object evidence",
                "phase_aware_action_options": "true",
                "phase_aware_action_option_list": "cross_check_clue,test_hypothesis",
                "preferred_action_intent": "cross_check_clue",
                "previous_action_context": "previous_action=inspect_object",
                "next_hook_context": "next: hidden mechanism",
            },
        },
    )
    prompt = str(request["prompt"])

    assert "ROUND_STRATEGY_HINT=cross-check archive and object evidence" in prompt
    assert "ANTI_REPETITION_HINT=Do not repeat" in prompt
    assert "PREVIOUS_ACTION_CONTEXT=previous_action=inspect_object" in prompt
    assert "NEXT_HOOK_CONTEXT=next: hidden mechanism" in prompt
    assert "PHASE_AWARE_ACTION_OPTIONS_APPLIED=true" in prompt
    assert "PHASE_AWARE_ACTION_OPTION_LIST=cross_check_clue,test_hypothesis" in prompt
    assert "PREFERRED_ACTION_INTENT=cross_check_clue" in prompt


def test_openai_compatible_chat_extracts_message_content() -> None:
    result = extract_local_provider_text(
        preset="openai-compatible-chat",
        response_json={"choices": [{"message": {"content": "{\"status\":\"ok\"}"}}]},
    )

    assert result.ok is True
    assert result.text == "{\"status\":\"ok\"}"
    assert local_provider_response_shape("openai-compatible-chat") == (
        "openai-compatible-chat.choices[0].message.content"
    )


def test_ollama_generate_extracts_response() -> None:
    result = extract_local_provider_text(
        preset="ollama-generate",
        response_json={"response": "{\"status\":\"ok\"}"},
    )

    assert result.ok is True
    assert result.text == "{\"status\":\"ok\"}"
    assert local_provider_response_shape("ollama-generate") == "ollama-generate.response"


def test_llama_cpp_completion_extracts_content() -> None:
    result = extract_local_provider_text(
        preset="llama-cpp-completion",
        response_json={"content": "{\"status\":\"ok\"}"},
    )

    assert result.ok is True
    assert result.text == "{\"status\":\"ok\"}"
    assert local_provider_response_shape("llama-cpp-completion") == (
        "llama-cpp-completion.content"
    )


def test_missing_openai_choices_fails_closed() -> None:
    result = extract_local_provider_text(
        preset="openai-compatible-chat",
        response_json={"choices": []},
    )

    assert result.ok is False
    assert result.error_code == "missing_response_field"


def test_missing_ollama_response_fails_closed() -> None:
    result = extract_local_provider_text(
        preset="ollama-generate",
        response_json={"done": True},
    )

    assert result.ok is False
    assert result.error_code == "missing_response_field"


def test_missing_llama_cpp_content_fails_closed() -> None:
    result = extract_local_provider_text(
        preset="llama-cpp-completion",
        response_json={"timings": {}},
    )

    assert result.ok is False
    assert result.error_code == "missing_response_field"


def test_invalid_json_fails_closed() -> None:
    result = extract_local_provider_json(
        preset="ollama-generate",
        response_json={"response": "not-json"},
    )

    assert result.ok is False
    assert result.error_code == "invalid_json"


def test_scenario_contract_missing_field_diagnostics_are_sanitized() -> None:
    result = extract_local_provider_json(
        preset="ollama-generate",
        response_json={
            "response": json.dumps(
                {
                    "status": "ok",
                    "safe_payload": {
                        "scenario_id": "scenario-missing",
                        "title": "缺字段",
                    },
                },
                ensure_ascii=False,
            )
        },
        request_type="scenario",
    )

    assert result.ok is False
    assert result.error_code == "json_schema_missing_required_field"
    assert result.diagnostics is not None
    assert result.diagnostics["contract_stage"] == "scenario"
    assert "premise" in result.diagnostics["missing_fields"]
    assert result.diagnostics["raw_provider_body_persisted"] is False
    assert "缺字段" not in json.dumps(result.diagnostics, ensure_ascii=False)


def test_party_contract_from_fenced_json_extracts_successfully() -> None:
    content = """```json
{"status":"ok","safe_payload":{"party_id":"party-local","keeper":{"actor_id":"keeper","display_name":"AI KP"},"players":[{"actor_id":"investigator-1","display_name":"AI PL 1","public_role":"记者","investigation_style":"证词","public_motivation":"查明真相"},{"actor_id":"investigator-2","display_name":"AI PL 2","public_role":"医生","investigation_style":"急救","public_motivation":"保护同伴"}]}}
```"""
    result = extract_local_provider_json(
        preset="openai-compatible-chat",
        response_json={"choices": [{"message": {"content": content}}]},
        request_type="party",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["players"] == 2
    assert result.diagnostics is not None
    assert result.diagnostics["contract_error_code"] == "ok"


def test_loop_turn_contract_from_provider_preset_extracts_successfully() -> None:
    content = json.dumps(
        {
            "actor_id": "investigator-1",
            "actor_role": "player",
            "turn_kind": "player_action",
            "public_turn_summary": "调查员检查车票。",
            "action_intent": "inspect_object",
            "action_choice_reason": "Checks public evidence.",
            "action_choice_reason_zh": "检查公开证物。",
            "scene_progression_tag": "object_examined",
            "player_visible_text": "我检查车票的打孔痕迹。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
    )
    result = extract_local_provider_json(
        preset="ollama-generate",
        response_json={"response": content},
        request_type="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["metadata"]["action_intent"] == "inspect_object"
    assert result.payload["metadata"]["action_intent_zh"] == "检查物件"
    assert result.payload["metadata"]["turn_contract_error_code"] == "ok"
    assert result.diagnostics is not None
    assert result.diagnostics["raw_provider_body_persisted"] is False


def test_loop_turn_missing_content_fails_with_turn_diagnostics() -> None:
    result = extract_local_provider_json(
        preset="llama-cpp-completion",
        response_json={"content": "{\"actor_id\":\"investigator-1\"}"},
        request_type="loop_turn",
        actor_id="investigator-1",
        actor_role="player",
    )

    assert result.ok is False
    assert result.error_code == "turn_json_missing_required_field"
    assert result.diagnostics is not None
    assert result.diagnostics["contract_stage"] == "loop_turn"
    assert "action_intent" in result.diagnostics["missing_fields"]


def test_unsafe_marker_fails_closed() -> None:
    result = extract_local_provider_json(
        preset="llama-cpp-completion",
        response_json={"content": json.dumps({"safe_payload": "raw_context"})},
    )

    assert result.ok is False
    assert result.error_code == "safety_stop"


def _request(preset: str, provider_model: str | None = None) -> dict[str, object]:
    return build_local_provider_request(
        preset=preset,
        request_type="scenario",
        request_payload={
            "request_type": "scenario",
            "request_context": {"players": 2},
        },
        provider_model=provider_model,
    )
