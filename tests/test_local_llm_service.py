from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from coc_runner.application.local_llm_service import (
    LlamaCppLocalLLMProvider,
    LocalLLMAssistantRequest,
    LocalLLMService,
    OllamaLocalLLMProvider,
    build_local_llm_generation_restriction,
)
from coc_runner.config import (
    Settings,
    get_settings,
    normalize_local_llm_provider_setting,
    resolve_ollama_model_selection,
)
from coc_runner.domain.off_limits import within_limits
from coc_runner.main import create_app


class _RecordingProvider:
    provider_kind = "openai_compatible"
    provider_name = "stub-local"
    model = "stub-model"

    def __init__(self, response_text: str) -> None:
        self.response_text = response_text
        self.called = False
        self.system_prompt = ""
        self.user_prompt = ""
        self.temperature = None
        self.max_output_tokens = None

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        self.called = True
        self.system_prompt = system_prompt
        self.user_prompt = user_prompt
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        return self.response_text


class _FailingProvider:
    provider_kind = "openai_compatible"
    provider_name = "stub-local"
    model = "stub-model"

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        raise RuntimeError("provider offline")


class _HTTPXResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


class _HTTPXErrorResponse:
    def __init__(self, *, status_code: int, payload: dict[str, object]) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)
        self.request = httpx.Request("POST", "http://127.0.0.1:11434/v1/chat/completions")

    def raise_for_status(self) -> None:
        raise httpx.HTTPStatusError(
            "mocked error",
            request=self.request,
            response=self,
        )

    def json(self) -> dict[str, object]:
        return self._payload


def _draft_request() -> LocalLLMAssistantRequest:
    return LocalLLMAssistantRequest(
        workspace_key="keeper_player_turn_draft",
        task_key="respond_to_selected_action",
        task_label="回应所选行动",
        context={"scene": "旅店账房", "source_action": {"text": "翻看旧账册"}},
    )


def test_local_llm_service_disabled_short_circuits_provider() -> None:
    provider = _RecordingProvider(
        '{"title":"t","summary":"s","draft_text":null}'
    )
    service = LocalLLMService(provider, enabled=False)

    result = service.generate_assistant(_draft_request())

    assert result.status == "disabled"
    assert provider.called is False
    assert result.assistant is None
    assert "没有开启" in str(result.error_message)


def test_local_llm_service_provider_failure_returns_unavailable() -> None:
    service = LocalLLMService(_FailingProvider(), enabled=True)

    result = service.generate_assistant(_draft_request())

    assert result.status == "unavailable"
    assert result.assistant is None
    assert "provider offline" in str(result.error_message)


def test_local_llm_service_parses_structured_json_response() -> None:
    provider = _RecordingProvider(
        """
        ```json
        {
          "title": "主持人草稿",
          "summary": "这是非权威的主持人辅助摘要。",
          "draft_text": "可先把焦点放回账房场景。"
        }
        ```
        """
    )
    service = LocalLLMService(provider, enabled=True)

    result = service.generate_assistant(_draft_request())

    assert result.status == "success"
    assert result.assistant is not None
    assert result.assistant.title == "主持人草稿"
    assert "非权威" in result.assistant.summary
    assert result.provider_name == "stub-local"
    assert result.model == "stub-model"
    assert provider.called is True
    assert "当前任务：回应所选行动" in provider.user_prompt


def test_build_local_llm_generation_restriction_for_ollama_stays_small_and_allowlisted() -> None:
    restriction = build_local_llm_generation_restriction(
        provider_kind="ollama",
        requested_temperature=0.9,
        requested_max_output_tokens=1200,
    )

    assert restriction.provider_kind == "ollama"
    assert restriction.temperature == 0.2
    assert restriction.max_output_tokens == 700


def test_build_local_llm_generation_restriction_preserves_llamacpp_kind_without_ollama_clamps() -> None:
    restriction = build_local_llm_generation_restriction(
        provider_kind="llamacpp",
        requested_temperature=0.7,
        requested_max_output_tokens=900,
    )

    assert restriction.provider_kind == "llamacpp"
    assert restriction.temperature == 0.7
    assert restriction.max_output_tokens == 900


def test_resolve_ollama_model_selection_defaults_to_qwen3_14b_and_exposes_quality_and_fallback() -> None:
    selection = resolve_ollama_model_selection("local-model")

    assert selection.selected_model == "qwen3:14b"
    assert selection.selection_reason == "default_qwen3_14b"
    assert selection.default_model == "qwen3:14b"
    assert selection.quality_model == "qwen3:30b"
    assert selection.fallback_model == "gemma3:12b"


def test_resolve_ollama_model_selection_blocks_qwen3_coder_next_as_runtime_default() -> None:
    selection = resolve_ollama_model_selection("qwen3-coder-next")

    assert selection.selected_model == "qwen3:14b"
    assert selection.selection_reason == "blocked_runtime_default"


def test_local_llm_service_ollama_restriction_clamps_generation_args() -> None:
    provider = _RecordingProvider(
        """
        {
          "title": "AI 主持人剧情支架提案",
          "summary": "这是 experimental / non-authoritative 的 AI 主持人候选叙事输出。",
          "draft_text": "可先从账房里的潮气和旧账册开场。"
        }
        """
    )
    provider.provider_kind = "ollama"
    provider.provider_name = "ollama_local"
    service = LocalLLMService(
        provider,
        enabled=True,
        temperature=0.9,
        max_output_tokens=1200,
    )

    result = service.generate_assistant(_draft_request())

    assert result.status == "success"
    assert provider.called is True
    assert provider.temperature == 0.2
    assert provider.max_output_tokens == 700


def test_local_llm_service_surfaces_missing_ollama_model_cleanly() -> None:
    provider = OllamaLocalLLMProvider(
        base_url="http://127.0.0.1:11434",
        model="qwen3:14b",
    )
    service = LocalLLMService(provider, enabled=True)

    with patch(
        "coc_runner.application.local_llm_service.httpx.post",
        return_value=_HTTPXErrorResponse(
            status_code=404,
            payload={
                "error": {
                    "message": "model 'qwen3:14b' not found",
                    "type": "not_found_error",
                }
            },
        ),
    ):
        result = service.generate_assistant(_draft_request())

    assert result.status == "unavailable"
    assert result.assistant is None
    assert "找不到这个模型" in str(result.error_message)
    assert "qwen3:14b" in str(result.error_message)


def test_local_llm_service_surfaces_timeout_cleanly() -> None:
    provider = OllamaLocalLLMProvider(
        base_url="http://127.0.0.1:11434",
        model="qwen3:14b",
    )
    service = LocalLLMService(provider, enabled=True)

    def _raise_timeout(url: str, **kwargs):  # pragma: no cover - exercised by service
        del kwargs
        raise httpx.ReadTimeout(
            "timed out",
            request=httpx.Request("POST", url),
        )

    with patch(
        "coc_runner.application.local_llm_service.httpx.post",
        side_effect=_raise_timeout,
    ):
        result = service.generate_assistant(_draft_request())

    assert result.status == "unavailable"
    assert result.assistant is None
    assert result.error_message == "模型太久没有回应。"


def test_ollama_local_llm_provider_normalizes_base_url_and_uses_chat_completions_api() -> None:
    recorded: dict[str, object] = {}

    def _fake_post(url: str, **kwargs):
        recorded["url"] = url
        recorded["headers"] = kwargs["headers"]
        recorded["json"] = kwargs["json"]
        recorded["timeout"] = kwargs["timeout"]
        return _HTTPXResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": '{"title":"t","summary":"s","draft_text":null}'
                        }
                    }
                ]
            }
        )

    provider = OllamaLocalLLMProvider(
        base_url="http://127.0.0.1:11434",
        model="qwen2.5:7b",
        timeout_seconds=12.5,
    )

    with patch("coc_runner.application.local_llm_service.httpx.post", side_effect=_fake_post):
        raw_output = provider.generate_text(
            system_prompt="system",
            user_prompt="user",
            temperature=0.2,
            max_output_tokens=512,
        )

    assert provider.provider_name == "ollama_local"
    assert provider.provider_kind == "ollama"
    assert provider.base_url == "http://127.0.0.1:11434/v1"
    assert raw_output.startswith("{")
    assert recorded["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert recorded["timeout"] == 12.5
    assert recorded["json"] == {
        "model": "qwen2.5:7b",
        "messages": [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "user"},
        ],
        "temperature": 0.2,
        "max_tokens": 512,
        "response_format": {"type": "json_object"},
        "reasoning_effort": "none",
        "presence_penalty": 0,
        "frequency_penalty": 0,
    }
    assert "Authorization" not in recorded["headers"]


def test_get_settings_reads_ollama_provider_and_output_cap_from_env() -> None:
    try:
        with patch.dict(
            os.environ,
            {
                "COC_RUNNER_LOCAL_LLM_ENABLED": "1",
                "COC_RUNNER_LOCAL_LLM_PROVIDER": "ollama",
                "COC_RUNNER_LOCAL_LLM_BASE_URL": "http://127.0.0.1:11434",
                "COC_RUNNER_LOCAL_LLM_MODEL": "qwen2.5:7b",
                "COC_RUNNER_LOCAL_LLM_TIMEOUT_SECONDS": "12.5",
                "COC_RUNNER_LOCAL_LLM_MAX_OUTPUT_TOKENS": "640",
            },
            clear=False,
        ):
            get_settings.cache_clear()
            settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.local_llm_enabled is True
    assert settings.local_llm_provider == "ollama"
    assert settings.local_llm_base_url == "http://127.0.0.1:11434"
    assert settings.local_llm_model == "qwen2.5:7b"
    assert settings.local_llm_runtime_model == "qwen2.5:7b"
    assert settings.local_llm_timeout_seconds == 12.5
    assert settings.local_llm_max_output_tokens == 640


def test_get_settings_normalizes_llamacpp_provider_alias_from_env() -> None:
    try:
        with patch.dict(
            os.environ,
            {
                "COC_RUNNER_LOCAL_LLM_ENABLED": "1",
                "COC_RUNNER_LOCAL_LLM_PROVIDER": "llama.cpp",
                "COC_RUNNER_LOCAL_LLM_BASE_URL": "http://127.0.0.1:8080/v1",
                "COC_RUNNER_LOCAL_LLM_MODEL": "qwen3-14b-q4_k_m.gguf",
            },
            clear=False,
        ):
            get_settings.cache_clear()
            settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.local_llm_enabled is True
    assert settings.local_llm_provider == "llamacpp"
    assert settings.local_llm_base_url == "http://127.0.0.1:8080/v1"
    assert settings.local_llm_runtime_model == "qwen3-14b-q4_k_m.gguf"


def test_normalize_local_llm_provider_setting_accepts_llama_cpp_aliases() -> None:
    assert normalize_local_llm_provider_setting("llama.cpp") == "llamacpp"
    assert normalize_local_llm_provider_setting("llama_cpp") == "llamacpp"
    assert normalize_local_llm_provider_setting("llamacpp") == "llamacpp"


def test_create_app_builds_ollama_local_llm_service_from_settings() -> None:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"ollama_local_llm_service_{uuid4().hex}"
    run_dir.mkdir()
    db_path = run_dir / "ollama-app.db"
    try:
        app = create_app(
            Settings(
                db_url=f"sqlite:///{db_path.as_posix()}",
                local_llm_enabled=True,
                local_llm_provider="ollama",
                local_llm_base_url="http://127.0.0.1:11434",
                local_llm_model="local-model",
                local_llm_max_output_tokens=1200,
            )
        )

        with TestClient(app):
            service = app.state.local_llm_service

        assert isinstance(service.provider, OllamaLocalLLMProvider)
        assert service.provider.base_url == "http://127.0.0.1:11434/v1"
        assert service.provider.model == "qwen3:14b"
        assert service.max_output_tokens == 700
        assert service.generation_restriction.provider_kind == "ollama"
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_create_app_builds_llamacpp_local_llm_service_without_promoting_it_to_ollama_path() -> None:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"llamacpp_local_llm_service_{uuid4().hex}"
    run_dir.mkdir()
    db_path = run_dir / "llamacpp-app.db"
    try:
        app = create_app(
            Settings(
                db_url=f"sqlite:///{db_path.as_posix()}",
                local_llm_enabled=True,
                local_llm_provider="llama.cpp",
                local_llm_base_url="http://127.0.0.1:8080/v1",
                local_llm_model="qwen3-14b-q4_k_m.gguf",
                local_llm_max_output_tokens=1200,
            )
        )

        with TestClient(app):
            service = app.state.local_llm_service

        assert isinstance(service.provider, LlamaCppLocalLLMProvider)
        assert service.provider.base_url == "http://127.0.0.1:8080/v1"
        assert service.provider.model == "qwen3-14b-q4_k_m.gguf"
        assert service.max_output_tokens == 1200
        assert service.generation_restriction.provider_kind == "llamacpp"
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


@pytest.mark.parametrize(("error", "again"), [("prediction aborted, token repeat limit reached", True), ("out of memory", False)])
def test_a_model_caught_in_one_word_may_be_asked_again(monkeypatch: pytest.MonkeyPatch, error: str, again: bool) -> None:
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _HTTPXErrorResponse(status_code=500, payload={"error": error}))
    service = LocalLLMService(OllamaLocalLLMProvider(base_url="http://127.0.0.1:11434", model="any"), enabled=True)
    result = service.generate_assistant(_draft_request())
    assert result.status == "unavailable" and result.unusable is again
    assert ("再试一次" in str(result.error_message)) is again


def test_no_model_writes_anything_sexual_about_somebody_under_age() -> None:
    answer = '{"results": {"林舟": "门开了。那个十六岁的女孩赤裸着走出来。风很冷。"}, "after": "远处有钟声。"}'
    assert json.loads(within_limits(answer)) == {"results": {"林舟": "门开了。风很冷。"}, "after": "远处有钟声。"}
    for fine in ("学生们在走廊里说话。", "墙上的油画里有个赤裸的巨人。", "他 45 岁，和妻子的性关系早就冷淡了。", "三十六岁的她赤裸着手臂推开门。"):
        assert within_limits(fine) == fine
    provider = _RecordingProvider("{}")
    LocalLLMService(provider, enabled=True).generate_assistant(_draft_request())
    assert "未满十八岁" in provider.system_prompt.splitlines()[-1]
