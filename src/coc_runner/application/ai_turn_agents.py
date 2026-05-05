from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Callable, Protocol

from coc_runner.application.ai_local_provider import LocalAiProviderSettings
from coc_runner.application.ai_provider_contracts import (
    AiModelTurnRequest,
    AiProviderTransport,
    AiRawModelOutput,
    AiTableRole,
    AiTurnProviderAdapter,
    JsonObject,
)
from coc_runner.application.ai_provider_envelope import (
    AiProviderRequestEnvelope,
    AiProviderRequestEnvelopeBuilder,
)
from coc_runner.application.ai_provider_errors import (
    AiModelOutputAdapterError,
    AiProviderErrorCode,
    provider_failure as _provider_failure,
    provider_failure_from_exception as _provider_failure_from_exception,
    provider_response_is_refusal as _provider_response_is_refusal,
)
from coc_runner.application.ai_turn_validation import AiTurnProposal


class AiAgentProviderKind(StrEnum):
    FAKE = "fake"
    PROVIDER = "provider"
    DISABLED_LLM = "disabled_llm"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AiAgentDescriptor:
    provider_kind: AiAgentProviderKind
    role: AiTableRole
    source_name: str
    is_enabled: bool


class DisabledAiProviderError(ValueError):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        requested_agent: str,
        provider_kind: AiAgentProviderKind,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.requested_agent = requested_agent
        self.provider_kind = provider_kind

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "requested_agent": self.requested_agent,
            "provider_kind": self.provider_kind.value,
        }


class AiModelOutputAdapter:
    _MAX_RAW_TEXT_LENGTH = 4000
    _ALLOWED_RAW_FIELDS = frozenset(
        {"kind", "summary", "action", "rationale", "review_required"}
    )

    def to_turn_proposal(
        self,
        *,
        context: Any,
        raw_output: AiRawModelOutput,
    ) -> AiTurnProposal:
        if raw_output.role != context.role:
            raise AiModelOutputAdapterError(
                code="model_output_role_mismatch",
                message="Raw model output role does not match the AI turn context.",
                field="role",
            )
        payload = self._decode_payload(raw_output)
        unknown_fields = sorted(set(payload) - self._ALLOWED_RAW_FIELDS)
        if unknown_fields:
            raise AiModelOutputAdapterError(
                code="unknown_model_output_field",
                message="Raw model output contains an unsupported top-level field.",
                field="raw_output",
            )
        for field in ("kind", "summary", "action", "rationale", "review_required"):
            if field not in payload:
                raise AiModelOutputAdapterError(
                    code="missing_model_output_field",
                    message="Raw model output is missing a required field.",
                    field=field,
                )
        if not isinstance(payload["action"], dict):
            raise AiModelOutputAdapterError(
                code="invalid_model_output_action",
                message="Raw model output action must be an object.",
                field="action",
            )
        review_required = payload["review_required"]
        structured_action_payload = dict(payload["action"])
        structured_action_payload["source"] = _raw_output_source(raw_output)
        structured_action_payload["supervision"] = (
            "review_required" if review_required is True else str(review_required)
        )
        return AiTurnProposal.build(
            role=context.role,
            actor_id=context.actor_id if context.role == AiTableRole.PLAYER else None,
            proposal_kind=payload["kind"],
            summary=payload["summary"],
            action_text=payload["summary"],
            structured_action_payload=structured_action_payload,
            rationale_summary=payload["rationale"],
        )

    @staticmethod
    def _decode_payload(raw_output: AiRawModelOutput) -> JsonObject:
        if raw_output.raw_json is not None:
            if not isinstance(raw_output.raw_json, dict):
                raise AiModelOutputAdapterError(
                    code="invalid_model_output_json",
                    message="Raw model JSON output must be an object.",
                    field="raw_json",
                )
            return raw_output.raw_json
        if raw_output.raw_text is None:
            raise AiModelOutputAdapterError(
                code="missing_model_output",
                message="Raw model output must include raw_json or raw_text.",
                field="raw_output",
            )
        if len(raw_output.raw_text) > AiModelOutputAdapter._MAX_RAW_TEXT_LENGTH:
            raise AiModelOutputAdapterError(
                code="model_output_too_large",
                message="Raw model text output exceeds the maximum allowed size.",
                field="raw_text",
            )
        try:
            decoded = json.loads(raw_output.raw_text)
        except json.JSONDecodeError as exc:
            raise AiModelOutputAdapterError(
                code="invalid_model_output_json",
                message="Raw model text output is not valid JSON.",
                field="raw_text",
            ) from exc
        if not isinstance(decoded, dict):
            raise AiModelOutputAdapterError(
                code="invalid_model_output_json",
                message="Raw model text output must decode to an object.",
                field="raw_text",
            )
        return decoded


def _raw_output_source(raw_output: AiRawModelOutput) -> str:
    if raw_output.source_marker == "scripted":
        return "scripted_model_harness"
    return raw_output.source_marker


class OpenAiLikeTurnAdapter:
    def __init__(
        self,
        transport: AiProviderTransport,
        *,
        provider_name: str = "openai_like_mock",
        provider_family: str = "openai_like",
    ) -> None:
        self._transport = transport
        self.provider_name = provider_name
        self.provider_family = provider_family

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiRawModelOutput:
        try:
            response = self._transport.complete_turn(envelope)
        except AiModelOutputAdapterError:
            raise
        except Exception as exc:
            provider_error = _provider_failure_from_exception(
                exc,
                provider_name=self.provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_transport",
                provider_error=provider_error,
            ) from exc
        provider_name = (
            response.provider_name
            if isinstance(response.provider_name, str) and response.provider_name.strip()
            else self.provider_name
        )
        if response.raw_json is None and (
            response.raw_text is None or not response.raw_text.strip()
        ):
            provider_error = _provider_failure(
                AiProviderErrorCode.PROVIDER_EMPTY_OUTPUT,
                provider_name=provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_output",
                provider_error=provider_error,
            )
        if _provider_response_is_refusal(response):
            provider_error = _provider_failure(
                AiProviderErrorCode.PROVIDER_REFUSED,
                provider_name=provider_name,
            )
            raise AiModelOutputAdapterError(
                code=provider_error.code.value,
                message=provider_error.message,
                field="provider_output",
                provider_error=provider_error,
            )
        return AiRawModelOutput(
            provider_name=provider_name,
            role=response.role or envelope.role,
            source_marker=self.provider_name,
            raw_json=response.raw_json,
            raw_text=response.raw_text,
        )


class AiTurnAgent(Protocol):
    def propose_next_action(self, context: Any) -> AiTurnProposal:
        ...


class ScriptedAiModelHarness:
    def __init__(self, outputs: list[AiRawModelOutput]) -> None:
        self._outputs = list(outputs)
        self.requests: list[AiModelTurnRequest] = []

    def generate(self, request: AiModelTurnRequest) -> AiRawModelOutput:
        self.requests.append(request)
        if not self._outputs:
            raise AiModelOutputAdapterError(
                code="scripted_model_output_missing",
                message="Scripted model harness has no output configured.",
                field="scripted_outputs",
            )
        return self._outputs.pop(0)


class ScriptedAiModelAgent:
    def __init__(
        self,
        harness: ScriptedAiModelHarness,
        *,
        output_adapter: AiModelOutputAdapter | None = None,
    ) -> None:
        self._harness = harness
        self._output_adapter = output_adapter or AiModelOutputAdapter()

    def propose_next_action(self, context: Any) -> AiTurnProposal:
        request = AiModelTurnRequest.from_context(context)
        raw_output = self._harness.generate(request)
        return self._output_adapter.to_turn_proposal(
            context=context,
            raw_output=raw_output,
        )


class ProviderModelAgent:
    def __init__(
        self,
        provider_adapter: AiTurnProviderAdapter,
        *,
        output_adapter: AiModelOutputAdapter | None = None,
        envelope_builder: AiProviderRequestEnvelopeBuilder | None = None,
    ) -> None:
        self._provider_adapter = provider_adapter
        self._output_adapter = output_adapter or AiModelOutputAdapter()
        self._envelope_builder = envelope_builder or AiProviderRequestEnvelopeBuilder()

    @property
    def provider_name(self) -> str:
        return self._provider_adapter.provider_name

    def propose_next_action(self, context: Any) -> AiTurnProposal:
        request = AiModelTurnRequest.from_context(context)
        envelope = self._envelope_builder.build(
            context=context,
            request=request,
            provider_family=self._provider_adapter.provider_family,
        )
        raw_output = self._provider_adapter.complete_turn(envelope)
        return self._output_adapter.to_turn_proposal(
            context=context,
            raw_output=raw_output,
        )


class DeterministicFakeKeeperAgent:
    def propose_next_action(self, context: Any) -> AiTurnProposal:
        snapshot = context.keeper_operator_turn_snapshot or {}
        suggested_actions = snapshot.get("suggested_operator_next_actions") or []
        suggested_action = (
            str(suggested_actions[0])
            if suggested_actions
            else "no_immediate_action"
        )
        summary = f"Deterministic fake Keeper proposal: {suggested_action}"
        return AiTurnProposal.build(
            role=AiTableRole.KEEPER,
            actor_id=context.actor_id,
            proposal_kind="keeper_supervised_turn_hint",
            summary=summary,
            action_text=f"AI Keeper fake draft：建议下一步处理 {suggested_action}。",
            structured_action_payload={
                "type": "ai_keeper_fake_turn_proposal",
                "source": "deterministic_fake_agent",
                "suggested_action": suggested_action,
                "supervision": "review_required",
            },
            rationale_summary="deterministic fake keeper agent; review required before authority",
        )


class DeterministicFakePlayerAgent:
    def propose_next_action(self, context: Any) -> AiTurnProposal:
        scene = context.context_payload.get("current_scene") or {}
        scene_title = scene.get("title") or scene.get("scene_id") or "当前场景"
        summary = f"Deterministic fake Player proposal: observe {scene_title}"
        return AiTurnProposal.build(
            role=AiTableRole.PLAYER,
            actor_id=context.actor_id,
            proposal_kind="player_supervised_intent",
            summary=summary,
            action_text=f"我先观察{scene_title}，等待 Keeper 确认下一步。",
            structured_action_payload={
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
            },
            rationale_summary="deterministic fake player agent; review required before authority",
        )


class AiAgentRegistry:
    _DISABLED_PROVIDER_ALIASES = frozenset(
        {"llm", "openai", "anthropic", "local", "provider"}
    )

    def __init__(
        self,
        *,
        enable_real_providers: bool = False,
        provider_agent_factories: dict[str, Callable[[AiTableRole], AiTurnAgent]] | None = None,
        local_provider_settings: LocalAiProviderSettings | None = None,
    ) -> None:
        self._enable_real_providers = enable_real_providers
        self._local_provider_settings = local_provider_settings or LocalAiProviderSettings()
        self._provider_agent_factories = {
            self._normalize_requested_agent(name): factory
            for name, factory in (provider_agent_factories or {}).items()
        }

    def describe(
        self,
        *,
        requested_agent: str | None,
        role: AiTableRole,
    ) -> AiAgentDescriptor:
        normalized = self._normalize_requested_agent(requested_agent)
        if normalized == AiAgentProviderKind.FAKE.value:
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.FAKE,
                role=role,
                source_name="deterministic_fake_agent",
                is_enabled=True,
            )
        if normalized == "local":
            if (
                self._enable_real_providers
                and self._local_provider_settings.enabled
                and normalized in self._provider_agent_factories
            ):
                return AiAgentDescriptor(
                    provider_kind=AiAgentProviderKind.PROVIDER,
                    role=role,
                    source_name=normalized,
                    is_enabled=True,
                )
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.DISABLED_LLM,
                role=role,
                source_name=normalized,
                is_enabled=False,
            )
        if (
            self._enable_real_providers
            and normalized in self._provider_agent_factories
        ):
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.PROVIDER,
                role=role,
                source_name=normalized,
                is_enabled=True,
            )
        if normalized in self._DISABLED_PROVIDER_ALIASES:
            return AiAgentDescriptor(
                provider_kind=AiAgentProviderKind.DISABLED_LLM,
                role=role,
                source_name=normalized,
                is_enabled=False,
            )
        return AiAgentDescriptor(
            provider_kind=AiAgentProviderKind.UNKNOWN,
            role=role,
            source_name=normalized,
            is_enabled=False,
        )

    def create_agent(
        self,
        *,
        requested_agent: str | None,
        role: AiTableRole,
    ) -> AiTurnAgent:
        descriptor = self.describe(requested_agent=requested_agent, role=role)
        if descriptor.provider_kind == AiAgentProviderKind.FAKE:
            if role == AiTableRole.KEEPER:
                return DeterministicFakeKeeperAgent()
            return DeterministicFakePlayerAgent()
        if descriptor.provider_kind == AiAgentProviderKind.PROVIDER:
            return self._provider_agent_factories[descriptor.source_name](role)
        if descriptor.provider_kind == AiAgentProviderKind.DISABLED_LLM:
            raise DisabledAiProviderError(
                code="ai_agent_provider_disabled",
                message="Real AI providers are disabled in this supervised internal phase.",
                requested_agent=descriptor.source_name,
                provider_kind=descriptor.provider_kind,
            )
        raise DisabledAiProviderError(
            code="ai_agent_provider_unknown",
            message="Requested AI agent provider is not registered.",
            requested_agent=descriptor.source_name,
            provider_kind=descriptor.provider_kind,
        )

    @staticmethod
    def _normalize_requested_agent(requested_agent: str | None) -> str:
        if requested_agent is None:
            return AiAgentProviderKind.FAKE.value
        normalized = requested_agent.strip().lower()
        return normalized or AiAgentProviderKind.FAKE.value
