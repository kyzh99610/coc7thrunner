from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path

import pytest

from coc_runner.application.ai_provider_contracts import AiRawModelOutput, AiTableRole
from coc_runner.application.ai_turn_agents import AiModelOutputAdapter
from coc_runner.application.ai_turn_context import AiTurnContext
from coc_runner.application.ai_turn_loop_service import AiTurnMode
from coc_runner.application.ai_turn_validation import AiProposalValidator


ROOT = Path(__file__).resolve().parents[1]
SHIM_SCRIPT = ROOT / "scripts" / "local_provider_generate_shim.py"
RUNBOOK = ROOT / "docs" / "local_provider_generate_shim.md"
VISIBLE_SUMMARY_DESIGN = ROOT / "docs" / "local_provider_visible_summary_design.md"
VISIBLE_SUMMARY_RUNTIME_READINESS = (
    ROOT / "docs" / "local_provider_visible_summary_runtime_readiness.md"
)
SUMMARY_TEST_DIR = ROOT / "build-artifacts" / "test-local-provider-generate-shim"


def _load_shim_module():
    spec = importlib.util.spec_from_file_location("local_provider_generate_shim", SHIM_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _context(role: AiTableRole, *, actor_id: str | None = None) -> AiTurnContext:
    return AiTurnContext(
        session_id="session-shim-test",
        state_version=1,
        role=role,
        actor_id=actor_id,
        role_scoped_projection_payload={},
        keeper_operator_turn_snapshot={} if role == AiTableRole.KEEPER else None,
        recent_visible_timeline=[],
        pending_review_summary=None,
        context_payload={},
        fingerprint=f"{role.value}-ctx",
    )


def _assert_passes_adapter_and_validator(payload: dict, role: AiTableRole) -> None:
    context = _context(
        role,
        actor_id="investigator-1" if role == AiTableRole.PLAYER else None,
    )
    proposal = AiModelOutputAdapter().to_turn_proposal(
        context=context,
        raw_output=AiRawModelOutput(
            provider_name="local_mock",
            role=role,
            source_marker="local_mock",
            raw_json=payload,
        ),
    )
    validation = AiProposalValidator().validate(
        context=context,
        proposal=proposal,
        mode=AiTurnMode.DRY_RUN,
    )
    assert validation.is_valid is True
    assert validation.policy_decision == "allow_dry_run"


def test_sample_mode_returns_valid_keeper_and_player_proposals() -> None:
    shim = _load_shim_module()

    keeper_payload = shim.build_sample_proposal(
        {
            "role": "keeper",
            "allowed_proposal_kinds": ["keeper_supervised_turn_hint"],
            "sanitized_context": {
                "keeper_operator_turn_snapshot": {"safe": "diagnostic"},
            },
        }
    )
    assert keeper_payload["kind"] == "keeper_supervised_turn_hint"
    assert keeper_payload["review_required"] is True
    _assert_passes_adapter_and_validator(keeper_payload, AiTableRole.KEEPER)

    player_payload = shim.build_sample_proposal(
        {
            "role": "player",
            "actor_id": "investigator-1",
            "allowed_proposal_kinds": ["player_supervised_intent"],
            "sanitized_context": {
                "keeper_operator_turn_snapshot": "AI_PLAYER_SECRET_MARKER",
            },
        }
    )
    assert player_payload["kind"] == "player_supervised_intent"
    assert "keeper_operator_turn_snapshot" not in str(player_payload)
    assert "AI_PLAYER_SECRET_MARKER" not in str(player_payload)
    _assert_passes_adapter_and_validator(player_payload, AiTableRole.PLAYER)


def test_sample_mode_logs_only_sanitized_metadata() -> None:
    shim = _load_shim_module()
    stream = io.StringIO()

    shim.log_request_metadata(
        {
            "role": "player",
            "actor_id": "investigator-1",
            "context_fingerprint": "ctx123",
            "allowed_proposal_kinds": ["player_supervised_intent"],
            "sanitized_context": {
                "raw_context": "AI_PLAYER_SECRET_MARKER",
                "keeper_operator_turn_snapshot": {"secret": True},
            },
        },
        stream=stream,
    )

    output = stream.getvalue()
    assert "ctx123" in output
    assert "player_supervised_intent" in output
    assert "sanitized_context" not in output
    assert "raw_context" not in output
    assert "keeper_operator_turn_snapshot" not in output
    assert "AI_PLAYER_SECRET_MARKER" not in output


def test_shim_rejects_nonlocal_bind_and_upstream_without_opt_in() -> None:
    shim = _load_shim_module()

    with pytest.raises(shim.ShimError) as bind_error:
        shim.validate_config(
            shim.ShimConfig(
                host="0.0.0.0",
                port=11434,
                mode="sample",
                upstream_url=None,
                upstream_format="raw-envelope",
                model=None,
                allow_upstream_network=False,
                upstream_timeout_seconds=10.0,
            )
        )
    assert bind_error.value.code == "bind_host_not_localhost"

    with pytest.raises(shim.ShimError) as opt_in_error:
        shim.validate_config(
            shim.ShimConfig(
                host="127.0.0.1",
                port=11434,
                mode="upstream",
                upstream_url="http://127.0.0.1:11435/generate",
                upstream_format="raw-envelope",
                model=None,
                allow_upstream_network=False,
                upstream_timeout_seconds=10.0,
            )
        )
    assert opt_in_error.value.code == "upstream_network_opt_in_required"

    with pytest.raises(shim.ShimError) as url_error:
        shim.validate_config(
            shim.ShimConfig(
                host="127.0.0.1",
                port=11434,
                mode="upstream",
                upstream_url="https://api.openai.com/v1/chat/completions",
                upstream_format="openai-chat",
                model="cloud-model",
                allow_upstream_network=True,
                upstream_timeout_seconds=10.0,
            )
        )
    assert url_error.value.code == "upstream_url_not_localhost"


def test_upstream_response_extraction_accepts_common_local_shapes() -> None:
    shim = _load_shim_module()
    minimal = {
        "kind": "keeper_supervised_turn_hint",
        "summary": "Local model keeper hint.",
        "action": {
            "type": "ai_keeper_fake_turn_proposal",
            "suggested_action": "inspect_keeper_coverage",
        },
        "rationale": "Review-gated local model output.",
        "review_required": True,
    }

    assert shim.extract_minimal_proposal(minimal) == minimal
    assert shim.extract_minimal_proposal({"response": f"```json\n{shim.json.dumps(minimal)}\n```"}) == minimal
    assert shim.extract_minimal_proposal({"response": f"Result:\n{shim.json.dumps(minimal)}\n"}) == minimal
    assert (
        shim.extract_minimal_proposal(
            {"choices": [{"message": {"content": shim.json.dumps(minimal)}}]}
        )
        == minimal
    )

    with pytest.raises(shim.ShimError) as unknown_error:
        shim.extract_minimal_proposal({**minimal, "unexpected": "AI_PLAYER_SECRET_MARKER"})
    assert unknown_error.value.code == "upstream_unknown_proposal_field"

    with pytest.raises(shim.ShimError) as review_error:
        shim.extract_minimal_proposal({**minimal, "review_required": False})
    assert review_error.value.code == "upstream_review_required_not_true"


def test_upstream_payload_is_compact_bounded_and_does_not_echo_context() -> None:
    shim = _load_shim_module()
    request_body = {
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 7,
        "context_fingerprint": "ctx-test",
        "allowed_proposal_kinds": ["player_supervised_intent"],
        "sanitized_context": {
            "keeper_operator_turn_snapshot": "AI_PLAYER_SECRET_MARKER",
            "private_notes": "never echo this",
        },
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:11434/api/generate",
        upstream_format="ollama-generate",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
    )

    payload = shim.build_upstream_payload(request_body, config)

    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"]["temperature"] == 0
    assert payload["options"]["num_predict"] <= 256
    prompt = payload["prompt"]
    assert "player_supervised_intent" in prompt
    assert "Chinese-first" in prompt
    assert "human-review-friendly" in prompt
    assert "Do not request direct execution" in prompt
    assert "safe review/checking step" in prompt
    assert "context_shape" in prompt
    assert "keeper_operator_turn_snapshot" not in prompt
    assert "private_notes" not in prompt
    assert "AI_PLAYER_SECRET_MARKER" not in prompt
    assert "never echo this" not in prompt

    chat_config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
    )
    chat_payload = shim.build_upstream_payload(request_body, chat_config)
    assert chat_payload["stream"] is False
    assert chat_payload["temperature"] == 0
    assert chat_payload["max_tokens"] <= 256


def test_visible_summary_file_is_validated_and_added_to_prompt() -> None:
    shim = _load_shim_module()
    summary_text = "玩家可见：调查员站在门厅，能看到落灰的书架和一扇半掩的木门。建议先观察或询问。"
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = SUMMARY_TEST_DIR / "player-summary.json"
    summary_path.write_text(
        shim.json.dumps(
            {
                "visible_summary_version": "v0",
                "role": "player",
                "actor_id": "investigator-1",
                "state_version": 7,
                "summary_text": summary_text,
                "summary_fingerprint": shim.visible_summary_fingerprint(summary_text),
                "source_scope": ["player_visible_scene", "own_status"],
                "redaction_policy": "investigator_visible_projection_only",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    request_body = {
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 7,
        "context_fingerprint": "ctx-test",
        "allowed_proposal_kinds": ["player_supervised_intent"],
        "sanitized_context": {
            "keeper_operator_turn_snapshot": "AI_PLAYER_SECRET_MARKER",
            "private_notes": "never echo this",
        },
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(summary_path),
    )

    visible_summary = shim.load_visible_summary_for_request(request_body, config)
    assert visible_summary["summary_text"] == summary_text
    assert visible_summary["summary_length"] == len(summary_text)

    payload = shim.build_upstream_payload(
        request_body,
        config,
        visible_summary=visible_summary,
    )
    prompt = payload["messages"][1]["content"]
    assert summary_text in prompt
    assert visible_summary["summary_fingerprint"] in prompt
    assert "Optional role-scoped visible summary" in prompt
    assert "proposal summary/rationale reflect one or two concrete visible items" in prompt
    assert "keeping kind/action/review_required unchanged" in prompt
    assert "Do not reuse the default placeholder summary" in prompt
    assert "keeper_operator_turn_snapshot" not in prompt
    assert "private_notes" not in prompt
    assert "AI_PLAYER_SECRET_MARKER" not in prompt
    assert "never echo this" not in prompt

    stream = io.StringIO()
    shim.log_request_metadata(request_body, stream=stream, visible_summary=visible_summary)
    log_output = stream.getvalue()
    assert visible_summary["summary_fingerprint"] in log_output
    assert "summary_length" in log_output
    assert summary_text not in log_output


def test_inline_visible_summary_is_validated_and_added_to_prompt() -> None:
    shim = _load_shim_module()
    summary_text = "玩家可见：调查员在旅店账房，能看到旧账册、欠条和秦老板的柜台动作。"
    request_body = {
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 2,
        "context_fingerprint": "ctx-generated-player",
        "allowed_proposal_kinds": ["player_supervised_intent"],
        "sanitized_context": {"raw_context": "never forward"},
        "visible_summary": {
            "visible_summary_version": "v0",
            "role": "player",
            "actor_id": "investigator-1",
            "state_version": 2,
            "context_fingerprint": "ctx-generated-player",
            "summary_text": summary_text,
            "summary_fingerprint": shim.visible_summary_fingerprint(summary_text),
            "source_scope": ["player_visible_context", "recent_visible_timeline"],
            "redaction_policy": "investigator_visible_context_only",
        },
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
    )

    visible_summary = shim.load_visible_summary_for_request(request_body, config)

    assert visible_summary["summary_text"] == summary_text
    assert visible_summary["context_fingerprint"] == "ctx-generated-player"
    prompt = shim.build_upstream_payload(
        request_body,
        config,
        visible_summary=visible_summary,
    )["messages"][1]["content"]
    assert summary_text in prompt
    assert "raw_context" not in prompt
    assert "never forward" not in prompt

    stream = io.StringIO()
    shim.log_request_metadata(request_body, stream=stream, visible_summary=visible_summary)
    log_output = stream.getvalue()
    assert visible_summary["summary_fingerprint"] in log_output
    assert summary_text not in log_output


def test_legacy_keeper_visible_summary_still_works_without_structured_fields() -> None:
    shim = _load_shim_module()
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    summary_text = "旧宅门厅潮湿阴冷，调查员正在入口处观察环境。"
    summary_path = SUMMARY_TEST_DIR / "keeper-legacy-summary.json"
    summary_path.write_text(
        shim.json.dumps(
            {
                "visible_summary_version": "v0",
                "role": "keeper",
                "actor_id": None,
                "state_version": 7,
                "summary_text": summary_text,
                "source_scope": ["human_authored_visible_scene"],
                "redaction_policy": "keeper_visible_experiment_only",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    request_body = {
        "role": "keeper",
        "actor_id": None,
        "state_version": 7,
        "context_fingerprint": "ctx-test",
        "allowed_proposal_kinds": ["keeper_supervised_turn_hint"],
        "sanitized_context": {},
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(summary_path),
    )

    visible_summary = shim.load_visible_summary_for_request(request_body, config)
    assert visible_summary["summary_text"] == summary_text
    assert "keeper_structured_summary" not in visible_summary

    prompt = shim.build_upstream_payload(
        request_body,
        config,
        visible_summary=visible_summary,
    )["messages"][1]["content"]
    assert "Optional role-scoped visible summary" in prompt
    assert "Optional Keeper visible-summary review fields" not in prompt
    assert "keeper_review_fields" not in prompt


def test_structured_keeper_visible_summary_is_validated_prompted_and_not_logged() -> None:
    shim = _load_shim_module()
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = SUMMARY_TEST_DIR / "keeper-structured-summary.json"
    payload = {
        "visible_summary_version": "v0",
        "role": "keeper",
        "actor_id": None,
        "state_version": 7,
        "summary_text": "旧宅门厅潮湿阴冷，调查员正在入口处观察环境。",
        "review_focus": [
            "确认调查员能否安全观察落灰书架、半掩木门和潮湿足迹",
            "决定哪些信息可以作为公开线索反馈",
        ],
        "visible_risks": [
            "不要提前揭示足迹来源",
            "不要把隐藏房间或怪物存在直接说出",
        ],
        "pending_decisions": [
            "是否要求侦查或聆听检定",
            "成功/失败时分别给出哪些可见信息",
        ],
        "suggested_checks": ["侦查", "聆听", "灵感"],
        "scene_pressure": "门厅安静但有潮湿痕迹，适合制造不安感而不是直接推进遭遇。",
        "source_scope": ["human_authored_visible_scene", "review_focus"],
        "redaction_policy": "keeper_visible_experiment_only",
    }
    summary_path.write_text(shim.json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    request_body = {
        "role": "keeper",
        "actor_id": None,
        "state_version": 7,
        "context_fingerprint": "ctx-test",
        "allowed_proposal_kinds": ["keeper_supervised_turn_hint"],
        "sanitized_context": {"private_notes": "do not echo"},
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(summary_path),
    )

    visible_summary = shim.load_visible_summary_for_request(request_body, config)
    assert visible_summary["keeper_structured_summary"]["review_focus"] == payload["review_focus"]
    assert visible_summary["keeper_structured_field_counts"] == {
        "review_focus": 2,
        "visible_risks": 2,
        "pending_decisions": 2,
        "suggested_checks": 3,
        "scene_pressure": 1,
    }

    prompt = shim.build_upstream_payload(
        request_body,
        config,
        visible_summary=visible_summary,
    )["messages"][1]["content"]
    assert "Optional Keeper visible-summary review fields" in prompt
    assert "keeper_review_fields" in prompt
    assert "落灰书架、半掩木门和潮湿足迹" in prompt
    assert "human KP should inspect" in prompt
    assert "shape-only skeleton" in prompt
    assert "fails this smoke" in prompt
    assert "must mention at least one concrete visible element" in prompt
    assert "Keep the action kind and payload shape unchanged" in prompt
    assert "private_notes" not in prompt
    assert "do not echo" not in prompt

    stream = io.StringIO()
    shim.log_request_metadata(request_body, stream=stream, visible_summary=visible_summary)
    log_output = stream.getvalue()
    assert "keeper_structured_field_counts" in log_output
    assert "review_focus" in log_output
    assert "落灰书架" not in log_output
    assert "门厅安静" not in log_output
    assert "do not echo" not in log_output


def test_structured_keeper_visible_summary_caps_and_forbidden_markers() -> None:
    shim = _load_shim_module()
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    request_body = {"role": "keeper", "state_version": 7}

    def load(payload: dict) -> None:
        path = SUMMARY_TEST_DIR / "keeper-structured-invalid.json"
        path.write_text(shim.json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        config = shim.ShimConfig(
            host="127.0.0.1",
            port=11500,
            mode="upstream",
            upstream_url="http://127.0.0.1:8080/v1/chat/completions",
            upstream_format="openai-chat",
            model="local-test-model",
            allow_upstream_network=True,
            upstream_timeout_seconds=10.0,
            visible_summary_file=str(path),
        )
        shim.load_visible_summary_for_request(request_body, config)

    base_payload = {
        "visible_summary_version": "v0",
        "role": "keeper",
        "actor_id": None,
        "state_version": 7,
        "summary_text": "旧宅门厅潮湿阴冷，调查员正在入口处观察环境。",
        "source_scope": ["human_authored_visible_scene"],
        "redaction_policy": "keeper_visible_experiment_only",
    }

    with pytest.raises(shim.ShimError) as too_many_error:
        load({**base_payload, "review_focus": [f"检查项 {index}" for index in range(7)]})
    assert too_many_error.value.code == "visible_summary_structured_field_too_many_items"

    with pytest.raises(shim.ShimError) as too_long_error:
        load({**base_payload, "review_focus": ["很长" * 100]})
    assert too_long_error.value.code == "visible_summary_structured_item_too_long"

    with pytest.raises(shim.ShimError) as marker_error:
        load({**base_payload, "visible_risks": ["不要泄漏 secret_state_refs"]})
    assert marker_error.value.code == "visible_summary_keeper_forbidden_marker"


def test_player_visible_summary_rejects_keeper_structured_fields() -> None:
    shim = _load_shim_module()
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    path = SUMMARY_TEST_DIR / "player-with-keeper-fields.json"
    path.write_text(
        shim.json.dumps(
            {
                "visible_summary_version": "v0",
                "role": "player",
                "actor_id": "investigator-1",
                "state_version": 7,
                "summary_text": "调查员能看到门厅和落灰书架，可以先观察或询问。",
                "review_focus": ["这是 Keeper-only 结构化字段"],
                "source_scope": ["player_visible_scene"],
                "redaction_policy": "investigator_visible_projection_only",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(path),
    )

    with pytest.raises(shim.ShimError) as field_error:
        shim.load_visible_summary_for_request(
            {"role": "player", "actor_id": "investigator-1", "state_version": 7},
            config,
        )
    assert field_error.value.code == "visible_summary_player_keeper_structured_field"


def test_visible_summary_file_rejects_role_actor_fingerprint_and_player_secrets(
) -> None:
    shim = _load_shim_module()
    SUMMARY_TEST_DIR.mkdir(parents=True, exist_ok=True)
    request_body = {
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 7,
    }

    def write_summary(payload: dict) -> Path:
        path = SUMMARY_TEST_DIR / "summary.json"
        path.write_text(shim.json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    base_payload = {
        "visible_summary_version": "v0",
        "role": "player",
        "actor_id": "investigator-1",
        "state_version": 7,
        "summary_text": "调查员能看到门厅和落灰书架，可以先观察或询问。",
        "source_scope": ["player_visible_scene"],
        "redaction_policy": "investigator_visible_projection_only",
    }
    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(write_summary({**base_payload, "role": "keeper"})),
    )
    with pytest.raises(shim.ShimError) as role_error:
        shim.load_visible_summary_for_request(request_body, config)
    assert role_error.value.code == "visible_summary_role_mismatch"

    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(write_summary({**base_payload, "actor_id": "other"})),
    )
    with pytest.raises(shim.ShimError) as actor_error:
        shim.load_visible_summary_for_request(request_body, config)
    assert actor_error.value.code == "visible_summary_actor_mismatch"

    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(
            write_summary({**base_payload, "summary_fingerprint": "wrong"})
        ),
    )
    with pytest.raises(shim.ShimError) as fingerprint_error:
        shim.load_visible_summary_for_request(request_body, config)
    assert fingerprint_error.value.code == "visible_summary_fingerprint_mismatch"

    config = shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(
            write_summary(
                {
                    **base_payload,
                    "summary_text": "包含 keeper_operator_turn_snapshot 的泄漏。",
                }
            )
        ),
    )
    with pytest.raises(shim.ShimError) as marker_error:
        shim.load_visible_summary_for_request(request_body, config)
    assert marker_error.value.code == "visible_summary_player_forbidden_marker"


def test_runbook_documents_llamacpp_qwen36_baseline_and_boundaries() -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    lowered = text.lower()

    assert "--reasoning off" in text
    assert "--visible-summary-file" in text
    assert "--upstream-format openai-chat" in text
    assert "--timeout-seconds 15" in text
    assert "Qwen3.6-35B-A3B-Q4_K_M" in text
    assert "PYTHONIOENCODING" in text
    assert "review_focus" in text
    assert "visible_risks" in text
    assert "pending_decisions" in text
    assert "suggested_checks" in text
    assert "scene_pressure" in text
    assert "structured field counts" in lowered
    assert "raw_context" in text
    assert "no enqueue" in lowered
    assert "table-loop" in lowered
    assert "production `agent=local` remains disabled" in lowered


def test_visible_summary_design_documents_opt_in_boundaries() -> None:
    text = VISIBLE_SUMMARY_DESIGN.read_text(encoding="utf-8")
    lowered = text.lower()

    assert "--visible-summary-file" in text
    assert "No raw canonical state in prompt" in text
    assert "No KP-only data to player" in text
    assert "Production `agent=local` remains disabled" in text
    assert "No enqueue, approve, table-loop" in text
    assert "summary fingerprint and length" in lowered
    assert "keeper_operator_turn_snapshot" in text
    assert "secret_state_refs" in text
    assert "private_notes" in text
    assert "AI_PLAYER_SECRET_MARKER" in text


def test_visible_summary_runtime_readiness_documents_integration_boundaries() -> None:
    text = VISIBLE_SUMMARY_RUNTIME_READINESS.read_text(encoding="utf-8")
    lowered = text.lower()

    assert "AiVisibleSummaryBuilder" in text
    assert "AiVisibleSummary" in text
    assert "VisibleSummaryPolicy" in text
    assert "state_version" in text
    assert "context_fingerprint" in text
    assert "Production `agent=local` remains disabled" in text
    assert "Raw canonical state" in text
    assert "Keeper snapshot to player" in text
    assert "no enqueue/approve/table-loop" in lowered
    assert "summary fingerprint and length" in lowered
    assert "not raw summary text" in lowered
    assert "tests-first `AiVisibleSummary` contract" in text
