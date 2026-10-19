from __future__ import annotations

import json
import re
from contextlib import contextmanager
from threading import RLock
from time import monotonic
from typing import Callable, Iterator, Literal, Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.application.local_llm_service import (
    LocalLLMService, OllamaLocalLLMProvider, OpenAICompatibleLocalLLMProvider, LlamaCppLocalLLMProvider,
)
from coc_runner.config import Settings


MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}")


class LocalAIConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enabled: bool = Field(default=False, strict=True)
    provider: Literal["ollama", "openai_compatible", "llamacpp"] = "ollama"
    base_url: str = Field(default="", max_length=200)
    model: str = Field(default="", max_length=120)

    @field_validator("base_url")
    @classmethod
    def local_endpoint(cls, value: str) -> str:
        if not value:
            return ""
        try:
            url = urlsplit(value)
            valid = (url.scheme in {"http", "https"} and url.hostname in {"localhost", "127.0.0.1", "::1"}
                     and not url.username and not url.password and not url.query and not url.fragment
                     and url.path.rstrip("/") in {"", "/v1"} and (url.port is None or 1 <= url.port <= 65535))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("只接受本机服务根地址或 /v1 地址，不接受外部地址、账号、参数或生成接口。")
        return urlunsplit((url.scheme, url.netloc, "/v1", "", ""))

    @field_validator("model")
    @classmethod
    def model_name(cls, value: str) -> str:
        if value and not MODEL_NAME.fullmatch(value):
            raise ValueError("模型名称格式无效。")
        return value

    @model_validator(mode="after")
    def enabled_configuration(self) -> LocalAIConfiguration:
        if self.enabled and (not self.base_url or not self.model):
            raise ValueError("启用前请填写本机服务地址并选择模型。")
        return self


class SavedLocalAIConfiguration(BaseModel):
    revision: int = Field(ge=0)
    configuration: LocalAIConfiguration
    configuration_valid: bool = True


class LocalAIConfigurationRepository(Protocol):
    def get(self) -> SavedLocalAIConfiguration | None: ...
    def save(self, expected_revision: int, configuration: LocalAIConfiguration) -> SavedLocalAIConfiguration: ...


def read_installed_models(configuration: LocalAIConfiguration) -> list[str]:
    if not configuration.base_url:
        raise ValueError("请先填写已运行的本机服务地址。")
    endpoint = (configuration.base_url.removesuffix("/v1") + "/api/tags"
                if configuration.provider == "ollama" else configuration.base_url + "/models")
    try:
        # No generation, redirect, proxy, retry, model loading or downloading.
        with httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as client:
            deadline = monotonic() + 4
            with client.stream("GET", endpoint) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 262144 or monotonic() > deadline:
                        raise ValueError("catalog_too_large")
        payload = json.loads(body)
        items = payload.get("models" if configuration.provider == "ollama" else "data")
        if not isinstance(items, list):
            raise ValueError("invalid_catalog")
        key = "name" if configuration.provider == "ollama" else "id"
        return sorted({item[key] for item in items if isinstance(item, dict)
                       and isinstance(item.get(key), str) and MODEL_NAME.fullmatch(item[key])})[:100]
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError("暂时无法读取模型列表。请确认本机服务已运行；不会启动、下载模型或自动重试，也可继续人工主持。") from exc


class LocalAIConfigurationService:
    def __init__(self, repository: LocalAIConfigurationRepository, defaults: Settings) -> None:
        self.repository = repository
        self.defaults = defaults
        self._lock = RLock()
        self._loaded_revision: int | None = None

    def current(self) -> SavedLocalAIConfiguration:
        saved = self.repository.get()
        if saved is not None:
            return saved
        if not self.defaults.local_llm_enabled and not self.defaults.local_llm_base_url:
            return SavedLocalAIConfiguration(revision=0, configuration=LocalAIConfiguration())
        try:
            configuration = LocalAIConfiguration(
                enabled=self.defaults.local_llm_enabled, provider=self.defaults.local_llm_provider,
                base_url=self.defaults.local_llm_base_url or "", model=self.defaults.local_llm_runtime_model,
            )
        except ValueError:
            configuration = LocalAIConfiguration()
        return SavedLocalAIConfiguration(revision=0, configuration=configuration)

    def build_service(self, configuration: LocalAIConfiguration) -> LocalLLMService:
        factory = {"ollama": OllamaLocalLLMProvider, "openai_compatible": OpenAICompatibleLocalLLMProvider,
                   "llamacpp": LlamaCppLocalLLMProvider}[configuration.provider]
        # A deliberate UI choice is exact: do not substitute a runtime default model.
        provider = factory(base_url=configuration.base_url, model=configuration.model,
                           timeout_seconds=max(90, self.defaults.local_llm_timeout_seconds)) if configuration.enabled else None
        return LocalLLMService(provider, enabled=configuration.enabled, configured_provider_kind=configuration.provider,
                               max_output_tokens=min(700, self.defaults.local_llm_max_output_tokens))

    @contextmanager
    def commit_guard(self) -> Iterator[None]:
        with self._lock:
            yield

    def synchronize(self, publish: Callable[[LocalLLMService], None]) -> None:
        with self._lock:
            saved = self.repository.get()
            if saved is not None and saved.revision != self._loaded_revision:
                publish(self.build_service(saved.configuration))
            self._loaded_revision = saved.revision if saved is not None else 0

    def save(
        self, expected_revision: int, configuration: LocalAIConfiguration,
        publish: Callable[[LocalLLMService], None],
    ) -> SavedLocalAIConfiguration:
        with self._lock:
            service = self.build_service(configuration)
            saved = self.repository.save(expected_revision, configuration)
            publish(service)
            self._loaded_revision = saved.revision
            return saved
