from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import copy
import json
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, SerializeAsAny, ValidationError

from coc_runner.config import Settings
from coc_runner.domain.models import LanguagePreference
from coc_runner.domain.off_limits import within_limits
from coc_runner.toolbox.asking import Answer, CannotUseTools, ask
from coc_runner.toolbox.tool import Chair, Rules


PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts" / "local_llm"
NON_AUTHORITATIVE_DISCLAIMER = (
    "只是草稿，要你改过、同意后才会用上。"
)
OLLAMA_MAX_OUTPUT_TOKENS_CAP = 700
LocalLLMProviderKind = Literal["openai_compatible", "ollama", "llamacpp"]
LocalLLMWorkspaceKey = Literal[
    "keeper_player_turn_draft", "npc_reply", "table_ideas", "dnd_ideas", "dnd_reply", "auto_player", "auto_ruling", "auto_telling", "auto_answer",
    "dnd_player", "dnd_ruling", "dnd_telling", "dnd_round", "dnd_answer", "steady", "steady_pair",
    "scenario_part", "scenario_story", "scenario_places", "scenario_people", "scenario_views", "scenario_clues", "scenario_endings",
    "adventure_part", "adventure_places", "adventure_story", "adventure_views", "adventure_finds", "adventure_foes", "adventure_endings", "people_talk",
]
ALWAYS = "always_system_prompt.txt"  # Said to every model along with its task.
PROMPT_FILES = {
    "keeper_player_turn_draft": (
        "keeper_player_turn_draft_system_prompt.txt",
        "keeper_player_turn_draft_user_prompt.txt",
    ),
    "npc_reply": ("npc_reply_system_prompt.txt", "npc_reply_user_prompt.txt"),
    "table_ideas": ("table_ideas_system_prompt.txt", "table_ideas_user_prompt.txt"),
    "dnd_ideas": ("dnd_ideas_system_prompt.txt", "dnd_ideas_user_prompt.txt"),
    "dnd_reply": ("dnd_reply_system_prompt.txt", "dnd_reply_user_prompt.txt"),
    "auto_player": ("auto_player_system_prompt.txt", "auto_player_user_prompt.txt"),
    "auto_ruling": ("auto_ruling_system_prompt.txt", "auto_ruling_user_prompt.txt"),
    "auto_telling": ("auto_telling_system_prompt.txt", "auto_telling_user_prompt.txt"),
    "auto_answer": ("auto_answer_system_prompt.txt", "auto_answer_user_prompt.txt"),
    "dnd_player": ("dnd_player_system_prompt.txt", "dnd_player_user_prompt.txt"),
    "dnd_ruling": ("dnd_ruling_system_prompt.txt", "dnd_ruling_user_prompt.txt"),
    "dnd_telling": ("dnd_telling_system_prompt.txt", "dnd_telling_user_prompt.txt"),
    "dnd_round": ("dnd_round_system_prompt.txt", "dnd_round_user_prompt.txt"),
    "dnd_answer": ("dnd_answer_system_prompt.txt", "dnd_answer_user_prompt.txt"),
    "steady": ("steady_system_prompt.txt", "steady_user_prompt.txt"),
    "steady_pair": ("steady_pair_system_prompt.txt", "steady_pair_user_prompt.txt"),
    **{key: (f"{key}_system_prompt.txt", f"{key}_user_prompt.txt") for key in (
        *(f"scenario_{step}" for step in ("part", "story", "places", "people", "views", "clues", "endings")),
        *(f"adventure_{step}" for step in ("part", "places", "story", "views", "finds", "foes", "endings")), "people_talk")},
}


@dataclass(frozen=True, slots=True)
class LocalLLMGenerationRestriction:
    provider_kind: LocalLLMProviderKind
    temperature: float
    max_output_tokens: int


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
            temperature=0.2,
            max_output_tokens=min(
                normalized_max_output_tokens,
                OLLAMA_MAX_OUTPUT_TOKENS_CAP,
            ),
        )
    return LocalLLMGenerationRestriction(
        provider_kind=provider_kind,
        temperature=normalized_temperature,
        max_output_tokens=normalized_max_output_tokens,
    )


class LocalLLMAssistantRequest(BaseModel):
    workspace_key: LocalLLMWorkspaceKey
    task_key: str = Field(min_length=1, max_length=80)
    task_label: str = Field(min_length=1, max_length=120)
    context: dict[str, Any]
    language_preference: LanguagePreference = LanguagePreference.ZH_CN
    # The exact shape of the answer, so that a model can only pick from what is allowed right now.
    answer_schema: dict[str, Any] | None = None
    temperature: float | None = Field(default=None, ge=0, le=1)
    max_output_tokens: int | None = Field(default=None, ge=1, le=2000)


class LocalLLMAssistantPayload(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1200)
    draft_text: str | None = Field(default=None, max_length=2400)


class NpcReplyPayload(BaseModel):
    manner: str = Field(default="", max_length=200)
    line: str = Field(min_length=1, max_length=400)
    holding_back: str = Field(default="", max_length=300)


class TableIdea(BaseModel):
    happens: str = Field(min_length=1, max_length=400)
    leads_to: str = Field(default="", max_length=120)
    roll: str = Field(default="", max_length=200)


class TableIdeasPayload(BaseModel):
    ideas: list[TableIdea] = Field(min_length=1, max_length=4)


class LocalTurnDraftUnavailable(ValueError):
    pass


class LocalLLMAssistantResult(BaseModel):
    status: Literal["disabled", "unavailable", "success"]
    workspace_key: str
    task_key: str
    task_label: str
    assistant: SerializeAsAny[BaseModel] | None = None
    provider_name: str | None = None
    model: str | None = None
    error_message: str | None = None
    unusable: bool = False  # The model did answer, but not with anything that fits.
    non_authoritative: bool = True
    disclaimer: str = NON_AUTHORITATIVE_DISCLAIMER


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


_STUCK = "模型卡在同一个词上，没有写完。再试一次就好。"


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
        answer_schema: dict[str, Any] | None = None,
    ) -> str:
        payload = self._build_request_payload(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        if answer_schema is not None:
            payload["response_format"] = _to_fit(answer_schema)
        content = self._send(payload).get("content")
        if isinstance(content, list):
            content = "".join(
                str(item.get("text") or "")
                for item in content
                if isinstance(item, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise ValueError("local llm returned empty content")
        return content

    def _send(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
            json=payload,
            timeout=self.timeout_seconds,
            trust_env=False,
            follow_redirects=False,
        )
        response.raise_for_status()
        choices = response.json().get("choices") or []
        return (choices[0].get("message") or {}) if choices else {}

    def converse(
        self, messages: Sequence[Mapping[str, Any]], *, tools: Sequence[Mapping[str, Any]], temperature: float, max_output_tokens: int,
        form: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """One turn of a talk in which the model may ask for tools instead of answering, or has to fill in ``form``."""
        payload = self._build_request_payload(system_prompt="", user_prompt="", temperature=temperature, max_output_tokens=max_output_tokens)
        payload.pop("response_format", None)
        if form is not None:
            payload["response_format"] = _to_fit(form)
        payload["messages"] = list(messages)
        if tools:
            payload["tools"] = list(tools)
        try:
            return self._send(payload)
        except httpx.HTTPStatusError as exc:
            if tools and exc.response.status_code in {400, 422, 500, 501} and "tool" in exc.response.text.lower():
                raise CannotUseTools from exc
            raise


def _to_fit(schema: dict[str, Any]) -> dict[str, Any]:
    return {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}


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
        # Some models come set to avoid words already used. Here they are asked to copy names and titles exactly.
        payload["presence_penalty"] = payload["frequency_penalty"] = 0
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
        return None, "本地 AI 已开启，但还没填 Ollama 地址。"
    if provider_kind == "llamacpp":
        return None, "本地 AI 已开启，但还没填 llama.cpp 地址。"
    return None, "本地 AI 已开启，但还没填服务地址。"


def build_local_llm_service_from_settings(
    settings: Settings,
) -> LocalLLMService:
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
        players: LocalLLMProvider | None = None,
    ) -> None:
        self.provider = provider
        self.players = players  # Another model that speaks for the AI players, if the host chose one.
        self.enabled = enabled
        # Ideas for a stuck table, by session: kept while the program runs, never saved.
        self.ideas: dict[str, tuple[datetime | None, list[TableIdea]]] = {}
        self.dnd_help: dict[str, object] = {}  # the same for D&D tables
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

    def generate_assistant(
        self,
        request: LocalLLMAssistantRequest,
        payload_type: type[BaseModel] = LocalLLMAssistantPayload,
    ) -> LocalLLMAssistantResult:
        result_base = {
            "workspace_key": request.workspace_key,
            "task_key": request.task_key,
            "task_label": request.task_label,
        }
        if not self.enabled:
            return LocalLLMAssistantResult(
                status="disabled",
                error_message="没有开启本地 AI。不用它也能照常主持。",
                **result_base,
            )
        if self.provider is None:
            return LocalLLMAssistantResult(
                status="unavailable",
                error_message=(
                    self.configuration_error
                    or "本地 AI 已开启，但现在用不了，请检查设置。"
                ),
                **result_base,
            )
        try:
            system_prompt, user_prompt = self._build_prompts(request)
            raw_output = self.provider.generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=self.temperature if request.temperature is None else request.temperature,
                max_output_tokens=self.max_output_tokens if request.max_output_tokens is None else request.max_output_tokens,
                **({} if request.answer_schema is None else {"answer_schema": request.answer_schema}),
            )
            try:
                assistant = self._parse_assistant_payload(within_limits(raw_output), payload_type)
            except ValueError as exc:
                return LocalLLMAssistantResult(
                    status="unavailable",
                    error_message=self._error_message(exc),
                    unusable=True,
                    provider_name=self.provider.provider_name,
                    model=self.provider.model,
                    **result_base,
                )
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
                # It answered, with nothing in it, or it got caught in one word and Ollama cut it off.
                unusable=isinstance(exc, ValueError) or self._error_message(exc) == _STUCK,
                provider_name=getattr(self.provider, "provider_name", None),
                model=getattr(self.provider, "model", None),
                **result_base,
            )

    def answer_rules(self, question: str, *, rules: Rules, chair: Chair = "keeper", notes: Sequence[str] = ()) -> Answer:
        """A rules question in plain words. The sums in the answer are the program's own."""
        if not self.enabled or self.provider is None:
            raise LocalTurnDraftUnavailable(self.configuration_error or "先在「本地 AI」里选一个模型。")
        require_this_computer(self)
        try:
            return ask(self.provider, question, rules=rules, chair=chair, notes=notes)  # type: ignore[arg-type]
        except (httpx.HTTPError, ValueError) as exc:
            raise LocalTurnDraftUnavailable(self._error_message(exc)) from exc

    def for_players(self) -> LocalLLMService:
        """The same service with the players' own model behind it."""
        if self.players is None:
            return self
        speaking = copy(self)
        speaking.provider = self.players
        return speaking

    def _build_prompts(
        self,
        request: LocalLLMAssistantRequest,
    ) -> tuple[str, str]:
        system_prompt, workspace_template = map(
            _load_prompt_template, PROMPT_FILES[request.workspace_key]
        )
        context_json = json.dumps(
            request.context,
            ensure_ascii=False,
            indent=2 if request.answer_schema is None else None,
            default=str,
        )
        user_prompt = (
            workspace_template.replace("{{task_label}}", request.task_label).replace(
                "{{context_json}}",
                context_json,
            )
        )
        return f"{system_prompt.rstrip()}\n{_load_prompt_template(ALWAYS)}", user_prompt

    @staticmethod
    def _parse_assistant_payload(raw_output: str, payload_type: type[BaseModel] = LocalLLMAssistantPayload) -> BaseModel:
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
        return payload_type.model_validate(
            json.loads(normalized[json_start : json_end + 1])
        )

    @staticmethod
    def _error_message(exc: Exception) -> str:
        if isinstance(exc, ValidationError):
            return "模型返回的内容看不懂，没有采用。"
        if isinstance(exc, httpx.TimeoutException):
            return "模型太久没有回应。"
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
                if "repeat limit" in lowered:
                    return _STUCK
                if "model" in lowered and "not found" in lowered:
                    return f"找不到这个模型：{error_message}"
                return f"模型服务出错：{error_message}"
            return f"模型服务出错：{exc.response.status_code}"
        if isinstance(exc, httpx.RequestError):
            return "连不上本地模型服务，请确认它已经启动。"
        message = " ".join(str(exc).split())
        return message or "本地 AI 现在用不了。"


def require_this_computer(llm: LocalLLMService) -> None:
    """The table's words go to a model on this machine or nowhere."""
    endpoint = urlsplit(str(getattr(getattr(llm, "provider", None), "base_url", "")))
    if (endpoint.scheme not in {"http", "https"} or endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}
            or endpoint.username or endpoint.password or endpoint.fragment):
        raise LocalTurnDraftUnavailable("本地 AI 的地址要在这台电脑上，请到「本地 AI」设置里检查。")


@lru_cache(maxsize=None)
def _load_prompt_template(file_name: str) -> str:
    return (PROMPT_DIR / file_name).read_text(encoding="utf-8")
