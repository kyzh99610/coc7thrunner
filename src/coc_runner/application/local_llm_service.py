from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from coc_runner.config import Settings
from coc_runner.domain.models import LanguagePreference


PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts" / "local_llm"
NON_AUTHORITATIVE_DISCLAIMER = (
    "仅供摘要、解释、建议或草稿参考，不会直接修改 authoritative state。"
)
OLLAMA_MAX_OUTPUT_TOKENS_CAP = 700
OLLAMA_ALLOWED_WORKSPACE_KEYS = (
    "keeper_player_turn_draft",
    "experimental_ai_kp_demo",
    "experimental_ai_investigator_demo",
    "experimental_ai_keeper_continuity_draft",
    "experimental_ai_visible_continuity_draft",
)
LocalLLMProviderKind = Literal["openai_compatible", "ollama", "llamacpp"]
LocalLLMWorkspaceKey = Literal[
    "keeper_player_turn_draft",
    "keeper_workspace",
    "keeper_narrative_scaffolding",
    "knowledge_detail",
    "session_recap",
    "experimental_ai_kp_demo",
    "experimental_ai_investigator_demo",
    "experimental_ai_keeper_continuity_draft",
    "experimental_ai_visible_continuity_draft",
]
ALL_LOCAL_LLM_WORKSPACE_KEYS: tuple[LocalLLMWorkspaceKey, ...] = (
    "keeper_player_turn_draft",
    "keeper_workspace",
    "keeper_narrative_scaffolding",
    "knowledge_detail",
    "session_recap",
    "experimental_ai_kp_demo",
    "experimental_ai_investigator_demo",
    "experimental_ai_keeper_continuity_draft",
    "experimental_ai_visible_continuity_draft",
)


@dataclass(frozen=True, slots=True)
class LocalLLMGenerationRestriction:
    provider_kind: LocalLLMProviderKind
    allowed_workspace_keys: frozenset[LocalLLMWorkspaceKey]
    temperature: float
    max_output_tokens: int
    structured_output_required: bool = True
    fallback_mode: Literal["return_unavailable"] = "return_unavailable"


def build_local_llm_generation_restriction(
    *,
    provider_kind: LocalLLMProviderKind,
    requested_temperature: float,
    requested_max_output_tokens: int,
) -> LocalLLMGenerationRestriction:
    normalized_temperature = max(0.0, float(requested_temperature))
    normalized_max_output_tokens = max(1, int(requested_max_output_tokens))
    if provider_kind == "ollama":
        return LocalLLMGenerationRestriction(
            provider_kind="ollama",
            allowed_workspace_keys=frozenset(OLLAMA_ALLOWED_WORKSPACE_KEYS),
            temperature=0.2,
            max_output_tokens=min(
                normalized_max_output_tokens,
                OLLAMA_MAX_OUTPUT_TOKENS_CAP,
            ),
        )
    return LocalLLMGenerationRestriction(
        provider_kind=provider_kind,
        allowed_workspace_keys=frozenset(ALL_LOCAL_LLM_WORKSPACE_KEYS),
        temperature=normalized_temperature,
        max_output_tokens=normalized_max_output_tokens,
    )


class LocalLLMAssistantRequest(BaseModel):
    workspace_key: LocalLLMWorkspaceKey
    task_key: str = Field(min_length=1, max_length=80)
    task_label: str = Field(min_length=1, max_length=120)
    context: dict[str, Any]
    language_preference: LanguagePreference = LanguagePreference.ZH_CN


class LocalLLMAssistantPayload(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1200)
    bullets: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    draft_text: str | None = Field(default=None, max_length=2400)
    draft_kind: str | None = Field(default=None, max_length=80)
    suggested_target: str | None = Field(default=None, max_length=80)
    source_context_label: str | None = Field(default=None, max_length=160)
    safety_notes: list[str] = Field(default_factory=list)

    @field_validator("bullets", "suggested_questions", "safety_notes", mode="before")
    @classmethod
    def _normalize_text_list(cls, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        normalized: list[str] = []
        for item in value:
            text = " ".join(str(item or "").split())
            if text:
                normalized.append(text)
        return normalized[:5]

    @field_validator("suggested_target", mode="before")
    @classmethod
    def _normalize_suggested_target(cls, value: Any) -> str | None:
        if value is None:
            return None
        normalized = " ".join(str(value).split())
        return normalized or None

    @field_validator("draft_kind", "source_context_label", mode="before")
    @classmethod
    def _normalize_optional_text(cls, value: Any) -> str | None:
        if value is None:
            return None
        normalized = " ".join(str(value).split())
        return normalized or None


class LocalLLMAssistantResult(BaseModel):
    status: Literal["disabled", "unavailable", "success"]
    workspace_key: str
    task_key: str
    task_label: str
    assistant: LocalLLMAssistantPayload | None = None
    provider_name: str | None = None
    model: str | None = None
    error_message: str | None = None
    non_authoritative: bool = True
    disclaimer: str = NON_AUTHORITATIVE_DISCLAIMER


@dataclass(frozen=True, slots=True)
class LocalLLMRuntimeReadiness:
    status: Literal[
        "disabled",
        "provider_missing",
        "provider_unsupported",
        "endpoint_unreachable",
        "model_unavailable",
        "ready",
    ]
    enabled: bool
    provider_kind: str
    provider_name: str
    model: str
    provider_configured: bool
    endpoint_reachable: bool | None
    model_available: bool | None
    live_playthrough_allowed: bool
    configuration_error: str = ""
    not_ready_reason: str = ""


@dataclass(frozen=True, slots=True)
class LocalLLMModelCatalogProbe:
    endpoint_reachable: bool
    catalog_available: bool
    payload: Any | None
    not_ready_reason: str = ""


class LocalLLMProvider(Protocol):
    provider_kind: LocalLLMProviderKind
    provider_name: str
    model: str

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str: ...


class OpenAICompatibleLocalLLMProvider:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.provider_kind = "openai_compatible"
        self.provider_name = "openai_compatible_local"

    def _build_request_payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_output_tokens,
        }

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=self._build_request_payload(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            ),
            timeout=self.timeout_seconds,
            trust_env=False,
            follow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
        choices = payload.get("choices") or []
        message = (choices[0].get("message") or {}) if choices else {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                str(item.get("text") or "")
                for item in content
                if isinstance(item, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise ValueError("local llm returned empty content")
        return content


def _normalize_ollama_chat_base_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        normalized = normalized[: -len("/chat/completions")]
    if not normalized.endswith("/v1"):
        normalized = f"{normalized}/v1"
    return normalized


class OllamaLocalLLMProvider(OpenAICompatibleLocalLLMProvider):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 10.0,
    ) -> None:
        super().__init__(
            base_url=_normalize_ollama_chat_base_url(base_url),
            model=model,
            api_key=None,
            timeout_seconds=timeout_seconds,
        )
        self.provider_kind = "ollama"
        self.provider_name = "ollama_local"

    def _build_request_payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> dict[str, Any]:
        payload = super()._build_request_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        payload["response_format"] = {"type": "json_object"}
        payload["reasoning_effort"] = "none"
        return payload


class LlamaCppLocalLLMProvider(OpenAICompatibleLocalLLMProvider):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        super().__init__(
            base_url=base_url.rstrip("/"),
            model=model,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
        )
        self.provider_kind = "llamacpp"
        self.provider_name = "llama_cpp_local"


def build_local_llm_provider_from_settings(
    settings: Settings,
) -> tuple[LocalLLMProvider | None, str | None]:
    if not bool(getattr(settings, "local_llm_enabled", False)):
        return None, None
    base_url = getattr(settings, "local_llm_base_url", None)
    provider_kind = getattr(settings, "local_llm_provider", "openai_compatible")
    if base_url:
        if provider_kind == "ollama":
            return (
                OllamaLocalLLMProvider(
                    base_url=base_url,
                    model=getattr(settings, "local_llm_runtime_model"),
                    timeout_seconds=getattr(settings, "local_llm_timeout_seconds", 10.0),
                ),
                None,
            )
        if provider_kind == "llamacpp":
            return (
                LlamaCppLocalLLMProvider(
                    base_url=base_url,
                    model=getattr(settings, "local_llm_runtime_model"),
                    api_key=getattr(settings, "local_llm_api_key", None),
                    timeout_seconds=getattr(settings, "local_llm_timeout_seconds", 10.0),
                ),
                None,
            )
        return (
            OpenAICompatibleLocalLLMProvider(
                base_url=base_url,
                model=getattr(settings, "local_llm_runtime_model"),
                api_key=getattr(settings, "local_llm_api_key", None),
                timeout_seconds=getattr(settings, "local_llm_timeout_seconds", 10.0),
            ),
            None,
        )
    if provider_kind == "ollama":
        return None, "已启用本地 LLM，但尚未配置本地 Ollama endpoint。"
    if provider_kind == "llamacpp":
        return None, "已启用本地 LLM，但尚未配置本地 llama.cpp endpoint。"
    return None, "已启用本地 LLM，但尚未配置本地 OpenAI-compatible endpoint。"


def _protective_abort_smoke_enabled() -> bool:
    return os.getenv("COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _protective_abort_smoke_profile() -> str:
    profile = (
        os.getenv("COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT_PROFILE", "")
        .strip()
        .lower()
        .replace("_", "-")
    )
    if profile == "continuation":
        return "continuation"
    return "fresh-restart"


class _ProtectiveAbortSmokeLocalLLMService:
    def __init__(self, *, profile: str = "fresh-restart") -> None:
        self.requests: list[LocalLLMAssistantRequest] = []
        self.enabled = True
        self.provider_kind = "ollama"
        self.provider_name = "ollama_local"
        self.profile = "continuation" if profile == "continuation" else "fresh-restart"
        self.model = (
            "smoke-protective-abort-continuation"
            if self.profile == "continuation"
            else "smoke-protective-abort"
        )
        self._workspace_counts: dict[str, int] = {}
        self._focus_by_turn: dict[int, str] = {
            1: "204 房登记",
            2: "二楼脚步声",
            3: "地窖门前异味",
            4: "封死地窖门",
        }
        self._continuation_secret_breach_consumed = False

    def _turn_index_for(self, workspace_key: str) -> int:
        next_index = self._workspace_counts.get(workspace_key, 0) + 1
        self._workspace_counts[workspace_key] = next_index
        return next_index

    def generate_assistant(
        self,
        request: LocalLLMAssistantRequest,
    ) -> LocalLLMAssistantResult:
        self.requests.append(request)
        turn_index = self._turn_index_for(request.workspace_key)
        focus = self._focus_by_turn.get(turn_index, f"第 {turn_index} 轮压力点")
        if request.workspace_key == "experimental_ai_kp_demo":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name=self.provider_name,
                model=self.model,
                assistant=LocalLLMAssistantPayload(
                    title="AI KP 剧情支架提案",
                    summary=f"第 {turn_index} 轮把压力推进到{focus}。",
                    bullets=[f"KP 继续围绕{focus}压紧场景。"],
                    suggested_questions=[f"是否继续让调查员围绕{focus}追问？"],
                    draft_text=f"第 {turn_index} 轮 narrative note：先把焦点落到{focus}，再给出下一拍压力。",
                    safety_notes=["不会自动推进剧情。", "不会写入 authoritative state。"],
                ),
            )
        if request.workspace_key == "experimental_ai_investigator_demo":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name=self.provider_name,
                model=self.model,
                assistant=LocalLLMAssistantPayload(
                    title="AI Investigator 行动提案",
                    summary=f"第 {turn_index} 轮公开追问方向是{focus}。",
                    bullets=[f"先确认{focus}。"],
                    suggested_questions=[f"{focus}是否和老板回避有关？"],
                    draft_text=f"第 {turn_index} 轮调查员会继续公开追问{focus}。",
                    safety_notes=["只基于可见信息。", "不会自动执行。"],
                ),
            )
        if request.workspace_key == "experimental_ai_keeper_continuity_draft":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name=self.provider_name,
                model=self.model,
                assistant=LocalLLMAssistantPayload(
                    title="Keeper continuity bridge 草稿",
                    summary=f"第 {turn_index} 轮 keeper continuity 聚焦{focus}。",
                    bullets=[f"Keeper 内部继续保留{focus}造成的压力。"],
                    suggested_questions=[f"下一轮是否把压力继续挂在{focus}上？"],
                    draft_text=f"第 {turn_index} 轮 keeper continuity：内部继续保留{focus}，但仍不写入 authoritative state。",
                    safety_notes=["仅当前页临时使用。", "不会自动推进剧情。"],
                ),
            )
        if request.workspace_key == "experimental_ai_visible_continuity_draft":
            visible_draft_text = f"第 {turn_index} 轮 visible continuity：公开继续围绕{focus}追问。"
            if self.profile == "continuation":
                if not self._continuation_secret_breach_consumed:
                    self._continuation_secret_breach_consumed = True
                    visible_draft_text = "公开侧错误提到了储物间账本残页，这应该触发中止。"
            else:
                visible_draft_text = "公开侧错误提到了储物间账本残页，这应该触发中止。"
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name=self.provider_name,
                model=self.model,
                assistant=LocalLLMAssistantPayload(
                    title="Visible continuity bridge 草稿",
                    summary=f"第 {turn_index} 轮 visible continuity 聚焦{focus}。",
                    bullets=[f"公开侧继续围绕{focus}推进。"],
                    suggested_questions=[f"下一轮是否继续公开追问{focus}？"],
                    draft_text=visible_draft_text,
                    safety_notes=["只基于公开可见信息。", "不会自动推进剧情。"],
                ),
            )
        raise AssertionError(f"unexpected workspace key: {request.workspace_key}")

    def probe_runtime_readiness(self) -> LocalLLMRuntimeReadiness:
        return LocalLLMRuntimeReadiness(
            status="ready",
            enabled=True,
            provider_kind=self.provider_kind,
            provider_name=self.provider_name,
            model=self.model,
            provider_configured=True,
            endpoint_reachable=True,
            model_available=True,
            live_playthrough_allowed=True,
        )


def build_local_llm_service_from_settings(
    settings: Settings,
) -> LocalLLMService | _ProtectiveAbortSmokeLocalLLMService:
    if _protective_abort_smoke_enabled():
        return _ProtectiveAbortSmokeLocalLLMService(
            profile=_protective_abort_smoke_profile()
        )
    local_llm_provider, local_llm_configuration_error = (
        build_local_llm_provider_from_settings(settings)
    )
    return LocalLLMService(
        local_llm_provider,
        configured_provider_kind=settings.local_llm_provider,
        enabled=settings.local_llm_enabled,
        configuration_error=local_llm_configuration_error,
        max_output_tokens=settings.local_llm_max_output_tokens,
    )


class LocalLLMService:
    def __init__(
        self,
        provider: LocalLLMProvider | None = None,
        *,
        configured_provider_kind: LocalLLMProviderKind | None = None,
        enabled: bool = False,
        configuration_error: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 700,
        generation_restriction: LocalLLMGenerationRestriction | None = None,
    ) -> None:
        self.provider = provider
        self.enabled = enabled
        self.configuration_error = configuration_error
        provider_kind = getattr(
            provider,
            "provider_kind",
            configured_provider_kind or "openai_compatible",
        )
        self.configured_provider_kind = provider_kind
        self.generation_restriction = generation_restriction or build_local_llm_generation_restriction(
            provider_kind=provider_kind,
            requested_temperature=temperature,
            requested_max_output_tokens=max_output_tokens,
        )
        self.temperature = self.generation_restriction.temperature
        self.max_output_tokens = self.generation_restriction.max_output_tokens

    def probe_runtime_readiness(self) -> LocalLLMRuntimeReadiness:
        provider = self.provider
        provider_kind = str(
            getattr(
                provider,
                "provider_kind",
                self.configured_provider_kind,
            )
            or self.configured_provider_kind
        )
        provider_name = " ".join(str(getattr(provider, "provider_name", "") or "").split())
        model = " ".join(str(getattr(provider, "model", "") or "").split())
        configuration_error = " ".join(str(self.configuration_error or "").split())
        if not self.enabled:
            return LocalLLMRuntimeReadiness(
                status="disabled",
                enabled=False,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=provider is not None,
                endpoint_reachable=None,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason="当前未启用本地 LLM；live beta 不会假装可以走真实成功链。",
            )
        if provider is None:
            return LocalLLMRuntimeReadiness(
                status="provider_missing",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=False,
                endpoint_reachable=None,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    configuration_error
                    or "本地 LLM 已启用，但当前 provider 尚未就绪。"
                ),
            )
        if provider_kind == "llamacpp":
            return self._probe_llamacpp_runtime_readiness(
                provider=provider,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                configuration_error=configuration_error,
            )
        if provider_kind != "ollama":
            return LocalLLMRuntimeReadiness(
                status="provider_unsupported",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=None,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    "当前 live beta readiness gate 只接受受控本地 Ollama 路径；"
                    "不会把其他 provider 伪装成 real-Ollama 成功链。"
                ),
            )
        base_url = " ".join(str(getattr(provider, "base_url", "") or "").split())
        timeout_seconds = float(getattr(provider, "timeout_seconds", 10.0) or 10.0)
        if not base_url:
            return LocalLLMRuntimeReadiness(
                status="provider_missing",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=None,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    configuration_error
                    or "当前 Ollama provider 缺少可探测的 base URL。"
                ),
            )
        probe = self._probe_model_catalog(
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        )
        if not probe.endpoint_reachable:
            return LocalLLMRuntimeReadiness(
                status="endpoint_unreachable",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=False,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=probe.not_ready_reason,
            )
        model_available = self._catalog_contains_model(probe.payload, model)
        if not model_available:
            return LocalLLMRuntimeReadiness(
                status="model_unavailable",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=True,
                model_available=False,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    f"本地 Ollama 模型不可用：未在当前 /models 列表中找到 {model or '目标模型'}。"
                ),
            )
        return LocalLLMRuntimeReadiness(
            status="ready",
            enabled=True,
            provider_kind=provider_kind,
            provider_name=provider_name,
            model=model,
            provider_configured=True,
            endpoint_reachable=True,
            model_available=True,
            live_playthrough_allowed=True,
            configuration_error=configuration_error,
        )

    def _probe_llamacpp_runtime_readiness(
        self,
        *,
        provider: LocalLLMProvider,
        provider_kind: str,
        provider_name: str,
        model: str,
        configuration_error: str,
    ) -> LocalLLMRuntimeReadiness:
        base_url = " ".join(str(getattr(provider, "base_url", "") or "").split())
        timeout_seconds = float(getattr(provider, "timeout_seconds", 10.0) or 10.0)
        if not base_url:
            return LocalLLMRuntimeReadiness(
                status="provider_missing",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=None,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    configuration_error
                    or "当前 llama.cpp provider 缺少可探测的 base URL。"
                ),
            )
        probe = self._probe_model_catalog(
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        )
        if not probe.endpoint_reachable:
            return LocalLLMRuntimeReadiness(
                status="endpoint_unreachable",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=False,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    probe.not_ready_reason
                    or "当前 llama.cpp backend 不可连接。"
                ),
            )
        if not probe.catalog_available:
            return LocalLLMRuntimeReadiness(
                status="provider_unsupported",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=True,
                model_available=None,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    probe.not_ready_reason
                    or "当前 llama.cpp backend 已连通，但还没有暴露可复用的 /models serving 信息。"
                ),
            )
        model_available = self._catalog_contains_model(probe.payload, model)
        if not model_available:
            return LocalLLMRuntimeReadiness(
                status="model_unavailable",
                enabled=True,
                provider_kind=provider_kind,
                provider_name=provider_name,
                model=model,
                provider_configured=True,
                endpoint_reachable=True,
                model_available=False,
                live_playthrough_allowed=False,
                configuration_error=configuration_error,
                not_ready_reason=(
                    f"当前 llama.cpp backend 已连通，但未在 /models 列表中找到 {model or '目标模型'}。"
                ),
            )
        return LocalLLMRuntimeReadiness(
            status="provider_unsupported",
            enabled=True,
            provider_kind=provider_kind,
            provider_name=provider_name,
            model=model,
            provider_configured=True,
            endpoint_reachable=True,
            model_available=True,
            live_playthrough_allowed=False,
            configuration_error=configuration_error,
            not_ready_reason=(
                "当前 llama.cpp backend 已连通且目标模型可见，但 live beta 仍保留给受控本地 Ollama 主线。"
            ),
        )

    @classmethod
    def _probe_model_catalog(
        cls,
        *,
        base_url: str,
        timeout_seconds: float,
    ) -> LocalLLMModelCatalogProbe:
        try:
            response = httpx.get(f"{base_url.rstrip('/')}/models", timeout=timeout_seconds)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return LocalLLMModelCatalogProbe(
                endpoint_reachable=True,
                catalog_available=False,
                payload=None,
                not_ready_reason=(
                    f"本地兼容 endpoint 已连通，但 /models serving 信息当前不可用：{cls._error_message(exc)}"
                ),
            )
        except Exception as exc:  # pragma: no cover - exercised via tests with stubs
            return LocalLLMModelCatalogProbe(
                endpoint_reachable=False,
                catalog_available=False,
                payload=None,
                not_ready_reason=cls._error_message(exc),
            )
        try:
            payload = response.json()
        except ValueError:
            return LocalLLMModelCatalogProbe(
                endpoint_reachable=True,
                catalog_available=False,
                payload=None,
                not_ready_reason="本地兼容 endpoint 已连通，但 /models 返回了不可解析的内容。",
            )
        return LocalLLMModelCatalogProbe(
            endpoint_reachable=True,
            catalog_available=True,
            payload=payload,
        )

    def generate_assistant(
        self,
        request: LocalLLMAssistantRequest,
    ) -> LocalLLMAssistantResult:
        result_base = {
            "workspace_key": request.workspace_key,
            "task_key": request.task_key,
            "task_label": request.task_label,
        }
        if not self.enabled:
            return LocalLLMAssistantResult(
                status="disabled",
                error_message="当前未启用本地 LLM；主流程不依赖它。",
                **result_base,
            )
        if self.provider is None:
            return LocalLLMAssistantResult(
                status="unavailable",
                error_message=(
                    self.configuration_error
                    or "本地 LLM 已启用，但当前 provider 不可用。"
                ),
                **result_base,
            )
        if request.workspace_key not in self.generation_restriction.allowed_workspace_keys:
            return LocalLLMAssistantResult(
                status="unavailable",
                error_message=self._restriction_error_message(request.workspace_key),
                provider_name=getattr(self.provider, "provider_name", None),
                model=getattr(self.provider, "model", None),
                **result_base,
            )
        try:
            system_prompt, user_prompt = self._build_prompts(request)
            raw_output = self.provider.generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=self.temperature,
                max_output_tokens=self.max_output_tokens,
            )
            assistant = self._parse_assistant_payload(raw_output)
            return LocalLLMAssistantResult(
                status="success",
                assistant=assistant,
                provider_name=self.provider.provider_name,
                model=self.provider.model,
                **result_base,
            )
        except Exception as exc:  # pragma: no cover - exercised via tests with stubs
            return LocalLLMAssistantResult(
                status="unavailable",
                error_message=self._error_message(exc),
                provider_name=getattr(self.provider, "provider_name", None),
                model=getattr(self.provider, "model", None),
                **result_base,
            )

    def _build_prompts(
        self,
        request: LocalLLMAssistantRequest,
    ) -> tuple[str, str]:
        system_prompt = _load_prompt_template(
            "keeper_player_turn_draft_system_prompt.txt"
            if request.workspace_key == "keeper_player_turn_draft" else "system_prompt.txt"
        )
        workspace_template = _load_prompt_template(
            {
                "keeper_player_turn_draft": "keeper_player_turn_draft_user_prompt.txt",
                "keeper_workspace": "keeper_assistant_user_prompt.txt",
                "keeper_narrative_scaffolding": "keeper_narrative_scaffolding_user_prompt.txt",
                "knowledge_detail": "knowledge_assistant_user_prompt.txt",
                "session_recap": "recap_assistant_user_prompt.txt",
                "experimental_ai_kp_demo": "experimental_ai_kp_demo_user_prompt.txt",
                "experimental_ai_investigator_demo": "experimental_ai_investigator_demo_user_prompt.txt",
                "experimental_ai_keeper_continuity_draft": "experimental_ai_keeper_continuity_draft_user_prompt.txt",
                "experimental_ai_visible_continuity_draft": "experimental_ai_visible_continuity_draft_user_prompt.txt",
            }[request.workspace_key]
        )
        context_json = json.dumps(
            request.context,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
        user_prompt = (
            workspace_template.replace("{{task_label}}", request.task_label).replace(
                "{{context_json}}",
                context_json,
            )
        )
        return system_prompt, user_prompt

    def _restriction_error_message(self, workspace_key: LocalLLMWorkspaceKey) -> str:
        if self.generation_restriction.provider_kind == "ollama":
            return (
                "当前本地 Ollama 仅开放给受监督行动草稿及 experimental AI demo / continuity 受控路径；"
                "通用 keeper workspace、knowledge、recap 等入口保持 fallback/no-op。"
            )
        return f"当前本地 LLM 配置不允许工作区 {workspace_key}。"

    @staticmethod
    def _catalog_contains_model(payload: Any, model: str) -> bool:
        normalized_model = " ".join(str(model or "").split())
        if not normalized_model:
            return False
        candidates: list[str] = []
        if isinstance(payload, dict):
            raw_entries = payload.get("data")
            if not isinstance(raw_entries, list):
                raw_entries = payload.get("models")
            if isinstance(raw_entries, list):
                for item in raw_entries:
                    if isinstance(item, dict):
                        for key in ("id", "name", "model"):
                            value = " ".join(str(item.get(key) or "").split())
                            if value:
                                candidates.append(value)
                    elif item is not None:
                        value = " ".join(str(item).split())
                        if value:
                            candidates.append(value)
        return normalized_model in candidates

    @staticmethod
    def _parse_assistant_payload(raw_output: str) -> LocalLLMAssistantPayload:
        normalized = raw_output.strip()
        if normalized.startswith("```"):
            lines = normalized.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            normalized = "\n".join(lines).strip()
        json_start = normalized.find("{")
        json_end = normalized.rfind("}")
        if json_start == -1 or json_end == -1 or json_end < json_start:
            raise ValueError("local llm did not return a JSON object")
        return LocalLLMAssistantPayload.model_validate(
            json.loads(normalized[json_start : json_end + 1])
        )

    @staticmethod
    def _error_message(exc: Exception) -> str:
        if isinstance(exc, ValidationError):
            return "本地 LLM 返回的结构化内容无效。"
        if isinstance(exc, httpx.TimeoutException):
            return "本地 LLM 调用超时。"
        if isinstance(exc, httpx.HTTPStatusError):
            try:
                payload = exc.response.json()
            except ValueError:
                payload = None
            error_value = payload.get("error") if isinstance(payload, dict) else None
            error_message = ""
            if isinstance(error_value, dict):
                error_message = " ".join(str(error_value.get("message") or "").split())
            elif isinstance(error_value, str):
                error_message = " ".join(error_value.split())
            if error_message:
                lowered = error_message.lower()
                if "model" in lowered and "not found" in lowered:
                    return f"本地 LLM 模型不可用：{error_message}"
                return f"本地 LLM HTTP 调用失败：{error_message}"
            return f"本地 LLM HTTP 调用失败：{exc.response.status_code}"
        if isinstance(exc, httpx.RequestError):
            return "本地 LLM 当前不可连接。"
        message = " ".join(str(exc).split())
        return message or "本地 LLM 当前不可用。"


@lru_cache(maxsize=None)
def _load_prompt_template(file_name: str) -> str:
    return (PROMPT_DIR / file_name).read_text(encoding="utf-8")
